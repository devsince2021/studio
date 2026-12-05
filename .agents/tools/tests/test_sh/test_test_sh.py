"""시험 입구(.agents/tools/test.sh)의 판 나눔 시험 — 전체 시험은 /usr/bin/python3 한 판, 최신 python3 은 불러 보기만.

가짜 플러그인 하나를 둔 임시 git 저장소에 test.sh·import_check.py 를 옮겨 차례 실행(--serial, venv 없음)으로 돈다.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(HERE))))
TOOLS = os.path.join(ROOT, ".agents", "tools")
SYSTEM = "/usr/bin/python3"


def version(python):
    out = subprocess.run([python, "-c", 'import sys; print("%d.%d.%d" % sys.version_info[:3])'],
                         stdout=subprocess.PIPE, universal_newlines=True, check=True)
    return out.stdout.strip()


@unittest.skipUnless(os.path.exists(SYSTEM) and shutil.which("python3"), "python3 이나 /usr/bin/python3 이 없다")
class TestShTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)
        subprocess.run(["git", "init", "-q", self.root], check=True)
        for name in ("test.sh", "import_check.py"):
            os.makedirs(os.path.join(self.root, ".agents", "tools"), exist_ok=True)
            shutil.copy(os.path.join(TOOLS, name), os.path.join(self.root, ".agents", "tools", name))
        self.write("plugins/demo/src/scripts/libs/__init__.py", "")
        self.write("plugins/demo/src/scripts/pkg/__init__.py", "")
        self.write("plugins/demo/test/scripts/pkg/test_pkg.py",
                   "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_one(self):\n        pass\n\n"
                   "    def test_two(self):\n        pass\n")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, text):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def run_sh(self, *args):
        env = dict(os.environ)
        env.pop("RUN_UNITS", None)
        return subprocess.run(["sh", os.path.join(self.root, ".agents", "tools", "test.sh"), "--serial", "--no-validate"]
                              + list(args) + ["demo"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              stdin=subprocess.DEVNULL, universal_newlines=True, env=env)

    def rows(self, out):
        """줄 '<이름> <판> <시험 수> <초>s OK|FAIL' — 초 열이 있는지 보고 떼어 낸 줄을 낸다."""
        found = [line for line in out.splitlines() if line.startswith("demo/pkg ")]
        for line in found:
            self.assertRegex(line, r" \d+\.\ds (OK|FAIL)$", out)
        return [re.sub(r" \d+\.\ds (OK|FAIL)$", r" \1", line) for line in found]

    def test_full_suite_once_on_system_python_and_import_check_on_latest(self):
        done = self.run_sh()
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertEqual(self.rows(done.stdout), ["demo/pkg %s 2 OK" % version(SYSTEM)], done.stdout)
        self.assertIn("import-check %s 2 OK" % version("python3"), done.stdout.splitlines(), done.stdout)

    def test_both_runs_full_suite_on_both(self):
        done = self.run_sh("--both")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertEqual(sorted(self.rows(done.stdout)),
                         sorted(["demo/pkg %s 2 OK" % version(SYSTEM), "demo/pkg %s 2 OK" % version("python3")]),
                         done.stdout)

    def test_import_failure_on_latest_fails_the_run(self):
        self.write("plugins/demo/src/scripts/pkg/old.py", "import imp_gone_for_check  # noqa\n")
        done = self.run_sh()
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertTrue(re.search(r"^import-check \S+ 3 FAIL$", done.stdout, re.M), done.stdout)
        self.assertEqual(self.rows(done.stdout), ["demo/pkg %s 2 OK" % version(SYSTEM)], done.stdout)


if __name__ == "__main__":
    unittest.main()
