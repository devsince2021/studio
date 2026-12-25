"""내리기 — 세션(Claude)을 내리고 absent 로 확인한다, 살핌 프로세스를 내린다. "내렸다 다시 띄우기" 길의 셋째 걸음(조합은 flow).

stop 만 탭까지 닫고(close_tab — 띄움 스크립트도 끝냄), restart·rotate 는 같은 탭에서 이어 띄우므로 Claude 에만 SIGTERM.
내려감 확인은 합친 상태가 아니라 Claude 쪽 상태로 본다 — 강제 restart·rotate 가 건 starting 표시와 합치면 starting 으로 보인다.
하지 않는 것: 쉼 기다리기(rest)·띄우기(up)·뒤 일 고르기(flow.follow).
"""
import os
import signal
import time

from agent.libs import packages, rest, tabs
from libs import tuning
from libs.errors import Stop

STOP_WAIT = "AGENTS_AGENT_STOP_WAIT_SECONDS"  # 내리라고 한 뒤 absent 로 확인돼야 하는 시간


def stop_now(agent, sid, close_tab=False, kill=False):
    """Claude 에 SIGTERM, 그 뒤 STOP_WAIT 안에 absent 확인. close_tab 이 아니면(restart·rotate·remove) 탭과 띄움
    스크립트는 남긴다. close_tab 이면(stop) Claude 가 끝난 뒤 띄움 스크립트도 끝내고 기록된 탭까지 닫는다 —
    닫지 못한 것은 멈추지 않고 알린다. 돌려줌: 탭 정리 결과 {"tab", "notices"}(close_tab 이 아니면 None).
    kill(내렸다 다시 띄우는 restart·rotate): SIGTERM 기다림이 다해도 멈추지 않고 강제로 끝낸다(worker-thread stop --kill) —
    SIGTERM 을 듣지 않는 옛 Claude 가 내려간 채 남아 새 세션이 뜨지 않던 것(2026-12-07). 끝낸 꼴은 agent.stopped_how[sid]."""
    meta = agent.home("meta", "--id", sid)
    closed = None
    if close_tab:
        args = ["stop"] + (["--pid", str(meta["pid"])] if meta["running"] else [])
        args += ["--close-tab", "--home", agent.home_path(), "--session-id", sid]
        agent.notes.extend(tabs.sweep(agent, sid))  # 전에 못 닫은 탭
        kept = agent.home("terminal", "get", "--id", sid)
        got = agent.thread(*(args + tabs.args_of(kept)))
        tabs.forget_id(agent, sid, kept, got["tab"])
        closed = {"tab": got["tab"], "notices": got["notices"]}
    elif meta["running"]:
        got = agent.thread("stop", "--pid", str(meta["pid"]), *(["--kill"] if kill else []))
        agent.stopped_tty[sid] = got.get("tty")
        agent.stopped_how[sid] = got.get("process")  # 이어 띄울 때 옛 탭(띄움 스크립트가 없는 탭 — 들인 손 탭 등)을 볼 길
    down, seen = rest.until_state(agent, sid, lambda s: s["claude"]["state"] == "absent", tuning.seconds(STOP_WAIT))
    if not down:
        raise Stop("내리라고 한 뒤 %g초 안에 absent 가 되지 않았다(마지막 상태 %s)"
                   % (tuning.seconds(STOP_WAIT), seen["state"]))
    return closed


def stop_if_live(agent, sid):
    """그 세션의 Claude 가 떠 있으면 SIGTERM(확인하지 않는다 — 띄우기를 되돌릴 때)."""
    meta = agent.home("meta", "--id", sid)
    if meta["running"]:
        agent.thread("stop", "--pid", str(meta["pid"]))


def end_watch(agent):
    """살핌 프로세스를 곱게 내린다(SIGTERM, CANCEL_WAIT 안에 끝나길 기다림)·기록을 지운다 — stop·discard·remove, 갈아 태우기(up.renew).
    다른 기기의 것은 그 기기에서(agent-home watch end — 그때 그 프로세스일 때만 SIGTERM). (내린 pid 또는 None, CANCEL_WAIT 안에
    끝났는가) — 끝나지 않았어도 기록은 지운다(다음 살핌에 기록이 제 것이 아님을 보고 끝난다). 늦게 끝나는 살핌의 한 번 보기가 그
    사이 기다림을 걸 수 있어, 갈아 태우는 쪽(up.renew)은 끝나지 않았으면 멈춘다."""
    got = agent.home("watch", "get")
    if not got["found"]:
        return None, True
    pid = got["pid"]
    ended = True
    if not agent.local:
        if got["alive"]:
            agent.home("watch", "end")
            end = time.time() + tuning.seconds(rest.CANCEL_WAIT)
            while agent.home("watch", "get")["alive"] and time.time() < end:
                time.sleep(tuning.seconds(rest.CHECK))
            ended = not agent.home("watch", "get")["alive"]
        agent.home("watch", "remove", "--pid", str(pid))
        return pid, ended
    if got["alive"] and pid != os.getpid():
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
        end = time.time() + tuning.seconds(rest.CANCEL_WAIT)
        while rest.alive(pid) and time.time() < end:
            time.sleep(tuning.seconds(rest.CHECK))
        ended = not rest.alive(pid)
    agent.home("watch", "remove", "--pid", str(pid))  # 끝나지 않았어도 — 다음 살핌에 기록이 제 것이 아님을 보고 끝난다
    return pid, ended


def leave_down(agent, sid):
    """remove 가 내린 뒤 닫지 못했을 때 한 가지 상태로 맞춘다 — 내려간 채 남김: Claude·탭·살핌 모두 내림, 작업 경로·홈은 그대로.
    Claude 는 이미 내려갔다 — 띄움 스크립트를 끝내고 탭을 닫고(stop 과 같은 길) 살핌 프로세스를 내린다. 못 한 것의 알림 목록."""
    left = []
    try:
        closed = stop_now(agent, sid, close_tab=True)
        left += closed["notices"]
    except Stop as stop:
        left.append("탭을 닫지 못했다 — %s" % packages.one_line(stop))
    try:
        end_watch(agent)
    except Stop as stop:
        left.append("살핌 프로세스를 내리지 못했다 — %s" % packages.one_line(stop))
    return left
