"""물려주기·채우기 — 같은 기기 자식 자리에 세팅 파일을 물려주고, 모음이 자란 홈을 fill 로 채운다.

시험 자리·가짜 도구는 agent_base.py(Base·FarBase), 어느 소스가 바뀌면 이 묶음을 도는지는 groups.json.
"""
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from agent_base import Base  # noqa: E402


class HandTest(Base):
    """같은 기기에서도 기준은 '자식 자리에 없으면' — 기기를 견주지 않는다."""

    def disable_tokens(self):
        tokens = json.loads(json.dumps(self.parts["tokens"]))
        for entry in tokens.values():
            entry["policy"]["enabled"] = False
        self.write("tokens", tokens)

    def test_same_machine_without_the_settings_file_gets_it(self):
        os.remove(self.child_settings)
        got = self.ok("start", "a1", "--branch", "feat/a1", "--prompt", "준비")
        self.assertEqual((got["settings"], got["made"]), ("handed", ["workspace", "settings", "home"]))
        self.assertIn("세팅 파일을 자식 자리에 물려주었다(처음 한 번 — 그 뒤는 그 자리에서 따로 관리한다)", got["notices"])
        with open(self.files["settings"], "rb") as f, open(self.child_settings, "rb") as g:
            self.assertEqual(g.read(), f.read())
        self.assertEqual(os.stat(self.child_settings).st_mode & 0o777, 0o600)
        self.ok("stop", "a1", "--force")

    def test_same_machine_failed_start_takes_back_the_handed_file_only(self):
        os.remove(self.child_settings)
        self.disable_tokens()
        done = self.agent("start", "a1", "--branch", "feat/a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("물려준 세팅 파일", done.stderr)
        self.assertFalse(os.path.exists(self.child_settings))
        self.assertTrue(os.path.isdir(os.path.dirname(self.child_settings)))  # 있던 폴더는 남는다

    def test_reading_the_very_file_of_the_child_place_is_present_and_never_taken_back(self):
        # 부모가 읽는 파일이 바로 자식 자리의 파일(같은 실제 경로) — 있음으로 끝나고 자기 자신을 덮거나 치우지 않는다
        self.disable_tokens()  # 실패하는 start — 치우기에 그 파일이 들지 않는지 본다
        self.env["STUDIO_SETTINGS"] = self.child_settings
        shutil.copy(self.files["settings"], self.child_settings)
        with open(self.child_settings, "rb") as f:
            before = f.read()
        done = self.agent("start", "a1", "--branch", "feat/a1")
        self.assertEqual(done.returncode, 2)
        self.assertNotIn("물려준 세팅 파일", done.stderr)
        with open(self.child_settings, "rb") as f:
            self.assertEqual(f.read(), before)

    def test_same_machine_without_the_marketplace_gets_it(self):
        kit = os.path.join(self.top, "kits", "other-kit")
        shutil.copytree(self.local_kit, kit)
        self.git(kit, "init", "-q", "-b", "main")
        self.env["AGENTS_AGENT_HOME_MARKETPLACE_DIR"] = kit
        got = self.ok("start", "a1", "--branch", "feat/a1", "--prompt", "준비")
        target = os.path.join(self.projects, "other-kit")
        self.assertEqual((got["studio"], got["made"]), ("handed", ["workspace", "home", "studio"]))
        self.assertIn("모음을 자식 자리에 물려주었다(%s)" % target, got["notices"])
        self.assertTrue(os.path.isfile(os.path.join(target, ".claude-plugin", "marketplace.json")))
        self.assertFalse(os.path.exists(os.path.join(target, ".git")))
        self.ok("stop", "a1", "--force")

    def test_start_fences_before_launch_and_a_bad_area_stops_before_anything(self):
        self.set_agent({"areas": {"a1": {"paths": ["../out"]}}})
        done = self.agent("start", "a1", "--branch", "feat/a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("agents.agent.areas", done.stderr)
        self.assertFalse(os.path.exists(self.folder))
        report = json.loads(self.agent("config", "check").stdout)
        self.assertEqual(report["areas"], {"a1": "꼴 틀림"})
        self.set_agent({"areas": {"a1": {"paths": ["src"], "root_guides": False, "more": 1}}})
        self.assertIn("more", " ".join(json.loads(self.agent("config", "check").stdout)["problems"]))
        self.set_agent({"areas": {"a1": {"paths": ["src"]}}})
        started = self.ok("start", "a1", "--branch", "feat/a1", "--prompt", "준비")
        self.assertTrue(started["fence"]["deny"]["added"] > 0, started["fence"])
        self.assertTrue(any("없다" in n and "src" in n for n in started["notices"]), started["notices"])
        with open(os.path.join(self.home, "settings.json")) as f:
            self.assertIn("Read(/%s/.git)" % self.folder, json.load(f)["permissions"]["deny"])
        self.ok("stop", "a1", "--force")

    def test_area_forms_per_tool_paths_and_deny_are_checked(self):
        good = {"paths": {"Read": ["src"], "Edit": ["src/a"]}, "deny": {"Read": ["**/.env", "~/.config/x/**", "/etc/k"],
                                                                         "Edit": [".agents/home/claude/settings.json"]}}
        self.set_agent({"areas": {"a1": good, "a2": {"deny": {"Edit": ["x"]}}}})
        report = json.loads(self.agent("config", "check").stdout)
        self.assertEqual((report["areas"], report["problems"]), ({"a1": "있음", "a2": "있음"}, []))
        for bad, word in (({"paths": {"Write": ["src"]}}, "Write"),
                          ({"paths": {"Read": ["src"], "Edit": ["web"]}}, "Read"),
                          ({"paths": {"Read": ["src"]}, "tools": ["Read"]}, "tools"),
                          ({"paths": {"Read": []}}, "paths"),
                          ({"deny": {"Read": ["a/../b"]}}, ".."),
                          ({"deny": {"Read": "x"}}, "deny"),
                          ({"deny": {}}, "deny"),
                          ({"tools": ["Read"]}, "paths")):
            self.set_agent({"areas": {"a1": bad}})
            report = json.loads(self.agent("config", "check").stdout)
            self.assertEqual(report["areas"], {"a1": "꼴 틀림"}, bad)
            self.assertIn(word, " ".join(report["problems"]), bad)


class GrownKitTest(Base):
    """플러그인이 만든 홈(start 가 연 홈 — open 이 그때의 모음 플러그인 전부를 켰다)도 모음이 뒤에 자라면 빠진 것이 생긴다.
    agent fill 이 그 홈에도 빠진 것만 더하고, start·restart·state 가 빠진 것을 알린다(저절로 채우지 않는다)."""

    def setUp(self):
        super().setUp()
        self.set_lines("plugin_writes", "1")
        self.listing_path = os.path.join(self.local_kit, ".claude-plugin", "marketplace.json")
        with open(self.listing_path) as f:
            self.listing = json.load(f)
        self.new = self.listing["plugins"][-1]["name"]
        self.grown = "%s@%s" % (self.new, self.listing["name"])
        old = dict(self.listing, plugins=self.listing["plugins"][:-1])  # 모음이 자라기 전 — 마지막 플러그인이 없다
        with open(self.listing_path, "w") as f:
            json.dump(old, f)
        self.started()
        self.ok("stop", "a1", "--force")
        with open(self.listing_path, "w") as f:  # 모음이 자랐다
            json.dump(self.listing, f)

    def installs(self):
        with open(os.path.join(self.bin, "plugin.seen")) as f:
            return [line.split()[-1] for line in f.read().splitlines() if line.startswith("plugin install")]

    def enabled(self):
        with open(os.path.join(self.home, "settings.json")) as f:
            return json.load(f).get("enabledPlugins") or {}

    def missing_told(self, got):
        return [n for n in got["notices"] if "agent fill a1" in n]

    def test_fill_adds_only_the_plugin_the_kit_grew_and_is_told_until_then(self):
        self.assertNotIn(self.grown, self.enabled())
        told = self.missing_told(self.ok("state", "a1"))
        self.assertTrue(told and self.grown in told[0], told)
        started = self.ok("start", "a1")
        self.assertTrue(self.missing_told(started), started["notices"])
        self.assertTrue(self.missing_told(self.ok("restart", "a1", "--force")))
        self.ok("stop", "a1", "--force")
        before = self.installs()
        got = self.ok("fill", "a1")
        self.assertEqual(got["settings"]["plugins"], [self.grown])
        self.assertEqual(self.installs()[len(before):], [self.grown])
        self.assertIs(self.enabled()[self.grown], True)
        self.assertEqual(got["home"], self.home)
        self.assertTrue(os.path.isfile(got["settings"]["backup"]))
        self.assertTrue(any("다시 띄운 뒤" in n for n in got["notices"]), got["notices"])
        again = self.ok("fill", "a1")
        self.assertEqual((again["settings"]["plugins"], again["settings"]["backup"]), ([], None))
        self.assertEqual(self.installs()[len(before):], [self.grown])
        self.assertEqual(self.missing_told(self.ok("state", "a1")), [])

    def test_a_plugin_turned_off_in_the_made_home_stays_off(self):
        path = os.path.join(self.home, "settings.json")
        with open(path) as f:
            value = json.load(f)
        value["enabledPlugins"][self.grown] = False
        with open(path, "w") as f:
            json.dump(value, f)
        before = self.installs()
        got = self.ok("fill", "a1")
        self.assertEqual(got["settings"]["plugins"], [])
        self.assertEqual(self.installs(), before)
        self.assertIs(self.enabled()[self.grown], False)
        self.assertTrue(any(self.grown in n and "켜지 않았다" in n for n in got["notices"]), got["notices"])
        self.assertEqual(self.missing_told(self.ok("state", "a1")), [])

    def test_nothing_missing_tells_nothing(self):
        with open(self.listing_path, "w") as f:  # 자라기 전 그대로
            json.dump(dict(self.listing, plugins=self.listing["plugins"][:-1]), f)
        self.assertEqual(self.missing_told(self.ok("state", "a1")), [])
        started = self.ok("start", "a1")
        self.assertEqual(self.missing_told(started), [])
        self.ok("stop", "a1", "--force")

    def test_fill_fences_the_area_and_takes_our_entries_back_when_the_area_goes(self):
        os.makedirs(os.path.join(self.folder, "src"), exist_ok=True)
        self.set_agent({"areas": {"a1": {"paths": ["src"], "tools": ["Edit"]}}})
        got = self.ok("fill", "a1")
        path = os.path.join(self.home, "settings.json")
        with open(path) as f:
            deny = json.load(f)["permissions"]["deny"]
        self.assertTrue(got["fence"]["deny"]["added"] > 0 and got["fence"]["areas"] == ["src"], got["fence"])
        self.assertIn("Edit(/%s/.git)" % self.folder, deny)  # 워크트리의 .git 파일 — 영역 밖
        self.assertFalse([d for d in deny if d.startswith("Read(") or "/src" in d or d.endswith("/.agents/**")], deny)
        self.assertTrue(any("영역 울타리" in n for n in got["notices"]), got["notices"])
        record = os.path.join(self.home, "records", "fence.json")
        self.assertTrue(os.path.isfile(record))
        self.set_agent({})
        gone = self.ok("fill", "a1")
        self.assertEqual(gone["fence"]["deny"]["removed"], got["fence"]["deny"]["added"])
        with open(path) as f:
            self.assertNotIn("deny", json.load(f).get("permissions", {}))
        self.assertFalse(os.path.exists(record))

    def test_fill_fences_per_tool_areas_and_extra_deny(self):
        os.makedirs(os.path.join(self.folder, "src", "a"), exist_ok=True)
        home_settings = os.path.relpath(os.path.join(self.home, "settings.json"), self.folder)
        self.set_agent({"areas": {"a1": {"paths": {"Read": ["src"], "Edit": ["src/a"]},
                                         "deny": {"Read": ["**/.env"], "Edit": [home_settings]}}}})
        got = self.ok("fill", "a1")
        with open(os.path.join(self.home, "settings.json")) as f:
            deny = json.load(f)["permissions"]["deny"]
        self.assertEqual(got["fence"]["areas"], ["src", "src/a"])
        self.assertIn("Read(/%s/.git)" % self.folder, deny)
        self.assertFalse([d for d in deny if d.startswith("Read(") and "/src" in d], deny)
        self.assertIn("Read(/%s/**/.env)" % self.folder, deny)
        self.assertIn("Edit(/%s)" % os.path.join(self.home, "settings.json"), deny)
        self.set_agent({})
        self.ok("fill", "a1")
        with open(os.path.join(self.home, "settings.json")) as f:
            self.assertNotIn("deny", json.load(f).get("permissions", {}))

    def test_fill_needs_an_agent_with_a_home(self):
        done = self.agent("fill", "nobody")
        self.assertEqual(done.returncode, 2)
        self.assertIn("nobody", done.stderr)


class StateBeforeLaunchTest(Base):
    """띄우기 직전(start·restart --force — 모든 띄우기가 지나는 up.launch)과 agent fill 이 홈 .claude.json 에 프리셋 칸의 빠진
    꼭대기 열쇠만 더한다 — 있는 열쇠는 덮지 않고, 실패해도 띄우기는 막지 않는다(notices 에 한 줄)."""

    def setUp(self):
        super().setUp()
        self.started()
        self.ok("stop", "a1", "--force")
        with open(self.files["agent-home"]) as f:
            preset = json.load(f)
        preset[".claude.json"] = {"hasCompletedOnboarding": True, "seenOnce": True}  # 프리셋에 1회 안내 열쇠가 늘었다
        self.write("agent-home", preset)
        self.state_path = os.path.join(self.home, ".claude.json")

    def put_state(self, value):
        with open(self.state_path, "w") as f:
            f.write(value if isinstance(value, str) else json.dumps(value))
        os.chmod(self.state_path, 0o640)

    def read_state(self):
        with open(self.state_path) as f:
            return json.load(f)

    def test_start_and_restart_add_only_the_missing_keys_before_launch(self):
        self.put_state({"hasCompletedOnboarding": False, "projects": {"/x": {"a": 1}}})
        started = self.ok("start", "a1")
        self.assertEqual(started["state"], "idle")
        self.assertEqual(self.read_state(), {"hasCompletedOnboarding": False, "projects": {"/x": {"a": 1}},
                                             "seenOnce": True})
        self.assertEqual(os.stat(self.state_path).st_mode & 0o777, 0o640)
        self.assertEqual([n for n in os.listdir(self.home) if n.startswith(".claude.json.")], [])  # 백업·임시 파일 없음
        self.assertFalse([n for n in started["notices"] if ".claude.json" in n], started["notices"])
        self.put_state({"hasCompletedOnboarding": False})
        self.ok("restart", "a1", "--force")
        self.assertEqual(self.read_state(), {"hasCompletedOnboarding": False, "seenOnce": True})
        self.ok("stop", "a1", "--force")

    def test_a_broken_state_file_does_not_stop_the_launch(self):
        self.put_state("[1]")
        started = self.ok("start", "a1")
        self.assertEqual(started["state"], "idle")
        told = [n for n in started["notices"] if ".claude.json" in n]
        self.assertEqual(len(told), 1, started["notices"])
        self.assertIn("그대로 띄움", told[0])
        with open(self.state_path) as f:
            self.assertEqual(f.read(), "[1]")
        self.ok("stop", "a1", "--force")

    def test_agent_fill_adds_the_missing_keys_too(self):
        self.put_state({"hasCompletedOnboarding": True})
        got = self.ok("fill", "a1")
        self.assertEqual(got["settings"]["claude_json"]["added"], ["seenOnce"])
        self.assertEqual(self.read_state(), {"hasCompletedOnboarding": True, "seenOnce": True})
        again = self.ok("fill", "a1")
        self.assertEqual(again["settings"]["claude_json"]["added"], [])
