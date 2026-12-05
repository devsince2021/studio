import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
SRC = os.path.join(PLUGIN_DIR, "src")
SCRIPTS = os.path.join(SRC, "scripts")  # import 길 — 공용 libs 와 패키지를 이름으로 찾는다
PACKAGE_DIR = os.path.join(SCRIPTS, "carry")
ENTRY = os.path.join(PACKAGE_DIR, "main.py")
SIBLINGS = ("task", "requirements", "progress", "history", "carry")


def run(*args):
    return subprocess.run([sys.executable, ENTRY] + list(args), stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, universal_newlines=True)


def sources():
    for base, dirs, files in os.walk(PACKAGE_DIR):
        dirs[:] = [d for d in dirs if d not in ("tests", "__pycache__")]
        for name in files:
            if name.endswith(".py"):
                with open(os.path.join(base, name), encoding="utf-8") as f:
                    yield os.path.join(base, name), f.read()


class AloneTest(unittest.TestCase):
    """아래 패키지는 다른 패키지(서로·task)를 부르지 않고, 스킬 문서가 없다."""

    def test_no_skill_doc(self):
        self.assertFalse(os.path.exists(os.path.join(PACKAGE_DIR, "SKILL.md")))

    def test_calls_no_other_package(self):
        me = os.path.basename(PACKAGE_DIR)
        others = [name for name in SIBLINGS if name != me]
        banned = ["subprocess", "os.system", "popen", "runpy", "importlib", "execv", "spawn",
                  "PLUGIN_DIR", "PACKAGES_DIR", "dirname(os.path.dirname(os.path.dirname"]
        imports = re.compile(r"^\s*(?:from|import)\s+(%s)\b" % "|".join(others), re.M)
        for path, text in sources():
            for word in banned:
                self.assertNotIn(word, text, "%s 에 %s" % (path, word))
            self.assertIsNone(imports.search(text), path)
            for other in others:
                self.assertNotRegex(text, r"['\"/]%s['\"/]" % other, path)


class CarryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = os.path.realpath(self.tmp.name)
        self.file = os.path.join(self.folder, "carry.md")
        self.assertEqual(run("new", "--folder", self.folder).returncode, 0)

    def tearDown(self):
        self.tmp.cleanup()

    def add(self, text, to=None):
        args = ["add", "--folder", self.folder, "--text=" + text] + (["--to=" + to] if to is not None else [])
        return run(*args)

    def items(self):
        return json.loads(run("show", "--folder", self.folder).stdout)["items"]

    def test_new_refuses_twice(self):
        self.assertEqual(run("new", "--folder", self.folder).returncode, 2)

    def test_numbers_and_fields(self):
        self.assertEqual(json.loads(self.add("하나", "web").stdout)["number"], 1)
        self.assertEqual(json.loads(self.add("둘").stdout)["number"], 2)
        self.assertEqual(self.items(), [
            {"number": 1, "to": "web", "text": "하나", "state": "open", "reason": None},
            {"number": 2, "to": None, "text": "둘", "state": "open", "reason": None}])

    def test_pipe_and_backslash_round_trip(self):
        tricky = "a | b \\| c \\ d \\\\ |"
        self.assertEqual(self.add(tricky, "x|y").returncode, 0)
        item = self.items()[0]
        self.assertEqual((item["text"], item["to"]), (tricky, "x|y"))
        with open(self.file, encoding="utf-8") as f:
            rows = [line for line in f if line.startswith("| 1 ")]
        self.assertEqual(len(rows), 1)

    def test_refuses_newline(self):
        self.assertEqual(self.add("a\nb").returncode, 2)
        self.assertEqual(self.add("a\rb").returncode, 2)
        self.assertEqual(self.add("a", "w\nx").returncode, 2)
        self.assertEqual(self.items(), [])

    def test_settle(self):
        self.add("하나")
        self.add("둘")
        done = run("settle", "--folder", self.folder, "--number", "1", "--state", "taken", "--reason", "web/4")
        self.assertEqual(done.returncode, 0, done.stderr)
        done = run("settle", "--folder", self.folder, "--number", "2", "--state", "dropped", "--reason", "필요 없어짐")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual([(i["state"], i["reason"]) for i in self.items()],
                         [("taken", "web/4"), ("dropped", "필요 없어짐")])

    def test_settle_refuses_settled_missing_and_empty_reason(self):
        self.add("하나")
        run("settle", "--folder", self.folder, "--number", "1", "--state", "dropped", "--reason", "x")
        again = run("settle", "--folder", self.folder, "--number", "1", "--state", "taken", "--reason", "a/1")
        self.assertEqual(again.returncode, 2)
        self.assertIn("이미 dropped", again.stderr)
        self.add("둘")
        self.assertEqual(run("settle", "--folder", self.folder, "--number", "9", "--state", "taken",
                             "--reason", "a/1").returncode, 2)
        self.assertEqual(run("settle", "--folder", self.folder, "--number", "2", "--state", "taken",
                             "--reason", " ").returncode, 2)
        self.assertEqual(run("settle", "--folder", self.folder, "--number", "2", "--state", "open",
                             "--reason", "x").returncode, 2)
        self.assertEqual(self.items()[1]["state"], "open")


if __name__ == "__main__":
    unittest.main()
