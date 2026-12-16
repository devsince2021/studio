"""부모와 윗선 시험 — agent start(새로 만들 때)·adopt 가 부른 쪽을 부모로 적고(hierarchy — 그 홈의 records/hierarchy.json),
info·state 가 보이고, agent parent 로 보고·소급해 적고, send --upward 가 부모에게 보내고, 질문 창 훅이 부모 기록으로 가른다.

부른 쪽: 플러그인 에이전트면 그 세션 환경의 STUDIO_AGENT(agent 가 띄울 때 넣는다), 아니면(손으로 띄운 윗선 세션) 지금 Claude 홈
(CLAUDE_CONFIG_DIR)이 세팅 agents.agent.sessions 의 세션 가리킴 하나와 맞을 때 그 이름. 시험 자리·가짜 도구는 agent_base.py 의 Base
— 기본 부른 쪽은 손 세션 boss(Base 의 Claude 홈과 세션 가리킴 표).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from agent_base import ENTRY, PLUGIN_DIR, Base, wait_for  # noqa: E402
from test_watch import WatchTest  # noqa: E402

HIERARCHY = os.path.join(PLUGIN_DIR, "src", "scripts", "hierarchy", "main.py")
HOOKS = os.path.join(PLUGIN_DIR, "src", "hooks", "hooks.json")


def record_of(home):
    path = os.path.join(home, "records", "hierarchy.json")
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)


class ParentBase(Base):
    def as_agent(self, name):
        """그 에이전트 세션 안에서 부른 꼴 — 띄울 때 넣은 환경(STUDIO_AGENT)과 그 홈."""
        self.env["STUDIO_AGENT"] = name
        self.env["CLAUDE_CONFIG_DIR"] = os.path.join(self.projects, "repo-" + name, ".agents", "home", "claude")

    def as_boss(self):
        self.env.pop("STUDIO_AGENT", None)
        self.env["CLAUDE_CONFIG_DIR"] = self.boss_home

    def parent(self, name="a1"):
        return self.ok("info", name)["parent"]


class StartParentTest(ParentBase):
    def test_hand_session_caller_is_written_as_a_session_parent(self):
        got = self.started()
        self.assertEqual({k: got["parent"][k] for k in ("name", "machine", "kind", "created_by")},
                         {"name": "boss", "machine": "me", "kind": "session", "created_by": "agent start"})
        self.assertEqual(record_of(self.home)["parent"], got["parent"])
        self.assertEqual(self.parent(), got["parent"])
        self.assertEqual(self.ok("state", "a1")["parent"], got["parent"])
        self.assertEqual(self.runs()[-1]["agent"], "a1")  # 띄운 세션 환경에 제 이름 — 그 세션이 부르는 agent 가 부른 쪽을 안다
        self.ok("stop", "a1", "--force")

    def test_agent_caller_is_written_as_an_agent_parent(self):
        self.started()
        self.as_agent("a1")
        got = self.ok("start", "a2", "--branch", "feat/a2", "--prompt", "준비")
        self.assertEqual((got["parent"]["name"], got["parent"]["kind"], got["parent"]["machine"]), ("a1", "agent", "me"))
        self.as_boss()
        self.assertEqual(self.parent("a2")["name"], "a1")
        for name in ("a1", "a2"):
            self.ok("stop", name, "--force")

    def test_unknown_caller_stops_before_making_anything(self):
        self.env["CLAUDE_CONFIG_DIR"] = os.path.join(self.top, "nobody-home")
        done = self.agent("start", "a1", "--branch", "feat/a1")
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertIn("--parent", done.stderr)
        self.assertFalse(os.path.exists(self.folder))
        self.assertFalse(self.branch_exists("feat/a1"))
        self.assertEqual(self.runs(), [])
        got = self.ok("start", "a1", "--branch", "feat/a1", "--parent", "boss")
        self.assertEqual((got["parent"]["name"], got["parent"]["kind"]), ("boss", "session"))
        self.ok("stop", "a1", "--force")

    def test_parent_option_must_name_an_agent_or_a_session_pointer(self):
        done = self.agent("start", "a1", "--branch", "feat/a1", "--parent", "nobody")
        self.assertEqual(done.returncode, 2)
        self.assertIn("nobody", done.stderr)
        self.assertFalse(os.path.exists(self.folder))

    def test_agent_env_naming_no_agent_stops(self):
        self.env["STUDIO_AGENT"] = "ghost"
        done = self.agent("start", "a1", "--branch", "feat/a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("ghost", done.stderr)
        self.assertFalse(os.path.exists(self.folder))

    def test_two_pointers_on_one_home_are_narrowed_by_folder(self):
        work = os.path.join(self.top, "boss-work")
        os.makedirs(work)
        self.set_agent({"sessions": {"boss": {"home": self.boss_home, "session": "boss", "folder": work},
                                     "chief": {"home": self.boss_home, "session": "chief"}}})
        done = self.agent("start", "a1", "--branch", "feat/a1")
        self.assertEqual(done.returncode, 2)  # 지금 자리(시험 꼭대기)는 boss 의 작업 경로 밖 — 둘 다 그 홈이라 고르지 않는다
        self.assertIn("--parent", done.stderr)
        self.caller = work
        got = self.ok("start", "a1", "--branch", "feat/a1")
        self.assertEqual(got["parent"]["name"], "boss")
        self.ok("stop", "a1", "--force")

    def test_restart_and_start_again_keep_the_first_record(self):
        first = self.started()["parent"]
        time.sleep(1.1)
        self.ok("restart", "a1", "--force")
        self.ok("stop", "a1", "--force")
        again = self.ok("start", "a1", "--parent", "boss")
        self.assertTrue(any("agent parent" in n for n in again["notices"]), again["notices"])
        self.assertEqual(self.parent(), first)
        self.ok("stop", "a1", "--force")


class ParentCommandTest(ParentBase):
    def test_show_and_set_after_the_fact(self):
        self.started()
        self.assertEqual(self.ok("parent", "a1")["parent"]["name"], "boss")
        os.remove(os.path.join(self.home, "records", "hierarchy.json"))  # 이 기능 전에 띄운 에이전트 꼴
        got = self.ok("parent", "a1")
        self.assertEqual((got["name"], got["machine"], got["parent"]), ("a1", "me", None))
        self.assertIsNone(self.parent())
        set_ = self.ok("parent", "a1", "--set", "boss")
        self.assertEqual((set_["parent"]["name"], set_["parent"]["kind"], set_["parent"]["created_by"], set_["replaced"]),
                         ("boss", "session", "agent parent --set", None))
        self.assertEqual(self.parent()["name"], "boss")
        self.ok("start", "a2", "--branch", "feat/a2")
        moved = self.ok("parent", "a2", "--set", "a1")
        self.assertEqual((moved["parent"]["kind"], moved["replaced"]["name"]), ("agent", "boss"))
        for args, word in ((["a1", "--set", "nobody"], "nobody"), (["zz", "--set", "boss"], "zz"),
                           (["a1", "--set", "a1"], "자기")):
            done = self.agent("parent", *args)
            self.assertEqual(done.returncode, 2, args)
            self.assertIn(word, done.stderr)
        for name in ("a1", "a2"):
            self.ok("stop", name, "--force")

    def test_broken_record_is_told_not_guessed(self):
        self.started()
        with open(os.path.join(self.home, "records", "hierarchy.json"), "w") as f:
            f.write("{broken")
        done = self.agent("parent", "a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("부모 기록", done.stderr)
        got = self.ok("info", "a1")  # 보기 명령은 멈추지 않고 알린다
        self.assertIsNone(got["parent"])
        self.assertTrue(any("부모 기록" in n for n in got["notices"]), got["notices"])
        self.ok("stop", "a1", "--force")


class UpwardParentTest(ParentBase):
    """send <부모> <글> --upward — 보내는 쪽(--from, 없으면 STUDIO_AGENT)의 부모 기록으로: kind session 이면 세팅 sessions 의 세션
    가리킴으로 살아 있는 소켓에, kind agent 면 플러그인 에이전트끼리의 send 로."""

    def test_session_parent(self):
        self.started()
        _, sock = self.hand_session("boss")
        got = self.ok("send", "boss", "끝났다", "--upward", "--from", "a1")
        self.assertEqual((got["route"], got["upward"], got["socket"], got["parent"]["kind"]),
                         ("upward-session", True, sock, "session"))
        self.assertEqual(self.inbox_rows()[-1]["message"]["content"], "[a1 → boss] 끝났다")
        self.env["STUDIO_AGENT"] = "a1"  # 그 에이전트 세션 안에서는 --from 없이
        self.assertTrue(self.ok("send", "boss", "또", "--upward")["sent"])
        self.assertEqual(self.inbox_rows()[-1]["message"]["content"], "[a1 → boss] 또")
        self.ok("stop", "a1", "--force")

    def test_agent_parent(self):
        self.started()
        self.as_agent("a1")
        self.ok("start", "a2", "--branch", "feat/a2", "--prompt", "준비")
        self.as_agent("a2")
        got = self.ok("send", "a1", "물음", "--upward")
        self.assertEqual((got["route"], got["upward"], got["parent"]["name"]), ("agent", True, "a1"))
        self.assertEqual(self.inbox_rows()[-1]["message"]["content"], "[a2 → a1] 물음")
        self.as_boss()
        for name in ("a1", "a2"):
            self.ok("stop", name, "--force")

    def test_refusals_say_why(self):
        self.started()
        done = self.agent("send", "boss", "hi", "--upward")  # 보내는 쪽을 모른다
        self.assertEqual(done.returncode, 2)
        self.assertIn("--from", done.stderr)
        done = self.agent("send", "mgr", "hi", "--upward", "--from", "a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("부모는 boss", done.stderr)
        done = self.agent("send", "boss", "hi", "--upward", "--from", "a1", "--machine", "me")
        self.assertEqual(done.returncode, 2)
        os.remove(os.path.join(self.home, "records", "hierarchy.json"))
        done = self.agent("send", "boss", "hi", "--upward", "--from", "a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("부모 기록이 없다", done.stderr)
        self.assertIn("agent parent a1 --set", done.stderr)
        self.ok("parent", "a1", "--set", "boss")
        self.set_agent({"sessions": {}, "upward": {"boss": {"home": self.boss_home, "session": "boss"}}})
        done = self.agent("send", "boss", "hi", "--upward", "--from", "a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("agents.agent.sessions", done.stderr)
        self.assertIn("옛 칸", done.stderr)  # 옛 칸에 있으면 옮기라고
        self.assertEqual(self.inbox_rows(), [])
        self.ok("stop", "a1", "--force")

    def test_plain_send_to_a_hand_session_uses_the_pointer_table(self):
        _, sock = self.hand_session("boss")
        got = self.ok("send", "boss", "hi", "--from", "x")
        self.assertEqual((got["route"], got["socket"]), ("upward-session", sock))
        self.assertTrue(any("sessions" in n for n in got["notices"]), got["notices"])
        done = self.agent("send", "nobody", "hi", "--from", "x")
        self.assertEqual(done.returncode, 2)
        self.assertIn("agents.agent.sessions", done.stderr)


class MoveParentTest(ParentBase):
    def test_restore_keeps_the_parent(self):
        """move·restore 는 홈의 오래 남는 기록으로 부모 기록을 옮긴다(agent-home 의 copy·backup take) — 시험은 FarTest 에서 move 로,
        여기서는 같은 기기의 백업에서 되살릴 때."""
        got = self.started()
        first = got["parent"]
        self.ok("stop", "a1", "--force")
        note = json.dumps({"branch": "feat/a1", "session_id": got["session_id"]})  # move 가 남기는 꼴
        done = subprocess.run([sys.executable, os.path.join(PLUGIN_DIR, "src", "scripts", "agent_home", "main.py"),
                               "backup", "put", "--folder", self.folder, "--exec-prefix", '["sh","-c"]', "--note", note],
                              env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(os.path.exists(self.home))
        self.env["CLAUDE_CONFIG_DIR"] = os.path.join(self.top, "nobody-home")  # 되살리기는 부른 쪽을 묻지 않는다
        self.ok("restore", "a1")
        self.assertEqual(self.parent(), first)
        self.ok("stop", "a1", "--force")


class ParentAnchorTest(ParentBase):
    """자식(부모 기록 kind agent)의 탭 닻 기본값은 부모 에이전트의 닻 — 부모가 기록한 닻, 아니면 부모 작업 경로가 터미널에 보이는
    워크트리면 그것. 차례: --anchor > 기록된 닻 > 옛 탭의 워크트리 > 부모 닻 > ① cwd > ② 본 저장소. 같은 기기의 부모만."""

    def worktree(self, name):
        path = os.path.join(self.top, name)
        os.makedirs(path)
        self.git(path, "init", "-q", "-b", "main")
        return path

    def setUp(self):
        super().setUp()
        self.lead = self.worktree("lead")
        self.other = self.worktree("other")
        self.set_lines("visible", self.lead, self.other, self.root)
        self.assertEqual(self.ok("start", "p1", "--branch", "feat/p1", "--anchor", self.lead)["anchor"], self.lead)

    def child(self, *args, parent="p1"):
        return self.ok("start", "a1", "--branch", "feat/a1", "--parent", parent, *args)

    def test_child_tab_goes_under_the_parents_recorded_anchor(self):
        self.caller = self.other  # 부른 자리(보임)보다 부모 닻이 먼저
        got = self.child()
        self.assertEqual((got["anchor"], got["parent"]["kind"]), (self.lead, "agent"))
        self.assertEqual(self.creates()[-1][2:4], ["--worktree", "path:" + self.lead])
        self.assertFalse(os.path.exists(os.path.join(self.home, "records", "anchor.json")))  # 자식 기록에 남기지 않는다
        # 다시 띄울 때도(옛 탭은 닫혀 없다) 부모 기록을 읽어 부모 닻 아래
        self.ok("stop", "a1", "--force")
        self.assertEqual(self.ok("start", "a1")["anchor"], self.lead)
        self.ok("stop", "a1", "--force")

    def test_given_anchor_beats_the_parents(self):
        got = self.child("--anchor", self.other)
        self.assertEqual(got["anchor"], self.other)
        self.ok("stop", "a1", "--force")

    def test_hidden_parent_anchor_falls_back_and_says_so(self):
        self.set_lines("visible", self.other, self.root)
        got = self.child()
        self.assertEqual(got["anchor"], self.root)
        self.assertTrue([n for n in got["notices"] if "부모 p1" in n and self.lead in n], got["notices"])
        self.ok("stop", "a1", "--force")

    def test_parent_folder_shown_by_the_terminal_is_the_anchor(self):
        self.ok("start", "p2", "--branch", "feat/p2")
        folder = os.path.join(self.projects, "repo-p2")
        self.set_lines("visible", self.lead, folder, self.root)
        got = self.child(parent="p2")
        self.assertEqual(got["anchor"], folder)
        self.assertFalse([n for n in got["notices"] if "부모" in n], got["notices"])
        self.ok("stop", "a1", "--force")

    def test_parent_on_another_machine_is_skipped(self):
        self.assertEqual(self.child()["anchor"], self.lead)
        self.ok("stop", "a1", "--force")
        path = os.path.join(self.home, "records", "hierarchy.json")
        with open(path) as f:
            book = json.load(f)
        book["parent"]["machine"] = "far"
        with open(path, "w") as f:
            json.dump(book, f)
        self.assertEqual(self.ok("start", "a1")["anchor"], self.root)
        self.ok("stop", "a1", "--force")


class WaitingParentTest(ParentBase):
    """확인 창 알림은 부모 하나에게(세팅의 윗선 모두가 아니라) — 부모가 플러그인 에이전트면 그 에이전트에게. 손 세션 부모·부모 없음은
    test_watch.py WaitingAlertTest."""
    EVERY = "0.3"
    watcher = WatchTest.watcher
    log = WatchTest.log

    def setUp(self):
        super().setUp()
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = self.EVERY
        self.env["AGENTS_AGENT_WAITING_ALERT_SECONDS"] = "1"

    def box(self, minutes):
        self.set_lines("since", str(int((time.time() - minutes * 60) * 1000)))
        self.set_lines("waiting_for", "permission prompt")
        self.set_status("waiting")

    def alerts(self):
        return [r["message"]["content"] for r in self.inbox_rows() if "확인 창" in r["message"]["content"]]

    def test_agent_parent_is_told(self):
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = "60"
        self.started()
        self.as_agent("a1")
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = self.EVERY
        self.ok("start", "a2", "--branch", "feat/a2", "--prompt", "준비")
        self.as_boss()
        self.box(20)  # 가짜 claude 는 모두 같은 bin/status 를 읽는다 — a1 도 확인 창이지만 a1 의 살핌은 60초 간격이다
        self.assertTrue(wait_for(lambda: [a for a in self.alerts() if "a2 이" in a], 10), self.log())
        self.assertTrue([a for a in self.alerts() if a.startswith("[agent → a1] a2 이 확인 창")], self.alerts())
        self.set_status("idle")
        for name in ("a1", "a2"):
            self.ok("stop", name, "--force")


class AskGateTest(unittest.TestCase):
    """질문 창 막기(PreToolUse, matcher AskUserQuestion — agent ask-gate). 지금 Claude 홈(CLAUDE_CONFIG_DIR)에 부모 기록이 있으면
    막고 부모에게 묻는 길을 알린다. 없으면(나무의 꼭대기 — 부모 없는 손 세션) 지나간다. 기록을 못 읽으면 막는다."""

    def setUp(self):
        self.top = os.path.realpath(tempfile.mkdtemp(prefix="askgate-"))
        self.addCleanup(shutil.rmtree, self.top, True)
        self.home = os.path.join(self.top, "home")
        os.makedirs(self.home)
        self.env = dict(os.environ, CLAUDE_CONFIG_DIR=self.home, STUDIO_SETTINGS=os.path.join(self.top, "none.json"))
        self.env.pop("STUDIO_AGENT", None)

    def set_parent(self, name="lead", kind="agent"):
        done = subprocess.run([sys.executable, HIERARCHY, "parent", "set", "--name", name, "--machine", "me", "--kind", kind,
                               "--by", "x", "--records", os.path.join(self.home, "records"), "--exec-prefix", '["sh","-c"]'],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)

    def gate(self, tool="AskUserQuestion", env=None):
        payload = {"session_id": "11111111-2222-3333-4444-555555555555", "cwd": self.top,
                   "hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": {"questions": []}}
        return subprocess.run([sys.executable, ENTRY, "ask-gate"], input=json.dumps(payload), env=env or self.env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)

    def test_top_of_the_tree_passes(self):
        done = self.gate()
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))

    def test_with_a_parent_it_blocks_and_points_to_the_parent(self):
        self.set_parent("lead")
        done = self.gate()
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("질문 창은 쓰지 않는다", done.stderr)
        self.assertIn("부모 lead", done.stderr)
        self.assertIn("agent send lead '<글>' --upward --from <", done.stderr)  # 제 이름을 모르면 자리 표시
        done = self.gate(env=dict(self.env, STUDIO_AGENT="w1"))
        self.assertIn("agent send lead '<글>' --upward", done.stderr)
        self.assertNotIn("--from", done.stderr)  # 플러그인이 띄운 세션은 환경으로 안다

    def test_broken_record_blocks(self):
        os.makedirs(os.path.join(self.home, "records"))
        with open(os.path.join(self.home, "records", "hierarchy.json"), "w") as f:
            f.write("{broken")
        done = self.gate()
        self.assertEqual(done.returncode, 2)
        self.assertIn("부모 기록", done.stderr)

    def test_default_home_and_other_tools(self):
        self.set_parent("lead")
        self.assertEqual(self.gate(tool="Bash").returncode, 0)  # 다른 도구에는 걸리지 않는다
        env = dict(self.env, HOME=self.top)
        env.pop("CLAUDE_CONFIG_DIR")
        os.rename(self.home, os.path.join(self.top, ".claude"))  # CLAUDE_CONFIG_DIR 가 없으면 ~/.claude
        self.assertEqual(self.gate(env=env).returncode, 2)

    def test_hook_points_at_the_agent_entry(self):
        with open(HOOKS) as f:
            hooks = json.load(f)
        rows = [r for r in hooks["hooks"]["PreToolUse"] if r["matcher"] == "AskUserQuestion"]  # Bash 줄은 command_rules
        self.assertEqual(len(rows), 1)
        self.assertEqual([h["command"] for h in rows[0]["hooks"]],
                         ['python3 "${CLAUDE_PLUGIN_ROOT}/src/scripts/agent/main.py" ask-gate'])


class SettingsMoveTest(ParentBase):
    """옛 칸 — agents.agent.upward(윗선 길)·agents.agent-home.ask_user(질문 창 허용 목록) — 은 걷었다. config check 가 옮길 곳을
    알리고(종료 1), 그 칸이 남아 있어도 띄우기는 막지 않는다."""

    def test_agent_config(self):
        example = json.loads(self.agent("config", "example").stdout)["agents"]["agent"]
        self.assertEqual(list(example), ["sessions", "carry", "areas", "handoff_prompt", "handoff_wait_seconds", "work_wait_seconds",
                                         "due", "pick"])
        self.assertEqual(sorted(list(example["sessions"].values())[0]), ["folder", "home", "machine", "session"])
        self.assertEqual(self.agent("config", "check").returncode, 0)
        self.set_agent({"upward": {"mgr": ["ssh", "h", "agent-msg {to} {text}"],
                                   "boss": {"home": "/h/.claude", "session": "boss"}}})
        done = self.agent("config", "check")
        self.assertEqual(done.returncode, 1, done.stdout)
        report = json.loads(done.stdout)
        said = " ".join(report["problems"])
        for word in ("agents.agent.upward", "agents.agent.sessions", "boss", "mgr", "지운다"):
            self.assertIn(word, said)
        self.assertNotIn("/h/.claude", done.stdout)
        self.set_agent({"sessions": {"boss": {"home": "/h/.claude", "session": "boss"}, "rel": {"home": "h", "session": "x"}}})
        report = json.loads(self.agent("config", "check").stdout)
        self.assertEqual(report["sessions"], {"boss": "있음", "rel": "꼴 틀림"})
        # 기다림 꼴 명령 칸(due) — 명령 줄은 빈 글이 아닌 글, only 는 이름 목록
        self.set_agent({"due": {"command": "x due", "only": ["a1"]}})
        self.assertEqual(self.agent("config", "check").returncode, 0)
        self.set_agent({"due": {"command": "", "only": "a1"}})
        done = self.agent("config", "check")
        self.assertEqual(done.returncode, 1, done.stdout)
        said = " ".join(json.loads(done.stdout)["problems"])
        self.assertIn("due.command", said)
        self.assertIn("due.only", said)

    def test_agent_home_config_tells_to_drop_ask_user_and_start_still_works(self):
        self.write("git", {"name": "t", "email": "t@t"})
        with open(self.files["settings"]) as f:
            whole = json.load(f)
        whole["agents"]["agent-home"]["ask_user"] = ["boss"]
        with open(self.files["settings"], "w") as f:
            json.dump(whole, f)
        done = subprocess.run([sys.executable, os.path.join(PLUGIN_DIR, "src", "scripts", "agent_home", "main.py"),
                               "config", "check"], env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True)
        self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
        said = " ".join(json.loads(done.stdout)["problems"])
        self.assertIn("ask_user", said)
        self.assertIn("지운다", said)
        self.started()  # 남아 있어도 홈을 여는 것은 막지 않는다
        self.ok("stop", "a1", "--force")


if __name__ == "__main__":
    unittest.main()
