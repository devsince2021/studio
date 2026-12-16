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
PACKAGE_DIR = os.path.join(SCRIPTS, "review")
ENTRY = os.path.join(PACKAGE_DIR, "main.py")
SIBLINGS = ("coding-job", "gig", "inspect", "merge", "guard")


def run(*args):
    return subprocess.run([sys.executable, ENTRY] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True)


class PromptTest(unittest.TestCase):
    def test_fixed_text_plus_values(self):
        for kind in ("plan", "behavior", "docs", "single"):
            with open(os.path.join(PACKAGE_DIR, "reviewers", kind + ".md"), encoding="utf-8") as f:
                fixed = f.read().rstrip("\n")
            done = run("prompt", "--kind", kind, "--worktree", "/w", "--report", "/w/r.md", "--range", "a..HEAD")
            self.assertEqual(done.returncode, 0, done.stderr)
            got = json.loads(done.stdout)
            self.assertTrue(got["text"].startswith(fixed), kind)
            tail = got["text"][len(fixed):]
            self.assertIn("## 값", tail)
            self.assertIn("- 보고 파일: /w/r.md", tail)
            self.assertIn("- 범위: a..HEAD", tail)
            self.assertNotIn("요구사항:", tail)

    def test_report_shapes_in_prompts(self):
        for kind, prefix in (("plan", "P1"), ("behavior", "B1"), ("docs", "D1"), ("single", "S1")):
            with open(os.path.join(PACKAGE_DIR, "reviewers", kind + ".md"), encoding="utf-8") as f:
                text = f.read()
            self.assertIn("- %s · 꼭 ·" % prefix, text)
            self.assertIn("## 지적", text)
            self.assertIn("- 없음", text)

    def test_plan_reviewer_checks_outside_section(self):
        """설계 검토 지시문은 '## 범위 밖에 필요한 변경' 을 따로 따진다 — 빠진 범위 밖 변경, '없음' 이 맞는지, 절이 없으면 꼭."""
        text = json.loads(run("prompt", "--kind", "plan").stdout)["text"]
        part = text[text.index("## 하나씩 볼 것"):text.index("## 보고 꼴")]
        for word in ("## 범위 밖에 필요한 변경", "'없음'", "빠진", "직접 고치"):
            self.assertIn(word, part)

    def test_unknown_kind(self):
        self.assertEqual(run("prompt", "--kind", "nope").returncode, 2)


class CheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, text):
        with open(os.path.join(self.root, name), "w", encoding="utf-8") as f:
            f.write(text)

    def check(self, *refs, handling=None):
        args = ["check", "--root", self.root]
        for ref in refs:
            args += ["--findings", ref]
        if handling:
            args += ["--handling", handling]
        done = run(*args)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_all_handled(self):
        self.write("plan-review.md", "# 검토\n\n## 판정\n\n고칠 것 있음\n\n## 지적\n\n- P1 · 꼭 · 하나\n- P2 · 좋음 · 둘\n")
        self.write("plan.md", "## 설계 검토 처리\n\n- P1 · 고침 · 결정 D2\n- P2 · 안 고침 · 범위 밖\n")
        got = self.check("plan-review.md#지적", handling="plan.md#설계 검토 처리")
        self.assertTrue(got["ok"], got)
        self.assertEqual([f["weight"] for f in got["findings"]], ["꼭", "좋음"])

    def test_missing_handling(self):
        self.write("review.md", "## 지적\n\n- B1 · 꼭 · 버그\n- D1 · 좋음 · 글\n\n## 처리\n\n- B1 · 고침 · abc1234\n")
        got = self.check("review.md#지적", handling="review.md#처리")
        self.assertFalse(got["ok"])
        self.assertEqual(got["unhandled"], ["D1"])

    def test_none(self):
        self.write("review.md", "## 지적\n\n- 없음\n\n## 처리\n\n- 없음\n")
        self.assertTrue(self.check("review.md#지적", handling="review.md#처리")["ok"])

    def test_bad_lines_and_stray(self):
        self.write("review.md", "## 지적\n\n- B1 꼭 버그\n- B2 · 아마 · 무게 틀림\n\n## 처리\n\n- B9 · 고침 · x\n- B1 · 몰라 · x\n")
        got = self.check("review.md#지적", handling="review.md#처리")
        self.assertFalse(got["ok"])
        self.assertEqual(len([p for p in got["problems"] if "꼴이 틀렸다" in p]), 3)
        self.assertTrue(any("B9" in p for p in got["problems"]))

    def test_missing_section_and_file_and_dupes(self):
        self.write("a.md", "## 지적\n\n- B1 · 꼭 · 하나\n")
        self.write("b.md", "## 지적\n\n- B1 · 좋음 · 겹침\n")
        got = self.check("a.md#지적", "b.md#지적", "c.md#지적", handling="a.md#처리")
        self.assertFalse(got["ok"])
        joined = " ".join(got["problems"])
        self.assertIn("겹친다", joined)
        self.assertIn("c.md", joined)
        self.assertIn("'## 처리' 절이 없다", joined)

    def test_empty_section(self):
        self.write("a.md", "## 지적\n\n")
        self.assertFalse(self.check("a.md#지적")["ok"])

    def test_ref_shape(self):
        self.assertEqual(run("check", "--root", self.root, "--findings", "a.md").returncode, 2)
        self.assertEqual(run("check", "--root", "rel", "--findings", "a.md#지적").returncode, 2)


class SourceTest(unittest.TestCase):
    def test_alone(self):
        for base, dirs, files in os.walk(PACKAGE_DIR):
            dirs[:] = [d for d in dirs if d not in ("tests", "__pycache__")]
            for name in files:
                if not name.endswith(".py"):
                    continue
                with open(os.path.join(base, name), encoding="utf-8") as f:
                    text = f.read()
                self.assertNotIn("subprocess", text, name)
                for other in SIBLINGS + ("agents", "tasks", "place"):
                    self.assertIsNone(re.search(r"^\s*(from|import)\s+%s\b" % re.escape(other), text, re.M))
                    self.assertNotRegex(text, r"['\"/]%s/" % re.escape(other))

    def test_no_skill_readme(self):
        self.assertFalse(os.path.exists(os.path.join(PACKAGE_DIR, "SKILL.md")))
        with open(os.path.join(PACKAGE_DIR, "README.md"), encoding="utf-8") as f:
            self.assertTrue(f.readline().startswith("이 패키지는"))


if __name__ == "__main__":
    unittest.main()
