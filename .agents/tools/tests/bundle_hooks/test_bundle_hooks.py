"""runbook 훅 묶기(.agents/tools/bundle_hooks.py) 시험 — 가짜 케이스 둘을 둔 임시 꼭대기에서."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(HERE))))
TOOL = os.path.join(ROOT, ".agents", "tools", "bundle_hooks.py")
REAL_BUNDLE = os.path.join(ROOT, "plugins", "runbook", "src", "hooks", "hooks.json")


def entry(command, matcher=None):
    row = {"hooks": [{"type": "command", "command": command}]}
    if matcher:
        row = dict({"matcher": matcher}, **row)
    return row


class BundleTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)
        self.case("b_case", {"description": "둘째", "hooks": {"PreToolUse": [entry("b gate", "Bash")],
                                                              "Stop": [entry("b stop")]}})
        self.case("a_case", {"description": "첫째", "hooks": {"SessionStart": [entry("a brief", "startup")],
                                                              "PreToolUse": [entry("a gate", "Bash")]}})
        os.makedirs(os.path.join(self.root, "plugins", "runbook", "src", "scripts", "libs"))  # 선언 없는 폴더는 건너뜀
        self.bundle = os.path.join(self.root, "plugins", "runbook", "src", "hooks", "hooks.json")

    def tearDown(self):
        self.tmp.cleanup()

    def case(self, name, data):
        folder = os.path.join(self.root, "plugins", "runbook", "src", "scripts", name)
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "hooks.json"), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)

    def run_tool(self, *args, root=None):
        return subprocess.run([sys.executable, TOOL] + list(args) + [root or self.root], stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True)

    def read(self):
        with open(self.bundle, "rb") as f:
            return f.read()

    def test_order_and_shape(self):
        self.assertEqual(self.run_tool().returncode, 0)
        data = json.loads(self.read())
        self.assertEqual(list(data), ["description", "hooks"])
        self.assertEqual(list(data["hooks"]), ["SessionStart", "PreToolUse", "Stop"])  # 처음 나온 차례(케이스 이름 차례)
        self.assertEqual([e["hooks"][0]["command"] for e in data["hooks"]["PreToolUse"]], ["a gate", "b gate"])  # 합치지 않음
        self.assertIn("손으로 고치지 않는다", data["description"])
        self.assertIn("a_case, b_case", data["description"])
        self.assertTrue(self.read().endswith(b"}\n"))

    def test_same_bytes_again_and_check(self):
        self.run_tool()
        first = self.read()
        self.run_tool()
        self.assertEqual(self.read(), first)
        self.assertEqual(self.run_tool("--check").returncode, 0)

    def test_check_catches_drift_and_writes_nothing(self):
        self.run_tool()
        self.case("a_case", {"hooks": {"PreToolUse": [entry("a gate 2", "Bash")]}})
        before = self.read()
        done = self.run_tool("--check")
        self.assertEqual(done.returncode, 1)
        self.assertIn("다시 묶어라", done.stdout)
        self.assertEqual(self.read(), before)
        with open(self.bundle, "ab") as f:
            f.write(b" ")
        self.case("a_case", {"description": "첫째", "hooks": {"SessionStart": [entry("a brief", "startup")],
                                                              "PreToolUse": [entry("a gate", "Bash")]}})
        self.assertEqual(self.run_tool("--check").returncode, 1)  # 손으로 고친 묶음

    def test_broken_case_stops(self):
        with open(os.path.join(self.root, "plugins", "runbook", "src", "scripts", "a_case", "hooks.json"), "w") as f:
            f.write("{")
        done = self.run_tool()
        self.assertEqual(done.returncode, 1)
        self.assertIn("읽지 못했다", done.stdout)

    def test_real_bundle_has_gate_and_brief(self):
        self.assertEqual(self.run_tool("--check", root=ROOT).returncode, 0)
        with open(REAL_BUNDLE, encoding="utf-8") as f:
            hooks = json.load(f)["hooks"]
        commands = [h["command"] for rows in hooks.values() for row in rows for h in row["hooks"]]
        self.assertTrue(any(c.endswith(" gate") for c in commands), commands)
        self.assertTrue(any(c.endswith(" brief") for c in commands), commands)


if __name__ == "__main__":
    unittest.main()
