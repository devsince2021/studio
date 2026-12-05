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
PACKAGE_DIR = os.path.join(SCRIPTS, "requirements")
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


GOOD = """# 로그인 실패 문구 고치기

- 요청: 사용자
- 출발: web/3 넘길 일 2

## 문제

실패하면 빈 화면이 뜬다.

## 요구

실패 까닭을 한 줄로 보인다.

## 범위

로그인 화면만.

## 수용 기준

틀린 비밀번호로 들어가면 문구가 보인다.
"""


class RequirementsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = os.path.realpath(self.tmp.name)
        self.file = os.path.join(self.folder, "requirements.md")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, text):
        with open(self.file, "w", encoding="utf-8") as f:
            f.write(text)

    def check(self):
        done = run("check", "--folder", self.folder)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_new_writes_template_and_refuses_twice(self):
        done = run("new", "--folder", self.folder)
        self.assertEqual(done.returncode, 0, done.stderr)
        with open(self.file, encoding="utf-8") as f:
            text = f.read()
        for part in ("# <", "- 요청:", "- 출발:", "넘길 일", "## 문제", "## 요구", "## 범위", "## 수용 기준"):
            self.assertIn(part, text)
        again = run("new", "--folder", self.folder)
        self.assertEqual(again.returncode, 2)
        self.assertIn("이미 있다", again.stderr)

    def test_template_as_is_is_empty(self):
        run("new", "--folder", self.folder)
        seen = self.check()
        self.assertFalse(seen["ok"])
        self.assertEqual(len(seen["problems"]), 7)

    def test_good_passes(self):
        self.write(GOOD)
        self.assertEqual(self.check(), {"file": self.file, "ok": True, "problems": []})

    def test_missing_section(self):
        self.write(GOOD.replace("## 범위\n\n로그인 화면만.\n\n", ""))
        seen = self.check()
        self.assertFalse(seen["ok"])
        self.assertEqual(seen["problems"], ["절 '## 범위'가 없다"])

    def test_placeholder_left_in_section(self):
        self.write(GOOD.replace("실패 까닭을 한 줄로 보인다.", "<무엇을 바라나>"))
        self.assertEqual(self.check()["problems"], ["절 '## 요구'에 내용이 없다"])

    def test_empty_section(self):
        self.write(GOOD.replace("로그인 화면만.\n", ""))
        self.assertEqual(self.check()["problems"], ["절 '## 범위'에 내용이 없다"])

    def test_no_request_line(self):
        self.write(GOOD.replace("- 요청: 사용자\n", ""))
        self.assertEqual(self.check()["problems"], ["'- 요청:' 줄이 없다"])

    def test_placeholder_request_line(self):
        self.write(GOOD.replace("- 요청: 사용자", "- 요청: <누가 요청했나>"))
        self.assertEqual(self.check()["problems"], ["'- 요청:' 줄이 비었다"])

    def test_no_origin_line(self):
        self.write(GOOD.replace("- 출발: web/3 넘길 일 2\n", ""))
        self.assertEqual(self.check()["problems"], ["'- 출발:' 줄이 없다"])

    def test_no_title(self):
        self.write(GOOD.replace("# 로그인 실패 문구 고치기\n", ""))
        self.assertEqual(self.check()["problems"], ["제목(맨 위 '# …' 한 줄)이 없거나 비었다"])

    def test_placeholder_title(self):
        self.write(GOOD.replace("# 로그인 실패 문구 고치기", "# <한 줄 제목>"))
        self.assertFalse(self.check()["ok"])

    def test_missing_file_is_not_ok(self):
        seen = self.check()
        self.assertFalse(seen["ok"])

    def test_show_gives_text_and_check(self):
        self.write(GOOD)
        seen = json.loads(run("show", "--folder", self.folder).stdout)
        self.assertEqual(seen["text"], GOOD)
        self.assertTrue(seen["ok"])

    def test_relative_folder_stops(self):
        self.assertEqual(run("check", "--folder", "rel").returncode, 2)


if __name__ == "__main__":
    unittest.main()
