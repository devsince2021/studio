"""홈의 Claude 등록 파일(<홈>/sessions/<pid>.json)로 긱을 찾는다 — 이름(--name)과 작업 경로(cwd)가 같은 살아 있는 것.
읽기만 한다. 신호는 SIGTERM 하나뿐(강제 종료 신호 없음)."""
import glob
import json
import os
import signal
import subprocess
import time

from libs import tuning

STATES = {"idle": "idle", "busy": "busy", "shell": "busy", "waiting": "waiting"}


def alive(pid):
    try:
        os.kill(pid, 0)
    except (OSError, TypeError, ValueError):
        return False
    done = subprocess.run(["ps", "-ww", "-o", "stat=,command=", "-p", str(pid)], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, universal_newlines=True)
    text = done.stdout.strip()
    return done.returncode == 0 and bool(text) and not text.startswith("Z") and "claude" in text


def _entries(home):
    for path in sorted(glob.glob(os.path.join(home, "sessions", "*.json"))):
        try:
            with open(path, encoding="utf-8") as f:
                entry = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(entry, dict):
            yield entry


def named(home, name):
    """이름이 같은 살아 있는 등록 모두(자리 상관없이) — [{pid, cwd, status}]."""
    return [{"pid": e.get("pid"), "cwd": e.get("cwd"), "status": e.get("status"), "socket": e.get("messagingSocketPath")}
            for e in _entries(home) if e.get("name") == name and alive(e.get("pid"))]


def under(home, root):
    """그 자리(하위 폴더 포함)에서 살아 있는 등록 모두 — [{pid, name, cwd, socket}]."""
    want = os.path.realpath(root)
    out = []
    for e in _entries(home):
        cwd = os.path.realpath(e.get("cwd") or "/")
        if (cwd == want or cwd.startswith(want.rstrip(os.sep) + os.sep)) and alive(e.get("pid")):
            out.append({"pid": e.get("pid"), "name": e.get("name"), "cwd": e.get("cwd"),
                        "socket": e.get("messagingSocketPath")})
    return out


def live_in(home, worktree):
    """그 작업 경로(cwd)에서 살아 있는 등록 모두."""
    want = os.path.realpath(worktree)
    out = []
    for path in sorted(glob.glob(os.path.join(home, "sessions", "*.json"))):
        try:
            with open(path, encoding="utf-8") as f:
                entry = json.load(f)
        except (OSError, ValueError):
            continue
        if not isinstance(entry, dict) or os.path.realpath(entry.get("cwd") or "/") != want:
            continue
        if alive(entry.get("pid")):
            out.append(entry)
    return out


def find(home, worktree, name):
    """이름이 같은 살아 있는 등록 하나 또는 None."""
    for entry in live_in(home, worktree):
        if entry.get("name") == name:
            return entry
    return None


def show(home, worktree, name):
    entry = find(home, worktree, name)
    if entry is None:
        return {"name": name, "state": "absent", "pid": None, "session_id": None, "raw": None, "since": None,
                "socket": None}
    raw = entry.get("status")
    return {"name": name, "state": STATES.get(raw, "unknown"), "pid": entry.get("pid"),
            "session_id": entry.get("sessionId"), "raw": raw, "since": entry.get("statusUpdatedAt"),
            "socket": entry.get("messagingSocketPath")}


def wait_for(home, worktree, name, seconds):
    deadline = time.time() + seconds
    while True:
        found = show(home, worktree, name)
        if found["state"] != "absent" or time.time() >= deadline:
            return found
        time.sleep(tuning.seconds("CODING_TOOLS_GIG_POLL_SECONDS"))


def stop(pid, seconds=30):
    if not alive(pid):
        return {"pid": pid, "process": "already-gone"}
    os.kill(pid, signal.SIGTERM)
    deadline = time.time() + seconds
    while time.time() < deadline:
        if not alive(pid):
            return {"pid": pid, "process": "ended"}
        time.sleep(tuning.seconds("CODING_TOOLS_GIG_POLL_SECONDS"))
    return {"pid": pid, "process": "alive"}
