"""Orca 터미널 — 탭·워크트리 목록 읽기·탭에 글 넣기·새 탭 열기. orca CLI 를 하위 프로세스로 부르고 --json 결과를 읽는다.

orca 자리: 환경 변수 CODEX_CODEX_ORCA(시험이 가짜로 바꾼다) → PATH 의 orca → 앱 안 자리(비대화 셸 PATH 에 없을 수 있다).
글 넣기는 키 입력 표지 ORCA_KEYS=1 을 환경에 얹어 부른다 — 소켓이 없는 상대(Codex)에게 키로 넣는다는 모든 세션 명령 규칙의 표지 꼴
(그 규칙은 Bash 명령 글만 보므로 이 하위 프로세스는 막지 않는다 — 꼴을 맞춰 둔다).
"""
import json
import os
import shutil
import subprocess

from codex.libs.errors import Stop

ENV_BIN = "CODEX_CODEX_ORCA"
APP_BIN = "/Applications/Orca.app/Contents/Resources/bin/orca"
WAIT_SUBMIT = "10"  # 글+엔터를 넣은 뒤 Codex 가 받아 턴을 시작했는지 지켜보는 초(넘으면 받음 영수증만 — 다시 보내지 않는다)
WORKTREE_LIMIT = "10000"  # 기본 상한에 잘려 있는 자리를 없다고 보지 않게
TIMEOUT = 60
GONE = "terminal_handle_stale"


def binary():
    given = os.environ.get(ENV_BIN)
    if given:
        return given
    found = shutil.which("orca")
    if found:
        return found
    if os.path.isfile(APP_BIN):
        return APP_BIN
    raise Stop("orca 를 찾지 못했다(%s 없음, PATH 에 없음, %s 없음)" % (ENV_BIN, APP_BIN))


def _run(args):
    """orca <args> --json → result. 실패면 (code, 글)로 Failed."""
    env = dict(os.environ, ORCA_KEYS="1")
    try:
        done = subprocess.run([binary()] + list(args) + ["--json"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              stdin=subprocess.DEVNULL, universal_newlines=True, timeout=TIMEOUT, env=env)
    except subprocess.TimeoutExpired:
        raise Failed("timeout", "orca %s 가 %d초 안에 끝나지 않았다" % (" ".join(args[:2]), TIMEOUT))
    except OSError as error:
        raise Failed("run", "orca 를 부르지 못했다: %s" % (error.strerror or type(error).__name__))
    try:
        data = json.loads(done.stdout or "")
    except ValueError:
        data = None
    if not isinstance(data, dict):
        tail = (done.stderr or done.stdout or "").strip().splitlines()[-1:] or [""]
        raise Failed("output", "orca %s 의 결과를 읽지 못했다(종료 %d): %s" % (" ".join(args[:2]), done.returncode, tail[0]))
    if data.get("ok") is False or done.returncode != 0:
        error = data.get("error") if isinstance(data.get("error"), dict) else {}
        raise Failed(error.get("code") or "error", error.get("message") or "orca %s 실패(종료 %d)" % (" ".join(args[:2]), done.returncode))
    return data.get("result") if isinstance(data.get("result"), dict) else {}


class Failed(Stop):
    def __init__(self, code, message):
        Stop.__init__(self, message)
        self.code = code


def terminals():
    """지금 Orca 의 터미널 줄들 — 손잡이·자리·제목·붙음·agentIdentity."""
    rows = _run(["terminal", "list"]).get("terminals")
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def worktrees():
    """사이드바에 보이는 자리(Orca 워크트리 경로)들 — 여기 없는 자리에 연 탭은 돌아도 화면에 보이지 않는다."""
    rows = _run(["worktree", "list", "--limit", WORKTREE_LIMIT]).get("worktrees")
    return [r["path"] for r in rows if isinstance(r, dict) and r.get("path")] if isinstance(rows, list) else []


def find(rows, handle):
    for row in rows:
        if row.get("handle") == handle:
            return row
    return None


def send(handle, text, watch=True):
    """탭에 글을 넣고 엔터 — orca 의 글+엔터 한 번(에이전트 입력칸이면 붙여 넣기와 제출을 orca 가 가른다).
    watch 면 제출·턴 시작을 WAIT_SUBMIT 초 지켜본다(셸에 명령을 넣을 때는 지켜볼 것이 없어 끈다)."""
    args = ["terminal", "send", "--terminal", handle, "--text", text, "--enter"]
    return _run(args + (["--wait-submit", WAIT_SUBMIT] if watch else []))


def create(folder, title, command):
    """folder(Orca 가 아는 작업 경로)에 새 탭을 열고 command 를 돌린다 → 새 손잡이."""
    result = _run(["terminal", "create", "--worktree", "path:%s" % folder, "--title", title, "--command", command])
    terminal = result.get("terminal") if isinstance(result.get("terminal"), dict) else {}
    handle = terminal.get("handle")
    if not handle:
        raise Stop("orca terminal create 결과에 손잡이가 없다")
    return handle
