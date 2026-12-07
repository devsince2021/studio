"""move --worktree·--hidden — 같은 기기에서 숨은 작업 경로와 관리 워크트리 사이를 옮긴다.

시험 자리·가짜 도구는 agent_base.py(Base·FarBase), 어느 소스가 바뀌면 이 묶음을 도는지는 groups.json.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from agent_base import Base, claude_key  # noqa: E402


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

    def test_a_managed_worktree_with_the_same_name_stops_before_anything(self):
        # 터미널이 같은 이름의 워크트리를 이미 관리한다 — 고치다 만 파일과 걸린 탭이 있다. 말없이 '<이름>-2' 를 만들지 않는다
        self.begun()
        self.git(self.root, "worktree", "add", "-q", "-b", "old/a1", self.new, "tech/main")
        for i in range(4):
            with open(os.path.join(self.new, "f%d.txt" % i), "w") as f:
                f.write("x\n")
        with open(os.path.join(self.bin, "visible"), "a") as f:
            f.write(self.new + "\n")
        with open(os.path.join(self.bin, "tabs"), "a") as f:
            f.write("term_old\t%s\t옛 탭\n" % self.new)
        done = self.agent("move", "a1", "--worktree")
        self.assertEqual(done.returncode, 2, done.stderr)
        for text in (self.new, "old/a1", "term_old", "옛 탭", "4개", "?? f0.txt", "지운 뒤", "다른 이름"):
            self.assertIn(text, done.stderr)
        got = json.loads(done.stdout)
        self.assertEqual((got["name"], got["moved"]), ("a1", False))
        self.assertEqual(got["conflict"], {"path": self.new, "branch": "old/a1",
                                           "tabs": [{"handle": "term_old", "title": "옛 탭"}],
                                           "dirty": {"count": 4, "head": ["?? f0.txt", "?? f1.txt", "?? f2.txt"]}})
        # 아무것도 하지 않았다 — 워크트리를 만들지 않았고, 에이전트는 옛 자리에서 그대로 돈다
        self.assertEqual([c for c in self.orca() if c[:2] == ["worktree", "create"]], [])
        self.assertEqual(self.state(), "idle")
        self.assertEqual(self.ok("info", "a1")["folder"], self.folder)
        self.assertEqual(self.git(self.folder, "symbolic-ref", "--short", "HEAD")[1], "feat/a1")
        self.assertEqual(self.adopted(), {})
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
