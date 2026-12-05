import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
SRC = os.path.join(PLUGIN_DIR, "src")
SCRIPTS = os.path.join(SRC, "scripts")  # import 길 — 공용 libs 와 패키지를 이름으로 찾는다
PACKAGE_DIR = os.path.join(SCRIPTS, "project")
sys.path.insert(0, SCRIPTS)

VALUE = {"repo": "r", "origin": "o", "hub": "h", "base": "b"}
OTHERS = {"place": {"machines": {"m": {"host": "192.0.2.1"}}},
          "agents": {"agent-home": {"git": {"name": "n", "email": "e"}}}, "unknown": [1]}
GIT_ENV = dict({k: v for k, v in os.environ.items() if k != "STUDIO_SETTINGS"},
               GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")


def write_settings(path, project, others=OTHERS):
    value = json.loads(json.dumps(others))
    if project is not None:
        value.setdefault("place", {})["project"] = project
    with open(path, "w", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
    os.chmod(path, 0o600)


def git(cwd, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-C", cwd] + list(args),
                   check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=GIT_ENV)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.top = os.path.realpath(self.tmp.name)
        self.path = os.path.join(self.top, "studio.local.json")
        self.env = dict(GIT_ENV, STUDIO_SETTINGS=self.path, GIT_CEILING_DIRECTORIES=self.top)

    def tearDown(self):
        self.tmp.cleanup()

    def entry(self, *args, cwd=None, env=None):
        argv = [sys.executable, os.path.join(PACKAGE_DIR, "main.py")] + list(args)
        return subprocess.run(argv, env=env or self.env, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True)


class ShowTest(Base):
    def test_show_returns_section_as_is(self):
        write_settings(self.path, VALUE)
        done = self.entry("show")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout), VALUE)
        self.assertNotIn("machines", done.stdout)

    def test_missing_section_stops(self):
        write_settings(self.path, None)
        done = self.entry("show")
        self.assertEqual(done.returncode, 2)
        self.assertIn("place.project 칸이 없다", done.stderr)

    def test_unknown_command(self):
        self.assertEqual(self.entry("nope").returncode, 2)
        self.assertEqual(self.entry("show", "x").returncode, 2)


class FindTest(Base):
    def setUp(self):
        Base.setUp(self)
        self.repo = os.path.join(self.top, "repo")
        os.makedirs(os.path.join(self.repo, ".claude"))
        git(self.repo, "init", "-q")
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "init")
        self.tree = os.path.join(self.top, "repo-wt")
        git(self.repo, "worktree", "add", "-q", "-b", "w", self.tree)
        self.main_file = os.path.join(self.repo, ".claude", "studio.local.json")
        write_settings(self.main_file, VALUE)
        self.plain = dict(self.env)
        del self.plain["STUDIO_SETTINGS"]

    def test_worktree_reads_main_repo_file(self):
        for cwd in (self.repo, self.tree):
            with self.subTest(cwd=cwd):
                done = self.entry("show", cwd=cwd, env=self.plain)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(json.loads(done.stdout), VALUE)

    def test_env_missing_does_not_fall_back(self):
        done = self.entry("show", cwd=self.tree, env=dict(self.plain, STUDIO_SETTINGS=self.path))
        self.assertEqual(done.returncode, 2)
        self.assertIn("STUDIO_SETTINGS 가 가리키는 세팅 파일이 없다", done.stderr)

    def test_not_found_tells_where_and_guide(self):
        os.unlink(self.main_file)
        done = self.entry("show", cwd=self.tree, env=self.plain)
        self.assertEqual(done.returncode, 2)
        self.assertIn(self.main_file, done.stderr)
        self.assertIn("place 플러그인의 settings 스킬", done.stderr)
        loose = os.path.join(self.top, "loose")
        os.makedirs(loose)
        done = self.entry("show", cwd=loose, env=self.plain)
        self.assertIn("git 저장소 안이 아니다", done.stderr)


class ConfigCommandTest(Base):
    def test_example(self):
        done = self.entry("config", "example")
        self.assertEqual(done.returncode, 0, done.stderr)
        value = json.loads(done.stdout)
        self.assertEqual(list(value), ["place"])
        self.assertEqual(sorted(value["place"]["project"]), ["base", "hub", "origin", "repo"])
        self.assertTrue(all(v.startswith("<") for v in value["place"]["project"].values()))

    def test_skeleton_is_this_section_without_values(self):
        """config skeleton — 칸 넷의 자리만(값은 null). 세팅 파일을 읽지 않는다. 뼈대의 check 는 1(채워라)."""
        done = self.entry("config", "skeleton")
        self.assertEqual(done.returncode, 0, done.stderr)
        value = json.loads(done.stdout)
        self.assertEqual(value, {"place": {"project": {"repo": None, "origin": None, "hub": None, "base": None}}})
        write_settings(self.path, value["place"]["project"])
        done = self.entry("config", "check")
        self.assertEqual(done.returncode, 1, done.stderr)

    def test_check(self):
        write_settings(self.path, VALUE)
        done = self.entry("config", "check")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertEqual(json.loads(done.stdout)["problems"], [])
        write_settings(self.path, {"repo": "r", "origin": "", "hub": 3, "extra": "x"})
        done = self.entry("config", "check")
        self.assertEqual(done.returncode, 1)
        problems = "\n".join(json.loads(done.stdout)["problems"])
        for words in ("빠짐: base", "모름: extra", "origin", "hub"):
            self.assertIn(words, problems)
        write_settings(self.path, None)
        self.assertEqual(self.entry("config", "check").returncode, 2)


class IndependenceTest(unittest.TestCase):
    def test_settings_code_is_its_own(self):
        from project.libs import settings
        self.assertEqual(settings.KEYS, ("place", "project"))
        self.assertFalse(hasattr(settings, "save"))
        pattern = re.compile(r"importlib|\.\./|packages/|plugins/|machines|agent-auth|agent-home|tokens|commit")
        for sub in ("commands", "libs"):
            folder = os.path.join(PACKAGE_DIR, sub)
            for name in sorted(os.listdir(folder)):
                if name.endswith(".py"):
                    with open(os.path.join(folder, name), encoding="utf-8") as f:
                        text = f.read()
                    self.assertIsNone(pattern.search(text), name)
                    self.assertNotIn("sys.path", text, name)


if __name__ == "__main__":
    unittest.main()
