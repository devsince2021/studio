"""runbook 공용 자리 — 셸 읽기(shell)·이웃 플러그인 찾기(axes)."""
import os
import sys
import tempfile
import unittest

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
SCRIPTS = os.path.join(PLUGIN_DIR, "src", "scripts")
sys.path.insert(0, SCRIPTS)

from libs import axes, binding, shell  # noqa: E402


class BindingTest(unittest.TestCase):
    """task 이력 줄로 적은 흐름 묶음 — 마지막 묶음·풀림 줄이 지금 묶음."""

    def lines(self, *texts):
        return [{"at": "2000-01-01T21:00:0%d+09:00" % i, "text": t} for i, t in enumerate(texts)]

    def test_line_shapes(self):
        self.assertEqual(binding.bind_line("old-flow"), "runbook 흐름 묶음 — old-flow")
        self.assertEqual(binding.unbind_line("old-flow"), "runbook 흐름 묶음 풀림 — old-flow")

    def test_last_line_wins(self):
        self.assertIsNone(binding.bound([]))
        self.assertIsNone(binding.bound(self.lines("열림 — a", "진행 상태 open → active")))
        self.assertEqual(binding.bound(self.lines("열림 — a", binding.bind_line("x"))), "x")
        self.assertIsNone(binding.bound(self.lines(binding.bind_line("x"), binding.unbind_line("x"))))
        self.assertEqual(binding.bound(self.lines(binding.bind_line("x"), binding.unbind_line("x"),
                                                  binding.bind_line("y"), "진행 상태 open → active")), "y")
        # 손으로 쓴 비슷한 글·다른 흐름의 풀림은 묶음을 바꾸지 않는다
        self.assertEqual(binding.bound(self.lines(binding.bind_line("x"), "runbook 흐름 묶음 —",
                                                  binding.unbind_line("z"))), "x")


class ShellTest(unittest.TestCase):
    def test_pieces(self):
        self.assertEqual(shell.pieces("a b && c 'd e'; f|g > out 2>&1"), [["a", "b"], ["c", "d e"], ["f"], ["g"]])
        self.assertEqual(shell.pieces("a\nb"), [["a"], ["b"]])
        with self.assertRaises(shell.Unclear):
            shell.pieces("a 'b")

    def test_walk_follows_cd_and_wrappers(self):
        got = list(shell.walk("cd /x && sh -c 'cd y; run z'", "/w", "run"))
        self.assertIn((["run", "z"], "/x/y"), got)
        self.assertEqual(list(shell.walk("cd $D; run", "/w", "run"))[-1], (["run"], None))

    def test_unclear(self):
        for word in ("$X", "`x`", "a*", None):
            self.assertTrue(shell.unclear(word))
        self.assertFalse(shell.unclear("/a/b.md"))


class AxesTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.top = os.path.realpath(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def make(self, *parts):
        path = os.path.join(self.top, *parts)
        os.makedirs(os.path.join(path, "src", "scripts", "pkg"))
        open(os.path.join(path, "src", "scripts", "pkg", "main.py"), "w").close()
        return path

    def test_order(self):
        mine = os.path.join(self.top, "coll", "runbook")
        os.makedirs(mine)
        sibling = self.make("coll", "other")
        self.assertEqual(axes.find("other", "pkg", mine, {}), sibling)
        given = self.make("given")
        self.assertEqual(axes.find("other", "pkg", mine, {"OTHER_ROOT": given}), given)
        with self.assertRaises(axes.Missing) as caught:
            axes.find("other", "pkg", mine, {"OTHER_ROOT": os.path.join(self.top, "none")})
        self.assertIn("OTHER_ROOT", str(caught.exception))
        with self.assertRaises(axes.Missing):
            axes.find("absent", "pkg", mine, {})

    def test_cache_form_same_version(self):
        mine = os.path.join(self.top, "cache", "runbook", "0.6.4")
        os.makedirs(mine)
        self.make("cache", "other", "0.6.3")
        want = self.make("cache", "other", "0.6.4")
        self.assertEqual(axes.find("other", "pkg", mine, {}), want)


if __name__ == "__main__":
    unittest.main()
