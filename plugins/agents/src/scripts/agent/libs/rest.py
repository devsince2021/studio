"""기다리기 — 쉴 때까지 기다린다. "내렸다 다시 띄우기" 길의 첫 걸음(조합은 flow — rotate·restart·stop·remove·move).

쉼의 판정은 상태 표 한 자리(agent-home 의 status-map — Claude 상태 idle, 등록 status shell 도 idle)뿐이고 여기는 그 값을 본다:
Claude 상태가 idle 이나 absent 가 되면 기다림이 끝난다. 세션 밖에서 기다리는 프로세스(기다림 스크립트 waiter.py)를 떼어 띄우고
(spawn — stopping 표시를 그 pid 로 남길 때까지), 취소하고(cancel — SIGTERM), 기다림 결과 기록을 결과 칸으로 옮긴다(result_row).

하지 않는 것: 내리기(down)·띄우기(up)·인계(handoff)·판정(look — 걸려 있는 기다림인가는 look.pending).
"""
import json
import os
import signal
import subprocess
import sys
import time

from agent.libs import packages
from libs import tuning
from libs.errors import Stop

POLL = "AGENTS_AGENT_POLL_SECONDS"  # 기다림 스크립트가 Claude 의 상태를 보는 간격
CHECK = "AGENTS_AGENT_CHECK_SECONDS"  # 확인할 때 상태를 다시 보는 간격
MARK_WAIT = "AGENTS_AGENT_MARK_WAIT_SECONDS"  # 떼어 낸 기다림 스크립트(·살핌 프로세스)가 표시·기록을 남기기까지
CANCEL_WAIT = "AGENTS_AGENT_CANCEL_WAIT_SECONDS"  # 취소한 기다림 스크립트(·내린 살핌 프로세스)가 끝나기까지
LOCAL = ["sh", "-c"]  # 부른 기기(이 프로세스·기다림 스크립트·살핌이 도는 곳)의 실행 앞머리
REST = ("absent", "idle")  # 기다림이 끝나는 Claude 상태 — 쉼, 또는 이미 내려감
WAITER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "waiter.py")


def until_rest(agent, sid, cancelled=None):
    """그 세션의 Claude 가 쉬거나(idle) 내려갈(absent) 때까지 POLL 마다 본다 — 끝없이. 그때의 Claude 상태.
    cancelled()(있으면)가 참이 되면 None — 보기 전에 먼저 묻는다."""
    while not (cancelled and cancelled()):
        claude = agent.state(sid)["claude"]["state"]
        if claude in REST:
            return claude
        time.sleep(tuning.seconds(POLL))
    return None


def until_state(agent, sid, good, seconds):
    """state get --id 가 good 을 만족할 때까지(최대 seconds, CHECK 마다). (만족했는가, 마지막 결과)."""
    end = time.time() + seconds
    while True:
        seen = agent.state(sid)
        if good(seen):
            return True, seen
        if time.time() >= end:
            return False, seen
        time.sleep(tuning.seconds(CHECK))


def spawn(agent, sid, then, token_name=None):
    """기다림 스크립트를 떼어 내(새 세션, 부른 기기) 띄우고, stopping 표시를 남길 때까지 기다린다. 그 전에 끝났으면 그 결과."""
    job = {"name": agent.name, "machine": agent.machine, "sid": sid, "then": then, "token": token_name}
    packages.unsettled()  # 떼어 낸 기다림이 홈을 치울 수 있다 — 이 뒤로는 읽은 것을 다시 쓰지 않는다
    proc = subprocess.Popen([sys.executable, WAITER, json.dumps(job)], stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
                            close_fds=True)
    end = time.time() + tuning.seconds(MARK_WAIT)
    while time.time() < end:
        if proc.poll() is not None:
            return {"name": agent.name, "session_id": sid, "then": then, "waiter_pid": proc.pid,
                    "waiting": False, "result": result_row(agent.home("result", "get", "--id", sid))}
        ours = agent.state(sid).get("ours") or {}
        if ours.get("state") == "stopping" and ours.get("pid") == proc.pid:
            return {"name": agent.name, "session_id": sid, "then": then, "waiter_pid": proc.pid,
                    "waiting": True}
        time.sleep(tuning.seconds(CHECK))
    raise Stop("기다림 스크립트(pid %d)가 %g초 안에 stopping 표시를 남기지 않았다"
               % (proc.pid, tuning.seconds(MARK_WAIT)))


def cancel(agent, sid, ours):
    """떼어 낸 기다림을 취소한다(SIGTERM). 기다림 스크립트가 표시를 지우고 cancelled 를 적는다."""
    pid = ours["pid"]
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        pass
    end = time.time() + tuning.seconds(CANCEL_WAIT)
    while alive(pid) and time.time() < end:
        time.sleep(tuning.seconds(CHECK))
    if alive(pid):
        raise Stop("기다림 스크립트(pid %d)가 %g초 안에 끝나지 않았다 — 이미 내리는 중일 수 있다"
                   % (pid, tuning.seconds(CANCEL_WAIT)))
    got = agent.home("result", "get", "--id", sid)
    return {"name": agent.name, "session_id": sid, "cancelled": True, "waiter_pid": pid, "result": result_row(got)}


def alive(pid):
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def result_row(got):
    """agent-home result get → 결과 칸 {what, outcome, detail, written_at(, handoff)} 또는 None."""
    if not got.get("found"):
        return None
    out = {key: got.get(key) for key in ("what", "outcome", "detail", "written_at")}
    if got.get("handoff") is not None:  # rotate 기다림이 적은 교대 직전 인계 걸음의 결과
        out["handoff"] = got["handoff"]
    return out
