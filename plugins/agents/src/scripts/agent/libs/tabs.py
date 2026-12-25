"""에이전트의 옛 탭 — 못 닫은 탭을 홈에 적어 두고(agent-home tabs-left) 다시 닫아 본다.

터미널이 끊겼다 되살아나면 탭은 남고 손잡이만 바뀐다. 그래서 탭을 열 때 탭 id 도 적고(args_of 로 worker-thread 에 건넨다), 도는 것이
있거나 볼 수 없어 못 닫은 탭은 버리지 않고 적어 둔다(leave) — 다시 띄우기·내리기·치우기(up·down·flow·adopt)와 살핌의 한 번 보기(look)가
다시 닫아 본다(sweep). 셸만 남았는지는 worker-thread 가 닫을 때마다 새로 본다. 지금 세션의 탭은 닫지 않는다.
하지 않는 것: 탭 찾기·셸 보기·닫기 자체(worker-thread tab).
"""
from agent.libs import packages
from libs.errors import Stop

LEFT = "못 닫은 탭 %s 은 적어 두었다 — 셸만 남으면 다음 살핌이나 다시 띄우기가 닫는다"
CLOSED = "전에 못 닫은 탭을 닫았다: %s"
FAILED = "전에 못 닫은 탭을 다시 보지 못했다: %s"


def args_of(kept):
    """기록된 탭(terminal get 의 답)을 worker-thread 인자로 — 기록이 없으면 []."""
    if not kept.get("handle"):
        return []
    return ["--terminal", kept["terminal"], "--handle", kept["handle"]] + tab_id_args(kept.get("tab_id"))


def tab_id_args(tab_id):
    return ["--tab-id", tab_id] if tab_id else []


def leave(agent, kept, closed):
    """옛 탭(kept — 기록) 정리의 결과(closed)가 닫음도 이미 없음도 아니면 적어 둔다. 손잡이는 결과의 것(다시 찾았으면 새것)."""
    if not closed or not closed.get("handle") or closed.get("closed") or closed.get("gone"):
        return
    tab = {"terminal": kept["terminal"], "handle": closed["handle"], "tab_id": kept.get("tab_id")}
    try:
        agent.home("tabs-left", "add", *args_of(tab))
        agent.notes.append(LEFT % tab["handle"])
    except Stop as stop:
        agent.notes.append("못 닫은 탭 %s 을 적어 두지 못했다: %s" % (tab["handle"], packages.one_line(stop)))


def forget_id(agent, sid, kept, closed):
    """닫았다고 답을 받은 탭은 되살아나지 않는다 — 기록에서 탭 id 를 뺀다. 남겨 두면 다음 띄우기가 다시 찾다가, 탭 목록이 비었을 때
    (닫은 것이 마지막 탭) "모름"으로 보고 이미 닫은 탭을 못 닫은 탭으로 적는다. 기록을 고치지 못해도 멈추지 않는다."""
    if not (closed.get("closed") and kept.get("tab_id")):
        return
    try:
        agent.home("terminal", "put", "--id", sid, "--terminal", kept["terminal"], "--handle", kept["handle"])
    except Stop as stop:
        agent.notes.append("닫은 탭 %s 의 기록을 고치지 못했다: %s" % (kept["handle"], packages.one_line(stop)))


def sweep(agent, sid=None):
    """적어 둔 탭들을 다시 닫아 본다 — 닫았거나 이미 없으면 기록에서 뺀다. sid: 지금 세션(그 탭은 닫지 않고 기록에서만 뺀다).
    한 일을 줄로 돌려준다(닫은 것·보지 못한 까닭 — 여전히 못 닫는 것은 말하지 않는다). 멈추지 않는다."""
    lines = []
    try:
        left = agent.home("tabs-left", "get")["tabs"]
        now = agent.home("terminal", "get", "--id", sid) if left and sid else {}
        for tab in left:
            try:
                if not _is(tab, now):
                    got = agent.thread("tab", "close", *args_of(tab))
                    if got["closed"]:
                        lines.append(CLOSED % got["handle"])
                    elif not got["gone"]:
                        if got["handle"] != tab["handle"]:  # 다시 찾은 손잡이로 바꿔 둔다
                            agent.home("tabs-left", "add", *args_of(dict(tab, handle=got["handle"])))
                        continue
                agent.home("tabs-left", "remove", "--terminal", tab["terminal"], "--handle", tab["handle"])
            except Stop as stop:
                lines.append(FAILED % packages.one_line(stop))
    except Stop as stop:
        lines.append(FAILED % packages.one_line(stop))
    return lines


def _is(tab, now):
    if tab["terminal"] != now.get("terminal"):
        return False
    return tab["handle"] == now.get("handle") or bool(tab["tab_id"]) and tab["tab_id"] == now.get("tab_id")


def learn(agent, sid, memo):
    """떠 있는 세션의 탭 기록에 탭 id 가 없으면(옛 기록·탭이 화면에 걸리기 전에 적은 것) 물어 채운다. 탭 id 를 주지 않는 터미널이면
    그 손잡이는 다시 묻지 않는다(memo tab_unknown)."""
    kept = agent.home("terminal", "get", "--id", sid)
    if not kept.get("handle") or kept.get("tab_id") or memo.get("tab_unknown") == kept["handle"]:
        return
    try:
        got = agent.thread("tab", "id", "--terminal", kept["terminal"], "--handle", kept["handle"])
    except Stop:
        return  # 터미널 목록을 읽지 못했다 — 다음 살핌에
    if not got["known"]:
        memo["tab_unknown"] = kept["handle"]
    elif got["tab_id"] and agent.home("terminal", "get", "--id", sid).get("handle") == kept["handle"]:
        agent.home("terminal", "put", "--id", sid, *args_of(dict(kept, tab_id=got["tab_id"])))
