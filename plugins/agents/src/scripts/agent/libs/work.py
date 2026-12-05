"""살아 있는 일 — 세션을 내리기 전에 그 세션 안에서 아직 도는 일(하위 에이전트·백그라운드 셸)을 보고, 있으면 끝날 때까지(상한 안) 미룬다.
까닭: 세션을 내리면 그 세션의 백그라운드 하위 에이전트와 그것이 띄운 긴 일(예: 약 23분짜리 시험)이 함께 죽는다.

"내렸다 다시 띄우기" 길의 한 걸음(조합은 flow.wait_and_stop — 쉼·인계 턴 뒤, 내리기 전). 재기는 agent-home `work`(근거·한계는 그 쪽
libs/sessions.py 의 WORK — 직계 자식 셸의 스냅숏 표지, 끝 표지 없는 하위 에이전트 기록). 여기는 기다리기·상한·알릴 글만.
못 재면(agent-home 실패) 미루지 않고 그 까닭을 적는다 — 잴 수 없다고 세션을 붙잡아 두지 않는다.

칸(골라서): work_wait_seconds — 살아 있는 일을 기다리는 상한(초, 양의 숫자). 없으면 조절 값 AGENTS_AGENT_WORK_WAIT_SECONDS(운영 1800 —
약 23분짜리 시험에도 여유. 그 사이 옛 토큰이 막히면 막혀 바로 옮기는 길이 따로 바로 옮긴다).
결과 꼴: {"waited_seconds": 수, "left": [<일 한 줄>…](상한을 넘겨 죽인 것 — 비면 끝난 뒤 내림), "unknown": "<못 잰 까닭>" 또는 null,
"cap": 그때의 상한 초}.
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
TELL_SESSION = "세션을 내리며(%s) 살아 있던 일이 죽었다: %s — 필요하면 다시 돌려라."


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
    """(살아 있는 일 [<한 줄>…], 못 잰 까닭 또는 None). 한 줄 = 셸은 "셸 pid <pid>: <명령>", 하위 에이전트는 "하위 에이전트 <id>: <설명>"."""
    try:
        got = agent.home("work", "--id", sid)
    except Stop as stop:
        return [], packages.one_line(stop)
    rows = ["셸 pid %s: %s" % (row.get("pid"), row.get("command")) for row in got.get("shells") or []]
    rows += ["하위 에이전트 %s: %s" % (row.get("id"), row.get("description") or "-") for row in got.get("agents") or []]
    return rows, None


def shown(rows):
    return "; ".join(rows)


def notice(agent, sid, hint):
    """기다림을 거는 명령의 결과 notices 에 실을 한 줄(hint — FORCE_HINT·CANCEL_HINT 를 덧붙인다), 없으면 None."""
    rows, _ = running(agent, sid)
    return "%s. %s" % (HELD % (shown(rows), limit()), hint) if rows else None


def until_done(agent, sid, claude, cancelled):
    """쉼 뒤(claude — 그때의 Claude 상태) 살아 있는 일이 끝날 때까지 POLL 마다(상한 안). 일이 끝나면 세션이 그 알림으로 턴을 돌 수 있어
    다시 쉼(rest.until_rest)도 기다린다. (work 꼴 결과, 그 뒤 Claude 상태). cancelled() 가 참이 되면 Claude 상태 대신 None.
    이미 내려갔거나 일이 없으면 바로 돌아온다."""
    began = time.time()
    cap = limit()
    if claude == "absent":
        return _result(0, [], None, cap), claude
    rows, unknown = running(agent, sid)
    waited = bool(rows)
    while rows and time.time() - began < cap:
        time.sleep(tuning.seconds(rest.POLL))
        claude = rest.until_rest(agent, sid, cancelled)
        if claude is None:
            return _result(time.time() - began, rows, None, cap), None
        if claude == "absent":
            rows = []
            break
        rows, unknown = running(agent, sid)
    return _result(time.time() - began if waited else 0, rows, unknown, cap), claude


def _result(waited, left, unknown, cap):
    return {"waited_seconds": round(waited, 1), "left": list(left), "unknown": unknown, "cap": cap}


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
