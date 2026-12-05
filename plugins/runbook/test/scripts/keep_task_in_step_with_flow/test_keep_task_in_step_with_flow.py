"""케이스 'task 를 흐름에 맞춘다' — after(PostToolUse, Bash: 흐름 명령 직후 알림)·stop(Stop: 턴 끝에 어긋나면 막기).

tasks 는 실제 입구(이 모음의 plugins/tasks)를 임시 git 저장소에서 부르고, tools 는 가짜(coding_job/main.py — 부른 인자를 원자적으로
기록, whoami 는 환경 FAKE_GIG, state 는 환경 FAKE_STATES(흐름 → 상태 JSON)로 답한다 — 흐름 상태 답은 시험이 정한다)로 둔다.
이웃 플러그인은 환경 변수 TASKS_ROOT·CODING_TOOLS_ROOT 로 가리킨다.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
SRC = os.path.join(PLUGIN_DIR, "src")
SCRIPTS = os.path.join(SRC, "scripts")
PACKAGE_DIR = os.path.join(SCRIPTS, os.path.basename(os.path.dirname(os.path.abspath(__file__))))
ENTRY = os.path.join(PACKAGE_DIR, "main.py")
COLLECTION = os.path.dirname(PLUGIN_DIR)
TASKS = os.path.join(COLLECTION, "tasks")
TASK_ENTRY = os.path.join(TASKS, "src", "scripts", "task", "main.py")
CJ = "/opt/studio/plugins/coding-tools/src/scripts/coding_job/main.py"

GIT_ENV = {
    "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
}

GOOD = """# 환불 API

- 요청: 사용자
- 출발: 대화

## 문제

환불이 안 된다.

## 요구

- R1. 환불한다.

## 범위

API 만.

## 수용 기준

환불 요청이 통과한다.
"""

FAKE_CODING_JOB = r'''#!/usr/bin/env python3
import json, os, sys
log = os.environ["FAKE_CJ_LOG"]
calls = []
if os.path.exists(log):
    with open(log) as f:
        calls = json.load(f)
calls.append({"argv": sys.argv[1:], "cwd": os.path.realpath(os.getcwd())})
tmp = log + ".tmp"
with open(tmp, "w") as f:
    json.dump(calls, f)
os.replace(tmp, log)
if sys.argv[1:2] == ["whoami"]:
    print(json.dumps({"gig": os.environ.get("FAKE_GIG") == "1"}))
    sys.exit(0)
if sys.argv[1:2] == ["state"]:
    if os.environ.get("FAKE_STATE_EXIT"):
        sys.stderr.write("coding-job: 가짜 멈춤\n")
        sys.exit(2)
    args, lead = sys.argv[2:], None
    if "--lead" in args:
        lead = args[args.index("--lead") + 1]
        del args[args.index("--lead"):args.index("--lead") + 2]
    states = json.loads(os.environ.get("FAKE_STATES") or "{}")
    print(json.dumps({"lead": lead, "flows": [{"flow": n, "state": states.get(n, "none")} for n in args]}))
    sys.exit(0)
print(json.dumps({"flow": sys.argv[2:3], "notices": []}))
'''

# 시계를 돌린 파이썬 — PYTHONPATH 로 넣으면 그 프로세스와 자식(같은 환경)의 datetime.now 가 FAKE_CLOCK_SHIFT_SECONDS 만큼 옮겨진다
CLOCK = r'''import datetime, os
_shift = os.environ.get("FAKE_CLOCK_SHIFT_SECONDS")
if _shift:
    _real = datetime.datetime

    class _Shifted(_real):
        @classmethod
        def now(cls, tz=None):
            return _real.now(tz) + datetime.timedelta(seconds=float(_shift))

    datetime.datetime = _Shifted
'''


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        top = os.path.realpath(self.tmp.name)
        self.top = top
        self.genv = dict(os.environ, **GIT_ENV)
        self.root = os.path.join(top, "repo")
        os.makedirs(self.root)
        self.git(self.root, "init", "-q", "-b", "main")
        self.git(self.root, "commit", "-q", "--allow-empty", "-m", "first")
        self.wt = os.path.join(top, "repo-w1")
        self.git(self.root, "worktree", "add", "-q", "-b", "w1", self.wt, "main")
        tools = os.path.join(top, "fake-tools")
        cj = os.path.join(tools, "src", "scripts", "coding_job")
        os.makedirs(cj)
        with open(os.path.join(cj, "main.py"), "w") as f:
            f.write(FAKE_CODING_JOB)
        self.log = os.path.join(top, "cj-calls.json")
        self.env = dict(self.genv, TASKS_ROOT=TASKS, CODING_TOOLS_ROOT=tools, FAKE_CJ_LOG=self.log)
        for key in ("STUDIO_AGENT", "CLAUDE_PROJECT_DIR", "FAKE_GIG", "FAKE_STATES", "FAKE_STATE_EXIT"):
            self.env.pop(key, None)
        self.req = self.write(os.path.join(top, "in", "req.md"), GOOD)
        self.clock = os.path.dirname(self.write(os.path.join(top, "clock", "sitecustomize.py"), CLOCK))

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, where, *args):
        done = subprocess.run(["git", "-C", where] + list(args), env=self.genv, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.strip()

    def write(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def run_entry(self, *args, stdin="", env=None):
        return subprocess.run([sys.executable, ENTRY] + list(args), cwd=self.wt, env=env or self.env,
                              input=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)

    def task(self, *args, **kw):
        done = subprocess.run([sys.executable, TASK_ENTRY] + list(args), cwd=self.wt, env=kw.get("env") or self.genv,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def made(self, name="refund-api", state="open", days_ago=0):
        """task 하나를 그 상태로 — 요구사항을 채워 두고(open→active 관문) 받는 길로 옮긴다. days_ago 면 마지막 옮김(done 이 된 때)을
        그만큼 앞 시계로 — 기록을 고치지 않고 tasks 입구를 시계를 돌린 파이썬(sitecustomize)으로 부른다."""
        got = self.task("open", name)
        number = str(got["number"])
        self.task("requirements", number, "--from", self.req)
        steps = {"open": [], "active": ["active"], "hold": ["active", "hold"], "done": ["active", "done"]}[state]
        for i, step in enumerate(steps):
            env = None
            if days_ago and i == len(steps) - 1:
                env = dict(self.genv, PYTHONPATH=self.clock, FAKE_CLOCK_SHIFT_SECONDS=str(-days_ago * 86400))
            self.task("move", number, step, env=env)
        return number

    def states(self, **flows):
        self.env["FAKE_STATES"] = json.dumps(flows)

    def calls(self, command):
        if not os.path.exists(self.log):
            return []
        with open(self.log) as f:
            return [c for c in json.load(f) if c["argv"][:1] == [command]]


class AfterTest(Case):
    """PostToolUse(Bash) — 흐름 명령(open·pause·resume·merge·abandon)이 든 명령 직후, 같은 이름 task 가 흐름에 맞지 않으면 알린다."""

    def after(self, command, response=None, env=None):
        payload = {"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_input": {"command": command},
                   "tool_response": response or {"stdout": "{}", "stderr": "", "interrupted": False, "isImage": False},
                   "cwd": self.wt}
        done = self.run_entry("after", stdin=json.dumps(payload), env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        text = None
        if done.stdout.strip():
            out = json.loads(done.stdout)["hookSpecificOutput"]
            self.assertEqual(out["hookEventName"], "PostToolUse")
            text = out["additionalContext"]
        return text, done.stderr

    def test_each_flow_command_tells_where_to_move(self):
        cases = [("open", "open", "open", "active"), ("pause", "active", "paused", "hold"),
                 ("resume", "hold", "open", "active"), ("merge", "active", "merged", "done"),
                 ("abandon", "hold", "abandoned", "done")]
        for command, before, flow_state, want in cases:
            with self.subTest(command=command):
                number = self.made("t-%s" % command, before)
                flow = "%s-t-%s" % (number, command)
                self.states(**{flow: flow_state})
                extra = ' "까닭"' if command == "abandon" else ""
                text, _ = self.after("python3 %s %s %s%s --lead w1" % (CJ, command, flow, extra))
                self.assertIsNotNone(text, command)
                self.assertIn("task w1/%s" % flow, text)
                self.assertIn("%s 로 옮긴다" % want, text)
                self.assertIn('main.py" move %s %s --agent w1`' % (number, want), text)
                self.assertIn(TASK_ENTRY, text)

    def test_already_in_step_is_quiet(self):
        self.made("refund-api", "active")
        self.states(**{"1-refund-api": "open"})
        self.assertEqual(self.after("python3 %s open 1-refund-api --requirements r.md --lead w1" % CJ), (None, ""))

    def test_failed_command_is_quiet(self):
        self.made("refund-api", "open")
        # 앞 명령이 실패해 흐름이 그대로(연 적 없음) — '; echo' 로 묶여 종료 0 이어도 흐름 상태로 가린다
        self.assertEqual(self.after("python3 %s open 1-refund-api --requirements r.md; echo x" % CJ)[0], None)
        self.states(**{"1-refund-api": "open"})
        text, _ = self.after("python3 %s open 1-refund-api" % CJ,
                             response={"stdout": "", "stderr": "", "interrupted": True, "isImage": False})
        self.assertIsNone(text)  # 끊긴 명령 — 묻지도 않는다
        self.assertEqual(len(self.calls("state")), 1)

    def test_no_same_name_task_is_quiet(self):
        self.made("refund-api", "open")
        self.states(**{"2-other": "paused", "refund-api": "paused"})
        self.assertEqual(self.after("python3 %s pause 2-other" % CJ)[0], None)
        self.assertEqual(self.after("python3 %s pause refund-api" % CJ)[0], None)

    def test_other_commands_pass_without_asking(self):
        self.made("refund-api", "open")
        for command in ("ls", "python3 %s status 1-refund-api" % CJ, "echo merge", "git merge x"):
            with self.subTest(command=command):
                self.assertEqual(self.after(command), (None, ""))
        self.assertEqual(self.calls("state"), [])

    def test_lead_from_session_and_chain(self):
        self.made("refund-api", "active")
        self.states(**{"1-refund-api": "merged"})
        env = dict(self.env, STUDIO_AGENT="w1")
        text, _ = self.after("cd %s && python3 %s check 1-refund-api && python3 %s merge 1-refund-api" % (self.wt, CJ, CJ),
                             env=env)
        self.assertIn("done 로 옮긴다", text)
        self.assertEqual(self.calls("state")[0]["argv"], ["state", "1-refund-api", "--lead", "w1"])

    def test_resumed_flow_of_done_task_tells_to_close_flow(self):
        self.made("refund-api", "done")
        self.states(**{"1-refund-api": "open"})
        text, _ = self.after("python3 %s resume 1-refund-api --lead w1" % CJ)
        self.assertIn("task w1/1-refund-api 은 done 인데 같은 이름 흐름이 아직 열림(open)이다", text)
        self.assertIn('main.py" merge 1-refund-api --lead w1`', text)
        self.assertNotIn("move 1", text)

    def test_missing_neighbours_pass_with_one_line(self):
        env = dict(self.env, CODING_TOOLS_ROOT=os.path.join(self.top, "nowhere"))
        text, err = self.after("python3 %s merge 1-refund-api" % CJ, env=env)
        self.assertIsNone(text)
        self.assertEqual(len(err.strip().splitlines()), 1)


class StopTest(Case):
    """Stop — 이 리드의 끝나지 않은 task 마다 같은 이름 흐름의 상태를 묻고, 어긋나면 막고 옮길 명령을 준다."""

    def stop(self, env=None, active=False, transcript=None):
        payload = {"hook_event_name": "Stop", "stop_hook_active": active, "cwd": self.wt}
        if transcript is not None:
            payload["transcript_path"] = self.write(os.path.join(self.top, "t.jsonl"), transcript)
        return self.run_entry("stop", stdin=json.dumps(payload), env=env or dict(self.env, STUDIO_AGENT="w1"))

    def test_out_of_step_blocks_with_commands(self):
        self.made("refund-api", "open")
        self.made("b", "active")
        self.states(**{"1-refund-api": "open", "2-b": "paused"})
        done = self.stop()
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("task w1/1-refund-api", done.stderr)
        self.assertIn('main.py" move 1 active --agent w1`', done.stderr)
        self.assertIn('main.py" move 2 hold --agent w1`', done.stderr)
        self.assertEqual(len(self.calls("state")), 1)  # 한 번에 묻는다
        self.assertEqual(self.calls("state")[0]["argv"], ["state", "1-refund-api", "2-b", "--lead", "w1"])

    def test_open_task_of_closed_flow_needs_two_moves(self):
        self.made("refund-api", "open")
        self.states(**{"1-refund-api": "abandoned"})
        done = self.stop()
        self.assertEqual(done.returncode, 2)
        self.assertIn('move 1 active --agent w1` 뒤 `', done.stderr)
        self.assertIn('move 1 done --agent w1`', done.stderr)

    def test_in_step_passes(self):
        self.made("refund-api", "active")
        self.made("b", "hold")
        self.states(**{"1-refund-api": "open", "2-b": "paused"})
        done = self.stop()
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))

    def test_task_without_flow_is_not_looked_at(self):
        self.made("refund-api", "open")
        done = self.stop()  # 그 이름의 흐름을 연 적 없음(none)
        self.assertEqual((done.returncode, done.stderr), (0, ""))

    def test_nothing_unfinished_asks_nothing(self):
        self.made("refund-api", "done", days_ago=8)  # 문턱(7일) 밖에 끝난 것 — 보지 않는다
        self.task("open", "환불")  # 흐름 이름 규칙 밖 — 흐름이 있을 수 없다
        self.states(**{"1-refund-api": "open"})
        done = self.stop()
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(self.calls("state"), [])
        # 끝나지 않은 task(환불)가 있어 긱 판정은 한 번 — 긱 판정이 task show 보다 먼저다(묶음이 있을 수 있어 show 전에는 짝을 모른다)
        self.assertEqual(len(self.calls("whoami")), 1)

    def test_no_watched_task_asks_nothing(self):
        self.made("refund-api", "done", days_ago=8)
        self.states(**{"1-refund-api": "open"})
        done = self.stop()
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual((self.calls("state"), self.calls("whoami")), ([], []))

    def test_done_task_with_open_or_paused_flow_blocks_to_close_flow(self):
        for flow_state, word in (("open", "열림"), ("paused", "멈춤")):
            with self.subTest(flow_state=flow_state):
                number = self.made("r-%s" % flow_state, "done")
                flow = "%s-r-%s" % (number, flow_state)
                self.states(**{flow: flow_state})
                done = self.stop()
                self.assertEqual(done.returncode, 2, done.stderr)
                self.assertIn("task w1/%s 은 done 인데 같은 이름 흐름이 아직 %s(%s)이다" % (flow, word, flow_state), done.stderr)
                self.assertIn('main.py" merge %s --lead w1`' % flow, done.stderr)
                self.assertIn('main.py" abandon %s "<까닭>" --lead w1`' % flow, done.stderr)
                self.assertIn("done 은 되돌리지 않는다", done.stderr)
                self.assertNotIn("move %s" % number, done.stderr)
                self.assertIn("(맞출 것: w1/%s done<%s)" % (flow, flow_state), done.stderr)

    def test_done_task_with_closed_or_no_flow_passes(self):
        for flow_state in ("merged", "abandoned", "none"):
            with self.subTest(flow_state=flow_state):
                number = self.made("c-%s" % flow_state, "done")
                self.states(**{"%s-c-%s" % (number, flow_state): flow_state})
                done = self.stop()
                self.assertEqual((done.returncode, done.stderr), (0, ""))

    def test_recent_done_asked_with_unfinished_at_once(self):
        self.made("old", "done", days_ago=8)
        self.made("going", "active")
        self.made("recent", "done")
        self.states(**{"1-old": "open", "2-going": "open", "3-recent": "merged"})
        done = self.stop()
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual([c["argv"] for c in self.calls("state")], [["state", "2-going", "3-recent", "--lead", "w1"]])

    def test_gig_passes(self):
        self.made("refund-api", "open")
        self.states(**{"1-refund-api": "open"})
        done = self.stop(env=dict(self.env, STUDIO_AGENT="w1", FAKE_GIG="1"))
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(self.calls("state"), [])

    def test_missing_neighbours_pass_with_one_line(self):
        for key in ("TASKS_ROOT", "CODING_TOOLS_ROOT"):
            with self.subTest(key=key):
                done = self.stop(env=dict(self.env, STUDIO_AGENT="w1", **{key: os.path.join(self.top, "nowhere")}))
                self.assertEqual(done.returncode, 0)
                self.assertEqual(len(done.stderr.strip().splitlines()), 1)

    def test_tools_answer_failure_passes_with_one_line(self):
        self.made("refund-api", "open")
        done = self.stop(env=dict(self.env, STUDIO_AGENT="w1", FAKE_STATE_EXIT="1"))
        self.assertEqual(done.returncode, 0)
        self.assertIn("가짜 멈춤", done.stderr)

    def test_second_block_for_same_reason_passes(self):
        self.made("refund-api", "open")
        self.states(**{"1-refund-api": "open"})
        first = self.stop()
        self.assertEqual(first.returncode, 2)
        # 대화 기록에 남은 막은 글(Stop hook feedback — JSON 글로 감싸여 남는다)
        line = json.dumps({"type": "user", "message": {"content": "Stop hook feedback:\n[x]: " + first.stderr}},
                          ensure_ascii=False)
        again = self.stop(active=True, transcript="{}\n" + line + "\n")
        self.assertEqual(again.returncode, 0)
        self.assertEqual(len(again.stderr.strip().splitlines()), 1)
        self.assertIn("두 번째", again.stderr)
        # 훅 때문에 이어 도는 중이어도 다른 까닭(기록에 없음)이면 막는다 — 다른 훅의 이어 돌기에 묻히지 않게
        self.assertEqual(self.stop(active=True, transcript="{}\n").returncode, 2)
        # 기록을 못 읽으면 이어 도는 중에는 지나간다(끝없이 막지 않는다)
        self.assertEqual(self.stop(active=True).returncode, 0)


BIND = "runbook 흐름 묶음 — %s"
UNBIND = "runbook 흐름 묶음 풀림 — %s"


class BoundTest(Case):
    """묶인 흐름(runbook bind — task 이력의 한 줄)은 이름 짝과 똑같이 본다. 묶음이 있으면 이름 짝 대신 그 흐름이 짝이다."""

    def stop(self):
        payload = {"hook_event_name": "Stop", "stop_hook_active": False, "cwd": self.wt}
        return self.run_entry("stop", stdin=json.dumps(payload), env=dict(self.env, STUDIO_AGENT="w1"))

    def after(self, command):
        payload = {"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_input": {"command": command},
                   "tool_response": {"stdout": "{}", "stderr": "", "interrupted": False, "isImage": False},
                   "cwd": self.wt}
        done = self.run_entry("after", stdin=json.dumps(payload))
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"] if done.stdout.strip() else None

    def test_stop_sees_bound_flow_of_name_outside_rule(self):
        number = self.made("환불", "active")  # 이름 규칙 밖 — 묶음이 없으면 흐름이 있을 수 없다
        self.task("note", number, BIND % "refund-old")
        self.states(**{"refund-old": "merged"})
        done = self.stop()
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("task w1/1-환불 을 done 로 옮긴다(지금 active, 묶인 흐름 refund-old 은 merged)", done.stderr)
        self.assertIn('main.py" move 1 done --agent w1`', done.stderr)
        self.assertIn("(맞출 것: w1/refund-old active>done)", done.stderr)
        self.assertEqual([c["argv"] for c in self.calls("state")], [["state", "refund-old", "--lead", "w1"]])

    def test_bound_flow_replaces_name_pair(self):
        self.made("refund-api", "hold")
        self.task("note", "1", BIND % "refund-old")
        self.states(**{"refund-old": "paused", "1-refund-api": "open"})
        done = self.stop()
        self.assertEqual((done.returncode, done.stderr), (0, ""))  # 이름 짝(열림)은 보지 않는다
        self.assertEqual([c["argv"] for c in self.calls("state")], [["state", "refund-old", "--lead", "w1"]])

    def test_unbound_goes_back_to_name_pair(self):
        self.made("환불", "active")
        self.task("note", "1", BIND % "refund-old")
        self.task("note", "1", UNBIND % "refund-old")
        self.states(**{"refund-old": "merged"})
        done = self.stop()
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(self.calls("state"), [])

    def test_done_task_with_open_bound_flow_tells_to_close_it(self):
        self.made("환불", "done")
        self.task("note", "1", BIND % "refund-old")
        self.states(**{"refund-old": "open"})
        done = self.stop()
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn('main.py" merge refund-old --lead w1`', done.stderr)

    def test_hand_written_bind_outside_rule_is_skipped_and_the_rest_kept_in_step(self):
        # 손으로 쓴 묶음 줄(task note — bind 의 거절을 건너뜀)의 이름이 흐름 이름 규칙 밖이면 그 task 만 빼고(한 줄 알림) 나머지는
        # 맞춘다 — 그 이름을 coding-job state 에 넘기면 tools 가 멈춰 이 리드의 모든 task 맞춤이 통째로 지나갔다
        self.made("refund-api", "open")
        self.made("b", "active")
        self.task("note", "2", BIND % "환불-old")
        self.states(**{"1-refund-api": "open", "환불-old": "merged"})
        done = self.stop()
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn('main.py" move 1 active --agent w1`', done.stderr)
        self.assertIn("환불-old", done.stderr)
        self.assertIn("규칙 밖", done.stderr)
        self.assertNotIn("move 2", done.stderr)
        self.assertEqual([c["argv"] for c in self.calls("state")], [["state", "1-refund-api", "--lead", "w1"]])

    def test_one_task_that_cannot_be_shown_is_skipped_and_the_rest_kept_in_step(self):
        # 볼 task 하나의 task show 가 실패해도(이력 파일이 없음 등) 그 task 만 빼고 나머지는 맞춘다
        self.made("refund-api", "open")
        self.made("b", "active")
        folder = self.task("show", "2")["folder"]
        os.remove(os.path.join(folder, "history.md"))
        self.states(**{"1-refund-api": "open", "2-b": "paused"})
        done = self.stop()
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn('main.py" move 1 active --agent w1`', done.stderr)
        self.assertIn("task w1/2", done.stderr)
        self.assertNotIn("move 2", done.stderr)
        self.assertEqual([c["argv"] for c in self.calls("state")], [["state", "1-refund-api", "--lead", "w1"]])

    def test_after_skips_a_task_that_cannot_be_shown_and_keeps_the_rest(self):
        self.made("환불", "active")
        self.made("refund-api", "active")
        os.remove(os.path.join(self.task("show", "1")["folder"], "history.md"))
        self.states(**{"2-refund-api": "merged"})
        text = self.after("python3 %s merge 2-refund-api --lead w1" % CJ)
        self.assertIn('main.py" move 2 done --agent w1`', text)
        self.assertEqual([c["argv"] for c in self.calls("state")], [["state", "2-refund-api", "--lead", "w1"]])

    def test_gig_session_does_not_show_tasks(self):
        # 긱 세션은 턴마다 지나간다 — 긱인지 먼저 묻고, 볼 task 의 task show 는 부르지 않는다(긱도 매 턴 그 값을 냈다)
        self.made("refund-api", "active")
        folder = self.task("show", "1")["folder"]
        os.remove(os.path.join(folder, "history.md"))  # task show 를 부르면 실패해 stderr 에 한 줄이 남는다
        self.states(**{"1-refund-api": "merged"})
        payload = {"hook_event_name": "Stop", "stop_hook_active": False, "cwd": self.wt}
        done = self.run_entry("stop", stdin=json.dumps(payload), env=dict(self.env, STUDIO_AGENT="w1", FAKE_GIG="1"))
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(len(self.calls("whoami")), 1)
        self.assertEqual(self.calls("state"), [])

    def test_after_flow_command_on_bound_flow(self):
        self.made("환불", "active")
        self.made("refund-api", "active")
        self.task("note", "1", BIND % "refund-old")
        self.states(**{"refund-old": "merged", "2-refund-api": "open"})
        text = self.after("python3 %s merge refund-old --lead w1" % CJ)
        self.assertIn("task w1/1-환불 을 done 로 옮긴다", text)
        self.assertIn('main.py" move 1 done --agent w1`', text)
        self.assertNotIn("move 2", text)


class StatelessTest(Case):
    """상태를 두지 않는다 — 돌려도 task 밖에 남는 것이 없다(코드의 쓰기 낱말은 open_flow_from_task 시험이 모든 케이스를 본다)."""

    def test_runs_leave_nothing_behind(self):
        self.made("refund-api", "open")
        self.states(**{"1-refund-api": "open"})

        def snapshot():
            seen = set()
            for base in (PLUGIN_DIR, self.top):
                for dp, dn, fn in os.walk(base):
                    dn[:] = [d for d in dn if d not in ("__pycache__", ".git")]
                    seen |= set(os.path.join(dp, f) for f in fn)
            return seen
        before = snapshot()
        self.run_entry("after", stdin=json.dumps({"tool_name": "Bash", "cwd": self.wt, "tool_response": {},
                                                  "tool_input": {"command": "python3 %s open 1-refund-api" % CJ}}))
        self.run_entry("stop", stdin=json.dumps({"cwd": self.wt, "stop_hook_active": False}),
                       env=dict(self.env, STUDIO_AGENT="w1"))
        made = sorted(os.path.relpath(p, self.top) for p in snapshot() - before)
        self.assertEqual(made, ["cj-calls.json"])


class ShapeTest(unittest.TestCase):
    def test_case_hooks_and_bundle(self):
        with open(os.path.join(PACKAGE_DIR, "hooks.json"), encoding="utf-8") as f:
            mine = json.load(f)["hooks"]
        self.assertEqual(sorted(mine), ["PostToolUse", "Stop"])
        self.assertEqual(mine["PostToolUse"][0]["matcher"], "Bash")
        rel = os.path.relpath(PACKAGE_DIR, PLUGIN_DIR)
        self.assertIn('"${CLAUDE_PLUGIN_ROOT}/%s/main.py" after' % rel, mine["PostToolUse"][0]["hooks"][0]["command"])
        self.assertIn('"${CLAUDE_PLUGIN_ROOT}/%s/main.py" stop' % rel, mine["Stop"][0]["hooks"][0]["command"])
        with open(os.path.join(SRC, "hooks", "hooks.json"), encoding="utf-8") as f:
            bundled = json.load(f)["hooks"]
        for event, entries in mine.items():
            for entry in entries:
                self.assertIn(entry, bundled[event])

    def test_axes_only_by_entry(self):
        for base, dirs, files in os.walk(PACKAGE_DIR):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for name in files:
                if name.endswith(".py"):
                    with open(os.path.join(base, name), encoding="utf-8") as f:
                        text = f.read()
                    self.assertNotRegex(text, r"(?m)^\s*(?:from|import)\s+(task|coding_job|open_flow_from_task)\b")
                    self.assertNotIn("plugins/", text)


class UnknownEntryTest(unittest.TestCase):
    """판을 되돌려 훅 줄이 이 판에 없는 입구를 부르면 — 이 케이스의 입구는 모두 훅이라 종료 0 과 stderr 한 줄(막지 않는다)."""

    def test_unknown_entry_passes(self):
        for argv in (["before"], ["new-hook", "--x"]):
            with self.subTest(argv=argv):
                done = subprocess.run([sys.executable, ENTRY] + argv, input="{}", stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                      universal_newlines=True)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertIn(argv[0], done.stderr)


if __name__ == "__main__":
    unittest.main()
