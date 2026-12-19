"""흐름이 직접 돌린 검증(설정 verify.run)의 기록을 읽어 상태를 가린다 — 꼴의 정본은 규칙 파일(coding-job.json)의 verify.

기록을 쓰는 것은 흐름이 떼어 띄운 러너(coding-job 의 libs/verify_runner.py)다. 이 판정은 이 플러그인의 공용 자리 한 벌 —
coding-job(check·pass·status)과 guard(turns·리드 턴 끝 훅)가 같이 쓴다(패키지를 모른다). 규칙 파일이 적은 자리·칸만 읽는다.
상태: none(기록 없음)·running(끝 없음, pid 가 살아 있고 그 실행 줄에 기록 자리 경로가 있음)·passed(끝, 종료 0)·
failed(끝, 종료 0 아님)·dead(끝 없는데 러너가 없음 — 재부팅·강제 종료, 또는 읽을 수 없는 기록).
막 띄운 기록(check 가 써 두고 러너가 아직 pid 를 적지 않음 — 다른 기기면 ssh 왕복만큼)은 started 에서 조절 값
CODING_TOOLS_CODING_JOB_VERIFY_START_SECONDS 안이면 running 으로 본다(헛 dead). 러너 실행 줄은 기록 자리의 실제 경로로도 견준다
(묻는 쪽이 링크 낀 경로로 물어도).
판정은 종료 코드만 본다. 로그는 읽지 않는다.
"""
import json
import os
import re
import subprocess
import time

from libs import tuning
from libs.errors import Stop
from libs.git import git

TREE = re.compile(r"^[0-9a-f]{40,64}$")


def folder(rules, lead_worktree, tree):
    return os.path.join(lead_worktree, rules["verify"]["record"].replace("{tree}", tree))


def runner_alive(pid, where):
    """pid 가 살아 있고 그 프로세스의 실행 줄에 기록 자리 경로(where)가 들어 있는가 — pid 가 다른 프로세스로 재사용된 것을 거른다."""
    try:
        pid = int(pid)
        os.kill(pid, 0)
    except (TypeError, ValueError, OSError):
        return False
    done = subprocess.run(["ps", "-ww", "-p", str(pid), "-o", "command="], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, universal_newlines=True)
    return done.returncode == 0 and (where in done.stdout or os.path.realpath(where) in done.stdout)


START = "CODING_TOOLS_CODING_JOB_VERIFY_START_SECONDS"


def starting(data):
    """러너가 아직 pid 를 적지 않았고 띄운 지 조절 값 START 안인가 — check 가 기록을 써 둔 뒤 러너가 뜨기 전의 틈."""
    started = data.get("started")
    return (not data.get("pid") and isinstance(started, (int, float))
            and time.time() - started < tuning.seconds(START))


def _read(path):
    """기록 한 벌(객체), 읽을 수 없으면 None."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _ended(data):
    return data.get("ended") is not None and isinstance(data.get("exit_code"), int)


def state(rules, lead_worktree, tree):
    where = folder(rules, lead_worktree, tree)
    conf = rules["verify"]
    out = {"state": "none", "tree": tree, "folder": where, "log": os.path.join(where, conf["log"]), "pid": None,
           "exit_code": None, "started": None, "ended": None, "minutes": None, "seconds": None, "flow": None,
           "commit": None}
    path = os.path.join(where, conf["state"])
    if not os.path.exists(path):
        return out
    data = _read(path)
    if data is None:
        out["state"] = "dead"
        return out
    if not _ended(data) and not (runner_alive(data.get("pid"), where) or starting(data)):
        # 읽은 뒤 러너가 끝을 적고 나갔을 수 있다 — 러너가 없다고 본 뒤 한 번 더 읽어 끝이 없을 때만 dead
        data = _read(path)
        if data is None:
            out["state"] = "dead"
            return out
        alive = False
    else:
        alive = True
    for key in ("pid", "exit_code", "started", "ended", "flow", "commit"):
        out[key] = data.get(key)
    out["log"] = data.get("log") or out["log"]
    started = data.get("started")
    ended = data.get("ended")
    if isinstance(started, (int, float)):
        out["seconds"] = int((ended if isinstance(ended, (int, float)) else time.time()) - started)
        out["minutes"] = out["seconds"] // 60
    if _ended(data):
        out["state"] = "passed" if data["exit_code"] == 0 else "failed"
    elif alive:
        out["state"] = "running"
    else:
        out["state"] = "dead"
    return out


def check_tree(rules, worktree, sha):
    """check 커밋 본문에서 그 check 가 맡긴 코드 트리(규칙 verify.tree_line). 없으면 None."""
    done = git(worktree, "log", "-1", "--format=%B", sha)
    if done.returncode != 0:
        return None
    m = re.search(rules["verify"]["tree_line"], done.stdout, re.M)
    return m.group("tree") if m else None


def state_at(rules, worktree, tree):
    """리드 작업 경로(worktree — 그 안 어디든) 기준의 검증 상태. tree 가 git 트리 id 꼴이 아니거나 git 작업 경로가 아니면 멈춘다
    (옛 guard verify-state 명령의 판정 그대로)."""
    if not isinstance(tree, str) or not TREE.match(tree):
        raise Stop("--tree 는 git 트리 id(16진수 40~64자)다: %r" % (tree,))
    done = git(worktree, "rev-parse", "--show-toplevel")
    if done.returncode != 0:
        raise Stop("git 작업 경로가 아니다: %s" % worktree)
    return state(rules, os.path.realpath(done.stdout.strip()), tree)
