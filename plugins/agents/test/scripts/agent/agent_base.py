"""agent 시험의 공용 자리(Base·FarBase·가짜 orca·claude·ssh·도우미) — 아래 패키지는 진짜를 부르고, 기기·프로젝트·토큰·사용률 설정은 시험용 파일로, orca 와 claude 는 가짜로 둔다.

가짜 orca 는 탭 대신 --command 의 한 줄을 닻(--worktree path:) 폴더에서 뒤로 돌리고(그래서 진짜 띄움 스크립트가 돈다),
Orca 처럼 보이는 워크트리(bin/visible)만 worktree list 에 올리고, terminal list 에는 탭을 건 자리(worktreePath)를
그대로 낸다 — 보이지 않는 자리에 건 탭도 orphaned 는 아니다(진짜 Orca 와 같다). orphaned 는 bin/orphaned 에 적은 손잡이나
FAKE_ORPHAN_ALL 일 때. 가짜 claude 는 Claude Code 처럼
<홈>/sessions/<pid>.json 등록 파일과 받은 편지함 소켓을 두고 SIGTERM 을 받으면 끝난다(bin/nosocket 이 있으면 소켓을 등록에
적지 않는다 — 글을 받을 수 없는 꼴).
"""
import atexit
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
if args[:1] == ["status"]:  # 살아 있나 묻기(프리셋 alive) — 늘 살아 있다, 부름 기록(orca.argv)에는 넣지 않는다
    print(json.dumps({"ok": True, "result": {"runtime": {"reachable": True}}}))
    sys.exit(0)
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
def git_out(*argv):
    return subprocess.run(["git", "-C"] + list(argv), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          universal_newlines=True).stdout.strip()
if two == "worktree list":  # --repo 를 주면 진짜처럼 그 저장소의 워크트리만, 가지(refs/heads/…)와 함께
    repo = (opt("--repo") or "")[len("path:"):]
    rows = [{"path": p} for p in visible]
    if repo:
        common = lambda p: git_out(p, "rev-parse", "--path-format=absolute", "--git-common-dir")
        mine = common(repo)
        rows = [dict(row, branch=git_out(row["path"], "symbolic-ref", "-q", "HEAD") or None) for row in rows
                if os.path.isdir(row["path"]) and common(row["path"]) == mine]
    print(json.dumps({"ok": True, "result": {"worktrees": rows, "truncated": False}}))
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
    for row in lines("tabs"):  # 손잡이<탭>자리[<탭>제목]
        handle, path = row.split("\t")[:2]
        title = (row.split("\t")[2:] or [None])[0]
        orphan = handle in lost or bool(os.environ.get("FAKE_ORPHAN_ALL"))
        # tabId 는 진짜처럼 다시 떠도 그대로(손잡이만 바뀐다) — tabid.<손잡이> 파일의 글, 없으면 tab-<손잡이>
        rows.append({"handle": handle, "orphaned": orphan, "worktreePath": None if orphan else path, "title": title,
                     "tabId": (lines("tabid." + handle) or ["tab-" + handle])[0]})
    print(json.dumps({"ok": True, "result": {"terminals": rows}}))
elif two == "diagnostics memory":  # panes 파일: <탭 id>:<판><탭>pid
    sessions = [{"paneKey": row.split("\t")[0], "pid": int(row.split("\t")[1])} for row in lines("panes")]
    print(json.dumps({"ok": True, "result": {"worktrees": [{"sessions": sessions}]}}))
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
    if opt("--terminal") in lines("stale"):
        print('{"ok":false,"error":{"code":"terminal_handle_stale"}}')
        sys.exit(1)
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
def proc_start(pid):  # 판정(agent_home sessions.py)과 같게: 리눅스는 /proc/<pid>/stat 의 starttime(22번째 칸), 그 밖 ps lstart
    try:
        with open("/proc/%d/stat" % pid) as f:
            return f.read().rsplit(") ", 1)[1].split()[19]
    except OSError:
        return None
start = proc_start(pid) or " ".join(subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], stdout=subprocess.PIPE,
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
    stubborn = os.path.join(bindir, "term_ignore")  # 한 번만 SIGTERM 을 듣지 않는다(내려가지 않고 버티는 Claude 흉내 — SIGKILL 로만 끝난다)
    if os.path.exists(stubborn):
        os.remove(stubborn)
        with open(os.path.join(bindir, "term.ignored"), "a") as f:
            f.write(sid + "\n")
        return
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
def orphan():
    # 시험 프로세스(bin/test.pid)가 없어졌으면 시험 정리가 돌지 못한 것이다(일꾼이 SIGKILL 로 죽은 때 등) — 이 시험 자리(top)가
    # 실행 줄에 든 프로세스(띄움 스크립트·살핌·다른 가짜 claude)를 거두고 자리를 지우고 끝난다. 거두지 않으면 띄움 스크립트는
    # 자리가 남아 있는 한 다음 토큰을 끝없이 기다리고 살핌도 돈다.
    top = os.path.dirname(bindir)
    try:
        owner = int(open(os.path.join(bindir, "test.pid")).read())
    except (OSError, ValueError):
        return
    while True:
        time.sleep(1)
        try:
            os.kill(owner, 0)
            continue
        except PermissionError:
            continue
        except OSError:
            pass
        listed = subprocess.run(["ps", "-axww", "-o", "pid=,command="], stdout=subprocess.PIPE, universal_newlines=True).stdout
        for line in listed.splitlines():
            pid, _, command = line.strip().partition(" ")
            if pid.isdigit() and int(pid) != os.getpid() and top + os.sep in command:
                try:
                    os.kill(int(pid), signal.SIGKILL)
                except OSError:
                    pass
        subprocess.run(["rm", "-rf", top])
        os._exit(0)
threading.Thread(target=orphan, daemon=True).start()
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
# 명령은 bin/work_cmd(없으면 long test), 출력은 진짜처럼 파일 하나(bin/tasks/w1.output — 진짜는 <임시>/tasks/<id>.output, 실측).
work = [None]
def keep_work():
    if work[0] is not None and work[0].poll() is not None:
        work[0] = None  # 끝났다 — 거둔다(좀비로 남지 않게)
    only = read("work_shell")  # 안에 적은 글이 cwd 에 드는 Claude 만(손 세션 boss 가 가로채지 않게)
    if work[0] is None and only is not None and only in os.getcwd() \
            and not os.path.exists(os.path.join(bindir, "work.pid")):  # 한 번만 — 다시 뜬 Claude 가 또 띄우지 않게
        snap = os.path.join(home, "shell-snapshots", "snapshot-zsh-t.sh")
        tasks = os.path.join(bindir, "tasks")
        os.makedirs(tasks, exist_ok=True)
        with open(os.path.join(tasks, "w1.output"), "w") as out:
            work[0] = subprocess.Popen(["sh", "-c", ": %s; eval '%s' < /dev/null; while [ -e %s ]; do sleep 0.1; done; :"
                                        % (snap, read("work_cmd", "long test"), os.path.join(bindir, "work_shell"))],
                                       stdout=out)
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
    time.sleep(0.1)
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
        time.sleep(0.05)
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


def groups(pids):
    """pids 가운데 프로세스 묶음 우두머리인 것의 묶음 번호들 — 띄움 스크립트(떼어 띄움)와 그것이 띄운 claude(set -m)는 제 묶음의
    우두머리다. 그 묶음의 다른 식구(기다림의 sleep, 가짜 claude 의 백그라운드 셸)는 실행 줄에 시험 자리가 없을 수 있다."""
    found = []
    for pid in pids:
        try:
            if os.getpgid(pid) == pid:
                found.append(pid)
        except OSError:
            pass
    return found


def reap_under(top, seconds=5.0):
    """시험 끝에 그 시험이 띄워 남은 것을 pid 와 프로세스 묶음으로 거둔다 — SIGTERM 뒤 끝나길 기다리고, 상한을 넘기면 SIGKILL.
    다 없어질 때까지 되풀이한다(거두는 사이 살핌·기다림이 막 띄운 것까지 — 이름 패턴 pkill 한 번 뒤 0.3초 자고 지우던 꼴은
    그 사이 새로 뜬 것을 남겼다). 묶음은 우두머리가 이 시험 자리의 것일 때만(남의 묶음을 건드리지 않는다)."""
    end = time.time() + seconds
    while True:
        pids = under(top)
        if not pids:
            return
        sig = signal.SIGTERM if time.time() < end else signal.SIGKILL
        for group in groups(pids):
            try:
                os.killpg(group, sig)
            except OSError:
                pass
        for pid in pids:
            try:
                os.kill(pid, sig)
            except OSError:
                pass
        if sig == signal.SIGKILL and time.time() > end + seconds:
            return  # 좀비 등 — 더 기다리지 않는다
        time.sleep(0.05)


# 이 프로세스에서 아직 정리하지 않은 시험 자리들. 시험 정리(addCleanup)를 건너뛰고 프로세스가 끝나는 길 — 잠금 상한의 SIGTERM,
# 일꾼 종료 — 에서도 그 자리의 프로세스를 거둔다. 띄움 스크립트·살핌·가짜 claude 는 떼어 띄워져(부모 1, 제 묶음) 시험 프로세스와
# 함께 죽지 않고, 띄움 스크립트는 자리가 남아 있는 한 끝나지 않는다. SIGKILL 로 죽은 때는 가짜 claude 가 거둔다(FAKE_CLAUDE 의 orphan).
OPEN = set()


def reap_open():
    for top in sorted(OPEN):
        reap_under(top, 2.0)
        shutil.rmtree(top, True)
        OPEN.discard(top)


def _on_term(signum, frame, before=signal.getsignal(signal.SIGTERM)):
    reap_open()
    if callable(before):
        before(signum, frame)
        return
    if before == signal.SIG_IGN:
        return
    signal.signal(signum, signal.SIG_DFL)
    os.kill(os.getpid(), signum)


atexit.register(reap_open)
if threading.current_thread() is threading.main_thread():
    signal.signal(signal.SIGTERM, _on_term)


class Base(unittest.TestCase):
    def setUp(self):
        self.top = os.path.realpath(tempfile.mkdtemp(dir="/tmp", prefix="agt-"))
        OPEN.add(self.top)
        self.addCleanup(self.clean)
        self.bin = os.path.join(self.top, "bin")
        os.makedirs(self.bin)
        with open(os.path.join(self.bin, "test.pid"), "w") as f:  # 가짜 claude 가 시험 프로세스가 살아 있는지 본다
            f.write("%d\n" % os.getpid())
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
        # 분리된 pty·멎음 표지는 시험 자리에 — 기기의 ~/.cache/studio-pty 를 건드리지 않는다
        self.env["STUDIO_PTY_DIR"] = os.path.join(self.top, "pty")
        # 시험을 부른 세션의 환경을 들이지 않는다 — 축 사이 약속(STUDIO_*)은 진짜 에이전트·진짜 입구를 가리킨다(새면 기록이 틀리고,
        # 진짜 세션에 닿을 수 있다). 세션 안에서 돌려도 시험의 세계는 늘 비어 있게.
        for key in ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN", "STUDIO_AGENT", "STUDIO_PARENT", "STUDIO_SEND",
                    "STUDIO_REACH"):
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
        OPEN.discard(self.top)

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


HANDOFF_TEXT = ("곧 교대한다(세션을 내렸다가 다시 띄운다). 이어받을 사람이 알아야 할 것 — 지금 판단·알아낸 사실·버린 안·다음에 볼 것 — 을 "
                "네가 쓰는 기록 자리에 남기고, 저장소에 남길 결정은 그 문서에 적은 뒤 턴을 끝내라. 도는 하위 에이전트·백그라운드 셸은 세션과 "
                "함께 죽는다 — 끝내거나 세션 밖(nohup 등)으로 옮겨라. 교대는 그 일이 끝날 때까지(상한까지) 미룬다.")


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
    done = subprocess.run(["ps", "-ww", "-o", "stat=,args=", "-t", tty[len("/dev/"):]], stdout=subprocess.PIPE,
                          universal_newlines=True)
    return [row.split(None, 1)[1] for row in done.stdout.splitlines()
            if row.split() and not row.split()[0].startswith("Z") and len(row.split(None, 1)) > 1]


def presets_with(test, back="orca", **change):
    """worker-thread 터미널 프리셋 파일을 바꿔 끼운다 — orca 프리셋의 칸을 change 로 고친 사본. back=None 이면 Orca 가 살아 있어도
    `--terminal detached` 가 분리된 pty 로 열린다(진짜 tty 가 있는 탭이 드는 시험)."""
    with open(os.path.join(SRC, "presets", "terminals.json")) as f:
        conf = json.load(f)
    conf["presets"]["orca"].update(change)
    conf["presets"]["detached"]["back"] = back
    path = os.path.join(test.top, "terminals.json")
    with open(path, "w") as f:
        json.dump(conf, f)
    test.env["AGENTS_WORKER_THREAD_TERMINALS_FILE"] = path


ORCA_TTY = ["orca", "terminal", "tty", "--terminal", "{handle}"]  # 시험용: tty 동작을 더한 프리셋(가짜 orca 의 terminal tty)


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


def claude_key(path):
    return re.sub(r"[^A-Za-z0-9]", "-", path)


NO_TOKEN_NOTICE = "쓸 토큰 없음 — "  # state·info 의 notices 줄 머리


if __name__ == "__main__":
    unittest.main()
