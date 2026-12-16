import json
import os
import re
import shutil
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
PACKAGE_DIR = os.path.join(SCRIPTS, "gig")
TESTS = os.path.dirname(os.path.abspath(__file__))
ENTRY = os.path.join(PACKAGE_DIR, "main.py")
sys.path.insert(0, SCRIPTS)
from libs import tuning  # noqa: E402

# 시험은 플러그인의 .env.test(짧은 기다림)를 환경 변수로 넣는다 — 운영 값(.env.production)을 이긴다.
os.environ.update(tuning.parse(os.path.join(SRC, ".env.test")))
SIBLINGS = ("coding-job", "review", "inspect", "merge", "guard")
TOKEN = "sk-fake-token-value-123"


def git(where, *args):
    done = subprocess.run(["git", "-C", where] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True)
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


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


class GigTest(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="c-gig-"))
        self.lead = os.path.join(self.tmp, "lead")
        self.wt = os.path.join(self.tmp, "lead-gig-f1")
        self.home = os.path.join(self.tmp, "home")
        self.local = os.path.join(self.tmp, "local")
        for d in (self.lead, self.home, self.local):
            os.makedirs(d)
        with open(os.path.join(self.home, ".claude.json"), "w") as f:
            json.dump({"keep": {"a": 1}, "projects": {"/other": {"hasTrustDialogAccepted": True, "x": 2}}}, f)
        os.chmod(os.path.join(self.home, ".claude.json"), 0o600)
        with open(os.path.join(self.home, ".credentials.json"), "w") as f:  # 홈 로그인 표지(시험용 빈 파일)
            f.write("{}")
        git(self.lead, "init", "-q", "-b", "main")
        git(self.lead, "config", "user.email", "t@t")
        git(self.lead, "config", "user.name", "t")
        git(self.lead, "commit", "-q", "--allow-empty", "-m", "init")
        self.settings = os.path.join(self.local, "s.json")
        with open(self.settings, "w") as f:
            json.dump({"permissions": {"deny": []}}, f)
        self.env = dict(os.environ, CLAUDE_CONFIG_DIR=self.home,
                        CODING_TOOLS_GIG_CLAUDE="%s %s" % (sys.executable, os.path.join(TESTS, "fake-claude")),
                        CODING_TOOLS_GIG_TERMINALS_FILE=os.path.join(TESTS, "fake-terminals.json"))
        self.env.pop("CLAUDE_CODE_OAUTH_TOKEN", None)

    def tearDown(self):
        pids = []
        for name in os.listdir(os.path.join(self.home, "sessions")) if os.path.isdir(
                os.path.join(self.home, "sessions")) else []:
            try:
                pids.append(int(name.split(".")[0]))
                os.kill(pids[-1], 15)
            except (OSError, ValueError):
                pass
        wait_gone(pids)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_gig(self, *args, env=None, stdin=""):
        done = subprocess.run([sys.executable, ENTRY] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, env=env or self.env, input=stdin)
        return done.returncode, (json.loads(done.stdout) if done.returncode == 0 else done.stderr), done

    def make(self):
        code, got, _ = self.run_gig("make", "--lead-worktree", self.lead, "--worktree", self.wt, "--branch", "gig/l1/f1")
        self.assertEqual(code, 0, got)
        return got

    def launch(self, name="l1 gig f1", env=None, model="opus", extra=()):
        return self.run_gig("launch", "--worktree", self.wt, "--home", self.home, "--name", name,
                            "--settings", self.settings, "--prompt", "지시 파일을 읽고 따른다.",
                            "--token-dir", self.local, "--wait", "10", *(["--model", model] if model else []),
                            *extra, env=env)

    def mother(self, *argv, env=None, token=TOKEN):
        """마더 세션 흉내 — 이름이 claude 인 스크립트가 자기 환경에 토큰을 두고, 토큰을 뺀 환경으로 argv 를 자식으로 부른다."""
        path = os.path.join(self.tmp, "bin", "claude")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write("#!%s\nimport os, subprocess, sys\nenv = dict(os.environ)\nenv.pop('CLAUDE_CODE_OAUTH_TOKEN', None)\n"
                    "sys.exit(subprocess.run(sys.argv[1:], env=env).returncode)\n" % sys.executable)
        os.chmod(path, 0o755)
        env = dict(env or self.env)
        if token:
            env["CLAUDE_CODE_OAUTH_TOKEN"] = token
        return subprocess.run([path, sys.executable, ENTRY] + list(argv), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, env=env)

    def launch_args(self, name="l1 gig f1"):
        return ["launch", "--worktree", self.wt, "--home", self.home, "--name", name, "--model", "opus",
                "--settings", self.settings, "--prompt", "지시 파일을 읽고 따른다.", "--token-dir", self.local,
                "--wait", "10"]

    def logged_out(self):
        os.remove(os.path.join(self.home, ".credentials.json"))

    def test_make_twice(self):
        got = self.make()
        self.assertEqual(git(self.wt, "symbolic-ref", "--short", "HEAD"), "gig/l1/f1")
        self.assertEqual(got["base"], git(self.lead, "rev-parse", "HEAD"))
        code, err, _ = self.run_gig("make", "--lead-worktree", self.lead, "--worktree", self.wt, "--branch", "x")
        self.assertEqual(code, 2)

    def test_launch_trust_show_stop(self):
        self.make()
        code, got, _ = self.launch()
        self.assertEqual(code, 0, got)
        self.assertEqual((got["state"], got["account"], got["trust_added"]), ("idle", "home-login", True))
        with open(os.path.join(self.home, ".claude.json")) as f:
            conf = json.load(f)
        self.assertEqual(conf["keep"], {"a": 1})
        self.assertEqual(conf["projects"]["/other"], {"hasTrustDialogAccepted": True, "x": 2})
        self.assertTrue(conf["projects"][self.wt]["hasTrustDialogAccepted"])
        self.assertEqual(stat.S_IMODE(os.stat(os.path.join(self.home, ".claude.json")).st_mode), 0o600)
        with open(os.path.join(self.home, "fake-launch.log")) as f:
            launched = json.loads(f.readline())
        self.assertEqual(launched["argv"][:10], ["--dangerously-skip-permissions", "--permission-mode", "bypassPermissions",
                                                 "--name", "l1 gig f1", "--model", "opus", "--settings", self.settings,
                                                 "--session-id"])
        self.assertEqual(launched["argv"][10], got["session_id"])
        self.assertEqual(launched["argv"][11], "지시 파일을 읽고 따른다.")
        self.assertIsNone(got["fingerprint"])
        self.assertEqual(got["model"], "opus")
        self.assertEqual(os.path.realpath(launched["cwd"]), self.wt)
        self.assertFalse(launched["token"])
        code, again, _ = self.launch()
        self.assertEqual(code, 2)
        self.assertIn("이미 돈다", again)
        code, shown, _ = self.run_gig("show", "--home", self.home, "--worktree", self.wt, "--name", "l1 gig f1")
        self.assertEqual(shown["state"], "idle")
        code, stopped, _ = self.run_gig("stop", "--home", self.home, "--worktree", self.wt, "--name", "l1 gig f1")
        self.assertEqual(stopped["process"], "ended")
        code, shown, _ = self.run_gig("show", "--home", self.home, "--worktree", self.wt, "--name", "l1 gig f1")
        self.assertEqual(shown["state"], "absent")
        code, stopped, _ = self.run_gig("stop", "--home", self.home, "--worktree", self.wt, "--name", "l1 gig f1")
        self.assertEqual(stopped["process"], "already-gone")

    def test_model_required_on_the_line(self):
        self.make()
        code, err, _ = self.launch(model=None)
        self.assertEqual(code, 2)
        self.assertIn("--model", err)
        self.assertFalse(os.path.exists(os.path.join(self.home, "fake-launch.log")))
        code, got, _ = self.launch(model="claude-sonnet-5")
        self.assertEqual(code, 0, got)
        with open(os.path.join(self.home, "fake-launch.log")) as f:
            argv = json.loads(f.readline())["argv"]
        self.assertEqual(argv[argv.index("--model") + 1], "claude-sonnet-5")

    def test_agents_on_the_line(self):
        """--agents <JSON 객체> — 실행 줄에 claude --agents 로 그대로 싣는다(긱 하위 에이전트 역할 정의). 없으면 싣지 않는다."""
        self.make()
        agents = {"reviewer": {"description": "리뷰어", "prompt": "검토한다 — 'x' \"y\"", "model": "opus"},
                  "runner": {"description": "돌리기", "prompt": "돌린다", "model": "sonnet"}}
        code, got, _ = self.launch(extra=("--agents", json.dumps(agents, ensure_ascii=False)))
        self.assertEqual(code, 0, got)
        with open(os.path.join(self.home, "fake-launch.log")) as f:
            argv = json.loads(f.readline())["argv"]
        self.assertEqual(json.loads(argv[argv.index("--agents") + 1]), agents)
        self.assertEqual(argv[-1], "지시 파일을 읽고 따른다.")

    def test_agents_must_be_object(self):
        self.make()
        for bad in ("[1]", "{", "\"x\"", "{}"):
            with self.subTest(bad=bad):
                code, err, _ = self.launch(extra=("--agents", bad))
                self.assertEqual(code, 2)
                self.assertIn("--agents", err)
        self.assertFalse(os.path.exists(os.path.join(self.home, "fake-launch.log")))

    def test_fable_refused_before_anything(self):
        self.make()
        for model in ("fable", "Fable", "claude-fable-5-0", "  FABLE[1m] "):
            with self.subTest(model=model):
                code, err, _ = self.launch(model=model)
                self.assertEqual(code, 2)
                self.assertIn("fable", err)
                self.assertIn("띄우지 않는다", err)
        self.assertFalse(os.path.exists(os.path.join(self.home, "fake-launch.log")))
        with open(os.path.join(self.home, ".claude.json")) as f:
            self.assertNotIn(self.wt, json.load(f)["projects"])

    def test_named_any_cwd(self):
        self.make()
        code, got, _ = self.run_gig("named", "--home", self.home, "--name", "l1 gig f1")
        self.assertEqual((code, got["sessions"]), (0, []))
        self.launch()
        code, got, _ = self.run_gig("named", "--home", self.home, "--name", "l1 gig f1")
        self.assertEqual(code, 0, got)
        self.assertEqual([os.path.realpath(s["cwd"]) for s in got["sessions"]], [self.wt])
        self.assertEqual(got["sessions"][0]["status"], "idle")

    def test_under_lists_live_sessions_at_or_below_a_place_whatever_their_name(self):
        self.make()
        code, got, _ = self.run_gig("under", "--home", self.home, "--root", self.wt)
        self.assertEqual((code, got["sessions"]), (0, []))
        self.launch()
        code, got, _ = self.run_gig("under", "--home", self.home, "--root", self.wt)
        self.assertEqual(code, 0, got)
        self.assertEqual([(s["name"], os.path.realpath(s["cwd"])) for s in got["sessions"]], [("l1 gig f1", self.wt)])
        code, got, _ = self.run_gig("under", "--home", self.home, "--root", os.path.dirname(self.wt))
        self.assertEqual(len(got["sessions"]), 1)  # 하위 폴더도
        code, got, _ = self.run_gig("under", "--home", self.home, "--root", self.wt[:-1])  # 이름이 앞부분만 같은 자리는 아니다
        self.assertEqual(got["sessions"], [])

    def test_token_by_temp_file(self):
        self.make()
        env = dict(self.env, CLAUDE_CODE_OAUTH_TOKEN=TOKEN)
        code, got, done = self.launch(env=env)
        self.assertEqual(code, 0, got)
        self.assertEqual(got["account"], "token")
        self.assertFalse(got["token_file_left"])
        with open(os.path.join(self.home, "fake-launch.log")) as f:
            self.assertTrue(json.loads(f.readline())["token"])
        self.assertEqual([n for n in os.listdir(self.local) if n.startswith(".gig-token")], [])
        for blob in (done.stdout, done.stderr, open(os.path.join(self.home, "fake-launch.log")).read()):
            self.assertNotIn(TOKEN, blob)

    def test_token_from_mother_session(self):
        """자기 환경에 토큰이 없으면 마더 세션(조상의 claude 프로세스, 같은 홈)의 환경에서 읽어 건넨다. 값은 어디에도 안 나온다."""
        self.make()
        done = self.mother(*self.launch_args())
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        self.assertEqual((got["account"], got["mother"]), ("mother-token", "found"))
        import hashlib
        self.assertEqual(got["fingerprint"], hashlib.sha256(TOKEN.encode()).hexdigest()[:12])
        with open(os.path.join(self.home, "fake-launch.log")) as f:
            self.assertTrue(json.loads(f.readline())["token"])
        for blob in (done.stdout, done.stderr, open(os.path.join(self.home, "fake-launch.log")).read()):
            self.assertNotIn(TOKEN, blob)
        self.assertEqual([n for n in os.listdir(self.local) if n.startswith(".gig-token")], [])
        done = self.mother("account", "--home", self.home)
        report = json.loads(done.stdout)
        self.assertEqual((report["source"], report["fingerprint"]), ("mother", got["fingerprint"]))
        self.assertNotIn(TOKEN, done.stdout + done.stderr)

    def test_own_env_wins_and_other_home_ignored(self):
        self.make()
        done = self.mother(*self.launch_args(), env=dict(self.env, CLAUDE_CONFIG_DIR=os.path.join(self.tmp, "x")))
        self.assertEqual(done.returncode, 0, done.stderr)  # 홈이 다른 claude 는 마더 세션이 아니다 — 토큰을 쓰지 않음
        got = json.loads(done.stdout)
        self.assertEqual((got["account"], got["mother"], got["fingerprint"]), ("home-login", "other-home", None))
        self.run_gig("stop", "--home", self.home, "--worktree", self.wt, "--name", "l1 gig f1")
        done = self.mother("account", "--home", self.home, env=dict(self.env, CLAUDE_CONFIG_DIR=os.path.join(self.tmp, "x")))
        self.assertEqual(json.loads(done.stdout)["mother"]["state"], "other-home")
        self.assertEqual(json.loads(done.stdout)["source"], "none")
        env = dict(self.env, CLAUDE_CODE_OAUTH_TOKEN="sk-own-777")
        code, report, _ = self.run_gig("account", "--home", self.home, env=env)
        self.assertEqual(report["source"], "env")
        code, report, _ = self.run_gig("account", "--home", self.home)
        self.assertEqual((report["source"], report["home_login"]), ("none", "yes"))

    def test_no_account_stops_before_anything(self):
        self.make()
        self.logged_out()
        code, err, done = self.launch()
        self.assertEqual(code, 2)
        self.assertIn("긱에 줄 계정이 없다", err)
        self.assertFalse(os.path.exists(os.path.join(self.home, "fake-launch.log")))
        with open(os.path.join(self.home, ".claude.json")) as f:
            self.assertNotIn(self.wt, json.load(f)["projects"])
        code, report, _ = self.run_gig("account", "--home", self.home)
        self.assertEqual((report["source"], report["home_login"]), ("none", "no"))

    def test_logged_out_gig_caught_after_launch(self):
        """띄운 뒤 화면에 로그인 없음 표지가 뜨면 내리고 탭을 닫고 신뢰 칸을 거둔 뒤 멈춘다."""
        self.make()
        bad = os.path.join(self.tmp, "fake-claude-out")
        with open(os.path.join(TESTS, "fake-claude")) as f:
            text = f.read().replace("logged_in = token or", "logged_in = False and")
        with open(bad, "w") as f:
            f.write(text)
        env = dict(self.env, CODING_TOOLS_GIG_CLAUDE="%s %s" % (sys.executable, bad))
        code, err, _ = self.launch(env=env)
        self.assertEqual(code, 2)
        self.assertIn("로그인 없이 떴다", err)
        code, shown, _ = self.run_gig("show", "--home", self.home, "--worktree", self.wt, "--name", "l1 gig f1")
        self.assertEqual(shown["state"], "absent")
        self.assertTrue(os.path.exists(os.path.join(self.home, "fake-closed.log")))
        with open(os.path.join(self.home, ".claude.json")) as f:
            self.assertNotIn(self.wt, json.load(f)["projects"])

    def test_resume_same_session(self):
        self.make()
        code, got, _ = self.launch()
        sid = got["session_id"]
        code, err, _ = self.launch(extra=["--resume", "no-such-session"])
        self.assertEqual(code, 2)
        self.run_gig("stop", "--home", self.home, "--worktree", self.wt, "--name", "l1 gig f1")
        code, err, _ = self.launch(extra=["--resume", "0000-none"])
        self.assertEqual(code, 2)
        self.assertIn("이을 대화 기록이 없다", err)
        code, again, _ = self.run_gig("transcript", "--home", self.home, "--session-id", sid)
        self.assertTrue(again["exists"])
        code, got2, _ = self.launch(extra=["--resume", sid])
        self.assertEqual(code, 0, got2)
        self.assertEqual((got2["session_id"], got2["resumed"]), (sid, True))
        with open(os.path.join(self.home, "fake-launch.log")) as f:
            argv = [json.loads(l)["argv"] for l in f][-1]
        self.assertEqual(argv[argv.index("--resume") + 1], sid)
        self.assertNotIn("--session-id", argv)

    def test_open_retries_unknown_place(self):
        """프리셋의 retry 글(orca 의 selector_not_found)로 실패하면 조절 값 안에서 다시 시도한다 — 두 번 실패 뒤 열림,
        늘 실패면 시도 수를 알리고 멈춘다. retry 가 없는 프리셋·다른 실패는 다시 시도하지 않는다."""
        self.make()
        count = os.path.join(self.tmp, "tries")
        flaky = os.path.join(self.tmp, "flaky-terminals.json")

        def preset(fail_until, retry="selector_not_found", word="selector_not_found"):
            script = ('n=$(cat "$2" 2>/dev/null || echo 0); n=$((n+1)); echo $n > "$2"; '
                      'if [ $n -le %d ]; then echo \'{"error":{"code":"%s"}}\'; exit 1; fi; '
                      'nohup sh -c "$1" >/dev/null 2>&1 & echo fake-$!' % (fail_until, word))
            body = {"tool": "sh", "open": ["sh", "-c", script, "sh", "{command}", count],
                    "handle": {"from": "stdout"}, "close": ["true"],
                    "read": ["sh", "-c", "cat \"$CLAUDE_CONFIG_DIR/fake-screen\" 2>/dev/null; exit 0"], "gone": None}
            if retry:
                body["retry"] = retry
            with open(flaky, "w") as f:
                json.dump({"default": "fake", "presets": {"fake": body}}, f)
            if os.path.exists(count):
                os.remove(count)
            return dict(self.env, CODING_TOOLS_GIG_TERMINALS_FILE=flaky, CODING_TOOLS_GIG_OPEN_RETRY_SECONDS="0.3",
                        CODING_TOOLS_GIG_OPEN_RETRY_STEP_SECONDS="0.1")

        code, got, _ = self.launch(env=preset(2))
        self.assertEqual(code, 0, got)
        self.assertEqual(open(count).read().strip(), "3")
        self.run_gig("stop", "--home", self.home, "--worktree", self.wt, "--name", "l1 gig f1")
        code, got, _ = self.launch(env=preset(3))  # 한계(0.3초 ÷ 0.1초 = 다시 3번) 끝까지 써서 넷째에 열림
        self.assertEqual((code, open(count).read().strip()), (0, "4"), got)
        self.run_gig("stop", "--home", self.home, "--worktree", self.wt, "--name", "l1 gig f1")
        code, err, _ = self.launch(env=preset(99))
        self.assertEqual(code, 2)
        self.assertIn("4번 시도", err)
        self.assertIn("아직 모른다", err)
        self.assertIn("다시 부르면 이어 연다", err)
        code, err, _ = self.launch(env=preset(99, retry=None))
        self.assertEqual((code, open(count).read().strip()), (2, "1"))
        self.assertNotIn("다시 부르면", err)
        code, err, _ = self.launch(env=preset(99, word="other_error"))
        self.assertEqual((code, open(count).read().strip()), (2, "1"))  # 다른 오류는 다시 시도하지 않고 바로 멈춘다
        self.assertNotIn("다시 부르면", err)
        self.assertIn("other_error", err)

    def test_failed_tab_rolls_back_trust_and_token(self):
        self.make()
        bad = os.path.join(self.tmp, "bad-terminals.json")
        with open(bad, "w") as f:
            json.dump({"default": "bad", "presets": {"bad": {"tool": "sh", "open": ["sh", "-c", "exit 1"],
                       "handle": {"from": "stdout"}, "close": ["true"], "gone": None}}}, f)
        env = dict(self.env, CODING_TOOLS_GIG_TERMINALS_FILE=bad, CLAUDE_CODE_OAUTH_TOKEN=TOKEN)
        code, err, _ = self.launch(env=env)
        self.assertEqual(code, 2)
        with open(os.path.join(self.home, ".claude.json")) as f:
            self.assertNotIn(self.wt, json.load(f)["projects"])
        self.assertEqual([n for n in os.listdir(self.local) if n.startswith(".gig-token")], [])

    def test_close(self):
        code, got, _ = self.run_gig("close", "--handle", "fake-1")
        self.assertEqual((code, got["closed"]), (0, True))
        with open(os.path.join(self.home, "fake-closed.log")) as f:
            self.assertIn("fake-1", f.read())

    def test_remove_only_merged(self):
        self.make()
        git(self.wt, "commit", "-q", "--allow-empty", "-m", "f1 req: x")
        code, err, _ = self.run_gig("remove", "--lead-worktree", self.lead, "--worktree", self.wt, "--branch",
                                    "gig/l1/f1")
        self.assertEqual(code, 2)
        self.assertIn("합쳐지지 않아", err)
        self.assertTrue(os.path.isdir(self.wt))
        self.assertEqual(git(self.lead, "branch", "--list", "gig/l1/f1").strip("*+ "), "gig/l1/f1")
        git(self.lead, "merge", "-q", "--ff-only", "gig/l1/f1")
        self.launch()
        code, err, _ = self.run_gig("remove", "--lead-worktree", self.lead, "--worktree", self.wt, "--branch",
                                    "gig/l1/f1", "--home", self.home, "--untrust")
        self.assertEqual(code, 2)
        self.assertIn("아직 돈다", err)
        self.run_gig("stop", "--home", self.home, "--worktree", self.wt, "--name", "l1 gig f1")
        code, got, _ = self.run_gig("remove", "--lead-worktree", self.lead, "--worktree", self.wt, "--branch",
                                    "gig/l1/f1", "--home", self.home, "--untrust")
        self.assertEqual(code, 0, got)
        self.assertEqual((got["worktree_removed"], got["branch_removed"], got["untrusted"]), (True, True, True))
        self.assertFalse(os.path.exists(self.wt))
        with open(os.path.join(self.home, ".claude.json")) as f:
            conf = json.load(f)
        self.assertNotIn(self.wt, conf["projects"])
        self.assertIn("/other", conf["projects"])

    def test_make_from_a_given_start(self):
        """--start — 리드 작업 경로의 HEAD 가 아닌 가지에서 갈라 낸다(다른 기기의 본 저장소는 HEAD 가 리드 브랜치가 아니다)."""
        git(self.lead, "branch", "lead/x")
        git(self.lead, "commit", "-q", "--allow-empty", "-m", "main only")
        code, got, _ = self.run_gig("make", "--lead-worktree", self.lead, "--worktree", self.wt, "--branch",
                                    "gig/l1/f1", "--start", "lead/x")
        self.assertEqual(code, 0, got)
        self.assertEqual(got["base"], git(self.lead, "rev-parse", "lead/x"))
        self.assertEqual(git(self.wt, "rev-parse", "HEAD"), git(self.lead, "rev-parse", "lead/x"))

    def test_remove_merged_into_a_named_branch(self):
        """--merged-into <가지> — HEAD 가 아니라 그 가지에 합쳐졌는지로 가리고(강제 없이) 지운다."""
        git(self.lead, "branch", "lead/x")
        self.run_gig("make", "--lead-worktree", self.lead, "--worktree", self.wt, "--branch", "gig/l1/f1",
                     "--start", "lead/x")
        git(self.wt, "commit", "-q", "--allow-empty", "-m", "f1 req: x")
        args = ("remove", "--lead-worktree", self.lead, "--worktree", self.wt, "--branch", "gig/l1/f1")
        code, err, _ = self.run_gig(*args, "--merged-into", "lead/x")
        self.assertEqual(code, 2)
        self.assertIn("합쳐지지 않아", err)
        git(self.lead, "update-ref", "refs/heads/lead/x", git(self.wt, "rev-parse", "HEAD"))
        code, err, _ = self.run_gig(*args)  # HEAD(main) 에는 없다
        self.assertEqual(code, 2)
        code, got, _ = self.run_gig(*args, "--merged-into", "lead/x")
        self.assertEqual(code, 0, got)
        self.assertEqual((got["worktree_removed"], got["branch_removed"]), (True, True))
        self.assertEqual(git(self.lead, "branch", "--list", "gig/l1/f1"), "")

    def test_token_from_stdin(self):
        """--token-stdin — 부르는 쪽이 표준 입력으로 건넨 토큰으로 띄운다(마더 찾기 없이, 다른 기기에서). 값은 어디에도 안 남는다."""
        self.make()
        self.logged_out()
        code, got, done = self.run_gig(*self.launch_args(), "--token-stdin", "--account-source", "mother",
                                       env=self.env, stdin=TOKEN + "\n")
        self.assertEqual(code, 0, got)
        self.assertEqual(got["account"], "mother-token")
        self.assertEqual(got["fingerprint"], __import__("hashlib").sha256(TOKEN.encode()).hexdigest()[:12])
        with open(os.path.join(self.home, "fake-launch.log")) as f:
            self.assertTrue(json.loads(f.readline())["token"])
        self.assertEqual([n for n in os.listdir(self.local) if n.startswith(".gig-token")], [])
        for base, _, names in os.walk(self.tmp):
            for n in names:
                try:
                    with open(os.path.join(base, n), errors="replace") as f:
                        self.assertNotIn(TOKEN, f.read(), n)
                except OSError:
                    pass
        self.assertNotIn(TOKEN, done.stdout + done.stderr)
        code, err, _ = self.run_gig(*self.launch_args("l1 gig f1 review"), "--token-stdin", env=self.env, stdin="\n")
        self.assertEqual(code, 2)
        self.assertIn("표준 입력", err)

    def test_account_reveal_only_when_asked(self):
        env = dict(self.env, CLAUDE_CODE_OAUTH_TOKEN=TOKEN)
        code, got, _ = self.run_gig("account", "--home", self.home, env=env)
        self.assertNotIn("token", got)
        code, got, _ = self.run_gig("account", "--home", self.home, "--reveal", env=env)
        self.assertEqual((got["token"], got["source"]), (TOKEN, "env"))

    def test_show_and_named_tell_the_socket(self):
        self.make()
        self.launch()
        code, got, _ = self.run_gig("show", "--home", self.home, "--worktree", self.wt, "--name", "l1 gig f1")
        self.assertTrue(got["socket"].startswith("/tmp/cjfake-"), got)
        code, got, _ = self.run_gig("named", "--home", self.home, "--name", "l1 gig f1")
        self.assertEqual(got["sessions"][0]["socket"].startswith("/tmp/cjfake-"), True)

    def test_home_is_prepared_only_where_missing(self):
        """home --home <자리> — 다른 기기에서 긱이 쓸 Claude 홈을 마련한다(없는 파일만, 0700·0600). 있는 파일은 손대지 않는다."""
        where = os.path.join(self.tmp, "far-home")
        code, got, _ = self.run_gig("home", "--home", where)
        self.assertEqual(code, 0, got)
        self.assertEqual(sorted(got["made"]), [".claude.json", "settings.json"])
        self.assertEqual(stat.S_IMODE(os.stat(where).st_mode), 0o700)
        with open(os.path.join(where, ".claude.json")) as f:
            self.assertTrue(json.load(f)["hasCompletedOnboarding"])
        with open(os.path.join(where, "settings.json")) as f:
            self.assertTrue(json.load(f)["skipDangerousModePermissionPrompt"])
        with open(os.path.join(where, "settings.json"), "w") as f:
            f.write("{}")
        code, got, _ = self.run_gig("home", "--home", where)
        self.assertEqual(got["made"], [])
        with open(os.path.join(where, "settings.json")) as f:
            self.assertEqual(f.read(), "{}")

    def prepare_preset(self, register_fails=False):
        """탭 열기 전 준비(prepare)가 있는 프리셋 — 등록됐나는 홈의 registered 파일, 등록은 그 파일에 한 줄·숨김은 visibility 에 한 줄."""
        path = os.path.join(self.tmp, "prepare-terminals.json")
        opened = os.path.join(self.tmp, "opened")
        register = ["sh", "-c", "exit 3" if register_fails else 'echo "$1" >> "$CLAUDE_CONFIG_DIR/registered"', "sh", "{root}"]
        body = {"tool": "sh",
                "open": ["sh", "-c", 'echo "$2" >> "$3"; nohup sh -c "$1" >/dev/null 2>&1 & echo fake-$!', "sh",
                         "{command}", "{folder}", opened],
                "handle": {"from": "stdout"}, "close": ["true"], "gone": None,
                "read": ["sh", "-c", "cat \"$CLAUDE_CONFIG_DIR/fake-screen\" 2>/dev/null; exit 0"],
                "prepare": {"check": ["sh", "-c", 'grep -qxF "$1" "$CLAUDE_CONFIG_DIR/registered" 2>/dev/null', "sh",
                                      "{root}"],
                            "register": [register,
                                         ["sh", "-c", 'echo "hide $1" >> "$CLAUDE_CONFIG_DIR/visibility"', "sh", "{root}"]],
                            "notice": "Orca에 저장소를 등록했다({root}, 바깥 작업 경로 숨김)"}}
        with open(path, "w") as f:
            json.dump({"default": "fake", "presets": {"fake": body}}, f)
        return dict(self.env, CODING_TOOLS_GIG_TERMINALS_FILE=path), opened

    def lines(self, name):
        path = os.path.join(self.home, name)
        return open(path).read().splitlines() if os.path.exists(path) else []

    def test_ready_registers_the_main_repo_once_and_leaves_a_registered_one_alone(self):
        """탭을 열 수 있게 준비 — 긱 작업 경로를 주어도 본 저장소를 등록한다(새로 등록할 때만 숨김 설정). 이미 있으면 아무것도 안 한다."""
        self.make()
        env, _ = self.prepare_preset()
        code, got, _ = self.run_gig("ready", "--root", self.wt, env=env)
        self.assertEqual(code, 0, got)
        self.assertEqual((got["root"], got["prepared"]), (self.lead, "registered"))
        self.assertEqual(got["notices"], ["Orca에 저장소를 등록했다(%s, 바깥 작업 경로 숨김)" % self.lead])
        self.assertEqual((self.lines("registered"), self.lines("visibility")), ([self.lead], ["hide " + self.lead]))
        code, got, _ = self.run_gig("ready", "--root", self.lead, env=env)
        self.assertEqual((code, got["prepared"], got["notices"]), (0, "present", []))
        self.assertEqual((self.lines("registered"), self.lines("visibility")), ([self.lead], ["hide " + self.lead]))

    def test_ready_without_a_prepare_step_does_nothing(self):
        code, got, _ = self.run_gig("ready", "--root", self.lead)
        self.assertEqual((code, got["prepared"], got["notices"]), (0, "none", []))
        with open(os.path.join(SRC, "presets", "terminals.json")) as f:
            presets = json.load(f)["presets"]
        self.assertIsNone(presets["tmux"]["prepare"])
        self.assertEqual(presets["orca"]["prepare"]["check"][:3], ["orca", "repo", "show"])

    def test_launch_prepares_before_the_tab_and_a_failed_registration_stops_before_it(self):
        self.make()
        env, opened = self.prepare_preset()
        code, got, _ = self.launch(env=env)
        self.assertEqual(code, 0, got)
        self.assertIn("Orca에 저장소를 등록했다(%s, 바깥 작업 경로 숨김)" % self.lead, got["notices"])
        self.assertEqual(self.lines("registered"), [self.lead])
        self.run_gig("stop", "--home", self.home, "--worktree", self.wt, "--name", "l1 gig f1")
        os.remove(os.path.join(self.home, "registered"))
        os.remove(opened)
        env, opened = self.prepare_preset(register_fails=True)
        code, err, _ = self.launch(env=env)
        self.assertEqual(code, 2)
        self.assertIn("탭을 열 수 있게 준비하지 못했다", err)
        self.assertFalse(os.path.exists(opened))  # 탭은 열지 않았다
        code, err, _ = self.run_gig("ready", "--root", self.lead, env=env)
        self.assertEqual(code, 2)
        self.assertIn("탭을 열 수 있게 준비하지 못했다", err)

    def test_make_on_an_existing_branch(self):
        """--existing — 이미 있는 가지를 그대로 연다(긱을 다른 기기로 옮길 때 받아 온 가지). 가지가 없거나 작업 경로가 있으면 멈춘다."""
        args = ("make", "--lead-worktree", self.lead, "--worktree", self.wt, "--branch", "gig/l1/f1", "--existing")
        code, err, _ = self.run_gig(*args)
        self.assertEqual(code, 2)
        self.assertIn("가지가 없다", err)
        git(self.lead, "branch", "gig/l1/f1")
        git(self.lead, "commit", "-q", "--allow-empty", "-m", "main only")
        code, got, _ = self.run_gig(*args)
        self.assertEqual(code, 0, got)
        self.assertEqual(git(self.wt, "symbolic-ref", "--short", "HEAD"), "gig/l1/f1")
        self.assertEqual(got["base"], git(self.lead, "rev-parse", "gig/l1/f1"))
        code, err, _ = self.run_gig(*args)
        self.assertEqual(code, 2)
        self.assertIn("이미 있다", err)

    def test_remove_keeping_the_branch(self):
        """--keep-branch — 합쳐졌는지 보지 않고 작업 경로만 지운다(강제 없음 — 더러우면 멈춤). 가지는 그대로."""
        self.make()
        git(self.wt, "commit", "-q", "--allow-empty", "-m", "f1 req: x")
        tip = git(self.wt, "rev-parse", "HEAD")
        args = ("remove", "--lead-worktree", self.lead, "--worktree", self.wt, "--branch", "gig/l1/f1", "--keep-branch")
        with open(os.path.join(self.wt, "junk"), "w") as f:
            f.write("x")
        code, err, _ = self.run_gig(*args)
        self.assertEqual(code, 2)
        self.assertTrue(os.path.isdir(self.wt))
        os.remove(os.path.join(self.wt, "junk"))
        code, got, _ = self.run_gig(*args)
        self.assertEqual(code, 0, got)
        self.assertEqual((got["worktree_removed"], got["branch_removed"]), (True, False))
        self.assertFalse(os.path.exists(self.wt))
        self.assertEqual(git(self.lead, "rev-parse", "gig/l1/f1"), tip)

    def test_remove_refuses_dirty(self):
        self.make()
        with open(os.path.join(self.wt, "junk"), "w") as f:
            f.write("x")
        code, err, _ = self.run_gig("remove", "--lead-worktree", self.lead, "--worktree", self.wt, "--branch",
                                    "gig/l1/f1")
        self.assertEqual(code, 2)
        self.assertTrue(os.path.isdir(self.wt))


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


class TabCloseTest(unittest.TestCase):
    """긱 탭 닫기 — 셸만 남았을 때만. tty 는 부르는 쪽이 건넨 것(launch·stop 의 tty)부터, 없으면 프리셋의 tty 동작."""
    setUp, tearDown, run_gig, make, launch = GigTest.setUp, GigTest.tearDown, GigTest.run_gig, GigTest.make, GigTest.launch

    def shell_tab(self):
        master, pid, tty = open_tty(self, ["/bin/sh"], dict(self.env, PS1="$ "))
        self.assertTrue(wait_until(lambda: any(a.split()[0].endswith("sh") for a in tty_args(tty))))
        return master, pid, tty

    def closed_log(self):
        path = os.path.join(self.home, "fake-closed.log")
        return open(path).read().split() if os.path.exists(path) else []

    def swap(self, **change):
        with open(os.path.join(TESTS, "fake-terminals.json")) as f:
            conf = json.load(f)
        for key, value in change.items():
            if value is None:
                conf["presets"]["fake"].pop(key, None)
            else:
                conf["presets"]["fake"][key] = value
        path = os.path.join(self.tmp, "terminals.json")
        with open(path, "w") as f:
            json.dump(conf, f)
        self.env["CODING_TOOLS_GIG_TERMINALS_FILE"] = path

    def test_given_tty_with_only_a_shell_is_closed(self):
        _, _, tty = self.shell_tab()
        code, got, _ = self.run_gig("close", "--handle", "fake-1", "--tty", tty)
        self.assertEqual(code, 0, got)
        self.assertEqual((got["closed"], got["kept"], got["notices"]), (True, None, []))
        self.assertEqual(self.closed_log(), ["closed", "fake-1"])

    def test_tab_with_something_running_is_kept(self):
        master, _, tty = self.shell_tab()
        os.write(master, b"sleep 30\n")
        self.assertTrue(wait_until(lambda: any(a.startswith("sleep") for a in tty_args(tty))))
        code, got, _ = self.run_gig("close", "--handle", "fake-1", "--tty", tty, "--settle", "0.2")
        self.assertEqual(code, 0, got)
        self.assertEqual((got["closed"], got["kept"]), (False, "busy"))
        self.assertIn("sleep 30", got["notices"][0])
        self.assertEqual(self.closed_log(), [])

    def test_preset_tty_action_is_asked_when_no_tty_is_given(self):
        _, _, tty = self.shell_tab()
        with open(os.path.join(self.home, "fake-tty"), "w") as f:
            f.write(tty + "\n")
        code, got, _ = self.run_gig("close", "--handle", "fake-1")
        self.assertEqual((code, got["closed"]), (0, True))

    def test_preset_says_the_tab_is_gone(self):
        with open(os.path.join(self.home, "fake-tty"), "w") as f:
            f.write("")
        self.swap(tty=["sh", "-c", "exit 0"])
        code, got, _ = self.run_gig("close", "--handle", "fake-1")
        self.assertEqual((code, got["closed"], got["gone"], got["notices"]), (0, False, True, []))
        self.assertEqual(self.closed_log(), [])

    def test_preset_without_a_tty_action_does_not_close(self):
        self.swap(tty=None)
        code, got, _ = self.run_gig("close", "--handle", "fake-1")
        self.assertEqual((code, got["closed"], got["kept"]), (0, False, "unknown"))
        self.assertIn("물을 길이 없다", got["notices"][0])
        self.assertEqual(self.closed_log(), [])

    def test_close_failure_is_a_notice(self):
        self.swap(close=["sh", "-c", "echo boom >&2; exit 1"])
        code, got, _ = self.run_gig("close", "--handle", "fake-1")
        self.assertEqual((code, got["closed"]), (0, False))
        self.assertIn("boom", got["notices"][0])

    def test_launch_and_stop_report_the_tty(self):
        self.make()
        code, got, _ = self.launch()
        self.assertEqual(code, 0, got)
        self.assertIn("tty", got)  # 가짜 탭에는 tty 가 없다 — None
        code, stopped, _ = self.run_gig("stop", "--home", self.home, "--worktree", self.wt, "--name", "l1 gig f1")
        self.assertIn("tty", stopped)


# 가짜 orca(긱 쪽) — 진짜 프리셋(src/presets/terminals.json 의 orca)이 부르는 꼴 그대로 답한다. 받은 인자는 orca.argv 에 한 줄씩.
# 멎은 Orca 흉내는 bin/orca.mode: hang(어떤 명령이든 오래 멎음 — status 도), timeout(runtime_timeout 답), open-hang(status 는
# 살았다 하고 탭 열기만 멎음). terminal create 는 진짜 탭 대신 --command 를 뒤에서 돌린다.
FAKE_ORCA_GIG = r"""#!/bin/sh
d=$(dirname "$0")
printf '%s\n' "$*" >> "$d/orca.argv"
mode=$(cat "$d/orca.mode" 2>/dev/null)
case "$mode" in
  hang) sleep 60; exit 0 ;;
  timeout) echo '{"ok":false,"error":{"code":"runtime_timeout"}}'; exit 1 ;;
esac
case "$1 $2" in
  "status --json") echo '{"ok":true,"result":{"runtime":{"reachable":true}}}' ;;
  "repo show")
    if [ "$mode" = screen ]; then echo '{"ok":true,"result":{"repo":{"note":"runtime_timeout runtime_unavailable"}}}'
    else echo '{"ok":true,"result":{"repo":{}}}'; fi ;;
  "terminal create")
    [ "$mode" = open-hang ] && { sleep 60; exit 0; }
    while [ $# -gt 0 ]; do [ "$1" = --command ] && cmd=$2; shift; done
    nohup sh -c "$cmd" >/dev/null 2>&1 &
    [ "$mode" = open-late ] && { sleep 60; exit 0; }
    echo '{"ok":true,"result":{"terminal":{"handle":"term-fake"}}}' ;;
  "terminal close") echo '{"ok":true}' ;;
  "terminal read") echo '{"ok":true,"result":{"screen":"> ready"}}' ;;
  *) echo '{"ok":true}' ;;
esac
"""


class OrcaDownTest(unittest.TestCase):
    """Orca 가 멎거나 없어도 긱은 뜨고 닫힌다 — 분리된 pty(detached)로 넘어간다. 진짜 프리셋 파일을 쓰고 orca 만 가짜."""
    setUp_, tearDown_, run_gig, make, launch = GigTest.setUp, GigTest.tearDown, GigTest.run_gig, GigTest.make, GigTest.launch

    def setUp(self):
        self.setUp_()
        self.bin = os.path.join(self.tmp, "bin")
        os.makedirs(self.bin)
        self.orca = os.path.join(self.bin, "orca")
        with open(self.orca, "w") as f:
            f.write(FAKE_ORCA_GIG)
        os.chmod(self.orca, 0o755)
        self.pty = os.path.join(self.tmp, "pty")
        self.env.update(CODING_TOOLS_GIG_TERMINALS_FILE=os.path.join(SRC, "presets", "terminals.json"),
                        STUDIO_PTY_DIR=self.pty, PATH=self.bin + ":/usr/bin:/bin")
        self.addCleanup(self.close_ptys)

    def tearDown(self):
        self.tearDown_()

    def close_ptys(self):
        host = os.path.join(SCRIPTS, "libs", "ptyhost.py")
        for name in os.listdir(self.pty) if os.path.isdir(self.pty) else []:
            if re.match(r"^[0-9a-f]{12}$", name):
                subprocess.run([sys.executable, host, "close", os.path.join(self.pty, name)],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def mode(self, text):
        with open(os.path.join(self.bin, "orca.mode"), "w") as f:
            f.write(text)

    def orca_calls(self):
        path = os.path.join(self.bin, "orca.argv")
        return open(path).read().splitlines() if os.path.exists(path) else []

    def launches(self):
        path = os.path.join(self.home, "fake-launch.log")
        return open(path).read().splitlines() if os.path.exists(path) else []

    def launched_detached(self, got):
        self.assertEqual(got["terminal"], "detached")
        self.assertTrue(got["handle"].startswith(self.pty + os.sep), got["handle"])
        self.assertEqual(got["state"], "idle")
        self.assertTrue(got["login_checked"])
        text = "\n".join(got["notices"])
        self.assertIn("orca", text)
        self.assertIn("attach " + got["handle"], text)
        self.assertEqual(len(self.launches()), 1)

    def stop_and_close(self, got):
        code, stopped, _ = self.run_gig("stop", "--home", self.home, "--worktree", self.wt, "--name", "l1 gig f1")
        self.assertEqual(code, 0, stopped)
        code, closed, _ = self.run_gig("close", "--terminal", got["terminal"], "--handle", got["handle"],
                                       *(["--tty", stopped["tty"]] if stopped.get("tty") else []))
        self.assertEqual(code, 0, closed)
        self.assertTrue(closed["closed"] or closed["gone"], closed)  # claude 가 내리면 그 셸도 끝나 pty 가 먼저 없어질 수 있다
        self.assertTrue(wait_until(lambda: not os.path.exists(got["handle"]), 10))

    def test_hung_orca_launches_detached_and_closes(self):
        self.make()
        self.mode("hang")
        began = time.time()
        code, got, _ = self.launch()
        self.assertEqual(code, 0, got)
        self.assertLess(time.time() - began, 20)  # 멎은 Orca 를 끝없이 기다리지 않는다
        self.launched_detached(got)
        self.assertTrue(os.path.exists(os.path.join(self.pty, "down.orca")))
        self.assertEqual(self.orca_calls(), ["status --json"])  # 표지가 남아 그 뒤로는 묻지 않는다
        self.stop_and_close(got)

    def test_runtime_timeout_answer_launches_detached(self):
        self.make()
        self.mode("timeout")
        code, got, _ = self.launch()
        self.assertEqual(code, 0, got)
        self.launched_detached(got)
        self.stop_and_close(got)

    def test_missing_orca_launches_detached(self):
        self.make()
        os.remove(self.orca)
        code, got, _ = self.launch()
        self.assertEqual(code, 0, got)
        self.launched_detached(got)
        self.stop_and_close(got)

    def test_open_that_hangs_falls_back_and_a_late_orca_tab_starts_nothing(self):
        self.make()
        self.mode("open-hang")
        env = dict(self.env, CODING_TOOLS_GIG_TERMINAL_SECONDS="1")
        code, got, _ = self.launch(env=env)
        self.assertEqual(code, 0, got)
        self.launched_detached(got)
        self.assertIn("멎었다", "\n".join(got["notices"]))
        # 멎었던 Orca 가 늦게 그 탭을 띄워도 같은 한 줄은 두 번째 claude 를 띄우지 않는다(한 번 잠금)
        create = [line for line in self.orca_calls() if line.startswith("terminal create")][0]
        line = create.split(" --command ", 1)[1].rsplit(" --json", 1)[0]
        late = subprocess.run(["sh", "-c", line], env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, timeout=10)
        self.assertEqual(late.returncode, 0, late.stderr)
        self.assertEqual(len(self.launches()), 1)
        self.stop_and_close(got)

    def test_an_orca_tab_that_already_started_the_gig_is_not_doubled(self):
        # 멎은 Orca 가 탭을 띄워 긱을 이미 돌린 뒤에야 여는 명령이 한계를 넘기면 — 다시 열지 않는다(한 번 잠금을 먼저 잡는다)
        self.make()
        self.mode("open-late")
        env = dict(self.env, CODING_TOOLS_GIG_TERMINAL_SECONDS="2")
        code, err, _ = self.launch(env=env)
        self.assertNotEqual(code, 0)
        self.assertIn("이미 긱을 띄웠다", err)
        self.assertTrue(wait_until(lambda: len(self.launches()) == 1, 10))
        self.assertEqual(os.listdir(self.pty) if os.path.isdir(self.pty) else [], ["down.orca"])

    def test_fallback_reclaims_the_once_lock_and_opens_with_a_new_one(self):
        self.make()
        self.mode("open-hang")
        env = dict(self.env, CODING_TOOLS_GIG_TERMINAL_SECONDS="1")
        code, got, _ = self.launch(env=env)
        self.assertEqual(code, 0, got)
        self.launched_detached(got)
        create = [line for line in self.orca_calls() if line.startswith("terminal create")][0]
        old = re.search(r"mkdir (\S+) 2>/dev/null", create).group(1)
        self.assertTrue(os.path.isdir(old))  # 옛 칸은 이쪽이 잡았다
        locks = os.listdir(os.path.dirname(old))
        self.assertEqual(len(locks), 2, locks)  # 다시 연 탭은 새 칸으로
        self.stop_and_close(got)

    def test_a_fresh_mark_is_not_stamped_again_and_orca_comes_back(self):
        mark = os.path.join(self.pty, "down.orca")
        self.mode("hang")
        code, got, _ = self.run_gig("ready", "--root", self.lead)
        self.assertEqual((code, got["terminal"]), (0, "detached"), got)
        self.assertTrue(os.path.isfile(mark))
        self.mode("")  # Orca 가 돌아왔다
        aged = time.time() - 30
        os.utime(mark, (aged, aged))
        for _ in range(3):
            code, got, _ = self.run_gig("ready", "--root", self.lead)
            self.assertEqual((code, got["terminal"]), (0, "detached"), got)  # 표지 안 — 묻지 않는다
            self.assertAlmostEqual(os.path.getmtime(mark), aged, delta=1)  # 다시 찍지 않는다
        old = time.time() - 600
        os.utime(mark, (old, old))
        code, got, _ = self.run_gig("ready", "--root", self.lead)
        self.assertEqual((code, got["terminal"]), (0, "orca"), got)

    def test_a_successful_answer_with_an_error_word_keeps_orca(self):
        # 종료 0 인 답에 runtime_timeout 같은 글이 실려 와도 멎은 것이 아니다
        self.mode("screen")
        code, got, _ = self.run_gig("ready", "--root", self.lead)
        self.assertEqual((code, got["terminal"], got["prepared"]), (0, "orca", "present"), got)
        self.assertFalse(os.path.exists(os.path.join(self.pty, "down.orca")))

    def test_detached_goes_back_to_orca_when_it_is_alive(self):
        self.make()
        code, got, _ = self.launch(extra=("--terminal", "detached"))
        self.assertEqual(code, 0, got)
        self.assertEqual((got["terminal"], got["handle"]), ("orca", "term-fake"))
        self.assertEqual(os.listdir(self.pty) if os.path.isdir(self.pty) else [], [])

    def test_close_on_hung_orca_is_a_notice_not_a_hang(self):
        self.mode("hang")
        began = time.time()
        code, got, _ = self.run_gig("close", "--terminal", "orca", "--handle", "term-fake", "--tty", "/dev/no-such-tty")
        self.assertEqual(code, 0, got)
        self.assertLess(time.time() - began, 10)
        self.assertFalse(got["closed"])
        self.assertIn("응답하지 않아", got["notices"][0])
        self.assertEqual(self.orca_calls(), ["status --json"])  # 닫기 명령은 부르지 않았다


def wait_until(check, seconds=20.0):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return True
        time.sleep(0.05)
    return False


class TuningTest(unittest.TestCase):
    """조절 값(.env.example·.env.production·.env.test) — 열쇠가 셋 다 같고, 코드가 읽는 열쇠와 맞고,
    운영 값이 정한 값(옮기기 전 코드 상수, 새 값은 정한 날의 값)과 같고, 시험 값이 더 길지 않다."""
    PRODUCTION = {"CODING_TOOLS_GIG_LOGIN_CHECK_SECONDS": 6.0,  # 코드 상수 LOGIN_CHECK 에서 옮김
                  "CODING_TOOLS_GIG_OPEN_RETRY_SECONDS": 30.0,  # 5초에서 늘림(다른 기기에서 잇단 셋째 긱이 5초 안에 못 열림)
                  "CODING_TOOLS_GIG_OPEN_RETRY_STEP_SECONDS": 1.0,  # 새로 정함
                  "CODING_TOOLS_GIG_POLL_SECONDS": 0.5, "CODING_TOOLS_GIG_TOKEN_STEP_SECONDS": 0.2,
                  # 터미널이 멎어도 돌게(Orca 없이) — 터미널 명령 한계·살았나 묻는 한계·멎음 표지를 믿는 동안
                  "CODING_TOOLS_GIG_TERMINAL_SECONDS": 30.0, "CODING_TOOLS_GIG_ALIVE_SECONDS": 5.0,
                  "CODING_TOOLS_GIG_DOWN_SECONDS": 120.0}  # 코드 상수에서 옮김

    def files(self):
        # 플러그인 한 벌 .env.* 에서 이 패키지 몫(열쇠 앞머리 CODING_TOOLS_GIG_)만
        return dict((name, dict((k, v) for k, v in tuning.parse(os.path.join(SRC, name)).items() if k.startswith("CODING_TOOLS_GIG_")))
                    for name in (".env.example", ".env.production", ".env.test"))

    def test_three_files_have_the_same_keys(self):
        files = self.files()
        for name, values in files.items():
            self.assertEqual(sorted(values), sorted(files[".env.example"]), name)

    def test_code_reads_exactly_the_example_keys(self):
        used = set()
        for sub in ("libs", "commands"):
            folder = os.path.join(PACKAGE_DIR, sub)
            for name in os.listdir(folder):
                if name.endswith(".py"):
                    with open(os.path.join(folder, name), encoding="utf-8") as f:
                        used |= set(re.findall(r"[\"'](CODING_TOOLS_GIG_[A-Z0-9_]*_SECONDS)[\"']", f.read()))
        self.assertEqual(sorted(used), sorted(self.files()[".env.example"]))

    def test_production_values(self):
        production = self.files()[".env.production"]
        self.assertEqual(dict((k, float(v)) for k, v in production.items()), self.PRODUCTION)
        self.assertEqual(self.files()[".env.example"], production)

    def test_test_values_are_positive_and_not_longer(self):
        for key, value in self.files()[".env.test"].items():
            self.assertTrue(0 < float(value) <= self.PRODUCTION[key], key)


class SourceTest(unittest.TestCase):
    def sources(self):
        for base, dirs, files in os.walk(PACKAGE_DIR):
            dirs[:] = [d for d in dirs if d not in ("tests", "__pycache__")]
            for name in files:
                if name.endswith((".py", ".json")):
                    with open(os.path.join(base, name), encoding="utf-8") as f:
                        yield name, f.read()

    def test_no_typing_into_tabs(self):
        for name, text in self.sources():
            self.assertNotIn("send-keys", text, name)
            self.assertNotRegex(text, r"\"terminal\",\s*\"send\"", name)
            self.assertNotRegex(text, r"terminal send", name)
        with open(os.path.join(SRC, "presets", "terminals.json")) as f:
            for preset in json.load(f)["presets"].values():
                self.assertEqual(sorted(k for k in preset if k not in ("retry", "alive", "back", "notice")),
                                 ["close", "gone", "handle", "open", "prepare", "read", "tool", "tty"])
                self.assertTrue(preset["read"][:3] == ["orca", "terminal", "read"] or preset["read"][1] == "capture-pane"
                                or preset["read"] == ["python3", "{ptyhost}", "read", "{handle}"], preset["read"])  # 읽기만

    def test_no_kill_or_force(self):
        for name, text in self.sources():
            self.assertNotRegex(text, r"signal\.SIGKILL|kill -9|-KILL", name)
            self.assertNotIn('"--force"', text, name)
            self.assertNotIn('"-D"', text, name)

    def test_alone(self):
        for name, text in self.sources():
            for other in SIBLINGS + ("agents", "tasks", "place"):
                self.assertIsNone(re.search(r"^\s*(from|import)\s+%s\b" % re.escape(other), text, re.M), name)
                self.assertNotRegex(text, r"['\"/]%s/" % re.escape(other), name)

    def test_no_skill_readme(self):
        self.assertFalse(os.path.exists(os.path.join(PACKAGE_DIR, "SKILL.md")))
        with open(os.path.join(PACKAGE_DIR, "README.md"), encoding="utf-8") as f:
            self.assertTrue(f.readline().startswith("이 패키지는"))


if __name__ == "__main__":
    unittest.main()
