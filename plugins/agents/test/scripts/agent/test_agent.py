"""agent 시험 — 아래 패키지는 진짜를 부르고, 기기·프로젝트·토큰·사용률 설정은 시험용 파일로, orca 와 claude 는 가짜로 둔다.

가짜 orca 는 탭 대신 --command 의 한 줄을 닻(--worktree path:) 폴더에서 뒤로 돌리고(그래서 진짜 띄움 스크립트가 돈다),
Orca 처럼 보이는 워크트리(bin/visible)만 worktree list 에 올리고, terminal list 에는 탭을 건 자리(worktreePath)를
그대로 낸다 — 보이지 않는 자리에 건 탭도 orphaned 는 아니다(진짜 Orca 와 같다). orphaned 는 bin/orphaned 에 적은 손잡이나
FAKE_ORPHAN_ALL 일 때. 가짜 claude 는 Claude Code 처럼
<홈>/sessions/<pid>.json 등록 파일과 받은 편지함 소켓을 두고 SIGTERM 을 받으면 끝난다(bin/nosocket 이 있으면 소켓을 등록에
적지 않는다 — 글을 받을 수 없는 꼴).
"""
import glob
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import uuid

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
SRC = os.path.join(PLUGIN_DIR, "src")
SCRIPTS = os.path.join(SRC, "scripts")  # import 길 — 공용 libs 와 패키지를 이름으로 찾는다
PACKAGE_DIR = os.path.join(SCRIPTS, "agent")
ENTRY = os.path.join(PACKAGE_DIR, "main.py")
WATCHER = os.path.join("scheduler", "main.py")  # 살핌 프로세스의 명령 줄에 드는 자리(돌리는 틀 scheduler — 옛 agent/libs/watch.py)
sys.path.insert(0, SCRIPTS)
from libs import tuning  # noqa: E402

# 시험은 플러그인의 .env.test(이 패키지와 진짜로 부르는 아래 패키지 worker-thread 의 열쇠가 다 든다)를 그 파일에서 읽어
# 환경 변수로 넣는다 — 운영 값(.env.production)을 이기고, 띄움 스크립트·기다림 스크립트에도 물려진다.
os.environ.update(tuning.parse(os.path.join(SRC, ".env.test")))

GIT_ENV = {
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
}
TOKENS = {"t1": "sk-ant-oatXX-" + "FAKEONE" * 5, "t2": "sk-ant-oatXX-" + "FAKETWO" * 5}
SID_FORM = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")

FAKE_ORCA = r"""#!/usr/bin/env python3
import json, os, subprocess, sys
d = os.path.dirname(os.path.abspath(__file__))
args = sys.argv[1:]
with open(os.path.join(d, "orca.argv"), "a") as f:
    f.write("".join(a + "\0" for a in args) + "\n")
def lines(name):
    try:
        with open(os.path.join(d, name)) as f:
            return [l for l in f.read().splitlines() if l]
    except OSError:
        return []
def opt(name):
    return args[args.index(name) + 1] if name in args else None
visible = lines("visible")
two = " ".join(args[:2])
if two == "worktree list":
    print(json.dumps({"ok": True, "result": {"worktrees": [{"path": p} for p in visible], "truncated": False}}))
elif two == "worktree create":  # 진짜 Orca 처럼 새 가지(<접두>/<이름>)로 Orca 자리에 워크트리를 만든다
    if lines("worktree_fail"):
        sys.stderr.write("create boom\n")
        sys.exit(1)
    root, name = opt("--repo")[len("path:"):], opt("--name")
    path = os.path.join(d, "orca-workspaces", os.path.basename(root), name)
    made = subprocess.run(["git", "-C", root, "worktree", "add", "-q", "-b", "t/" + name, path, opt("--base-branch")],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    if made.returncode:
        sys.stderr.write(made.stderr)
        sys.exit(1)
    with open(os.path.join(d, "visible"), "a") as f:
        f.write(path + "\n")
    print(json.dumps({"ok": True, "result": {"worktree": {"path": path, "branch": "refs/heads/t/" + name}}}))
elif two == "worktree rm":  # 진짜 Orca 처럼 워크트리를 치우고 꺼내 있던 가지도 지운다(여기서는 늘 — 가장 나쁜 꼴)
    path = opt("--worktree")[len("path:"):]
    common = subprocess.run(["git", "-C", path, "rev-parse", "--path-format=absolute", "--git-common-dir"],
                            stdout=subprocess.PIPE, universal_newlines=True).stdout.strip()
    root = os.path.dirname(common.rstrip("/"))
    head = subprocess.run(["git", "-C", path, "symbolic-ref", "-q", "--short", "HEAD"], stdout=subprocess.PIPE,
                          universal_newlines=True).stdout.strip()
    gone = subprocess.run(["git", "-C", root, "worktree", "remove", path], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, universal_newlines=True)
    if gone.returncode:
        sys.stderr.write(gone.stderr)
        sys.exit(1)
    if head:
        subprocess.run(["git", "-C", root, "branch", "-D", head], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    rest = [p for p in lines("visible") if p != path]
    with open(os.path.join(d, "visible"), "w") as f:
        f.write("".join(p + "\n" for p in rest))
    print(json.dumps({"ok": True, "result": {"removed": True}}))
elif two == "terminal create":
    path = opt("--worktree")[len("path:"):]
    handle = "term_%d" % len(lines("orca.argv"))
    with open(os.path.join(d, "tabs"), "a") as f:
        f.write("%s\t%s\n" % (handle, path))
    tab = subprocess.Popen(["sh", "-c", opt("--command")], cwd=path, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, start_new_session=True)
    with open(os.path.join(d, "pty." + handle), "w") as f:  # 탭의 프로세스 — 띄움 스크립트와 함께 끝난다
        f.write("%d\n" % tab.pid)
    print(json.dumps({"ok": True, "result": {"terminal": {"handle": handle}}}))
elif two == "terminal list":
    lost = set(lines("orphaned"))
    rows = []
    for row in lines("tabs"):
        handle, path = row.split("\t")
        orphan = handle in lost or bool(os.environ.get("FAKE_ORPHAN_ALL"))
        rows.append({"handle": handle, "orphaned": orphan, "worktreePath": None if orphan else path})
    print(json.dumps({"ok": True, "result": {"terminals": rows}}))
elif two == "repo show":  # repos 파일이 있을 때만 등록을 본다(없으면 늘 등록됨)
    if os.path.exists(os.path.join(d, "repos")) and (opt("--repo") or "")[len("path:"):] not in lines("repos"):
        print('{"ok":false,"error":{"code":"selector_not_found"}}')
        sys.exit(1)
    print('{"ok":true}')
elif two == "repo add":
    for name in ("repos", "visible"):
        with open(os.path.join(d, name), "a") as f:
            f.write(opt("--path") + "\n")
    print('{"ok":true}')
elif two == "repo set":
    print('{"ok":true}')
elif two == "terminal close":
    if lines("close_fail"):
        sys.stderr.write("close boom\n")
        sys.exit(1)
    # 진짜처럼 닫은 탭은 목록에서 빠진다
    handle = opt("--terminal")
    rest = [row for row in lines("tabs") if row.split("\t")[0] != handle]
    with open(os.path.join(d, "tabs"), "w") as f:
        f.write("".join(row + "\n" for row in rest))
    # 진짜 Orca 처럼: 탭의 프로세스가 이미 끝났으면 프로세스 쪽만 치우고 성공을 돌려주지만 탭은 남는다(ghosts)
    pids = lines("pty." + handle)
    stat = subprocess.run(["ps", "-o", "stat=", "-p", pids[0]], stdout=subprocess.PIPE,
                          universal_newlines=True).stdout.strip() if pids else ""
    if pids and (not stat or stat.startswith("Z")):
        with open(os.path.join(d, "ghosts"), "a") as f:
            f.write(handle + "\n")
        print(json.dumps({"ok": True, "result": {"close": {"handle": handle, "tabId": None, "ptyKilled": True}}}))
    else:
        print(json.dumps({"ok": True, "result": {"close": {"handle": handle, "tabId": "tab-x", "closeMode": "tab",
                                                           "ptyKilled": False}}}))
elif two == "terminal tty":  # 시험용 프리셋(tty 동작을 더한 것)만 부른다 — tty.<손잡이> 파일의 글, 없으면 빈 줄(이미 없음)
    path = os.path.join(d, "tty." + opt("--terminal"))
    print(open(path).read().strip() if os.path.exists(path) else "")
"""
# 가짜 ssh: 다른 기기를 흉내 — 마지막 낱말(셸 한 줄)을 이 기기에서 돌린다.
FAKE_SSH = r"""#!/bin/sh
for a; do last=$a; done
exec sh -c "$last"
"""

# 진짜 ssh 처럼 대상(user@host) 뒤의 낱말을 빈칸으로 이어 원격 셸 한 줄로 돌린다 — 기기의 bin(PATH 앞머리 낱말)까지 흉내.
FAKE_SSH_JOIN = r"""#!/bin/sh
while [ $# -gt 0 ]; do case $1 in *@*) shift; break;; esac; shift; done
exec sh -c "$*"
"""

FAKE_CLAUDE = r'''#!/usr/bin/env python3
import json, os, re, signal, socket, subprocess, sys, threading, time
bindir = os.path.dirname(os.path.abspath(__file__))
args = sys.argv[1:]
if args[:1] == ["plugin"]:
    with open(os.path.join(bindir, "plugin.seen"), "a") as f:
        f.write(" ".join(args) + "\n")
    fail = os.path.join(bindir, "plugin_fail")  # 이 글이 든 plugin 명령은 실패한다
    if os.path.exists(fail) and open(fail).read().strip() in " ".join(args):
        sys.stderr.write("plugin boom\n")
        sys.exit(1)
    if os.path.exists(os.path.join(bindir, "plugin_writes")):  # 진짜처럼 그 홈에 적는다(켰는지 보는 시험만)
        home = os.environ["CLAUDE_CONFIG_DIR"]
        if args[:2] == ["plugin", "install"]:
            path = os.path.join(home, "settings.json")
            value = json.load(open(path)) if os.path.exists(path) else {}
            value.setdefault("enabledPlugins", {})[args[2]] = True
        else:
            path = os.path.join(home, "plugins", "known_marketplaces.json")
            value = json.load(open(path)) if os.path.exists(path) else {}
            listing = os.path.join(args[3], ".claude-plugin", "marketplace.json")
            name = json.load(open(listing))["name"] if os.path.exists(listing) else args[3].split("/")[-1]
            value[name] = {"source": {"source": "directory", "path": args[3]}}
        os.makedirs(os.path.dirname(path), exist_ok=True)
        json.dump(value, open(path, "w"))
    sys.exit(0)
with open(os.path.join(bindir, "claude.seen"), "a") as f:
    f.write(json.dumps({"args": args, "home": os.environ.get("CLAUDE_CONFIG_DIR"), "cwd": os.getcwd(),
                        "token": os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"),
                        "reach": os.environ.get("STUDIO_REACH"), "agent": os.environ.get("STUDIO_AGENT"),
                        "send": os.environ.get("STUDIO_SEND"), "parent": os.environ.get("STUDIO_PARENT"),
                        "one": os.environ.get("AGENTS_TEST_ONE"),
                        "two": os.environ.get("CODING_TOOLS_TEST_TWO")}) + "\n")
sid = None
for flag in ("--session-id", "--resume"):
    if flag in args:
        sid = args[args.index(flag) + 1]
        said = args[args.index(flag) + 2:]  # 첫 지시
home = os.environ["CLAUDE_CONFIG_DIR"]
# 대화 기록은 진짜처럼 대화가 있을 때만(첫 지시·받은 글) <홈>/projects/<cwd 를 바꾼 이름>/<sid>.jsonl 에 생긴다
# (이름 = 영문·숫자 밖은 글자마다 - — 실제 홈의 폴더 이름들에서 확인한 규칙).
log = os.path.join(home, "projects", re.sub(r"[^A-Za-z0-9]", "-", os.getcwd()), "%s.jsonl" % sid)
def talk():
    os.makedirs(os.path.dirname(log), exist_ok=True)
    with open(log, "a") as f:
        f.write("{}\n")
def forgets():  # bin/forget 이 있으면 이어 띄우기가 대화를 못 찾는다 — 안에 적은 글이 있으면 cwd 에 그 글이 들 때만
    try:
        with open(os.path.join(bindir, "forget")) as f:
            only = f.read().strip()
    except OSError:
        return False
    return only in ("", "1") or only in os.getcwd()
if "--resume" in args and (not os.path.exists(log) or forgets()):
    sys.stderr.write("No conversation found with session ID: %s\n" % sid)
    sys.exit(1)
if said:
    talk()
pid = os.getpid()
start = " ".join(subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], stdout=subprocess.PIPE,
                                universal_newlines=True, env=dict(os.environ, LC_ALL="C", TZ="UTC")).stdout.split())
sock_path = os.path.join(bindir, "s%d" % pid)
server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
server.bind(sock_path)
server.listen(5)
def serve():
    while True:
        conn, _ = server.accept()
        data = b""
        while not data.endswith(b"\n"):
            part = conn.recv(4096)
            if not part:
                break
            data += part
        with open(os.path.join(bindir, "inbox.log"), "a") as f:
            f.write(data.decode("utf-8"))
        talk()
        turn()
        conn.sendall(b'{"ok":true}\n')
        conn.close()
threading.Thread(target=serve, daemon=True).start()
# 받은 글로 턴을 흉내 — bin/turn 이 있으면 글을 받을 때마다 그 초만큼 busy 로 적고(hang 이면 끝나지 않는다) 그 뒤 bin/status 로
# 돌아간다. bin/turn_delay 가 있으면 글을 받고 그 초 뒤에 턴이 돈다(받기 전 사이). 턴이 끝나기 전(받기 전 사이 포함)에
# SIGTERM 을 받으면 bin/turn.cut 에 세션 id 를 남긴다(턴이 끊겼다). 없으면 글을 받아도 상태는 그대로다.
turn_from = [0.0]
turn_until = [0.0]
def turn():
    value = read("turn")
    if value is not None:
        turn_from[0] = time.time() + float(read("turn_delay") or 0)
        turn_until[0] = float("inf") if value == "hang" else turn_from[0] + float(value)
reg = os.path.join(home, "sessions", "%d.json" % pid)
os.makedirs(os.path.dirname(reg), exist_ok=True)
def bye(*_):
    if os.path.exists(os.path.join(bindir, "term_snapshot")):  # SIGTERM 을 받은 때 제 세션 기록의 우리 표시(state 칸)를 남긴다
        try:
            with open(os.path.join(home, "records", "%s.json" % sid)) as f:
                mark = json.load(f).get("state")
        except (OSError, ValueError):
            mark = None
        with open(os.path.join(bindir, ".term.%d" % pid), "w") as f:
            f.write(json.dumps(mark) + "\n")
        os.rename(os.path.join(bindir, ".term.%d" % pid), os.path.join(bindir, "term.%d" % pid))
    if time.time() < turn_until[0]:
        with open(os.path.join(bindir, "turn.cut"), "a") as f:
            f.write(sid + "\n")
    if work[0] is not None and work[0].poll() is None:  # 도는 백그라운드 셸이 Claude 와 함께 죽는다(진짜의 Terminated: 15)
        work[0].kill()
        work[0].wait()
        with open(os.path.join(bindir, "work.cut"), "a") as f:
            f.write(sid + "\n")
    for path in (reg, reg + ".tmp"):  # 쓰는 도중에 SIGTERM 이 오면 임시 파일이 남는다 — 같이 치운다
        try:
            os.remove(path)
        except OSError:
            pass
    sys.exit(0)
signal.signal(signal.SIGTERM, bye)
def read(name, default=None):
    try:
        with open(os.path.join(bindir, name)) as f:
            return f.read().strip() or default
    except OSError:
        return default
began = int(time.time() * 1000)
seen, since = None, None
# 백그라운드 셸 흉내 — bin/work_shell 이 있으면 직계 자식으로 셸 스냅숏 표지가 든 셸 하나를 띄우고(진짜 Claude 의 run_in_background 꼴,
# 실측), bin/work_shell 을 지우면 그 셸이 스스로 끝난다. 띄우면 bin/work.pid 에 pid 를 적는다(있으면 다시 띄우지 않는다).
work = [None]
def keep_work():
    if work[0] is not None and work[0].poll() is not None:
        work[0] = None  # 끝났다 — 거둔다(좀비로 남지 않게)
    only = read("work_shell")  # 안에 적은 글이 cwd 에 드는 Claude 만(손 세션 boss 가 가로채지 않게)
    if work[0] is None and only is not None and only in os.getcwd() \
            and not os.path.exists(os.path.join(bindir, "work.pid")):  # 한 번만 — 다시 뜬 Claude 가 또 띄우지 않게
        snap = os.path.join(home, "shell-snapshots", "snapshot-zsh-t.sh")
        work[0] = subprocess.Popen(["sh", "-c", ": %s; eval 'long test'; while [ -e %s ]; do sleep 0.1; done; :"
                                    % (snap, os.path.join(bindir, "work_shell"))])
        with open(os.path.join(bindir, "work.pid"), "w") as f:
            f.write("%d\n" % work[0].pid)
while True:
    keep_work()
    status = read("status", "idle")
    if status in ("idle", "shell") and turn_from[0] <= time.time() < turn_until[0]:  # 턴 중은 busy(뒤 셸이 있어도)
        status = read("turn_status", "busy")  # bin/turn_status — 턴 중에 적을 다른 status(표에 없는 값 흉내)
    if status != seen:  # 진짜처럼 status 가 바뀔 때만 statusUpdatedAt 이 바뀐다(실측)
        seen, since = status, int(time.time() * 1000)
    entry = {"pid": pid, "sessionId": sid, "procStart": start, "status": status,
             "name": os.environ.get("FAKE_CLAUDE_NAME", "fake"), "cwd": os.getcwd(),
             "statusUpdatedAt": int(read("since") or since), "startedAt": began,
             "messagingSocketPath": None if os.path.exists(os.path.join(bindir, "nosocket")) else sock_path}
    if status == "waiting" and read("waiting_for"):  # 확인 창이 떠 있을 때만 적는 칸(실측: "input needed"·"permission prompt")
        entry["waitingFor"] = read("waiting_for")
    with open(reg + ".tmp", "w") as f:
        json.dump(entry, f)
    os.rename(reg + ".tmp", reg)
    time.sleep(0.2)
'''


def box(host, path):
    return {"method": "ssh", "host": host, "user": "u", "port": 22, "via": None, "from": {},
            "kind": "mac", "use": "", "path": path, "bin": [], "units": []}


def usage(five):
    """5시간 창 사용 비율(1이면 한도) → 가짜 재기 파일의 한 줄(결과 꼴)."""
    return {"status": "allowed",
            "five_hour": {"used": round(five * 100, 1), "reset": "1970-01-01 09:00", "status": "allowed"},
            "seven_day": {"used": 10.0, "reset": "1970-01-01 09:00", "status": "allowed"}}


def rejected():
    """한도에 닿은 토큰(5시간 창 rejected — 저녁에 풀리는 꼴)."""
    got = usage(1.0)
    got["five_hour"]["status"] = "rejected"
    got["status"] = "rejected"
    return got


def wait_for(check, seconds=20.0):
    end = time.time() + seconds
    while time.time() < end:
        got = check()
        if got:
            return got
        time.sleep(0.2)
    return None


def under(top):
    """실행 줄에 시험 자리(top)가 든 프로세스 pid 들 — 이 시험이 띄운 것(가짜 claude·띄움 스크립트·기다림·살핌·탭 흉내 셸)이다.
    top 은 시험마다 새로 만든 임시 폴더라 다른 시험(같은 기기의 다른 일꾼)의 것을 잡지 않는다."""
    done = subprocess.run(["ps", "-axww", "-o", "pid=,command="], stdout=subprocess.PIPE, universal_newlines=True)
    found = []
    for line in done.stdout.splitlines():
        pid, _, command = line.strip().partition(" ")
        if pid.isdigit() and int(pid) != os.getpid() and (top + os.sep in command or command.endswith(top)):
            found.append(int(pid))
    return found


def reap_under(top, seconds=5.0):
    """시험 끝에 그 시험이 띄워 남은 것을 pid 로 거둔다 — SIGTERM 뒤 끝나길 기다리고, 상한을 넘기면 SIGKILL.
    다 없어질 때까지 되풀이한다(거두는 사이 살핌·기다림이 막 띄운 것까지 — 이름 패턴 pkill 한 번 뒤 0.3초 자고 지우던 꼴은
    그 사이 새로 뜬 것을 남겼다)."""
    end = time.time() + seconds
    while True:
        pids = under(top)
        if not pids:
            return
        sig = signal.SIGTERM if time.time() < end else signal.SIGKILL
        for pid in pids:
            try:
                os.kill(pid, sig)
            except OSError:
                pass
        if sig == signal.SIGKILL and time.time() > end + seconds:
            return  # 좀비 등 — 더 기다리지 않는다
        time.sleep(0.05)


class Base(unittest.TestCase):
    def setUp(self):
        self.top = os.path.realpath(tempfile.mkdtemp(dir="/tmp", prefix="agt-"))
        self.addCleanup(self.clean)
        self.bin = os.path.join(self.top, "bin")
        os.makedirs(self.bin)
        for name, text in (("orca", FAKE_ORCA), ("claude", FAKE_CLAUDE), ("ssh", FAKE_SSH)):
            path = os.path.join(self.bin, name)
            with open(path, "w") as f:
                f.write(text)
            os.chmod(path, 0o755)
        self.projects = os.path.join(self.top, "projects")
        self.root = os.path.join(self.projects, "repo")
        os.makedirs(self.root)
        self.files = {}
        self.parts = {}
        self.write("machines", {"me": box("127.0.0.1", self.projects)})
        self.write("project", {"repo": "repo", "origin": "x", "hub": "me", "base": "tech/main"})
        self.write("agent-home", {"claude": "claude", "marketplaces": [], "plugins": [],
                                  ".claude.json": {"hasCompletedOnboarding": True},
                                  "settings.json": {"crossSessionInbound": "accept", "model": "opus",
                                                    "permissions": {"defaultMode": "bypassPermissions"}}})
        policy = {"limit": {"five_hour": 85, "seven_day": 95}, "fallback": {"five_hour": 95, "seven_day": 99.5},
                  "recover": {"five_hour": 15, "seven_day": 2}}
        self.write("tokens", {name: {"token": value, "account": "a", "issued": None,
                                     "policy": dict(policy, order=i + 1, enabled=True)}
                              for i, (name, value) in enumerate(sorted(TOKENS.items()))})
        self.write("git", {"name": "t", "email": "t@t"})
        self.set_usage(t1=0.1, t2=0.1)
        self.env = dict(os.environ, PATH=self.bin + ":" + os.environ["PATH"], STUDIO_SETTINGS=self.files["settings"],
                        AGENTS_AGENT_HOME_FILE=self.files["agent-home"],
                        AGENTS_AGENT_AUTH_USAGE_FILE=self.files["usage"], **GIT_ENV)
        for key in ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN", "STUDIO_AGENT"):
            self.env.pop(key, None)
        # 부르는 쪽: 손으로 띄운 윗선 세션 boss(플러그인 밖) — 그 홈이 시험의 Claude 홈이고, 세팅의 세션 가리킴 표에 이름이 있다.
        # 플러그인이 새로 만드는 에이전트는 늘 부모가 있다(부른 쪽) — 시험이 만드는 에이전트의 부모는 기본 boss.
        self.boss_home = os.path.join(self.top, "boss-home")
        os.makedirs(self.boss_home)
        self.env["CLAUDE_CONFIG_DIR"] = self.boss_home
        self.set_agent({})
        self.git(self.root, "init", "-q", "-b", "main")
        self.git(self.root, "commit", "-q", "--allow-empty", "-m", "first")
        self.git(self.root, "branch", "tech/main")
        self.folder = os.path.join(self.projects, "repo-a1")
        self.home = os.path.join(self.folder, ".agents", "home", "claude")
        # Orca 에 보이는 워크트리: 기본은 본 저장소 자리 하나. 부르는 자리(cwd)는 git 밖.
        self.set_lines("visible", self.root)
        self.caller = self.top
        # 자식 자리(본 저장소)에 이미 있는 세팅 파일 — 물려줄 것이 없는 흔한 꼴(부모는 STUDIO_SETTINGS 로 시험용 파일을 읽는다).
        # 물려주기 시험(HandTest·FarTest)은 이것을 지우거나 바꾼다.
        self.child_settings = os.path.join(self.root, ".claude", "studio.local.json")
        os.makedirs(os.path.dirname(self.child_settings))
        with open(self.child_settings, "w") as f:
            f.write("child's own\n")
        # 부모의 모음: 진짜 모음 목록을 본 저장소 옆(같은 부모 폴더)에 — 같은 기기에서 자식 자리의 모음이 이미 있는 꼴
        self.local_kit = os.path.join(self.projects, "studio-kit")
        os.makedirs(os.path.join(self.local_kit, ".claude-plugin"))
        shutil.copy(os.path.join(os.path.dirname(os.path.dirname(PLUGIN_DIR)), ".claude-plugin", "marketplace.json"),
                    os.path.join(self.local_kit, ".claude-plugin", "marketplace.json"))
        self.env["AGENTS_AGENT_HOME_MARKETPLACE_DIR"] = self.local_kit

    def clean(self):
        reap_under(self.top)
        shutil.rmtree(self.top, True)

    SETTINGS = {"machines": ("place", "machines"), "project": ("place", "project"),
                "tokens": ("agents", "agent-auth", "tokens"), "git": ("agents", "agent-home", "git")}

    def write(self, name, value):
        """machines·project·tokens·git 은 시험용 세팅 파일 하나의 각 칸으로, 나머지는 따로 파일로."""
        if name in self.SETTINGS:
            self.parts[name] = value
            whole = {}
            for part, keys in self.SETTINGS.items():
                if part in self.parts:
                    node = whole
                    for key in keys[:-1]:
                        node = node.setdefault(key, {})
                    node[keys[-1]] = self.parts[part]
            name, value = "settings", whole
        path = os.path.join(self.top, name + ".json")
        with open(path, "w") as f:
            json.dump(value, f)
        self.files[name] = path

    def set_agent(self, value):
        """세팅 파일의 이 패키지 칸 agents.agent(sessions·carry·adopted). sessions 를 주지 않으면 기본 표(boss 하나)."""
        value = dict({"sessions": {"boss": {"home": self.boss_home, "session": "boss"}}}, **value)
        self.parts["agent"] = value
        self.SETTINGS = dict(Base.SETTINGS, agent=("agents", "agent"))
        self.write("agent", value)

    def set_usage(self, **fives):
        self.write("usage", {name: usage(five) for name, five in fives.items()})

    def set_lines(self, name, *values):
        with open(os.path.join(self.bin, name), "w") as f:
            f.write("".join(v + "\n" for v in values))

    def creates(self):
        return [c for c in self.orca() if c[:2] == ["terminal", "create"]]

    def closes(self):
        return [c for c in self.orca() if c[:2] == ["terminal", "close"]]

    def set_status(self, status):
        with open(os.path.join(self.bin, "status"), "w") as f:
            f.write(status)

    def set_busy(self):
        """bin/status 를 busy 로 두고, 떠 있는 가짜 claude 모두가 등록에 busy 를 적을 때까지 기다린다
        (고정 0.5초 sleep 은 부하에서 모자랐다)."""
        self.set_status("busy")

        def all_busy():
            for path in glob.glob(os.path.join(self.top, "**", "sessions", "*.json"), recursive=True):
                try:
                    with open(path) as f:
                        entry = json.load(f)
                    os.kill(entry["pid"], 0)
                except (OSError, ValueError, KeyError):
                    continue  # 막 지워졌거나 끝난 것
                if entry.get("status") != "busy":
                    return False
            return True
        self.assertTrue(wait_for(all_busy), "가짜 claude 가 busy 를 적지 않았다")

    def git(self, where, *args):
        done = subprocess.run(["git", "-C", where] + list(args), env=dict(os.environ, **GIT_ENV),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        return done.returncode, done.stdout.strip()

    def agent(self, *args):
        done = subprocess.run([sys.executable, ENTRY] + list(args), env=self.env, cwd=self.caller,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        for value in TOKENS.values():
            self.assertNotIn(value, done.stdout + done.stderr)  # 토큰 값은 어디에도 내지 않는다
        return done

    def ok(self, *args):
        done = self.agent(*args)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def state(self, name="a1"):
        return self.ok("state", name)["state"]

    def runs(self):
        path = os.path.join(self.bin, "claude.seen")
        if not os.path.exists(path):
            return []
        with open(path) as f:
            return [json.loads(line) for line in f.read().splitlines()]

    def orca(self):
        path = os.path.join(self.bin, "orca.argv")
        if not os.path.exists(path):
            return []
        with open(path) as f:
            return [line.split("\0")[:-1] for line in f.read().splitlines()]

    def result(self, sid):
        path = os.path.join(self.home, "records", sid + ".json")
        if not os.path.exists(path):
            return None
        with open(path) as f:
            return json.load(f).get("result")

    def branch_exists(self, branch):
        return self.git(self.root, "rev-parse", "--verify", "--quiet", "refs/heads/" + branch)[0] == 0

    def end_claude(self):
        """Claude 만 스스로 끝난 꼴(stop 을 거치지 않음) — 띄움 스크립트는 그 탭에서 다음 토큰을 기다린다."""
        # 등록 파일(<pid>.json)만 — 가짜 claude 는 같은 폴더의 <pid>.json.tmp 에 쓴 뒤 이름을 바꾸므로, 그 임시 파일(막 만들어
        # 비었거나, SIGTERM 이 쓰는 도중에 와 남은 끝난 pid 의 것)을 읽으면 빈 글·죽은 pid 를 만난다(부하에서 실측)
        folder = os.path.join(self.home, "sessions")
        for name in os.listdir(folder):
            if not re.match(r"^[0-9]+\.json$", name):
                continue
            with open(os.path.join(folder, name)) as f:
                pid = json.load(f)["pid"]
            os.kill(pid, 15)
        self.assertTrue(wait_for(lambda: self.state() == "absent"))

    def started(self):
        got = self.ok("start", "a1", "--branch", "feat/a1", "--prompt", "준비")
        self.assertEqual(got["state"], "idle")
        return got

    def hand_session(self, name="boss", home=None, cwd=None):
        """플러그인 밖에서 --name 으로 뜬 세션 흉내 — 그 홈에 등록과 받은 편지함 소켓을 둔다. (프로세스, 소켓)."""
        home = home or self.boss_home
        env = dict(self.env, CLAUDE_CONFIG_DIR=home, FAKE_CLAUDE_NAME=name)
        env.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
        proc = subprocess.Popen([os.path.join(self.bin, "claude"), "--session-id", str(uuid.uuid4())],
                                cwd=cwd or self.top, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: proc.poll() is None and proc.terminate())
        reg = os.path.join(home, "sessions", "%d.json" % proc.pid)
        self.assertTrue(wait_for(lambda: os.path.exists(reg)))
        with open(reg) as f:
            return proc, json.load(f)["messagingSocketPath"]

    def inbox_rows(self):
        path = os.path.join(self.bin, "inbox.log")
        if not os.path.exists(path):
            return []
        with open(path) as f:
            return [json.loads(line) for line in f.read().splitlines()]


class LifeTest(Base):
    def test_state_of_an_unadopted_hand_session_says_so(self):
        """들이지 않은 손 세션(떠 있는데 에이전트 기록 없음)은 absent 로만 보이지 않게 — 세팅의 세션 가리킴(agents.agent.sessions)에
        그 이름이 있고 그 홈에 그 이름으로 살아 있으면 hand_session true 와 알림 한 줄."""
        proc, _ = self.hand_session()  # boss — 시험 세팅의 세션 가리킴 표에 있다
        got = self.ok("state", "boss")
        self.assertEqual((got["state"], got["hand_session"]), ("absent", True))
        self.assertIn("손 세션 — 살핌 밖(살피려면 adopt)", got["notices"])
        proc.terminate()
        proc.wait()
        got = self.ok("state", "boss")
        self.assertEqual((got["state"], got["hand_session"]), ("absent", False))
        self.assertNotIn("손 세션 — 살핌 밖(살피려면 adopt)", got["notices"])
        self.started()
        self.assertEqual(self.ok("state", "a1")["hand_session"], False)  # 플러그인 에이전트

    def test_start_hands_the_reach_command_to_the_session(self):
        """리드 세션 환경에 STUDIO_REACH — 이 기기면 이 agents 입구의 reach 명령 줄(그대로 실행할 수 있는 글)."""
        self.started()
        want = "python3 %s reach" % shlex.quote(os.path.join(PLUGIN_DIR, "src", "scripts", "agent", "main.py"))
        self.assertEqual(self.runs()[-1]["reach"], want)
        self.ok("stop", "a1", "--force")

    def test_start_hands_the_agent_name_and_the_send_command_to_the_session(self):
        """리드 세션 환경에 STUDIO_AGENT(그 에이전트 이름)와 STUDIO_SEND(이름으로 글 한 줄을 보내는 명령 줄 — 이 agents 입구의 send) —
        다른 축이 리드를 등록 이름이 아니라 에이전트 이름으로 찾게(축 사이 약속). 다시 띄울 때도 넣는다."""
        self.started()
        want = "python3 %s send" % shlex.quote(os.path.join(PLUGIN_DIR, "src", "scripts", "agent", "main.py"))
        self.assertEqual((self.runs()[-1]["agent"], self.runs()[-1]["send"]), ("a1", want))
        self.ok("restart", "a1", "--force")
        self.assertEqual((self.runs()[-1]["agent"], self.runs()[-1]["send"]), ("a1", want))
        self.ok("stop", "a1", "--force")

    def test_start_hands_the_parent_name_to_the_session(self):
        """리드 세션 환경에 STUDIO_PARENT(부모 에이전트 이름 — hierarchy 의 부모, 축 사이 약속) — 다른 축이 STUDIO_SEND 로 부모에게
        보낼 받는 쪽. 다시 띄울 때도 넣고, 부모 기록이 없으면 넣지 않는다. --env 로는 줄 수 없다."""
        self.started()
        up = self.ok("info", "a1")["parent"]["name"]  # 부른 쪽이 부모로 적혔다
        self.assertTrue(up)
        self.assertEqual(self.runs()[-1]["parent"], up)
        self.ok("restart", "a1", "--force")
        self.assertEqual(self.runs()[-1]["parent"], up)
        self.ok("stop", "a1", "--force")
        os.remove(os.path.join(self.home, "records", "hierarchy.json"))
        self.ok("start", "a1")
        self.assertIsNone(self.runs()[-1]["parent"])
        self.ok("stop", "a1", "--force")
        done = self.agent("start", "a2", "--branch", "feat/a2", "--env", "STUDIO_PARENT=x")
        self.assertEqual(done.returncode, 2)

    def other_folder_claude(self):
        """같은 홈을 다른 폴더에서 쓰는 Claude 하나(이 에이전트가 연 다른 작업 경로의 세션 흉내)를 띄운다."""
        elsewhere = os.path.join(self.top, "elsewhere")
        os.makedirs(elsewhere, exist_ok=True)
        env = dict(self.env, CLAUDE_CONFIG_DIR=self.home)
        env.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
        proc = subprocess.Popen([os.path.join(self.bin, "claude"), "--session-id", str(uuid.uuid4()), "남"],
                                cwd=elsewhere, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: proc.poll() is None and proc.terminate())
        reg = os.path.join(self.home, "sessions", "%d.json" % proc.pid)
        self.assertTrue(wait_for(lambda: os.path.exists(reg)))
        return proc, elsewhere

    def test_another_folder_sharing_the_home_is_not_this_agent(self):
        sid = self.started()["session_id"]
        other, elsewhere = self.other_folder_claude()
        self.assertEqual(self.state(), "idle")
        self.assertEqual(self.ok("info", "a1")["session_id"], sid)
        # stop·start·restart·rotate 가 이 에이전트의 Claude 에만 — 다른 세션은 그대로 산다
        self.ok("stop", "a1", "--force")
        self.assertEqual(self.state(), "absent")
        self.assertIsNone(other.poll())
        self.assertEqual(self.ok("start", "a1")["session_id"], sid)
        self.ok("restart", "a1", "--force")
        self.assertEqual(self.state(), "idle")
        self.set_usage(t1=0.99, t2=0.1)
        self.assertEqual(self.ok("rotate", "a1")["result"], "switch")
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "rotate"))
        self.assertEqual(self.state(), "idle")
        self.assertIsNone(other.poll())
        # 그 세션이 살아 있는 동안 remove 는 홈을 치우지 않고 멈춘다(아무것도 치우기 전에)
        closes = len(self.closes())  # 앞의 stop 이 닫은 탭
        done = self.agent("remove", "a1", "--force")
        self.assertEqual(done.returncode, 2)
        self.assertIn("이 홈을 쓰는 다른 Claude 가 살아 있다", done.stderr)
        self.assertIn(elsewhere, done.stderr)
        self.assertTrue(os.path.isdir(self.home))
        self.assertTrue(os.path.isdir(self.folder))
        self.assertIsNone(other.poll())
        self.assertEqual(len(self.closes()), closes)
        self.assertEqual(self.state(), "idle")  # 내리기 전에 멈췄다 — 이 에이전트도 그대로
        # 그 세션을 내리면 치운다
        other.terminate()
        other.wait()
        self.assertTrue(wait_for(lambda: not os.path.exists(
            os.path.join(self.home, "sessions", "%d.json" % other.pid))))
        done = self.agent("remove", "a1", "--force")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(os.path.exists(self.folder))

    def test_only_another_folder_sharing_the_home_is_absent(self):
        self.started()
        self.ok("stop", "a1", "--force")
        other, _ = self.other_folder_claude()
        self.assertEqual(self.state(), "absent")
        self.assertEqual(self.ok("start", "a1")["state"], "idle")
        self.assertIsNone(other.poll())

    def test_start_env_is_kept_for_every_launch_and_only_our_names(self):
        """agent start --env 이름=값 — worker-thread --env 로 그대로 넘기고 에이전트 기록(홈의 records/env.json, 0600)에 남겨 다시 띄울
        때도(restart 등) 넣는다. 이름은 STUDIO_·CODING_TOOLS_·AGENTS_·PLACE_ 로 시작하는 것만(옛 앞머리 TOOLS_ 는 0.9.0 한 판만 받았다), 토큰류
        이름·STUDIO_REACH 는 거절."""
        got = self.ok("start", "a1", "--branch", "feat/a1", "--prompt", "준비", "--env", "AGENTS_TEST_ONE=1",
                      "--env", "CODING_TOOLS_TEST_TWO=두 낱말")
        self.assertEqual((self.runs()[-1]["one"], self.runs()[-1]["two"]), ("1", "두 낱말"))
        kept = os.path.join(got["home"], "records", "env.json")
        self.assertEqual(os.stat(kept).st_mode & 0o777, 0o600)
        self.ok("restart", "a1", "--force")
        self.assertEqual((self.runs()[-1]["one"], self.runs()[-1]["two"]), ("1", "두 낱말"))
        self.ok("stop", "a1", "--force")
        self.ok("start", "a1", "--env", "AGENTS_TEST_ONE=2")  # 준 이름만 바꾸고 나머지는 그대로
        self.assertEqual((self.runs()[-1]["one"], self.runs()[-1]["two"]), ("2", "두 낱말"))
        self.ok("stop", "a1", "--force")
        for bad in ("HOME=/x", "AGENTS_NOVALUE", "TOOLS_TEST_TWO=x", "CODING_TOOLS_GIG_TOKEN=x", "AGENTS_SECRET=y", "STUDIO_REACH=x", "STUDIO_SEND=x",
                    "PLACE_API_KEY=z", "AGENTS_TEST_ONE=sk-ant-oat01-abc",
                    "AGENTS_NOTIFY_FAKE_BASE=http://127.0.0.1:1"):  # 시험용 바꾸기는 세션 기록에 남기지 않는다
            done = self.agent("start", "a2", "--branch", "feat/a2", "--env", bad)
            self.assertEqual(done.returncode, 2, bad)
            self.assertIn("--env", done.stderr)
            self.assertFalse(self.branch_exists("feat/a2"), bad)

    def test_start_stop_start_restart_remove(self):
        self.set_lines("plugin_writes", "1")  # 진짜처럼 켠 것을 그 홈에 적는다 — 아니면 빠짐 알림(agent fill)이 notices 에 붙는다
        got = self.started()
        sid = got["session_id"]
        self.assertTrue(SID_FORM.match(sid))
        # 탭은 Orca 에 보이는 본 저장소 자리 아래, Claude 는 작업 경로에서
        self.assertEqual(self.creates()[0][2:4], ["--worktree", "path:" + self.root])
        self.assertEqual((got["anchor"], got["worktree"]), (self.root, self.root))
        self.assertEqual((got["resumed"], got["tab"], got["token"], got["made"]), (False, "new", "t1",
                                                                                     ["workspace", "home"]))
        run = self.runs()[0]
        self.assertEqual(run["args"][-3:], ["--session-id", sid, "준비"])
        # 같은 기기에 연 홈에는 studio 모음과 그 플러그인 전부(목록 파일에서)를 깐다
        with open(os.path.join(self.bin, "plugin.seen")) as f:
            installs = [line.split()[-1] for line in f.read().splitlines() if line.startswith("plugin install")]
        with open(os.path.join(self.local_kit, ".claude-plugin", "marketplace.json")) as f:
            kit = json.load(f)
        listed = ["%s@%s" % (p["name"], kit["name"]) for p in kit["plugins"]]
        self.assertEqual(installs, listed)
        self.assertEqual(listed[:2], ["place@studio", "agents@studio"])
        self.assertEqual(got["notices"], ["있던 모음으로 깔았다(%s)" % self.local_kit])
        self.assertEqual((got["settings"], got["studio"]), ("present", "present"))  # 같은 자리에 이미 있다
        self.assertEqual(run["args"][run["args"].index("--model") + 1], "opus")  # agent-home 설정의 model
        self.assertEqual((run["home"], run["cwd"], run["token"]), (self.home, self.folder, TOKENS["t1"]))
        info = self.ok("info", "a1")
        self.assertEqual((info["branch"], info["home"], info["session_id"], info["terminal"], info["token"]),
                         ("feat/a1", self.home, sid, "orca", "t1"))
        self.assertNotIn("sk-ant", json.dumps(info))
        # 일하는 중에 stop: 기다림 스크립트가 stopping 을 걸고, 쉬면 내린 뒤 띄움 스크립트를 끝내고 탭까지 닫는다.
        self.set_busy()
        waiting = self.ok("stop", "a1")
        self.assertTrue(waiting["waiting"])
        self.assertEqual(self.state(), "stopping")
        time.sleep(1.5)
        self.assertEqual(self.state(), "stopping")
        self.assertEqual(self.agent("stop", "a1").returncode, 2)  # 이미 내리는 중
        self.set_status("idle")
        self.assertTrue(wait_for(lambda: self.state() == "absent"))
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("outcome") == "done"))
        self.assertEqual(self.result(sid)["what"], "stop")
        self.assertIn("탭 닫음", self.result(sid)["detail"])
        self.assertEqual([c[3] for c in self.closes()], [got["handle"]])
        self.assertFalse(os.path.exists(os.path.join(self.home, "worker-thread", sid)))  # 띄움 스크립트도 끝났다
        # 다시 start: 같은 세션을 새 탭에서 잇는다(대화는 --resume)
        again = self.ok("start", "a1", "--branch", "feat/a1")
        self.assertEqual((again["session_id"], again["resumed"], again["tab"], again["made"]),
                         (sid, True, "new", []))
        self.assertNotEqual(again["handle"], got["handle"])
        self.assertEqual(self.ok("info", "a1")["handle"], again["handle"])
        self.assertEqual(self.runs()[-1]["args"][-2:], ["--resume", sid])
        self.assertEqual(len(self.creates()), 2)
        self.assertEqual(self.agent("start", "a1").returncode, 2)  # 이미 돌고 있다
        # restart --force: 바로 내리고 같은 탭에서 잇는다(탭을 닫지 않는다)
        forced = self.ok("restart", "a1", "--force")
        self.assertTrue(forced["forced"])
        self.assertEqual(self.state(), "idle")
        self.assertEqual(self.runs()[-1]["args"][-2:], ["--resume", sid])
        self.assertIn("reused", forced["done"])
        # restart(기다림): 쉬는 중이라 곧 내리고 같은 탭에서 잇는다
        count = len(self.runs())
        self.ok("restart", "a1")
        self.assertTrue(wait_for(lambda: len(self.runs()) == count + 1 and self.state() == "idle"))
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "restart"))
        self.assertEqual(self.result(sid)["outcome"], "done")
        self.assertIn("reused", self.result(sid)["detail"])
        self.assertEqual((len(self.creates()), len(self.closes())), (2, 1))
        # remove: 내리고 → 탭·홈·작업 경로·브랜치까지
        self.ok("remove", "a1")
        # workspace close 는 워크트리를 먼저 지우고 브랜치를 나중에 지운다 — 둘 다 사라질 때까지 기다린다
        self.assertTrue(wait_for(lambda: not os.path.exists(self.folder) and not self.branch_exists("feat/a1")))
        self.assertEqual([c[3] for c in self.closes()], [got["handle"], again["handle"]])
        self.assertEqual(self.state(), "absent")

    def test_model_on_every_launch_and_fable_refused(self):
        for model in ("fable", "Claude-FABLE-5"):
            done = self.agent("start", "a1", "--branch", "feat/a1", "--model", model)
            self.assertEqual(done.returncode, 2)
            self.assertIn("fable은 띄우지 않는다", done.stderr)
        self.assertFalse(os.path.exists(self.folder))  # 띄우기 전에, 아무것도 만들지 않고
        got = self.ok("start", "a1", "--branch", "feat/a1", "--model", "sonnet", "--prompt", "준비")
        args = self.runs()[-1]["args"]
        self.assertEqual(args[args.index("--model") + 1], "sonnet")
        # 설정이 fable 이면 restart 는 내리기 전에 거절한다
        self.write("agent-home", {"claude": "claude", "marketplaces": [], "plugins": [],
                                  ".claude.json": {"hasCompletedOnboarding": True},
                                  "settings.json": {"model": "fable"}})
        for command in (["restart", "a1"], ["restart", "a1", "--force"]):
            done = self.agent(*command)
            self.assertEqual(done.returncode, 2)
            self.assertIn("fable", done.stderr)
        self.assertEqual(self.state(), "idle")
        self.ok("stop", "a1", "--force")
        self.assertIn("fable", self.agent("start", "a1").stderr)
        self.write("agent-home", {"claude": "claude", "marketplaces": [], "plugins": [],
                                  ".claude.json": {"hasCompletedOnboarding": True},
                                  "settings.json": {"model": "claude-opus-5-5"}})
        again = self.ok("start", "a1")
        self.assertEqual(again["session_id"], got["session_id"])
        args = self.runs()[-1]["args"]
        self.assertEqual(args[args.index("--model") + 1], "claude-opus-5-5")

    def test_new_starts_a_new_conversation(self):
        sid = self.started()["session_id"]
        self.ok("stop", "a1", "--force")
        fresh = self.ok("start", "a1", "--new", "--prompt", "새 일")
        self.assertNotEqual(fresh["session_id"], sid)
        self.assertEqual((fresh["resumed"], fresh["tab"]), (False, "new"))
        self.assertEqual(self.runs()[-1]["args"][-3:], ["--session-id", fresh["session_id"], "새 일"])
        self.ok("stop", "a1", "--force")
        self.assertEqual(self.ok("start", "a1")["session_id"], fresh["session_id"])  # 가장 최근 것을 잇는다
        self.assertEqual(self.runs()[-1]["args"][-2:], ["--resume", fresh["session_id"]])

    def test_start_resumes_only_when_there_is_a_conversation(self):
        """첫 지시 없이 띄우면 대화 기록이 없다 — 다시 띄울 때 이을 대화가 없으면 새 대화로(옛 탭·띄움 자리 정리)."""
        first = self.ok("start", "a1", "--branch", "feat/a1")
        old_sid, old_tab = first["session_id"], first["handle"]
        self.assertEqual((first["fresh"], first["old_session_id"]), (None, None))
        self.ok("stop", "a1", "--force")
        again = self.ok("start", "a1")
        sid = again["session_id"]
        self.assertNotEqual(sid, old_sid)
        self.assertEqual((again["resumed"], again["tab"], again["state"], again["old_session_id"]),
                         (False, "new", "idle", old_sid))
        self.assertEqual(again["fresh"], "이을 대화가 없어 새 대화로 띄움")
        # 옛 탭은 stop 이 이미 닫았다(띄움 스크립트도 끝남) — 거둘 때 터미널의 탭 목록에 없으니 조용히 건너뛴다
        self.assertEqual((again["old_tab"]["handle"], again["old_tab"]["launcher"], again["old_tab"]["gone"]),
                         (old_tab, "absent", True))
        self.assertEqual(self.runs()[-1]["args"][-2:], ["--session-id", sid])  # worker-thread start
        self.assertEqual([c[3] for c in self.closes()], [old_tab])
        self.assertEqual(len(self.creates()), 2)
        self.assertFalse(os.path.exists(os.path.join(self.home, "worker-thread", old_sid)))  # 띄움 자리도
        self.assertFalse(os.path.exists(os.path.join(self.home, "records", old_sid + ".json")))
        self.assertEqual(self.ok("info", "a1")["session_id"], sid)
        # 말을 걸면 대화 기록이 생긴다 → 다음에는 같은 세션을 같은 탭에서 잇는다
        self.ok("send", "a1", "안녕", "--from", "boss")
        self.ok("stop", "a1", "--force")
        kept = self.ok("start", "a1")
        self.assertEqual((kept["session_id"], kept["resumed"], kept["tab"], kept["fresh"]), (sid, True, "new", None))
        self.assertEqual(self.runs()[-1]["args"][-2:], ["--resume", sid])
        self.assertEqual([c[3] for c in self.closes()], [old_tab, again["handle"]])

    def test_restart_and_rotate_start_fresh_without_a_conversation(self):
        first = self.ok("start", "a1", "--branch", "feat/a1")["session_id"]
        forced = self.ok("restart", "a1", "--force")
        self.assertIn("이을 대화가 없어 새 대화로 띄움", forced["done"])
        second = self.ok("info", "a1")["session_id"]
        self.assertNotEqual(second, first)
        self.assertIn(second, forced["done"])
        self.assertEqual(self.runs()[-1]["args"][-2:], ["--session-id", second])
        self.assertEqual(self.state(), "idle")
        # 기다림 스크립트가 이어 가는 길: 결과는 옛 세션 기록에, 옛 세션은 다시 고르지 않는다
        self.ok("restart", "a1")
        self.assertTrue(wait_for(lambda: (self.result(second) or {}).get("what") == "restart"))
        self.assertEqual(self.result(second)["outcome"], "done", self.result(second))
        self.assertIn("새 대화", self.result(second)["detail"])
        third = self.ok("info", "a1")["session_id"]
        self.assertNotIn(third, (first, second))
        self.assertTrue(wait_for(lambda: self.state() == "idle"))
        rows = self.ok("info", "a1")
        self.assertEqual(rows["session_id"], third)
        self.set_usage(t1=0.99, t2=0.1)
        self.assertEqual(self.ok("rotate", "a1")["result"], "switch")
        self.assertTrue(wait_for(lambda: (self.result(third) or {}).get("what") == "rotate"))
        self.assertIn("새 대화", self.result(third)["detail"])
        self.assertTrue(wait_for(lambda: self.state() == "idle"))
        info = self.ok("info", "a1")
        self.assertNotIn(info["session_id"], (first, second, third))
        self.assertEqual((info["token"], self.runs()[-1]["token"]), ("t2", TOKENS["t2"]))
        self.assertEqual(len(self.closes()), 3)  # 옛 탭 셋을 닫았다

    def test_claude_ending_right_away_is_caught_by_the_start_wait(self):
        """판정(대화 기록 있음)과 실제가 어긋나 Claude 가 바로 끝나면 10초 확인에서 실패하고 이번 것만 치운다."""
        sid = self.started()["session_id"]
        self.ok("stop", "a1", "--force")
        self.set_lines("forget", "1")
        done = self.agent("start", "a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("돌고 있음으로 확인되지 않았다", done.stderr)
        self.assertIn("치움", done.stderr)
        self.assertEqual(self.state(), "absent")
        self.assertEqual(self.ok("info", "a1")["session_id"], sid)  # 기록은 그대로

    def test_send(self):
        self.started()
        sent = self.ok("send", "a1", "안녕", "--from", "boss")
        with open(os.path.join(self.bin, "inbox.log")) as f:
            line = json.loads(f.read().splitlines()[0])
        self.assertEqual(line["message"]["content"], "[boss → a1] 안녕")
        self.assertEqual((line["from"], line["msg_id"]), ("boss", sent["msg_id"]))
        self.assertEqual(self.agent("send", "a1", "x").returncode, 2)  # --from 필수
        done = self.agent("send", "nobody", "x", "--from", "boss")
        self.assertEqual(done.returncode, 2)
        self.assertIn("돌고 있지 않다", done.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.projects, "repo-nobody")))  # 띄우지 않는다

    def test_stop_force_closes_the_tab(self):
        got = self.started()
        sid = got["session_id"]
        done = self.ok("stop", "a1", "--force")
        self.assertEqual((done["forced"], done["notices"]), (True, []))
        self.assertEqual((done["tab"]["handle"], done["tab"]["closed"], done["tab"]["launcher"]),
                         (got["handle"], True, "ended"))
        self.assertIn("탭 닫음", done["done"])
        self.assertEqual([c[3] for c in self.closes()], [got["handle"]])
        self.assertFalse(os.path.exists(os.path.join(self.home, "worker-thread", sid)))
        self.assertEqual(self.state(), "absent")
        # 이미 내린 것을 또 stop: 내릴 것이 없다 — 탭도 다시 닫지 않는다
        again = self.ok("stop", "a1")
        self.assertEqual((again["was"], again["stopped"]), ("absent", False))
        self.assertEqual(len(self.closes()), 1)

    def test_stop_closes_the_tab_while_the_launcher_still_holds_it(self):
        # 탭의 프로세스가 띄움 스크립트와 함께 끝나는 터미널에서, 띄움 스크립트를 먼저 끝내고 닫으면 닫기는 성공을 돌려주지만
        # 탭은 남는다. 기다림 길(쉴 때까지 기다렸다 내림)·바로 내림 모두
        sid = self.started()["session_id"]
        self.assertTrue(self.ok("stop", "a1")["waiting"])
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("outcome") == "done"))
        self.assertIn("탭 닫음", self.result(sid)["detail"])
        self.assertEqual(self.ghosts(), [])
        self.assertEqual(self.ok("start", "a1")["tab"], "new")
        done = self.ok("stop", "a1", "--force")
        self.assertIn("탭 닫음", done["done"])
        self.assertEqual(self.ghosts(), [])
        self.assertEqual(len(self.closes()), 2)

    def ghosts(self):
        path = os.path.join(self.bin, "ghosts")
        return open(path).read().split() if os.path.exists(path) else []

    def test_stop_close_failure_is_a_notice(self):
        got = self.started()
        self.set_lines("close_fail", "1")
        done = self.ok("stop", "a1", "--force")
        self.assertEqual(self.state(), "absent")  # stop 자체는 성공
        self.assertEqual(done["tab"]["closed"], False)
        self.assertEqual(len(done["notices"]), 1)
        self.assertIn("탭을 닫지 못했다", done["notices"][0])
        self.assertIn("close boom", done["notices"][0])
        self.assertIn("알림", done["done"])
        os.remove(os.path.join(self.bin, "close_fail"))
        # 다음 start 는 새 탭(띄움 스크립트는 끝났다)
        again = self.ok("start", "a1")
        self.assertEqual((again["session_id"], again["tab"]), (got["session_id"], "new"))

    def test_stop_without_a_tab_record_says_so(self):
        got = self.started()
        sid = got["session_id"]
        os.remove(os.path.join(self.bin, "orca.argv"))
        # 탭 기록(손잡이)을 지운다 — 우리가 연 탭인지 알 길이 없다
        removed = subprocess.run([sys.executable, os.path.join(SCRIPTS, "agent_home", "main.py"),
                                  "terminal", "remove", "--id", sid, "--folder", self.folder,
                                  "--exec-prefix", json.dumps(["sh", "-c"])],
                                 env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(removed.returncode, 0, removed.stderr)
        self.ok("stop", "a1")  # 기다림 스크립트 길
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("outcome") == "done"))
        self.assertIn("탭의 기록(손잡이)이 없어", self.result(sid)["detail"])
        self.assertEqual(self.closes(), [])
        self.assertFalse(os.path.exists(os.path.join(self.home, "worker-thread", sid)))  # 띄움 스크립트는 끝냈다

    def test_cancel(self):
        sid = self.started()["session_id"]
        self.set_busy()
        self.ok("stop", "a1")
        self.assertEqual(self.state(), "stopping")
        got = self.ok("stop", "a1", "--cancel")
        self.assertEqual((got["cancelled"], got["result"]["outcome"]), (True, "cancelled"))
        self.assertEqual(self.state(), "busy")
        self.assertEqual(self.agent("stop", "a1", "--cancel").returncode, 2)
        self.assertEqual(self.result(sid)["what"], "stop")
        self.assertEqual(self.closes(), [])  # 취소되면 탭을 닫지 않는다
        self.assertTrue(os.path.exists(os.path.join(self.home, "worker-thread", sid)))

    def test_stop_ends_when_the_turn_is_over_and_only_background_work_is_left(self):
        """턴은 끝났고 뒤 감시(Monitor·뒤 Bash)만 도는 세션은 등록 status 가 shell 이다 — 쉼으로 보고 내린다
        (shell 을 busy 로 보아 stopping 에 서 있었다)."""
        sid = self.started()["session_id"]
        self.set_busy()
        self.ok("stop", "a1")
        self.assertEqual(self.state(), "stopping")
        self.set_status("shell")
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("outcome") == "done"))
        self.assertEqual((self.result(sid)["what"], self.state()), ("stop", "absent"))

    def test_rotate(self):
        sid = self.started()["session_id"]
        self.assertEqual(self.ok("rotate", "a1")["result"], "keep")
        self.set_usage(t1=0.99, t2=0.1)
        got = self.ok("rotate", "a1")
        self.assertEqual((got["result"], got["to"]), ("switch", "t2"))
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "rotate"))
        self.assertEqual(self.result(sid)["outcome"], "done")
        self.assertEqual(self.state(), "idle")
        self.assertEqual(self.ok("info", "a1")["token"], "t2")
        self.assertEqual(self.runs()[-1]["token"], TOKENS["t2"])
        self.set_usage(t1=0.99, t2=0.99)
        none = self.ok("rotate", "a1")
        self.assertEqual(none["result"], "none")
        self.assertIn("쓸 토큰 없음", none["note"])
        self.assertEqual(self.state(), "idle")


class RotateTest(Base):
    """rotate 가 한도에 막힌 세션은 기다리지 않고 바로 옮기고, --all 이 이 기기의 에이전트를 한 번에 본다."""

    def blocked(self):
        self.write("usage", {"t1": rejected(), "t2": usage(0.1)})

    def busy(self):
        """한도 대기 화면처럼 쉬지 않는 꼴 — 쉼을 기다리면 끝나지 않는다."""
        self.set_busy()

    def test_blocked_session_is_moved_right_away(self):
        sid = self.started()["session_id"]
        self.busy()
        self.blocked()
        got = self.ok("rotate", "a1")
        self.assertEqual((got["result"], got["to"], got["blocked"], got["forced"]), ("switch", "t2", True, True))
        self.assertNotIn("waiter", got)
        self.assertEqual(len(got["notices"]), 1)
        self.assertIn("한도", got["notices"][0])
        self.assertIn("t2", got["done"])
        # 돌아왔을 때 이미 옮겨져 있다(기다림 스크립트 없이 같은 대화를 다음 토큰으로)
        self.assertEqual(self.ok("info", "a1")["token"], "t2")
        self.assertEqual((self.runs()[-1]["token"], self.runs()[-1]["args"][-2:]), (TOKENS["t2"], ["--resume", sid]))
        self.assertEqual((self.result(sid)["what"], self.result(sid)["outcome"]), ("rotate", "done"))
        self.assertEqual(self.state(), "busy")

    def test_switch_that_is_not_blocked_still_waits_for_rest(self):
        sid = self.started()["session_id"]
        self.busy()
        self.set_usage(t1=0.99, t2=0.1)  # 문턱만 넘음 — 아직 쓸 수 있다
        got = self.ok("rotate", "a1")
        self.assertEqual((got["result"], got["blocked"], got["forced"], got["notices"]), ("switch", False, False, []))
        self.assertTrue(got["waiter"]["waiting"])
        self.assertEqual(self.state(), "stopping")
        done = self.agent("rotate", "a1")  # 겹쳐 걸지 않는다
        self.assertEqual(done.returncode, 2)
        self.assertIn("이미 내리는 중", done.stderr)
        self.set_status("idle")
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "rotate"))
        self.assertEqual(self.ok("info", "a1")["token"], "t2")

    def test_rotate_wait_ends_when_only_background_work_is_left(self):
        sid = self.started()["session_id"]
        self.busy()
        self.set_usage(t1=0.99, t2=0.1)
        self.assertTrue(self.ok("rotate", "a1")["waiter"]["waiting"])
        self.assertEqual(self.state(), "stopping")
        self.set_status("shell")  # 턴은 끝났고 뒤 감시만 돈다 — 쉼
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "rotate"))
        self.assertEqual(self.result(sid)["outcome"], "done")
        self.assertEqual(self.ok("info", "a1")["token"], "t2")

    def test_blocked_while_waiting_takes_over_the_rotate_wait(self):
        sid = self.started()["session_id"]
        self.busy()
        self.set_usage(t1=0.99, t2=0.1)
        waiter = self.ok("rotate", "a1")["waiter"]["waiter_pid"]
        self.assertEqual(self.state(), "stopping")
        self.blocked()  # 기다리는 사이 한도에 닿았다 — 쉬지 않으니 기다림은 끝나지 않는다
        got = self.ok("rotate", "a1")
        self.assertEqual((got["result"], got["to"], got["forced"]), ("switch", "t2", True))
        self.assertTrue(any("기다림" in note for note in got["notices"]), got["notices"])
        self.assertTrue(wait_for(lambda: subprocess.run(["ps", "-p", str(waiter)],
                                                        stdout=subprocess.DEVNULL).returncode != 0))
        self.assertEqual(self.ok("info", "a1")["token"], "t2")
        self.assertEqual((self.result(sid)["what"], self.result(sid)["outcome"]), ("rotate", "done"))

    def test_blocked_does_not_take_over_a_stop_wait(self):
        sid = self.started()["session_id"]
        self.busy()
        self.ok("stop", "a1")
        self.blocked()
        done = self.agent("rotate", "a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("이미 내리는 중", done.stderr)
        self.assertEqual(self.state(), "stopping")
        self.assertEqual(self.ok("info", "a1")["token"], "t1")
        self.assertIsNone(self.result(sid))

    def test_all_moves_every_live_agent_of_this_machine(self):
        self.started()
        self.ok("start", "a2", "--branch", "feat/a2", "--prompt", "준비")
        self.ok("start", "a3", "--branch", "feat/a3", "--prompt", "준비")
        self.ok("stop", "a3", "--force")  # 내려가 있다 — 옮길 것이 아니다
        self.git(self.root, "worktree", "add", "-q", "-b", "feat/plain", os.path.join(self.projects, "repo-plain"),
                 "tech/main")  # 이 플러그인으로 띄운 적 없는 작업 경로(홈 없음)
        # 옮길 것이 없으면 조용히 — 떠 있는 것마다 kept
        done = self.agent("rotate", "--all")
        self.assertEqual(done.returncode, 0, done.stderr)
        rows = json.loads(done.stdout)["agents"]
        self.assertEqual([(r["name"], r["result"], r["from"], r["to"], r["forced"]) for r in rows],
                         [("a1", "kept", "t1", None, False), ("a2", "kept", "t1", None, False)])
        self.busy()
        self.blocked()
        done = self.agent("rotate", "--all")
        self.assertEqual(done.returncode, 0, done.stderr)
        rows = json.loads(done.stdout)["agents"]
        self.assertEqual([(r["name"], r["result"], r["from"], r["to"], r["forced"]) for r in rows],
                         [("a1", "switched", "t1", "t2", True), ("a2", "switched", "t1", "t2", True)])
        self.assertTrue(all(r["reason"] for r in rows))
        self.assertEqual([self.ok("info", n)["token"] for n in ("a1", "a2", "a3")], ["t2", "t2", "t1"])
        self.assertEqual(self.state("a3"), "absent")
        # 막히지 않은 switch 는 쉴 때를 기다린다 — waiting
        self.set_usage(t1=0.1, t2=0.99)
        rows = json.loads(self.agent("rotate", "--all").stdout)["agents"]
        self.assertEqual([(r["name"], r["result"], r["to"], r["forced"]) for r in rows],
                         [("a1", "waiting", "t1", False), ("a2", "waiting", "t1", False)])
        rows = json.loads(self.agent("rotate", "--all").stdout)["agents"]  # 다시 불러도 겹쳐 걸지 않는다
        self.assertEqual([r["result"] for r in rows], ["waiting", "waiting"])

    def test_all_goes_on_after_a_failure(self):
        sid = self.started()["session_id"]
        self.ok("start", "a2", "--branch", "feat/a2", "--prompt", "준비")
        removed = subprocess.run([sys.executable, os.path.join(SCRIPTS, "agent_home", "main.py"),
                                  "token", "remove", "--id", sid, "--folder", self.folder,
                                  "--exec-prefix", json.dumps(["sh", "-c"])],
                                 env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(removed.returncode, 0, removed.stderr)
        self.busy()
        self.blocked()
        done = self.agent("rotate", "--all")
        self.assertEqual(done.returncode, 1, done.stderr)
        rows = json.loads(done.stdout)["agents"]
        self.assertEqual([(r["name"], r["result"]) for r in rows], [("a1", "failed"), ("a2", "switched")])
        self.assertIn("토큰 이름 기록이 없다", rows[0]["reason"])
        self.assertEqual(self.ok("info", "a2")["token"], "t2")

    def test_state_and_info_say_why_a_wait_stands(self):
        """기다림 스크립트가 걸려 있으면(stopping) state·info 의 pending 에 무엇을·왜·언제부터 기다리는지 — 몇 시간 stopping 으로
        서 있어도 왜인지 보이게. 확인 창 칸 waiting 과는 따로."""
        self.started()
        self.assertIsNone(self.ok("state", "a1")["pending"])
        self.busy()
        self.set_usage(t1=0.99, t2=0.1)  # 막히지 않은 switch — 쉴 때까지 기다린다
        got = self.ok("rotate", "a1")
        self.assertTrue(got["waiter"]["waiting"], got)
        for command in ("state", "info"):
            seen = self.ok(command, "a1")
            self.assertEqual(seen["state"], "stopping")
            pending = seen["pending"]
            self.assertEqual((pending["what"], pending["pid"]), ("rotate 대기", got["waiter"]["waiter_pid"]), pending)
            self.assertIn("busy — 쉴 때까지", pending["why"])
            self.assertIn("대상 토큰 t2", pending["why"])
            self.assertTrue(pending["since"].startswith("20"), pending)
        self.ok("stop", "a1", "--cancel")
        self.assertIsNone(self.ok("state", "a1")["pending"])

    def test_the_calling_session_does_not_turn_itself(self):
        """부른 세션(STUDIO_AGENT)이 대상 자신이면 rotate·restart 를 거절한다(종료 2) — 자기 세션에서 부르면 Claude 를 내리는 순간
        명령도 함께 죽어 띄움 스크립트가 토큰을 영영 기다린다. --all 은 자신을 빼고 나머지를 돌린다."""
        self.started()
        self.ok("start", "a2", "--branch", "feat/a2", "--prompt", "준비")
        self.busy()
        self.blocked()
        self.env["STUDIO_AGENT"] = "a1"  # a1 의 세션 안에서 부른 꼴
        for args in (("rotate", "a1"), ("restart", "a1"), ("restart", "a1", "--force")):
            done = self.agent(*args)
            self.assertEqual(done.returncode, 2, args)
            self.assertIn("자기 세션은 스스로 교대하지 않는다 — 살핌 프로세스나 다른 세션이 한다", done.stderr)
        self.assertEqual(self.ok("info", "a1")["token"], "t1")  # 아무것도 하지 않았다
        done = self.agent("rotate", "--all")
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        self.assertEqual([(r["name"], r["result"]) for r in got["agents"]], [("a2", "switched")])
        self.assertEqual(got["notices"], ["부른 세션(a1)은 뺐다"])
        self.assertEqual(self.ok("info", "a1")["token"], "t1")
        del self.env["STUDIO_AGENT"]
        got = json.loads(self.agent("rotate", "--all").stdout)  # 밖에서 부르면 a1 도
        self.assertEqual([(r["name"], r["result"]) for r in got["agents"]], [("a1", "switched"), ("a2", "kept")])
        self.assertEqual(got["notices"], [])

    def test_all_with_nothing_and_bad_arguments(self):
        done = self.agent("rotate", "--all")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["agents"], [])
        self.assertEqual(self.agent("rotate", "a1", "--all").returncode, 2)
        self.assertEqual(self.agent("rotate").returncode, 2)


class WatchTest(Base):
    """에이전트마다 살핌 프로세스 하나 — start 가 떼어 띄우고, 간격마다 자기 에이전트 하나만 rotate 하고, stop·discard·remove 가
    내린다. 이미 떠 있는 에이전트에는 그 에이전트를 대상으로 한 명령(state·info·send·rotate·restart, rotate --all)이 붙인다.
    시험은 간격을 짧게 준다(AGENTS_AGENT_WATCH_SECONDS — .env.test 값은 다른 시험을 흔들지 않게 길다)."""
    EVERY = "0.4"

    def setUp(self):
        super().setUp()
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = self.EVERY

    def watcher(self):
        """적힌 살핌 프로세스 pid(없으면 None). start 는 살핌 프로세스를 떼어 띄우고 바로 돌아온다 — 그것이 제 pid 를 적기까지는
        조금 걸리므로 처음 값은 wait_for(self.watcher) 로 기다린다(바로 읽어 None 을 집던 흔들림)."""
        path = os.path.join(self.home, "records", "watch.json")
        if not os.path.exists(path):
            return None
        with open(path) as f:
            return json.load(f)["pid"]

    def alive(self, pid):
        done = subprocess.run(["ps", "-o", "command=", "-p", str(pid)], stdout=subprocess.PIPE, universal_newlines=True)
        return done.returncode == 0 and WATCHER in done.stdout

    def watchers(self):
        """이 시험 자리(self.top)의 살핌 프로세스 pid 들."""
        done = subprocess.run(["pgrep", "-f", "%s.*%s" % (re.escape(WATCHER), re.escape(self.top))], stdout=subprocess.PIPE,
                              universal_newlines=True)
        return sorted(int(p) for p in done.stdout.split())

    def gone(self, pid):
        # SIGTERM 을 받은 살핌 프로세스는 하던 살핌을 마치고 끝난다 — 부하에서는 10초를 넘길 수 있어 넉넉히
        return wait_for(lambda: not self.alive(pid), 30)

    def log(self):
        path = os.path.join(self.home, "watch.log")
        if not os.path.exists(path):
            return ""
        with open(path) as f:
            return f.read()

    def inbox(self):
        path = os.path.join(self.bin, "inbox.log")
        if not os.path.exists(path):
            return ""
        with open(path) as f:
            return f.read()

    def test_start_attaches_one_watcher_that_stop_takes_down(self):
        got = self.started()
        pid = got["watch"]["pid"]
        self.assertEqual((got["watch"]["alive"], got["watch"]["every"]), (True, float(self.EVERY)))
        self.assertTrue(self.alive(pid))
        self.assertEqual(self.watcher(), pid)
        for _ in range(3):  # 다시 물어도 겹쳐 띄우지 않는다
            self.assertEqual(self.ok("state", "a1")["watch"], {"pid": pid, "alive": True, "every": float(self.EVERY)})
        self.assertEqual(self.ok("info", "a1")["watch"]["pid"], pid)
        time.sleep(1.5)  # 몇 번 살펴도(지금 토큰을 계속 써도 된다 — keep) 그대로
        self.assertEqual(self.watchers(), [pid])
        self.assertEqual(self.ok("info", "a1")["token"], "t1")
        self.ok("stop", "a1", "--force")
        self.assertTrue(self.gone(pid))
        self.assertIsNone(self.watcher())
        self.assertEqual(self.ok("state", "a1")["watch"], {"pid": None, "alive": False, "every": None})
        self.assertEqual(self.watchers(), [])  # 내려간 에이전트에는 붙이지 않는다
        self.assertIn("살핌 시작", self.log())
        self.assertIn("끝", self.log().splitlines()[-1])

    def test_watcher_moves_a_blocked_agent_by_itself_and_nudges_it(self):
        sid = self.started()["session_id"]
        pid = wait_for(self.watcher)
        self.set_status("busy")
        self.write("usage", {"t1": rejected(), "t2": usage(0.1)})
        self.assertTrue(wait_for(lambda: self.ok("info", "a1")["token"] == "t2"))
        self.assertEqual((self.runs()[-1]["token"], self.runs()[-1]["args"][-2:]), (TOKENS["t2"], ["--resume", sid]))
        self.assertTrue(wait_for(lambda: "토큰이 t1에서 t2로 바뀌어 다시 떴다 — 하던 일을 이어 가라." in self.inbox()))
        self.assertNotIn("coding", self.inbox())
        time.sleep(1.2)  # 다시 뜬 뒤에도 같은 살핌 프로세스가 이어 본다(옮긴 뒤 t2 는 keep)
        self.assertEqual((self.watcher(), self.watchers()), (pid, [pid]))
        self.assertEqual(self.ok("info", "a1")["token"], "t2")
        self.assertIn("t2", self.log())

    def test_watcher_lives_through_a_failure_and_logs_it_once(self):
        self.started()
        pid = wait_for(self.watcher)
        with open(self.files["usage"], "w") as f:
            f.write("{깨짐")  # 사용률을 못 읽는 일시 오류 — rotate 가 멈춘다
        self.assertTrue(wait_for(lambda: "실패" in self.log()))
        time.sleep(1.5)
        self.assertTrue(self.alive(pid))
        self.assertEqual(sum("실패" in line for line in self.log().splitlines()), 1)  # 같은 실패는 한 줄만
        self.set_status("busy")
        self.write("usage", {"t1": rejected(), "t2": usage(0.1)})
        self.assertTrue(wait_for(lambda: self.ok("info", "a1")["token"] == "t2"))
        self.assertEqual(self.watcher(), pid)

    def test_restart_and_rotate_renew_the_watcher_and_remove_ends_it(self):
        """손으로 부른 restart·rotate 는 살핌 프로세스도 지금 코드로 다시 붙인다(판을 반영한 뒤 restart 만으로 살핌도 새
        판이 되게, 전에는 떠 있는 살핌을 그대로 둬 stop → start 를 또 해야 했다): 떠 있던 것은 내리고 새로 띄운다 — 하나만 남는다.
        살핌이 스스로 부른 rotate 는 자기를 내리지 않는다(test_watcher_moves_a_blocked_agent_by_itself_and_nudges_it)."""
        self.started()
        pid = wait_for(self.watcher)
        self.ok("restart", "a1", "--force")
        self.assertTrue(self.gone(pid))
        new = wait_for(lambda: self.watcher() if self.watcher() not in (None, pid) else None)
        self.assertTrue(new and self.alive(new))
        self.assertEqual(self.watchers(), [new])
        self.ok("rotate", "a1")  # keep 이어도 갈아 태운다
        self.assertTrue(self.gone(new))
        newer = wait_for(lambda: self.watcher() if self.watcher() not in (None, new) else None)
        self.assertTrue(newer and self.alive(newer))
        self.assertEqual(self.watchers(), [newer])
        self.assertEqual(self.ok("remove", "a1", "--force")["then"], "remove")
        self.assertTrue(self.gone(newer))
        self.assertEqual(self.watchers(), [])

    def test_forced_restart_and_rotate_mark_relaunching_before_stopping_claude(self):
        """강제 restart·rotate 는 Claude 를 내리기 전에 '다시 띄우는 중'(starting) 표시를 건다 — 내린 뒤 다시 띄우기까지 표시가
        없으면 그 사이 살핌 프로세스가 두 번 잇따라 absent 를 보고 스스로 끝난다(토큰 교체·확인 창 알림을 조용히 잃는다)."""
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = "60"  # 손으로 부른 것만 보게
        sid = self.started()["session_id"]
        self.set_lines("term_snapshot", "1")

        def marks():
            names = sorted(n for n in os.listdir(self.bin) if n.startswith("term."))
            got = []
            for name in names:
                with open(os.path.join(self.bin, name)) as f:
                    got.append(json.loads(f.read()))
                os.remove(os.path.join(self.bin, name))
            return got
        self.ok("restart", "a1", "--force")
        got = marks()
        self.assertEqual([(m or {}).get("state") for m in got], ["starting"], got)
        self.assertEqual(self.state(), "idle")
        with open(os.path.join(self.home, "records", sid + ".json")) as f:
            self.assertNotIn("state", json.load(f))  # 다 띄운 뒤 표시는 지운다
        self.set_status("busy")
        self.write("usage", {"t1": rejected(), "t2": usage(0.1)})
        self.assertTrue(self.ok("rotate", "a1")["forced"])
        got = marks()
        self.assertEqual([(m or {}).get("state") for m in got], ["starting"], got)
        with open(os.path.join(self.home, "records", sid + ".json")) as f:
            self.assertNotIn("state", json.load(f))

    def test_discard_takes_down_a_watcher_that_is_still_there(self):
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = "60"  # 내려간 것을 스스로 알아차리기 전에
        self.started()
        pid = wait_for(self.watcher)
        self.assertTrue(pid and self.alive(pid))
        self.end_claude()
        self.ok("discard", "a1")
        self.assertTrue(self.gone(pid))

    def test_watcher_ends_by_itself_when_claude_is_gone(self):
        self.started()
        pid = wait_for(self.watcher)
        self.end_claude()  # Claude 만 스스로 끝났다(stop 을 거치지 않음)
        self.assertTrue(self.gone(pid))
        self.assertIsNone(self.watcher())
        self.assertIn("내려가", self.log().splitlines()[-1])

    def test_commands_attach_a_watcher_to_an_agent_that_has_none(self):
        self.started()
        for command in (["state", "a1"], ["info", "a1"], ["send", "a1", "안녕", "--from", "lead"], ["rotate", "a1"],
                        ["rotate", "--all"], ["restart", "a1"]):
            with self.subTest(command=command):
                old = wait_for(self.watcher)
                os.kill(old, 15)
                self.assertTrue(self.gone(old))
                self.ok(*command)
                new = wait_for(lambda: self.watcher() if self.watcher() != old and self.alive(self.watcher()) else None)
                self.assertTrue(new, command)
                self.assertEqual(self.watchers(), [new])
                self.assertTrue(wait_for(lambda: self.state() == "idle"))

    def test_rotate_says_whether_it_nudged(self):
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = "60"  # 손으로 부른 rotate 만 보게 — 살핌 프로세스는 그동안 움직이지 않는다
        sid = self.started()["session_id"]
        self.set_status("busy")
        self.write("usage", {"t1": rejected(), "t2": usage(0.1)})
        got = self.ok("rotate", "a1")
        self.assertEqual((got["forced"], got["nudged"]), (True, True))
        self.assertIn("[agent → a1] 토큰이 t1에서 t2로 바뀌어 다시 떴다 — 하던 일을 이어 가라.", self.inbox())
        self.assertEqual(self.ok("rotate", "a1")["nudged"], False)  # 옮기지 않았으면(keep) 보내지 않는다
        # 받을 수 없으면(소켓 없음) rotate 는 성공, nudged false 와 notices 한 줄
        self.set_lines("nosocket", "1")
        self.write("usage", {"t1": usage(0.1), "t2": rejected()})
        got = self.ok("rotate", "a1")
        self.assertEqual((got["forced"], got["to"], got["nudged"]), (True, "t1", False))
        self.assertTrue(any("글" in note for note in got["notices"]), got)
        self.assertEqual(self.ok("info", "a1")["token"], "t1")
        self.assertEqual((self.result(sid)["what"], self.result(sid)["outcome"]), ("rotate", "done"))

    def test_waited_rotate_nudges_after_the_relaunch(self):
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = "60"  # 손으로 부른 rotate 만 보게 — 살핌 프로세스는 그동안 움직이지 않는다
        sid = self.started()["session_id"]
        self.set_busy()
        self.set_usage(t1=0.99, t2=0.1)
        got = self.ok("rotate", "a1")
        self.assertEqual((got["forced"], got["nudged"]), (False, False))
        self.set_status("idle")
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "rotate"))
        self.assertIn("글", self.result(sid)["detail"])
        self.assertTrue(wait_for(lambda: "토큰이 t1에서 t2로" in self.inbox()))


HANDOFF_TEXT = ("곧 교대한다(세션을 내렸다가 다시 띄운다). 이어받을 사람이 알아야 할 것 — 지금 판단·알아낸 사실·버린 안·다음에 볼 것 — 을 "
                "네가 쓰는 기록 자리에 남기고, 저장소에 남길 결정은 그 문서에 적은 뒤 턴을 끝내라. 도는 하위 에이전트·백그라운드 셸은 세션과 "
                "함께 죽는다 — 끝내거나 세션 밖(nohup 등)으로 옮겨라. 교대는 그 일이 끝날 때까지(상한까지) 미룬다.")


class HandoffTest(Base):
    """교대 직전 인계 한 턴 — 쉴 때를 기다려 옮기는 rotate(기다림 스크립트)는 내리기 전에 그 세션에 인계 글을 보내고, 그 턴이 끝나
    다시 쉴 때(상한 안)까지 기다린 뒤 내린다. 막혀 바로 옮기는 길·세팅 빈 글·대화 기록 없음은 건너뛰고, 보내지 못하면 건너뛰고 적는다.
    가짜 claude 는 bin/turn 이 있으면 받은 글마다 그만큼 busy 로 적는다(턴 흉내)."""

    def setUp(self):
        super().setUp()
        self.set_lines("turn", "1.5")
        self.set_agent({"handoff_wait_seconds": 20})  # 턴(1.5초)이 넉넉히 들어가게 — 시험 조절 값(0.3초)은 턴을 흉내 내지 않는 시험 몫

    def inbox(self):
        path = os.path.join(self.bin, "inbox.log")
        if not os.path.exists(path):
            return ""
        with open(path) as f:
            return f.read()

    def waited(self, prompt=True):
        """떠 있는 a1 을 일하는 중(busy)에 rotate(문턱만 넘음 — 쉴 때 기다림)하고 쉬게 둔 뒤 결과 기록까지. (세션 id, rotate 결과, 결과 기록)."""
        if prompt:
            sid = self.started()["session_id"]
        else:
            sid = self.ok("start", "a1", "--branch", "feat/a1")["session_id"]  # 첫 지시 없음 — 대화 기록이 없다
        self.set_busy()
        self.set_usage(t1=0.99, t2=0.1)
        got = self.ok("rotate", "a1")
        self.set_status("idle")
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "rotate", 30))
        return sid, got, self.result(sid)

    def test_waited_rotate_hands_off_and_stops_only_after_that_turn(self):
        sid = self.started()["session_id"]
        runs = len(self.runs())
        self.set_busy()
        self.set_usage(t1=0.99, t2=0.1)
        # 지금 턴(busy)이 끝나기 전에는 글을 보내지 않는다(자기 세션에서 부른 rotate 는 이제 거절 — RotateTest
        # test_the_calling_session_does_not_turn_itself — 그래서 밖에서 부른 꼴)
        got = self.ok("rotate", "a1")
        self.assertTrue(got["waiter"]["waiting"])
        self.assertIsNone(got["handoff"])  # 쉴 때 기다림이 정한다 — 결과 기록·last 의 handoff
        time.sleep(0.6)
        self.assertNotIn("곧 교대한다", self.inbox())
        self.set_status("idle")
        self.assertTrue(wait_for(lambda: "곧 교대한다" in self.inbox()))
        self.assertEqual(len(self.runs()), runs)  # 인계 턴 동안은 아직 내리지 않았다
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "rotate", 30))
        last = self.result(sid)
        self.assertEqual(last["outcome"], "done", last)
        handoff = last["handoff"]
        self.assertEqual((handoff["sent"], handoff["finished"], handoff["skipped"]), (True, True, None), last)
        self.assertGreaterEqual(handoff["waited_seconds"], 1)
        self.assertFalse(os.path.exists(os.path.join(self.bin, "turn.cut")))  # 그 턴이 끝난 뒤에 내렸다
        self.assertIn("인계", last["detail"])
        self.assertIn("[agent → a1] " + HANDOFF_TEXT, self.inbox())
        self.assertEqual(self.ok("info", "a1")["token"], "t2")
        self.assertEqual(self.runs()[-1]["args"][-2:], ["--resume", sid])
        self.assertEqual(self.ok("state", "a1")["last"]["handoff"], handoff)

    def test_background_ending_before_the_turn_is_not_taken_for_the_turn(self):
        """뒤 감시만 도는(shell) 세션에 인계 글을 보낸 뒤, 그 글로 턴이 돌기 전에 뒤 작업이 끝나 shell→idle 로만 바뀌어도
        (statusUpdatedAt 은 바뀐다) 인계 턴이 끝난 것으로 보지 않는다 — 그 턴이 돌고 끝난 뒤에 내린다."""
        self.set_lines("turn_delay", "1.5")
        sid = self.started()["session_id"]
        self.set_busy()
        self.set_usage(t1=0.99, t2=0.1)
        self.ok("rotate", "a1")
        self.set_status("shell")  # 턴은 끝났고 뒤 감시만 돈다 — 쉼이라 인계 글이 간다
        self.assertTrue(wait_for(lambda: "곧 교대한다" in self.inbox()))
        self.set_status("idle")  # 글로 턴이 돌기 전에 뒤 작업이 끝났다
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "rotate", 30))
        last = self.result(sid)
        self.assertEqual(last["outcome"], "done", last)
        self.assertEqual((last["handoff"]["sent"], last["handoff"]["finished"]), (True, True), last)
        self.assertGreaterEqual(last["handoff"]["waited_seconds"], 2.5, last)  # 늦게 돈 턴(1.5초 뒤 1.5초)이 끝날 때까지
        self.assertFalse(os.path.exists(os.path.join(self.bin, "turn.cut")))  # 턴 도중·턴 전에 내리지 않았다

    def test_an_unknown_status_alone_is_not_taken_for_the_turn(self):
        """인계 글을 보낸 뒤 표에 없는 status(합친 상태 unknown)를 한 번 본 것만으로 턴이 돌았다고 치지 않는다 —
        턴의 근거는 busy·waiting 을 본 것(또는 같은 status 로 시각만 바뀐 것). 시각(since)을 고정해 둘째 근거를 막고, 턴 동안 unknown
        만 적게 하면 끝난 것으로 보지 않고 상한까지 기다린 뒤 내린다."""
        self.set_lines("turn", "1")
        self.set_lines("turn_status", "weird")
        self.set_agent({"handoff_wait_seconds": 3})
        sid = self.started()["session_id"]
        self.set_busy()
        self.set_lines("since", str(int(time.time() * 1000)))  # statusUpdatedAt 을 고정 — 둘째 근거(같은 status·다른 시각)를 막는다
        self.set_usage(t1=0.99, t2=0.1)
        self.ok("rotate", "a1")
        self.set_status("idle")
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "rotate", 30))
        last = self.result(sid)
        self.assertEqual(last["outcome"], "done", last)
        self.assertEqual((last["handoff"]["sent"], last["handoff"]["finished"]), (True, False), last)
        self.assertGreaterEqual(last["handoff"]["waited_seconds"], 3, last)
        self.assertIn("상한", last["detail"])

    def test_turn_past_the_cap_is_stopped_anyway_and_told_once(self):
        self.set_lines("turn", "hang")
        self.set_agent({"handoff_wait_seconds": 1})
        sid, _, last = self.waited()
        self.assertEqual(last["outcome"], "done", last)
        handoff = last["handoff"]
        self.assertEqual((handoff["sent"], handoff["finished"], handoff["skipped"]), (True, False, None), last)
        self.assertTrue(1 <= handoff["waited_seconds"] < 10, handoff)
        self.assertIn("상한", last["detail"])
        with open(os.path.join(self.bin, "turn.cut")) as f:
            self.assertIn(sid, f.read())  # 턴 도중에 내렸다
        info = self.ok("info", "a1")
        self.assertEqual(info["token"], "t2")
        self.assertTrue(any("인계 턴이 상한" in note for note in info["notices"]), info["notices"])
        self.assertFalse(any("인계 턴이 상한" in note for note in self.ok("info", "a1")["notices"]))  # 한 번만

    def test_blocked_rotate_moves_right_away_without_a_handoff(self):
        self.started()
        self.set_busy()
        self.write("usage", {"t1": rejected(), "t2": usage(0.1)})
        got = self.ok("rotate", "a1")
        self.assertTrue(got["forced"])
        handoff = got["handoff"]
        self.assertEqual((handoff["sent"], handoff["finished"], handoff["waited_seconds"]), (False, False, 0))
        self.assertIn("막혀", handoff["skipped"])
        self.assertNotIn("곧 교대한다", self.inbox())

    def test_empty_prompt_in_settings_turns_it_off(self):
        self.set_agent({"handoff_prompt": "", "handoff_wait_seconds": 20})
        _, _, last = self.waited()
        self.assertEqual(last["outcome"], "done", last)
        self.assertEqual((last["handoff"]["sent"], last["handoff"]["finished"]), (False, False))
        self.assertIn("handoff_prompt", last["handoff"]["skipped"])
        self.assertNotIn("곧 교대한다", self.inbox())
        self.assertEqual(self.ok("info", "a1")["token"], "t2")

    def test_prompt_from_settings(self):
        self.set_agent({"handoff_prompt": "기록 남기고 끝내라", "handoff_wait_seconds": 20})
        _, _, last = self.waited()
        self.assertEqual((last["handoff"]["sent"], last["handoff"]["finished"]), (True, True), last)
        self.assertIn("[agent → a1] 기록 남기고 끝내라", self.inbox())
        self.assertNotIn("곧 교대한다", self.inbox())

    def test_send_failure_skips_and_is_recorded(self):
        self.started()
        self.set_lines("nosocket", "1")  # 받은 편지함 소켓이 없다 — 글을 받을 수 없는 꼴
        sid = self.ok("info", "a1")["session_id"]
        self.set_busy()
        self.set_usage(t1=0.99, t2=0.1)
        self.ok("rotate", "a1")
        self.set_status("idle")
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "rotate", 30))
        last = self.result(sid)
        self.assertEqual(last["outcome"], "done", last)
        self.assertEqual((last["handoff"]["sent"], last["handoff"]["finished"]), (False, False))
        self.assertIn("보내지 못했다", last["handoff"]["skipped"])
        self.assertIn("인계", last["detail"])
        self.assertEqual(self.ok("info", "a1")["token"], "t2")

    def test_without_a_conversation_there_is_nothing_to_hand_off(self):
        _, _, last = self.waited(prompt=False)
        self.assertEqual(last["outcome"], "done", last)
        self.assertFalse(last["handoff"]["sent"])
        self.assertIn("대화 기록", last["handoff"]["skipped"])
        self.assertNotIn("곧 교대한다", self.inbox())

    def test_config_knows_the_handoff_entries(self):
        example = self.ok("config", "example")["agents"]["agent"]
        self.assertIn("handoff_prompt", example)
        self.assertIn("handoff_wait_seconds", example)
        self.set_agent({"handoff_prompt": "", "handoff_wait_seconds": 30})
        self.assertEqual(self.agent("config", "check").returncode, 0)
        self.set_agent({"handoff_prompt": 3, "handoff_wait_seconds": 0})
        done = self.agent("config", "check")
        self.assertEqual(done.returncode, 1, done.stdout)
        said = " ".join(json.loads(done.stdout)["problems"])
        self.assertIn("handoff_prompt", said)
        self.assertIn("handoff_wait_seconds", said)


class WorkWaitTest(Base):
    """세션 안에서 아직 도는 일(직계 자식 백그라운드 셸·끝나지 않은 하위 에이전트)이 있으면 기다림 스크립트(stop·restart·remove·rotate)는
    쉼 뒤에도 그 일이 끝날 때까지(상한 안) 내리지 않는다. 상한을 넘기면 내리고, 죽인 일을 결과·부모·다시 뜬 세션에 알린다.
    손으로 부른 명령은 결과 notices 에 미룬다고 알리고, --force 는 죽인 일을 알린다(교대가 긴 시험을 함께 죽이지 않게).
    가짜 claude 는 bin/work_shell 이 있으면 직계 자식으로 셸 스냅숏 표지가 든 셸을 띄우고, 지우면 그 셸이 끝난다."""

    def setUp(self):
        super().setUp()
        self.set_agent({"work_wait_seconds": 30})

    def inbox(self):
        path = os.path.join(self.bin, "inbox.log")
        if not os.path.exists(path):
            return ""
        with open(path) as f:
            return f.read()

    def work_on(self):
        self.set_lines("work_shell", "repo-a1")
        self.assertTrue(wait_for(lambda: os.path.exists(os.path.join(self.bin, "work.pid"))))

    def work_off(self):
        os.remove(os.path.join(self.bin, "work_shell"))

    def cut(self):
        return os.path.exists(os.path.join(self.bin, "work.cut"))

    def subagent(self, sid, name, body):
        """그 세션의 하위 에이전트 기록(<홈>/projects/<열쇠>/<세션>/subagents/agent-<id>.meta.json — 실측 자리)."""
        key = re.sub(r"[^A-Za-z0-9]", "-", self.runs()[-1]["cwd"])
        folder = os.path.join(self.home, "projects", key, sid, "subagents")
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "agent-%s.meta.json" % name), "w") as f:
            json.dump(body, f)

    def test_restart_waits_for_a_background_shell_then_stops(self):
        sid = self.started()["session_id"]
        runs = len(self.runs())
        self.work_on()
        got = self.ok("restart", "a1")
        self.assertTrue(got["waiting"], got)
        said = " ".join(got["notices"])
        self.assertIn("살아 있는 일", said)
        self.assertIn("long test", said)
        self.assertIn("--force", said)
        time.sleep(1.5)
        self.assertEqual(len(self.runs()), runs)  # 쉬고 있어도 일이 도는 동안은 내리지 않았다
        self.assertIsNone(self.result(sid))
        self.work_off()
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "restart", 30))
        last = self.result(sid)
        self.assertEqual(last["outcome"], "done", last)
        self.assertIn("살아 있는 일이 끝난 뒤", last["detail"])
        self.assertFalse(self.cut())
        self.assertEqual(len(self.runs()), runs + 1)

    def test_stop_waits_for_an_unfinished_subagent(self):
        sid = self.started()["session_id"]
        self.subagent(sid, "x1", {"description": "긴 검토", "requestShape": "background"})
        self.subagent(sid, "x2", {"description": "끝난 검토", "finished": True})
        got = self.ok("stop", "a1")
        said = " ".join(got["notices"])
        self.assertIn("긴 검토", said)
        self.assertNotIn("끝난 검토", said)
        time.sleep(1.5)
        self.assertEqual(self.state(), "stopping")
        self.subagent(sid, "x1", {"description": "긴 검토", "finished": True})
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "stop", 30))
        last = self.result(sid)
        self.assertEqual(last["outcome"], "done", last)
        self.assertIn("살아 있는 일이 끝난 뒤", last["detail"])
        self.assertEqual(self.state(), "absent")

    def test_rotate_hands_off_then_waits_for_work(self):
        sid = self.started()["session_id"]
        runs = len(self.runs())
        self.work_on()
        self.set_busy()
        self.set_usage(t1=0.99, t2=0.1)
        self.ok("rotate", "a1")
        self.set_status("idle")
        self.assertTrue(wait_for(lambda: "곧 교대한다" in self.inbox()))
        self.assertIn("하위 에이전트", self.inbox())  # 인계 글이 도는 일을 끝내거나 밖으로 옮기라고 한다
        time.sleep(1.5)
        self.assertEqual(len(self.runs()), runs)
        self.work_off()
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "rotate", 30))
        self.assertEqual(self.result(sid)["outcome"], "done")
        self.assertFalse(self.cut())
        self.assertEqual(self.ok("info", "a1")["token"], "t2")

    def test_past_the_cap_it_stops_and_tells_what_it_killed(self):
        self.set_agent({"work_wait_seconds": 1})
        self.hand_session("boss")  # 부모(손 세션) — 죽인 일을 알린다
        sid = self.started()["session_id"]
        self.work_on()
        self.ok("restart", "a1")
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "restart", 30))
        last = self.result(sid)
        self.assertEqual(last["outcome"], "done", last)
        self.assertIn("상한", last["detail"])
        self.assertIn("long test", last["detail"])
        self.assertTrue(self.cut())  # 그 일이 Claude 와 함께 죽었다
        self.assertTrue(wait_for(lambda: "[agent → boss]" in self.inbox() and "long test" in self.inbox()))
        self.assertTrue(wait_for(lambda: "[agent → a1]" in self.inbox() and "다시 돌려라" in self.inbox()))

    def test_without_work_it_stops_right_away(self):
        sid = self.started()["session_id"]
        got = self.ok("restart", "a1")
        self.assertFalse(any("살아 있는 일" in n for n in got.get("notices") or []), got)
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "restart", 10))
        self.assertNotIn("살아 있는 일", self.result(sid)["detail"])

    def test_force_kills_and_says_so(self):
        self.started()
        self.work_on()
        got = self.ok("restart", "a1", "--force")
        said = " ".join(got["notices"])
        self.assertIn("죽였다", said)
        self.assertIn("long test", said)
        self.assertTrue(self.cut())

    def test_blocked_rotate_moves_right_away_and_says_what_it_killed(self):
        self.hand_session("boss")
        self.started()
        self.work_on()
        self.set_busy()
        self.write("usage", {"t1": rejected(), "t2": usage(0.1)})
        got = self.ok("rotate", "a1")
        self.assertTrue(got["forced"])
        self.assertTrue(any("죽였다" in n and "long test" in n for n in got["notices"]), got["notices"])
        self.assertTrue(self.cut())
        self.assertTrue(wait_for(lambda: "[agent → boss]" in self.inbox() and "long test" in self.inbox()))

    def test_config_knows_the_work_entry(self):
        self.assertIn("work_wait_seconds", self.ok("config", "example")["agents"]["agent"])
        self.set_agent({"work_wait_seconds": 60})
        self.assertEqual(self.agent("config", "check").returncode, 0)
        self.set_agent({"work_wait_seconds": "x"})
        done = self.agent("config", "check")
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertIn("work_wait_seconds", " ".join(json.loads(done.stdout)["problems"]))


class GuardTest(Base):
    def test_failed_start_cleans_only_what_it_made(self):
        tokens = json.loads(json.dumps(self.parts["tokens"]))
        for entry in tokens.values():
            entry["policy"]["enabled"] = False
        self.write("tokens", tokens)
        done = self.agent("start", "a1", "--branch", "feat/a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("쓸 수 있는 토큰이 없다", done.stderr)
        self.assertFalse(os.path.exists(self.folder))
        self.assertFalse(self.branch_exists("feat/a1"))
        self.assertEqual(self.runs(), [])
        # 원래 있던 작업 경로는 그대로 둔다
        subprocess.run([sys.executable, os.path.join(os.path.dirname(PLUGIN_DIR),
                                                     "place", "src", "scripts", "workspace", "main.py"), "open", "a1", "--branch", "feat/a1"],
                       env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        done = self.agent("start", "a1")
        self.assertEqual(done.returncode, 2)
        self.assertTrue(os.path.isdir(self.folder))
        self.assertFalse(os.path.exists(self.home))  # 이번에 만든 홈은 치웠다

    def test_studio_skip_is_a_notice_of_start(self):
        # 모음 꼭대기를 못 찾으면 홈 열기는 건너뛰고 이어 가되, start 결과 notices 에 까닭을 알린다(조용히 넘어가지 않는다)
        self.env["AGENTS_AGENT_HOME_MARKETPLACE_DIR"] = self.top
        got = self.ok("start", "a1", "--branch", "feat/a1", "--prompt", "준비")
        self.assertEqual(got["state"], "idle")
        self.assertEqual((len(got["notices"]), got["studio"]), (1, "skipped"), got["notices"])
        self.assertTrue(got["notices"][0].startswith("studio 플러그인을 못 깔았다 — "), got["notices"])
        self.assertIn("모음 목록", got["notices"][0])

    def test_studio_install_failure_stops_start_and_says_what_was_left(self):
        # 모음은 더했는데 플러그인 하나가 실패: start 는 멈추고 무엇이 됐고 안 됐는지를 알린 뒤 이번에 연 작업 경로를 치운다
        self.set_lines("plugin_fail", "install coding-tools@studio")
        done = self.agent("start", "a1", "--branch", "feat/a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("플러그인 설치 실패", done.stderr)
        self.assertIn("plugin boom", done.stderr)
        self.assertIn("안 된 것: 플러그인 coding-tools@studio", done.stderr)
        self.assertIn("플러그인 tasks@studio", done.stderr.split("안 된 것")[0])  # 된 것 쪽
        self.assertIn("치움: 작업 경로", done.stderr)
        self.assertFalse(os.path.exists(self.folder))
        self.assertEqual(self.runs(), [])

    def old_branch(self, merged=True):
        """같은 이름의 옛 가지 feat/a1(워크트리 없음). merged 면 바탕에 다 들어 있고 바탕이 한 커밋 앞서 있다."""
        if merged:
            self.git(self.root, "branch", "feat/a1")
        else:
            self.git(self.root, "checkout", "-q", "-b", "feat/a1")
            self.git(self.root, "commit", "-q", "--allow-empty", "-m", "not in base")
        old = self.git(self.root, "rev-parse", "feat/a1")[1]
        self.git(self.root, "checkout", "-q", "tech/main")
        self.git(self.root, "commit", "-q", "--allow-empty", "-m", "newer on base")
        self.git(self.root, "checkout", "-q", "main")
        return old, self.git(self.root, "rev-parse", "tech/main")[1]

    def test_start_takes_over_an_old_merged_branch_and_says_so(self):
        self.set_lines("plugin_writes", "1")  # 진짜처럼 켠 것을 그 홈에 적는다 — 아니면 빠짐 알림(agent fill)이 notices 에 붙는다
        old, tip = self.old_branch()
        got = self.ok("start", "a1", "--branch", "feat/a1", "--base", "tech/main", "--prompt", "준비")
        self.assertEqual((got["state"], got["made"]), ("idle", ["workspace", "home"]))
        self.assertEqual(self.git(self.root, "rev-parse", "feat/a1")[1], tip)
        self.assertEqual(len(got["notices"]), 2, got["notices"])  # 둘째는 있던 모음 알림
        self.assertIn("이미 있던 가지 feat/a1(다 합쳐짐)를 tech/main 끝으로 옮겨 열었다", got["notices"][0])
        self.assertIn(old[:12], got["notices"][0])

    def test_start_stops_on_an_old_branch_with_commits_not_in_base(self):
        old, _ = self.old_branch(merged=False)
        done = self.agent("start", "a1", "--branch", "feat/a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("tech/main 에 없는 커밋 1개", done.stderr)
        self.assertIn("그대로 여는 길은 없다", done.stderr)
        self.assertEqual(self.git(self.root, "rev-parse", "feat/a1")[1], old)
        self.assertFalse(os.path.exists(self.folder))

    def test_failed_start_puts_a_taken_over_branch_back_and_keeps_it(self):
        old, _ = self.old_branch()
        tokens = json.loads(json.dumps(self.parts["tokens"]))
        for entry in tokens.values():
            entry["policy"]["enabled"] = False
        self.write("tokens", tokens)
        done = self.agent("start", "a1", "--branch", "feat/a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("쓸 수 있는 토큰이 없다", done.stderr)
        self.assertIn("작업 경로(가지 feat/a1 는 지우지 않고 %s 로 되돌림)" % old[:12], done.stderr)
        self.assertFalse(os.path.exists(self.folder))
        self.assertTrue(self.branch_exists("feat/a1"))  # 만든 것이 아니므로 지우지 않는다
        self.assertEqual(self.git(self.root, "rev-parse", "feat/a1")[1], old)

    def test_start_without_branch_or_with_other_branch_stops(self):
        done = self.agent("start", "a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("--branch", done.stderr)
        self.started()
        self.ok("stop", "a1", "--force")
        done = self.agent("start", "a1", "--branch", "feat/other")
        self.assertEqual(done.returncode, 2)
        self.assertIn("다른 브랜치", done.stderr)

    def test_discard_needs_absent_and_a_closable_workspace(self):
        self.started()
        done = self.agent("discard", "a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("absent", done.stderr)
        self.ok("stop", "a1", "--force")
        self.assertEqual(len(self.closes()), 1)  # stop 이 탭을 닫았다
        self.git(self.folder, "commit", "-q", "--allow-empty", "-m", "not merged")
        done = self.agent("discard", "a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("아무것도 치우지 않았다", done.stderr)
        self.assertTrue(os.path.isdir(self.home))
        self.assertEqual(len(self.closes()), 1)
        self.assertTrue(self.branch_exists("feat/a1"))
        self.git(self.root, "branch", "-f", "tech/main", "feat/a1")
        got = self.ok("discard", "a1")
        self.assertEqual((got["home"], got["branch"], len(got["tabs"])), (True, "feat/a1", 1))
        self.assertFalse(os.path.exists(self.folder))

    def test_state_and_info_when_nothing(self):
        self.assertEqual(self.state("zz"), "absent")
        info = self.ok("info", "zz")
        self.assertEqual((info["exists"], info["home"], info["token"]), (False, None, None))
        self.assertEqual(self.agent("rotate", "zz").returncode, 2)


class AnchorTest(Base):
    """에이전트 탭은 띄운 쪽의 Orca 워크트리 아래에 건다 — 부른 자리(cwd)의 꼭대기 → 본 저장소 자리 → 없으면 멈춤."""

    def lead(self):
        lead = os.path.join(self.top, "lead")
        os.makedirs(os.path.join(lead, "sub"))
        self.git(lead, "init", "-q", "-b", "main")
        self.caller = os.path.join(lead, "sub")
        return lead

    def test_tab_under_the_callers_orca_worktree(self):
        lead = self.lead()
        self.set_lines("visible", lead, self.root)
        got = self.started()
        self.assertEqual(self.creates()[0][2:4], ["--worktree", "path:" + lead])
        self.assertEqual((got["anchor"], got["worktree"]), (lead, lead))
        self.assertEqual(self.runs()[0]["cwd"], self.folder)  # 탭은 리드 쪽, Claude 는 에이전트 작업 경로

    def test_relaunch_keeps_the_old_tabs_worktree(self):
        # 리드 아래 뜬 에이전트를 살핌 프로세스(cwd = 에이전트 작업 경로 — Orca 에 안 보임)가 교대·다시 띄움으로 새 탭에
        # 이어 띄워도, 새 탭은 본 저장소가 아니라 옛 탭이 걸려 있던 리드 워크트리 아래(결함)
        lead = self.lead()
        self.set_lines("visible", lead, self.root)
        sid = self.started()["session_id"]
        self.caller = self.folder
        self.end_claude()
        self.old_launcher(sid)  # 새 탭을 열게(옛 판 띄움 스크립트)
        again = self.ok("start", "a1")
        self.assertEqual((again["tab"], again["replaced_reason"], again["anchor"]), ("new", "launcher", lead))
        self.assertEqual(self.creates()[-1][2:4], ["--worktree", "path:" + lead])
        self.old_launcher(sid)
        self.ok("restart", "a1", "--force")
        self.assertEqual(self.creates()[-1][2:4], ["--worktree", "path:" + lead])
        self.old_launcher(sid)
        self.set_usage(t1=0.99, t2=0.1)
        count = len(self.creates())
        self.ok("rotate", "a1")
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "rotate"))
        self.assertEqual(self.result(sid)["outcome"], "done")
        self.assertEqual(len(self.creates()), count + 1)
        self.assertEqual(self.creates()[-1][2:4], ["--worktree", "path:" + lead])

    def old_launcher(self, sid):
        with open(os.path.join(self.home, "worker-thread", sid, "version"), "w") as f:
            f.write("0123456789ab\n")

    def test_falls_back_to_the_project_root(self):
        self.lead()  # 부른 자리는 git 저장소지만 Orca 에 안 보인다
        got = self.started()
        self.assertEqual(self.creates()[0][2:4], ["--worktree", "path:" + self.root])
        self.assertEqual(got["anchor"], self.root)

    def test_no_orca_worktree_stops_before_making_anything(self):
        lead = self.lead()
        self.set_lines("visible")
        done = self.agent("start", "a1", "--branch", "feat/a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("탭을 걸 Orca 워크트리가 없다", done.stderr)
        self.assertIn(lead, done.stderr)  # 어디를 봤는지
        self.assertIn(self.root, done.stderr)
        self.assertFalse(os.path.exists(self.folder))
        self.assertFalse(self.branch_exists("feat/a1"))
        self.assertEqual((self.creates(), self.runs()), ([], []))

    def test_orphaned_tab_after_open_fails_and_cleans(self):
        self.env["FAKE_ORPHAN_ALL"] = "1"
        done = self.agent("start", "a1", "--branch", "feat/a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("orphaned", done.stderr)
        self.assertIn("치움", done.stderr)
        self.assertEqual(len(self.creates()), 1)
        self.assertEqual(len(self.closes()), 1)
        self.assertEqual(self.runs(), [])  # 토큰은 걸리지 않은 탭에 닿지 않았다
        self.assertFalse(os.path.exists(self.folder))
        self.assertFalse(self.branch_exists("feat/a1"))

    def test_orphaned_old_tab_is_replaced_on_start_and_restart(self):
        sid = self.started()["session_id"]
        self.end_claude()  # stop 은 탭을 닫으므로, 기다리는 옛 탭은 Claude 만 끝난 꼴로 만든다
        old = self.ok("info", "a1")["handle"]
        self.set_lines("orphaned", old)  # 이 결함으로 만들어진 옛 탭
        again = self.ok("start", "a1")
        self.assertEqual((again["session_id"], again["resumed"], again["tab"], again["replaced"],
                          again["replaced_reason"]), (sid, True, "new", old, "hidden"))
        self.assertEqual([c[3] for c in self.closes()], [old])
        self.assertEqual(len(self.creates()), 2)
        self.assertEqual(self.runs()[-1]["args"][-2:], ["--resume", sid])
        self.assertEqual(self.runs()[-1]["cwd"], self.folder)
        new = self.ok("info", "a1")["handle"]
        self.assertNotEqual(new, old)
        # 걸린 탭은 그대로 다시 쓴다
        self.end_claude()
        self.assertEqual(self.ok("start", "a1")["tab"], "reused")
        # restart 도 같은 길: 고치기 전의 꼴(작업 경로에 건 탭 — orphaned 는 아니지만 사이드바에 없음)이면 닫고 새로
        with open(os.path.join(self.bin, "tabs")) as f:
            rows = f.read().replace("%s\t%s\n" % (new, self.root), "%s\t%s\n" % (new, self.folder))
        self.set_lines("tabs", *rows.splitlines())
        self.ok("restart", "a1", "--force")
        self.assertEqual(self.state(), "idle")
        self.assertEqual([c[3] for c in self.closes()], [old, new])
        self.assertEqual(len(self.creates()), 3)
        self.assertNotIn(self.ok("info", "a1")["handle"], (old, new))

    def old_launcher(self, sid):
        """기다리는 띄움 스크립트를 옛 판으로 흉내 낸다(판 표시를 다른 값으로)."""
        with open(os.path.join(self.home, "worker-thread", sid, "version"), "w") as f:
            f.write("0123456789ab\n")

    def test_old_launcher_is_replaced_on_start_restart_and_rotate(self):
        sid = self.started()["session_id"]
        self.end_claude()
        old = self.ok("info", "a1")["handle"]
        # start 의 이어 띄움
        self.old_launcher(sid)
        again = self.ok("start", "a1")
        self.assertEqual((again["session_id"], again["tab"], again["replaced"], again["replaced_reason"]),
                         (sid, "new", old, "launcher"))
        self.assertEqual(self.runs()[-1]["args"][-2:], ["--resume", sid])
        second = self.ok("info", "a1")["handle"]
        self.assertNotEqual(second, old)  # 새 손잡이를 적었다
        # restart(바로)
        self.old_launcher(sid)
        self.ok("restart", "a1", "--force")
        self.assertEqual(self.state(), "idle")
        third = self.ok("info", "a1")["handle"]
        self.assertNotIn(third, (old, second))
        # rotate: 토큰을 바꿔 이어 띄울 때도
        self.old_launcher(sid)
        self.set_usage(t1=0.99, t2=0.1)
        count = len(self.runs())
        self.ok("rotate", "a1")
        self.assertTrue(wait_for(lambda: len(self.runs()) == count + 1 and self.state() == "idle"))
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "rotate"))
        self.assertEqual(self.result(sid)["outcome"], "done")
        self.assertNotIn(self.ok("info", "a1")["handle"], (old, second, third))
        self.assertEqual([c[3] for c in self.closes()], [old, second, third])
        self.assertEqual(self.runs()[-1]["args"][-2:], ["--resume", sid])


class PinnedAnchorTest(Base):
    """--anchor 로 정한 닻: 이번 띄움의 닻이고, 기록에 남아 이후 이어 띄우기의 닻으로 옛 탭의 워크트리보다 먼저.
    차례: --anchor > 기록된 닻 > 옛 탭의 워크트리 > 부른 자리(cwd) → 본 저장소 자리."""

    def worktree(self, name):
        path = os.path.join(self.top, name)
        os.makedirs(path)
        self.git(path, "init", "-q", "-b", "main")
        return path

    def setUp(self):
        Base.setUp(self)
        self.lead = self.worktree("lead")
        self.other = self.worktree("other")
        self.set_lines("visible", self.lead, self.other, self.root)
        self.record = os.path.join(self.home, "records", "anchor.json")

    def kept(self):
        if not os.path.exists(self.record):
            return None
        with open(self.record) as f:
            return json.load(f)["anchor"]

    def tab_at(self, path):
        """기록된 탭을 path 에 걸린 꼴로 바꾼다(가짜 orca 의 탭 목록)."""
        handle = self.ok("info", "a1")["handle"]
        with open(os.path.join(self.bin, "tabs")) as f:
            rows = [r for r in f.read().splitlines() if not r.startswith(handle + "\t")]
        self.set_lines("tabs", *(rows + ["%s\t%s" % (handle, path)]))
        return handle

    def test_start_anchor_is_used_and_kept(self):
        self.caller = self.lead  # 부른 자리보다 --anchor 가 먼저
        got = self.ok("start", "a1", "--branch", "feat/a1", "--anchor", os.path.join(self.other, "."))
        self.assertEqual((got["anchor"], got["worktree"]), (self.other, self.other))
        self.assertEqual(self.creates()[-1][2:4], ["--worktree", "path:" + self.other])
        self.assertEqual(self.kept(), self.other)
        self.assertEqual(self.runs()[-1]["cwd"], self.folder)  # Claude 는 에이전트 작업 경로

    def test_kept_anchor_beats_the_old_tabs_worktree(self):
        sid = self.started()["session_id"]  # 본 저장소 아래
        old = self.tab_at(self.lead)  # 옛 탭은 리드 아래(보임) — 기록 없으면 이 자리를 잇는다
        self.end_claude()
        self.ok("restart", "a1", "--anchor", self.other, "--force")
        self.assertEqual(self.state(), "idle")
        self.assertEqual(self.creates()[-1][2:4], ["--worktree", "path:" + self.other])
        self.assertIn(old, [c[3] for c in self.closes()])
        self.assertEqual(self.kept(), self.other)
        # 기록된 닻은 다음 이어 띄우기에도 — 옛 탭이 다른 보이는 자리에 걸려 있어도 기록된 닻 아래로 옮긴다
        moved = self.tab_at(self.lead)
        count = len(self.creates())
        self.ok("restart", "a1", "--force")
        self.assertEqual(self.state(), "idle")
        self.assertEqual(len(self.creates()), count + 1)
        self.assertEqual(self.creates()[-1][2:4], ["--worktree", "path:" + self.other])
        self.assertIn(moved, [c[3] for c in self.closes()])
        self.assertEqual(self.runs()[-1]["args"][-2:], ["--resume", sid])
        # 교대(rotate)도 기록된 닻 아래
        moved = self.tab_at(self.lead)
        self.set_usage(t1=0.99, t2=0.1)
        count = len(self.creates())
        self.ok("rotate", "a1")
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "rotate"))
        self.assertEqual(self.result(sid)["outcome"], "done")
        self.assertEqual(len(self.creates()), count + 1)
        self.assertEqual(self.creates()[-1][2:4], ["--worktree", "path:" + self.other])

    def test_restart_moves_a_running_session_under_the_new_anchor(self):
        sid = self.started()["session_id"]
        old = self.ok("info", "a1")["handle"]
        self.ok("restart", "a1", "--anchor", self.lead)  # 기다림 스크립트 길(떠 있는 세션 — 쉬면 내리고 이어 띄움)
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "restart"))
        self.assertEqual(self.result(sid)["outcome"], "done", self.result(sid))
        self.assertEqual(self.state(), "idle")
        self.assertEqual(self.creates()[-1][2:4], ["--worktree", "path:" + self.lead])
        self.assertEqual([c[3] for c in self.closes()], [old])  # 옛 탭은 닫았다
        self.assertNotEqual(self.ok("info", "a1")["handle"], old)
        self.assertEqual(self.runs()[-1]["args"][-2:], ["--resume", sid])  # 같은 대화
        self.assertEqual(self.kept(), self.lead)

    def test_given_anchor_beats_the_kept_one(self):
        self.ok("start", "a1", "--branch", "feat/a1", "--anchor", self.other)
        self.ok("restart", "a1", "--anchor", self.lead, "--force")
        self.assertEqual(self.creates()[-1][2:4], ["--worktree", "path:" + self.lead])
        self.assertEqual(self.kept(), self.lead)

    def test_invisible_anchor_is_refused_before_anything(self):
        hidden = self.worktree("hidden")  # git 작업 경로지만 Orca 에 안 보인다
        for path, why in ((hidden, "Orca 에 안 보임"), (os.path.join(self.top, "nowhere"), "git 작업 경로가 아님")):
            done = self.agent("start", "a1", "--branch", "feat/a1", "--anchor", path)
            self.assertEqual(done.returncode, 2, done.stdout)
            self.assertIn("--anchor %s" % path, done.stderr)
            self.assertIn(why, done.stderr)
            # Orca 에 안 보이는 git 작업 경로면 까닭(Orca 가 모른다)과 길(Orca 관리 워크트리)을 함께
            self.assertEqual("Orca 가 이 워크트리를 모른다" in done.stderr, path == hidden)
            self.assertEqual("orca worktree create" in done.stderr, path == hidden)
            self.assertFalse(os.path.exists(self.folder))
            self.assertFalse(self.branch_exists("feat/a1"))
            self.assertEqual((self.creates(), self.runs()), ([], []))
        # 떠 있는 에이전트의 restart 도 내리기 전에 멈춘다
        self.started()
        done = self.agent("restart", "a1", "--anchor", hidden, "--force")
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertIn("Orca 에 안 보임", done.stderr)
        self.assertEqual((self.state(), len(self.creates()), self.closes()), ("idle", 1, []))
        self.assertIsNone(self.kept())

    def test_kept_anchor_gone_falls_back_with_a_notice(self):
        self.ok("start", "a1", "--branch", "feat/a1", "--anchor", self.other)
        self.ok("stop", "a1", "--force")
        self.set_lines("visible", self.lead, self.root)  # 기록된 닻이 Orca 에서 사라졌다
        self.caller = self.lead
        got = self.ok("start", "a1")
        self.assertEqual(got["anchor"], self.lead)
        self.assertTrue(any(self.other in t and "기록된 닻" in t for t in got["notices"]), got["notices"])
        self.assertEqual(self.kept(), self.other)  # 기록은 그대로(지우는 것은 --anchor '')

    def test_empty_anchor_clears_the_record(self):
        self.ok("start", "a1", "--branch", "feat/a1", "--anchor", self.other, "--prompt", "준비")  # 이을 대화가 있게
        old = self.tab_at(self.lead)
        self.end_claude()
        self.ok("restart", "a1", "--anchor", "", "--force")
        self.assertIsNone(self.kept())
        self.assertNotIn(old, [c[3] for c in self.closes()])  # 기존 규칙 — 옛 탭(리드 아래)을 그대로 다시 쓴다
        self.ok("stop", "a1", "--force")
        self.ok("start", "a1", "--anchor", "")  # 기록이 없어도 된다
        self.assertEqual(self.creates()[-1][2:4], ["--worktree", "path:" + self.root])


def open_tty(test, argv, env=None, cwd=None):
    """진짜 pty 하나에 argv 를 그 pty 를 제어 터미널로 가진 새 세션 우두머리로 띄운다(탭의 셸 흉내). (master, pid, tty 경로).
    끝나면 바로 거두고, 시험이 끝나면 그 pid 로만 끝낸다(HUP 먼저 — 대화형 셸은 SIGTERM 을 무시한다)."""
    import fcntl
    import pty
    import signal
    import termios
    master, slave = pty.openpty()
    tty = os.ttyname(slave)
    pid = os.fork()
    if pid == 0:
        try:
            for sig in (signal.SIGINT, signal.SIGQUIT, signal.SIGTSTP, signal.SIGTTIN, signal.SIGTTOU):
                signal.signal(sig, signal.SIG_DFL)
            os.setsid()
            fcntl.ioctl(slave, termios.TIOCSCTTY, 0)
            for fd in (0, 1, 2):
                os.dup2(slave, fd)
            os.close(master)
            os.close(slave)
            if cwd:
                os.chdir(cwd)
            os.execve(argv[0], argv, env or dict(os.environ))
        finally:
            os._exit(127)
    os.close(slave)
    stop, ended = threading.Event(), threading.Event()

    def drain():
        import select
        while not stop.is_set():
            try:
                if select.select([master], [], [], 0.1)[0] and not os.read(master, 4096):
                    break
            except OSError:
                break

    def reap():
        try:
            os.waitpid(pid, 0)
        except OSError:
            pass
        ended.set()
    for target in (drain, reap):
        one = threading.Thread(target=target)
        one.daemon = True
        one.start()

    def cleanup():
        for sig in (1, 15, 9):
            if ended.is_set():
                break
            try:
                os.kill(pid, sig)
            except OSError:
                break
            ended.wait(2)
        stop.set()
        os.close(master)
    test.addCleanup(cleanup)
    return master, pid, tty


def tty_args(tty):
    """그 tty 에 붙은 프로세스들의 명령 줄(좀비 빼고)."""
    done = subprocess.run(["ps", "-o", "stat=,args=", "-t", tty[len("/dev/"):]], stdout=subprocess.PIPE,
                          universal_newlines=True)
    return [row.split(None, 1)[1] for row in done.stdout.splitlines()
            if row.split() and not row.split()[0].startswith("Z") and len(row.split(None, 1)) > 1]


def presets_with(test, **change):
    """worker-thread 터미널 프리셋 파일을 바꿔 끼운다 — orca 프리셋의 칸을 change 로 고친 사본."""
    with open(os.path.join(SRC, "presets", "terminals.json")) as f:
        conf = json.load(f)
    conf["presets"]["orca"].update(change)
    path = os.path.join(test.top, "terminals.json")
    with open(path, "w") as f:
        json.dump(conf, f)
    test.env["AGENTS_WORKER_THREAD_TERMINALS_FILE"] = path


ORCA_TTY = ["orca", "terminal", "tty", "--terminal", "{handle}"]  # 시험용: tty 동작을 더한 프리셋(가짜 orca 의 terminal tty)


class OldTabTest(Base):
    """띄움 스크립트가 끝났는데(탭에 셸만) 기록에 손잡이가 남은 옛 탭 — 다시 띄우면 새 탭이 뜬 뒤, 셸만 남았을 때만 닫는다."""

    def crashed_launcher(self):
        """Claude 가 끝나고 띄움 스크립트도 끝난 꼴(사람이 띄움 스크립트를 끊음 등) — 탭은 목록에 남는다. (세션 id, 옛 손잡이)."""
        sid = self.started()["session_id"]
        self.end_claude()
        launch = os.path.join(self.home, "worker-thread", sid)
        with open(os.path.join(launch, "pid")) as f:
            launcher = int(f.read().strip())  # 이 시험의 가짜 터미널이 띄운 띄움 스크립트
        os.kill(launcher, 15)
        self.assertTrue(wait_for(lambda: subprocess.run(["kill", "-0", str(launcher)],
                                                        stderr=subprocess.DEVNULL).returncode != 0))
        return sid, self.ok("info", "a1")["handle"]

    def test_start_closes_the_old_tab_when_only_a_shell_is_left(self):
        presets_with(self, tty=ORCA_TTY)
        _, shell, tty = open_tty(self, ["/bin/sh"], dict(self.env, PS1="$ "))
        sid, old = self.crashed_launcher()
        self.set_lines("tty." + old, tty)
        self.set_lines("pty." + old, str(shell))  # 탭의 프로세스는 남은 셸 — 살아 있어 탭까지 닫힌다
        self.set_lines("tabs", *(open(os.path.join(self.bin, "tabs")).read().splitlines() + ["term_hand\t" + self.top]))
        got = self.ok("start", "a1")
        self.assertEqual((got["session_id"], got["tab"]), (sid, "new"))
        self.assertTrue(got["old_tab"]["closed"])
        self.assertEqual([c[3] for c in self.closes()], [old])  # 기록에 없는 손 탭(term_hand)은 그대로
        self.assertNotEqual(self.ok("info", "a1")["handle"], old)
        creates = [i for i, c in enumerate(self.orca()) if c[:2] == ["terminal", "create"]]
        closes = [i for i, c in enumerate(self.orca()) if c[:2] == ["terminal", "close"]]
        self.assertLess(creates[-1], closes[-1])  # 새 탭을 연 뒤에 닫았다
        self.ok("stop", "a1", "--force")

    def test_start_keeps_the_old_tab_when_the_terminal_cannot_tell(self):
        _, old = self.crashed_launcher()
        got = self.ok("start", "a1")
        self.assertEqual(got["old_tab"]["kept"], "unknown")
        self.assertTrue(any(old in n and "확인할 수 없어" in n for n in got["notices"]), got["notices"])
        self.assertEqual(self.closes(), [])
        self.ok("stop", "a1", "--force")

    def test_restart_keeps_an_old_tab_with_something_running(self):
        presets_with(self, tty=ORCA_TTY)
        master, _, tty = open_tty(self, ["/bin/sh"], dict(self.env, PS1="$ "))
        os.write(master, b"sleep 30\n")
        self.assertTrue(wait_for(lambda: any(a.startswith("sleep") for a in tty_args(tty))))
        _, old = self.crashed_launcher()
        self.set_lines("tty." + old, tty)
        got = self.ok("restart", "a1", "--force")  # 내려가 있던 에이전트 — restart 는 start 로 잇는다(결과는 done)
        notices = (got.get("notices") or []) + ((got.get("done") or {}).get("notices") or [])
        self.assertTrue(any(old in n and "sleep 30" in n for n in notices), got)
        self.assertEqual(self.closes(), [])
        self.ok("stop", "a1", "--force")

    def test_after_stop_start_skips_the_closed_tab_quietly(self):
        self.started()
        self.ok("stop", "a1", "--force")  # 탭을 닫았다 — 기록의 손잡이는 이제 없는 탭
        got = self.ok("start", "a1")
        self.assertTrue(got["old_tab"]["gone"])
        self.assertFalse(any("탭" in n and "닫지 않았다" in n for n in got["notices"]), got["notices"])
        self.assertEqual(len(self.closes()), 1)
        self.ok("stop", "a1", "--force")


class HandTest(Base):
    """같은 기기에서도 기준은 '자식 자리에 없으면' — 기기를 견주지 않는다."""

    def disable_tokens(self):
        tokens = json.loads(json.dumps(self.parts["tokens"]))
        for entry in tokens.values():
            entry["policy"]["enabled"] = False
        self.write("tokens", tokens)

    def test_same_machine_without_the_settings_file_gets_it(self):
        os.remove(self.child_settings)
        got = self.ok("start", "a1", "--branch", "feat/a1", "--prompt", "준비")
        self.assertEqual((got["settings"], got["made"]), ("handed", ["workspace", "settings", "home"]))
        self.assertIn("세팅 파일을 자식 자리에 물려주었다(처음 한 번 — 그 뒤는 그 자리에서 따로 관리한다)", got["notices"])
        with open(self.files["settings"], "rb") as f, open(self.child_settings, "rb") as g:
            self.assertEqual(g.read(), f.read())
        self.assertEqual(os.stat(self.child_settings).st_mode & 0o777, 0o600)
        self.ok("stop", "a1", "--force")

    def test_same_machine_failed_start_takes_back_the_handed_file_only(self):
        os.remove(self.child_settings)
        self.disable_tokens()
        done = self.agent("start", "a1", "--branch", "feat/a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("물려준 세팅 파일", done.stderr)
        self.assertFalse(os.path.exists(self.child_settings))
        self.assertTrue(os.path.isdir(os.path.dirname(self.child_settings)))  # 있던 폴더는 남는다

    def test_reading_the_very_file_of_the_child_place_is_present_and_never_taken_back(self):
        # 부모가 읽는 파일이 바로 자식 자리의 파일(같은 실제 경로) — 있음으로 끝나고 자기 자신을 덮거나 치우지 않는다
        self.disable_tokens()  # 실패하는 start — 치우기에 그 파일이 들지 않는지 본다
        self.env["STUDIO_SETTINGS"] = self.child_settings
        shutil.copy(self.files["settings"], self.child_settings)
        with open(self.child_settings, "rb") as f:
            before = f.read()
        done = self.agent("start", "a1", "--branch", "feat/a1")
        self.assertEqual(done.returncode, 2)
        self.assertNotIn("물려준 세팅 파일", done.stderr)
        with open(self.child_settings, "rb") as f:
            self.assertEqual(f.read(), before)

    def test_same_machine_without_the_marketplace_gets_it(self):
        kit = os.path.join(self.top, "kits", "other-kit")
        shutil.copytree(self.local_kit, kit)
        self.git(kit, "init", "-q", "-b", "main")
        self.env["AGENTS_AGENT_HOME_MARKETPLACE_DIR"] = kit
        got = self.ok("start", "a1", "--branch", "feat/a1", "--prompt", "준비")
        target = os.path.join(self.projects, "other-kit")
        self.assertEqual((got["studio"], got["made"]), ("handed", ["workspace", "home", "studio"]))
        self.assertIn("모음을 자식 자리에 물려주었다(%s)" % target, got["notices"])
        self.assertTrue(os.path.isfile(os.path.join(target, ".claude-plugin", "marketplace.json")))
        self.assertFalse(os.path.exists(os.path.join(target, ".git")))
        self.ok("stop", "a1", "--force")


class FarBase(Base):
    """다른 기기 far(가짜 ssh) — 그 기기의 본 저장소는 <far>/repo(이 저장소를 복제한 것), 부모의 모음은 작은 가짜 모음."""

    def setUp(self):
        super().setUp()
        self.far = os.path.join(self.top, "far")
        os.makedirs(self.far)
        self.far_root = os.path.join(self.far, "repo")
        self.git(self.far, "clone", "-q", self.root, self.far_root)
        self.git(self.far_root, "branch", "tech/main", "origin/tech/main")
        machines = {"me": box("127.0.0.1", self.projects), "far": box("192.0.2.9", self.far)}
        machines["far"]["from"] = {"me": {"key": os.devnull, "host": None, "port": None}}
        self.write("machines", machines)
        lead = os.path.join(self.top, "lead")
        os.makedirs(lead)
        self.git(lead, "init", "-q", "-b", "main")
        self.caller = lead
        self.lead = lead
        self.far_folder = os.path.join(self.far, "repo-a1")
        # 부모의 모음: 작은 가짜 모음(저장소 — 보낼 때 .git 은 빠져야 한다)
        self.kit = os.path.join(self.top, "kits", "studio-kit")
        os.makedirs(os.path.join(self.kit, ".claude-plugin"))
        with open(os.path.join(self.kit, ".claude-plugin", "marketplace.json"), "w") as f:
            json.dump({"name": "studio", "plugins": [{"name": n, "source": "./" + n} for n in ("place", "agents")]}, f)
        self.git(self.kit, "init", "-q", "-b", "main")
        self.env["AGENTS_AGENT_HOME_MARKETPLACE_DIR"] = self.kit
        self.far_kit = os.path.join(self.far, "studio-kit")  # 자식 자리: 본 저장소 옆, 부모의 모음 폴더 이름 그대로
        self.far_settings = os.path.join(self.far_root, ".claude", "studio.local.json")

    def plugin_lines(self):
        path = os.path.join(self.bin, "plugin.seen")
        if not os.path.exists(path):
            return []
        with open(path) as f:
            return f.read().splitlines()


class FarTest(FarBase):
    """다른 기기(--machine): 부른 쪽 cwd 는 그 기기에 없으므로 그 기기의 본 저장소 자리부터 본다(가짜 ssh)."""

    def test_far_new_child_gets_the_settings_and_the_marketplace_once(self):
        self.set_lines("visible", self.far_root)
        got = self.ok("start", "a1", "--branch", "feat/a1", "--machine", "far", "--prompt", "준비")
        self.assertEqual((got["settings"], got["studio"]), ("handed", "handed"))
        self.assertEqual(got["made"], ["workspace", "settings", "home", "studio"])
        self.assertIn("세팅 파일을 자식 자리에 물려주었다(처음 한 번 — 그 뒤는 그 자리에서 따로 관리한다)", got["notices"])
        self.assertIn("모음을 자식 자리에 물려주었다(%s)" % self.far_kit, got["notices"])
        with open(self.files["settings"], "rb") as f, open(self.far_settings, "rb") as g:
            self.assertEqual(g.read(), f.read())  # 통째로
        self.assertEqual(os.stat(self.far_settings).st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(os.path.dirname(self.far_settings)).st_mode & 0o777, 0o700)
        self.assertNotIn("FAKEONE", json.dumps(got))
        self.assertTrue(os.path.isfile(os.path.join(self.far_kit, ".claude-plugin", "marketplace.json")))
        self.assertFalse(os.path.exists(os.path.join(self.far_kit, ".git")))
        lines = self.plugin_lines()
        self.assertIn("plugin marketplace add " + self.far_kit, lines)
        self.assertEqual([l.split()[-1] for l in lines if l.startswith("plugin install")], ["place@studio", "agents@studio"])
        # 그 뒤 자식은 독립 — 다시 띄울 때는 물려주지 않는다(부모 세팅이 바뀌어도 자식 자리는 그대로)
        self.ok("stop", "a1", "--machine", "far", "--force")
        with open(self.far_settings, "w") as f:
            f.write("child's own\n")
        again = self.ok("start", "a1", "--machine", "far")
        self.assertEqual((again["settings"], again["studio"]), (None, None))
        self.assertEqual([n for n in again["notices"] if "살핌 프로세스" not in n], [])
        with open(self.far_settings) as f:
            self.assertEqual(f.read(), "child's own\n")
        self.ok("stop", "a1", "--machine", "far", "--force")

    def test_far_agent_without_the_code_in_its_kit_says_so(self):
        """다른 기기의 에이전트에는 그 기기의 모음 코드로 살핌 프로세스를 띄운다 — 그 모음에 코드가 없으면(이 시험의 작은 가짜 모음)
        못 붙이고 start·state·info 가 알린다(명령은 그대로 성공)."""
        self.set_lines("visible", self.far_root)
        got = self.ok("start", "a1", "--branch", "feat/a1", "--machine", "far", "--prompt", "준비")
        far = "살핌 프로세스를 붙이지 못했다"
        self.assertEqual(got["watch"], {"pid": None, "alive": False, "every": None})
        self.assertTrue(any(n.startswith(far) for n in got["notices"]), got["notices"])
        for command in ("state", "info"):
            seen = self.ok(command, "a1", "--machine", "far")
            self.assertEqual(seen["watch"], {"pid": None, "alive": False, "every": None})
            self.assertTrue(any(n.startswith(far) for n in seen["notices"]), seen)
        self.ok("stop", "a1", "--machine", "far", "--force")

    def test_far_agent_is_not_filled_nor_told_missing(self):
        """fill·빠짐 알림은 이 기기의 홈만(--studio-local 은 이 기기의 모음으로 견준다) — 다른 기기의 에이전트는 건드리지 않는다."""
        self.set_lines("visible", self.far_root)
        self.ok("start", "a1", "--branch", "feat/a1", "--machine", "far", "--prompt", "준비")
        self.ok("stop", "a1", "--machine", "far", "--force")
        before = self.plugin_lines()
        done = self.agent("fill", "a1")
        self.assertEqual(done.returncode, 2)
        self.assertEqual(self.plugin_lines(), before)
        seen = self.ok("state", "a1", "--machine", "far")
        self.assertEqual([n for n in seen["notices"] if "agent fill" in n], [])

    def test_far_present_things_are_left_alone(self):
        os.makedirs(os.path.dirname(self.far_settings))
        with open(self.far_settings, "w") as f:
            f.write("mine\n")
        shutil.copytree(os.path.join(self.kit, ".claude-plugin"), os.path.join(self.far_kit, ".claude-plugin"))
        self.set_lines("visible", self.far_root)
        got = self.ok("start", "a1", "--branch", "feat/a1", "--machine", "far", "--prompt", "준비")
        self.assertEqual((got["settings"], got["studio"], got["made"]), ("present", "present", ["workspace", "home"]))
        self.assertEqual([n for n in got["notices"] if "살핌 프로세스" not in n], ["있던 모음으로 깔았다(%s)" % self.far_kit])
        with open(self.far_settings) as f:
            self.assertEqual(f.read(), "mine\n")
        self.ok("stop", "a1", "--machine", "far", "--force")

    def test_far_failed_start_takes_back_only_what_it_handed(self):
        tokens = json.loads(json.dumps(self.parts["tokens"]))
        for entry in tokens.values():
            entry["policy"]["enabled"] = False
        self.write("tokens", tokens)
        self.set_lines("visible", self.far_root)
        done = self.agent("start", "a1", "--branch", "feat/a1", "--machine", "far")
        self.assertEqual(done.returncode, 2)
        self.assertIn("물려준 모음", done.stderr)
        self.assertIn("물려준 세팅 파일", done.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.far_root, ".claude")))
        self.assertFalse(os.path.exists(self.far_kit))
        self.assertFalse(os.path.exists(self.far_folder))

    def place_open(self, *args):
        entry = os.path.join(os.path.dirname(PLUGIN_DIR), "place", "src", "scripts", "workspace", "main.py")
        done = subprocess.run([sys.executable, entry, "open"] + list(args), env=self.env, cwd=self.caller,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_fetch_takes_the_far_childs_branch(self):
        self.place_open("a1", "--branch", "feat/a1", "--machine", "far")
        self.git(self.far_folder, "commit", "-q", "--allow-empty", "-m", "child work")
        tip = self.git(self.far_folder, "rev-parse", "HEAD")[1]
        got = self.ok("fetch", "a1", "--machine", "far")
        self.assertEqual(got, {"name": "a1", "machine": "far", "folder": self.far_folder, "branch": "feat/a1",
                               "as": "feat/a1", "sha": tip, "fetched": True, "moved": "new", "root": self.root})
        self.assertEqual(self.git(self.root, "rev-parse", "feat/a1")[1], tip)
        named = self.ok("fetch", "a1", "--machine", "far", "--as", "take/a1")
        self.assertEqual((named["as"], named["moved"], named["fetched"]), ("take/a1", "new", False))
        # 부모 자리의 같은 이름 가지가 갈라졌으면 덮어쓰지 않고 멈춘다
        self.git(self.root, "checkout", "-q", "feat/a1")
        self.git(self.root, "commit", "-q", "--allow-empty", "-m", "parent only")
        mine = self.git(self.root, "rev-parse", "HEAD")[1]
        self.git(self.root, "checkout", "-q", "main")
        self.git(self.far_folder, "commit", "-q", "--allow-empty", "-m", "child more")
        done = self.agent("fetch", "a1", "--machine", "far")
        self.assertEqual(done.returncode, 2)
        self.assertIn("--as", done.stderr)
        self.assertIn("갈라졌다", done.stderr)
        self.assertEqual(self.git(self.root, "rev-parse", "feat/a1")[1], mine)
        done = self.agent("fetch", "a1", "--machine", "far", "--branch", "nope")
        self.assertEqual(done.returncode, 2)
        self.assertIn("가지가 없다", done.stderr)

    def test_fetch_on_the_same_place_tells_the_tip(self):
        self.caller = self.top
        self.place_open("a1", "--branch", "feat/a1")
        folder = os.path.join(self.projects, "repo-a1")
        self.git(folder, "commit", "-q", "--allow-empty", "-m", "here work")
        tip = self.git(folder, "rev-parse", "HEAD")[1]
        got = self.ok("fetch", "a1")
        self.assertEqual((got["machine"], got["sha"], got["fetched"], got["moved"]), ("me", tip, False, "same"))
        self.assertEqual(self.agent("fetch", "nobody").returncode, 2)

    def test_far_skips_the_caller_and_stops_without_its_root(self):
        self.set_lines("visible", self.lead)  # 부른 자리는 보이지만 다른 기기의 것이 아니다
        done = self.agent("start", "a1", "--branch", "feat/a1", "--machine", "far")
        self.assertEqual(done.returncode, 2)
        self.assertIn("탭을 걸 Orca 워크트리가 없다", done.stderr)
        self.assertNotIn(self.lead, done.stderr)
        self.assertFalse(os.path.exists(self.far_folder))
        self.assertEqual(self.creates(), [])

    def test_far_child_gets_the_reach_command_of_its_own_machine(self):
        """agent start 는 리드 세션 환경에 STUDIO_REACH(그 기기의 모음 폴더에 든 agent 입구의 reach 명령 줄)를 넣는다."""
        self.set_lines("visible", self.far_root)
        self.ok("start", "a1", "--branch", "feat/a1", "--machine", "far", "--prompt", "준비")
        want = "python3 %s reach" % shlex.quote(os.path.join(self.far_kit, "plugins", "agents", "src", "scripts", "agent",
                                                              "main.py"))
        self.assertEqual(self.runs()[-1]["reach"], want)
        self.ok("stop", "a1", "--machine", "far", "--force")

    def test_far_repo_missing_from_orca_is_registered_before_the_tab(self):
        """그 기기의 Orca 에 본 저장소가 등록돼 있지 않으면 닻을 고르기 전에 등록한다(바깥 작업 경로 숨김) — 결과 notices 에 한 줄."""
        self.set_lines("visible")
        self.set_lines("repos")  # 그 기기의 Orca 에 등록된 저장소가 없다
        got = self.ok("start", "a1", "--branch", "feat/a1", "--machine", "far", "--prompt", "준비")
        self.assertIn("Orca에 저장소를 등록했다(%s, 바깥 작업 경로 숨김)" % self.far_root, got["notices"])
        self.assertEqual(got["anchor"], self.far_root)
        repo = [c for c in self.orca() if c[:1] == ["repo"]]
        self.assertEqual([c[:2] for c in repo][:3], [["repo", "show"], ["repo", "add"], ["repo", "set"]])
        self.assertEqual([c[2:4] for c in repo if c[:2] == ["repo", "add"]], [["--path", self.far_root]])  # 한 번만
        self.ok("stop", "a1", "--machine", "far", "--force")

    def test_far_tab_under_its_root(self):
        self.set_lines("visible", self.lead, self.far_root)
        got = self.ok("start", "a1", "--branch", "feat/a1", "--machine", "far")
        self.assertEqual((got["machine"], got["anchor"], got["state"]), ("far", self.far_root, "idle"))
        self.assertEqual(self.creates()[0][2:4], ["--worktree", "path:" + self.far_root])
        self.assertEqual(self.runs()[0]["cwd"], self.far_folder)
        self.ok("stop", "a1", "--machine", "far", "--force")


class ReachTest(FarTest):
    """agent reach <기기> [--branch <가지>] — 그 기기를 준비하고(본 저장소·세팅 파일·모음·가지) 닿는 법을 JSON 으로."""

    def here_branch(self, name="lead/x"):
        self.git(self.root, "branch", name, "tech/main")
        self.git(self.root, "checkout", "-q", name)
        self.git(self.root, "commit", "-q", "--allow-empty", "-m", "lead work")
        tip = self.git(self.root, "rev-parse", "HEAD")[1]
        self.git(self.root, "checkout", "-q", "main")
        return tip

    def test_same_machine_needs_nothing(self):
        got = self.ok("reach", "me", "--branch", "main")
        self.assertEqual(got, {"machine": "me", "local": True, "exec_prefix": [], "root": self.root,
                               "marketplace": self.kit,
                               "prepared": {"root": "present", "settings": None, "settings_backup": None,
                                            "marketplace": None, "branch": None},
                               "notices": []})
        again = self.ok("reach", "me", "--hand-settings")  # 이 기기면 부모가 읽는 파일이 바로 그 파일 — 아무것도 하지 않는다
        self.assertEqual((again["prepared"]["settings"], again["prepared"]["settings_backup"], again["notices"]),
                         (None, None, []))

    def test_far_machine_is_prepared_from_the_lead_side(self):
        tip = self.here_branch()
        shutil.move(self.far_root, self.far_root + "-old")
        got = self.ok("reach", "far", "--branch", "lead/x")
        self.assertEqual((got["machine"], got["local"], got["root"], got["marketplace"]),
                         ("far", False, self.far_root, self.far_kit))
        self.assertEqual(got["exec_prefix"][0], "ssh")
        self.assertEqual(got["prepared"], {"root": "created", "settings": "handed", "settings_backup": None,
                                           "marketplace": "sent",
                                           "branch": {"name": "lead/x", "sha": tip, "moved": "new"}})
        self.assertEqual(self.git(self.far_root, "rev-parse", "lead/x")[1], tip)
        self.assertEqual(self.git(self.far_root, "config", "--get", "remote.origin.url")[1], "x")
        with open(self.files["settings"], "rb") as f, open(self.far_settings, "rb") as g:
            self.assertEqual(g.read(), f.read())
        self.assertTrue(os.path.isfile(os.path.join(self.far_kit, ".claude-plugin", "marketplace.json")))
        self.assertFalse(os.path.exists(os.path.join(self.far_folder, ".agents")))  # 홈은 만들지 않는다
        again = self.ok("reach", "far", "--branch", "lead/x")
        self.assertEqual(again["prepared"], {"root": "present", "settings": "present", "settings_backup": None,
                                             "marketplace": "present",
                                             "branch": {"name": "lead/x", "sha": tip, "moved": "same"}})
        self.assertEqual(again["notices"], [])  # 내용이 같으면 조용히
        plain = self.ok("reach", "far")
        self.assertIsNone(plain["prepared"]["branch"])

    def test_sent_marketplace_follows_the_lead_side_version(self):
        """긱은 리드가 관리하므로 리드의 판으로 돈다 — 우리가 보낸 사본은 리드 쪽 모음의 판이 바뀌면 reach 가 다시 보낸다(refreshed)."""
        self.assertEqual(self.ok("reach", "far")["prepared"]["marketplace"], "sent")
        self.assertEqual(self.ok("reach", "far")["prepared"]["marketplace"], "present")
        with open(os.path.join(self.kit, "NEW.txt"), "w") as f:
            f.write("new\n")
        self.git(self.kit, "add", "-A")
        self.git(self.kit, "commit", "-q", "-m", "lead kit moves")
        got = self.ok("reach", "far")
        self.assertEqual((got["prepared"]["marketplace"], got["notices"]), ("refreshed", []))
        self.assertTrue(os.path.isfile(os.path.join(self.far_kit, "NEW.txt")))
        os.remove(os.path.join(self.far_kit, ".studio-sent.json"))  # 표시가 없으면 사람이 둔 것 — 손대지 않는다
        got = self.ok("reach", "far")
        self.assertEqual(got["prepared"]["marketplace"], "present")
        self.assertEqual(got["notices"], ["그 기기의 모음(%s)은 우리가 보낸 사본이 아니라 그대로 쓴다 — 판이 다를 수 있다"
                                          % self.far_kit])

    def grow_parent_settings(self, value):
        """부모가 자기 세팅 파일에 새 칸을 더한다(값은 출력에 나오면 안 되는 글)."""
        with open(self.files["settings"]) as f:
            whole = json.load(f)
        whole["extra"] = {"note": value}
        with open(self.files["settings"], "w") as f:
            json.dump(whole, f)

    def test_hand_settings_rehands_a_changed_copy_with_one_backup(self):
        self.assertEqual(self.ok("reach", "far")["prepared"]["settings"], "handed")
        with open(self.far_settings, "rb") as f:
            first = f.read()
        self.grow_parent_settings("s3cr3t-new")
        done = self.agent("reach", "far")
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        self.assertEqual((got["prepared"]["settings"], got["prepared"]["settings_backup"]), ("present", None))
        self.assertEqual(got["notices"], ["그 기기(far)의 세팅 사본이 부모 것과 다르다 — 다시 물려주려면 "
                                          "`agent reach far --hand-settings`"])
        with open(self.far_settings, "rb") as f:
            self.assertEqual(f.read(), first)  # 저절로 갈지 않는다
        done = self.agent("reach", "far", "--hand-settings")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("s3cr3t", done.stdout + done.stderr)  # 내용은 어디에도 싣지 않는다
        got = json.loads(done.stdout)
        backup = os.path.join(self.far_root, ".claude", "studio.bak.local.json")
        self.assertEqual((got["prepared"]["settings"], got["prepared"]["settings_backup"], got["notices"]),
                         ("rehanded", backup, []))
        with open(self.files["settings"], "rb") as f, open(self.far_settings, "rb") as g:
            self.assertEqual(g.read(), f.read())
        with open(backup, "rb") as f:
            self.assertEqual(f.read(), first)
        self.assertEqual(os.stat(backup).st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(self.far_settings).st_mode & 0o777, 0o600)
        again = self.ok("reach", "far", "--hand-settings")
        self.assertEqual((again["prepared"]["settings"], again["prepared"]["settings_backup"], again["notices"]),
                         ("same", None, []))
        self.assertEqual(sorted(os.listdir(os.path.dirname(self.far_settings))),
                         ["studio.bak.local.json", "studio.local.json"])

    def test_hand_settings_on_a_fresh_machine_just_hands(self):
        got = self.ok("reach", "far", "--hand-settings")
        self.assertEqual((got["prepared"]["settings"], got["prepared"]["settings_backup"]), ("handed", None))

    def test_diverged_or_unknown_stops(self):
        self.here_branch()
        self.git(self.far_root, "branch", "lead/x", "tech/main")
        self.git(self.far_root, "checkout", "-q", "lead/x")
        self.git(self.far_root, "commit", "-q", "--allow-empty", "-m", "far only")
        self.git(self.far_root, "checkout", "-q", "main")
        done = self.agent("reach", "far", "--branch", "lead/x")
        self.assertEqual(done.returncode, 2)
        self.assertIn("갈라졌다", done.stderr)
        done = self.agent("reach", "nowhere")
        self.assertEqual(done.returncode, 2)
        self.assertTrue(done.stderr.startswith("agent: "), done.stderr)


def claude_key(path):
    return re.sub(r"[^A-Za-z0-9]", "-", path)


class MoveTest(FarBase):
    """agent move <이름> --machine <기기> — 이 기기(me)의 에이전트를 다른 기기(far, 가짜 ssh)로 옮긴다: 쉴 때 내리고, 그 기기를
    준비하고, 가지·커밋 안 된 변경·홈의 대화를 복사하고, 지문을 견주고, 그 기기에서 같은 대화를 이어 띄워 본 뒤에야 옛 홈을 백업
    자리로 이름만 옮기고 옛 작업 경로를 치운다. 어느 단계든 실패하면 새 기기에 만든 것을 걷고 옛 기기에서 다시 띄운다."""

    def setUp(self):
        super().setUp()
        self.set_lines("visible", self.root, self.far_root)
        self.slot = os.path.join(self.projects, ".agent-home-backups", "repo-a1")
        self.far_home = os.path.join(self.far_folder, ".agents", "home", "claude")

    def begun(self, prompt="준비"):
        got = self.ok("start", "a1", "--branch", "feat/a1", "--env", "AGENTS_TEST_ONE=1",
                      *(["--prompt", prompt] if prompt else []))
        with open(os.path.join(self.folder, "a.txt"), "w") as f:
            f.write("one\n")
        self.git(self.folder, "add", "a.txt")
        self.git(self.folder, "commit", "-q", "-m", "a")
        with open(os.path.join(self.folder, "a.txt"), "a") as f:
            f.write("two\n")  # 커밋 안 된 고침
        with open(os.path.join(self.folder, "b.txt"), "w") as f:
            f.write("new\n")  # 추적 안 된 새 파일
        return got

    def transcript(self, home, folder, sid):
        return os.path.join(home, "projects", claude_key(folder), sid + ".jsonl")

    def test_move_copies_verifies_resumes_there_and_only_then_retires_the_old_place(self):
        got = self.begun()
        sid = got["session_id"]
        with open(self.transcript(self.home, self.folder, sid), "rb") as f:
            talk = f.read()
        head = self.git(self.folder, "rev-parse", "HEAD")[1]
        moved = self.ok("move", "a1", "--machine", "far")
        self.assertEqual((moved["name"], moved["from"], moved["to"], moved["moved"], moved["session_id"], moved["was"]),
                         ("a1", "me", "far", True, sid, "idle"))
        self.assertEqual([row["step"] for row in moved["steps"]],
                         ["wait", "prepare", "branch", "workspace", "changes", "carry", "home", "conversation", "verify",
                          "resume", "backup", "retire"])
        self.assertEqual(moved["carried"], {"copied": [], "missing": [], "files": 0})
        self.assertEqual(moved["undone"], [])
        self.assertEqual(moved["backup"], self.slot)
        # 새 기기: 같은 가지·같은 커밋에 커밋 안 된 변경까지, 대화 기록은 새 경로의 폴더 이름으로, 같은 대화로 이어 떴다
        self.assertEqual(self.git(self.far_folder, "symbolic-ref", "--short", "HEAD")[1], "feat/a1")
        self.assertEqual(self.git(self.far_folder, "rev-parse", "HEAD")[1], head)
        with open(os.path.join(self.far_folder, "a.txt")) as f:
            self.assertEqual(f.read(), "one\ntwo\n")
        self.assertTrue(os.path.exists(os.path.join(self.far_folder, "b.txt")))
        with open(self.transcript(self.far_home, self.far_folder, sid), "rb") as f:
            self.assertTrue(f.read().startswith(talk))
        last = self.runs()[-1]
        self.assertEqual((last["cwd"], last["home"], last["one"]), (self.far_folder, self.far_home, "1"))
        self.assertEqual(last["args"][last["args"].index("--resume") + 1], sid)
        self.assertEqual(last["reach"], "python3 %s reach" % shlex.quote(
            os.path.join(self.far_kit, "plugins", "agents", "src", "scripts", "agent", "main.py")))
        self.assertEqual(self.ok("state", "a1", "--machine", "far")["state"], "idle")
        # 옛 기기: 홈은 백업 자리로 이름만(통째로), 작업 경로는 치우고 가지는 남긴다
        self.assertFalse(os.path.exists(self.folder))
        self.assertTrue(self.branch_exists("feat/a1"))
        with open(self.transcript(os.path.join(self.slot, "claude"), self.folder, sid), "rb") as f:
            self.assertEqual(f.read(), talk)
        self.assertTrue(os.path.exists(os.path.join(self.slot, "claude", "records", sid + ".json")))
        self.assertEqual(os.stat(self.slot).st_mode & 0o777, 0o700)
        info = self.ok("info", "a1")
        self.assertEqual((info["exists"], info["backup"]["path"]), (False, self.slot))
        far = self.ok("info", "a1", "--machine", "far")
        self.assertIsNone(far["backup"])
        self.assertEqual((far["parent"]["name"], far["parent"]["kind"]), ("boss", "session"))  # 부모 기록도 홈과 함께 왔다
        self.ok("stop", "a1", "--machine", "far", "--force")

    def ops(self):
        """무시된 자리의 운영 기록 폴더(다른 축이 리드 작업 경로 아래에 두는 기록 흉내) — 커밋한 .gitignore 가 무시한다."""
        with open(os.path.join(self.folder, ".gitignore"), "w") as f:
            f.write(".ops/\n")
        self.git(self.folder, "add", ".gitignore")
        self.git(self.folder, "commit", "-q", "-m", "ignore")
        os.makedirs(os.path.join(self.folder, ".ops", "records", "j1"))
        with open(os.path.join(self.folder, ".ops", "records", "j1", "gig.json"), "w") as f:
            f.write('{"gig": 1}\n')
        self.set_agent({"carry": [".ops/records", "not/here"]})

    def test_move_carries_listed_places_and_drops_the_old_only_after_it_is_verified(self):
        self.begun()
        self.ops()
        moved = self.ok("move", "a1", "--machine", "far")
        self.assertTrue(moved["moved"], moved)
        self.assertEqual(moved["carried"], {"copied": [".ops/records"], "missing": ["not/here"], "files": 1})
        steps = [row["step"] for row in moved["steps"]]
        self.assertLess(steps.index("carry"), steps.index("retire"))
        carry = [row["detail"] for row in moved["steps"] if row["step"] == "carry"][0]
        self.assertIn("not/here", carry)
        with open(os.path.join(self.far_folder, ".ops", "records", "j1", "gig.json")) as f:
            self.assertEqual(f.read(), '{"gig": 1}\n')
        self.assertFalse(os.path.exists(self.folder))  # 확인한 뒤에야 옛 작업 경로(무시된 자리 포함)를 치웠다
        self.ok("stop", "a1", "--machine", "far", "--force")

    def test_bad_carry_stops_before_anything_moves(self):
        self.begun()
        for bad in ("../x", "/abs", ".git/hooks", ".agents/home", ".agents", "", 3):
            self.set_agent({"carry": [bad]})
            done = self.agent("move", "a1", "--machine", "far")
            self.assertEqual(done.returncode, 2, bad)
            self.assertIn("carry", done.stderr, bad)
            self.assertFalse(os.path.exists(self.far_folder), bad)
        self.set_agent({"carry": "x"})
        self.assertEqual(self.agent("move", "a1", "--machine", "far").returncode, 2)
        self.assertEqual(self.state(), "idle")
        self.ok("stop", "a1", "--force")

    def test_failure_takes_back_the_new_place_and_starts_the_old_one_again(self):
        got = self.begun()
        sid = got["session_id"]
        self.ops()
        self.set_lines("forget", self.far_folder)  # 새 기기에서만 이어 띄우기가 대화를 못 찾는다
        done = self.agent("move", "a1", "--machine", "far")
        self.assertEqual(done.returncode, 1, done.stderr)
        moved = json.loads(done.stdout)
        self.assertEqual((moved["moved"], moved["failed_at"]), (False, "resume"))
        self.assertIn("새 기기의 홈", " ".join(moved["undone"]))
        self.assertIn("새 기기의 작업 경로", " ".join(moved["undone"]))
        self.assertIn("옛 기기에서 다시 띄움", " ".join(moved["undone"]))
        self.assertFalse(os.path.exists(self.far_folder))
        self.assertTrue(any("feat/a1" in k for k in moved["kept"]), moved["kept"])  # 보낸 가지는 새 기기에 남긴다(사본)
        # 옛 기기는 손대지 않았다 — 같은 대화로 다시 떠 있다
        self.assertEqual(self.state(), "idle")
        self.assertEqual(self.ok("info", "a1")["session_id"], sid)
        with open(os.path.join(self.folder, "a.txt")) as f:
            self.assertEqual(f.read(), "one\ntwo\n")
        self.assertTrue(os.path.exists(os.path.join(self.folder, ".ops", "records", "j1", "gig.json")))  # 옛 것은 그대로
        self.assertEqual(moved["carried"]["copied"], [".ops/records"])
        self.assertFalse(os.path.exists(self.slot))
        self.ok("stop", "a1", "--force")

    def test_without_a_conversation_nothing_moves(self):
        self.begun(prompt=None)
        done = self.agent("move", "a1", "--machine", "far")
        self.assertEqual(done.returncode, 2)
        self.assertIn("이을 대화가 없다", done.stderr)
        self.assertEqual(self.state(), "idle")
        self.assertFalse(os.path.exists(self.far_folder))
        done = self.agent("move", "a1", "--machine", "me")
        self.assertEqual(done.returncode, 2)
        self.assertIn("같은 기기", done.stderr)
        self.ok("stop", "a1", "--force")

    def test_busy_agent_is_moved_when_it_rests_and_a_blocked_one_right_away(self):
        self.begun()
        self.set_status("busy")
        proc = subprocess.Popen([sys.executable, ENTRY, "move", "a1", "--machine", "far"], env=self.env, cwd=self.caller,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        time.sleep(2.0)
        self.assertIsNone(proc.poll())  # 하던 일이 끝나길 기다린다
        self.assertEqual(self.ok("info", "a1")["exists"], True)
        self.set_status("idle")
        out, err = proc.communicate(timeout=60)
        self.assertEqual(proc.returncode, 0, err)
        self.assertEqual(json.loads(out)["steps"][0]["detail"], "쉬길 기다려 내림")
        self.ok("stop", "a1", "--machine", "far", "--force")

    def test_restore_takes_only_the_conversation_and_settings_from_the_backup(self):
        sid = self.begun()["session_id"]
        self.ok("move", "a1", "--machine", "far")
        self.ok("stop", "a1", "--machine", "far", "--force")
        got = self.ok("restore", "a1")
        self.assertEqual((got["session_id"], got["resumed"], got["state"], got["restored_from"]), (sid, True, "idle", self.slot))
        self.assertEqual(self.git(self.folder, "symbolic-ref", "--short", "HEAD")[1], "feat/a1")
        self.assertTrue(os.path.exists(self.transcript(self.home, self.folder, sid)))
        self.assertFalse(os.path.exists(os.path.join(self.home, "records", "watch.json.old")))
        last = self.runs()[-1]
        self.assertEqual((last["cwd"], last["one"]), (self.folder, "1"))
        self.assertTrue(os.path.isdir(self.slot))  # 백업은 그대로
        done = self.agent("restore", "a1")  # 이미 홈이 있으면 되살리지 않는다
        self.assertEqual(done.returncode, 2)
        self.assertIn("홈이 이미 있다", done.stderr)
        self.ok("stop", "a1", "--force")
        self.assertEqual(self.agent("restore", "nobody").returncode, 2)

    def test_moved_agent_can_be_removed_there_because_the_base_went_along(self):
        shutil.rmtree(self.far_root)  # 새로 준비하는 기기 — 빈 본 저장소가 만들어진다(바탕 가지가 없다)
        self.ok("start", "a1", "--branch", "feat/a1", "--prompt", "준비")
        base = self.git(self.root, "rev-parse", "tech/main")[1]
        moved = self.ok("move", "a1", "--machine", "far")
        self.assertTrue(moved["moved"], moved)
        self.assertEqual(self.git(self.far_root, "rev-parse", "refs/heads/tech/main")[1], base)
        branch = [row["detail"] for row in moved["steps"] if row["step"] == "branch"][0]
        self.assertIn("바탕 tech/main new", branch)
        self.assertTrue(any("tech/main" in k for k in moved["kept"]), moved["kept"])
        self.ok("stop", "a1", "--machine", "far", "--force")
        self.ok("remove", "a1", "--machine", "far")  # 옮겨 간 기기에서도 합쳐졌는지 가릴 수 있다
        self.assertFalse(os.path.exists(self.far_folder))

    def test_diverged_base_there_is_left_alone_and_told(self):
        self.git(self.far_root, "checkout", "-q", "tech/main")
        self.git(self.far_root, "commit", "-q", "--allow-empty", "-m", "far only")
        theirs = self.git(self.far_root, "rev-parse", "HEAD")[1]
        self.git(self.far_root, "checkout", "-q", "main")
        self.git(self.root, "checkout", "-q", "tech/main")
        self.git(self.root, "commit", "-q", "--allow-empty", "-m", "here only")  # 두 기기의 바탕이 갈라졌다
        self.git(self.root, "checkout", "-q", "main")
        self.ok("start", "a1", "--branch", "feat/a1", "--prompt", "준비")
        moved = self.ok("move", "a1", "--machine", "far")
        self.assertTrue(moved["moved"], moved)
        self.assertEqual(self.git(self.far_root, "rev-parse", "refs/heads/tech/main")[1], theirs)  # 바꾸지 않는다
        told = [n for n in moved["notices"] if "바탕 가지 tech/main" in n]
        self.assertEqual(len(told), 1, moved["notices"])
        self.assertIn("갈라졌다", told[0])
        self.ok("stop", "a1", "--machine", "far", "--force")

    def test_move_back_with_from_needs_no_preparing_here(self):
        sid = self.begun()["session_id"]
        self.ok("move", "a1", "--machine", "far")
        back = self.ok("move", "a1", "--machine", "me", "--from", "far")
        self.assertEqual((back["from"], back["to"], back["moved"], back["session_id"], back["was"]),
                         ("far", "me", True, sid, "idle"))
        prepare = [row["detail"] for row in back["steps"] if row["step"] == "prepare"][0]
        self.assertEqual(prepare, "준비할 것 없음(지금 기기)")
        self.assertNotIn("None", json.dumps(back["steps"], ensure_ascii=False))
        self.assertEqual(back["backup"], os.path.join(self.far, ".agent-home-backups", "repo-a1"))
        self.assertFalse(os.path.exists(self.far_folder))
        self.assertEqual(self.state(), "idle")
        with open(os.path.join(self.folder, "a.txt")) as f:
            self.assertEqual(f.read(), "one\ntwo\n")
        self.assertEqual(self.runs()[-1]["args"][-2:], ["--resume", sid])
        self.ok("stop", "a1", "--force")

    def test_remove_drops_the_backup_of_this_machine(self):
        self.begun()
        self.ok("move", "a1", "--machine", "far")
        self.ok("stop", "a1", "--machine", "far", "--force")
        got = self.ok("remove", "a1")
        self.assertEqual(got["done"]["backup"], self.slot)
        self.assertFalse(os.path.exists(self.slot))


class MoveWorktreeTest(Base):
    """agent move <이름> --worktree — 같은 기기에서 에이전트를 터미널이 관리하는 워크트리로 옮긴다: 쉴 때 내리고, 관리 워크트리를 만들어
    작업 가지를 그리로 넘기고, 홈의 대화를 복사해 지문을 견주고, 새 자리에서 같은 대화로 이어 띄워 본 뒤에야 옛 홈을 백업 자리로 옮기고
    옛 작업 경로를 치운다. 새 자리는 등록 기록(들인 에이전트와 같은 칸)으로 찾는다. 어느 단계든 실패하면 새 자리를 걷고 옛 자리에서
    다시 띄운다(가지는 지킨다)."""

    def setUp(self):
        super().setUp()
        self.new = os.path.join(self.bin, "orca-workspaces", "repo", "a1")
        self.new_home = os.path.join(self.new, ".agents", "home", "claude")
        self.slot = os.path.join(self.projects, ".agent-home-backups", "repo-a1")

    def begun(self, prompt="준비"):
        got = self.ok("start", "a1", "--branch", "feat/a1", *(["--prompt", prompt] if prompt else []))
        with open(os.path.join(self.folder, "a.txt"), "w") as f:
            f.write("one\n")
        self.git(self.folder, "add", "a.txt")
        self.git(self.folder, "commit", "-q", "-m", "a")
        return got

    def transcript(self, home, folder, sid):
        return os.path.join(home, "projects", claude_key(folder), sid + ".jsonl")

    def adopted(self):
        with open(self.files["settings"]) as f:
            return json.load(f)["agents"]["agent"].get("adopted") or {}

    def test_move_into_an_orca_worktree_keeps_the_branch_and_the_conversation(self):
        got = self.begun()
        sid = got["session_id"]
        with open(self.transcript(self.home, self.folder, sid), "rb") as f:
            talk = f.read()
        head = self.git(self.folder, "rev-parse", "HEAD")[1]
        moved = self.ok("move", "a1", "--worktree")
        self.assertEqual((moved["name"], moved["from"], moved["to"], moved["moved"], moved["session_id"], moved["was"]),
                         ("a1", self.folder, self.new, True, sid, "idle"))
        self.assertEqual([row["step"] for row in moved["steps"]],
                         ["wait", "changes", "worktree", "branch", "carry", "home", "conversation", "verify", "register",
                          "resume", "backup", "retire"])
        self.assertEqual((moved["undone"], moved["backup"]), ([], self.slot))
        # 새 자리: Orca 가 아는 워크트리에 같은 가지·같은 커밋, 터미널이 붙인 임시 가지는 없다
        with open(os.path.join(self.bin, "visible")) as f:
            self.assertIn(self.new, f.read().split())
        self.assertEqual(self.git(self.new, "symbolic-ref", "--short", "HEAD")[1], "feat/a1")
        self.assertEqual(self.git(self.new, "rev-parse", "HEAD")[1], head)
        self.assertFalse(self.branch_exists("t/a1"))
        with open(self.transcript(self.new_home, self.new, sid), "rb") as f:
            self.assertTrue(f.read().startswith(talk))
        last = self.runs()[-1]
        self.assertEqual((last["cwd"], last["home"]), (self.new, self.new_home))
        self.assertEqual(last["args"][last["args"].index("--resume") + 1], sid)
        self.assertIn("path:" + self.new, self.creates()[-1])  # 탭도 그 워크트리 아래에
        # 등록 기록으로 새 자리를 찾는다
        entry = self.adopted()["a1"]
        self.assertEqual((entry["folder"], entry["home"], entry["session"], entry["moved_from"]),
                         (self.new, self.new_home, sid, self.folder))
        info = self.ok("info", "a1")
        self.assertEqual((info["folder"], info["branch"], info["home"], info["state"], info["session_id"]),
                         (self.new, "feat/a1", self.new_home, "idle", sid))
        self.assertEqual(info["parent"]["name"], "boss")  # 부모 기록도 홈과 함께 왔다
        # 옛 자리: 홈은 백업으로, 작업 경로는 치웠고 가지는 남았다
        self.assertFalse(os.path.exists(self.folder))
        self.assertTrue(self.branch_exists("feat/a1"))
        with open(self.transcript(os.path.join(self.slot, "claude"), self.folder, sid), "rb") as f:
            self.assertEqual(f.read(), talk)
        # 옮긴 에이전트는 들인 에이전트와 같은 길 — 다시 옮기기·다른 기기로 옮기기는 거절한다
        for args in (["move", "a1", "--worktree"], ["move", "a1", "--machine", "me"]):
            done = self.agent(*args)
            self.assertEqual(done.returncode, 2, args)
            self.assertIn("들인 에이전트", done.stderr)
        self.ok("stop", "a1", "--force")

    def test_a_stopped_agent_moves_and_stays_down(self):
        self.begun()
        self.ok("stop", "a1", "--force")
        moved = self.ok("move", "a1", "--worktree")
        self.assertTrue(moved["moved"], moved)
        self.assertEqual(moved["was"], "absent")
        self.assertEqual(self.state(), "absent")
        self.assertEqual(moved["watch"], {"pid": None, "alive": False, "every": None})
        self.assertEqual(self.ok("info", "a1")["folder"], self.new)

    def test_refusals_stop_before_anything(self):
        done = self.agent("move", "a1", "--worktree", "--machine", "me")
        self.assertEqual(done.returncode, 2)
        self.begun()
        with open(os.path.join(self.folder, "a.txt"), "a") as f:
            f.write("two\n")
        done = self.agent("move", "a1", "--worktree")
        self.assertEqual(done.returncode, 2)
        self.assertIn("커밋 안 된 변경", done.stderr)
        self.assertEqual([c for c in self.orca() if c[:2] == ["worktree", "create"]], [])
        self.assertEqual(self.state(), "idle")
        self.ok("stop", "a1", "--force")

    def test_no_conversation_is_refused(self):
        self.ok("start", "a1", "--branch", "feat/a1")
        done = self.agent("move", "a1", "--worktree")
        self.assertEqual(done.returncode, 2)
        self.assertIn("이을 대화가 없다", done.stderr)
        self.ok("stop", "a1", "--force")

    def test_failure_takes_the_new_worktree_back_and_keeps_the_branch(self):
        got = self.begun()
        sid = got["session_id"]
        head = self.git(self.folder, "rev-parse", "HEAD")[1]
        self.set_lines("forget", "orca-workspaces")  # 새 자리에서만 이어 띄우기가 대화를 못 찾는다
        done = self.agent("move", "a1", "--worktree")
        self.assertEqual(done.returncode, 1, done.stderr)
        moved = json.loads(done.stdout)
        self.assertEqual((moved["moved"], moved["failed_at"]), (False, "resume"))
        undone = " ".join(moved["undone"])
        for part in ("등록 기록", "새 홈", "관리 워크트리", "옛 자리에서 다시 띄움"):
            self.assertIn(part, undone)
        self.assertFalse(os.path.exists(self.new))
        self.assertNotIn("a1", self.adopted())
        # 가지는 지켰다(터미널의 제거 명령이 꺼내 있던 가지를 지워도) — 옛 자리가 다시 그 가지에, 같은 대화로 떠 있다
        self.assertTrue(self.branch_exists("feat/a1"))
        self.assertEqual(self.git(self.folder, "symbolic-ref", "--short", "HEAD")[1], "feat/a1")
        self.assertEqual(self.git(self.folder, "rev-parse", "HEAD")[1], head)
        self.assertEqual(self.state(), "idle")
        self.assertEqual(self.ok("info", "a1")["session_id"], sid)
        self.ok("stop", "a1", "--force")

    def test_create_failure_restarts_the_old_place(self):
        self.begun()
        self.set_lines("worktree_fail", "1")
        done = self.agent("move", "a1", "--worktree")
        self.assertEqual(done.returncode, 1, done.stderr)
        moved = json.loads(done.stdout)
        self.assertEqual((moved["moved"], moved["failed_at"]), (False, "worktree"))
        self.assertIn("create boom", moved["reason"])
        self.assertEqual(self.git(self.folder, "symbolic-ref", "--short", "HEAD")[1], "feat/a1")
        self.assertEqual(self.state(), "idle")
        self.ok("stop", "a1", "--force")


    # --hidden — 같은 기능의 거꾸로: 터미널이 관리하는 워크트리에서 숨은 작업 경로(place 가 계산한 자리)로 ----------------------

    def visible(self):
        with open(os.path.join(self.bin, "visible")) as f:
            return f.read().split()

    def base_of(self, branch="feat/a1"):
        return self.git(self.root, "config", "--get", "branch.%s.workspaceBase" % branch)[1]

    def test_move_back_to_the_hidden_folder_keeps_the_branch_and_the_conversation(self):
        sid = self.begun()["session_id"]
        head = self.git(self.folder, "rev-parse", "HEAD")[1]
        base = self.base_of()
        self.ok("move", "a1", "--worktree")
        with open(self.transcript(self.new_home, self.new, sid), "rb") as f:
            talk = f.read()
        back = self.ok("move", "a1", "--hidden")
        self.assertEqual((back["from"], back["to"], back["moved"], back["session_id"], back["was"]),
                         (self.new, self.folder, True, sid, "idle"))
        self.assertEqual([row["step"] for row in back["steps"]],
                         ["wait", "changes", "branch", "worktree", "carry", "register", "home", "conversation",
                          "verify", "resume", "backup", "retire"])
        self.assertEqual(back["undone"], [])
        # 숨은 자리: 같은 가지·같은 커밋, 바탕 기록도 그대로 — 플러그인 에이전트로 돌아왔다(등록 기록 없음)
        self.assertEqual(self.git(self.folder, "symbolic-ref", "--short", "HEAD")[1], "feat/a1")
        self.assertEqual(self.git(self.folder, "rev-parse", "HEAD")[1], head)
        self.assertEqual(self.base_of(), base)
        self.assertNotIn("a1", self.adopted())
        with open(self.transcript(self.home, self.folder, sid), "rb") as f:
            self.assertTrue(f.read().startswith(talk))
        last = self.runs()[-1]
        self.assertEqual((last["cwd"], last["home"]), (self.folder, self.home))
        self.assertEqual(last["args"][last["args"].index("--resume") + 1], sid)
        info = self.ok("info", "a1")
        self.assertEqual((info["folder"], info["branch"], info["home"], info["state"], info["session_id"]),
                         (self.folder, "feat/a1", self.home, "idle", sid))
        self.assertEqual(info["parent"]["name"], "boss")
        # 관리 워크트리는 터미널의 제거 명령으로 치웠다(사이드바 줄이 없어진다) — 가지는 남는다
        self.assertIn(["worktree", "rm", "--worktree", "path:" + self.new, "--json"], self.orca())
        self.assertFalse(os.path.exists(self.new))
        self.assertNotIn(self.new, self.visible())
        self.assertTrue(self.branch_exists("feat/a1"))
        with open(self.transcript(os.path.join(back["backup"], "claude"), self.new, sid), "rb") as f:
            self.assertTrue(f.read().startswith(talk))
        # 플러그인 에이전트라 다시 관리 워크트리로 옮길 수 있다
        again = self.ok("move", "a1", "--worktree")
        self.assertTrue(again["moved"], again)
        self.ok("stop", "a1", "--force")

    def test_recorded_anchor_stays_both_ways(self):
        other = os.path.join(self.top, "other")
        os.makedirs(other)
        self.git(other, "init", "-q", "-b", "main")
        self.set_lines("visible", *(self.visible() + [other]))
        self.ok("start", "a1", "--branch", "feat/a1", "--anchor", other, "--prompt", "준비")
        with open(os.path.join(self.folder, "a.txt"), "w") as f:
            f.write("one\n")
        self.git(self.folder, "add", "a.txt")
        self.git(self.folder, "commit", "-q", "-m", "a")
        self.ok("move", "a1", "--worktree")
        self.assertEqual(self.creates()[-1][2:4], ["--worktree", "path:" + other])
        self.ok("move", "a1", "--hidden")
        self.assertEqual(self.creates()[-1][2:4], ["--worktree", "path:" + other])
        with open(os.path.join(self.home, "records", "anchor.json")) as f:
            self.assertEqual(json.load(f)["anchor"], other)
        self.ok("stop", "a1", "--force")

    def test_hidden_refusals_stop_before_anything(self):
        self.begun()
        done = self.agent("move", "a1", "--hidden")  # 아직 숨은 자리다
        self.assertEqual(done.returncode, 2)
        self.assertIn("터미널이 관리하는 워크트리로 옮긴 에이전트", done.stderr)
        done = self.agent("move", "a1", "--hidden", "--worktree")
        self.assertEqual(done.returncode, 2)
        self.ok("move", "a1", "--worktree")
        with open(os.path.join(self.new, "a.txt"), "a") as f:
            f.write("two\n")
        done = self.agent("move", "a1", "--hidden")
        self.assertEqual(done.returncode, 2)
        self.assertIn("커밋 안 된 변경", done.stderr)
        self.assertEqual([c for c in self.orca() if c[:2] == ["worktree", "rm"]], [])
        self.assertEqual(self.state(), "idle")
        self.assertEqual(self.adopted()["a1"]["folder"], self.new)
        self.ok("stop", "a1", "--force")

    def test_hidden_failure_puts_the_orca_worktree_back(self):
        sid = self.begun()["session_id"]
        head = self.git(self.folder, "rev-parse", "HEAD")[1]
        self.ok("move", "a1", "--worktree")
        self.set_lines("forget", "projects/repo-a1")  # 숨은 자리에서만 이어 띄우기가 대화를 못 찾는다
        done = self.agent("move", "a1", "--hidden")
        self.assertEqual(done.returncode, 1, done.stderr)
        back = json.loads(done.stdout)
        self.assertEqual((back["moved"], back["failed_at"]), (False, "resume"))
        undone = " ".join(back["undone"])
        for part in ("등록 기록", "새 홈", "숨은 작업 경로", "옛 자리에서 다시 띄움"):
            self.assertIn(part, undone)
        self.assertFalse(os.path.exists(self.folder))
        self.assertEqual(self.adopted()["a1"]["folder"], self.new)
        self.assertEqual(self.git(self.new, "symbolic-ref", "--short", "HEAD")[1], "feat/a1")
        self.assertEqual(self.git(self.new, "rev-parse", "HEAD")[1], head)
        self.assertEqual([c for c in self.orca() if c[:2] == ["worktree", "rm"]], [])
        self.assertEqual(self.state(), "idle")
        info = self.ok("info", "a1")
        self.assertEqual((info["folder"], info["session_id"]), (self.new, sid))
        self.ok("stop", "a1", "--force")

    def test_a_detached_folder_moves_both_ways(self):
        sid = self.begun()["session_id"]
        head = self.git(self.folder, "rev-parse", "HEAD")[1]
        self.git(self.folder, "checkout", "-q", "--detach")
        moved = self.ok("move", "a1", "--worktree")
        self.assertTrue(moved["moved"], moved)
        self.assertNotEqual(self.git(self.new, "symbolic-ref", "-q", "HEAD")[0], 0)  # 가지 없이
        self.assertEqual(self.git(self.new, "rev-parse", "HEAD")[1], head)
        self.assertFalse(self.branch_exists("t/a1"))
        self.assertFalse(os.path.exists(self.folder))
        back = self.ok("move", "a1", "--hidden")
        self.assertTrue(back["moved"], back)
        self.assertNotEqual(self.git(self.folder, "symbolic-ref", "-q", "HEAD")[0], 0)
        self.assertEqual(self.git(self.folder, "rev-parse", "HEAD")[1], head)
        self.assertFalse(os.path.exists(self.new))
        self.assertEqual(self.ok("info", "a1")["session_id"], sid)
        self.assertTrue(self.branch_exists("feat/a1"))
        self.ok("stop", "a1", "--force")


class FarOldTabTest(FarBase):
    """다른 기기(가짜 ssh)의 에이전트도 같은 길 — 셸만 남았는지는 그 기기에서(실행 앞머리 너머) 본다."""

    def test_far_start_closes_the_old_tab_when_only_a_shell_is_left(self):
        self.set_lines("visible", self.far_root)
        presets_with(self, tty=ORCA_TTY)
        _, shell, tty = open_tty(self, ["/bin/sh"], dict(self.env, PS1="$ "))
        sid = self.ok("start", "a1", "--branch", "feat/a1", "--machine", "far", "--prompt", "준비")["session_id"]
        old = self.ok("info", "a1", "--machine", "far")["handle"]
        home = os.path.join(self.far_folder, ".agents", "home", "claude")
        for name in os.listdir(os.path.join(home, "sessions")):
            if re.match(r"^[0-9]+\.json$", name):
                with open(os.path.join(home, "sessions", name)) as f:
                    os.kill(json.load(f)["pid"], 15)
        self.assertTrue(wait_for(lambda: self.ok("state", "a1", "--machine", "far")["state"] == "absent"))
        with open(os.path.join(home, "worker-thread", sid, "pid")) as f:
            launcher = int(f.read().strip())
        os.kill(launcher, 15)
        self.assertTrue(wait_for(lambda: subprocess.run(["kill", "-0", str(launcher)],
                                                        stderr=subprocess.DEVNULL).returncode != 0))
        self.set_lines("tty." + old, tty)
        self.set_lines("pty." + old, str(shell))  # 탭의 프로세스는 남은 셸 — 살아 있어 탭까지 닫힌다
        got = self.ok("start", "a1", "--machine", "far")
        self.assertEqual((got["session_id"], got["tab"]), (sid, "new"))
        self.assertTrue(got["old_tab"]["closed"])
        self.assertEqual([c[3] for c in self.closes()], [old])
        self.ok("stop", "a1", "--machine", "far", "--force")


class FarWatchTest(FarBase):
    """다른 기기의 에이전트의 살핌 프로세스 — 그 기기에서(실행 앞머리 너머) 그 기기의 모음 코드로 떼어 띄우고, state·info 의 watch 칸이
    그 기기 것을 보이고, stop·remove 가 그 기기에서 내린다. 그 기기의 모음은 진짜 코드(이 저장소의 플러그인을 가리키는 링크)."""

    def setUp(self):
        super().setUp()
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = "0.4"
        os.makedirs(os.path.join(self.far_kit, ".claude-plugin"))
        shutil.copy(os.path.join(self.kit, ".claude-plugin", "marketplace.json"),
                    os.path.join(self.far_kit, ".claude-plugin", "marketplace.json"))
        os.makedirs(os.path.join(self.far_kit, "plugins"))
        os.symlink(PLUGIN_DIR, os.path.join(self.far_kit, "plugins", "agents"))
        os.symlink(os.path.join(os.path.dirname(PLUGIN_DIR), "place"), os.path.join(self.far_kit, "plugins", "place"))
        self.set_lines("visible", self.far_root)
        self.far_home = os.path.join(self.far_folder, ".agents", "home", "claude")

    def command_of(self, pid):
        done = subprocess.run(["ps", "-o", "command=", "-p", str(pid)], stdout=subprocess.PIPE, universal_newlines=True)
        return done.stdout.strip() if done.returncode == 0 else ""

    def test_watcher_lives_on_the_far_machine_from_its_kit_and_stop_takes_it_down_there(self):
        got = self.ok("start", "a1", "--branch", "feat/a1", "--machine", "far", "--prompt", "준비")
        pid = got["watch"]["pid"]
        self.assertTrue(got["watch"]["alive"], got["notices"])
        self.assertIn(os.path.join(self.far_kit, "plugins", "agents", "src", "scripts", WATCHER),
                      self.command_of(pid))  # 그 기기의 모음 코드로 돈다
        with open(os.path.join(self.far_home, "records", "watch.json")) as f:
            self.assertEqual(json.load(f)["pid"], pid)
        for command in ("state", "info"):
            seen = self.ok(command, "a1", "--machine", "far")
            self.assertEqual((seen["watch"]["pid"], seen["watch"]["alive"]), (pid, True))
        time.sleep(1.5)  # 몇 간격 돌아도 끝나지 않는다
        self.assertIn(WATCHER, self.command_of(pid))
        self.assertIn("살핌 시작", open(os.path.join(self.far_home, "watch.log")).read())
        self.ok("stop", "a1", "--machine", "far", "--force")
        self.assertTrue(wait_for(lambda: WATCHER not in self.command_of(pid), 10))
        self.assertFalse(os.path.exists(os.path.join(self.far_home, "records", "watch.json")))


    def test_watcher_on_the_far_machine_runs_with_the_python_in_its_bin(self):
        shim = os.path.join(self.top, "farbin")
        os.makedirs(shim)
        seen = os.path.join(self.top, "farbin.seen")
        with open(os.path.join(shim, "python3"), "w") as f:
            f.write('#!/bin/sh\necho "$*" >> %s\nexec %s "$@"\n' % (shlex.quote(seen), shlex.quote(sys.executable)))
        os.chmod(os.path.join(shim, "python3"), 0o755)
        with open(os.path.join(self.bin, "ssh"), "w") as f:
            f.write(FAKE_SSH_JOIN)
        machines = dict(self.parts["machines"])
        machines["far"] = dict(machines["far"], bin=[shim])
        self.write("machines", machines)
        got = self.ok("start", "a1", "--branch", "feat/a1", "--machine", "far", "--prompt", "준비")
        self.assertTrue(got["watch"]["alive"], got["notices"])
        with open(seen) as f:
            self.assertIn(WATCHER + " spawn", f.read())  # 그 기기의 bin 에 든 python3 로 떼어 띄웠다
        self.ok("stop", "a1", "--machine", "far", "--force")


class WaitingAlertTest(Base):
    """확인 창 기다림(Claude 의 상태 waiting — AskUserQuestion 창·권한 묻기·붙잡힌 세션 간 글) — state·info 가 몇 분째인지와 무슨 창인지
    보이고, 살핌 프로세스가 문턱(AGENTS_AGENT_WAITING_ALERT_SECONDS)을 넘으면 그 에이전트의 부모(hierarchy)에게 한 줄 알리고,
    풀릴 때까지 같은 간격으로 되풀이한다. 마지막 알린 때는 그 세션 기록(agent-home alert)에 — 살핌 프로세스가 다시 떠도 간격 안에는
    또 알리지 않는다. 가짜 claude 는 bin/status·since·waiting_for 로 등록을 적는다."""
    EVERY = "0.3"
    watcher = WatchTest.watcher
    alive = WatchTest.alive
    gone = WatchTest.gone
    log = WatchTest.log

    def setUp(self):
        super().setUp()
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = self.EVERY
        self.env["AGENTS_AGENT_WAITING_ALERT_SECONDS"] = "1"

    def route(self):
        """부모(boss — 손으로 띄운 윗선 세션, 세팅의 세션 가리킴)가 떠 있는 꼴."""
        self.hand_session("boss")

    def told(self):
        return [r["message"]["content"] for r in self.inbox_rows() if "확인 창" in r["message"]["content"]]

    def box(self, minutes, waiting_for="permission prompt"):
        self.set_lines("since", str(int((time.time() - minutes * 60) * 1000)))
        self.set_lines("waiting_for", waiting_for)
        self.set_status("waiting")

    def said(self, sid, *rows, home=None):
        """대화 기록 끝에 줄을 더한다(가짜 claude 가 첫 지시로 만든 기록)."""
        found = [os.path.join(d, sid + ".jsonl") for d in
                 [os.path.join(home or self.home, "projects", n) for n in os.listdir(os.path.join(home or self.home, "projects"))]
                 if os.path.exists(os.path.join(d, sid + ".jsonl"))]
        with open(found[0], "a") as f:
            for row in rows:
                f.write(json.dumps(row) + "\n")

    def calls(self, sid, tool, home=None):
        self.said(sid, {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "tool_use", "id": "toolu_9", "name": tool, "input": {}}]}}, {"type": "data-flow-records"}, home=home)

    def test_state_and_info_show_how_long_and_what_box(self):
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = "60"  # 알림은 이 시험의 몫이 아니다
        sid = self.started()["session_id"]
        self.assertIsNone(self.ok("state", "a1")["waiting"])
        self.calls(sid, "Bash")
        self.box(20)
        for command in ("state", "info"):
            got = self.ok(command, "a1")
            self.assertEqual(got["state"], "waiting", command)
            box = got["waiting"]
            self.assertEqual((box["minutes"], box["for"], box["tool"], box["what"], box["told"]),
                             (20, "permission prompt", "Bash", "Bash 허락 묻기", None), command)
            self.assertTrue(box["since"].startswith("20"))
        self.calls(sid, "AskUserQuestion")
        self.set_lines("waiting_for", "input needed")
        self.assertEqual(self.ok("state", "a1")["waiting"]["what"], "질문 창(AskUserQuestion)")
        self.said(sid, {"type": "user", "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "toolu_9", "content": "x"}]}})
        self.set_lines("waiting_for", "permission prompt")  # 도구 부름 없는 허락 — 붙잡힌 세션 간 글
        self.assertEqual(self.ok("info", "a1")["waiting"]["what"], "허락 묻기(도구 부름 아님 — 다른 세션의 글 받기 등)")
        self.set_status("idle")
        self.assertEqual((self.state(), self.ok("state", "a1")["waiting"], self.ok("info", "a1")["waiting"]),
                         ("idle", None, None))

    def test_watcher_tells_upward_past_the_threshold_and_again_each_interval_until_released(self):
        self.route()
        sid = self.started()["session_id"]
        self.calls(sid, "Bash")
        began = time.time()
        self.box(20)
        self.assertTrue(wait_for(lambda: self.told(), 10), self.log())
        self.assertEqual(self.told()[0], "[agent → boss] a1 이 확인 창에서 20분째 기다린다(Bash 허락 묻기 · 기기 me)")
        # 되풀이를 조건으로 기다린다(고정 3.2초는 부하에서 살핌이 느려 한 번만 알린 채 끝났다).
        # 살핌은 0.3초마다, 알림은 1초마다만 — 흐른 시간에 견줘 1초 간격보다 잦지 않다
        self.assertTrue(wait_for(lambda: len(self.told()) >= 2, 20), self.told())
        count = len(self.told())
        self.assertLessEqual(count, int(time.time() - began) + 1, self.told())
        told = self.ok("state", "a1")["waiting"]["told"]
        self.assertTrue(told["count"] >= count - 1 and told["at"].startswith("20"), told)
        self.set_status("idle")
        self.assertTrue(wait_for(lambda: "풀림" in self.log(), 5), self.log())
        after = len(self.told())
        time.sleep(1.5)
        self.assertEqual(len(self.told()), after)  # 풀리면 멈춘다
        with open(os.path.join(self.home, "records", sid + ".json")) as f:
            self.assertNotIn("alert", json.load(f))

    def test_threshold_counts_from_when_the_box_came_up(self):
        self.env["AGENTS_AGENT_WAITING_ALERT_SECONDS"] = "2.5"
        self.route()
        self.started()
        shown = time.time()
        self.box(0)
        time.sleep(1.2)
        told = self.told()
        if time.time() - shown < 2.3:  # 부하로 이 줄이 문턱(2.5초) 가까이 밀렸으면 "아직 없음"을 단정하지 않는다(일꾼 여럿에서 흔들림)
            self.assertEqual(told, [])  # 문턱 전에는 알리지 않는다
        self.assertTrue(wait_for(lambda: self.told(), 6), self.log())
        self.assertIn("0분째", self.told()[0])

    def test_a_new_watcher_does_not_tell_again_inside_the_interval(self):
        self.env["AGENTS_AGENT_WAITING_ALERT_SECONDS"] = "60"  # 창은 20분 전에 떴다 — 첫 알림은 바로, 다음은 60초 뒤
        self.route()
        self.started()
        self.box(20)
        self.assertTrue(wait_for(lambda: self.told(), 10), self.log())
        old = wait_for(self.watcher)
        os.kill(old, 15)
        self.assertTrue(self.gone(old))
        self.ok("state", "a1")  # 새 살핌 프로세스를 붙인다
        new = wait_for(lambda: self.watcher() if self.watcher() not in (None, old) else None)
        self.assertTrue(new)
        time.sleep(1.5)
        self.assertEqual(len(self.told()), 1)  # 기록에 남은 마지막 알린 때로 간격을 지킨다

    def test_without_a_parent_it_is_quiet_but_visible(self):
        self.started()
        os.remove(os.path.join(self.home, "records", "hierarchy.json"))  # 부모 없음(이 기능 전에 띄운 에이전트 꼴)
        self.box(20)
        self.assertTrue(wait_for(lambda: "부모" in self.log(), 10), self.log())
        box = self.ok("state", "a1")["waiting"]
        self.assertEqual((box["minutes"], box["told"]), (20, None))
        self.assertTrue(self.alive(self.watcher()))
        self.assertEqual(sum("부모" in line for line in self.log().splitlines()), 1)  # 같은 글은 한 줄만


NO_TOKEN_NOTICE = "쓸 토큰 없음 — "  # state·info 의 notices 줄 머리


class NoTokenAlertTest(Base):
    """쓸 토큰 없음(agent-auth check 의 none): 살핌이 처음 보면 그 에이전트의 부모에게 한 줄 알리고, 풀릴 때(keep·
    switch) 한 줄 더 — 그 사이에는 되풀이하지 않는다(none 은 보통 풀 전체 고갈이라 에이전트 전부가 한꺼번에 켜지고
    부모도 같은 풀이라 되풀이한 글은 쌓이기만 했다). 부모 기록이 없으면 보내지 않고 살핌 로그(같은 글은 한 줄)와 state·info 의 notices 에
    보인다. 기록은 그 세션 기록의 알림 종류 칸(agent-home alert --kind)."""
    EVERY = "0.3"
    watcher = WatchTest.watcher
    log = WatchTest.log

    def setUp(self):
        super().setUp()
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = self.EVERY
        self.env["AGENTS_AGENT_WAITING_ALERT_SECONDS"] = "1"

    def told(self):
        return [r["message"]["content"] for r in self.inbox_rows() if "쓸 토큰이 없다" in r["message"]["content"]]

    def cleared(self):
        return [r["message"]["content"] for r in self.inbox_rows() if "쓸 토큰이 다시 생겼다" in r["message"]["content"]]

    def no_token(self):
        self.write("usage", {"t1": usage(0.99), "t2": rejected()})

    def shown(self, command):
        return [n for n in self.ok(command, "a1")["notices"] if n.startswith(NO_TOKEN_NOTICE)]

    def test_watcher_tells_the_parent_once_when_it_starts_and_once_when_it_clears(self):
        self.hand_session("boss")
        sid = self.started()["session_id"]
        self.no_token()
        self.assertTrue(wait_for(lambda: self.told(), 10), self.log())
        self.assertTrue(self.told()[0].startswith("[agent → boss] a1 에 쓸 토큰이 없다(지금 토큰 t1"), self.told())
        time.sleep(3.5)  # 되풀이 간격(1초)을 몇 번 넘겨도 다시 알리지 않는다(살핌은 0.3초마다)
        self.assertEqual(len(self.told()), 1, self.told())
        for command in ("state", "info"):
            self.assertEqual(len(self.shown(command)), 1, command)
        self.assertEqual(self.cleared(), [])
        self.set_usage(t1=0.1, t2=0.1)  # 풀림(keep)
        self.assertTrue(wait_for(lambda: self.cleared(), 10), self.log())
        self.assertEqual(self.cleared(), ["[agent → boss] a1 에 쓸 토큰이 다시 생겼다(기기 me) — 토큰을 갈 수 있다"])
        self.assertTrue(wait_for(lambda: "쓸 토큰 생김" in self.log(), 10), self.log())
        time.sleep(1.5)
        self.assertEqual((len(self.told()), len(self.cleared())), (1, 1))  # 풀림도 한 번
        with open(os.path.join(self.home, "records", sid + ".json")) as f:
            self.assertNotIn("alert:no-token", json.load(f))
        self.assertEqual(self.shown("state"), [])
        self.no_token()  # 다시 켜지면 다시 처음 한 번
        self.assertTrue(wait_for(lambda: len(self.told()) == 2, 10), self.log())

    def test_unmeasured_token_holds_the_alert_without_clearing(self):
        """지금 토큰을 못 재면 check 는 keep(못 잼)을 답한다 — 풀림이 아니라 판정 보류: 켜짐 기록을 두고 풀림을 보내지 않는다(리뷰
        전에는 "쓸 토큰이 다시 생겼다"가 거짓으로 나갔다)."""
        self.hand_session("boss")
        self.started()
        self.no_token()
        self.assertTrue(wait_for(lambda: self.told(), 10), self.log())
        self.write("usage", {"t1": {"error": "network"}, "t2": rejected()})  # 지금 토큰 못 잼 → keep(못 잼)
        time.sleep(2.0)  # 살핌 여러 번(0.3초마다)
        self.assertEqual(self.cleared(), [], self.log())
        self.assertEqual(len(self.shown("state")), 1)  # 켜짐 그대로
        self.set_usage(t1=0.1, t2=0.1)  # 잰 값으로 keep — 풀림
        self.assertTrue(wait_for(lambda: self.cleared(), 10), self.log())
        self.assertEqual(len(self.told()), 1)

    def test_a_start_that_could_not_be_sent_is_sent_on_a_later_look(self):
        self.started()  # 부모 boss(손 세션)가 아직 떠 있지 않다 — 보내지 못한다
        self.no_token()
        self.assertTrue(wait_for(lambda: "쓸 토큰 없음 — 부모 boss 에 보내지 못했다" in self.log(), 10), self.log())
        self.assertEqual(self.told(), [])
        self.hand_session("boss")
        self.assertTrue(wait_for(lambda: self.told(), 10), self.log())
        time.sleep(1.5)
        self.assertEqual(len(self.told()), 1, self.told())  # 보낸 뒤에는 되풀이하지 않는다

    def test_a_clear_that_could_not_be_sent_is_sent_on_a_later_look(self):
        boss, _ = self.hand_session("boss")
        self.started()
        self.no_token()
        self.assertTrue(wait_for(lambda: self.told(), 10), self.log())
        boss.terminate()
        boss.wait()
        self.set_usage(t1=0.1, t2=0.1)  # 풀림 — 부모가 내려가 있어 보내지 못한다
        self.assertTrue(wait_for(lambda: "쓸 토큰 없음 풀림 — 부모 boss 에 보내지 못했다" in self.log(), 10), self.log())
        self.assertEqual(len(self.shown("state")), 1)  # 기록은 두고 다음 살핌에 다시
        self.hand_session("boss")
        self.assertTrue(wait_for(lambda: self.cleared(), 10), self.log())
        self.assertTrue(wait_for(lambda: "쓸 토큰 생김" in self.log(), 10), self.log())
        time.sleep(1.5)
        self.assertEqual(len(self.cleared()), 1, self.cleared())
        self.assertEqual(self.shown("state"), [])

    def test_without_a_parent_it_is_logged_once_and_shown_in_state_and_info(self):
        self.started()
        os.remove(os.path.join(self.home, "records", "hierarchy.json"))  # 부모 없음
        self.no_token()
        self.assertTrue(wait_for(lambda: "쓸 토큰 없음 — 부모 기록이 없어 알리지 않는다" in self.log(), 10), self.log())
        time.sleep(1.5)
        self.assertEqual(sum("부모 기록이 없어" in line for line in self.log().splitlines()), 1, self.log())  # 같은 글은 한 줄
        for command in ("state", "info"):
            self.assertEqual(len(self.shown(command)), 1, command)
        self.assertEqual(self.told(), [])
        self.set_usage(t1=0.1, t2=0.1)  # 알린 적이 없으면 풀림도 보내지 않는다(기록만 거둔다)
        self.assertTrue(wait_for(lambda: "쓸 토큰 생김" in self.log(), 10), self.log())
        self.assertEqual(self.cleared(), [])


class AlertTextTest(unittest.TestCase):
    """알림 표의 글 채우기: 풀림 글(cleared)은 칸 설명대로 name·machine·count 를 받고, 모르는 열쇠는 '{열쇠}'
    그대로 둔다 — 알림을 더하다 칸 이름을 틀려도 KeyError 로 한 번 보기가 죽지 않게."""

    def test_cleared_text_gets_count_and_unknown_keys_stay(self):
        sys.path.insert(0, SCRIPTS)
        from agent.libs import look, parent
        sent = []
        row = look.ALERTS[1]._replace(cleared="{name} {machine} {count}번 {nope}", to=lambda agent: {"name": "boss"})

        class Agent(object):
            name, machine = "a1", "me"

        kept = parent.deliver
        parent.deliver = lambda to, text, sender: sent.append(text)
        try:
            self.assertTrue(look._cleared(Agent(), row, look._Log([]), 3))
        finally:
            parent.deliver = kept
        self.assertEqual(sent, ["a1 me 3번 {nope}"])

    def test_every_alert_text_fills_with_its_fields(self):
        sys.path.insert(0, SCRIPTS)
        from agent.libs import look
        fields = {"name": "a1", "machine": "me", "parent": "boss", "count": 1, "why": "x", "minutes": 20, "what": "창",
                  "token": "t1", "reason": "r"}
        for row in look.ALERTS:
            for text in (row.text, row.sent, row.failed, row.nobody, row.off, row.cleared):
                if text:
                    self.assertNotIn("{", look._say(text, **fields), text)


class FarWaitingAlertTest(FarBase):
    """다른 기기의 에이전트 — 그 기기에서 도는 살핌 프로세스가 같은 코드로 확인 창을 재고 부모에게 알린다(그 기기의 세팅으로 —
    시험에서는 가짜 ssh 가 이 기기 환경을 물려 같은 세팅 파일을 읽는다)."""

    route = WaitingAlertTest.route
    told = WaitingAlertTest.told
    box = WaitingAlertTest.box
    said = WaitingAlertTest.said
    calls = WaitingAlertTest.calls

    def setUp(self):
        super().setUp()
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = "0.3"
        self.env["AGENTS_AGENT_WAITING_ALERT_SECONDS"] = "1"
        os.makedirs(os.path.join(self.far_kit, ".claude-plugin"))  # 그 기기의 모음 — 진짜 코드(FarWatchTest 와 같은 꼴)
        shutil.copy(os.path.join(self.kit, ".claude-plugin", "marketplace.json"),
                    os.path.join(self.far_kit, ".claude-plugin", "marketplace.json"))
        os.makedirs(os.path.join(self.far_kit, "plugins"))
        os.symlink(PLUGIN_DIR, os.path.join(self.far_kit, "plugins", "agents"))
        os.symlink(os.path.join(os.path.dirname(PLUGIN_DIR), "place"), os.path.join(self.far_kit, "plugins", "place"))
        self.set_lines("visible", self.far_root)
        self.far_home = os.path.join(self.far_folder, ".agents", "home", "claude")

    def test_far_watcher_tells_the_parent_too(self):
        self.route()
        got = self.ok("start", "a1", "--branch", "feat/a1", "--machine", "far", "--prompt", "준비")
        self.assertTrue(got["watch"]["alive"], got["notices"])
        self.calls(got["session_id"], "AskUserQuestion", home=self.far_home)
        self.box(20, "input needed")
        self.assertTrue(wait_for(lambda: self.told(), 10))
        self.assertEqual(self.told()[0],
                         "[agent → boss] a1 이 확인 창에서 20분째 기다린다(질문 창(AskUserQuestion) · 기기 far)")
        seen = self.ok("state", "a1", "--machine", "far")
        self.assertEqual((seen["state"], seen["waiting"]["minutes"], seen["waiting"]["told"]["count"] >= 1),
                         ("waiting", 20, True))
        self.ok("stop", "a1", "--machine", "far", "--force")


class RemoveFailTest(Base):
    """remove 는 무엇을 내리기 전에 닫을 수 있는지 먼저 본다. 기다림이 끝난 뒤 닫지 못하면 내려간 채 남기고(Claude·탭·살핌 모두
    내림, 작업 경로·홈은 그대로) state·info 의 last 와 다음 명령의 notices(한 번)로 보인다."""

    watcher, alive, gone = WatchTest.watcher, WatchTest.alive, WatchTest.gone

    def setUp(self):
        super().setUp()
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = "60"

    def test_remove_that_cannot_close_takes_nothing_down(self):
        self.started()
        pid = wait_for(self.watcher)
        self.git(self.folder, "commit", "-q", "--allow-empty", "-m", "not merged")
        for force in ([], ["--force"]):
            done = self.agent("remove", "a1", *force)
            self.assertEqual(done.returncode, 2, done.stdout)
            self.assertIn("아무것도 내리지 않았다", done.stderr)
            self.assertIn("합쳐지지 않은", done.stderr)
        self.assertEqual(self.state(), "idle")
        self.assertTrue(self.alive(pid))
        self.assertEqual(self.closes(), [])
        self.git(self.root, "branch", "-f", "tech/main", "feat/a1")
        with open(os.path.join(self.folder, "x.txt"), "w") as f:
            f.write("x\n")
        done = self.agent("remove", "a1")
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertIn("커밋 안 된 변경", done.stderr)
        self.assertEqual(self.state(), "idle")
        self.ok("stop", "a1", "--force")
        last = self.ok("state", "a1")["last"]
        self.assertEqual((last["what"], last["outcome"]), ("stop", "done"))

    def test_remove_that_fails_after_the_wait_leaves_it_down_and_tells_once(self):
        got = self.started()
        sid = got["session_id"]
        pid = wait_for(self.watcher)
        self.set_busy()
        self.assertTrue(self.ok("remove", "a1")["waiting"])
        with open(os.path.join(self.folder, "x.txt"), "w") as f:
            f.write("x\n")  # 기다리는 사이 생긴 변경 — 앞에서 본 것으로는 못 막는다
        self.set_status("idle")
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("outcome") == "failed"))
        detail = self.result(sid)["detail"]
        self.assertIn("내려간 채 남김", detail)
        self.assertIn("커밋 안 된 변경", detail)
        # 한 가지 상태: Claude·탭·살핌 모두 내림, 작업 경로·홈은 그대로
        self.assertTrue(self.gone(pid))
        self.assertIsNone(self.watcher())
        self.assertEqual([c[3] for c in self.closes()], [got["handle"]])
        self.assertFalse(os.path.exists(os.path.join(self.home, "worker-thread", sid)))
        self.assertTrue(os.path.isdir(self.home) and os.path.isdir(self.folder))
        seen = self.ok("state", "a1")
        self.assertEqual(seen["state"], "absent")
        self.assertEqual((seen["last"]["what"], seen["last"]["outcome"]), ("remove", "failed"))
        self.assertIn("내려간 채 남김", seen["last"]["detail"])
        told = [n for n in seen["notices"] if "실패" in n]
        self.assertEqual(len(told), 1, seen["notices"])
        self.assertIn("remove", told[0])
        again = self.ok("state", "a1")  # 알림은 한 번만, last 는 계속 보인다
        self.assertEqual(again["last"]["outcome"], "failed")
        self.assertEqual([n for n in again["notices"] if "실패" in n], [])
        info = self.ok("info", "a1")
        self.assertEqual((info["last"]["what"], info["last"]["outcome"]), ("remove", "failed"))
        self.assertEqual([n for n in info["notices"] if "실패" in n], [])
        os.remove(os.path.join(self.folder, "x.txt"))
        self.ok("remove", "a1")
        self.assertFalse(os.path.exists(self.folder))

    def test_failure_is_told_on_the_next_command_of_any_kind(self):
        got = self.started()
        sid = got["session_id"]
        self.set_busy()
        self.ok("remove", "a1")
        with open(os.path.join(self.folder, "x.txt"), "w") as f:
            f.write("x\n")
        self.set_status("idle")
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("outcome") == "failed"))
        again = self.ok("start", "a1")
        self.assertEqual(len([n for n in again["notices"] if "마지막 기다림(remove)이 실패했다" in n]), 1, again["notices"])
        self.assertEqual([n for n in self.ok("state", "a1")["notices"] if "실패" in n], [])
        self.ok("stop", "a1", "--force")


class SessionPointTest(Base):
    """세팅 agents.agent.sessions 의 세션 가리킴({"home", "session"[, "folder"][, "machine"]}) — 플러그인으로 띄우지 않은 세션의
    홈에서 이름이 같고 살아 있는 등록의 소켓을 그때그때 읽어 직접 쓴다(가짜 claude 의 가짜 소켓). send 가 받는 쪽 플러그인 에이전트를
    못 찾았을 때의 길이자, 부모가 손 세션일 때(send --upward·확인 창 알림 — test_parent.py)의 길."""

    def setUp(self):
        super().setUp()
        self.up_home = os.path.join(self.top, "up-home")
        self.up_work = os.path.join(self.top, "up-work")
        os.makedirs(self.up_work)

    def upper(self, name="mgr", cwd=None):
        return self.hand_session(name, self.up_home, cwd or self.up_work)

    def down(self, proc):
        proc.terminate()
        proc.wait()
        self.assertTrue(wait_for(lambda: not os.path.exists(
            os.path.join(self.up_home, "sessions", "%d.json" % proc.pid))))

    def point(self, **extra):
        self.set_agent({"sessions": {"mgr": dict({"home": self.up_home, "session": "mgr"}, **extra)}})

    def test_session_point_writes_to_the_live_socket_and_follows_a_new_one(self):
        os.makedirs(os.path.join(self.up_home, "sessions"))
        with open(os.path.join(self.up_home, "sessions", "999999.json"), "w") as f:  # 강제로 꺼져 남은 낡은 등록
            json.dump({"pid": 999999, "name": "mgr", "procStart": "x", "messagingSocketPath": "/nowhere"}, f)
        first, sock = self.upper()
        self.point()
        got = self.ok("send", "mgr", "끝났다 — 'B-1'", "--from", "a1")
        self.assertEqual((got["to"], got["from"], got["route"], got["sent"], got["socket"]),
                         ("mgr", "a1", "upward-session", True, sock))
        self.assertEqual(got["session"]["pid"], first.pid)
        self.assertRegex(got["msg_id"], SID_FORM)
        last = self.inbox_rows()[-1]
        self.assertEqual((last["type"], last["from"], last["message"]["content"], last["msg_id"]),
                         ("user", "a1", "[a1 → mgr] 끝났다 — 'B-1'", got["msg_id"]))
        self.assertEqual(set(last), {"type", "message", "from", "msg_id"})  # 보내는 쪽 이름 말고 꾸민 칸이 없다
        # 그 세션이 다시 뜨면(소켓이 바뀌면) 그때 읽은 새 소켓으로
        self.down(first)
        second, sock2 = self.upper()
        self.assertNotEqual(sock, sock2)
        self.assertEqual(self.ok("send", "mgr", "또", "--from", "a1")["socket"], sock2)
        # 살아 있는 것이 없으면 홈·이름·찾은 수를 알리고 멈춘다
        self.down(second)
        done = self.agent("send", "mgr", "hi", "--from", "a1")
        self.assertEqual(done.returncode, 2)
        for word in (self.up_home, "mgr", "0"):
            self.assertIn(word, done.stderr)
        # 같은 이름이 둘이면 추측하지 않는다 — folder 로 좁히면 된다
        other = os.path.join(self.top, "up-other")
        os.makedirs(other)
        self.upper()
        _, sock4 = self.upper(cwd=other)
        done = self.agent("send", "mgr", "hi", "--from", "a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("2", done.stderr)
        self.point(folder=other)
        self.assertEqual(self.ok("send", "mgr", "hi", "--from", "a1")["socket"], sock4)

    def test_plain_send_falls_back_to_the_session_point_and_hints_otherwise(self):
        self.upper()
        done = self.agent("send", "mgr", "hi", "--from", "a1")  # 세팅의 세션 가리킴 표에 없다
        self.assertEqual(done.returncode, 2)
        self.assertIn("돌고 있지 않다", done.stderr)
        self.assertIn("agents.agent.sessions", done.stderr)
        self.point()
        got = self.ok("send", "mgr", "hi", "--from", "a1")
        self.assertEqual((got["route"], got["sent"], got["from"]), ("upward-session", True, "a1"))
        self.assertTrue(any("sessions" in n for n in got["notices"]), got["notices"])
        self.assertEqual(self.inbox_rows()[-1]["message"]["content"], "[a1 → mgr] hi")
        # 플러그인 에이전트에 보내는 길은 그대로(어느 길로 갔는지) — 표에 boss 가 없어 부모는 mgr 로 준다
        self.ok("start", "a1", "--branch", "feat/a1", "--prompt", "준비", "--parent", "mgr")
        got = self.ok("send", "a1", "hi", "--from", "mgr")
        self.assertEqual(got["route"], "agent")
        self.ok("stop", "a1", "--force")


class FarSessionPointTest(FarBase):
    """세션 가리킴의 세션이 다른 기기에 있을 때 — machine 으로 그 기기의 실행 앞머리(place 가 아는 닿는 길) 너머에서 찾고 쓴다."""

    def setUp(self):
        super().setUp()
        self.up_home = os.path.join(self.far, "up-home")
        self.up_work = os.path.join(self.far, "up-work")
        os.makedirs(self.up_work)

    def test_session_point_on_another_machine(self):
        _, sock = self.hand_session("mgr", self.up_home, self.up_work)
        self.set_agent({"sessions": {"mgr": {"home": self.up_home, "session": "mgr", "machine": "far"}}})
        got = self.ok("send", "mgr", "hi", "--from", "a1")
        self.assertEqual((got["route"], got["socket"], got["session"]["machine"]), ("upward-session", sock, "far"))
        self.assertEqual(self.inbox_rows()[-1]["message"]["content"], "[a1 → mgr] hi")
        self.set_agent({"sessions": {"mgr": {"home": self.up_home, "session": "mgr", "machine": "nowhere"}}})
        self.assertEqual(self.agent("send", "mgr", "hi", "--from", "a1").returncode, 2)


class FindPlaceTest(unittest.TestCase):
    """다른 플러그인(place)을 찾는 한 자리 — 환경 변수 → 저장소 안 형제 → 설치된 캐시 꼴, 못 찾으면 멈춘다."""

    def setUp(self):
        sys.path.insert(0, SCRIPTS)
        from agent.libs import packages
        from libs.errors import Stop
        self.packages, self.Stop = packages, Stop
        self.top = os.path.realpath(tempfile.mkdtemp(prefix="agt-place-"))
        self.addCleanup(shutil.rmtree, self.top, True)

    def tearDown(self):
        sys.path.remove(SCRIPTS)

    def place(self, root):
        os.makedirs(os.path.join(root, "src", "scripts", "workspace"))
        open(os.path.join(root, "src", "scripts", "workspace", "main.py"), "w").close()
        return os.path.realpath(root)

    def find(self, plugin_root, **env):
        return self.packages.find_place(plugin_root, env)

    def test_repo_sibling(self):
        here = self.packages.find_place(environ={})
        self.assertTrue(os.path.isfile(os.path.join(here, "src", "scripts", "workspace", "main.py")))
        self.assertEqual(os.path.basename(here), "place")
        mine = os.path.join(self.top, "plugins", "agents")
        sibling = self.place(os.path.join(self.top, "plugins", "place"))
        self.assertEqual(self.find(mine), sibling)

    def test_env_first_and_wrong_env_stops(self):
        other = self.place(os.path.join(self.top, "elsewhere"))
        self.place(os.path.join(self.top, "plugins", "place"))
        mine = os.path.join(self.top, "plugins", "agents")
        self.assertEqual(self.find(mine, PLACE_ROOT=other), other)
        with self.assertRaises(self.Stop) as caught:
            self.find(mine, PLACE_ROOT=os.path.join(self.top, "nothing"))
        self.assertIn("PLACE_ROOT", str(caught.exception))

    def test_installed_cache(self):
        cache = os.path.join(self.top, "cache", "studio")
        mine = os.path.join(cache, "agents", "0.2.0")
        os.makedirs(mine)
        one = self.place(os.path.join(cache, "place", "0.1.0"))
        self.assertEqual(self.find(mine), one)  # 판이 하나뿐이면 그것
        same = self.place(os.path.join(cache, "place", "0.2.0"))
        self.assertEqual(self.find(mine), same)  # 같은 판이 먼저
        with self.assertRaises(self.Stop) as caught:
            self.find(os.path.join(cache, "agents", "0.3.0"))  # 여럿인데 같은 판이 없으면 고르지 않는다
        self.assertIn("여럿", str(caught.exception))

    def test_not_found_says_where(self):
        with self.assertRaises(self.Stop) as caught:
            self.find(os.path.join(self.top, "lonely", "agents"))
        text = str(caught.exception)
        for word in ("PLACE_ROOT", "형제", "캐시"):
            self.assertIn(word, text)


class TuningTest(unittest.TestCase):
    """조절 값(.env.example·.env.production·.env.test) — 열쇠가 셋 다 같고, 코드가 읽는 열쇠와 맞고,
    운영 값이 옮기기 전 코드 상수와 같다."""
    BEFORE = {'AGENTS_AGENT_START_WAIT_SECONDS': 10.0, 'AGENTS_AGENT_STOP_WAIT_SECONDS': 10.0, 'AGENTS_AGENT_MARK_WAIT_SECONDS': 10.0, 'AGENTS_AGENT_CANCEL_WAIT_SECONDS': 15.0, 'AGENTS_AGENT_POLL_SECONDS': 1.0, 'AGENTS_AGENT_CHECK_SECONDS': 0.5}  # 코드 상수에서 옮긴 운영 값(고정)

    ADDED = {'AGENTS_AGENT_WATCH_SECONDS': 300.0,  # 살핌 프로세스 간격(운영 300초)
             'AGENTS_AGENT_WAITING_ALERT_SECONDS': 900.0,  # 확인 창 알림 문턱·되풀이(15분)
             'AGENTS_AGENT_HANDOFF_WAIT_SECONDS': 600.0,  # 교대 직전 인계 턴의 상한(10분, 세팅이 이긴다)
             'AGENTS_AGENT_MARK_STALE_SECONDS': 900.0,  # 낡은 표지 상한(기본 15분)
             'AGENTS_AGENT_WORK_WAIT_SECONDS': 1800.0}  # 내리기 전 살아 있는 일의 상한(긴 시험에 여유, 세팅이 이긴다)
    LIMIT = dict(BEFORE, **ADDED)

    def files(self):
        # 플러그인 한 벌 .env.* 에서 이 패키지 몫(열쇠 앞머리 AGENTS_AGENT_)만
        return dict((name, dict((k, v) for k, v in tuning.parse(os.path.join(SRC, name)).items() if k.startswith("AGENTS_AGENT_")))
                    for name in (".env.example", ".env.production", ".env.test"))

    def test_three_files_have_the_same_keys(self):
        files = self.files()
        for name, values in files.items():
            self.assertEqual(sorted(values), sorted(files[".env.example"]), name)

    def test_code_reads_exactly_the_example_keys(self):
        # 조절 값 = 코드에 따옴표로 적힌 <패키지 접두>…_SECONDS 열쇠(시험이 그때그때 넣는 파일 경로 변수는 아니다)
        used = set()
        for sub in ("libs", "commands"):
            folder = os.path.join(PACKAGE_DIR, sub)
            for name in os.listdir(folder):
                if name.endswith(".py"):
                    with open(os.path.join(folder, name), encoding="utf-8") as f:
                        used |= set(re.findall(r"[\"'](AGENTS_AGENT_[A-Z0-9_]*_SECONDS)[\"']", f.read()))
        self.assertEqual(sorted(used), sorted(self.files()[".env.example"]))

    def test_production_values_are_the_old_constants(self):
        production = self.files()[".env.production"]
        self.assertEqual(dict((k, float(v)) for k, v in production.items()), self.LIMIT)
        self.assertEqual(self.files()[".env.example"], production)

    def test_test_values_are_positive_and_not_longer(self):
        test = self.files()[".env.test"]
        for key, value in test.items():
            self.assertTrue(0 < float(value) <= self.LIMIT[key], key)


class SourceTest(unittest.TestCase):
    def test_skills_of_the_plugin(self):
        plugin = PLUGIN_DIR
        found = sorted(os.path.relpath(os.path.join(base, n), plugin) for base, _, names in os.walk(plugin)
                       for n in names if n == "SKILL.md")
        self.assertEqual(found, sorted(os.path.join("src", "skills", s, "SKILL.md") for s in ("agent", "agent-auth", "settings")))

    def test_other_plugin_only_through_one_finder(self):
        for name, text in self.sources():
            if name == os.path.join("libs", "packages.py"):
                continue
            self.assertNotIn("PLACE_ROOT", text, name)
            self.assertNotIn("find_place", text, name)
            self.assertNotRegex(text, r"['\"/]place['\"/]", name)

    def sources(self):
        paths = [ENTRY]
        for sub in ("commands", "libs"):
            folder = os.path.join(PACKAGE_DIR, sub)
            paths += [os.path.join(folder, n) for n in sorted(os.listdir(folder)) if n.endswith(".py")]
        for path in paths:
            with open(path, encoding="utf-8") as f:
                yield os.path.relpath(path, PACKAGE_DIR), f.read()

    def test_other_packages_only_through_their_entries(self):
        pattern = re.compile(r"tokens\.json|machines\.json|project\.json|sessions/|records/|"
                             r"worker-thread/[0-9a-f<]|launch\.sh|import (machines|workspace)")
        for name, text in self.sources():
            self.assertIsNone(pattern.search(text), name)

    def test_never_types_into_a_terminal_and_no_force_kill(self):
        pattern = re.compile(r"terminal[\"',\s]+send|send-keys|SIGKILL|kill -9|update-ref|branch -D|rm -rf")
        for name, text in self.sources():
            self.assertIsNone(pattern.search(text), name)


class GrownKitTest(Base):
    """플러그인이 만든 홈(start 가 연 홈 — open 이 그때의 모음 플러그인 전부를 켰다)도 모음이 뒤에 자라면 빠진 것이 생긴다.
    agent fill 이 그 홈에도 빠진 것만 더하고, start·restart·state 가 빠진 것을 알린다(저절로 채우지 않는다)."""

    def setUp(self):
        super().setUp()
        self.set_lines("plugin_writes", "1")
        self.listing_path = os.path.join(self.local_kit, ".claude-plugin", "marketplace.json")
        with open(self.listing_path) as f:
            self.listing = json.load(f)
        self.new = self.listing["plugins"][-1]["name"]
        self.grown = "%s@%s" % (self.new, self.listing["name"])
        old = dict(self.listing, plugins=self.listing["plugins"][:-1])  # 모음이 자라기 전 — 마지막 플러그인이 없다
        with open(self.listing_path, "w") as f:
            json.dump(old, f)
        self.started()
        self.ok("stop", "a1", "--force")
        with open(self.listing_path, "w") as f:  # 모음이 자랐다
            json.dump(self.listing, f)

    def installs(self):
        with open(os.path.join(self.bin, "plugin.seen")) as f:
            return [line.split()[-1] for line in f.read().splitlines() if line.startswith("plugin install")]

    def enabled(self):
        with open(os.path.join(self.home, "settings.json")) as f:
            return json.load(f).get("enabledPlugins") or {}

    def missing_told(self, got):
        return [n for n in got["notices"] if "agent fill a1" in n]

    def test_fill_adds_only_the_plugin_the_kit_grew_and_is_told_until_then(self):
        self.assertNotIn(self.grown, self.enabled())
        told = self.missing_told(self.ok("state", "a1"))
        self.assertTrue(told and self.grown in told[0], told)
        started = self.ok("start", "a1")
        self.assertTrue(self.missing_told(started), started["notices"])
        self.assertTrue(self.missing_told(self.ok("restart", "a1", "--force")))
        self.ok("stop", "a1", "--force")
        before = self.installs()
        got = self.ok("fill", "a1")
        self.assertEqual(got["settings"]["plugins"], [self.grown])
        self.assertEqual(self.installs()[len(before):], [self.grown])
        self.assertIs(self.enabled()[self.grown], True)
        self.assertEqual(got["home"], self.home)
        self.assertTrue(os.path.isfile(got["settings"]["backup"]))
        self.assertTrue(any("다시 띄운 뒤" in n for n in got["notices"]), got["notices"])
        again = self.ok("fill", "a1")
        self.assertEqual((again["settings"]["plugins"], again["settings"]["backup"]), ([], None))
        self.assertEqual(self.installs()[len(before):], [self.grown])
        self.assertEqual(self.missing_told(self.ok("state", "a1")), [])

    def test_a_plugin_turned_off_in_the_made_home_stays_off(self):
        path = os.path.join(self.home, "settings.json")
        with open(path) as f:
            value = json.load(f)
        value["enabledPlugins"][self.grown] = False
        with open(path, "w") as f:
            json.dump(value, f)
        before = self.installs()
        got = self.ok("fill", "a1")
        self.assertEqual(got["settings"]["plugins"], [])
        self.assertEqual(self.installs(), before)
        self.assertIs(self.enabled()[self.grown], False)
        self.assertTrue(any(self.grown in n and "켜지 않았다" in n for n in got["notices"]), got["notices"])
        self.assertEqual(self.missing_told(self.ok("state", "a1")), [])

    def test_nothing_missing_tells_nothing(self):
        with open(self.listing_path, "w") as f:  # 자라기 전 그대로
            json.dump(dict(self.listing, plugins=self.listing["plugins"][:-1]), f)
        self.assertEqual(self.missing_told(self.ok("state", "a1")), [])
        started = self.ok("start", "a1")
        self.assertEqual(self.missing_told(started), [])
        self.ok("stop", "a1", "--force")

    def test_fill_needs_an_agent_with_a_home(self):
        done = self.agent("fill", "nobody")
        self.assertEqual(done.returncode, 2)
        self.assertIn("nobody", done.stderr)


if __name__ == "__main__":
    unittest.main()
