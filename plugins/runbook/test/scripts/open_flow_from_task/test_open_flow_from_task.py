"""케이스 '코딩 흐름을 task 에서 연다' — open(감싸는 명령)·gate(막는 훅)·brief(세션 시작 안내).

tasks 는 실제 입구(이 모음의 plugins/tasks)를 임시 git 저장소에서 부르고, tools 는 가짜(coding_job/main.py — 부른 인자·자리를
원자적으로 기록, whoami 는 환경 FAKE_GIG 로 답)로 둔다. 이웃 플러그인은 환경 변수 TASKS_ROOT·CODING_TOOLS_ROOT 로 가리킨다.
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
    args, lead = sys.argv[2:], None
    if "--lead" in args:
        lead = args[args.index("--lead") + 1]
        del args[args.index("--lead"):args.index("--lead") + 2]
    states = json.loads(os.environ.get("FAKE_STATES") or "{}")
    print(json.dumps({"lead": lead, "flows": [{"flow": n, "state": states.get(n, "none")} for n in args]}))
    sys.exit(0)
code = int(os.environ.get("FAKE_CJ_EXIT", "0"))
if code:
    sys.stderr.write("coding-job: 가짜 거절\n")
    sys.exit(code)
print(json.dumps({"flow": sys.argv[2], "notices": []}))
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
        for key in ("STUDIO_AGENT", "CLAUDE_PROJECT_DIR", "FAKE_GIG", "FAKE_CJ_EXIT", "FAKE_STATES"):
            self.env.pop(key, None)
        self.req = self.write(os.path.join(top, "in", "req.md"), GOOD)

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

    def run_entry(self, *args, stdin="", cwd=None, env=None):
        return subprocess.run([sys.executable, ENTRY] + list(args), cwd=cwd or self.wt, env=env or self.env,
                              input=stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)

    def task(self, *args, cwd=None):
        done = subprocess.run([sys.executable, TASK_ENTRY] + list(args), cwd=cwd or self.wt, env=self.genv,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def calls(self, command="open"):
        if not os.path.exists(self.log):
            return []
        with open(self.log) as f:
            return [c for c in json.load(f) if c["argv"][:1] == [command]]

    def folder(self, agent, name):
        return os.path.join(self.wt, ".agents", "tasks", agent, name)

    def tasks_of(self, agent="w1"):
        base = os.path.join(self.wt, ".agents", "tasks", agent)
        return sorted(os.listdir(base)) if os.path.isdir(base) else []


class OpenTest(Case):
    def opened(self, *args, env=None):
        done = self.run_entry("open", *args, env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def stopped(self, *args, env=None):
        done = self.run_entry("open", *args, env=env)
        self.assertEqual(done.returncode, 2, done.stdout)
        return done.stderr

    def test_new_task_then_flow(self):
        got = self.opened("--new", "refund-api", "--requirements", self.req)
        folder = self.folder("w1", "1-refund-api")
        self.assertEqual(got["flow"], "1-refund-api")
        self.assertEqual(got["task"]["task"], "w1/1")
        self.assertEqual(got["task"]["state"], "open")  # 관계만 — task 상태를 옮기는 것은 흐름을 연 뒤 에이전트(2번 케이스가 강제)
        self.assertEqual(got["lead"], "w1")
        self.assertEqual(got["coding_job"], {"flow": "1-refund-api", "notices": []})
        with open(os.path.join(folder, "requirements.md"), encoding="utf-8") as f:
            self.assertEqual(f.read(), GOOD)
        self.assertEqual(self.task("show", "1")["state"], "open")
        self.assertFalse(any("active" in n for n in got["notices"]), got["notices"])
        self.assertEqual(self.git(self.wt, "status", "--porcelain"), "")
        call = self.calls()
        self.assertEqual(len(call), 1)
        self.assertEqual(call[0]["argv"], ["open", "1-refund-api", "--requirements",
                                           os.path.join(folder, "requirements.md"), "--lead", "w1"])
        self.assertEqual(call[0]["cwd"], self.wt)

    def test_existing_task_by_number_or_folder_name(self):
        self.task("open", "refund-api")
        self.task("requirements", "1", "--from", self.req)
        got = self.opened("1")
        self.assertEqual(got["flow"], "1-refund-api")
        self.assertEqual(got["task"]["state"], "open")
        self.assertEqual(self.tasks_of(), ["1-refund-api"])
        self.assertEqual(self.calls()[0]["argv"][3], os.path.join(self.folder("w1", "1-refund-api"), "requirements.md"))
        os.remove(self.log)
        self.task("move", "1", "hold")
        got = self.opened("1-refund-api")  # 상태가 무엇이든 그대로 둔다
        self.assertEqual((got["flow"], got["task"]["state"]), ("1-refund-api", "hold"))
        self.assertEqual(self.task("show", "1")["state"], "hold")
        self.assertIn("1-refund-api", self.stopped("1-other"))

    def test_in_place_requirements_without_file(self):
        self.task("open", "refund-api")
        self.write(os.path.join(self.folder("w1", "1-refund-api"), "requirements.md"), GOOD)
        self.assertEqual(self.opened("1")["task"]["state"], "open")
        self.assertEqual(self.git(self.wt, "status", "--porcelain"), "")

    def test_bad_requirements_stops_keeps_task_and_rerun_goes_on(self):
        bad = self.write(os.path.join(self.top, "in", "bad.md"), "# 제목만\n")
        err = self.stopped("--new", "refund-api", "--requirements", bad)
        self.assertIn("요구사항 꼴", err)
        self.assertIn("다시 부르면 이어 간다", err)
        self.assertEqual(self.tasks_of(), ["1-refund-api"])
        self.assertEqual(self.task("show", "1")["state"], "open")
        self.assertEqual(self.calls(), [])
        got = self.opened("--new", "refund-api", "--requirements", self.req)  # 같은 명령을 고친 파일로
        self.assertEqual(got["flow"], "1-refund-api")
        self.assertEqual(self.tasks_of(), ["1-refund-api"])  # 다시 만들지 않았다

    def test_template_requirements_stop_points_to_file(self):
        self.task("open", "refund-api")
        err = self.stopped("1")
        self.assertIn("요구사항 꼴", err)
        self.assertIn(os.path.join(self.folder("w1", "1-refund-api"), "requirements.md"), err)

    def test_name_outside_flow_rule_stops_before_anything(self):
        for name in ("환불", "refund.api", "x" * 70):
            with self.subTest(name=name):
                err = self.stopped("--new", name, "--requirements", self.req)
                self.assertIn("영문·숫자·'-'", err)
        self.assertEqual(self.tasks_of(), [])
        self.assertEqual(self.calls(), [])
        self.task("open", "환불")
        self.assertIn("영문·숫자·'-'", self.stopped("1"))
        self.assertEqual(self.task("show", "1")["state"], "open")

    def test_lead_and_passed_arguments(self):
        env = dict(self.env, STUDIO_AGENT="w1")
        self.opened("--new", "a", "--requirements", self.req, "--terminal", "tmux", "--machine", "machine-b", env=env)
        self.assertEqual(self.calls()[0]["argv"][4:], ["--lead", "w1", "--terminal", "tmux", "--machine", "machine-b"])
        os.remove(self.log)
        self.opened("--new", "b", "--lead", "w1", "--requirements", self.req, "--", "--terminal", "orca")
        self.assertEqual(self.calls()[0]["argv"][1:], ["2-b", "--requirements",
                                                       os.path.join(self.folder("w1", "2-b"), "requirements.md"),
                                                       "--lead", "w1", "--terminal", "orca"])

    def test_session_agent_names_the_task_folder(self):
        env = dict(self.env, STUDIO_AGENT="zed")
        got = self.opened("--new", "a", "--requirements", self.req, env=env)
        self.assertEqual(got["task"]["task"], "zed/1")
        self.assertEqual(self.tasks_of("zed"), ["1-a"])
        self.assertEqual(self.calls()[0]["argv"][4:6], ["--lead", "zed"])

    def test_lead_other_than_session_agent_stops_before_anything(self):
        env = dict(self.env, STUDIO_AGENT="w2")
        self.assertIn("w2", self.stopped("--new", "a", "--lead", "w1", "--requirements", self.req, env=env))
        self.assertEqual(self.tasks_of(), [])

    def test_coding_job_refusal_is_passed_on_and_rerun_reuses_task(self):
        env = dict(self.env, FAKE_CJ_EXIT="2")
        err = self.stopped("--new", "a", "--requirements", self.req, env=env)
        self.assertIn("가짜 거절", err)
        self.assertIn("다시 부르면 이어 간다", err)
        self.assertEqual(self.task("show", "1")["state"], "open")
        self.opened("--new", "a", "--requirements", self.req)
        self.assertEqual(self.tasks_of(), ["1-a"])
        self.assertEqual(len(self.calls()), 2)

    def test_missing_neighbours_stop(self):
        for key in ("TASKS_ROOT", "CODING_TOOLS_ROOT"):
            with self.subTest(key=key):
                env = dict(self.env, **{key: os.path.join(self.top, "nowhere")})
                err = self.stopped("--new", "a", "--requirements", self.req, env=env)
                self.assertIn(key, err)
        self.assertEqual(self.tasks_of(), [])

    def test_usage(self):
        self.stopped()
        self.stopped("1", "--new", "a")


BIND = "runbook 흐름 묶음 — %s"
UNBIND = "runbook 흐름 묶음 풀림 — %s"


class BindTest(Case):
    """bind·unbind — 이름 규칙과 다른, 이미 열린 흐름을 있는 task 에 묶고 푼다(묶음은 task 이력의 한 줄 — task note)."""

    def setUp(self):
        Case.setUp(self)
        self.env["STUDIO_AGENT"] = "w1"
        self.task("open", "환불")  # 1 — 이름 규칙 밖(이름 짝 흐름이 있을 수 없다)
        self.task("open", "refund-api")  # 2
        self.env["FAKE_STATES"] = json.dumps({"refund-old": "open", "pay-old": "paused", "2-refund-api": "none"})

    def run_ok(self, *args):
        done = self.run_entry(*args)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def refused(self, *args, words=()):
        done = self.run_entry(*args)
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertTrue(done.stderr.startswith("runbook: "), done.stderr)
        for word in words:
            self.assertIn(word, done.stderr)
        return done.stderr

    def history(self, number):
        return [line["text"] for line in self.task("show", str(number), "--agent", "w1")["history"]]

    def test_bind_writes_one_history_line_and_answers(self):
        got = self.run_ok("bind", "1", "refund-old")
        self.assertEqual(got["task"], "w1/1")
        self.assertEqual((got["number"], got["name"], got["state"]), (1, "환불", "open"))
        self.assertEqual((got["flow"], got["flow_state"], got["lead"]), ("refund-old", "open", "w1"))
        self.assertTrue(got["commit"])
        self.assertEqual(self.history(1)[-1], BIND % "refund-old")
        self.assertEqual(self.git(self.wt, "status", "--porcelain"), "")
        self.assertIn(["state", "refund-old", "--lead", "w1"], [c["argv"] for c in self.calls("state")])
        self.assertEqual(self.calls("open"), [])  # 흐름은 건드리지 않는다

    def test_bind_by_folder_name_and_lead_flag(self):
        env = dict(self.env)
        env.pop("STUDIO_AGENT")
        done = self.run_entry("bind", "2-refund-api", "pay-old", "--lead", "w1", env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["flow_state"], "paused")
        self.refused("bind", "2-other", "refund-old", words=("2-refund-api",))

    def test_refusals_say_why(self):
        self.refused("bind", "1", "no-such-flow", words=("no-such-flow", "없"))
        self.refused("bind", "9", "refund-old", words=("9",))
        self.refused("bind", "1", "옛흐름", words=("영문·숫자·'-'",))
        self.refused("bind", "1", words=("쓰는 법",))
        # 다른 task 의 이름 짝 흐름
        self.refused("bind", "1", "2-refund-api", words=("w1/2",))
        self.run_ok("bind", "1", "refund-old")
        # 이미 다른 task 에 묶인 흐름
        self.refused("bind", "2", "refund-old", words=("w1/1",))
        # 이미 다른 흐름에 묶인 task — 먼저 푼다
        self.refused("bind", "1", "pay-old", words=("refund-old", "unbind"))
        self.assertEqual(self.history(1)[-1], BIND % "refund-old")
        self.assertEqual(self.history(2)[-1], "열림 — refund-api")

    def test_task_with_its_own_flow_is_refused(self):
        self.env["FAKE_STATES"] = json.dumps({"refund-old": "open", "2-refund-api": "open"})
        self.refused("bind", "2", "refund-old", words=("2-refund-api", "open"))

    def test_done_task_is_refused(self):
        self.task("requirements", "2", "--from", self.req)
        self.task("move", "2", "active")
        self.task("move", "2", "done")
        self.refused("bind", "2", "refund-old", words=("done",))

    def test_unbind_then_bind_again(self):
        self.run_ok("bind", "1", "refund-old")
        got = self.run_ok("unbind", "1")
        self.assertEqual((got["task"], got["flow"], got["lead"]), ("w1/1", "refund-old", "w1"))
        self.assertEqual(self.history(1)[-1], UNBIND % "refund-old")
        self.refused("unbind", "1", words=("묶인 흐름이 없",))
        self.run_ok("bind", "2", "refund-old")  # 풀린 흐름은 다른 task 에 묶을 수 있다
        self.assertEqual(self.git(self.wt, "status", "--porcelain"), "")

    def test_open_refuses_bound_task(self):
        self.task("requirements", "2", "--from", self.req)
        self.run_ok("bind", "2", "refund-old")
        err = self.refused("open", "2", words=("refund-old",))
        self.assertIn("unbind", err)
        self.assertEqual(self.calls("open"), [])


class GateTest(Case):
    CJ ="/opt/studio/plugins/coding-tools/src/scripts/coding_job/main.py"

    def setUp(self):
        Case.setUp(self)
        self.task("open", "refund-api")
        self.task("requirements", "1", "--from", self.req)
        self.task("open", "empty")  # 틀 그대로 — 꼴 미달
        self.rel = os.path.join(".agents", "tasks", "w1", "1-refund-api", "requirements.md")
        self.env["STUDIO_AGENT"] = "w1"

    def gate(self, command, cwd=None, env=None, tool="Bash"):
        payload = {"tool_name": tool, "tool_input": {"command": command}, "cwd": cwd or self.wt,
                   "hook_event_name": "PreToolUse"}
        done = self.run_entry("gate", stdin=json.dumps(payload), env=env)
        return done.returncode, done.stderr

    def passes(self, command, **kw):
        code, err = self.gate(command, **kw)
        self.assertEqual(code, 0, err)
        return err

    def blocks(self, command, *words, **kw):
        code, err = self.gate(command, **kw)
        self.assertEqual(code, 2, command)
        for word in words:
            self.assertIn(word, err)
        self.assertIn("main.py\" open", err)  # 감싸는 명령을 알려 준다
        return err

    def test_other_commands_pass(self):
        for command in ("ls -la", "git status", "python3 /x/review/main.py open 1-a --requirements /tmp/r.md",
                        "echo open", "python3 %s status 1-refund-api" % self.CJ, "cat coding_job/main.py",
                        "grep -n open %s" % self.CJ):
            with self.subTest(command=command):
                self.passes(command)
        self.passes("ls", tool="Write")

    def test_task_requirements_and_same_name_pass(self):
        self.passes("python3 %s open 1-refund-api --requirements %s" % (self.CJ, self.rel))
        self.passes("python3 '%s' open 1-refund-api --requirements=%s --terminal tmux"
                    % (self.CJ, os.path.join(self.wt, self.rel)))
        self.passes("python3 %s open 1-refund-api --lead w1 --requirements %s" % (self.CJ, self.rel),
                    env=dict(self.env, STUDIO_AGENT=""))
        self.passes("cd %s && python3 %s open 1-refund-api --requirements %s" % (self.wt, self.CJ, self.rel), cwd=self.top)

    def test_temporary_requirements_blocked(self):
        err = self.blocks("python3 %s open refund --requirements %s" % (self.CJ, self.req), "task")
        self.assertIn("coding-job open <번호>-<이름> --requirements", err)

    def test_other_flow_name_blocked_with_right_name(self):
        err = self.blocks("python3 %s open refund-api --requirements %s" % (self.CJ, self.rel), "1-refund-api")
        self.assertIn("--requirements %s" % os.path.join(self.wt, self.rel), err)

    def test_other_agents_task_blocked(self):
        self.blocks("python3 %s open 1-refund-api --requirements %s" % (self.CJ, self.rel), "w2",
                    env=dict(self.env, STUDIO_AGENT="w2"))
        self.blocks("python3 %s open 1-refund-api --lead w2 --requirements %s" % (self.CJ, self.rel), "w2")

    def test_requirements_form_blocked(self):
        rel = os.path.join(".agents", "tasks", "w1", "2-empty", "requirements.md")
        self.blocks("python3 %s open 2-empty --requirements %s" % (self.CJ, rel), "꼴")

    def test_bound_task_blocked(self):
        self.task("note", "1", BIND % "refund-old")
        self.blocks("python3 %s open 1-refund-api --requirements %s" % (self.CJ, self.rel), "refund-old", "unbind")
        self.task("note", "1", UNBIND % "refund-old")
        self.passes("python3 %s open 1-refund-api --requirements %s" % (self.CJ, self.rel))

    def test_unresolvable_blocked(self):
        for command in ('python3 %s open 1-refund-api --requirements "$REQ"' % self.CJ,
                        "python3 %s open 1-refund-api --requirements $(pwd)/%s" % (self.CJ, self.rel),
                        "python3 %s open 1-refund-api" % self.CJ,
                        "python3 %s open 1-refund-api --requirements 'unclosed" % self.CJ):
            with self.subTest(command=command):
                self.blocks(command, "풀 수 없")

    def test_hidden_in_chain_or_wrapper_blocked(self):
        self.blocks("ls && echo hi; python3 %s open x --requirements %s" % (self.CJ, self.req))
        self.blocks("git status || python3 %s open x --requirements %s > /dev/null 2>&1" % (self.CJ, self.req))
        self.blocks("sh -c 'python3 %s open x --requirements %s'" % (self.CJ, self.req))

    def test_wrapping_command_itself_passes(self):
        self.passes('python3 "%s" open 1 --requirements /tmp/r.md' % ENTRY)
        self.passes('python3 "%s" open --new refund --requirements /tmp/r.md' % ENTRY)

    def test_missing_neighbours_pass_quietly(self):
        env = dict(self.env, TASKS_ROOT=os.path.join(self.top, "nowhere"))
        err = self.passes("python3 %s open x --requirements /tmp/r.md" % self.CJ, env=env)
        self.assertEqual(len(err.strip().splitlines()), 1)


class BriefTest(Case):
    def brief(self, source, env=None):
        payload = {"hook_event_name": "SessionStart", "source": source, "cwd": self.wt}
        done = self.run_entry("brief", stdin=json.dumps(payload), env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"] if done.stdout.strip() else None

    def test_sources_get_short_text(self):
        for source in ("startup", "resume", "compact", "clear"):
            with self.subTest(source=source):
                text = self.brief(source)
                self.assertIn("task", text)
                self.assertIn("main.py\" open", text)
                self.assertIn("runbook:open-flow-from-task", text)
                self.assertLessEqual(len(text.splitlines()), 4)
                self.assertLessEqual(len(text.replace(ENTRY, "")), 400)  # 입구 경로(기기마다 길이가 다르다)를 뺀 글

    def test_other_source_and_gig_get_nothing(self):
        self.assertIsNone(self.brief("fork"))
        self.assertIsNone(self.brief("startup", env=dict(self.env, FAKE_GIG="1")))

    def test_no_tools_still_briefs(self):
        env = dict(self.env, CODING_TOOLS_ROOT=os.path.join(self.top, "nowhere"))
        self.assertIsNotNone(self.brief("startup", env=env))


class StatelessTest(Case):
    """상태를 두지 않는다 — 코드에 파일 쓰기가 없고, 돌려도 task·흐름 밖에 남는 것이 없다."""

    def test_no_writes_in_code(self):
        for base, dirs, files in os.walk(SCRIPTS):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for name in files:
                if name.endswith(".py"):
                    with open(os.path.join(base, name), encoding="utf-8") as f:
                        text = f.read()
                    for word in ('"w"', "'w'", '"a"', "makedirs", "mkdir", "os.replace", "json.dump(", "shutil",
                                 "tempfile", "CLAUDE_PLUGIN_DATA"):
                        self.assertNotIn(word, text, os.path.join(base, name))

    def test_runs_leave_nothing_behind(self):
        def snapshot():
            seen = set()
            for base in (PLUGIN_DIR, self.top):
                for dp, dn, fn in os.walk(base):
                    dn[:] = [d for d in dn if d not in ("__pycache__", ".git")]
                    seen |= set(os.path.join(dp, f) for f in fn)
            return seen
        before = snapshot()
        self.run_entry("open", "--new", "a", "--requirements", self.req)
        self.run_entry("gate", stdin=json.dumps({"tool_name": "Bash", "cwd": self.wt,
                                                  "tool_input": {"command": "python3 /t/coding_job/main.py open x"}}))
        self.run_entry("brief", stdin=json.dumps({"source": "startup", "cwd": self.wt}))
        made = sorted(os.path.relpath(p, self.top) for p in snapshot() - before)
        self.assertEqual([p for p in made if not p.startswith(os.path.join("repo-w1", ".agents", "tasks"))],
                         ["cj-calls.json"])


class ShapeTest(unittest.TestCase):
    def sources(self):
        for base, dirs, files in os.walk(SCRIPTS):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for name in files:
                if name.endswith(".py"):
                    with open(os.path.join(base, name), encoding="utf-8") as f:
                        yield os.path.join(base, name), f.read()

    def test_axes_only_by_entry(self):
        import re
        for path, text in self.sources():
            self.assertNotRegex(text, r"(?m)^\s*(?:from|import)\s+(task|coding_job|guard|requirements|gig)\b", path)
            self.assertNotIn("plugins/", text, path)

    def test_hooks_call_this_case(self):
        with open(os.path.join(PACKAGE_DIR, "hooks.json"), encoding="utf-8") as f:
            hooks = json.load(f)["hooks"]  # 이 케이스의 선언(정본)
        with open(os.path.join(SRC, "hooks", "hooks.json"), encoding="utf-8") as f:
            bundled = json.load(f)["hooks"]  # 케이스들을 묶은 것 — 이 케이스의 항목이 그대로 들어 있다
        for event, entries in hooks.items():
            for entry in entries:
                self.assertIn(entry, bundled[event])
        self.assertEqual(sorted(hooks), ["PreToolUse", "SessionStart"])
        self.assertEqual(hooks["PreToolUse"][0]["matcher"], "Bash")
        self.assertEqual(hooks["SessionStart"][0]["matcher"], "startup|resume|clear|compact")
        rel = os.path.relpath(PACKAGE_DIR, PLUGIN_DIR)
        self.assertIn('"${CLAUDE_PLUGIN_ROOT}/%s/main.py" gate' % rel, hooks["PreToolUse"][0]["hooks"][0]["command"])
        self.assertIn('"${CLAUDE_PLUGIN_ROOT}/%s/main.py" brief' % rel, hooks["SessionStart"][0]["hooks"][0]["command"])
        with open(os.path.join(PLUGIN_DIR, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["hooks"], "./src/hooks/hooks.json")


class UnknownEntryTest(unittest.TestCase):
    """판을 되돌려 훅 줄이 이 판에 없는 입구를 부르면 — 인자 없는 모르는 입구(훅 줄의 꼴)는 종료 0 과 stderr 한 줄, 인자가 붙은
    모르는 이름(사람·에이전트가 잘못 친 명령)은 쓰는 법 종료 2."""

    def test_unknown_entry(self):
        done = subprocess.run([sys.executable, ENTRY, "new-hook"], input="{}", stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("new-hook", done.stderr)
        done = subprocess.run([sys.executable, ENTRY, "opne", "1"], input="", stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True)
        self.assertEqual(done.returncode, 2)


if __name__ == "__main__":
    unittest.main()
