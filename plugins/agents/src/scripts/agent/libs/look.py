"""보기 — 상태를 재고 판정한다: 교대할 때인가(due — agent-auth check), 막혔는가(blocked), 기다림이 걸려 있는가(pending)·무엇을
기다리나(pending_why), 확인 창에서 기다리나(waiting), 낡은 표지인가(held·stale), 자기 세션의 교대인가(refuse_self). 하지는 않는다 —
판정한 뒤 조합(flow 의 rotate·start)을 부른다.

살핌의 한 번 보기(agent look)도 여기다. 돌리는 틀(언제 — 떼어 띄우기·간격·SIGTERM·로그 파일)은 scheduler 패키지이고, 여기는 무엇을 —
scheduler 가 처음 한 번(begin)·간격마다(once)·끝날 때(end) 부르는 agent look 의 몸통. 답은 scheduler 의 말
{"end": None | "<까닭>", "lines": [<로그 줄>…]}. 볼 때마다 새 프로세스라 이어 갈 것(잇따라 내려가 본 횟수 down·마지막으로 본 세션
sid·같은 글 거름 log·알림 종류마다의 거름)은 agent-home `watch note-get·note-put`(적은 pid 의 메모 — 새로 뜬 살핌은 빈 메모부터)에
둔다. 거름도 여기서 한다 — scheduler 는 줄을 거르지 않는다.

한 번 보기의 갈래: ① 제 살핌인가(아니면 끝) ② Claude 가 내려가 있으면 — 낡은 표지면 거두고 이어받고(_take_over), 아니면 잇따라 두 번에
뜻밖에 내려간 것으로 보고 start 와 같은 길로 다시 띄운다(_revive — 세션 안에서 끝낸 것·뒤 일이 내리려던 낡은 표지·곧 또 내려간 것은
띄우지 않고 끝) ③ 떠 있으면 — 교대 전 알림(확인 창) → 교대(rotate, 살핌이
부르므로 attach=False — 살핌을 붙이거나 갈아 태우지 않는다: 자기를 내리게 된다) → 교대 답을 보는 알림(쓸 토큰 없음).

알림 종류(ALERTS): 살핌이 부모에게 알리는 것은 한 표에 한 줄씩이고, 보내기·되풀이·풀림 기록·부모 없을 때는 한
길(_tell)이다. 되풀이할지(repeat)·풀림을 알릴지(cleared)도 표의 칸으로 종류마다 정한다 — 확인 창은 되풀이, 쓸 토큰 없음은 켜질 때
한 번과 풀릴 때 한 번. 새 알림은 판정 함수 하나와 표 한 줄로 더한다(agent 스킬 "살핌의 알림 더하기"). 표의 wake 칸이 있는 종류는
같은 일을 처음 볼 때 그 에이전트 자신을 한 줄로 깨운다(self_first 면 부모에게는 every 가 지나도 그대로일 때부터) — 기다림 기한 세 종류
(기한 지난 기다림·내려간 상대 기다림·깨움 없는 쉼)가 그렇고, 그 셋은 세팅 칸 agents.agent.due 의 기다림 꼴 명령(libs/due.py)을 읽는다.
"""
import collections
import datetime
import json
import os
import time

from agent.libs import adopt, due as due_shape, packages, parent, rest, tabs, up, work
from libs import tuning
from libs.errors import Stop

MARK_STALE = "AGENTS_AGENT_MARK_STALE_SECONDS"  # 낡은 표지 상한
WAITING_ALERT = "AGENTS_AGENT_WAITING_ALERT_SECONDS"  # 확인 창 알림의 문턱이자 알림들의 되풀이 간격
# 자기 rotate 거절: 부른 세션(STUDIO_AGENT)이 대상 자신이면 rotate·restart 를 하지 않는다
SELF_TURN = "자기 세션은 스스로 교대하지 않는다 — 살핌 프로세스나 다른 세션이 한다"
SKIPPED_SELF = "부른 세션(%s)은 뺐다"
# state·info 의 pending(기다림 까닭): 기다림 스크립트가 무엇을 기다리는지 — 지금 Claude 의 상태로, 표시에 붙인 한 줄(TARGET)을 덧붙여
PENDING_WHY = {"busy": "에이전트 busy — 쉴 때까지", "waiting": "에이전트가 확인 창에서 기다림 — 창이 풀리고 쉴 때까지",
               "idle": "에이전트 쉼 — 곧 내린다(교대 직전 인계 턴이면 그 턴이 끝날 때까지)",
               "unknown": "에이전트 상태를 가릴 수 없음 — 쉴 때까지"}
TARGET = "대상 토큰 %s"
TAKE_OVER = ("rotate", "restart")  # 다시 띄우는 기다림 — 토큰이 막히면 rotate 가 걷고 바로 옮기고, 낡으면 살핌이 이어 띄운다
DOWN = "Claude 가 내려가 있다(stop 을 거치지 않음)"
NOT_MINE = "살핌 기록이 이 프로세스의 것이 아니다(내렸거나 다른 살핌 프로세스)"
# 낡은 표지 이어받기(제 세션에서 rotate 를 부르면 Claude 와 함께 명령도 죽고, 남은 '띄우는 중' 표지 때문에 살핌이
# 그 에이전트를 계속 손대지 않게 된다): Claude 가 내려가 있는데 띄우는 중·내리는 중 표지가 서 있을 때, 표지를 건 프로세스가 살아 있지
# 않거나(agent-home 의 stale — pid·시작 시각) 살핌이 그 표지를 처음 본 뒤 상한(MARK_STALE)이 지났으면 낡은 것 — 거두고 이어받는다.
TAKEOVER = "takeover"  # 이어받은 일의 결과 기록(agent-home result)의 what — 다음 명령 notices 에 한 번
TAKEN_OVER = "낡은 표지를 거두고 이어받았다(%s·%s 부터) — %s"  # 무엇, 언제부터, 한 일
TAKEN_OFF = "낡은 표지를 거두었다(%s·%s 부터) — 뒤 일(%s)이 다시 띄우는 것이 아니어서 이어 띄우지 않는다"
TAKE_FAILED = "낡은 표지를 거두었으나 이어 띄우지 못했다(%s·%s 부터) — %s"
# 같은 에이전트가 연달아 두 번 낡으면(직전 자동 이어 띄우기 뒤 다른 일의 결과가 하나도 적히지 않은 채 — 결과 기록의 마지막이 아직 그
# takeover) 자동으로 띄우지 않고 알리기만 한다 — 되풀이되는 까닭은 사람이 본다. 그 결과의 what 은 따로 둬서 사람이
# 손으로 띄운 뒤 다음 낡은 표지는 다시 자동으로 이어받는다.
TAKEOVER_HELD = "takeover-held"
TAKE_HELD = "두 번째 낡은 표지 — 자동으로 띄우지 않았다, 손으로 본다(%s·%s 부터)"
# 부모(hierarchy) 하나에 한 줄 — 알림 종류와 같은 길(parent.deliver, --from agent)
TELL_TAKEN = "%s 의 낡은 '%s'(%s)를 거두고 다시 띄웠다"
TELL_HELD = "%s 의 두 번째 낡은 표지 '%s'(%s) — 자동으로 띄우지 않았다, 손으로 본다"
TELL_FAILED = "%s 의 낡은 '%s'(%s)를 거두었으나 다시 띄우지 못했다 — %s"
# 뜻밖에 내려간 Claude 다시 띄우기(터미널 끊김 등): 내린 쪽의 자취가 없을 때 — stop·remove·move 는 살핌을 함께 내리고, 도는 동안은
# 표지가 서 있다. 결과 기록의 what 은 낡은 표지와 같다(TAKEOVER·TAKEOVER_HELD). 다시 띄운 것이 REVIVE_AGAIN 안에 또 내려갔거나,
# 띄웠는데 돌고 있음으로 확인되지 않은 일(up.NotUp)이 REVIVE_TRIES 번이면 멈추고 알린다. 띄우기 전에 멈춘 것(탭을 열 자리·쓸 토큰이
# 없음)은 세지 않고 간격마다 다시 해 본다 — 터미널이 돌아오면 풀리고, 아무것도 뜨지 않았으므로 쌓이는 것이 없다.
REVIVED = "내려가 있던 Claude 를 다시 띄웠다 — %s"
REVIVE_FAILED = "내려가 있는 Claude 를 다시 띄우지 못했다 — %s"
REVIVE_HELD = "다시 띄운 Claude 가 또 내려갔다 — 자동으로 띄우지 않았다, 손으로 본다"
REVIVE_TRIES = 2
LEFT = "Claude 가 세션 안에서 끝났다(종료 코드 0, 탭은 그대로) — 다시 띄우지 않는다"
TELL_REVIVED = "%s 의 Claude 가 뜻밖에 내려가 있어 다시 띄웠다"
TELL_REVIVE_HELD = "%s 의 Claude 가 다시 띄운 뒤 또 내려갔다 — 자동으로 띄우지 않았다, 손으로 본다"
TELL_REVIVE_FAILED = "%s 의 Claude 가 뜻밖에 내려가 있는데 다시 띄우지 못했다(간격마다 다시 해 본다) — %s"
ALERT_FROM = "agent"  # 부모에게 가는 글의 보내는 쪽(리드가 쓴 글이 아니다)
ASK_FOR = "input needed"  # 등록의 waitingFor — AskUserQuestion 창(실측 Claude Code 2.1.330), 도구 부름 없는 선택 창도(실측 2.1.337: 세션이 연 뒤 깐 플러그인을 켤지 묻는 창)
PERMISSION_FOR = "permission prompt"  # 권한 묻기·붙잡힌 세션 간 글(같은 실측)
NOT_A_TOOL = "허락 묻기(도구 부름 아님 — 다른 세션의 글 받기 등)"
NOT_A_QUESTION = "선택 창(도구 부름 아님 — 세션 안에서 깐 플러그인 켜기 묻기 등)"


def _flow():
    from agent.libs import flow  # Agent 와 조합(rotate·start) — 조합이 이 모듈을 부르므로 쓸 때 가져온다(parent 와 같은 꼴)
    return flow


# 판정 ------------------------------------------------------------------------

def caller():
    """이 명령을 부른 세션의 에이전트 이름(플러그인이 띄운 세션 환경 STUDIO_AGENT) 또는 None."""
    return os.environ.get(parent.ENV) or None


def refuse_self(name):
    """부른 세션이 대상 자신이면 멈춘다 — 자기 세션에서 rotate·restart 를 부르면 Claude 를 내리는 순간 명령도 함께 죽어 띄움 스크립트가
    토큰을 영영 기다린다. 명령(commands/rotate·restart)에서만 부른다 — 살핌 프로세스는 그 세션의 환경을 물려받을
    수 있어도 세션 밖에서 돈다."""
    if name and name == caller():
        raise Stop(SELF_TURN)


def pending(seen):
    """걸려 있는 기다림 — 살아 있는 stopping 표시(그 pid)면 그 표시(ours), 아니면 None."""
    ours = seen.get("ours")
    if ours and ours.get("state") == "stopping" and not ours.get("stale") and ours.get("pid"):
        return ours
    return None


def pending_why(seen):
    """기다림 스크립트(stopping 표시 — 살아 있는 것)가 걸려 있으면 {"what": "<뒤 일> 대기", "why", "since", "pid"}, 아니면 None.
    why 는 지금 Claude 의 상태로 무엇을 기다리는지와 표시에 붙여 둔 한 줄(대상 토큰). 확인 창 칸 waiting 과는 따로(stopping 으로
    오래 서 있을 때 왜인지 보이게)."""
    ours = pending(seen)
    if not ours:
        return None
    note = ours.get("note")
    if note and note.startswith(work.PHASE):  # 쉼 뒤 살아 있는 일을 기다리는 단계 — 그 한 줄(대상 토큰까지 담았다)을 그대로
        why = note
    else:
        why = PENDING_WHY.get(seen["claude"]["state"], "Claude 가 %s — 쉴 때까지" % seen["claude"]["state"])
        if note:
            why += ", " + note
    return {"what": "%s 대기" % (ours.get("what") or "stop"), "why": why, "since": ours.get("written_at"),
            "pid": ours.get("pid")}


def waiting(agent, seen):
    """확인 창 기다림 — Claude 의 상태가 waiting 이면 {"since", "minutes", "for", "tool", "what", "told"}, 아니면 None.
    since: 창이 뜬 때(등록의 statusUpdatedAt — 창이 떠 있는 동안 바뀌지 않는다, 실측), for: 등록의 waitingFor, tool: 대화 기록 끝의
    답 없는 도구 부름(agent-home open-tool), what: 무슨 창인지 한 줄, told: 이 창을 알린 기록 {"at", "count"}(없으면 None).
    못 읽은 것은 비워 두고 멈추지 않는다."""
    claude = seen["claude"]
    if claude["state"] != "waiting":
        return None
    since = claude.get("since")
    start = _epoch(since)
    minutes = int(max(0.0, time.time() - start) // 60) if start is not None else None
    tool, told, sid = None, None, seen.get("id")
    if sid:
        try:
            tool = agent.home("open-tool", "--id", sid)["tool"]
        except Stop:
            pass
        try:
            kept = agent.home("alert", "get", "--id", sid)
            if kept["found"] and kept.get("since") == since:
                told = {"at": kept["written_at"], "count": kept["count"]}
        except Stop:
            pass
    return {"since": since, "minutes": minutes, "for": claude.get("waiting_for"), "tool": tool,
            "what": _box(claude.get("waiting_for"), tool), "told": told}


def due(agent, sid):
    """교대할 때인가 — 그 세션의 토큰 이름으로 agent-auth check 에 묻는다(토큰을 고르거나 막는 판단은 여기 없다 — 전부 agent-auth).
    (토큰 이름, check 의 답 {"result": keep|switch|none, "to", "reason", "blocked"}). 토큰 이름 기록이 없으면 멈춘다."""
    token = agent.home("token", "get", "--id", sid)
    if not token["found"] and agent.adopted:
        raise Stop(adopt.NO_TOKEN % sid)
    if not token["found"]:
        raise Stop("이 세션의 토큰 이름 기록이 없다(%s)" % sid)
    return token["name"], packages.ok("agent-auth", ["check", "--token", token["name"]])


def blocked(token_name):
    """그 토큰이 한도에 막혔는가(agent-auth check 의 blocked) — 못 재면 막히지 않은 것으로(move 의 기다림)."""
    try:
        return bool(packages.ok("agent-auth", ["check", "--token", token_name]).get("blocked"))
    except Stop:
        return False


def held(agent, seen, memo):
    """Claude 가 내려가 있을 때 서 있는 우리의 표지(띄우는 중·내리는 중) — (세션 id, ours) 또는 None. 굳은 것(건 프로세스가 죽음 —
    ours.stale)도 돌려준다. 볼 세션은 합친 상태가 고른 세션, 마지막으로 본 세션(memo sid), 가장 최근 기록된 세션 차례로 처음 것."""
    looked = []
    for pick in (lambda: seen.get("id"), lambda: memo.get("sid"), agent.latest):
        sid = pick()
        if not sid or sid in looked:
            continue
        looked.append(sid)
        ours = seen.get("ours") if sid == seen.get("id") else agent.state(sid).get("ours")
        if ours and ours.get("state") in ("starting", "stopping"):
            return sid, ours
    return None


def stale(sid, ours, memo):
    """그 표지가 낡았으면 까닭 한 줄, 살아 있으면 None. 건 프로세스가 살아 있지 않으면(pid·시작 시각 — agent-home 의 stale) 곧바로,
    아니면 살핌이 Claude 가 내려간 채 이 표지를 처음 본 때(memo held — 같은 표지인지는 세션·상태·pid·적은 때로)부터 상한
    (MARK_STALE)이 지났으면. 적은 때가 아니라 처음 본 때로 재는 까닭: 기다림 스크립트(stopping)는 쉴 때를 몇 시간이고 기다려도
    정상이라, 막 내린 뒤 이어 띄우기 전의 틈에 오래된 표지를 낡았다고 보면 살아 있는 기다림과 겹쳐 띄운다."""
    pid = ("pid %s" % ours["pid"]) if ours.get("pid") else "pid 없음"
    if ours.get("stale"):
        return "표지를 건 프로세스(%s)가 살아 있지 않다" % pid
    key = [sid, ours.get("state"), ours.get("pid"), ours.get("written_at")]
    seen = memo.get("held")
    now = time.time()
    if not isinstance(seen, dict) or seen.get("key") != key:
        memo["held"] = seen = {"key": key, "since": now}
    limit = tuning.seconds(MARK_STALE)
    if now - seen["since"] < limit:
        return None
    return "Claude 가 내려간 채 표지가 %s 넘게 그대로다(상한 %s — 표지를 건 프로세스 %s 는 살아 있다)" % (
        _span(now - seen["since"]), _span(limit), pid)


def taken_before(agent, sid):
    """직전에 자동으로 이어 띄운 뒤 다른 일의 결과가 하나도 적히지 않았는가 — 그 세션(과 가장 최근 기록된 세션)의 결과 기록 마지막이
    아직 이어 띄운 takeover(done)면 연달아 낡은 것. 내려간 것을 다시 띄운 기록(REVIVED)은 얼마 안 된 것만 센다."""
    return any(_taken(agent, one, TAKEN_OVER.split("(")[0]) for one in (sid, agent.latest()) if one) or revived_lately(
        agent, sid)


def revived_lately(agent, sid):
    """자동으로 띄운(낡은 표지·내려간 것) 지 얼마 안 됐는가 — 낡은 표지 상한과 살핌 세 간격 중 긴 쪽 안(두 번 보고 띄우므로 간격이
    길어도 되풀이가 걸리게). 그보다 오래 돌았으면 새 일로 보고 다시 띄운다."""
    limit = max(tuning.seconds(MARK_STALE), 3 * tuning.seconds(up.WATCH_EVERY))
    heads = (TAKEN_OVER.split("(")[0], REVIVED.split("%")[0])
    return any(_taken(agent, one, heads, limit) for one in (sid, agent.latest()) if one)


def _taken(agent, sid, heads, within=None):
    """그 세션의 결과 기록 마지막이 그 글로 시작하는 takeover(done)인가 — within 을 주면 그 초 안에 적힌 것만(때를 못 읽으면 안으로)."""
    last = rest.result_row(agent.home("result", "get", "--id", sid))
    if not last or last["what"] != TAKEOVER or last["outcome"] != "done" or not (last["detail"] or "").startswith(heads):
        return False
    at = _epoch(last["written_at"])
    return within is None or at is None or time.time() - at < within


def _epoch(iso):
    """로컬 ISO 8601(agent-home 이 내는 꼴) → 초. 못 읽으면 None."""
    if not isinstance(iso, str):
        return None
    try:
        return datetime.datetime.fromisoformat(iso).timestamp()
    except ValueError:
        return None


def _box(waiting_for, tool):
    """무슨 확인 창인지 한 줄(모르면 None) — 등록의 waitingFor 와 대화 기록 끝의 답 없는 도구 부름으로."""
    if waiting_for == ASK_FOR:
        return "질문 창(%s)" % tool if tool else NOT_A_QUESTION
    if waiting_for == PERMISSION_FOR:
        return "%s 허락 묻기" % tool if tool else NOT_A_TOOL
    if waiting_for:
        return "%s(%s)" % (waiting_for, tool) if tool else waiting_for
    return tool


def _span(seconds):
    return "%d초" % seconds if seconds < 120 else "%d분" % (seconds // 60)


# 알림 종류 -----------------------------------------------------------------------
# 판정 함수 꼴: judge(agent, seen, turned) → None(꺼짐 — 기록이 있으면 지우고 off 줄) · UNSEEN(이번에는 모른다 — 손대지 않음) ·
# {"skip": <로그 줄>}(켜졌으나 잴 수 없다 — 알리지 않음) · {"since": <같은 일인지 가르는 글>, "start": <문턱을 재는 때(초) 또는 None —
# 바로>, …글에 넣을 칸}. turned 는 교대(rotate)의 답 — after 가 참인 종류만 받는다(교대 전에 보는 종류는 None).

UNSEEN = object()


class _Fields(dict):
    """글 채우기의 칸 — 모르는 열쇠는 '{열쇠}' 그대로 둔다(알림을 더하다 칸 이름을 틀려도 KeyError 로 한 번 보기가 죽지 않게)."""

    def __missing__(self, key):
        return "{%s}" % key


def _say(text, **fields):
    """알림 표(ALERTS)의 글·로그 줄 채우기 한 자리 — str.format_map 에 모르는 열쇠를 그대로 두는 칸."""
    return text.format_map(_Fields(fields))
Alert = collections.namedtuple("Alert", [
    "label",    # 이름 — 로그의 "<이름> 알림을 보다 실패" 머리
    "judge",    # 판정(언제 켜지나·꺼지나) — 위 꼴
    "after",    # 교대 뒤에 보는가(판정에 rotate 의 답이 든다)
    "to",       # 받는 쪽 — 부모(parent.get: 깨졌으면 멈춘다, 없으면 None)
    "every",    # 되풀이 간격(조절 값 열쇠) — start 가 있으면 문턱도
    "repeat",   # 켜져 있는 동안 every 마다 되풀이하는가 — False 면 켜질 때 한 번(못 보냈으면 다음 살핌에 다시)과 풀림 한 번만
    "cleared",  # 풀릴 때 받는 쪽에 보낼 글(_say — name·machine·count) — None 이면 풀림은 로그에만
    "text",     # 받는 쪽에 보낼 글(_say — 판정 칸·name·machine)
    "sent", "failed", "nobody", "off",  # 로그 줄: 보냄(parent·count)·못 보냄(parent·why)·부모 없음·풀림(count)
    "kind",     # 기록 칸 — agent-home alert --kind(None 이면 종류 없는 칸 — 확인 창 알림이 쓰던 그대로)
    "memo",     # 같은 글 거름의 메모 열쇠
    "notice",   # 켜져 있는 동안 state·info 의 notices 줄(없으면 None)
    "wake",     # 켜진 일(since)을 처음 볼 때 그 에이전트 자신에게 보낼 한 줄(_say — 판정 칸·name) — None 이면 깨우지 않는다
    "self_first",  # 참이면 처음은 에이전트만 깨우고 부모에게는 every 가 지나도 그대로일 때부터(거짓이면 깨움과 부모 알림을 함께)
])


def _window(agent, seen, turned):
    """확인 창 — Claude 가 waiting. 같은 창인지는 창이 뜬 때(since), 문턱은 창이 뜬 때부터."""
    box = waiting(agent, seen)
    if box is None:
        return None
    start = _epoch(box["since"])
    if start is None:
        return {"skip": "확인 창이 언제 떴는지 등록에 없어 잴 수 없다 — 알리지 않는다"}
    where = "기기 %s" % agent.machine
    return {"since": box["since"], "start": start, "minutes": box["minutes"],
            "what": "%s · %s" % (box["what"], where) if box["what"] else where}


def _no_token(agent, seen, turned):
    """쓸 토큰 없음 — 교대의 답이 none. 같은 일인지는 지금 토큰 이름, 처음 보면 바로. 잰 값으로 keep·switch 면
    풀림. 교대를 못 봤으면(이미 걸린 기다림·멈춤)과 지금 토큰을 못 재 keep 이면(check 의 measured false — "판정할 근거가 없어
    그대로") 모른다 — 켜짐 기록을 그대로 두고 알리지 않는다."""
    if turned is None:
        return UNSEEN
    if turned["result"] == "keep" and turned.get("measured") is False:
        return UNSEEN
    if turned["result"] != "none":
        return None
    return {"since": turned["token"], "start": None, "token": turned["token"], "reason": turned.get("reason") or "-"}


# 기다림 기한(세팅 agents.agent.due 의 기다림 꼴 명령 — libs/due.py): 교대 전에 한 번 읽어(_alerts 가 seen["due"] 로 건넨다) 세 종류가
# 같이 본다. 명령이 없거나(OFF)·꼴이 틀리거나(BROKEN)·대상이 아니면(NOT_HERE) 기한 지남만 한 줄(skip) 남기고 셋 다 꺼짐으로 다룬다(켜져
# 있던 기록을 거둔다 — 칸을 끄면 notices 가 남지 않게). 못 읽으면 기한 지남이 멈춰(_alerts 가 한 줄) 나머지는 모른다.

class _DueOnce(object):
    """한 번 보기 동안 기다림 꼴을 한 번만 읽는다 — ("ok", 답) · ("off", 까닭) · ("fail", 까닭)."""

    def __init__(self, agent, home, memo):
        self.agent, self.home, self.memo, self.got = agent, home, memo, None

    def __call__(self):
        if self.got is None:
            argv, why = due_shape.configured(self.agent.name)
            if argv is None:
                self.got = ("off", why)
            else:
                try:
                    self.got = ("ok", due_shape.read(argv, self.agent.name, self.home, self.memo))
                except Stop as stop:
                    self.got = ("fail", str(stop))
        return self.got


def _due_read(seen):
    """읽은 기다림 꼴 — ("ok", 답) · ("off", 까닭 — 칸 없음·꼴 틀림·대상 아님) · ("fail", 까닭), 읽을 길이 없으면(교대 뒤) None."""
    read = seen.get("due")
    return None if read is None else read()


def _late(w):
    """확인 시각이 지난 대기인가 — late_seconds 가 참거짓이 아닌 양수(bool 은 int 의 하위라 따로 막는다)."""
    late = w.get("late_seconds")
    return isinstance(late, (int, float)) and not isinstance(late, bool) and late > 0


def _minutes(seconds):
    return int(max(0, seconds) // 60)


def _wait_late(agent, seen, turned):
    """기한 지난 기다림 — 확인 시각이 지난 대기(late_seconds > 0)가 있다. Claude 상태와 무관(쉬든 돌든 기한은 지났다). 같은 일인지와
    문턱은 가장 오래 늦은 대기 하나(번호@확인 시각)로 — 확인 시각에는 기다림을 적은 쪽이 먼저 깨우므로 every 가 지나도 그대로일 때
    에이전트를 깨우고, 또 every 가 지나면 부모에게. 새로 늦은 대기가 더해지면 부모 문턱은 그대로 두고 깨움만 더한다(woken — 지난
    대기 모두)."""
    read = _due_read(seen)
    if read is None:
        return UNSEEN
    how, got = read
    if how == "off":
        return {"skip": got, "off": True}
    if how == "fail":
        raise Stop(got)
    late = [w for w in got["waits"] if _late(w)]
    if not late:
        return None
    late.sort(key=lambda w: -w["late_seconds"])
    rows = ["#%s %s(%s — %s, %d분 늦음)" % (w.get("id"), w.get("name") or "-", w.get("who") or "-", w.get("why") or "-",
                                         _minutes(w["late_seconds"])) for w in late]
    keys = ["%s@%s" % (w.get("id"), w.get("check_by")) for w in late]
    return {"since": keys[0], "start": time.time() - late[0]["late_seconds"], "what": "; ".join(rows),
            "woken": " ".join(sorted(keys))}


def _wait_gone(agent, seen, turned):
    """내려간 상대를 기다림 — 쉬는(idle) 에이전트의 대기 상대(counterpart)가 플러그인 에이전트이고 Claude 가 내려가 있다. 그 상대가
    다시 뜨지 않으면 깨움이 오지 않는다 — 바로 부모에게, 에이전트도 한 번 깨운다. 돌고 있거나 확인 창이면 모른다. 상대가 띄우는 중·
    내리는 중(starting·stopping — rotate·restart 의 잠깐 내려간 순간)이면 내려간 것으로 치지 않는다(합친 상태가 absent 일 때만).
    다른 기기로 옮겨 간 상대는 그 기기에서 본다(_counterpart — 못 보면 건너뛴다)."""
    read = _due_read(seen)
    if read is None or read[0] == "fail":
        return UNSEEN
    if read[0] == "off":
        return None
    got = read[1]
    if seen["claude"]["state"] != "idle":
        return UNSEEN
    gone = []
    for w in got["waits"]:
        name = w.get("counterpart")
        if not isinstance(name, str) or not name or name == agent.name:
            continue
        try:
            other = _counterpart(name)
            if other is None:
                continue
            state = other.state()
            if state["state"] == "absent" and state["claude"]["state"] == "absent":
                gone.append((w, name, other))
        except Stop:
            continue  # 플러그인 에이전트가 아니거나 못 잰다(옮겨 간 기기에 닿지 않음 포함) — 기한 지남이 따로 본다
    if not gone:
        return None
    return {"since": " ".join(sorted("%s:%s" % (w.get("id"), name) for w, name, _ in gone)), "start": None,
            "what": "; ".join("#%s %s(%s 기다림%s — %s)" % (
                w.get("id"), w.get("name") or "-", name,
                " · 기기 %s" % other.machine if other.machine != agent.machine else "", w.get("why") or "-")
                for w, name, other in gone)}


def _counterpart(name):
    """기다림 상대의 지금 자리(flow.Agent) — 없으면(플러그인 에이전트가 아님) None. 이 기기에 작업 경로·홈이 있고 합친 상태가 absent 가
    아니면(살아 있다) 이 기기 — 옮긴 기록이 있어도 그 뒤 다시 살아난 것이다. 아니면 이 기기에 옮겨 간 기록(move 가 옛 홈을 백업으로
    돌릴 때 note 에 남긴 moved_to)이 있으면 그 기기를 본다 — 옮긴 뒤 이 기기의 옛 작업 경로 자리에 홈 폴더가 다시 생겨도(옛 세션의
    훅이 쓴 찌꺼기) absent 로 보지 않게. 그 기기에 작업 경로·홈이 없으면(다시 옮겨 왔다) 이 기기로. 그 기기에 닿지 않으면 Stop
    — 부르는 쪽이 건너뛴다(오경보 대신)."""
    local = _flow().Agent(name)
    here = local.exists and local.home("show")["exists"]
    kept = local.home("backup", "show")
    note = kept.get("note") if kept.get("found") else None
    moved = note.get("moved_to") if isinstance(note, dict) else None
    if isinstance(moved, str) and moved and moved != local.machine:
        if here and local.state()["state"] != "absent":
            return local
        there = _flow().Agent(name, moved)
        if there.exists and there.home("show")["exists"]:
            return there
    if here:
        return local
    return None


def _idle_open(agent, seen, turned):
    """깨움 없는 쉼 — 쉬는(idle) 에이전트에 끝나지 않은 일이 있는데 쉬어도 되는 꼴이 아니고(idle_ok 거짓 — 열림·진행이 남았거나
    확인 시각 없는 대기) 세션 안에서 도는 일도 없다. 아무도 깨우지 않는다 — 쉼이 시작된 때부터 every 가 지나면 에이전트를 깨우고,
    또 every 가 지나면 부모에게. 돌고 있거나 확인 창이거나 도는 일을 못 재면 모른다(기록을 두어 턴 하나로 풀리지 않게)."""
    read = _due_read(seen)
    if read is None or read[0] == "fail":
        return UNSEEN
    if read[0] == "off":
        return None
    got = read[1]
    if got["open"] == 0 or got["idle_ok"]:
        return None
    if seen["claude"]["state"] != "idle":
        return UNSEEN
    rows, unknown, _ = work.running(agent, seen["id"])
    if unknown:
        return UNSEEN
    if rows:
        return None
    start = _epoch(seen["claude"].get("since"))
    if start is None:
        return {"skip": "쉼이 언제 시작됐는지 등록에 없어 잴 수 없다 — 깨우지 않는다"}
    return {"since": "open:%d" % got["open"], "start": start, "what": "열린 일 %d개" % got["open"],
            "minutes": _minutes(time.time() - start)}


ALERTS = (
    Alert(label="확인 창", judge=_window, after=False, to=parent.get, every=WAITING_ALERT,
          text="{name} 이 확인 창에서 {minutes}분째 기다린다({what})",
          sent="확인 창 {minutes}분째 — 부모 {parent} 에 알림({count}번째)",
          failed="확인 창 {minutes}분째 — 부모 {parent} 에 보내지 못했다(다음 살핌에 다시): {why}",
          nobody="확인 창이 문턱을 넘었지만 부모 기록이 없어 알리지 않는다(agent parent {name} --set <부모>) — state·info 에는 보인다",
          off="확인 창 풀림 — 윗선 알림을 멈춘다({count}번 알렸다)",
          kind=None, memo="alert", notice=None, repeat=True, cleared=None, wake=None, self_first=False),  # state·info 에는 waiting 칸으로 보인다
    # 되풀이하지 않는다: none 은 보통 풀 전체 고갈이라 에이전트 전부가 한꺼번에 켜지고, 부모도 같은 풀이라 되풀이한
    # 글은 쌓이기만 한다(밤새 자식 하나당 약 32건). 켜질 때 한 번과 풀릴 때 한 번(cleared)만.
    Alert(label="쓸 토큰 없음", judge=_no_token, after=True, to=parent.get, every=WAITING_ALERT,
          text="{name} 에 쓸 토큰이 없다(지금 토큰 {token} — {reason} · 기기 {machine}) — 토큰이 돌아오거나 더해질 때까지 그대로 돈다"
               "(풀리면 한 번 더 알린다)",
          sent="쓸 토큰 없음 — 부모 {parent} 에 알림(풀릴 때까지 다시 알리지 않는다)",
          failed="쓸 토큰 없음 — 부모 {parent} 에 보내지 못했다(다음 살핌에 다시): {why}",
          nobody="쓸 토큰 없음 — 부모 기록이 없어 알리지 않는다(agent parent {name} --set <부모>) — state·info 에는 보인다",
          off="쓸 토큰 생김 — 알림 기록을 거둔다({count}번 알렸다 — 알렸으면 풀림도 알렸다)",
          kind="no-token", memo="alert:no-token",
          notice="쓸 토큰 없음 — 토큰을 갈 수 없어 지금 토큰 그대로 돈다(살핌이 부모에게 켜질 때·풀릴 때 한 번씩 알린다)",
          repeat=False, cleared="{name} 에 쓸 토큰이 다시 생겼다(기기 {machine}) — 토큰을 갈 수 있다", wake=None, self_first=False),
    # 기다림 기한 — 처음은 에이전트를 깨우고, every 가 지나도 그대로면 부모에게(되풀이).
    Alert(label="기한 지난 기다림", judge=_wait_late, after=False, to=parent.get, every=WAITING_ALERT,
          wake="확인 시각이 지난 기다림이 있다: {what}. 상대를 확인하고 대기를 새 확인 시각으로 고치거나 다음으로 넘어가라",
          text="{name} 의 기다림이 확인 시각을 넘겼는데 그대로다({what} · 기기 {machine}) — 에이전트를 깨웠으나 고치지 않았다",
          sent="기한 지난 기다림 — 부모 {parent} 에 알림({count}번째)",
          failed="기한 지난 기다림 — 부모 {parent} 에 보내지 못했다(다음 살핌에 다시): {why}",
          nobody="기한 지난 기다림이 그대로지만 부모 기록이 없어 알리지 않는다(agent parent {name} --set <부모>)",
          off="기한 지난 기다림 풀림({count}번 알렸다)",
          kind="wait-late", memo="alert:wait-late", notice="확인 시각이 지난 기다림이 있다(살핌이 깨우고, 그대로면 부모에게 알린다)",
          repeat=True, cleared=None, self_first=True),
    # 내려간 상대 — 상대가 다시 뜨지 않으면 깨움이 오지 않는다. 바로 부모에게 한 번, 에이전트도 한 번.
    Alert(label="내려간 상대 기다림", judge=_wait_gone, after=False, to=parent.get, every=WAITING_ALERT,
          wake="기다리는 상대가 내려가 있다: {what}. 상대를 다시 띄우거나 부모에게 묻거나 대기를 고쳐라",
          text="{name} 이 쉬며 내려간 에이전트를 기다린다({what} · 기기 {machine}) — 상대가 다시 뜨지 않으면 깨움이 오지 않는다",
          sent="내려간 상대 기다림 — 부모 {parent} 에 알림(풀릴 때까지 다시 알리지 않는다)",
          failed="내려간 상대 기다림 — 부모 {parent} 에 보내지 못했다(다음 살핌에 다시): {why}",
          nobody="내려간 상대 기다림 — 부모 기록이 없어 알리지 않는다(agent parent {name} --set <부모>)",
          off="내려간 상대 기다림 풀림({count}번 알렸다)",
          kind="wait-gone", memo="alert:wait-gone", notice="쉬며 내려간 에이전트를 기다린다(살핌이 부모에게 알렸다)",
          repeat=False, cleared=None, self_first=False),
    # 깨움 없는 쉼 — 열린 일이 있는데 확인 시각 있는 대기도 도는 일도 없다. 처음은 에이전트를, 그대로면 부모에게(되풀이).
    Alert(label="깨움 없는 쉼", judge=_idle_open, after=False, to=parent.get, every=WAITING_ALERT,
          wake="열린 일이 있는데 쉰다({what}) — 이어 돌리거나 확인 시각 있는 wait 로 옮겨라",
          text="{name} 이 열린 일을 두고 {minutes}분째 쉰다({what} · 기기 {machine}) — 깨웠으나 이어 돌리지도 대기를 걸지도 않았다",
          sent="깨움 없는 쉼 {minutes}분째 — 부모 {parent} 에 알림({count}번째)",
          failed="깨움 없는 쉼 — 부모 {parent} 에 보내지 못했다(다음 살핌에 다시): {why}",
          nobody="깨움 없는 쉼이 그대로지만 부모 기록이 없어 알리지 않는다(agent parent {name} --set <부모>)",
          off="깨움 없는 쉼 풀림({count}번 알렸다)",
          kind="idle-open", memo="alert:idle-open", notice="열린 일을 두고 쉰다 — 깨움이 걸려 있지 않다(살핌이 깨우고, 그대로면 부모에게)",
          repeat=True, cleared=None, self_first=True),
)


def _alerts(agent, job, seen, kept, turned=None):
    """그 때(교대 전 — turned None, 교대 뒤 — rotate 의 답)에 보는 알림 종류마다 _tell. 멈춤은 그 종류의 거름으로 한 줄(다음 간격에 다시)."""
    if turned is None:
        seen = dict(seen, due=_DueOnce(agent, job["home"], kept.load()))  # 기다림 기한 세 종류가 같이 읽는다(한 번만)
    for row in ALERTS:
        if row.after != (turned is not None):
            continue
        try:
            _tell(agent, job, seen, row, kept.said[row.memo], turned)
        except Stop as stop:
            kept.said[row.memo].line("%s 알림을 보다 실패 — 다음 간격에 다시 본다: %s" % (row.label, stop))


def _tell(agent, job, seen, row, log, turned):
    """알림 한 종류의 한 길 — 판정이 켜짐이면 문턱(start 부터 every)을 넘은 첫 살핌과, 그 뒤 마지막 알린 때(그 세션 기록 agent-home
    alert — 살핌 프로세스가 다시 떠도 이어진다)에서 every 가 지난 살핌에만 받는 쪽(부모)에 한 줄(parent.deliver — kind 로 길을 가른다).
    되풀이하지 않는 종류(repeat False)는 한 번 알렸으면 풀릴 때까지 다시 보내지 않는다.
    보냈으면 기록(횟수)을 남기고, 못 보냈거나 부모 기록이 없으면 로그에 한 줄 — 다음 살핌에 다시 해 본다(종류 칸이 있으면 켜졌다는
    기록만 횟수 0 으로 남겨 state·info 가 보이게). 꺼짐이면 — 풀림 글(cleared)이 있고 알린 적이 있으면 받는 쪽에 풀림 한 줄(못
    보냈으면 기록을 두고 다음 살핌에 다시) — 기록을 지우고 풀림 로그 한 줄."""
    sid = seen.get("id")
    if not sid:
        return
    on = row.judge(agent, seen, turned)
    if on is UNSEEN:
        return
    kind = ["--kind", row.kind] if row.kind else []
    if on is not None and "skip" in on:
        log.line(on["skip"])
        if not on.get("off"):
            return
        on = None  # 검사가 꺼졌다(칸 없음·꼴 틀림·대상 아님) — 켜져 있던 기록은 거둔다
    if on is None:
        kept = agent.home("alert", "get", "--id", sid, *kind)
        if kept["found"]:
            if row.cleared and kept.get("count") and not _cleared(agent, row, log, kept.get("count")):
                return  # 풀림을 못 알렸다 — 기록을 두고 다음 살핌에 다시
            agent.home("alert", "remove", "--id", sid, *kind)
            if row.kind and row.wake:
                agent.home("alert", "remove", "--id", sid, "--kind", row.kind + WOKE)
            log.line(_say(row.off, count=kept.get("count")))
        return
    every = tuning.seconds(row.every)
    now = time.time()
    if on["start"] is not None and now - on["start"] < every:
        return
    kept = agent.home("alert", "get", "--id", sid, *kind)
    same = kept["found"] and kept.get("since") == on["since"]
    fields = dict(on, name=agent.name, machine=agent.machine)
    if same and on.get("woken"):  # 같은 일에 새로 든 것이 있다 — 깨움만 더한다(부모 문턱은 그대로)
        _wake_more(agent, sid, row, log, fields, on["woken"])
    since_written = now - (_epoch(kept.get("written_at")) or 0.0)
    if same and kept.get("count") and (not row.repeat or since_written < every):
        return  # 되풀이하지 않는 종류는 한 번 알렸으면 풀릴 때까지 그대로
    if same and row.self_first and not kept.get("count") and since_written < every:
        return  # 깨우려다 못 깨웠다(횟수 0) — 부모에게는 그때부터 every 가 지나서
    if row.wake and not same:  # 이 일(since)을 처음 본다 — 에이전트 자신을 한 번 깨운다
        woke = _wake(agent, row, log, fields)
        if on.get("woken"):
            agent.home("alert", "put", "--id", sid, "--kind", row.kind + WOKE, "--since", on["woken"], "--count", "0")
        if row.self_first:
            # 부모에게는 every 가 지나도 그대로일 때부터 — 깨웠으면 첫 알림(횟수 1)으로, 못 깨웠어도 켜짐(횟수 0)으로 적는다
            # (기록이 없으면 다음 살핌이 또 처음 본 일로 깨우려다 부모에게 영영 넘어가지 않고 notices 에도 안 보인다)
            agent.home("alert", "put", "--id", sid, *kind, "--since", on["since"], "--count", "1" if woke else "0")
            return
    to = row.to(agent)  # 깨졌으면 멈춘다 — _alerts 가 로그에 한 줄
    if to is None:
        log.line(_say(row.nobody, **fields))
        _keep_on(agent, sid, row, on, same)
        return
    try:
        parent.deliver(to, _say(row.text, **fields), ALERT_FROM)
    except Stop as stop:
        log.line(_say(row.failed, parent=to["name"], why=packages.one_line(stop), **fields))
        _keep_on(agent, sid, row, on, same)
        return
    count = kept["count"] + 1 if same else 1
    agent.home("alert", "put", "--id", sid, *kind, "--since", on["since"], "--count", str(count))
    log.line(_say(row.sent, parent=to["name"], count=count, **fields))


def _wake(agent, row, log, fields):
    """에이전트 자신에게 한 줄(row.wake) — 보냈으면 True, 못 보냈으면 로그에 한 줄과 False(다음 살핌에 다시)."""
    try:
        _flow().send(agent.name, _say(row.wake, **fields), ALERT_FROM, agent.machine, attach=False)
    except Stop as stop:
        log.line("%s — 에이전트 %s 를 깨우지 못했다(다음 살핌에 다시): %s" % (row.label, agent.name, packages.one_line(stop)))
        return False
    log.line("%s — 에이전트 %s 를 깨웠다" % (row.label, agent.name))
    return True


WOKE = "-woke"  # 깨움만 더한 기록의 종류 칸 꼬리(<kind>-woke — since 에 깨운 것들, 판정이 woken 을 줄 때만)


def _wake_more(agent, sid, row, log, fields, woken):
    """같은 일(since)에 새로 든 것(woken 의 낱말 가운데 앞서 깨운 적 없는 것)이 있으면 에이전트를 한 번 더 깨운다 — 부모 알림 기록은
    건드리지 않는다(문턱·되풀이 간격이 처음부터 다시 세지 않게). 깨움을 못 보냈어도 적는다(같은 것으로 간격마다 다시 깨우지 않게)."""
    slot = ["--kind", row.kind + WOKE]
    got = agent.home("alert", "get", "--id", sid, *slot)
    if got["found"] and not set(woken.split()) - set((got.get("since") or "").split()):
        return
    _wake(agent, row, log, fields)
    agent.home("alert", "put", "--id", sid, *slot, "--since", woken, "--count", "0")


def _cleared(agent, row, log, count):
    """풀림 한 줄(row.cleared — 칸 name·machine·count)을 받는 쪽(부모)에 — 알렸거나 부모가 없으면 True, 못 보냈으면 로그에 한 줄과
    False(다음 살핌에 다시)."""
    fields = {"name": agent.name, "machine": agent.machine, "count": count}
    to = row.to(agent)  # 깨졌으면 멈춘다 — _alerts 가 로그에 한 줄(기록은 남아 다음 살핌에 다시)
    if to is None:
        return True
    try:
        parent.deliver(to, _say(row.cleared, **fields), ALERT_FROM)
    except Stop as stop:
        log.line("%s 풀림 — 부모 %s 에 보내지 못했다(다음 살핌에 다시): %s" % (row.label, to["name"], packages.one_line(stop)))
        return False
    return True


def _keep_on(agent, sid, row, on, same):
    """알리지 못한 켜짐을 종류 칸에 횟수 0 으로 남긴다(state·info 가 보이게 — 종류 없는 칸은 알린 기록만이라 남기지 않는다)."""
    if row.kind and not same:
        agent.home("alert", "put", "--id", sid, "--kind", row.kind, "--since", on["since"], "--count", "0")


def shown(agent, seen, sid=None):
    """켜져 있는 알림 종류의 state·info notices 줄들 — Claude 가 떠 있을 때, 그 세션의 종류 칸 기록으로. 못 읽으면 건너뛴다."""
    sid = sid or seen.get("id")
    if not sid or seen["claude"]["state"] == "absent":
        return []
    out = []
    for row in ALERTS:
        if not (row.notice and row.kind):
            continue
        try:
            if agent.home("alert", "get", "--id", sid, "--kind", row.kind)["found"]:
                out.append(row.notice)
        except Stop:
            pass
    return out


# 살핌 — 한 번 보기(agent look) -------------------------------------------------

class _Log(object):
    """살핌 로그 — 바뀐 일만 한 줄씩(같은 글이 잇따르면 한 번). 줄은 out 에 모아 scheduler 가 <홈>/watch.log 에 덧붙인다(적은 때를 붙여)."""

    def __init__(self, out, last=None):
        self.out = out
        self.last = last

    def line(self, text):
        if text == self.last:
            return
        self.last = text
        self.out.append(packages.one_line(text))

    def calm(self):
        """아무 일 없음(keep) — 다음에 같은 실패가 다시 오면 다시 적는다."""
        self.last = None


def _note(job, me, *extra):
    """agent-home watch note-get·note-put — 살핌은 늘 그 에이전트가 있는 기기에서 돌므로 이 기기의 실행 앞머리로, 홈은 건네받은 자리."""
    return packages.ok("agent-home", ["watch"] + list(extra) + ["--pid", str(me), "--folder", job["folder"],
                                                                "--home", job["home"], "--exec-prefix", json.dumps(rest.LOCAL)])


class _Memo(object):
    """한 번 보는 동안의 이어 갈 것 — 홈 기록(메모)에서 읽고(load — 살핌 기록이 제 것인지 본 뒤) 바뀌었으면 적는다(save).
    로그(log — 살핌의 줄)와 알림 종류마다의 거름(said — 메모 열쇠 row.memo, 따로 거른다)은 같은 out 에 차례대로 모은다."""

    def __init__(self, job, me):
        self.job, self.me = job, me
        self.out = []
        self.log = _Log(self.out)
        self.said = dict((row.memo, _Log(self.out)) for row in ALERTS)
        self.data, self.kept = {}, None

    def load(self):
        if self.kept is None:
            got = _note(self.job, self.me, "note-get")
            self.kept = got["note"] if got["found"] else {}
            self.data = dict(self.kept)
            self.log.last = self.data.get("log")
            for key, said in self.said.items():
                said.last = self.data.get(key)
        return self.data

    def save(self):
        if self.kept is None:
            return
        self.data["log"] = self.log.last
        for row in ALERTS:  # 종류 없는 칸(확인 창)의 열쇠는 늘, 다른 종류는 적을 것이 있을 때만(메모의 꼴을 늘리지 않게)
            last = self.said[row.memo].last
            if row.kind is None or last is not None or row.memo in self.data:
                self.data[row.memo] = last
        if self.data != self.kept:
            _note(self.job, self.me, "note-put", "--note", json.dumps(self.data, ensure_ascii=False))
            self.kept = dict(self.data)


def begin(job, me, every):
    """처음 한 번 — 자기(me — scheduler 의 pid)를 살핌 기록에 적고, 잠깐 뒤 다시 읽어 남이 적혀 있으면(겹쳐 띄워졌으면 나중에 적은
    쪽이 남는다) 끝. 메모는 비워 둔다(새로 뜬 살핌은 처음부터 센다)."""
    out = []
    log = _Log(out)
    try:
        agent = _flow().Agent(job["name"], job["machine"])
        agent.home("watch", "put", "--pid", str(me), "--every", repr(every))
        time.sleep(tuning.seconds(rest.CHECK))  # 겹쳐 띄워졌으면 나중에 적은 쪽이 남는다
        other = agent.home("watch", "get").get("pid")
        if other != me:
            log.line("다른 살핌 프로세스(pid %s)가 있어 끝" % other)
            return {"end": "다른 살핌 프로세스(pid %s)가 있다" % other, "lines": out}
        log.line("살핌 시작(pid %d, %g초마다)" % (me, every))
    except Stop as stop:
        why = "시작하지 못했다 — %s" % stop
        log.line("끝 — %s" % why)
        return {"end": why, "lines": out}
    try:
        _note(job, me, "note-put", "--note", json.dumps({"log": log.last}, ensure_ascii=False))
    except Stop:
        pass  # 메모는 적은 pid 로만 읽히므로 없어도 처음부터 센다
    return {"end": None, "lines": out}


def once(job, me):
    """간격마다 한 번 — _look. 멈춤(Stop)은 끝이 아니다(한 번의 실패로는 끝나지 않는다 — 로그에 한 줄, 같은 글은 한 번)."""
    memo = _Memo(job, me)
    why = None
    try:
        why = _look(job, me, memo)
    except Stop as stop:
        try:
            memo.load()  # 메모를 읽기 전에 멈췄으면 거름을 알려고
        except Stop:
            pass
        memo.log.line("살피다 실패 — 다음 간격에 다시 본다: %s" % stop)
    if why is None:
        try:
            memo.save()
        except Stop as stop:
            memo.log.line("살피다 실패 — 다음 간격에 다시 본다: %s" % stop)
    return {"end": why, "lines": memo.out}


def end(job, me, why):
    """끝날 때 한 번 — 제 기록을 지우고(그 pid 의 기록일 때만) 끝낸 까닭을 한 줄."""
    try:
        _flow().Agent(job["name"], job["machine"]).home("watch", "remove", "--pid", str(me))
    except Stop:
        pass  # 홈이 없으면 지울 것도 없다
    return {"end": why, "lines": [packages.one_line("끝 — %s" % why)]}


def _look(job, me, kept):
    """한 번 살핀다(갈래는 머리말). 끝낼 까닭(글) 또는 None. kept(_Memo): 잇따라 내려가 본 횟수(down)·마지막으로 본 세션 id(sid)와
    로그·알림 거름 — 살핌 기록이 제 것인지 본 뒤에 홈 기록에서 읽는다."""
    agent, why = _mine(job, me)
    if why:
        return why
    memo, log = kept.load(), kept.log
    seen = agent.state()
    if seen["claude"]["state"] == "absent":
        return _down(agent, job, me, seen, memo, log)
    for key in ("held", "stay", "tries", "failed"):  # 내려가 있던 동안의 것
        memo.pop(key, None)
    memo["down"], memo["sid"] = 0, seen["id"]
    _tabs(agent, seen["id"], memo, log)
    _alerts(agent, job, seen, kept)  # 교대 전에 보는 알림(확인 창)
    turned = _turn(agent, log)
    if turned is not None:
        _alerts(agent, job, seen, kept, turned)  # 교대의 답을 보는 알림(쓸 토큰 없음)
    return None


def _tabs(agent, sid, memo, log):
    """탭 살핌 — 탭 id 가 없는 기록을 채우고, 전에 못 닫은 탭을 다시 닫아 본다. 못 해도 살핌은 이어 간다."""
    try:
        tabs.learn(agent, sid, memo)
    except Stop as stop:
        log.line("탭 id 를 적지 못했다 — %s" % packages.one_line(stop))
    for line in tabs.sweep(agent, sid):
        log.line(line)


def _mine(job, me):
    """그 에이전트를 볼 이 살핌인가 — (Agent, None) 또는 (None, 끝낼 까닭)."""
    if not os.path.isdir(job["home"]):
        return None, "홈이 없어졌다"
    agent = _flow().Agent(job["name"], job["machine"])
    if not agent.exists:
        return None, "작업 경로가 없어졌다"
    if not agent.home("show")["exists"]:
        return None, "홈이 없어졌다"
    if agent.home("watch", "get").get("pid") != me:
        return None, NOT_MINE
    return agent, None


def _down(agent, job, me, seen, memo, log):
    """Claude 가 내려가 있다 — 우리 표지가 살아 있으면(restart·rotate 로 다시 뜨는 중) 세지 않고, 낡았으면 거두고 이어받는다. 아니면
    잇따라 내려가 본 횟수를 세어 두 번째부터 다시 띄운다(_revive). 낡은 표지를 거두고 띄우지 않기로 했으면(memo stay) 두 번째에 끝."""
    found = held(agent, seen, memo)
    if found:
        sid, ours = found
        why = stale(sid, ours, memo)
        if why is None:
            memo["down"] = 0  # restart·rotate 로 다시 뜨는 중(살아 있는 표지)
            return None
        if _take_over(agent, job, sid, ours, why, memo, log):
            return None
        memo["stay"] = True
    memo.pop("held", None)
    memo["down"] = memo.get("down", 0) + 1
    if memo["down"] < 2:
        return None
    return DOWN if memo.get("stay") else _revive(agent, job, me, memo, log)


def _revive(agent, job, me, memo, log):
    """뜻밖에 내려간 Claude 를 start 와 같은 길로 같은 대화로 이어 띄운다. 끝낼 까닭(띄우지 않는 갈래) 또는 None."""
    sid = agent.latest()
    if not sid:
        return DOWN  # 이을 세션이 없다
    if agent.thread("ended", "--home", agent.home_path(), "--session-id", sid)["code"] == 0:
        return LEFT
    if revived_lately(agent, sid) or memo.get("tries", 0) >= REVIVE_TRIES:
        return _hold(agent, job, sid, log)
    if _mine(job, me)[1] or agent.state()["state"] != "absent":
        return None  # 그 사이 내리거나 띄운 쪽이 있다 — 다음 살핌에 다시 본다
    try:
        got, done = _start(job)
    except Stop as stop:
        if agent.state()["state"] != "absent":
            return None  # 다른 쪽이 먼저 띄웠다
        if isinstance(stop, up.NotUp):
            memo["tries"] = memo.get("tries", 0) + 1
        line = packages.one_line(REVIVE_FAILED % stop)
        log.line(line)
        if not memo.get("failed"):  # 기록·알림은 처음 한 번 — 간격마다 다시 해 보는 동안 되풀이하지 않는다
            memo["failed"] = True
            agent.result(sid, TAKEOVER, "failed", line)
            _tell_parent(agent, TELL_REVIVE_FAILED % (job["name"], packages.one_line(stop)), log)
        return _hold(agent, job, sid, log) if memo.get("tries", 0) >= REVIVE_TRIES else None
    line = packages.one_line(REVIVED % done)
    agent.result(got["session_id"], TAKEOVER, "done", line)
    memo["down"], memo["sid"] = 0, got["session_id"]
    log.line(line)
    _tell_parent(agent, TELL_REVIVED % job["name"], log)
    return None


def _hold(agent, job, sid, log):
    """되풀이해 내려간다 — 띄우지 않고 기록·부모 알림만, 살핌은 끝난다(DOWN)."""
    agent.result(sid, TAKEOVER_HELD, "done", REVIVE_HELD)
    log.line(REVIVE_HELD)
    _tell_parent(agent, TELL_REVIVE_HELD % job["name"], log)
    return DOWN


def _start(job):
    """그 에이전트를 start 와 같은 길로 — (start 의 답, 한 일 한 줄)."""
    flow = _flow()
    got = flow.start(job["name"], machine=job["machine"], tell=False)
    return got, ("%s(새 세션 %s, 토큰 %s)" % (flow.FRESH, got["session_id"], got["token"]) if got["fresh"]
                 else "이어 띄움(%s, 토큰 %s)" % (got["tab"], got["token"]))


def _turn(agent, log):
    """교대할 때인가 — rotate 와 같은 일(판정은 agent-auth check, 옮기기는 조합 flow.rotate). 살핌이 부르므로 attach=False — 살핌을
    붙이거나 갈아 태우지 않는다(자기를 내리게 된다). 그 답(이미 걸린 기다림이면 None). 갈래마다 로그 한 줄(keep 은 거름을 푼다)."""
    flow = _flow()
    try:
        got = flow.rotate_agent(agent, attach=False)  # 이 살핌이 방금 본 자리 그대로(자리를 다시 읽지 않는다)
    except flow.Waiting as busy:
        log.line("옮기지 않음 — %s" % busy)
        return None
    if got["result"] == "keep":
        log.calm()
    elif got["result"] == "none":
        log.line("쓸 토큰 없음 — 그대로 둔다(토큰 %s, %s)" % (got["token"], got.get("reason")))
    elif got["forced"]:
        log.line("토큰 %s 이 막혀 %s 로 바로 옮김 — %s" % (got["token"], got["to"], got.get("done")))
    else:
        log.line("토큰 %s → %s 쉴 때 옮기려고 기다림을 걸었다(기다림 pid %s)" % (
            got["token"], got["to"], (got.get("waiter") or {}).get("waiter_pid")))
    return got


def _take_over(agent, job, sid, ours, why, memo, log):
    """낡은 표지를 거두고(결과 기록·로그에 무엇을·언제부터) 그 뒤 일을 이어받는다 — 띄우는 중이었거나 뒤 일이 다시 띄우는 것
    (rotate·restart)이면 start 와 같은 길로 같은 대화를 이어 띄운다(사람이 밖에서 `agent start <이름>`으로 풀던 것). 뒤 일이 내리려던
    것(stop·remove·move·모름)이면 거두기만 하고 내려간 에이전트를 보는 평소 길로. 표지를 건 프로세스는 내리지 않는다(거두기만).
    True: 이번 살핌은 여기까지(이어 띄웠거나 못 띄웠거나 그 사이 표지가 바뀜), False: 평소 길로 센다."""
    again = agent.state(sid).get("ours") or {}
    if (again.get("state"), again.get("written_at")) != (ours.get("state"), ours.get("written_at")):
        memo.pop("held", None)
        return True  # 그 사이 다른 쪽이 표지를 갈았거나 거뒀다 — 다음 살핌에 다시 본다
    memo.pop("held", None)
    mark = "%s 표지%s" % (ours["state"], (" — 뒤 일 %s" % ours["what"]) if ours.get("what") else "")  # 부모 알림의 짧은 이름
    what = "%s 표지(%s%s) — %s" % (ours["state"], ("pid %s" % ours["pid"]) if ours.get("pid") else "pid 없음",
                                    (", 뒤 일 %s" % ours["what"]) if ours.get("what") else "", why)
    since = ours.get("written_at") or "-"
    agent.unmark(sid)
    if ours["state"] != "starting" and ours.get("what") not in TAKE_OVER:
        line = packages.one_line(TAKEN_OFF % (what, since, ours.get("what") or "모름"))
        agent.result(sid, TAKEOVER, "done", line)
        log.line(line)
        return False
    if taken_before(agent, sid):
        line = packages.one_line(TAKE_HELD % (what, since))
        agent.result(sid, TAKEOVER_HELD, "done", line)
        log.line(line)
        _tell_parent(agent, TELL_HELD % (job["name"], mark, since), log)
        return False  # 내려간 에이전트를 보는 평소 길 — 두 번이면 살핌도 끝난다(사람이 본다)
    try:
        got, done = _start(job)
    except Stop as stop:
        line = packages.one_line(TAKE_FAILED % (what, since, stop))
        agent.result(sid, TAKEOVER, "failed", line)
        log.line(line)
        _tell_parent(agent, TELL_FAILED % (job["name"], mark, since, packages.one_line(stop)), log)
        return True
    line = packages.one_line(TAKEN_OVER % (what, since, done))
    agent.result(got["session_id"], TAKEOVER, "done", line)
    memo["down"], memo["sid"] = 0, got["session_id"]
    log.line(line)
    _tell_parent(agent, TELL_TAKEN % (job["name"], mark, since), log)
    return True


def _tell_parent(agent, text, log):
    """그 에이전트의 부모(hierarchy) 하나에 한 줄 — 알림 종류와 같은 길(parent.deliver). 못 보내도 멈추지 않고 로그에 한 줄."""
    try:
        row = parent.get(agent)
    except Stop as stop:
        log.line("부모 기록을 읽지 못해 알리지 않았다 — %s" % packages.one_line(stop))
        return
    if row is None:
        log.line("부모 기록이 없어 알리지 않았다(agent parent %s --set <부모>)" % agent.name)
        return
    try:
        parent.deliver(row, text, ALERT_FROM)
    except Stop as stop:
        log.line("부모 %s 에 알리지 못했다: %s" % (row["name"], packages.one_line(stop)))
