import glob
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import warnings

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
SRC = os.path.join(PLUGIN_DIR, "src")
SCRIPTS = os.path.join(SRC, "scripts")  # import 길 — 공용 libs 와 패키지를 이름으로 찾는다
PACKAGE_DIR = os.path.join(SCRIPTS, "coding_job")
PACKAGES_DIR = SCRIPTS
PLUGIN_ROOT = PLUGIN_DIR
TESTS = os.path.dirname(os.path.abspath(__file__))
ENTRY = os.path.join(PACKAGE_DIR, "main.py")
PACKAGES = ("coding-job", "gig", "review", "inspect", "merge", "guard")
FOLDER = {"coding-job": "coding_job", "inspect": "inspect_"}  # 부르는 이름 → 폴더 이름


def env_file(path):
    """.env 꼴(빈 줄·# 주석·KEY=VALUE) 읽기 — 시험만 쓴다(아래 패키지의 코드를 불러오지 않으려고). 꼴이 틀리면 멈춘다."""
    values = {}
    with open(path, encoding="utf-8") as f:
        for line in f.read().splitlines():
            text = line.strip()
            if text and not text.startswith("#"):
                key, sep, value = text.partition("=")
                if not sep or not key.isupper() or " " in text:
                    raise ValueError("%s: KEY=VALUE 꼴이 아니다: %r" % (path, line))
                values[key] = value
    return values


# 시험은 플러그인의 .env.test(자기 열쇠와 진짜로 부르는 아래 패키지 gig 의 열쇠가 다 든다)를 그 파일에서 읽어 환경 변수로 넣는다.
os.environ.update(env_file(os.path.join(SRC, ".env.test")))


def wait_gone(pids, seconds=5.0):
    """내린 가짜 claude 들이 끝나길 기다린다(고정 sleep 대신, 끝나는 대로 돌아온다)."""
    end = time.time() + seconds
    while time.time() < end:
        alive = []
        for pid in pids:
            try:
                os.kill(pid, 0)
                alive.append(pid)
            except OSError:
                pass
        if not alive:
            return
        time.sleep(0.02)

REQ = """# 더하기 함수

- 요청: 시험
- 출발: 단위 시험

## 문제

없다.

## 요구

- R1. add(a, b) 가 합을 돌려준다.

## 범위

calc.py 하나.

## 수용 기준

시험이 통과한다.
"""

PLAN = """# 설계

## 잰 코드 사실

- ls → 없음

## 결정

### D1 함수 하나 (R1)

## 할 일

- [{mark}] 1. add — 시험: test_calc.py

## 범위 밖에 필요한 변경

{outside}

## 설계 검토 처리

{handling}

## 구현하며 바뀐 것

- 없음
"""


OUTSIDE = "범위 밖에 필요한 변경"


def plan_text(mark=" ", handling="- 없음", outside="- 없음"):
    """plan.md — outside=None 이면 범위 밖 절이 없는 옛 설계(tools 0.1.11 전에 낸 것)."""
    text = PLAN.replace("{mark}", mark).replace("{handling}", handling)
    if outside is None:
        return text.replace("## %s\n\n{outside}\n\n" % OUTSIDE, "")
    return text.replace("{outside}", outside)


def git(where, *args):
    done = subprocess.run(["git", "-C", where] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True)
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


# 판 0.2.0 전 꼴(옛 packages/ 자리)과 0.9.0 전 꼴(옛 플러그인 폴더 plugins/tools — 링크 다리는 0.9.1 에 걷었다)의 긱 설정·첫 지시 —
# 옛 경로 다리를 지운 뒤에도 이미 연 흐름이 깨지지 않는지 볼 때 심는다.
OLD_TOP = os.path.join(os.path.dirname(PLUGIN_DIR), "tools")  # 옛 플러그인 폴더 자리(plugins/tools)
OLD_PATHS = (("/src/rules/coding-job.json", "/packages/coding-job/rules/coding-job.json"),
             ("/src/scripts/guard/main.py", "/packages/guard/main.py"))
OLD_BRIEF = ("옛 지시: python3 {top}/packages/coding-job/main.py step plan — 틀 {top}/packages/coding-job/templates/plan.md, "
             "리뷰어 {top}/packages/review/reviewers/behavior.md\n")


def plant_old_paths(local):
    """긱 기록 자리(.local/<리드>/<흐름>)의 work-settings.json 을 옛 경로 꼴로 바꾸고 work-brief.md 에 옛 명령 줄을 더한다."""
    path = os.path.join(local, "work-settings.json")
    with open(path, encoding="utf-8") as f:
        text = f.read()
    for new, old in OLD_PATHS:
        assert new in text, (new, text)
        text = text.replace(new, old)
    assert PLUGIN_DIR + "/" in text, text
    text = text.replace(PLUGIN_DIR + "/", OLD_TOP + "/")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    with open(os.path.join(local, "work-brief.md"), "a", encoding="utf-8") as f:
        f.write(OLD_BRIEF.format(top=OLD_TOP))
    return path


def assert_healed(case, local):
    """옛 경로가 하나도 남지 않고 새 자리를 가리킨다."""
    with open(os.path.join(local, "work-settings.json"), encoding="utf-8") as f:
        settings = f.read()
    with open(os.path.join(local, "work-brief.md"), encoding="utf-8") as f:
        brief = f.read()
    case.assertNotIn("/packages/", settings + brief)
    case.assertNotIn(OLD_TOP + "/", settings + brief)
    for new, _ in OLD_PATHS:
        case.assertIn(PLUGIN_DIR + new, settings)
    for rel in ("src/scripts/coding_job/main.py", "src/scripts/coding_job/templates/plan.md",
                "src/scripts/review/reviewers/behavior.md"):
        case.assertIn(os.path.join(PLUGIN_DIR, rel), brief)
        case.assertTrue(os.path.exists(os.path.join(PLUGIN_DIR, rel)), rel)
    json.loads(settings)


def open_tty(test, argv, env=None):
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
    done = subprocess.run(["ps", "-ww", "-o", "stat=,args=", "-t", tty[len("/dev/"):]], stdout=subprocess.PIPE,
                          universal_newlines=True)
    return [row.split(None, 1)[1] for row in done.stdout.splitlines()
            if row.split() and not row.split()[0].startswith("Z") and len(row.split(None, 1)) > 1]


def wait_until(check, seconds=20.0):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return True
        time.sleep(0.05)
    return False


class FlowCase(unittest.TestCase):
    def setUp(self):
        warnings.simplefilter("ignore", ResourceWarning)
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="c-flow-"))
        self.lead = os.path.join(self.tmp, "repo")
        self.gig = self.lead + "-gig-f1"
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(self.lead)
        os.makedirs(self.home)
        git(self.lead, "init", "-q", "-b", "main")
        git(self.lead, "config", "user.email", "t@t")
        git(self.lead, "config", "user.name", "t")
        self.write(self.lead, ".gitignore", "__pycache__/\n")
        git(self.lead, "add", "-A")
        git(self.lead, "commit", "-qm", "init")
        self.req = self.write(self.tmp, "req.md", REQ)
        self.settings = self.write(self.tmp, "settings.json",
                                   json.dumps({"terminal": "fake", "verify": {"submit": ["true"], "confirm": ["true"],
                                                                         "reuse_never": ["*"]}}))  # 재사용은 ReuseTest 에서
        self.env = dict(os.environ, CLAUDE_CONFIG_DIR=self.home, CODING_TOOLS_CODING_JOB_SETTINGS=self.settings,
                        CODING_TOOLS_GIG_CLAUDE="%s %s" % (sys.executable, os.path.join(TESTS, "fake-claude")),
                        CODING_TOOLS_GIG_TERMINALS_FILE=os.path.join(TESTS, "fake-terminals.json"))
        self.env.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
        for key in ("STUDIO_AGENT", "STUDIO_SEND", "STUDIO_REACH"):  # 시험을 돌리는 세션의 환경이 리드 이름·긱 기기를 정하지 않게
            self.env.pop(key, None)
        self.write(self.home, ".credentials.json", "{}")  # 홈 로그인 표지(시험용 빈 파일) — 없는 경우는 따로 본다
        self.folder = os.path.join(self.gig, ".agents", "coding-jobs", "l1", "f1")

    def tearDown(self):
        subprocess.run(["pkill", "-f", "watcher.py.*%s" % re.escape(self.tmp)], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)  # 시험이 띄운 지켜보기 프로세스(실행 줄에 시험 자리가 든다)
        sessions = os.path.join(self.home, "sessions")
        pids = []
        for name in os.listdir(sessions) if os.path.isdir(sessions) else []:
            try:
                pids.append(int(name.split(".")[0]))
                os.kill(pids[-1], 15)
            except (OSError, ValueError):
                pass
        wait_gone(pids)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, root, rel, text):
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def flow(self, *args, cwd=None, ok=True):
        done = subprocess.run([sys.executable, ENTRY] + list(args), cwd=cwd or self.lead, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, env=self.env)
        if ok:
            self.assertEqual(done.returncode, 0, done.stderr + done.stdout)
        return done

    def js(self, *args, **kw):
        return json.loads(self.flow(*args, **kw).stdout)

    def gig_commit(self, title, files=None):
        for rel, text in (files or {}).items():
            self.write(self.gig, rel, text)
        git(self.gig, "add", "-A")
        git(self.gig, "commit", "-q", "--allow-empty", "-m", title)

    def rec(self, name):
        return os.path.join(".agents", "coding-jobs", "l1", "f1", name)

    def open_(self):
        return self.js("open", "f1", "--requirements", self.req, "--lead", "l1")

    def until_done(self, outside="- 없음"):
        """open 부터 done 까지(긱 커밋은 손으로, 리드 명령은 흐름으로). outside=None 이면 범위 밖 절이 없는 옛 설계 —
        리드의 review 결과는 self.reviewed."""
        self.open_()
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text(outside=outside)})
        self.reviewed = self.js("review", "f1")
        self.gig_commit("f1 plan-review: 통과", {self.rec("plan-review.md"): "## 판정\n\n통과\n\n## 지적\n\n- P1 · 좋음 · 경계\n"})
        self.js("resume", "f1")
        self.gig_commit("f1 plan: 처리", {self.rec("plan.md"): plan_text(handling="- P1 · 안 고침 · 범위 밖", outside=outside)})
        self.gig_commit("f1 test: #1 시험", {"test_calc.py": "from calc import add\n"})
        self.gig_commit("f1 run: #1 구현", {"calc.py": "def add(a, b):\n    return a + b\n",
                                           self.rec("plan.md"): plan_text("x", "- P1 · 안 고침 · 범위 밖", outside)})
        self.gig_commit("f1 review: 지적 없음", {
            self.rec("reviewers/behavior.md"): "## 지적\n\n- 없음\n", self.rec("reviewers/docs.md"): "## 지적\n\n- 없음\n",
            self.rec("review.md"): "## 지적\n\n- 없음\n\n## 처리\n\n- 없음\n"})
        self.gig_commit("f1 done: 끝", {self.rec("retro.md"): "## 요구 대조\n\n- R1 → calc.py\n"})


class OpenTest(FlowCase):
    def test_lead_hooks_off_notice(self):
        """리드 훅(guard 의 lead-stop·lead-pre-tool)이 꺼져 있으면 open·status 결과의 notices 에 한 줄 담긴다(stderr 는 비어 있다). 켜면 조용하다."""
        self.env["STUDIO_SETTINGS"] = os.path.join(self.tmp, "none.json")
        done = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1")
        self.assertEqual(done.stderr, "")
        text = "\n".join(json.loads(done.stdout)["notices"])
        self.assertIn("리드 훅이 꺼져 있다", text)
        self.assertIn("coding-job status", text)
        self.assertIn("coding-tools.guard", text)
        again = self.flow("status")
        self.assertEqual(again.stderr, "")
        self.assertIn("리드 훅이 꺼져 있다", "\n".join(json.loads(again.stdout)["notices"]))
        half = self.write(self.tmp, "half.json", json.dumps({"coding-tools": {"guard": {"lead_stop": True}}}))
        self.env["STUDIO_SETTINGS"] = half
        done = self.flow("status")
        self.assertEqual(done.stderr, "")
        text = "\n".join(json.loads(done.stdout)["notices"])
        self.assertIn("리드 훅이 꺼져 있다", text)
        self.assertIn("lead_pre_tool", text)
        on = self.write(self.tmp, "on.json", json.dumps({"coding-tools": {"guard": {"lead_stop": True, "lead_pre_tool": True}}}))
        self.env["STUDIO_SETTINGS"] = on
        quiet = self.flow("status")
        self.assertEqual(quiet.stderr, "")
        self.assertNotIn("리드 훅", "\n".join(json.loads(quiet.stdout).get("notices", [])))
        self.assertEqual(json.loads(quiet.stdout)["coding_jobs"][0]["flow"], "f1")

    def test_bad_requirements_opens_nothing(self):
        bad = self.write(self.tmp, "bad.md", "# 제목\n\n- 요청: 나\n\n## 문제\n\nx\n\n## 요구\n\n번호 없음\n")
        done = self.flow("open", "f1", "--requirements", bad, "--lead", "l1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("출발", done.stderr)
        self.assertIn("R1", done.stderr)
        self.assertFalse(os.path.exists(self.gig))

    def test_waiting_section_optional_but_not_empty(self):
        """'## 기다리는 것' 은 고를 수 있는 절 — 없으면 통과(기존 요구사항), 있으면 내용('없음'도 내용)이 있어야 한다."""
        empty = self.write(self.tmp, "empty.md", REQ + "\n## 기다리는 것\n\n<긱이 손댈 수 없는 것>\n")
        done = self.flow("open", "f1", "--requirements", empty, "--lead", "l1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("기다리는 것", done.stderr)
        self.assertFalse(os.path.exists(self.gig))
        filled = self.write(self.tmp, "filled.md", REQ + "\n## 기다리는 것\n\n- 리드가 build.gradle 에 모듈 줄을 더한다\n")
        self.js("open", "f1", "--requirements", filled, "--lead", "l1")
        brief = open(os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1", "work-brief.md"),
                     encoding="utf-8").read()
        self.assertIn("기다리는 것", brief)
        self.assertIn("기다리는 것", self.flow("step", "plan", cwd=self.gig).stdout)

    def test_open(self):
        got = self.open_()
        self.assertEqual((got["branch"], got["gig"], got["state"]), ("gig/l1/f1", "l1 gig f1", "idle"))
        self.assertEqual(git(self.gig, "log", "-1", "--format=%s"), "f1 req: 더하기 함수")
        with open(os.path.join(self.folder, "requirements.md"), encoding="utf-8") as f:
            self.assertEqual(f.read(), REQ)
        local = os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1")
        record = json.load(open(os.path.join(local, "record.json")))
        self.assertEqual(record["gigs"]["work"]["handle"], got["handle"])
        self.assertTrue(record["trust_added"])
        self.assertEqual(git(self.lead, "status", "--porcelain", "--untracked-files=all"), "")
        with open(os.path.join(self.home, ".claude.json")) as f:
            self.assertTrue(json.load(f)["projects"][self.gig]["hasTrustDialogAccepted"])
        launched = json.loads(open(os.path.join(self.home, "fake-launch.log")).readline())
        self.assertEqual(launched["argv"][:7], ["--dangerously-skip-permissions", "--permission-mode", "bypassPermissions",
                                                "--name", "l1 gig f1", "--model", "opus"])
        self.assertIn("work-brief.md", launched["argv"][-1])
        brief = open(os.path.join(local, "work-brief.md"), encoding="utf-8").read()
        for word in ("되돌릴 수 없는 일", "규칙끼리 부딪", "요구사항이 뒤집힐", "asks.md", "f1 ask:",
                     "[l1 → l1 gig f1]", "step plan", "`reviewer`·`opus`", "`runner`·`sonnet`"):
            self.assertIn(word, brief)
        self.assertNotIn("SendMessage", brief)  # 긱은 리드에게 직접 보내지 않는다(묻는 글은 기록에)
        os.makedirs(os.path.join(self.home, "fake-status"))
        self.write(self.home, "fake-status/l1 gig f1", "busy")
        time.sleep(0.5)
        again = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", ok=False)
        self.assertEqual(again.returncode, 2)
        self.assertIn("일하는 중", again.stderr)

    def test_gig_settings_hooks_really_block(self):
        self.open_()
        settings = json.load(open(os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1",
                                               "work-settings.json")))
        self.assertEqual(settings["crossSessionInbound"], "accept")
        self.assertEqual(settings["permissions"]["defaultMode"], "bypassPermissions")  # 리드 홈의 모드와 상관없이
        deny = settings["permissions"]["deny"]
        self.assertIn("Edit(/%s/**)" % self.lead, deny)
        self.assertIn("Bash(git push:*)", deny)
        self.assertEqual(settings["model"], "opus")
        pre = settings["hooks"]["PreToolUse"][0]
        self.assertIn("AskUserQuestion", pre["matcher"])
        self.assertEqual(set(pre["matcher"].split("|")) & {"Agent", "Task"}, {"Agent", "Task"})
        command = pre["hooks"][0]["command"]
        self.assertIn("pre-tool --role work --rules", command)
        spawn = json.dumps({"tool_name": "Agent", "tool_input": {"prompt": "x", "description": "x"}, "cwd": self.gig})
        done = subprocess.run(shlex.split(command), input=spawn, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, env=self.env)
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("model", done.stderr)
        payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": 'git commit -m "f1 run: #1 x"'},
                              "cwd": self.gig})
        done = subprocess.run(shlex.split(command), input=payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, env=self.env)
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("앞 단계", done.stderr)
        self.assertIn("stop --role work", settings["hooks"]["Stop"][0]["hooks"][0]["command"])
        # 띄울 때의 표지 — 긱 훅 줄 둘에 긱 작업 경로. 긱이 작업 경로 안에 git init 한 폴더로 cd 해도(cwd 의 꼭대기·가지가 바뀜) 막는다
        self.assertIn("--gig-worktree %s" % shlex.quote(self.gig), command)
        self.assertIn("--gig-worktree", settings["hooks"]["Stop"][0]["hooks"][0]["command"])
        inner = os.path.join(self.gig, "inner")
        os.makedirs(inner)
        subprocess.run(["git", "init", "-q", inner], check=True)
        payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": "git push"}, "cwd": inner})
        done = subprocess.run(shlex.split(command), input=payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, env=self.env)
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("push", done.stderr)

    def test_gig_subagent_roles(self):
        """긱을 띄울 때 규칙의 역할 표(subagents.roles)를 claude --agents 로 싣는다 — 이름·description·prompt·model. 지시 글은 역할
        이름으로 부르게 한다(리뷰어 reviewer, 시험 돌리기 runner)."""
        self.open_()
        with open(os.path.join(SRC, "rules", "coding-job.json"), encoding="utf-8") as f:
            roles = json.load(f)["subagents"]["roles"]
        want = dict((name, {"description": r["description"], "prompt": r["prompt"], "model": r["model"]})
                    for name, r in roles.items())
        with open(os.path.join(self.home, "fake-launch.log")) as f:
            argv = json.loads(f.readline())["argv"]
        self.assertEqual(json.loads(argv[argv.index("--agents") + 1]), want)
        self.assertEqual(want["reviewer"]["model"], "opus")
        self.assertEqual(want["runner"]["model"], "sonnet")

    def test_models_from_settings(self):
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "model": {
            "work": "sonnet", "review": "claude-opus-5-5"}, "verify": {"submit": ["true"], "confirm": ["true"]}}))
        self.open_()
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        self.js("review", "f1")
        with open(os.path.join(self.home, "fake-launch.log")) as f:
            runs = [json.loads(line)["argv"] for line in f.read().splitlines()]
        self.assertEqual([a[a.index("--model") + 1] for a in runs], ["sonnet", "claude-opus-5-5"])
        local = os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1")
        for role, model in (("work", "sonnet"), ("review", "claude-opus-5-5")):
            with open(os.path.join(local, role + "-settings.json")) as f:
                self.assertEqual(json.load(f)["model"], model)

    def test_size_picks_work_model(self):
        """open --size small 이면 작업 긱을 model.work_small 로 띄우고(실행 줄·긱 설정·흐름 기록), 리뷰 긱은 그대로. 칸이 없거나
        normal 이면 model.work(없으면 opus)."""
        local = os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1")
        self.open_()  # 칸 없음·크기 안 줌 → opus
        record = json.load(open(os.path.join(local, "record.json")))
        self.assertEqual((record["size"], record["model"]), ("normal", "opus"))
        self.js("abandon", "f1", "다시")
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "model": {"work_small": "sonnet"},
                                                          "verify": {"submit": ["true"], "confirm": ["true"]}}))
        self.gig = self.lead + "-gig-f2"
        self.js("open", "f2", "--requirements", self.req, "--lead", "l1")  # 칸이 있어도 normal 이면 model.work
        self.gig = self.lead + "-gig-f3"
        self.js("open", "f3", "--requirements", self.req, "--lead", "l1", "--size", "small")
        with open(os.path.join(self.home, "fake-launch.log")) as f:
            runs = [json.loads(line)["argv"] for line in f.read().splitlines()]
        self.assertEqual([a[a.index("--model") + 1] for a in runs], ["opus", "opus", "sonnet"])
        small = os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f3")
        with open(os.path.join(small, "work-settings.json")) as f:
            self.assertEqual(json.load(f)["model"], "sonnet")
        record = json.load(open(os.path.join(small, "record.json")))
        self.assertEqual((record["size"], record["model"], record["gigs"]["work"]["model"]), ("small", "sonnet", "sonnet"))
        bad = self.flow("open", "f4", "--requirements", self.req, "--lead", "l1", "--size", "big", ok=False)
        self.assertEqual(bad.returncode, 2)

    def test_fable_in_work_small_refused(self):
        for size in ("small", "normal"):
            with self.subTest(size=size):
                self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "model": {"work_small": "fable"},
                                                                  "verify": {"submit": [], "confirm": []}}))
                done = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", "--size", size, ok=False)
                self.assertEqual(done.returncode, 2)
                self.assertIn("model.work_small", done.stderr)
                self.assertIn("fable은 띄우지 않는다", done.stderr)
                self.assertFalse(os.path.exists(self.gig))

    def test_fable_refused_before_anything(self):
        for model in ("fable", "Claude-FABLE-5"):
            with self.subTest(model=model):
                self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "model": {"work": model},
                                                                  "verify": {"submit": [], "confirm": []}}))
                done = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", ok=False)
                self.assertEqual(done.returncode, 2)
                self.assertIn("fable은 띄우지 않는다", done.stderr)
                self.assertFalse(os.path.exists(self.gig))
                self.assertEqual(git(self.lead, "branch", "--list", "gig/*"), "")
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "model": {"review": "fable"},
                                                          "verify": {"submit": [], "confirm": []}}))
        self.open_()
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        done = self.flow("review", "f1", ok=False)
        self.assertIn("fable", done.stderr)
        self.assertEqual(git(self.gig, "log", "-1", "--format=%s"), "f1 plan: 설계")
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "model": {"review": ""},
                                                          "verify": {"submit": [], "confirm": []}}))
        self.assertIn("model", self.flow("review", "f1", ok=False).stderr)

    def test_same_flow_folder_on_lead_refused(self):
        self.write(self.lead, ".agents/coding-jobs/l1/f1/requirements.md", "x")
        git(self.lead, "add", "-A")
        git(self.lead, "commit", "-qm", "old")
        done = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", ok=False)
        self.assertIn("유일", done.stderr)

    def test_names(self):
        for name in ("f 1", "f/1", "-f"):
            self.assertEqual(self.flow("open", name, "--requirements", self.req, "--lead", "l1", ok=False).returncode, 2)
        self.assertEqual(self.flow("open", "f1", "--requirements", self.req, "--lead", "l 1", ok=False).returncode, 2)

    def test_token_passed_not_shown(self):
        self.env["CLAUDE_CODE_OAUTH_TOKEN"] = "sk-test-secret-999"
        done = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1")
        self.assertNotIn("sk-test-secret-999", done.stdout + done.stderr)
        local = os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1")
        for name in os.listdir(local):
            self.assertFalse(name.startswith(".gig-token"))
            self.assertNotIn("sk-test-secret-999", open(os.path.join(local, name), encoding="utf-8").read())
        self.assertTrue(json.loads(open(os.path.join(self.home, "fake-launch.log")).readline())["token"])


class PrepareTabTest(FlowCase):
    """탭을 열 수 있게 준비(터미널 프리셋의 prepare — orca 면 저장소 등록) — open 은 긱 브랜치·req 커밋을 만들기 전에 본다."""

    def preset(self, register_fails=False):
        path = os.path.join(self.tmp, "prepare-terminals.json")
        with open(os.path.join(TESTS, "fake-terminals.json")) as f:
            conf = json.load(f)
        register = ["sh", "-c", "exit 3" if register_fails else 'echo "$1" >> "$CLAUDE_CONFIG_DIR/registered"', "sh", "{root}"]
        conf["presets"]["fake"]["prepare"] = {
            "check": ["sh", "-c", 'grep -qxF "$1" "$CLAUDE_CONFIG_DIR/registered" 2>/dev/null', "sh", "{root}"],
            "register": [register], "notice": "Orca에 저장소를 등록했다({root}, 바깥 작업 경로 숨김)"}
        with open(path, "w") as f:
            json.dump(conf, f)
        self.env["CODING_TOOLS_GIG_TERMINALS_FILE"] = path

    def test_open_registers_and_tells(self):
        self.preset()
        got = self.open_()
        self.assertIn("Orca에 저장소를 등록했다(%s, 바깥 작업 경로 숨김)" % self.lead, got["notices"])
        with open(os.path.join(self.home, "registered")) as f:
            self.assertEqual(f.read().splitlines(), [self.lead])

    def test_failed_preparation_stops_before_the_gig_branch_and_req(self):
        self.preset(register_fails=True)
        done = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("탭을 열 수 있게 준비하지 못했다", done.stderr)
        self.assertFalse(os.path.exists(self.gig))
        self.assertEqual(git(self.lead, "branch", "--list", "gig/*"), "")


class OpenSafetyTest(FlowCase):
    """coding-job open 의 안전장치 — 꼭대기에서만, 리드 작업 경로가 깨끗할 때만, 리드 이름의 자리, 이미 있으면 거절."""

    def fake_lead(self, where, name="l1"):
        proc = subprocess.Popen([sys.executable, os.path.join(TESTS, "fake-claude"), "--name", name], cwd=where,
                                env=self.env)
        path = os.path.join(self.home, "sessions", "%d.json" % proc.pid)
        deadline = time.time() + 10
        while not os.path.exists(path) and time.time() < deadline:
            time.sleep(0.1)
        self.addCleanup(proc.wait)
        self.addCleanup(proc.terminate)
        return proc

    def test_not_from_top(self):
        sub = os.path.join(self.lead, "sub")
        os.makedirs(sub)
        done = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", cwd=sub, ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("꼭대기", done.stderr)
        self.assertFalse(os.path.exists(self.gig))

    def test_dirty_lead_refused_untracked_and_ignored_ok(self):
        self.write(self.lead, ".gitignore", "__pycache__/\nx\n")
        done = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("커밋 안 된", done.stderr)
        self.assertFalse(os.path.exists(self.gig))
        self.write(self.lead, ".gitignore", "__pycache__/\n")
        self.write(self.lead, "notes.txt", "손 메모\n")
        self.write(self.lead, "__pycache__/x.pyc", "x")
        got = self.open_()
        self.assertEqual(got["branch"], "gig/l1/f1")

    def test_lead_name_elsewhere_refused(self):
        other = os.path.join(self.tmp, "elsewhere")
        os.makedirs(other)
        self.fake_lead(other)
        done = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("다른 자리", done.stderr)
        self.assertFalse(os.path.exists(self.gig))

    def test_lead_name_here_confirmed_or_skipped(self):
        got = self.open_()
        self.assertIn("확인 못 함", got["lead_check"])
        self.fake_lead(self.lead)
        got = self.js("open", "f2", "--requirements", self.req, "--lead", "l1")
        self.assertTrue(got["lead_check"].startswith("확인함"), got["lead_check"])

    def test_existing_branch_or_worktree_refused(self):
        git(self.lead, "branch", "gig/l1/f1")
        done = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", ok=False)
        self.assertIn("브랜치가 이미 있다", done.stderr)
        git(self.lead, "branch", "-d", "gig/l1/f1")
        os.makedirs(self.gig)
        done = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", ok=False)
        self.assertIn("작업 경로가 이미 있다", done.stderr)

    def test_reopen_while_gig_did_nothing(self):
        """긱이 req 뒤에 아무것도 남기지 않았으면 같은 open 으로 이어 연다 — 떠 있는 옛 긱은 내리고 탭을 닫는다."""
        first = self.open_()
        got = self.open_()
        self.assertEqual(got["reopened"]["work_gig"], "ended")
        self.assertTrue(got["reopened"]["tab_closed"])
        self.assertNotEqual(got["handle"], first["handle"])
        self.assertEqual(git(self.gig, "log", "--format=%s"), "f1 req: 더하기 함수\ninit")
        for name in os.listdir(os.path.join(self.home, "sessions")):
            os.kill(int(name.split(".")[0]), 15)
        time.sleep(0.5)
        self.assertEqual(self.open_()["reopened"]["work_gig"], "absent")
        self.write(self.gig, "draft.txt", "x")
        done = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", ok=False)
        self.assertIn("커밋 안 된 변경", done.stderr)
        os.remove(os.path.join(self.gig, "draft.txt"))
        self.gig_commit("f1 plan: 반쯤")
        done = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("이미 연 흐름", done.stderr)

    def test_failed_launch_resumes_only_bare_req(self):
        broken = self.write(self.tmp, "broken.json", json.dumps({"default": "fake", "presets": {"fake": {
            "tool": "sh", "open": ["sh", "-c", "exit 3"], "handle": {"from": "stdout"}, "close": ["true"],
            "gone": None}}}))
        good = self.env["CODING_TOOLS_GIG_TERMINALS_FILE"]
        self.env["CODING_TOOLS_GIG_TERMINALS_FILE"] = broken
        done = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertEqual(git(self.gig, "log", "-1", "--format=%s"), "f1 req: 더하기 함수")
        self.env["CODING_TOOLS_GIG_TERMINALS_FILE"] = good
        got = self.open_()
        self.assertEqual(got["state"], "idle")

    def test_failed_launch_with_more_commits_refused(self):
        broken = self.write(self.tmp, "broken.json", json.dumps({"default": "fake", "presets": {"fake": {
            "tool": "sh", "open": ["sh", "-c", "exit 3"], "handle": {"from": "stdout"}, "close": ["true"],
            "gone": None}}}))
        good = self.env["CODING_TOOLS_GIG_TERMINALS_FILE"]
        self.env["CODING_TOOLS_GIG_TERMINALS_FILE"] = broken
        self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", ok=False)
        self.gig_commit("f1 plan: 손으로")
        self.env["CODING_TOOLS_GIG_TERMINALS_FILE"] = good
        done = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("이미 연 흐름", done.stderr)


class AccountTest(FlowCase):
    """긱의 계정은 마더 세션(이 명령을 부른 Claude 세션)을 따라간다 — 띄울 때 그 프로세스의 환경에서 토큰을 읽는다."""
    TOKEN_A = "sk-test-mother-aaa-111"
    TOKEN_B = "sk-test-mother-bbb-222"

    def mother(self, *argv, token=None, entry=None):
        path = os.path.join(self.tmp, "bin", "claude")
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write("#!%s\nimport os, subprocess, sys\nenv = dict(os.environ)\n"
                        "env.pop('CLAUDE_CODE_OAUTH_TOKEN', None)\n"
                        "sys.exit(subprocess.run(sys.argv[1:], env=env, cwd=os.getcwd()).returncode)\n" % sys.executable)
            os.chmod(path, 0o755)
        env = dict(self.env)
        if token:
            env["CLAUDE_CODE_OAUTH_TOKEN"] = token
        return subprocess.run([path, sys.executable, entry or ENTRY] + list(argv), cwd=self.lead, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, env=env,
                              input=None)

    def fp(self, token):
        import hashlib
        return hashlib.sha256(token.encode()).hexdigest()[:12]

    def record(self):
        with open(os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1", "record.json")) as f:
            return json.load(f)

    def record_of(self, flow):
        with open(os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", flow, "record.json")) as f:
            return json.load(f)

    def launches(self):
        with open(os.path.join(self.home, "fake-launch.log")) as f:
            return [json.loads(l) for l in f]

    def test_no_token_no_login_stops_before_anything(self):
        os.remove(os.path.join(self.home, ".credentials.json"))
        done = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("긱에 줄 계정이 없다", done.stderr)
        self.assertFalse(os.path.exists(self.gig))
        self.assertEqual(git(self.lead, "branch", "--list", "gig/*"), "")
        self.assertFalse(os.path.exists(os.path.join(self.home, "fake-launch.log")))

    def test_mother_token_then_reauth_same_session(self):
        done = self.mother("open", "f1", "--requirements", self.req, "--lead", "l1", token=self.TOKEN_A)
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        self.assertEqual((got["account"], got["fingerprint"]), ("mother-token", self.fp(self.TOKEN_A)))
        entry = self.record()["gigs"]["work"]
        sid = entry["session_id"]
        self.assertEqual((entry["fingerprint"], entry["account"]), (self.fp(self.TOKEN_A), "mother-token"))
        self.assertTrue(self.launches()[0]["token"])
        # 같은 토큰이면 조용하다
        quiet = self.mother("status", token=self.TOKEN_A)
        self.assertEqual(json.loads(quiet.stdout)["coding_jobs"][0]["stale_token"], [])
        self.assertNotIn("옛 토큰", "\n".join(json.loads(quiet.stdout).get("notices", [])) + quiet.stderr)
        # 마더 세션의 토큰이 바뀌면 status 가 알리고 리드 차례가 된다
        changed = self.mother("status", token=self.TOKEN_B)
        row = json.loads(changed.stdout)["coding_jobs"][0]
        self.assertEqual((row["stale_token"], row["turn"]), (["work"], "lead"))
        self.assertIn("coding-job reauth f1", row["action"])
        self.assertEqual(changed.stderr, "")
        self.assertIn("옛 토큰", "\n".join(json.loads(changed.stdout)["notices"]))
        studio = self.write(self.tmp, "studio.json", json.dumps({"coding-tools": {"guard": {"lead_stop": True}}}))
        self.env["STUDIO_SETTINGS"] = studio
        guard = os.path.join(SCRIPTS, "guard", "main.py")
        hook = subprocess.run([os.path.join(self.tmp, "bin", "claude"), sys.executable, guard, "lead-stop", "--rules",
                               os.path.join(SRC, "rules", "coding-job.json")], input=json.dumps({"cwd": self.lead}),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                              env=dict(self.env, CLAUDE_CODE_OAUTH_TOKEN=self.TOKEN_B), cwd=self.lead)
        self.assertEqual(hook.returncode, 2, hook.stderr)
        self.assertIn("coding-job reauth f1", hook.stderr)
        # 일하는 중이면 멈춤
        os.makedirs(os.path.join(self.home, "fake-status"))
        self.write(self.home, "fake-status/l1 gig f1", "busy")
        time.sleep(0.5)
        busy = self.mother("reauth", "f1", token=self.TOKEN_B)
        self.assertEqual(busy.returncode, 2)
        self.assertIn("일하는 중", busy.stderr)
        os.remove(os.path.join(self.home, "fake-status", "l1 gig f1"))
        time.sleep(0.5)
        # 쉬면 내리고 새 토큰으로 같은 대화를 이어 띄운다
        self.write(self.gig, "half.txt", "작업 중\n")
        done = self.mother("reauth", "f1", token=self.TOKEN_B)
        self.assertEqual(done.returncode, 0, done.stderr)
        out = json.loads(done.stdout)["gigs"][0]
        self.assertEqual((out["session_id"], out["resumed"], out["old_process"]), (sid, True, "ended"))
        self.assertEqual((out["fingerprint"], out["old_fingerprint"]), (self.fp(self.TOKEN_B), self.fp(self.TOKEN_A)))
        last = self.launches()[-1]
        self.assertEqual(last["argv"][last["argv"].index("--resume") + 1], sid)
        self.assertEqual(last["argv"][:7], self.launches()[0]["argv"][:7])
        self.assertIn("토큰을 갈아 끼워", last["argv"][-1])
        self.assertEqual(last["token_hash"], self.fp(self.TOKEN_B))
        self.assertEqual(self.record()["gigs"]["work"]["fingerprint"], self.fp(self.TOKEN_B))
        self.assertEqual(open(os.path.join(self.gig, "half.txt")).read(), "작업 중\n")
        self.assertEqual(json.loads(self.mother("status", token=self.TOKEN_B).stdout)["coding_jobs"][0]["stale_token"], [])
        # 일하는 중이어도 --now 면 바로 같은 대화로
        self.write(self.home, "fake-status/l1 gig f1", "busy")
        time.sleep(0.5)
        done = self.mother("reauth", "f1", "--now", token=self.TOKEN_A)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["gigs"][0]["session_id"], sid)
        for blob in [done.stdout, done.stderr, changed.stdout, changed.stderr, open(os.path.join(self.home, "fake-launch.log")).read()]:
            self.assertNotIn(self.TOKEN_A, blob)
            self.assertNotIn(self.TOKEN_B, blob)

    def set_busy(self, flow, on=True):
        path = os.path.join(self.home, "fake-status", "l1 gig %s" % flow)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if on:
            self.write(self.home, "fake-status/l1 gig %s" % flow, "busy")
        elif os.path.exists(path):
            os.remove(path)
        time.sleep(0.6)

    def no_token_in(self, *blobs):
        for blob in blobs + (open(os.path.join(self.home, "fake-launch.log")).read(),):
            self.assertNotIn(self.TOKEN_A, blob)
            self.assertNotIn(self.TOKEN_B, blob)

    def test_reauth_all_relaunches_only_gigs_off_the_lead_account(self):
        """reauth --all: 이 리드의 흐름 전부에서 stale_token 인 작업 긱만 — 일하는 중(한도 대기 화면도 그렇게 보인다)이어도
        기다리지 않고 같은 대화로 다시 띄운다. 어긋난 것이 없으면 조용히(종료 0)."""
        for flow in ("f1", "f2"):
            done = self.mother("open", flow, "--requirements", self.req, "--lead", "l1", token=self.TOKEN_A)
            self.assertEqual(done.returncode, 0, done.stderr)
        sids = {f: self.record_of(f)["gigs"]["work"]["session_id"] for f in ("f1", "f2")}
        self.set_busy("f2")
        quiet = self.mother("reauth", "--all", token=self.TOKEN_A)
        self.assertEqual(quiet.returncode, 0, quiet.stderr)
        self.assertEqual(json.loads(quiet.stdout)["gigs"], [])
        started = time.time()
        done = self.mother("reauth", "--all", token=self.TOKEN_B)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertLess(time.time() - started, 30)
        rows = json.loads(done.stdout)["gigs"]
        self.assertEqual([(r["flow"], r["role"], r["result"], r["session_id"]) for r in rows],
                         [("f1", "work", "relaunched", sids["f1"]), ("f2", "work", "relaunched", sids["f2"])])
        self.assertEqual([r["fingerprint"] for r in rows], [self.fp(self.TOKEN_B)] * 2)
        self.assertEqual([self.record_of(f)["gigs"]["work"]["fingerprint"] for f in ("f1", "f2")],
                         [self.fp(self.TOKEN_B)] * 2)
        again = self.mother("reauth", "--all", token=self.TOKEN_B)
        self.assertEqual(json.loads(again.stdout)["gigs"], [])
        self.assertEqual(self.flow("reauth", ok=False).returncode, 2)  # 이름도 --all 도 없으면
        self.assertEqual(self.flow("reauth", "f1", "--all", ok=False).returncode, 2)
        self.no_token_in(quiet.stdout, done.stdout, done.stderr, again.stdout)

    def test_reauth_all_skips_review_gig_and_unknown_old_gigs_and_goes_on_after_a_failure(self):
        for flow in ("f1", "f2", "f3"):
            self.mother("open", flow, "--requirements", self.req, "--lead", "l1", token=self.TOKEN_A)
        # f1: 리뷰 긱도 떠 있다 — 리뷰 긱은 대상이 아니다(그때마다 새로 뜬다)
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        self.assertEqual(self.mother("review", "f1", token=self.TOKEN_A).returncode, 0)
        review_pid = self.record_of("f1")["gigs"]["review"]["pid"]
        # f2: 지문 없는 옛 긱 — 모름, 어긋났다고 하지 않는다
        path = os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f2", "record.json")
        record = self.record_of("f2")
        del record["gigs"]["work"]["fingerprint"]
        with open(path, "w") as f:
            json.dump(record, f)
        # f3: 대화 기록이 없어 이을 수 없다 — 실패로 적고 나머지는 이어 간다
        os.remove(os.path.join(self.home, "projects", "fake", self.record_of("f3")["gigs"]["work"]["session_id"] + ".jsonl"))
        done = self.mother("reauth", "--all", token=self.TOKEN_B)
        self.assertEqual(done.returncode, 1, done.stderr)
        rows = json.loads(done.stdout)["gigs"]
        self.assertEqual([(r["flow"], r["role"], r["result"]) for r in rows],
                         [("f1", "work", "relaunched"), ("f3", "work", "failed")])
        self.assertIn("대화 기록", rows[1]["reason"])
        self.assertEqual(self.record_of("f1")["gigs"]["review"]["pid"], review_pid)
        self.assertIsNone(self.record_of("f2")["gigs"]["work"].get("fingerprint"))
        self.no_token_in(done.stdout, done.stderr)

    def test_pause_points_a_gig_off_the_lead_account_to_reauth_now(self):
        """계정이 어긋난 긱은 한도 대기 화면에서 일하는 중으로 보여 쉬지 않는다 — pause 는 기다리지 않고 reauth --now 를 가리킨다."""
        self.mother("open", "f1", "--requirements", self.req, "--lead", "l1", token=self.TOKEN_A)
        self.set_busy("f1")
        same = self.mother("pause", "f1", token=self.TOKEN_A)  # 어긋나지 않았으면 지금 그대로
        self.assertEqual(same.returncode, 2)
        self.assertIn("일하는 중", same.stderr)
        self.assertNotIn("reauth", same.stderr)
        for argv in (["pause", "f1"], ["pause", "f1", "--wait", "30"]):
            started = time.time()
            done = self.mother(*argv, token=self.TOKEN_B)
            self.assertEqual(done.returncode, 2, done.stdout)
            self.assertLess(time.time() - started, 20)
            self.assertIn("coding-job reauth f1 --now", done.stderr)
            out = json.loads(done.stdout)
            self.assertEqual((out["paused"], out["stale_token"]), (False, ["work"]))
            self.assertIn("coding-job reauth f1 --now", "\n".join(out["notices"]))
        self.assertNotIn("paused", self.record_of("f1"))
        self.no_token_in(done.stdout, done.stderr)

    def session_start(self, token, payload=None, cwd=None, raw=None):
        """플러그인 hooks.json 의 SessionStart 줄을 ${CLAUDE_PLUGIN_ROOT} 를 풀어 셸로 — 가짜 마더 세션(claude) 아래에서 부른다
        (훅 프로세스의 조상인 리드 Claude 에서 계정을 읽는지 본다). 마더는 자식 환경에서 토큰을 지운다."""
        with open(os.path.join(SRC, "hooks", "hooks.json"), encoding="utf-8") as f:
            entry = json.load(f)["hooks"]["SessionStart"][0]
        line = entry["hooks"][0]["command"]
        path = os.path.join(self.tmp, "bin", "claude")
        self.mother("status", token=token)  # 가짜 마더 실행 파일을 만들어 둔다
        env = dict(self.env, CLAUDE_PLUGIN_ROOT=PLUGIN_ROOT, CLAUDE_CODE_OAUTH_TOKEN=token)
        body = raw if raw is not None else json.dumps(dict({"hook_event_name": "SessionStart", "source": "resume",
                                                            "cwd": cwd or self.lead}, **(payload or {})))
        return subprocess.run([path, "sh", "-c", line], input=body, cwd=cwd or self.lead, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, env=env)

    def test_session_start_hook_relaunches_gigs_off_the_lead_account(self):
        """리드가 다시 뜨면(SessionStart startup·resume) 이 리드가 연 흐름 가운데 작업 긱의 계정이 리드(마더)와 어긋난 것을
        reauth --all 과 같은 길로 다시 띄우고, 세션에 한 줄을 넣는다(추가 맥락). 일하는 중이어도. 리드 훅 스위치와 상관없이 늘."""
        for flow in ("f1", "f2"):
            done = self.mother("open", flow, "--requirements", self.req, "--lead", "l1", token=self.TOKEN_A)
            self.assertEqual(done.returncode, 0, done.stderr)
        sids = {f: self.record_of(f)["gigs"]["work"]["session_id"] for f in ("f1", "f2")}
        self.set_busy("f2")
        quiet = self.session_start(self.TOKEN_A)
        self.assertEqual((quiet.returncode, quiet.stdout, quiet.stderr), (0, "", ""))
        count = len(self.launches())
        done = self.session_start(self.TOKEN_B, {"source": "startup"})
        self.assertEqual(done.returncode, 0, done.stderr)
        out = json.loads(done.stdout)["hookSpecificOutput"]
        self.assertEqual(out["hookEventName"], "SessionStart")
        self.assertEqual(out["additionalContext"],
                         "리드 계정이 바뀌어 긱 2개를 다시 띄웠다: f1, f2 — `coding-job status`로 차례를 본다")
        self.assertEqual(len(self.launches()), count + 2)
        self.assertEqual([self.record_of(f)["gigs"]["work"]["fingerprint"] for f in ("f1", "f2")],
                         [self.fp(self.TOKEN_B)] * 2)
        self.assertEqual([self.record_of(f)["gigs"]["work"]["session_id"] for f in ("f1", "f2")], [sids["f1"], sids["f2"]])
        again = self.session_start(self.TOKEN_B)
        self.assertEqual((again.returncode, again.stdout), (0, ""))
        self.no_token_in(quiet.stdout, quiet.stderr, done.stdout, done.stderr, again.stdout, again.stderr)

    def test_session_start_hook_is_quiet_where_it_has_nothing_to_do_and_never_blocks(self):
        self.assertEqual(self.session_start(self.TOKEN_B).stdout, "")  # 흐름이 없다
        self.mother("open", "f1", "--requirements", self.req, "--lead", "l1", token=self.TOKEN_A)
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        self.assertEqual(self.mother("review", "f1", token=self.TOKEN_A).returncode, 0)
        count = len(self.launches())
        outside = os.path.join(self.tmp, "outside")
        os.makedirs(outside)
        for kw in ({"cwd": self.gig}, {"cwd": outside}, {"raw": "{깨짐"}, {"raw": "[1]"},
                   {"payload": {"source": "clear"}}, {"payload": {"source": "compact"}}):
            with self.subTest(kw=kw):
                done = self.session_start(self.TOKEN_B, **kw)
                self.assertEqual((done.returncode, done.stdout), (0, ""), done.stderr)
        self.assertEqual(len(self.launches()), count)  # 아무것도 다시 띄우지 않았다
        review_pid = self.record_of("f1")["gigs"]["review"]["pid"]
        # 이을 수 없어도(대화 기록 없음) 세션 시작을 막지 않는다 — 까닭은 stderr 에만
        sid = self.record_of("f1")["gigs"]["work"]["session_id"]
        os.rename(os.path.join(self.home, "projects", "fake", sid + ".jsonl"), os.path.join(self.tmp, "kept.jsonl"))
        done = self.session_start(self.TOKEN_B)
        self.assertEqual((done.returncode, done.stdout), (0, ""))
        self.assertIn("대화 기록", done.stderr)
        os.rename(os.path.join(self.tmp, "kept.jsonl"), os.path.join(self.home, "projects", "fake", sid + ".jsonl"))
        done = self.session_start(self.TOKEN_B)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("긱 1개를 다시 띄웠다: f1", json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(self.record_of("f1")["gigs"]["review"]["pid"], review_pid)  # 리뷰 긱은 대상이 아니다
        self.no_token_in(done.stdout, done.stderr)

    def test_session_start_hook_heals_old_bridge_paths_of_open_flows(self):
        """리드가 다시 뜨면(SessionStart) 이 자리에서 연 흐름의 긱 설정·첫 지시에 박힌 옛 packages/ 경로를 새 자리로 고치고, 떠 있는
        긱은 옛 훅 줄을 쥐고 있으니 pause·resume 으로 다시 띄우라고 한 줄 알린다. 고칠 것이 없으면 조용하다."""
        self.mother("open", "f1", "--requirements", self.req, "--lead", "l1", token=self.TOKEN_A)
        local = os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1")
        plant_old_paths(local)
        count = len(self.launches())
        done = self.session_start(self.TOKEN_A)
        self.assertEqual(done.returncode, 0, done.stderr)
        assert_healed(self, local)
        line = json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("옛 경로", line)
        self.assertIn("f1", line)
        self.assertIn("coding-job pause f1", line)
        self.assertEqual(len(self.launches()), count)  # 계정은 그대로라 다시 띄우지 않는다
        again = self.session_start(self.TOKEN_A)
        self.assertEqual((again.returncode, again.stdout), (0, ""))

    def test_session_start_hook_line_and_sources(self):
        with open(os.path.join(SRC, "hooks", "hooks.json"), encoding="utf-8") as f:
            data = json.load(f)
        entry = data["hooks"]["SessionStart"]
        self.assertEqual(len(entry), 1)
        self.assertEqual(entry[0]["matcher"], "startup|resume")
        self.assertEqual(entry[0]["hooks"][0]["command"],
                         'python3 "${CLAUDE_PLUGIN_ROOT}/src/scripts/coding_job/main.py" lead-start')
        self.assertIn("SessionStart", data["description"])

    def test_reauth_needs_transcript(self):
        self.mother("open", "f1", "--requirements", self.req, "--lead", "l1", token=self.TOKEN_A)
        sid = self.record()["gigs"]["work"]["session_id"]
        os.remove(os.path.join(self.home, "projects", "fake", sid + ".jsonl"))
        done = self.mother("reauth", "f1", token=self.TOKEN_B)
        self.assertEqual(done.returncode, 2)
        self.assertIn("대화 기록", done.stderr)
        self.assertEqual(json.loads(self.flow("status").stdout)["coding_jobs"][0]["work"], "idle")


class SameNameTest(FlowCase):
    """흐름의 신원은 (리드, 이름)이다 — 바탕 이력에 든 다른 리드의 같은 이름 흐름, 같은 리드가 예전에 끝낸 같은 이름 흐름의
    커밋을 제 흐름의 것으로 보지 않는다(다른 리드가 끝낸 'rules-base req:' 를 제 req 로 여겨 open 이 트레이스백으로 죽음)."""

    def lead_flow(self, lead, steps=("req", "plan", "plan-review-ask", "plan-review", "test", "run", "review", "done",
                                     "check", "pass", "merge")):
        """리드 브랜치(main)에 lead 의 끝난 흐름 f1 커밋을 남긴다 — 다른 리드가 끝내 바탕에 합쳐진 꼴(같은 제목 꼴)."""
        folder = os.path.join(".agents", "coding-jobs", lead, "f1")
        for step in steps:
            if step == "req":
                self.write(self.lead, os.path.join(folder, "requirements.md"), REQ)
            elif step in ("plan", "plan-review", "review", "done"):
                self.write(self.lead, os.path.join(folder, step + ".md"), "%s\n" % step)
            git(self.lead, "add", "-A")
            git(self.lead, "commit", "-q", "--allow-empty", "-m", "f1 %s: %s 의 흐름" % (step, lead))

    def steps(self):
        return self.js("status")["coding_jobs"][0]["steps"]

    def test_other_lead_same_name_opens_and_runs_to_merge(self):
        """다른 리드(l2)의 끝난 f1 이 바탕에 있어도 l1 의 f1 은 열리고, req 는 제 것(제 기록 폴더)이며, status·단계·끝 확인·합치기가
        제 흐름만 본다. 단계 커밋은 고치기 전과 같은 꼴(손 커밋)이라 고치기 전에 연 흐름도 그대로 이어진다."""
        self.lead_flow("l2")
        got = self.open_()
        self.assertEqual(got["branch"], "gig/l1/f1")
        self.assertEqual(git(self.gig, "log", "-1", "--format=%s"), "f1 req: 더하기 함수")
        self.assertEqual(git(self.gig, "diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD"),
                         self.rec("requirements.md"))
        self.assertEqual(self.steps(), ["req"])
        self.assertEqual(self.js("status")["coding_jobs"][0]["last"], "req")
        self.assertIn("설계 — plan", self.flow("step", "plan", cwd=self.gig).stdout)
        self.assertIn("plan-review", self.flow("step", "test", cwd=self.gig, ok=False).stderr)
        self.flow("open", "f1", "--requirements", self.req, "--lead", "l1")  # 긱이 한 일이 없으면 이어 연다 — 그대로
        self.assertEqual(self.steps(), ["req"])
        # 나머지는 until_done 의 차례 그대로(open 은 이미 했으니 이어 연다)
        self.until_done()
        self.assertEqual(self.steps(), ["req", "plan", "plan-review-ask", "plan-review", "plan", "test #1", "run #1",
                                        "review", "done"])
        got = self.flow("inspect", cwd=self.gig)
        self.assertEqual(got.returncode, 0, got.stdout)
        self.js("check", "f1")
        self.js("pass", "f1")
        self.assertEqual(self.js("status")["coding_jobs"][0]["last"], "pass")
        done = self.js("merge", "f1")
        self.assertIn("fast-forward 합침", done["steps"])
        self.assertTrue(os.path.isfile(os.path.join(self.lead, ".agents", "coding-jobs", "l2", "f1", "requirements.md")))
        self.assertTrue(os.path.isfile(os.path.join(self.lead, ".agents", "coding-jobs", "l1", "f1", "retro.md")))

    def test_same_lead_finished_name_refused(self):
        """같은 리드가 예전에 끝낸 같은 이름 — 기록 폴더가 리드 브랜치에 있으면 덮이므로 멈추고 다른 이름을 쓰라고 알린다."""
        self.lead_flow("l1")
        done = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertNotIn("Traceback", done.stderr)
        self.assertIn("다른 이름", done.stderr)
        self.assertFalse(os.path.exists(self.gig))
        self.assertEqual(git(self.lead, "branch", "--list", "gig/*"), "")
        self.lead_flow("l2")
        self.assertEqual(self.js("open", "f2", "--requirements", self.req, "--lead", "l1")["branch"], "gig/l1/f2")

    def test_same_lead_old_name_after_record_removed(self):
        """같은 리드의 옛 흐름 기록 폴더를 리드 브랜치에서 지웠으면 같은 이름을 다시 쓸 수 있다 — 옛 커밋을 제 것으로 보지 않는다."""
        self.lead_flow("l1")
        git(self.lead, "rm", "-q", "-r", os.path.join(".agents", "coding-jobs", "l1", "f1"))
        git(self.lead, "commit", "-qm", "옛 기록 치움")
        self.open_()
        self.assertEqual(self.steps(), ["req"])
        self.assertEqual(git(self.gig, "log", "-1", "--format=%s"), "f1 req: 더하기 함수")

    def test_rebase_onto_other_lead_flow_keeps_chain(self):
        """긱이 도는 사이 다른 리드의 같은 이름 흐름이 바탕에 합쳐지고 리베이스로 해시가 바뀌어도 제 흐름 커밋을 다 찾는다."""
        self.open_()
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        self.lead_flow("l2")
        got = self.js("rebase", "f1")
        self.assertTrue(got["rebased"])
        self.assertEqual(self.steps(), ["req", "plan", "rebase"])
        self.assertEqual(self.js("status")["coding_jobs"][0]["last"], "plan")
        self.assertIn("plan-review", self.flow("step", "test", cwd=self.gig, ok=False).stderr)

    def test_failed_open_cleans_what_it_made(self):
        """open 이 req 커밋 전에 실패하면 이번에 만든 긱 작업 경로·브랜치만 치우고 보통 멈춤 꼴(트레이스백 아님)로 낸다."""
        hooks = git(self.lead, "rev-parse", "--git-path", "hooks")
        hook = self.write(self.lead if not os.path.isabs(hooks) else "/", os.path.join(hooks, "pre-commit").lstrip("/"),
                          "#!/bin/sh\nexit 1\n")
        os.chmod(hook, 0o755)
        done = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertNotIn("Traceback", done.stderr)
        self.assertIn("치웠다", done.stderr)
        self.assertFalse(os.path.exists(self.gig))
        self.assertEqual(git(self.lead, "branch", "--list", "gig/*"), "")
        os.remove(hook)
        self.assertEqual(self.open_()["branch"], "gig/l1/f1")

    def test_unexpected_error_in_open_is_a_stop(self):
        """기록 폴더 자리를 만들 수 없는 것 같은 뜻밖의 OS 오류도 트레이스백 없이 멈추고, 만든 것을 치운다."""
        self.write(self.lead, os.path.join(".agents", "coding-jobs", "l1"), "파일이라 폴더를 못 만든다\n")
        git(self.lead, "add", "-A")
        git(self.lead, "commit", "-qm", "막는 파일")
        done = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertNotIn("Traceback", done.stderr)
        self.assertIn("치웠다", done.stderr)
        self.assertFalse(os.path.exists(self.gig))
        self.assertEqual(git(self.lead, "branch", "--list", "gig/*"), "")

    def test_half_open_leftover_resumes(self):
        """옛 판의 open 이 req 커밋 전에 죽어 남긴 반쪽(긱 브랜치·작업 경로만, 바탕 뒤 커밋 없음·깨끗함)은 같은 open 으로 이어 연다."""
        self.lead_flow("l2")
        git(self.lead, "worktree", "add", "-q", "-b", "gig/l1/f1", self.gig, "HEAD")
        got = self.open_()
        self.assertEqual(got["branch"], "gig/l1/f1")
        self.assertEqual(git(self.gig, "log", "-1", "--format=%s"), "f1 req: 더하기 함수")
        self.assertEqual(self.steps(), ["req"])


class StepTest(FlowCase):
    def test_step_refusals_and_texts(self):
        self.open_()
        self.assertIn("설계 — plan", self.flow("step", "plan", cwd=self.gig).stdout)
        refused = self.flow("step", "test", cwd=self.gig, ok=False)
        self.assertEqual(refused.returncode, 2)
        self.assertIn("plan-review", refused.stderr)
        self.assertIn("리드 몫", self.flow("step", "check", cwd=self.gig, ok=False).stderr)
        self.assertEqual(self.flow("step", "plan", ok=False).returncode, 2)  # 리드 작업 경로

    def test_review_step_carries_fixed_prompts(self):
        self.until_done()
        text = self.flow("step", "review", cwd=self.gig).stdout
        for kind in ("behavior", "docs"):
            fixed = open(os.path.join(SCRIPTS, "review", "reviewers", kind + ".md"), encoding="utf-8").read()
            self.assertIn(fixed.rstrip("\n"), text)
        self.assertIn("reviewers/behavior.md", text)
        self.assertIn("model: opus", text)
        self.assertIn("model", self.flow("step", "plan", cwd=self.gig).stdout.split("(앞 단계")[0][-200:])


class ReviewResumeTest(FlowCase):
    def test_review_needs_plan_and_rest(self):
        self.open_()
        self.assertIn("plan 이 아니다", self.flow("review", "f1", ok=False).stderr)
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        os.makedirs(os.path.join(self.home, "fake-status"))
        self.write(self.home, "fake-status/l1 gig f1", "busy")
        time.sleep(0.6)
        self.assertIn("아직 일한다", self.flow("review", "f1", ok=False).stderr)
        os.remove(os.path.join(self.home, "fake-status", "l1 gig f1"))
        time.sleep(0.6)
        got = self.js("review", "f1")
        self.assertEqual(got["gig"], "l1 gig f1 review")
        last = git(self.gig, "log", "-1", "--format=%s")
        self.assertEqual(last, "f1 plan-review-ask: 설계 검토를 리뷰 긱에 맡김")
        self.assertEqual(git(self.gig, "diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD"), "")
        self.assertIn("이미 돈다", self.flow("review", "f1", ok=False).stderr)
        self.assertIn("아직 없다", self.flow("resume", "f1", ok=False).stderr)
        self.gig_commit("f1 plan-review: 통과", {self.rec("plan-review.md"): "## 지적\n\n- 없음\n"})
        got = self.js("resume", "f1")
        self.assertEqual((got["review_gig"], got["send_to"], got["sent"]), ("ended", "l1 gig f1", True))
        self.assertTrue(got["text"].startswith("[l1 → l1 gig f1] 설계 검토 끝"))
        self.assertIn("다시 보내지 않는다", got["how"])
        # coding-job 이 긱의 받은 편지함 소켓에 직접 썼다(리드가 다시 보내지 않는다)
        with open(os.path.join(self.home, "fake-inbox", "l1 gig f1.log"), encoding="utf-8") as f:
            line = json.loads(f.read().splitlines()[-1])
        self.assertEqual((line["type"], line["from"]), ("user", "l1"))
        self.assertEqual(line["message"]["content"], got["text"])
        status = self.js("status")["coding_jobs"][0]
        self.assertEqual((status["last"], status["review"], status["turn"]), ("plan-review", "absent", "lead"))


    def test_review_refuses_a_dirty_gig_worktree(self):
        """작업 긱이 추적 안 된 파일·커밋 안 된 변경을 남긴 채 쉬면 review 는 열지 않는다(check 와 같은 판정 한 벌) — 리뷰 긱의 커밋
        훅이 그 파일 때문에 막혀 교착하던 일. 다시 여는 길(plan-review-ask 뒤)도 같다."""
        self.open_()
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        self.write(self.gig, self.rec("reviewers/behavior.md"), "남김\n")
        done = self.flow("review", "f1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("작업 긱에게 커밋(또는 치움)을 시켜라", done.stderr)
        self.assertIn("reviewers/behavior.md", done.stderr)
        self.assertEqual(git(self.gig, "log", "-1", "--format=%s"), "f1 plan: 설계")  # plan-review-ask 도 남기지 않았다
        os.remove(os.path.join(self.gig, self.rec("reviewers/behavior.md")))
        self.js("review", "f1")
        self.js("pause", "f1", "--wait", "20")
        self.write(self.gig, "calc.py", "x = 1\n")  # 리뷰 긱을 다시 여는 길에서도 같은 판정
        self.assertIn("작업 긱에게 커밋(또는 치움)을 시켜라", self.flow("review", "f1", ok=False).stderr)


class OutsideTest(FlowCase):
    """설계에 꼭 있는 절 '## 범위 밖에 필요한 변경' — 긱의 설계 지시·틀·리뷰 긱 지시가 이 절을 알리고, 리드가 설계를 처음 보는
    명령(review)의 notices 와 status 가 그 내용을 올린다. 이 절이 생기기 전에 설계를 낸 흐름은 끝까지 그대로 간다."""

    def planned(self, outside):
        self.open_()
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text(outside=outside)})

    def outside_notes(self, got):
        return [n for n in got["notices"] if (OUTSIDE in n or "범위 밖 변경" in n) and not n.startswith("coding-tools 판")]  # 판 알림은 빼고 본다

    def test_plan_step_and_template_ask_for_section(self):
        self.open_()
        text = self.flow("step", "plan", cwd=self.gig).stdout
        for word in ("## %s" % OUTSIDE, "리드가 준 요구사항의 범위", "직접 고치지 않는다", "무엇을", "누가", "없음"):
            self.assertIn(word, text)
        with open(os.path.join(PACKAGE_DIR, "templates", "plan.md"), encoding="utf-8") as f:
            self.assertIn("## %s" % OUTSIDE, f.read())
        self.assertIn(OUTSIDE, self.flow("step", "plan", cwd=self.gig).stdout.split("## 마치는 조건")[1])

    def test_review_gig_told_to_check_section(self):
        self.planned("- 없음")
        self.js("review", "f1")
        with open(os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1", "review-brief.md"),
                  encoding="utf-8") as f:
            brief = f.read()
        self.assertIn(OUTSIDE, brief)
        self.assertIn("'없음'", brief)

    def test_lines_go_to_review_notices_with_rebase(self):
        lines = ["- 저장소 꼭대기 빌드 목록에 새 모듈 한 줄 · 새 모듈을 빌드에 넣으려고 · 리드",
                 "- 공용 env 표에 새 열쇠 · 새 설정 · 윗선"]
        self.planned("\n".join(lines))
        got = self.outside_notes(self.js("review", "f1"))
        self.assertEqual(len(got), 1, got)
        for word in lines + ["구현 전에", "coding-job rebase f1", "넣을 사람"]:
            self.assertIn(word, got[0])
        row = self.js("status")["coding_jobs"][0]
        self.assertEqual(row["outside"], {"state": "있음", "lines": 2})

    def test_none_is_one_quiet_line(self):
        self.planned("- 없음")
        got = self.outside_notes(self.js("review", "f1"))
        self.assertEqual(got, ["범위 밖 변경: 없음(plan.md '## %s')" % OUTSIDE])
        self.assertEqual(self.js("status")["coding_jobs"][0]["outside"], {"state": "없음", "lines": 0})

    def test_status_before_plan(self):
        self.open_()
        self.assertEqual(self.js("status")["coding_jobs"][0]["outside"], {"state": "설계 없음", "lines": 0})

    def test_resume_text_tells_section_on_resubmit(self):
        self.planned(None)
        self.js("review", "f1")
        self.gig_commit("f1 plan-review: 통과", {self.rec("plan-review.md"): "## 지적\n\n- 없음\n"})
        text = self.js("resume", "f1")["text"]
        self.assertIn(OUTSIDE, text)
        self.assertIn("step test", text)
        test = self.flow("step", "test", cwd=self.gig).stdout
        self.assertIn(OUTSIDE, test)

    def test_old_plan_without_section_runs_to_merge(self):
        """이 기능 전에 plan 을 낸 흐름(절 없음) — review 는 알리기만, 끝 확인은 경고만, check·pass·merge 까지 그대로 간다."""
        self.until_done(outside=None)
        got = self.outside_notes(self.reviewed)
        self.assertEqual(len(got), 1, self.reviewed["notices"])
        self.assertIn("절이 없다", got[0])
        self.assertEqual(self.js("status")["coding_jobs"][0]["outside"], {"state": "절 없음", "lines": 0})
        seen = self.flow("inspect", cwd=self.gig)
        self.assertEqual(seen.returncode, 0, seen.stdout)
        self.assertTrue(any(OUTSIDE in w for w in json.loads(seen.stdout)["warnings"]))
        self.js("check", "f1")
        self.js("pass", "f1")
        merged = self.js("merge", "f1")
        self.assertIn("fast-forward 합침", merged["steps"])
        self.assertEqual(git(self.lead, "log", "-1", "--format=%s"), "f1 merge: main 에 합침")

    def test_new_plan_merges_without_warning(self):
        self.until_done()
        seen = self.flow("inspect", cwd=self.gig)
        self.assertEqual(json.loads(seen.stdout)["warnings"], [])


class PlanNotesTest(FlowCase):
    """설정 plan.notes — 저장소 꼭대기 기준 상대 경로의 글 파일 하나. 리드 작업 경로의 것을 읽어 긱의 설계 지시(step plan) 뒤와
    리뷰 긱 지시 뒤에 그대로 붙인다. 없음·저장소 밖·너무 김은 흐름을 멈추지 않고 알리기만 한다."""

    NOTES = "이 저장소는 모듈마다 빌드 목록이 꼭대기에 있다 — 새 모듈이면 범위 밖 절에 적는다.\n"

    def conf(self, notes):
        with open(self.settings, "w", encoding="utf-8") as f:
            json.dump({"terminal": "fake", "verify": {"submit": ["true"], "confirm": ["true"]},
                       "plan": {"notes": notes}}, f)

    def review_brief(self):
        with open(os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1", "review-brief.md"),
                  encoding="utf-8") as f:
            return f.read()

    def notes_notices(self, got):
        return [n for n in got["notices"] if "plan.notes" in n and not n.startswith("coding-tools 판")]  # 판 알림은 빼고 본다

    def test_notes_on_both_briefs_from_lead_worktree(self):
        self.conf("docs/plan-notes.md")
        self.write(self.lead, "docs/plan-notes.md", self.NOTES)
        got = self.open_()
        self.assertEqual(self.notes_notices(got), [])
        self.write(self.gig, "docs/plan-notes.md", "긱이 고친 안내\n")  # 긱 작업 경로의 사본은 읽지 않는다
        text = self.flow("step", "plan", cwd=self.gig).stdout
        self.assertIn("프로젝트가 준 설계 안내", text)
        self.assertIn(self.NOTES.strip(), text)
        self.assertNotIn("긱이 고친 안내", text)
        self.assertLess(text.index("## 마치는 조건"), text.index("프로젝트가 준 설계 안내"))
        os.remove(os.path.join(self.gig, "docs", "plan-notes.md"))
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        reviewed = self.js("review", "f1")
        self.assertEqual(self.notes_notices(reviewed), [])
        brief = self.review_brief()
        self.assertIn("프로젝트가 준 설계 안내", brief)
        self.assertIn(self.NOTES.strip(), brief)

    def test_off_by_default(self):
        self.open_()
        self.assertNotIn("프로젝트가 준 설계 안내", self.flow("step", "plan", cwd=self.gig).stdout)
        with open(os.path.join(SRC, "presets", "settings.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["plan"], {"notes": ""})

    def test_missing_file_notices_only(self):
        self.conf("docs/nope.md")
        got = self.open_()
        notes = self.notes_notices(got)
        self.assertEqual(len(notes), 1, got["notices"])
        self.assertIn("없다", notes[0])
        text = self.flow("step", "plan", cwd=self.gig).stdout
        self.assertNotIn("## 프로젝트가 준 설계 안내", text)
        self.assertIn("plan.notes", text)
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        reviewed = self.js("review", "f1")
        self.assertEqual(len(self.notes_notices(reviewed)), 1, reviewed["notices"])
        self.assertNotIn("## 프로젝트가 준 설계 안내", self.review_brief())

    def notes_of(self, lead="l1"):
        code = ("import json, sys; from coding_job.libs import place, design\n"
                "conf = place.settings(sys.argv[1], sys.argv[2])\n"
                "print(json.dumps(design.notes(sys.argv[1], conf)))\n")
        done = subprocess.run([sys.executable, "-c", code, self.lead, lead], cwd=SCRIPTS, env=self.env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_outside_repo_notices_only(self):
        outside = self.write(self.tmp, "outside.md", "밖의 글\n")
        os.symlink(outside, os.path.join(self.lead, "link.md"))
        os.makedirs(os.path.join(self.lead, "adir"))
        for bad, word in (("../outside.md", "저장소 밖"), (outside, "저장소 밖"), ("link.md", "저장소 밖"),
                          ("adir", "파일이 아니다"), (["x"], "글")):
            self.conf(bad)
            got = self.notes_of()
            self.assertIsNone(got["text"], bad)
            self.assertEqual(len(got["problems"]), 1, bad)
            self.assertIn(word, got["problems"][0], bad)
        self.conf("../outside.md")
        notes = self.notes_notices(self.open_())
        self.assertEqual(len(notes), 1)
        self.assertIn("저장소 밖", notes[0])
        text = self.flow("step", "plan", cwd=self.gig).stdout
        self.assertNotIn("밖의 글", text)
        self.assertNotIn("## 프로젝트가 준 설계 안내", text)

    def test_long_file_cut_and_noticed(self):
        self.conf("notes.md")
        self.write(self.lead, "notes.md", "가" * 2000 + "끝표지")  # 6000바이트 + — 8KB 안
        self.assertEqual(self.notes_notices(self.open_()), [])
        self.write(self.lead, "notes.md", "앞" * 2730 + "나" * 100 + "끝표지")  # 8KB 넘음
        text = self.flow("step", "plan", cwd=self.gig).stdout
        self.assertIn("앞" * 2730, text)
        self.assertNotIn("끝표지", text)
        self.assertIn("8192", text)
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        notes = self.notes_notices(self.js("review", "f1"))
        self.assertEqual(len(notes), 1)
        self.assertIn("잘라", notes[0])
        self.assertNotIn("끝표지", self.review_brief())

    def test_lead_files_read_per_lead(self):
        self.env.pop("CODING_TOOLS_CODING_JOB_SETTINGS")
        base = os.path.join(self.lead, ".agents", "coding-jobs")
        self.write(base, "l1/settings.json", json.dumps({"plan": {"notes": "n1.md"}}))
        self.write(base, "l2/settings.json", json.dumps({"plan": {"notes": "n2.md"}}))
        self.write(base, "settings.json", json.dumps({"plan": {"notes": "shared.md"}}))
        for name in ("n1", "n2", "shared"):
            self.write(self.lead, name + ".md", "안내 %s\n" % name)
        for lead, want in (("l1", "안내 n1"), ("l2", "안내 n2"), ("l3", "안내 shared")):
            got = self.notes_of(lead)
            self.assertEqual((got["text"].strip(), got["problems"]), (want, []), lead)


class EndTest(FlowCase):
    def test_full_flow_merge_and_cleanup(self):
        self.until_done()
        got = self.flow("inspect", cwd=self.gig)
        self.assertEqual(got.returncode, 0, got.stdout)
        self.assertEqual(len(json.loads(got.stdout)["checks"]), 6)
        self.assertEqual(self.js("status")["coding_jobs"][0]["action"], "coding-job check f1 — 검증을 맡긴다")
        self.js("check", "f1")
        self.js("pass", "f1")
        for step in ("plan-review-ask", "check", "pass"):
            sha = git(self.gig, "log", "--format=%H", "--grep", "^f1 %s:" % step, "-1")
            self.assertEqual(git(self.gig, "diff-tree", "--no-commit-id", "--name-only", "-r", sha), "", step)
        self.write(self.lead, "lead.txt", "x")  # 리드가 앞서 간다(다른 파일) — 리베이스로 코드 트리가 바뀐다
        git(self.lead, "add", "-A")
        git(self.lead, "commit", "-qm", "lead")
        done = self.flow("merge", "f1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("리베이스로 코드 트리가 바뀌어 pass 가 무효", done.stderr)
        self.js("check", "f1")
        self.js("pass", "f1")
        got = self.js("merge", "f1")
        self.assertIn("fast-forward 합침", got["steps"])
        self.assertEqual(git(self.lead, "log", "-1", "--format=%s"), "f1 merge: main 에 합침")
        self.assertFalse(os.path.exists(self.gig))
        self.assertEqual(git(self.lead, "branch", "--list", "gig/*"), "")
        self.assertNotIn(self.gig, json.load(open(os.path.join(self.home, ".claude.json")))["projects"])
        self.assertFalse(os.path.exists(os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1")))
        self.assertEqual(os.listdir(os.path.join(self.home, "sessions")), [])
        self.assertIn("closed fake-", open(os.path.join(self.home, "fake-closed.log")).read())
        self.assertTrue(os.path.isfile(os.path.join(self.lead, ".agents", "coding-jobs", "l1", "f1", "retro.md")))

    def test_turn_points_to_check_once_the_rebase_voids_pass(self):
        """merge 안의 리베이스로 코드 트리가 바뀌어 pass 가 무효가 되면 차례 판정(status·guard turns·지켜보기·리드 턴 끝 훅이 같이
        쓰는 것)이 merge 가 아니라 check 를 가리킨다. 코드 트리가 그대로면 merge 그대로."""
        self.until_done()
        self.js("check", "f1")
        self.js("pass", "f1")
        merge = "coding-job merge f1 — 합친다"
        stale = "바탕이 바뀌어 pass 가 무효다 — coding-job check f1 부터"
        self.assertEqual(self.js("status")["coding_jobs"][0]["action"], merge)
        self.write(self.lead, "lead.txt", "x")
        git(self.lead, "add", "-A")
        git(self.lead, "commit", "-qm", "lead")
        self.assertEqual(self.flow("merge", "f1", ok=False).returncode, 2)  # 안에서 리베이스 — pass 무효로 멈춤
        row = self.js("status")["coding_jobs"][0]
        self.assertEqual((row["last"], row["turn"], row["action"]), ("pass", "lead", stale))
        guard = os.path.join(SCRIPTS, "guard", "main.py")
        turns = json.loads(subprocess.run([sys.executable, guard, "turns", "--rules", os.path.join(SRC, "rules", "coding-job.json"),
                                           "--worktree", self.lead], stdout=subprocess.PIPE, universal_newlines=True,
                                          env=self.env).stdout)["coding_jobs"][0]
        self.assertEqual(turns["action"], stale)
        self.js("check", "f1")
        self.js("pass", "f1")
        self.assertEqual(self.js("status")["coding_jobs"][0]["action"], merge)

    def test_inspect_after_merge_says_so(self):
        self.until_done()
        self.js("check", "f1")
        self.js("pass", "f1")
        self.js("merge", "f1")
        done = self.flow("inspect", "f1", "--lead", "l1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("이미 합쳐", done.stderr)

    def test_pass_invalid_on_code_change_valid_on_record_change(self):
        self.until_done()
        self.js("check", "f1")
        self.js("pass", "f1")
        self.gig_commit("f1 done: 회고 더함", {self.rec("retro.md"): "## 요구 대조\n\n- R1 → calc.py 와 시험\n"})
        got = self.js("merge", "f1")
        self.assertIn("pass 유효", got["steps"])

    def test_pass_invalid_after_code_change(self):
        self.until_done()
        self.js("check", "f1")
        self.js("pass", "f1")
        self.gig_commit("f1 fix: 코드", {"calc.py": "def add(a, b):\n    return b + a\n"})
        self.gig_commit("f1 done: 다시")
        done = self.flow("merge", "f1", ok=False)
        self.assertIn("pass 가 무효", done.stderr)
        self.assertTrue(os.path.isdir(self.gig))

    def test_pass_refused_when_code_changed_after_check(self):
        self.until_done()
        self.js("check", "f1")
        self.gig_commit("f1 fix: 코드", {"calc.py": "x\n"})
        self.assertIn("check 뒤 코드 트리가 바뀌었다", self.flow("pass", "f1", ok=False).stderr)

    def test_empty_confirm_stops_pass(self):
        """확인 명령(verify.confirm)이 비면 --note 만으로는 pass 가 안 남는다(새 시험은 파일 끝의 VerifyTest)."""
        self.write(self.tmp, "settings.json", json.dumps({"verify": {"submit": [], "confirm": []}}))
        self.until_done()
        self.assertIn("맡기는 명령 없음", self.js("check", "f1")["note"])
        done = self.flow("pass", "f1", "--note", "손으로 돌림 — 통과", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("verify.confirm", done.stderr)

    def test_confirm_failure_stops(self):
        self.write(self.tmp, "settings.json", json.dumps({"verify": {"submit": ["true"], "confirm": ["false"]}}))
        self.until_done()
        self.js("check", "f1")
        self.assertIn("통과 기록이 아직 없다", self.flow("pass", "f1", ok=False).stderr)

    def test_verify_gets_tree_and_commit(self):
        out = os.path.join(self.tmp, "verify.txt")
        self.write(self.tmp, "settings.json", json.dumps({"verify": {
            "submit": ["sh", "-c", 'echo "$1 $CODING_TOOLS_CODING_JOB_TREE $CODING_TOOLS_CODING_JOB_COMMIT $CODING_TOOLS_CODING_JOB_NAME $TOOLS_CODING_JOB_TREE $TOOLS_CODING_JOB_NAME" > %s' % out, "sh", "{tree}"],
            "confirm": ["true"]}}))
        self.until_done()
        got = self.js("check", "f1")
        words = open(out).read().split()
        self.assertEqual(words[0], got["tree"])
        self.assertEqual(words[1], got["tree"])
        self.assertEqual(words[3], "f1")
        # 옛 이름(TOOLS_CODING_JOB_* — tools → coding-tools 앞)은 0.9.0 한 판만 함께 넘겼다, 이제 넘기지 않는다
        self.assertEqual(len(words), 4, words)

    def test_unhandled_finding_fails_inspect_and_merge(self):
        self.until_done()
        self.gig_commit("f1 fix: 지적 더함", {self.rec("review.md"): "## 지적\n\n- B1 · 꼭 · 버그\n\n## 처리\n\n- 없음\n"})
        self.gig_commit("f1 done: 다시")
        got = self.flow("inspect", "f1", ok=False)
        self.assertEqual(got.returncode, 1)
        check4 = [c for c in json.loads(got.stdout)["checks"] if c["n"] == 4][0]
        self.assertIn("코드 검토: 처리가 없는 지적 B1", check4["problems"])
        self.js("check", "f1")
        self.js("pass", "f1")
        self.assertIn("끝 확인이 통과하지 않았다", self.flow("merge", "f1", ok=False).stderr)

    def test_fixed_needs_commit_hash(self):
        self.until_done()
        self.gig_commit("f1 fix: 처리", {self.rec("review.md"): "## 지적\n\n- B1 · 꼭 · 버그\n\n## 처리\n\n- B1 · 고침 · 고쳤다\n"})
        self.gig_commit("f1 done: 다시")
        got = json.loads(self.flow("inspect", "f1", ok=False).stdout)
        self.assertTrue(any("커밋 해시" in p for c in got["checks"] for p in c["problems"]))

    def lead_moves(self, rel="lead.txt"):
        self.write(self.lead, rel, "x")
        git(self.lead, "add", "-A")
        git(self.lead, "commit", "-qm", "lead")

    def test_merge_without_pass_does_not_rebase(self):
        """합칠 조건(pass 등)이 빠지면 리베이스 전에 멈춘다 — 긱 브랜치 이력이 그대로."""
        self.until_done()
        self.js("check", "f1")
        before = git(self.gig, "rev-parse", "HEAD")
        self.lead_moves()
        done = self.flow("merge", "f1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("pass", done.stderr)
        self.assertEqual(git(self.gig, "rev-parse", "HEAD"), before)

    def test_merge_without_done_does_not_rebase(self):
        self.open_()
        before = git(self.gig, "rev-parse", "HEAD")
        self.lead_moves()
        done = self.flow("merge", "f1", ok=False)
        self.assertIn("done", done.stderr)
        self.assertEqual(git(self.gig, "rev-parse", "HEAD"), before)

    def test_merge_already_on_top_skips_rebase(self):
        self.until_done()
        self.js("check", "f1")
        self.js("pass", "f1")
        got = self.js("merge", "f1")
        self.assertIn("리베이스(할 것 없음)", got["steps"])

    def test_rebase_leftovers_noticed(self):
        """바탕이 바뀌며 사라진 추적 폴더에 무시된 산출물만 남으면 알린다(pass 무효로 멈출 때도)."""
        self.write(self.lead, "mod/a.py", "x\n")
        git(self.lead, "add", "-A")
        git(self.lead, "commit", "-qm", "mod")
        self.until_done()
        self.js("check", "f1")
        self.js("pass", "f1")
        self.write(self.gig, "mod/__pycache__/a.pyc", "o")
        git(self.lead, "rm", "-rq", "mod")
        git(self.lead, "commit", "-qm", "drop mod")
        done = self.flow("merge", "f1", ok=False)
        self.assertIn("pass 가 무효", done.stderr)
        self.assertIn("옛 바탕의 산출물이 남았다", done.stderr)
        self.assertIn("mod", done.stderr)
        self.assertTrue(os.path.isfile(os.path.join(self.gig, "mod", "__pycache__", "a.pyc")))

    def test_rebase_conflict_rolls_back(self):
        self.until_done()
        self.js("check", "f1")
        self.js("pass", "f1")
        before = git(self.gig, "rev-parse", "HEAD")
        self.write(self.lead, "calc.py", "lead version\n")
        git(self.lead, "add", "-A")
        git(self.lead, "commit", "-qm", "lead calc")
        done = self.flow("merge", "f1", ok=False)  # 부딪히면 되돌리지 않고 긱에게 넘긴다(RebaseTest)
        self.assertEqual(done.returncode, 2)
        got = json.loads(done.stdout)
        self.assertEqual((got["files"], got["gig_head"], got["lead_head"]),
                         (["calc.py"], before, git(self.lead, "rev-parse", "HEAD")))
        self.assertTrue(os.path.isdir(self.gig))
        self.assertIn("gig/l1/f1", git(self.lead, "branch", "--list", "gig/*"))


class VerifyExcludeTest(FlowCase):
    """흐름 설정 verify.exclude — 코드 트리(pass 유효·차례 판정·검증 기록 열쇠)에서 기록 뿌리에 더해 뺄 경로. 열 때 record 에 박고,
    칸이 없는 옛 record 는 옛 정의(기록 뿌리만)."""
    TASK = ".agents/tasks/l1/1-x/history.md"

    def conf(self, exclude):
        # reuse_never ["*"] — 리베이스 뒤 앞 통과 재사용(ReuseTest)을 끄고 코드 트리 정의만 본다
        verify = {"submit": ["true"], "confirm": ["true"], "reuse_never": ["*"]}
        if exclude is not None:
            verify["exclude"] = exclude
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "verify": verify}))

    def lead_commit(self, files):
        for rel, text in files.items():
            self.write(self.lead, rel, text)
        git(self.lead, "add", "-A")
        git(self.lead, "commit", "-qm", "lead")

    def record_file(self):
        return os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1", "record.json")

    def checks(self):
        return [l for l in git(self.lead, "log", "--format=%s").splitlines() if l.startswith("f1 check:")]

    def test_open_records_the_paths(self):
        self.conf([".agents/tasks/", "docs//notes"])
        self.open_()
        with open(self.record_file()) as f:
            self.assertEqual(json.load(f)["exclude"], [".agents/tasks", "docs/notes"])

    def test_lead_task_commit_keeps_pass_through_rebase(self):
        self.conf([".agents/tasks"])
        self.until_done()
        self.js("check", "f1")
        self.js("pass", "f1")
        self.lead_commit({self.TASK: "옮김\n", ".agents/tasks/l1/1-x/task.json": "{}\n"})
        got = self.js("merge", "f1")
        self.assertIn("pass 유효", got["steps"])
        self.assertIn("fast-forward 합침", got["steps"])
        self.assertEqual(len(self.checks()), 1)

    def test_lead_code_commit_still_voids_pass(self):
        self.conf([".agents/tasks"])
        self.until_done()
        self.js("check", "f1")
        self.js("pass", "f1")
        self.lead_commit({self.TASK: "옮김\n", "lead.txt": "x"})
        done = self.flow("merge", "f1", ok=False)
        self.assertIn("리베이스로 코드 트리가 바뀌어 pass 가 무효", done.stderr)

    def test_many_paths(self):
        self.conf([".agents/tasks", "notes"])
        self.until_done()
        self.js("check", "f1")
        self.js("pass", "f1")
        self.lead_commit({self.TASK: "옮김\n", "notes/a.md": "메모\n"})
        self.assertIn("pass 유효", self.js("merge", "f1")["steps"])

    def guard_action(self):
        guard = os.path.join(SCRIPTS, "guard", "main.py")
        done = subprocess.run([sys.executable, guard, "turns", "--rules", os.path.join(SRC, "rules", "coding-job.json"),
                               "--worktree", self.lead], stdout=subprocess.PIPE, universal_newlines=True, env=self.env)
        return json.loads(done.stdout)["coding_jobs"][0]["action"]

    def turns_after_task_commit(self, exclude, want):
        self.conf(exclude)
        self.until_done()
        self.js("check", "f1")
        self.js("pass", "f1")
        self.lead_commit({self.TASK: "옮김\n"})
        self.js("rebase", "f1")  # 리드가 긱 브랜치를 미리 올린다 — 마지막 단계는 pass 그대로, 머리의 트리가 바뀐다
        self.assertEqual(self.js("status")["coding_jobs"][0]["action"], want)
        self.assertEqual(self.guard_action(), want)

    def test_turns_point_to_merge_when_only_excluded_paths_moved(self):
        """pass 뒤 리베이스로 뺄 경로만 바뀌면 차례 판정(status·guard turns)은 merge 그대로."""
        self.turns_after_task_commit([".agents/tasks"], "coding-job merge f1 — 합친다")

    def test_turns_point_to_check_without_the_field(self):
        """대조 — 칸이 없으면 같은 커밋이 pass 를 무효로 한다(check 차례)."""
        self.turns_after_task_commit(None, "바탕이 바뀌어 pass 가 무효다 — coding-job check f1 부터")

    def test_old_record_without_the_field_keeps_the_old_definition(self):
        self.conf([".agents/tasks"])
        self.until_done()
        with open(self.record_file()) as f:
            record = json.load(f)
        record.pop("exclude")  # 판 올림 전에 연 흐름
        with open(self.record_file(), "w") as f:
            json.dump(record, f)
        self.js("check", "f1")
        self.js("pass", "f1")
        self.lead_commit({self.TASK: "옮김\n"})
        done = self.flow("merge", "f1", ok=False)
        self.assertIn("리베이스로 코드 트리가 바뀌어 pass 가 무효", done.stderr)

    def test_bad_paths_refused_at_open(self):
        for bad in (["/abs"], ["../x"], ["a/../../b"], [""], ["."], ["~/x"], [3], ".agents/tasks"):
            with self.subTest(bad=bad):
                self.conf(bad)
                done = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", ok=False)
                self.assertEqual(done.returncode, 2, done.stderr)
                self.assertIn("verify.exclude", done.stderr)
                self.assertFalse(os.path.exists(self.gig))


# ── 리드 → 긱 글은 coding-job 이 직접(긱이 있는 기기에서 긱 소켓에), 긱 → 리드는 기록(asks.md·'ask' 커밋) ─────────

class TellTest(FlowCase):
    def inbox(self, name="l1 gig f1", home=None):
        path = os.path.join(home or self.home, "fake-inbox", name + ".log")
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as f:
            return [json.loads(l) for l in f.read().splitlines() if l.strip()]

    def test_send_writes_into_the_gig_socket(self):
        self.open_()
        got = self.js("send", "f1", "골라 둔 쪽으로 가라")
        self.assertEqual((got["flow"], got["to"], got["sent"]), ("f1", "l1 gig f1", True))
        self.assertEqual(self.inbox()[-1]["message"]["content"], "[l1 → l1 gig f1] 골라 둔 쪽으로 가라")
        self.assertEqual(self.inbox()[-1]["from"], "l1")
        done = self.flow("send", "f1", "리뷰에게", "--to", "review", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("돌고 있지 않다", done.stderr)

    def test_lead_home_that_holds_messages_is_told(self):
        """지켜보기가 알릴 리드 세션의 홈 settings.json 에 crossSessionInbound: "accept" 가 없으면 다른 프로세스의 글이 승인 창으로
        보류된다 — open·status 의 notices 가 한 줄 알린다(설정을 고치지는 않는다)."""
        got = self.open_()
        self.assertTrue(any("crossSessionInbound" in n for n in got["notices"]), got["notices"])
        self.assertFalse(os.path.exists(os.path.join(self.home, "settings.json")))
        self.write(self.home, "settings.json", json.dumps({"crossSessionInbound": "accept"}))
        quiet = self.js("status")
        self.assertFalse(any("crossSessionInbound" in n for n in quiet.get("notices", [])))

    def test_brief_and_steps_say_ask_in_the_record_not_send_message(self):
        self.open_()
        brief = open(os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1", "work-brief.md"),
                     encoding="utf-8").read()
        self.assertNotIn("SendMessage", brief)
        self.assertIn("asks.md", brief)
        self.assertIn("f1 ask:", brief)
        for step in ("plan",):
            self.assertNotIn("SendMessage", self.flow("step", step, cwd=self.gig).stdout)

    def test_asked_gig_is_the_leads_turn_and_status_shows_it(self):
        self.open_()
        self.gig_commit("f1 ask: 범위가 모호하다", {self.rec("asks.md"): "## 1. 지금 · work\n\n범위가 모호하다\n"})
        got = self.js("status")["coding_jobs"][0]
        self.assertEqual(got["turn"], "lead")
        self.assertIn("coding-job send f1", got["action"])
        self.assertEqual(got["asked"]["title"], "f1 ask: 범위가 모호하다")


# ── 다른 기기의 긱(open --machine) — 가짜 닿는 법 명령(STUDIO_REACH)·가짜 ssh·그 기기의 본 저장소 ─────────

FAKE_SSH = """#!/bin/sh
if [ -e "$(dirname "$0")/ssh-down" ]; then
  echo "ssh: connect to host far-host port 22: Operation timed out" >&2
  exit 255
fi
for a; do last=$a; done
if [ -n "$FAKE_FAR_STUDIO" ]; then export STUDIO_SETTINGS="$FAKE_FAR_STUDIO"; fi
export FAKE_AT=far
exec sh -c "$last"
"""  # FAKE_FAR_STUDIO: 그 기기의 세팅 파일(리드 쪽과 다른 세팅 흉내). FAKE_AT: 그 기기에서 돈 명령의 표지(리드 기기는 비어 있다).
# 옆에 ssh-down 파일이 있으면 그 기기에 닿지 못하는 꼴(ssh 의 연결 시간 초과, 종료 255) — 지켜보기 프로세스에도 같이 걸린다

FAKE_REACH = r"""#!%(python)s
import json, os, subprocess, sys, time
args = sys.argv[1:]
machine = args[0]
branch = args[args.index("--branch") + 1] if "--branch" in args else None
with open(%(log)r, "a") as f:
    f.write(" ".join(args) + "\n")
picked = None
if machine == "--pick":  # 고르기 — FAKE_PICK 의 기기를 고른 꼴(fail 이면 실패)
    machine = os.environ.get("FAKE_PICK", "me")
    if machine == "fail":
        sys.stderr.write("agent: 모르는 인자 --pick\n")
        sys.exit(2)
    picked = "덜 바쁜 기기 %%s 를 골랐다 — me 0.80(부하 3.20/4), far 0.10(부하 0.40/4)" %% machine
if machine == "me":
    print(json.dumps({"machine": "me", "local": True, "exec_prefix": [], "root": %(lead)r, "marketplace": %(kit)r,
                      "prepared": {"root": "present", "settings": None, "marketplace": None, "branch": None},
                      "notices": [picked] if picked else []}))
    sys.exit(0)
if machine != "far":
    sys.stderr.write("agent: 설정에 없는 기기: %%s\n" %% machine)
    sys.exit(2)
down = os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), "reach-down")  # 있으면 그 기기에 닿지 못하는 꼴
if os.path.exists(down):
    how = open(down).read()
    if how == "hang":  # 연결이 붙지도 끊기지도 않는다
        time.sleep(30)
    sys.stderr.write(how + "\n")
    sys.exit(1)
root = %(root)r
made = "present"
if not os.path.isdir(root):
    subprocess.check_call(["git", "init", "-q", root])
    subprocess.check_call(["git", "-C", root, "symbolic-ref", "HEAD", "refs/heads/workspace-unborn"])
    for k, v in (("user.email", "t@t"), ("user.name", "t")):
        subprocess.check_call(["git", "-C", root, "config", k, v])
    made = "created"
moved = None
if branch:
    old = subprocess.run(["git", "-C", root, "rev-parse", "-q", "--verify", "refs/heads/" + branch],
                         stdout=subprocess.PIPE, universal_newlines=True).stdout.strip()
    subprocess.check_call(["git", "-C", root, "fetch", "-q", %(lead)r, "+refs/heads/%%s:refs/heads/%%s" %% (branch, branch)],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    new = subprocess.run(["git", "-C", root, "rev-parse", branch], stdout=subprocess.PIPE, universal_newlines=True).stdout.strip()
    moved = {"name": branch, "sha": new, "moved": "same" if old == new else ("forward" if old else "new")}
print(json.dumps({"machine": "far", "local": False, "exec_prefix": [%(ssh)r, "far-host"], "root": root,
                  "marketplace": %(kit)r, "prepared": {"root": made, "settings": "present", "marketplace": "present",
                                                        "branch": moved},
                  "notices": ["그 기기의 모음(%(kit)s)은 우리가 보낸 사본이 아니라 그대로 쓴다 — 판이 다를 수 있다"]
                             + ([picked] if picked else [])}))
"""


class FarCase(FlowCase):
    TOKEN = "sk-test-far-token-777"

    def setUp(self):
        super().setUp()
        self.far = os.path.join(self.tmp, "far")
        self.far_root = os.path.join(self.far, "repo")
        self.kit = os.path.join(self.far, "kit")
        os.makedirs(os.path.join(self.kit, "plugins"))
        os.symlink(PLUGIN_DIR, os.path.join(self.kit, "plugins", "coding-tools"))  # 그 기기의 모음 폴더 안 coding-tools = 이 플러그인
        self.bin = os.path.join(self.tmp, "bin")
        os.makedirs(self.bin)
        ssh = os.path.join(self.bin, "fake-ssh")
        with open(ssh, "w") as f:
            f.write(FAKE_SSH)
        os.chmod(ssh, 0o755)
        self.reach_log = os.path.join(self.tmp, "reach.log")
        reach = os.path.join(self.bin, "fake-reach")
        with open(reach, "w") as f:
            f.write(FAKE_REACH % {"python": sys.executable, "log": self.reach_log, "lead": self.lead, "kit": self.kit,
                                  "root": self.far_root, "ssh": ssh})
        os.chmod(reach, 0o755)
        self.env["STUDIO_REACH"] = "%s %s" % (sys.executable, reach)
        self.env["CLAUDE_CODE_OAUTH_TOKEN"] = self.TOKEN
        self.far_local = os.path.join(self.far_root, ".agents", "coding-jobs", ".local", "l1")
        self.far_home = os.path.join(self.far_local, "_home")
        self.lead_gig = self.gig
        self.gig = os.path.join(self.far, "repo-gig-f1")  # 긱 작업 경로는 그 기기의 본 저장소 옆
        self.folder = os.path.join(self.gig, ".agents", "coding-jobs", "l1", "f1")

    def tearDown(self):
        sessions = os.path.join(self.far_home, "sessions")
        pids = []
        for name in os.listdir(sessions) if os.path.isdir(sessions) else []:
            try:
                pids.append(int(name.split(".")[0]))
                os.kill(pids[-1], 15)
            except (OSError, ValueError):
                pass
        wait_gone(pids)
        super().tearDown()

    def open_(self):
        return self.js("open", "f1", "--requirements", self.req, "--lead", "l1", "--machine", "far")

    def record(self):
        with open(os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1", "record.json")) as f:
            return json.load(f)

    def reaches(self):
        with open(self.reach_log) as f:
            return f.read().splitlines()

    def no_token_anywhere(self):
        for base, dirs, names in os.walk(self.tmp):
            dirs[:] = [d for d in dirs if d != ".git"]
            for n in names:
                path = os.path.join(base, n)
                if os.path.islink(path):
                    continue
                try:
                    with open(path, errors="replace") as f:
                        self.assertNotIn(self.TOKEN, f.read(), path)
                except OSError:
                    pass


class FarOpenTest(FarCase):
    def test_open_on_another_machine(self):
        got = self.open_()
        self.assertEqual((got["machine"], got["worktree"], got["state"]), ("far", self.gig, "idle"))
        self.assertEqual(self.reaches(), ["far --branch main"])
        self.assertIn("그 기기의 모음(%s)은 우리가 보낸 사본이 아니라 그대로 쓴다 — 판이 다를 수 있다" % self.kit,
                      got["notices"])  # 닿는 법 명령의 알림을 그대로 싣는다
        record = self.record()
        self.assertEqual((record["machine"], record["root"], record["worktree"]), ("far", self.far_root, self.gig))
        self.assertNotIn("exec", json.dumps(record))  # 실행 앞머리는 남기지 않는다 — 필요할 때 다시 묻는다
        self.assertNotIn("fake-ssh", json.dumps(record))
        self.assertEqual(git(self.gig, "symbolic-ref", "--short", "HEAD"), "gig/l1/f1")
        self.assertEqual(git(self.gig, "log", "-1", "--format=%s"), "f1 req: 더하기 함수")
        self.assertFalse(os.path.exists(self.lead_gig))
        self.assertEqual(git(self.lead, "branch", "--list", "gig/*"), "")  # 리드 저장소에는 긱 브랜치가 없다
        # 긱은 그 기기의 홈·설정 파일·그 기기의 플러그인 코드로 돈다
        with open(os.path.join(self.far_home, "fake-launch.log")) as f:
            launched = json.loads(f.readline())
        self.assertTrue(launched["token"])
        self.assertEqual(launched["cwd"], self.gig)
        settings = launched["argv"][launched["argv"].index("--settings") + 1]
        self.assertEqual(settings, os.path.join(self.far_local, "f1", "work-settings.json"))
        with open(settings) as f:
            hooks = json.dumps(json.load(f)["hooks"])
        self.assertIn(os.path.join(self.kit, "plugins", "coding-tools", "src", "scripts", "guard", "main.py"), hooks)
        self.assertIn(os.path.join(self.kit, "plugins", "coding-tools", "src", "rules", "coding-job.json"), hooks)
        self.no_token_anywhere()
        status = self.js("status")["coding_jobs"][0]
        self.assertEqual((status["flow"], status["machine"], status["work"], status["turn"]), ("f1", "far", "idle", "lead"))

    def test_machine_without_the_reach_command_stops(self):
        self.env.pop("STUDIO_REACH")
        done = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", "--machine", "far", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("다른 기기에 닿는 길을 받지 못했다", done.stderr)
        self.assertFalse(os.path.exists(self.far_root))

    def test_the_reach_command_failing_stops_with_its_words(self):
        done = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", "--machine", "nowhere", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("설정에 없는 기기", done.stderr)

    def test_this_machine_takes_the_same_path_as_without_machine(self):
        got = self.js("open", "f1", "--requirements", self.req, "--lead", "l1", "--machine", "me")
        self.assertEqual(got["worktree"], self.lead_gig)
        self.assertIsNone(self.record().get("machine"))

    def test_far_flow_without_the_reach_command_stops_later(self):
        self.open_()
        self.env.pop("STUDIO_REACH")
        done = self.flow("status", ok=False)
        self.assertEqual(done.returncode, 0)  # status 는 마지막에 본 것으로 — 멈추지 않는다
        done = self.flow("send", "f1", "x", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("다른 기기에 닿는 길", done.stderr)


class FarPickTest(FarCase):
    """open 에 --machine 이 없으면 닿는 법 명령에 기기를 고르게 한다(`<명령 줄> --pick --need claude --branch <리드 가지>`) — 고른
    까닭은 그 명령의 알림 한 줄. 고르기가 실패하면 이 기기(알림 한 줄), --machine 을 주면 고르지 않는다(FarOpenTest)."""

    def open_here(self):
        return self.js("open", "f1", "--requirements", self.req, "--lead", "l1")

    def test_open_without_machine_picks_the_less_busy_machine(self):
        self.env["FAKE_PICK"] = "far"
        got = self.open_here()
        self.assertEqual((got["machine"], got["worktree"]), ("far", self.gig))
        self.assertEqual(self.reaches(), ["--pick --need claude --branch main"])
        self.assertIn("덜 바쁜 기기 far 를 골랐다 — me 0.80(부하 3.20/4), far 0.10(부하 0.40/4)", got["notices"])
        self.assertEqual(self.record()["machine"], "far")
        self.assertFalse(os.path.exists(self.lead_gig))

    def test_picked_this_machine_is_the_plain_path(self):
        got = self.open_here()  # FAKE_PICK 없음 — 이 기기를 골랐다
        self.assertEqual((got["machine"], got["worktree"]), (None, self.lead_gig))
        self.assertIsNone(self.record().get("machine"))
        self.assertTrue(any("골랐다" in n for n in got["notices"]), got["notices"])

    def test_pick_failing_falls_back_here_with_one_notice(self):
        self.env["FAKE_PICK"] = "fail"
        got = self.open_here()
        self.assertEqual((got["machine"], got["worktree"]), (None, self.lead_gig))
        said = [n for n in got["notices"] if "기기를 고르지 못해" in n]
        self.assertEqual(len(said), 1, got["notices"])
        self.assertIn("모르는 인자 --pick", said[0])

    def test_no_lead_token_does_not_pick(self):
        self.env.pop("CLAUDE_CODE_OAUTH_TOKEN")
        got = self.open_here()
        self.assertEqual(got["worktree"], self.lead_gig)
        self.assertFalse(os.path.exists(self.reach_log))  # 닿는 법 명령을 부르지 않았다
        self.assertTrue(any("토큰" in n and "이 기기" in n for n in got["notices"]), got["notices"])


class FarFlowTest(FarCase):
    def test_whole_flow_on_another_machine(self):
        self.until_done()
        # 리뷰 긱도 그 기기에서, 설계 검토 끝 글은 coding-job 이 그 기기의 작업 긱 소켓에
        with open(os.path.join(self.far_home, "fake-inbox", "l1 gig f1.log"), encoding="utf-8") as f:
            self.assertIn("설계 검토 끝", f.read())
        self.js("check", "f1")
        passed = self.js("pass", "f1")
        self.assertFalse(passed["unverified"])
        tip = git(self.gig, "rev-parse", "HEAD")
        got = self.js("merge", "f1")
        self.assertIn("fast-forward 합침", got["steps"])
        self.assertEqual(git(self.lead, "log", "-1", "--format=%s"), "f1 merge: main 에 합침")
        self.assertTrue(git(self.lead, "merge-base", "--is-ancestor", tip, "HEAD") == "")
        self.assertFalse(os.path.exists(self.gig))
        self.assertEqual(git(self.far_root, "branch", "--list", "gig/*"), "")
        self.assertEqual(git(self.lead, "branch", "--list", "gig/*"), "")
        self.assertFalse(os.path.exists(os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1",
                                                     "record.json")))
        # 그 기기의 이번 흐름 기록(설정·첫 지시 사본)도 치운다 — 긱 홈(_home)·검증 기록은 다른 흐름이 같이 써서 둔다
        self.assertIn("그 기기의 긱 기록 지움", got["steps"])
        self.assertFalse(os.path.exists(os.path.join(self.far_local, "f1")))
        self.assertTrue(os.path.isdir(self.far_home))
        self.no_token_anywhere()

    def test_excluded_paths_on_another_machine(self):
        """verify.exclude 는 다른 기기의 긱도 같은 길 — 그 기기의 코드 트리(pass 유효)와 그 기기의 사실(probe 의 pass_stale)."""
        task = ".agents/tasks/l1/1-x/history.md"
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "verify": {
            "submit": ["true"], "confirm": ["true"], "exclude": [".agents/tasks"]}}))
        self.until_done()
        self.js("check", "f1")
        self.js("pass", "f1")
        self.write(self.lead, task, "리드 쪽\n")
        git(self.lead, "add", "-A")
        git(self.lead, "commit", "-qm", "lead task")
        self.js("rebase", "f1")  # 그 기기의 긱 브랜치를 리드 가지 위로 — 마지막 단계는 pass 그대로
        self.assertEqual(self.js("status")["coding_jobs"][0]["action"], "coding-job merge f1 — 합친다")
        self.write(self.lead, ".agents/tasks/l1/1-x/task.json", "{}\n")
        git(self.lead, "add", "-A")
        git(self.lead, "commit", "-qm", "lead task 2")
        got = self.js("merge", "f1")
        self.assertIn("pass 유효", got["steps"])
        self.assertIn("fast-forward 합침", got["steps"])

    def test_verify_runs_on_the_gig_machine(self):
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "verify": {
            "run": ["sh", "-c", "pwd > {log}.where; echo ok"]}}))
        self.until_done()
        got = self.js("check", "f1")
        self.assertTrue(got["launched"])
        state = os.path.join(self.far_root, ".agents", "coding-jobs", ".local", "_verify", got["tree"], "state.json")
        end = time.time() + 30
        while time.time() < end and not (os.path.exists(state) and json.load(open(state)).get("ended") is not None):
            time.sleep(0.05)
        self.assertEqual(json.load(open(state))["exit_code"], 0)
        with open(json.load(open(state))["log"] + ".where") as f:
            self.assertEqual(f.read().strip(), self.gig)
        self.assertFalse(os.path.exists(os.path.join(self.lead, ".agents", "coding-jobs", ".local", "_verify")))
        passed = self.js("pass", "f1", "--wait", "20")
        self.assertIn("검증 통과", passed["why"])

    def test_verify_at_lead_brings_the_gig_commit_to_the_lead_repo(self):
        out = os.path.join(self.tmp, "where.txt")
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "verify": {
            "at": "lead",
            "submit": ["sh", "-c", 'pwd > %s; echo "$1" >> %s; git -C "$1" rev-parse refs/coding-job/gig/l1/f1 >> %s' % (out, out, out),
                       "sh", "{repo}"],
            "confirm": ["sh", "-c", 'test "$(git -C "$1" rev-parse --verify "$2^0")" = "$2"', "sh", "{repo}", "{commit}"]}}))
        self.until_done()
        head = git(self.gig, "rev-parse", "HEAD")
        self.js("check", "f1")
        where, repo, ref = open(out).read().splitlines()
        self.assertEqual(os.path.realpath(where), os.path.realpath(self.lead))  # 리드 기기의 리드 작업 경로
        self.assertEqual(repo, self.lead)
        self.assertEqual(ref, head)  # 그 기기의 긱 커밋을 묶음으로 가져왔다
        self.assertEqual(git(self.lead, "branch", "--list", "gig/*"), "")  # 가지가 아니라 고정 ref 로만
        self.js("pass", "f1")
        self.js("merge", "f1")
        self.assertEqual(subprocess.run(["git", "-C", self.lead, "rev-parse", "-q", "--verify", "refs/coding-job/gig/l1/f1"],
                                        stdout=subprocess.PIPE).returncode, 1)

    def test_rebase_sends_the_lead_branch_again(self):
        self.until_done()
        self.write(self.lead, "other.txt", "lead\n")
        git(self.lead, "add", "other.txt")
        git(self.lead, "commit", "-qm", "lead moves on")
        seen = len(self.reaches())
        got = self.js("rebase", "f1")
        self.assertTrue(got["rebased"])
        # 지켜보기 프로세스도 그 기기에 닿는다(가지 없이) — 짐이 걸리면 rebase 뒤에 끼어든다. 마지막 줄이 아니라 rebase 동안의 줄에서 본다
        self.assertIn("far --branch main", self.reaches()[seen:])
        self.assertEqual(git(self.gig, "merge-base", "HEAD", "main"), git(self.lead, "rev-parse", "HEAD"))

    def test_resume_on_another_machine_closes_the_old_tab(self):
        old = self.open_()["handle"]
        with open(os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1", "record.json")) as f:
            pid = json.load(f)["gigs"]["work"]["pid"]
        os.kill(pid, 15)  # 그 기기의 긱이 스스로 끝난 꼴(가짜 ssh 라 이 기기의 프로세스)
        wait_gone([pid])
        got = self.js("resume", "f1")
        self.assertNotEqual(got["handle"], old)
        closed = []
        for home in (self.home, self.far_home):
            path = os.path.join(home, "fake-closed.log")
            closed += open(path).read().split() if os.path.exists(path) else []
        self.assertIn(old, closed)

    def test_pause_and_resume_on_another_machine(self):
        self.open_()
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        got = self.js("pause", "f1")
        self.assertTrue(got["paused"])
        self.assertEqual(self.js("status")["coding_jobs"][0]["work"], "absent")
        got = self.js("resume", "f1")
        self.assertTrue(got["relaunched"])
        self.assertEqual(self.js("status")["coding_jobs"][0]["work"], "idle")
        with open(os.path.join(self.far_home, "fake-launch.log")) as f:
            last = json.loads(f.read().splitlines()[-1])
        self.assertIn("--resume", last["argv"])
        self.assertTrue(last["token"])
        self.no_token_anywhere()


# ── 흐름의 긱을 다른 기기로 옮기기(move) ─────────────────────────────────────

def talk_folder(path):
    """Claude 가 대화 기록을 두는 폴더 이름 — 작업 경로의 영문·숫자 밖 글자를 '-' 로."""
    return re.sub(r"[^A-Za-z0-9]", "-", path)


# 진짜 비대화 ssh 꼴 — 로그인 셸 설정을 안 읽어 PATH 는 시스템 기본(python3 = /usr/bin/python3), 로캘 변수(LANG·LC_*)도 없다.
BARE_SSH = """#!/bin/sh
for a; do last=$a; done
exec env -u LANG -u LC_ALL -u LC_CTYPE -u PYTHONIOENCODING -u PYTHONUTF8 PATH=/usr/bin:/bin:/usr/sbin:/sbin sh -c "$last"
"""

LONG_TEXT = ("긴 한국어 글 — 조합형 \u1100\u1161\u11a8\u1102\u1165 · 이모지 🙂👍🏽👨‍👩‍👧 · 마지막 글자 한. " * 160).strip()


@unittest.skipUnless(os.path.exists("/usr/bin/python3"), "시스템 python3 이 없다")
class FarVerifyAtLeadTest(FarCase):
    """다른 기기 흐름 + verify.at lead — 맡기는·확인 명령은 리드 기기에서만 돌고, 못 돌리면 성공이라 하지 않는다(다른 기기
    긱 흐름의 check 가 submitted: true 였는데 검사 VM 에 맡겨진 기록이 없었다). 어느 기기에서 돌았는지는 가짜 ssh 가
    그 기기 쪽 명령에만 붙이는 FAKE_AT=far 로 가린다(리드 기기에서 돌면 비어 있다)."""

    def setUp(self):
        super().setUp()
        self.env.pop("FAKE_AT", None)
        self.ran = os.path.join(self.tmp, "ran.log")
        self.lead_only = os.path.join(self.tmp, "lead-only")  # 리드 기기에만 있는 스크립트 자리(리드 기기의 절대 경로)

    def script(self, name, code=0):
        """돈 자리(기기 표지·cwd·{commit}·긱 작업 경로 환경)를 한 줄씩 적고 code 로 끝나는 가짜 맡기는/확인 스크립트."""
        path = self.write(self.lead_only, name, '#!/bin/sh\necho "%s ${FAKE_AT:-lead} $(pwd) $1 ${CODING_TOOLS_CODING_JOB_WORKTREE:-none}" >> %s\n'
                                                 'exit %d\n' % (name, self.ran, code))
        os.chmod(path, 0o755)
        return path

    def settings_(self, submit, confirm=None):
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "verify": {
            "at": "lead", "submit": submit, "confirm": confirm or [self.script("confirm.sh"), "{commit}"]}}))

    def runs(self):
        return open(self.ran).read().splitlines() if os.path.exists(self.ran) else []

    def last_subject(self):
        return git(self.gig, "log", "-1", "--format=%s")

    def test_submit_and_confirm_run_on_the_lead_machine_only(self):
        self.settings_([self.script("submit.sh"), "{commit}"])
        self.until_done()
        head = git(self.gig, "rev-parse", "HEAD")
        got = self.js("check", "f1")
        self.assertTrue(got["submitted"])
        self.assertEqual(got["at"], "lead")
        # (가)(나) 리드 기기의 리드 작업 경로에서 한 번 — 긱 기기에서는 돌지 않았다. 리드 기기에는 긱 작업 경로가 없어 넘기지 않는다
        self.assertEqual(self.runs(), ["submit.sh lead %s %s none" % (self.lead, head)])
        checked = git(self.gig, "rev-parse", "HEAD")  # pass 는 check 빈 커밋 위의 머리를 확인한다
        self.js("pass", "f1")
        # (마) 확인 명령도 리드 기기에서
        self.assertEqual(self.runs()[1:], ["confirm.sh lead %s %s none" % (self.lead, checked)])

    def test_a_gig_cannot_run_check_on_its_machine(self):
        self.settings_([self.script("submit.sh"), "{commit}"])
        self.until_done()
        # 긱 작업 경로에서도, 그 기기의 본 저장소에서도 리드 명령 check 는 멈추고 맡기는 명령은 어디서도 돌지 않는다
        for where in (self.gig, self.far_root):
            done = self.flow("check", "f1", "--lead", "l1", cwd=where, ok=False)
            self.assertEqual(done.returncode, 2, done.stdout)
        self.assertEqual(self.runs(), [])
        self.assertNotIn("check:", self.last_subject())

    def test_missing_script_on_the_lead_machine_is_a_failure(self):
        # (다) 리드 기기에 없는 절대 경로(다른 기기에만 있는 스크립트) — 맡기지 못했다, check 를 남기지 않는다
        self.settings_([os.path.join(self.tmp, "only-on-another-machine", "submit.sh"), "{commit}"])
        self.until_done()
        done = self.flow("check", "f1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("리드 쪽 검사를 맡기지 못했다", done.stderr)
        self.assertNotIn("\"submitted\": true", done.stdout)
        self.assertNotIn("check:", self.last_subject())

    def test_command_not_found_inside_a_shell_is_a_failure(self):
        # (다) sh -c 안에서 못 찾음(종료 127) — 실패가 아니라 맡기지 못한 것으로 까닭과 함께
        self.settings_(["sh", "-c", '"$0" "$1"', os.path.join(self.tmp, "only-on-another-machine", "submit.sh"), "{commit}"])
        self.until_done()
        done = self.flow("check", "f1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("리드 쪽 검사를 맡기지 못했다", done.stderr)
        self.assertIn("127", done.stderr)
        self.assertNotIn("check:", self.last_subject())

    def test_the_gig_worktree_placeholder_is_refused_on_the_lead_machine(self):
        # 리드 기기에는 긱 작업 경로가 없다 — {worktree} 를 쓴 명령은 돌리지 않고 까닭과 함께 멈춘다
        self.settings_([self.script("submit.sh"), "{worktree}"])
        self.until_done()
        done = self.flow("check", "f1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("리드 쪽 검사를 맡기지 못했다", done.stderr)
        self.assertIn("{worktree}", done.stderr)
        self.assertEqual(self.runs(), [])
        self.assertNotIn("check:", self.last_subject())

    def test_nonzero_submit_is_not_submitted(self):
        # (라) 맡기는 명령이 0 이 아니면 submitted 가 아니고 check 를 남기지 않는다
        self.settings_([self.script("submit.sh", 3), "{commit}"])
        self.until_done()
        done = self.flow("check", "f1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("종료 코드 3", done.stderr)
        self.assertNotIn("\"submitted\": true", done.stdout)
        self.assertEqual(len(self.runs()), 1)
        self.assertTrue(self.runs()[0].startswith("submit.sh lead "))
        self.assertNotIn("check:", self.last_subject())

    def test_confirm_that_cannot_run_on_the_lead_machine_is_a_failure(self):
        # (마) 확인 명령도 리드 기기에 없으면 통과라 하지 않는다
        self.settings_([self.script("submit.sh"), "{commit}"], [os.path.join(self.tmp, "only-on-another-machine", "c.sh")])
        self.until_done()
        self.js("check", "f1")
        done = self.flow("pass", "f1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("리드 쪽 확인 명령을 돌리지 못했다", done.stderr)
        self.assertNotIn("pass:", self.last_subject())


class FarSendTest(FarCase):
    def test_far_send_long_korean_text_arrives_byte_exact(self):
        """다른 기기 긱에게 수천 자 한글(조합형·이모지) 글 — 비대화 ssh(시스템 python3·로캘 없음)에서도 바이트까지 같게 닿는다."""
        self.assertGreater(len(LONG_TEXT), 5000)
        self.open_()
        with open(os.path.join(self.bin, "fake-ssh"), "w") as f:
            f.write(BARE_SSH)
        got = self.js("send", "f1", LONG_TEXT)
        self.assertTrue(got["sent"])
        with open(os.path.join(self.far_home, "fake-inbox", "l1 gig f1.log"), "rb") as f:
            raw = f.read().splitlines()[-1]
        line = json.loads(raw.decode("utf-8"))
        expected = "[l1 → l1 gig f1] " + LONG_TEXT
        self.assertEqual(line["message"]["content"].encode("utf-8"), expected.encode("utf-8"))
        self.assertIn(expected.encode("utf-8"), raw)  # 줄 그대로(이스케이프 없이 UTF-8) 닿는다


class MoveTest(FarCase):
    STEPS = ["stop", "branch", "worktree", "changes", "conversation", "verify", "resume", "record", "retire"]

    def open_here(self, name="f1"):
        req = self.req if name == "f1" else self.write(self.tmp, "req-%s.md" % name, REQ)
        return self.js("open", name, "--requirements", req, "--lead", "l1")

    def local_record(self, name="f1"):
        with open(os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", name, "record.json")) as f:
            return json.load(f)

    def last_launch(self, home):
        with open(os.path.join(home, "fake-launch.log")) as f:
            return json.loads(f.read().splitlines()[-1])

    def changes(self, where):
        return sorted(line.strip() for line in git(where, "status", "--porcelain").splitlines())

    def dirty(self, where):
        """추적하는 파일 고침·추적 안 된 새 파일·무시된 파일."""
        self.write(where, "a.txt", "one\n")
        git(where, "add", "a.txt")
        git(where, "commit", "-qm", "f1 plan: 설계")
        self.write(where, "a.txt", "two\n")
        self.write(where, "new.txt", "new\n")
        self.write(where, "__pycache__/x.pyc", "junk\n")

    def test_move_a_gig_here_to_another_machine(self):
        self.open_here()
        self.dirty(self.lead_gig)
        tip = git(self.lead_gig, "rev-parse", "HEAD")
        old = self.local_record()
        sid = old["gigs"]["work"]["session_id"]
        with open(os.path.join(self.home, "projects", "fake", sid + ".jsonl"), "rb") as f:
            talk = f.read()
        got = self.js("move", "f1", "--machine", "far")
        self.assertTrue(got["moved"], got)
        self.assertEqual((got["from"], got["to"], got["session_id"], got["was"]), (None, "far", sid, "idle"))
        self.assertEqual([s["step"] for s in got["steps"]], self.STEPS)
        record = self.record()
        self.assertEqual((record["machine"], record["root"], record["worktree"]), ("far", self.far_root, self.gig))
        self.assertEqual(record["gigs"]["work"]["session_id"], sid)
        self.assertNotIn("moving", record)
        # 작업본 — 같은 끝 커밋, 커밋 안 된 변경(고침·새 파일)은 따라가고 무시된 파일은 안 간다
        self.assertEqual(git(self.gig, "rev-parse", "HEAD"), tip)
        self.assertEqual(git(self.gig, "symbolic-ref", "--short", "HEAD"), "gig/l1/f1")
        with open(os.path.join(self.gig, "a.txt")) as f:
            self.assertEqual(f.read(), "two\n")
        self.assertTrue(os.path.isfile(os.path.join(self.gig, "new.txt")))
        self.assertFalse(os.path.exists(os.path.join(self.gig, "__pycache__")))
        self.assertEqual(self.changes(self.gig), ["?? new.txt", "M a.txt"])
        self.assertEqual(git(self.far_root, "for-each-ref", "refs/coding-job"), "")  # 옮김용 임시 이름은 치운다
        self.assertEqual(git(self.lead, "for-each-ref", "refs/coding-job"), "")
        # 대화 — 그 기기의 긱 홈, 새 작업 경로 이름의 폴더에, 같은 세션으로 이어 띄움
        moved = os.path.join(self.far_home, "projects", talk_folder(self.gig), sid + ".jsonl")
        with open(moved, "rb") as f:
            self.assertTrue(f.read().startswith(talk))
        launched = self.last_launch(self.far_home)
        self.assertEqual(launched["argv"][launched["argv"].index("--resume") + 1], sid)
        self.assertEqual(launched["cwd"], self.gig)
        self.assertTrue(launched["token"])
        # 옛 자리 — 작업 경로는 치우고(변경은 stash 로 남김), 가지는 남긴다
        self.assertFalse(os.path.exists(self.lead_gig))
        self.assertEqual(git(self.lead, "rev-parse", "gig/l1/f1"), tip)
        self.assertIn("f1", git(self.lead, "stash", "list"))
        self.assertTrue(any("gig/l1/f1" in k for k in got["kept"]), got["kept"])
        with open(os.path.join(self.home, "fake-closed.log")) as f:
            self.assertIn(old["gigs"]["work"]["handle"], f.read())
        status = self.js("status")["coding_jobs"][0]
        self.assertEqual((status["machine"], status["work"]), ("far", "idle"))
        self.no_token_anywhere()

    def test_move_a_far_gig_back_here(self):
        self.open_()
        self.dirty(self.gig)
        tip = git(self.gig, "rev-parse", "HEAD")
        sid = self.record()["gigs"]["work"]["session_id"]
        got = self.js("move", "f1", "--machine", "me")
        self.assertTrue(got["moved"], got)
        self.assertEqual((got["from"], got["to"]), ("far", None))
        record = self.record()
        self.assertNotIn("machine", record)
        self.assertEqual((record["worktree"], record["home"]), (self.lead_gig, self.home))
        self.assertEqual(git(self.lead_gig, "rev-parse", "HEAD"), tip)
        self.assertEqual(self.changes(self.lead_gig), ["?? new.txt", "M a.txt"])
        self.assertTrue(os.path.isfile(os.path.join(self.home, "projects", talk_folder(self.lead_gig), sid + ".jsonl")))
        launched = self.last_launch(self.home)
        self.assertEqual(launched["argv"][launched["argv"].index("--resume") + 1], sid)
        self.assertEqual(launched["cwd"], self.lead_gig)
        self.assertFalse(os.path.exists(self.gig))
        self.assertEqual(git(self.far_root, "rev-parse", "gig/l1/f1"), tip)  # 그 기기에도 가지는 남는다
        self.assertFalse(os.path.exists(os.path.join(self.far_local, "f1", "work-settings.json")))
        status = self.js("status")["coding_jobs"][0]
        self.assertEqual((status["machine"], status["work"]), (None, "idle"))

    def test_a_busy_gig_is_refused_before_anything(self):
        self.open_here()
        os.makedirs(os.path.join(self.home, "fake-status"))
        self.write(self.home, "fake-status/l1 gig f1", "busy")
        until(lambda: self.js("status")["coding_jobs"][0]["work"] == "busy")
        before = self.local_record()
        done = self.flow("move", "f1", "--machine", "far", ok=False)
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertIn("--wait", done.stderr)
        self.assertEqual(self.local_record(), before)
        self.assertFalse(os.path.exists(self.gig))
        self.assertTrue(os.path.isdir(self.lead_gig))

    def test_a_review_gig_on_is_refused(self):
        self.open_here()
        self.write(self.lead_gig, self.rec("plan.md"), plan_text())
        git(self.lead_gig, "add", "-A")
        git(self.lead_gig, "commit", "-qm", "f1 plan: 설계")
        self.js("review", "f1")
        done = self.flow("move", "f1", "--machine", "far", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("리뷰 긱", done.stderr)
        self.assertFalse(os.path.exists(self.gig))

    def test_the_same_machine_is_refused(self):
        self.open_here()
        done = self.flow("move", "f1", "--machine", "me", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("이미", done.stderr)

    def test_a_failed_copy_is_undone_and_the_gig_comes_back_where_it_was(self):
        self.open_here()
        self.dirty(self.lead_gig)
        sid = self.local_record()["gigs"]["work"]["session_id"]
        git(self.tmp, "init", "-q", self.far_root)  # 그 기기의 본 저장소(가짜 닿는 법 명령이 만드는 꼴)
        git(self.far_root, "symbolic-ref", "HEAD", "refs/heads/workspace-unborn")
        os.makedirs(self.far_home)
        self.write(self.far_home, "projects", "not a folder")  # 대화 기록을 둘 자리를 못 만든다
        done = self.flow("move", "f1", "--machine", "far", ok=False)
        self.assertEqual(done.returncode, 1, done.stderr)
        got = json.loads(done.stdout)
        self.assertFalse(got["moved"])
        self.assertEqual(got["failed_at"], "conversation")
        self.assertTrue(any("옛 기기에서 다시 띄움" in u for u in got["undone"]), got["undone"])
        record = self.local_record()
        self.assertNotIn("machine", record)
        self.assertNotIn("moving", record)
        self.assertEqual(record["worktree"], self.lead_gig)
        self.assertEqual(self.changes(self.lead_gig), ["?? new.txt", "M a.txt"])
        self.assertFalse(os.path.exists(self.gig))  # 새 기기의 작업 경로는 걷는다(변경은 그 저장소 stash 에)
        self.assertEqual(git(self.far_root, "rev-parse", "gig/l1/f1"), git(self.lead_gig, "rev-parse", "HEAD"))
        launched = self.last_launch(self.home)
        self.assertEqual(launched["argv"][launched["argv"].index("--resume") + 1], sid)
        self.assertEqual(self.js("status")["coding_jobs"][0]["work"], "idle")

    def test_a_paused_gig_moves_and_stays_down(self):
        self.open_here()
        self.js("pause", "f1")
        got = self.js("move", "f1", "--machine", "far")
        self.assertTrue(got["moved"], got)
        self.assertEqual(got["was"], "absent")
        record = self.record()
        self.assertEqual(record["machine"], "far")
        self.assertIn("paused", record)
        self.assertIn("--resume", self.last_launch(self.far_home)["argv"])  # 이어지는 것을 확인했고
        status = self.js("status")["coding_jobs"][0]
        self.assertEqual((status["work"], status["paused"]), ("absent", True))  # 다시 내려 두었다
        self.assertFalse(os.path.exists(os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1",
                                                     "watch.json")))

    def test_move_all_of_the_lead(self):
        self.open_here("f1")
        self.open_here("f2")
        got = self.js("move", "--all", "--machine", "far")
        self.assertEqual(sorted((row["flow"], row["moved"]) for row in got["flows"]), [("f1", True), ("f2", True)])
        self.assertEqual((self.local_record("f1")["machine"], self.local_record("f2")["machine"]), ("far", "far"))
        got = self.js("move", "--all", "--machine", "far")  # 이미 그 기기 — 건너뛴다(실패 아님)
        self.assertEqual([row.get("skipped") is not None for row in got["flows"]], [True, True])

    def test_the_watcher_follows_and_stays_quiet_while_moving(self):
        self.open_here()
        local = os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1")
        with open(os.path.join(local, "watch.json")) as f:
            before = json.load(f)["pid"]
        self.js("move", "f1", "--machine", "far")
        with open(os.path.join(local, "watch.json")) as f:
            after = json.load(f)["pid"]
        self.assertNotEqual(before, after)
        os.kill(after, 0)
        wait_gone([before])
        with self.assertRaises(OSError):
            os.kill(before, 0)
        events = os.path.join(local, "events.log")
        if os.path.exists(events):
            with open(events, encoding="utf-8") as f:
                self.assertNotIn("내려갔다", f.read())


# ── 리드 쪽 지켜보기 프로세스(흐름마다 하나) ────────────────────────────────

class WatchCase(FlowCase):
    QUIET = {"CODING_TOOLS_CODING_JOB_WATCH_SECONDS": "0.2", "CODING_TOOLS_CODING_JOB_WATCH_REPEAT_SECONDS": "60",
             "CODING_TOOLS_CODING_JOB_WATCH_IDLE_SECONDS": "60", "CODING_TOOLS_CODING_JOB_WATCH_TALK_SECONDS": "60",
             "CODING_TOOLS_CODING_JOB_WATCH_COMMIT_SECONDS": "60", "CODING_TOOLS_CODING_JOB_WATCH_DELIVERY_SECONDS": "1",
             "CODING_TOOLS_CODING_JOB_WATCH_COMMAND_SECONDS": "60"}

    def setUp(self):
        super().setUp()
        self.env.update(self.QUIET)
        self.local = os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1")

    def lead_session(self):
        """리드 세션 흉내 — 가짜 claude 를 이름 l1, 리드 작업 경로에서 띄운다(받은 글은 <홈>/fake-inbox/l1.log)."""
        argv = [sys.executable, os.path.join(TESTS, "fake-claude"), "--name", "l1", "--session-id",
                "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee", "리드"]
        proc = subprocess.Popen(argv, cwd=self.lead, env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: (proc.poll() is None and proc.terminate(), proc.wait()))
        until(lambda: any(e.get("name") == "l1" for e in self.sessions()))
        return proc

    def sessions(self):
        folder = os.path.join(self.home, "sessions")
        out = []
        for n in os.listdir(folder) if os.path.isdir(folder) else []:
            try:
                out.append(json.load(open(os.path.join(folder, n))))
            except (OSError, ValueError):
                pass
        return out

    def told(self):
        path = os.path.join(self.home, "fake-inbox", "l1.log")
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as f:
            return [json.loads(l)["message"]["content"] for l in f.read().splitlines() if l.strip()]

    def events(self):
        path = os.path.join(self.local, "events.log")
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as f:
            return [json.loads(l) for l in f.read().splitlines() if l.strip()]

    def watcher(self):
        try:
            with open(os.path.join(self.local, "watch.json")) as f:
                return json.load(f)
        except (OSError, ValueError):
            return None

    def alive(self, pid):
        try:
            os.kill(pid, 0)
            return True
        except (OSError, TypeError):
            return False

    def assertQuietAfter(self, marker, gone):
        """막 바꾼 사실(답·창 풀림)을 지켜보기가 본 뒤로는 gone 알림이 다시 오지 않는다 — 잠깐 자고 세지 않고 표지로 가른다.
        marker 는 바뀐 사실을 본 바퀴만 내는 알림. 바꾸기 전에 판정을 끝낸 바퀴(한 번에 하나만 돈다)의 gone 알림 하나는 표지
        앞에 올 수 있다(부하 때 그 바퀴가 늦게 보낸다 — 뜻에 맞다). 표지가 한 번 더(REPEAT) 올 때까지 지켜본다."""
        start = len(self.told())
        until(lambda: sum(1 for t in self.told()[start:] if marker(t)) >= 2)
        after = self.told()[start:]
        first = next(i for i, t in enumerate(after) if marker(t))
        self.assertLessEqual(sum(1 for t in after[:first] if gone(t)), 1, after)
        self.assertFalse(any(gone(t) for t in after[first:]), after)

    def status_file(self, name, text):
        os.makedirs(os.path.join(self.home, "fake-status"), exist_ok=True)
        if text is None:
            try:
                os.remove(os.path.join(self.home, "fake-status", name))
            except OSError:
                pass
        else:
            self.write(self.home, "fake-status/" + name, text)


def until(check, seconds=20.0):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return True
        time.sleep(0.05)
    raise AssertionError("%s초 안에 되지 않았다" % seconds)


class WatchLifeTest(WatchCase):
    def test_open_starts_pause_stops_resume_reattaches_merge_ends(self):
        self.status_file("l1 gig f1", "busy-talking")
        self.open_()
        until(lambda: self.watcher() and self.alive(self.watcher()["pid"]))
        first = self.watcher()["pid"]
        self.js("status")  # 붙어 있으면 겹쳐 띄우지 않는다
        self.assertEqual(self.watcher()["pid"], first)
        self.status_file("l1 gig f1", None)
        time.sleep(0.4)
        self.js("pause", "f1")
        until(lambda: not self.alive(first))
        self.assertIsNone(self.watcher())
        self.js("resume", "f1")
        until(lambda: self.watcher() and self.alive(self.watcher()["pid"]))
        second = self.watcher()["pid"]
        os.kill(second, 15)  # 이 기능 전에 연 흐름처럼 지켜보기가 없으면 리드 명령이 붙인다
        until(lambda: not self.alive(second))
        self.js("status")
        until(lambda: self.watcher() and self.alive(self.watcher()["pid"]) and self.watcher()["pid"] != second)

    def test_merge_ends_the_watcher(self):
        self.until_done()
        pid = self.watcher()["pid"]
        self.js("check", "f1")
        self.js("pass", "f1")
        self.js("merge", "f1")
        until(lambda: not self.alive(pid))

    def test_merge_refused_while_closing_puts_the_watcher_back(self):
        # merge 는 닫는 차례(리베이스 앞)에 들어가기 전에 지켜보기를 내린다 — 그 뒤 끝 확인에서 막히면 흐름은 열린 채라 다시 붙인다
        self.until_done()
        self.gig_commit("f1 fix: 처리", {self.rec("review.md"): "## 지적\n\n- B1 · 꼭 · 버그\n\n## 처리\n\n- B1 · 고침 · 0123456789a 고쳤다\n"})
        self.gig_commit("f1 done: 다시")
        self.js("check", "f1")
        self.js("pass", "f1")
        pid = self.watcher()["pid"]
        done = self.flow("merge", "f1", ok=False)
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertIn("끝 확인이 통과하지 않았다", done.stderr)
        until(lambda: not self.alive(pid))
        until(lambda: self.watcher() and self.alive(self.watcher()["pid"]) and self.watcher()["pid"] != pid)


class WatchTellTest(WatchCase):
    def test_lead_turn_is_told_once_then_repeated_until_it_moves(self):
        self.env["CODING_TOOLS_CODING_JOB_WATCH_REPEAT_SECONDS"] = "1"
        self.env["CODING_TOOLS_CODING_JOB_WATCH_COMMIT_SECONDS"] = "1.5"  # 차례가 옮은 뒤의 '커밋 없음'을 표지로 쓴다
        self.lead_session()
        self.status_file("l1 gig f1", "busy-talking")
        self.open_()
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        self.status_file("l1 gig f1", None)  # 설계를 끝내고 쉰다 → 리드 차례(검토 맡기기)
        until(lambda: any("coding-job review f1" in t for t in self.told()))
        first = [t for t in self.told() if "coding-job review f1" in t][0]
        self.assertTrue(first.startswith("[coding-job → l1] f1: "), first)
        until(lambda: len([t for t in self.told() if "coding-job review f1" in t]) >= 2)
        again = [t for t in self.told() if "coding-job review f1" in t][1]
        self.assertIn("분째", again)
        self.assertTrue(any(e["text"] == first for e in self.events()))
        self.status_file("l1 gig f1 review", "busy-talking")
        self.js("review", "f1")
        # 리뷰 긱 차례의 '커밋 없음'은 차례가 옮은 것을 본 바퀴만 낸다 — 그것이 표지
        self.assertQuietAfter(lambda t: "커밋" in t and "없다" in t, lambda t: "coding-job review f1" in t)

    def test_stalls_are_told(self):
        self.env.update({"CODING_TOOLS_CODING_JOB_WATCH_IDLE_SECONDS": "0.6", "CODING_TOOLS_CODING_JOB_WATCH_TALK_SECONDS": "0.6",
                         "CODING_TOOLS_CODING_JOB_WATCH_COMMIT_SECONDS": "1.2"})
        self.lead_session()
        self.open_()  # 긱 차례(설계)인데 긱이 쉰다
        until(lambda: any("쉰다" in t and "f1" in t for t in self.told()))
        self.status_file("l1 gig f1", "busy")  # 일하는 중인데 대화 기록이 안 늘어난다(한도 대기 화면의 모양)
        until(lambda: any("대화 기록" in t for t in self.told()))
        self.status_file("l1 gig f1", "busy-talking")  # 일하는데 커밋이 없다
        until(lambda: any("커밋" in t and "없다" in t for t in self.told()))

    def test_no_commit_waits_longer_while_the_gig_runs_a_command(self):
        # 긱이 하위 명령(제 묶음에서 도는 자식)을 돌리는 동안은 '커밋 없음'을 COMMAND 까지 미루고, 넘으면 알린다
        self.env.update({"CODING_TOOLS_CODING_JOB_WATCH_COMMIT_SECONDS": "0.6", "CODING_TOOLS_CODING_JOB_WATCH_COMMAND_SECONDS": "3"})
        self.lead_session()
        self.status_file("l1 gig f1", "busy-talking+command")
        self.open_()
        time.sleep(2.0)
        self.assertFalse(any("커밋" in t and "없다" in t for t in self.told()), self.told())
        until(lambda: any("커밋" in t and "없다" in t for t in self.told()))

    def test_still_talk_waits_longer_while_a_background_shell_runs(self):
        # 뒤에서 돌려 둔 명령을 기다리는 동안(status shell — 실측) 대화 기록이 그대로여도 COMMAND 까지 미룬다
        self.env.update({"CODING_TOOLS_CODING_JOB_WATCH_TALK_SECONDS": "0.6", "CODING_TOOLS_CODING_JOB_WATCH_COMMAND_SECONDS": "3"})
        self.lead_session()
        self.status_file("l1 gig f1", "shell")
        self.open_()
        time.sleep(2.0)
        self.assertFalse(any("대화 기록" in t for t in self.told()), self.told())
        until(lambda: any("대화 기록" in t for t in self.told()))

    def test_asked_verify_and_down_are_told(self):
        self.lead_session()
        self.status_file("l1 gig f1", "busy-talking")
        self.open_()
        self.gig_commit("f1 ask: 범위가 모호하다", {self.rec("asks.md"): "## 1. 지금 · work\n\n범위가 모호하다\n"})
        self.status_file("l1 gig f1", None)
        until(lambda: any("물었다" in t and "coding-job send f1" in t for t in self.told()))
        asked = [t for t in self.told() if "coding-job send f1" in t][0]
        self.assertEqual(asked.count("긱이 물었다"), 1, asked)  # 알림 글에 한 번만
        pid = json.load(open(os.path.join(self.local, "record.json")))["gigs"]["work"]["pid"]
        os.kill(pid, 15)
        until(lambda: any("내려갔다" in t for t in self.told()))

    def test_prompt_is_told_repeated_and_released(self):
        # 긱(또는 긱의 하위 에이전트)이 확인 창에 걸리면 등록 파일 status 가 waiting(waitingFor 칸) — '쉰다'가 아니라 '확인 창'
        self.env.update({"CODING_TOOLS_CODING_JOB_WATCH_IDLE_SECONDS": "0.6", "CODING_TOOLS_CODING_JOB_WATCH_REPEAT_SECONDS": "1",
                         "CODING_TOOLS_CODING_JOB_WATCH_COMMIT_SECONDS": "1.5"})  # 풀린 뒤의 '커밋 없음'을 표지로 쓴다
        self.lead_session()
        self.status_file("l1 gig f1", "busy-talking")
        self.open_()
        self.status_file("l1 gig f1", "waiting:permission prompt")
        prompt = lambda: [t for t in self.told() if "확인 창" in t]
        until(lambda: len(prompt()) >= 2)
        first = prompt()[0]
        self.assertIn("permission prompt", first)
        self.assertIn("coding-job status f1", first)
        self.assertIn("분째", prompt()[1])
        self.assertFalse(any("쉰다" in t for t in self.told()), self.told())
        self.status_file("l1 gig f1", "busy-talking")  # 풀렸다
        # 창 동안은 '커밋 없음'을 내지 않는다(창이 먼저) — 풀린 뒤의 그 알림이 지켜보기가 풀림을 본 표지다
        self.assertQuietAfter(lambda t: "커밋" in t and "없다" in t, lambda t: "확인 창" in t)

    def test_answered_ask_is_not_told_again(self):
        # 리드가 그 ask 뒤 coding-job send 로 답했으면 ask 알림은 멈추고 긱 쪽 상태(여기서는 확인 창)로 넘어간다 — 답하기 전엔 되풀이
        self.env.update({"CODING_TOOLS_CODING_JOB_WATCH_IDLE_SECONDS": "0.6", "CODING_TOOLS_CODING_JOB_WATCH_REPEAT_SECONDS": "1"})
        self.lead_session()
        self.status_file("l1 gig f1", "busy-talking")
        self.open_()
        self.gig_commit("f1 ask: 범위가 모호하다", {self.rec("asks.md"): "## 1. 지금 · work\n\n범위가 모호하다\n"})
        self.status_file("l1 gig f1", None)
        asked = lambda: [t for t in self.told() if "물었다" in t]
        until(lambda: len(asked()) >= 2)  # 답하지 않은 ask 는 되풀이
        sha = git(self.gig, "rev-parse", "HEAD")
        self.js("send", "f1", "범위는 calc 만")
        self.assertEqual(json.load(open(os.path.join(self.local, "record.json")))["answered_ask"], sha)
        self.status_file("l1 gig f1", "waiting:permission prompt")
        # 물음을 싣지 않은 창 알림은 답을 본 바퀴만 낸다(답 안 한 물음이 있으면 '답 안 한 물음도 있다'를 싣는다) — 그것이 표지
        self.assertQuietAfter(lambda t: "확인 창" in t and "물음" not in t, lambda t: "물었다" in t or "물음" in t)
        self.assertEqual(self.js("status")["coding_jobs"][0]["turn"], "work")

    def test_ask_while_the_gig_works_is_told_at_once_repeated_and_stops_when_answered(self):
        # 긱이 물음을 남기고 일을 이어 간다(0.4.7 — 지켜보기가 물음은 안 알리고 '커밋이 없다'만 알렸다). 물음은 곧바로 알리고
        # 답할 때까지 되풀이하며, 그동안 '커밋 없음'은 미룬다. 답하면 물음 알림은 멈추고 커밋 없음 판정은 제대로 돈다
        self.env.update({"CODING_TOOLS_CODING_JOB_WATCH_COMMIT_SECONDS": "1.5", "CODING_TOOLS_CODING_JOB_WATCH_REPEAT_SECONDS": "1"})
        self.lead_session()
        self.status_file("l1 gig f1", "busy-talking")
        self.open_()
        self.gig_commit("f1 ask: [VM 요청] 검사 결과를 알려 달라", {self.rec("asks.md"): "## 1. 지금 · work\n\nVM 검사\n"})
        asked = lambda: [t for t in self.told() if "물었다" in t]
        until(lambda: len(asked()) >= 3)
        self.assertIn("일을 이어 가는 중", asked()[0])
        self.assertIn("coding-job send f1", asked()[0])
        self.assertIn("분째", asked()[1])
        self.assertFalse(any("커밋" in t and "없다" in t for t in self.told()), self.told())
        self.js("send", "f1", "검사는 초록")
        # '커밋 없음'은 답을 본 바퀴만 낸다(답 안 한 물음 동안은 미룬다) — 그 알림이 지켜보기가 답을 본 표지다
        self.assertQuietAfter(lambda t: "커밋" in t and "없다" in t, lambda t: "물었다" in t)
        self.assertEqual(self.js("status")["coding_jobs"][0]["turn"], "work")

    def test_ask_commit_restarts_the_no_commit_clock(self):
        # ask 커밋도 긱 브랜치 끝을 바꾼다 — '커밋 없음' 시계는 ask 커밋 때부터 다시 센다(기록만 남기는 곁 커밋 건너뛰기와 무관)
        code = ("import json, sys, types; from coding_job.libs import watch, place\n"
                "rules = json.load(open(place.RULES))\n"
                "fl = types.SimpleNamespace(rules=rules, name='f1', lead='l1', lead_worktree=sys.argv[1], local=sys.argv[1],\n"
                "                           record=lambda: {})\n"
                "box = {}\n"
                "watch._probe = lambda fl, record: box['facts']\n"
                "watch.packages.call = lambda *a, **k: {'coding_jobs': [box['turn']]}\n"
                "memo = watch.Memo(); out = []\n"
                "work = {'turn': 'work', 'asked': None, 'answered': False, 'last': 'test', 'action': None}\n"
                "for now, tip, turn in ((0, 'a', work), (40, 'b', dict(work, asked={'sha': 'b', 'title': 'f1 ask: x'}, answered=True)),\n"
                "                       (60, 'b', None), (95, 'b', None)):\n"
                "    box['facts'] = {'tip': tip, 'work': 'busy', 'review': 'absent', 'steps': [{'sha': tip}]}\n"
                "    box['turn'] = turn or box['turn']\n"
                "    out.append(watch.tick(fl, {}, memo, now))\n"
                "print(json.dumps(out, ensure_ascii=False))\n")
        env = dict(self.env, CODING_TOOLS_CODING_JOB_WATCH_COMMIT_SECONDS="50", CODING_TOOLS_CODING_JOB_WATCH_TALK_SECONDS="999",
                   CODING_TOOLS_CODING_JOB_WATCH_DELIVERY_SECONDS="2")
        done = subprocess.run([sys.executable, "-c", code, self.tmp], cwd=SCRIPTS, env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout.strip().splitlines()[-1])
        self.assertEqual(got[:3], [None, None, None], got)  # 60 초엔 ask 커밋(40) 뒤 20초 — 아직 아니다
        self.assertIn("커밋이 없다", got[3])

    def test_answering_an_ask_restarts_the_no_commit_clock(self):
        # 답한 뒤 긱이 다시 일한다 — '커밋 없음' 시계는 답한 때부터 다시 센다(물음 동안 흐른 시간을 긱 탓으로 세지 않는다)
        code = ("import json, sys, types; from coding_job.libs import watch, place\n"
                "rules = json.load(open(place.RULES))\n"
                "fl = types.SimpleNamespace(rules=rules, name='f1', lead='l1', lead_worktree=sys.argv[1], local=sys.argv[1],\n"
                "                           record=lambda: {})\n"
                "box = {}\n"
                "watch._probe = lambda fl, record: box['facts']\n"
                "watch.packages.call = lambda *a, **k: {'coding_jobs': [box['turn']]}\n"
                "memo = watch.Memo(); out = []\n"
                "work = {'turn': 'work', 'asked': {'sha': 'a', 'title': 'f1 ask: x'}, 'answered': True, 'last': 'test', 'action': None}\n"
                "for now, answered in ((0, None), (200, 'a'), (220, 'a'), (255, 'a')):\n"
                "    box['facts'] = {'tip': 'a', 'work': 'busy', 'review': 'absent', 'steps': [{'sha': 'a'}]}\n"
                "    box['turn'] = dict(work, answered=bool(answered), turn='work' if answered else 'lead',\n"
                "                       action=None if answered else 'coding-job send f1')\n"
                "    out.append(watch.tick(fl, {'answered_ask': answered} if answered else {}, memo, now))\n"
                "print(json.dumps(out, ensure_ascii=False))\n")
        env = dict(self.env, CODING_TOOLS_CODING_JOB_WATCH_COMMIT_SECONDS="50", CODING_TOOLS_CODING_JOB_WATCH_TALK_SECONDS="999",
                   CODING_TOOLS_CODING_JOB_WATCH_DELIVERY_SECONDS="2")
        done = subprocess.run([sys.executable, "-c", code, self.tmp], cwd=SCRIPTS, env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout.strip().splitlines()[-1])
        self.assertIsNone(got[1], got)  # 답한 바로 그때(200) — 물음 동안 흐른 200초를 세지 않는다
        self.assertIsNone(got[2], got)  # 답한 뒤 20초
        self.assertIn("커밋이 없다", got[3])  # 답한 뒤 55초(문턱 50)

    def test_tick_right_after_the_flow_is_closed_sends_nothing(self):
        # merge·abandon 이 흐름을 닫은(리드 쪽 기록을 지운) 직후의 tick — 앞서 읽은 기록·차례로는 리드 차례(check)여도 보내기 직전에
        # 흐름이 열려 있는지 다시 보고, 닫혔으면 보내지 않고 끝난다(0.4.18: 닫힌 뒤 'coding-job check' 알림이 한 번 왔다)
        code = ("import json, os, sys, types; from coding_job.libs import watch, place\n"
                "rules = json.load(open(place.RULES))\n"
                "box = {'open': True}\n"
                "fl = types.SimpleNamespace(rules=rules, name='f1', lead='l1', lead_worktree=sys.argv[1], local=sys.argv[1],\n"
                "                           record=lambda: {} if box['open'] else None)\n"
                "watch._probe = lambda fl, record: {'tip': 'a', 'work': 'idle', 'review': 'absent', 'steps': [{'sha': 'a'}]}\n"
                "def turns(*a, **k):\n"
                "    box['open'] = False  # 차례를 보는 사이 merge 가 흐름을 닫았다\n"
                "    return {'coding_jobs': [{'turn': 'lead', 'reason': None, 'action': 'coding-job check f1',\n"
                "                             'asked': None, 'answered': False, 'last': 'done'}]}\n"
                "watch.packages.call = turns\n"
                "memo = watch.Memo()\n"
                "got = watch.tick(fl, {}, memo, 0)\n"
                "print(json.dumps([got, memo.closed, os.path.exists(os.path.join(sys.argv[1], 'events.log'))]))\n")
        env = dict(self.env, CODING_TOOLS_CODING_JOB_WATCH_DELIVERY_SECONDS="2")
        done = subprocess.run([sys.executable, "-c", code, self.tmp], cwd=SCRIPTS, env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout.strip().splitlines()[-1]), [None, True, False])

    def test_verify_dead_needs_two_in_a_row(self):
        # 검증이 죽었다(dead)는 내려감처럼 두 번 잇따라 볼 때만 — 막 띄운 러너가 pid 를 적기 전 한 번의 헛 dead 로 알리지 않는다.
        # 통과·실패는 곧바로
        code = ("import json, types; from coding_job.libs import watch, place\n"
                "rules = json.load(open(place.RULES))\n"
                "fl = types.SimpleNamespace(rules=rules, name='f1', lead='l1')\n"
                "facts = {'work': 'idle', 'review': 'absent'}\n"
                "def t(state):\n"
                "    return {'turn': 'lead', 'reason': 'verify-' + state, 'action': 'coding-job check f1 --again',\n"
                "            'asked': None, 'answered': False, 'last': 'check', 'verify': {'state': state, 'tree': 'x'}}\n"
                "memo = watch.Memo()\n"
                "dead = [watch._judge(fl, {}, facts, t('dead'), memo, 0) for _ in range(2)]\n"
                "memo = watch.Memo()\n"
                "flip = [watch._judge(fl, {}, facts, x, memo, 0) for x in (t('dead'), dict(t('dead'), turn='verify', reason=None), t('dead'))]\n"
                "passed = watch._judge(fl, {}, facts, t('passed'), watch.Memo(), 0)\n"
                "print(json.dumps([dead, flip, passed], ensure_ascii=False))\n")
        done = subprocess.run([sys.executable, "-c", code], cwd=SCRIPTS, env=self.env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        dead, flip, passed = json.loads(done.stdout.strip().splitlines()[-1])
        self.assertIsNone(dead[0], dead)
        self.assertEqual(dead[1][0], "verify")
        self.assertEqual(flip, [None, None, None])  # 사이에 도는 중이 끼면 다시 센다
        self.assertEqual(passed[0], "verify")

    def test_rebase_stuck_needs_two_in_a_row(self):
        # 리드 명령(batch open 의 쌓기·rebase·merge)이 긱 작업 경로에서 리베이스를 돌리는 그 잠깐(표지 없는 진행 중 리베이스 —
        # guard 는 rebase other·rebase-stuck)을 한 번 본 것으로 '긱이 리베이스 충돌을 못 풀었다'를 알리지 않는다 — 내려감·검증 dead
        # 처럼 두 번 잇따라 볼 때만. 사이에 리베이스 없음이 끼면 다시 센다
        code = ("import json, os, sys, types; from coding_job.libs import watch, place\n"
                "rules = json.load(open(place.RULES))\n"
                "fl = types.SimpleNamespace(rules=rules, name='f1', lead='l1', lead_worktree=sys.argv[1], local=sys.argv[1],\n"
                "                           record=lambda: {})\n"
                "box = {'rebase': 'other'}\n"
                "watch._probe = lambda fl, record: {'tip': 'a', 'work': 'idle', 'review': 'absent', 'rebase': box['rebase'],\n"
                "                                   'steps': [{'sha': 'a', 'step': 'done'}]}\n"
                "def turns(*a, **k):\n"
                "    if box['rebase']:\n"
                "        t = {'turn': 'lead', 'reason': 'rebase-stuck', 'action': rules['lead_actions']['rebase-stuck']}\n"
                "    else:\n"
                "        t = {'turn': 'none', 'reason': None, 'action': None}\n"
                "    return {'coding_jobs': [dict(t, asked=None, answered=False, last='done')]}\n"
                "watch.packages.call = turns\n"
                "watch.outside_status = lambda *a, **k: None\n"
                "memo = watch.Memo()\n"
                "twice = [watch.tick(fl, {}, memo, n) for n in (0, 15)]\n"
                "memo = watch.Memo()\n"
                "flip = []\n"
                "for n, seen in enumerate(('other', None, 'other')):\n"
                "    box['rebase'] = seen\n"
                "    flip.append(watch.tick(fl, {}, memo, n * 15))\n"
                "print(json.dumps([twice, flip], ensure_ascii=False))\n")
        env = dict(self.env, CODING_TOOLS_CODING_JOB_WATCH_DELIVERY_SECONDS="2")
        done = subprocess.run([sys.executable, "-c", code, self.tmp], cwd=SCRIPTS, env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        twice, flip = json.loads(done.stdout.strip().splitlines()[-1])
        self.assertIsNone(twice[0], twice)  # 리드 명령이 돌리는 리베이스의 한 순간 — 알리지 않는다
        self.assertIn("리베이스 충돌을 못 풀었다", twice[1])
        self.assertEqual(flip, [None, None, None])

    def test_the_watcher_follows_the_turn_table(self):
        # 지켜보기는 차례 판정(guard stop.judge)의 답을 그대로 옮긴다 — 경우 표(guard 시험의 turn_table.py)의 칸마다 알릴 종류를
        # 본다(따로 판정하지 않는다: 확인 창·내려감·쉼·물음·검증 끝 모두 차례의 reason·prompt 로). 내려감은 두 번 잇따라 볼 때
        code = ("import importlib.util, json, sys, types\n"
                "from guard.libs import stop\n"
                "from coding_job.libs import watch, place\n"
                "spec = importlib.util.spec_from_file_location('turn_table', sys.argv[1])\n"
                "table = importlib.util.module_from_spec(spec); spec.loader.exec_module(table)\n"
                "rules = json.load(open(place.RULES))\n"
                "fl = types.SimpleNamespace(rules=rules, name='f1', lead='l1')\n"
                "bad = []\n"
                "for name, view, want in table.cases():\n"
                "    got = stop.judge(rules, view)\n"
                "    heard = [s for s in view['steps'] if s['step'] != 'rebase']\n"
                "    asked = {'sha': heard[-1]['sha'], 'title': 'f1 ask: x'} if heard[-1]['step'] == 'ask' else None\n"
                "    shown = dict((r, 'permission prompt' if view[r] == 'waiting' else None) for r in ('work', 'review'))\n"
                "    t = dict(got, action=stop.action_text(rules, got, 'f1', view['verify']), asked=asked,\n"
                "             answered=view['answered'], verify=view['verify'], stale_token=['work'] if view['stale'] else [],\n"
                "             waiting_for=shown, last=[s['step'] for s in view['steps'] if s['step'] not in ('ask', 'rebase')][-1])\n"
                "    facts = {'work': view['work'], 'review': view['review'], 'waiting_for': shown}\n"
                "    memo = watch.Memo()\n"
                "    record = {'paused': True} if view['paused'] else {}\n"
                "    seen = [watch._judge(fl, record, facts, t, memo, 0) for _ in range(2)]\n"
                "    kind = seen[-1][0] if seen[-1] else None\n"
                "    if kind != want['watch']:\n"
                "        bad.append('%s: %s (기대 %s)' % (name, kind, want['watch']))\n"
                "    if seen[-1] and want['turn'] == 'lead' and seen[-1][0] != 'stale':\n"
                "        assert seen[-1][2] and ('coding-job' in seen[-1][2] or '긱' in seen[-1][2]), (name, seen[-1])\n"
                "print(json.dumps(bad, ensure_ascii=False))\n")
        table = os.path.join(os.path.dirname(TESTS), "guard", "turn_table.py")
        done = subprocess.run([sys.executable, "-c", code, table], cwd=SCRIPTS, env=self.env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout.strip().splitlines()[-1]), [])

    def test_ask_while_a_prompt_waits_keeps_both(self):
        # 창이 먼저(0.4.6) — 창 알림에 답 안 한 물음도 실어 둘 다 잃지 않는다, 문턱 없이 곧바로
        self.env.update({"CODING_TOOLS_CODING_JOB_WATCH_IDLE_SECONDS": "30"})
        self.lead_session()
        self.status_file("l1 gig f1", "waiting:permission prompt")
        self.open_()
        self.gig_commit("f1 ask: 범위가 모호하다", {self.rec("asks.md"): "## 1. 지금 · work\n\n범위가 모호하다\n"})
        until(lambda: any("확인 창" in t for t in self.told()))
        told = [t for t in self.told() if "확인 창" in t][0]
        self.assertIn("답 안 한 물음", told)
        self.assertIn("coding-job send f1", told)

    def test_no_lead_session_waits_quietly_then_tells(self):
        self.status_file("l1 gig f1", "busy-talking")
        self.open_()
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        self.status_file("l1 gig f1", None)
        until(lambda: any("coding-job review f1" in e["text"] for e in self.events()))
        self.assertFalse(self.events()[-1]["delivered"])
        self.lead_session()
        until(lambda: any("coding-job review f1" in t for t in self.told()))


class WatchCommandTest(WatchCase):
    def test_events_only_and_the_foreground_watch_command(self):
        self.env["CODING_TOOLS_CODING_JOB_WATCH_DELIVERY_SECONDS"] = "2"  # 사건 파일과 앞에서 도는 명령으로만
        self.lead_session()
        self.status_file("l1 gig f1", "busy-talking")
        self.open_()
        proc = subprocess.Popen([sys.executable, ENTRY, "watch", "f1"], cwd=self.lead, env=self.env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.addCleanup(lambda: proc.poll() is None and proc.terminate())
        time.sleep(0.6)
        self.assertIsNone(proc.poll())  # 알릴 일이 없으면 기다린다
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        self.status_file("l1 gig f1", None)
        out, err = proc.communicate(timeout=20)
        self.assertEqual(proc.returncode, 0, err)
        self.assertEqual(len(out.strip().splitlines()), 1)
        self.assertIn("coding-job review f1", out)
        self.assertEqual(self.told(), [])  # 소켓에는 쓰지 않았다


class LeadNameTest(WatchCase):
    """리드 이름의 정본은 에이전트 이름이다(리드 세션을 들여 다시 띄우면 등록 이름이 바뀌어 열린 흐름의 알림이
    끊기기 때문). 리드를 띄운 쪽이 세션 환경에 넣은 것(축 사이 약속): STUDIO_AGENT(그 세션의 에이전트 이름)·STUDIO_SEND(이름으로
    글 한 줄을 보내는 명령 줄). 흐름 기록의 lead_agent·lead_send 로 지켜보기가 그 명령에 이름을 넘겨 보낸다 — 등록 이름을 견주지
    않는다. 환경이 없는 손 세션은 지금처럼 홈 등록의 이름으로 찾는다."""

    def setUp(self):
        super().setUp()
        self.sent_log = os.path.join(self.tmp, "sent.log")
        self.env["FAKE_SEND_LOG"] = self.sent_log
        self.send_line = "%s %s" % (shlex.quote(sys.executable), shlex.quote(os.path.join(TESTS, "fake-send")))

    def as_agent(self, name, send=True):
        """플러그인이 띄운 세션의 환경 — 에이전트 이름과(send 면) 보내는 법 명령 줄."""
        self.env["STUDIO_AGENT"] = name
        if send:
            self.env["STUDIO_SEND"] = self.send_line
        else:
            self.env.pop("STUDIO_SEND", None)

    def as_hand(self):
        self.env.pop("STUDIO_AGENT", None)
        self.env.pop("STUDIO_SEND", None)

    def session(self, name, where=None):
        argv = [sys.executable, os.path.join(TESTS, "fake-claude"), "--name", name, "리드"]
        proc = subprocess.Popen(argv, cwd=where or self.lead, env=self.env, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: (proc.poll() is None and proc.terminate(), proc.wait()))
        until(lambda: any(e.get("name") == name and e.get("pid") == proc.pid for e in self.sessions()))
        return proc

    def sent(self):
        if not os.path.exists(self.sent_log):
            return []
        with open(self.sent_log, encoding="utf-8") as f:
            return [json.loads(l) for l in f.read().splitlines() if l.strip()]

    def inbox(self, name):
        path = os.path.join(self.home, "fake-inbox", "%s.log" % name)
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as f:
            return [json.loads(l)["message"]["content"] for l in f.read().splitlines() if l.strip()]

    def record(self):
        with open(os.path.join(self.local, "record.json"), encoding="utf-8") as f:
            return json.load(f)

    def lead_turn(self):
        """긱이 설계를 끝내고 쉰다 → 리드 차례(검토 맡기기)."""
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        self.status_file("l1 gig f1", None)

    def test_open_takes_the_session_agent_name_and_records_how_to_reach_it(self):
        self.as_agent("l1")
        got = self.js("open", "f1", "--requirements", self.req)  # --lead 없이 — 지금 세션의 에이전트 이름
        self.assertEqual(got["branch"], "gig/l1/f1")
        self.assertIn("에이전트", got["lead_check"])
        rec = self.record()
        self.assertEqual((rec["lead"], rec["lead_agent"], rec["lead_send"]), ("l1", "l1", self.send_line))
        self.assertFalse(any("리드를 에이전트" in n for n in got.get("notices") or []), got.get("notices"))

    def test_open_refuses_a_lead_name_that_is_not_the_session_agent(self):
        self.as_agent("lead-a")
        done = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("지금 세션의 에이전트 이름은 lead-a", done.stderr)
        self.assertIn("--lead lead-a", done.stderr)
        self.assertFalse(os.path.exists(self.gig))
        self.assertEqual(git(self.lead, "branch", "--list", "gig/*"), "")

    def test_open_in_a_hand_session_checks_the_running_session_name(self):
        self.as_hand()
        done = self.flow("open", "f1", "--requirements", self.req, ok=False)  # 이름을 정할 길이 없다
        self.assertEqual(done.returncode, 2)
        self.assertIn("--lead", done.stderr)
        self.assertFalse(os.path.exists(self.gig))
        self.session("hand")
        done = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("지금 세션의 이름은 hand", done.stderr)
        self.assertIn("--lead hand", done.stderr)
        self.assertFalse(os.path.exists(self.gig))
        got = self.js("open", "f1", "--requirements", self.req)  # 떠 있는 리드 세션의 이름으로
        self.assertEqual(got["branch"], "gig/hand/f1")
        self.assertTrue(got["lead_check"].startswith("확인함"), got["lead_check"])
        self.assertNotIn("lead_agent", json.load(open(os.path.join(
            self.lead, ".agents", "coding-jobs", ".local", "hand", "f1", "record.json"))))

    def test_agent_lead_is_told_through_the_send_command_by_agent_name(self):
        self.as_agent("l1")
        self.session("l1")
        self.status_file("l1 gig f1", "busy-talking")
        self.js("open", "f1", "--requirements", self.req)
        self.lead_turn()
        until(lambda: any("coding-job review f1" in s["text"] for s in self.sent()))
        first = [s for s in self.sent() if "coding-job review f1" in s["text"]][0]
        self.assertEqual((first["to"], first["from"]), ("l1", "coding-job"))
        self.assertTrue(first["text"].startswith("f1: "), first["text"])  # 머리 [보내는 쪽 → 받는 쪽] 은 보내는 명령이 붙인다
        self.assertEqual(os.path.realpath(first["cwd"]), self.lead)
        self.assertEqual(self.inbox("l1"), [])  # 등록 파일의 소켓에 직접 쓰지 않았다
        until(lambda: any(e["delivered"] and e["via"] == "agent" for e in self.events()))

    def test_restarted_lead_with_a_new_session_name_still_hears_the_open_flow(self):
        """손 세션(등록 이름 l1)이 연 흐름 → 그 세션을 들여 다시 띄워 등록 이름이 lead-a 로 바뀜(환경 STUDIO_AGENT·
        STUDIO_SEND) → 새 세션이 뜰 때 리드 시작 훅이 흐름 기록의 리드 에이전트 칸을 맞추고 지켜보기를 다시 띄운다 → 알림이 닿는다."""
        self.as_hand()
        hand = self.session("l1")
        self.status_file("l1 gig f1", "busy-talking")
        self.open_()
        until(lambda: self.watcher() and self.alive(self.watcher()["pid"]))
        old_watcher = self.watcher()["pid"]
        hand.terminate()
        hand.wait()
        self.as_agent("lead-a")
        self.session("lead-a")  # 플러그인이 같은 홈·같은 자리에서 다시 띄웠다 — 등록 이름이 바뀌었다
        done = subprocess.run([sys.executable, ENTRY, "lead-start"], input=json.dumps(
            {"source": "resume", "cwd": self.lead, "hook_event_name": "SessionStart"}), cwd=self.lead, env=self.env,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        line = json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("lead-a", line)
        self.assertIn("f1", line)
        rec = self.record()
        self.assertEqual((rec["lead"], rec["lead_agent"], rec["lead_send"]), ("l1", "lead-a", self.send_line))
        until(lambda: self.watcher() and self.alive(self.watcher()["pid"]) and self.watcher()["pid"] != old_watcher)
        self.lead_turn()
        until(lambda: any(s["to"] == "lead-a" and "coding-job review f1" in s["text"] for s in self.sent()))
        self.assertFalse(any(not e["delivered"] for e in self.events()), self.events())
        # 같은 것을 다시 맞출 일이 없으면 훅은 조용하다
        again = subprocess.run([sys.executable, ENTRY, "lead-start"], input=json.dumps({"source": "startup", "cwd": self.lead}),
                               cwd=self.lead, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               universal_newlines=True)
        self.assertEqual((again.returncode, again.stdout), (0, ""), again.stderr)

    def test_a_lead_command_also_claims_the_flow_and_without_a_send_line_uses_the_agent_name(self):
        """리드 시작 훅이 없었어도(훅이 켜지기 전 뜬 세션) 리드 자리의 리드 명령(status)이 같은 일을 한다. 보내는 법 명령 줄이
        없는 옛 세션(그 약속 전에 띄운 것)이면 에이전트 이름으로 홈 등록을 찾는다 — 플러그인이 띄운 세션의 등록 이름이 그것이다."""
        self.as_hand()
        hand = self.session("l1")
        self.status_file("l1 gig f1", "busy-talking")
        self.open_()
        hand.terminate()
        hand.wait()
        self.as_agent("lead-a", send=False)
        self.session("lead-a")
        got = self.js("status")
        self.assertTrue(any("lead-a" in n and "f1" in n for n in got.get("notices") or []), got.get("notices"))
        rec = self.record()
        self.assertEqual((rec["lead_agent"], rec.get("lead_send")), ("lead-a", None))
        self.lead_turn()
        until(lambda: any("coding-job review f1" in t for t in self.inbox("lead-a")))
        self.assertTrue(self.inbox("lead-a")[0].startswith("[coding-job → lead-a] f1: "), self.inbox("lead-a"))

    def test_claim_needs_the_lead_seat(self):
        """다른 홈의 세션이 부른 리드 명령은 흐름 기록의 리드 칸을 바꾸지 않는다(리드 자리 — 흐름 기록의 홈과 같은 홈)."""
        self.as_hand()
        self.open_()
        other = os.path.join(self.tmp, "other-home")
        os.makedirs(other)
        self.write(other, ".credentials.json", "{}")
        self.as_agent("intruder")
        self.env["CLAUDE_CONFIG_DIR"] = other
        self.js("status")
        self.assertNotIn("lead_agent", self.record())

    def test_asks_reach_the_agent_lead_too(self):
        """긱 → 리드(asks.md·ask 커밋)도 같은 이름 풀이 — 지켜보기가 같은 보내는 법으로 그 에이전트에게."""
        self.as_agent("l1")
        self.session("l1")
        self.status_file("l1 gig f1", "busy-talking")
        self.js("open", "f1", "--requirements", self.req)
        self.gig_commit("f1 ask: 범위가 모호하다", {self.rec("asks.md"): "## 1. 지금 · work\n\n범위가 모호하다\n"})
        self.status_file("l1 gig f1", None)
        until(lambda: any("물었다" in s["text"] and s["to"] == "l1" for s in self.sent()))


class TuningTest(unittest.TestCase):
    """조절 값(.env.example·.env.production·.env.test) — 열쇠가 셋 다 같고, 코드가 읽는 열쇠와 맞고,
    운영 값이 옮기기 전 코드 상수와 같고, 시험 값이 더 길지 않다."""
    BEFORE = {"CODING_TOOLS_CODING_JOB_GIG_WAIT_SECONDS": 1800.0, "CODING_TOOLS_CODING_JOB_WAIT_POLL_SECONDS": 2.0,  # GIG_WAIT·WAIT_POLL
              "CODING_TOOLS_CODING_JOB_REAUTH_WAIT_SECONDS": 1800.0, "CODING_TOOLS_CODING_JOB_REAUTH_POLL_SECONDS": 5.0,  # REAUTH_WAIT·sleep(5)
              "CODING_TOOLS_CODING_JOB_VERIFY_WAIT_SECONDS": 3600.0, "CODING_TOOLS_CODING_JOB_VERIFY_POLL_SECONDS": 5.0,  # 새로(옮긴 것 아님)
              # 지켜보기 프로세스: 간격 15초, 멈춤 3·5·10분, 되풀이 10분, 전달 1(소켓)·2(사건 파일과 watch 명령만)
              "CODING_TOOLS_CODING_JOB_WATCH_SECONDS": 15.0, "CODING_TOOLS_CODING_JOB_WATCH_IDLE_SECONDS": 180.0,
              "CODING_TOOLS_CODING_JOB_WATCH_TALK_SECONDS": 300.0, "CODING_TOOLS_CODING_JOB_WATCH_COMMIT_SECONDS": 600.0,
              "CODING_TOOLS_CODING_JOB_WATCH_REPEAT_SECONDS": 600.0, "CODING_TOOLS_CODING_JOB_WATCH_DELIVERY_SECONDS": 1.0,
              # 긱이 하위 명령을 돌리는 동안 멈춤(TALK·COMMIT) 알림을 미루는 한계 30분
              "CODING_TOOLS_CODING_JOB_WATCH_COMMAND_SECONDS": 1800.0,
              # 새로(옮긴 것 아님) — 막 띄운 검증 기록을 dead 로 보지 않는 한계(공용 libs/verifyrec.py 가 읽는다)
              "CODING_TOOLS_CODING_JOB_VERIFY_START_SECONDS": 90.0,
              # 새로 — 밖에 맡긴 검증의 상태 명령(verify.status)을 묻는 간격 1분(ssh 를 탈 수 있어 15초 틱보다 길게)
              "CODING_TOOLS_CODING_JOB_WATCH_VERIFY_STATUS_SECONDS": 60.0,
              # 새로 — 상태 명령 한 번의 시간 한계 30초(걸린 ssh 가 지켜보기 전체를 멈췄다, 넘으면 '돌리지 못했다')
              "CODING_TOOLS_CODING_JOB_WATCH_VERIFY_STATUS_LIMIT_SECONDS": 30.0,
              # 새로 — reauth·pause 가 다른 기기의 긱에 닿는지 가리는 한계 15초(넘으면 닿지 못함 — 리드 턴 끝을 막지 않고 밀림)
              "CODING_TOOLS_CODING_JOB_REACH_SECONDS": 15.0,
              # 새로 — 리베이스 뒤 재사용에서 겹침을 넘기기 전 합친 트리 가벼운 검사(verify.reuse_overlap_check) 한 명령의 기본 한계
              # 1시간(잠금 줄을 기다리는 VM 검사도 들어갈 수 있어 넉넉히, 설정 verify.reuse_overlap_seconds 가 있으면 그 값)
              "CODING_TOOLS_CODING_JOB_REUSE_OVERLAP_CHECK_SECONDS": 3600.0}

    def files(self):
        # 플러그인 한 벌 .env.* 에서 이 패키지 몫(열쇠 앞머리 CODING_TOOLS_CODING_JOB_)만
        return dict((name, dict((k, v) for k, v in env_file(os.path.join(SRC, name)).items() if k.startswith("CODING_TOOLS_CODING_JOB_")))
                    for name in (".env.example", ".env.production", ".env.test"))

    def test_three_files_have_the_same_keys(self):
        files = self.files()
        for name, values in files.items():
            self.assertEqual(sorted(values), sorted(files[".env.example"]), name)

    def test_code_reads_exactly_the_example_keys(self):
        used = set()
        # 공용 자리(src/scripts/libs)의 검증 기록 판정도 이 패키지 몫 열쇠를 읽는다(verifyrec — guard 와 같이 쓴다)
        for folder in [os.path.join(PACKAGE_DIR, sub) for sub in ("libs", "commands")] + [os.path.join(SCRIPTS, "libs")]:
            for name in os.listdir(folder):
                if name.endswith(".py"):
                    with open(os.path.join(folder, name), encoding="utf-8") as f:
                        used |= set(re.findall(r"[\"'](CODING_TOOLS_CODING_JOB_[A-Z0-9_]*_SECONDS)[\"']", f.read()))
        self.assertEqual(sorted(used), sorted(self.files()[".env.example"]))

    def test_production_values_are_the_old_constants(self):
        production = self.files()[".env.production"]
        self.assertEqual(dict((k, float(v)) for k, v in production.items()), self.BEFORE)
        self.assertEqual(self.files()[".env.example"], production)

    def test_test_values_are_positive_and_not_longer(self):
        for key, value in self.files()[".env.test"].items():
            self.assertTrue(0 < float(value) <= self.BEFORE[key], key)


class SourceTest(unittest.TestCase):
    def files(self, package, exts=(".py", ".json")):
        root = os.path.join(PACKAGES_DIR, FOLDER.get(package, package))
        for base, dirs, names in os.walk(root):
            dirs[:] = [d for d in dirs if d not in ("tests", "__pycache__")]
            for name in names:
                if name.endswith(exts):
                    with open(os.path.join(base, name), encoding="utf-8") as f:
                        yield os.path.join(base, name), f.read()

    def test_skill_only_in_flow(self):
        found = []
        for base, _, names in os.walk(PLUGIN_ROOT):
            found += [os.path.relpath(os.path.join(base, n), PLUGIN_ROOT) for n in names if n == "SKILL.md"]
        self.assertEqual(found, [os.path.join("src", "skills", "coding-job", "SKILL.md")])
        for package in PACKAGES[1:]:
            with open(os.path.join(PACKAGES_DIR, FOLDER.get(package, package), "README.md"), encoding="utf-8") as f:
                self.assertTrue(f.readline().startswith("이 패키지는"), package)

    def test_no_other_axis(self):
        for package in PACKAGES:
            for path, text in self.files(package, (".py", ".json", ".md")):
                for axis in ("plugins/agents", "plugins/tasks", "plugins/place", "plugins/runbook", "runbook", "PLACE_ROOT",
                             "plugins/duties", "agent-home", "worker-thread", "agent-auth"):
                    self.assertNotIn(axis, text, path)

    def test_no_typing_into_tabs(self):
        for package in PACKAGES:
            for path, text in self.files(package):
                self.assertNotIn("send-keys", text, path)
                self.assertNotRegex(text, r"terminal['\"]?,?\s*['\"]?send\b", path)

    def test_no_forced_delete_anywhere(self):
        """C축 코드 어디에도 강제 삭제가 없다. 금지 목록 데이터(coding-job.json 의 git_blocked, 긱 설정의 deny,
        guard 의 막는 판정)는 줄 끝 표시 '# 금지 목록 데이터' 나 JSON 열쇠로 가려낸다."""
        patterns = [r"branch['\",\s]+-D\b", r"\bbranch\s+-D\b", r"worktree['\",\s]+remove['\",\s]+(--force|-f)\b",
                    r"\brm\s+-[a-zA-Z]*[rR][a-zA-Z]*f|\brm\s+-[a-zA-Z]*f[a-zA-Z]*[rR]", r"rmtree",
                    r"reset['\",\s]+--hard", r"SIGKILL", r"kill\s+-9", r"\"-D\"", r"\"--force\""]
        for package in PACKAGES:
            for path, text in self.files(package, (".py", ".json", ".sh")):
                if path.endswith("coding-job.json"):
                    data = json.loads(text)
                    data.pop("git_blocked")
                    text = json.dumps(data, ensure_ascii=False)
                for number, line in enumerate(text.splitlines(), 1):
                    if "# 금지 목록 데이터" in line:
                        continue
                    for pattern in patterns:
                        self.assertNotRegex(line, pattern, "%s:%d" % (path, number))

    def test_only_flow_calls_packages(self):
        for package in PACKAGES[1:]:
            for path, text in self.files(package, (".py",)):
                for word in ("PLUGIN_DIR", "PACKAGES_DIR", "PLUGIN_ROOT"):
                    self.assertNotIn(word, text, path)
                for other in PACKAGES:
                    if other != package:
                        self.assertNotRegex(text, r"['\"/]%s/main\.py|entry\(['\"]%s" % (other, other), path)
        calls = set()
        for path, text in self.files("coding-job", (".py",)):
            calls.update(re.findall(r"packages\.(?:call|entry)\(\s*\"([a-z]+)\"", text))
        self.assertEqual(calls, set(PACKAGES[1:]))


class LeadSettingsTest(FlowCase):
    """설정 찾는 차례: 환경 변수 → 리드 파일(<리드 작업 경로>/.agents/coding-jobs/<리드>/settings.json) → 공용 파일
    (.agents/coding-jobs/settings.json) → 플러그인 기본. 지금처럼 처음 있는 파일 하나를 통째로 쓴다(키 단위로 겹치지 않는다)."""

    def setUp(self):
        FlowCase.setUp(self)
        self.env.pop("CODING_TOOLS_CODING_JOB_SETTINGS")
        self.shared = os.path.join(self.lead, ".agents", "coding-jobs", "settings.json")
        self.mine = os.path.join(self.lead, ".agents", "coding-jobs", "l1", "settings.json")

    def put(self, path, value):
        self.write(os.path.dirname(path), os.path.basename(path), json.dumps(value))

    def conf(self, lead="l1", ok=True):
        code = ("import json, sys; from coding_job.libs import place; from libs import errors\n"
                "try:\n    print(json.dumps(place.settings(sys.argv[1], sys.argv[2])))\n"
                "except errors.Stop as stop:\n    sys.stderr.write(str(stop)); sys.exit(2)\n")
        done = subprocess.run([sys.executable, "-c", code, self.lead, lead], cwd=SCRIPTS, env=self.env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        if ok:
            self.assertEqual(done.returncode, 0, done.stderr)
            return json.loads(done.stdout)
        return done

    def test_lead_file_only(self):
        self.put(self.mine, {"terminal": "mine", "verify": {"run": ["make", "l1"]}})
        got = self.conf()
        self.assertEqual((got["_file"], got["terminal"], got["verify"]["run"]), (self.mine, "mine", ["make", "l1"]))

    def test_shared_file_only(self):
        self.put(self.shared, {"terminal": "shared"})
        got = self.conf()
        self.assertEqual((got["_file"], got["terminal"]), (self.shared, "shared"))

    def test_lead_file_wins_whole_over_shared(self):
        # 통째로 이긴다: 공용 파일의 submit·confirm 은 섞이지 않으니 run 과 함께 적었다는 오류도 나지 않고,
        # 공용 파일에만 있는 칸(terminal·model)도 물려받지 않는다(리드 파일에 없으면 흐름의 기본값)
        self.put(self.shared, {"terminal": "shared", "model": {"work": "sonnet"},
                               "verify": {"submit": ["submit"], "confirm": ["confirm"]}})
        self.put(self.mine, {"verify": {"run": ["make", "l1"]}})
        got = self.conf()
        self.assertEqual(got["_file"], self.mine)
        with open(os.path.join(SRC, "presets", "settings.json"), encoding="utf-8") as f:
            never = json.load(f)["verify"]["reuse_never"]  # 칸이 없으면 플러그인 기본
        self.assertEqual(got["verify"], {"run": ["make", "l1"], "submit": [], "confirm": [], "status": [], "at": "gig",
                                         "exclude": [], "reuse_never": never, "reuse_overlap_ok": [],
                                         "reuse_overlap_check": [], "reuse_overlap_seconds": None, "narrow": []})
        self.assertNotIn("terminal", got)
        self.assertNotIn("model", got)

    def test_run_with_submit_in_one_file_still_stops_and_names_it(self):
        self.put(self.mine, {"verify": {"run": ["make"], "confirm": ["true"]}})
        done = self.conf(ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("함께 있다", done.stderr)
        self.assertIn(self.mine, done.stderr)

    def test_other_lead_file_is_not_read(self):
        self.put(os.path.join(self.lead, ".agents", "coding-jobs", "l2", "settings.json"), {"terminal": "l2"})
        self.assertTrue(self.conf()["_file"].endswith(os.path.join("presets", "settings.json")))
        self.put(self.shared, {"terminal": "shared"})
        self.assertEqual(self.conf()["_file"], self.shared)
        self.assertEqual(self.conf("l2")["terminal"], "l2")

    def test_env_still_comes_first(self):
        self.put(self.mine, {"terminal": "mine"})
        env = self.write(self.tmp, "env-settings.json", json.dumps({"terminal": "env"}))
        self.env["CODING_TOOLS_CODING_JOB_SETTINGS"] = env
        self.assertEqual(self.conf()["_file"], env)
        # 옛 이름(밖에서 넣는 값 — tools → coding-tools 앞)은 0.9.0 한 판만 읽었다, 이제 읽지 않는다
        old = self.write(self.tmp, "old-env-settings.json", json.dumps({"terminal": "old"}))
        self.env["TOOLS_CODING_JOB_SETTINGS"] = old
        self.assertEqual(self.conf()["_file"], env)
        self.env.pop("CODING_TOOLS_CODING_JOB_SETTINGS")
        self.assertEqual(self.conf()["_file"], self.mine)

    def test_settings_file_name_cannot_be_a_flow_name(self):
        # 리드 폴더는 흐름 기록 자리(<리드>/<흐름>/)이기도 하다 — 흐름 이름에는 '.' 이 없어 settings.json 과 부딪히지 않는다
        done = self.flow("open", "settings.json", "--requirements", self.req, "--lead", "l1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("흐름 이름", done.stderr)

    def test_commands_read_the_lead_file(self):
        # open(긱 설정의 model·terminal)·status(어느 파일)·pass(오류에 어느 파일)가 같은 리드 파일을 읽는다
        self.put(self.shared, {"terminal": "nope", "model": {"work": "haiku", "review": "haiku"}})
        self.put(self.mine, {"terminal": "fake", "model": {"work": "sonnet", "review": "sonnet"},
                             "verify": {"submit": [], "confirm": []}})
        self.until_done()
        with open(os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1", "work-settings.json")) as f:
            self.assertEqual(json.load(f)["model"], "sonnet")
        row = self.js("status")["coding_jobs"][0]
        self.assertEqual(row["settings"], self.mine)
        self.js("check", "f1")
        done = self.flow("pass", "f1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn(self.mine, done.stderr)


class VerifyTest(FlowCase):
    """확인 명령(verify.confirm)이 비면 pass 가 멈춘다 — 검증 없이 넘기려면 --unverified <까닭>."""

    def empty(self, submit=None):
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "verify": {"submit": submit or [], "confirm": []}}))

    def subjects(self):
        return git(self.gig, "log", "--format=%s").splitlines()

    def test_empty_confirm_stops_without_commit(self):
        self.empty()
        self.until_done()
        self.js("check", "f1")
        before = git(self.gig, "rev-parse", "HEAD")
        for extra in ([], ["--note", "손으로 돌림"]):
            done = self.flow("pass", "f1", *extra, ok=False)
            self.assertEqual(done.returncode, 2)
            self.assertIn("verify.confirm", done.stderr)
            self.assertIn(".agents/coding-jobs/settings.json", done.stderr)
            self.assertIn(self.settings, done.stderr)  # 설정을 어디서 찾았나
            self.assertIn("--unverified", done.stderr)
        self.assertEqual(git(self.gig, "rev-parse", "HEAD"), before)

    def test_unverified_commit_and_marks(self):
        self.empty()
        self.until_done()
        self.js("check", "f1")
        got = self.js("pass", "f1", "--unverified", "리드가 흐름 밖에서 돌렸다")
        self.assertTrue(got["unverified"])
        self.assertEqual(got["reason"], "리드가 흐름 밖에서 돌렸다")
        self.assertTrue(any(s.startswith("f1 pass:") and "검증 없이 넘김" in s and "리드가 흐름 밖에서 돌렸다" in s
                            for s in self.subjects()))
        body = git(self.gig, "log", "-1", "--format=%B")
        self.assertIn("검증 없이 넘김: 리드가 흐름 밖에서 돌렸다", body)
        self.assertIn("검증 없이 넘김", "\n".join(got["notices"]))
        row = self.js("status")["coding_jobs"][0]
        self.assertEqual(row["unverified"], "리드가 흐름 밖에서 돌렸다")
        merged = self.js("merge", "f1")
        self.assertEqual(merged["unverified"], "리드가 흐름 밖에서 돌렸다")
        self.assertIn("검증 없이 넘김", "\n".join(merged["notices"]))
        self.assertIn("검증 없이 넘김: 리드가 흐름 밖에서 돌렸다", git(self.lead, "log", "-1", "--format=%B"))

    def test_unverified_needs_reason(self):
        self.empty()
        self.until_done()
        self.js("check", "f1")
        self.assertEqual(self.flow("pass", "f1", "--unverified", "  ", ok=False).returncode, 2)
        self.assertEqual(self.flow("pass", "f1", "--unverified", ok=False).returncode, 2)

    def test_unverified_refused_when_confirm_set(self):
        self.until_done()
        self.js("check", "f1")
        done = self.flow("pass", "f1", "--unverified", "급하다", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("확인 명령이 있다", done.stderr)
        self.assertNotIn("pass:", git(self.gig, "log", "-1", "--format=%s"))

    def test_confirm_zero_and_status_clean(self):
        self.until_done()
        self.js("check", "f1")
        got = self.js("pass", "f1")
        self.assertFalse(got["unverified"])
        self.assertIn("확인 명령 통과", got["why"])
        self.assertIsNone(self.js("status")["coding_jobs"][0]["unverified"])
        self.assertIsNone(self.js("merge", "f1").get("unverified"))

    def test_confirm_failure_stops_even_with_note(self):
        self.write(self.tmp, "settings.json", json.dumps({"verify": {"submit": ["true"], "confirm": ["false"]}}))
        self.until_done()
        self.js("check", "f1")
        self.assertIn("통과 기록이 아직 없다", self.flow("pass", "f1", "--note", "봤다", ok=False).stderr)
        self.assertNotIn("pass:", git(self.gig, "log", "-1", "--format=%s"))

    def test_check_without_submit_says_so(self):
        self.empty()
        self.until_done()
        got = self.js("check", "f1")
        self.assertFalse(got["submitted"])
        self.assertIn("맡기는 명령", "\n".join(got["notices"]))

    def test_open_warns_when_confirm_empty(self):
        self.empty()
        got = self.open_()
        self.assertIn("verify.confirm", "\n".join(got["notices"]))

    def test_open_quiet_when_confirm_set(self):
        got = self.open_()
        self.assertNotIn("verify.confirm", "\n".join(n for n in got["notices"] if not n.startswith("coding-tools 판")))  # 판 알림(VersionNoticeTest)은 빼고 본다

    def lead_side(self, out):
        """verify.at lead — 맡기는·확인 명령이 리드 작업 경로에서 돌며 {repo}·{commit} 을 받는다(그 저장소에서 그 커밋을 읽는다)."""
        line = 'pwd > %s; echo "$1 $2 $CODING_TOOLS_CODING_JOB_REPO" >> %s; git -C "$1" cat-file -e "$2" && git -C "$1" rev-parse refs/coding-job/gig/l1/f1 >> %s'
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "verify": {
            "at": "lead", "submit": ["sh", "-c", line % (out, out, out), "sh", "{repo}", "{commit}"],
            "confirm": ["sh", "-c", 'test "$(git -C "$1" rev-parse refs/coding-job/gig/l1/f1)" = "$2"', "sh", "{repo}", "{commit}"]}}))

    def test_verify_at_lead_runs_in_the_lead_worktree(self):
        out = os.path.join(self.tmp, "where.txt")
        self.lead_side(out)
        self.until_done()
        head = git(self.gig, "rev-parse", "HEAD")
        self.js("check", "f1")
        where, words, ref = open(out).read().splitlines()
        self.assertEqual(os.path.realpath(where), os.path.realpath(self.lead))
        self.assertEqual(words.split(), [self.lead, head, self.lead])
        self.assertEqual(ref, head)  # 긱 커밋을 리드 저장소의 고정 ref 로
        self.js("pass", "f1")
        self.js("merge", "f1")
        self.assertEqual(subprocess.run(["git", "-C", self.lead, "rev-parse", "-q", "--verify", "refs/coding-job/gig/l1/f1"],
                                        stdout=subprocess.PIPE).returncode, 1)  # 합치면 치운다

    def test_verify_at_lead_same_machine_keeps_the_gig_worktree(self):
        # 같은 기기면 긱 작업 경로가 리드 기기에 있다 — {worktree}·CODING_TOOLS_CODING_JOB_WORKTREE 는 지금처럼 넘긴다
        out = os.path.join(self.tmp, "where.txt")
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "verify": {
            "at": "lead", "submit": ["sh", "-c", 'echo "$1 $CODING_TOOLS_CODING_JOB_WORKTREE" > %s' % out, "sh", "{worktree}"],
            "confirm": ["true"]}}))
        self.until_done()
        got = self.js("check", "f1")
        self.assertEqual((got["submitted"], got["at"]), (True, "lead"))
        self.assertEqual(open(out).read().split(), [self.gig, self.gig])

    def test_verify_at_gig_is_the_default(self):
        out = os.path.join(self.tmp, "where.txt")
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "verify": {
            "submit": ["sh", "-c", 'pwd > %s; echo "$1" >> %s' % (out, out), "sh", "{repo}"], "confirm": ["true"]}}))
        self.until_done()
        self.js("check", "f1")
        where, repo = open(out).read().splitlines()
        self.assertEqual(os.path.realpath(where), os.path.realpath(self.gig))
        self.assertEqual(repo, self.lead)  # 같은 기기면 긱 커밋을 가진 저장소는 리드 저장소
        self.assertEqual(subprocess.run(["git", "-C", self.lead, "rev-parse", "-q", "--verify", "refs/coding-job/gig/l1/f1"],
                                        stdout=subprocess.PIPE).returncode, 1)  # gig 길은 ref 를 만들지 않는다

    def test_verify_at_must_be_gig_or_lead_and_not_with_run(self):
        for verify, words in (({"at": "there", "confirm": ["true"]}, "verify.at"),
                              ({"at": "lead", "run": ["true"]}, "verify.at")):
            self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "verify": verify}))
            done = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", ok=False)
            self.assertEqual(done.returncode, 2, done.stderr)
            self.assertIn(words, done.stderr)


class OutsideStatusTest(WatchCase):
    """밖에 맡기는 길의 상태 명령(verify.status) — 지켜보기가 check 뒤 간격마다 묻고, '도는 중' 아닌 답이 처음 오면 리드에
    verify 사건을 한 번 보낸다(밖에서 검사가 끝나도 리드가 알 수 있게). 종료 코드 약속:
    0 통과·10 실패·11 도는 중·12 죽음, 그 밖(126·127·셸 오류·ssh 255 등)은 '상태 명령을 돌리지 못했다'. 판정은 그대로 pass 의
    verify.confirm 뿐이다."""

    def setUp(self):
        super().setUp()
        self.env["CODING_TOOLS_CODING_JOB_WATCH_VERIFY_STATUS_SECONDS"] = "0.3"
        self.code = os.path.join(self.tmp, "status.code")
        self.line = os.path.join(self.tmp, "status.line")
        self.calls = os.path.join(self.tmp, "status.calls")
        self.answer(11, "VM 검사 도는 중")

    def answer(self, code, line=""):
        self.write(self.tmp, "status.line", line)
        self.write(self.tmp, "status.code", "%d\n" % code)

    def conf(self, status=True, confirm=("true",), **more):
        verify = {"submit": ["true"], "confirm": list(confirm)}
        if status:
            verify["status"] = ["sh", "-c", 'echo "$1 $2" >> %s; cat %s; echo; echo 둘째 줄; exit "$(cat %s)"'
                                % (self.calls, self.line, self.code), "sh", "{tree}", "{commit}"]
        verify.update(more)
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "verify": verify}))

    def ncalls(self):
        try:
            with open(self.calls, encoding="utf-8") as f:
                return len(f.read().splitlines())
        except OSError:
            return 0

    def ends(self):
        return [t for t in self.told() if "밖에 맡긴 검증이 끝났다" in t]

    def checked(self):
        self.lead_session()
        self.until_done()
        got = self.js("check", "f1")
        self.assertTrue(got["submitted"])
        return got

    def test_end_is_told_once_with_the_first_line_and_status_shows_it(self):
        self.conf()
        self.checked()
        until(lambda: self.ncalls() >= 2)  # 도는 중(11)이면 알리지 않고 계속 묻는다
        self.assertEqual(self.ends(), [])
        tree, commit = open(self.calls, encoding="utf-8").read().splitlines()[0].split()
        self.assertEqual(commit, git(self.gig, "rev-parse", "HEAD~1"))  # 맡긴 커밋(check 빈 커밋 바로 앞)
        self.assertRegex(tree, r"^[0-9a-f]{40}$")
        row = self.js("status")["coding_jobs"][0]
        self.assertEqual((row["verify"]["state"], row["verify"]["source"]), ("running", "verify.status"))
        self.answer(0, "VM 검사 통과 545초")
        until(lambda: self.ends())
        told = self.ends()[0]
        self.assertTrue(told.startswith("[coding-job → l1] f1: 밖에 맡긴 검증이 끝났다(통과"), told)
        self.assertIn("VM 검사 통과 545초", told)
        self.assertNotIn("둘째 줄", told)  # 첫 줄만
        self.assertIn("coding-job pass f1", told)
        until(lambda: any(e["kind"] == "verify" and e["text"] == told for e in self.events()))  # 사건 줄은 보낸 뒤에 쓴다
        settled = self.ncalls()
        time.sleep(1.2)  # 끝을 알린 뒤에는 더 묻지도 다시 알리지도 않는다
        self.assertEqual(len(self.ends()), 1, self.told())
        self.assertEqual(self.ncalls(), settled)
        row = self.js("status")["coding_jobs"][0]
        self.assertEqual(row["verify"]["state"], "passed")
        self.assertEqual(row["verify"]["exit_code"], 0)
        self.assertEqual(row["verify"]["line"], "VM 검사 통과 545초")
        self.assertEqual(row["turn"], "verify")  # 차례 판정은 그대로(상태 명령은 알림만) — pass 를 부르는 것은 리드
        self.js("pass", "f1")
        self.js("merge", "f1")
        self.assertFalse(os.path.exists(self.local), os.listdir(self.local) if os.path.isdir(self.local) else None)

    def test_status_passed_does_not_replace_confirm(self):
        self.conf(confirm=("false",))
        self.checked()
        self.answer(0, "통과")
        until(lambda: self.ends())
        done = self.flow("pass", "f1", ok=False)
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertIn("통과 기록이 아직 없다", done.stderr)
        self.assertNotIn("pass:", git(self.gig, "log", "-1", "--format=%s"))

    def test_failed_then_check_again_is_watched_anew_and_dead_is_told(self):
        self.conf()
        self.checked()
        self.answer(10, "시험 3개 실패")
        until(lambda: self.ends())
        self.assertIn("실패", self.ends()[0])
        self.assertIn("시험 3개 실패", self.ends()[0])
        self.assertIn("coding-job check f1", self.ends()[0])
        self.answer(11)
        self.js("check", "f1")  # 다시 맡긴다 — 새 check 커밋이라 새로 본다
        until(lambda: self.ncalls() >= 4)
        self.assertEqual(len(self.ends()), 1)
        self.answer(12)
        until(lambda: len(self.ends()) >= 2)
        self.assertIn("죽음", self.ends()[1])
        self.assertEqual(self.js("status")["coding_jobs"][0]["verify"]["state"], "dead")

    def test_status_that_cannot_run_is_told_once_and_asked_again(self):
        self.conf()
        self.checked()
        self.answer(127)
        unrun = lambda: [t for t in self.told() if "상태 명령" in t and "돌리지 못했다" in t]
        until(lambda: unrun())
        self.assertIn("127", unrun()[0])
        self.assertEqual(self.ends(), [])  # 끝으로 치지 않는다
        until(lambda: any(e["kind"] == "verify-status" for e in self.events()))  # 사건 줄은 보낸 뒤에 쓴다
        self.answer(3)  # 정의 밖 코드도 같은 무리 — 이미 알렸으니 되풀이하지 않는다
        start = self.ncalls()
        until(lambda: self.ncalls() >= start + 3)
        self.assertEqual(len(unrun()), 1, self.told())
        row = self.js("status")["coding_jobs"][0]
        self.assertIn("3", row["verify"]["error"])
        self.answer(0, "통과")
        until(lambda: self.ends())

    def test_no_status_keeps_the_old_quiet(self):
        self.conf(status=False)
        self.checked()
        time.sleep(1.0)
        self.assertEqual(self.ends(), [])
        self.assertFalse(os.path.exists(os.path.join(self.local, "verify-status.json")))
        self.assertEqual(self.js("status")["coding_jobs"][0]["verify"]["state"], "none")

    def test_open_and_check_say_when_outside_has_no_status(self):
        self.conf(status=False)
        line = "밖에 맡긴 검증의 끝을 알릴 길이 없다(verify.status)"
        self.assertIn(line, "\n".join(self.open_()["notices"]))
        self.until_done_after_open()
        self.assertIn(line, "\n".join(self.js("check", "f1")["notices"]))

    def until_done_after_open(self):
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        self.js("review", "f1")
        self.gig_commit("f1 plan-review: 통과", {self.rec("plan-review.md"): "## 판정\n\n통과\n\n## 지적\n\n- P1 · 좋음 · 경계\n"})
        self.js("resume", "f1")
        self.gig_commit("f1 plan: 처리", {self.rec("plan.md"): plan_text(handling="- P1 · 안 고침 · 범위 밖")})
        self.gig_commit("f1 test: #1 시험", {"test_calc.py": "from calc import add\n"})
        self.gig_commit("f1 run: #1 구현", {"calc.py": "def add(a, b):\n    return a + b\n",
                                           self.rec("plan.md"): plan_text("x", "- P1 · 안 고침 · 범위 밖")})
        self.gig_commit("f1 review: 지적 없음", {
            self.rec("reviewers/behavior.md"): "## 지적\n\n- 없음\n", self.rec("reviewers/docs.md"): "## 지적\n\n- 없음\n",
            self.rec("review.md"): "## 지적\n\n- 없음\n\n## 처리\n\n- 없음\n"})
        self.gig_commit("f1 done: 끝", {self.rec("retro.md"): "## 요구 대조\n\n- R1 → calc.py\n"})

    def test_quiet_when_status_set_or_not_outside(self):
        line = "밖에 맡긴 검증의 끝을 알릴 길이 없다"  # 낱말 verify.status 는 판 바뀐 것 알림(changes.json)에도 실린다
        self.conf()
        self.assertNotIn(line, "\n".join(self.open_()["notices"]))
        for name, verify in (("f2", {"run": ["true"]}), ("f3", {})):  # 흐름이 직접 돌리는 길·검증 없음에는 알리지 않는다
            self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "verify": verify}))
            got = self.js("open", name, "--requirements", self.req, "--lead", "l1")
            self.assertNotIn(line, "\n".join(got["notices"]), name)

    def test_undelivered_end_is_sent_once_when_the_lead_comes_back_without_asking_again(self):
        # 리드 세션이 없어 끝 알림을 못 보냈다 — 상태 명령을 다시 부르지 않고, 미전달 사건도 한 줄만, 리드가 생기면 한 번만 간다
        # (같은 틱의 '알릴 일 없음' 가지가 못 보낸 글을 지워 간격마다 상태 명령을 다시 부르고 미전달 줄이 쌓였다)
        self.conf()
        self.answer(0, "통과")
        self.until_done()
        self.js("check", "f1")
        undelivered = lambda: [e for e in self.events() if e["kind"] == "verify" and not e["delivered"]]
        until(lambda: undelivered())
        asked = self.ncalls()
        time.sleep(1.2)  # 간격(0.3초) 네 번 남짓
        self.assertEqual(self.ncalls(), asked)
        self.assertEqual(len(undelivered()), 1, self.events())
        self.lead_session()
        until(lambda: self.ends())
        time.sleep(0.8)
        self.assertEqual(len(self.ends()), 1, self.told())
        self.assertEqual(self.ncalls(), asked)
        self.assertEqual(self.js("status")["coding_jobs"][0]["verify"]["state"], "passed")

    def test_hung_status_is_cut_at_the_limit_and_counted_unrun(self):
        # 상태 명령이 걸려(ssh 가 멎음 등) 돌아오지 않으면 시간 한계에서 끊고(자식까지) '돌리지 못했다'로 센다 — 지켜보기가 멎지 않는다
        self.env["CODING_TOOLS_CODING_JOB_WATCH_VERIFY_STATUS_LIMIT_SECONDS"] = "0.5"
        self.conf()
        mark = "31.7%d" % os.getpid()
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "verify": {
            "submit": ["true"], "confirm": ["true"],
            "status": ["sh", "-c", "echo x >> %s; sleep %s; exit 0" % (self.calls, mark)]}}))
        self.checked()
        unrun = lambda: [t for t in self.told() if "상태 명령" in t and "돌리지 못했다" in t]
        until(lambda: unrun(), seconds=15)
        self.assertIn("시간 한계", unrun()[0])
        self.assertEqual(self.ends(), [])
        self.assertGreaterEqual(self.ncalls(), 2)
        pid = self.watcher()["pid"]
        os.kill(pid, 15)  # 지켜보기가 끝난 뒤에는 끊긴 상태 명령의 자식(sleep)도 남지 않는다
        until(lambda: not self.alive(pid), seconds=5)
        ps = lambda:subprocess.run(["ps", "-ww", "-A", "-o", "command="], stdout=subprocess.PIPE, universal_newlines=True).stdout
        until(lambda: ("sleep %s" % mark) not in ps(), seconds=5)

    def test_stop_while_status_hangs_leaves_no_second_watcher(self):
        # 상태 명령이 걸린 사이 내리고(stop) 곧바로 붙인다(ensure — keep_watch 의 차례) — 옛 지켜보기는 stop 이 돌아올 때 이미
        # 없고(상태 명령을 묶음째 끊고 끝난다), 지켜보기는 하나만 돈다(SIGTERM 뒤 5초만 기다려 한계 30초의 상태 명령
        # 중인 옛 것과 새 것이 함께 돌았다)
        self.env["CODING_TOOLS_CODING_JOB_WATCH_VERIFY_STATUS_LIMIT_SECONDS"] = "60"
        mark = "41.9%d" % os.getpid()
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "verify": {
            "submit": ["true"], "confirm": ["true"],
            "status": ["sh", "-c", "echo x >> %s; sleep %s; exit 0" % (self.calls, mark)]}}))
        self.checked()
        until(lambda: self.ncalls() >= 1, seconds=15)
        old = self.watcher()["pid"]
        self.conf()  # 새 지켜보기의 상태 명령은 곧 답한다(도는 중) — 걸린 것은 옛 것의 한 번뿐
        code = ("import json, sys, time; from coding_job.libs import watch, place\n"
                "fl = place.Flow(place.rules(), sys.argv[1], 'l1', 'f1')\n"
                "old = watch._read_json(watch._path(fl, 'watch.json'))\n"
                "start = time.time(); watch.stop(fl); took = time.time() - start\n"
                "gone = not watch.alive(fl, old)\n"
                "new = watch.ensure(fl)\n"
                "print(json.dumps([took, gone, new and new['pid']]))\n")
        done = subprocess.run([sys.executable, "-c", code, self.lead], cwd=SCRIPTS, env=self.env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        took, gone, new = json.loads(done.stdout.strip().splitlines()[-1])
        self.assertTrue(gone, "stop 뒤에도 옛 지켜보기(%d)가 산다(%.1f초)" % (old, took))
        self.assertNotEqual(new, old)
        ps = lambda: subprocess.run(["ps", "-A", "-ww", "-o", "command="], stdout=subprocess.PIPE,
                                    universal_newlines=True).stdout
        watchers = [l for l in ps().splitlines() if "watcher.py" in l and self.local in l]
        self.assertEqual(len(watchers), 1, watchers)
        until(lambda: ("sleep %s" % mark) not in ps(), seconds=10)  # 옛 것이 걸려 있던 상태 명령도 남지 않는다

    def test_status_and_other_notice_each_keep_their_own_pending(self):
        # 리드 세션이 없는 동안 확인 창 알림과 상태 명령의 끝 알림이 함께 걸렸다 — 리드가 생기면 둘 다 한 번씩(창 알림이 먼저 — 상태
        # 명령은 판정 뒤에 돈다), 상태 명령은 한 번만 부른다(한 칸을 같이 써서 하나는 덮이고 하나는 두 번 갔다)
        code = ("import json, os, sys, types; from coding_job.libs import watch, place, work\n"
                "from libs.errors import Stop\n"
                "rules = json.load(open(place.RULES))\n"
                "local = sys.argv[1]\n"
                "box = {'up': False}; log = []\n"
                "fl = types.SimpleNamespace(rules=rules, name='f1', lead='l1', lead_worktree=local, local=local,\n"
                "                           records_root=None, record=lambda: {})\n"
                "record = {'lead_agent': 'l1', 'lead_send': ['x']}\n"
                "turn = {'turn': 'verify', 'last': 'check', 'reason': None, 'verify': {'state': 'none'},\n"
                "        'steps': [{'step': 'check', 'sha': 'c1'}], 'prompt': 'work', 'waiting_for': {'work': 'Bash'}}\n"
                "watch._probe = lambda fl, record: {'tip': 'a', 'work': 'busy', 'review': 'absent', 'steps': [{'sha': 'a'}]}\n"
                "watch.packages.call = lambda *a, **k: {'coding_jobs': [turn]}\n"
                "def send_to(send, agent, body, sender, cwd=None):\n"
                "    if not box['up']:\n"
                "        raise Stop('리드 세션이 없다')\n"
                "    log.append(['sent', body])\n"
                "watch.place.send_to = send_to\n"
                "watch.place.settings = lambda *a: {'_file': 'settings.json', 'verify': {'status': ['x'], 'at': 'gig'}}\n"
                "watch.place.verify_way = lambda conf: 'outside'\n"
                "work.check_body = lambda fl, sha: ('t' * 40, 'c' * 40)\n"
                "def status(*a, **k):\n"
                "    log.append(['status'])\n"
                "    return {'state': 'passed', 'exit_code': 0, 'line': '통과', 'why': None}\n"
                "work.outside_status = status\n"
                "memo = watch.Memo()\n"
                "for now, up in ((0, False), (2, False), (3, True), (4, True), (10, True)):\n"
                "    box['up'] = up\n"
                "    watch.tick(fl, record, memo, now)\n"
                "events = [json.loads(l) for l in open(os.path.join(local, 'events.log'))]\n"
                "print(json.dumps([log, events], ensure_ascii=False))\n")
        env = dict(self.env, CODING_TOOLS_CODING_JOB_WATCH_VERIFY_STATUS_SECONDS="1", CODING_TOOLS_CODING_JOB_WATCH_IDLE_SECONDS="1",
                   CODING_TOOLS_CODING_JOB_WATCH_REPEAT_SECONDS="60", CODING_TOOLS_CODING_JOB_WATCH_DELIVERY_SECONDS="1")
        done = subprocess.run([sys.executable, "-c", code, self.tmp], cwd=SCRIPTS, env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        log, events = json.loads(done.stdout.strip().splitlines()[-1])
        self.assertEqual(sum(1 for x in log if x == ["status"]), 1, log)
        sent = [x[1] for x in log if x[0] == "sent"]
        self.assertEqual(sum(1 for s in sent if "확인 창" in s), 1, sent)
        self.assertEqual(sum(1 for s in sent if "밖에 맡긴 검증이 끝났다" in s), 1, sent)
        self.assertIn("확인 창", sent[0])
        self.assertEqual(sum(1 for e in events if e["kind"] == "verify" and not e["delivered"]), 1, events)

    def test_status_does_not_bring_back_a_flow_closed_while_it_ran(self):
        # 상태 명령이 도는 사이 abandon·merge 가 흐름 기록 자리를 치웠다 — 본 것을 저장하며 그 자리를 되살리지 않는다
        code = ("import json, os, shutil, sys, types; from coding_job.libs import watch, place, work\n"
                "rules = json.load(open(place.RULES))\n"
                "local = os.path.join(sys.argv[1], 'flow-local'); os.makedirs(local)\n"
                "box = {'open': True}\n"
                "fl = types.SimpleNamespace(rules=rules, name='f1', lead='l1', lead_worktree=sys.argv[1], local=local,\n"
                "                           records_root=None, record=lambda: {} if box['open'] else None)\n"
                "turn = {'turn': 'verify', 'last': 'check', 'reason': None, 'verify': {'state': 'none'},\n"
                "        'steps': [{'step': 'check', 'sha': 'c1'}]}\n"
                "watch._probe = lambda fl, record: {'tip': 'a', 'work': 'idle', 'review': 'absent', 'steps': [{'sha': 'a'}]}\n"
                "watch.packages.call = lambda *a, **k: {'coding_jobs': [turn]}\n"
                "watch.place.settings = lambda *a: {'_file': 'settings.json', 'verify': {'status': ['x'], 'at': 'gig'}}\n"
                "watch.place.verify_way = lambda conf: 'outside'\n"
                "work.check_body = lambda fl, sha: ('t' * 40, 'c' * 40)\n"
                "def status(*a, **k):\n"
                "    box['open'] = False; shutil.rmtree(local)  # 도는 사이 흐름이 닫혔다\n"
                "    return {'state': 'running', 'exit_code': 11, 'line': None, 'why': None}\n"
                "work.outside_status = status\n"
                "memo = watch.Memo()\n"
                "watch.tick(fl, {}, memo, 0)\n"
                "print(json.dumps([os.path.exists(local), memo.closed]))\n")
        env = dict(self.env, CODING_TOOLS_CODING_JOB_WATCH_DELIVERY_SECONDS="2")
        done = subprocess.run([sys.executable, "-c", code, self.tmp], cwd=SCRIPTS, env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout.strip().splitlines()[-1]), [False, True])

    def test_settings_shape(self):
        for verify, word in (({"run": ["true"], "status": ["true"]}, "verify.status"),
                             ({"submit": ["true"], "confirm": ["true"], "status": "true"}, "verify.status")):
            self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "verify": verify}))
            done = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", ok=False)
            self.assertEqual(done.returncode, 2, done.stderr)
            self.assertIn(word, done.stderr)


class WaitTest(FlowCase):
    """긱이 쉬길 요구하는 명령(review·resume·check·merge)의 --wait [초]."""

    def busy(self, on=True):
        status = os.path.join(self.home, "fake-status")
        os.makedirs(status, exist_ok=True)
        path = os.path.join(status, "l1 gig f1")
        if on:
            self.write(self.home, "fake-status/l1 gig f1", "busy")
        elif os.path.exists(path):
            os.remove(path)
        time.sleep(0.6)

    def later_idle(self, seconds):
        import threading
        timer = threading.Timer(seconds, self.busy, args=(False,))
        timer.start()
        self.addCleanup(timer.cancel)

    def planned(self):
        self.open_()
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})

    def test_without_option_refused_with_hint(self):
        self.planned()
        self.busy()
        done = self.flow("review", "f1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("아직 일한다", done.stderr)
        self.assertIn("--wait", done.stderr)

    def test_review_wait_continues_when_gig_rests(self):
        self.planned()
        self.busy()
        self.later_idle(1.0)
        started = time.time()
        got = self.js("review", "f1", "--wait", "30")
        self.assertEqual(got["gig"], "l1 gig f1 review")
        self.assertLess(time.time() - started, 25)
        self.assertEqual(git(self.gig, "log", "-1", "--format=%s"), "f1 plan-review-ask: 설계 검토를 리뷰 긱에 맡김")

    def test_wait_without_seconds_uses_default(self):
        self.planned()
        self.busy()
        self.later_idle(1.0)
        self.assertEqual(self.js("review", "f1", "--wait")["gig"], "l1 gig f1 review")

    def test_wait_limit_stops(self):
        self.planned()
        self.busy()
        done = self.flow("review", "f1", "--wait", "1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("1초 안에 쉬지 않았다", done.stderr)
        self.assertNotIn("plan-review-ask", git(self.gig, "log", "-1", "--format=%s"))

    def test_check_wait(self):
        self.until_done()
        self.busy()
        self.assertIn("--wait", self.flow("check", "f1", ok=False).stderr)
        self.later_idle(1.0)
        self.assertEqual(self.js("check", "f1", "--wait", "30")["flow"], "f1")

    def test_merge_wait(self):
        self.until_done()
        self.js("check", "f1")
        self.js("pass", "f1")
        self.busy()
        done = self.flow("merge", "f1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("--wait", done.stderr)
        self.later_idle(1.0)
        self.assertIn("fast-forward 합침", self.js("merge", "f1", "--wait", "30")["steps"])

    def test_merge_and_resume_take_wait(self):
        for command in ("merge", "resume"):
            done = self.flow(command, "f1", "--wait", "x", ok=False)
            self.assertEqual(done.returncode, 2)
            self.assertIn("invalid int", done.stderr)


class RebaseTest(FlowCase):
    """coding-job rebase — 리드가 긱 브랜치를 리드 머리 위로 미리 올리고, 부딪히면 되돌리지 않고 긱에게 충돌 풀기를 넘긴다."""

    busy = WaitTest.busy
    later_idle = WaitTest.later_idle

    def lead_commit(self, rel, text):
        self.write(self.lead, rel, text)
        git(self.lead, "add", "-A")
        git(self.lead, "commit", "-qm", "lead %s" % rel)
        return git(self.lead, "rev-parse", "HEAD")

    def local(self, name):
        return os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1", name)

    def gig_hook(self, command):
        work = json.load(open(self.local("work-settings.json")))
        line = work["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": self.gig})
        return subprocess.run(shlex.split(line), input=payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, env=self.env)

    def rebasing(self):
        gd = git(self.gig, "rev-parse", "--absolute-git-dir")
        return os.path.isdir(os.path.join(gd, "rebase-merge")) or os.path.isdir(os.path.join(gd, "rebase-apply"))

    def test_clean_rebase_records_and_notices(self):
        self.until_done()
        self.js("check", "f1")
        self.js("pass", "f1")
        base = git(self.gig, "merge-base", "HEAD", "main")
        onto = self.lead_commit("lead.txt", "x")
        got = self.js("rebase", "f1")
        self.assertTrue(got["rebased"])
        self.assertFalse(got["conflict"])
        self.assertEqual(git(self.gig, "merge-base", "HEAD", "main"), onto)
        self.assertEqual(git(self.gig, "log", "-1", "--format=%s"), "f1 rebase: %s → %s" % (base[:7], onto[:7]))
        self.assertTrue(any("pass" in n and "무효" in n for n in got["notices"]), got["notices"])
        status = self.js("status")["coding_jobs"][0]
        self.assertEqual((status["last"], status["rebase"]), ("pass", None))
        self.assertIn("pass 가 무효", self.flow("merge", "f1", ok=False).stderr)
        self.js("check", "f1")
        self.js("pass", "f1")
        done = self.js("merge", "f1")
        self.assertIn("리베이스(할 것 없음)", done["steps"])

    def test_already_on_top(self):
        self.open_()
        got = self.js("rebase", "f1")
        self.assertFalse(got["rebased"])
        self.assertIn("이미", got["note"])
        self.assertEqual(git(self.gig, "log", "-1", "--format=%s"), "f1 req: 더하기 함수")

    def test_busy_gig_refused_or_waits(self):
        self.open_()
        self.lead_commit("lead.txt", "x")
        self.busy()
        done = self.flow("rebase", "f1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("--wait", done.stderr)
        self.later_idle(1.0)
        self.assertTrue(self.js("rebase", "f1", "--wait", "30")["rebased"])

    def test_conflict_handed_to_gig_then_resolved(self):
        self.until_done()
        self.js("check", "f1")
        self.js("pass", "f1")
        base = git(self.gig, "merge-base", "HEAD", "main")
        onto = self.lead_commit("calc.py", "lead version\n")
        got = self.js("rebase", "f1")
        self.assertTrue(got["conflict"])
        self.assertEqual(got["files"], ["calc.py"])
        self.assertEqual(got["send_to"], "l1 gig f1")
        for word in ("calc.py", "git rebase --continue", "git rebase --abort", "f1 rebase:"):
            self.assertIn(word, got["text"])
        self.assertTrue(self.rebasing())
        status = self.js("status")["coding_jobs"][0]
        self.assertEqual((status["rebase"], status["turn"]), ("flow", "lead"))
        self.assertIn("못 풀었다", status["action"])
        self.busy()
        status = self.js("status")["coding_jobs"][0]
        self.assertEqual(status["turn"], "work")
        self.assertIn("리베이스 충돌 — 긱 차례", status["action"])
        self.busy(False)
        self.assertIn("리베이스가 진행 중", self.flow("merge", "f1", ok=False).stderr)
        self.assertIn("리베이스가 진행 중", self.flow("rebase", "f1", ok=False).stderr)
        # 긱 울타리(실제 훅 줄): 진행 중인 흐름 리베이스에서만 이어 가기·되돌리기·파일 고르기
        for command in ("GIT_EDITOR=true git rebase --continue", "git rebase --abort", "git checkout --theirs -- calc.py"):
            self.assertEqual(self.gig_hook(command).returncode, 0, command)
        for command in ("git rebase --skip", "git rebase main", "git checkout main", "git push"):
            self.assertEqual(self.gig_hook(command).returncode, 2, command)
        # 긱이 푼다(두 쪽을 합쳐 — 코드 트리가 pass 때와 달라진다)
        self.write(self.gig, "calc.py", "def add(a, b):\n    return a + b\n# lead version\n")
        git(self.gig, "add", "calc.py")
        done = subprocess.run(["git", "-C", self.gig, "rebase", "--continue"], stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, env=dict(os.environ, GIT_EDITOR="true"))
        self.assertEqual(done.returncode, 0, done.stderr)
        title = "f1 rebase: %s → %s, 충돌 1파일을 긱이 풂" % (base[:7], onto[:7])
        self.assertEqual(self.gig_hook("git commit --allow-empty -m '%s'" % title).returncode, 0)
        self.gig_commit(title)
        status = self.js("status")["coding_jobs"][0]
        self.assertEqual((status["rebase"], status["last"]), (None, "pass"))
        self.assertEqual(self.flow("inspect", cwd=self.gig).returncode, 0)
        self.assertIn("pass 가 무효", self.flow("merge", "f1", ok=False).stderr)
        self.js("check", "f1")
        self.js("pass", "f1")
        got = self.js("merge", "f1")
        self.assertIn("리베이스(할 것 없음)", got["steps"])
        self.assertIn("fast-forward 합침", got["steps"])

    def test_abort_returns_to_step_and_lead_settles(self):
        self.until_done()
        self.lead_commit("calc.py", "lead version\n")
        before = git(self.gig, "rev-parse", "HEAD")
        self.assertTrue(self.js("rebase", "f1")["conflict"])
        git(self.gig, "rebase", "--abort")
        self.assertEqual(git(self.gig, "rev-parse", "HEAD"), before)
        status = self.js("status")["coding_jobs"][0]
        self.assertEqual((status["rebase"], status["last"]), (None, "done"))
        self.assertEqual(self.gig_hook("git commit --allow-empty -m 'f1 rebase: a → b'").returncode, 2)

    def test_resolved_without_record_lead_records(self):
        self.until_done()
        self.lead_commit("calc.py", "lead version\n")
        self.assertTrue(self.js("rebase", "f1")["conflict"])
        self.write(self.gig, "calc.py", "def add(a, b):\n    return a + b\n")
        git(self.gig, "add", "calc.py")
        subprocess.run(["git", "-C", self.gig, "rebase", "--continue"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       env=dict(os.environ, GIT_EDITOR="true"), check=True)
        got = self.js("rebase", "f1")
        self.assertFalse(got["rebased"])
        self.assertIn("기록은 리드가", git(self.gig, "log", "-1", "--format=%s"))
        self.assertTrue(git(self.gig, "log", "-1", "--format=%s").startswith("f1 rebase: "))
        # 짝 표 — 충돌로 내용이 바뀐 커밋(calc.py 를 만든 run)도 같은 제목으로 짝이 된다
        run = [l.split(" ", 1)[0] for l in git(self.gig, "log", "--format=%H %s").splitlines() if l.endswith(" f1 run: #1 구현")][0]
        self.assertRegex(git(self.gig, "log", "-1", "--format=%b"), r"[0-9a-f]{40} → %s f1 run: #1 구현" % run)

    def test_gig_recorded_rebase_gets_pair_table_from_lead(self):
        """긱이 풀고 기록까지 남긴 리베이스 — 리드의 다음 rebase 가 짝 표만 빈 기록으로 더한다."""
        self.until_done()
        self.lead_commit("calc.py", "lead version\n")
        self.assertTrue(self.js("rebase", "f1")["conflict"])
        self.write(self.gig, "calc.py", "def add(a, b):\n    return a + b\n")
        git(self.gig, "add", "calc.py")
        subprocess.run(["git", "-C", self.gig, "rebase", "--continue"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       env=dict(os.environ, GIT_EDITOR="true"), check=True)
        self.gig_commit("f1 rebase: a → b, 충돌 1파일을 긱이 풂")
        got = self.js("rebase", "f1")
        self.assertIn("rebase 짝 표 기록 커밋(긱이 푼 리베이스)", got["steps"])
        self.assertIn("커밋 짝 표", git(self.gig, "log", "-1", "--format=%s"))
        self.assertIn("f1 run: #1 구현", git(self.gig, "log", "-1", "--format=%b"))

    # ── diff 에 UTF-8 이 아닌 바이트가 든 흐름 — 리베이스 끝·표지 정리·merge 가 짝 표 기록 커밋을 남긴다 ──

    BAD = b"\xff\xfe broken \xc3\x28\n"

    def open_with_bad_bytes(self):
        """open 직후 긱 작업 경로에 깨진 바이트 파일을 둔다 — 다음 긱 커밋(f1 plan: 설계)이 더하고, run 이 지운다."""
        opened = self.open_

        def open_():
            got = opened()
            with open(os.path.join(self.gig, "bad-utf8.json"), "wb") as f:
                f.write(self.BAD)
            return got
        self.open_ = open_
        commit = self.gig_commit

        def gig_commit(title, files=None):
            if title.startswith("f1 run:"):
                os.remove(os.path.join(self.gig, "bad-utf8.json"))
            commit(title, files)
        self.gig_commit = gig_commit

    def assert_pair_body(self, where, rev="HEAD"):
        body = git(where, "log", "-1", "--format=%b", rev)
        self.assertIn("커밋 짝(옛 → 새):", body)
        for title in ("f1 plan: 설계", "f1 run: #1 구현"):
            self.assertRegex(body, r"[0-9a-f]{40} → [0-9a-f]{40} %s" % title)

    def test_bad_bytes_clean_rebase_records_pairs(self):
        self.open_with_bad_bytes()
        self.until_done()
        onto = self.lead_commit("lead.txt", "x")
        got = self.js("rebase", "f1")
        self.assertTrue(got["rebased"])
        self.assertEqual(git(self.gig, "merge-base", "HEAD", "main"), onto)
        self.assertTrue(git(self.gig, "log", "-1", "--format=%s").startswith("f1 rebase: "))
        self.assert_pair_body(self.gig)

    def test_bad_bytes_resolved_without_record_lead_records_pairs(self):
        """긱이 푼 리베이스의 표지 정리(settle_marker) — 깨진 바이트가 든 diff 로도 리드가 짝 표 기록을 남긴다."""
        self.open_with_bad_bytes()
        self.until_done()
        self.lead_commit("calc.py", "lead version\n")
        self.assertTrue(self.js("rebase", "f1")["conflict"])
        self.write(self.gig, "calc.py", "def add(a, b):\n    return a + b\n")
        git(self.gig, "add", "calc.py")
        subprocess.run(["git", "-C", self.gig, "rebase", "--continue"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       env=dict(os.environ, GIT_EDITOR="true"), check=True)
        got = self.js("rebase", "f1")
        self.assertIn("rebase 기록 커밋(긱이 푼 리베이스, 기록은 리드가)", got["steps"])
        self.assert_pair_body(self.gig)

    def test_bad_bytes_merge_rebases_and_records_pairs(self):
        self.open_with_bad_bytes()
        self.until_done()
        self.js("check", "f1")
        self.js("pass", "f1")
        self.lead_commit("lead.txt", "x")
        done = self.flow("merge", "f1", ok=False)
        self.assertNotIn("UnicodeDecodeError", done.stderr)
        self.assertTrue(git(self.gig, "log", "-1", "--format=%s").startswith("f1 rebase: "), done.stderr)
        self.assert_pair_body(self.gig)

    # ── 흐름 안의 진짜 병합 커밋(다른 가지를 merge --no-ff 로 받음) — 리베이스가 펴지 않고, 끝 확인이 다른 부모 쪽을 세지 않는다 ──

    def side_branch(self, named=True):
        """리드 저장소에 side_root 에서 갈라진 가지 side 를 만들고 커밋 둘(open 뒤에 만들어 req 보다 새 커밋)을 얹는다 —
        named=False 면 이름 없이(떨어진 HEAD — 어느 가지에도 없는 커밋). 돌려주는 것: side 커밋 해시 [오래된 것부터]."""
        side = os.path.join(self.tmp, "side")
        git(self.lead, "worktree", "add", "-q", *(["-b", "side"] if named else ["--detach"]), side, self.side_root)
        out = []
        for name in ("side1.txt", "side2.txt"):
            self.write(side, name, name)
            git(side, "add", "-A")
            git(side, "commit", "-qm", "side %s" % name)
            out.append(git(side, "rev-parse", "HEAD"))
        return out

    def open_with_side_merge(self, named=True):
        """긱이 run 커밋 전에 side 가지를 진짜 병합 커밋(merge --no-ff)으로 받는다. side 는 리드 브랜치의 더 앞 커밋에서 갈라진
        바탕 쪽 가지다 — open 전에 리드 커밋을 하나 더 얹어 제 req 의 부모가 side 의 조상이 아니게 한다."""
        state = {}
        self.side_root = git(self.lead, "rev-parse", "main")
        self.lead_commit("base.txt", "base")
        commit = self.gig_commit

        def gig_commit(title, files=None):
            if title.startswith("f1 run:") and "side" not in state:
                state["side"] = self.side_branch(named)
                git(self.gig, "merge", "-q", "--no-ff", "-m", "Merge branch 'side'", state["side"][-1])
                state["merge"] = git(self.gig, "rev-parse", "HEAD")
            commit(title, files)
        self.gig_commit = gig_commit
        return state

    def test_side_merge_kept_through_rebase_and_inspect_passes(self):
        state = self.open_with_side_merge()
        self.until_done()
        self.js("check", "f1")
        self.js("pass", "f1")
        onto = self.lead_commit("lead.txt", "x")
        got = self.js("rebase", "f1")
        self.assertTrue(got["rebased"])
        self.assertEqual(git(self.gig, "merge-base", "HEAD", "main"), onto)
        # 병합은 병합 그대로 — side 커밋은 해시가 그대로이고 새 병합 커밋의 둘째 부모가 side 머리다
        merges = git(self.gig, "rev-list", "--merges", "%s..HEAD" % onto).split()
        self.assertEqual(len(merges), 1, git(self.gig, "log", "--oneline", "--graph", "-20"))
        self.assertEqual(git(self.gig, "rev-parse", merges[0] + "^2"), state["side"][-1])
        for sha in state["side"]:
            self.assertEqual(subprocess.run(["git", "-C", self.gig, "merge-base", "--is-ancestor", sha, "HEAD"]).returncode, 0)
        # 긱 브랜치에 흐름 커밋이 아닌 단일 부모 커밋이 따라오지 않았다(첫째 부모 줄)
        first = git(self.gig, "log", "--first-parent", "--no-merges", "--format=%s", "%s..HEAD" % onto).splitlines()
        self.assertTrue(all(t.startswith("f1 ") for t in first), first)
        done = self.flow("inspect", cwd=self.gig, ok=False)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("사슬 밖", done.stdout)
        self.js("check", "f1")
        self.js("pass", "f1")
        merged = self.js("merge", "f1")
        self.assertIn("fast-forward 합침", merged["steps"])
        for sha in state["side"]:
            self.assertEqual(subprocess.run(["git", "-C", self.lead, "merge-base", "--is-ancestor", sha, "main"]).returncode, 0)

    def test_side_merge_without_rebase_inspect_passes(self):
        """리베이스 전에도 — 병합 커밋과 그 다른 부모 쪽 커밋(다른 가지에 있는 것)은 사슬 밖으로 세지 않는다."""
        self.open_with_side_merge()
        self.until_done()
        done = self.flow("inspect", cwd=self.gig, ok=False)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("사슬 밖", done.stdout)

    def test_side_merge_of_commits_on_no_other_branch_is_refused(self):
        """병합의 다른 부모 쪽 커밋이 어느 다른 가지에도 없으면(긱 브랜치로만 들어온 커밋) 끝 확인이 막는다."""
        state = self.open_with_side_merge(named=False)
        self.until_done()
        done = self.flow("inspect", cwd=self.gig, ok=False)
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        self.assertIn(state["merge"][:10], done.stdout)
        self.assertIn("다른 가지에 없는", done.stdout)

    def test_merge_conflict_takes_same_path(self):
        self.until_done()
        self.js("check", "f1")
        self.js("pass", "f1")
        self.lead_commit("calc.py", "lead version\n")
        done = self.flow("merge", "f1", ok=False)
        self.assertEqual(done.returncode, 2)
        got = json.loads(done.stdout)
        self.assertTrue(got["conflict"])
        self.assertEqual(got["files"], ["calc.py"])
        self.assertIn("git rebase --continue", got["text"])
        self.assertTrue(self.rebasing())
        self.assertTrue(os.path.isdir(self.gig))

    # ── rebase 뒤의 '고침' 근거 해시 — 짝 표(rebase 기록 본문)·patch-id·안내 ──

    def fixed_after_review(self):
        """until_done 뒤 코드 검토 지적 B1 을 고친 커밋과 그 해시(11자)를 적은 처리. 돌려주는 것: 고친 커밋의 옛 해시."""
        self.until_done()
        self.gig_commit("f1 fix: B1 고침", {"calc.py": "def add(a, b):\n    return b + a\n"})
        fixed = git(self.gig, "rev-parse", "HEAD")
        self.gig_commit("f1 fix: 처리", {self.rec("review.md"): "## 지적\n\n- B1 · 꼭 · 버그\n\n## 처리\n\n- B1 · 고침 · %s — 고쳤다\n"
                                                              % fixed[:11]})
        self.gig_commit("f1 done: 다시")
        return fixed

    def forget(self, sha):
        """옛 커밋 객체를 저장소에서 없앤다(다른 기기로 옮긴 흐름·정리된 저장소 흉내)."""
        git(self.lead, "reflog", "expire", "--expire=now", "--all")
        for name in ("ORIG_HEAD",):
            subprocess.run(["git", "-C", self.gig, "update-ref", "-d", name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        git(self.lead, "gc", "-q", "--prune=now")
        self.assertNotEqual(subprocess.run(["git", "-C", self.lead, "cat-file", "-e", sha + "^{commit}"],
                                           stderr=subprocess.DEVNULL).returncode, 0)

    def new_of(self, title):
        """제목이 꼭 같은 가장 새 커밋(rebase 기록 본문의 짝 줄에도 제목이 들어 --grep 은 쓰지 않는다)."""
        rows = [l.split(" ", 1) for l in git(self.gig, "log", "--format=%H %s").splitlines()]
        return [sha for sha, subject in rows if subject == title][0]

    def inspect4(self, ok):
        done = self.flow("inspect", "f1", ok=False)
        self.assertEqual(done.returncode, 0 if ok else 1, done.stdout + done.stderr)
        got = json.loads(done.stdout)
        return got, [p for c in got["checks"] if c["n"] == 4 for p in c["problems"]]

    def test_fixed_hash_followed_through_lead_rebase_to_merge(self):
        """긱이 고침 근거 해시를 적음 → 리드 rebase(옛 객체는 사라짐) → check·pass → merge 가 끝 확인을 통과한다(짝 표)."""
        fixed = self.fixed_after_review()
        self.js("check", "f1")
        self.js("pass", "f1")
        self.lead_commit("lead.txt", "x")
        self.assertTrue(self.js("rebase", "f1")["rebased"])
        new = self.new_of("f1 fix: B1 고침")
        self.assertNotEqual(new, fixed)
        body = git(self.gig, "log", "-1", "--format=%b")
        self.assertIn("%s → %s" % (fixed, new), body)
        self.forget(fixed)
        got, problems = self.inspect4(True)
        self.assertEqual(problems, [])
        self.assertTrue(any("rebase 로 %s" % new[:11] in w for w in got["warnings"]), got["warnings"])
        self.js("check", "f1")
        self.js("pass", "f1")
        self.assertIn("fast-forward 합침", self.js("merge", "f1")["steps"])

    def test_fixed_hash_followed_through_two_rebases(self):
        """rebase 두 번 — 짝 표가 사슬이 된다(옛 → 중간 → 새)."""
        fixed = self.fixed_after_review()
        self.lead_commit("lead.txt", "x")
        self.assertTrue(self.js("rebase", "f1")["rebased"])
        mid = self.new_of("f1 fix: B1 고침")
        self.forget(fixed)
        self.lead_commit("lead2.txt", "y")
        self.assertTrue(self.js("rebase", "f1")["rebased"])
        new = self.new_of("f1 fix: B1 고침")
        self.assertIn("%s → %s" % (mid, new), git(self.gig, "log", "-1", "--format=%b"))
        self.forget(mid)
        got, problems = self.inspect4(True)
        self.assertEqual(problems, [])
        self.assertTrue(any(new[:11] in w for w in got["warnings"]), got["warnings"])
        self.js("check", "f1")
        self.js("pass", "f1")
        self.assertIn("fast-forward 합침", self.js("merge", "f1")["steps"])

    def old_flow_rebase(self):
        """짝 표가 없던 판의 rebase 흉내 — 손 리베이스와 본문 없는 rebase 기록."""
        cut = git(self.gig, "log", "--format=%H", "--grep", "^f1 req:", "-1") + "^"
        git(self.gig, "rebase", "-q", "--onto", "main", cut)
        self.gig_commit("f1 rebase: a → b")

    def test_old_flow_without_table_found_by_patch_id(self):
        fixed = self.fixed_after_review()
        self.lead_commit("lead.txt", "x")
        self.old_flow_rebase()
        new = self.new_of("f1 fix: B1 고침")
        self.assertNotEqual(new, fixed)
        got, problems = self.inspect4(True)
        self.assertEqual(problems, [])
        self.assertTrue(any("rebase 로 %s" % new[:11] in w for w in got["warnings"]), got["warnings"])

    def test_old_flow_without_table_and_object_gives_new_hash_hint(self):
        fixed = self.fixed_after_review()
        self.lead_commit("lead.txt", "x")
        self.old_flow_rebase()
        new = self.new_of("f1 fix: B1 고침")
        self.forget(fixed)
        _, problems = self.inspect4(False)
        self.assertEqual(len(problems), 1, problems)
        for word in (fixed[:11], "review.md", "새 해시", new[:11], "고쳐 커밋한 뒤 done 을 다시 남긴다",
                     "앞 pass 가 유효", "merge 를 바로 다시 부른다"):
            self.assertIn(word, problems[0])

    def test_fixed_hash_outside_branch_is_refused(self):
        """저장소에 있어도 이 브랜치의 커밋이 아니면(짝 표·patch-id 로도 못 찾으면) 막는다."""
        self.until_done()
        other = os.path.join(self.tmp, "other")
        git(self.lead, "worktree", "add", "-q", "-b", "other", other)
        self.write(other, "other.txt", "o\n")
        git(other, "add", "-A")
        git(other, "commit", "-qm", "다른 가지")
        sha = git(other, "rev-parse", "HEAD")
        self.gig_commit("f1 fix: 처리", {self.rec("review.md"): "## 지적\n\n- B1 · 꼭 · 버그\n\n## 처리\n\n- B1 · 고침 · %s 고쳤다\n" % sha[:11]})
        self.gig_commit("f1 done: 다시")
        _, problems = self.inspect4(False)
        self.assertTrue(any("이 브랜치의 커밋" in p for p in problems), problems)

    def test_answered_ask_stays_answered_after_rebase(self):
        """리드가 답한 ask 는 rebase 로 그 커밋 해시가 바뀌어도 답한 것으로 남는다(리드 쪽 기록의 answered_ask 를 짝 표로 옮긴다)."""
        self.open_()
        self.gig_commit("f1 ask: 범위가 모호하다", {self.rec("asks.md"): "## 1. 지금 · work\n\n범위가 모호하다\n"})
        self.js("send", "f1", "범위는 calc 만")
        self.assertTrue(self.js("status")["coding_jobs"][0]["answered"])
        self.lead_commit("lead.txt", "x")
        self.assertTrue(self.js("rebase", "f1")["rebased"])
        row = self.js("status")["coding_jobs"][0]
        self.assertEqual(row["asked"]["sha"], self.new_of("f1 ask: 범위가 모호하다"))
        self.assertTrue(row["answered"], row)
        self.assertEqual(json.load(open(self.local("record.json")))["answered_ask"], row["asked"]["sha"])

    lead_flow = SameNameTest.lead_flow

    def rewrite_lead(self):
        """리드가 제 브랜치(main)를 새 바탕 위로 다시 쓴다 — 커밋이 모두 새 해시(끝난 흐름의 빈 기록 커밋 포함), shared.txt 는 새
        바탕과 부딪혀 리드가 손으로 푼다(내용이 옛 커밋과 달라진다). 돌려주는 것: 다시 쓴 리드 머리."""
        root = git(self.lead, "rev-list", "--max-parents=0", "HEAD")
        up = os.path.join(self.tmp, "up")
        git(self.lead, "worktree", "add", "-q", "-b", "up", up, root)
        self.write(up, "shared.txt", "up\n")
        git(up, "add", "-A")
        git(up, "commit", "-qm", "새 바탕")
        env = dict(os.environ, GIT_EDITOR="true")
        done = subprocess.run(["git", "-C", self.lead, "rebase", "-q", "up"], stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, env=env)
        if done.returncode != 0:
            self.write(self.lead, "shared.txt", "up\nlead\n")
            git(self.lead, "add", "shared.txt")
            subprocess.run(["git", "-C", self.lead, "rebase", "--continue"], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, env=env, check=True)
        return git(self.lead, "rev-parse", "HEAD")

    def before_rewrite(self):
        """리드 브랜치에 내용 커밋(shared.txt)과 다른 리드의 끝난 흐름(빈 기록 커밋 포함)을 두고 f1 을 done 까지. 돌려주는 것:
        (제 req 의 부모 = 그때 리드 머리, 흐름 커밋 제목 새것부터)."""
        self.lead_commit("shared.txt", "lead\n")
        self.lead_flow("l2")
        self.until_done()
        return git(self.lead, "rev-parse", "HEAD"), git(self.gig, "log", "--format=%s", "main..HEAD").splitlines()

    def no_old_lead_commits(self):
        titles = git(self.gig, "log", "--format=%s", "HEAD").splitlines()
        for title in [t for t in git(self.lead, "log", "--format=%s", "main").splitlines()]:
            self.assertEqual(titles.count(title), 1, title)
        self.assertNotIn("lead shared.txt", git(self.gig, "log", "--format=%s", "main..HEAD").splitlines())

    def test_rewritten_lead_moves_only_flow_commits(self):
        """리드가 리드 브랜치를 다시 써도 rebase 는 제 req 부터 긱 머리까지만 새 리드 머리 위로 옮긴다 — 옛 리드 커밋(빈 기록 커밋
        포함)이 따라오지 않고(두 벌 없음, 부딪힘 없음), 이 흐름의 빈 기록 커밋(plan-review-ask)은 그대로 따라온다."""
        base, mine = self.before_rewrite()
        onto = self.rewrite_lead()
        seen = self.flow("inspect", cwd=self.gig)  # 올리기 전: 제 req 아래에 새 리드 브랜치에 없는 옛 리드 커밋 — 경고(멈춤 아님)
        self.assertEqual(seen.returncode, 0, seen.stdout)
        warned = json.loads(seen.stdout)["warnings"]
        self.assertEqual(len(warned), 1, warned)
        self.assertIn("f1 merge: l2 의 흐름", warned[0])
        self.assertIn(warned[0], json.loads(seen.stdout)["notices"])
        got = self.js("rebase", "f1")
        self.assertEqual((got["rebased"], got["conflict"]), (True, False), got)
        after = git(self.gig, "log", "--format=%s", "main..HEAD").splitlines()
        self.assertEqual(after, ["f1 rebase: %s → %s" % (base[:7], onto[:7])] + mine)
        self.assertEqual(git(self.gig, "rev-parse", "HEAD~%d" % len(after)), onto)
        self.no_old_lead_commits()
        ask = git(self.gig, "log", "--format=%H", "--grep", "^f1 plan-review-ask:", "main..HEAD")
        self.assertEqual(git(self.gig, "diff-tree", "--no-commit-id", "--name-only", "-r", ask), "")
        self.assertEqual(self.js("status")["coding_jobs"][0]["steps"][-2:], ["done", "rebase"])
        got = self.flow("inspect", cwd=self.gig)
        self.assertEqual(got.returncode, 0, got.stdout)
        self.assertEqual(json.loads(got.stdout)["warnings"], [])

    def test_rewritten_lead_merge(self):
        """merge 안의 리베이스도 같다 — 리드 브랜치를 다시 쓴 뒤 합쳐도 리드 브랜치에 옛 커밋이 두 벌로 들어가지 않는다."""
        base, mine = self.before_rewrite()
        self.js("check", "f1")
        self.js("pass", "f1")
        onto = self.rewrite_lead()
        done = self.flow("merge", "f1", ok=False)
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertIn("pass 가 무효", done.stderr)
        self.assertEqual(git(self.gig, "log", "--format=%s", "main..HEAD").splitlines()[0],
                         "f1 rebase: %s → %s" % (base[:7], onto[:7]))
        self.no_old_lead_commits()
        self.js("check", "f1")
        self.js("pass", "f1")
        got = self.js("merge", "f1")
        self.assertIn("fast-forward 합침", got["steps"])
        titles = git(self.lead, "log", "--format=%s", "main").splitlines()
        for title in titles:
            if "l2 의 흐름" in title or title == "lead shared.txt":
                self.assertEqual(titles.count(title), 1, title)
        self.assertEqual([t for t in titles if t in mine], mine)

    def test_rewritten_lead_conflict_then_continue(self):
        """다시 쓴 리드 브랜치와 흐름 커밋이 부딪히면 진행 중으로 남고(긱 울타리가 --continue 를 연다), 긱이 풀면 흐름 커밋만 남는다."""
        base, mine = self.before_rewrite()
        self.rewrite_lead()
        onto = self.lead_commit("calc.py", "lead version\n")
        got = self.js("rebase", "f1")
        self.assertTrue(got["conflict"])
        self.assertEqual(got["files"], ["calc.py"])
        self.assertIn("f1 rebase: %s → %s" % (base[:7], onto[:7]), got["text"])
        self.assertTrue(self.rebasing())
        self.assertEqual(self.js("status")["coding_jobs"][0]["rebase"], "flow")
        self.assertEqual(self.gig_hook("GIT_EDITOR=true git rebase --continue").returncode, 0)
        self.write(self.gig, "calc.py", "def add(a, b):\n    return a + b\n# lead version\n")
        git(self.gig, "add", "calc.py")
        done = subprocess.run(["git", "-C", self.gig, "rebase", "--continue"], stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, env=dict(os.environ, GIT_EDITOR="true"))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(git(self.gig, "log", "--format=%s", "main..HEAD").splitlines(), mine)
        self.no_old_lead_commits()
        self.assertFalse(self.js("rebase", "f1")["rebased"])  # 표지를 치우고 기록은 리드가
        self.assertEqual(git(self.gig, "log", "-1", "--format=%s"),
                         "f1 rebase: %s → %s, 충돌을 긱이 풂(기록은 리드가)" % (base[:7], onto[:7]))
        self.assertEqual(self.flow("inspect", cwd=self.gig).returncode, 0)

    def test_no_own_req_stops(self):
        """제 req 를 못 찾으면(있을 수 없는 꼴) 옛 꼴(리드 브랜치 통째)로 넘어가지 않고 보통 멈춤 — 긱 브랜치 그대로."""
        self.open_()
        git(self.gig, "rm", "-q", self.rec("requirements.md"))
        git(self.gig, "commit", "-q", "--amend", "--allow-empty", "--no-edit")
        self.lead_commit("lead.txt", "x")
        before = git(self.gig, "rev-parse", "HEAD")
        done = self.flow("rebase", "f1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertNotIn("Traceback", done.stderr)
        self.assertIn("req", done.stderr)
        self.assertEqual(git(self.gig, "rev-parse", "HEAD"), before)

    def test_deny_list_leaves_resolving_to_hook(self):
        """금지 목록(접두어 일치)은 --continue·--abort·checkout --ours 를 가리지 못하므로 작업 긱에는 rebase·checkout 통째 대신
        시작하는 꼴만 막고 나머지는 훅이 본다. 리뷰 긱은 통째로 막는다."""
        self.open_()
        work = json.load(open(self.local("work-settings.json")))["permissions"]["deny"]
        self.assertNotIn("Bash(git rebase:*)", work)
        self.assertNotIn("Bash(git checkout:*)", work)
        for item in ("Bash(git rebase --skip:*)", "Bash(git rebase -i:*)", "Bash(git checkout -b:*)", "Bash(git push:*)"):
            self.assertIn(item, work)
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        self.js("review", "f1")
        review = json.load(open(self.local("review-settings.json")))["permissions"]["deny"]
        self.assertIn("Bash(git rebase:*)", review)
        self.assertIn("Bash(git checkout:*)", review)

    def test_brief_and_step_mention(self):
        self.open_()
        brief = open(self.local("work-brief.md"), encoding="utf-8").read()
        self.assertIn("git rebase --continue", brief)
        self.assertIn("스스로 리베이스를 시작하지 않는다", brief)
        self.assertIn("스스로 리베이스를 시작하지 않는다", self.flow("step", "plan", cwd=self.gig).stdout)


class RewritesBytesTest(unittest.TestCase):
    """리베이스 짝(rewrites) — diff·커밋 글에 UTF-8 이 아닌 바이트가 있어도 patch_ids·pairs·commits·table 이 멈추지 않고
    짝을 찾는다(diff 를 글로 디코드하다 UnicodeDecodeError 로 rebase·merge 의 표지 정리가 멈췄다)."""

    def setUp(self):
        if SCRIPTS not in sys.path:
            sys.path.insert(0, SCRIPTS)
        from coding_job.libs import rewrites
        from libs.at import At
        self.rewrites, self.at = rewrites, At()
        self.repo = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.repo, True)
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.name", "t")
        git(self.repo, "config", "user.email", "t@example.com")
        self.commit("base.txt", b"base\n", b"base")

    def commit(self, rel, data, title):
        if data is None:
            git(self.repo, "rm", "-q", rel)
        else:
            with open(os.path.join(self.repo, rel), "wb") as f:
                f.write(data)
            git(self.repo, "add", "-A")
        subprocess.run(["git", "-C", self.repo, "commit", "-qF", "-"], input=title, stderr=subprocess.PIPE, check=True)
        return git(self.repo, "rev-parse", "HEAD")

    def test_pairs_found_across_bad_utf8_bytes(self):
        base = git(self.repo, "rev-parse", "HEAD")
        bad = b"\xff\xfe broken \xc3\x28\n"
        old_add = self.commit("bad-utf8.json", bad, b"f1 run: add bad bytes \xff")
        old_rm = self.commit("bad-utf8.json", None, b"f1 run: remove bad bytes")
        old_head = old_rm
        git(self.repo, "checkout", "-q", "-b", "onto", base)
        onto = self.commit("other.txt", b"other\n", b"lead other")
        new_add = self.commit("bad-utf8.json", bad, b"f1 run: add bad bytes \xff")
        new_rm = self.commit("bad-utf8.json", None, b"f1 run: remove bad bytes")
        old_rng, new_rng = "%s..%s" % (base, old_head), "%s..HEAD" % onto
        ids = self.rewrites.patch_ids(self.at, self.repo, old_rng)
        self.assertEqual(sorted(ids), sorted([old_add, old_rm]))
        self.assertEqual(ids, dict((o, i) for o, i in zip((old_add, old_rm), (
            self.rewrites.patch_ids(self.at, self.repo, new_rng)[new_add],
            self.rewrites.patch_ids(self.at, self.repo, new_rng)[new_rm]))))
        found = self.rewrites.pairs(self.at, self.repo, old_rng, new_rng)
        self.assertEqual([(o, n) for o, n, _ in found], [(old_add, new_add), (old_rm, new_rm)])
        titles = [t for _, t in self.rewrites.commits(self.at, self.repo, new_rng)]  # 깨진 바이트를 git 이 옮겨 쓰든 바꿔 읽든 글로
        self.assertEqual(len(titles), 2)
        self.assertTrue(titles[0].startswith("f1 run: add bad bytes "), titles)
        self.assertEqual(titles[1], "f1 run: remove bad bytes")
        body = self.rewrites.body(found).encode("utf-8", "surrogateescape") + b"\n\xff"
        self.commit("rec.txt", b"rec\n", b"f1 rebase: record\n\n" + body)
        self.assertEqual(self.rewrites.table(self.at, self.repo, "f1"), {old_add: new_add, old_rm: new_rm})


FAR_DOWN_SSH = """#!/bin/sh
for a; do last=$a; done
case "$last" in
  git\\ *|*"&& git "*) echo "ssh: connect to host far-host port 22: Operation timed out" >&2; exit 255;;
esac
export FAKE_AT=far
exec sh -c "$last"
"""  # 그 기기가 잠든 흉내 — 패키지 부르기(python3 …)는 닿고 git 한 줄은 ssh 가 닿지 못한다(끝 확인 도중 잠든 꼴)


class FarFixedHashTest(FarCase):
    """다른 기기 긱의 '고침' 근거 해시 — 끝 확인 도중 그 기기에 닿지 않으면 review.md 를 고치라 하지 않고 멈춘다(짝 표가 있었는데
    긱 기기가 잠들어 git 이 돌지 않자 '후보를 못 찾았다 — review.md 를 고쳐 done 을 다시'로 막힌 사례). 옛 객체가 긱 기기에
    없어도 리드 저장소(check 가 가져온 긱 커밋)에 있으면 patch-id 로 리드 쪽에서 판정한다. 코드가 실제로 달라졌으면 그대로 막는다."""

    fixed_after_review = RebaseTest.fixed_after_review
    new_of = RebaseTest.new_of
    inspect4 = RebaseTest.inspect4
    lead_commit = RebaseTest.lead_commit

    def forget_far(self, sha):
        """옛 커밋 객체를 그 기기의 저장소에서 없앤다."""
        git(self.far_root, "reflog", "expire", "--expire=now", "--all")
        subprocess.run(["git", "-C", self.gig, "update-ref", "-d", "ORIG_HEAD"], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
        git(self.far_root, "gc", "-q", "--prune=now")
        self.assertNotEqual(subprocess.run(["git", "-C", self.far_root, "cat-file", "-e", sha + "^{commit}"],
                                           stderr=subprocess.DEVNULL).returncode, 0)

    def brought(self):
        """check 가 긱 커밋을 리드 저장소의 고정 ref 로 가져온 꼴."""
        git(self.lead, "fetch", "-q", self.far_root, "+refs/heads/gig/l1/f1:refs/coding-job/gig/l1/f1")

    def hand_rebase(self, drop=None):
        """흐름 밖 도구의 리베이스 — 짝 표 없는 rebase 기록. drop: 옮기지 않는(잃은) 커밋."""
        git(self.far_root, "fetch", "-q", self.lead, "+refs/heads/main:refs/heads/main")
        cut = git(self.gig, "log", "--format=%H", "--grep", "^f1 req:", "-1") + "^"
        rows = git(self.gig, "log", "--reverse", "--format=%H", cut + "..HEAD").split()
        git(self.gig, "reset", "-q", "--hard", "main")
        for sha in rows:
            if sha != drop:
                git(self.gig, "cherry-pick", "--allow-empty", "--keep-redundant-commits", sha)
        self.gig_commit("f1 rebase: a → b")

    def test_far_unreachable_during_end_check_stops_without_review_fix(self):
        fixed = self.fixed_after_review()
        self.lead_commit("lead.txt", "x")
        self.assertTrue(self.js("rebase", "f1")["rebased"])
        self.forget_far(fixed)
        _, problems = self.inspect4(True)  # 닿으면 짝 표로 통과한다
        self.assertEqual(problems, [])
        with open(os.path.join(self.bin, "fake-ssh"), "w") as f:
            f.write(FAR_DOWN_SSH)
        done = self.flow("inspect", "f1", ok=False)
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        for word in ("far 기기", "Operation timed out", "review.md 는 고치지 않는다"):
            self.assertIn(word, done.stderr)
        self.assertNotIn("고쳐 커밋", done.stdout + done.stderr)

    def test_old_object_only_on_lead_side_found_by_patch_id(self):
        fixed = self.fixed_after_review()
        self.brought()
        self.lead_commit("lead.txt", "x")
        self.hand_rebase()
        new = self.new_of("f1 fix: B1 고침")
        self.assertNotEqual(new, fixed)
        self.forget_far(fixed)
        got, problems = self.inspect4(True)
        self.assertEqual(problems, [])
        self.assertTrue(any("리드 저장소" in w and new[:11] in w for w in got["warnings"]), got["warnings"])

    def test_fix_lost_in_hand_rebase_is_still_refused(self):
        """리드 저장소의 옛 객체로 보니 고친 커밋의 변경이 가지에 없다 — 코드가 실제로 달라졌으니 막는다."""
        fixed = self.fixed_after_review()
        self.brought()
        self.lead_commit("lead.txt", "x")
        self.hand_rebase(drop=fixed)
        self.forget_far(fixed)
        _, problems = self.inspect4(False)
        self.assertTrue(any("B1" in p and "이 브랜치의 커밋 해시로 시작해야 한다" in p for p in problems), problems)


class TrustedScriptsTest(FlowCase):
    """설정 gig.trusted_scripts — 작업 긱 훅에 --trusted 로 넘기고 첫 지시에 한 줄, 리뷰 긱에는 넘기지 않는다."""

    RUNQ = ".agents/skills/quiet-run/quiet-run.sh"

    def conf(self, trusted):
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "gig": {"trusted_scripts": trusted},
                                                          "verify": {"submit": ["true"], "confirm": ["true"]}}))

    def local(self, name):
        return os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1", name)

    def hook_says(self, settings, command):
        line = settings["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": self.gig})
        return subprocess.run(shlex.split(line), input=payload, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, env=self.env)

    def test_bad_entries_refused_before_anything(self):
        for bad in ("/abs/run.sh", "../other/run.sh", "a/../../run.sh", ""):
            with self.subTest(bad=bad):
                self.conf([bad])
                done = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", ok=False)
                self.assertEqual(done.returncode, 2)
                self.assertIn("gig.trusted_scripts", done.stderr)
                self.assertFalse(os.path.exists(self.gig))

    def test_passed_to_work_gig_only(self):
        text = "#!/bin/sh\nROOT=$(git rev-parse --show-toplevel)\nLOG=$ROOT/.agents/run-logs/$1.log\nshift\n\"$@\" > \"$LOG\" 2>&1\n"
        self.write(self.lead, self.RUNQ, text)
        git(self.lead, "add", "-A")
        git(self.lead, "commit", "-qm", "quiet-run")
        self.conf([self.RUNQ])
        self.open_()
        work = json.load(open(self.local("work-settings.json")))
        self.assertIn("--trusted %s" % self.RUNQ, work["hooks"]["PreToolUse"][0]["hooks"][0]["command"])
        self.assertNotIn("--trusted", work["hooks"]["Stop"][0]["hooks"][0]["command"])
        self.assertIn("Edit(/%s)" % os.path.join(self.gig, self.RUNQ), work["permissions"]["deny"])
        brief = open(self.local("work-brief.md"), encoding="utf-8").read()
        self.assertIn("믿는 스크립트", brief)
        self.assertIn("`%s`" % self.RUNQ, brief)
        self.assertEqual(self.hook_says(work, "sh %s build python3 -m unittest" % self.RUNQ).returncode, 0)
        blocked = self.hook_says(work, "sh %s build git push" % self.RUNQ)
        self.assertEqual(blocked.returncode, 2, blocked.stderr)
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        self.js("review", "f1")
        review = json.load(open(self.local("review-settings.json")))
        self.assertNotIn("--trusted", json.dumps(review))

    def test_machine_scripts_from_studio_settings(self):
        """기기 자리의 믿는 스크립트(세팅 coding-tools.guard.trusted_scripts) — 긱 훅이 실행 때 읽고, 첫 지시 줄에도 함께 든다."""
        scratch = os.path.join(self.tmp, "scratch")
        os.makedirs(scratch)
        lock = self.write(self.tmp, os.path.join("machine", "run-lock.sh"), "#!/bin/sh\nshift\n\"$@\" > \"$LOG\"\n")
        studio = self.write(self.tmp, "studio.json", json.dumps({"coding-tools": {"guard": {"trusted_scripts": [lock]}}}))
        self.env.update(STUDIO_SETTINGS=studio, CODING_TOOLS_GUARD_TEMP_ROOTS=scratch)
        self.open_()
        work = json.load(open(self.local("work-settings.json")))
        brief = open(self.local("work-brief.md"), encoding="utf-8").read()
        self.assertIn("`%s`" % lock, brief)
        self.assertIn("coding-tools.guard.trusted_scripts", brief)
        self.assertEqual(self.hook_says(work, "sh %s unit python3 -m unittest" % lock).returncode, 0)
        self.assertEqual(self.hook_says(work, "sh %s unit git push" % lock).returncode, 2)
        self.env["STUDIO_SETTINGS"] = os.path.join(self.tmp, "none.json")
        self.assertEqual(self.hook_says(work, "sh %s unit ls" % lock).returncode, 2)

    def test_no_list_no_line(self):
        self.open_()
        work = json.load(open(self.local("work-settings.json")))
        self.assertNotIn("--trusted", json.dumps(work))
        brief = open(self.local("work-brief.md"), encoding="utf-8").read()
        self.assertNotIn("믿는 스크립트", brief)
        self.assertNotIn("{trusted_line}", brief)

    TEXT = "#!/bin/sh\nROOT=$(git rev-parse --show-toplevel)\nLOG=$ROOT/.agents/run-logs/$1.log\nshift\n\"$@\" > \"$LOG\" 2>&1\n"

    def runq(self, text=None):
        self.write(self.lead, self.RUNQ, text or self.TEXT)
        git(self.lead, "add", "-A")
        git(self.lead, "commit", "-qm", "quiet-run")

    def digest_arg(self, text=None):
        return "--trusted %s" % shlex.quote("%s#sha256=%s" % (self.RUNQ, hashlib.sha256((text or self.TEXT).encode("utf-8")).hexdigest()))

    def test_digest_in_work_settings(self):
        """리드 작업 경로의 그 스크립트 지문(sha256)을 작업 긱 훅 줄에 싣는다 — 같은 기기도 같은 길."""
        self.runq()
        self.conf([self.RUNQ])
        self.open_()
        work = json.load(open(self.local("work-settings.json")))
        self.assertIn(self.digest_arg(), work["hooks"]["PreToolUse"][0]["hooks"][0]["command"])
        self.assertEqual(self.hook_says(work, "sh %s build ls" % self.RUNQ).returncode, 0)

    def test_missing_lead_script_no_digest(self):
        self.conf([self.RUNQ])
        got = self.open_()
        work = json.load(open(self.local("work-settings.json")))
        self.assertNotIn("#sha256=", json.dumps(work))
        self.assertTrue(any(self.RUNQ in n and "지문" in n for n in got["notices"]), got["notices"])


class FarTrustedScriptsTest(FarCase):
    """다른 기기의 긱 — 그 기기에는 리드 작업 경로가 없다. 긱 설정에 실린 지문으로 긱 사본을 믿는다."""

    RUNQ = TrustedScriptsTest.RUNQ
    TEXT = TrustedScriptsTest.TEXT
    conf, runq, digest_arg = TrustedScriptsTest.conf, TrustedScriptsTest.runq, TrustedScriptsTest.digest_arg

    def far_settings(self):
        return json.load(open(os.path.join(self.far_local, "f1", "work-settings.json")))

    def hook_says(self, settings, command):
        return TrustedScriptsTest.hook_says(self, settings, command)

    def test_far_gig_trusts_its_copy(self):
        self.runq()
        self.conf([self.RUNQ])
        self.open_()
        self.assertFalse(os.path.exists(os.path.join(self.far_root, self.RUNQ)))  # 그 기기의 본 저장소에는 없다
        work = self.far_settings()
        self.assertIn(self.digest_arg(), work["hooks"]["PreToolUse"][0]["hooks"][0]["command"])
        done = self.hook_says(work, "sh %s build python3 -m unittest" % self.RUNQ)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.hook_says(work, "sh %s build git push" % self.RUNQ).returncode, 2)

    def test_resume_carries_a_fresh_digest(self):
        """리드 쪽 스크립트가 흐름 도중 바뀌면 다음 다시 띄우기(resume) 때 새 지문이 실린다(그 기기 사본과 리드 쪽 사본 둘 다)."""
        self.runq()
        self.conf([self.RUNQ])
        self.open_()
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        self.js("pause", "f1")
        changed = self.TEXT + "echo 바뀜\n"
        self.write(self.lead, self.RUNQ, changed)
        self.js("resume", "f1")
        line = self.far_settings()["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        self.assertIn(self.digest_arg(changed), line)
        self.assertNotIn(self.digest_arg(), line)
        lead_copy = os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1", "work-settings.json")
        self.assertIn(self.digest_arg(changed), open(lead_copy).read())
        # 긱 사본은 옛 내용 그대로 — 새 지문과 달라 믿지 않는다(리드 것과 같을 때만 믿는다)
        self.assertEqual(self.hook_says(self.far_settings(), "sh %s build ls" % self.RUNQ).returncode, 2)


if __name__ == "__main__":
    unittest.main()


class RunVerifyTest(FlowCase):
    """흐름이 직접 돌리는 검증(설정 verify.run) — check 가 뒤에서 띄우고 바로 돌아오고, 코드 트리 열쇠로 기록하고,
    pass 는 종료 코드만 본다. 검증 명령은 sh -c 로 흉내 낸다(어느 프로젝트의 것도 아니다)."""

    def run_conf(self, argv, **verify):
        verify = dict(verify, run=argv)
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "verify": verify}))

    def tearDown(self):
        # 시험이 띄운 러너(새 세션의 우두머리 — 프로세스 묶음 = 러너 pid)와 그 검증 명령을 거둔다. 끝 기록이 없는 것만.
        base = os.path.join(self.lead, ".agents", "coding-jobs", ".local", "_verify")
        for tree in os.listdir(base) if os.path.isdir(base) else []:
            try:
                with open(os.path.join(base, tree, "state.json"), encoding="utf-8") as f:
                    data = json.load(f)
                if data.get("ended") is None and data.get("pid"):
                    os.killpg(int(data["pid"]), 9)
                    wait_gone([int(data["pid"])])
            except (OSError, ValueError):
                pass
        super().tearDown()

    def state_file(self, tree):
        return os.path.join(self.lead, ".agents", "coding-jobs", ".local", "_verify", tree, "state.json")

    def state(self, tree):
        with open(self.state_file(tree), encoding="utf-8") as f:
            return json.load(f)

    def wait_end(self, tree, seconds=30.0):
        end = time.time() + seconds
        while time.time() < end:
            try:
                if self.state(tree).get("ended") is not None:
                    return self.state(tree)
            except (OSError, ValueError):
                pass
            time.sleep(0.05)
        self.fail("검증이 %s초 안에 끝나지 않았다" % seconds)

    def row(self):
        return self.js("status")["coding_jobs"][0]

    def checks(self):
        return [s for s in git(self.gig, "log", "--format=%s").splitlines() if s.startswith("f1 check:")]

    def test_check_returns_at_once_runner_outlives_it_and_pass_on_exit_zero(self):
        # 로그에 '실패'·FAILED 글자가 있어도 종료 0 이면 통과 — 판정은 종료 코드만.
        self.run_conf(["sh", "-c", "sleep 1; echo 실패 FAILED; exit 0"])
        self.until_done()
        started = time.time()
        got = self.js("check", "f1")
        self.assertLess(time.time() - started, 15)
        self.assertTrue(got["launched"])
        self.assertEqual(got["verify"]["state"], "running")
        tree = got["tree"]
        self.assertTrue(got["verify"]["log"].startswith(os.path.dirname(self.state_file(tree))))
        self.assertIsNone(self.state(tree)["ended"])  # check 를 부른 프로세스는 끝났고 검증은 아직 돈다
        self.assertEqual(self.state(tree)["pid"], got["verify"]["pid"])
        self.assertEqual(self.checks(), ["f1 check: 검증을 띄움"])
        done = self.wait_end(tree)
        self.assertEqual(done["exit_code"], 0)
        self.assertIn("실패 FAILED", open(done["log"], encoding="utf-8").read())
        row = self.row()
        self.assertEqual((row["verify"]["state"], row["turn"]), ("passed", "lead"))
        self.assertIn("coding-job pass f1", row["action"])
        passed = self.js("pass", "f1")
        self.assertFalse(passed["unverified"])
        body = git(self.gig, "log", "-1", "--format=%B")
        self.assertIn("코드 트리: %s" % tree, body)
        self.assertIn("종료 코드: 0", body)
        self.assertIn("로그: %s" % done["log"], body)
        self.assertRegex(body, r"걸린 시간: \d+초")
        self.assertIn("pass 유효", self.js("merge", "f1")["steps"])

    def test_failed_stops_pass_with_log_tail(self):
        self.run_conf(["sh", "-c", "echo 첫줄; echo 끝줄; exit 3"])
        self.until_done()
        tree = self.js("check", "f1")["tree"]
        self.wait_end(tree)
        before = git(self.gig, "rev-parse", "HEAD")
        done = self.flow("pass", "f1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("종료 코드 3", done.stderr)
        self.assertIn(self.state(tree)["log"], done.stderr)
        self.assertIn("끝줄", done.stderr)
        self.assertEqual(git(self.gig, "rev-parse", "HEAD"), before)
        row = self.row()
        self.assertEqual((row["verify"]["state"], row["verify"]["exit_code"], row["turn"]), ("failed", 3, "lead"))
        self.assertIn("검증 실패", row["action"])
        again = self.js("check", "f1")  # 실패한 기록이 있으면 기본은 다시 띄우지 않는다
        self.assertFalse(again["launched"])
        self.assertIn("--again", "\n".join(again["notices"]))

    def test_send_after_failure_is_the_gigs_turn_until_its_next_commit(self):
        # 검증 실패 뒤 send 로 고치게 해도(긱 busy) 긱의 다음 커밋까지 리드 턴 끝이 '검증 실패'로 막히면 안 된다.
        # send 가 받아지면 리드 쪽 긱 기록에 그 check 커밋(fix_sent)을 남기고, 차례는 긱이 고칠 차례(일하면 work)
        self.run_conf(["sh", "-c", "exit 3"])
        self.until_done()
        self.wait_end(self.js("check", "f1")["tree"])
        check = git(self.gig, "rev-parse", "HEAD")
        self.write(self.home, "fake-status/l1 gig f1", "busy")
        self.assertEqual((self.row()["turn"], self.row()["reason"]), ("lead", "verify-failed"))  # 보내기 전엔 리드 차례
        self.js("send", "f1", "검증 실패를 고쳐라")
        self.assertEqual(json.load(open(os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1",
                                                     "record.json")))["fix_sent"], check)
        row = self.row()
        self.assertEqual((row["turn"], row["fix_sent"]), ("work", True))
        # 긱이 고친 커밋을 내면 그 커밋의 판정으로 돌아간다(여기서는 일하는 단계 — 긱 차례)
        self.gig_commit("f1 run: #1 검증 실패 고침", {"calc.py": "def add(a, b):\n    return b + a\n"})
        row = self.row()
        self.assertEqual((row["last"], row["turn"], row["fix_sent"]), ("run", "work", False))

    def test_running_stops_pass_and_wait_continues(self):
        # 검증은 시험이 문(gate 파일)을 열 때까지 돈다 — 고정 sleep 6 은 부하에서 pass 전에 끝나 버렸다
        gate = os.path.join(self.tmp, "verify.gate")
        self.run_conf(["sh", "-c", 'while [ ! -f "$1" ]; do sleep 0.05; done; exit 0', "sh", gate])
        self.until_done()
        self.js("check", "f1")
        done = self.flow("pass", "f1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("검증이 도는 중", done.stderr)
        self.assertIn("--wait", done.stderr)
        row = self.row()
        self.assertEqual((row["verify"]["state"], row["turn"]), ("running", "verify"))
        self.assertIsNone(row["action"])
        self.write(self.tmp, "verify.gate", "")
        self.assertIn("검증 통과", self.js("pass", "f1", "--wait", "30")["why"])

    def test_wait_limit_stops(self):
        self.run_conf(["sh", "-c", "sleep 30"])
        self.until_done()
        self.js("check", "f1")
        done = self.flow("pass", "f1", "--wait", "1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("1초 안에 끝나지 않았다", done.stderr)

    def test_dead_runner_detected_and_check_again(self):
        self.run_conf(["sh", "-c", "sleep 30"])
        self.until_done()
        got = self.js("check", "f1")
        os.killpg(got["verify"]["pid"], 9)  # 러너와 검증 명령을 함께 죽인다(재부팅·강제 종료 흉내)
        wait_gone([got["verify"]["pid"]])
        row = self.row()
        self.assertEqual((row["verify"]["state"], row["turn"]), ("dead", "lead"))
        self.assertIn("check f1 --again", row["action"])
        done = self.flow("pass", "f1", ok=False)
        self.assertIn("죽었다", done.stderr)
        self.assertIn("--again", done.stderr)
        plain = self.js("check", "f1")
        self.assertFalse(plain["launched"])
        self.run_conf(["true"])
        again = self.js("check", "f1", "--again")
        self.assertTrue(again["launched"])
        self.assertNotEqual(again["verify"]["pid"], got["verify"]["pid"])
        self.assertEqual(self.wait_end(got["tree"])["exit_code"], 0)
        self.assertEqual(len(self.checks()), 1)  # 같은 코드 트리면 check 커밋을 겹쳐 남기지 않는다
        self.js("pass", "f1")

    def test_same_tree_running_not_relaunched(self):
        self.run_conf(["sh", "-c", "sleep 30"])
        self.until_done()
        first = self.js("check", "f1")
        second = self.js("check", "f1")
        self.assertFalse(second["launched"])
        self.assertEqual(second["verify"]["pid"], first["verify"]["pid"])
        self.assertIn("도는 중", "\n".join(second["notices"]))
        self.assertEqual(len(self.checks()), 1)

    def test_already_passed_says_pass(self):
        self.run_conf(["true"])
        self.until_done()
        tree = self.js("check", "f1")["tree"]
        self.wait_end(tree)
        got = self.js("check", "f1")
        self.assertFalse(got["launched"])
        self.assertIn("이미 통과", "\n".join(got["notices"]))

    def test_code_change_after_check_invalidates(self):
        self.run_conf(["true"])
        self.until_done()
        self.wait_end(self.js("check", "f1")["tree"])
        self.gig_commit("f1 fix: 코드", {"calc.py": "x\n"})
        self.assertIn("check 뒤 코드 트리가 바뀌었다", self.flow("pass", "f1", ok=False).stderr)

    def test_placeholders_env_and_cwd(self):
        out = os.path.join(self.tmp, "seen.txt")
        self.run_conf(["sh", "-c", 'echo "$1 $2 $3 $CODING_TOOLS_CODING_JOB_LOG $CODING_TOOLS_CODING_JOB_TREE $CODING_TOOLS_CODING_JOB_NAME" > %s; '
                       'pwd >> %s' % (out, out), "sh", "{log}", "{tree}", "{flow}"])
        self.until_done()
        got = self.js("check", "f1")
        self.wait_end(got["tree"])
        words = open(out, encoding="utf-8").read().split()
        self.assertEqual(words[:6], [got["verify"]["log"], got["tree"], "f1", got["verify"]["log"], got["tree"], "f1"])
        self.assertEqual(os.path.realpath(words[6]), os.path.realpath(self.gig))
        # 기록(state.json)의 env 에는 검증에 넘기는 자리 표시 값만 — 리드 쪽 지켜보기 조절 값(CODING_TOOLS_CODING_JOB_WATCH_*) 따위는 싣지 않는다
        state = self.state(got["tree"])
        self.assertTrue(os.environ.get("CODING_TOOLS_CODING_JOB_WATCH_SECONDS"))  # 시험 환경에는 있다
        names = ["COMMIT", "LOG", "NAME", "REPO", "TREE", "WORKTREE"]  # 새 이름만(옛 TOOLS_CODING_JOB_* 는 0.9.0 한 판만 함께 넘겼다)
        self.assertEqual(sorted(state["env"]), sorted("CODING_TOOLS_CODING_JOB_" + n for n in names))

    def test_run_and_submit_together_is_error(self):
        for other in ({"submit": ["true"]}, {"confirm": ["true"]}):
            with self.subTest(other=other):
                self.run_conf(["true"], **other)
                done = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", ok=False)
                self.assertEqual(done.returncode, 2)
                self.assertIn("verify.run", done.stderr)
                self.assertFalse(os.path.exists(self.gig))

    def test_run_must_be_list_of_strings(self):
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "verify": {"run": "make"}}))
        self.assertIn("verify.run", self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", ok=False).stderr)

    def test_open_quiet_with_run(self):
        self.run_conf(["true"])
        got = self.open_()
        self.assertNotIn("verify.confirm", "\n".join(n for n in got["notices"] if not n.startswith("coding-tools 판")))

    def test_unverified_refused_when_run_set(self):
        self.run_conf(["true"])
        self.until_done()
        self.wait_end(self.js("check", "f1")["tree"])
        done = self.flow("pass", "f1", "--unverified", "급하다", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("verify.run", done.stderr)

    def test_no_record_says_check_first(self):
        self.run_conf(["true"])
        self.until_done()
        tree = self.js("check", "f1")["tree"]
        self.wait_end(tree)
        os.remove(self.state_file(tree))
        done = self.flow("pass", "f1", ok=False)
        self.assertIn("check", done.stderr)
        self.assertIn("기록이 없다", done.stderr)
        self.assertEqual(self.row()["verify"]["state"], "none")

    def verify_base(self):
        return os.path.join(self.lead, ".agents", "coding-jobs", ".local", "_verify")

    def failing_hook(self):
        """긱 작업 경로의 커밋이 실패하게(pre-commit 이 1) — until_done 뒤에 건다."""
        hooks = os.path.join(self.tmp, "hooks")
        path = self.write(hooks, "pre-commit", "#!/bin/sh\nexit 1\n")
        os.chmod(path, 0o755)
        git(self.lead, "config", "core.hooksPath", hooks)

    def test_check_commit_lands_before_verify_even_if_it_locks_index(self):
        """check 는 빈 커밋을 먼저 남기고 그 뒤에 검증을 띄운다 — 검증 명령이 뜨자마자 같은 작업 경로의 index 를 잠가도
        check 커밋이 남는다(차례로 보장, 실제로 0.1.4~0.1.5 에서 index.lock 으로 check 가 종료 2 였다)."""
        seen = os.path.join(self.tmp, "head.txt")
        self.run_conf(["sh", "-c", 'git log -1 --format=%s > "$1"; lock="$(git rev-parse --git-path index).lock"; '
                       ': > "$lock"; sleep 2; rm "$lock"', "sh", seen])
        self.until_done()
        got = self.js("check", "f1")
        self.assertTrue(got["launched"])
        self.assertEqual(self.checks(), ["f1 check: 검증을 띄움"])
        self.assertEqual(got["runner"]["pid"], self.state(got["tree"])["pid"])
        self.assertEqual(got["runner"]["state_file"], self.state_file(got["tree"]))
        self.assertEqual(self.wait_end(got["tree"])["exit_code"], 0)
        with open(seen, encoding="utf-8") as f:
            self.assertEqual(f.read().strip(), "f1 check: 검증을 띄움")  # 검증이 뜬 때 이미 check 커밋이 머리
        self.js("pass", "f1")

    def test_commit_failure_does_not_launch(self):
        marker = os.path.join(self.tmp, "ran.txt")
        self.run_conf(["sh", "-c", ': > "$1"', "sh", marker])
        self.until_done()
        self.failing_hook()
        done = self.flow("check", "f1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertEqual(self.checks(), [])
        self.assertFalse(os.path.isdir(self.verify_base()))  # 기록도 없다
        time.sleep(0.5)
        self.assertFalse(os.path.exists(marker))  # 검증 명령이 뜨지 않았다

    def test_launch_failure_after_commit_reports_and_check_relaunches(self):
        """커밋은 됐는데 띄우기가 실패하면: 종료 2, 결과 JSON(stdout)에 남은 check 커밋·launched false·기록 자리,
        기록은 남기지 않아 상태 none — check 를 다시 부르면 띄우고 check 커밋은 겹치지 않는다."""
        marker = os.path.join(self.tmp, "ran.txt")
        self.run_conf(["sh", "-c", ': > "$1"', "sh", marker])
        self.until_done()
        os.makedirs(self.verify_base())
        os.chmod(self.verify_base(), 0o500)  # 코드 트리 기록 폴더를 만들 수 없게
        try:
            done = self.flow("check", "f1", ok=False)
        finally:
            os.chmod(self.verify_base(), 0o700)
        self.assertEqual(done.returncode, 2)
        got = json.loads(done.stdout)
        self.assertFalse(got["launched"])
        self.assertFalse(got["submitted"])  # 띄우지 못했으면 맡겼다고 하지 않는다
        self.assertEqual(got["commit"], git(self.gig, "rev-parse", "HEAD"))
        self.assertEqual(self.checks(), ["f1 check: 검증을 띄움"])
        self.assertEqual(got["runner"]["state_file"], self.state_file(got["tree"]))
        self.assertIsNone(got["runner"]["pid"])
        self.assertIn("check f1", got["error"])
        self.assertIn("check 커밋", done.stderr)
        self.assertFalse(os.path.exists(self.state_file(got["tree"])))
        self.assertEqual(self.row()["verify"]["state"], "none")
        self.assertFalse(os.path.exists(marker))
        again = self.js("check", "f1")
        self.assertTrue(again["launched"])
        self.assertEqual(self.wait_end(got["tree"])["exit_code"], 0)
        self.assertTrue(os.path.exists(marker))
        self.assertEqual(len(self.checks()), 1)
        self.js("pass", "f1")

    def test_again_only_on_run_way(self):
        self.until_done()  # 기본 설정은 밖에 맡기는 길(submit·confirm)
        done = self.flow("check", "f1", "--again", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("verify.run", done.stderr)
        self.assertEqual(self.checks(), [])


PLUGIN_JSON = os.path.join(PLUGIN_ROOT, ".claude-plugin", "plugin.json")
CHANGES = os.path.join(PACKAGE_DIR, "changes.json")
VERSION_FORM = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")


def vkey(text):
    return tuple(int(x) for x in text.split("."))


class ChangesFileTest(unittest.TestCase):
    """바뀐 것 목록(changes.json) — 판을 올릴 때 그 판의 줄을 넣는다. 판 꼴과 빈 줄만 본다(판은 따로 올리므로
    plugin.json 의 version 과 견주지 않는다)."""

    def test_keys_are_versions_and_lines_not_empty(self):
        with open(CHANGES, encoding="utf-8") as f:
            data = json.load(f)
        self.assertTrue(data.get("about"))
        table = data["changes"]
        self.assertTrue(table)
        for version, lines in table.items():
            self.assertRegex(version, VERSION_FORM)
            self.assertIsInstance(lines, list, version)
            self.assertTrue(lines, version)
            for line in lines:
                self.assertIsInstance(line, str, version)
                self.assertTrue(line.strip(), version)
                self.assertNotIn("\n", line, version)


class VersionNoticeTest(FlowCase):
    """리드 명령의 결과 notices 에, 그 리드가 마지막에 본 coding-tools 판과 지금 판이 다르면 바뀐 것을 한 번 싣는다.
    본 판 자리: <리드 작업 경로>/.agents/coding-jobs/.local/_seen/<리드>.json."""

    def setUp(self):
        FlowCase.setUp(self)
        with open(PLUGIN_JSON, encoding="utf-8") as f:
            self.current = json.load(f)["version"]
        with open(CHANGES, encoding="utf-8") as f:
            self.table = json.load(f)["changes"]

    def seen_file(self, lead="l1"):
        return os.path.join(self.lead, ".agents", "coding-jobs", ".local", "_seen", lead + ".json")

    def seen(self, lead="l1"):
        try:
            with open(self.seen_file(lead), encoding="utf-8") as f:
                return json.load(f)["version"]
        except OSError:
            return None

    def put_seen(self, version, lead="l1"):
        self.write(os.path.dirname(self.seen_file(lead)), lead + ".json", json.dumps({"version": version}))

    def notes(self, got):
        return [n for n in got["notices"] if n.startswith("coding-tools 판")]

    def lines_between(self, old, new):
        """(old, new] 판들의 알림 줄, 새 판부터 — 판마다 첫 줄의 ' — ' 앞부분(60자 안쪽)과 나머지 줄 수."""
        out = []
        for version in sorted(self.table, key=vkey, reverse=True):
            lines = self.table[version]
            if lines and (old is None or vkey(version) > vkey(old)) and vkey(version) <= vkey(new):
                head = lines[0].split(" — ", 1)[0].strip()
                head = head if len(head) <= 60 else head[:59].rstrip() + "…"
                out.append("%s: %s%s" % (version, head, " 외 %d" % (len(lines) - 1) if len(lines) > 1 else ""))
        return out

    def test_no_record_tells_all_once_then_quiet(self):
        got = self.open_()
        notes = self.notes(got)
        self.assertEqual(len(notes), 1, got["notices"])
        self.assertTrue(notes[0].startswith("coding-tools 판 (본 기록 없음) → %s: SKILL(coding-tools:coding-job)을 다시 읽어라 — 바뀐 것:"
                                            % self.current), notes[0])
        every = self.lines_between(None, self.current)
        for line in every[:6]:
            self.assertIn("- " + line + "\n", notes[0])
        if len(every) > 6:
            self.assertNotIn("- " + every[6] + "\n", notes[0])
            self.assertIn("나머지 %d판" % (len(every) - 6), notes[0])
        self.assertTrue(notes[0].splitlines()[-1].startswith("전체: "), notes[0])
        self.assertEqual(self.seen(), self.current)
        self.assertEqual(git(self.lead, "status", "--porcelain", "--untracked-files=all"), "")
        for args in (("status",), ("inspect", "f1", "--lead", "l1")):
            again = json.loads(self.flow(*args, ok=False).stdout)
            self.assertEqual(self.notes(again), [], args)

    def test_old_record_tells_only_versions_between(self):
        self.open_()
        known = sorted([v for v in self.table if vkey(v) <= vkey(self.current)], key=vkey)
        self.assertGreaterEqual(len(known), 2)
        old = known[-2]
        self.put_seen(old)
        notes = self.notes(self.js("status"))
        self.assertEqual(len(notes), 1)
        self.assertTrue(notes[0].startswith("coding-tools 판 %s → %s: " % (old, self.current)), notes[0])
        for line in self.lines_between(old, self.current):
            self.assertIn("- " + line + "\n", notes[0])
        self.assertNotIn("- %s: " % old, notes[0])
        self.assertEqual(self.seen(), self.current)
        self.assertEqual(self.notes(self.js("status")), [])

    def test_same_version_nothing(self):
        self.put_seen(self.current)
        self.assertEqual(self.notes(self.open_()), [])
        self.assertEqual(self.notes(self.js("status")), [])

    def test_downgrade_says_reread_only(self):
        self.open_()
        self.put_seen("99.0.0")
        notes = self.notes(self.js("status"))
        self.assertEqual(notes, ["coding-tools 판 99.0.0 → %s(내려감): SKILL(coding-tools:coding-job)을 다시 읽어라" % self.current])
        self.assertEqual(self.seen(), self.current)

    def test_error_result_not_recorded(self):
        self.open_()
        os.remove(self.seen_file())
        done = self.flow("review", "f1", ok=False)  # plan 이 없어 멈춤 — 결과 JSON 없이 stderr
        self.assertEqual(done.returncode, 2)
        self.assertEqual(done.stdout, "")
        self.assertIsNone(self.seen())
        self.assertEqual(len(self.notes(self.js("status"))), 1)
        self.assertEqual(self.seen(), self.current)

    def test_error_result_json_carries_nothing(self):
        """멈춤 결과(error 칸이 있는 JSON)에는 싣지 않고 본 것으로 적지도 않는다."""
        code = ("import sys; from coding_job.commands import cli\n"
                "cli.work.lead_seen(sys.argv[1], 'l1')\n"
                "sys.exit(cli._out({'error': 'x'}, 2))\n")
        done = subprocess.run([sys.executable, "-c", code, self.lead], cwd=SCRIPTS, env=self.env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertEqual(self.notes(json.loads(done.stdout)), [])
        self.assertIsNone(self.seen())

    def test_other_lead_separate(self):
        self.open_()
        self.assertEqual(self.seen("l1"), self.current)
        self.assertIsNone(self.seen("l2"))
        self.assertEqual(len(self.notes(self.js("status", "--lead", "l2"))), 1)
        self.assertEqual(self.seen("l2"), self.current)
        self.put_seen("0.0.1", lead="l2")
        self.assertEqual(self.notes(self.js("status", "--lead", "l1")), [])
        self.assertEqual(self.seen("l2"), "0.0.1")

    def test_gig_commands_carry_nothing(self):
        self.open_()
        os.remove(self.seen_file())
        step = self.flow("step", "plan", cwd=self.gig)
        self.assertNotIn("coding-tools 판", step.stdout)
        for args in (("inspect",), ("status",)):
            got = json.loads(self.flow(*args, cwd=self.gig, ok=False).stdout)
            self.assertEqual(self.notes(got), [], args)
        self.assertIsNone(self.seen())

    def test_unwritable_place_keeps_noticing(self):
        self.open_()
        os.remove(self.seen_file())
        os.rmdir(os.path.dirname(self.seen_file()))
        self.write(os.path.dirname(os.path.dirname(self.seen_file())), "_seen", "막음")  # 폴더 자리에 파일
        for _ in range(2):
            done = self.flow("status")
            self.assertEqual(done.stderr, "")
            self.assertEqual(len(self.notes(json.loads(done.stdout))), 1)

    def text(self, old, new, table):
        code = ("import json, sys; from coding_job.libs import changes\n"
                "print(json.dumps(changes.notice_text(json.loads(sys.argv[1]), sys.argv[2], json.loads(sys.argv[3]))))\n")
        done = subprocess.run([sys.executable, "-c", code, json.dumps(old), new, json.dumps(table)], cwd=SCRIPTS,
                              env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_text_limits_newest_first(self):
        """판마다 한 줄(첫 줄의 ' — ' 앞부분, 60자 안쪽, 나머지 줄 수는 '외 N'), 판은 새 판부터 6개, 끝에 목록 파일 경로."""
        table = dict(("0.%d.0" % n, ["줄 %d — 긴 설명 %d" % (n, n)]) for n in range(1, 15))  # 14판
        table["0.14.0"] = ["줄 14 — 설명", "둘째 줄", "셋째 줄"]
        table["0.13.0"] = ["가" * 70 + " — 설명"]
        got = self.text(None, "0.14.0", table)
        lines = got.splitlines()
        self.assertEqual(lines[1], "- 0.14.0: 줄 14 외 2")
        self.assertEqual(lines[2], "- 0.13.0: " + "가" * 59 + "…")
        self.assertEqual(lines[6], "- 0.9.0: 줄 9")
        self.assertNotIn("0.8.0", got)
        self.assertNotIn("설명", got)
        self.assertIn("나머지 8판", lines[7])
        self.assertTrue(lines[-1].startswith("전체: "), lines[-1])
        self.assertTrue(lines[-1].endswith("changes.json"), lines[-1])
        self.assertEqual(len(lines), 9)
        between = self.text("0.12.0", "0.14.0", table)
        self.assertEqual(between.splitlines()[1:-1], ["- 0.14.0: 줄 14 외 2", "- 0.13.0: " + "가" * 59 + "…"])
        self.assertNotIn("나머지", between)
        self.assertTrue(between.splitlines()[-1].startswith("전체: "))
        self.assertIsNone(self.text("0.14.0", "0.14.0", table))
        self.assertIn("2.0.0: SKILL", self.text("1.0.0", "2.0.0", table))  # 사이 판의 줄이 없어도 다시 읽기는 알린다
        self.assertIn("(내려감)", self.text("0.10.0", "0.2.0", table))
        self.assertIn("1.0.9 → 1.0.10: ", self.text("1.0.9", "1.0.10", {"1.0.10": ["열"], "1.0.9": ["아홉"]}))
        self.assertNotIn("아홉", self.text("1.0.9", "1.0.10", {"1.0.10": ["열"], "1.0.9": ["아홉"]}))



class ResumeTest(FlowCase):
    """resume <이름> — 작업 긱이 내려가 있으면 기록의 세션 id 로 같은 대화를 이어 다시 띄운 뒤 하던 일(설계 검토 끝 글 돌려주기)을
    한다. 떠 있으면 지금 동작 그대로. 대화 기록이 없으면 띄우지 않고 멈춘다."""

    def record(self):
        with open(os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1", "record.json")) as f:
            return json.load(f)

    def launches(self):
        with open(os.path.join(self.home, "fake-launch.log")) as f:
            return [json.loads(l) for l in f]

    def down(self):
        """작업 긱이 흐름 밖에서 내려간 꼴(자원 비움 시간에 손으로 내림·죽음)."""
        pid = self.record()["gigs"]["work"]["pid"]
        os.kill(pid, 15)
        wait_gone([pid])

    def lead_stop(self):
        studio = self.write(self.tmp, "studio.json", json.dumps({"coding-tools": {"guard": {"lead_stop": True}}}))
        return subprocess.run([sys.executable, os.path.join(SCRIPTS, "guard", "main.py"), "lead-stop", "--rules",
                               os.path.join(SRC, "rules", "coding-job.json")], input=json.dumps({"cwd": self.lead}),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                              env=dict(self.env, STUDIO_SETTINGS=studio), cwd=self.lead)

    def test_down_gig_relaunched_same_conversation(self):
        self.open_()
        sid = self.record()["gigs"]["work"]["session_id"]
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        self.write(self.gig, "half.txt", "작업 중\n")
        self.down()
        status = self.js("status")
        self.assertEqual(status["coding_jobs"][0]["work"], "absent")
        self.assertIn("coding-job resume f1", "\n".join(status["notices"]))
        reauth = self.flow("reauth", "f1", ok=False)
        self.assertEqual(reauth.returncode, 2)
        self.assertIn("coding-job resume f1", reauth.stderr)
        before = len(self.launches())
        got = self.js("resume", "f1")
        self.assertTrue(got["relaunched"])
        self.assertIsNone(got["text"])
        self.assertIsNone(got["send_to"])
        self.assertTrue(any("다시 띄웠다" in n for n in got["notices"]))
        self.assertEqual(len(self.launches()), before + 1)
        last = self.launches()[-1]
        self.assertEqual(last["argv"][last["argv"].index("--resume") + 1], sid)
        self.assertEqual(last["argv"][:7], self.launches()[0]["argv"][:7])
        self.assertIn("같은 대화로 다시 떴다", last["argv"][-1])
        self.assertEqual(self.record()["gigs"]["work"]["session_id"], sid)
        self.assertTrue(self.record()["gigs"]["work"]["resumed_at"])
        self.assertEqual(self.js("status")["coding_jobs"][0]["work"], "idle")
        self.assertEqual(open(os.path.join(self.gig, "half.txt")).read(), "작업 중\n")

    def test_relaunch_keeps_flow_model_and_size_flips_it(self):
        """작은 흐름(open --size small)은 다시 띄워도 기록한 모델 그대로(설정이 바뀌어도). coding-job size <흐름> normal 은 기록의
        크기·모델만 고치고 다시 띄워야 한다고 알린다 — 다음 resume 부터 그 모델."""
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "model": {"work_small": "sonnet"},
                                                          "verify": {"submit": ["true"], "confirm": ["true"]}}))
        self.js("open", "f1", "--requirements", self.req, "--lead", "l1", "--size", "small")
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "model": {"work_small": "haiku"},
                                                          "verify": {"submit": ["true"], "confirm": ["true"]}}))
        self.down()
        self.js("resume", "f1")
        last = self.launches()[-1]["argv"]
        self.assertEqual(last[last.index("--model") + 1], "sonnet")
        got = self.js("size", "f1", "normal")
        self.assertEqual((got["size"], got["model"], got["before"]), ("normal", "opus", {"size": "small", "model": "sonnet"}))
        self.assertTrue(got["relaunch_needed"])
        self.assertTrue(any("pause f1" in n for n in got["notices"]))
        self.assertEqual((self.record()["size"], self.record()["model"]), ("normal", "opus"))
        before = len(self.launches())
        self.js("pause", "f1")
        self.js("resume", "f1")
        self.assertEqual(len(self.launches()), before + 1)
        last = self.launches()[-1]["argv"]
        self.assertEqual(last[last.index("--model") + 1], "opus")
        with open(os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1", "work-settings.json")) as f:
            self.assertEqual(json.load(f)["model"], "opus")
        self.assertEqual(self.record()["gigs"]["work"]["model"], "opus")
        self.assertIn("이미 normal", self.flow("size", "f1", "normal", ok=False).stderr)
        self.assertEqual(git(self.gig, "log", "-1", "--format=%s"), "f1 size: normal — 빠진 설계 검토·둘째 리뷰어를 돌린다")

    def small_settings(self, **extra):
        data = {"terminal": "fake", "model": {"work_small": "sonnet"}, "verify": {"submit": ["true"], "confirm": ["true"]}}
        data.update(extra)
        self.write(self.tmp, "settings.json", json.dumps(data))

    def test_small_flow_skips_plan_review_and_uses_one_reviewer(self):
        """작은 흐름: req 커밋 본문에 '크기: small', 첫 지시에 작은 흐름 안내, plan 뒤 바로 step test, step review 는 리뷰어 하나
        (single), 리드의 review(설계 검토)는 거절한다. 기록 models 는 plan·impl 모두 work_small."""
        self.small_settings()
        self.js("open", "f1", "--requirements", self.req, "--lead", "l1", "--size", "small")
        req = git(self.gig, "log", "--format=%s%n%b", "--grep", "f1 req:")
        self.assertIn("크기: small", req)
        self.assertIn("작은 흐름(size small)", self.launches()[0]["argv"][-1] + open(
            os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1", "work-brief.md"), encoding="utf-8").read())
        self.assertEqual(self.record()["models"], {"plan": "sonnet", "impl": "sonnet"})
        self.assertIn("바로", self.flow("step", "plan", cwd=self.gig).stdout)
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        self.assertIn("건너뛴다", self.flow("review", "f1", ok=False).stderr)
        self.flow("step", "test", cwd=self.gig)
        self.gig_commit("f1 test: #1 시험", {"test_calc.py": "from calc import add\n"})
        self.gig_commit("f1 run: #1 구현", {"calc.py": "def add(a, b):\n    return a + b\n",
                                           self.rec("plan.md"): plan_text("x")})
        text = self.flow("step", "review", cwd=self.gig).stdout
        fixed = open(os.path.join(SCRIPTS, "review", "reviewers", "single.md"), encoding="utf-8").read()
        self.assertIn(fixed.rstrip("\n"), text)
        self.assertIn("reviewers/single.md", text)
        self.assertNotIn("reviewers/behavior.md", text)

    def small_until_done(self):
        """작은 흐름을 open 부터 done 까지 — 설계 검토가 없어 plan-review.md 도 없다."""
        self.small_settings()
        self.js("open", "f1", "--requirements", self.req, "--lead", "l1", "--size", "small")
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        self.gig_commit("f1 test: #1 시험", {"test_calc.py": "from calc import add\n"})
        self.gig_commit("f1 run: #1 구현", {"calc.py": "def add(a, b):\n    return a + b\n",
                                           self.rec("plan.md"): plan_text("x")})
        self.gig_commit("f1 review: 지적 없음", {
            self.rec("reviewers/single.md"): "## 지적\n\n- 없음\n",
            self.rec("review.md"): "## 지적\n\n- 없음\n\n## 처리\n\n- 없음\n"})
        self.gig_commit("f1 done: 끝", {self.rec("retro.md"): "## 요구 대조\n\n- R1 → calc.py\n"})

    def test_small_flow_inspect_skips_plan_review_check(self):
        """작은 흐름(plan-review.md 없음)의 끝 확인 4 는 설계 검토 check 를 건너뛰어 통과하고, merge 가 끝 확인에서 멈추지 않는다.
        코드 검토 check 는 그대로 — 처리 없는 코드 검토 지적은 여전히 막는다."""
        self.small_until_done()
        self.assertFalse(os.path.exists(os.path.join(self.gig, self.rec("plan-review.md"))))
        done = self.flow("inspect", "f1", ok=False)
        check4 = [c for c in json.loads(done.stdout)["checks"] if c["n"] == 4][0]
        self.assertEqual(check4["problems"], [])
        self.assertTrue(check4["ok"])
        self.js("check", "f1")
        self.js("pass", "f1")
        self.assertNotIn("끝 확인이 통과하지 않았다", self.flow("merge", "f1", ok=False).stderr)

    def test_small_flow_inspect_still_checks_code_review(self):
        self.small_until_done()
        self.gig_commit("f1 fix: 지적 더함", {self.rec("review.md"): "## 지적\n\n- B1 · 꼭 · 버그\n\n## 처리\n\n- 없음\n"})
        self.gig_commit("f1 done: 다시")
        check4 = [c for c in json.loads(self.flow("inspect", "f1", ok=False).stdout)["checks"] if c["n"] == 4][0]
        self.assertEqual(check4["problems"], ["코드 검토: 처리가 없는 지적 B1"])

    def test_normal_flow_inspect_without_plan_review_fails(self):
        """normal 흐름은 plan-review.md 가 없으면 지금처럼 끝 확인 4 가 설계 검토 '없다' 로 실패한다."""
        self.until_done()
        os.remove(os.path.join(self.gig, self.rec("plan-review.md")))
        self.gig_commit("f1 fix: 설계 검토 글 지움")
        self.gig_commit("f1 done: 다시")
        check4 = [c for c in json.loads(self.flow("inspect", "f1", ok=False).stdout)["checks"] if c["n"] == 4][0]
        self.assertFalse(check4["ok"])
        self.assertTrue(any(p.startswith("설계 검토:") and "plan-review.md 가 없다" in p for p in check4["problems"]),
                        check4["problems"])

    def test_size_up_reopens_missed_plan_review(self):
        """small 로 구현까지 간 흐름을 normal 로 올리면 'f1 size: normal' 커밋이 남고, review 가 (마지막 단계가 plan 이 아니어도)
        빠진 설계 검토를 연다. 설계 검토 끝 글은 리뷰어 둘로 review 부터 다시 하라고 알린다."""
        self.small_settings()
        self.js("open", "f1", "--requirements", self.req, "--lead", "l1", "--size", "small")
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        self.gig_commit("f1 test: #1 시험", {"test_calc.py": "from calc import add\n"})
        got = self.js("size", "f1", "normal")
        self.assertIn("coding-job review f1", got["next"])
        self.assertEqual(git(self.gig, "log", "-1", "--format=%s"), "f1 size: normal — 빠진 설계 검토·둘째 리뷰어를 돌린다")
        self.assertTrue(self.js("status")["coding_jobs"][0].get("upsized"))
        self.js("review", "f1")
        self.assertEqual(git(self.gig, "log", "-1", "--format=%s"), "f1 plan-review-ask: 설계 검토를 리뷰 긱에 맡김")
        self.gig_commit("f1 plan-review: 통과", {self.rec("plan-review.md"): "## 지적\n\n- 없음\n"})
        got = self.js("resume", "f1")
        self.assertIn("리뷰어 둘", got["text"])
        self.assertIn("이미 normal", self.flow("size", "f1", "normal", ok=False).stderr)
        self.assertIn("small 로 내리지 않는다", self.flow("size", "f1", "small", ok=False).stderr)

    def test_work_impl_swaps_model_after_plan_review(self):
        """설정 model.work_impl 이 있으면 설계 검토 끝(resume)에 작업 긱을 그 모델로 같은 대화(--resume)에서 갈아 띄우고 설계 검토
        글을 첫 글로 넘긴다. 기록: models {plan, impl}·phase·model — 다시 띄워도 구현 모델을 지킨다."""
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "model": {"work_impl": "sonnet"},
                                                          "verify": {"submit": ["true"], "confirm": ["true"]}}))
        self.open_()
        sid = self.record()["gigs"]["work"]["session_id"]
        self.assertEqual((self.record()["models"], self.record()["phase"]), ({"plan": "opus"}, "plan"))
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        self.js("review", "f1")
        self.gig_commit("f1 plan-review: 통과", {self.rec("plan-review.md"): "## 지적\n\n- 없음\n"})
        before = len(self.launches())
        got = self.js("resume", "f1")
        self.assertTrue(got["relaunched"])
        self.assertEqual((got["model"], got["sent"]), ("sonnet", True))
        self.assertEqual(len(self.launches()), before + 1)
        last = self.launches()[-1]["argv"]
        self.assertEqual((last[last.index("--model") + 1], last[last.index("--resume") + 1]), ("sonnet", sid))
        self.assertIn("설계 검토 끝", last[-1])
        record = self.record()
        self.assertEqual((record["models"], record["phase"], record["model"], record["gigs"]["work"]["model"]),
                         ({"plan": "opus", "impl": "sonnet"}, "impl", "sonnet", "sonnet"))
        self.down()
        self.js("resume", "f1")
        last = self.launches()[-1]["argv"]
        self.assertEqual(last[last.index("--model") + 1], "sonnet")

    def test_work_impl_off_keeps_model(self):
        """model.work_impl 이 없으면 설계 검토 뒤에도 갈아 띄우지 않고 글만 보낸다(models.impl 은 설계 단계와 같은 모델)."""
        self.open_()
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        self.js("review", "f1")
        self.gig_commit("f1 plan-review: 통과", {self.rec("plan-review.md"): "## 지적\n\n- 없음\n"})
        before = len(self.launches())
        got = self.js("resume", "f1")
        self.assertFalse(got["relaunched"])
        self.assertEqual(len(self.launches()), before)
        self.assertEqual(self.record()["models"], {"plan": "opus", "impl": "opus"})

    def test_work_impl_fable_and_small_forbid_setting(self):
        for bad in ("fable", ""):
            self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "model": {"work_impl": bad},
                                                              "verify": {"submit": [], "confirm": []}}))
            done = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", ok=False)
            self.assertEqual(done.returncode, 2)
            self.assertIn("model", done.stderr)
            self.assertFalse(os.path.exists(self.gig))
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "size": {"small_forbid": "x"},
                                                          "verify": {"submit": [], "confirm": []}}))
        self.assertIn("size.small_forbid", self.flow("open", "f1", "--requirements", self.req, "--lead", "l1",
                                                     ok=False).stderr)
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "size": {"small_forbid": ["*.sql"]},
                                                          "verify": {"submit": ["true"], "confirm": ["true"]}}))
        self.open_()
        with open(os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1", "work-settings.json")) as f:
            hooks = json.dumps(json.load(f)["hooks"], ensure_ascii=False)
        self.assertIn("--small-forbid", hooks)
        self.assertIn("*.sql", hooks)

    def test_outside_lead_seat_reads_right_and_refuses_relaunch(self):
        """리드가 아닌 자리(환경의 홈이 흐름 기록의 홈과 다름)에서 부른 status 는 긱 상태를 리드 자리와 같게 낸다(일하는 긱을
        absent 로 보지 않는다)·notices 에 한 줄. 긱을 띄우는 resume·reauth 는 그 자리에서 거절한다(부른 쪽 계정으로 겹쳐 띄움)."""
        self.open_()
        mine = self.js("status")["coding_jobs"][0]["work"]
        self.assertNotEqual(mine, "absent")
        lead_home = self.env["CLAUDE_CONFIG_DIR"]
        other = os.path.join(self.tmp, "other-home")
        os.makedirs(other)
        self.env["CLAUDE_CONFIG_DIR"] = other
        status = self.js("status")
        self.assertEqual(status["coding_jobs"][0]["work"], mine)
        self.assertFalse(any("coding-job resume f1" in n for n in status["notices"]), status["notices"])
        self.assertIn("이 흐름의 리드 세션이 아닌 자리에서 불렀다(읽기는 됨)", "\n".join(status["notices"]))
        self.assertFalse(any(other in n for n in status["notices"]), status["notices"])  # 받은 글 설정도 리드 홈 것
        before = len(self.launches())
        self.down()
        for args in (("resume", "f1"), ("reauth", "f1", "--now")):
            with self.subTest(args=args):
                done = self.flow(*args, ok=False)
                self.assertEqual(done.returncode, 2, done.stdout)
                self.assertIn("리드 세션이 아닌 자리", done.stderr)
        self.assertEqual(len(self.launches()), before)
        self.env["CLAUDE_CONFIG_DIR"] = lead_home
        self.assertTrue(self.js("resume", "f1")["relaunched"])

    def test_relaunch_records_the_new_tab_handle(self):
        # resume·reauth 가 새 탭으로 다시 띄우면 흐름 기록의 handle 도 새 손잡이(옛 탭 손잡이가 남으면 닫기·읽기가 엉뚱한 탭으로 간다)
        self.open_()
        old = self.record()["gigs"]["work"]["handle"]
        self.down()
        got = self.js("resume", "f1")
        self.assertNotEqual(got["handle"], old)
        self.assertEqual(self.record()["gigs"]["work"]["handle"], got["handle"])
        again = self.js("reauth", "f1", "--now")["gigs"][0]
        self.assertNotEqual(again["handle"], got["handle"])
        self.assertEqual(self.record()["gigs"]["work"]["handle"], again["handle"])

    def closed(self, home=None):
        path = os.path.join(home or self.home, "fake-closed.log")
        return open(path).read().split() if os.path.exists(path) else []

    def test_resume_after_self_exit_closes_the_old_tab_after_the_new_one(self):
        # 긱이 스스로 끝나(pause 를 거치지 않음) 옛 탭 손잡이가 기록에 남은 채 resume — 새 탭이 뜬 뒤 옛 탭을 닫는다(셸만 남았을 때)
        old = self.open_()["handle"]
        self.down()
        got = self.js("resume", "f1")
        self.assertNotEqual(got["handle"], old)
        self.assertIn(old, self.closed())
        self.assertNotIn(got["handle"], self.closed())
        self.assertEqual(self.record()["gigs"]["work"]["handle"], got["handle"])

    def test_resume_keeps_an_old_tab_with_something_running(self):
        master, _, tty = open_tty(self, ["/bin/sh"], dict(self.env, PS1="$ "))
        os.write(master, b"sleep 30\n")
        self.assertTrue(wait_until(lambda: any(a.startswith("sleep") for a in tty_args(tty))))
        old = self.open_()["handle"]
        self.write(self.home, "fake-tty", tty + "\n")  # 가짜 터미널의 tty 동작이 낼 그 탭의 tty
        self.down()
        got = self.js("resume", "f1")
        self.assertTrue(got["relaunched"])
        self.assertTrue(any(old in n and "sleep 30" in n for n in got["notices"]), got["notices"])
        self.assertNotIn(old, self.closed())

    def test_reauth_closes_the_old_tab_after_the_new_one(self):
        old = self.open_()["handle"]
        again = self.js("reauth", "f1", "--now")["gigs"][0]
        self.assertNotEqual(again["handle"], old)
        self.assertIn(old, self.closed())
        self.assertNotIn(again["handle"], self.closed())

    def test_resume_after_plan_review_relaunches_then_hands_off(self):
        self.open_()
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        self.js("review", "f1")
        self.gig_commit("f1 plan-review: 통과", {self.rec("plan-review.md"): "## 지적\n\n- 없음\n"})
        self.down()
        got = self.js("resume", "f1")
        self.assertTrue(got["relaunched"])
        self.assertEqual((got["review_gig"], got["send_to"]), ("ended", "l1 gig f1"))
        self.assertTrue(got["text"].startswith("[l1 → l1 gig f1] 설계 검토 끝"))
        self.assertEqual(self.js("status")["coding_jobs"][0]["work"], "idle")
        # 떠 있으면 지금 동작 그대로(다시 띄우지 않고 글을 다시 돌려준다)
        before = len(self.launches())
        got = self.js("resume", "f1")
        self.assertFalse(got["relaunched"])
        self.assertTrue(got["text"].startswith("[l1 → l1 gig f1] 설계 검토 끝"))
        self.assertEqual(len(self.launches()), before)
        # 건넨 뒤 내려갔으면 다시 띄우기만 하고 같은 글을 또 돌려주지 않는다
        self.down()
        got = self.js("resume", "f1")
        self.assertTrue(got["relaunched"])
        self.assertIsNone(got["text"])

    def past_review(self):
        """설계 검토가 한참 전에 끝나 작업 긱이 다음 단계로 간 흐름 — 리베이스 등으로 건넨 표시(resumed)가 지금 sha 와 어긋난 꼴."""
        self.open_()
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        self.js("review", "f1")
        self.gig_commit("f1 plan-review: 통과", {self.rec("plan-review.md"): "## 지적\n\n- 없음\n"})
        self.js("resume", "f1")
        record = self.record()
        record["resumed"] = "0" * 40  # 리베이스로 plan-review 커밋의 sha 가 바뀐 꼴
        with open(os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1", "record.json"), "w") as f:
            json.dump(record, f)
        self.gig_commit("f1 test: #1 시험", {"test_calc.py": "from calc import add\n"})

    def test_resume_after_unanswered_ask_points_at_the_ask(self):
        """pause 한 흐름의 마지막이 답 안 한 ask 면 resume 의 첫 글은 그 물음을 가리키고 답을 기다리라 한다 — '설계 검토 끝' 글 없음."""
        self.past_review()
        self.gig_commit("f1 ask: 범위가 모호하다", {self.rec("asks.md"): "## 1. 지금 · work\n\n범위가 모호하다\n"})
        self.js("pause", "f1")
        got = self.js("resume", "f1")
        self.assertTrue(got["relaunched"])
        self.assertIsNone(got["text"])
        first = self.launches()[-1]["argv"][-1]
        self.assertNotIn("설계 검토 끝", first)
        self.assertIn("f1 ask: 범위가 모호하다", first)
        self.assertIn("기다", first)

    def test_resume_after_answered_ask_continues(self):
        """답한 ask 뒤면 그 다음 긱 차례 — 하던 단계를 이어 가는 글."""
        self.past_review()
        self.gig_commit("f1 ask: 범위가 모호하다", {self.rec("asks.md"): "## 1. 지금 · work\n\n범위가 모호하다\n"})
        self.js("send", "f1", "범위는 calc.py 하나다")
        self.js("pause", "f1")
        got = self.js("resume", "f1")
        self.assertIsNone(got["text"])
        first = self.launches()[-1]["argv"][-1]
        self.assertNotIn("설계 검토 끝", first)
        self.assertIn("하던 단계를 그대로 이어 간다", first)

    def test_resume_on_lead_turn_tells_gig_to_wait(self):
        """리드 차례(설계를 내고 리드의 review 를 기다림)에서 resume 하면 긱에게 '지금은 리드 차례다 — 기다려라'."""
        self.open_()
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        self.js("pause", "f1")
        got = self.js("resume", "f1")
        self.assertIsNone(got["text"])
        first = self.launches()[-1]["argv"][-1]
        self.assertIn("리드 차례", first)
        self.assertNotIn("하던 단계를 그대로 이어 간다", first)

    def test_resume_heals_old_bridge_paths_before_relaunch(self):
        """판 0.2.0 전에 연 흐름의 긱 설정에는 옛 packages/ 경로의 훅 줄이 박혀 있다 — 다리를 지웠으니 같은 설정으로 다시 띄우면
        훅이 없는 파일을 불러 긱의 도구 호출이 다 막힌다. resume 은 다시 띄우기 전에 긱 설정·첫 지시의 옛 경로를 새 자리로 고친다."""
        self.open_()
        local = os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1")
        settings = plant_old_paths(local)
        self.down()
        got = self.js("resume", "f1")
        self.assertTrue(got["relaunched"])
        assert_healed(self, local)
        last = self.launches()[-1]["argv"]
        self.assertEqual(last[last.index("--settings") + 1], settings)
        self.assertTrue(any("옛 경로" in n for n in got["notices"]), got["notices"])

    def test_resume_without_conversation_stops(self):
        self.open_()
        sid = self.record()["gigs"]["work"]["session_id"]
        self.down()
        os.remove(os.path.join(self.home, "projects", "fake", sid + ".jsonl"))
        before = len(self.launches())
        done = self.flow("resume", "f1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("대화 기록", done.stderr)
        self.assertIn("리드가 정한다", done.stderr)
        self.assertEqual(len(self.launches()), before)
        self.assertEqual(self.js("status")["coding_jobs"][0]["work"], "absent")


class PauseTest(FlowCase):
    """pause <이름> — 쉬는 긱을 곱게 내리고(탭도 닫고) 긱 기록에 내렸다는 표시를 남긴다. 작업 경로·브랜치·기록·세션은 그대로,
    리드 턴 끝 훅은 그 흐름을 되돌리지 않고 status 가 resume 을 가리킨다."""

    busy = WaitTest.busy
    later_idle = WaitTest.later_idle
    record = ResumeTest.record
    launches = ResumeTest.launches
    down = ResumeTest.down
    lead_stop = ResumeTest.lead_stop

    def test_pause_refused_while_busy_then_waits(self):
        self.open_()
        self.busy()
        done = self.flow("pause", "f1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("일하는 중", done.stderr)
        self.assertIn("--wait", done.stderr)
        self.assertEqual(self.js("status")["coding_jobs"][0]["work"], "busy")
        self.later_idle(1.0)
        self.assertTrue(self.js("pause", "f1", "--wait", "30")["paused"])
        self.assertIn("invalid int", self.flow("pause", "f1", "--wait", "x", ok=False).stderr)

    def test_pause_keeps_everything_and_resume_clears(self):
        opened = self.open_()
        sid = self.record()["gigs"]["work"]["session_id"]
        pid = self.record()["gigs"]["work"]["pid"]
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        self.write(self.gig, "half.txt", "작업 중\n")
        head = git(self.gig, "rev-parse", "HEAD")
        got = self.js("pause", "f1")
        self.assertEqual((got["paused"], got["pid"], got["session_id"], got["work_gig"]), (True, pid, sid, "ended"))
        self.assertTrue(got["tab_closed"])
        self.assertIn("커밋 안 된 변경 1개", "\n".join(got["notices"]))
        self.assertIn("closed %s" % opened["handle"], open(os.path.join(self.home, "fake-closed.log")).read())
        self.assertEqual(open(os.path.join(self.gig, "half.txt")).read(), "작업 중\n")
        self.assertEqual((git(self.gig, "rev-parse", "--abbrev-ref", "HEAD"), git(self.gig, "rev-parse", "HEAD")),
                         ("gig/l1/f1", head))
        self.assertEqual(self.record()["paused"]["session_id"], sid)
        self.assertIsNone(self.record()["gigs"]["work"]["handle"])
        self.assertTrue(os.path.exists(os.path.join(self.home, "projects", "fake", sid + ".jsonl")))
        status = self.js("status")
        row = status["coding_jobs"][0]
        self.assertEqual((row["work"], row["paused"]), ("absent", True))
        self.assertNotEqual(row["turn"], "lead")
        self.assertIn("coding-job resume f1", row["action"])
        self.assertIn("(pause)", "\n".join(status["notices"]))
        hook = self.lead_stop()
        self.assertEqual(hook.returncode, 0, hook.stderr)
        again = self.js("pause", "f1")
        self.assertEqual((again["paused"], again["already_down"], again["session_id"]), (False, True, sid))
        got = self.js("resume", "f1")
        self.assertTrue(got["relaunched"])
        self.assertEqual(self.launches()[-1]["argv"][self.launches()[-1]["argv"].index("--resume") + 1], sid)
        self.assertNotIn("paused", self.record())
        row = self.js("status")["coding_jobs"][0]
        self.assertEqual((row["work"], row["paused"]), ("idle", False))

    def test_pause_takes_review_gig_down_too(self):
        self.open_()
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        self.js("review", "f1")
        self.gig_commit("f1 plan-review: 통과", {self.rec("plan-review.md"): "## 지적\n\n- 없음\n"})
        got = self.js("pause", "f1")
        self.assertEqual((got["paused"], got["review_gig"], got["work_gig"]), (True, "ended", "ended"))
        row = self.js("status")["coding_jobs"][0]
        self.assertEqual((row["work"], row["review"], row["paused"]), ("absent", "absent", True))
        got = self.js("resume", "f1")
        self.assertTrue(got["relaunched"])
        self.assertTrue(got["text"].startswith("[l1 → l1 gig f1] 설계 검토 끝"))

    def test_down_without_pause_is_still_lead_turn(self):
        self.open_()
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        self.down()
        row = self.js("status")["coding_jobs"][0]
        self.assertEqual((row["work"], row["paused"], row["turn"]), ("absent", False, "lead"))
        self.assertEqual(self.lead_stop().returncode, 2)


class RecordRootTest(FlowCase):
    """기록 뿌리(세팅 coding-tools.coding-job.records) — 리드 홈이 저장소 꼭대기를 못 읽는 리드(자기 모듈 밖 deny)도 흐름을 끝까지 돈다.
    열 때 뿌리를 record 에 박고, 그 뒤는 record 의 자리를 쓴다. 꼭대기 .agents/coding-jobs 는 생기지도 않는다."""
    ROOT = "mod/.agents/coding-jobs"

    def setUp(self):
        super().setUp()
        self.studio = self.write(self.tmp, "studio.json", json.dumps(
            {"coding-tools": {"coding-job": {"records": {"by_lead": {"l1": self.ROOT}}}}}))
        self.env["STUDIO_SETTINGS"] = self.studio
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "verify": {"run": ["true"]}}))
        self.folder = os.path.join(self.gig, self.ROOT, "l1", "f1")

    def tearDown(self):
        base = os.path.join(self.lead, self.ROOT, ".local", "_verify")
        for state in glob.glob(os.path.join(base, "*", "state.json")):
            try:
                with open(state) as f:
                    data = json.load(f)
                if data.get("pid") and data.get("ended") is None:
                    os.killpg(data["pid"], 15)
            except (OSError, ValueError):
                pass
        super().tearDown()

    def rec(self, name):
        return os.path.join(self.ROOT, "l1", "f1", name)

    def top(self, where):
        return os.path.join(where, ".agents", "coding-jobs")

    def record(self):
        with open(os.path.join(self.lead, self.ROOT, ".local", "l1", "f1", "record.json")) as f:
            return json.load(f)

    def test_whole_flow_stays_under_the_root(self):
        self.open_()
        self.assertEqual(self.record()["records"], self.ROOT)
        self.assertTrue(os.path.isfile(os.path.join(self.folder, "requirements.md")))
        self.assertFalse(os.path.exists(self.top(self.lead)))
        self.assertFalse(os.path.exists(self.top(self.gig)))
        with open(os.path.join(self.lead, self.ROOT, ".local", "l1", "f1", "work-settings.json")) as f:
            gig_settings = json.load(f)
        line = gig_settings["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
        self.assertIn("--records %s" % self.ROOT, line)
        # 새 이름만(옛 이름 TOOLS_CODING_JOB_RECORDS 는 0.9.0 한 판만 함께 썼다)
        self.assertEqual(gig_settings["env"], {"CODING_TOOLS_CODING_JOB_RECORDS": self.ROOT})
        # 긱 쪽 명령은 세팅을 읽지 않고 긱 환경의 뿌리를 쓴다(다른 기기의 긱은 그 기기 세팅이 다를 수 있다) — 옛 이름은 읽지 않는다
        for name, read in (("CODING_TOOLS_CODING_JOB_RECORDS", True), ("TOOLS_CODING_JOB_RECORDS", False)):
            gig_env = dict(self.env, STUDIO_SETTINGS=os.path.join(self.tmp, "none.json"), **{name: self.ROOT})
            done = subprocess.run([sys.executable, ENTRY, "step", "plan"], cwd=self.gig, env=gig_env,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
            if read:
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertIn(self.ROOT, done.stdout)
            else:
                self.assertNotIn(self.ROOT, done.stdout)
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        self.gig_commit("f1 ask: 범위가 모호하다", {self.rec("asks.md"): "## 1. 지금 · work\n\n범위가 모호하다\n"})
        row = self.js("status")["coding_jobs"][0]
        self.assertEqual((row["turn"], row["asked"]["title"]), ("lead", "f1 ask: 범위가 모호하다"))
        self.js("send", "f1", "범위는 calc.py 하나다")
        self.js("review", "f1")
        self.gig_commit("f1 plan-review: 통과", {self.rec("plan-review.md"): "## 판정\n\n통과\n\n## 지적\n\n- P1 · 좋음 · 경계\n"})
        self.js("resume", "f1")
        self.gig_commit("f1 plan: 처리", {self.rec("plan.md"): plan_text(handling="- P1 · 안 고침 · 범위 밖")})
        self.gig_commit("f1 test: #1 시험", {"test_calc.py": "from calc import add\n"})
        self.gig_commit("f1 run: #1 구현", {"calc.py": "def add(a, b):\n    return a + b\n",
                                           self.rec("plan.md"): plan_text("x", "- P1 · 안 고침 · 범위 밖")})
        self.gig_commit("f1 review: 지적 없음", {
            self.rec("reviewers/behavior.md"): "## 지적\n\n- 없음\n", self.rec("reviewers/docs.md"): "## 지적\n\n- 없음\n",
            self.rec("review.md"): "## 지적\n\n- 없음\n\n## 처리\n\n- 없음\n"})
        self.gig_commit("f1 done: 끝", {self.rec("retro.md"): "## 요구 대조\n\n- R1 → calc.py\n"})
        got = self.js("check", "f1")
        self.assertTrue(got["verify"]["folder"].startswith(os.path.join(self.lead, self.ROOT, ".local", "_verify")))
        self.js("pass", "f1", "--wait", "30")
        self.js("merge", "f1")
        for where in (self.lead, self.gig):
            self.assertFalse(os.path.exists(self.top(where)), where)
        tracked = git(self.lead, "ls-files").splitlines()
        self.assertIn(self.rec("retro.md"), tracked)
        self.assertFalse([p for p in tracked if p.startswith(".agents/coding-jobs/")], tracked)
        exclude = git(self.lead, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()
        with open(os.path.join(exclude, "info", "exclude")) as f:
            self.assertIn("/%s/.local/" % self.ROOT, f.read().splitlines())

    def test_open_flow_keeps_its_place_when_the_root_changes(self):
        """뿌리를 바꿔도 이미 열린 흐름은 record 의 자리 그대로 — 기본으로 연 흐름에 세팅을 나중에 줘도 찾고 이어 간다."""
        self.env["STUDIO_SETTINGS"] = os.path.join(self.tmp, "none.json")
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "verify": {"submit": ["true"], "confirm": ["true"]}}))
        self.open_()
        old = os.path.join(".agents", "coding-jobs", "l1", "f1")
        self.env["STUDIO_SETTINGS"] = self.studio
        self.gig_commit("f1 plan: 설계", {os.path.join(old, "plan.md"): plan_text()})
        row = self.js("status")["coding_jobs"][0]
        self.assertEqual((row["last"], row["turn"]), ("plan", "lead"))
        self.js("review", "f1")
        self.assertTrue(os.path.isfile(os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1", "record.json")))
        # 새 뿌리에는 이 흐름의 기록이 없다(리드의 본 판 기록 _seen 만 그 리드의 뿌리를 따른다)
        self.assertFalse(os.path.exists(os.path.join(self.lead, self.ROOT, ".local", "l1")))
        self.assertFalse(os.path.exists(os.path.join(self.gig, self.ROOT)))


class FarRecordRootTest(FarCase):
    """기본이 아닌 기록 뿌리의 다른 기기 긱 — 그 기기 세팅에 records 칸이 없어도 record·훅 인자·긱 환경에 박힌 뿌리로 돈다.
    그 기기의 .local·긱 홈·검증 기록이 뿌리 아래에 놓이고, 어느 쪽에도 꼭대기 .agents/coding-jobs 가 생기지 않는다."""
    ROOT = "mod/flows"

    def setUp(self):
        super().setUp()
        studio = self.write(self.tmp, "studio.json", json.dumps(
            {"coding-tools": {"coding-job": {"records": {"by_lead": {"l1": self.ROOT}}}}}))
        self.env["STUDIO_SETTINGS"] = studio
        self.env["FAKE_FAR_STUDIO"] = self.write(self.tmp, "far-studio.json", json.dumps({"coding-tools": {}}))  # 그 기기엔 칸이 없다
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "verify": {"run": ["true"]}}))
        self.far_local = os.path.join(self.far_root, self.ROOT, ".local", "l1")
        self.far_home = os.path.join(self.far_local, "_home")
        self.folder = os.path.join(self.gig, self.ROOT, "l1", "f1")

    def rec(self, name):
        return os.path.join(self.ROOT, "l1", "f1", name)

    def record(self):
        with open(os.path.join(self.lead, self.ROOT, ".local", "l1", "f1", "record.json")) as f:
            return json.load(f)

    def no_top(self, *places):
        for where in places:
            self.assertFalse(os.path.exists(os.path.join(where, ".agents", "coding-jobs")), where)

    def test_whole_far_flow_stays_under_the_root(self):
        self.open_()
        record = self.record()
        self.assertEqual((record["records"], record["machine"], record["root"]), (self.ROOT, "far", self.far_root))
        settings = os.path.join(self.far_local, "f1", "work-settings.json")
        with open(settings) as f:
            gig_settings = json.load(f)
        self.assertIn("--records %s" % self.ROOT, json.dumps(gig_settings["hooks"]))
        self.assertEqual(gig_settings["env"]["CODING_TOOLS_CODING_JOB_RECORDS"], self.ROOT)
        self.assertTrue(os.path.isdir(self.far_home))
        self.assertTrue(os.path.isfile(os.path.join(self.folder, "requirements.md")))
        self.no_top(self.lead, self.far_root, self.gig)
        # 그 기기에서 긱이 부르는 명령 — 그 기기 세팅(칸 없음)이 아니라 긱 환경의 뿌리로
        far_env = dict(self.env, STUDIO_SETTINGS=self.env["FAKE_FAR_STUDIO"], CODING_TOOLS_CODING_JOB_RECORDS=self.ROOT)
        done = subprocess.run([sys.executable, ENTRY, "step", "plan"], cwd=self.gig, env=far_env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn(self.ROOT, done.stdout)
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        self.gig_commit("f1 ask: 범위가 모호하다", {self.rec("asks.md"): "## 1. 지금 · work\n\n범위가 모호하다\n"})
        row = self.js("status")["coding_jobs"][0]  # probe(--records)가 그 기기에서 사실을 읽는다
        self.assertEqual((row["machine"], row["turn"], row["asked"]["title"]), ("far", "lead", "f1 ask: 범위가 모호하다"))
        self.js("send", "f1", "범위는 calc.py 하나다")
        self.js("review", "f1")
        self.gig_commit("f1 plan-review: 통과", {self.rec("plan-review.md"): "## 판정\n\n통과\n\n## 지적\n\n- P1 · 좋음 · 경계\n"})
        self.js("resume", "f1")
        self.gig_commit("f1 plan: 처리", {self.rec("plan.md"): plan_text(handling="- P1 · 안 고침 · 범위 밖")})
        self.gig_commit("f1 test: #1 시험", {"test_calc.py": "from calc import add\n"})
        self.gig_commit("f1 run: #1 구현", {"calc.py": "def add(a, b):\n    return a + b\n",
                                           self.rec("plan.md"): plan_text("x", "- P1 · 안 고침 · 범위 밖")})
        self.gig_commit("f1 review: 지적 없음", {
            self.rec("reviewers/behavior.md"): "## 지적\n\n- 없음\n", self.rec("reviewers/docs.md"): "## 지적\n\n- 없음\n",
            self.rec("review.md"): "## 지적\n\n- 없음\n\n## 처리\n\n- 없음\n"})
        self.gig_commit("f1 done: 끝", {self.rec("retro.md"): "## 요구 대조\n\n- R1 → calc.py\n"})
        got = self.js("check", "f1")  # can(--records) 이 그 기기에서 사슬을 본다
        self.assertTrue(got["launched"])
        self.assertTrue(got["verify"]["folder"].startswith(os.path.join(self.far_root, self.ROOT, ".local", "_verify")))
        passed = self.js("pass", "f1", "--wait", "30")  # verify-state(--records) 가 그 기기의 기록을 읽는다
        self.assertIn("검증 통과", passed["why"])
        self.no_top(self.lead, self.far_root, self.gig)
        self.js("merge", "f1")
        self.no_top(self.lead, self.far_root)
        tracked = git(self.lead, "ls-files").splitlines()
        self.assertIn(self.rec("retro.md"), tracked)
        self.assertFalse([p for p in tracked if p.startswith(".agents/")], tracked)
        self.assertFalse(os.path.exists(os.path.join(self.far_local, "f1")))
        self.assertTrue(os.path.isdir(self.far_home))
        self.no_token_anywhere()


class MoveRecordRootTest(FarRecordRootTest):
    """기본이 아닌 뿌리의 흐름을 다른 기기로 옮기고 되가져와 이어 돈다 — 뿌리는 record 의 것 그대로."""

    test_whole_far_flow_stays_under_the_root = None

    def test_move_there_and_back_keeps_the_root(self):
        self.js("open", "f1", "--requirements", self.req, "--lead", "l1")
        self.gig = self.lead_gig
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        got = self.js("move", "f1", "--machine", "far")
        self.assertTrue(got["moved"], got)
        self.gig = os.path.join(self.far, "repo-gig-f1")
        record = self.record()
        self.assertEqual((record["records"], record["machine"]), (self.ROOT, "far"))
        with open(os.path.join(self.far_local, "f1", "work-settings.json")) as f:
            self.assertIn("--records %s" % self.ROOT, json.dumps(json.load(f)["hooks"]))
        self.assertTrue(os.path.isdir(self.far_home))
        row = self.js("status")["coding_jobs"][0]
        self.assertEqual((row["machine"], row["last"], row["turn"]), ("far", "plan", "lead"))
        self.no_top(self.lead, self.far_root, self.gig)
        got = self.js("move", "f1", "--machine", "me")
        self.assertTrue(got["moved"], got)
        self.gig = self.lead_gig
        self.assertNotIn("machine", self.record())
        self.assertEqual(self.record()["records"], self.ROOT)
        self.js("review", "f1")
        self.gig_commit("f1 plan-review: 통과", {self.rec("plan-review.md"): "## 판정\n\n통과\n\n## 지적\n\n- P1 · 좋음 · 경계\n"})
        got = self.js("resume", "f1")
        self.assertTrue(got["text"].startswith("[l1 → l1 gig f1] 설계 검토 끝"))
        self.assertIn(self.ROOT, got["text"])
        row = self.js("status")["coding_jobs"][0]
        self.assertEqual((row["machine"], row["last"]), (None, "plan-review"))
        self.no_top(self.lead, self.far_root, self.lead_gig)


class PausedWatchTest(WatchCase):
    """pause 인 흐름이라도 리드가 기다릴 일(흐름이 직접 돌리는 검증·pause 중에 연 리뷰 긱)이 걸려 있으면 지켜보기가 산다 — 끝을
    알린 뒤 더 기다릴 것이 없으면 스스로 끝난다. 그동안 '긱이 내려갔다' 알림은 없다(리드가 일부러 내렸다). 0.4.13: pause
    중 check 가 지켜보기를 붙이지 않아 검증 끝 알림이 가지 않았다."""

    def run_conf(self, script):
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "verify": {"run": ["sh", "-c", script]}}))

    def paused_done(self):
        self.lead_session()
        self.until_done()
        until(lambda: self.watcher() and self.alive(self.watcher()["pid"]))
        first = self.watcher()["pid"]
        self.js("pause", "f1")
        until(lambda: not self.alive(first))

    def ends_quietly(self, word):
        until(lambda: any(word in t for t in self.told()))
        until(lambda: self.watcher() is None)  # 알린 뒤 기다릴 것이 없다 — 스스로 끝난다
        self.assertFalse(any("내려갔다" in t for t in self.told()), self.told())
        with open(os.path.join(self.local, "record.json")) as f:
            self.assertIn("paused", json.load(f))
        log = open(os.path.join(self.local, "watch.log"), encoding="utf-8").read()
        self.assertIn("pause", log.splitlines()[-1])

    def test_check_while_paused_tells_the_verify_end_then_the_watcher_ends(self):
        self.run_conf("sleep 1; exit 0")
        self.paused_done()
        got = self.js("check", "f1")
        self.assertEqual(got["verify"]["state"], "running")
        until(lambda: self.watcher() and self.alive(self.watcher()["pid"]))
        self.ends_quietly("검증이 끝났다(passed)")
        self.assertTrue(any("coding-job pass f1" in t for t in self.told()))
        self.js("pass", "f1")  # pause 인 채 pass — 더 기다릴 것이 없다, 지켜보기를 다시 붙이지 않는다
        time.sleep(0.6)
        self.assertIsNone(self.watcher())

    def test_failed_verify_while_paused_is_told_too(self):
        self.run_conf("sleep 1; exit 3")
        self.paused_done()
        self.js("check", "f1")
        self.ends_quietly("검증이 끝났다(failed)")

    def test_pause_while_the_verify_runs_keeps_watching_until_it_ends(self):
        # 검증은 넉넉히 돈다 — 2초면 부하에서 pause 가 닿기 전에 끝나, 지켜보기를 남길 까닭(도는 검증)이 사라진다(machine-b 전체 시험에서 한 번 빨강)
        self.run_conf("sleep 10; exit 0")
        self.lead_session()
        self.until_done()
        self.assertEqual(self.js("check", "f1")["verify"]["state"], "running")
        self.js("pause", "f1")
        until(lambda: self.watcher() and self.alive(self.watcher()["pid"]))
        self.ends_quietly("검증이 끝났다(passed)")

    def test_pause_without_anything_to_wait_for_stays_unwatched(self):
        self.lead_session()
        self.until_done()
        until(lambda: any("coding-job check f1" in t for t in self.told()))
        self.js("pause", "f1")
        seen = len(self.told())
        time.sleep(0.8)
        self.assertIsNone(self.watcher())
        self.assertEqual(self.told()[seen:], [])

    def test_review_opened_while_paused_is_watched(self):
        # pause 중 연 설계 검토(리뷰 긱) — 검토가 끝나면 리드 차례(resume)를 알리고, 작업 긱이 없다고 '내려갔다'고 하지 않는다
        self.lead_session()
        self.status_file("l1 gig f1", "busy-talking")
        self.open_()
        self.gig_commit("f1 plan: 설계", {self.rec("plan.md"): plan_text()})
        self.status_file("l1 gig f1", None)
        until(lambda: any("coding-job review f1" in t for t in self.told()))
        first = self.watcher()["pid"]
        self.js("pause", "f1")
        until(lambda: not self.alive(first))
        seen = len(self.told())
        self.status_file("l1 gig f1 review", "busy-talking")
        self.js("review", "f1")
        until(lambda: self.watcher() and self.alive(self.watcher()["pid"]))
        self.gig_commit("f1 plan-review: 통과", {self.rec("plan-review.md"): "## 판정\n\n통과\n\n## 지적\n\n- P1 · 좋음 · 경계\n"})
        self.status_file("l1 gig f1 review", None)
        until(lambda: any("coding-job resume f1" in t for t in self.told()[seen:]))
        until(lambda: self.watcher() is None)
        self.assertFalse(any("내려갔다" in t for t in self.told()), self.told())


class PausedFarTest(FarCase):
    """0.4.14 되돌림: pause 해 두고 버린 다른 기기 흐름의 리드 쪽 facts.json 이 status 때마다 다시 써졌고(그 기기의 옛 검증
    통과가 실렸다), 리드 턴 끝 훅이 그 옛 검증으로 리드를 붙잡았다. pause 전에 끝난 검증은 pause 가 덮고(내려 둠), 기다릴 것이
    없는 pause 흐름은 status 가 그 기기에 닿지 않는다(지켜보기가 살아 있을 때만 — 지켜보기가 사실을 새로 쓴다)."""

    lead_stop = ResumeTest.lead_stop

    def test_paused_after_the_verify_stays_down_and_untouched(self):
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "verify": {"run": ["sh", "-c", "exit 0"]}}))
        self.until_done()
        got = self.js("check", "f1")
        state = os.path.join(self.far_root, ".agents", "coding-jobs", ".local", "_verify", got["tree"], "state.json")
        until(lambda: os.path.exists(state) and json.load(open(state)).get("ended") is not None)
        time.sleep(1.1)  # pause 시각(초)이 검증 끝 뒤가 되게
        self.assertTrue(self.js("pause", "f1")["paused"])
        facts = os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1", "facts.json")
        with open(facts) as f:
            seen = json.load(f)
        self.assertEqual(seen["verify"]["state"], "passed")
        seen["at"] = 1.0  # 표지 — 다시 쓰이면 바뀐다
        with open(facts, "w") as f:
            json.dump(seen, f)
        row = self.js("status")["coding_jobs"][0]
        self.assertEqual((row["turn"], row["paused"]), ("none", True))
        self.assertEqual(json.load(open(facts))["at"], 1.0)
        self.assertIsNone(self.watcher_info())
        self.assertEqual(self.lead_stop().returncode, 0)

    def watcher_info(self):
        try:
            with open(os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1", "watch.json")) as f:
                return json.load(f)
        except OSError:
            return None


class FarUnreachedTest(FarCase):
    """계정이 어긋난 다른 기기의 긱 — 그 기기에 닿지 못하면(연결 시간 초과·거부) reauth·pause 가 실패해도 리드 턴 끝을 막지
    않는다: 밀린 명령을 흐름 기록(unreached)에 남기고 알리기만 하고, 그 기기의 사실(facts.json)이 그 뒤에 새로 쓰이면(지켜보기·
    status 가 다시 닿음) 다시 요구한다. 닿지 못함이 아닌 실패(명령 오류)는 지금처럼 막는다."""

    lead_stop = ResumeTest.lead_stop
    OTHER = "sk-test-far-other-888"

    def stale_far(self):
        self.open_()
        self.env["CLAUDE_CODE_OAUTH_TOKEN"] = self.OTHER  # 리드가 다른 토큰으로 옮겼다
        row = self.js("status")["coding_jobs"][0]
        self.assertEqual((row["stale_token"], row["turn"]), (["work"], "lead"))
        hook = self.lead_stop()
        self.assertEqual(hook.returncode, 2, hook.stderr)
        self.assertIn("coding-job reauth f1", hook.stderr)

    def deferred(self, command, *more):
        started = time.time()
        done = self.flow(command, "f1", *more, ok=False)
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertLess(time.time() - started, 20)  # 짧은 한계로 가린다
        out = json.loads(done.stdout)
        self.assertTrue(out["unreached"], out)
        self.assertIn("닿지 못", done.stderr)
        self.assertTrue(any("coding-job %s f1" % command in n for n in out["notices"]), out["notices"])
        mark = self.record()["unreached"]
        self.assertEqual((mark["command"], mark["machine"]), (command, "far"))
        hook = self.lead_stop()
        self.assertEqual(hook.returncode, 0, hook.stderr)
        told = json.loads(hook.stdout)["systemMessage"]
        self.assertIn("f1", told)
        self.assertIn("coding-job %s f1" % command, told)
        return out

    def test_reauth_on_a_machine_ssh_cannot_reach_is_deferred_until_it_is_seen_again(self):
        self.stale_far()
        self.write(self.bin, "ssh-down", "")
        self.deferred("reauth")
        row = self.js("status")["coding_jobs"][0]  # 그 기기에 닿지 못해 사실을 새로 쓰지 못한다 — 알림 그대로
        self.assertEqual((row["turn"], row["reason"]), ("none", "unreached"))
        self.assertIn("coding-job reauth f1", row["action"])
        self.assertEqual(self.lead_stop().returncode, 0)
        # 기기가 돌아왔다 — status(지켜보기도 같은 길)가 사실을 새로 쓰면 다시 막는다
        os.remove(os.path.join(self.bin, "ssh-down"))
        time.sleep(0.05)
        row = self.js("status")["coding_jobs"][0]
        self.assertEqual((row["turn"], row["reason"]), ("lead", "reauth"))
        hook = self.lead_stop()
        self.assertEqual(hook.returncode, 2, hook.stderr)
        self.assertIn("coding-job reauth f1", hook.stderr)
        got = self.js("reauth", "f1", "--now")
        self.assertEqual(got["gigs"][0]["role"], "work")
        self.assertNotIn("unreached", self.record())

    def test_pause_when_reaching_the_machine_hangs_is_deferred_quickly(self):
        self.stale_far()
        self.write(self.bin, "reach-down", "hang")
        self.deferred("pause")
        self.assertNotIn("paused", self.record())

    def test_reach_refused_is_deferred_and_reauth_all_goes_on(self):
        self.stale_far()
        self.write(self.bin, "reach-down", "agent: far 기기를 준비하지 못했다: ssh: connect to host far-host port 22: "
                                           "Connection refused")
        self.deferred("reauth")
        done = self.flow("reauth", "--all", ok=False)
        self.assertEqual(done.returncode, 0, done.stderr)
        rows = json.loads(done.stdout)["gigs"]
        self.assertEqual([(r["flow"], r["result"]) for r in rows], [("f1", "unreached")])
        self.assertEqual(self.lead_stop().returncode, 0)

    def test_other_failures_still_block(self):
        self.stale_far()
        self.write(self.bin, "reach-down", "agent: 설정에 없는 기기: far")  # 닿지 못함이 아니라 명령 오류
        done = self.flow("reauth", "f1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertNotIn("unreached", self.record())
        self.assertEqual(self.lead_stop().returncode, 2)
        # 앞서 남은 표시도 닿지 못함이 아닌 실패는 걷는다(그 실패를 리드가 봐야 한다)
        self.write(self.bin, "reach-down", "ssh: connect to host far-host port 22: Connection refused")
        self.flow("reauth", "f1", ok=False)
        self.assertIn("unreached", self.record())
        self.write(self.bin, "reach-down", "agent: 설정에 없는 기기: far")
        self.flow("reauth", "f1", ok=False)
        self.assertNotIn("unreached", self.record())
        self.assertEqual(self.lead_stop().returncode, 2)


class AbandonTest(FlowCase):
    """abandon <이름> "<까닭>" — 리드가 흐름을 버린다: 긱·지켜보기를 내리고, 작업 경로와 리드 쪽 흐름 기록(.local)을 치우고, 긱
    가지는 남기고(합쳐지지 않은 가지 보존), 리드 가지에 '<흐름> abandon: <까닭>' 빈 커밋을 남긴다. 그 뒤 status·turns·리드 턴 끝 훅이
    그 흐름을 보지 않는다(0.4.14: pause 해 두고 버린 흐름을 치울 명령이 없었다)."""

    lead_stop = ResumeTest.lead_stop
    record = ResumeTest.record

    def local(self, *names):
        return os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1", *names)

    def test_abandon_keeps_a_tab_the_terminal_cannot_tell_about(self):
        # 터미널 프리셋에 tty 동작이 없으면(바꿔 끼운 프리셋) 셸만 남았는지 몰라 닫지 않고 알린다 — 버리기는 그대로 끝난다
        with open(os.path.join(TESTS, "fake-terminals.json")) as f:
            conf = json.load(f)
        conf["presets"]["fake"].pop("tty")
        self.env["CODING_TOOLS_GIG_TERMINALS_FILE"] = self.write(self.tmp, "terminals.json", json.dumps(conf))
        handle = self.open_()["handle"]
        got = self.js("abandon", "f1", "시험")
        self.assertIn("work 탭은 남김(알림)", got["steps"])
        self.assertTrue(any(handle in n and "확인할 수 없어" in n for n in got["notices"]), got["notices"])
        self.assertFalse(os.path.exists(os.path.join(self.home, "fake-closed.log")))

    def test_abandon_drops_the_flow_but_keeps_the_branch(self):
        self.until_done()
        pid = self.record()["gigs"]["work"]["pid"]
        tip = git(self.gig, "rev-parse", "HEAD")
        lead_head = git(self.lead, "rev-parse", "HEAD")
        got = self.js("abandon", "f1", "다른 흐름 f2 로 대체")
        self.assertEqual((got["flow"], got["reason"]), ("f1", "다른 흐름 f2 로 대체"))
        self.assertEqual(got["branch"], {"name": "gig/l1/f1", "tip": tip, "machine": None, "exists": True})
        self.assertIn("work 긱 내림", got["steps"])
        self.assertIn("작업 경로 지움", got["steps"])
        wait_gone([pid])
        self.assertFalse(os.path.exists(self.gig))
        self.assertEqual(git(self.lead, "rev-parse", "gig/l1/f1"), tip)  # 가지는 남는다
        self.assertFalse(os.path.exists(self.local("record.json")))
        self.assertFalse(os.path.exists(self.local("watch.json")))
        self.assertFalse(os.path.exists(self.local("work-settings.json")))
        # 리드 가지에 버린 기록 — 빈 커밋, 리드 머리 바로 위
        self.assertEqual(git(self.lead, "log", "-1", "--format=%s"), "f1 abandon: 다른 흐름 f2 로 대체")
        self.assertEqual(git(self.lead, "rev-parse", "HEAD^"), lead_head)
        self.assertEqual(git(self.lead, "diff", "--name-only", "HEAD^", "HEAD"), "")
        self.assertIn(tip, git(self.lead, "log", "-1", "--format=%b"))
        self.assertEqual(got["commit"], git(self.lead, "rev-parse", "HEAD"))
        self.assertEqual(self.js("status")["coding_jobs"], [])
        self.assertEqual(self.lead_stop().returncode, 0)
        # 같은 이름으로 다시 열기 — 가지가 남아 있어 막힌다(버린 가지를 덮지 않는다), 까닭 글에 버린 흐름이라는 것
        done = self.flow("open", "f1", "--requirements", self.req, "--lead", "l1", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("abandon", done.stderr)
        self.assertIn("gig/l1/f1", done.stderr)

    def test_paused_flow_with_an_old_passed_verify_is_dropped(self):
        # check(검증 통과) 뒤 pause 해 두고 버린 흐름
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "verify": {"run": ["sh", "-c", "exit 0"]}}))
        self.until_done()
        got = self.js("check", "f1")
        state = os.path.join(self.lead, ".agents", "coding-jobs", ".local", "_verify", got["tree"], "state.json")
        until(lambda: os.path.exists(state) and json.load(open(state)).get("ended") is not None)
        self.js("pause", "f1")
        got = self.js("abandon", "f1", "버림")
        self.assertIn("이미 내려가 있었다", " ".join(got["steps"]))
        self.assertTrue(os.path.exists(state))  # 검증 기록은 다른 흐름이 같이 쓴다 — merge 처럼 둔다
        self.assertEqual(self.lead_stop().returncode, 0)
        self.assertEqual(self.js("status")["coding_jobs"], [])

    def test_uncommitted_changes_stop_unless_keep_worktree(self):
        self.open_()
        self.write(self.gig, "half.txt", "작업 중\n")
        done = self.flow("abandon", "f1", "버림", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("커밋 안 된 변경", done.stderr)
        self.assertIn("--keep-worktree", done.stderr)
        self.assertTrue(os.path.exists(self.local("record.json")))  # 아무것도 바꾸지 않았다
        self.assertEqual(self.js("status")["coding_jobs"][0]["work"], "idle")
        tip = git(self.gig, "rev-parse", "HEAD")
        got = self.js("abandon", "f1", "버림", "--keep-worktree")
        self.assertEqual(open(os.path.join(self.gig, "half.txt")).read(), "작업 중\n")
        self.assertEqual(git(self.gig, "rev-parse", "HEAD"), tip)
        self.assertEqual(git(self.gig, "rev-parse", "--abbrev-ref", "HEAD"), "HEAD")  # 가지에서 뗐다 — 흐름에서 빠진다
        self.assertTrue(any(self.gig in k for k in got["kept"]), got["kept"])
        self.assertEqual(git(self.lead, "rev-parse", "gig/l1/f1"), tip)
        self.assertEqual(self.js("status")["coding_jobs"], [])
        self.assertEqual(self.lead_stop().returncode, 0)

    def test_reason_is_required_and_lead_seat_only(self):
        self.open_()
        self.assertEqual(self.flow("abandon", "f1", ok=False).returncode, 2)
        done = self.flow("abandon", "f1", "  ", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("까닭", done.stderr)
        lead_home = self.env["CLAUDE_CONFIG_DIR"]
        other = os.path.join(self.tmp, "other-home")
        os.makedirs(other)
        self.env["CLAUDE_CONFIG_DIR"] = other
        done = self.flow("abandon", "f1", "버림", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("리드 세션이 아닌 자리", done.stderr)
        self.env["CLAUDE_CONFIG_DIR"] = lead_home
        self.assertTrue(os.path.exists(self.local("record.json")))
        self.assertTrue(os.path.isdir(self.gig))


class FarAbandonTest(FarCase):
    """다른 기기 긱의 흐름을 버린다 — 그 기기의 작업 경로·흐름 기록(.local)도 치우고 그 기기의 가지는 남긴다."""

    lead_stop = ResumeTest.lead_stop

    def test_abandon_on_another_machine(self):
        self.until_done()
        tip = git(self.gig, "rev-parse", "HEAD")
        got = self.js("abandon", "f1", "다른 흐름으로 대체")
        self.assertEqual(got["branch"], {"name": "gig/l1/f1", "tip": tip, "machine": "far", "exists": True})
        self.assertFalse(os.path.exists(self.gig))
        self.assertEqual(git(self.far_root, "rev-parse", "gig/l1/f1"), tip)  # 그 기기의 가지는 남는다
        self.assertFalse(os.path.exists(os.path.join(self.far_local, "f1")))
        self.assertTrue(os.path.isdir(self.far_home))  # 긱 홈은 다른 흐름이 같이 쓴다
        self.assertFalse(os.path.exists(os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1")))
        self.assertEqual(git(self.lead, "log", "-1", "--format=%s"), "f1 abandon: 다른 흐름으로 대체")
        self.assertEqual(self.js("status")["coding_jobs"], [])
        self.assertEqual(self.lead_stop().returncode, 0)
        self.no_token_anywhere()


class GoneWorktreeAbandonTest(FlowCase):
    """0.4.16: 사람이 긱 작업 경로를 이미 git worktree remove 로 치운 흐름을 abandon 하면 guard probe 가 '긱 작업 경로가
    아니다'로 멈췄다. abandon 은 이미 없는 것은 건너뛰고(steps 에 '이미 없었다') 나머지를 치운다."""

    lead_stop = ResumeTest.lead_stop

    def local(self, *names):
        return os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1", *names)

    def test_worktree_removed_by_hand(self):
        self.until_done()
        tip = git(self.gig, "rev-parse", "HEAD")
        git(self.lead, "worktree", "remove", self.gig)
        notes = "\n".join(self.js("status")["notices"])
        self.assertIn("긱 작업 경로가 없다", notes)
        self.assertIn("coding-job abandon f1", notes)
        got = self.js("abandon", "f1", "사람이 작업 경로를 치움")
        self.assertIn("작업 경로는 이미 없었다", got["steps"])
        self.assertEqual(got["branch"], {"name": "gig/l1/f1", "tip": tip, "machine": None, "exists": True})
        self.assertEqual(git(self.lead, "rev-parse", "gig/l1/f1"), tip)
        self.assertFalse(os.path.exists(self.local()))
        self.assertEqual(git(self.lead, "log", "-1", "--format=%s"), "f1 abandon: 사람이 작업 경로를 치움")
        self.assertIn("긱 작업 경로는 이미 없었다", git(self.lead, "log", "-1", "--format=%b"))
        self.assertEqual(self.js("status")["coding_jobs"], [])
        self.assertEqual(self.lead_stop().returncode, 0)

    def test_branch_gone_too(self):
        self.open_()
        git(self.lead, "worktree", "remove", self.gig)
        git(self.lead, "branch", "-D", "gig/l1/f1")  # 시험이 꾸미는 꼴 — 사람이 가지까지 지웠다
        got = self.js("abandon", "f1", "모두 치워짐")
        self.assertEqual(got["branch"], {"name": "gig/l1/f1", "tip": None, "machine": None, "exists": False})
        self.assertIn("긱 가지는 이미 없었다", got["steps"])
        self.assertFalse(os.path.exists(self.local()))
        self.assertIn("긱 가지: gig/l1/f1 — 이미 없었다", git(self.lead, "log", "-1", "--format=%b"))


class FarGoneWorktreeAbandonTest(FarCase):
    lead_stop = ResumeTest.lead_stop

    def test_far_worktree_removed_by_hand(self):
        self.until_done()
        tip = git(self.gig, "rev-parse", "HEAD")
        git(self.far_root, "worktree", "remove", self.gig)
        got = self.js("abandon", "f1", "그 기기에서 치움")
        self.assertIn("작업 경로는 이미 없었다", got["steps"])
        self.assertEqual(got["branch"], {"name": "gig/l1/f1", "tip": tip, "machine": "far", "exists": True})
        self.assertEqual(git(self.far_root, "rev-parse", "gig/l1/f1"), tip)
        self.assertFalse(os.path.exists(os.path.join(self.far_local, "f1")))
        self.assertFalse(os.path.exists(os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1")))
        self.assertIn("긱 작업 경로는 이미 없었다", git(self.lead, "log", "-1", "--format=%b"))
        self.assertEqual(self.lead_stop().returncode, 0)
        # 그 기기의 흐름 기록 자리가 이미 없는 꼴 — 다시 치울 것이 없다고 적는다(다른 흐름 하나 더 열 것 없이 도우미로)
        self.assertEqual(self.js("status")["coding_jobs"], [])

    def test_unreachable_machine_needs_local_only(self):
        self.until_done()
        self.env["STUDIO_REACH"] = "%s -c 'import sys; sys.exit(3)'" % sys.executable  # 그 기기가 꺼져 있다
        done = self.flow("abandon", "f1", "기기가 꺼짐", ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("--local-only", done.stderr)
        got = self.js("abandon", "f1", "기기가 꺼짐", "--local-only")
        self.assertEqual(got["branch"], {"name": "gig/l1/f1", "tip": None, "machine": "far", "exists": None})
        self.assertTrue(any("남았을 수 있다" in n and self.gig in n for n in got["notices"]), got["notices"])
        self.assertTrue(os.path.isdir(self.gig))  # 그 기기의 것은 건드리지 않았다
        self.assertFalse(os.path.exists(os.path.join(self.lead, ".agents", "coding-jobs", ".local", "l1", "f1")))
        self.assertEqual(git(self.lead, "log", "-1", "--format=%s"), "f1 abandon: 기기가 꺼짐")
        self.assertIn("--local-only", git(self.lead, "log", "-1", "--format=%b"))
        self.assertEqual(self.lead_stop().returncode, 0)
        # 이 기기의 흐름에는 --local-only 를 받지 않는다


class WhoamiTest(unittest.TestCase):
    """whoami [--cwd <자리>] — 이 세션이 긱인가(묻는 쪽이 누구든 쓰는 입구, 판정은 guard whoami). 늘 종료 0."""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="c-whoami-"))
        self.lead = os.path.join(self.tmp, "lead")
        self.gig = os.path.join(self.tmp, "lead-gig-f1")
        os.makedirs(self.lead)
        git(self.lead, "init", "-q", "-b", "main")
        git(self.lead, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "init")
        git(self.lead, "worktree", "add", "-q", "-b", "gig/l1/f1", self.gig, "HEAD")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def whoami(self, cwd, start=None):
        env = dict(os.environ)
        env.pop("CLAUDE_PROJECT_DIR", None)
        if start:
            env["CLAUDE_PROJECT_DIR"] = start
        done = subprocess.run([sys.executable, ENTRY, "whoami", "--cwd", cwd], env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_gig_and_not(self):
        self.assertEqual(self.whoami(self.gig), {"gig": True})
        self.assertEqual(self.whoami(self.lead), {"gig": False})
        self.assertEqual(self.whoami(self.tmp), {"gig": False})
        self.assertEqual(self.whoami(self.lead, start=self.gig), {"gig": True})


class StateTest(FlowCase):
    """state <흐름>… [--lead <리드>] — 흐름의 지금 상태(열림·멈춤·합쳐짐·버림·없음)를 닫힌 흐름까지(묻는 쪽이 누구든 쓰는 입구).
    열린 흐름은 리드 쪽 긱 기록(.local), 닫힌 흐름은 리드 가지의 기록 커밋(merge·abandon)으로 안다. 읽기만 한다."""

    def state(self, *names, lead="l1", ok=True):
        args = ["state"] + list(names) + (["--lead", lead] if lead else [])
        done = self.flow(*args, ok=ok)
        return json.loads(done.stdout) if ok else done

    def states(self, *names, **kw):
        return {row["flow"]: row["state"] for row in self.state(*names, **kw)["flows"]}

    def test_never_opened_is_none(self):
        self.assertEqual(self.states("f1", "f2"), {"f1": "none", "f2": "none"})

    def test_open_pause_resume(self):
        self.open_()
        self.assertEqual(self.states("f1", "f2"), {"f1": "open", "f2": "none"})
        self.js("pause", "f1")
        self.assertEqual(self.states("f1"), {"f1": "paused"})
        self.js("resume", "f1")
        self.assertEqual(self.states("f1"), {"f1": "open"})

    def test_merged(self):
        self.until_done()
        self.js("check", "f1")
        self.js("pass", "f1")
        self.js("merge", "f1")
        self.assertEqual(self.states("f1"), {"f1": "merged"})
        self.assertEqual(self.states("f1", lead="l2"), {"f1": "none"})  # 흐름의 신원은 (리드, 이름)

    def test_abandoned(self):
        self.open_()
        self.js("abandon", "f1", "대체")
        self.assertEqual(self.states("f1"), {"f1": "abandoned"})
        self.assertEqual(self.states("f1", lead="l2"), {"f1": "none"})

    def test_lead_from_session_agent_or_stop(self):
        self.open_()
        self.env["STUDIO_AGENT"] = "l1"
        self.assertEqual(self.states("f1", lead=None), {"f1": "open"})
        self.env.pop("STUDIO_AGENT")
        done = self.state("f1", lead=None, ok=False)
        self.assertEqual(done.returncode, 2)
        self.assertIn("--lead", done.stderr)

    def test_bad_name_stops(self):
        done = self.state("환불", ok=False)
        self.assertEqual(done.returncode, 2)

    def test_reads_only(self):
        """판이 바뀐 것 알림(_seen)을 먹지 않고 아무것도 쓰지 않는다 — 훅이 턴마다 물어도 리드 명령의 알림이 그대로 나간다."""
        self.open_()
        seen = os.path.join(self.lead, ".agents", "coding-jobs", ".local", "_seen")
        shutil.rmtree(seen, ignore_errors=True)
        head = git(self.lead, "rev-parse", "HEAD")
        got = self.state("f1")
        self.assertEqual(got["lead"], "l1")
        self.assertNotIn("notices", got)
        self.assertFalse(os.path.exists(seen))
        self.assertEqual(git(self.lead, "rev-parse", "HEAD"), head)


class ReuseTest(FlowCase):
    """리베이스 뒤 앞 통과 재사용(libs/reuse.py) — 바탕에 새로 들어온 파일이 흐름이 바꾼 파일과 겹치지 않고 제외 글롭
    (verify.reuse_never — 칸이 없으면 플러그인 기본)에도 걸리지 않으면 검증을 다시 돌지 않고 check·pass 를 '재사용' 으로 남긴다."""

    def conf(self, **verify):
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "verify": verify}))

    def lead_commit(self, rel, text):
        self.write(self.lead, rel, text)
        git(self.lead, "add", "-A")
        git(self.lead, "commit", "-qm", "lead %s" % rel)

    def passed(self):
        """기본 설정(제외 글롭 = 플러그인 기본)으로 check·pass 를 남긴 뒤, 확인 명령을 늘 실패로 바꾼다 — 뒤의 pass 는 재사용으로만 남는다."""
        self.conf(submit=["true"], confirm=["true"])
        self.until_done()
        self.js("check", "f1")
        self.js("pass", "f1")
        self.conf(submit=["true"], confirm=["false"])

    def last_body(self, step):
        return git(self.gig, "log", "-1", "--format=%B", "--grep", "^f1 %s:" % step)

    def test_merge_reuses_when_base_change_does_not_overlap(self):
        self.passed()
        self.lead_commit("lead.txt", "x")
        got = self.js("merge", "f1")
        self.assertIn("앞 통과 재사용·check·pass 기록 커밋", got["steps"])
        self.assertIn("fast-forward 합침", got["steps"])
        self.assertEqual(got["reused"]["reused"]["files"], 1)
        first = got["reused"]["reused"]["pass"]  # 리베이스로 다시 쓰인 앞 pass
        self.assertEqual(git(self.lead, "log", "-1", "--format=%s", first), "f1 pass: 확인 명령 통과: true")
        line = "재사용: 앞 통과 %s, 바탕 변경 1파일 겹침 없음" % first[:12]
        subjects = git(self.lead, "log", "--format=%s", "-6").splitlines()
        self.assertIn("f1 check: 앞 통과 재사용", subjects)
        self.assertIn("f1 pass: %s" % line, subjects)
        body = git(self.lead, "log", "-1", "--format=%B", "--grep", "^f1 pass: 재사용")
        self.assertIn(line, body)
        self.assertIn("코드 트리: ", body)
        self.assertIn("검증한 커밋: ", body)

    def test_overlap_reruns(self):
        self.lead_commit("shared.txt", "a\n1\n2\n3\n4\n5\nb\n")
        self.passed()
        # 흐름이 shared.txt 첫 줄을 바꾸고 check·pass 를 다시 — 리드는 끝 줄을 바꾼다(부딪히지 않고 겹친다)
        self.gig_commit("f1 fix: 공유", {"shared.txt": "A\n1\n2\n3\n4\n5\nb\n"})
        self.gig_commit("f1 done: 다시")
        self.conf(submit=["true"], confirm=["true"])
        self.js("check", "f1")
        self.js("pass", "f1")
        self.conf(submit=["true"], confirm=["false"])
        self.lead_commit("shared.txt", "a\n1\n2\n3\n4\n5\nB\n")
        done = self.flow("merge", "f1", ok=False)
        self.assertIn("리베이스로 코드 트리가 바뀌어 pass 가 무효", done.stderr)
        self.assertNotIn("재사용", git(self.gig, "log", "--format=%s"))

    def overlapped(self, files, **verify):
        """files(경로 → 첫 줄 바꿀 글) 를 바탕에 두고 흐름이 첫 줄을, 리드가 끝 줄을 바꿔 겹치게 한다(부딪히지 않음). 마지막
        설정은 확인 명령 늘 실패 + verify."""
        for rel in files:
            self.lead_commit(rel, "a\n1\n2\n3\n4\n5\nb\n")
        self.passed()
        self.gig_commit("f1 fix: 겹침", dict((rel, "A\n1\n2\n3\n4\n5\nb\n") for rel in files))
        self.gig_commit("f1 done: 다시")
        self.conf(submit=["true"], confirm=["true"])
        self.js("check", "f1")
        self.js("pass", "f1")
        self.conf(submit=["true"], confirm=["false"], **verify)
        for rel in files:
            self.write(self.lead, rel, "a\n1\n2\n3\n4\n5\nB\n")
        git(self.lead, "add", "-A")
        git(self.lead, "commit", "-qm", "lead 겹침")

    # 합친 트리(지금 머리)에서 도는지 — 흐름의 첫 줄(A)과 바탕의 끝 줄(B)이 함께 있어야 0
    MERGED = ["sh", "-c", "grep -qx A web/AGENTS.md && grep -qx B web/AGENTS.md"]

    def test_overlap_ok_with_check_reuses(self):
        self.overlapped(["web/AGENTS.md", "docs/C/spec.md"], reuse_overlap_ok=["AGENTS.md", "docs/*"],
                        reuse_overlap_check=[self.MERGED, ["true"]])
        got = self.js("merge", "f1")
        self.assertIn("앞 통과 재사용·check·pass 기록 커밋", got["steps"])
        reused = got["reused"]["reused"]
        self.assertEqual(reused["overlap_ok"], ["docs/C/spec.md(docs/*)", "web/AGENTS.md(AGENTS.md)"])
        self.assertEqual([c["exit_code"] for c in reused["overlap_checks"]], [0, 0])
        for step in ("pass: 재사용", "check: 앞 통과 재사용"):
            body = git(self.lead, "log", "-1", "--format=%B", "--grep", "^f1 %s" % step)
            line = [n for n in body.splitlines() if n.startswith("겹침 넘김")]
            self.assertEqual(len(line), 1, body)
            self.assertIn("겹침 넘김(verify.reuse_overlap_ok): docs/C/spec.md(docs/*), web/AGENTS.md(AGENTS.md)", line[0])
            self.assertIn("합친 트리 가벼운 검사(verify.reuse_overlap_check) 2개 통과", line[0])
            self.assertIn("true 종료 0", line[0])

    def test_overlap_ok_without_check_reruns(self):
        self.overlapped(["web/AGENTS.md"], reuse_overlap_ok=["AGENTS.md"])
        notices = self.notices_of_merge()
        self.assertTrue(any("verify.reuse_overlap_check" in n and "web/AGENTS.md" in n for n in notices), notices)

    def test_overlap_check_failure_reruns(self):
        self.overlapped(["web/AGENTS.md"], reuse_overlap_ok=["AGENTS.md"],
                        reuse_overlap_check=[["true"], ["sh", "-c", "echo 금지어; exit 3"]])
        notices = self.notices_of_merge()
        self.assertTrue(any("verify.reuse_overlap_check" in n and "종료 3" in n for n in notices), notices)
        self.assertNotIn("재사용", git(self.gig, "log", "--format=%s"))

    def test_overlap_check_timeout_reruns(self):
        self.overlapped(["web/AGENTS.md"], reuse_overlap_ok=["AGENTS.md"], reuse_overlap_check=[["sleep", "60"]])
        notices = self.notices_of_merge()
        self.assertTrue(any("verify.reuse_overlap_check" in n and "시간 한계" in n for n in notices), notices)

    def test_overlap_seconds_from_settings_extends_limit(self):
        # 시험 조절 값(3초)을 넘는 검사도 설정 verify.reuse_overlap_seconds 안이면 끝까지 기다린다(잠금 줄을 기다리는 VM 검사)
        self.overlapped(["web/AGENTS.md"], reuse_overlap_ok=["AGENTS.md"], reuse_overlap_check=[["sleep", "4"]],
                        reuse_overlap_seconds=30)
        got = self.js("merge", "f1")
        self.assertEqual([c["exit_code"] for c in got["reused"]["reused"]["overlap_checks"]], [0])

    def test_overlap_seconds_from_settings_shortens_limit(self):
        self.overlapped(["web/AGENTS.md"], reuse_overlap_ok=["AGENTS.md"], reuse_overlap_check=[["sleep", "2"]],
                        reuse_overlap_seconds=1)
        notices = self.notices_of_merge()
        self.assertTrue(any("verify.reuse_overlap_check" in n and "시간 한계 1초" in n for n in notices), notices)

    def test_overlap_seconds_bad_value_stops(self):
        self.overlapped(["web/AGENTS.md"])
        for bad in (0, -1, "60", True):
            self.conf(submit=["true"], confirm=["false"], reuse_overlap_ok=["AGENTS.md"], reuse_overlap_check=[["true"]],
                      reuse_overlap_seconds=bad)
            self.assertIn("verify.reuse_overlap_seconds", self.flow("check", "f1", ok=False).stderr, bad)

    def test_overlap_ok_partial_reruns(self):
        self.overlapped(["web/AGENTS.md", "shared.txt"], reuse_overlap_ok=["AGENTS.md"], reuse_overlap_check=[["true"]])
        notices = self.notices_of_merge()
        line = [n for n in notices if "겹친다" in n]
        self.assertTrue(line, notices)
        self.assertIn("shared.txt", line[0])
        self.assertNotIn("web/AGENTS.md", line[0])

    def test_overlap_ok_does_not_bypass_never(self):
        self.overlapped(["web/AGENTS.md"], reuse_overlap_ok=["AGENTS.md"], reuse_overlap_check=[["true"]])
        self.lead_commit("web/package.json", "{}\n")
        notices = self.notices_of_merge()
        self.assertTrue(any("verify.reuse_never" in n and "web/package.json(package.json)" in n for n in notices), notices)

    def test_overlap_ok_default_empty_reruns(self):
        self.overlapped(["web/AGENTS.md"], reuse_overlap_check=[["true"]])
        self.assertTrue(any("겹친다" in n and "web/AGENTS.md" in n for n in self.notices_of_merge()))

    def test_overlap_settings_bad_value_stops(self):
        self.overlapped(["web/AGENTS.md"], reuse_overlap_ok=["AGENTS.md", ""])
        self.assertIn("verify.reuse_overlap_ok", self.flow("merge", "f1", ok=False).stderr)
        self.conf(submit=["true"], confirm=["false"], reuse_overlap_ok=["AGENTS.md"], reuse_overlap_check=[[]])
        self.assertIn("verify.reuse_overlap_check", self.flow("check", "f1", ok=False).stderr)  # 설정은 check 첫머리에 읽는다

    def notices_of_merge(self):
        """멈춘 merge 의 멈춤 글 줄들 — 재사용하지 못한 까닭이 붙는다."""
        done = self.flow("merge", "f1", ok=False)
        self.assertIn("pass 가 무효", done.stderr)
        return done.stderr.splitlines()

    def test_default_never_globs_rerun(self):
        self.passed()
        self.lead_commit("web/package.json", "{}\n")
        notices = self.notices_of_merge()
        self.assertTrue(any("verify.reuse_never" in n and "web/package.json(package.json)" in n for n in notices), notices)

    def test_never_globs_from_settings(self):
        self.passed()
        self.conf(submit=["true"], confirm=["false"], reuse_never=["docs/*"])
        self.lead_commit("docs/a.md", "x\n")
        self.assertTrue(any("docs/a.md(docs/*)" in n for n in self.notices_of_merge()))

    def passed_with(self, files):
        """흐름이 files 를 더 바꾼 뒤 check·pass 를 다시 남긴다(확인 명령은 뒤에 늘 실패로)."""
        self.passed()
        self.gig_commit("f1 fix: 계약", files)
        self.gig_commit("f1 done: 다시")
        self.conf(submit=["true"], confirm=["true"])
        self.js("check", "f1")
        self.js("pass", "f1")
        self.conf(submit=["true"], confirm=["false"])

    CONTRACT = {"api/contract/UserContract.java": "package api.contract;\n\npublic class UserContract {\n  public static class Page {}\n}\n"}

    def test_flow_contract_reused_when_base_does_not_use_it(self):
        self.passed_with(self.CONTRACT)
        self.lead_commit("app/Other.java", "package app;\n\nclass Other { User user; }\n")
        got = self.js("merge", "f1")
        self.assertIn("앞 통과 재사용·check·pass 기록 커밋", got["steps"])
        self.assertEqual(got["reused"]["reused"]["contracts"], ["api/contract/UserContract.java"])
        body = git(self.lead, "log", "-1", "--format=%B", "--grep", "^f1 pass: 재사용")
        self.assertIn("흐름 쪽 계약: api/contract/UserContract.java", body)

    def test_flow_contract_reruns_when_base_uses_it(self):
        self.passed_with(self.CONTRACT)
        self.lead_commit("app/Use.java", "package app;\n\nimport api.contract.UserContract;\n\nclass Use {}\n")
        notices = self.notices_of_merge()
        self.assertTrue(any("api/contract/UserContract.java" in n and "app/Use.java" in n for n in notices), notices)

    def test_flow_contract_nested_name_used_by_base_reruns(self):
        self.passed_with(self.CONTRACT)
        self.lead_commit("app/Use.java", "package app;\n\nclass Use { Page page; }\n")  # 같은 이름 — 쓰는 자리로 본다
        self.assertTrue(any("app/Use.java" in n for n in self.notices_of_merge()))

    def test_flow_contract_ts_export_used_by_base_reruns(self):
        self.passed_with({"packages/contract/src/user.ts": "export interface UserDto { id: string }\n"})
        self.lead_commit("web/a.ts", "import { UserDto } from '@org/shared';\n")
        self.assertTrue(any("packages/contract/src/user.ts" in n and "web/a.ts" in n for n in self.notices_of_merge()))

    def test_flow_never_path_of_unknown_form_reruns(self):
        self.passed_with({"web/package.json": "{}\n"})
        self.lead_commit("lead.txt", "x")
        notices = self.notices_of_merge()
        self.assertTrue(any("verify.reuse_never" in n and "web/package.json(package.json)" in n for n in notices), notices)

    def test_unverified_pass_is_not_reused(self):
        self.conf()
        self.until_done()
        self.js("check", "f1")
        self.js("pass", "f1", "--unverified", "시험")
        self.lead_commit("lead.txt", "x")
        self.assertTrue(any("검증 없이 넘긴" in n for n in self.notices_of_merge()))

    def test_rebase_reuses_and_chains(self):
        self.passed()
        self.lead_commit("lead.txt", "x")
        got = self.js("rebase", "f1")
        self.assertIn("앞 통과 재사용·check·pass 기록 커밋", got["steps"])
        self.lead_commit("lead2.txt", "y")  # 재사용 pass 를 근원으로 한 번 더 — 바탕 변경은 그 뒤 1파일
        got = self.js("merge", "f1")
        self.assertIn("fast-forward 합침", got["steps"])
        source = got["reused"]["reused"]["pass"]
        self.assertTrue(git(self.lead, "log", "-1", "--format=%s", source).startswith("f1 pass: 재사용: "))
        self.assertIn("재사용: 앞 통과 %s, 바탕 변경 1파일 겹침 없음" % source[:12],
                      git(self.lead, "log", "--format=%s", "-6"))

    def test_check_reuses_after_rebase_without_reuse(self):
        self.passed()
        self.conf(submit=["true"], confirm=["false"], reuse_never=["*"])
        self.lead_commit("lead.txt", "x")
        self.js("rebase", "f1")  # 제외 '*' — 재사용하지 않는다
        self.assertNotIn("재사용", git(self.gig, "log", "--format=%s"))
        self.conf(submit=["false"], confirm=["false"])  # 맡기는 명령도 실패 — check 는 재사용으로만 지나간다
        got = self.js("check", "f1")
        self.assertFalse(got["submitted"])
        self.assertIn("재사용", got["note"])
        self.assertIn("pass 유효", self.js("merge", "f1")["steps"])

    def test_check_reuses_when_only_records_changed_after_pass(self):
        """pass 뒤 긱이 흐름 기록만 고쳐 fix·done 을 다시 남겨도(코드 트리 같음) check 는 맡기지 않고 앞 통과를 다시 쓴다."""
        self.passed()
        first = git(self.gig, "log", "-1", "--format=%H", "--grep", "^f1 pass:").strip()
        self.gig_commit("f1 fix: 처리 — 기록 해시 맞춤", {self.rec("asks.md"): "기록 해시 맞춤\n"})
        self.gig_commit("f1 done: 기록 고침", {self.rec("retro.md"): "## 요구 대조\n\n- R1 → calc.py(고침)\n"})
        self.conf(submit=["false"], confirm=["false"])  # 맡기는 명령이 돌면 check 가 멈춘다 — 재사용으로만 지나간다
        got = self.js("check", "f1")
        self.assertFalse(got["submitted"])
        self.assertIn("재사용: 앞 통과 %s, 코드 트리 같음" % first[:12], got["note"])
        body = self.last_body("pass")
        self.assertIn("코드 트리: %s" % got["tree"], body)
        self.assertIn("커밋: %s" % git(self.gig, "rev-parse", "HEAD~2").strip(), body)  # check·pass 앞 done 커밋
        self.assertIn("pass 유효", self.js("merge", "f1")["steps"])

    def test_check_submits_when_code_changed_after_pass(self):
        self.passed()
        self.gig_commit("f1 fix: 코드 고침", {"calc.py": "def add(a, b):\n    return b + a\n"})
        self.gig_commit("f1 done: 끝", {self.rec("retro.md"): "## 요구 대조\n\n- R1 → calc.py(고침)\n"})
        got = self.js("check", "f1")
        self.assertTrue(got["submitted"])
        self.assertNotIn("재사용", got["note"])

    def test_check_does_not_reuse_unverified_pass_of_same_tree(self):
        self.conf()
        self.until_done()
        self.js("check", "f1")
        self.js("pass", "f1", "--unverified", "시험")
        self.gig_commit("f1 done: 기록 고침", {self.rec("retro.md"): "## 요구 대조\n\n- R1 → calc.py(고침)\n"})
        self.conf(submit=["true"])
        got = self.js("check", "f1")
        self.assertTrue(got["submitted"])

    def test_run_way_does_not_launch_on_reuse(self):
        mark = os.path.join(self.tmp, "ran")
        self.conf(run=["sh", "-c", "echo x >> %s" % mark])
        self.until_done()
        tree = self.js("check", "f1")["tree"]
        state = os.path.join(self.lead, ".agents", "coding-jobs", ".local", "_verify", tree, "state.json")
        wait_until(lambda: json.load(open(state)).get("ended") is not None)
        self.js("pass", "f1")
        self.lead_commit("lead.txt", "x")
        got = self.js("merge", "f1")
        self.assertIn("앞 통과 재사용·check·pass 기록 커밋", got["steps"])
        self.assertEqual(open(mark).read(), "x\n")  # 검증 명령은 처음 한 번만 돌았다


class ReuseMatchTest(unittest.TestCase):
    def test_globs(self):
        sys.path.insert(0, SCRIPTS)
        from coding_job.libs import reuse
        self.assertEqual(reuse.matches("backend/build.gradle.kts", ["*.gradle.kts"]), "*.gradle.kts")
        self.assertEqual(reuse.matches("backend/libs/x/A.java", ["libs"]), "libs")
        self.assertEqual(reuse.matches("backend/E_interface/A.java", ["*interface*"]), "*interface*")
        self.assertIsNone(reuse.matches("backend/app/A.java", ["libs", "*.gradle"]))
        self.assertEqual(reuse.matches("docs/a/b.md", ["docs/*"]), "docs/*")
        self.assertIsNone(reuse.matches("x/docs/b.md", ["docs/*"]))
        self.assertEqual(reuse.matches("anything", ["*"]), "*")

    def names(self, path, text, never=("*contract*", "libs")):
        sys.path.insert(0, SCRIPTS)
        from coding_job.libs import reuse
        return reuse.contract_names(path, [text], list(never))

    def test_contract_names_java(self):
        got = self.names("api/contract/UserContract.java", "public class UserContract { interface Port {} }\nenum Kind {}\n")
        self.assertEqual(got, {"UserContract", "Port", "Kind", "contract"})
        self.assertIsNone(self.names("api/contract/package-info.java", "package api.contract;\n"))

    def test_contract_names_ts(self):
        got = self.names("libs/x/src/index.ts", "export const a = 1;\nexport type B = string;\nexport { c, d as e };\n"
                         "export default class F {}\nexport async function g() {}\n")
        self.assertEqual(got, {"src", "libs", "a", "B", "c", "d", "e", "F", "g"})
        self.assertIsNone(self.names("libs/x/src/index.ts", "export * from './user';\n"))
        self.assertIsNone(self.names("libs/x/src/a.js", "module.exports = { a };\n"))
        self.assertIsNone(self.names("libs/x/src/global.d.ts", "declare const X: number;\n"))  # export 없음 — 전역 선언

    def test_contract_names_python(self):
        got = self.names("libs/shared/__init__.py", "import os\nVALUE = 1\nclass A:\n    x = 2\nasync def f():\n    pass\n")
        self.assertEqual(got, {"shared", "libs", "VALUE", "A", "f"})
        self.assertIsNone(self.names("libs/shared/user.py", "from .base import *\n"))

    def test_contract_names_unknown_forms(self):
        self.assertIsNone(self.names("api/contract/user.proto", "message User {}\n"))
        self.assertIsNone(self.names("libs/x/build.gradle.kts", ""))
        self.assertIsNone(self.names("libs/x/A.kt", "fun a() {}\n"))


class NarrowTest(FlowCase):
    """done 전 좁은 검사(coding-job narrow, 긱) — 설정 verify.narrow 에서 흐름이 바꾼 코드 파일에 맞는 항목만 돌리고 증거를 흐름 기록
    폴더의 narrow-check.json 에 쓴다(관문 narrow-checked 가 그 증거를 본다 — guard 시험 NarrowGateTest)."""

    def conf(self, narrow):
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "verify": {
            "submit": ["true"], "confirm": ["true"], "narrow": narrow}}))

    def until_review(self):
        self.until_done()
        git(self.gig, "reset", "-q", "--soft", "HEAD~1")  # done 커밋만 걷어 낸다(관문 앞 자리)
        git(self.gig, "reset", "-q")

    def evidence(self):
        with open(os.path.join(self.gig, self.rec("narrow-check.json")), encoding="utf-8") as f:
            return json.load(f)

    def code_tree(self):
        env = dict(os.environ, GIT_INDEX_FILE=os.path.join(self.tmp, "narrow-index"))
        for args in (["read-tree", "HEAD"], ["rm", "-r", "-q", "--cached", "--ignore-unmatch", "--", ".agents/coding-jobs"]):
            subprocess.run(["git", "-C", self.gig] + args, env=env, check=True)
        return subprocess.run(["git", "-C", self.gig, "write-tree"], env=env, check=True, stdout=subprocess.PIPE,
                              universal_newlines=True).stdout.strip()

    def test_runs_only_matching_checks(self):
        self.conf([{"paths": ["*.py"], "run": ["sh", "-c", "echo {flow} ok"]},
                   {"paths": ["web/*"], "run": ["false"]}])
        self.until_review()
        got = self.js("narrow", cwd=self.gig)
        self.assertTrue(got["ok"])
        data = self.evidence()
        self.assertEqual([c["run"] for c in data["checks"]], [["sh", "-c", "echo f1 ok"]])
        self.assertEqual((data["checks"][0]["exit_code"], data["checks"][0]["tail"]), (0, ["f1 ok"]))
        self.assertEqual((data["files"], data["none"], data["tree"]), (2, None, self.code_tree()))

    def test_failure_exits_1(self):
        self.conf([{"paths": ["calc.py"], "run": ["sh", "-c", "echo 틀림; exit 3"]}])
        self.until_review()
        done = self.flow("narrow", cwd=self.gig, ok=False)
        self.assertEqual(done.returncode, 1)
        self.assertFalse(json.loads(done.stdout)["ok"])
        self.assertEqual((self.evidence()["checks"][0]["exit_code"], self.evidence()["checks"][0]["tail"]), (3, ["틀림"]))

    def test_no_setting_writes_none(self):
        self.conf([])
        self.until_review()
        self.assertTrue(self.js("narrow", cwd=self.gig)["ok"])
        self.assertEqual((self.evidence()["checks"], self.evidence()["none"]), ([], "설정 verify.narrow 없음"))

    def test_no_matching_check(self):
        self.conf([{"paths": ["web/*"], "run": ["false"]}])
        self.until_review()
        self.assertTrue(self.js("narrow", cwd=self.gig)["ok"])
        self.assertIn("맞는 검사 없음", self.evidence()["none"])

    def test_uncommitted_code_refused(self):
        self.conf([])
        self.until_review()
        self.write(self.gig, "calc.py", "x = 1\n")
        done = self.flow("narrow", cwd=self.gig, ok=False)
        self.assertIn("커밋 안 된 코드 변경", done.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.gig, self.rec("narrow-check.json"))))

    def test_outside_gig_refused(self):
        self.conf([])
        self.open_()
        self.assertIn("긱 작업 경로", self.flow("narrow", ok=False).stderr)

    def test_bad_setting_refused(self):
        self.conf([])
        self.until_review()
        self.conf([{"paths": [], "run": ["true"]}])  # 설정을 읽는 모든 명령이 멈춘다 — 열고 나서 바꾼다
        self.assertIn("verify.narrow", self.flow("narrow", cwd=self.gig, ok=False).stderr)


class BatchTest(FlowCase):
    """묶음 검증(쌓기, coding_job/libs/batch.py) — done 흐름들을 리드 머리 위에 차례로 쌓아 맨 위 트리를 한 번 검증하고 한 번에
    합친다. 설정 verify.batch 가 없으면 batch 명령만 멈춘다. 검증 명령은 종료 코드만 내는 가짜(밖에 맡기는 길 — bad.txt 가 있으면
    확인 명령이 실패한다)."""

    CONFIRM = ["sh", "-c", "test ! -e bad.txt"]

    def conf(self, batch={"size": 3}, **verify):
        verify = dict({"submit": ["true"], "confirm": self.CONFIRM}, **verify)
        if batch is not None:
            verify["batch"] = batch
        self.write(self.tmp, "settings.json", json.dumps({"terminal": "fake", "verify": verify}))

    def setUp(self):
        super().setUp()
        self.conf()

    def gig_of(self, name):
        far = getattr(self, "far_flows", {})
        return os.path.join(self.far, "repo-gig-" + name) if name in far else self.lead + "-gig-" + name

    def done_flow(self, name, files, early=None, machine=None):
        """흐름 name 을 열어 done 까지(작은 흐름 — 설계 검토 없이). files 는 구현 커밋의 코드 파일, early 는 시험 커밋에 함께 싣는
        코드 파일. machine 을 주면 그 기기에 연다(FarCase 의 가짜 기기 far)."""
        if machine:
            self.far_flows = dict(getattr(self, "far_flows", {}), **{name: machine})
            self.js("open", name, "--requirements", self.req, "--lead", "l1", "--size", "small", "--machine", machine)
        else:
            self.js("open", name, "--requirements", self.req, "--lead", "l1", "--size", "small")
        gig = self.gig_of(name)
        rec = os.path.join(".agents", "coding-jobs", "l1", name)

        def commit(title, more):
            for rel, text in more.items():
                self.write(gig, rel, text)
            git(gig, "add", "-A")
            git(gig, "commit", "-q", "--allow-empty", "-m", title)

        commit("%s plan: 설계" % name, {os.path.join(rec, "plan.md"): plan_text()})
        commit("%s test: #1 시험" % name, dict(early or {}, **{"test_%s.py" % name.replace("-", "_"): "x = 1\n"}))
        commit("%s run: #1 구현" % name, dict(files, **{os.path.join(rec, "plan.md"): plan_text("x")}))
        commit("%s review: 지적 없음" % name, {os.path.join(rec, "reviewers/single.md"): "## 지적\n\n- 없음\n",
                                            os.path.join(rec, "review.md"): "## 지적\n\n- 없음\n\n## 처리\n\n- 없음\n"})
        commit("%s done: 끝" % name, {os.path.join(rec, "retro.md"): "## 요구 대조\n\n- R1 → 코드\n"})

    def three(self):
        self.done_flow("fa", {"a.txt": "a\n"})
        self.done_flow("fb", {"b.txt": "b\n"})
        self.done_flow("fc", {"c.txt": "c\n"})

    def subjects(self, where, n=30):
        return git(where, "log", "--format=%s", "-%d" % n).splitlines()

    def test_three_stacked_pass_and_merge(self):
        self.three()
        got = self.js("batch", "open", "b1", "fa", "fb", "fc")
        self.assertEqual([m["flow"] for m in got["members"]], ["fa", "fb", "fc"])
        self.assertEqual(git(self.lead, "rev-parse", "batch/l1/b1~1"), got["members"][-1]["head"])
        # 흐름 k 는 k-1 의 머리 위에 선다
        self.assertEqual(git(self.gig_of("fb"), "merge-base", "HEAD", got["members"][0]["head"]), got["members"][0]["head"])
        self.assertEqual(git(self.gig_of("fc"), "show", "HEAD:a.txt"), "a")
        self.assertIn("b1", self.js("batch", "status")["batches"][0]["batch"])
        stopped = self.flow("merge", "fb", ok=False)
        self.assertIn("묶음 'b1' 의 구성원", stopped.stderr)
        self.assertIn("batch drop b1 fb", stopped.stderr)
        self.assertIn("구성원", self.flow("check", "fa", ok=False).stderr)
        self.assertIn("batch check b1 부터", self.flow("batch", "pass", "b1", ok=False).stderr)
        checked = self.js("batch", "check", "b1")
        self.assertEqual([s["flow"] for s in checked["slots"]], ["fc"])
        self.js("batch", "pass", "b1")
        done = self.js("batch", "merge", "b1")
        self.assertIn("fast-forward 합침", done["steps"])
        self.assertEqual(sorted(done["flows"]), ["fa", "fb", "fc"])
        subjects = self.subjects(self.lead)
        for name in ("fa", "fb", "fc"):
            self.assertIn("%s merge: main 에 합침" % name, subjects)
            self.assertTrue(any(s.startswith("%s pass: 묶음 b1 통과" % name) for s in subjects), subjects)
        self.assertIn("b1 merge: main 에 합침", subjects)
        self.assertEqual(git(self.lead, "branch", "--list", "batch/*"), "")
        states = self.js("state", "fa", "fb", "fc", "--lead", "l1")
        self.assertEqual(set(s["state"] for s in states["flows"]), {"merged"}, states)
        self.assertFalse(os.path.exists(self.gig_of("fa")))

    def test_failed_then_drop_then_check(self):
        self.done_flow("fa", {"a.txt": "a\n"})
        self.done_flow("fb", {"bad.txt": "b\n"})
        self.done_flow("fc", {"c.txt": "c\n"})
        self.js("batch", "open", "b1", "fa", "fb", "fc")
        self.js("batch", "check", "b1")
        failed = self.flow("batch", "pass", "b1", ok=False)
        self.assertIn("batch drop b1", failed.stderr)
        self.assertIn("batch split b1", failed.stderr)
        dropped = self.js("batch", "drop", "b1", "fb")
        self.assertEqual(dropped["members"], ["fa", "fc"])
        self.assertIn("다시 검증", dropped["next"])
        self.assertIn("batch check b1 부터", self.flow("batch", "pass", "b1", ok=False).stderr)  # 새 트리 — 앞 check 는 죽었다
        self.assertFalse(os.path.exists(os.path.join(self.gig_of("fc"), "bad.txt")))
        self.js("batch", "check", "b1")
        self.js("batch", "pass", "b1")
        self.js("batch", "merge", "b1")
        self.assertFalse(os.path.exists(os.path.join(self.lead, "bad.txt")))
        self.assertTrue(os.path.exists(os.path.join(self.lead, "c.txt")))
        self.assertIsNone(re.search("묶음", self.flow("check", "fb").stderr))  # 빠진 흐름은 혼자 간다

    def test_drop_member_whose_head_moved(self):
        """구성원 머리가 움직이면(resume·send 뒤 새 커밋) 다른 명령은 멈추고 drop 으로 뺀다 — 빼는 흐름의 준비는 보지 않고, 그
        흐름은 다른 구성원 커밋 없이 리드 가지 위로 놓인다."""
        self.three()
        self.js("batch", "open", "b1", "fa", "fb", "fc")
        git(self.gig_of("fb"), "commit", "-q", "--allow-empty", "-m", "fb done: 다시 끝")
        self.assertIn("batch drop b1 fb", self.flow("batch", "check", "b1", ok=False).stderr)
        dropped = self.js("batch", "drop", "b1", "fb")
        self.assertEqual(dropped["members"], ["fa", "fc"])
        self.assertEqual(git(self.gig_of("fb"), "ls-files", "a.txt"), "")
        self.assertEqual(git(self.gig_of("fc"), "ls-files", "b.txt"), "")
        self.assertEqual(git(self.gig_of("fc"), "ls-files", "a.txt"), "a.txt")

    def test_drop_abandoned_member(self):
        """버린 구성원은 묶음 명령을 멈추고(drop 으로 빼라고 알림), drop 은 묶음에서만 빼고 위 구성원을 다시 쌓는다."""
        self.three()
        self.js("batch", "open", "b1", "fa", "fb", "fc")
        self.js("abandon", "fb", "시험")
        self.assertIn("batch drop b1 fb", self.flow("batch", "check", "b1", ok=False).stderr)
        dropped = self.js("batch", "drop", "b1", "fb")
        self.assertEqual(dropped["members"], ["fa", "fc"])
        self.assertTrue(any("묶음에서만 뺌" in s for s in dropped["steps"]), dropped["steps"])
        self.js("batch", "check", "b1")
        self.js("batch", "pass", "b1")
        self.js("batch", "merge", "b1")
        self.assertTrue(os.path.exists(os.path.join(self.lead, "c.txt")))
        self.assertFalse(os.path.exists(os.path.join(self.lead, "b.txt")))

    def test_left_on_drop_goes_back_and_merges_alone(self):
        """[fa, fx, fc] 에서 fx 를 빼다 fc 가 부딪히면 fc 는 묶음에 들기 전 머리로 돌아간다 — 혼자 merge 해도 fa·fx 커밋이 리드에
        들어가지 않는다. (fc 는 fx 와 같은 줄 고침을 먼저 싣고 그 옆 줄을 고친다 — fx 위에서는 깨끗이 쌓이고 fx 없이는 부딪힌다.)"""
        lines = "1\n2\n3\n4\na\nb\n7\n8\n9\n"
        self.write(self.lead, "f.txt", lines)
        git(self.lead, "add", "-A")
        git(self.lead, "commit", "-qm", "lead f")
        self.done_flow("fa", {"a.txt": "a\n"})
        self.done_flow("fx", {"f.txt": lines.replace("a\n", "Z\n")})
        self.done_flow("fc", {"f.txt": lines.replace("a\n", "Z\n").replace("b\n", "W\n")},
                       early={"f.txt": lines.replace("a\n", "Z\n")})
        got = self.js("batch", "open", "b1", "fa", "fx", "fc")
        self.assertEqual([m["flow"] for m in got["members"]], ["fa", "fx", "fc"])
        dropped = self.js("batch", "drop", "b1", "fx")
        self.assertEqual(dropped["members"], ["fa"])
        self.assertEqual([x["flow"] for x in dropped["left"]], ["fc"])
        self.assertEqual(git(self.gig_of("fc"), "ls-files", "a.txt"), "")
        self.assertEqual(git(self.gig_of("fc"), "status", "--porcelain"), "")
        self.assertNotIn("묶음", "\n".join(self.subjects(self.gig_of("fc"), 8)))
        self.flow("check", "fc")
        self.flow("pass", "fc")
        self.flow("merge", "fc")
        self.assertFalse(os.path.exists(os.path.join(self.lead, "a.txt")))
        lead_log = "\n".join(self.subjects(self.lead, 60))
        self.assertNotIn("fa run", lead_log)
        self.assertNotIn("fx run", lead_log)
        self.assertIn("fc run", lead_log)

    def test_restack_waits_for_running_verify(self):
        """흐름이 직접 돌린 묶음 검증이 도는 중이면 다시 쌓기(리드 가지가 움직인 check)·drop 은 멈춘다."""
        # 검증은 시험이 문(gate 파일)을 열 때까지 돈다 — 고정 sleep 은 부하에서 단언 전에 끝나 버린다.
        # 시험 자리가 지워지면(중간에 실패한 뒤 정리) 스스로 끝난다
        gate = os.path.join(self.tmp, "verify.gate")
        self.conf(run=["sh", "-c", 'while [ ! -f "$1" ] && [ -d "$2" ]; do sleep 0.05; done; exit 0', "sh", gate, self.tmp],
                  submit=[], confirm=[])
        self.done_flow("fa", {"a.txt": "a\n"})
        self.done_flow("fb", {"b.txt": "b\n"})
        self.js("batch", "open", "b1", "fa", "fb")
        self.js("batch", "check", "b1")
        git(self.lead, "commit", "-q", "--allow-empty", "-m", "lead note")
        self.assertIn("도는 중", self.flow("batch", "check", "b1", ok=False).stderr)
        self.assertIn("도는 중", self.flow("batch", "drop", "b1", "fa", ok=False).stderr)
        self.write(self.tmp, "verify.gate", "")
        self.js("batch", "pass", "b1", "--wait", "60")
        self.js("batch", "merge", "b1")
        self.assertTrue(os.path.exists(os.path.join(self.lead, "b.txt")))

    def test_split_front_half(self):
        self.three()
        self.js("batch", "open", "b1")  # 흐름을 안 주면 done 흐름을 size 까지
        got = self.js("batch", "split", "b1", "--as", "b0")
        self.assertEqual(got["front"], {"batch": "b0", "members": ["fa"]})
        self.assertEqual(got["back"], {"batch": "b1", "members": ["fb", "fc"]})
        names = [b["batch"] for b in self.js("batch", "status")["batches"]]
        self.assertEqual(names, ["b0", "b1"])
        self.js("batch", "check", "b0")
        self.js("batch", "pass", "b0")
        self.js("batch", "merge", "b0")
        self.js("batch", "check", "b1")
        self.js("batch", "pass", "b1")
        self.js("batch", "merge", "b1")
        for f in ("a.txt", "b.txt", "c.txt"):
            self.assertTrue(os.path.exists(os.path.join(self.lead, f)), f)

    def test_conflicting_flow_left_out(self):
        self.done_flow("fa", {"same.txt": "a\n"})
        self.done_flow("fb", {"same.txt": "b\n"})
        got = self.js("batch", "open", "b1", "fa", "fb")
        self.assertEqual([m["flow"] for m in got["members"]], ["fa"])
        self.assertEqual(got["left"][0]["flow"], "fb")
        self.assertIn("부딪혀", "\n".join(got["notices"]))
        self.assertEqual(git(self.gig_of("fb"), "status", "--porcelain"), "")

    def test_lead_moved_same_tree_carries_pass(self):
        self.three()
        self.js("batch", "open", "b1", "fa", "fb")
        self.js("batch", "check", "b1")
        self.js("batch", "pass", "b1")
        self.write(self.lead, "lead.txt", "x")
        git(self.lead, "add", "-A")
        git(self.lead, "commit", "-qm", "lead")
        # 코드 트리는 리드 파일이 들어와 바뀐다 — 다시 검증해야 한다
        self.assertIn("batch check b1 부터", self.flow("batch", "merge", "b1", ok=False).stderr)
        self.js("batch", "check", "b1")
        self.js("batch", "pass", "b1")
        # 리드 가지가 기록 커밋만으로 움직이면 코드 트리가 같다 — 앞 통과를 다시 적고 합친다
        git(self.lead, "commit", "-q", "--allow-empty", "-m", "lead note")
        done = self.js("batch", "merge", "b1")
        self.assertIn("리드 가지 위로 다시 쌓음(코드 트리 같음 — 앞 통과 그대로)", done["steps"])
        self.assertTrue(os.path.exists(os.path.join(self.lead, "lead.txt")))
        self.assertTrue(os.path.exists(os.path.join(self.lead, "b.txt")))

    def test_first_goes_bottom(self):
        self.conf(batch={"size": 3, "first": ["risky/*"]})
        self.done_flow("fa", {"a.txt": "a\n"})
        self.done_flow("fb", {"risky/x.txt": "r\n"})
        got = self.js("batch", "open", "b1", "fa", "fb")
        self.assertEqual([m["flow"] for m in got["members"]], ["fb", "fa"])
        self.assertEqual(got["first"], "fb")
        checked = self.js("batch", "check", "b1")
        self.assertEqual([s["flow"] for s in checked["slots"]], ["fa", "fb"])  # 맨 위와 위험 자리
        self.js("batch", "pass", "b1")
        self.js("batch", "merge", "b1")

    def test_size_limit(self):
        self.conf(batch={"size": 2})
        self.three()
        self.assertIn("2개까지", self.flow("batch", "open", "b1", "fa", "fb", "fc", ok=False).stderr)
        got = self.js("batch", "open", "b1")
        self.assertEqual(len(got["members"]), 2)

    def test_no_batch_setting(self):
        self.conf(batch=None)
        self.done_flow("fa", {"a.txt": "a\n"})
        done = self.flow("batch", "open", "b1", "fa", ok=False)
        self.assertIn("verify 에 batch 칸", done.stderr)
        self.js("check", "fa")
        self.js("pass", "fa")
        self.js("merge", "fa")

    def test_run_way(self):
        self.conf(run=["true"], submit=[], confirm=[])
        self.done_flow("fa", {"a.txt": "a\n"})
        self.done_flow("fb", {"b.txt": "b\n"})
        self.js("batch", "open", "b1")
        got = self.js("batch", "check", "b1")
        self.assertTrue(got["slots"][0]["launched"])
        self.js("batch", "pass", "b1", "--wait", "30")
        self.js("batch", "merge", "b1")
        self.assertTrue(os.path.exists(os.path.join(self.lead, "b.txt")))

    def test_bad_settings(self):
        for batch, word in (({"size": 0}, "size"), ({"size": True}, "size"), ({"first": [""]}, "first"),
                            ({"x": 1}, "batch"), ([], "batch")):
            self.conf(batch=batch)
            done = self.flow("batch", "open", "b1", "--lead", "l1", ok=False)
            self.assertIn(word, done.stderr, batch)

    def lead_stop(self):
        studio = self.write(self.tmp, "studio.json", json.dumps({"coding-tools": {"guard": {"lead_stop": True}}}))
        return subprocess.run([sys.executable, os.path.join(SCRIPTS, "guard", "main.py"), "lead-stop", "--rules",
                               os.path.join(SRC, "rules", "coding-job.json")], input=json.dumps({"cwd": self.lead}),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                              env=dict(self.env, STUDIO_SETTINGS=studio), cwd=self.lead).stderr

    def test_guard_members_not_lead_turn(self):
        """묶음 구성원은 리드 차례(done 뒤 check)가 아니고, 리드 턴 끝은 묶음의 할 일을 묻는다."""
        self.done_flow("fa", {"a.txt": "a\n"})
        self.done_flow("fb", {"b.txt": "b\n"})
        self.assertIn("coding-job batch open b-fa fa fb", self.lead_stop())
        self.js("batch", "open", "b1", "fa", "fb")
        said = self.lead_stop()
        self.assertIn("coding-job batch check b1", said)
        self.assertNotIn("coding-job check fa", said)
        self.assertNotIn("batch open", said)  # 이미 구성원 — 지금 동작 그대로
        turns = json.loads(subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "guard", "main.py"), "turns", "--rules",
             os.path.join(SRC, "rules", "coding-job.json"), "--worktree", self.lead], stdout=subprocess.PIPE,
            universal_newlines=True, env=self.env).stdout)["coding_jobs"]
        self.assertEqual(set((t["turn"], t["reason"], t["batch"]) for t in turns), {("none", "batch", "b1")})
        self.js("batch", "check", "b1")
        self.assertNotIn("b1", self.lead_stop())  # 밖에 맡긴 검증 — 기다림
        self.js("batch", "pass", "b1")
        self.assertIn("coding-job batch merge b1", self.lead_stop())
        self.js("batch", "merge", "b1")
        self.assertNotIn("b1", self.lead_stop())

    def test_watch_member_not_lead_turn(self):
        """지켜보기는 흐름이 묶음에 든 뒤 그 흐름의 리드 차례 알림을 되풀이하지 않는다 — 묶음에 들어도 맨 아래 구성원은 긱 사실(끝
        커밋·긱 상태·검증)이 그대로라, 사실이 바뀔 때만 다시 묻는 차례(guard turns)가 묶음에 들기 전 것으로 남으면 안 된다."""
        self.done_flow("fa", {"a.txt": "a\n"})
        self.done_flow("fb", {"b.txt": "b\n"})
        events = os.path.join(self.tmp, "watch-fa")
        os.makedirs(events)
        code = ("import json, subprocess, sys, types; from coding_job.libs import watch, place\n"
                "rules = json.load(open(place.RULES))\n"
                "fl = types.SimpleNamespace(rules=rules, name='fa', lead='l1', lead_worktree=sys.argv[1], local=sys.argv[2],\n"
                "                           record=lambda: {})\n"
                "watch._probe = lambda fl, record: {'tip': 'a', 'work': 'idle', 'review': 'absent', 'steps': [{'sha': 'a'}]}\n"
                "watch.outside_status = lambda *a, **k: None\n"
                "memo = watch.Memo()\n"
                "out = [watch.tick(fl, {}, memo, 0)]\n"
                "done = subprocess.run([sys.executable, sys.argv[3], 'batch', 'open', 'b1', 'fa', 'fb'], cwd=sys.argv[1],\n"
                "                      stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)\n"
                "assert done.returncode == 0, done.stderr\n"
                "out += [watch.tick(fl, {}, memo, n) for n in (120, 240)]\n"
                "print(json.dumps([out, memo.turn.get('reason') if memo.turn else None], ensure_ascii=False))\n")
        env = dict(self.env, CODING_TOOLS_CODING_JOB_WATCH_REPEAT_SECONDS="60", CODING_TOOLS_CODING_JOB_WATCH_DELIVERY_SECONDS="2")
        done = subprocess.run([sys.executable, "-c", code, self.lead, events, ENTRY], cwd=SCRIPTS, env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        out, reason = json.loads(done.stdout.strip().splitlines()[-1])
        self.assertIn("리드 차례", out[0])  # 묶음 전 — 혼자 가면 다음 할 일(batch open 권함)
        self.assertEqual(out[1:], [None, None], out)
        self.assertEqual(reason, "batch")

    def turns(self, flow=None):
        return json.loads(subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "guard", "main.py"), "turns", "--rules",
             os.path.join(SRC, "rules", "coding-job.json"), "--worktree", self.lead] + (["--flow", flow] if flow else []),
            stdout=subprocess.PIPE, universal_newlines=True, env=self.env).stdout)["coding_jobs"]

    def test_batch_open_suggested_instead_of_check(self):
        """verify.batch 가 있고 혼자 가면 check 할 흐름이 둘 이상이면 리드 턴 끝·status·turns(지켜보기 알림이 옮기는 답)가 흐름마다의
        check 대신 batch open 한 줄을 권한다 — 흐름 하나만 물어도(--flow) 같은 리드의 다른 흐름을 함께 센다."""
        self.done_flow("fa", {"a.txt": "a\n"})
        self.assertIn("coding-job check fa", self.lead_stop())  # 하나뿐 — 지금처럼 check
        self.done_flow("fb", {"b.txt": "b\n"})
        said = self.lead_stop()
        self.assertIn("coding-job batch open b-fa fa fb", said)
        self.assertNotIn("coding-job check", said)
        self.assertEqual(said.count("batch open"), 1, said)  # 같은 줄은 한 번
        for flow in ("fa", "fb"):
            self.assertIn("coding-job batch open b-fa fa fb", self.turns(flow)[0]["action"])
            row = [r for r in self.js("status", flow)["coding_jobs"] if r["flow"] == flow][0]
            self.assertIn("coding-job batch open b-fa fa fb", row["action"])
        command = self.turns("fa")[0]["action"].split(" — ")[0].split()
        self.assertEqual(command[:3], ["coding-job", "batch", "open"])
        got = self.js(*command[1:])  # 권한 줄이 그대로 돈다
        self.assertEqual([m["flow"] for m in got["members"]], ["fa", "fb"])

    def test_batch_open_suggestion_split_by_size(self):
        """size 상한을 지켜 고르게 나눈다(5개·size 4 → 3·2). 나눠서 하나만 남는 묶음은 없다."""
        self.conf(batch={"size": 4})
        for name in ("fa", "fb", "fc", "fd", "fe"):
            self.done_flow(name, {"%s.txt" % name: name + "\n"})
        said = self.lead_stop()
        self.assertIn("coding-job batch open b-fa fa fb fc", said)
        self.assertIn("coding-job batch open b-fd fd fe", said)
        self.assertNotIn("coding-job check", said)

    def test_batch_open_suggestion_name_not_taken(self):
        """권하는 묶음 이름이 이미 있으면 뒤에 번호를 붙인다. 이미 구성원인 흐름은 셈에 들지 않는다."""
        self.done_flow("fa", {"a.txt": "a\n"})
        self.done_flow("fb", {"b.txt": "b\n"})
        self.js("batch", "open", "b-fb", "fa")
        self.done_flow("fc", {"c.txt": "c\n"})
        self.done_flow("fd", {"d.txt": "d\n"})
        said = self.lead_stop()
        self.assertIn("coding-job batch open b-fb-2 fb fc fd", said)
        self.assertIn("coding-job batch check b-fb", said)

    def test_no_batch_setting_suggests_check(self):
        self.conf(batch=None)
        self.done_flow("fa", {"a.txt": "a\n"})
        self.done_flow("fb", {"b.txt": "b\n"})
        said = self.lead_stop()
        self.assertIn("coding-job check fa", said)
        self.assertIn("coding-job check fb", said)
        self.assertNotIn("batch open", said)

    def lead_moves(self, rel="lead.txt"):
        self.write(self.lead, rel, "lead\n")
        git(self.lead, "add", "-A")
        git(self.lead, "commit", "-qm", "lead moves on")

    def test_check_stage_flow_joins(self):
        """마지막 단계가 check(통과 못 받음)인 흐름도 구성원이 된다 — 바탕이 움직여 다시 검증해야 하는 흐름을 묶음 검증 한 번으로.
        밖에 맡긴 길은 상태 명령(verify.status)이 도는 중이 아니라고 답할 때만."""
        self.conf(status=["true"])
        self.done_flow("fa", {"a.txt": "a\n"})
        self.done_flow("fb", {"b.txt": "b\n"})
        self.js("check", "fb")
        self.lead_moves()
        got = self.js("batch", "open", "b1", "fa", "fb")
        self.assertEqual([m["flow"] for m in got["members"]], ["fa", "fb"])
        self.js("batch", "check", "b1")
        self.js("batch", "pass", "b1")
        self.js("batch", "merge", "b1")
        for f in ("a.txt", "b.txt", "lead.txt"):
            self.assertTrue(os.path.exists(os.path.join(self.lead, f)), f)
        states = self.js("state", "fa", "fb", "--lead", "l1")
        self.assertEqual(set(s["state"] for s in states["flows"]), {"merged"}, states)

    def test_check_stage_picked_without_names(self):
        self.conf(status=["true"])
        self.done_flow("fa", {"a.txt": "a\n"})
        self.js("check", "fa")
        got = self.js("batch", "open", "b1")
        self.assertEqual([m["flow"] for m in got["members"]], ["fa"])

    def test_check_stage_with_running_verify_stops(self):
        """혼자 돌린 검증(verify.run)이 도는 check 흐름은 넣지 않는다 — 그 작업 경로를 쌓으면 도는 검증 밑의 파일이 바뀌어 그 코드
        트리의 기록이 다른 파일로 통과할 수 있다. 이름을 주면 멈추고, 안 주면 건너뛴다."""
        gate = os.path.join(self.tmp, "verify.gate")
        self.conf(run=["sh", "-c", 'while [ ! -f "$1" ] && [ -d "$2" ]; do sleep 0.05; done; exit 0', "sh", gate, self.tmp],
                  submit=[], confirm=[])
        self.done_flow("fa", {"a.txt": "a\n"})
        self.done_flow("fb", {"b.txt": "b\n"})
        self.js("check", "fa")
        stopped = self.flow("batch", "open", "b1", "fa", "fb", ok=False)
        self.assertIn("도는 중", stopped.stderr)
        self.assertEqual(git(self.lead, "branch", "--list", "batch/*"), "")
        got = self.js("batch", "open", "b1")
        self.assertEqual([m["flow"] for m in got["members"]], ["fb"])
        self.write(self.tmp, "verify.gate", "")
        self.js("pass", "fa", "--wait", "60")

    def test_check_stage_outside_unknown_or_running_stops(self):
        """밖에 맡긴 혼자 검증(submit·confirm)이 아직 도는지 알 수 없거나(verify.status 없음·상태 명령이 못 돎) 도는 중이면 그 check
        흐름은 넣지 않는다 — 밖 검증이 긱 작업 경로를 읽는 동안 쌓으면 섞인 파일로 그 트리의 통과가 남고, 빠진 뒤 혼자 pass 가 그
        통과를 받는다. 이름을 주면 멈추고, 안 주면 건너뛴다. 끝났다고 답하면(통과·실패·죽음) 들인다."""
        self.done_flow("fa", {"a.txt": "a\n"})
        self.done_flow("fb", {"b.txt": "b\n"})
        self.js("check", "fb")
        for status, word in ((None, "verify.status"), (["sh", "-c", "exit 11"], "도는 중"),
                             (["sh", "-c", "exit 5"], "알 수 없")):
            self.conf(**({"status": status} if status else {}))
            stopped = self.flow("batch", "open", "b1", "fa", "fb", ok=False)
            self.assertNotEqual(stopped.returncode, 0, stopped.stdout)
            self.assertIn(word, stopped.stderr, status)
            self.assertEqual(git(self.lead, "branch", "--list", "batch/*"), "")
        got = self.js("batch", "open", "b1")
        self.assertEqual([m["flow"] for m in got["members"]], ["fa"])
        self.js("batch", "drop", "b1", "fa")
        self.conf(status=["sh", "-c", "exit 10"])  # 실패로 끝났다 — 묶음 검증이 새로 본다
        got = self.js("batch", "open", "b2", "fa", "fb")
        self.assertEqual([m["flow"] for m in got["members"]], ["fa", "fb"])

    def test_left_not_put_back_says_so(self):
        """빠지는 흐름을 들기 전 머리로 되돌리지 못하면 '되돌리고 뺐다'고 말하지 않는다 — 빠진 까닭에 되돌리지 못함을 싣는다."""
        self.three()
        self.js("batch", "open", "b1", "fa", "fb", "fc")
        lock = git(self.gig_of("fc"), "rev-parse", "--git-path", "index.lock")
        lock = lock if os.path.isabs(lock) else os.path.join(self.gig_of("fc"), lock)
        with open(lock, "w"):
            pass
        try:
            done = self.flow("batch", "drop", "b1", "fb")
        finally:
            os.remove(lock)
        out = json.loads(done.stdout)
        self.assertEqual(out["members"], ["fa"], out)
        self.assertEqual([x["flow"] for x in out["left"]], ["fc"])
        self.assertIn("되돌리지 못", out["left"][0]["why"])
        said = done.stdout + done.stderr
        self.assertNotIn("흐름 'fc' 은 쌓다 부딪혀(또는 멈춰) 묶음에 들기 전 머리로 되돌리고", said)

    def test_drop_check_stage_goes_back_to_check(self):
        """빠진 check 흐름은 들기 전 머리로 — 마지막 단계 check·제 검증 기록 그대로라 혼자 pass·merge 로 간다."""
        self.conf(status=["true"])
        self.done_flow("fa", {"a.txt": "a\n"})
        self.done_flow("fb", {"b.txt": "b\n"})
        self.js("check", "fb")
        before = git(self.gig_of("fb"), "rev-parse", "HEAD")
        self.lead_moves()
        self.js("batch", "open", "b1", "fa", "fb")
        self.assertNotEqual(git(self.gig_of("fb"), "rev-parse", "HEAD"), before)
        self.js("batch", "drop", "b1", "fb")
        self.assertEqual(git(self.gig_of("fb"), "rev-parse", "HEAD"), before)
        self.assertEqual(git(self.gig_of("fb"), "log", "-1", "--format=%s"), "fb check: 검증을 맡김")
        self.js("pass", "fb")
        self.js("merge", "fb")
        self.assertTrue(os.path.exists(os.path.join(self.lead, "b.txt")))
        self.assertFalse(os.path.exists(os.path.join(self.lead, "a.txt")))

    def test_passed_flow_joins_only_when_base_moved(self):
        """pass 받은 흐름은 바탕(제 req 의 부모)이 리드 머리 그대로면 넣지 않는다 — 혼자 merge 가 검증 없이 끝난다. 리드가 움직였으면
        혼자 merge 도 리베이스로 다시 검증해야 하니 구성원이 된다(묶음 통과가 그 흐름의 통과)."""
        self.done_flow("fb", {"b.txt": "b\n"})
        self.js("check", "fb")
        self.js("pass", "fb")
        stopped = self.flow("batch", "open", "b1", "fb", ok=False)
        self.assertIn("coding-job merge fb", stopped.stderr)
        self.assertIn("묶음에 넣을", self.flow("batch", "open", "b1", ok=False).stderr)  # 고르지 않고 모으면 건너뜀
        self.done_flow("fa", {"a.txt": "a\n"})
        self.lead_moves()
        got = self.js("batch", "open", "b1", "fa", "fb")
        self.assertEqual([m["flow"] for m in got["members"]], ["fb", "fa"])  # done 시각 차례
        self.js("batch", "check", "b1")
        self.js("batch", "pass", "b1")
        self.js("batch", "merge", "b1")
        self.assertTrue(os.path.exists(os.path.join(self.lead, "b.txt")))

    def test_guard_check_stage_member_not_lead_turn(self):
        """혼자 검증이 통과한 check 흐름도 구성원이면 리드 차례(pass)가 아니다 — 리드 턴 끝은 묶음 줄만 묻는다."""
        self.conf(run=["true"], submit=[], confirm=[])
        self.done_flow("fa", {"a.txt": "a\n"})
        self.done_flow("fb", {"b.txt": "b\n"})
        self.js("check", "fb")
        end = time.time() + 30
        while time.time() < end and "coding-job pass fb" not in self.lead_stop():
            time.sleep(0.05)
        self.assertIn("coding-job pass fb", self.lead_stop())
        self.js("batch", "open", "b1", "fa", "fb")  # 혼자 검증은 끝났다 — 들일 수 있다(묶음 검증이 그 통과를 대신한다)
        said = self.lead_stop()
        self.assertIn("coding-job batch check b1", said)
        self.assertNotIn("coding-job pass fb", said)

    def test_guard_run_way_failed(self):
        self.conf(run=["sh", "-c", "test ! -e bad.txt"], submit=[], confirm=[])
        self.done_flow("fa", {"bad.txt": "a\n"})
        self.done_flow("fb", {"b.txt": "b\n"})
        self.js("batch", "open", "b1")
        self.js("batch", "check", "b1")
        failed = self.flow("batch", "pass", "b1", "--wait", "30", ok=False)
        self.assertIn("batch drop b1", failed.stderr)
        said = self.lead_stop()
        self.assertIn("batch drop b1", said)
        self.assertIn("batch split b1", said)
        self.js("batch", "drop", "b1", "fa")
        self.assertIn("coding-job batch check b1", self.lead_stop())
        self.js("batch", "check", "b1")
        self.js("batch", "pass", "b1", "--wait", "30")
        self.assertIn("coding-job batch merge b1", self.lead_stop())

    # ── 겹침 알림·부딪힌 흐름 되살리기·연 묶음에 더하기·빠진 흐름의 차례·기다렸다 묶기 ──

    def test_open_reports_overlap(self):
        """batch open 은 쌓기 전에 구성원끼리 바뀐 파일(제 req 의 부모..머리)이 겹치는지 보고 겹친 짝과 파일을 결과·알림에 싣는다 —
        쌓기는 그대로 시도한다(부딪힌 흐름은 빠진다)."""
        self.done_flow("fa", {"same.txt": "a\n", "a.txt": "a\n"})
        self.done_flow("fb", {"same.txt": "b\n"})
        self.done_flow("fc", {"c.txt": "c\n"})
        got = self.js("batch", "open", "b1", "fa", "fb", "fc")
        self.assertEqual(got["overlap"], [{"flows": ["fa", "fb"], "files": ["same.txt"]}])
        said = "\n".join(got["notices"])
        self.assertIn("겹친다", said)
        self.assertIn("same.txt", said)
        self.assertEqual([m["flow"] for m in got["members"]], ["fa", "fc"])
        self.assertEqual([x["flow"] for x in got["left"]], ["fb"])

    def test_open_no_overlap(self):
        self.three()
        got = self.js("batch", "open", "b1", "fa", "fb", "fc")
        self.assertEqual(got["overlap"], [])
        self.assertNotIn("겹친다", "\n".join(got.get("notices") or []))

    def test_left_says_how_to_hand_off_or_merge_alone(self):
        """쌓다 부딪혀 빠진 흐름의 안내는 긱에게 넘기는 길(batch add)과 혼자 합치는 길을 함께 준다."""
        self.done_flow("fa", {"same.txt": "a\n"})
        self.done_flow("fb", {"same.txt": "b\n"})
        got = self.js("batch", "open", "b1", "fa", "fb")
        self.assertEqual([x["flow"] for x in got["left"]], ["fb"])
        said = "\n".join(got["notices"])
        self.assertIn("coding-job batch add b1 fb", said)
        self.assertIn("coding-job merge fb", said)
        self.assertIn("coding-job batch add b1 fb", got["left"][0]["next"])

    def test_add_before_check(self):
        """batch add 는 검증을 띄우기 전 묶음의 맨 위 구성원 머리 위에 흐름 하나를 쌓는다 — 묶음 검증·합치기가 그 흐름까지 간다."""
        self.done_flow("fa", {"a.txt": "a\n"})
        self.js("batch", "open", "b1", "fa")
        self.done_flow("fb", {"b.txt": "b\n"})
        got = self.js("batch", "add", "b1", "fb")
        self.assertEqual([m["flow"] for m in got["members"]], ["fa", "fb"])
        self.assertEqual(self.js("batch", "status", "b1")["batches"][0]["members"], ["fa", "fb"])
        self.assertEqual(git(self.gig_of("fb"), "show", "HEAD:a.txt"), "a")
        checked = self.js("batch", "check", "b1")
        self.assertEqual([s["flow"] for s in checked["slots"]], ["fb"])
        self.js("batch", "pass", "b1")
        self.js("batch", "merge", "b1")
        for f in ("a.txt", "b.txt"):
            self.assertTrue(os.path.exists(os.path.join(self.lead, f)), f)

    def test_add_refused_after_check_or_when_taken(self):
        """검증을 띄운(check 뒤) 묶음에는 더하지 않는다 — 까닭(띄운 검증이 헛것이 됨)과 다음 묶음 길을 말한다. 이미 구성원인 흐름도."""
        self.done_flow("fa", {"a.txt": "a\n"})
        self.done_flow("fb", {"b.txt": "b\n"})
        self.js("batch", "open", "b1", "fa")
        self.assertIn("이미 묶음 'b1'", self.flow("batch", "add", "b1", "fa", ok=False).stderr)
        self.js("batch", "check", "b1")
        stopped = self.flow("batch", "add", "b1", "fb", ok=False).stderr
        self.assertIn("검증을 띄운 뒤", stopped)
        self.assertIn("batch open", stopped)
        self.assertEqual(self.js("batch", "status", "b1")["batches"][0]["members"], ["fa"])

    def busy_gig(self, name, on=True):
        path = os.path.join(self.home, "fake-status", "l1 gig " + name)
        if on:
            self.write(self.home, "fake-status/l1 gig " + name, "busy")
        elif os.path.exists(path):
            os.remove(path)
        time.sleep(0.6)

    def left_fb(self):
        """fa·fb 가 같은 파일(same.txt)을 만들어 fb 가 쌓다 부딪혀 빠진다."""
        self.done_flow("fa", {"same.txt": "a\n"})
        self.done_flow("fb", {"same.txt": "b\n"})
        base = git(self.lead, "rev-parse", "HEAD")
        got = self.js("batch", "open", "b1", "fa", "fb")
        self.assertEqual([x["flow"] for x in got["left"]], ["fb"])
        return base, got

    def resolve_fb(self, base, onto):
        gig = self.gig_of("fb")
        self.write(gig, "same.txt", "a\nb\n")
        git(gig, "add", "same.txt")
        done = subprocess.run(["git", "-C", gig, "rebase", "--continue"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              env=dict(os.environ, GIT_EDITOR="true"))
        self.assertEqual(done.returncode, 0, done.stderr)
        git(gig, "commit", "-q", "--allow-empty", "-m", "fb rebase: %s → %s, 충돌 1파일을 긱이 풂" % (base[:7], onto[:7]))

    def test_left_flow_handed_to_gig_then_added(self):
        """빠진 흐름을 batch add 로 다시 넣다 부딪히면 되돌리지 않고 긱에게 넘긴다(혼자 rebase 의 넘기기와 같은 길 — 표지·글).
        긱이 묶음 머리 위로 풀면 다시 batch add 로 같은 묶음에 든다(이미 묶음 머리 위라 리베이스 없음)."""
        base, got = self.left_fb()
        top = got["members"][-1]["head"]
        handed = self.js("batch", "add", "b1", "fb")
        self.assertTrue(handed["conflict"])
        self.assertEqual(handed["files"], ["same.txt"])
        self.assertEqual(handed["send_to"], "l1 gig fb")
        for word in ("묶음 b1", "same.txt", "git rebase --continue", "git rebase --abort", "fb rebase:"):
            self.assertIn(word, handed["text"])
        self.assertIn("batch add b1 fb", handed["next"])
        self.assertEqual(self.js("batch", "status", "b1")["batches"][0]["members"], ["fa"])
        self.assertIn("리베이스가 진행 중", self.flow("batch", "add", "b1", "fb", ok=False).stderr)
        self.resolve_fb(base, top)
        added = self.js("batch", "add", "b1", "fb")
        self.assertEqual([m["flow"] for m in added["members"]], ["fa", "fb"])
        self.js("batch", "check", "b1")
        self.js("batch", "pass", "b1")
        self.js("batch", "merge", "b1")
        with open(os.path.join(self.lead, "same.txt"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "a\nb\n")

    def test_guard_left_flow_turns(self):
        """쌓다 빠진 흐름 — 넘기지 않았으면 리드 차례이되 할 일이 분명한 글(긱에게 넘기려면 batch add / 혼자 합치려면 check)이고,
        다시 묶음을 권하지 않는다(같은 쌓기에 또 부딪힌다). batch add 로 긱에게 넘겨 긱이 푸는 동안은 긱 차례(리드 턴 끝을 막지
        않는다), 긱이 풀면 리드 차례로 batch add 를 가리킨다."""
        base, got = self.left_fb()
        self.done_flow("fc", {"c.txt": "c\n"})
        said = self.lead_stop()
        self.assertIn("fb: ", said)
        self.assertIn("coding-job batch add b1 fb", said)
        self.assertIn("coding-job check fb", said)
        self.assertNotIn("batch open", said)
        row = self.turns("fb")[0]
        self.assertEqual((row["turn"], row["reason"]), ("lead", "batch-left"))
        handed = self.js("batch", "add", "b1", "fb")
        self.assertTrue(handed["conflict"])
        self.busy_gig("fb")
        row = self.turns("fb")[0]
        self.assertEqual(row["turn"], "work")
        self.assertNotIn("fb: ", self.lead_stop())
        self.resolve_fb(base, got["members"][-1]["head"])
        self.busy_gig("fb", False)
        row = self.turns("fb")[0]
        self.assertEqual((row["turn"], row["reason"]), ("lead", "batch-readd"))
        self.assertIn("coding-job batch add b1 fb", row["action"])
        self.js("batch", "check", "b1")  # 검증을 띄웠다 — 같은 묶음에는 못 넣으니 다음 묶음·혼자 길
        row = self.turns("fb")[0]
        self.assertNotIn("batch add b1", row["action"])
        self.assertIn("batch open", row["action"])
        self.assertIn("coding-job check fb", row["action"])

    def part_flow(self, name, upto):
        """흐름을 열어 upto 단계(plan·test·run·review)까지만 긱 커밋을 남긴다(작은 흐름)."""
        self.js("open", name, "--requirements", self.req, "--lead", "l1", "--size", "small")
        gig = self.gig_of(name)
        rec = os.path.join(".agents", "coding-jobs", "l1", name)
        steps = [("plan", {os.path.join(rec, "plan.md"): plan_text()}),
                 ("test", {"test_%s.py" % name: "x = 1\n"}),
                 ("run", {"%s.txt" % name: name + "\n", os.path.join(rec, "plan.md"): plan_text("x")}),
                 ("review", {os.path.join(rec, "reviewers/single.md"): "## 지적\n\n- 없음\n",
                             os.path.join(rec, "review.md"): "## 지적\n\n- 없음\n\n## 처리\n\n- 없음\n"})]
        for step, files in steps:
            for rel, text in files.items():
                self.write(gig, rel, text)
            git(gig, "add", "-A")
            git(gig, "commit", "-q", "--allow-empty", "-m", "%s %s: 단계" % (name, step))
            if step == upto:
                return

    def test_batch_wait_suggested(self):
        """verify.batch.wait_seconds 가 0 보다 크고 done 흐름이 하나뿐인데 같은 리드의 다른 흐름이 끝 가까이(마지막 단계 run·review·
        fix — 코드 검토·반영 중)면 그 시간까지는 '기다렸다 묶음'(리드 턴 끝을 막지 않음), 넘으면 혼자 check. 기본(칸 없음)은 지금처럼."""
        self.conf(batch={"size": 3, "wait_seconds": 3600})
        self.done_flow("fa", {"a.txt": "a\n"})
        self.part_flow("fb", "review")
        row = self.turns("fa")[0]
        self.assertEqual((row["turn"], row["reason"]), ("none", "batch-wait"))
        for word in ("fb", "coding-job check fa", "batch open"):
            self.assertIn(word, row["action"])
        self.assertNotIn("fa: ", self.lead_stop())
        status = [r for r in self.js("status", "fa")["coding_jobs"] if r["flow"] == "fa"][0]
        self.assertEqual(status["reason"], "batch-wait")
        self.conf(batch={"size": 3, "wait_seconds": 1})
        time.sleep(1.5)
        self.assertIn("coding-job check fa", self.lead_stop())
        self.conf(batch={"size": 3})
        self.assertIn("coding-job check fa", self.lead_stop())

    def test_batch_wait_not_when_other_far_from_end(self):
        """다른 흐름이 아직 앞 단계(plan·test)면 기다리지 않고 혼자 check."""
        self.conf(batch={"size": 3, "wait_seconds": 3600})
        self.done_flow("fa", {"a.txt": "a\n"})
        self.part_flow("fb", "test")
        row = self.turns("fa")[0]
        self.assertEqual((row["turn"], row["reason"]), ("lead", "done"))
        self.assertIn("coding-job check fa", self.lead_stop())


class FarBatchTest(FarCase):
    """다른 기기 긱의 흐름도 묶음 구성원이 된다 — 쌓을 바탕을 그 기기로 보내 그 기기 작업 경로에서 리베이스하고(혼자 rebase 와 같은
    길 — 묶음 가지를 옮기는 libs/bundle.py), 쌓은 머리를 리드 저장소로 받아 와 묶음 가지·fast-forward 를 리드 쪽에서 한다.
    가짜 기기 far(FakeReach·fake-ssh)."""

    CONFIRM = BatchTest.CONFIRM
    conf = BatchTest.conf
    gig_of = BatchTest.gig_of
    done_flow = BatchTest.done_flow
    subjects = BatchTest.subjects
    lead_moves = BatchTest.lead_moves

    def setUp(self):
        super().setUp()
        self.conf()

    lead_stop = BatchTest.lead_stop

    def test_far_top_run_way_failed_told_by_lead_stop(self):
        """맨 위 구성원이 다른 기기면 묶음 검증(verify.run) 기록은 그 기기에 남는다 — 리드 턴 끝도 그 기록으로 실패를 알린다."""
        self.conf(run=["sh", "-c", "exit 1"], submit=[], confirm=[])
        self.done_flow("fa", {"a.txt": "a\n"})
        self.done_flow("fb", {"b.txt": "b\n"}, machine="far")
        self.js("batch", "open", "b1", "fa", "fb")
        self.js("batch", "check", "b1")
        failed = self.flow("batch", "pass", "b1", "--wait", "30", ok=False)
        self.assertIn("batch drop b1", failed.stderr)
        self.js("status")  # 그 기기의 사실을 새로 읽어 둔다(지켜보기·리드 명령이 하는 것 — facts.json)
        said = self.lead_stop()
        self.assertIn("batch drop b1", said)
        self.assertIn("batch split b1", said)

    def test_far_top_run_way_passed_told_by_lead_stop(self):
        self.conf(run=["true"], submit=[], confirm=[])
        self.done_flow("fa", {"a.txt": "a\n"})
        self.done_flow("fb", {"b.txt": "b\n"}, machine="far")
        self.js("batch", "open", "b1", "fa", "fb")
        self.js("batch", "check", "b1")
        end = time.time() + 30
        while time.time() < end and self.js("batch", "status", "b1")["batches"][0]["slots"][0]["verify"] != "passed":
            time.sleep(0.1)
        self.js("status")
        self.assertIn("coding-job batch pass b1", self.lead_stop())

    def test_far_unreached_while_stacking_puts_back_earlier(self):
        """쌓다 뒤 구성원의 기기에 닿지 못하면 이미 쌓은 앞 구성원을 들기 전 머리로 되돌리고 멈춘다(묶음을 만들지 않는다)."""
        self.done_flow("fa", {"a.txt": "a\n"})
        self.done_flow("fb", {"b.txt": "b\n"}, machine="far")
        self.lead_moves()  # fa 도 리베이스된다
        before = git(self.gig_of("fa"), "rev-parse", "HEAD")
        ssh = os.path.join(self.bin, "fake-ssh")
        with open(ssh, encoding="utf-8") as f:
            kept = f.read()
        with open(ssh, "w") as f:  # fa 가 묶음에 쌓인 뒤부터 그 기기에 닿지 못한다
            f.write(FAKE_SSH.replace("#!/bin/sh\n", "#!/bin/sh\nif git -C %s log -1 --format=%%s refs/heads/gig/l1/fa "
                                     "2>/dev/null | grep -q '묶음 b1'; then echo 'ssh: connect to host far-host port 22: "
                                     "Operation timed out' >&2; exit 255; fi\n" % self.lead, 1))
        stopped = self.flow("batch", "open", "b1", "fa", "fb", ok=False)
        self.assertNotEqual(stopped.returncode, 0, stopped.stdout)
        self.assertIn("닿지 못", stopped.stderr)
        self.assertEqual(git(self.gig_of("fa"), "rev-parse", "HEAD"), before)
        self.assertEqual(git(self.lead, "branch", "--list", "batch/*"), "")
        with open(ssh, "w") as f:  # 기기가 돌아온다
            f.write(kept)
        got = self.js("batch", "open", "b1", "fa", "fb")
        self.assertEqual([m["flow"] for m in got["members"]], ["fa", "fb"])

    def test_far_drop_unreached_stops(self):
        """빼는 흐름의 기기에 닿지 못하면 '버렸거나 치움'으로 보지 않는다 — 묶음에서 빼지 않고 멈춘다(그 기기 작업 경로는 쌓인 채라
        되돌려야 한다). 닿으면 다시 drop 으로 뺀다."""
        self.done_flow("fa", {"a.txt": "a\n"})
        self.done_flow("fb", {"b.txt": "b\n"}, machine="far")
        before = git(self.gig_of("fb"), "rev-parse", "HEAD")
        self.js("batch", "open", "b1", "fa", "fb")
        down = os.path.join(self.bin, "ssh-down")
        with open(down, "w"):
            pass
        stopped = self.flow("batch", "drop", "b1", "fb", ok=False)
        self.assertNotEqual(stopped.returncode, 0, stopped.stdout)
        self.assertIn("닿지 못", stopped.stderr)
        os.remove(down)
        self.assertEqual(self.js("batch", "status", "b1")["batches"][0]["members"], ["fa", "fb"])
        dropped = self.js("batch", "drop", "b1", "fb")
        self.assertEqual(dropped["members"], ["fa"])
        self.assertEqual(git(self.gig_of("fb"), "rev-parse", "HEAD"), before)

    def temp_refs(self, where):
        return git(where, "for-each-ref", "--format=%(refname)", "refs/coding-job/batch")

    def test_far_flows_stacked_checked_merged(self):
        self.done_flow("fa", {"a.txt": "a\n"})
        self.done_flow("fb", {"b.txt": "b\n"}, machine="far")
        self.done_flow("fc", {"c.txt": "c\n"}, machine="far")
        got = self.js("batch", "open", "b1", "fa", "fb", "fc")
        self.assertEqual([m["flow"] for m in got["members"]], ["fa", "fb", "fc"], got)
        heads = [m["head"] for m in got["members"]]
        self.assertEqual(git(self.gig_of("fb"), "rev-parse", "HEAD"), heads[1])  # 쌓은 결과가 그 기기 작업 경로에
        self.assertEqual(git(self.gig_of("fb"), "show", "HEAD:a.txt"), "a")  # 리드 기기 흐름의 머리 위
        self.assertEqual(git(self.gig_of("fc"), "show", "HEAD:b.txt"), "b")
        self.assertEqual(git(self.lead, "rev-parse", "batch/l1/b1~1"), heads[2])  # 머리를 리드 저장소로 받아 옴
        self.assertEqual(self.temp_refs(self.lead), "")
        self.assertEqual(self.temp_refs(self.far_root), "")
        checked = self.js("batch", "check", "b1")
        self.assertEqual([x["flow"] for x in checked["slots"]], ["fc"])
        self.js("batch", "pass", "b1")
        self.lead_moves()  # 합치기 전에 리드가 움직였다 — 다시 쌓는다(그 기기로 새 바탕을 다시 보낸다)
        stopped = self.flow("batch", "merge", "b1", ok=False)
        self.assertIn("batch check b1 부터", stopped.stderr)
        self.assertEqual(git(self.gig_of("fc"), "show", "HEAD:lead.txt"), "lead")
        self.js("batch", "check", "b1")
        self.js("batch", "pass", "b1")
        done = self.js("batch", "merge", "b1")
        self.assertIn("fast-forward 합침", done["steps"])
        for f in ("a.txt", "b.txt", "c.txt", "lead.txt"):
            self.assertTrue(os.path.exists(os.path.join(self.lead, f)), f)
        states = self.js("state", "fa", "fb", "fc", "--lead", "l1")
        self.assertEqual(set(x["state"] for x in states["flows"]), {"merged"}, states)
        self.assertFalse(os.path.exists(self.gig_of("fb")))
        self.assertFalse(os.path.exists(self.gig_of("fc")))
        self.assertEqual(git(self.lead, "branch", "--list", "batch/*"), "")
        self.assertEqual(self.temp_refs(self.lead), "")
        self.assertEqual(self.temp_refs(self.far_root), "")

    def test_far_check_stage_drop_goes_back(self):
        """빼면 그 기기 작업 경로가 묶음에 들기 전 머리로 돌아간다(마지막 단계 check 그대로) — 그 위 구성원은 그 기기에서 다시 쌓는다."""
        self.conf(status=["true"])
        self.done_flow("fa", {"a.txt": "a\n"}, machine="far")
        self.done_flow("fb", {"b.txt": "b\n"}, machine="far")
        self.js("check", "fa")
        before = git(self.gig_of("fa"), "rev-parse", "HEAD")
        self.lead_moves()
        got = self.js("batch", "open", "b1", "fa", "fb")
        self.assertNotEqual(git(self.gig_of("fa"), "rev-parse", "HEAD"), before)
        self.assertEqual(git(self.gig_of("fb"), "show", "HEAD:a.txt"), "a")
        dropped = self.js("batch", "drop", "b1", "fa")
        self.assertEqual(dropped["members"], ["fb"])
        self.assertEqual(git(self.gig_of("fa"), "rev-parse", "HEAD"), before)
        self.assertEqual(git(self.gig_of("fa"), "log", "-1", "--format=%s"), "fa check: 검증을 맡김")
        fb = git(self.gig_of("fb"), "rev-parse", "HEAD")
        self.assertNotEqual(fb, got["members"][1]["head"])
        self.assertEqual(subprocess.run(["git", "-C", self.gig_of("fb"), "cat-file", "-e", "HEAD:a.txt"]).returncode, 128)
        self.assertEqual(git(self.lead, "rev-parse", "batch/l1/b1~1"), fb)
        self.assertEqual(self.temp_refs(self.far_root), "")
        self.assertEqual(self.temp_refs(self.lead), "")
        self.js("pass", "fa")  # 혼자 검증 기록은 그 트리 그대로
        self.js("merge", "fa")
        self.js("batch", "check", "b1")
        self.js("batch", "pass", "b1")
        self.js("batch", "merge", "b1")
        for f in ("a.txt", "b.txt"):
            self.assertTrue(os.path.exists(os.path.join(self.lead, f)), f)

    def test_far_conflict_goes_back(self):
        """그 기기에서 쌓다 부딪히면 그 흐름은 들기 전 머리로 돌아가 빠진다."""
        self.done_flow("fa", {"same.txt": "a\n"}, machine="far")
        self.done_flow("fb", {"same.txt": "b\n"}, machine="far")
        before = git(self.gig_of("fb"), "rev-parse", "HEAD")
        got = self.js("batch", "open", "b1", "fa", "fb")
        self.assertEqual([m["flow"] for m in got["members"]], ["fa"])
        self.assertEqual([x["flow"] for x in got["left"]], ["fb"])
        self.assertEqual(git(self.gig_of("fb"), "rev-parse", "HEAD"), before)
        self.assertEqual(git(self.gig_of("fb"), "status", "--porcelain"), "")
        self.assertEqual(self.temp_refs(self.far_root), "")
