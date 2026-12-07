"""살아 있는 일 — 세션을 내리기 전에 그 세션 안에서 아직 도는 일(하위 에이전트·백그라운드 셸)을 보고, 있으면 끝날 때까지(상한 안) 미룬다.
까닭: 세션을 내리면 그 세션의 백그라운드 하위 에이전트와 그것이 띄운 긴 일(예: 약 23분짜리 시험)이 함께 죽는다.

"내렸다 다시 띄우기" 길의 한 걸음(조합은 flow.wait_and_stop — 쉼·인계 턴 뒤, 내리기 전). 재기는 agent-home `work`(근거·한계는 그 쪽
libs/sessions.py 의 WORK — 직계 자식 셸의 스냅숏 표지, 끝 표지 없는 하위 에이전트 기록). 여기는 기다리기·상한·알릴 글만.
못 재면(agent-home 실패) 미루지 않고 그 까닭을 적는다 — 잴 수 없다고 세션을 붙잡아 두지 않는다.

칸(골라서): work_wait_seconds — 살아 있는 일을 기다리는 상한(초, 양의 숫자). 없으면 조절 값 AGENTS_AGENT_WORK_WAIT_SECONDS(운영 1800 —
약 23분짜리 시험에도 여유. 그 사이 옛 토큰이 막히면 막혀 바로 옮기는 길이 따로 바로 옮긴다).
결과 꼴: {"waited_seconds": 수, "left": [<일 한 줄>…](상한을 넘겨 죽인 것 — 비면 끝난 뒤 내림), "again": [<다시 걸 재료 한 줄>…](left 와
같은 일 — 셸은 자르지 않은 명령·자리·출력 파일), "unknown": "<못 잰 까닭>" 또는 null, "cap": 그때의 상한 초}.
"""
import time

from agent.libs import packages, rest, settings
from libs import tuning
from libs.errors import Stop

WAIT = "work_wait_seconds"
WAIT_TUNING = "AGENTS_AGENT_WORK_WAIT_SECONDS"
EXAMPLE = {WAIT: "<골라서: 세션 안에서 도는 하위 에이전트·백그라운드 셸이 끝나길 기다리는 상한(초) — 없으면 1800>"}

HELD = "살아 있는 일이 있다(%s) — 끝날 때까지(상한 %g초) 미뤄 내린다"
FORCE_HINT = "바로 내리려면 --force(그 일을 죽인다)"  # stop·restart·remove
CANCEL_HINT = "거두려면 stop --cancel(rotate 에는 --force 가 없다)"  # 쉴 때 옮기는 rotate
FORCED = "--force 로 내리며 살아 있던 일을 죽였다: %s"
LATE = "살아 있는 일이 상한(%g초) 안에 안 끝나 죽이고 내렸다: %s"
WAITED = "살아 있는 일이 끝난 뒤 내림(%g초)"
UNKNOWN = "살아 있는 일을 재지 못해 미루지 않았다(%s)"
TELL_PARENT = "%s: 세션을 내리며(%s) 살아 있던 일을 죽였다 — %s"
# 다시 뜬 세션에는 다시 걸 재료(again 줄, 한 줄에 일 하나)를 준다 — 잘린 명령·pid 만으로는 다시 걸 수 없다(2026-12-07 교대).
TELL_SESSION = "세션을 내리며(%s) 살아 있던 일이 죽었다 — 필요하면 그 자리에서 다시 돌려라(지난 출력은 출력 파일에 남아 있다):\n%s"
AGAIN_SHELL = "- 셸(옛 pid %s) — 명령: %s / 자리: %s / 출력: %s"
AGAIN_AGENT = "- 하위 에이전트 %s: %s"
# 미루는 동안 stopping 표시의 note 에 갈아 적는 단계 한 줄(state·info 의 pending.why 가 이것을 그대로 보인다 — look.pending_why).
# 앞머리 PHASE 로 이 단계 표시인지 가린다. 일 목록은 짧게(개수와 첫 일), 바뀌면(개수·첫 일) 다시 적는다.
PHASE = "살아 있는 일이 끝나길 기다림"
PHASE_LINE = PHASE + "(%s) — 늦어도 %s(상한 %g초)에 죽이고 내린다. %s"
FIRST_MAX = 80  # 첫 일 한 줄의 글자 상한


def problems(section):
    """칸의 꼴 검사 — 문제 글 목록(config check)."""
    if WAIT in section:
        value = section[WAIT]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not value > 0:
            return ["%s 는 양의 숫자(초)여야 한다" % WAIT]
    return []


def limit():
    """상한(초). 세팅 파일·칸이 없거나 꼴이 틀리면 조절 값(꼴이 틀린 것은 config check 가 알린다 — 내리기를 막지 않는다)."""
    try:
        _, section = settings.load()
    except Stop:
        section = {}
    if isinstance(section, dict) and WAIT in section and not problems(section):
        return float(section[WAIT])
    return tuning.seconds(WAIT_TUNING)


def running(agent, sid):
    """(살아 있는 일 [<한 줄>…], 못 잰 까닭 또는 None, 다시 걸 재료 [<한 줄>…]). 한 줄 = 셸은 "셸 pid <pid>: <명령>", 하위 에이전트는
    "하위 에이전트 <id>: <설명>". 재료 줄(AGAIN_SHELL·AGAIN_AGENT)은 같은 차례 — 셸은 자르지 않은 명령·자리·출력 파일(모르면 -)."""
    try:
        got = agent.home("work", "--id", sid)
    except Stop as stop:
        return [], packages.one_line(stop), []
    shells, agents = got.get("shells") or [], got.get("agents") or []
    rows = ["셸 pid %s: %s" % (row.get("pid"), row.get("command")) for row in shells]
    rows += ["하위 에이전트 %s: %s" % (row.get("id"), row.get("description") or "-") for row in agents]
    again = [AGAIN_SHELL % (row.get("pid"), row.get("full") or row.get("command"), row.get("cwd") or "-",
                            row.get("output") or "-") for row in shells]
    again += [AGAIN_AGENT % (row.get("id"), row.get("description") or "-") for row in agents]
    return rows, None, again


def shown(rows):
    return "; ".join(rows)


def notice(agent, sid, hint):
    """기다림을 거는 명령의 결과 notices 에 실을 한 줄(hint — FORCE_HINT·CANCEL_HINT 를 덧붙인다), 없으면 None."""
    rows, _, _ = running(agent, sid)
    return "%s. %s" % (HELD % (shown(rows), limit()), hint) if rows else None


def brief(rows):
    """일 목록의 짧은 꼴 — "<개수>개: <첫 일>"(첫 일은 한 줄로 펴서 FIRST_MAX 자까지)."""
    first = packages.one_line(rows[0])
    if len(first) > FIRST_MAX:
        first = first[:FIRST_MAX - 1] + "…"
    return "%d개: %s" % (len(rows), first)


def phase_line(rows, began, cap, hint):
    """미루는 단계 한 줄(PHASE_LINE) — 늦어도 언제는 began+cap 의 이 기기 시각 HH:MM."""
    return PHASE_LINE % (brief(rows), time.strftime("%H:%M", time.localtime(began + cap)), cap, hint)


def until_done(agent, sid, claude, cancelled, relabel=None, hint=FORCE_HINT):
    """쉼 뒤(claude — 그때의 Claude 상태) 살아 있는 일이 끝날 때까지 POLL 마다(상한 안). 일이 끝나면 세션이 그 알림으로 턴을 돌 수 있어
    다시 쉼(rest.until_rest)도 기다린다. (work 꼴 결과, 그 뒤 Claude 상태). cancelled() 가 참이 되면 Claude 상태 대신 None.
    이미 내려갔거나 일이 없으면 바로 돌아온다.
    relabel(<한 줄>): 미루기 시작할 때와 일 목록의 짧은 꼴이 바뀔 때 단계 한 줄(phase_line, 끝에 hint)을 표시에 갈아 적게 부른다
    (flow.wait_and_stop — 같은 pid 로 stopping 을 다시 적는다). 못 적어도(Stop) 기다림은 그대로 간다 — 보이기만 하는 일이다."""
    began = time.time()
    cap = limit()
    if claude == "absent":
        return _result(0, [], None, cap), claude
    rows, unknown, again = running(agent, sid)
    waited = bool(rows)
    shown_brief = None
    while rows and time.time() - began < cap:
        if relabel is not None and brief(rows) != shown_brief:
            shown_brief = brief(rows)
            try:
                relabel(phase_line(rows, began, cap, hint))
            except Stop:
                pass
        time.sleep(tuning.seconds(rest.POLL))
        claude = rest.until_rest(agent, sid, cancelled)
        if claude is None:
            return _result(time.time() - began, rows, None, cap, again), None
        if claude == "absent":
            rows, again = [], []
            break
        rows, unknown, again = running(agent, sid)
    return _result(time.time() - began if waited else 0, rows, unknown, cap, again), claude


def _result(waited, left, unknown, cap, again=()):
    return {"waited_seconds": round(waited, 1), "left": list(left), "again": list(again), "unknown": unknown, "cap": cap}


def line(got):
    """결과 기록 detail 에 붙일 한 줄(없으면 None — 기다리지 않았다)."""
    if got is None:
        return None
    if got["unknown"]:
        return UNKNOWN % got["unknown"]
    if got["left"]:
        return LATE % (got["cap"], shown(got["left"]))
    if got["waited_seconds"] > 0:
        return WAITED % got["waited_seconds"]
    return None
