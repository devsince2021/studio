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
PACKAGE_DIR = os.path.join(SCRIPTS, "progress")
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


STATES = ("open", "active", "hold", "done")
ALLOWED = {("open", "active"), ("open", "hold"), ("active", "hold"), ("hold", "active"), ("active", "done"),
           ("hold", "done")}


class ProgressTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = os.path.realpath(self.tmp.name)
        self.file = os.path.join(self.folder, "task.json")
        with open(self.file, "w") as f:
            json.dump({"number": 3, "name": "x"}, f)

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, state):
        with open(self.file, "w") as f:
            json.dump({"number": 3, "name": "x", "state": state}, f)

    def data(self):
        with open(self.file) as f:
            return json.load(f)

    def test_init_keeps_other_keys_and_refuses_twice(self):
        done = run("init", "--folder", self.folder)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.data(), {"number": 3, "name": "x", "state": "open"})
        self.assertEqual(run("init", "--folder", self.folder).returncode, 2)

    def test_show(self):
        self.put("hold")
        self.assertEqual(json.loads(run("show", "--folder", self.folder).stdout), {"state": "hold"})

    def test_every_pair(self):
        for a in STATES:
            for b in STATES:
                self.put(a)
                way = json.loads(run("path", "--folder", self.folder, "--to", b).stdout)
                self.assertEqual(way["allowed"], (a, b) in ALLOWED, (a, b))
                done = run("move", "--folder", self.folder, "--to", b, "--passed", "requirements")
                if (a, b) in ALLOWED:
                    self.assertEqual(done.returncode, 0, (a, b, done.stderr))
                    self.assertEqual(self.data()["state"], b)
                else:
                    self.assertEqual(done.returncode, 2, (a, b))
                    self.assertIn("받지 않는 길", done.stderr)
                    self.assertEqual(self.data()["state"], a)

    def test_open_to_active_needs_requirements_gate(self):
        self.put("open")
        way = json.loads(run("path", "--folder", self.folder, "--to", "active").stdout)
        self.assertEqual(way, {"from": "open", "to": "active", "allowed": True, "gate": "requirements"})
        done = run("move", "--folder", self.folder, "--to", "active")
        self.assertEqual(done.returncode, 2)
        self.assertIn("requirements", done.stderr)
        self.assertEqual(self.data()["state"], "open")

    def test_hold_to_active_has_no_gate(self):
        self.put("hold")
        self.assertEqual(run("move", "--folder", self.folder, "--to", "active").returncode, 0)

    def test_unknown_state(self):
        self.put("open")
        self.assertEqual(run("move", "--folder", self.folder, "--to", "closed").returncode, 2)

    def test_rules_file_matches(self):
        with open(os.path.join(SRC, "rules", "progress.json")) as f:
            rules = json.load(f)
        self.assertEqual({(p["from"], p["to"]) for p in rules["paths"]}, ALLOWED)


if __name__ == "__main__":
    unittest.main()
