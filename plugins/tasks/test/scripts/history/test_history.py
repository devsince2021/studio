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
PACKAGE_DIR = os.path.join(SCRIPTS, "history")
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


ISO = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d$")


class HistoryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = os.path.realpath(self.tmp.name)
        self.file = os.path.join(self.folder, "history.md")

    def tearDown(self):
        self.tmp.cleanup()

    def test_new_add_show(self):
        self.assertEqual(run("new", "--folder", self.folder).returncode, 0)
        self.assertEqual(run("new", "--folder", self.folder).returncode, 2)
        self.assertEqual(run("add", "--folder", self.folder, "--text", "열림").returncode, 0)
        self.assertEqual(run("add", "--folder", self.folder, "--text=-로 시작 · 가운데 점").returncode, 0)
        lines = json.loads(run("show", "--folder", self.folder).stdout)["lines"]
        self.assertEqual([line["text"] for line in lines], ["열림", "-로 시작 · 가운데 점"])
        for line in lines:
            self.assertRegex(line["at"], ISO)
        with open(self.file, encoding="utf-8") as f:
            text = f.read()
        self.assertTrue(text.startswith("# 이력\n\n- "))
        self.assertEqual(len(text.splitlines()), 4)

    def test_append_only_keeps_earlier_bytes(self):
        run("new", "--folder", self.folder)
        run("add", "--folder", self.folder, "--text", "하나")
        with open(self.file, "rb") as f:
            before = f.read()
        run("add", "--folder", self.folder, "--text", "둘")
        with open(self.file, "rb") as f:
            self.assertTrue(f.read().startswith(before))

    def test_refuses_newline_and_empty(self):
        run("new", "--folder", self.folder)
        self.assertEqual(run("add", "--folder", self.folder, "--text", "a\nb").returncode, 2)
        self.assertEqual(run("add", "--folder", self.folder, "--text", "  ").returncode, 2)

    def test_add_without_file_stops(self):
        self.assertEqual(run("add", "--folder", self.folder, "--text", "x").returncode, 2)


if __name__ == "__main__":
    unittest.main()
