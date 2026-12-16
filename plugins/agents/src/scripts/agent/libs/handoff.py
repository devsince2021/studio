"""교대 직전 인계 한 턴 — 쉴 때를 기다려 옮기는 rotate(기다림 스크립트)가 세션을 내리기 전에 그 세션에 인계 글
한 줄을 보내 한 턴을 주고, 그 턴이 끝나 다시 쉴 때까지(상한 안) 기다린 뒤 내린다. 쓰는 쪽이 아직 맥락을 가진 때라 가장 정확하다.

"내렸다 다시 띄우기" 길의 둘째 걸음(인계 — 조합은 flow.wait_and_stop, 쉴 때를 기다려 옮기는 rotate 만). 무엇을 보낼지·얼마나
기다릴지(세팅 agents.agent 의 두 칸), 보내고 그 턴이 끝나길 기다리기(hand_off·before_turn), 결과 꼴. 보내기는 send 와 같은 길(flow.send).
막혀 바로 옮기는 길에는 없다(BLOCKED — 막힌 세션은 글을 받아 턴을 돌 수 없다, flow._move_blocked).
인계 턴 뒤 내리기 바로 전 다시 판정(flow._recheck)이 옮기지 말라 하면 내리지 않고, 보낸 인계 글을 거두는 한 줄을 flow 가 같은 길로 보낸다.
글에는 다른 플러그인 이름을 박지 않는다 — agents 는 다른 축(기록 자리를 정하는 쪽)을 모른다. 어디에 적을지는 그 세션이 안다.

칸(모두 골라서):
  handoff_prompt — 보낼 글. 빈 글이면 이 걸음을 끈다. 없으면 DEFAULT.
  handoff_wait_seconds — 그 턴을 기다리는 상한(초, 양의 숫자). 없으면 조절 값 AGENTS_AGENT_HANDOFF_WAIT_SECONDS(운영 600).
결과 꼴: {"sent": bool, "finished": bool, "waited_seconds": 수, "skipped": "<까닭>" 또는 null}.
"""
import time

from agent.libs import packages, rest, settings
from libs import tuning
from libs.errors import Stop

TURNING = ("busy", "waiting")  # 인계 글로 턴이 돌았다고 볼 Claude 상태 — unknown 은 가릴 수 없어 넣지 않는다
FROM = "agent"  # 보내는 쪽 이름(옮긴 뒤 글·확인 창 알림과 같다 — 리드가 쓴 글이 아니다)

PROMPT = "handoff_prompt"
WAIT = "handoff_wait_seconds"
WAIT_TUNING = "AGENTS_AGENT_HANDOFF_WAIT_SECONDS"  # 세팅이 없을 때의 상한(조절 값)
DEFAULT = ("곧 교대한다(세션을 내렸다가 다시 띄운다). 이어받을 사람이 알아야 할 것 — 지금 판단·알아낸 사실·버린 안·다음에 볼 것 — 을 "
           "네가 쓰는 기록 자리에 남기고, 저장소에 남길 결정은 그 문서에 적은 뒤 턴을 끝내라. 도는 하위 에이전트·백그라운드 셸은 세션과 "
           "함께 죽는다 — 끝내거나 세션 밖(nohup 등)으로 옮겨라. 교대는 그 일이 끝날 때까지(상한까지) 미룬다.")
EXAMPLE = {PROMPT: "<골라서: 교대 직전에 보낼 인계 글 — 빈 글이면 끔, 없으면 기본 글>",
           WAIT: "<골라서: 그 턴을 기다리는 상한(초) — 없으면 600>"}

OFF = "세팅 %s.%s 가 빈 글 — 인계 걸음을 껐다" % (settings.WHERE, PROMPT)
BLOCKED = "토큰이 막혀 바로 옮김 — 그 세션은 글을 받아 턴을 돌 수 없다"
NO_TALK = "대화 기록이 없다 — 이어받을 맥락이 없다(새 대화로 띄운다)"
GONE = "쉼을 기다리는 사이 Claude 가 내려갔다 — 받을 세션이 없다"
NOT_SENT = "인계 글을 보내지 못했다(%s) — 건너뛰고 옮겼다"
BAD = "세팅을 읽지 못해 건너뜀 — %s"
LATE = "인계 턴이 상한(%g초) 안에 안 끝났다 — 그대로 내렸다"
CUT = "인계 턴이 끝나기 전에 Claude 가 내려갔다"
TOLD = "마지막 rotate(%s)의 인계 턴이 끝나지 않은 채 옮겼다 — %s"  # 때, detail


def problems(section):
    """두 칸의 꼴 검사 — 문제 글 목록(config check)."""
    found = []
    if PROMPT in section and not isinstance(section[PROMPT], str):
        found.append("%s 는 글(빈 글이면 끔)이어야 한다" % PROMPT)
    if WAIT in section:
        value = section[WAIT]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not value > 0:
            found.append("%s 는 양의 숫자(초)여야 한다" % WAIT)
    return found


def wanted():
    """(보낼 글 — 빈 글이면 끔, 상한 초). 세팅 파일이나 칸이 없으면 기본. 꼴이 틀리면 멈춘다(부르는 쪽이 건너뛰고 적는다)."""
    try:
        _, section = settings.load()
    except Stop:
        section = {}
    if not isinstance(section, dict):
        section = {}
    found = problems(section)
    if found:
        raise Stop("세팅 %s 의 꼴이 틀렸다 — %s (config check 로 본다)" % (settings.WHERE, "; ".join(found)))
    text = section.get(PROMPT, DEFAULT)
    wait = float(section[WAIT]) if WAIT in section else tuning.seconds(WAIT_TUNING)
    return text.strip(), wait


def skipped(why):
    return {"sent": False, "finished": False, "waited_seconds": 0, "skipped": why}


def line(got, wait):
    """결과 기록 detail 에 붙일 한 줄(wait: 그때의 상한 초)."""
    if got["skipped"]:
        return "인계 건너뜀(%s)" % got["skipped"]
    if got["finished"]:
        return "인계 턴이 끝난 뒤 내림(%g초)" % got["waited_seconds"]
    if got["waited_seconds"] >= wait:
        return LATE % wait
    return "%s(%g초)" % (CUT, got["waited_seconds"])


def unfinished(got):
    """보냈는데 그 턴이 끝나지 않은 채 옮겼는가(상한을 넘김·그 사이 Claude 가 내려감) — 다음 명령의 notices 에 한 번 알린다."""
    return bool(isinstance(got, dict) and got.get("sent") and not got.get("finished"))


def _flow():
    from agent.libs import flow  # 보내기(send)는 명령 쪽 조합 — 서로 부르므로 쓸 때 가져온다(parent 와 같은 꼴)
    return flow


def before_turn(agent, sid, claude, cancelled):
    """쉼을 기다린 뒤(claude — 그때의 Claude 상태) 내리기 전 인계 한 턴. (handoff 꼴 결과, 상한 초, 그 뒤 Claude 상태).
    이미 내려갔으면 건너뛴다(GONE). 보냈으면 내리기 전에 상태를 다시 본다(상한을 넘겼으면 아직 일하는 중 — 그대로 내린다).
    그 턴 사이 cancelled() 가 참이 되면 바로 돌아오고 Claude 상태 대신 None(부르는 쪽이 취소로 적는다)."""
    if claude == "absent":
        return skipped(GONE), 0, claude
    got, wait = hand_off(agent, sid, cancelled)
    if cancelled():
        return got, wait, None
    if got["sent"]:
        claude = agent.state(sid)["claude"]["state"]
    return got, wait, claude


def hand_off(agent, sid, cancelled):
    """쉬는(idle) 세션에 인계 글을 send 와 같은 길로 보내고, 그 턴이 끝나 다시 쉴 때까지 상한 안에서 기다린다.
    끝남 = 보낸 뒤 그 세션이 턴을 하나 돌고 다시 쉼 — 근거는 ① 보낸 뒤 턴 도는 상태(TURNING — busy·waiting)를 한 번 봤다(unknown —
    표에 없는 status — 은 턴으로 치지 않는다), 또는 ② 등록의
    날 status 가 보내기 전과 같은데 상태 시각(since)만 달라졌다(그 사이 다른 값을 거쳤다 — 폴링 사이의 빠른 턴, 두 기기의 시계를
    견주지 않는다). 날 status 가 바뀌며 since 가 달라진 것(뒤 작업만 끝나 shell→idle)은 턴이 아니다.
    cancelled(): 기다림이 취소됐는가 — 그러면 바로 돌아온다.
    글이 빈 글(끔)·대화 기록 없음·세팅 꼴 틀림·보내기 실패면 건너뛴다. (handoff 꼴 결과, 상한 초)."""
    try:
        text, wait = wanted()
    except Stop as stop:
        return skipped(BAD % packages.one_line(stop)), 0
    if not text:
        return skipped(OFF), wait
    if not agent.has_conversation(sid):
        return skipped(NO_TALK), wait
    before = agent.state(sid)["claude"]
    began = time.time()
    try:
        _flow().send(agent.name, text, FROM, agent.machine, attach=False)
    except Stop as stop:
        return skipped(NOT_SENT % packages.one_line(stop)), wait
    got = {"sent": True, "finished": False, "waited_seconds": 0, "skipped": None}
    moved = False
    while not cancelled():
        claude = agent.state(sid)["claude"]
        if claude["state"] == "absent":
            break
        if claude["state"] in TURNING:
            moved = True
        elif claude["state"] == "idle" and (moved or (claude.get("since") != before.get("since") and claude.get("raw") == before.get("raw"))):
            got["finished"] = True
            break
        if time.time() - began >= wait:
            break
        time.sleep(tuning.seconds(rest.POLL))
    got["waited_seconds"] = round(time.time() - began, 1)
    return got, wait
