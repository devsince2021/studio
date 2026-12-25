import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
SRC = os.path.join(PLUGIN_DIR, "src")
SCRIPTS = os.path.join(SRC, "scripts")  # import 길 — 공용 libs 와 패키지를 이름으로 찾는다
PACKAGE_DIR = os.path.join(SCRIPTS, "agent_home")
ENTRY = os.path.join(PACKAGE_DIR, "main.py")

GIT_ENV = {
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
}

# 진짜 claude 대신 부르는 가짜: 받은 홈과 인자를 적고, 인자에 FAILME 가 있으면 실패한다.
FAKE_CLAUDE = """#!/bin/sh
echo "$CLAUDE_CONFIG_DIR $*" >> "$(dirname "$0")/claude.log"
case "$*" in *FAILME*) echo boom >&2; exit 1;; esac
exit 0
"""

SETTINGS = {"model": "opus", "env": {"GIT_AUTHOR_NAME": "a", "KEEP": "1"}, "attribution": {"commit": "", "pr": ""},
            "permissions": {"defaultMode": "bypassPermissions"}}  # 진짜 프리셋처럼 권한 모드 칸
GIT = {"name": "Home Tester", "email": "home@example.invalid"}
HOME_ENV = {"GIT_AUTHOR_NAME": "Home Tester", "KEEP": "1", "GIT_COMMITTER_NAME": "Home Tester",
            "GIT_AUTHOR_EMAIL": "home@example.invalid", "GIT_COMMITTER_EMAIL": "home@example.invalid"}
OTHERS = {"place": {"machines": {"m": {"host": "192.0.2.1"}}},
          "agents": {"agent-auth": {"tokens": {}}}, "unknown": True}


def write_settings(path, section):
    value = json.loads(json.dumps(OTHERS))
    if section is not None:
        value["agents"]["agent-home"] = section
    with open(path, "w") as f:
        json.dump(value, f)
    os.chmod(path, 0o600)
LOCAL = json.dumps(["sh", "-c"])
# 다른 기기로 가는 앞머리를 흉내: 앞머리가 무엇이든 끝에 한 줄을 붙여 돌린다는 약속만 쓴다.
OTHER = json.dumps(["env", "AGENT_HOME_TEST_HOP=1", "sh", "-c"])
with open(os.path.join(SRC, "rules", "status-map.json"), encoding="utf-8") as _f:
    RULES = json.load(_f)
SID = "0b7f3c1e-5a2d-4c8e-9f10-123456789abc"
SID2 = "1c2d3e4f-0000-4111-8222-abcdefabcdef"
SID3 = "2d3e4f50-1111-4222-8333-bcdefabcdef0"


def call(env, *args):
    return subprocess.run([sys.executable, ENTRY] + list(args), env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.top = os.path.realpath(self.tmp.name)
        self.env = dict(os.environ, **GIT_ENV)
        self.env.pop("CLAUDE_CONFIG_DIR", None)
        self.settings = os.path.join(self.top, "studio.local.json")
        write_settings(self.settings, {"git": GIT})
        self.env["STUDIO_SETTINGS"] = self.settings

    def tearDown(self):
        self.tmp.cleanup()

    def home_cmd(self, *args):
        return call(self.env, *args)

    def git(self, where, *args):
        done = subprocess.run(["git", "-C", where] + list(args), env=dict(os.environ, **GIT_ENV),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        return done.returncode, done.stdout.strip()

    def read_json(self, path):
        with open(path) as f:
            return json.load(f)


class RepoBase(Base):
    def setUp(self):
        Base.setUp(self)
        self.root = os.path.join(self.top, "repo")
        os.makedirs(self.root)
        self.config_file = os.path.join(self.top, "agent-home.json")
        self.claude = os.path.join(self.top, "claude")
        with open(self.claude, "w") as f:
            f.write(FAKE_CLAUDE)
        os.chmod(self.claude, 0o755)
        self.log = os.path.join(self.top, "claude.log")
        self.configure(["good@m"])
        self.env["AGENTS_AGENT_HOME_FILE"] = self.config_file
        self.git(self.root, "init", "-q", "-b", "main")
        self.git(self.root, "commit", "-q", "--allow-empty", "-m", "first")
        self.exclude = os.path.join(self.root, ".git", "info", "exclude")

    def configure(self, plugins):
        with open(self.config_file, "w") as f:
            json.dump({"claude": self.claude, "marketplaces": ["owner/market"], "plugins": plugins,
                       ".claude.json": {"hasCompletedOnboarding": True}, "settings.json": SETTINGS}, f)

    def worktree(self, name):
        folder = os.path.join(self.top, "repo-" + name)
        self.assertEqual(self.git(self.root, "worktree", "add", "-q", "-b", "feat/" + name, folder)[0], 0)
        return folder

    def home_of(self, folder):
        return os.path.join(folder, ".agents", "home", "claude")

    def exclude_lines(self):
        with open(self.exclude) as f:
            return f.read().splitlines()

    def claude_calls(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log) as f:
            return f.read().splitlines()


class OpenShowTest(RepoBase):
    def test_open_makes_home(self):
        folder = self.worktree("w1")
        home = self.home_of(folder)
        done = self.home_cmd("open", "--folder", folder, "--exec-prefix", LOCAL)
        self.assertEqual(done.returncode, 0, done.stderr)
        made = json.loads(done.stdout)
        self.assertEqual((made["folder"], made["home"]), (folder, home))
        self.assertTrue(os.path.isdir(home))
        self.assertIn("/.agents/home/", self.exclude_lines())
        self.assertEqual(self.read_json(os.path.join(home, ".claude.json")),
                         {"hasCompletedOnboarding": True,
                          "projects": {folder: {"hasTrustDialogAccepted": True}}})
        self.assertEqual(self.read_json(os.path.join(home, "settings.json")), dict(SETTINGS, env=HOME_ENV))
        self.assertEqual(self.claude_calls(), [home + " plugin marketplace add owner/market",
                                               home + " plugin install good@m"])
        self.assertEqual(self.git(folder, "status", "--porcelain")[1], "")

    def kit(self, name, plugins):
        """가짜 모음 목록(이름·플러그인을 바꿔 코드에 박지 않았는지 본다) — 그 꼭대기."""
        root = os.path.join(self.top, "kit-" + name)
        os.makedirs(os.path.join(root, ".claude-plugin"))
        with open(os.path.join(root, ".claude-plugin", "marketplace.json"), "w") as f:
            json.dump({"name": name, "plugins": [{"name": p, "source": "./plugins/" + p} for p in plugins]}, f)
        return root

    def test_open_same_machine_adds_the_studio_marketplace_and_all_its_plugins(self):
        root = self.kit("kit-x", ["one", "two", "three"])
        folder = self.worktree("w1")
        home = self.home_of(folder)
        self.env["AGENTS_AGENT_HOME_MARKETPLACE_DIR"] = root
        done = self.home_cmd("open", "--folder", folder, "--exec-prefix", LOCAL, "--studio-local")
        self.assertEqual(done.returncode, 0, done.stderr)
        made = json.loads(done.stdout)
        self.assertEqual(made["studio"], {"marketplace": "kit-x", "plugins": ["one@kit-x", "two@kit-x", "three@kit-x"]})
        self.assertEqual(self.claude_calls(), [home + " plugin marketplace add owner/market",
                                               home + " plugin install good@m",
                                               home + " plugin marketplace add " + root,
                                               home + " plugin install one@kit-x",
                                               home + " plugin install two@kit-x",
                                               home + " plugin install three@kit-x"])
        self.assertEqual(made["done"][-4:], ["모음 kit-x", "플러그인 one@kit-x", "플러그인 two@kit-x",
                                             "플러그인 three@kit-x"])

    def test_open_same_machine_finds_its_own_marketplace(self):
        # 시험용 자리를 주지 않으면 이 패키지 자리에서 계산한다: 플러그인(agents) 꼭대기의 두 단계 위
        root = os.path.dirname(os.path.dirname(PLUGIN_DIR))
        with open(os.path.join(root, ".claude-plugin", "marketplace.json"), encoding="utf-8") as f:
            listing = json.load(f)
        folder = self.worktree("w1")
        done = self.home_cmd("open", "--folder", folder, "--exec-prefix", LOCAL, "--studio-local")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["studio"]["plugins"],
                         ["%s@%s" % (p["name"], listing["name"]) for p in listing["plugins"]])
        self.assertIn(self.home_of(folder) + " plugin marketplace add " + root, self.claude_calls())

    def installed_copy(self, known):
        """설치 사본 꼴: <Claude 홈>/plugins/cache/<모음>/agents/<판>/src 에 이 플러그인의 src 를 복사하고,
        그 Claude 홈의 plugins/known_marketplaces.json 에 known 을 쓴다. 복사한 입구(main.py)를 돌려준다."""
        claude_home = os.path.join(self.top, "caller-home")
        copy = os.path.join(claude_home, "plugins", "cache", "kit-y", "agents", "0.1.6", "src")
        shutil.copytree(SRC, copy, ignore=shutil.ignore_patterns("__pycache__"))
        if known is not None:
            with open(os.path.join(claude_home, "plugins", "known_marketplaces.json"), "w") as f:
                json.dump(known, f)
        return os.path.join(copy, "scripts", "agent_home", "main.py")

    def copy_cmd(self, entry, *args):
        return subprocess.run([sys.executable, entry] + list(args), env=self.env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)

    def test_open_from_an_installed_copy_finds_the_marketplace_from_known_marketplaces(self):
        # 실제로 도는 것은 저장소가 아니라 <Claude 홈>/plugins/cache/<모음>/<플러그인>/<판>/ 사본이다(로컬 모음도 복사된다)
        root = self.kit("kit-y", ["one", "two", "three", "four"])
        entry = self.installed_copy({"kit-y": {"source": {"source": "directory", "path": root},
                                               "installLocation": root},
                                     "other": {"source": {"source": "github", "repo": "o/r"}}})
        folder = self.worktree("w1")
        home = self.home_of(folder)
        self.env.pop("AGENTS_AGENT_HOME_MARKETPLACE_DIR", None)
        done = self.copy_cmd(entry, "open", "--folder", folder, "--exec-prefix", LOCAL, "--studio-local")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["studio"],
                         {"marketplace": "kit-y", "plugins": ["one@kit-y", "two@kit-y", "three@kit-y", "four@kit-y"]})
        self.assertEqual(self.claude_calls()[2:], [home + " plugin marketplace add " + root,
                                                   home + " plugin install one@kit-y",
                                                   home + " plugin install two@kit-y",
                                                   home + " plugin install three@kit-y",
                                                   home + " plugin install four@kit-y"])

    def test_open_from_an_installed_copy_without_a_directory_entry_skips_and_says_where_it_looked(self):
        for known, words in ((None, "known_marketplaces.json"),
                             ({"kit-y": {"source": {"source": "github", "repo": "o/r"}}}, "directory"),
                             ({"kit-z": {"source": {"source": "directory", "path": self.top}}}, "kit-y")):
            with self.subTest(words=words):
                shutil.rmtree(os.path.join(self.top, "caller-home"), True)
                entry = self.installed_copy(known)
                folder = self.worktree("w-" + words.split(".")[0])
                self.env.pop("AGENTS_AGENT_HOME_MARKETPLACE_DIR", None)
                done = self.copy_cmd(entry, "open", "--folder", folder, "--exec-prefix", LOCAL, "--studio-local")
                self.assertEqual(done.returncode, 0, done.stderr)
                studio = json.loads(done.stdout)["studio"]
                self.assertTrue(studio.startswith("건너뜀 — "), studio)
                self.assertIn(words, studio)
                self.assertIn("plugins/cache/kit-y", studio)  # 저장소 꼴로 본 자리도 알린다

    def test_open_skips_studio_on_another_machine_or_without_a_listing(self):
        for extra, env, words in (([], {}, "다른 기기"),
                                  (["--studio-local"], {"AGENTS_AGENT_HOME_MARKETPLACE_DIR": self.top}, "모음 목록")):
            with self.subTest(words=words):
                folder = self.worktree("w-" + words.split()[0])
                self.env.update(env)
                done = self.home_cmd("open", "--folder", folder, "--exec-prefix", LOCAL, *extra)
                self.assertEqual(done.returncode, 0, done.stderr)  # 홈 열기는 실패시키지 않는다
                studio = json.loads(done.stdout)["studio"]
                self.assertTrue(studio.startswith("건너뜀 — "), studio)
                self.assertIn(words, studio)
        self.assertEqual([c.split(" ", 1)[1] for c in self.claude_calls()],
                         ["plugin marketplace add owner/market", "plugin install good@m"] * 2)

    # 다른 자리(--marketplace-dir): 부르는 쪽이 그 기기의 모음 폴더를 정해 준다 — OTHER 앞머리로 다른 기기를 흉내

    def git_kit(self, name, plugins):
        """저장소인 가짜 모음(.git·무시된 파일·추적 안 한 새 파일을 둔다) — 보낼 때 이력·무시된 것은 빠져야 한다."""
        root = self.kit(name, plugins)
        for p in plugins:
            os.makedirs(os.path.join(root, "plugins", p))
            with open(os.path.join(root, "plugins", p, "plugin.txt"), "w") as f:
                f.write(p + "\n")
        with open(os.path.join(root, ".gitignore"), "w") as f:
            f.write("*.local.json\n")
        with open(os.path.join(root, "secret.local.json"), "w") as f:
            f.write("{}\n")
        self.git(root, "init", "-q", "-b", "main")
        self.git(root, "add", ".claude-plugin", ".gitignore")
        self.git(root, "commit", "-q", "-m", "kit")
        return root

    def far_target(self, name):
        far = os.path.join(self.top, "far")
        os.makedirs(far, exist_ok=True)
        return os.path.join(far, name)

    def test_open_sends_the_marketplace_where_it_is_missing_and_installs_from_there(self):
        source = self.git_kit("kit-z", ["one", "two"])
        target = self.far_target("kit-kit-z")
        folder = self.worktree("w1")
        home = self.home_of(folder)
        self.env["AGENTS_AGENT_HOME_MARKETPLACE_DIR"] = source
        done = self.home_cmd("open", "--folder", folder, "--exec-prefix", OTHER, "--marketplace-dir", target)
        self.assertEqual(done.returncode, 0, done.stderr)
        made = json.loads(done.stdout)
        self.assertEqual(made["studio"], {"marketplace": "kit-z", "plugins": ["one@kit-z", "two@kit-z"],
                                          "dir": target, "sent": True})
        self.assertIn("모음 보내기 " + target, made["done"])
        sent = sorted(os.path.relpath(os.path.join(b, n), target) for b, _, names in os.walk(target) for n in names)
        self.assertEqual(sent, [".claude-plugin/marketplace.json", ".gitignore", ".studio-sent.json", "plugins/one/plugin.txt",
                                "plugins/two/plugin.txt"])  # .git·무시된 파일은 가지 않는다, 추적 안 한 새 파일은 간다(표시 파일 더함)
        self.assertEqual([n for n in os.listdir(os.path.dirname(target)) if n.startswith(".")], [])  # 임시 폴더 없음
        self.assertEqual(self.claude_calls()[-3:], [home + " plugin marketplace add " + target,
                                                    home + " plugin install one@kit-z",
                                                    home + " plugin install two@kit-z"])

    def test_open_uses_the_marketplace_already_there_and_sends_nothing(self):
        self.env["AGENTS_AGENT_HOME_MARKETPLACE_DIR"] = self.git_kit("kit-z", ["one", "two"])
        there = self.kit("there", ["three"])  # 그 자리에 이미 있는 모음 — 그 목록을 읽는다
        target = self.far_target("kit-there")
        os.rename(there, target)
        folder = self.worktree("w1")
        home = self.home_of(folder)
        done = self.home_cmd("open", "--folder", folder, "--exec-prefix", OTHER, "--marketplace-dir", target)
        self.assertEqual(done.returncode, 0, done.stderr)
        made = json.loads(done.stdout)
        self.assertEqual(made["studio"], {"marketplace": "there", "plugins": ["three@there"], "dir": target,
                                          "sent": False})
        self.assertFalse(any(d.startswith("모음 보내기") for d in made["done"]))
        self.assertEqual(os.listdir(target), [".claude-plugin"])
        self.assertEqual(self.claude_calls()[-2:], [home + " plugin marketplace add " + target,
                                                    home + " plugin install three@there"])

    def test_open_skips_when_something_else_is_there(self):
        self.env["AGENTS_AGENT_HOME_MARKETPLACE_DIR"] = self.git_kit("kit-z", ["one"])
        target = self.far_target("kit-z")
        os.makedirs(target)
        with open(os.path.join(target, "mine"), "w") as f:
            f.write("x")
        folder = self.worktree("w1")
        done = self.home_cmd("open", "--folder", folder, "--exec-prefix", OTHER, "--marketplace-dir", target)
        self.assertEqual(done.returncode, 0, done.stderr)
        studio = json.loads(done.stdout)["studio"]
        self.assertTrue(studio.startswith("건너뜀 — "), studio)
        self.assertIn("덮지 않는다", studio)
        self.assertEqual(os.listdir(target), ["mine"])

    def test_open_takes_back_the_sent_marketplace_when_a_later_step_fails(self):
        self.env["AGENTS_AGENT_HOME_MARKETPLACE_DIR"] = self.git_kit("kit-z", ["one", "FAILME"])
        target = self.far_target("kit-z")
        folder = self.worktree("w1")
        done = self.home_cmd("open", "--folder", folder, "--exec-prefix", OTHER, "--marketplace-dir", target)
        self.assertEqual(done.returncode, 2)
        self.assertIn("안 된 것: 플러그인 FAILME@kit-z", done.stderr)
        self.assertIn("보낸 모음 폴더는 치웠다: " + target, done.stderr)
        self.assertFalse(os.path.exists(target))

    def test_open_sends_a_plain_folder_without_caches(self):
        source = self.kit("plain", ["one"])  # 저장소가 아닌 모음(보낸 사본에서 또 보낼 때)
        os.makedirs(os.path.join(source, "one", "__pycache__"))
        open(os.path.join(source, "one", "__pycache__", "x.pyc"), "w").close()
        open(os.path.join(source, "one", "a.py"), "w").close()
        self.env["AGENTS_AGENT_HOME_MARKETPLACE_DIR"] = source
        target = self.far_target("plain")
        folder = self.worktree("w1")
        done = self.home_cmd("open", "--folder", folder, "--exec-prefix", OTHER, "--marketplace-dir", target)
        self.assertEqual(done.returncode, 0, done.stderr)
        sent = sorted(os.path.relpath(os.path.join(b, n), target) for b, _, names in os.walk(target) for n in names)
        self.assertEqual(sent, [".claude-plugin/marketplace.json", ".studio-sent.json", "one/a.py"])  # 표시 파일 더함

    def test_marketplace_dir_needs_an_absolute_path_and_not_studio_local(self):
        folder = self.worktree("w1")
        for extra, words in ((["--marketplace-dir", "rel/x"], "절대 경로"),
                             (["--marketplace-dir", "/x", "--studio-local"], "함께 줄 수 없다")):
            done = self.home_cmd("open", "--folder", folder, "--exec-prefix", OTHER, *extra)
            self.assertEqual(done.returncode, 2, extra)
            self.assertIn(words, done.stderr)

    def test_marketplace_show_and_drop(self):
        source = self.git_kit("kit-z", ["one"])
        self.env["AGENTS_AGENT_HOME_MARKETPLACE_DIR"] = source
        shown = json.loads(self.home_cmd("marketplace", "show").stdout)
        self.assertEqual(shown, {"source": source, "name": "kit-kit-z", "reason": None})
        done = self.home_cmd("marketplace", "drop", "--dir", source, "--exec-prefix", OTHER)
        self.assertEqual(done.returncode, 2)
        self.assertIn("git 저장소라 지우지 않는다", done.stderr)
        self.assertTrue(os.path.isdir(source))
        sent = self.kit("sent", ["one"])
        done = self.home_cmd("marketplace", "drop", "--dir", sent, "--exec-prefix", OTHER)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(os.path.exists(sent))
        other = os.path.join(self.top, "notkit")
        os.makedirs(other)
        done = self.home_cmd("marketplace", "drop", "--dir", other, "--exec-prefix", OTHER)
        self.assertEqual(done.returncode, 2)
        self.assertIn("모음 폴더가 아니다", done.stderr)
        self.assertTrue(os.path.isdir(other))

    def test_marketplace_put_sends_only_where_missing(self):
        """marketplace put — 그 기기의 그 폴더에 모음이 없으면 지금 내용을 보내고(open --marketplace-dir 과 같은 코드), 있으면
        손대지 않는다. 홈은 만들지 않는다. 모음 목록이 아닌 것이 있으면 덮지 않고 멈춘다."""
        source = self.git_kit("kit-z", ["one", "two"])
        self.env["AGENTS_AGENT_HOME_MARKETPLACE_DIR"] = source
        target = self.far_target("kit-z")
        done = self.home_cmd("marketplace", "put", "--dir", target, "--exec-prefix", OTHER)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout), {"dir": target, "marketplace": "kit-z",
                                                   "plugins": ["one@kit-z", "two@kit-z"], "sent": True,
                                                   "refreshed": False, "notices": []})
        self.assertTrue(os.path.isfile(os.path.join(target, ".claude-plugin", "marketplace.json")))
        self.assertFalse(os.path.exists(os.path.join(target, ".git")))
        again = json.loads(self.home_cmd("marketplace", "put", "--dir", target, "--exec-prefix", OTHER).stdout)
        self.assertEqual(again["sent"], False)
        other = self.far_target("notkit")
        os.makedirs(other)
        with open(os.path.join(other, "mine"), "w") as f:
            f.write("x")
        done = self.home_cmd("marketplace", "put", "--dir", other, "--exec-prefix", OTHER)
        self.assertEqual(done.returncode, 2)
        self.assertIn("덮지 않는다", done.stderr)
        self.assertEqual(os.listdir(other), ["mine"])

    def put(self, target):
        done = self.home_cmd("marketplace", "put", "--dir", target, "--exec-prefix", OTHER)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_marketplace_put_refreshes_only_our_sent_copy_when_the_lead_kit_moves(self):
        """우리가 보낸 사본(.git 없고 표시 파일 .studio-sent.json 이 있음)만 리드 쪽 모음의 판(플러그인 판·머리 커밋)과 견줘 다르면
        다시 보내 바꾼다(임시 폴더에 풀고 이름 바꿔 끼우기). 표시 없는 폴더·git 저장소는 손대지 않고 notices 로 알린다."""
        source = self.git_kit("kit-z", ["one", "two"])
        os.makedirs(os.path.join(source, "plugins", "one", ".claude-plugin"))
        with open(os.path.join(source, "plugins", "one", ".claude-plugin", "plugin.json"), "w") as f:
            json.dump({"name": "one", "version": "1.0.0"}, f)
        self.git(source, "add", "-A")
        self.git(source, "commit", "-q", "-m", "판")
        self.env["AGENTS_AGENT_HOME_MARKETPLACE_DIR"] = source
        target = self.far_target("kit-z")
        self.assertEqual(self.put(target)["sent"], True)
        mark = self.read_json(os.path.join(target, ".studio-sent.json"))
        self.assertEqual(mark["version"], {"plugins": {"one": "1.0.0", "two": None},
                                           "commit": self.git(source, "rev-parse", "HEAD")[1]})
        self.assertTrue(mark["sent_at"])
        same = self.put(target)
        self.assertEqual((same["sent"], same["refreshed"], same["notices"]), (False, False, []))
        with open(os.path.join(source, "plugins", "one", "new.txt"), "w") as f:
            f.write("new\n")
        self.git(source, "add", "-A")
        self.git(source, "commit", "-q", "-m", "새 판")
        moved = self.put(target)
        self.assertEqual((moved["sent"], moved["refreshed"], moved["notices"]), (False, True, []))
        self.assertTrue(os.path.isfile(os.path.join(target, "plugins", "one", "new.txt")))
        self.assertEqual(self.read_json(os.path.join(target, ".studio-sent.json"))["version"]["commit"],
                         self.git(source, "rev-parse", "HEAD")[1])
        self.assertEqual([n for n in os.listdir(os.path.dirname(target)) if n.startswith(".")], [])  # 임시·옛 폴더 없음
        # 우리가 보낸 사본이 아닌 것 — 표시 없는 폴더, git 저장소(개발 작업본) — 은 그대로 쓰고 알린다
        plain = self.far_target("plain")
        os.rename(self.kit("plain", ["one"]), plain)
        dev = self.far_target("dev")
        self.git(os.path.dirname(dev), "clone", "-q", source, dev)
        with open(os.path.join(dev, ".studio-sent.json"), "w") as f:
            json.dump({"version": {"plugins": {}, "commit": "old"}, "sent_at": "x"}, f)
        for there in (plain, dev):
            before = sorted(os.listdir(there))
            got = self.put(there)
            self.assertEqual((got["sent"], got["refreshed"]), (False, False))
            self.assertEqual(got["notices"], ["그 기기의 모음(%s)은 우리가 보낸 사본이 아니라 그대로 쓴다 — 판이 다를 수 있다" % there])
            self.assertEqual(sorted(os.listdir(there)), before)

    def test_open_adds_the_settings_env_to_the_home(self):
        """세팅 칸 agents.agent-home.env(글 열쇠·글 값)를 커밋 이름·메일과 같은 길로 홈 settings.json 의 env 에 더한다."""
        folder = self.worktree("w1")
        write_settings(self.settings, {"git": GIT, "env": {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": "200000", "EMPTY_OK": ""}})
        done = self.home_cmd("open", "--folder", folder, "--exec-prefix", LOCAL)
        self.assertEqual(done.returncode, 0, done.stderr)
        written = self.read_json(os.path.join(self.home_of(folder), "settings.json"))["env"]
        self.assertEqual(written, dict(HOME_ENV, CLAUDE_CODE_AUTO_COMPACT_WINDOW="200000", EMPTY_OK=""))

    def test_open_stops_before_anything_on_a_bad_env_section(self):
        folder = self.worktree("w1")
        for env, words in (([1], "env: JSON 객체가 아니다"), ({"A": 1}, "env.A: 값이 글이 아니다"),
                           ({"1BAD": "x"}, "env 이름 꼴"), ({"A-B": "x"}, "env 이름 꼴"),
                           ({"GIT_AUTHOR_NAME": "x"}, "env.GIT_AUTHOR_NAME: 커밋 이름·메일은 git 칸")):
            with self.subTest(env=env):
                write_settings(self.settings, {"git": GIT, "env": env})
                done = self.home_cmd("open", "--folder", folder, "--exec-prefix", LOCAL)
                self.assertEqual(done.returncode, 2)
                self.assertIn(words, done.stderr)
                self.assertFalse(os.path.exists(self.home_of(folder)))

    def test_open_stops_before_anything_without_git_settings(self):
        folder = self.worktree("w1")
        for section, words in ((None, "agents.agent-home 칸이 없다"), ({"git": {"name": "n"}}, "git.email"),
                               ({"git": {"name": "", "email": "x@y"}}, "git.name"),
                               ({"git": {"name": "n", "email": "nomail"}}, "메일 꼴")):
            with self.subTest(section=section):
                write_settings(self.settings, section)
                done = self.home_cmd("open", "--folder", folder, "--exec-prefix", LOCAL)
                self.assertEqual(done.returncode, 2)
                self.assertIn(words, done.stderr)
                self.assertFalse(os.path.exists(self.home_of(folder)))
                self.assertEqual(self.claude_calls(), [])
        os.unlink(self.settings)
        done = self.home_cmd("open", "--folder", folder, "--exec-prefix", LOCAL)
        self.assertIn("STUDIO_SETTINGS 가 가리키는 세팅 파일이 없다", done.stderr)

    def test_open_from_worktree_reads_main_repo_settings(self):
        folder = self.worktree("w1")
        main_file = os.path.join(self.root, ".claude", "studio.local.json")
        os.makedirs(os.path.dirname(main_file))
        write_settings(main_file, {"git": {"name": "Main Repo", "email": "main@example.invalid"}})
        env = {k: v for k, v in self.env.items() if k != "STUDIO_SETTINGS"}
        done = subprocess.run([sys.executable, ENTRY, "open", "--folder", folder, "--exec-prefix", LOCAL], env=env,
                              cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        written = self.read_json(os.path.join(self.home_of(folder), "settings.json"))["env"]
        self.assertEqual((written["GIT_AUTHOR_NAME"], written["GIT_COMMITTER_EMAIL"]), ("Main Repo", "main@example.invalid"))
        self.assertFalse(os.path.exists(os.path.join(folder, ".claude", "studio.local.json")))

    def test_open_with_any_prefix(self):
        folder = self.worktree("w1")
        done = self.home_cmd("open", "--folder", folder + "/", "--exec-prefix", OTHER)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["folder"], folder)

    def test_open_stops_when_home_exists(self):
        folder = self.worktree("w1")
        os.makedirs(self.home_of(folder))
        done = self.home_cmd("open", "--folder", folder, "--exec-prefix", LOCAL)
        self.assertEqual(done.returncode, 2)
        self.assertIn("홈이 이미 있다", done.stderr)
        self.assertEqual(os.listdir(self.home_of(folder)), [])
        self.assertNotIn("/.agents/home/", self.exclude_lines())
        self.assertEqual(self.claude_calls(), [])

    def test_open_stops_when_folder_missing(self):
        folder = os.path.join(self.top, "repo-none")
        done = self.home_cmd("open", "--folder", folder, "--exec-prefix", LOCAL)
        self.assertEqual(done.returncode, 2)
        self.assertIn("작업 경로 폴더가 없다", done.stderr)
        self.assertFalse(os.path.exists(folder))
        self.assertEqual(self.claude_calls(), [])

    def test_bad_inputs_stop(self):
        folder = self.worktree("w1")
        for args, words in [(["--folder", "rel/x", "--exec-prefix", LOCAL], "절대 경로"),
                            (["--folder", folder, "--exec-prefix", "sh -c"], "JSON 배열"),
                            (["--folder", folder, "--exec-prefix", "[]"], "JSON 배열"),
                            (["--folder", folder, "--exec-prefix", '["sh", 1]'], "JSON 배열")]:
            with self.subTest(args=args):
                done = self.home_cmd("open", *args)
                self.assertEqual(done.returncode, 2)
                self.assertIn(words, done.stderr)
        self.assertFalse(os.path.exists(self.home_of(folder)))

    def test_ignore_line_not_duplicated(self):
        with open(self.exclude, "a") as f:
            f.write("no-newline-at-end")
        w1, w2 = self.worktree("w1"), self.worktree("w2")
        self.assertEqual(self.home_cmd("open", "--folder", w1, "--exec-prefix", LOCAL).returncode, 0)
        self.assertEqual(self.home_cmd("open", "--folder", w2, "--exec-prefix", LOCAL).returncode, 0)
        lines = self.exclude_lines()
        self.assertEqual(lines.count("/.agents/home/"), 1)
        self.assertIn("no-newline-at-end", lines)

    def test_ignore_line_only_covers_the_workspace_root(self):
        folder = self.worktree("w1")
        self.assertEqual(self.home_cmd("open", "--folder", folder, "--exec-prefix", LOCAL).returncode, 0)
        nested = os.path.join(folder, "backend", "x", ".agents", "home", "claude", "skills")
        os.makedirs(nested)
        with open(os.path.join(nested, "new.md"), "w") as f:
            f.write("committed folder\n")
        status = self.git(folder, "status", "--porcelain", "--untracked-files=all")[1].splitlines()
        self.assertEqual(status, ["?? backend/x/.agents/home/claude/skills/new.md"])
        self.assertEqual(self.git(folder, "check-ignore", "-q", ".agents/home/claude/settings.json")[0], 0)

    def test_old_line_is_left_alone(self):
        with open(self.exclude, "a") as f:
            f.write(".agents/home/\n")
        folder = self.worktree("w1")
        self.assertEqual(self.home_cmd("open", "--folder", folder, "--exec-prefix", LOCAL).returncode, 0)
        lines = self.exclude_lines()
        self.assertEqual((lines.count(".agents/home/"), lines.count("/.agents/home/")), (1, 1))

    def test_plugin_failure_keeps_home_and_tells_what_was_done(self):
        self.configure(["good@m", "FAILME@m", "later@m"])
        folder = self.worktree("w1")
        home = self.home_of(folder)
        done = self.home_cmd("open", "--folder", folder, "--exec-prefix", LOCAL)
        self.assertEqual(done.returncode, 2)
        self.assertIn("플러그인 설치 실패", done.stderr)
        self.assertIn("boom", done.stderr)
        self.assertIn("된 것: 폴더, 무시 목록, .claude.json, settings.json, 모음 owner/market, 플러그인 good@m",
                      done.stderr)
        self.assertIn("안 된 것: 플러그인 FAILME@m, 플러그인 later@m", done.stderr)
        self.assertTrue(os.path.isfile(os.path.join(home, "settings.json")))
        self.assertEqual(len(self.claude_calls()), 3)

    def test_show(self):
        folder = self.worktree("w1")
        done = self.home_cmd("show", "--folder", folder, "--exec-prefix", LOCAL)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout), {"folder": folder, "home": self.home_of(folder),
                                                   "records": os.path.join(self.home_of(folder), "records"),
                                                   "exists": False})  # records: 홈 아래 기록 자리(다른 패키지에 빌려준다)
        self.assertEqual(self.home_cmd("open", "--folder", folder, "--exec-prefix", LOCAL).returncode, 0)
        done = self.home_cmd("show", "--folder", folder, "--exec-prefix", OTHER)
        self.assertTrue(json.loads(done.stdout)["exists"])


class CloseTest(RepoBase):
    """close — 홈 치우기와 무시 목록 줄(그 저장소에 남은 홈이 없을 때만 지운다)."""

    def opened(self, name):
        folder = self.worktree(name)
        done = self.home_cmd("open", "--folder", folder, "--exec-prefix", LOCAL)
        self.assertEqual(done.returncode, 0, done.stderr)
        return folder

    def close(self, folder, prefix=LOCAL):
        done = self.home_cmd("close", "--folder", folder, "--exec-prefix", prefix)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_close_keeps_line_while_other_homes_remain(self):
        with open(self.exclude, "a") as f:
            f.write("keep-me\n.agents/home/\n")
        w1, w2 = self.opened("w1"), self.opened("w2")
        with open(os.path.join(self.home_of(w1), "records-like"), "w") as f:
            f.write("x")
        got = self.close(w1)
        self.assertEqual((got["removed"], got["ignore_line"], got["other_homes"]), (True, "kept", [w2]))
        self.assertFalse(os.path.exists(os.path.join(w1, ".agents")))  # 비게 된 .agents 도 걷는다
        self.assertIn("/.agents/home/", self.exclude_lines())
        got = self.close(w2, OTHER)
        self.assertEqual((got["removed"], got["ignore_line"], got["other_homes"]), (True, "removed", []))
        lines = self.exclude_lines()
        self.assertNotIn("/.agents/home/", lines)
        self.assertIn("keep-me", lines)
        self.assertIn(".agents/home/", lines)  # 옛 줄은 건드리지 않는다
        self.assertEqual(self.git(w2, "status", "--porcelain")[1], "")

    def test_close_leaves_non_empty_agents_folder_and_is_repeatable(self):
        w1 = self.opened("w1")
        os.makedirs(os.path.join(w1, ".agents", "rules"))
        got = self.close(w1)
        self.assertTrue(got["removed"])
        self.assertFalse(os.path.exists(os.path.join(w1, ".agents", "home")))
        self.assertTrue(os.path.isdir(os.path.join(w1, ".agents", "rules")))
        again = self.close(w1)
        self.assertEqual((again["removed"], again["ignore_line"]), (False, "absent"))

    def test_close_when_folder_is_gone(self):
        got = self.close(os.path.join(self.top, "repo-none"))
        self.assertEqual((got["removed"], got["ignore_line"]), (False, None))


def proc_start(pid):
    """Claude 가 procStart 에 적는 꼴 — 판정(sessions.py)과 같게: 리눅스는 /proc/<pid>/stat 의 starttime(22번째 칸), 그 밖 ps lstart."""
    try:
        with open("/proc/%d/stat" % pid) as f:
            return f.read().rsplit(") ", 1)[1].split()[19]
    except OSError:
        pass
    out = subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], stdout=subprocess.PIPE,
                         universal_newlines=True, env=dict(os.environ, LC_ALL="C", TZ="UTC")).stdout
    return " ".join(out.split())


class SessionsTest(Base):
    """홈의 등록 파일(sessions/<pid>.json)을 가짜로 두고 meta·state 를 본다. 실제 홈은 건드리지 않는다."""

    def setUp(self):
        Base.setUp(self)
        self.folder = os.path.join(self.top, "ws")
        self.home = os.path.join(self.folder, ".agents", "home", "claude")
        self.sessions = os.path.join(self.home, "sessions")
        os.makedirs(self.sessions)
        # 살아 있는 프로세스 하나를 띄워 그 pid 로 등록한다(이 시험이 띄운 것만).
        self.proc = subprocess.Popen(["sleep", "60"])
        self.addCleanup(self.proc.wait)
        self.addCleanup(self.proc.terminate)

    def register(self, pid, procstart, **fields):
        entry = {"pid": pid, "sessionId": "sid-%d" % pid, "cwd": self.folder, "startedAt": 1795000000000,
                 "procStart": procstart, "messagingSocketPath": "/tmp/x/%d.sock" % pid, "name": "t-%d" % pid,
                 "status": "idle", "statusUpdatedAt": 1795000100000}
        entry.update(fields)
        with open(os.path.join(self.sessions, "%d.json" % pid), "w") as f:
            json.dump(entry, f)
        with open(os.path.join(self.sessions, "%d.abc.key" % pid), "w") as f:
            f.write("{}")

    def live_pid(self):
        return self.proc.pid

    def read(self, command, prefix=LOCAL):
        done = self.home_cmd(*(command.split() + ["--folder", self.folder, "--exec-prefix", prefix]))
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_absent_when_no_sessions_folder(self):
        os.rmdir(self.sessions)
        self.assertEqual(self.read("state get"), {"home": self.home, "id": None, "state": "absent", "ours": None,
                                                  "claude": {"state": "absent", "since": None, "raw": None,
                                                             "waiting_for": None}})
        self.assertEqual(self.read("meta"), {"home": self.home, "running": False, "others": []})

    def other_folder_session(self, **fields):
        """같은 홈을 다른 폴더에서 쓰는 살아 있는 Claude(예: 이 에이전트가 연 다른 작업 경로의 세션)."""
        proc = subprocess.Popen(["sleep", "60"])
        self.addCleanup(proc.wait)
        self.addCleanup(proc.terminate)
        elsewhere = self.folder + "-gig-x"
        self.register(proc.pid, proc_start(proc.pid), cwd=elsewhere, sessionId=SID2, **fields)
        return proc.pid, elsewhere

    def test_own_session_is_the_one_in_this_folder(self):
        mine = self.live_pid()
        self.register(mine, proc_start(mine), sessionId=SID, status="idle")
        other, elsewhere = self.other_folder_session(status="busy")
        state = self.read("state get")
        self.assertEqual((state["id"], state["state"]), (SID, "idle"))
        meta = self.read("meta")
        self.assertEqual((meta["running"], meta["pid"], meta["session_id"]), (True, mine, SID))
        self.assertEqual(meta["others"], [{"pid": other, "name": "t-%d" % other, "cwd": elsewhere}])
        # 세션 id 를 준 길은 그대로 — 그 세션
        self.assertEqual(self.read_id("meta", SID2)["pid"], other)

    def test_only_another_folder_session_is_absent(self):
        other, elsewhere = self.other_folder_session()
        self.assertEqual(self.read("state get")["state"], "absent")
        meta = self.read("meta")
        self.assertEqual((meta["running"], meta["others"]),
                         (False, [{"pid": other, "name": "t-%d" % other, "cwd": elsewhere}]))

    def test_own_session_matches_the_real_path_of_the_folder(self):
        # 등록의 cwd 는 Claude 가 적은 실제 경로(심볼릭 링크를 푼 것)일 수 있다 — 끝 슬래시도 같게 본다
        mine = self.live_pid()
        self.register(mine, proc_start(mine), sessionId=SID, cwd=os.path.realpath(self.folder) + "/")
        self.assertEqual(self.read("meta")["pid"], mine)

    def test_close_refuses_while_another_folder_uses_the_home(self):
        other, elsewhere = self.other_folder_session()
        done = self.home_cmd("close", "--folder", self.folder, "--exec-prefix", LOCAL)
        self.assertEqual(done.returncode, 2)
        self.assertIn("이 홈을 쓰는 다른 Claude 가 살아 있다", done.stderr)
        self.assertIn(elsewhere, done.stderr)
        self.assertTrue(os.path.isdir(self.home))

    def test_stale_files_are_ignored(self):
        dead = subprocess.Popen(["true"])
        dead.wait()
        self.register(dead.pid, "Thu Jan  1 00:00:00 2026")
        self.register(self.live_pid(), "Thu Jan  1 00:00:00 2026")  # pid 는 살았지만 시작 시각이 다름(재사용)
        self.assertEqual(self.read("state get")["state"], "absent")
        self.assertFalse(self.read("meta")["running"])

    def test_meta_of_live_session(self):
        pid = self.live_pid()
        self.register(pid, proc_start(pid))
        transcript = os.path.join(self.home, "projects", "-ws", "sid-%d.jsonl" % pid)
        os.makedirs(os.path.dirname(transcript))
        open(transcript, "w").close()
        meta = self.read("meta", OTHER)
        self.assertEqual(meta["running"], True)
        self.assertEqual((meta["name"], meta["pid"], meta["socket"], meta["session_id"], meta["transcript"]),
                         ("t-%d" % pid, pid, "/tmp/x/%d.sock" % pid, "sid-%d" % pid, transcript))
        self.assertTrue(meta["started_at"].startswith("2026-11-"))

    def test_meta_transcript_null_when_missing(self):
        pid = self.live_pid()
        self.register(pid, proc_start(pid))
        self.assertIsNone(self.read("meta")["transcript"])

    def test_state_maps_status(self):
        pid = self.live_pid()
        for raw, ours in [("idle", "idle"), ("busy", "busy"), ("shell", "idle"), ("waiting", "waiting"),
                          ("never-seen", "unknown"), (None, "unknown")]:
            with self.subTest(raw=raw):
                self.register(pid, proc_start(pid), status=raw)
                state = self.read("state get")
                self.assertEqual((state["state"], state["claude"]["state"], state["claude"]["raw"]), (ours, ours, raw))
                self.assertTrue(state["claude"]["since"].startswith("2026-11-"))

    def test_status_map_comes_from_rules_file(self):
        rules = os.path.join(self.top, "status-map.json")
        with open(rules, "w") as f:
            json.dump({"map": {"thinking": "busy"}, "combine": RULES["combine"]}, f)
        self.env["AGENTS_AGENT_HOME_STATUS_FILE"] = rules
        pid = self.live_pid()
        self.register(pid, proc_start(pid), status="thinking")
        self.assertEqual(self.read("state get")["state"], "busy")
        self.register(pid, proc_start(pid), status="idle")
        self.assertEqual(self.read("state get")["state"], "unknown")

    def test_two_live_sessions_stop(self):
        other = subprocess.Popen(["sleep", "60"])
        self.addCleanup(other.wait)
        self.addCleanup(other.terminate)
        self.register(self.live_pid(), proc_start(self.live_pid()))
        self.register(other.pid, proc_start(other.pid))
        for command in (["meta"], ["state", "get"]):
            done = self.home_cmd(*command, "--folder", self.folder, "--exec-prefix", LOCAL)
            self.assertEqual(done.returncode, 2)
            self.assertIn("둘 이상", done.stderr)

    def test_id_picks_one_of_two_live_sessions(self):
        other = subprocess.Popen(["sleep", "60"])
        self.addCleanup(other.wait)
        self.addCleanup(other.terminate)
        first, second = self.live_pid(), other.pid
        self.register(first, proc_start(first), sessionId=SID, status="idle")
        self.register(second, proc_start(second), sessionId=SID2, status="busy")
        for sid, pid, ours in [(SID, first, "idle"), (SID2.upper(), second, "busy")]:
            with self.subTest(sid=sid):
                meta = self.read_id("meta", sid)
                self.assertEqual((meta["running"], meta["pid"], meta["session_id"]), (True, pid, sid.lower()))
                self.assertEqual(self.read_id("state get", sid)["state"], ours)

    def test_id_absent_when_no_live_session_has_it(self):
        dead = subprocess.Popen(["true"])
        dead.wait()
        self.register(dead.pid, "Thu Jan  1 00:00:00 2026", sessionId=SID3)  # 낡은 파일
        self.register(self.live_pid(), proc_start(self.live_pid()), sessionId=SID)
        self.assertEqual(self.read_id("meta", SID3), {"home": self.home, "running": False, "others": []})
        self.assertEqual(self.read_id("state get", SID2)["state"], "absent")
        self.assertEqual(self.read_id("state get", SID)["state"], "idle")

    def test_id_must_be_uuid(self):
        done = self.home_cmd("meta", "--id", "../x", "--folder", self.folder, "--exec-prefix", LOCAL)
        self.assertEqual(done.returncode, 2)
        self.assertIn("UUID", done.stderr)

    def read_id(self, command, sid):
        done = self.home_cmd(*(command.split() + ["--id", sid, "--folder", self.folder, "--exec-prefix", OTHER]))
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_registry_gone_while_reading_is_skipped(self):
        # 목록을 본 뒤 읽기 전에 Claude 가 끝나 등록 파일이 지워지는 경우를, 읽을 수 없는 파일로 흉내 낸다 —
        # 빈 내용을 "JSON 이 아니다"로 멈추지 않고 없는 것으로 친다.
        path = os.path.join(self.sessions, "%d.json" % self.live_pid())
        with open(path, "w") as f:
            f.write("{}")
        os.chmod(path, 0)
        try:
            self.assertEqual(self.read("state get")["state"], "absent")
        finally:
            os.chmod(path, 0o600)

    def test_broken_registry_stops(self):
        with open(os.path.join(self.sessions, "%d.json" % self.live_pid()), "w") as f:
            f.write("{nope")
        done = self.home_cmd("state", "get", "--folder", self.folder, "--exec-prefix", LOCAL)
        self.assertEqual(done.returncode, 2)
        self.assertIn("JSON 이 아니다", done.stderr)


class RecordsTest(Base):
    """terminal·token·records — 세션 id 아래로 묶어 둔 기록."""

    def setUp(self):
        Base.setUp(self)
        self.folder = os.path.join(self.top, "ws")
        self.home = os.path.join(self.folder, ".agents", "home", "claude")
        os.makedirs(self.home)
        self.records = os.path.join(self.home, "records")

    def ok(self, *args, prefix=LOCAL):
        done = self.home_cmd(*(list(args) + ["--folder", self.folder, "--exec-prefix", prefix]))
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def fails(self, *args):
        done = self.home_cmd(*(list(args) + ["--folder", self.folder, "--exec-prefix", LOCAL]))
        self.assertEqual(done.returncode, 2, done.stdout)
        return done.stderr

    def file(self, sid=SID):
        return os.path.join(self.records, sid + ".json")

    def test_terminal_put_get_and_overwrite(self):
        put = self.ok("terminal", "put", "--id", SID, "--terminal", "orca", "--handle", "term_a")
        self.assertEqual({k: put[k] for k in ("home", "id", "found", "terminal", "handle")},
                         {"home": self.home, "id": SID, "found": True, "terminal": "orca", "handle": "term_a"})
        self.assertTrue(put["written_at"].startswith("20"))
        self.ok("terminal", "put", "--id", SID, "--terminal", "tmux", "--handle", "$7")
        got = self.ok("terminal", "get", "--id", SID)
        self.assertEqual((got["found"], got["terminal"], got["handle"]), (True, "tmux", "$7"))
        record = self.read_json(self.file())
        self.assertEqual(sorted(record), ["id", "terminal"])
        self.assertEqual(sorted(record["terminal"]), ["handle", "terminal", "written_at"])

    def test_result_told_marks_once_and_a_new_result_clears_it(self):
        self.ok("result", "put", "--id", SID, "--what", "remove", "--outcome", "failed", "--detail", "닫지 못함")
        got = self.ok("result", "get", "--id", SID)
        self.assertNotIn("told", got)
        written = got["written_at"]
        told = self.ok("result", "told", "--id", SID)
        self.assertEqual((told["found"], told["told"], told["outcome"], told["written_at"]), (True, True, "failed", written))
        self.assertEqual(self.ok("result", "get", "--id", SID)["told"], True)
        self.ok("result", "put", "--id", SID, "--what", "stop", "--outcome", "done")
        self.assertNotIn("told", self.ok("result", "get", "--id", SID))
        self.assertEqual(self.ok("result", "told", "--id", SID2), {"home": self.home, "id": SID2, "found": False})

    def test_get_when_none(self):
        self.assertEqual(self.ok("terminal", "get", "--id", SID), {"home": self.home, "id": SID, "found": False})
        self.ok("terminal", "put", "--id", SID, "--terminal", "orca", "--handle", "h")
        self.assertEqual(self.ok("token", "get", "--id", SID), {"home": self.home, "id": SID, "found": False})

    def test_parts_are_kept_apart_and_remove(self):
        self.ok("terminal", "put", "--id", SID, "--terminal", "orca", "--handle", "h")
        self.ok("token", "put", "--id", SID, "--name", "token-b")
        self.ok("terminal", "put", "--id", SID, "--terminal", "orca", "--handle", "h2")
        record = self.read_json(self.file())
        self.assertEqual((record["id"], record["token"]["name"], record["terminal"]["handle"]), (SID, "token-b", "h2"))
        self.assertEqual(self.ok("terminal", "remove", "--id", SID)["removed"], True)
        self.assertEqual(sorted(self.read_json(self.file())), ["id", "token"])
        self.assertEqual(self.ok("token", "get", "--id", SID)["name"], "token-b")
        self.assertEqual(self.ok("token", "remove", "--id", SID)["removed"], True)
        self.assertFalse(os.path.exists(self.file()))
        self.assertEqual(self.ok("token", "remove", "--id", SID), {"home": self.home, "id": SID, "removed": False})
        self.assertEqual(self.ok("terminal", "remove", "--id", SID2)["removed"], False)

    def test_write_goes_through_temp_file_and_rename(self):
        self.ok("terminal", "put", "--id", SID, "--terminal", "orca", "--handle", "h")
        before = os.stat(self.file()).st_ino
        self.ok("token", "put", "--id", SID, "--name", "t1")
        self.assertNotEqual(os.stat(self.file()).st_ino, before)  # 제자리에 쓰지 않고 갈아 끼웠다
        self.assertEqual(os.listdir(self.records), [SID + ".json"])  # 임시 파일이 남지 않는다
        with open(os.path.join(PACKAGE_DIR, "libs", "records.py"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn('mktemp "$1/.$2.XXXXXX"', text)
        self.assertIn('mv -f "$t" "$1/$2.json"', text)

    def test_put_stops_without_home(self):
        os.rmdir(self.home)
        for args in (["terminal", "put", "--id", SID, "--terminal", "orca", "--handle", "h"],
                     ["token", "put", "--id", SID, "--name", "t1"]):
            with self.subTest(args=args):
                self.assertIn("홈이 없다", self.fails(*args))
        self.assertFalse(os.path.exists(self.home))
        self.assertFalse(self.ok("terminal", "get", "--id", SID)["found"])
        self.assertEqual(self.ok("records")["records"], [])

    def test_id_must_be_uuid(self):
        for bad in ("../x", "abc", SID + "0", "", SID.replace("-", "")):
            with self.subTest(bad=bad):
                self.assertIn("UUID", self.fails("terminal", "put", "--id", bad, "--terminal", "o", "--handle", "h"))
                self.assertIn("UUID", self.fails("token", "get", "--id", bad))
        self.assertFalse(os.path.exists(self.records))
        put = self.ok("token", "put", "--id", SID.upper(), "--name", "t1")
        self.assertEqual(put["id"], SID)
        self.assertTrue(os.path.exists(self.file()))

    def test_token_value_is_refused(self):
        for bad in ("sk-ant-oatXX-" + "X" * 20, "my-SK-ANT-thing", "x" * 65, " t1", "t1\n", ""):
            with self.subTest(bad=bad):
                self.fails("token", "put", "--id", SID, "--name", bad)
        self.assertFalse(os.path.exists(self.records))
        self.assertIn("토큰 값처럼", self.fails("token", "put", "--id", SID, "--name", "sk-ant-oatXX-ZZZ"))

    def test_put_needs_its_values(self):
        self.fails("terminal", "put", "--id", SID, "--terminal", "orca")
        self.fails("token", "put", "--id", SID)
        self.assertFalse(os.path.exists(self.records))

    def test_records_list(self):
        self.assertEqual(self.ok("records"), {"home": self.home, "records": []})
        self.ok("terminal", "put", "--id", SID2, "--terminal", "orca", "--handle", "h")
        self.ok("token", "put", "--id", SID, "--name", "t1")
        self.ok("terminal", "put", "--id", SID, "--terminal", "orca", "--handle", "h")
        with open(os.path.join(self.records, "notes.json"), "w") as f:
            f.write("{}")  # 세션 id 꼴이 아닌 파일은 세지 않는다
        listed = self.ok("records", prefix=OTHER)["records"]
        self.assertEqual([(r["id"], r["terminal"], r["token"]) for r in listed],
                         sorted([(SID, True, True), (SID2, True, False)]))
        self.assertTrue(all(r["written_at"].startswith("20") for r in listed))

    def test_broken_record_stops(self):
        os.makedirs(self.records)
        with open(self.file(), "w") as f:
            f.write("{nope")
        self.assertIn("JSON 이 아니다", self.fails("terminal", "get", "--id", SID))
        self.assertIn("JSON 이 아니다", self.fails("records"))

    def test_other_machine_prefix(self):
        self.ok("terminal", "put", "--id", SID, "--terminal", "orca", "--handle", "h", prefix=OTHER)
        self.ok("token", "put", "--id", SID, "--name", "t1", prefix=OTHER)
        self.assertEqual(self.ok("token", "get", "--id", SID, prefix=OTHER)["name"], "t1")
        self.assertEqual(self.ok("terminal", "remove", "--id", SID, prefix=OTHER)["removed"], True)
        self.assertEqual(sorted(self.read_json(self.file())), ["id", "token"])


class AnchorRecordTest(Base):
    """anchor get·put·remove — 에이전트의 탭을 걸 자리 하나를 맡아 두기만(<홈>/records/anchor.json)."""

    setUp = RecordsTest.setUp
    ok = RecordsTest.ok
    fails = RecordsTest.fails

    def test_put_get_remove(self):
        self.assertEqual(self.ok("anchor", "get"), {"home": self.home, "anchor": None})
        put = self.ok("anchor", "put", "--path", "/x/lead")
        self.assertEqual((put["home"], put["anchor"]), (self.home, "/x/lead"))
        self.assertEqual(self.ok("anchor", "get")["anchor"], "/x/lead")
        self.ok("anchor", "put", "--path", "/x/other", prefix=OTHER)
        self.assertEqual(self.ok("anchor", "get", prefix=OTHER)["anchor"], "/x/other")
        record = self.read_json(os.path.join(self.records, "anchor.json"))
        self.assertEqual(sorted(record), ["anchor", "written_at"])
        self.assertEqual(self.ok("anchor", "remove"), {"home": self.home, "anchor": None, "removed": True})
        self.assertFalse(os.path.exists(os.path.join(self.records, "anchor.json")))
        self.assertEqual(self.ok("anchor", "remove")["removed"], False)
        self.assertEqual(self.ok("records")["records"], [])  # 세션 기록 목록에 섞이지 않는다

    def test_refuses_bad_input(self):
        self.assertIn("절대 경로", self.fails("anchor", "put", "--path", "rel/dir"))
        self.assertIn("--path", self.fails("anchor", "put"))
        self.assertIn("--path", self.fails("anchor", "get", "--path", "/x"))
        shutil.rmtree(self.home)
        self.assertIn("홈이 없다", self.fails("anchor", "put", "--path", "/x/lead"))


class TabsLeftTest(Base):
    """tabs-left get·add·remove — 못 닫은 탭들을 맡아 두기만(<홈>/records/tabs-left.json)."""

    setUp = RecordsTest.setUp
    ok = RecordsTest.ok
    fails = RecordsTest.fails

    def add(self, handle, *extra, **kw):
        return self.ok("tabs-left", "add", "--terminal", "orca", "--handle", handle, *extra, **kw)["tabs"]

    def test_add_get_remove(self):
        self.assertEqual(self.ok("tabs-left", "get"), {"home": self.home, "tabs": []})
        one = {"terminal": "orca", "handle": "term_1", "tab_id": "tab-a"}
        two = {"terminal": "orca", "handle": "term_2", "tab_id": None}
        self.assertEqual(self.add("term_1", "--tab-id", "tab-a"), [one])
        self.assertEqual(self.add("term_2", prefix=OTHER), [one, two])
        self.assertEqual(self.add("term_2"), [one, two])  # 같은 탭은 하나만
        self.assertEqual(self.add("term_9", "--tab-id", "tab-a"), [two, dict(one, handle="term_9")])  # 탭 id 가 같으면 새 손잡이로
        self.assertEqual(self.ok("tabs-left", "get", prefix=OTHER)["tabs"], [two, dict(one, handle="term_9")])
        self.assertEqual(os.stat(os.path.join(self.records, "tabs-left.json")).st_mode & 0o777, 0o600)
        self.assertEqual(self.ok("records")["records"], [])  # 세션 기록 목록에 섞이지 않는다
        self.ok("tabs-left", "remove", "--terminal", "orca", "--handle", "term_2")
        self.assertEqual(self.ok("tabs-left", "remove", "--terminal", "orca", "--handle", "term_9")["tabs"], [])
        self.assertFalse(os.path.exists(os.path.join(self.records, "tabs-left.json")))

    def test_broken_file_is_empty_and_bad_input_is_refused(self):
        self.add("term_1")
        with open(os.path.join(self.records, "tabs-left.json"), "w") as f:
            f.write("{broken")
        self.assertEqual(self.ok("tabs-left", "get")["tabs"], [])
        self.assertIn("--handle", self.fails("tabs-left", "add", "--terminal", "orca"))
        shutil.rmtree(self.home)
        self.assertIn("홈이 없다", self.fails("tabs-left", "add", "--terminal", "orca", "--handle", "term_1"))

    def test_terminal_record_keeps_the_tab_id_when_given(self):
        self.ok("terminal", "put", "--id", SID, "--terminal", "orca", "--handle", "term_1", "--tab-id", "tab-a")
        self.assertEqual(self.ok("terminal", "get", "--id", SID)["tab_id"], "tab-a")
        self.ok("terminal", "put", "--id", SID, "--terminal", "orca", "--handle", "term_2")
        self.assertNotIn("tab_id", self.ok("terminal", "get", "--id", SID))  # 옛 꼴 그대로


class TranscriptTest(Base):
    """transcript --id — 이을 대화가 있는가. 폴더 이름(Claude 가 작업 경로를 바꾼 이름)에 기대지 않고 세션 id 로 찾는다."""

    setUp = RecordsTest.setUp
    ok = RecordsTest.ok
    fails = RecordsTest.fails

    def put(self, folder_name, sid=SID):
        path = os.path.join(self.home, "projects", folder_name, sid + ".jsonl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write("{}\n")
        return path

    def test_none_when_no_projects_folder_or_other_id(self):
        got = self.ok("transcript", "--id", SID)
        self.assertEqual((got["home"], got["id"], got["found"], got["path"]), (self.home, SID, False, None))
        self.put("-x-ws", SID2)
        self.assertFalse(self.ok("transcript", "--id", SID)["found"])

    def test_found_under_any_folder_name(self):
        for name in ("-Users-a-ws", "전혀-다른-이름"):
            path = self.put(name)
            got = self.ok("transcript", "--id", SID.upper())  # 대문자도 소문자로 맞춘다
            self.assertEqual((got["id"], got["found"], got["path"]), (SID, True, path))
            os.remove(path)

    def test_other_machine_prefix_and_bad_id(self):
        path = self.put("-ws")
        self.assertEqual(self.ok("transcript", "--id", SID, prefix=OTHER)["path"], path)
        self.assertIn("UUID", self.fails("transcript", "--id", "nope"))


class StateTest(Base):
    """state get·put·remove — Claude 의 상태(가짜 등록 파일 + 이 시험이 띄운 프로세스)와 우리의 상태(기록)의 조합."""

    def setUp(self):
        Base.setUp(self)
        self.folder = os.path.join(self.top, "ws")
        self.home = os.path.join(self.folder, ".agents", "home", "claude")
        self.sessions = os.path.join(self.home, "sessions")
        os.makedirs(self.sessions)
        self.proc = self.spawn()

    def spawn(self):
        proc = subprocess.Popen(["sleep", "60"])
        self.addCleanup(proc.wait)
        self.addCleanup(proc.terminate)
        return proc

    def register(self, proc, sid, status="idle"):
        entry = {"pid": proc.pid, "sessionId": sid, "procStart": proc_start(proc.pid), "status": status,
                 "statusUpdatedAt": 1795000100000, "startedAt": 1795000000000}
        with open(os.path.join(self.sessions, "%d.json" % proc.pid), "w") as f:
            json.dump(entry, f)

    def dead_pid(self):
        dead = subprocess.Popen(["true"])
        dead.wait()
        return dead.pid

    def cmd(self, *args):
        return self.home_cmd(*(list(args) + ["--folder", self.folder, "--exec-prefix", OTHER]))

    def ok(self, *args):
        done = self.cmd(*args)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def get(self, sid=None):
        return self.ok("state", "get", *(["--id", sid] if sid else []))

    def test_combine_table(self):
        # 없음 + 무엇이든 → Claude 의 상태 그대로
        self.assertEqual(self.get(SID)["state"], "absent")
        self.register(self.proc, SID, "busy")
        self.assertEqual(self.get(SID)["state"], "busy")
        # starting + 떠 있음 → Claude 의 상태 그대로
        self.ok("state", "put", "--id", SID, "--state", "starting")
        got = self.get(SID)
        self.assertEqual((got["state"], got["claude"]["state"], got["ours"]["state"]), ("busy", "busy", "starting"))
        # stopping + 떠 있음 → stopping
        self.ok("state", "put", "--id", SID, "--state", "stopping")
        self.assertEqual(self.get(SID)["state"], "stopping")
        # stopping + absent → absent
        os.remove(os.path.join(self.sessions, "%d.json" % self.proc.pid))
        self.assertEqual(self.get(SID)["state"], "absent")
        # starting + absent → starting
        self.ok("state", "put", "--id", SID, "--state", "starting")
        got = self.get(SID)
        self.assertEqual((got["id"], got["state"], got["claude"]["state"]), (SID, "starting", "absent"))
        self.assertTrue(got["ours"]["written_at"].startswith("20"))

    def test_dead_pid_mark_is_ignored(self):
        self.ok("state", "put", "--id", SID, "--state", "starting", "--pid", str(self.dead_pid()))
        got = self.get(SID)
        self.assertEqual((got["state"], got["ours"]["state"], got["ours"]["stale"]), ("absent", "starting", True))
        self.assertEqual(self.read_json(os.path.join(self.home, "records", SID + ".json"))["state"]["state"],
                         "starting")  # 파일은 고치지 않는다
        watcher = self.spawn()
        self.ok("state", "put", "--id", SID, "--state", "starting", "--pid", str(watcher.pid))
        got = self.get(SID)
        self.assertEqual((got["state"], got["ours"]["pid"], got["ours"]["stale"]), ("starting", watcher.pid, False))

    def test_mark_keeps_the_start_time_and_a_reused_pid_is_stale(self):
        """표지에 그 프로세스의 시작 시각도 적는다 — pid 가 다른 프로세스에 다시 쓰였으면(시작 시각이 다르면) 굳은 표시."""
        watcher = self.spawn()
        put = self.ok("state", "put", "--id", SID, "--state", "starting", "--pid", str(watcher.pid))
        self.assertTrue(put["started"])
        self.assertEqual(self.get(SID)["ours"]["stale"], False)
        path = os.path.join(self.home, "records", SID + ".json")
        record = self.read_json(path)
        record["state"]["started"] = "Thu Jan  1 00:00:00 1970"  # 같은 pid, 다른 프로세스
        with open(path, "w") as f:
            json.dump(record, f)
        got = self.get(SID)
        self.assertEqual((got["state"], got["ours"]["stale"]), ("absent", True))
        dead = self.ok("state", "put", "--id", SID, "--state", "starting", "--pid", str(self.dead_pid()))
        self.assertIsNone(dead["started"])  # 이미 죽은 pid — 시작 시각을 못 읽어도 적기는 한다(굳은 표시)
        self.assertEqual(self.get(SID)["ours"]["stale"], True)

    def test_put_refuses_claude_states_and_bad_values(self):
        for bad in ("idle", "busy", "waiting", "unknown", "absent", "running", ""):
            with self.subTest(bad=bad):
                done = self.cmd("state", "put", "--id", SID, "--state", bad)
                self.assertEqual(done.returncode, 2)
                self.assertIn("우리의 상태", done.stderr)
        for args in (["--state", "starting", "--pid", "1"], ["--state", "starting", "--pid", "x"], []):
            with self.subTest(args=args):
                self.assertEqual(self.cmd("state", "put", "--id", SID, *args).returncode, 2)
        self.assertEqual(self.cmd("state", "put", "--state", "starting").returncode, 2)  # --id 꼭
        self.assertEqual(self.cmd("state", "put", "--id", "../x", "--state", "starting").returncode, 2)
        self.assertFalse(os.path.exists(os.path.join(self.home, "records")))

    def test_put_keeps_what_the_process_will_do(self):
        """--what: 맡은 프로세스가 무엇을 하려고 기다리는지 한 낱말 — 맡아 두기만 하고 get 의 ours 로 돌려준다."""
        put = self.ok("state", "put", "--id", SID, "--state", "stopping", "--pid", str(self.proc.pid),
                      "--what", "rotate")
        self.assertEqual(put["what"], "rotate")
        self.register(self.proc, SID, "busy")
        got = self.get(SID)
        self.assertEqual((got["state"], got["ours"]["what"]), ("stopping", "rotate"))
        self.assertIsNone(self.ok("state", "put", "--id", SID, "--state", "stopping")["what"])  # 안 주면 null
        self.assertEqual(self.cmd("state", "get", "--what", "x").returncode, 2)

    def test_old_bare_state_form_is_gone(self):
        self.assertEqual(self.cmd("state").returncode, 2)

    def test_remove_and_other_parts_kept(self):
        self.ok("terminal", "put", "--id", SID, "--terminal", "orca", "--handle", "h")
        self.ok("state", "put", "--id", SID, "--state", "stopping", "--pid", str(self.proc.pid))
        record = self.read_json(os.path.join(self.home, "records", SID + ".json"))
        self.assertEqual((record["terminal"]["handle"], record["state"]["state"], record["state"]["pid"]),
                         ("h", "stopping", self.proc.pid))
        self.assertTrue(self.ok("state", "remove", "--id", SID)["removed"])
        self.assertFalse(self.ok("state", "remove", "--id", SID)["removed"])
        record = self.read_json(os.path.join(self.home, "records", SID + ".json"))
        self.assertEqual(sorted(record), ["id", "terminal"])
        self.assertIsNone(self.get(SID)["ours"])

    def test_get_without_id(self):
        self.assertEqual(self.get()["state"], "absent")
        # 살아 있는 것이 없고 starting 이 하나 → 그것
        self.ok("state", "put", "--id", SID, "--state", "starting")
        self.ok("state", "put", "--id", SID3, "--state", "stopping")
        got = self.get()
        self.assertEqual((got["id"], got["state"]), (SID, "starting"))
        # starting 이 둘 → 고르지 않고 absent
        self.ok("state", "put", "--id", SID2, "--state", "starting")
        got = self.get()
        self.assertEqual((got["id"], got["state"], got["ours"]), (None, "absent", None))
        # 하나는 맡은 프로세스가 죽음 → 남은 하나
        self.ok("state", "put", "--id", SID2, "--state", "starting", "--pid", str(self.dead_pid()))
        self.assertEqual(self.get()["id"], SID)
        # 살아 있는 것이 하나 → 그 세션의 기록과 합친다
        self.register(self.proc, SID3, "idle")
        got = self.get()
        self.assertEqual((got["id"], got["state"], got["ours"]["state"]), (SID3, "stopping", "stopping"))

    def test_pid_exec_prefix_says_where_the_pid_lives(self):
        # 홈의 기기에서는 죽은 pid 지만, 적어 둔 앞머리의 기기에서 살아 있으면 굳지 않은 표시
        where = json.dumps(["env", "AGENT_HOME_PID_HOST=1", "sh", "-c"])
        put = self.ok("state", "put", "--id", SID, "--state", "stopping", "--pid", str(self.proc.pid),
                      "--pid-exec-prefix", where)
        self.assertEqual(put["pid_exec"], json.loads(where))
        self.register(self.proc, SID, "busy")
        got = self.get(SID)
        self.assertEqual((got["state"], got["ours"]["stale"], got["ours"]["pid_exec"]),
                         ("stopping", False, json.loads(where)))
        dead = json.dumps(["sh", "-c", "exit 1; :"])  # 그 기기에서 ps 가 실패 → 굳음
        self.ok("state", "put", "--id", SID, "--state", "stopping", "--pid", str(self.proc.pid),
                "--pid-exec-prefix", dead)
        got = self.get(SID)
        self.assertEqual((got["state"], got["ours"]["stale"]), ("busy", True))
        self.assertIsNone(self.ok("state", "put", "--id", SID, "--state", "stopping")["pid_exec"])
        for args in (["--pid-exec-prefix", where], ["--pid", "5", "--pid-exec-prefix", "sh -c"]):
            with self.subTest(args=args):
                self.assertEqual(self.cmd("state", "put", "--id", SID, "--state", "stopping", *args).returncode, 2)
        self.assertEqual(self.cmd("state", "get", "--pid-exec-prefix", where).returncode, 2)

    def test_close_refuses_while_claude_is_live(self):
        self.register(self.proc, SID, "idle")
        done = self.cmd("close")
        self.assertEqual(done.returncode, 2)
        self.assertIn("살아 있는 Claude", done.stderr)
        self.assertTrue(os.path.isdir(self.home))

    def test_result_put_get_remove(self):
        self.assertEqual(self.ok("result", "get", "--id", SID)["found"], False)
        put = self.ok("result", "put", "--id", SID, "--what", "stop", "--outcome", "failed",
                      "--detail", "30초 안에 끝나지 않음")
        self.assertEqual((put["what"], put["outcome"], put["detail"]), ("stop", "failed", "30초 안에 끝나지 않음"))
        self.ok("token", "put", "--id", SID, "--name", "t1")
        self.ok("result", "put", "--id", SID, "--what", "stop", "--outcome", "done")
        got = self.ok("result", "get", "--id", SID)
        self.assertEqual((got["found"], got["outcome"], got["detail"]), (True, "done", None))
        listed = self.ok("records")["records"]
        self.assertEqual([(r["id"], r["terminal"], r["token"], r["state"], r["result"]) for r in listed],
                         [(SID, False, True, False, True)])
        for args in (["--what", "stop", "--outcome", "ok"], ["--what", "", "--outcome", "done"],
                     ["--what", "stop", "--outcome", "done", "--detail", "두\n줄"], ["--outcome", "done"]):
            with self.subTest(args=args):
                self.assertEqual(self.cmd("result", "put", "--id", SID, *args).returncode, 2)
        self.assertTrue(self.ok("result", "remove", "--id", SID)["removed"])
        self.assertEqual(sorted(self.read_json(os.path.join(self.home, "records", SID + ".json"))), ["id", "token"])


class WorkTest(Base):
    """work --id — 그 세션 안에서 아직 도는 일(직계 자식 백그라운드 셸·끝나지 않은 하위 에이전트). 읽기만 한다."""

    setUp = StateTest.setUp
    spawn = StateTest.spawn
    register = StateTest.register
    cmd = StateTest.cmd
    ok = StateTest.ok

    def claude_with_shell(self):
        """가짜 Claude: 직계 자식으로 셸 스냅숏 표지가 든 백그라운드 셸 하나와 표지 없는 자식(caffeinate 같은 것) 하나."""
        snap = os.path.join(self.home, "shell-snapshots", "snapshot-zsh-t.sh")
        script = ("sh -c ': %s; eval '\\''sleep 60'\\''; sleep 60; :' & sleep 60 & wait" % snap)
        proc = subprocess.Popen(["sh", "-c", script], start_new_session=True)
        self.addCleanup(proc.wait)
        self.addCleanup(lambda: os.killpg(proc.pid, 15))
        return proc

    def meta(self, name, body, old=False):
        folder = os.path.join(self.home, "projects", "-ws", SID, "subagents")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "agent-%s.meta.json" % name)
        with open(path, "w") as f:
            json.dump(body, f)
        if old:  # 이 프로세스가 뜨기 전(startedAt 앞) — 옛 프로세스에서 죽어 끝 표지가 끝내 안 붙은 것
            os.utime(path, (1794000000, 1794000000))
        return path

    def test_nothing_when_not_live(self):
        got = self.ok("work", "--id", SID)
        self.assertEqual((got["home"], got["id"], got["running"], got["shells"], got["agents"]),
                         (self.home, SID, False, [], []))

    def test_shells_and_unfinished_agents(self):
        proc = self.claude_with_shell()
        self.register(proc, SID, "idle")
        self.assertTrue(wait_until(lambda: len(self.ok("work", "--id", SID)["shells"]) == 1))
        self.meta("a1", {"agentType": "general-purpose", "description": "긴 시험", "requestShape": "background"})
        self.meta("a2", {"description": "끝난 일", "finished": True})
        self.meta("a3", {"description": "옛 프로세스의 일"}, old=True)
        got = self.ok("work", "--id", SID)
        self.assertTrue(got["running"])
        self.assertEqual(len(got["shells"]), 1)
        self.assertEqual(got["shells"][0]["command"], "sleep 60")  # eval '<명령>' 부분만
        self.assertEqual(got["agents"], [{"id": "a1", "description": "긴 시험"}])

    def test_other_machine_prefix_and_bad_id(self):
        self.register(self.proc, SID, "idle")
        got = self.ok("work", "--id", SID)
        self.assertEqual((got["running"], got["shells"], got["agents"]), (True, [], []))
        self.assertEqual(self.cmd("work", "--id", "nope").returncode, 2)


def wait_until(check, seconds=10):
    end = time.time() + seconds
    while time.time() < end:
        if check():
            return True
        time.sleep(0.1)
    return check()


class WatchTest(Base):
    """watch — 홈에 딸려 뒤에서 도는 프로세스 하나(pid·그 프로세스의 시작 시각·간격)를 맡아 두고, 그 pid 가 아직 그때 그
    프로세스인지(pid 재사용 거르기) 본다. 그 프로세스가 무슨 일을 하는지는 모른다."""

    def setUp(self):
        Base.setUp(self)
        self.folder = os.path.join(self.top, "ws")
        self.home = os.path.join(self.folder, ".agents", "home", "claude")
        os.makedirs(self.home)
        self.proc = subprocess.Popen(["sleep", "30"])
        self.addCleanup(lambda: self.proc.poll() is None and (self.proc.terminate(), self.proc.wait()))

    def cmd(self, *args, prefix=LOCAL):
        return self.home_cmd(*(list(args) + ["--folder", self.folder, "--exec-prefix", prefix]))

    def ok(self, *args, prefix=LOCAL):
        done = self.cmd(*args, prefix=prefix)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def file(self):
        return os.path.join(self.home, "records", "watch.json")

    def test_put_get_and_alive_until_the_process_ends(self):
        self.assertEqual(self.ok("watch", "get"), {"home": self.home, "found": False, "alive": False})
        put = self.ok("watch", "put", "--pid", str(self.proc.pid), "--every", "300")
        self.assertEqual((put["found"], put["pid"], put["every"], put["alive"]), (True, self.proc.pid, 300.0, True))
        self.assertTrue(put["started"])
        got = self.ok("watch", "get", prefix=OTHER)
        self.assertEqual((got["pid"], got["alive"], got["started"]), (self.proc.pid, True, put["started"]))
        self.assertEqual(sorted(self.read_json(self.file())), ["every", "pid", "started", "written_at"])
        self.assertEqual(self.ok("records")["records"], [])  # 세션 기록과 섞이지 않는다
        self.proc.terminate()
        self.proc.wait()
        self.assertEqual((self.ok("watch", "get")["found"], self.ok("watch", "get")["alive"]), (True, False))

    def test_a_reused_pid_is_not_alive(self):
        self.ok("watch", "put", "--pid", str(self.proc.pid), "--every", "1")
        record = self.read_json(self.file())
        record["started"] = "Thu Jan  1 00:00:00 1970"  # 같은 pid 를 다른 프로세스가 쓰는 꼴
        with open(self.file(), "w") as f:
            json.dump(record, f)
        self.assertFalse(self.ok("watch", "get")["alive"])

    def test_put_refuses_a_dead_pid_and_a_missing_home(self):
        dead = subprocess.Popen(["true"])
        dead.wait()
        done = self.cmd("watch", "put", "--pid", str(dead.pid), "--every", "1")
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertIn("살아 있지 않다", done.stderr)
        self.assertEqual(self.cmd("watch", "put", "--pid", str(self.proc.pid)).returncode, 2)  # --every 가 없다
        self.assertEqual(self.cmd("watch", "put", "--pid", str(self.proc.pid), "--every", "0").returncode, 2)
        shutil.rmtree(self.home)
        done = self.cmd("watch", "put", "--pid", str(self.proc.pid), "--every", "1")
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertIn("홈이 없다", done.stderr)

    def test_end_signals_only_the_recorded_live_process(self):
        self.assertEqual(self.ok("watch", "end"), {"home": self.home, "found": False, "pid": None, "signalled": False})
        self.ok("watch", "put", "--pid", str(self.proc.pid), "--every", "1")
        got = self.ok("watch", "end", prefix=OTHER)
        self.assertEqual((got["found"], got["pid"], got["signalled"]), (True, self.proc.pid, True))
        self.assertEqual(self.proc.wait(timeout=10), -15)
        self.assertTrue(os.path.exists(self.file()))  # 기록은 지우지 않는다(remove 몫)
        self.assertEqual(self.ok("watch", "end")["signalled"], False)  # 이미 끝난 것에는 보내지 않는다

    def test_remove_only_its_own_record(self):
        self.ok("watch", "put", "--pid", str(self.proc.pid), "--every", "1")
        self.assertEqual(self.ok("watch", "remove", "--pid", str(self.proc.pid + 1))["removed"], False)
        self.assertTrue(os.path.exists(self.file()))
        self.assertEqual(self.ok("watch", "remove", "--pid", str(self.proc.pid))["removed"], True)
        self.assertFalse(os.path.exists(self.file()))
        self.assertEqual(self.ok("watch", "remove")["removed"], False)
        self.ok("watch", "put", "--pid", str(self.proc.pid), "--every", "1")
        self.assertEqual(self.ok("watch", "remove")["removed"], True)

    def test_note_is_kept_for_the_pid_that_wrote_it(self):
        """그 프로세스가 다음 번으로 이어 갈 메모(JSON 객체) — 뜻은 모르고 맡아 두기만. 적은 pid 로만 읽힌다(다른 pid 면 없음)."""
        pid = str(self.proc.pid)
        self.assertEqual(self.ok("watch", "note-get", "--pid", pid), {"home": self.home, "found": False, "note": None})
        note = {"down": 1, "sid": "s", "log": "줄\n둘", "alert": None}
        put = self.ok("watch", "note-put", "--pid", pid, "--note", json.dumps(note, ensure_ascii=False))
        self.assertEqual((put["found"], put["pid"], put["note"]), (True, self.proc.pid, note))
        got = self.ok("watch", "note-get", "--pid", pid, prefix=OTHER)
        self.assertEqual((got["found"], got["note"]), (True, note))
        self.assertEqual(self.ok("watch", "note-get", "--pid", str(self.proc.pid + 1))["found"], False)
        self.assertEqual(self.ok("records")["records"], [])  # 세션 기록과 섞이지 않는다
        self.assertFalse(os.path.exists(self.file()))  # 살핌 기록(watch.json)과 따로 — put·remove 가 서로를 덮지 않는다
        self.ok("watch", "put", "--pid", pid, "--every", "1")
        self.assertEqual(self.ok("watch", "note-get", "--pid", pid)["note"], note)

    def test_note_put_refuses_a_bad_note_and_a_missing_home(self):
        pid = str(self.proc.pid)
        for bad in ("[1]", "아님", "1"):
            done = self.cmd("watch", "note-put", "--pid", pid, "--note", bad)
            self.assertEqual(done.returncode, 2, bad)
        self.assertEqual(self.cmd("watch", "note-put", "--pid", pid).returncode, 2)  # --note 가 없다
        self.assertEqual(self.cmd("watch", "note-get").returncode, 2)  # --pid 가 없다
        shutil.rmtree(self.home)
        done = self.cmd("watch", "note-put", "--pid", pid, "--note", "{}")
        self.assertEqual(done.returncode, 2)
        self.assertIn("홈이 없다", done.stderr)
        self.assertEqual(self.ok("watch", "note-get", "--pid", pid)["found"], False)

    def test_note_follows_a_pinned_home(self):
        hand = os.path.join(self.top, "hand-home")
        os.makedirs(hand)
        done = self.home_cmd("watch", "note-put", "--pid", str(self.proc.pid), "--note", '{"down": 2}', "--folder",
                             self.folder, "--home", hand, "--exec-prefix", LOCAL)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["home"], hand)
        self.assertFalse(os.path.exists(os.path.join(self.home, "records")))


def claude_key(path):
    """Claude 가 작업 경로를 대화 기록 폴더 이름으로 바꾸는 규칙(실제 홈의 폴더 이름들에서 확인 — 영문·숫자 밖은 글자마다 -)."""
    return re.sub(r"[^A-Za-z0-9]", "-", path)


class CarryBase(Base):
    """홈 둘(옛 자리 A·새 자리 B). 홈에 대화 기록·이어 쓰는 기록과, 옮기지 않을 그때의 상태(등록·세션 기록·살핌·플러그인·설정)를
    둔다."""

    def setUp(self):
        Base.setUp(self)
        self.a = os.path.join(self.top, "m1", "repo-a1")
        self.b = os.path.join(self.top, "m2 x", "repo-a1")  # 새 자리 — 경로가 달라 대화 기록 폴더 이름도 다르다
        self.ha = os.path.join(self.a, ".agents", "home", "claude")
        self.hb = os.path.join(self.b, ".agents", "home", "claude")
        os.makedirs(self.ha)
        os.makedirs(self.hb)
        self.key_a, self.key_b = claude_key(self.a), claude_key(self.b)
        self.put(self.ha, "projects/%s/%s.jsonl" % (self.key_a, SID), '{"cwd": "%s"}\n{"n": 2}\n' % self.a)
        self.put(self.ha, "projects/%s/%s/subagents/x.jsonl" % (self.key_a, SID), "sub\n")
        self.put(self.ha, "projects/%s-gig-x/%s.jsonl" % (self.key_a, SID2), "gig\n")  # 같은 홈을 다른 폴더에서 쓴 Claude
        # 탭 닻 자리(본 저장소)에서 뜰 때 생긴 다른 경로 이름의 폴더 — 대화 기록 없이 memory 만 든 것은 옮기지 않는다
        self.anchor_key = claude_key(os.path.join(self.top, "m1", "repo"))
        self.put(self.ha, "projects/%s/memory/MEMORY.md" % self.anchor_key, "anchor\n")
        self.put(self.ha, "file-history/%s/f1@v1" % SID, "old text\n")
        self.put(self.ha, "todos/%s-agent-%s.json" % (SID, SID), "[]\n")
        self.put(self.ha, "plans/plan-a.md", "# plan\n")
        self.put(self.ha, "records/env.json", '{"env": {"AGENTS_X": "1"}}\n')
        # 기록 자리를 빌려 쓴 쪽의 기록(세션 기록·살핌 기록이 아닌 것) — 열지 않고 홈과 함께 옮긴다
        self.put(self.ha, "records/hierarchy.json", '{"parent": {}}\n')
        self.put(self.ha, "sessions/123.json", "{}")  # 낡은 등록(살아 있지 않다)
        for rel in ("records/%s.json" % SID, "records/watch.json", "watch.log",
                    "settings.json", ".claude.json", "worker-thread/%s/launch.sh" % SID, "plugins/known_marketplaces.json",
                    "history.jsonl"):
            self.put(self.ha, rel, "state\n")
        self.put(self.hb, "settings.json", "new home\n")

    def put(self, home, rel, text):
        path = os.path.join(home, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)

    def files(self, home):
        return sorted(os.path.relpath(os.path.join(base, n), home) for base, _, names in os.walk(home) for n in names)

    def ok(self, *args):
        done = self.home_cmd(*args)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)


class CopyTest(CarryBase):
    def test_copy_carries_the_conversation_into_the_folder_of_the_new_path(self):
        got = self.ok("copy", "--folder", self.a, "--exec-prefix", LOCAL, "--to-folder", self.b, "--to-exec-prefix", OTHER)
        self.assertEqual((got["from"], got["to"], got["key_from"], got["key_to"]), (self.ha, self.hb, self.key_a, self.key_b))
        self.assertEqual(got["entries"], ["projects", "file-history", "todos", "plans", "records/env.json",
                                          "records/hierarchy.json"])
        self.assertEqual(self.files(self.hb), sorted([
            "projects/%s/%s.jsonl" % (self.key_b, SID), "projects/%s/%s/subagents/x.jsonl" % (self.key_b, SID),
            "projects/%s-gig-x/%s.jsonl" % (self.key_a, SID2), "file-history/%s/f1@v1" % SID,
            "todos/%s-agent-%s.json" % (SID, SID), "plans/plan-a.md", "records/env.json", "records/hierarchy.json",
            "settings.json"]))
        self.assertEqual(got["files"], 8)
        with open(os.path.join(self.hb, "projects", self.key_b, SID + ".jsonl")) as f:
            self.assertEqual(f.read(), '{"cwd": "%s"}\n{"n": 2}\n' % self.a)  # 줄 안의 옛 cwd 는 고치지 않는다
        self.assertEqual(os.stat(os.path.join(self.hb, "records", "env.json")).st_mode & 0o077, 0)
        self.assertFalse(os.path.exists(os.path.join(self.hb, "projects", self.anchor_key)))  # 빈 대화 기록 폴더는 두고 간다
        self.assertEqual(len(self.files(self.ha)), 18)  # 옛 홈은 그대로(8 + memory 1 + 그때의 상태 9)
        done = self.home_cmd("copy", "--folder", self.a, "--exec-prefix", LOCAL, "--to-folder", self.b,
                             "--to-exec-prefix", LOCAL)  # 받는 홈에 이미 있으면 덮지 않는다
        self.assertEqual(done.returncode, 2)
        self.assertIn("이미 있다", done.stderr)

    def test_copy_leaves_the_watch_note(self):
        """살핌의 메모(records/watch-note.json)도 살핌 기록처럼 그때의 상태 — 새 홈으로 옮기지 않고 지문에도 넣지 않는다."""
        self.put(self.ha, "records/watch-note.json", '{"pid": 1, "note": {}}\n')
        self.put(self.ha, "records/tabs-left.json", '{"tabs": []}\n')  # 못 닫은 탭의 손잡이도 그 기기의 터미널 것
        got = self.ok("copy", "--folder", self.a, "--exec-prefix", LOCAL, "--to-folder", self.b, "--to-exec-prefix", LOCAL)
        self.assertNotIn("records/watch-note.json", got["entries"])
        self.assertNotIn("records/tabs-left.json", got["entries"])
        self.assertFalse(os.path.exists(os.path.join(self.hb, "records", "watch-note.json")))
        self.assertNotIn("records/watch-note.json", self.ok("prints", "--folder", self.a, "--exec-prefix", LOCAL)["files"])

    def test_copy_needs_both_homes(self):
        shutil.rmtree(self.hb)
        done = self.home_cmd("copy", "--folder", self.a, "--exec-prefix", LOCAL, "--to-folder", self.b,
                             "--to-exec-prefix", LOCAL)
        self.assertEqual(done.returncode, 2)
        self.assertIn("홈이 없다", done.stderr)
        self.assertFalse(os.path.exists(self.hb))

    def test_prints_match_after_copy_and_head_of_a_transcript(self):
        self.ok("copy", "--folder", self.a, "--exec-prefix", LOCAL, "--to-folder", self.b, "--to-exec-prefix", LOCAL)
        pa = self.ok("prints", "--folder", self.a, "--exec-prefix", LOCAL)
        pb = self.ok("prints", "--folder", self.b, "--exec-prefix", OTHER)
        self.assertEqual((pa["key"], pb["key"]), (self.key_a, self.key_b))
        moved = {k.replace("projects/%s/" % self.key_a, "projects/%s/" % self.key_b): v for k, v in pa["files"].items()}
        self.assertEqual(moved, pb["files"])
        row = pa["files"]["projects/%s/%s.jsonl" % (self.key_a, SID)]
        body = ('{"cwd": "%s"}\n{"n": 2}\n' % self.a).encode()
        self.assertEqual(row, {"sha256": hashlib.sha256(body).hexdigest(), "size": len(body)})
        with open(os.path.join(self.hb, "projects", self.key_b, SID + ".jsonl"), "a") as f:
            f.write('{"n": 3}\n')  # 이어 쓴 꼴 — 앞부분이 그대로인지 본다
        head = self.ok("prints", "--folder", self.b, "--exec-prefix", LOCAL, "--id", SID, "--bytes", str(len(body)))
        self.assertEqual((head["path"], head["key"], head["head_sha256"]),
                         (os.path.join(self.hb, "projects", self.key_b, SID + ".jsonl"), self.key_b,
                          hashlib.sha256(body).hexdigest()))
        self.assertEqual(head["size"], len(body) + len('{"n": 3}\n'))
        none = self.ok("prints", "--folder", self.b, "--exec-prefix", LOCAL, "--id", SID3, "--bytes", "1")
        self.assertEqual((none["path"], none["head_sha256"]), (None, None))

    def test_claude_key_rule(self):
        got = self.ok("prints", "--folder", os.path.join(self.top, "a_b.c", "한글 d"), "--exec-prefix", LOCAL)
        self.assertEqual((got["key"], got["files"]), (claude_key(os.path.join(self.top, "a_b.c")) + "----d", {}))


class BackupTest(CarryBase):
    def slot(self):
        return os.path.join(os.path.dirname(self.a), ".agent-home-backups", os.path.basename(self.a))

    def test_put_renames_the_whole_home_keeps_one_and_take_carries_only_the_conversation(self):
        self.assertEqual(self.ok("backup", "show", "--folder", self.a, "--exec-prefix", LOCAL),
                         {"found": False, "path": self.slot()})
        before = self.files(self.ha)
        got = self.ok("backup", "put", "--folder", self.a, "--exec-prefix", LOCAL, "--note", '{"branch": "feat/a1"}')
        self.assertEqual((got["path"], got["replaced"]), (self.slot(), False))
        self.assertFalse(os.path.exists(self.ha))  # 이름만 옮겼다(복사 아님)
        self.assertEqual(self.files(os.path.join(self.slot(), "claude")), before)  # 홈 전체
        self.assertEqual(os.stat(self.slot()).st_mode & 0o777, 0o700)
        self.assertEqual(os.stat(os.path.dirname(self.slot())).st_mode & 0o777, 0o700)
        shown = self.ok("backup", "show", "--folder", self.a, "--exec-prefix", OTHER)
        self.assertEqual((shown["found"], shown["folder"], shown["key"], shown["note"]),
                         (True, self.a, self.key_a, {"branch": "feat/a1"}))
        self.assertTrue(shown["written_at"])
        # 다시 두면 옛 백업을 새것으로 바꾼다(에이전트당 하나)
        os.makedirs(self.ha)
        self.put(self.ha, "projects/%s/%s.jsonl" % (self.key_a, SID3), "newer\n")
        again = self.ok("backup", "put", "--folder", self.a, "--exec-prefix", LOCAL)
        self.assertEqual(again["replaced"], True)
        self.assertEqual(os.listdir(os.path.dirname(self.slot())), [os.path.basename(self.a)])
        self.assertEqual(self.files(os.path.join(self.slot(), "claude")), ["projects/%s/%s.jsonl" % (self.key_a, SID3)])
        # 꺼내기: 대화와 설정만 새 홈으로(그 자리의 폴더 이름으로), 그때의 상태는 가져오지 않는다
        shutil.rmtree(self.slot())
        self.put(self.ha, "projects/%s/%s.jsonl" % (self.key_a, SID), "talk\n")
        self.put(self.ha, "records/env.json", '{"env": {}}\n')
        self.put(self.ha, "records/hierarchy.json", '{"parent": {}}\n')
        self.put(self.ha, "records/watch.json", "state\n")
        self.put(self.ha, "records/%s.json" % SID, "state\n")
        self.put(self.ha, "sessions/1.json", "{}")
        self.ok("backup", "put", "--folder", self.a, "--exec-prefix", LOCAL)
        self.put(self.hb, "x", "y")  # 새 홈(이미 열린 것)
        taken = self.ok("backup", "take", "--folder", self.b, "--exec-prefix", LOCAL, "--from-folder", self.a)
        self.assertEqual((taken["key_from"], taken["key_to"]), (self.key_a, self.key_b))
        self.assertEqual(self.files(self.hb), sorted(["projects/%s/%s.jsonl" % (self.key_b, SID), "records/env.json",
                                                       "records/hierarchy.json", "settings.json", "x"]))
        self.assertTrue(os.path.isdir(os.path.join(self.slot(), "claude")))  # 꺼내도 백업은 그대로
        dropped = self.ok("backup", "drop", "--folder", self.a, "--exec-prefix", LOCAL)
        self.assertEqual(dropped, {"path": self.slot(), "removed": True})
        self.assertFalse(os.path.exists(os.path.dirname(self.slot())))  # 비면 걷는다
        self.assertEqual(self.ok("backup", "drop", "--folder", self.a, "--exec-prefix", LOCAL)["removed"], False)

    def test_put_refuses_while_a_claude_uses_the_home_and_without_a_home(self):
        proc = subprocess.Popen(["sleep", "30"])
        self.addCleanup(lambda: (proc.terminate(), proc.wait()))
        self.put(self.ha, "sessions/%d.json" % proc.pid, json.dumps({"pid": proc.pid, "procStart": proc_start(proc.pid),
                                                                    "cwd": self.a + "-gig", "sessionId": SID2}))
        done = self.home_cmd("backup", "put", "--folder", self.a, "--exec-prefix", LOCAL)
        self.assertEqual(done.returncode, 2)
        self.assertIn("살아 있다", done.stderr)
        self.assertTrue(os.path.isdir(self.ha))
        done = self.home_cmd("backup", "put", "--folder", self.b + "-none", "--exec-prefix", LOCAL)
        self.assertEqual(done.returncode, 2)
        self.assertIn("홈이 없다", done.stderr)
        done = self.home_cmd("backup", "take", "--folder", self.b, "--exec-prefix", LOCAL, "--from-folder", self.a)
        self.assertEqual(done.returncode, 2)
        self.assertIn("백업이 없다", done.stderr)


class WaitingTest(Base):
    """확인 창 기다림 — Claude 가 적는 사실(등록의 status waiting·waitingFor, 대화 기록 끝의 답 없는 도구 부름)을 읽고, 알린 것을
    세션 기록(alert)에 맡아 둔다. 실측(Claude Code 2.1.330): AskUserQuestion 창 → status waiting·waitingFor "input needed"·
    대화 기록 끝 assistant tool_use AskUserQuestion, 권한 묻기(Bash) → waiting·"permission prompt"·끝 tool_use Bash, 붙잡힌 세션 간 글 →
    waiting·"permission prompt"·끝에 도구 부름 없음, 그냥 쉼 → idle·waitingFor 칸 없음. 창이 떠 있는 동안 statusUpdatedAt 은 그대로다."""

    setUp = StateTest.setUp
    spawn = StateTest.spawn
    cmd = StateTest.cmd
    ok = StateTest.ok

    def register(self, status, **extra):
        entry = dict({"pid": self.proc.pid, "sessionId": SID, "procStart": proc_start(self.proc.pid), "status": status,
                      "statusUpdatedAt": 1795000100000, "startedAt": 1795000000000}, **extra)
        with open(os.path.join(self.sessions, "%d.json" % self.proc.pid), "w") as f:
            json.dump(entry, f)

    def talk(self, *rows):
        path = os.path.join(self.home, "projects", "-ws", SID + ".jsonl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            for row in rows:
                f.write(json.dumps(row) + "\n")

    def test_state_carries_what_claude_waits_for(self):
        self.register("waiting", waitingFor="permission prompt")
        got = self.ok("state", "get", "--id", SID)
        self.assertEqual((got["state"], got["claude"]["state"], got["claude"]["waiting_for"]),
                         ("waiting", "waiting", "permission prompt"))
        self.assertTrue(got["claude"]["since"].startswith("20"))
        self.register("idle")
        self.assertIsNone(self.ok("state", "get", "--id", SID)["claude"]["waiting_for"])
        self.register("waiting", waitingFor=["not", "text"])
        self.assertIsNone(self.ok("state", "get", "--id", SID)["claude"]["waiting_for"])

    def test_open_tool_is_the_last_tool_call_without_an_answer(self):
        self.assertEqual(self.ok("open-tool", "--id", SID), {"home": self.home, "id": SID, "tool": None})
        ask = {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "text", "text": "묻는다"}, {"type": "tool_use", "id": "toolu_1", "name": "AskUserQuestion"}]}}
        self.talk({"type": "user", "message": {"role": "user", "content": "골라라"}}, ask,
                  {"type": "data-flow-records"}, {"type": "tools-used"})
        self.assertEqual(self.ok("open-tool", "--id", SID)["tool"], "AskUserQuestion")
        answered = {"type": "user", "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "toolu_1", "content": "빨강"}]}}
        self.talk(ask, answered, {"type": "system", "subtype": "turn_duration"})
        self.assertIsNone(self.ok("open-tool", "--id", SID)["tool"])
        self.talk({"type": "user", "message": {"role": "user", "content": "안녕"}},
                  {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "안녕"}]}})
        self.assertIsNone(self.ok("open-tool", "--id", SID)["tool"])  # 붙잡힌 세션 간 글 — 도구 부름 없음
        with open(os.path.join(self.home, "projects", "-ws", SID + ".jsonl"), "a") as f:
            f.write("{깨진 줄\n")
        self.assertIsNone(self.ok("open-tool", "--id", SID)["tool"])  # 깨진 줄은 건너뛴다(쓰는 중일 수 있다)
        self.assertEqual(self.cmd("open-tool", "--id", "nope").returncode, 2)

    def test_alert_put_get_remove_keeps_the_episode_and_the_count(self):
        os.makedirs(self.home, exist_ok=True)
        self.assertEqual(self.ok("alert", "get", "--id", SID), {"home": self.home, "id": SID, "found": False})
        put = self.ok("alert", "put", "--id", SID, "--since", "2000-01-01T21:00:00+09:00", "--count", "1")
        self.assertEqual((put["found"], put["since"], put["count"]), (True, "2000-01-01T21:00:00+09:00", 1))
        self.assertTrue(put["written_at"].startswith("20"))
        self.ok("token", "put", "--id", SID, "--name", "t1")
        got = self.ok("alert", "get", "--id", SID)
        self.assertEqual((got["since"], got["count"]), ("2000-01-01T21:00:00+09:00", 1))
        listed = self.ok("records")["records"]
        self.assertEqual([(r["id"], r["alert"], r["token"]) for r in listed], [(SID, True, True)])
        for args in (["--since", "x"], ["--count", "1"], ["--since", "", "--count", "1"],
                     ["--since", "x", "--count", "0"], ["--since", "두\n줄", "--count", "1"]):
            with self.subTest(args=args):
                self.assertEqual(self.cmd("alert", "put", "--id", SID, *args).returncode, 2)
        self.assertTrue(self.ok("alert", "remove", "--id", SID)["removed"])
        self.assertFalse(self.ok("alert", "remove", "--id", SID)["removed"])
        self.assertEqual(sorted(self.read_json(os.path.join(self.home, "records", SID + ".json"))), ["id", "token"])

    def test_alert_kind_keeps_its_own_slot(self):
        """--kind 를 주면 그 알림 종류의 칸(alert:<종류>) — 종류 없는 칸(확인 창 알림)과 따로 적고 지운다. 종류 칸은 count 0(켜졌으나
        아직 알리지 못함)도 받는다(쓸 토큰 없음 알림)."""
        os.makedirs(self.home, exist_ok=True)
        self.ok("alert", "put", "--id", SID, "--since", "x", "--count", "2")
        put = self.ok("alert", "put", "--id", SID, "--kind", "no-token", "--since", "t1", "--count", "0")
        self.assertEqual((put["since"], put["count"]), ("t1", 0))
        self.assertEqual(self.ok("alert", "get", "--id", SID)["since"], "x")
        self.assertEqual(self.ok("alert", "get", "--id", SID, "--kind", "no-token")["since"], "t1")
        self.assertEqual(self.ok("records")["records"][0]["alert"], True)
        self.assertTrue(self.ok("alert", "remove", "--id", SID)["removed"])
        self.assertEqual(sorted(self.read_json(os.path.join(self.home, "records", SID + ".json"))), ["alert:no-token", "id"])
        for args in (["--kind", "No Token", "--since", "x", "--count", "1"], ["--kind", "x", "--since", "x", "--count", "-1"]):
            with self.subTest(args=args):
                self.assertEqual(self.cmd("alert", "put", "--id", SID, *args).returncode, 2)
        self.assertTrue(self.ok("alert", "remove", "--id", SID, "--kind", "no-token")["removed"])
        self.assertFalse(os.path.exists(os.path.join(self.home, "records", SID + ".json")))


class IndependenceTest(unittest.TestCase):
    """다른 패키지를 부르지 않는다: 입구·명령·스크립트에 다른 패키지 이름이나 그 입구를 가리키는 말이 없다."""

    def sources(self):
        paths = [ENTRY]
        for sub in ("commands", "libs"):
            folder = os.path.join(PACKAGE_DIR, sub)
            paths += [os.path.join(folder, n) for n in sorted(os.listdir(folder)) if n.endswith(".py")]
        for path in paths:
            with open(path, encoding="utf-8") as f:
                yield os.path.relpath(path, PACKAGE_DIR), f.read()

    def test_settings_code_is_its_own(self):
        with open(os.path.join(PACKAGE_DIR, "libs", "settings.py"), encoding="utf-8") as f:
            text = f.read()
        self.assertIn('KEYS = ("agents", "agent-home")', text)
        self.assertNotIn("def save", text)
        for name, text in self.sources():
            self.assertNotRegex(text, r"importlib|\.\./|packages/|plugins/|tokens|commit --only", name)
            if name != "main.py":
                self.assertNotIn("sys.path", text, name)

    def test_no_other_package(self):
        pattern = re.compile(r"plugins/place|PLACE_ROOT|machines|agent-auth|worker-thread|project\.json|workspace show|"
                             r"[\"']main\.py[\"']|PLUGINS?_DIR")
        for name, text in self.sources():
            self.assertIsNone(pattern.search(text), name)

    def test_only_reads_registry(self):
        # 등록 파일에 쓰는 말이 없다(적는 손은 Claude 자신)
        with open(os.path.join(PACKAGE_DIR, "libs", "sessions.py"), encoding="utf-8") as f:
            text = f.read()
        self.assertNotRegex(text, r"open\([^)]*[\"']w|>\s*\"\$f\"|rm -")


class ConfigTest(unittest.TestCase):
    def test_package_config_has_decided_values(self):
        with open(os.path.join(SRC, "presets", "agent-home.json"), encoding="utf-8") as f:
            conf = json.load(f)
        self.assertEqual(conf["plugins"], ["superpowers@claude-plugins-official"])
        self.assertEqual(conf[".claude.json"], {"hasCompletedOnboarding": True, "hasSeenAutoDefaultNudge": True})
        settings = conf["settings.json"]
        self.assertIs(settings["skipDangerousModePermissionPrompt"], True)
        self.assertEqual(settings["model"], "opus")
        self.assertEqual(settings["env"], {})  # 커밋 이름·메일은 세팅 파일(agents.agent-home.git)
        self.assertEqual(settings["attribution"], {"commit": "", "pr": ""})
        self.assertIs(settings["promptSuggestionEnabled"], False)
        self.assertEqual(settings["cleanupPeriodDays"], 36500)
        self.assertEqual(settings["crossSessionInbound"], "accept")
        # 권한 모드는 띄우는 플래그와 같은 값 하나만(허락·막기 목록은 두지 않는다 — 세션끼리 글 받기 창이 뜨지 않게)
        self.assertEqual(settings["permissions"], {"defaultMode": "bypassPermissions"})
        for absent in ("hooks", "theme", "enabledPlugins", "effortLevel"):
            self.assertNotIn(absent, settings)

    def test_model_command(self):
        done = call(dict(os.environ), "model")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["model"], "opus")
        with tempfile.TemporaryDirectory() as top:
            conf = os.path.join(top, "agent-home.json")
            for settings, want in (({"model": " sonnet "}, "sonnet"), ({"model": "claude-fable-5"}, "claude-fable-5"),
                                   ({}, None), ({"model": ""}, None), ({"model": 3}, None)):
                with self.subTest(settings=settings):
                    with open(conf, "w") as f:
                        json.dump({"settings.json": settings}, f)
                    done = call(dict(os.environ, AGENTS_AGENT_HOME_FILE=conf), "model")
                    if want is None:
                        self.assertEqual(done.returncode, 2)
                        self.assertIn("model", done.stderr)
                    else:
                        self.assertEqual(done.returncode, 0, done.stderr)
                        self.assertEqual(json.loads(done.stdout), {"model": want, "file": conf})

    def test_config_skeleton(self):
        """config skeleton — 빈 뼈대의 이 칸(커밋 이름·메일 자리만, 값 null). 세팅 파일을 읽지 않는다. 뼈대의 check 는 1(채워라)."""
        with tempfile.TemporaryDirectory() as top:
            path = os.path.join(top, "studio.local.json")
            env = dict(os.environ, STUDIO_SETTINGS=path)
            done = call(env, "config", "skeleton")
            self.assertEqual(done.returncode, 0, done.stderr)
            value = json.loads(done.stdout)
            self.assertEqual(value, {"agents": {"agent-home": {"git": {"name": None, "email": None}, "env": {}}}})
            self.assertFalse(os.path.exists(path))
            write_settings(path, value["agents"]["agent-home"])
            done = call(env, "config", "check")
            self.assertEqual(done.returncode, 1, done.stderr)

    def test_config_example_and_check(self):
        with tempfile.TemporaryDirectory() as top:
            path = os.path.join(top, "studio.local.json")
            env = dict(os.environ, STUDIO_SETTINGS=path)
            done = call(env, "config", "example")
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(json.loads(done.stdout), {"agents": {"agent-home": {"git": {"name": "<커밋 이름>",
                                                                                       "email": "<커밋 메일>"},
                                                                               "env": {"<환경 변수 이름>": "<값>"}}}})
            write_settings(path, {"git": GIT})
            done = call(env, "config", "check")
            self.assertEqual(done.returncode, 0, done.stdout)
            report = json.loads(done.stdout)
            self.assertEqual((report["ok"], report["git"], report["env"]), (True, {"name": "있음", "email": "있음"}, []))
            self.assertNotIn(GIT["email"], done.stdout)
            write_settings(path, {"git": GIT, "env": {"B_KEY": "secret-value", "A_KEY": "1"}})
            done = call(env, "config", "check")
            self.assertEqual(done.returncode, 0, done.stdout)
            self.assertEqual(json.loads(done.stdout)["env"], ["A_KEY", "B_KEY"])  # 이름만 — 값은 내지 않는다
            self.assertNotIn("secret-value", done.stdout)
            write_settings(path, {"git": GIT, "env": {"GIT_COMMITTER_EMAIL": "x", "OK": 2}})
            done = call(env, "config", "check")
            self.assertEqual(done.returncode, 1)
            self.assertEqual(len(json.loads(done.stdout)["problems"]), 2, done.stdout)
            write_settings(path, {"git": {"email": ""}, "extra": 1})
            done = call(env, "config", "check")
            self.assertEqual(done.returncode, 1)
            report = json.loads(done.stdout)
            self.assertEqual(report["git"], {"name": "없음", "email": "없음"})
            self.assertEqual(len(report["problems"]), 3, report["problems"])
            write_settings(path, None)
            self.assertEqual(call(env, "config", "check").returncode, 2)
            self.assertEqual(call(env, "config", "nope").returncode, 2)

    def test_status_map_values(self):
        with open(os.path.join(SRC, "rules", "status-map.json"), encoding="utf-8") as f:
            table = json.load(f)["map"]
        self.assertTrue(set(table.values()) <= {"idle", "busy", "waiting", "unknown"})
        self.assertEqual((table["idle"], table["busy"], table["waiting"]), ("idle", "busy", "waiting"))
        self.assertEqual(RULES["combine"], {"starting": {"absent": "starting", "running": "claude"},
                                            "stopping": {"absent": "absent", "running": "stopping"}})
        self.assertIn("Claude가 적은 사실", RULES["about"])

    def test_combine_rows_cannot_take_claude_states(self):
        with tempfile.TemporaryDirectory() as top:
            rules = os.path.join(top, "status-map.json")
            with open(rules, "w") as f:
                json.dump(dict(RULES, combine={"idle": {"absent": "idle", "running": "claude"}}), f)
            folder = os.path.join(top, "ws")
            os.makedirs(os.path.join(folder, ".agents", "home", "claude"))
            done = call(dict(os.environ, AGENTS_AGENT_HOME_STATUS_FILE=rules), "state", "get", "--folder", folder,
                        "--exec-prefix", LOCAL)
            self.assertEqual(done.returncode, 2)
            self.assertIn("combine", done.stderr)


if __name__ == "__main__":
    unittest.main()
