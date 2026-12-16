"""리드 쪽에서 본 마더 세션(이 프로세스의 조상 가운데 처음 만나는 claude 프로세스, 같은 홈)의 지금 토큰 지문.
긱 기록의 지문과 견줘 "긱이 옛 토큰으로 돈다"를 리드 차례로 본다. gig 패키지의 찾기(libs/account.py)와 같은 약속을
이 패키지 안에 따로 둔다(패키지끼리 코드를 나눠 쓰지 않는다). 토큰 값은 메모리에서만 — 지문만 낸다.
"""
import hashlib
import os
import re
import subprocess

TOKEN_ENV = "CLAUDE_CODE_OAUTH_TOKEN"
HOME_ENV = "CLAUDE_CONFIG_DIR"
KEYCHAIN = "Claude Code-credentials"
MAX_DEPTH = 40


def fingerprint(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()[:12] if token else None


def _parent_and_command(pid):
    done = subprocess.run(["ps", "-ww", "-o", "ppid=", "-o", "command=", "-p", str(pid)], stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, universal_newlines=True)
    line = done.stdout.strip()
    if done.returncode != 0 or not line:
        return None, ""
    ppid, _, command = line.partition(" ")
    try:
        return int(ppid), command.strip()
    except ValueError:
        return None, ""


def is_claude(command):
    words = command.split()
    if not words:
        return False
    if os.path.basename(words[0]) == "claude":
        return True
    return (len(words) > 1 and re.match(r"^(python|node|bun|sh|bash)", os.path.basename(words[0]), re.I) is not None
            and os.path.basename(words[1]) == "claude")


def _environ(pid, command):
    """그 프로세스의 환경 {이름: 값} — 이 모듈이 쓰는 두 이름만. 못 읽으면 None."""
    want = (TOKEN_ENV, HOME_ENV)
    proc = "/proc/%d/environ" % pid
    if os.path.exists(proc):
        try:
            with open(proc, "rb") as f:
                raw = f.read().decode("utf-8", "replace")
        except OSError:
            return None
        out = {}
        for item in raw.split("\0"):
            key, sep, value = item.partition("=")
            if sep and key in want:
                out[key] = value
        return out
    done = subprocess.run(["ps", "eww", "-o", "command=", "-p", str(pid)], stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, universal_newlines=True)
    text = done.stdout.rstrip("\n")
    if done.returncode != 0 or not text:
        return None
    if command and text.startswith(command):
        text = text[len(command):]
    out = {}
    for key in want:
        found = re.search(r"(?:^|\s)%s=(.*?)(?=\s[A-Za-z_][A-Za-z0-9_]*=|$)" % key, text)
        if found:
            out[key] = found.group(1)
    del text
    return out


def _same(a, b):
    return os.path.realpath(os.path.expanduser(a)) == os.path.realpath(os.path.expanduser(b))


def mother(home):
    """(정보, 토큰 또는 None). 정보: {"pid", "state": found|none|other-home|unread}."""
    pid = os.getppid()
    for _ in range(MAX_DEPTH):
        if pid is None or pid <= 1:
            break
        ppid, command = _parent_and_command(pid)
        if is_claude(command):
            env = _environ(pid, command)
            if env is None:
                return {"pid": pid, "state": "unread"}, None
            their_home = env.get(HOME_ENV) or os.path.join(os.path.expanduser("~"), ".claude")
            if not _same(their_home, home):
                return {"pid": pid, "state": "other-home"}, None
            return {"pid": pid, "state": "found"}, env.get(TOKEN_ENV) or None
        pid = ppid
    return {"pid": None, "state": "none"}, None


def current_fingerprint(home):
    """마더 세션의 지금 토큰 지문 — 이 프로세스의 환경이 먼저(긱 띄우기와 같은 차례). 못 찾으면 None."""
    own = os.environ.get(TOKEN_ENV) or None
    if own:
        return fingerprint(own)
    _, found = mother(home)
    return fingerprint(found)
