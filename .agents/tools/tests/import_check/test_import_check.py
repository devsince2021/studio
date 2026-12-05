"""최신판 불러 보기(.agents/tools/import_check.py) 시험 — 가짜 플러그인 둘을 둔 임시 꼭대기에서."""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(HERE))))
TOOL = os.path.join(ROOT, ".agents", "tools", "import_check.py")
VER = "%d.%d.%d" % sys.version_info[:3]


class ImportCheckTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)
        # 플러그인 둘이 같은 이름 공용 자리 libs 를 갖는다 — 내용이 달라, 섞이면 불러오기가 깨진다
        self.write("plugins/one/src/scripts/libs/__init__.py", "")
        self.write("plugins/one/src/scripts/libs/shared.py", "ONE = 1\n")
        self.write("plugins/one/src/scripts/alpha/__init__.py", "")
        self.write("plugins/one/src/scripts/alpha/main.py",
                   "import os\nimport sys\n"
                   "sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))\n"
                   "from libs.shared import ONE  # noqa\n"
                   "if __name__ == '__main__':\n    raise SystemExit(3)\n")
        self.write("plugins/two/src/scripts/libs/__init__.py", "")
        self.write("plugins/two/src/scripts/libs/shared.py", "TWO = 2\n")
        self.write("plugins/two/src/scripts/beta/__init__.py", "")
        self.write("plugins/two/src/scripts/beta/libs/__init__.py", "")
        self.write("plugins/two/src/scripts/beta/libs/inner.py", "from libs.shared import TWO  # noqa\n")
        self.write("plugins/two/test/scripts/beta/test_beta.py", "import unittest\n")

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rel, text):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def run_tool(self):
        return subprocess.run([sys.executable, TOOL, self.root], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              stdin=subprocess.DEVNULL, universal_newlines=True)

    def test_ok_counts_modules_and_keeps_plugins_apart(self):
        done = self.run_tool()
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        # 운영 모듈: one 의 libs·libs.shared·alpha·alpha.main, two 의 libs·libs.shared·beta·beta.libs·beta.libs.inner
        self.assertEqual(done.stdout.splitlines()[0], "import-check %s 9 OK" % VER)

    def test_missing_module_fails_with_path(self):
        self.write("plugins/two/src/scripts/beta/libs/old.py", "import imp_gone_for_check  # noqa\n")
        done = self.run_tool()
        self.assertEqual(done.returncode, 1)
        lines = done.stdout.splitlines()
        self.assertEqual(lines[0], "import-check %s 10 FAIL" % VER)
        self.assertIn("plugins/two/src/scripts/beta/libs/old.py", done.stdout)
        self.assertIn("imp_gone_for_check", done.stdout)

    def test_missing_name_from_stdlib_fails(self):
        self.write("plugins/one/src/scripts/alpha/old.py", "from os import no_such_name_for_check  # noqa\n")
        done = self.run_tool()
        self.assertEqual(done.returncode, 1)
        self.assertIn("plugins/one/src/scripts/alpha/old.py", done.stdout)

    def test_syntax_error_in_test_file_fails(self):
        self.write("plugins/two/test/scripts/beta/test_bad.py", "def broken(:\n")
        done = self.run_tool()
        self.assertEqual(done.returncode, 1)
        self.assertTrue(done.stdout.splitlines()[0].endswith(" FAIL"), done.stdout)
        self.assertIn("plugins/two/test/scripts/beta/test_bad.py", done.stdout)

    def test_no_bytecode_left(self):
        self.run_tool()
        left = [d for d, _, _ in os.walk(self.root) if os.path.basename(d) == "__pycache__"]
        self.assertEqual(left, [])


if __name__ == "__main__":
    unittest.main()
