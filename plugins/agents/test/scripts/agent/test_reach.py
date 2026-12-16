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


class PickTest(test_far.FarBase):
    """reach --pick — 후보 기기를 재어(닿음·단위 여유·부하·필요한 명령) 덜 바쁜 기기를 골라 그 기기의 닿는 법을 낸다. 재기는 가짜 재기
    파일(AGENTS_AGENT_PICK_PROBE_FILE — 기기마다 잰 값 또는 {"error"})로 바꿔 끼운다. 못 고르면 이 기기, 세팅으로 끈다."""

    def probe(self, **machines):
        path = os.path.join(self.top, "probe.json")
        with open(path, "w") as f:
            json.dump(machines, f)
        self.env["AGENTS_AGENT_PICK_PROBE_FILE"] = path

    @staticmethod
    def seen(load1=0.0, cpus=4, held=None, units=None, claude=True):
        return {"cpus": cpus, "load1": load1, "held": held, "units": units, "has": {"claude": claude}}

    def test_picks_the_less_busy_machine(self):
        self.probe(me=self.seen(load1=3.2), far=self.seen(load1=0.4))
        got = self.ok("reach", "--pick", "--need", "claude")
        self.assertEqual((got["machine"], got["local"]), ("far", False))
        self.assertEqual(got["exec_prefix"][0], "ssh")
        picked = got["picked"]
        self.assertEqual((picked["machine"], picked["how"]), ("far", "measured"))
        self.assertEqual([(m["machine"], m["busy"], m["skip"]) for m in picked["measured"]],
                         [("me", 0.8, None), ("far", 0.1, None)])
        self.assertEqual(got["notices"], [picked["why"]])  # 고른 까닭(잰 값) 한 줄
        for word in ("far", "0.1", "me", "0.8"):
            self.assertIn(word, picked["why"])

    def test_tie_goes_by_order_and_units_count(self):
        self.probe(me=self.seen(load1=0.4, held=1, units=2), far=self.seen(load1=0.4, held=0, units=2))
        self.assertEqual(self.ok("reach", "--pick")["machine"], "far")  # 단위 1/2(0.5) > 부하 0.1
        self.probe(me=self.seen(load1=0.4), far=self.seen(load1=0.4))
        self.assertEqual(self.ok("reach", "--pick")["machine"], "me")  # 같으면 차례(세팅에 적힌 차례)
        self.set_agent({"pick": {"machines": ["far", "me"]}})
        self.assertEqual(self.ok("reach", "--pick")["machine"], "far")  # 후보 목록의 차례가 이긴다

    def test_skips_an_unreachable_machine(self):
        self.probe(me=self.seen(load1=3.2), far={"error": "ssh: connect to host 192.0.2.9 port 22: Operation timed out"})
        got = self.ok("reach", "--pick")
        self.assertEqual(got["machine"], "me")
        far = got["picked"]["measured"][1]
        self.assertEqual((far["machine"], far["busy"]), ("far", None))
        self.assertIn("닿지 않음", far["skip"])
        self.assertIn("timed out", got["picked"]["why"])

    def test_skips_a_machine_with_full_units_or_a_missing_command(self):
        self.probe(me=self.seen(load1=3.2), far=self.seen(held=2, units=2))
        got = self.ok("reach", "--pick")
        self.assertEqual(got["machine"], "me")
        self.assertIn("단위", got["picked"]["measured"][1]["skip"])
        self.probe(me=self.seen(load1=3.2), far=self.seen(claude=False))
        got = self.ok("reach", "--pick", "--need", "claude")
        self.assertEqual(got["machine"], "me")
        self.assertIn("claude", got["picked"]["measured"][1]["skip"])

    def test_given_machine_is_not_measured(self):
        self.env["AGENTS_AGENT_PICK_PROBE_FILE"] = os.path.join(self.top, "nope.json")  # 재면 멈출 자리
        got = self.ok("reach", "far")
        self.assertEqual(got["machine"], "far")
        self.assertNotIn("picked", got)
        done = self.agent("reach", "far", "--pick")
        self.assertEqual(done.returncode, 2)  # 둘 다 주면 멈춘다

    def test_all_failing_falls_back_to_this_machine(self):
        self.probe(me={"error": "python3 없음"}, far={"error": "닿지 않음"})
        got = self.ok("reach", "--pick", "--branch", "main")
        self.assertEqual((got["machine"], got["local"]), ("me", True))
        self.assertEqual(got["picked"]["how"], "fallback")
        self.assertEqual(len(got["notices"]), 1)
        self.assertIn("고를 수 있는 기기가 없어", got["notices"][0])
        self.probe(me=self.seen())  # 재기 파일에 없는 기기도 닿지 않은 것으로
        self.assertEqual(self.ok("reach", "--pick")["picked"]["measured"][1]["machine"], "far")

    def test_turned_off_by_settings(self):
        self.env["AGENTS_AGENT_PICK_PROBE_FILE"] = os.path.join(self.top, "nope.json")  # 꺼져 있으면 재지 않는다
        self.set_agent({"pick": {"enabled": False}})
        got = self.ok("reach", "--pick")
        self.assertEqual((got["machine"], got["picked"]["how"], got["notices"]), ("me", "off", []))

    def test_real_probe_reads_load_and_units(self):
        """가짜 재기 파일 없이 — 진짜 재기 한 줄을 그 기기의 실행 앞머리로(가짜 ssh 는 이 기기에서 돈다)."""
        locks = os.path.join(self.top, "slots")
        os.makedirs(os.path.join(locks, "slot1"))
        with open(os.path.join(locks, "slot1", "owner"), "w") as f:
            f.write("1 x\n")
        os.makedirs(os.path.join(locks, "slot2"))  # 주인 없는 자리는 세지 않는다
        units = os.path.join(self.top, "units")
        with open(units, "w") as f:
            f.write("2\n")
        self.set_agent({"pick": {"lock_dir": locks, "units_file": units}})
        got = self.ok("reach", "--pick", "--need", "git")
        for m in got["picked"]["measured"]:
            self.assertEqual((m["held"], m["units"], m["cpus"], m["skip"]), (1, 2, os.cpu_count(), None), m)
            self.assertGreaterEqual(m["busy"], 0.5)
        with open(units, "w") as f:
            f.write("1\n")
        got = self.ok("reach", "--pick")
        self.assertEqual((got["machine"], got["picked"]["how"]), ("me", "fallback"))  # 둘 다 단위 꽉 참

    def test_config_check_tells_a_wrong_pick(self):
        self.set_agent({"pick": {"enabled": True, "machines": ["me", "far"], "lock_dir": "/tmp/x", "units_file": "~/u"}})
        self.assertEqual(self.agent("config", "check").returncode, 0)
        self.set_agent({"pick": {"enabled": "yes", "machines": "me", "lock_dir": 3, "other": 1}})
        done = self.agent("config", "check")
        self.assertEqual(done.returncode, 1, done.stdout)
        said = " ".join(json.loads(done.stdout)["problems"])
        for word in ("pick.enabled", "pick.machines", "pick.lock_dir", "pick.other"):
            self.assertIn(word, said)
