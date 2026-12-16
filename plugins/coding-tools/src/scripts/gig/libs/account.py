"""긱에 줄 계정 — 긱은 그것을 띄우는 세션(마더 세션)의 계정을 따라간다.

차례: ① 이 프로세스의 환경 CLAUDE_CODE_OAUTH_TOKEN ② 마더 세션 Claude 프로세스의 환경 ③ 없음(홈의 로그인에 맡김).
Claude 는 자기가 띄우는 도구 셸(Bash)의 자식에게 이 값을 넘기지 않으므로 ②가 필요하다.

마더 세션 찾기: 부모 프로세스(ppid)를 거슬러 올라가며 처음 만나는 claude 프로세스(명령 줄의 첫 낱말, 또는 인터프리터로 돈
스크립트의 이름이 claude). 그 프로세스의 환경에서 CLAUDE_CONFIG_DIR(없으면 ~/.claude)가 이 명령이 보는 홈과 같을 때만
마더 세션으로 본다(다르면 'other-home'). 환경 읽기는 같은 사용자의 프로세스만 — 리눅스 /proc/<pid>/environ, 그 밖 `ps eww`.

토큰 값은 메모리에서만 다룬다 — 어떤 출력·기록·오류 글에도 싣지 않는다. 밖으로 내는 것은 지문(sha256 앞 12자)뿐이다.

홈의 로그인(값은 읽지 않고 있는지만): `<홈>/.credentials.json` 이 있으면 yes. macOS 는 키체인 항목
'Claude Code-credentials'(기본 홈 ~/.claude) 또는 'Claude Code-credentials-<홈 경로 sha256 앞 8자>' 가 있으면 yes,
`security` 가 '없음'(종료 44)이면 no, 그 밖의 오류는 unknown. 키체인이 없는 기기는 파일이 없으면 no.
"""
import hashlib
import os
import re
import shutil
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


def home_login(home):
    if os.path.isfile(os.path.join(home, ".credentials.json")):
        return "yes"
    if shutil.which("security") is None:
        return "no"
    if _same(home, os.path.join(os.path.expanduser("~"), ".claude")):
        services = [KEYCHAIN]
    else:  # 키체인 이름은 CLAUDE_CONFIG_DIR 글자 그대로의 해시 — 준 꼴과 실제 경로 둘 다 본다
        forms = [home, os.path.realpath(home), os.environ.get(HOME_ENV) or ""]
        services = ["%s-%s" % (KEYCHAIN, hashlib.sha256(f.encode("utf-8")).hexdigest()[:8])
                    for f in forms if f and _same(f, home)]
    answer = "no"
    for service in dict.fromkeys(services):
        done = subprocess.run(["security", "find-generic-password", "-s", service], stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL)
        if done.returncode == 0:
            return "yes"
        if done.returncode != 44:
            answer = "unknown"
    return answer


def given(token, source):
    """부르는 쪽이 표준 입력으로 건넨 토큰(다른 기기에서 띄울 때 — 그 기기에는 마더 세션이 없다). (토큰, 보고) — resolve 와 같은 꼴.
    source: 그 토큰을 부르는 쪽이 어디서 읽었나(env·mother). 값은 메모리에서만."""
    if source not in ("env", "mother"):
        source = "mother"
    report = {"source": source, "fingerprint": fingerprint(token), "mother": {"pid": None, "state": "given"},
              "mother_fingerprint": fingerprint(token) if source == "mother" else None, "home_login": None}
    return token, report


def resolve(home):
    """(토큰 또는 None, 보고). 보고: {"source": env|mother|none, "fingerprint", "mother", "home_login"} — 값은 없다."""
    own = os.environ.get(TOKEN_ENV) or None
    info, found = mother(home)
    if own:
        token, source = own, "env"
    elif found:
        token, source = found, "mother"
    else:
        token, source = None, "none"
    report = {"source": source, "fingerprint": fingerprint(token), "mother": info,
              "mother_fingerprint": fingerprint(found), "home_login": home_login(home) if token is None else None}
    return token, report
