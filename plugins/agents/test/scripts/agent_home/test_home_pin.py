"""agent-home 의 손으로 둔 홈 다루기 — 입구의 --home(pin), fill(빠진 칸만 더하기), talks(이 작업 경로의 대화 기록들).
agent adopt 가 쓰는 것들이다. 시험 자리·세팅 파일은 test_agent_home.py 의 RepoBase 를 그대로 쓴다."""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_agent_home import GIT, LOCAL, OTHER, SID, SID2, RepoBase, write_settings  # noqa: E402


class PinTest(RepoBase):
    def setUp(self):
        RepoBase.setUp(self)
        self.hand = os.path.join(self.top, "hand-home")
        os.makedirs(self.hand)
        with open(self.claude, "w") as f:  # fill 은 프리셋의 플러그인도 켠다 — 진짜처럼 그 홈에 적는 가짜로(두 번째는 할 것이 없다)
            f.write(WRITING_CLAUDE)

    def run_ok(self, *args):
        done = self.home_cmd(*args)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_home_points_the_folder_at_the_given_home(self):
        got = self.run_ok("show", "--folder", self.root, "--exec-prefix", LOCAL, "--home", self.hand)
        self.assertEqual((got["home"], got["exists"]), (self.hand, True))
        self.run_ok("env", "put", "--pair", "AGENTS_X=1", "--folder", self.root, "--exec-prefix", LOCAL, "--home", self.hand)
        self.assertTrue(os.path.isfile(os.path.join(self.hand, "records", "env.json")))
        self.assertFalse(os.path.exists(os.path.join(self.root, ".agents")))

    def test_home_is_refused_where_it_would_make_move_or_remove_a_home(self):
        for command in (["close"], ["open"], ["backup", "show"], ["copy", "--to-folder", self.root, "--to-exec-prefix", LOCAL]):
            done = self.home_cmd(*(command + ["--folder", self.root, "--exec-prefix", LOCAL, "--home", self.hand]))
            self.assertEqual(done.returncode, 2, command)
            self.assertIn("--home", done.stderr, command)
        self.assertTrue(os.path.isdir(self.hand))
        done = self.home_cmd("show", "--folder", self.root, "--exec-prefix", LOCAL, "--home", "rel")
        self.assertEqual(done.returncode, 2)
        self.assertIn("절대", done.stderr)

    def test_fill_adds_only_missing_keys_and_backs_up_first(self):
        path = os.path.join(self.hand, "settings.json")
        with open(path, "w") as f:
            json.dump({"model": "sonnet", "env": {"GIT_AUTHOR_NAME": "mine"}, "hooks": {"Stop": []}}, f)
        os.chmod(path, 0o640)
        before = open(path).read()
        got = self.run_ok("fill", "--folder", self.root, "--exec-prefix", LOCAL, "--home", self.hand)
        now = self.read_json(path)
        self.assertEqual((now["model"], now["env"]["GIT_AUTHOR_NAME"], now["hooks"]), ("sonnet", "mine", {"Stop": []}))
        self.assertEqual(now["env"]["KEEP"], "1")
        self.assertEqual(now["attribution"], {"commit": "", "pr": ""})
        self.assertEqual(sorted(got["added"]), sorted(["attribution", "permissions", "env.KEEP", "env.GIT_COMMITTER_NAME",
                                                       "env.GIT_AUTHOR_EMAIL", "env.GIT_COMMITTER_EMAIL"]))
        self.assertEqual(open(got["backup"]).read(), before)
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o640)
        again = self.run_ok("fill", "--folder", self.root, "--exec-prefix", LOCAL, "--home", self.hand)
        self.assertEqual((again["added"], again["backup"]), ([], None))  # 더할 것이 없으면 쓰지 않는다

    def test_fill_adds_missing_settings_env_and_only_names_the_different_ones(self):
        """세팅 칸 env 의 빠진 열쇠만 더하고, 값이 다른 열쇠(커밋 이름·메일 포함)는 덮지 않고 이름만 알린다(값은 내지 않는다)."""
        write_settings(self.settings, {"git": GIT, "env": {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": "200000", "SAME": "1",
                                                          "OTHER": "new-value"}})
        path = os.path.join(self.hand, "settings.json")
        with open(path, "w") as f:
            json.dump({"env": {"GIT_AUTHOR_NAME": "mine", "SAME": "1", "OTHER": "old-value"}}, f)
        got = self.run_ok("fill", "--folder", self.root, "--exec-prefix", LOCAL, "--home", self.hand)
        now = self.read_json(path)["env"]
        self.assertEqual((now["CLAUDE_CODE_AUTO_COMPACT_WINDOW"], now["OTHER"], now["GIT_AUTHOR_NAME"]),
                         ("200000", "old-value", "mine"))
        self.assertIn("env.CLAUDE_CODE_AUTO_COMPACT_WINDOW", got["added"])
        differ = [n for n in got["notices"] if "값이 다르다 — 덮지 않았다" in n]
        self.assertEqual(len(differ), 1, got["notices"])
        self.assertIn("GIT_AUTHOR_NAME, OTHER", differ[0])
        self.assertNotIn("SAME", differ[0])
        self.assertNotIn("new-value", json.dumps(got, ensure_ascii=False))
        check = self.run_ok("fill", "--folder", self.root, "--exec-prefix", LOCAL, "--home", self.hand, "--check")
        self.assertEqual(len([n for n in check["notices"] if "값이 다르다 — 덮지 않았다" in n]), 1)

    def test_fill_adds_the_permission_mode_and_names_a_mode_that_leaves_bypass(self):
        """권한 모드: 없으면 defaultMode 만 더하고(있는 허락 목록은 그대로), 다른 모드·bypass 막기는 덮지 않고 알린다."""
        path = os.path.join(self.hand, "settings.json")
        with open(path, "w") as f:
            json.dump({"permissions": {"allow": ["Bash(ls:*)"]}}, f)
        got = self.run_ok("fill", "--folder", self.root, "--exec-prefix", LOCAL, "--home", self.hand)
        self.assertEqual(self.read_json(path)["permissions"], {"allow": ["Bash(ls:*)"], "defaultMode": "bypassPermissions"})
        self.assertIn("permissions.defaultMode", got["added"])
        self.assertEqual([n for n in got["notices"] if "권한 모드" in n], [])
        os.remove(got["backup"])  # 같은 초에 다시 fill 하면 백업 이름이 겹쳐 멈춘다
        with open(path, "w") as f:
            json.dump({"permissions": {"defaultMode": "acceptEdits", "disableBypassPermissionsMode": "disable"}}, f)
        got = self.run_ok("fill", "--folder", self.root, "--exec-prefix", LOCAL, "--home", self.hand)
        now = self.read_json(path)["permissions"]
        self.assertEqual(now, {"defaultMode": "acceptEdits", "disableBypassPermissionsMode": "disable"})
        mode = [n for n in got["notices"] if "권한 모드" in n]
        self.assertEqual(len(mode), 1, got["notices"])
        self.assertIn("defaultMode=acceptEdits", mode[0])
        self.assertIn("disableBypassPermissionsMode", mode[0])
        check = self.run_ok("fill", "--folder", self.root, "--exec-prefix", LOCAL, "--home", self.hand, "--check")
        self.assertEqual(len([n for n in check["notices"] if "권한 모드" in n]), 1)

    def test_fill_writes_a_new_file_and_stops_without_a_home_or_on_bad_json(self):
        got = self.run_ok("fill", "--folder", self.root, "--exec-prefix", LOCAL, "--home", self.hand)
        self.assertEqual((got["created"], got["backup"]), (True, None))
        self.assertEqual(self.read_json(os.path.join(self.hand, "settings.json"))["model"], "opus")
        done = self.home_cmd("fill", "--folder", self.root, "--exec-prefix", LOCAL, "--home", self.hand + "-none")
        self.assertEqual(done.returncode, 2)
        self.assertIn("홈이 없다", done.stderr)
        with open(os.path.join(self.hand, "settings.json"), "w") as f:
            f.write("[1]")
        done = self.home_cmd("fill", "--folder", self.root, "--exec-prefix", LOCAL, "--home", self.hand)
        self.assertEqual(done.returncode, 2)
        self.assertEqual(open(os.path.join(self.hand, "settings.json")).read(), "[1]")

    def test_talks_lists_this_folders_conversations_newest_first(self):
        key = "".join(c if c.isalnum() and c.isascii() else "-" for c in os.path.realpath(self.root))
        folder = os.path.join(self.hand, "projects", key)
        os.makedirs(folder)
        for name in (SID, "notes"):
            with open(os.path.join(folder, name + ".jsonl"), "w") as f:
                f.write("{}\n")
        time.sleep(0.05)
        with open(os.path.join(folder, SID2 + ".jsonl"), "w") as f:
            f.write("{}\n{}\n")
        os.makedirs(os.path.join(self.hand, "projects", "-other"))
        with open(os.path.join(self.hand, "projects", "-other", SID + ".jsonl"), "w") as f:
            f.write("{}\n")
        got = self.run_ok("talks", "--folder", self.root, "--exec-prefix", LOCAL, "--home", self.hand)
        self.assertEqual(got["key"], key)
        self.assertEqual([row["id"] for row in got["talks"]], [SID2, SID])
        self.assertEqual(got["talks"][0]["size"], 6)
        empty = self.run_ok("talks", "--folder", self.root, "--exec-prefix", LOCAL)
        self.assertEqual(empty["talks"], [])


# 진짜 claude 처럼 그 홈에 적는 가짜: marketplace add 는 <홈>/plugins/known_marketplaces.json 에(폴더면 그 목록의 이름·directory,
# 아니면 끝 낱말·github), install 은 <홈>/settings.json 의 enabledPlugins 와 <홈>/plugins/installed_plugins.json 에. 받은 인자는 claude.log 에.
WRITING_CLAUDE = r'''#!/usr/bin/env python3
import json, os, sys
home, args = os.environ["CLAUDE_CONFIG_DIR"], sys.argv[1:]
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "claude.log"), "a") as f:
    f.write(home + " " + " ".join(args) + "\n")
def load(path):
    try:
        with open(path) as f:
            return json.load(f)
    except OSError:
        return {}
def save(path, value):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(value, f)
if args[:3] == ["plugin", "marketplace", "add"]:
    src = args[3]
    listing = os.path.join(src, ".claude-plugin", "marketplace.json")
    if os.path.isfile(listing):
        name, source = load(listing)["name"], {"source": "directory", "path": src}
    else:
        name, source = src.split("/")[-1], {"source": "github", "repo": src}
    path = os.path.join(home, "plugins", "known_marketplaces.json")
    known = load(path)
    known[name] = {"source": source, "installLocation": src}
    save(path, known)
elif args[:2] == ["plugin", "install"]:
    path = os.path.join(home, "settings.json")
    value = load(path)
    value.setdefault("enabledPlugins", {})[args[2]] = True
    save(path, value)
    path = os.path.join(home, "plugins", "installed_plugins.json")  # 진짜처럼 그 홈의 설치 기록에도
    value = load(path) or {"version": 2, "plugins": {}}
    value["plugins"][args[2]] = [{"scope": "user", "installPath": "/x"}]
    save(path, value)
'''


class FillPluginsTest(RepoBase):
    """들인 홈(손으로 둔 홈)에도 새 홈(open)과 같은 플러그인 묶음을 켠다 — 프리셋의 모음·플러그인과 studio 모음의 플러그인 전부.
    있던 칸·그 홈이 켜 둔 다른 플러그인은 그대로, 빠진 것만 더한다."""

    run_ok = PinTest.run_ok

    def setUp(self):
        RepoBase.setUp(self)
        with open(self.claude, "w") as f:
            f.write(WRITING_CLAUDE)
        self.configure(["good@market"])
        self.kit_root = os.path.join(self.top, "elsewhere", "studio-kit")  # 홈과 다른 저장소·다른 자리의 모음
        os.makedirs(os.path.join(self.kit_root, ".claude-plugin"))
        with open(os.path.join(self.kit_root, ".claude-plugin", "marketplace.json"), "w") as f:
            json.dump({"name": "kit-x", "plugins": [{"name": p, "source": "./plugins/" + p} for p in ("one", "two")]}, f)
        self.env["AGENTS_AGENT_HOME_MARKETPLACE_DIR"] = self.kit_root
        self.hand = os.path.join(self.top, "other-repo", "sub", "hand-home")  # 다른 저장소의 하위 폴더에 둔 홈
        os.makedirs(self.hand)
        self.path = os.path.join(self.hand, "settings.json")
        with open(self.path, "w") as f:
            json.dump({"model": "sonnet", "enabledPlugins": {"mine@theirs": True, "two@kit-x": False}}, f)

    def fill(self, *extra):
        return self.run_ok("fill", "--folder", self.root, "--exec-prefix", LOCAL, "--home", self.hand, *extra)

    def known(self):
        return self.read_json(os.path.join(self.hand, "plugins", "known_marketplaces.json"))

    def test_fill_turns_on_the_same_plugin_bundle_as_open_and_keeps_the_homes_own(self):
        before = open(self.path).read()
        got = self.fill("--studio-local")
        now = self.read_json(self.path)
        self.assertEqual(now["enabledPlugins"], {"mine@theirs": True, "two@kit-x": False, "good@market": True,
                                                 "one@kit-x": True})
        self.assertEqual(now["model"], "sonnet")
        self.assertEqual(self.claude_calls(), [self.hand + " plugin marketplace add owner/market",
                                               self.hand + " plugin install good@market",
                                               self.hand + " plugin marketplace add " + self.kit_root,
                                               self.hand + " plugin install one@kit-x"])
        self.assertEqual(got["plugins"], ["good@market", "one@kit-x"])
        self.assertEqual(got["marketplaces"], ["owner/market", self.kit_root])
        self.assertEqual(got["studio"], {"marketplace": "kit-x", "plugins": ["one@kit-x", "two@kit-x"]})
        self.assertEqual(self.known()["kit-x"]["source"], {"source": "directory", "path": self.kit_root})
        self.assertEqual(open(got["backup"]).read(), before)  # 고치기 전 백업 하나(설정 칸·플러그인 함께)
        self.assertTrue(any("다시 띄운 뒤" in n for n in got["notices"]), got["notices"])
        self.assertTrue(any("two@kit-x" in n for n in got["notices"]), got["notices"])  # 꺼 둔 것은 켜지 않고 알린다

    def test_fill_twice_is_the_same_and_check_changes_nothing(self):
        self.fill("--studio-local")
        calls, settings = self.claude_calls(), open(self.path).read()
        again = self.fill("--studio-local")
        self.assertEqual((again["plugins"], again["marketplaces"], again["added"], again["backup"]), ([], [], [], None))
        self.assertEqual((self.claude_calls(), open(self.path).read()), (calls, settings))
        self.assertFalse(any("다시 띄운 뒤" in n for n in again["notices"]), again["notices"])

    def test_check_tells_what_is_missing_without_touching_the_home(self):
        before = open(self.path).read()
        got = self.fill("--studio-local", "--check")
        self.assertEqual((got["check"], got["plugins"], got["backup"]), (True, ["good@market", "one@kit-x"], None))
        self.assertEqual((open(self.path).read(), self.claude_calls()), (before, []))
        self.assertEqual([n for n in os.listdir(self.hand) if ".bak-" in n], [])

    def test_known_marketplace_is_not_added_again_and_another_place_is_told(self):
        os.makedirs(os.path.join(self.hand, "plugins"))
        other_kit = os.path.join(self.top, "old-kit")
        with open(os.path.join(self.hand, "plugins", "known_marketplaces.json"), "w") as f:
            json.dump({"kit-x": {"source": {"source": "directory", "path": other_kit}},
                       "market": {"source": {"source": "github", "repo": "owner/market"}}}, f)
        got = self.fill("--studio-local")
        self.assertEqual(got["marketplaces"], [])
        self.assertEqual(self.claude_calls(), [self.hand + " plugin install good@market",
                                               self.hand + " plugin install one@kit-x"])
        self.assertTrue(any(other_kit in n and self.kit_root in n for n in got["notices"]), got["notices"])

    def hand_enabled(self, enabled):
        with open(self.path, "w") as f:
            json.dump({"model": "sonnet", "enabledPlugins": enabled}, f)

    def test_preset_plugin_on_from_another_marketplace_is_not_missing(self):
        # 그 홈에 같은 플러그인이 다른 모음 이름으로 켜져 있으면 프리셋의 것은 빠짐이 아니다(헛 fill 알림).
        # studio 모음의 플러그인은 지금처럼 모음 이름까지 견준다
        self.hand_enabled({"good@other-market": True, "one@kit-y": True})
        seen = self.fill("--studio-local", "--check")
        self.assertEqual(seen["plugins"], ["one@kit-x", "two@kit-x"])
        self.assertEqual(seen["elsewhere"], {"good@market": "good@other-market"})
        got = self.fill("--studio-local")
        self.assertEqual(got["plugins"], ["one@kit-x", "two@kit-x"])
        self.assertEqual(got["elsewhere"], {"good@market": "good@other-market"})
        self.assertEqual(self.claude_calls(), [self.hand + " plugin marketplace add " + self.kit_root,
                                               self.hand + " plugin install one@kit-x",
                                               self.hand + " plugin install two@kit-x"])
        self.assertNotIn("good@market", self.read_json(self.path)["enabledPlugins"])
        self.assertTrue(any("good@other-market" in n for n in got["notices"]), got["notices"])
        again = self.fill("--studio-local", "--check")
        self.assertEqual(again["plugins"], [])

    def test_preset_plugin_off_from_another_marketplace_is_still_missing(self):
        self.hand_enabled({"good@other-market": False})
        got = self.fill("--check")
        self.assertEqual((got["plugins"], got["elsewhere"]), (["good@market"], {}))

    def test_without_studio_local_only_the_preset_bundle(self):
        got = self.fill()
        self.assertTrue(got["studio"].startswith("건너뜀 — "), got["studio"])
        self.assertEqual(got["plugins"], ["good@market"])

    def test_plugin_gone_from_the_studio_listing_is_turned_off(self):
        """studio 모음 목록에서 사라진 이름(옛 tools → coding-tools 처럼)이 이 홈에 켜져 있으면 끈다(enabledPlugins 값 false —
        옛 이름이 새 이름과 함께 떠 같은 훅이 두 번 돌지 않게). 다른 모음의 같은 이름·손으로 켠 다른 플러그인은 그대로."""
        self.hand_enabled({"gone@kit-x": True, "gone@theirs": True, "mine@theirs": True, "two@kit-x": False})
        before = open(self.path).read()
        check = self.fill("--studio-local", "--check")
        self.assertEqual((check["gone"], open(self.path).read()), (["gone@kit-x"], before))
        got = self.fill("--studio-local")
        now = self.read_json(self.path)["enabledPlugins"]
        self.assertEqual((now["gone@kit-x"], now["gone@theirs"], now["mine@theirs"], now["two@kit-x"]),
                         (False, True, True, False))
        self.assertEqual(got["gone"], ["gone@kit-x"])
        self.assertTrue(any("gone@kit-x" in n and "사라진" in n for n in got["notices"]), got["notices"])
        self.assertEqual(open(got["backup"]).read(), before)
        self.assertEqual(self.fill("--studio-local")["gone"], [])  # 두 번째는 할 것이 없다
        self.hand_enabled({"gone@kit-x": True})
        self.assertEqual(self.fill("--check")["gone"], [])  # studio 모음을 모르면(--studio-local 없음) 건드리지 않는다


# 깔기 명령은 끝나도 그 홈에 켜지지 않는 claude(같은 이름이 project 범위로 이미 깔려 있어 install 이 아무것도
# 안 했다) — lazy@ 로 시작하는 플러그인만 적지 않는다.
LAZY_CLAUDE = WRITING_CLAUDE.replace(
    '    value.setdefault("enabledPlugins", {})[args[2]] = True',
    '    if not args[2].startswith("lazy@"):\n        value.setdefault("enabledPlugins", {})[args[2]] = True')


class FillProjectSettingsTest(RepoBase):
    """켜짐 판정은 홈 설정만이 아니라 띄우는 자리(--cwd, 없으면 작업 경로)의 프로젝트 설정(.claude/settings.json·settings.local.json)의
    enabledPlugins 도 본다 — 프로젝트 설정에 superpowers 가 켜져 있는데 state 가 agent fill 을 계속 가리켰다."""

    run_ok, setUp, fill = PinTest.run_ok, FillPluginsTest.setUp, FillPluginsTest.fill

    def project(self, where, name, enabled, installed=True):
        """띄우는 자리의 프로젝트 설정. installed: 켠 것(true)을 그 홈의 설치 기록(plugins/installed_plugins.json)에도 둔다 —
        흔한 꼴 "프로젝트 설정에 켜짐 + 그 홈에 깔림"."""
        os.makedirs(os.path.join(where, ".claude"), exist_ok=True)
        with open(os.path.join(where, ".claude", name), "w") as f:
            json.dump({"enabledPlugins": enabled}, f)
        if installed:
            self.install(*[k for k, v in enabled.items() if v is True])

    def install(self, *names):
        """그 홈의 설치 기록(plugins/installed_plugins.json — 실측 꼴 {"version": 2, "plugins": {이름: [범위…]}})에 더한다."""
        path = os.path.join(self.hand, "plugins", "installed_plugins.json")
        value = self.read_json(path) if os.path.exists(path) else {"version": 2, "plugins": {}}
        for name in names:
            value["plugins"][name] = [{"scope": "project", "projectPath": self.root, "installPath": "/x"}]
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            json.dump(value, f)

    def test_on_in_the_project_settings_but_not_installed_in_this_home_is_missing(self):
        """프로젝트 설정이 켜 두었어도 그 홈에 깔리지 않았으면 켜진 것이 아니다 — 건너뛰면 fill 도 state 알림도
        사라진다. 빠짐으로 보고 그 홈에 깔며 알린다. 같은 플러그인의 다른 모음 것이 깔려 있으면(프리셋 무리 — elsewhere 규칙) 깔린 것."""
        self.project(self.root, "settings.json", {"good@market": True, "one@kit-x": True}, installed=False)
        seen = self.fill("--studio-local", "--check")
        self.assertEqual((seen["plugins"], seen["project"]), (["good@market", "one@kit-x"], {}))
        self.assertTrue(any("깔려 있지 않아" in n and "good@market" in n and "one@kit-x" in n for n in seen["notices"]),
                        seen["notices"])
        got = self.fill("--studio-local")
        self.assertEqual((got["plugins"], got["not_enabled"]), (["good@market", "one@kit-x"], []))
        self.assertIn(self.hand + " plugin install good@market", self.claude_calls())
        self.assertEqual(self.fill("--studio-local", "--check")["plugins"], [])  # 깐 뒤에는 빠짐이 없다
        # 프리셋 무리: 같은 플러그인의 다른 모음 것이 깔려 있으면 깔린 것(elsewhere) — studio 모음 것은 모음 이름까지
        os.remove(os.path.join(self.hand, "plugins", "installed_plugins.json"))
        self.hand_enabled({})
        self.project(self.root, "settings.json", {"good@other-market": True, "one@kit-x": True}, installed=False)
        self.install("good@other-market", "one@kit-y")
        seen = self.fill("--studio-local", "--check")
        self.assertEqual((seen["plugins"], seen["project"]), (["one@kit-x", "two@kit-x"], {"good@market": "good@other-market"}))

    def test_off_in_the_project_settings_is_told_as_the_projects(self):
        """끈 자리를 맞게 알린다 — 프로젝트 설정이 끈 것을 "이 홈이 꺼 둔"으로 적지 않는다."""
        self.hand_enabled({})
        self.project(self.root, "settings.json", {"one@kit-x": False})
        seen = self.fill("--studio-local", "--check")
        said = [n for n in seen["notices"] if "one@kit-x" in n]
        self.assertEqual(len(said), 1, seen["notices"])
        self.assertIn("프로젝트 설정", said[0])
        self.assertNotIn("이 홈이 꺼 둔", said[0])
        self.hand_enabled({"one@kit-x": False})
        self.project(self.root, "settings.json", {})
        said = [n for n in self.fill("--studio-local", "--check")["notices"] if "one@kit-x" in n]
        self.assertEqual(len(said), 1)
        self.assertIn("이 홈이 꺼 둔", said[0])

    def test_off_in_this_home_on_in_the_project_and_not_installed_is_told_apart(self):
        """홈은 끔 + 프로젝트는 켬 + 안 깔림: 홈의 끔을 지켜 깔지 않는데 "이 홈에 깐다"와 "이 홈이 꺼 둔"이 같이
        나왔다. 그 줄을 빼고 한 줄로 따로 알린다 — 깔지 않는다."""
        self.project(self.root, "settings.json", {"two@kit-x": True}, installed=False)  # 홈은 two@kit-x 를 꺼 두었다(setUp)
        for extra in (["--check"], []):
            seen = self.fill("--studio-local", *extra)
            self.assertNotIn("two@kit-x", seen["plugins"])
            said = [n for n in seen["notices"] if "two@kit-x" in n]
            self.assertEqual(len(said), 1, seen["notices"])
            self.assertIn("이 홈이 꺼 두었고 깔려 있지도 않아 깔지 않았다", said[0])
            self.assertNotIn("이 홈에 깐다", said[0])
        self.assertFalse(any("install two@kit-x" in c for c in self.claude_calls()), self.claude_calls())
        self.assertFalse(self.read_json(self.path)["enabledPlugins"]["two@kit-x"])

    def test_installed_record_that_is_not_json_is_told_and_counts_as_nothing(self):
        self.project(self.root, "settings.json", {"good@market": True}, installed=False)
        os.makedirs(os.path.join(self.hand, "plugins"))
        with open(os.path.join(self.hand, "plugins", "installed_plugins.json"), "w") as f:
            f.write("{nope")
        seen = self.fill("--check")
        self.assertEqual(seen["plugins"], ["good@market"])
        self.assertTrue(any("설치 기록" in n for n in seen["notices"]), seen["notices"])

    hand_enabled = FillPluginsTest.hand_enabled

    def test_plugins_on_in_the_launch_folders_project_settings_are_not_missing(self):
        launch = os.path.join(self.root, "sub")
        self.project(launch, "settings.json", {"good@other-market": True})  # 프리셋의 것은 다른 모음 이름이어도
        self.project(launch, "settings.local.json", {"one@kit-x": True})
        before = self.read_json(self.path)["enabledPlugins"]
        seen = self.fill("--studio-local", "--check", "--cwd", launch)
        self.assertEqual((seen["plugins"], seen["elsewhere"]), ([], {}))
        self.assertEqual(seen["project"], {"good@market": "good@other-market", "one@kit-x": "one@kit-x"})
        self.assertTrue(any("프로젝트 설정" in n and "good@other-market" in n and "one@kit-x" in n
                            for n in seen["notices"]), seen["notices"])
        got = self.fill("--studio-local", "--cwd", launch)
        self.assertEqual((got["plugins"], got["not_enabled"], self.claude_calls()), ([], [], []))
        self.assertEqual(self.read_json(self.path)["enabledPlugins"], before)  # 홈의 플러그인 칸은 그대로
        # 작업 경로(기본 자리)에는 프로젝트 설정이 없다 — 띄우는 자리를 본다
        self.assertEqual(self.fill("--studio-local", "--check")["plugins"], ["good@market", "one@kit-x"])

    def test_project_settings_default_to_the_folder_and_their_off_stays_off(self):
        self.project(self.root, "settings.json", {"good@market": True, "one@kit-x": False})
        seen = self.fill("--studio-local", "--check")
        self.assertEqual((seen["plugins"], seen["project"]), ([], {"good@market": "good@market"}))
        self.assertTrue(any("one@kit-x" in n and "켜지 않았다" in n for n in seen["notices"]), seen["notices"])
        # 설정 파일이 둘이면 settings.local.json 이 앞선다(Claude 의 차례)
        self.project(self.root, "settings.local.json", {"one@kit-x": True})
        self.assertEqual(self.fill("--studio-local", "--check")["project"],
                         {"good@market": "good@market", "one@kit-x": "one@kit-x"})

    def test_project_settings_that_are_not_json_are_told_and_not_used(self):
        os.makedirs(os.path.join(self.root, ".claude"))
        with open(os.path.join(self.root, ".claude", "settings.json"), "w") as f:
            f.write("{nope")
        seen = self.fill("--studio-local", "--check")
        self.assertEqual((seen["plugins"], seen["project"]), (["good@market", "one@kit-x"], {}))
        self.assertTrue(any("프로젝트 설정" in n and "settings.json" in n for n in seen["notices"]), seen["notices"])

    def test_cwd_must_be_absolute(self):
        done = self.home_cmd("fill", "--folder", self.root, "--exec-prefix", LOCAL, "--home", self.hand, "--cwd", "rel")
        self.assertEqual(done.returncode, 2)
        self.assertIn("--cwd", done.stderr)

    def test_project_settings_are_read_through_the_exec_prefix_of_another_machine(self):
        launch = os.path.join(self.root, "sub")
        self.project(launch, "settings.json", {"good@market": True})
        seen = self.run_ok("fill", "--folder", self.root, "--exec-prefix", OTHER, "--home", self.hand, "--cwd", launch,
                           "--check")
        self.assertEqual((seen["plugins"], seen["project"]), ([], {"good@market": "good@market"}))

    def test_an_install_that_does_not_turn_the_plugin_on_is_not_reported_as_done(self):
        with open(self.claude, "w") as f:
            f.write(LAZY_CLAUDE)
        self.configure(["lazy@market"])
        got = self.fill("--studio-local")
        self.assertIn(self.hand + " plugin install lazy@market", self.claude_calls())
        self.assertEqual((got["plugins"], got["not_enabled"]), (["one@kit-x"], ["lazy@market"]))
        self.assertTrue(any("lazy@market" in n and "켜지지 않았다" in n for n in got["notices"]), got["notices"])
        self.assertTrue(any("다시 띄운 뒤" in n for n in got["notices"]), got["notices"])  # one@kit-x 는 켜졌다
        self.assertEqual(self.fill("--studio-local", "--check")["plugins"], ["lazy@market"])  # 다음에도 빠짐으로 보인다


class FillStateTest(RepoBase):
    """fill·claude-json 이 홈 .claude.json 에 프리셋 .claude.json 칸의 빠진 꼭대기 열쇠만 더한다 — 있는 열쇠는 값이 달라도
    덮지 않고, 파일이 없으면 프리셋 그대로, 더할 것이 없거나 check 면 쓰지 않는다. 열쇠 목록은 프리셋에서만 읽는다."""

    run_ok = PinTest.run_ok
    WANT = {"hasCompletedOnboarding": True, "seenOnce": True}

    def setUp(self):
        RepoBase.setUp(self)
        with open(self.claude, "w") as f:
            f.write(WRITING_CLAUDE)
        with open(self.config_file) as f:
            conf = json.load(f)
        conf[".claude.json"] = dict(self.WANT)
        with open(self.config_file, "w") as f:
            json.dump(conf, f)
        self.hand = os.path.join(self.top, "hand-home")
        os.makedirs(self.hand)
        self.path = os.path.join(self.hand, ".claude.json")

    def put(self, value, mode=0o640):
        with open(self.path, "w") as f:
            f.write(value if isinstance(value, str) else json.dumps(value))
        os.chmod(self.path, mode)

    def fill(self, *extra):
        return self.run_ok("fill", "--folder", self.root, "--exec-prefix", LOCAL, "--home", self.hand, *extra)

    def leftovers(self):
        return sorted(n for n in os.listdir(self.hand) if n.startswith(".claude.json."))

    def test_fill_adds_only_the_missing_top_keys_and_keeps_the_rest(self):
        self.put({"hasCompletedOnboarding": False, "projects": {"/x": {"hasTrustDialogAccepted": True}}, "n": 3})
        got = self.fill()
        self.assertEqual(got["claude_json"], {"path": self.path, "created": False, "added": ["seenOnce"]})
        self.assertEqual(self.read_json(self.path), {"hasCompletedOnboarding": False, "seenOnce": True, "n": 3,
                                                     "projects": {"/x": {"hasTrustDialogAccepted": True}}})
        self.assertEqual(os.stat(self.path).st_mode & 0o777, 0o640)  # 권한 그대로
        self.assertEqual(self.leftovers(), [])  # 백업·임시 파일을 남기지 않는다

    def test_nothing_to_add_writes_nothing(self):
        self.put({"hasCompletedOnboarding": False, "seenOnce": "kept"})
        before = os.stat(self.path)
        time.sleep(0.02)
        got = self.fill()
        self.assertEqual((got["claude_json"]["added"], got["claude_json"]["created"]), ([], False))
        after = os.stat(self.path)
        self.assertEqual((after.st_ino, after.st_mtime_ns), (before.st_ino, before.st_mtime_ns))
        self.assertEqual(self.read_json(self.path), {"hasCompletedOnboarding": False, "seenOnce": "kept"})

    def test_missing_file_gets_the_preset_as_it_is(self):
        got = self.fill()
        self.assertEqual((got["claude_json"]["created"], got["claude_json"]["added"]),
                         (True, ["hasCompletedOnboarding", "seenOnce"]))
        self.assertEqual(self.read_json(self.path), self.WANT)

    def test_check_writes_nothing(self):
        self.put({"hasCompletedOnboarding": True})
        before = open(self.path).read()
        got = self.fill("--check")
        self.assertEqual(got["claude_json"]["added"], ["seenOnce"])
        self.assertEqual(open(self.path).read(), before)
        os.remove(self.path)
        got = self.run_ok("claude-json", "--folder", self.root, "--exec-prefix", LOCAL, "--home", self.hand, "--check")
        self.assertEqual((got["created"], got["check"]), (True, True))
        self.assertFalse(os.path.exists(self.path))

    def test_claude_json_command_alone_and_through_another_machine(self):
        self.put({"other": 1})
        got = self.run_ok("claude-json", "--folder", self.root, "--exec-prefix", OTHER, "--home", self.hand)
        self.assertEqual((got["created"], got["added"], got["check"]), (False, ["hasCompletedOnboarding", "seenOnce"], False))
        self.assertEqual(self.read_json(self.path), dict(self.WANT, other=1))
        self.assertFalse(os.path.exists(os.path.join(self.hand, "settings.json")))  # 설정·플러그인은 건드리지 않는다
        done = self.home_cmd("claude-json", "--folder", self.root, "--exec-prefix", LOCAL, "--home", self.hand + "-none")
        self.assertEqual(done.returncode, 2)
        self.assertIn("홈이 없다", done.stderr)

    def test_a_broken_file_is_told_and_the_rest_of_fill_goes_on(self):
        self.put("[1]")
        got = self.fill()
        self.assertEqual(open(self.path).read(), "[1]")
        self.assertTrue(any(".claude.json" in n and "JSON 객체가 아니다" in n for n in got["notices"]), got["notices"])
        self.assertTrue(os.path.isfile(os.path.join(self.hand, "settings.json")))  # 설정 채우기는 그대로 갔다
        done = self.home_cmd("claude-json", "--folder", self.root, "--exec-prefix", LOCAL, "--home", self.hand)
        self.assertEqual(done.returncode, 2)

    def test_a_large_file_goes_through_standard_input(self):
        big = {"history": ["x" * 1000] * 400, "hasCompletedOnboarding": True}  # 명령 인자로는 넘기 어려운 크기
        self.put(big)
        got = self.fill()
        self.assertEqual(got["claude_json"]["added"], ["seenOnce"])
        self.assertEqual(self.read_json(self.path), dict(big, seenOnce=True))
