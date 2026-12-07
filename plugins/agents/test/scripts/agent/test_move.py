"""move — 에이전트를 다른 기기로 옮기고, 실패하면 되돌리고, 백업에서 되살린다(restore).

시험 자리·가짜 도구는 agent_base.py(Base·FarBase), 어느 소스가 바뀌면 이 묶음을 도는지는 groups.json.
"""
import json
import os
import shlex
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from agent_base import ENTRY, FarBase, claude_key  # noqa: E402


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
