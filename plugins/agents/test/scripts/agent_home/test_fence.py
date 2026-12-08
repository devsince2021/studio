"""agent-home fence — 영역 울타리(영역 밖을 홈 settings.json 의 permissions.deny·claudeMdExcludes 로 막기, 우리 칸만 갈기).
시험 자리·세팅 파일은 test_agent_home.py 의 RepoBase 를 그대로 쓴다."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_agent_home import LOCAL, OTHER, RepoBase  # noqa: E402


def touch(path, text=""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


class FenceTest(RepoBase):
    def setUp(self):
        RepoBase.setUp(self)
        r = self.root
        for rel in ("CLAUDE.md", "AGENTS.md", ".claude/settings.json", "backend/accounts/a.py", "backend/accounts/CLAUDE.md",
                    "backend/gateway/b.py", "backend/gateway/CLAUDE.md", "backend/build.gradle", "docs/accounts/x.md",
                    "docs/other.md", "web/app.ts", ".agents/tasks/t.md"):
            touch(os.path.join(r, rel))
        self.hand = os.path.join(r, ".agents", "home", "claude")
        os.makedirs(self.hand)
        self.path = os.path.join(self.hand, "settings.json")
        self.record = os.path.join(self.hand, "records", "fence.json")

    def fence(self, *args, prefix=LOCAL):
        done = self.home_cmd("fence", "--folder", self.root, "--exec-prefix", prefix, "--home", self.hand, *args)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def deny(self):
        return self.read_json(self.path).get("permissions", {}).get("deny", [])

    def excludes(self):
        return self.read_json(self.path).get("claudeMdExcludes", [])

    def at(self, rel):
        return os.path.join(self.root, rel)

    def test_denies_every_sibling_of_each_area_ancestor_for_both_tools(self):
        got = self.fence("--area", "backend/accounts", "--area", "docs/accounts/")
        deny = self.deny()
        for rel in ("web/**", "backend/gateway/**", "backend/build.gradle", "docs/other.md", ".agents/tasks/**", ".git/**"):
            for tool in ("Read", "Edit"):
                self.assertIn("%s(/%s)" % (tool, self.at(rel)), deny, rel)
        for bad in ("backend/**", "backend/accounts/**", "docs/**", "docs/accounts/**", ".agents/**", ".agents/home/**",
                    ".agents/home/claude/**"):
            self.assertFalse([d for d in deny if d.endswith("(/%s)" % self.at(bad))], bad)
        self.assertTrue(all(d.startswith(("Read(//", "Edit(//")) for d in deny), deny)
        self.assertEqual(got["areas"], ["backend/accounts", "docs/accounts"])
        self.assertEqual((got["deny"]["added"], got["deny"]["removed"]), (len(deny), 0))
        self.assertEqual(got["notices"][-1].count("더함"), 2)
        self.assertEqual(self.read_json(self.record)["deny"], deny)
        self.assertEqual(os.stat(self.record).st_mode & 0o777, 0o600)
        self.assertIsNone(got["backup"])  # 없던 파일은 백업 없이 새로

    def test_root_guides_stay_readable_by_default_and_outside_guides_are_excluded(self):
        self.fence("--area", "backend/accounts")
        deny, excludes = self.deny(), self.excludes()
        for rel in ("CLAUDE.md", "AGENTS.md", ".claude/**"):
            self.assertNotIn("Read(/%s)" % self.at(rel), deny, rel)
            self.assertIn("Edit(/%s)" % self.at(rel), deny, rel)
            self.assertNotIn(self.at(rel), excludes, rel)
        self.assertIn(self.at("backend/gateway/**"), excludes)
        self.assertIn(self.at("web/**"), excludes)
        self.assertNotIn(self.at("backend/build.gradle"), excludes)  # 지침 파일이 아닌 파일은 막기만
        self.assertFalse([e for e in excludes if "backend/accounts" in e])

    def test_drop_root_guides_excludes_and_denies_ancestor_guides(self):
        self.fence("--area", "backend/accounts", "--drop-root-guides")
        deny, excludes = self.deny(), self.excludes()
        for rel in ("CLAUDE.md", "AGENTS.md", ".claude/**"):
            self.assertIn("Read(/%s)" % self.at(rel), deny, rel)
            self.assertIn(self.at(rel), excludes, rel)

    def test_one_tool_only(self):
        self.fence("--area", "backend/accounts", "--tool", "Edit")
        self.assertTrue(self.deny())
        self.assertFalse([d for d in self.deny() if d.startswith("Read(")])

    def test_keeps_human_entries_and_replaces_only_ours_when_the_area_changes(self):
        human_deny = ["Read(//etc/secret)", "Edit(/%s)" % self.at("web/**")]  # 둘째는 우리도 바라는 칸 — 사람 칸으로 둔다
        human_ex = ["/elsewhere/**"]
        with open(self.path, "w") as f:
            json.dump({"model": "opus", "permissions": {"deny": human_deny, "allow": ["Bash(ls:*)"]},
                       "claudeMdExcludes": human_ex}, f)
        before = open(self.path).read()
        first = self.fence("--area", "backend/accounts")
        self.assertEqual(first["deny"]["human"], 1)
        self.assertEqual(open(first["backup"]).read(), before)
        self.assertNotIn("Edit(/%s)" % self.at("web/**"), self.read_json(self.record)["deny"])
        self.assertIn("Read(/%s)" % self.at("backend/gateway/**"), self.deny())
        second = self.fence("--area", "backend/gateway")
        deny = self.deny()
        self.assertIn("Read(/%s)" % self.at("backend/accounts/**"), deny)
        self.assertNotIn("Read(/%s)" % self.at("backend/gateway/**"), deny)
        self.assertEqual(deny[:2], human_deny)
        self.assertEqual(self.excludes()[0], human_ex[0])
        self.assertEqual((second["deny"]["added"], second["deny"]["removed"]), (2, 2))
        self.assertEqual(self.read_json(self.path)["permissions"]["allow"], ["Bash(ls:*)"])
        again = self.fence("--area", "backend/gateway")
        self.assertEqual((again["changed"], again["backup"], again["notices"]), (False, None, []))

    def test_no_area_removes_ours_drops_empty_keys_and_the_record(self):
        with open(self.path, "w") as f:
            json.dump({"model": "opus", "claudeMdExcludes": ["/elsewhere/**"]}, f)
        self.fence("--area", "backend/accounts")
        got = self.fence()
        now = self.read_json(self.path)
        self.assertNotIn("permissions", now)
        self.assertEqual(now["claudeMdExcludes"], ["/elsewhere/**"])
        self.assertEqual(got["deny"]["added"], 0)
        self.assertTrue(got["deny"]["removed"] > 0)
        self.assertFalse(os.path.exists(self.record))
        nothing = self.fence()
        self.assertEqual((nothing["changed"], nothing["backup"]), (False, None))

    def test_human_duplicate_survives_removing_the_area(self):
        mine = "Read(/%s)" % self.at("web/**")
        with open(self.path, "w") as f:
            json.dump({"permissions": {"deny": [mine]}}, f)
        self.fence("--area", "backend/accounts")
        self.fence()
        self.assertEqual(self.deny(), [mine])

    def test_check_writes_nothing(self):
        got = self.fence("--area", "backend/accounts", "--check")
        self.assertTrue(got["check"] and got["deny"]["added"] > 0)
        self.assertFalse(os.path.exists(self.path))
        self.assertFalse(os.path.exists(self.record))

    def test_missing_area_is_told_and_siblings_still_fenced(self):
        got = self.fence("--area", "backend/billing")
        self.assertTrue([n for n in got["notices"] if "backend/billing" in n and "없다" in n], got["notices"])
        self.assertIn("Read(/%s)" % self.at("backend/accounts/**"), self.deny())

    def test_any_prefix_and_names_needing_escape(self):
        touch(os.path.join(self.root, "odd[1]*", "f"))
        self.fence("--area", "backend/accounts", prefix=OTHER)
        self.assertIn("Read(/%s)" % self.at("odd\\[1\\]\\*/**"), self.deny())

    def test_tool_areas_fence_read_wide_and_edit_narrow(self):
        got = self.fence("--tool-area", "Read=backend", "--tool-area", "Edit=backend/accounts")
        deny = self.deny()
        for rel in ("web/**", "docs/**", ".agents/tasks/**"):
            self.assertIn("Read(/%s)" % self.at(rel), deny, rel)
            self.assertIn("Edit(/%s)" % self.at(rel), deny, rel)
        for rel in ("backend/gateway/**", "backend/build.gradle"):
            self.assertNotIn("Read(/%s)" % self.at(rel), deny, rel)
            self.assertIn("Edit(/%s)" % self.at(rel), deny, rel)
        self.assertNotIn("Read(/%s)" % self.at("backend/**"), deny)
        self.assertIn(self.at("backend/gateway/**"), self.excludes())  # 고치는 영역 밖 지침은 읽어도 불러오지 않는다
        self.assertEqual(len(deny), len(set(deny)))
        self.assertEqual(got["areas"], ["backend", "backend/accounts"])
        self.assertEqual(got["tool_areas"], {"Read": ["backend"], "Edit": ["backend/accounts"]})
        self.assertEqual(self.read_json(self.record)["deny"], deny)

    def test_tool_area_alone_fences_only_that_tool(self):
        self.fence("--tool-area", "Edit=backend/accounts")
        self.assertTrue(self.deny())
        self.assertFalse([d for d in self.deny() if d.startswith("Read(")])

    def test_old_form_output_is_unchanged_by_the_tool_area_path(self):
        self.fence("--area", "backend/accounts")
        old = self.deny()
        same = self.fence("--tool-area", "Read=backend/accounts", "--tool-area", "Edit=backend/accounts")
        self.assertEqual((same["changed"], self.deny()), (False, old))

    def test_extra_deny_entries_are_ours_and_go_with_the_record(self):
        home_settings = os.path.relpath(self.path, self.root)
        self.fence("--area", "backend/accounts", "--deny", "Read=**/.env", "--deny", "Read=**/.env.*",
                   "--deny", "Edit=" + home_settings, "--deny", "Read=~/.config/secret/**", "--deny", "Read=/etc/key")
        deny = self.deny()
        top = self.root.replace("[", "\\[")
        for want in ("Read(/%s/**/.env)" % top, "Read(/%s/**/.env.*)" % top, "Edit(/%s)" % self.path,
                     "Read(~/.config/secret/**)", "Read(//etc/key)"):
            self.assertIn(want, deny)
            self.assertIn(want, self.read_json(self.record)["deny"])
        self.fence("--area", "backend/accounts")
        self.assertNotIn("Read(~/.config/secret/**)", self.deny())
        got = self.fence("--deny", "Edit=" + home_settings)  # 영역 없이 칸만
        self.assertEqual(self.deny(), ["Edit(/%s)" % self.path])
        self.assertEqual(got["areas"], [])
        self.fence()
        self.assertFalse(os.path.exists(self.record))

    def test_bad_tool_area_and_deny_stop_without_writing(self):
        for args in (("--tool-area", "Write=backend"), ("--tool-area", "Read"), ("--tool-area", "Read=../x"),
                     ("--tool-area", "Read=backend/accounts", "--tool-area", "Edit=web"),  # 고치는 영역이 읽는 영역 밖
                     ("--deny", "Read=a/../b"), ("--deny", "Read="), ("--deny", "Bash=x"), ("--deny", "Read=a\nb"),
                     ("--area", "backend", "--tool-area", "Edit=backend/accounts")):
            done = self.home_cmd("fence", "--folder", self.root, "--exec-prefix", LOCAL, "--home", self.hand, *args)
            self.assertEqual(done.returncode, 2, (args, done.stderr))
        self.assertFalse(os.path.exists(self.path))

    def test_bad_input_stops_without_writing(self):
        for area in ("../x", "/abs", "~/x", ".", "a\nb"):
            done = self.home_cmd("fence", "--folder", self.root, "--exec-prefix", LOCAL, "--home", self.hand, "--area", area)
            self.assertEqual(done.returncode, 2, area)
        done = self.home_cmd("fence", "--folder", self.root, "--exec-prefix", LOCAL, "--home", self.hand + "-none",
                             "--area", "backend/accounts")
        self.assertEqual(done.returncode, 2)
        self.assertIn("홈이 없다", done.stderr)
        touch(self.record, "[1]")
        done = self.home_cmd("fence", "--folder", self.root, "--exec-prefix", LOCAL, "--home", self.hand, "--area", "web")
        self.assertEqual(done.returncode, 2)
        self.assertIn("깨졌다", done.stderr)
        self.assertFalse(os.path.exists(self.path))
