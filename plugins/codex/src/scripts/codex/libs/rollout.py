"""Codex 대화 기록(rollout) — 세션 id 로 파일을 찾고, 끝부분 사건으로 대략 상태(일함·쉼·모름)를 본다. 읽기만 한다.

자리: <Codex 홈>/sessions/YYYY/MM/DD/rollout-<시각>-<세션 id>.jsonl (Codex 홈 = 등록의 codex_home, 없으면 ~/.codex —
부모 세션의 환경이 아니라 하위 Codex 가 도는 자리라서 등록에 적힌 것을 쓴다).
줄 꼴: {"timestamp", "type": "event_msg", "payload": {"type": "task_started" | "task_complete" | "turn_aborted" | …}}.
마지막 task_started 가 마지막 끝(task_complete·turn_aborted)보다 뒤면 일함, 아니면 쉼, 둘 다 못 찾으면 모름.
"""
import datetime
import glob
import json
import os

TAIL_BYTES = 512 * 1024
STARTS = ("task_started",)
ENDS = ("task_complete", "turn_aborted")


def home(codex_home=None):
    return codex_home or os.path.join(os.path.expanduser("~"), ".codex")


def find(session, codex_home=None):
    """그 세션의 대화 기록 파일(여럿이면 가장 늦게 바뀐 것) 또는 None. session 은 영문·숫자·하이픈만(부르는 쪽이 본다)."""
    found = glob.glob(os.path.join(home(codex_home), "sessions", "*", "*", "*", "rollout-*%s.jsonl" % session))
    if not found:
        return None
    return max(found, key=lambda p: os.path.getmtime(p))


def _tail_lines(path):
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        size = f.tell()
        f.seek(max(0, size - TAIL_BYTES))
        data = f.read()
    lines = data.decode("utf-8", "replace").splitlines()
    return lines[1:] if size > TAIL_BYTES else lines  # 잘린 첫 줄은 버린다


def state(path, now=None):
    """{"state", "last_event", "last_event_at", "modified_at", "idle_seconds"}. path 가 None 이면 모름."""
    if path is None:
        return {"state": "모름", "last_event": None, "last_event_at": None, "modified_at": None, "idle_seconds": None}
    now = now or datetime.datetime.now(datetime.timezone.utc)
    try:
        mtime = os.path.getmtime(path)
        lines = _tail_lines(path)
    except OSError:
        return {"state": "모름", "last_event": None, "last_event_at": None, "modified_at": None, "idle_seconds": None}
    modified = datetime.datetime.fromtimestamp(mtime, datetime.timezone.utc)
    kind, at = None, None
    for line in reversed(lines):
        try:
            row = json.loads(line)
        except ValueError:
            continue
        payload = row.get("payload") if isinstance(row, dict) else None
        if row.get("type") != "event_msg" or not isinstance(payload, dict):
            continue
        if payload.get("type") in STARTS + ENDS:
            kind, at = payload.get("type"), row.get("timestamp")
            break
    word = "모름" if kind is None else "일함" if kind in STARTS else "쉼"
    return {"state": word, "last_event": kind, "last_event_at": at,
            "modified_at": modified.replace(microsecond=0).isoformat(),
            "idle_seconds": max(0, int((now - modified).total_seconds()))}
