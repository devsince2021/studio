"""codex — Claude 부모가 Codex 하위를 등록(accept)하고, 글을 넣고(send), 목록·상태를 보고(list), 다시 띄운다(resume).

모든 명령은 실제 입구(src/scripts/codex/main.py)를 하위 프로세스로 부른다. orca 는 가짜(CODEX_CODEX_ORCA — 부른 인자와 ORCA_KEYS 를
원자적으로 기록하고, 상태 파일의 터미널 목록으로 답한다), Codex 홈은 임시 HOME 의 .codex 와 따로 둔 임시 폴더(등록의 codex_home)에 흉내 낸 대화 기록, 세팅 파일은
임시 파일(STUDIO_SETTINGS) — 진짜 세팅 파일·Orca·~/.codex 는 읽지 않는다.
"""
import ast
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
PACKAGE = os.path.join(PLUGIN_DIR, "src", "scripts", "codex")
ENTRY = os.path.join(PACKAGE, "main.py")
SESSION = "01a2395c-dd51-7ea3-b55a-e682aec7e367"
OTHER_SESSION = "01a2395c-0000-7ea3-b55a-e682aec7e368"

FAKE_ORCA = r'''#!/usr/bin/env python3
import json, os, sys
log = os.environ["FAKE_ORCA_LOG"]
calls = json.load(open(log)) if os.path.exists(log) else []
calls.append({"argv": sys.argv[1:], "keys": os.environ.get("ORCA_KEYS")})
tmp = log + ".tmp"
with open(tmp, "w") as f:
    json.dump(calls, f, ensure_ascii=False)
os.replace(tmp, log)
state = json.load(open(os.environ["FAKE_ORCA_STATE"]))
if state.get("broken"):
    sys.stderr.write("orca: runtime not reachable\n")
    sys.exit(3)
args = sys.argv[1:]
def out(result, ok=True, code=0):
    print(json.dumps({"ok": ok, "result": result} if ok else {"ok": False, "error": result}))
    sys.exit(code)
if args[:2] == ["terminal", "list"]:
    out({"terminals": state.get("terminals", [])})
if args[:2] == ["worktree", "list"]:
    if state.get("worktrees") is None:
        out({"code": "unknown", "message": "no worktree list"}, ok=False, code=1)
    out({"worktrees": [{"path": p} for p in state["worktrees"]]})
if args[:2] == ["terminal", "send"]:
    handle = args[args.index("--terminal") + 1]
    if handle not in [t["handle"] for t in state.get("terminals", [])]:
        out({"code": "terminal_handle_stale", "message": "stale"}, ok=False, code=1)
    out({"accepted": True, "submitted": True})
if args[:2] == ["terminal", "create"]:
    out({"terminal": {"handle": "term_new"}})
out({"code": "unknown", "message": "unknown command"}, ok=False, code=1)
'''


def rollout_lines(*events):
    rows = [{"timestamp": "2026-12-07T00:00:00Z", "type": "session_meta", "payload": {"id": SESSION, "cwd": "/w"}}]
    for i, kind in enumerate(events):
        rows.append({"timestamp": "2026-12-07T00:00:%02dZ" % (i + 1), "type": "event_msg", "payload": {"type": kind}})
        rows.append({"timestamp": "2026-12-07T00:00:%02dZ" % (i + 1), "type": "response_item", "payload": {"type": "message"}})
    return "".join(json.dumps(r) + "\n" for r in rows)


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.top = os.path.realpath(self.tmp.name)
        self.work = os.path.join(self.top, "work")
        os.makedirs(self.work)
        self.codex_home = os.path.join(self.top, "user", ".codex")  # 등록에 codex_home 이 없을 때의 자리(~/.codex)
        os.makedirs(self.codex_home)
        self.other_home = os.path.join(self.top, "codex home 2")  # 하위가 CODEX_HOME 으로 도는 자리(빈칸 — 따옴표 확인)
        os.makedirs(self.other_home)
        self.settings = os.path.join(self.top, "studio.local.json")
        self.write_settings({"agents": {"agent": {"sessions": {"x": {"home": "/h", "session": "s"}}}}})
        self.orca = os.path.join(self.top, "fake-orca")
        with open(self.orca, "w") as f:
            f.write(FAKE_ORCA)
        os.chmod(self.orca, 0o755)
        self.log = os.path.join(self.top, "orca-log.json")
        self.state = os.path.join(self.top, "orca-state.json")
        self.set_terminals([{"handle": "term_c1", "worktreePath": self.work, "agentIdentity": "codex", "title": "c1"},
                            {"handle": "term_sh", "worktreePath": self.work, "title": "sh"}])
        self.env = dict(os.environ, STUDIO_SETTINGS=self.settings, CODEX_CODEX_ORCA=self.orca,
                        FAKE_ORCA_LOG=self.log, FAKE_ORCA_STATE=self.state, STUDIO_AGENT="lead1",
                        HOME=os.path.join(self.top, "user"), PYTHONDONTWRITEBYTECODE="1")
        self.env.pop("ORCA_KEYS", None)
        self.env.pop("CODEX_HOME", None)
        self.env.pop("ORCA_TERMINAL_HANDLE", None)

    def tearDown(self):
        self.tmp.cleanup()

    def write_settings(self, data):
        with open(self.settings, "w") as f:
            json.dump(data, f)
        os.chmod(self.settings, 0o600)

    def read_settings(self):
        with open(self.settings) as f:
            return json.load(f)

    def set_terminals(self, rows, broken=False, worktrees="work"):
        """worktrees: Orca 워크트리 목록(기본 등록 자리 하나, None 이면 목록 부름이 실패)."""
        with open(self.state, "w") as f:
            json.dump({"terminals": rows, "broken": broken,
                       "worktrees": [self.work] if worktrees == "work" else worktrees}, f)

    def calls(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log) as f:
            return json.load(f)

    def sends(self):
        return [c for c in self.calls() if c["argv"][:2] == ["terminal", "send"]]

    def rollout(self, session, *events, **where):
        folder = os.path.join(where.get("home") or self.codex_home, "sessions", "2026", "12", "07")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "rollout-2026-12-07T00-00-00-%s.jsonl" % session)
        with open(path, "w") as f:
            f.write(rollout_lines(*events))
        return path

    def run_entry(self, *args, **env):
        merged = dict(self.env)
        for key, value in env.items():
            if value is None:
                merged.pop(key, None)
            else:
                merged[key] = value
        done = subprocess.run([sys.executable, ENTRY] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              stdin=subprocess.DEVNULL, universal_newlines=True, env=merged, cwd=self.work)
        return done

    def ok(self, *args, **env):
        done = self.run_entry(*args, **env)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def refused(self, *args, **env):
        done = self.run_entry(*args, **env)
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertTrue(done.stderr.startswith("codex: "), done.stderr)
        return done.stderr

    def accept(self, name="c1", tab="term_c1", session=SESSION, *more):
        return self.ok("accept", name, "--tab", tab, "--session", session, *more)


class AcceptTest(Case):
    def test_records_child_under_calling_agent_in_own_section(self):
        self.rollout(SESSION, "task_started", "task_complete")
        out = self.accept()
        child = self.read_settings()["codex"]["codex"]["children"]["c1"]
        self.assertEqual(child["parent"], "lead1")
        self.assertEqual(child["tab"], "term_c1")
        self.assertEqual(child["session"], SESSION)
        self.assertEqual(child["folder"], self.work)
        self.assertIn("accepted_at", child)
        self.assertEqual(out["accepted"], "c1")
        self.assertTrue(out["tab_alive"])
        self.assertEqual(out["notices"], [])
        self.assertIsNone(out["replaced"])

    def test_keeps_other_sections_and_private_mode(self):
        self.accept()
        data = self.read_settings()
        self.assertEqual(data["agents"], {"agent": {"sessions": {"x": {"home": "/h", "session": "s"}}}})
        self.assertEqual(stat.S_IMODE(os.stat(self.settings).st_mode), 0o600)
        self.assertEqual([n for n in os.listdir(self.top) if n.startswith(".studio-settings-")], [])

    def test_parent_argument_wins_and_is_needed_without_agent_name(self):
        self.accept("c1", "term_c1", SESSION, "--parent", "boss")
        self.assertEqual(self.read_settings()["codex"]["codex"]["children"]["c1"]["parent"], "boss")
        err = self.refused("accept", "c2", "--tab", "term_c1", "--session", SESSION, STUDIO_AGENT=None)
        self.assertIn("--parent", err)
        self.assertNotIn("c2", self.read_settings()["codex"]["codex"]["children"])

    def test_same_name_replaces_and_returns_old(self):
        self.accept()
        self.set_terminals([{"handle": "term_c1b", "worktreePath": self.work, "agentIdentity": "codex"}])
        out = self.accept("c1", "term_c1b", SESSION)
        self.assertEqual(out["replaced"]["tab"], "term_c1")
        self.assertEqual(self.read_settings()["codex"]["codex"]["children"]["c1"]["tab"], "term_c1b")

    def test_missing_tab_needs_folder(self):
        err = self.refused("accept", "c1", "--tab", "term_gone", "--session", SESSION)
        self.assertIn("탭이 없다", err)
        out = self.accept("c1", "term_gone", SESSION, "--folder", self.work)
        self.assertFalse(out["tab_alive"])
        self.assertTrue(any("resume" in n for n in out["notices"]))

    def test_unreadable_orca_needs_folder(self):
        self.set_terminals([], broken=True)
        self.refused("accept", "c1", "--tab", "term_c1", "--session", SESSION)
        out = self.accept("c1", "term_c1", SESSION, "--folder", self.work)
        self.assertIsNone(out["tab_alive"])
        self.assertTrue(out["notices"])

    def test_missing_rollout_is_a_notice(self):
        out = self.accept()
        self.assertIsNone(out["rollout"])
        self.assertTrue(any(SESSION in n for n in out["notices"]))

    def test_never_creates_settings_file(self):
        missing = os.path.join(self.top, "none.json")
        err = self.refused("accept", "c1", "--tab", "term_c1", "--session", SESSION, STUDIO_SETTINGS=missing)
        self.assertIn("세팅 파일이 없다", err)
        self.assertFalse(os.path.exists(missing))

    def test_codex_home_from_argument_then_caller_env_else_none(self):
        self.rollout(SESSION, "task_complete", home=self.other_home)
        out = self.accept("c1", "term_c1", SESSION, "--codex-home", self.other_home)
        self.assertEqual(out["child"]["codex_home"], self.other_home)
        self.assertTrue(out["rollout"].startswith(self.other_home))
        self.ok("accept", "c2", "--tab", "term_c1", "--session", SESSION, CODEX_HOME=self.other_home)
        self.accept("c3")
        table = self.read_settings()["codex"]["codex"]["children"]
        self.assertEqual(table["c2"]["codex_home"], self.other_home)
        self.assertNotIn("codex_home", table["c3"])

    def test_bad_name_or_session(self):
        self.refused("accept", "../c1", "--tab", "term_c1", "--session", SESSION)
        self.refused("accept", "c1", "--tab", "term_c1", "--session", "a*b")
        self.assertNotIn("codex", self.read_settings())


class SendTest(Case):
    def test_types_text_and_enter_with_key_marker(self):
        self.accept()
        out = self.ok("send", "c1", "다음 일 해")
        sent = self.sends()
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0]["argv"], ["terminal", "send", "--terminal", "term_c1", "--text",
                                           "[lead1 → c1] 다음 일 해", "--enter", "--wait-submit", "10", "--json"])
        self.assertEqual(sent[0]["keys"], "1")
        self.assertEqual(out["orca"], {"accepted": True, "submitted": True})

    def test_from_argument(self):
        self.accept()
        self.ok("send", "c1", "hi", "--from", "a")
        self.assertIn("[a → c1] hi", self.sends()[0]["argv"])

    def test_refuses_unregistered_gone_or_shell_tab(self):
        self.refused("send", "nobody", "hi")
        self.accept()
        self.accept("s1", "term_sh", SESSION)
        self.assertIn("Codex 가 돌지 않는다", self.refused("send", "s1", "hi"))
        self.set_terminals([])
        self.assertIn("resume", self.refused("send", "c1", "hi"))
        self.refused("send", "c1", "  ")
        self.assertEqual(self.sends(), [])


class ListTest(Case):
    def test_states_from_rollout_and_tabs(self):
        self.rollout(SESSION, "task_started", "task_complete", "task_started")
        self.rollout(OTHER_SESSION, "task_started", "turn_aborted")
        self.accept()
        self.accept("c2", "term_c1", OTHER_SESSION, "--parent", "boss")
        self.accept("c3", "term_gone", "fffff", "--folder", self.work)
        before = self.read_settings()
        out = self.ok("list")
        by = dict((c["name"], c) for c in out["children"])
        self.assertEqual(by["c1"]["state"], "일함")
        self.assertEqual(by["c1"]["last_event"], "task_started")
        self.assertTrue(by["c1"]["tab_alive"])
        self.assertEqual(by["c1"]["agent"], "codex")
        self.assertIsInstance(by["c1"]["idle_seconds"], int)
        self.assertEqual(by["c2"]["state"], "쉼")
        self.assertEqual(by["c3"]["state"], "모름")
        self.assertFalse(by["c3"]["tab_alive"])
        self.assertEqual(self.read_settings(), before)
        self.assertEqual([c["name"] for c in self.ok("list", "--parent", "boss")["children"]], ["c2"])

    def test_reads_rollout_under_registered_codex_home(self):
        self.rollout(SESSION, "task_started", home=self.other_home)  # 하위의 Codex 홈 — 일함
        self.rollout(SESSION, "task_complete")                       # ~/.codex 의 같은 id — 쉼
        self.accept("c1", "term_c1", SESSION, "--codex-home", self.other_home)
        self.accept("c2")
        by = dict((c["name"], c) for c in self.ok("list", CODEX_HOME="/nowhere")["children"])  # 부모 환경은 보지 않는다
        self.assertEqual(by["c1"]["state"], "일함")
        self.assertEqual(by["c1"]["codex_home"], self.other_home)
        self.assertTrue(by["c1"]["rollout"].startswith(self.other_home))
        self.assertEqual(by["c2"]["state"], "쉼")
        self.assertIsNone(by["c2"]["codex_home"])
        self.assertTrue(by["c2"]["rollout"].startswith(self.codex_home))

    def test_no_settings_or_orca_is_not_an_error(self):
        out = self.ok("list", STUDIO_SETTINGS=os.path.join(self.top, "none.json"))
        self.assertEqual(out["children"], [])
        self.assertTrue(out["notices"])
        self.accept()
        self.set_terminals([], broken=True)
        out = self.ok("list")
        self.assertIsNone(out["children"][0]["tab_alive"])
        self.assertTrue(out["notices"])

    def test_empty_section(self):
        out = self.ok("list")
        self.assertEqual(out["children"], [])
        self.assertEqual(self.calls(), [])


class ResumeTest(Case):
    def test_refuses_when_codex_already_runs(self):
        self.accept()
        self.assertIn("이미 돈다", self.refused("resume", "c1"))
        self.assertEqual(self.sends(), [])

    def test_types_resume_into_live_shell_tab(self):
        self.accept("s1", "term_sh", SESSION)
        out = self.ok("resume", "s1")
        self.assertEqual(out["how"], "typed")
        self.assertEqual(self.sends()[0]["argv"], ["terminal", "send", "--terminal", "term_sh", "--text",
                                                   "codex resume %s" % SESSION, "--enter", "--json"])

    def test_opens_new_tab_in_folder_when_tab_gone(self):
        self.accept()
        self.set_terminals([])
        out = self.ok("resume", "c1")
        self.assertEqual(out["how"], "opened")
        self.assertEqual(out["tab"], "term_new")
        create = [c for c in self.calls() if c["argv"][:2] == ["terminal", "create"]][0]["argv"]
        self.assertEqual(create, ["terminal", "create", "--worktree", "path:%s" % self.work, "--title", "c1",
                                  "--command", "codex resume %s" % SESSION, "--json"])
        self.assertEqual(self.read_settings()["codex"]["codex"]["children"]["c1"]["tab"], "term_new")

    def test_resume_command_carries_registered_codex_home(self):
        self.accept("s1", "term_sh", SESSION, "--codex-home", self.other_home)
        expected = "CODEX_HOME='%s' codex resume %s" % (self.other_home, SESSION)
        self.assertEqual(self.ok("resume", "s1")["command"], expected)
        self.assertEqual(self.sends()[0]["argv"][5], expected)
        self.accept("c1", "term_c1", SESSION, "--codex-home", self.other_home)
        self.set_terminals([])
        self.ok("resume", "c1")
        create = [c for c in self.calls() if c["argv"][:2] == ["terminal", "create"]][0]["argv"]
        self.assertEqual(create[create.index("--command") + 1], expected)


class ResumeAnchorTest(Case):
    """새 탭은 부모 탭의 Orca 워크트리 밑에 연다 — 등록 자리가 Orca 목록에 없으면 거기 연 탭은 사이드바에 보이지 않는다."""

    def setUp(self):
        super().setUp()
        self.lead = os.path.join(self.top, "lead tree")
        self.other = os.path.join(self.top, "other")
        self.accept()
        self.lead_tab = {"handle": "term_lead", "worktreePath": self.lead, "agentIdentity": "claude", "title": "lead1"}
        self.run_line = "cd %s && codex resume %s" % (self.work, SESSION)

    def created(self):
        rows = [c["argv"] for c in self.calls() if c["argv"][:2] == ["terminal", "create"]]
        return [(a[a.index("--worktree") + 1], a[a.index("--command") + 1]) for a in rows]

    def test_opens_under_parent_tab_found_by_title(self):
        self.set_terminals([self.lead_tab], worktrees=[self.lead, self.other])
        out = self.ok("resume", "c1", STUDIO_AGENT=None)
        self.assertEqual(self.created(), [("path:" + self.lead, self.run_line)])
        self.assertEqual(out["anchor"], self.lead)
        child = self.read_settings()["codex"]["codex"]["children"]["c1"]
        self.assertEqual((child["tab"], child["folder"]), ("term_new", self.work))  # 등록 자리는 그대로

    def test_parent_wins_over_visible_folder(self):
        self.set_terminals([self.lead_tab], worktrees=[self.work, self.lead])
        self.ok("resume", "c1")
        self.assertEqual(self.created()[0][0], "path:" + self.lead)

    def test_calling_parent_uses_its_own_tab(self):
        mine = dict(self.lead_tab, handle="term_mine", worktreePath=self.other, title="renamed")
        self.set_terminals([self.lead_tab, mine], worktrees=[self.lead, self.other])
        self.ok("resume", "c1", ORCA_TERMINAL_HANDLE="term_mine")
        self.ok("resume", "c1", ORCA_TERMINAL_HANDLE="term_mine", STUDIO_AGENT="someone")  # 부모가 아니면 제목으로
        self.assertEqual([c[0] for c in self.created()], ["path:" + self.other, "path:" + self.lead])

    def test_given_anchor_wins_and_must_be_visible(self):
        self.set_terminals([self.lead_tab], worktrees=[self.lead, self.other])
        self.ok("resume", "c1", "--anchor", self.other)
        self.assertEqual(self.created()[0][0], "path:" + self.other)
        self.assertIn("--anchor", self.refused("resume", "c1", "--anchor", os.path.join(self.top, "hidden")))
        self.assertEqual(len(self.created()), 1)

    def test_stops_when_no_visible_place(self):
        for rows, trees in (([], [self.other]), ([dict(self.lead_tab, worktreePath=self.top)], [self.other]),
                            ([self.lead_tab, dict(self.lead_tab, handle="term_l2", worktreePath=self.other)], [self.lead, self.other])):
            self.set_terminals(rows, worktrees=trees)
            self.assertIn("--anchor", self.refused("resume", "c1"))
        self.assertEqual(self.created(), [])

    def test_unreadable_worktree_list_opens_nothing(self):
        self.set_terminals([self.lead_tab], worktrees=None)
        self.refused("resume", "c1")
        self.assertEqual(self.created(), [])

    def test_shell_tab_in_hidden_place_gets_a_new_tab(self):
        shell = {"handle": "term_c1", "worktreePath": self.work, "title": "c1"}
        self.set_terminals([self.lead_tab, shell], worktrees=[self.lead])
        out = self.ok("resume", "c1")
        self.assertEqual((out["how"], out["tab"], out["left_tab"]), ("opened", "term_new", "term_c1"))
        self.assertEqual(self.sends(), [])

    def test_shell_tab_under_parent_goes_to_folder_first(self):
        self.set_terminals([self.lead_tab, {"handle": "term_c1", "worktreePath": self.lead, "title": "c1"}], worktrees=[self.lead])
        out = self.ok("resume", "c1")
        self.assertEqual((out["how"], out["command"]), ("typed", self.run_line))

    def test_codex_home_and_folder_together(self):
        self.accept("c1", "term_c1", SESSION, "--codex-home", self.other_home)
        self.set_terminals([self.lead_tab], worktrees=[self.lead])
        self.ok("resume", "c1")
        self.assertEqual(self.created()[0][1], "cd %s && CODEX_HOME='%s' codex resume %s" % (self.work, self.other_home, SESSION))

    def test_accept_again_keeps_folder_of_same_session(self):
        self.set_terminals([{"handle": "term_new", "worktreePath": self.lead, "agentIdentity": "codex", "title": "c1"}])
        self.assertEqual(self.accept("c1", "term_new", SESSION)["child"]["folder"], self.work)
        self.assertEqual(self.accept("c1", "term_new", OTHER_SESSION)["child"]["folder"], self.lead)


class OrcaPathTest(Case):
    def test_finds_orca_on_path_without_override(self):
        bin_dir = os.path.join(self.top, "bin")
        os.makedirs(bin_dir)
        os.symlink(self.orca, os.path.join(bin_dir, "orca"))
        out = self.ok("list", CODEX_CODEX_ORCA=None, PATH=bin_dir + os.pathsep + self.env.get("PATH", ""))
        self.assertEqual(out["children"], [])
        self.accept()
        self.ok("list", CODEX_CODEX_ORCA=None, PATH=bin_dir + os.pathsep + self.env.get("PATH", ""))
        self.assertEqual(self.calls()[-1]["argv"], ["terminal", "list", "--json"])


class SourceTest(unittest.TestCase):
    """경계 1·7 — 다른 플러그인을 import·경로로 가리키지 않고, 부모 세션에 밀어 넣는 훅이 없다."""

    OTHERS = ("place", "agents", "tasks", "coding-tools", "runbook", "duties")
    FOREIGN_PACKAGES = ("agent", "agent_auth", "agent_home", "task", "duty", "coding_job", "guard", "workspace", "machines")

    def sources(self):
        for folder, _, files in os.walk(PACKAGE):
            for name in files:
                if name.endswith(".py"):
                    path = os.path.join(folder, name)
                    with open(path, encoding="utf-8") as f:
                        yield path, f.read()

    def test_imports_only_own_package_and_stdlib(self):
        for path, text in self.sources():
            for node in ast.walk(ast.parse(text)):
                names = []
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom):
                    names = [node.module or ""]
                for name in names:
                    self.assertNotIn(name.split(".")[0], self.FOREIGN_PACKAGES + ("libs",), path)

    def test_no_other_plugin_names_as_strings(self):
        for path, text in self.sources():
            for node in ast.walk(ast.parse(text)):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    self.assertNotIn(node.value, self.OTHERS, path)

    def test_no_hooks(self):
        self.assertFalse(os.path.exists(os.path.join(PLUGIN_DIR, "src", "hooks")))
        with open(os.path.join(PLUGIN_DIR, ".claude-plugin", "plugin.json")) as f:
            self.assertNotIn("hooks", json.load(f))


if __name__ == "__main__":
    unittest.main()
