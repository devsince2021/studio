"""reach — 다른 기기를 준비하고 닿는 법을 낸다.

시험 자리·가짜 도구는 agent_base.py(Base·FarBase), 어느 소스가 바뀌면 이 묶음을 도는지는 groups.json.
"""
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_far  # noqa: E402


class ReachTest(test_far.FarTest):
    """agent reach <기기> [--branch <가지>] — 그 기기를 준비하고(본 저장소·세팅 파일·모음·가지) 닿는 법을 JSON 으로."""

    def here_branch(self, name="lead/x"):
        self.git(self.root, "branch", name, "tech/main")
        self.git(self.root, "checkout", "-q", name)
        self.git(self.root, "commit", "-q", "--allow-empty", "-m", "lead work")
        tip = self.git(self.root, "rev-parse", "HEAD")[1]
        self.git(self.root, "checkout", "-q", "main")
        return tip

    def test_same_machine_needs_nothing(self):
        got = self.ok("reach", "me", "--branch", "main")
        self.assertEqual(got, {"machine": "me", "local": True, "exec_prefix": [], "root": self.root,
                               "marketplace": self.kit,
                               "prepared": {"root": "present", "settings": None, "settings_backup": None,
                                            "marketplace": None, "branch": None},
                               "notices": []})
        again = self.ok("reach", "me", "--hand-settings")  # 이 기기면 부모가 읽는 파일이 바로 그 파일 — 아무것도 하지 않는다
        self.assertEqual((again["prepared"]["settings"], again["prepared"]["settings_backup"], again["notices"]),
                         (None, None, []))

    def test_far_machine_is_prepared_from_the_lead_side(self):
        tip = self.here_branch()
        shutil.move(self.far_root, self.far_root + "-old")
        got = self.ok("reach", "far", "--branch", "lead/x")
        self.assertEqual((got["machine"], got["local"], got["root"], got["marketplace"]),
                         ("far", False, self.far_root, self.far_kit))
        self.assertEqual(got["exec_prefix"][0], "ssh")
        self.assertEqual(got["prepared"], {"root": "created", "settings": "handed", "settings_backup": None,
                                           "marketplace": "sent",
                                           "branch": {"name": "lead/x", "sha": tip, "moved": "new"}})
        self.assertEqual(self.git(self.far_root, "rev-parse", "lead/x")[1], tip)
        self.assertEqual(self.git(self.far_root, "config", "--get", "remote.origin.url")[1], "x")
        with open(self.files["settings"], "rb") as f, open(self.far_settings, "rb") as g:
            self.assertEqual(g.read(), f.read())
        self.assertTrue(os.path.isfile(os.path.join(self.far_kit, ".claude-plugin", "marketplace.json")))
        self.assertFalse(os.path.exists(os.path.join(self.far_folder, ".agents")))  # 홈은 만들지 않는다
        again = self.ok("reach", "far", "--branch", "lead/x")
        self.assertEqual(again["prepared"], {"root": "present", "settings": "present", "settings_backup": None,
                                             "marketplace": "present",
                                             "branch": {"name": "lead/x", "sha": tip, "moved": "same"}})
        self.assertEqual(again["notices"], [])  # 내용이 같으면 조용히
        plain = self.ok("reach", "far")
        self.assertIsNone(plain["prepared"]["branch"])

    def test_sent_marketplace_follows_the_lead_side_version(self):
        """긱은 리드가 관리하므로 리드의 판으로 돈다 — 우리가 보낸 사본은 리드 쪽 모음의 판이 바뀌면 reach 가 다시 보낸다(refreshed)."""
        self.assertEqual(self.ok("reach", "far")["prepared"]["marketplace"], "sent")
        self.assertEqual(self.ok("reach", "far")["prepared"]["marketplace"], "present")
        with open(os.path.join(self.kit, "NEW.txt"), "w") as f:
            f.write("new\n")
        self.git(self.kit, "add", "-A")
        self.git(self.kit, "commit", "-q", "-m", "lead kit moves")
        got = self.ok("reach", "far")
        self.assertEqual((got["prepared"]["marketplace"], got["notices"]), ("refreshed", []))
        self.assertTrue(os.path.isfile(os.path.join(self.far_kit, "NEW.txt")))
        os.remove(os.path.join(self.far_kit, ".studio-sent.json"))  # 표시가 없으면 사람이 둔 것 — 손대지 않는다
        got = self.ok("reach", "far")
        self.assertEqual(got["prepared"]["marketplace"], "present")
        self.assertEqual(got["notices"], ["그 기기의 모음(%s)은 우리가 보낸 사본이 아니라 그대로 쓴다 — 판이 다를 수 있다"
                                          % self.far_kit])

    def grow_parent_settings(self, value):
        """부모가 자기 세팅 파일에 새 칸을 더한다(값은 출력에 나오면 안 되는 글)."""
        with open(self.files["settings"]) as f:
            whole = json.load(f)
        whole["extra"] = {"note": value}
        with open(self.files["settings"], "w") as f:
            json.dump(whole, f)

    def test_hand_settings_rehands_a_changed_copy_with_one_backup(self):
        self.assertEqual(self.ok("reach", "far")["prepared"]["settings"], "handed")
        with open(self.far_settings, "rb") as f:
            first = f.read()
        self.grow_parent_settings("s3cr3t-new")
        done = self.agent("reach", "far")
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        self.assertEqual((got["prepared"]["settings"], got["prepared"]["settings_backup"]), ("present", None))
        self.assertEqual(got["notices"], ["그 기기(far)의 세팅 사본이 부모 것과 다르다 — 다시 물려주려면 "
                                          "`agent reach far --hand-settings`"])
        with open(self.far_settings, "rb") as f:
            self.assertEqual(f.read(), first)  # 저절로 갈지 않는다
        done = self.agent("reach", "far", "--hand-settings")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("s3cr3t", done.stdout + done.stderr)  # 내용은 어디에도 싣지 않는다
        got = json.loads(done.stdout)
        backup = os.path.join(self.far_root, ".claude", "studio.bak.local.json")
        self.assertEqual((got["prepared"]["settings"], got["prepared"]["settings_backup"], got["notices"]),
                         ("rehanded", backup, []))
        with open(self.files["settings"], "rb") as f, open(self.far_settings, "rb") as g:
            self.assertEqual(g.read(), f.read())
        with open(backup, "rb") as f:
            self.assertEqual(f.read(), first)
        self.assertEqual(os.stat(backup).st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(self.far_settings).st_mode & 0o777, 0o600)
        again = self.ok("reach", "far", "--hand-settings")
        self.assertEqual((again["prepared"]["settings"], again["prepared"]["settings_backup"], again["notices"]),
                         ("same", None, []))
        self.assertEqual(sorted(os.listdir(os.path.dirname(self.far_settings))),
                         ["studio.bak.local.json", "studio.local.json"])

    def test_hand_settings_on_a_fresh_machine_just_hands(self):
        got = self.ok("reach", "far", "--hand-settings")
        self.assertEqual((got["prepared"]["settings"], got["prepared"]["settings_backup"]), ("handed", None))

    def test_diverged_or_unknown_stops(self):
        self.here_branch()
        self.git(self.far_root, "branch", "lead/x", "tech/main")
        self.git(self.far_root, "checkout", "-q", "lead/x")
        self.git(self.far_root, "commit", "-q", "--allow-empty", "-m", "far only")
        self.git(self.far_root, "checkout", "-q", "main")
        done = self.agent("reach", "far", "--branch", "lead/x")
        self.assertEqual(done.returncode, 2)
        self.assertIn("갈라졌다", done.stderr)
        done = self.agent("reach", "nowhere")
        self.assertEqual(done.returncode, 2)
        self.assertTrue(done.stderr.startswith("agent: "), done.stderr)
