import glob
import json
import os
import re
import shutil
import signal
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
SRC = os.path.join(PLUGIN_DIR, "src")
SCRIPTS = os.path.join(SRC, "scripts")  # import 길 — 공용 libs 와 패키지를 이름으로 찾는다
PACKAGE_DIR = os.path.join(SCRIPTS, "worker_thread")
ENTRY = os.path.join(PACKAGE_DIR, "main.py")
sys.path.insert(0, SCRIPTS)
from libs import tuning  # noqa: E402
from worker_thread.libs.thread import LAUNCHER_VERSION, TERMINATE  # noqa: E402

# 시험은 플러그인의 .env.test(짧은 기다림)를 환경 변수로 넣는다 — 운영 값(.env.production)을 이긴다.
os.environ.update(tuning.parse(os.path.join(SRC, ".env.test")))
TOKEN = "sk-ant-oatXX-" + "T3STVALUE" * 4  # 가짜 값
SID = "0b7f3c1e-5a2d-4c8e-9f10-123456789abc"

# 가짜 orca: 받은 인자를 한 줄씩 적고(인자 사이는 \0), 토큰 환경 변수가 보이면 적는다.
# Orca 처럼: 보이는 워크트리는 visible 파일(한 줄에 하나), 연 탭은 tabs 파일(손잡이\t걸린 자리).
# 진짜 Orca 처럼 보이지 않는(hide) 워크트리에 건 탭도 orphaned 가 아닌 채로 그 자리에 걸린다.
# orphaned 는 orphaned 파일에 그 손잡이가 있을 때만.
# 살았나(status)는 적지 않고 늘 답한다 — 멎은 Orca 흉내는 FAKE_ORCA_DOWN(hang: 어떤 명령이든 오래 멎음, timeout: runtime_timeout 답).
FAKE_ORCA = r"""#!/usr/bin/env python3
import json, os, subprocess, sys, time
d = os.path.dirname(os.path.abspath(__file__))
args = sys.argv[1:]
down = os.environ.get("FAKE_ORCA_DOWN") or (open(os.path.join(d, "orca.down")).read().strip()
                                            if os.path.exists(os.path.join(d, "orca.down")) else "")
if down == "hang":
    with open(os.path.join(d, "orca.hung"), "a") as f:
        f.write(" ".join(args[:2]) + "\n")
    time.sleep(60)
    sys.exit(0)
if down == "timeout":
    with open(os.path.join(d, "orca.hung"), "a") as f:
        f.write(" ".join(args[:2]) + "\n")
    print('{"ok":false,"error":{"code":"runtime_timeout","message":"Timed out waiting for the Orca runtime"}}')
    sys.exit(1)
if args[:1] == ["status"]:
    print(json.dumps({"ok": True, "result": {"runtime": {"reachable": True}}}))
    sys.exit(0)
with open(os.path.join(d, "orca.argv"), "a") as f:
    f.write("".join(a + "\0" for a in args) + "\n")
if os.environ.get("CLAUDE_CODE_OAUTH_TOKEN"):
    with open(os.path.join(d, "orca.env"), "a") as f:
        f.write("leaked\n")
if os.environ.get("FAKE_FAIL"):
    sys.stderr.write("boom\n")
    sys.exit(1)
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
    handle = os.environ.get("FAKE_HANDLE", "term_fake-1")
    with open(os.path.join(d, "tabs"), "a") as f:
        f.write("%s\t%s\n" % (handle, opt("--worktree")[len("path:"):]))
    print(json.dumps({"id": "x", "ok": True, "result": {"terminal": {"handle": handle}}}))
elif two == "terminal list":
    lost = set(lines("orphaned"))
    rows = []
    for row in lines("tabs"):  # 손잡이<탭>자리[<탭>제목]
        handle, path = row.split("\t")[:2]
        title = (row.split("\t")[2:] or [None])[0]
        if handle in lines("unlisted"):
            continue
        orphan = handle in lost
        rows.append({"handle": handle, "orphaned": orphan, "worktreePath": None if orphan else path, "title": title})
        if lines("tabid." + handle):  # 진짜 Orca 의 tabId — 다시 떠도 그대로(손잡이만 바뀐다)
            rows[-1]["tabId"] = lines("tabid." + handle)[0]
    print(json.dumps({"ok": True, "result": {"terminals": rows}}))
elif two == "diagnostics memory":  # panes 파일: <탭 id>:<판>[<탭>]pid
    if not lines("panes"):
        sys.exit(1)
    sessions = [{"paneKey": row.split("\t")[0], "pid": int(row.split("\t")[1])} for row in lines("panes")]
    print(json.dumps({"ok": True, "result": {"worktrees": [{"sessions": sessions}, {"sessions": []}]}}))
elif two == "repo show":
    if (opt("--repo") or "")[len("path:"):] in lines("repos"):
        print(json.dumps({"ok": True, "result": {"repo": {"path": opt("--repo")[len("path:"):]}}}))
    else:
        print('{"ok":false,"error":{"code":"selector_not_found"}}')
        sys.exit(1)
elif two == "repo add":
    if os.environ.get("FAKE_REPO_ADD_FAIL"):
        sys.stderr.write("cannot add\n")
        sys.exit(1)
    for name in ("repos", "visible"):  # 등록하면 그 저장소의 본 작업 경로가 보인다
        with open(os.path.join(d, name), "a") as f:
            f.write(opt("--path") + "\n")
    print('{"ok":true}')
elif two == "repo set":
    print('{"ok":true}')
elif two == "terminal close":
    if opt("--terminal") == "term_stale" or opt("--terminal") in lines("stale"):
        print('{"ok":false,"error":{"code":"terminal_handle_stale"}}')
        sys.exit(1)
    if os.environ.get("FAKE_CLOSE_FAIL"):
        sys.stderr.write("close boom\n")
        sys.exit(1)
    # 진짜처럼 닫은 탭은 목록에서 빠진다
    handle = opt("--terminal")
    rest = [row for row in lines("tabs") if row.split("\t")[0] != handle]
    with open(os.path.join(d, "tabs"), "w") as f:
        f.write("".join(row + "\n" for row in rest))
    # 진짜 Orca 처럼: 탭의 프로세스(pty.<손잡이> 의 pid)가 이미 끝났으면 프로세스 쪽만 치우고 성공을 돌려주지만 탭은 남는다
    # (ghosts 에 적는다 — 답에 closeMode 가 없다). FAKE_CLOSE_PTY_ONLY 는 늘 그렇게.
    pids = lines("pty." + handle)
    stat = subprocess.run(["ps", "-o", "stat=", "-p", pids[0]], stdout=subprocess.PIPE,
                          universal_newlines=True).stdout.strip() if pids else ""
    if os.environ.get("FAKE_CLOSE_PTY_ONLY") or (pids and (not stat or stat.startswith("Z"))):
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
FAKE_TMUX = r"""#!/bin/sh
d=$(dirname "$0")
printf '%s\0' "$@" >> "$d/tmux.argv"; printf '\n' >> "$d/tmux.argv"
case "$1" in
  new-session) echo "${FAKE_TMUX_ID:-\$7}";;
  has-session) [ -e "$d/tmux.gone.$3" ] && exit 1; exit 0;;
  display-message) cat "$d/tmux.tty.$4" 2>/dev/null;;
esac
"""
# 가짜 claude: 띄워질 때마다 받은 것(폴더·홈·토큰·인자)을 한 묶음씩 덧붙인다. FAKE_CLAUDE_SLEEP 이면 그만큼 떠 있다.
# 기록은 원자적으로: 묶음을 임시 파일에 다 쓴 뒤 한 번에 덧붙이고(읽는 쪽은 "--" 로 닫힌 묶음만 센다 — runs),
# pid 는 임시 파일에 쓰고 이름 바꾸기로 놓는다(덜 쓰인 기록을 읽어 흔들리던 것).
FAKE_CLAUDE = r"""#!/bin/sh
d=$(dirname "$0"); t=$(mktemp "$d/.seen.XXXXXX")
{ echo "pwd=$(pwd)"; echo "home=$CLAUDE_CONFIG_DIR"; echo "token=$CLAUDE_CODE_OAUTH_TOKEN";
  [ -n "$STUDIO_REACH" ] && echo "reach=$STUDIO_REACH"; [ -n "$WT_EXTRA" ] && echo "extra=$WT_EXTRA";
  for a in "$@"; do echo "arg=$a"; done; echo "--"; } > "$t"
cat "$t" >> "$d/claude.seen"; rm -f "$t"
if [ -n "$FAKE_CLAUDE_SLEEP" ]; then
  # 오래 사는 가짜: 제 pid 를 claude.run 에(stop 시험이 끝낼 대상 — 띄움 스크립트의 다른 자식과 헷갈리지 않게)
  echo $$ > "$d/.claude.run.$$"; mv "$d/.claude.run.$$" "$d/claude.run"
  sleep "$FAKE_CLAUDE_SLEEP"
fi
if [ -n "$FAKE_CLAUDE_PTY" ]; then
  # 진짜 탭 시험용: 받은 Ctrl-C(SIGINT)를 적으며 내려질 때까지 떠 있다. trap 을 건 **뒤에** 제 pid 를 적는다 —
  # 시험은 pid 가 보이고 앞단이 넘어오면 바로 Ctrl-C 를 쓰므로, 거꾸로면 그 틈의 SIGINT 에 기본 동작으로 죽는다
  trap 'echo int >> "$d/claude.ints"' INT
  [ -n "$FAKE_CLAUDE_KEEP" ] && trap '' HUP  # 탭이 끊겨도 바로 죽지 않는다(띄움 스크립트가 앞단을 되찾기 전에 탭이 없어진다)
  echo $$ > "$d/.claude.pid.$$"; mv "$d/.claude.pid.$$" "$d/claude.pid"
  while :; do sleep 0.1; done
fi
exit 0
"""


def write_exe(path, text):
    with open(path, "w") as f:
        f.write(text)
    os.chmod(path, 0o755)


def wait_for(check, seconds=30.0):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return True
        time.sleep(0.1)
    return False


def under(top):
    """실행 줄에 시험 자리(top — 시험마다 새 임시 폴더)가 든 프로세스 pid 들 — 그 시험이 띄운 것만."""
    done = subprocess.run(["ps", "-axww", "-o", "pid=,command="], stdout=subprocess.PIPE, universal_newlines=True)
    found = []
    for line in done.stdout.splitlines():
        pid, _, command = line.strip().partition(" ")
        if pid.isdigit() and int(pid) != os.getpid() and (top + os.sep in command or command.endswith(top)):
            found.append(int(pid))
    return found


class Base(unittest.TestCase):
    def setUp(self):
        self.top = os.path.realpath(tempfile.mkdtemp(dir="/tmp", prefix="wt-"))
        self.addCleanup(shutil.rmtree, self.top, True)
        self.addCleanup(self.reap)  # 임시 폴더를 지우기 전에(뒤에 건 정리가 먼저 돈다)
        self.bin = os.path.join(self.top, "bin")
        os.makedirs(self.bin)
        write_exe(os.path.join(self.bin, "orca"), FAKE_ORCA)
        write_exe(os.path.join(self.bin, "tmux"), FAKE_TMUX)
        write_exe(os.path.join(self.bin, "claude"), FAKE_CLAUDE)
        self.folder = os.path.join(self.top, "ws")
        os.makedirs(self.folder)
        # 닻: Orca 에 보이는 워크트리(git 꼭대기). 작업 폴더 ws 는 Orca 에 안 보인다.
        self.anchor = os.path.join(self.top, "lead")
        os.makedirs(os.path.join(self.anchor, "sub"))
        subprocess.run(["git", "init", "-q", self.anchor], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.set_visible(self.anchor)
        self.home = os.path.join(self.folder, ".agents", "home", "claude")
        self.launch = os.path.join(self.home, "worker-thread", SID)
        self.env = dict(os.environ)
        for key in ("CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CONFIG_DIR", "FAKE_FAIL", "FAKE_CLAUDE_SLEEP"):
            self.env.pop(key, None)
        self.path = self.bin + ":/usr/bin:/bin"
        # 분리된 pty(detached)·멎음 표지는 시험 자리에 — 기기의 ~/.cache/studio-pty 를 건드리지 않는다
        self.env["STUDIO_PTY_DIR"] = os.path.join(self.top, "pty")

    def reap(self):
        """이 시험이 띄워 아직 남은 것(실행 줄에 시험 임시 폴더가 든 프로세스 — 띄움 스크립트·탭 흉내 셸)을 끝낸다.
        시험마다 건 정리가 먼저 돌고, 그래도 남은 것만 pid 로 걷는다(SIGTERM 뒤 끝나길 기다리고, 상한을 넘기면 SIGKILL —
        다 없어질 때까지 되풀이해 걷는 사이 막 뜬 것까지. 이름 패턴 pkill 은 쓰지 않는다)."""
        end = time.time() + 5
        while True:
            pids = under(self.top)
            if not pids:
                return
            late = time.time() >= end
            for pid in pids:
                try:
                    os.kill(pid, signal.SIGKILL if late else signal.SIGTERM)
                except OSError:
                    pass
            if late and time.time() > end + 5:
                return
            time.sleep(0.05)

    def prefix(self):
        return json.dumps(["env", "PATH=%s" % self.path, "sh", "-c"])

    def wt(self, *args, stdin="", **env):
        return subprocess.run([sys.executable, ENTRY] + list(args), env=dict(self.env, **env), input=stdin,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)

    def calls(self, tool):
        path = os.path.join(self.bin, tool + ".argv")
        if not os.path.exists(path):
            return []
        with open(path) as f:
            return [line.split("\0")[:-1] for line in f.read().splitlines()]

    def creates(self):
        return [c for c in self.calls("orca") if c[:2] == ["terminal", "create"]]

    def closes(self):
        return [c for c in self.calls("orca") if c[:2] == ["terminal", "close"]]

    def set_lines(self, name, *values):
        with open(os.path.join(self.bin, name), "w") as f:
            f.write("".join(v + "\n" for v in values))

    def set_visible(self, *paths):
        self.set_lines("visible", *paths)

    def launch_args(self, command, *extra, stdin=TOKEN + "\n", sid=SID, model="opus", anchor=True, **env):
        return self.wt(command, "--folder", self.folder, "--home", self.home, "--name", "wt-one",
                       "--session-id", sid, "--exec-prefix", self.prefix(), *(["--model", model] if model else []),
                       *(["--anchor", self.anchor] if anchor else []), *extra, stdin=stdin, **env)

    def start(self, *extra, **kw):
        return self.launch_args("start", *extra, **kw)

    def resume(self, *extra, **kw):
        return self.launch_args("resume", *extra, **kw)

    def run_tab(self, command, cwd=None, **env):
        """탭이 하는 일을 흉내: 탭에 넣은 한 줄을 뒤에서 돌린다(띄움 스크립트는 스스로 끝나지 않는다).
        exec 로 sh -c 층을 없앤다 — 맥 sh(bash)는 마지막 명령을 스스로 exec 하지만 리눅스 dash 는 층이 남아
        proc.pid 가 띄움 스크립트가 적는 pid 와 달라진다."""
        proc = subprocess.Popen(["sh", "-c", "exec " + command], env=dict(self.env, PATH=self.path, **env), cwd=cwd,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(self.end, proc)
        return proc

    def end(self, proc):
        if proc.poll() is None:
            proc.terminate()
        proc.wait()

    def runs(self):
        path = os.path.join(self.bin, "claude.seen")
        if not os.path.exists(path):
            return []
        with open(path) as f:
            blocks = f.read().split("--\n")
        # 마지막 조각은 "--" 로 닫히지 않은(아직 쓰는 중일 수 있는) 묶음 — 세지 않는다
        return [block.splitlines() for block in blocks[:-1] if block.strip()]

    def claude_run(self):
        """오래 사는 가짜 claude(FAKE_CLAUDE_SLEEP)가 적은 제 pid — 아직 없으면 None."""
        path = os.path.join(self.bin, "claude.run")
        if not os.path.exists(path):
            return None
        with open(path) as f:
            text = f.read().strip()
        return int(text) if text.isdigit() else None

    def read(self, name):
        path = os.path.join(self.launch, name)
        if not os.path.exists(path):
            return None
        with open(path) as f:
            return f.read().strip()

    def args_of(self, run):
        return [line[4:] for line in run if line.startswith("arg=")]


class StartTest(Base):
    def test_start_puts_launcher_into_tab(self):
        done = self.start("--prompt", "첫 지시: 'ok' 라고만")
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual(result, {"launched": True, "tab": "new", "terminal": "orca", "handle": "term_fake-1",
                                  "folder": self.folder, "home": self.home, "name": "wt-one",
                                  "session_id": SID, "model": "opus", "launcher": self.launch,
                                  "anchor": self.anchor, "worktree": self.anchor, "replaced": None,
                                  "replaced_reason": None, "old_tab": None, "tab_id": None, "notices": []})
        # 띄움 스크립트의 판 표시: 놓을 때 지금 코드의 판을 적는다
        self.assertRegex(self.read("version"), r"^[0-9a-f]{12}$")
        calls = self.calls("orca")
        # 탭을 연 뒤 그 손잡이가 걸린 자리를 보고, 그 자리가 보이는 워크트리인지 본다
        self.assertEqual([c[:2] for c in calls], [["terminal", "create"], ["terminal", "list"], ["worktree", "list"]])
        argv = calls[0]
        # 탭은 닻(Orca 에 보이는 워크트리) 아래 — 작업 폴더가 아니라
        self.assertEqual(argv[:4], ["terminal", "create", "--worktree", "path:" + self.anchor])
        self.assertEqual(argv[argv.index("--title") + 1], "wt-one")
        # 탭에는 띄움 스크립트를 부르는 한 줄만 — claude 도 토큰도 글자로 없다
        # 띄움 스크립트에 이번 주인 표(owner 파일과 같은 것)를 준다
        self.assertRegex(self.read("owner"), r"^[0-9a-f]{32}$")
        self.assertEqual(argv[argv.index("--command") + 1],
                         "sh %s %s" % (os.path.join(self.launch, "launch.sh"), self.read("owner")))
        self.assertNotIn(TOKEN, "\n".join(argv))
        self.assertNotIn(TOKEN, done.stdout + done.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.bin, "orca.env")))
        # 띄움 자리는 0700, 토큰은 0600 파일로 기다린다
        self.assertEqual(stat.S_IMODE(os.stat(self.launch).st_mode), 0o700)
        token_file = os.path.join(self.launch, "token")
        self.assertEqual(stat.S_IMODE(os.stat(token_file).st_mode), 0o600)
        self.assertEqual(self.read("token"), TOKEN)
        self.assertEqual(self.read("prompt"), "첫 지시: 'ok' 라고만")
        self.assertEqual(self.read("model"), "opus")
        with open(os.path.join(self.launch, "launch.sh")) as f:
            script = f.read()
        self.assertNotIn(TOKEN, script)
        self.assertIn("mode=new", script)

    def test_launcher_runs_waits_and_resumes_in_the_same_tab(self):
        self.assertEqual(self.start("--prompt", "처음").returncode, 0)
        command = self.calls("orca")[0][-2]
        launcher = self.run_tab(command, cwd=self.anchor)  # 탭의 셸은 닻에서 시작한다
        self.assertTrue(wait_for(lambda: len(self.runs()) == 1 and self.read("phase") == "waiting"))
        first = self.runs()[0]
        self.assertEqual(first[:3], ["pwd=" + self.folder, "home=" + self.home, "token=" + TOKEN])
        self.assertEqual(self.args_of(first), ["--dangerously-skip-permissions", "--permission-mode", "bypassPermissions", "--name", "wt-one",
                                               "--model", "opus", "--session-id", SID, "처음"])
        self.assertIsNone(self.read("token"))  # 읽자마자 지운다
        self.assertIsNone(self.read("prompt"))
        self.assertIsNone(self.read("model"))
        self.assertEqual(self.read("pid"), str(launcher.pid))
        # Claude 가 끝나도 띄움 스크립트는 남아 다음 토큰을 기다린다 → resume 은 같은 탭에 넘긴다
        self.assertIsNone(launcher.poll())
        # 옛 탭의 손잡이를 주면 걸려 있는지 보고, 걸려 있으면 그 탭을 다시 쓴다
        done = self.resume("--prompt", "이어서", "--handle", "term_fake-1", model="claude-sonnet-5")
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual((result["tab"], result["terminal"], result["handle"], result["replaced"]),
                         ("reused", None, None, None))
        self.assertTrue(wait_for(lambda: len(self.runs()) == 2))
        # 기다리던 띄움 스크립트도 이번에 건넨 모델로 띄운다
        self.assertEqual(self.args_of(self.runs()[1]), ["--dangerously-skip-permissions", "--permission-mode", "bypassPermissions", "--name", "wt-one",
                                                        "--model", "claude-sonnet-5", "--resume", SID, "이어서"])
        self.assertEqual(len(self.creates()), 1)  # 새 탭을 열지 않았다
        self.assertEqual(self.closes(), [])
        # 세 번째(첫 지시 없이)도 --resume
        self.assertTrue(wait_for(lambda: self.read("phase") == "waiting"))
        self.assertEqual(self.resume().returncode, 0)
        self.assertTrue(wait_for(lambda: len(self.runs()) == 3))
        self.assertEqual(self.args_of(self.runs()[2])[-4:], ["--model", "opus", "--resume", SID])
        # 탭 닫기: 띄움 스크립트를 끝내고 자리를 걷고 탭을 닫는다
        done = self.wt("close", "--home", self.home, "--session-id", SID, "--handle", "term_fake-1",
                       "--exec-prefix", self.prefix())
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout), {"launcher": "ended", "terminal": "orca",
                                                   "handle": "term_fake-1", "closed": True, "gone": False, "kept": None, "notices": []})
        self.assertTrue(wait_for(lambda: launcher.poll() is not None, 20))
        self.assertFalse(os.path.exists(self.launch))
        self.assertFalse(os.path.exists(os.path.join(self.home, "worker-thread")))
        self.assertEqual(self.calls("orca")[-1], ["terminal", "close", "--terminal", "term_fake-1", "--tab",
                                                  "--json"])

    def test_start_refuses_when_launcher_is_alive(self):
        self.assertEqual(self.start().returncode, 0)
        self.run_tab(self.calls("orca")[0][-2])
        self.assertTrue(wait_for(lambda: self.read("phase") == "waiting"))
        done = self.start()
        self.assertEqual(done.returncode, 2)
        self.assertIn("이미 있다", done.stderr)
        self.assertEqual(len(self.creates()), 1)

    def test_session_id_is_required_and_must_be_uuid(self):
        for bad in ("not-a-uuid", "../x", SID + "-x"):
            with self.subTest(bad=bad):
                done = self.start(sid=bad)
                self.assertEqual(done.returncode, 2)
                self.assertIn("UUID", done.stderr)
        done = self.wt("start", "--folder", self.folder, "--home", self.home, "--name", "n",
                       "--exec-prefix", self.prefix(), stdin=TOKEN)
        self.assertEqual(done.returncode, 2)
        self.assertEqual(self.calls("orca"), [])
        self.assertFalse(os.path.exists(os.path.join(self.home, "worker-thread")))

    def test_model_required_and_fable_refused(self):
        for command in ("start", "resume"):
            with self.subTest(command=command, model=None):
                done = self.launch_args(command, model=None)
                self.assertEqual(done.returncode, 2)
                self.assertIn("--model", done.stderr)
            for model in ("fable", "FaBlE", "claude-fable-5-0"):
                with self.subTest(command=command, model=model):
                    done = self.launch_args(command, model=model)
                    self.assertEqual(done.returncode, 2)
                    self.assertIn("fable은 띄우지 않는다", done.stderr)
        self.assertEqual(self.calls("orca"), [])
        self.assertFalse(os.path.exists(os.path.join(self.home, "worker-thread")))

    def test_launcher_without_model_does_not_launch(self):
        self.assertEqual(self.start().returncode, 0)
        os.remove(os.path.join(self.launch, "model"))
        proc = self.run_tab(self.calls("orca")[0][-2])
        self.assertTrue(wait_for(lambda: self.read("token") is None and self.read("phase") == "waiting"))
        time.sleep(0.5)
        self.assertEqual(self.runs(), [])
        self.assertIsNone(proc.poll())

    def test_launcher_removes_token_when_folder_is_gone(self):
        gone = os.path.join(self.top, "ws-gone")
        os.makedirs(gone)
        done = self.wt("start", "--folder", gone, "--home", self.home, "--name", "wt-one", "--session-id", SID,
                       "--prompt", "p", "--model", "opus", "--anchor", self.anchor, "--exec-prefix", self.prefix(),
                       stdin=TOKEN + "\n")
        self.assertEqual(done.returncode, 0, done.stderr)
        os.rmdir(gone)
        proc = self.run_tab(self.calls("orca")[0][-2])
        self.assertTrue(wait_for(lambda: proc.poll() is not None))
        self.assertEqual(sorted(os.listdir(self.launch)), ["launch.sh", "owner", "version"])
        self.assertEqual(self.runs(), [])

    def test_start_tmux_preset(self):
        done = self.start("--terminal", "tmux")
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual((result["terminal"], result["handle"]), ("tmux", "$7"))
        argv = self.calls("tmux")[0]
        self.assertEqual(argv[:7], ["new-session", "-d", "-s", "wt-one", "-c", self.folder, "-P"])
        self.assertNotIn(TOKEN, "\n".join(argv))
        self.assertEqual(self.calls("orca"), [])

    def test_tool_missing_falls_back_to_detached(self):
        # Orca 가 없는 기기: 멈추지 않고 분리된 pty(detached)로 띄운다 — 실행이 Orca 에 매이지 않는다
        os.remove(os.path.join(self.bin, "orca"))
        done = self.start()
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual(result["terminal"], "detached")
        self.assertTrue(result["handle"].startswith(self.env["STUDIO_PTY_DIR"] + os.sep), result["handle"])
        self.assertIn("orca", result["notices"][0])
        self.assertIn("attach", " ".join(result["notices"]))
        self.assertTrue(os.path.exists(self.launch))

    def test_open_failure_clears_launch_dir(self):
        self.env["FAKE_FAIL"] = "1"
        done = self.start("--prompt", "p")
        self.assertEqual(done.returncode, 2)
        self.assertIn("띄우지 못했다", done.stderr)
        self.assertIn("boom", done.stderr)
        self.assertFalse(os.path.exists(self.launch))

    def test_bad_inputs_stop(self):
        cases = [(["--terminal", "screen"], TOKEN, "모르는 터미널 프리셋"),
                 ([], "", "토큰이 표준 입력으로 오지 않았다")]
        for extra, stdin, words in cases:
            with self.subTest(words=words):
                done = self.start(*extra, stdin=stdin)
                self.assertEqual(done.returncode, 2)
                self.assertIn(words, done.stderr)
        done = self.wt("start", "--folder", "rel", "--home", self.home, "--name", "n", "--session-id", SID,
                       "--model", "opus", "--exec-prefix", self.prefix(), stdin=TOKEN)
        self.assertIn("절대 경로", done.stderr)
        self.assertEqual(self.calls("orca"), [])

    def test_token_is_not_an_argument(self):
        done = self.start("--token", TOKEN)
        self.assertEqual(done.returncode, 2)
        self.assertEqual(self.calls("orca"), [])

    def test_presets_file_can_be_swapped(self):
        presets = os.path.join(self.top, "terminals.json")
        with open(os.path.join(SRC, "presets", "terminals.json")) as f:
            conf = json.load(f)
        conf["default"] = "tmux"
        with open(presets, "w") as f:
            json.dump(conf, f)
        self.env["AGENTS_WORKER_THREAD_TERMINALS_FILE"] = presets
        self.assertEqual(json.loads(self.start().stdout)["terminal"], "tmux")


class EnvTest(Base):
    """--env 이름=값 — 받은 환경을 그 띄움에만 넘긴다(뜻은 모른다). 토큰처럼 띄움 자리 파일로 건너가 읽자마자 지운다."""

    def test_env_reaches_claude_and_the_file_is_gone(self):
        reach = "python3 '/some where/agent/main.py' reach"
        done = self.start("--prompt", "처음", "--env", "STUDIO_REACH=" + reach, "--env", "WT_EXTRA=a=b c")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.read("env"), "STUDIO_REACH=%s\nWT_EXTRA=a=b c" % reach)
        command = self.calls("orca")[0][-2]
        self.run_tab(command, cwd=self.anchor)
        self.assertTrue(wait_for(lambda: len(self.runs()) == 1 and self.read("phase") == "waiting"))
        run = self.runs()[0]
        self.assertIn("reach=" + reach, run)
        self.assertIn("extra=a=b c", run)
        self.assertIsNone(self.read("env"))
        self.assertEqual(self.args_of(run)[-1], "처음")
        # 이어 띄울 때도 그때 건넨 것만
        done = self.resume("--prompt", "이어서", "--env", "STUDIO_REACH=" + reach)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(wait_for(lambda: len(self.runs()) == 2))
        self.assertIn("reach=" + reach, self.runs()[1])
        self.assertFalse(any(l.startswith("extra=") for l in self.runs()[1]))

    def test_bad_env_stops_before_anything(self):
        for bad in ("1BAD=x", "NOEQUALS", "A=line\nbreak", "=x"):
            done = self.start("--env", bad)
            self.assertEqual(done.returncode, 2, bad)
            self.assertIn("--env", done.stderr)
        self.assertEqual(self.creates(), [])


class ResumeTest(Base):
    def test_resume_without_launcher_opens_a_new_tab_with_resume(self):
        done = self.resume("--prompt", "앞 이야기 기억하나")
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual((result["tab"], result["terminal"], result["handle"]), ("new", "orca", "term_fake-1"))
        self.run_tab(self.calls("orca")[0][-2])
        self.assertTrue(wait_for(lambda: len(self.runs()) == 1))
        self.assertEqual(self.args_of(self.runs()[0]), ["--dangerously-skip-permissions", "--permission-mode", "bypassPermissions", "--name", "wt-one",
                                                        "--model", "opus", "--resume", SID, "앞 이야기 기억하나"])

    def test_resume_refuses_while_claude_is_running(self):
        self.env["FAKE_CLAUDE_SLEEP"] = "30"
        self.assertEqual(self.start().returncode, 0)
        self.run_tab(self.calls("orca")[0][-2], FAKE_CLAUDE_SLEEP="30")
        self.assertTrue(wait_for(lambda: self.read("phase") == "running"))
        done = self.resume()
        self.assertEqual(done.returncode, 2)
        self.assertIn("돌리는 중", done.stderr)
        self.assertIsNone(self.read("token"))

    def test_resume_takes_back_the_token_when_nobody_picks_it_up(self):
        # 기다린다고 적었지만 토큰을 집지 않는 띄움 스크립트(멈춘 것)
        os.makedirs(self.launch)
        with open(os.path.join(self.launch, "launch.sh"), "w") as f:
            f.write('echo $$ > "$(dirname "$0")/pid"; echo waiting > "$(dirname "$0")/phase"; sleep 30\n')
        with open(os.path.join(self.launch, "version"), "w") as f:
            f.write(LAUNCHER_VERSION + "\n")  # 지금 판이라 다시 쓴다(바꿔 끼우지 않는다)
        self.run_tab("sh " + os.path.join(self.launch, "launch.sh"))
        self.assertTrue(wait_for(lambda: self.read("phase") == "waiting"))
        done = self.resume("--prompt", "p")
        self.assertEqual(done.returncode, 2)
        self.assertIn("집어 가지 않았다", done.stderr)
        self.assertIsNone(self.read("token"))
        self.assertIsNone(self.read("prompt"))


    def stuck_launcher(self, phase, child="sleep 30", version=LAUNCHER_VERSION):
        """phase 파일에 준 글이 든 띄움 스크립트 흉내(child: 그 자식)."""
        os.makedirs(self.launch)
        with open(os.path.join(self.launch, "garbled"), "w") as f:
            f.write(phase)
        with open(os.path.join(self.launch, "launch.sh"), "w") as f:
            f.write('d=$(dirname "$0"); cp "$d/garbled" "$d/phase"; echo $$ > "$d/pid"; %s; :\n' % child)
        with open(os.path.join(self.launch, "version"), "w") as f:
            f.write(version + "\n")
        proc = self.run_tab("sh " + os.path.join(self.launch, "launch.sh"))
        self.assertTrue(wait_for(lambda: (self.read("pid") or "").isdigit()))
        return proc

    def test_screen_text_before_the_phase_word_is_read_past(self):
        # 옛 판 띄움 스크립트가 탭을 잃고 남긴 꼴 — 화면 글 뒤에 상태가 온다. 옛 판이라 새 탭으로 바꿔 끼운다
        old = self.stuck_launcher("\n[worker-thread] Claude 끝남(종료 코드 3) — 이어 띄울 토큰을 기다린다\nwaiting\n", version="old")
        done = self.resume()
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual((result["tab"], result["replaced_reason"]), ("new", "launcher"))
        self.assertTrue(wait_for(lambda: old.poll() is not None))

    def test_unknown_phase_without_claude_can_be_replaced(self):
        old = self.stuck_launcher("모르는 글 둘\n", version="old")
        done = self.resume()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["tab"], "new")
        self.assertTrue(wait_for(lambda: old.poll() is not None))

    def test_unknown_phase_with_a_running_child_counts_as_running(self):
        self.stuck_launcher("모르는 글\n", child="FAKE_CLAUDE_SLEEP=30 claude")
        self.assertTrue(wait_for(lambda: self.claude_run()))
        done = self.resume()
        self.assertEqual(done.returncode, 2)
        self.assertIn("돌리는 중", done.stderr)


class CloseTest(Base):
    def test_close_without_launcher_closes_the_tab(self):
        done = self.wt("close", "--home", self.home, "--session-id", SID, "--handle", "term_fake-1",
                       "--exec-prefix", self.prefix())
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["launcher"], "absent")
        self.assertEqual(len(self.calls("orca")), 1)

    def test_close_tab_already_gone(self):
        done = self.wt("close", "--home", self.home, "--session-id", SID, "--handle", "term_stale",
                       "--exec-prefix", self.prefix())
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual((result["closed"], result["gone"]), (False, True))

    def test_close_tmux(self):
        # 띄움 스크립트가 없는 탭 — 셸만 남았는지는 프리셋의 tty 동작(pane_tty)으로 묻고 OS 로 본다(그 tty 가 없으면 도는 것도 없다)
        self.set_lines("tmux.tty.$7", "/dev/wt-no-such-tty")
        done = self.wt("close", "--home", self.home, "--session-id", SID, "--terminal", "tmux", "--handle", "$7",
                       "--exec-prefix", self.prefix())
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.calls("tmux"), [["has-session", "-t", "$7"], ["display-message", "-p", "-t", "$7", "#{pane_tty}"],
                                              ["has-session", "-t", "$7"], ["kill-session", "-t", "$7"]])


class GoneTest(Base):
    """기록 폴더(띄움 자리)가 통째로 없어지면 띄움 스크립트는 스스로 끝난다 — 끝없이 돌지 않는다
    (컨테이너에서 시험 임시 폴더가 지워진 뒤 launch.sh 가 남아 돌았다)."""

    def gone(self, pid):
        out = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], stdout=subprocess.PIPE,
                             universal_newlines=True).stdout.strip()
        return not out or out.startswith("Z")

    def running_launcher(self, **env):
        self.assertEqual(self.start().returncode, 0)
        self.run_tab(self.calls("orca")[0][-2], **env)
        self.assertTrue(wait_for(lambda: (self.read("pid") or "").isdigit()))  # 덜 쓰인(빈) pid 파일을 읽지 않게
        return int(self.read("pid"))

    def test_launcher_waiting_ends_when_its_folder_is_removed(self):
        pid = self.running_launcher()
        self.assertTrue(wait_for(lambda: len(self.runs()) == 1 and self.read("phase") == "waiting"))
        shutil.rmtree(self.launch)
        self.assertTrue(wait_for(lambda: self.gone(pid), 5), "띄움 스크립트(pid %d)가 끝나지 않았다" % pid)

    def test_launcher_ends_after_claude_when_its_folder_was_removed(self):
        pid = self.running_launcher(FAKE_CLAUDE_SLEEP="1")
        self.assertTrue(wait_for(lambda: self.read("phase") == "running"))
        shutil.rmtree(os.path.join(self.home, "worker-thread"))
        self.assertTrue(wait_for(lambda: self.gone(pid), 8), "띄움 스크립트(pid %d)가 끝나지 않았다" % pid)

    def test_launcher_keeps_waiting_while_its_folder_is_there(self):
        pid = self.running_launcher()
        self.assertTrue(wait_for(lambda: self.read("phase") == "waiting"))
        time.sleep(0.5)
        self.assertFalse(self.gone(pid))


class SendTest(Base):
    def serve(self):
        path = os.path.join(self.top, "in.sock")
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        server.bind(path)
        server.listen(1)
        got = []

        def accept():
            conn, _ = server.accept()
            data = b""
            while True:
                part = conn.recv(4096)
                if not part:
                    break
                data += part
            got.append(data.decode("utf-8"))
            conn.sendall(b'{"ok":true}\n')
            conn.close()
            server.close()
        worker = threading.Thread(target=accept)
        worker.start()
        return path, got, worker

    def test_send_writes_one_json_line(self):
        path, got, worker = self.serve()
        done = self.wt("send", "--socket", path, "--text", "한 낱말 ok 로만 답하라", "--from", "agent:test",
                       "--exec-prefix", self.prefix())
        worker.join(5)
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual(len(got), 1)
        self.assertTrue(got[0].endswith("\n"))
        lines = got[0].splitlines()
        self.assertEqual(len(lines), 1)
        message = json.loads(lines[0])
        self.assertEqual(message, {"type": "user", "message": {"role": "user", "content": "한 낱말 ok 로만 답하라"},
                                   "from": "agent:test", "msg_id": result["msg_id"]})
        self.assertTrue(re.match(r"^[0-9a-f-]{36}$", result["msg_id"]))
        self.assertEqual((result["sent"], result["socket"], result["reply"]), (True, path, '{"ok":true}'))

    def test_send_to_missing_socket_stops(self):
        done = self.wt("send", "--socket", os.path.join(self.top, "none.sock"), "--text", "x", "--from", "a",
                       "--exec-prefix", self.prefix())
        self.assertEqual(done.returncode, 2)
        self.assertIn("소켓에 쓰지 못했다", done.stderr)


class StopTest(Base):
    def orphan(self, script="sleep 60"):
        """이 시험이 띄운, 부모가 없는(init 아래로 간) 프로세스 하나의 pid."""
        out = subprocess.run(["sh", "-c", "%s >/dev/null 2>&1 & echo $!" % script], stdout=subprocess.PIPE,
                             universal_newlines=True).stdout
        pid = int(out.strip())
        self.addCleanup(self.kill_quietly, pid)
        return pid

    def kill_quietly(self, pid, sig=15):
        try:
            os.kill(pid, sig)
        except OSError:
            pass

    def alive(self, pid):
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False

    def test_stop_terminates_only_the_process(self):
        pid = self.orphan()
        done = self.wt("stop", "--pid", str(pid), "--exec-prefix", self.prefix())
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout), {"pid": pid, "process": "ended", "tty": None})
        self.assertFalse(self.alive(pid))
        self.assertEqual(self.calls("orca"), [])  # 탭은 건드리지 않는다

    def test_stop_keeps_the_launcher_waiting(self):
        launcher, claude = self.running_claude()
        done = self.wt("stop", "--pid", str(claude), "--exec-prefix", self.prefix())
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(wait_for(lambda: self.read("phase") == "waiting"))
        self.assertIsNone(launcher.poll())

    def test_stop_already_gone(self):
        pid = self.orphan("true")
        self.assertTrue(wait_for(lambda: not self.alive(pid)))
        done = self.wt("stop", "--pid", str(pid), "--exec-prefix", self.prefix())
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["process"], "already-gone")

    def test_stop_kill_ends_a_process_deaf_to_sigterm(self):
        # SIGTERM 을 듣지 않는 프로세스: 기본은 기다림이 다하면 멈추고(살려 둔다), --kill 이면 SIGKILL 로 끝낸다(killed)
        pid = self.orphan("{ trap '' TERM; while :; do sleep 0.1; done; }")
        self.addCleanup(self.kill_quietly, pid, 9)
        done = self.wt("stop", "--pid", str(pid), "--exec-prefix", self.prefix())
        self.assertEqual(done.returncode, 2)
        self.assertIn("끝나지 않았다", done.stderr)
        self.assertTrue(self.alive(pid))
        done = self.wt("stop", "--pid", str(pid), "--kill", "--exec-prefix", self.prefix())
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["process"], "killed")
        self.assertFalse(self.alive(pid))
        self.assertEqual(self.wt("stop", "--kill", "--exec-prefix", self.prefix()).returncode, 2)  # --kill 은 --pid 와 함께만

    def test_stop_bad_pid(self):
        done = self.wt("stop", "--pid", "1", "--exec-prefix", self.prefix())
        self.assertEqual(done.returncode, 2)
        self.assertEqual(self.wt("stop", "--pid", "5", "--handle", "h", "--exec-prefix", self.prefix()).returncode, 2)
        # --pid 도 --close-tab 도 없으면 할 일이 없다
        self.assertEqual(self.wt("stop", "--exec-prefix", self.prefix()).returncode, 2)
        # 탭 닫기 재료(--home·--session-id·--terminal·--handle)는 --close-tab 과 함께만, --close-tab 은 홈·세션 id 가 꼭
        for extra in (["--home", self.home, "--session-id", SID], ["--terminal", "orca"],
                      ["--close-tab"], ["--close-tab", "--home", self.home]):
            with self.subTest(extra=extra):
                done = self.wt("stop", "--pid", "5", *extra, "--exec-prefix", self.prefix())
                self.assertEqual(done.returncode, 2, done.stdout)
        self.assertEqual(self.calls("orca"), [])

    def running_claude(self, **env):
        """start → 탭 흉내로 띄움 스크립트를 돌려 Claude(오래 사는 가짜)를 띄운다. (띄움 스크립트 프로세스, Claude pid).
        Claude pid 는 가짜가 스스로 적은 것 — 띄움 스크립트의 자식을 고르면 phase running 직후의 짧은 자식
        (모델·토큰을 읽는 $(cat …))을 집어 stop 이 already-gone 을 보고하던 흔들림."""
        self.assertEqual(self.start(**env).returncode, 0)
        launcher = self.run_tab(self.calls("orca")[0][-2], FAKE_CLAUDE_SLEEP="30")
        self.assertTrue(wait_for(lambda: self.read("phase") == "running" and self.claude_run() is not None))
        return launcher, self.claude_run()

    def close_tab(self, *extra, pid=None, **env):
        args = ["stop"] + (["--pid", str(pid)] if pid else []) + ["--close-tab", "--home", self.home,
                                                                  "--session-id", SID]
        return self.wt(*(args + list(extra) + ["--exec-prefix", self.prefix()]), **env)

    def test_stop_close_tab_ends_claude_launcher_and_tab(self):
        launcher, claude = self.running_claude()
        done = self.close_tab("--handle", "term_fake-1", pid=claude)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout), {
            "pid": claude, "process": "ended", "tty": None,
            "tab": {"launcher": "ended", "terminal": "orca", "handle": "term_fake-1", "closed": True, "gone": False,
                    "kept": None},
            "notices": []})
        self.assertFalse(self.alive(claude))
        self.assertTrue(wait_for(lambda: launcher.poll() is not None, 20))
        self.assertFalse(os.path.exists(self.launch))
        self.assertEqual(self.closes(), [["terminal", "close", "--terminal", "term_fake-1", "--tab", "--json"]])

    def ghosts(self):
        """닫기 명령이 성공을 돌려줬지만 남은 탭(가짜 터미널이 적는다)."""
        path = os.path.join(self.bin, "ghosts")
        return open(path).read().split() if os.path.exists(path) else []

    def test_stop_close_tab_closes_while_the_launcher_still_holds_the_tab(self):
        # 탭의 프로세스가 띄움 스크립트와 함께 끝나는 터미널 — 끝난 뒤의 닫기는 성공을 돌려주지만 탭은 남는다.
        # 띄움 스크립트가 기다리는 동안(손잡이가 살아 있을 때) 탭부터 닫는다.
        launcher, claude = self.running_claude()
        self.set_lines("pty.term_fake-1", str(launcher.pid))
        done = self.close_tab("--handle", "term_fake-1", pid=claude)
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual((result["tab"]["closed"], result["tab"]["kept"], result["notices"]), (True, None, []))
        self.assertEqual(self.ghosts(), [])
        self.assertEqual(self.closes(), [["terminal", "close", "--terminal", "term_fake-1", "--tab", "--json"]])
        self.assertTrue(wait_for(lambda: launcher.poll() is not None, 20))
        self.assertFalse(os.path.exists(self.launch))

    def test_stop_close_tab_without_the_tab_closed_answer_is_a_notice(self):
        # 닫기 명령이 종료 0 이어도 프리셋이 정한 "탭까지 닫음" 답(orca: closeMode tab)이 없으면 닫았다고 하지 않고 알린다
        launcher, claude = self.running_claude()
        done = self.close_tab("--handle", "term_fake-1", pid=claude, FAKE_CLOSE_PTY_ONLY="1")
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual((result["tab"]["closed"], result["tab"]["gone"], result["tab"]["kept"]),
                         (False, False, "unconfirmed"))
        self.assertEqual(len(result["notices"]), 1)
        self.assertIn("term_fake-1", result["notices"][0])
        self.assertIn("손으로 닫는다", result["notices"][0])
        self.assertNotIn("orca", result["notices"][0].lower())
        self.assertTrue(wait_for(lambda: launcher.poll() is not None, 20))

    def test_stop_close_tab_without_pid_when_claude_is_already_gone(self):
        self.assertEqual(self.start().returncode, 0)
        launcher = self.run_tab(self.calls("orca")[0][-2])
        self.assertTrue(wait_for(lambda: len(self.runs()) == 1 and self.read("phase") == "waiting"))
        done = self.close_tab("--handle", "term_fake-1")
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual((result["pid"], result["process"], result["tab"]["launcher"], result["tab"]["closed"],
                          result["notices"]), (None, None, "ended", True, []))
        self.assertTrue(wait_for(lambda: launcher.poll() is not None, 20))

    def test_stop_close_tab_without_a_handle_says_so(self):
        launcher, claude = self.running_claude()
        done = self.close_tab(pid=claude)
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual((result["process"], result["tab"]["launcher"], result["tab"]["closed"]),
                         ("ended", "ended", False))
        self.assertEqual(len(result["notices"]), 1)
        self.assertIn("탭의 기록(손잡이)이 없어", result["notices"][0])
        self.assertEqual(self.closes(), [])
        self.assertTrue(wait_for(lambda: launcher.poll() is not None, 20))

    def test_stop_close_tab_failure_is_a_notice_not_a_failure(self):
        launcher, claude = self.running_claude()
        done = self.close_tab("--handle", "term_fake-1", pid=claude, FAKE_FAIL="1")
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual((result["process"], result["tab"]["launcher"], result["tab"]["closed"]),
                         ("ended", "ended", False))
        self.assertEqual(len(result["notices"]), 1)
        self.assertIn("탭을 닫지 못했다", result["notices"][0])
        self.assertIn("boom", result["notices"][0])
        self.assertTrue(wait_for(lambda: launcher.poll() is not None, 20))

    def test_stop_close_tab_keeps_the_tab_when_the_launcher_does_not_end(self):
        # SIGTERM 을 받아 넘기는(끝나지 않는) 띄움 스크립트, 아직 Claude 를 돌리는 꼴(running — 기다리는 띄움 스크립트면
        # 탭부터 닫는다) — 탭은 닫지 않고 알린다
        os.makedirs(self.launch)
        with open(os.path.join(self.launch, "launch.sh"), "w") as f:
            f.write('trap "" TERM; echo $$ > "$(dirname "$0")/pid"; echo running > "$(dirname "$0")/phase"; '
                    'while [ -f "$0" ]; do sleep 0.1; done\n')  # 시험 자리가 지워지면 끝난다
        proc = self.run_tab("sh " + os.path.join(self.launch, "launch.sh"))
        self.addCleanup(self.kill_quietly, proc.pid, 9)
        self.assertTrue(wait_for(lambda: self.read("phase") == "running"))
        done = self.close_tab("--handle", "term_fake-1")
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual((result["tab"]["launcher"], result["tab"]["closed"]), ("alive", False))
        self.assertEqual(len(result["notices"]), 1)
        self.assertIn("끝나지 않아 탭은 닫지 않았다", result["notices"][0])
        self.assertEqual(self.closes(), [])

    def test_stop_close_tab_already_gone(self):
        self.assertEqual(self.start().returncode, 0)
        done = self.close_tab("--handle", "term_stale")
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual((result["tab"]["closed"], result["tab"]["gone"], result["notices"]), (False, True, []))

    def test_stop_close_tab_tmux(self):
        self.set_lines("tmux.tty.$7", "/dev/wt-no-such-tty")
        done = self.close_tab("--terminal", "tmux", "--handle", "$7")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["tab"]["closed"], True)
        self.assertEqual(self.calls("tmux"), [["has-session", "-t", "$7"], ["display-message", "-p", "-t", "$7", "#{pane_tty}"],
                                              ["has-session", "-t", "$7"], ["kill-session", "-t", "$7"]])


class AnchorTest(Base):
    """닻 고르기: 후보를 차례로 보고 Orca 에 보이는 워크트리(git 꼭대기)인 첫 것. tmux 는 닻이 필요 없다."""

    def anchor_of(self, *paths, terminal=None, handle=None):
        args = ["anchor"]
        for path in paths:
            args += ["--path", path]
        if handle:
            args += ["--handle", handle]
        if terminal:
            args += ["--terminal", terminal]
        done = self.wt(*(args + ["--exec-prefix", self.prefix()]))
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_first_visible_top_wins(self):
        other = os.path.join(self.top, "other")
        os.makedirs(other)
        subprocess.run(["git", "init", "-q", other], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.set_visible(self.anchor, other)
        # 하위 폴더를 주어도 그 git 꼭대기로 본다
        got = self.anchor_of(os.path.join(self.anchor, "sub"), other)
        self.assertEqual((got["terminal"], got["needed"], got["anchor"]), ("orca", True, self.anchor))
        self.assertEqual(got["checked"][0], {"path": os.path.join(self.anchor, "sub"), "top": self.anchor,
                                             "visible": True})
        self.assertEqual(self.calls("orca")[0][:2], ["worktree", "list"])

    def test_falls_through_to_the_next_and_reports_what_it_saw(self):
        got = self.anchor_of(self.folder, self.anchor)  # ws 는 git 저장소가 아니다
        self.assertEqual(got["anchor"], self.anchor)
        self.assertEqual(got["checked"][0], {"path": self.folder, "top": None, "visible": False})
        self.set_visible()
        got = self.anchor_of(os.path.join(self.anchor, "sub"))
        self.assertEqual((got["needed"], got["anchor"]), (True, None))
        self.assertEqual(got["checked"], [{"path": os.path.join(self.anchor, "sub"), "top": self.anchor,
                                           "visible": False}])

    def test_old_tab_worktree_comes_first(self):
        # 이어 띄울 때 옛 탭(--handle)이 보이는 워크트리에 걸려 있으면 그 자리가 후보보다 먼저다(교대가 탭을 옮기지 않게)
        other = os.path.join(self.top, "other")
        os.makedirs(other)
        subprocess.run(["git", "init", "-q", other], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.set_visible(self.anchor, other)
        self.set_lines("tabs", "term_old\t" + self.anchor)
        got = self.anchor_of(other, handle="term_old")
        self.assertEqual(got["anchor"], self.anchor)
        self.assertEqual(got["checked"][0], {"path": self.anchor, "top": self.anchor, "visible": True})
        # 옛 탭이 보이지 않는 자리에 걸렸거나 목록에 없으면 후보 차례 그대로
        self.set_visible(other)
        self.assertEqual(self.anchor_of(other, handle="term_old")["anchor"], other)
        self.set_visible(self.anchor, other)
        self.assertEqual(self.anchor_of(other, handle="term_gone")["anchor"], other)
        self.set_lines("orphaned", "term_old")
        self.assertEqual(self.anchor_of(other, handle="term_old")["anchor"], other)

    def test_tmux_needs_no_anchor(self):
        got = self.anchor_of(self.folder, terminal="tmux")
        self.assertEqual((got["terminal"], got["needed"], got["anchor"], got["checked"]),
                         ("tmux", False, self.folder, []))
        self.assertEqual(self.calls("orca"), [])

    def test_start_without_anchor_stops_before_anything(self):
        done = self.start(anchor=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("--anchor", done.stderr)
        self.assertEqual(self.calls("orca"), [])
        self.assertFalse(os.path.exists(self.launch))
        # tmux 는 닻 없이 그대로 연다
        done = self.start("--terminal", "tmux", anchor=False)
        self.assertEqual(done.returncode, 0, done.stderr)


class PrepareTest(Base):
    """탭을 열 수 있게 준비(프리셋의 prepare — orca 면 저장소 등록). 이미 등록됐으면 아무것도 안 한다(설정도 바꾸지 않는다)."""

    def prepare(self, path, terminal=None, **env):
        return self.wt("prepare", "--path", path, *(["--terminal", terminal] if terminal else []),
                       "--exec-prefix", self.prefix(), **env)

    def repo_calls(self):
        return [c for c in self.calls("orca") if c[:1] == ["repo"]]

    def test_registers_the_main_repo_once_with_external_worktrees_hidden(self):
        self.set_visible()
        done = self.prepare(os.path.join(self.anchor, "sub"))
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        self.assertEqual((got["terminal"], got["root"], got["prepared"]), ("orca", self.anchor, "registered"))
        self.assertEqual(got["notices"], ["Orca에 저장소를 등록했다(%s, 바깥 작업 경로 숨김)" % self.anchor])
        self.assertEqual([c[:2] for c in self.repo_calls()], [["repo", "show"], ["repo", "add"], ["repo", "set"]])
        self.assertIn("hide", self.repo_calls()[2])
        before = len(self.repo_calls())
        got = json.loads(self.prepare(self.anchor).stdout)
        self.assertEqual((got["prepared"], got["notices"]), ("present", []))
        self.assertEqual([c[:2] for c in self.repo_calls()[before:]], [["repo", "show"]])  # 있는 등록은 손대지 않는다
        self.assertEqual(json.loads(self.wt("anchor", "--path", self.anchor, "--exec-prefix", self.prefix()).stdout)
                         ["anchor"], self.anchor)

    def test_failed_registration_stops_and_tmux_has_nothing_to_prepare(self):
        done = self.prepare(self.anchor, FAKE_REPO_ADD_FAIL="1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("탭을 열 수 있게 준비하지 못했다", done.stderr)
        done = self.prepare(self.anchor, terminal="tmux")
        self.assertEqual((done.returncode, json.loads(done.stdout)["prepared"]), (0, "none"))


class WorktreeTest(Base):
    """Orca 가 관리하는 워크트리를 만들고 치운다(프리셋의 worktree — orca 만). 만든 자리는 Orca 의 답에서 읽는다."""

    def setUp(self):
        super().setUp()
        for args in (["commit", "-q", "--allow-empty", "-m", "c"], ["branch", "-q", "work"]):
            subprocess.run(["git", "-C", self.anchor, "-c", "user.name=t", "-c", "user.email=t@t"] + args,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

    def worktree(self, *args, terminal=None, **env):
        return self.wt("worktree", *args, *(["--terminal", terminal] if terminal else []),
                       "--exec-prefix", self.prefix(), **env)

    def test_check_says_whether_the_preset_makes_worktrees(self):
        got = json.loads(self.worktree("check").stdout)
        self.assertEqual((got["terminal"], got["can"]), ("orca", True))
        got = json.loads(self.worktree("check", terminal="tmux").stdout)
        self.assertEqual((got["terminal"], got["can"]), ("tmux", False))

    def test_create_makes_an_orca_worktree_from_the_main_repo_and_remove_takes_it_away(self):
        done = self.worktree("create", "--path", os.path.join(self.anchor, "sub"), "--name", "a1", "--base", "work")
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        made = os.path.join(self.bin, "orca-workspaces", "lead", "a1")
        self.assertEqual((got["terminal"], got["root"], got["path"]), ("orca", self.anchor, made))
        self.assertTrue(os.path.isdir(made))
        call = [c for c in self.calls("orca") if c[:2] == ["worktree", "create"]][0]
        self.assertIn("path:" + self.anchor, call)
        self.assertIn("--no-parent", call)  # 부르는 자리를 부모로 적지 않는다
        self.assertEqual(call[call.index("--base-branch") + 1], "work")
        done = self.worktree("remove", "--worktree", made)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["removed"], True)
        self.assertFalse(os.path.exists(made))
        self.assertEqual([c for c in self.calls("orca") if c[:2] == ["worktree", "rm"]][0][2:4],
                         ["--worktree", "path:" + made])

    def test_tmux_does_not_make_worktrees_and_failures_stop(self):
        done = self.worktree("create", "--path", self.anchor, "--name", "a1", "--base", "work", terminal="tmux")
        self.assertEqual(done.returncode, 2)
        self.assertIn("워크트리를 만들지 않는다", done.stderr)
        self.set_lines("worktree_fail", "1")
        done = self.worktree("create", "--path", self.anchor, "--name", "a1", "--base", "work")
        self.assertEqual(done.returncode, 2)
        self.assertIn("워크트리를 만들지 못했다", done.stderr)
        self.assertIn("create boom", done.stderr)
        done = self.worktree("remove", "--worktree", os.path.join(self.top, "nothing"))
        self.assertEqual(done.returncode, 2)
        self.assertIn("워크트리를 치우지 못했다", done.stderr)

    def test_find_tells_a_managed_worktree_with_that_name_its_branch_and_tabs(self):
        # 다른 저장소에 같은 이름의 워크트리가 보여도 이 저장소의 것이 아니다
        other = os.path.join(self.top, "other")
        elsewhere = os.path.join(self.top, "elsewhere", "a1")
        for args in (["init", "-q", other], ["-C", other, "commit", "-q", "--allow-empty", "-m", "c"],
                     ["-C", other, "worktree", "add", "-q", "-b", "z", elsewhere]):
            subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t"] + args,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        self.set_visible(self.anchor, elsewhere)
        got = json.loads(self.worktree("find", "--path", os.path.join(self.anchor, "sub"), "--name", "a1").stdout)
        self.assertEqual((got["terminal"], got["root"], got["checked"], got["found"]), ("orca", self.anchor, True, None))
        made = json.loads(self.worktree("create", "--path", self.anchor, "--name", "a1", "--base", "work").stdout)["path"]
        # 걸린 탭만(목록에 없거나 orphaned 인 탭·다른 자리의 탭은 빼고)
        self.set_lines("tabs", "term_a\t%s\t옛 탭" % made, "term_b\t%s" % made, "term_c\t%s" % self.anchor)
        self.set_lines("orphaned", "term_b")
        done = self.worktree("find", "--path", self.anchor, "--name", "a1")
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        self.assertEqual((got["checked"], got["found"]),
                         (True, {"path": made, "branch": "t/a1", "tabs": [{"handle": "term_a", "title": "옛 탭"}]}))
        listed = [c for c in self.calls("orca") if c[:2] == ["worktree", "list"]][-1]
        self.assertEqual(listed[listed.index("--repo") + 1], "path:" + self.anchor)  # 그 저장소의 목록
        # 본 작업 경로 자신은 같은 이름이어도 아니다
        self.assertIsNone(json.loads(self.worktree("find", "--path", self.anchor, "--name", "lead").stdout)["found"])
        # 워크트리를 다루지 않는 프리셋은 볼 것이 없다
        got = json.loads(self.worktree("find", "--path", self.anchor, "--name", "a1", terminal="tmux").stdout)
        self.assertEqual((got["terminal"], got["checked"], got["found"]), ("tmux", False, None))

    def test_bad_inputs_stop(self):
        for args in (["create", "--path", self.anchor, "--name", "a1"],
                     ["find", "--path", self.anchor],
                     ["find", "--path", self.folder, "--name", "a1"],
                     ["create", "--path", "rel", "--name", "a1", "--base", "work"],
                     ["create", "--path", self.folder, "--name", "a1", "--base", "work"],
                     ["create", "--path", self.anchor, "--name", "a/1", "--base", "work"],
                     ["remove"]):
            done = self.worktree(*args)
            self.assertEqual(done.returncode, 2, args)


class AttachTest(Base):
    """띄운 뒤 확인: 연 탭이 워크트리에 걸리지 않았으면(orphaned) 실패 — 이번에 연 탭과 띄움 자리를 치운다."""

    def test_tab_under_a_hidden_worktree_fails_and_is_cleaned(self):
        self.set_visible()  # 닻이 Orca 에 안 보이면 Orca 는 탭을 그 자리에 걸어 주되 사이드바에 올리지 않는다
        done = self.start("--prompt", "p")
        self.assertEqual(done.returncode, 2)
        self.assertIn("사이드바에 보이는 워크트리에 걸리지 않았다", done.stderr)
        self.assertIn("보이는 목록에 없다", done.stderr)
        self.assertEqual(len(self.creates()), 1)
        self.assertEqual(self.closes(), [["terminal", "close", "--terminal", "term_fake-1", "--tab", "--json"]])
        self.assertFalse(os.path.exists(self.launch))  # 토큰·첫 지시는 탭에 닿지 않았다
        self.assertNotIn(TOKEN, done.stdout + done.stderr)

    def test_orphaned_tab_fails(self):
        self.set_lines("orphaned", "term_fake-1")
        done = self.start()
        self.assertEqual(done.returncode, 2)
        self.assertIn("orphaned", done.stderr)
        self.assertEqual(len(self.closes()), 1)
        self.assertFalse(os.path.exists(self.launch))

    def test_tab_missing_from_the_list_fails(self):
        self.set_lines("unlisted", "term_fake-1")
        done = self.start()
        self.assertEqual(done.returncode, 2)
        self.assertIn("찾지 못했다", done.stderr)
        self.assertEqual(len(self.closes()), 1)
        self.assertFalse(os.path.exists(self.launch))

    def test_tmux_has_no_check(self):
        done = self.start("--terminal", "tmux")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["worktree"], None)
        self.assertEqual(self.calls("orca"), [])


class ReplaceTest(Base):
    """이어 띄우기: 기다리는 옛 탭이 orphaned 면 다시 쓰지 않고 닫고 새 탭(--resume)으로."""

    def waiting_tab(self):
        self.assertEqual(self.start().returncode, 0)
        launcher = self.run_tab(self.creates()[0][-2], cwd=self.anchor)
        self.assertTrue(wait_for(lambda: len(self.runs()) == 1 and self.read("phase") == "waiting"))
        return launcher

    def test_orphaned_old_tab_is_closed_and_replaced(self):
        launcher = self.waiting_tab()
        self.set_lines("orphaned", "term_fake-1")  # 옛 결함으로 만들어진 탭
        done = self.resume("--prompt", "이어서", "--handle", "term_fake-1", FAKE_HANDLE="term_fake-2")
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual((result["tab"], result["handle"], result["replaced"], result["replaced_reason"],
                          result["worktree"]), ("new", "term_fake-2", "term_fake-1", "hidden", self.anchor))
        self.assertTrue(wait_for(lambda: launcher.poll() is not None, 20))  # 옛 띄움 스크립트는 끝났다
        self.assertEqual(self.closes(), [["terminal", "close", "--terminal", "term_fake-1", "--tab", "--json"]])
        creates = self.creates()
        self.assertEqual(len(creates), 2)
        self.assertEqual(creates[1][:4], ["terminal", "create", "--worktree", "path:" + self.anchor])
        self.run_tab(creates[1][-2], cwd=self.anchor)
        self.assertTrue(wait_for(lambda: len(self.runs()) == 2))
        self.assertEqual(self.runs()[1][0], "pwd=" + self.folder)
        self.assertEqual(self.args_of(self.runs()[1])[-3:], ["--resume", SID, "이어서"])

    def test_old_tab_under_a_hidden_worktree_is_replaced(self):
        launcher = self.waiting_tab()
        # 고치기 전의 꼴: 탭을 작업 폴더(Orca 에 안 보이는 git 작업 경로)에 걸었다 — orphaned 는 아니다
        self.set_lines("tabs", "term_fake-1\t" + self.folder)
        done = self.resume("--handle", "term_fake-1", FAKE_HANDLE="term_fake-2")
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual((result["tab"], result["replaced"], result["worktree"]), ("new", "term_fake-1", self.anchor))
        self.assertTrue(wait_for(lambda: launcher.poll() is not None, 20))
        self.assertEqual(len(self.closes()), 1)

    def test_old_tab_under_another_worktree_moves_to_the_anchor(self):
        # 부르는 쪽이 닻을 옮겼다: 기다리는 옛 탭이 보이는 다른 워크트리에 걸려 있으면 다시 쓰지 않고 새 닻 아래 새 탭으로
        launcher = self.waiting_tab()
        other = os.path.join(self.top, "other")
        os.makedirs(other)
        subprocess.run(["git", "init", "-q", other], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.set_visible(self.anchor, other)
        done = self.resume("--handle", "term_fake-1", "--anchor", other, anchor=False, FAKE_HANDLE="term_fake-2")
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual((result["tab"], result["handle"], result["replaced"], result["replaced_reason"],
                          result["anchor"], result["worktree"]),
                         ("new", "term_fake-2", "term_fake-1", "anchor", other, other))
        self.assertTrue(wait_for(lambda: launcher.poll() is not None, 20))
        self.assertEqual(self.closes(), [["terminal", "close", "--terminal", "term_fake-1", "--tab", "--json"]])
        self.assertEqual(self.creates()[1][:4], ["terminal", "create", "--worktree", "path:" + other])

    def test_old_tab_under_the_same_anchor_is_reused(self):
        self.waiting_tab()
        done = self.resume("--handle", "term_fake-1")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["tab"], "reused")
        self.assertEqual(self.closes(), [])

    def test_waiting_launcher_of_another_version_is_replaced(self):
        # 띄움 스크립트를 고친 뒤: 기다리던 옛 판 스크립트는 다시 쓰지 않고, 옛 탭을 닫고 새 탭(새 판)으로 잇는다
        for old in ("0123456789ab", None):  # 다른 판, 판 표시가 없는 옛 띄움 자리
            with self.subTest(old=old):
                for name in ("tabs", "orca.argv", "claude.seen"):
                    if os.path.exists(os.path.join(self.bin, name)):
                        os.remove(os.path.join(self.bin, name))
                launcher = self.waiting_tab()
                current = self.read("version")
                path = os.path.join(self.launch, "version")
                if old is None:
                    os.remove(path)
                else:
                    with open(path, "w") as f:
                        f.write(old + "\n")
                done = self.resume("--prompt", "이어서", "--handle", "term_fake-1", FAKE_HANDLE="term_fake-2")
                self.assertEqual(done.returncode, 0, done.stderr)
                result = json.loads(done.stdout)
                self.assertEqual((result["tab"], result["handle"], result["replaced"], result["replaced_reason"]),
                                 ("new", "term_fake-2", "term_fake-1", "launcher"))
                self.assertTrue(wait_for(lambda: launcher.poll() is not None, 20))  # 옛 띄움 스크립트는 끝났다
                self.assertEqual(self.closes(), [["terminal", "close", "--terminal", "term_fake-1", "--tab", "--json"]])
                creates = self.creates()
                self.assertEqual(len(creates), 2)
                self.assertEqual(self.read("version"), current)  # 새 판을 다시 놓았다
                self.run_tab(creates[1][-2], cwd=self.anchor)
                self.assertTrue(wait_for(lambda: len(self.runs()) == 2))
                self.assertEqual(self.args_of(self.runs()[1])[-3:], ["--resume", SID, "이어서"])
                self.wt("close", "--home", self.home, "--session-id", SID, "--exec-prefix", self.prefix())

    def test_waiting_launcher_of_the_same_version_is_reused(self):
        self.waiting_tab()
        done = self.resume("--handle", "term_fake-1")
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual((result["tab"], result["replaced"], result["replaced_reason"]), ("reused", None, None))
        self.assertEqual((len(self.creates()), self.closes()), (1, []))

    def test_orphaned_old_tab_without_anchor_stops_before_closing(self):
        launcher = self.waiting_tab()
        self.set_lines("orphaned", "term_fake-1")
        done = self.resume("--handle", "term_fake-1", anchor=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("--anchor", done.stderr)
        self.assertEqual(self.closes(), [])
        self.assertIsNone(launcher.poll())
        self.assertIsNone(self.read("token"))

    def test_without_handle_the_waiting_tab_is_reused(self):
        self.waiting_tab()
        self.set_lines("orphaned", "term_fake-1")
        done = self.resume()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["tab"], "reused")
        self.assertEqual(len(self.creates()), 1)


def open_tty(test, argv, env=None):
    """진짜 pty 하나에 argv 를 그 pty 의 제어 터미널을 가진 새 세션 우두머리로 띄운다(탭의 셸 흉내). (master, pid, tty 경로).
    화면 글은 뒤에서 읽어 버린다. 시험이 끝나면 그 pid 로만 끝낸다."""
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
            os.execve(argv[0], argv, env or dict(os.environ))
        finally:
            os._exit(127)
    os.close(slave)
    stop = threading.Event()

    def drain():
        import select
        while not stop.is_set():
            try:
                if select.select([master], [], [], 0.1)[0] and not os.read(master, 4096):
                    break
            except OSError:
                break
    reader = threading.Thread(target=drain)
    reader.daemon = True
    reader.start()
    ended = threading.Event()

    def reap():  # 끝나면 바로 거둔다 — 좀비로 남으면 kill -0 이 산 것으로 본다
        try:
            os.waitpid(pid, 0)
        except OSError:
            pass
        ended.set()
    reaper = threading.Thread(target=reap)
    reaper.daemon = True
    reaper.start()

    def cleanup():
        for sig in (1, 15, 9):  # 대화형 셸은 SIGTERM 을 무시한다 — HUP(탭이 닫힌 꼴) 먼저. 이 시험이 띄운 pid 로만
            if ended.is_set():
                break
            try:
                os.kill(pid, sig)
            except OSError:
                break
            ended.wait(2)
        stop.set()
        reader.join(2)
        os.close(master)
    test.addCleanup(cleanup)
    return master, pid, tty


def tty_args(tty):
    """그 tty 에 붙은 프로세스들의 명령 줄(좀비 빼고)."""
    done = subprocess.run(["ps", "-ww", "-o", "stat=,args=", "-t", tty[len("/dev/"):]], stdout=subprocess.PIPE,
                          universal_newlines=True)
    return [row.split(None, 1)[1] for row in done.stdout.splitlines()
            if row.split() and not row.split()[0].startswith("Z") and len(row.split(None, 1)) > 1]


class TabCloseBase(Base):
    """옛 탭 닫기 시험의 도우미 — 셸만 남은 탭·도는 탭·프리셋 바꾸기."""

    def shell_tab(self):
        """셸만 남은 탭 흉내 — 대화형 셸 하나만 붙은 pty. (master, pid, tty)."""
        master, pid, tty = open_tty(self, ["/bin/sh"], dict(self.env, PATH=self.path, PS1="$ "))
        self.assertTrue(wait_for(lambda: any(a.split()[0].endswith("sh") for a in tty_args(tty))))
        return master, pid, tty

    def busy(self, master, tty):
        os.write(master, b"sleep 30\n")
        self.assertTrue(wait_for(lambda: any(a.startswith("sleep") for a in tty_args(tty))))

    def presets_with(self, name="orca", **change):
        """터미널 프리셋 파일을 바꿔 끼운다 — 그 프리셋의 칸을 change 로 고친 사본(None 이면 칸을 뺀다)."""
        with open(os.path.join(SRC, "presets", "terminals.json")) as f:
            conf = json.load(f)
        for key, value in change.items():
            if value is None:
                conf["presets"][name].pop(key, None)
            else:
                conf["presets"][name][key] = value
        path = os.path.join(self.top, "terminals.json")
        with open(path, "w") as f:
            json.dump(conf, f)
        self.env["AGENTS_WORKER_THREAD_TERMINALS_FILE"] = path

    def orca_with_tty(self):
        self.presets_with(tty=["orca", "terminal", "tty", "--terminal", "{handle}"])

    def old_tab(self, tty=None):
        """띄움 스크립트가 없는(끝난) 옛 탭 term_fake-1 — 탭 목록에는 남아 있고, tty 를 주면 프리셋의 tty 동작이 그것을 낸다."""
        self.assertEqual(self.start().returncode, 0)  # 탭(term_fake-1)만 열리고 띄움 스크립트는 돌지 않는다
        if tty:
            self.set_lines("tty.term_fake-1", tty)

    def order(self):
        """orca 부름 가운데 탭 만들기·닫기의 차례 [(무엇, 손잡이)]."""
        out = []
        for call in self.calls("orca"):
            if call[:2] == ["terminal", "create"]:
                out.append(("create", None))
            elif call[:2] == ["terminal", "close"]:
                out.append(("close", call[3]))
        return out


class TabCloseTest(TabCloseBase):
    """옛 탭 닫기 — 기록에 있는 손잡이만, 새 탭이 뜬 뒤에, 셸만 남았을 때만. 셸만 남았는지는 터미널과 무관한 길(띄움 스크립트가
    적은 tty·건네받은 tty 를 OS 로)부터, 다음은 프리셋의 tty 동작. 물을 길이 없으면 닫지 않고 알린다."""

    def test_resume_closes_the_old_tab_after_the_new_one_when_only_a_shell_is_left(self):
        self.orca_with_tty()
        _, _, tty = self.shell_tab()
        self.old_tab(tty)
        done = self.resume("--handle", "term_fake-1", FAKE_HANDLE="term_fake-2")
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual((result["tab"], result["handle"]), ("new", "term_fake-2"))
        self.assertEqual(result["old_tab"]["handle"], "term_fake-1")
        self.assertTrue(result["old_tab"]["closed"])
        self.assertEqual(result["notices"], [])
        self.assertEqual(self.order(), [("create", None), ("create", None), ("close", "term_fake-1")])

    def test_resume_keeps_the_old_tab_when_something_runs_in_it(self):
        self.orca_with_tty()
        master, _, tty = self.shell_tab()
        self.busy(master, tty)
        self.old_tab(tty)
        done = self.resume("--handle", "term_fake-1", FAKE_HANDLE="term_fake-2")
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertFalse(result["old_tab"]["closed"])
        self.assertEqual(result["old_tab"]["kept"], "busy")
        self.assertEqual(len(result["notices"]), 1)
        self.assertIn("term_fake-1", result["notices"][0])
        self.assertIn("sleep 30", result["notices"][0])
        self.assertEqual(self.closes(), [])

    def test_resume_keeps_the_old_tab_when_the_terminal_cannot_tell(self):
        # 기본 프리셋에는 tty 동작이 없다 — 옛 탭이 목록에 살아 있으면 셸만 남았는지 모르므로 닫지 않는다
        self.old_tab()
        done = self.resume("--handle", "term_fake-1", FAKE_HANDLE="term_fake-2")
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual(result["old_tab"]["kept"], "unknown")
        self.assertIn("확인할 수 없어 닫지 않았다", result["notices"][0])
        self.assertIn("닫아도 된다", result["notices"][0])
        self.assertNotIn("orca", " ".join(result["notices"]).lower())
        self.assertEqual(self.closes(), [])

    def test_old_tab_already_gone_is_skipped_quietly(self):
        self.old_tab()
        self.set_lines("tabs")  # 사람이 닫았다 — 목록에 없다
        done = self.resume("--handle", "term_fake-1", FAKE_HANDLE="term_fake-2")
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertTrue(result["old_tab"]["gone"])
        self.assertEqual(result["notices"], [])

    def test_old_tab_stays_when_the_new_tab_fails(self):
        self.orca_with_tty()
        _, _, tty = self.shell_tab()
        self.old_tab(tty)
        self.set_lines("orphaned", "term_fake-2")  # 새 탭이 걸리지 않는다
        done = self.resume("--handle", "term_fake-1", FAKE_HANDLE="term_fake-2")
        self.assertEqual(done.returncode, 2)
        self.assertEqual([h for what, h in self.order() if what == "close"], ["term_fake-2"])  # 이번에 연 것만 닫았다

    def test_tab_close_failure_is_a_notice(self):
        self.orca_with_tty()
        _, _, tty = self.shell_tab()
        self.old_tab(tty)
        done = self.resume("--handle", "term_fake-1", FAKE_HANDLE="term_fake-2", FAKE_CLOSE_FAIL="1")
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertFalse(result["old_tab"]["closed"])
        self.assertIn("탭을 닫지 못했다", result["notices"][0])

    def test_tmux_asks_the_pane_tty_and_closes(self):
        _, _, tty = self.shell_tab()
        self.assertEqual(self.start("--terminal", "tmux", anchor=False, FAKE_TMUX_ID="$1").returncode, 0)
        self.set_lines("tmux.tty.$1", tty)
        done = self.resume("--terminal", "tmux", "--handle", "$1", anchor=False, FAKE_TMUX_ID="$2")
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual((result["handle"], result["old_tab"]["closed"]), ("$2", True))
        self.assertIn(["kill-session", "-t", "$1"], self.calls("tmux"))

    def test_preset_without_a_tty_action_does_not_close(self):
        self.presets_with("tmux", tty=None)
        self.assertEqual(self.start("--terminal", "tmux", anchor=False, FAKE_TMUX_ID="$1").returncode, 0)
        done = self.resume("--terminal", "tmux", "--handle", "$1", anchor=False, FAKE_TMUX_ID="$2")
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual(result["old_tab"]["kept"], "unknown")
        self.assertIn("물을 길이 없다", result["notices"][0])
        self.assertNotIn(["kill-session", "-t", "$1"], self.calls("tmux"))

    def test_handed_tty_of_the_stopped_claude_is_checked_first(self):
        # 들인 손 세션: 띄움 스크립트도 프리셋의 tty 동작도 없지만, 내린 Claude 의 tty(--old-tty)를 OS 로 본다
        _, _, tty = self.shell_tab()
        self.old_tab()
        done = self.resume("--handle", "term_fake-1", "--old-tty", tty, FAKE_HANDLE="term_fake-2")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(json.loads(done.stdout)["old_tab"]["closed"])

    def test_unrecorded_old_tab_is_only_named(self):
        # 기록에 손잡이가 없는 옛 탭(손으로 연 탭)은 닫지 않고 tty 로 알린다 — 가짜 터미널의 다른 탭도 그대로
        _, _, tty = self.shell_tab()
        self.set_lines("tabs", "term_hand\t" + self.anchor)
        done = self.resume("--old-tty", tty, FAKE_HANDLE="term_fake-2")
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertIsNone(result["old_tab"])
        self.assertEqual(len(result["notices"]), 1)
        self.assertIn(tty, result["notices"][0])
        self.assertIn("탭 기록이 없어", result["notices"][0])
        self.assertEqual(self.closes(), [])

    def test_stop_reports_the_tty_of_the_process(self):
        _, pid, tty = open_tty(self, ["/bin/sleep", "60"])
        self.assertTrue(wait_for(lambda: tty_args(tty)))
        done = self.wt("stop", "--pid", str(pid), "--exec-prefix", self.prefix())
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["tty"], tty)

    def launcher_in(self, master, before=b""):
        """대화형 셸 탭에서 띄움 스크립트를 친다(before 를 먼저) — 띄움 스크립트가 tty 를 적고 기다릴 때까지."""
        self.assertEqual(self.start().returncode, 0)
        os.write(master, before + ("sh %s %s\n" % (os.path.join(self.launch, "launch.sh"), self.read("owner"))).encode())
        self.assertTrue(wait_for(lambda: self.read("phase") == "waiting" and self.read("tty")))

    def test_launcher_records_its_tty_and_stop_close_tab_checks_it(self):
        master, _, tty = self.shell_tab()
        self.launcher_in(master)
        self.assertEqual(self.read("tty"), tty)
        done = self.wt("stop", "--close-tab", "--home", self.home, "--session-id", SID, "--handle", "term_fake-1",
                       "--exec-prefix", self.prefix())
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual((result["tab"]["launcher"], result["tab"]["closed"], result["notices"]), ("ended", True, []))

    def test_stop_close_tab_keeps_a_tab_with_a_job_of_its_own(self):
        master, _, tty = self.shell_tab()
        self.launcher_in(master, b"sleep 30 &\n")  # 사람이 그 탭에서 띄운 것
        done = self.wt("stop", "--close-tab", "--home", self.home, "--session-id", SID, "--handle", "term_fake-1",
                       "--exec-prefix", self.prefix())
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual((result["tab"]["launcher"], result["tab"]["closed"]), ("ended", False))
        self.assertIn("sleep 30", result["notices"][0])
        self.assertEqual(self.closes(), [])


class RevivedTabTest(TabCloseBase):
    """터미널 앱이 끊겼다 되살린 탭 — 손잡이는 바뀌고 탭 id 는 그대로. 기록의 탭 id 로 다시 찾고, 셸만 남았을 때만 닫는다."""

    def closed(self):
        return [call[3] for call in self.closes()]

    def revived(self, pid=None, *more):
        """옛 탭 term_fake-1(탭 id tab-a)이 term_again 으로 되살아났다. pid: 그 탭의 셸, more: 목록의 다른 줄."""
        self.old_tab()
        self.set_lines("stale", "term_fake-1")
        self.set_lines("tabs", "term_again\t" + self.anchor, *more)
        self.set_lines("tabid.term_again", "tab-a")
        if pid:
            self.set_lines("panes", "tab-a:leaf-1\t%d" % pid)

    def again(self, *extra):
        done = self.resume("--handle", "term_fake-1", "--tab-id", "tab-a", *extra, FAKE_HANDLE="term_fake-2")
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_start_reports_the_tab_id(self):
        self.set_lines("tabid.term_fake-1", "tab-a")
        self.assertEqual(json.loads(self.start().stdout)["tab_id"], "tab-a")

    def test_a_placeholder_tab_id_is_not_reported(self):
        self.set_lines("tabid.term_fake-1", "pty:123")  # 화면에 아직 안 걸린 탭의 임시 값
        self.assertIsNone(json.loads(self.start().stdout)["tab_id"])

    def test_resume_finds_the_revived_tab_by_its_id_and_closes_it(self):
        _, pid, _ = self.shell_tab()
        self.revived(pid)
        result = self.again()
        self.assertEqual((result["old_tab"]["handle"], result["old_tab"]["closed"]), ("term_again", True))
        self.assertEqual(result["notices"], [])
        self.assertEqual(self.closed(), ["term_again"])

    def test_the_old_tty_is_not_trusted_for_the_revived_tab(self):
        # 옛 tty 는 비었지만 되살아난 탭에는 도는 것이 있다
        _, _, old = self.shell_tab()
        master, pid, tty = self.shell_tab()
        self.busy(master, tty)
        self.revived(pid)
        result = self.again("--old-tty", old)
        self.assertEqual((result["old_tab"]["handle"], result["old_tab"]["kept"]), ("term_again", "busy"))
        self.assertIn("sleep 30", result["notices"][0])
        self.assertNotIn("term_again", self.closed())

    def test_a_revived_tab_that_cannot_be_seen_is_kept(self):
        self.revived()
        result = self.again()
        self.assertEqual((result["old_tab"]["handle"], result["old_tab"]["kept"]), ("term_again", "unknown"))
        self.assertEqual(self.closed(), [])

    def test_a_split_tab_is_kept(self):
        _, pid, _ = self.shell_tab()
        self.revived()
        self.set_lines("panes", "tab-a:leaf-1\t%d" % pid, "tab-a:leaf-2\t%d" % pid)
        self.assertEqual(self.again()["old_tab"]["kept"], "unknown")
        self.assertEqual(self.closed(), [])

    def test_two_rows_of_one_tab_are_kept(self):
        _, pid, _ = self.shell_tab()
        self.revived(pid, "term_split\t" + self.anchor)
        self.set_lines("tabid.term_split", "tab-a")
        self.assertEqual(self.again()["old_tab"]["kept"], "unknown")
        self.assertEqual(self.closed(), [])

    def test_a_tab_with_the_same_title_is_not_touched(self):
        _, pid, _ = self.shell_tab()
        self.revived(pid)
        self.set_lines("tabs", "term_hand\t%s\twt-one" % self.anchor)  # 같은 제목·같은 자리, 다른 탭 id
        self.set_lines("tabid.term_hand", "tab-hand")
        result = self.again()
        self.assertTrue(result["old_tab"]["gone"])
        self.assertEqual(self.closed(), [])

    def test_without_a_tab_id_a_missing_handle_is_gone(self):
        # 탭 id 가 없는 옛 기록 — 전과 같다
        _, pid, _ = self.shell_tab()
        self.revived(pid)
        done = self.resume("--handle", "term_fake-1", FAKE_HANDLE="term_fake-2")
        self.assertTrue(json.loads(done.stdout)["old_tab"]["gone"])
        self.assertEqual(self.closed(), [])

    def test_a_listed_tab_without_a_tty_is_seen_through_its_pane(self):
        _, pid, _ = self.shell_tab()
        self.set_lines("tabid.term_fake-1", "tab-a")
        self.old_tab()
        self.set_lines("panes", "tab-a:leaf-1\t%d" % pid)
        self.assertTrue(self.again()["old_tab"]["closed"])
        self.assertEqual(self.closed(), ["term_fake-1"])

    def test_stop_and_close_find_the_revived_tab(self):
        for args in (["stop", "--close-tab"], ["close"]):
            _, pid, _ = self.shell_tab()
            self.revived(pid)
            done = self.wt(*(args + ["--home", self.home, "--session-id", SID, "--terminal", "orca", "--handle",
                                     "term_fake-1", "--tab-id", "tab-a", "--exec-prefix", self.prefix()]))
            self.assertEqual(done.returncode, 0, done.stderr)
            result = json.loads(done.stdout)
            self.assertTrue(result.get("tab", result)["closed"], args)
            self.assertEqual(self.closed()[-1], "term_again")

    def tab(self, action, handle, *extra, **env):
        done = self.wt("tab", action, "--terminal", "orca", "--handle", handle, *extra, "--exec-prefix", self.prefix(), **env)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_tab_close_closes_only_an_idle_tab(self):
        master, pid, tty = self.shell_tab()
        self.busy(master, tty)
        self.revived(pid)
        result = self.tab("close", "term_fake-1", "--tab-id", "tab-a")
        self.assertEqual((result["handle"], result["kept"]), ("term_again", "busy"))
        self.assertEqual(self.closed(), [])
        os.write(master, b"\x03")
        self.assertTrue(wait_for(lambda: not any(a.startswith("sleep") for a in tty_args(tty))))
        self.assertTrue(self.tab("close", "term_again", "--tab-id", "tab-a")["closed"])
        self.assertEqual(self.closed(), ["term_again"])

    def test_tab_close_with_an_empty_list_does_not_say_gone(self):
        self.revived()
        self.set_lines("tabs")  # 터미널이 막 떠 목록이 비었다
        result = self.tab("close", "term_fake-1", "--tab-id", "tab-a")
        self.assertEqual((result["gone"], result["kept"]), (False, "unknown"))

    def test_tab_id_asks_the_list(self):
        self.revived()
        self.assertEqual(self.tab("id", "term_again"), {"terminal": "orca", "handle": "term_again", "known": True,
                                                        "tab_id": "tab-a"})
        self.assertIsNone(self.tab("id", "term_fake-1")["tab_id"])


class PtyTest(Base):
    """진짜 pty(탭 흉내) 안에서 띄움 스크립트를 돌린다 — Claude 가 그 tty 의 앞단 프로세스 묶음 우두머리로 뜨는가.
    Orca 는 탭 앞단 프로세스로 에이전트를 알아보는 것으로 보인다(추정)."""

    SHELLS = [s for s in ("/bin/sh", "/bin/dash") if os.path.exists(s)]

    def open_pty(self, shell, script, *args, keep=""):
        import fcntl
        import pty
        import signal
        import termios
        master, slave = pty.openpty()
        env = dict(self.env, PATH=self.path, FAKE_CLAUDE_PTY="1", FAKE_CLAUDE_KEEP=keep)
        pid = os.fork()
        if pid == 0:  # 탭의 셸처럼: 새 세션의 우두머리, 이 pty 가 제어 터미널
            try:
                # 탭의 셸처럼 신호 처리는 기본으로 — 시험 실행기(pytest-xdist 일꾼)가 SIGINT 를 무시하게 두면 그것이
                # exec 를 건너 물려지고, sh 는 들어올 때 무시된 신호를 trap 하지 못해 Ctrl-C 가 가짜 claude 에 닿지 않는다
                # (signal 은 fork 앞에서 불러 둔다 — 여러 스레드인 일꾼에서 fork 한 자식이 가져오기 잠금에 걸리지 않게)
                for sig in (signal.SIGINT, signal.SIGQUIT, signal.SIGTSTP, signal.SIGTTIN, signal.SIGTTOU):
                    signal.signal(sig, signal.SIG_DFL)
                os.setsid()
                fcntl.ioctl(slave, termios.TIOCSCTTY, 0)
                for fd in (0, 1, 2):
                    os.dup2(slave, fd)
                os.close(master)
                os.close(slave)
                os.execve(shell, [shell, script] + list(args), env)
            finally:
                os._exit(127)
        os.close(slave)
        stop = threading.Event()

        def drain():  # 화면 글을 읽어 버린다(버퍼가 차서 막히지 않게)
            import select
            while not stop.is_set():
                try:
                    if select.select([master], [], [], 0.1)[0] and not os.read(master, 4096):
                        break
                except OSError:
                    break
        reader = threading.Thread(target=drain)
        reader.daemon = True
        reader.start()

        def cleanup():
            for one in (self.read("pid"), self.claude_pid()):
                if one:
                    self.quiet_kill(int(one))
            self.quiet_kill(pid)
            try:
                os.waitpid(pid, 0)
            except OSError:
                pass
            hang_up()
        closed = []

        def hang_up():  # 탭이 끊긴다 — 터미널 쪽(master)이 닫힌다
            if not closed:
                closed.append(True)
                stop.set()
                reader.join(2)
                os.close(master)
        self.hang_up = hang_up
        self.addCleanup(cleanup)
        return master, pid

    def quiet_kill(self, pid, sig=15):
        try:
            os.kill(pid, sig)
        except OSError:
            pass

    def claude_pid(self):
        path = os.path.join(self.bin, "claude.pid")
        if not os.path.exists(path):
            return None
        with open(path) as f:
            text = f.read().strip()
        return int(text) if text.isdigit() else None

    def ints(self):
        path = os.path.join(self.bin, "claude.ints")
        if not os.path.exists(path):
            return 0
        with open(path) as f:
            return len(f.read().split())

    def stat(self, pid):
        return subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], stdout=subprocess.PIPE,
                              universal_newlines=True).stdout.strip()

    def wait_claude(self, master, before):
        """새 Claude 가 뜨길 기다려, 그 pid 가 tty 앞단 묶음이자 제 묶음의 우두머리인지 본다."""
        self.assertTrue(wait_for(lambda: self.claude_pid() not in (None, before) and self.read("phase") == "running"))
        claude = self.claude_pid()
        self.assertTrue(wait_for(lambda: os.tcgetpgrp(master) == claude, 20),
                        "앞단 묶음 %s, claude %s" % (os.tcgetpgrp(master), claude))
        self.assertEqual(os.getpgid(claude), claude)
        return claude

    def wait_waiting(self, master, launcher):
        """띄움 스크립트가 정지(T) 없이 기다림으로 돌아오고 앞단을 되찾았는가."""
        self.assertTrue(wait_for(lambda: self.read("phase") == "waiting"))
        self.assertNotIn("T", self.stat(launcher))
        self.assertTrue(wait_for(lambda: os.tcgetpgrp(master) == os.getpgid(launcher), 20))

    def test_claude_leads_the_foreground_group_and_launcher_takes_it_back(self):
        for shell in self.SHELLS:
            with self.subTest(shell=shell):
                for name in ("claude.pid", "claude.ints"):
                    if os.path.exists(os.path.join(self.bin, name)):
                        os.remove(os.path.join(self.bin, name))
                if os.path.exists(self.launch):
                    self.wt("close", "--home", self.home, "--session-id", SID, "--exec-prefix", self.prefix())
                self.assertEqual(self.start("--prompt", "처음").returncode, 0)
                master, _ = self.open_pty(shell, os.path.join(self.launch, "launch.sh"), self.read("owner"))
                self.assertTrue(wait_for(lambda: (self.read("pid") or "").isdigit()))  # 덜 쓰인(빈) pid 파일을 읽지 않게
                launcher = int(self.read("pid"))
                claude = self.wait_claude(master, None)
                self.assertEqual(self.read("pid"), str(launcher))
                # Ctrl-C 는 앞단 묶음(Claude)에 닿고 Claude 는 그대로 돈다
                os.write(master, b"\x03")
                self.assertTrue(wait_for(lambda: self.ints() >= 1, 20))
                self.assertTrue(self.stat(claude))
                # stop: Claude 에만 SIGTERM → 띄움 스크립트는 정지 없이 기다리며 앞단을 되찾는다
                done = self.wt("stop", "--pid", str(claude), "--exec-prefix", self.prefix())
                self.assertEqual(done.returncode, 0, done.stderr)
                self.wait_waiting(master, launcher)
                # 다시 이어 띄우면 또 앞단 우두머리
                self.assertEqual(self.resume().returncode, 0)
                second = self.wait_claude(master, claude)
                # 비정상 종료(신호로 죽음)에도 정지하지 않고 기다린다
                self.quiet_kill(second, 6)
                self.wait_waiting(master, launcher)
                self.assertEqual(self.resume().returncode, 0)
                self.wait_claude(master, second)
                # close: 띄움 스크립트가 끝난다
                self.quiet_kill(self.claude_pid())
                self.wait_waiting(master, launcher)
                done = self.wt("close", "--home", self.home, "--session-id", SID, "--exec-prefix", self.prefix())
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(json.loads(done.stdout)["launcher"], "ended")

    def ended(self):
        done = self.wt("ended", "--home", self.home, "--session-id", SID, "--exec-prefix", self.prefix())
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)["code"]

    def test_exit_code_is_kept_only_when_the_tab_outlives_claude(self):
        """탭이 살아 있는 채 끝난 종료 코드만 남긴다 — 다시 뜨면 지우고, 탭을 잃고 끝난 것은 적지 않는다."""
        for shell in self.SHELLS:
            with self.subTest(shell=shell):
                launcher, claude, lose = self.lose_tab(shell)
                self.assertIsNone(self.ended())  # 아직 돈다
                self.quiet_kill(claude, 9)
                self.assertTrue(wait_for(lambda: self.read("phase") == "waiting"))
                self.assertEqual(self.ended(), 137)
                self.assertEqual(self.resume().returncode, 0)
                self.assertTrue(wait_for(lambda: self.claude_pid() not in (None, claude) and self.read("phase") == "running"))
                self.assertIsNone(self.ended())
                lose()
                self.quiet_kill(self.claude_pid())
                self.assertTrue(wait_for(lambda: self.gone(launcher)))
                self.assertIsNone(self.ended())

    def lose_tab(self, shell):
        """탭의 셸 안에서 띄움 스크립트를 돌리다 탭을 끊는다(셸은 죽고 띄움 스크립트는 남는다). (띄움 스크립트 pid, Claude pid, 끊는 함수)."""
        if os.path.exists(os.path.join(self.bin, "claude.pid")):
            os.remove(os.path.join(self.bin, "claude.pid"))
        if os.path.exists(self.launch):
            self.wt("close", "--home", self.home, "--session-id", SID, "--exec-prefix", self.prefix())
        self.assertEqual(self.start().returncode, 0)
        master, tab = self.open_pty(shell, "-c", "%s %s/launch.sh %s; :" % (shell, self.launch, self.read("owner")),
                                    keep="1")
        self.assertTrue(wait_for(lambda: (self.read("pid") or "").isdigit()))
        launcher = int(self.read("pid"))
        claude = self.wait_claude(master, None)

        def lose():
            self.hang_up()
            self.quiet_kill(tab, 9)
            os.waitpid(tab, 0)
        return launcher, claude, lose

    def gone(self, pid):
        return self.stat(pid)[:1] in ("", "Z")

    def test_launcher_ends_when_its_tab_is_gone_after_claude_ends(self):
        for shell in self.SHELLS:
            with self.subTest(shell=shell):
                launcher, claude, lose = self.lose_tab(shell)
                lose()
                self.assertFalse(self.gone(launcher))  # 띄움 스크립트는 탭의 앞단이 아니라 탭과 함께 죽지 않는다
                self.quiet_kill(claude, 9)
                self.assertTrue(wait_for(lambda: self.gone(launcher)), "phase %r" % self.read("phase"))
                # 스스로 끝나면 비고, dash 는 set +m 에서 셸이 끝나 running 이 남는다 — 화면 글은 섞이지 않는다
                self.assertIn(self.read("phase"), (None, "running"))
                done = self.resume()
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(json.loads(done.stdout)["tab"], "new")

    def test_waiting_launcher_ends_when_its_tab_is_gone(self):
        for shell in self.SHELLS:
            with self.subTest(shell=shell):
                launcher, claude, lose = self.lose_tab(shell)
                self.quiet_kill(claude, 9)
                self.assertTrue(wait_for(lambda: self.read("phase") == "waiting"))
                lose()
                self.assertTrue(wait_for(lambda: self.gone(launcher)))


class OrcaDownTest(Base):
    """Orca 가 멎거나(hang·runtime_timeout) 없어도 띄우기·잇기·닫기가 돈다 — 분리된 pty(detached)로 넘어가 진짜로 띄운다.
    탭 흉내(run_tab) 없이 ptyhost 가 띄움 스크립트를 돌린다."""

    def down(self, how):
        self.set_lines("orca.down", how)

    def hung(self):
        path = os.path.join(self.bin, "orca.hung")
        return open(path).read().splitlines() if os.path.exists(path) else []

    def close_detached(self, handle):
        done = self.wt("close", "--home", self.home, "--session-id", SID, "--terminal", "detached", "--handle", handle,
                       "--exec-prefix", self.prefix())
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        # 기다리던 띄움 스크립트면 탭(pty)부터 닫혀 띄움 스크립트도 함께 끝난다(absent) — 아니면 끝내고 닫는다(ended)
        self.assertIn(got["launcher"], ("ended", "absent"), got)
        self.assertTrue(got["closed"] or got["gone"], got)
        self.assertTrue(wait_for(lambda: not os.path.exists(handle), 10))
        self.assertFalse(os.path.exists(self.launch))
        return got

    def started_detached(self, done):
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual((result["tab"], result["terminal"], result["anchor"]), ("new", "detached", None))
        self.assertTrue(result["handle"].startswith(self.env["STUDIO_PTY_DIR"] + os.sep), result["handle"])
        text = "\n".join(result["notices"])
        self.assertIn("orca", text)
        self.assertIn("attach " + result["handle"], text)
        # 띄움 스크립트가 Orca 없이 진짜로 돈다 — Claude 를 띄우고 다음 토큰을 기다린다
        self.assertTrue(wait_for(lambda: len(self.runs()) == 1 and self.read("phase") == "waiting"))
        self.assertEqual(self.args_of(self.runs()[0])[-3:], ["--session-id", SID, "첫 지시"])
        return result

    def test_hung_orca_start_resume_close(self):
        self.down("hang")
        began = time.time()
        result = self.started_detached(self.start("--prompt", "첫 지시"))
        self.assertLess(time.time() - began, 20)  # 멎은 Orca 를 끝없이 기다리지 않는다
        self.assertEqual(self.hung(), ["status --json"])  # 한 번 묻고 표지 — 그 뒤로는 부르지 않는다
        self.assertEqual(self.creates(), [])
        # 기다리는 띄움 스크립트에 이어 띄운다(같은 pty)
        done = self.resume("--prompt", "이어서", "--terminal", "detached", "--handle", result["handle"])
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["tab"], "reused")
        self.assertTrue(wait_for(lambda: len(self.runs()) == 2))
        self.assertEqual(self.args_of(self.runs()[1])[-3:], ["--resume", SID, "이어서"])
        self.close_detached(result["handle"])

    def test_runtime_timeout_answer_starts_detached(self):
        self.down("timeout")
        result = self.started_detached(self.start("--prompt", "첫 지시"))
        self.close_detached(result["handle"])

    def test_resume_moves_a_waiting_tab_off_a_hung_orca(self):
        # Orca 탭에서 기다리던 띄움 스크립트 — Orca 가 멎으면 그 탭에서 잇지 않고 분리된 pty 로 옮긴다
        self.assertEqual(self.start("--prompt", "처음").returncode, 0)
        old = self.run_tab(self.calls("orca")[0][-2], cwd=self.anchor)
        self.assertTrue(wait_for(lambda: self.read("phase") == "waiting"))
        self.down("hang")
        began = time.time()
        done = self.resume("--prompt", "이어서", "--terminal", "orca", "--handle", "term_fake-1")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertLess(time.time() - began, 20)
        result = json.loads(done.stdout)
        self.assertEqual((result["tab"], result["terminal"], result["replaced"], result["replaced_reason"]),
                         ("new", "detached", "term_fake-1", "down"))
        self.assertTrue(wait_for(lambda: old.poll() is not None, 10))  # 옛 띄움 스크립트는 끝났다
        self.assertTrue(wait_for(lambda: len(self.runs()) == 2))
        self.assertEqual(self.args_of(self.runs()[1])[-3:], ["--resume", SID, "이어서"])
        # 옛 탭은 멎은 Orca 에 닫기를 부르지 않고 알린다
        self.assertFalse(result["old_tab"]["closed"])
        self.assertIn("term_fake-1", "\n".join(result["notices"]))
        self.assertEqual(self.hung(), ["status --json"])
        self.close_detached(result["handle"])

    def test_detached_goes_back_to_orca_when_it_is_alive(self):
        done = self.start("--terminal", "detached")
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual((result["terminal"], result["handle"]), ("orca", "term_fake-1"))

    def test_a_second_launcher_for_the_same_place_ends_itself(self):
        # 멎은 Orca 가 늦게 탭을 띄워도 같은 자리의 띄움 스크립트는 하나 — 늦은 것은 스스로 끝난다
        self.assertEqual(self.start().returncode, 0)
        command = self.calls("orca")[0][-2]
        first = self.run_tab(command)
        self.assertTrue(wait_for(lambda: self.read("phase") == "waiting"))
        late = self.run_tab(command)
        self.assertTrue(wait_for(lambda: late.poll() is not None, 10))
        self.assertEqual(late.returncode, 0)
        self.assertIsNone(first.poll())
        self.assertEqual(self.read("pid"), str(first.pid))
        self.assertEqual(len(self.runs()), 1)

    def mark(self):
        return os.path.join(self.env["STUDIO_PTY_DIR"], "down.orca")

    def prepare_at(self, terminal="orca"):
        done = self.wt("prepare", "--path", self.anchor, "--terminal", terminal, "--exec-prefix", self.prefix())
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_a_fresh_mark_is_not_stamped_again_and_orca_comes_back(self):
        # 멎음 표지가 새것이라 넘어갈 때는 표지를 다시 찍지 않는다 — 다시 찍으면 띄우기가 이어지는 동안 표지가 늘 새것이라
        # 돌아온 Orca 로 끝내 돌아오지 않는다
        self.down("hang")
        self.assertEqual(self.prepare_at()["terminal"], "detached")
        self.assertTrue(os.path.isfile(self.mark()))
        self.set_lines("orca.down", "")  # Orca 가 돌아왔다
        aged = time.time() - 30
        os.utime(self.mark(), (aged, aged))
        for _ in range(3):
            self.assertEqual(self.prepare_at()["terminal"], "detached")  # 표지 안 — 묻지 않는다
            self.assertAlmostEqual(os.path.getmtime(self.mark()), aged, delta=1)
        old = time.time() - 600  # 표지가 낡으면 다시 묻고 Orca 로 돌아온다
        os.utime(self.mark(), (old, old))
        self.assertEqual(self.prepare_at()["terminal"], "orca")
        self.assertAlmostEqual(os.path.getmtime(self.mark()), old, delta=1)

    def test_a_successful_answer_with_an_error_word_on_screen_keeps_orca(self):
        # 종료 0 인 목록의 탭 글(제목·화면)에 runtime_timeout 이 보여도 멎은 것이 아니다 — Orca 그대로
        with open(os.path.join(self.bin, "tabs"), "w") as f:
            f.write("term_other\t%s\truntime_timeout runtime_unavailable\n" % self.anchor)
        done = self.start()
        self.assertEqual(done.returncode, 0, done.stderr)
        result = json.loads(done.stdout)
        self.assertEqual((result["terminal"], result["handle"]), ("orca", "term_fake-1"))
        self.assertFalse(os.path.exists(self.mark()))

    def test_a_late_launcher_of_an_earlier_install_ends_itself(self):
        # 멎은 Orca 에 연 탭이 늦게 떠 옛 주인 표로 돌아도, 다시 놓은 뒤의 띄움 스크립트가 자리를 지킨다
        self.assertEqual(self.start().returncode, 0)
        stale = self.calls("orca")[0][-2]
        self.wt("close", "--home", self.home, "--session-id", SID, "--exec-prefix", self.prefix())
        self.assertEqual(self.start().returncode, 0)
        fresh = self.creates()[-1][-2]
        self.assertNotEqual(stale, fresh)
        first = self.run_tab(fresh)
        self.assertTrue(wait_for(lambda: self.read("phase") == "waiting"))
        late = self.run_tab(stale)
        self.assertTrue(wait_for(lambda: late.poll() is not None, 10))
        self.assertEqual(late.returncode, 0)
        self.assertIsNone(first.poll())
        self.assertEqual(self.read("pid"), str(first.pid))
        # 옛 표의 늦은 것이 먼저 돌고 있었어도 새 주인이 자리를 맡고, 늦은 것은 토큰을 집기 전에 끝난다
        self.wt("close", "--home", self.home, "--session-id", SID, "--exec-prefix", self.prefix())
        self.assertTrue(wait_for(lambda: first.poll() is not None, 10))
        self.assertEqual(self.start().returncode, 0)
        older = self.creates()[-1][-2]
        self.wt("close", "--home", self.home, "--session-id", SID, "--exec-prefix", self.prefix())
        self.assertEqual(self.start("--prompt", "p").returncode, 0)
        newest = self.creates()[-1][-2]
        before = len(self.runs())
        early = self.run_tab(older)
        self.assertTrue(wait_for(lambda: early.poll() is not None, 10))  # 주인이 아니다
        self.assertEqual(len(self.runs()), before)
        self.assertIsNotNone(self.read("token"))  # 토큰을 집지 않았다
        owner = self.run_tab(newest)
        self.assertTrue(wait_for(lambda: len(self.runs()) == before + 1, 20))
        self.assertIsNone(owner.poll())

    def test_detached_puts_its_own_ptyhost_copy_on_another_machine(self):
        # 다른 기기(앞머리가 sh -c 가 아님)면 {ptyhost} 는 그 기기 자리의 사본 — 이 기기 플러그인 경로가 아니다
        self.down("hang")
        result = self.started_detached(self.start("--prompt", "첫 지시"))
        copies = glob.glob(os.path.join(self.env["STUDIO_PTY_DIR"], "bin", "ptyhost-*.py"))
        self.assertEqual(len(copies), 1, copies)
        with open(copies[0]) as f, open(os.path.join(SRC, "scripts", "libs", "ptyhost.py")) as g:
            self.assertEqual(f.read(), g.read())
        self.assertIn("python3 %s attach" % copies[0], "\n".join(result["notices"]))
        self.close_detached(result["handle"])


class RunnerLimitTest(unittest.TestCase):
    """다른 기기의 명령은 그 기기 쪽에서도 끊는다(이 기기 쪽 한계로 ssh 만 끊기면 그 기기의 명령이 남는다)."""

    def test_far_side_limit_ends_the_command(self):
        from worker_thread.libs import runner
        began = time.time()
        # 새 묶음에서 — 그 기기 쪽 한계는 제 묶음(sshd 가 명령마다 여는 새 세션)째 끊는다
        done = subprocess.run(["sh", "-c", runner.limited("sleep 30; echo late", 1)], stdout=subprocess.PIPE,
                              universal_newlines=True, start_new_session=True)
        self.assertLess(time.time() - began, 10)
        self.assertNotEqual(done.returncode, 0)
        self.assertNotIn("late", done.stdout)

    def test_only_another_machine_is_wrapped(self):
        from worker_thread.libs import runner
        self.assertEqual(runner.Runner(["sh", "-c"]).run(["sh", "-c", "echo $0"], timeout=5)[:2], (0, "sh\n"))
        self.assertEqual(runner.Runner(["env", "sh", "-c"]).run(["echo", "ok"], timeout=5)[:2], (0, "ok\n"))


class TuningTest(unittest.TestCase):
    """조절 값(.env.example·.env.production·.env.test) — 열쇠가 셋 다 같고, 코드가 읽는 열쇠와 맞고,
    운영 값이 옮기기 전 코드 상수와 같다."""
    BEFORE = {'AGENTS_WORKER_THREAD_POLL_SECONDS': 1.0, 'AGENTS_WORKER_THREAD_ATTACH_SECONDS': 3.0, 'AGENTS_WORKER_THREAD_ATTACH_STEP_SECONDS': 0.3, 'AGENTS_WORKER_THREAD_TAKE_SECONDS': 5.0, 'AGENTS_WORKER_THREAD_TAKE_STEP_SECONDS': 0.2, 'AGENTS_WORKER_THREAD_END_SECONDS': 5.0, 'AGENTS_WORKER_THREAD_END_STEP_SECONDS': 0.2, 'AGENTS_WORKER_THREAD_TERMINATE_SECONDS': 30.0, 'AGENTS_WORKER_THREAD_TERMINATE_STEP_SECONDS': 0.5,
              # 터미널이 멎어도 돌게(Orca 없이) — 터미널 명령 한계·살았나 묻는 한계·멎음 표지를 믿는 동안
              'AGENTS_WORKER_THREAD_TERMINAL_SECONDS': 30.0, 'AGENTS_WORKER_THREAD_ALIVE_SECONDS': 5.0,
              'AGENTS_WORKER_THREAD_DOWN_SECONDS': 120.0}  # 코드 상수에서 옮긴 운영 값(고정)

    def files(self):
        # 플러그인 한 벌 .env.* 에서 이 패키지 몫(열쇠 앞머리 AGENTS_WORKER_THREAD_)만
        return dict((name, dict((k, v) for k, v in tuning.parse(os.path.join(SRC, name)).items() if k.startswith("AGENTS_WORKER_THREAD_")))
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
                        used |= set(re.findall(r"[\"'](AGENTS_WORKER_THREAD_[A-Z0-9_]*_SECONDS)[\"']", f.read()))
        self.assertEqual(sorted(used), sorted(self.files()[".env.example"]))

    def test_production_values_are_the_old_constants(self):
        production = self.files()[".env.production"]
        self.assertEqual(dict((k, float(v)) for k, v in production.items()), self.BEFORE)
        self.assertEqual(self.files()[".env.example"], production)

    def test_test_values_are_positive_and_not_longer(self):
        test = self.files()[".env.test"]
        for key, value in test.items():
            self.assertTrue(0 < float(value) <= self.BEFORE[key], key)


class SourceTest(unittest.TestCase):
    def sources(self):
        paths = [ENTRY, os.path.join(SRC, "presets", "terminals.json")]
        for sub in ("commands", "libs"):
            folder = os.path.join(PACKAGE_DIR, sub)
            paths += [os.path.join(folder, n) for n in sorted(os.listdir(folder)) if n.endswith(".py")]
        for path in paths:
            with open(path, encoding="utf-8") as f:
                yield os.path.relpath(path, PACKAGE_DIR), f.read()

    def test_never_types_into_a_terminal(self):
        # 프리셋은 열기·닫기(와 관리 워크트리 만들기·치우기)만. 글은 소켓으로만 보낸다.
        pattern = re.compile(r"terminal[\"',\s]+send|send-keys|send-text|paste-buffer|set-buffer|"
                             r"ORCA_KEYS|--enter|--text[\"']\s*,", re.I)
        for name, text in self.sources():
            if name == os.path.join("commands", "send.py"):
                continue  # send 명령 자신의 --text 인자(소켓으로 보낼 글)
            self.assertIsNone(pattern.search(text), name)
        with open(os.path.join(SRC, "presets", "terminals.json")) as f:
            for preset in json.load(f)["presets"].values():
                self.assertEqual(sorted(set(preset) - {"gone", "closed", "anchor", "attached", "prepare", "tty",
                                                     "worktree", "alive", "back", "notice", "panes"}),
                                 ["close", "handle", "open", "tool"])

    def test_force_kill_only_when_asked(self):
        # 강제로 죽이는 길은 stop --kill(TERMINATE 의 넷째 인자 kill) 하나뿐 — 다른 자리에는 없다
        pattern = re.compile(r"SIGKILL|KILL\b|kill -9|-9\b|--force")
        for name, text in self.sources():
            if name == os.path.join("libs", "thread.py"):
                # 그 길의 자리 — 기본은 꺼짐(kill=False), 넷째 인자로만 켠다
                self.assertIn("def stop(runner, pid, close_tab=None, kill=False):", text)
                self.assertIn('"kill" if kill else "soft"', text)
                continue
            if name == os.path.join("commands", "stop.py"):
                continue  # --kill 인자의 도움말
            self.assertIsNone(pattern.search(text), name)
        guarded = TERMINATE.split('[ "$hard" = kill ] || { echo alive; exit 0; }')
        self.assertEqual(len(guarded), 2)
        self.assertNotIn("KILL", guarded[0])

    def test_no_other_package_and_no_registry(self):
        pattern = re.compile(r"plugins/place|PLACE_ROOT|machines|workspace|agent-home|agent-auth|tokens\.json|[\"']main\.py[\"']|"
                             r"sessions/|\.key\b|PLUGINS?_DIR")
        for name, text in self.sources():
            self.assertIsNone(pattern.search(text), name)

    def test_token_only_from_stdin(self):
        with open(os.path.join(PACKAGE_DIR, "commands", "start.py"), encoding="utf-8") as f:
            text = f.read()
        self.assertNotIn('"--token"', text)
        self.assertIn("sys.stdin.read()", text)


if __name__ == "__main__":
    unittest.main()
