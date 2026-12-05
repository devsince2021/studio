import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
SRC = os.path.join(PLUGIN_DIR, "src")
SCRIPTS = os.path.join(SRC, "scripts")  # import 길 — 공용 libs 와 패키지를 이름으로 찾는다
PACKAGE_DIR = os.path.join(SCRIPTS, "merge")
ENTRY = os.path.join(PACKAGE_DIR, "main.py")
SIBLINGS = ("coding-job", "gig", "review", "inspect", "guard")


def git(where, *args):
    done = subprocess.run(["git", "-C", where] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True)
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


def run(*args):
    done = subprocess.run([sys.executable, ENTRY] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True)
    return done.returncode, (json.loads(done.stdout) if done.returncode == 0 else done.stderr)


class MergeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="c-merge-"))
        self.lead = os.path.join(self.tmp, "lead")
        self.gig = os.path.join(self.tmp, "lead-gig-f1")
        os.makedirs(self.lead)
        git(self.lead, "init", "-q", "-b", "main")
        git(self.lead, "config", "user.email", "t@t")
        git(self.lead, "config", "user.name", "t")
        self.write(self.lead, "a.txt", "1\n")
        git(self.lead, "add", "-A")
        git(self.lead, "commit", "-qm", "init")
        git(self.lead, "worktree", "add", "-q", "-b", "gig/l1/f1", self.gig, "HEAD")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, root, rel, text):
        with open(os.path.join(root, rel), "w") as f:
            f.write(text)

    def change(self, root, rel, text, title):
        self.write(root, rel, text)
        git(root, "add", "-A")
        git(root, "commit", "-qm", title)

    def test_record_is_empty_and_leaves_staged(self):
        self.write(self.gig, "b.txt", "x")
        git(self.gig, "add", "b.txt")
        code, got = run("record", "--worktree", self.gig, "--title", "f1 check: 맡김", "--body", "코드 트리: x")
        self.assertEqual(code, 0, got)
        self.assertEqual(git(self.gig, "diff-tree", "--no-commit-id", "--name-only", "-r", "HEAD"), "")
        self.assertIn("b.txt", git(self.gig, "diff", "--cached", "--name-only"))
        self.assertEqual(git(self.gig, "log", "-1", "--format=%s"), "f1 check: 맡김")

    def test_record_title_one_line(self):
        self.assertEqual(run("record", "--worktree", self.gig, "--title", "a\nb")[0], 2)

    def test_record_waits_out_index_lock(self):
        """다른 git(흐름 밖에서 도는 검증의 git status 등)이 같은 작업 경로의 index 를 잠그고 있으면 짧게 다시 시도한다."""
        lock = git(self.gig, "rev-parse", "--path-format=absolute", "--git-path", "index") + ".lock"
        open(lock, "w").close()
        timer = threading.Timer(0.6, os.remove, [lock])
        timer.start()
        try:
            started = time.time()
            code, got = run("record", "--worktree", self.gig, "--title", "f1 check: 잠긴 동안")
        finally:
            timer.join()
        self.assertEqual(code, 0, got)
        self.assertGreaterEqual(time.time() - started, 0.5)
        self.assertEqual(git(self.gig, "log", "-1", "--format=%s"), "f1 check: 잠긴 동안")

    def test_record_other_failure_not_retried(self):
        count = os.path.join(self.tmp, "count")
        hooks = os.path.join(self.tmp, "hooks")
        os.makedirs(hooks)
        self.write(hooks, "pre-commit", "#!/bin/sh\necho x >> %s\nexit 1\n" % count)
        os.chmod(os.path.join(hooks, "pre-commit"), 0o755)
        git(self.lead, "config", "core.hooksPath", hooks)
        code, err = run("record", "--worktree", self.gig, "--title", "f1 check: 실패")
        self.assertEqual(code, 2)
        with open(count) as f:
            self.assertEqual(f.read().split(), ["x"])  # 한 번만

    def test_rebase_noop_and_moves(self):
        self.change(self.gig, "g.txt", "g", "f1 run: #1 x")
        code, got = run("rebase", "--worktree", self.gig, "--onto", "main")
        self.assertEqual((code, got["rebased"]), (0, False))
        self.change(self.lead, "l.txt", "l", "lead")
        code, got = run("rebase", "--worktree", self.gig, "--onto", "main")
        self.assertEqual((code, got["rebased"]), (0, True))
        self.assertEqual(git(self.gig, "merge-base", "HEAD", "main"), git(self.lead, "rev-parse", "HEAD"))

    def test_rebase_conflict_aborts(self):
        self.change(self.gig, "a.txt", "gig\n", "f1 run: #1 x")
        self.change(self.lead, "a.txt", "lead\n", "lead")
        before = git(self.gig, "rev-parse", "HEAD")
        code, err = run("rebase", "--worktree", self.gig, "--onto", "main")
        self.assertEqual(code, 2)
        self.assertIn("rebase --abort", err)
        self.assertIn("a.txt", err)
        self.assertIn(before, err)
        self.assertIn(git(self.lead, "rev-parse", "HEAD"), err)
        self.assertEqual(git(self.gig, "rev-parse", "HEAD"), before)
        self.assertEqual(git(self.gig, "status", "--porcelain"), "")
        gd = git(self.gig, "rev-parse", "--absolute-git-dir")
        self.assertFalse(os.path.exists(os.path.join(gd, "rebase-merge")))

    def test_rebase_reports_ignored_leftovers(self):
        """바탕이 바뀌며 사라진 추적 폴더에 무시된 파일만 남으면 결과의 leftovers 에 알린다(지우지 않는다)."""
        for rel in ("mod/a.py", "mod/sub/b.py", "keep/c.py", "gone/d.py"):
            os.makedirs(os.path.dirname(os.path.join(self.lead, rel)), exist_ok=True)
            self.write(self.lead, rel, "x\n")
        self.write(self.lead, ".gitignore", "build/\n")
        git(self.lead, "add", "-A")
        git(self.lead, "commit", "-qm", "mods")
        git(self.gig, "merge", "-q", "--ff-only", "main")
        self.change(self.gig, "g.txt", "g", "f1 run: #1 x")
        for rel in ("mod/build/out.class", "mod/sub/build/y.class", "keep/build/z.class"):
            os.makedirs(os.path.dirname(os.path.join(self.gig, rel)), exist_ok=True)
            self.write(self.gig, rel, "o")
        git(self.lead, "rm", "-rq", "mod", "gone")
        git(self.lead, "commit", "-qm", "drop mod")
        code, got = run("rebase", "--worktree", self.gig, "--onto", "main")
        self.assertEqual(code, 0, got)
        self.assertTrue(got["rebased"])
        self.assertEqual(got["leftovers"], ["mod"])
        self.assertTrue(os.path.isfile(os.path.join(self.gig, "mod", "build", "out.class")))
        code, got = run("rebase", "--worktree", self.gig, "--onto", "main")
        self.assertEqual((got["rebased"], got["leftovers"]), (False, []))

    def test_rebase_keep_conflict_leaves_it_in_progress(self):
        """--keep-conflict: 부딪히면 되돌리지 않고 진행 중인 채로 두고 부딪힌 파일을 돌려준다(종료 0)."""
        self.change(self.gig, "a.txt", "gig\n", "f1 run: #1 x")
        self.change(self.lead, "a.txt", "lead\n", "lead")
        before = git(self.gig, "rev-parse", "HEAD")
        base = git(self.gig, "merge-base", "HEAD", "main")
        code, got = run("rebase", "--worktree", self.gig, "--onto", "main", "--keep-conflict")
        self.assertEqual(code, 0, got)
        self.assertEqual((got["rebased"], got["conflict"], got["files"]), (False, True, ["a.txt"]))
        self.assertEqual((got["before"], got["base"], got["onto"]), (before, base, git(self.lead, "rev-parse", "HEAD")))
        gd = git(self.gig, "rev-parse", "--absolute-git-dir")
        self.assertTrue(os.path.exists(os.path.join(gd, "rebase-merge")))
        code, err = run("rebase", "--worktree", self.gig, "--onto", "main", "--keep-conflict")
        self.assertEqual(code, 2)
        self.assertIn("진행 중", err)

    def rewritten_lead(self):
        """리드 브랜치(main)에 옛 커밋(내용 하나·빈 기록 하나)을 두고 긱이 그 위에서 갈라진 뒤, 같은 커밋들을 새 바탕 위에 새 해시로
        다시 쓴 브랜치 new 를 만든다. 긱 브랜치: 옛 리드 커밋 둘 + 흐름 커밋(req·빈 기록·run). 돌려주는 것: req 의 부모."""
        root = git(self.lead, "rev-parse", "HEAD")
        self.change(self.lead, "x.txt", "x\n", "lead x")
        git(self.lead, "commit", "-q", "--allow-empty", "-m", "f9 done: 끝난 흐름")
        old = git(self.lead, "rev-parse", "HEAD")
        git(self.gig, "merge", "-q", "--ff-only", "main")
        self.change(self.gig, "req.md", "r\n", "f1 req: 요구")
        git(self.gig, "commit", "-q", "--allow-empty", "-m", "f1 plan-review-ask: 맡김")
        self.change(self.gig, "g.txt", "g\n", "f1 run: #1 구현")
        new = os.path.join(self.tmp, "new")
        git(self.lead, "worktree", "add", "-q", "-b", "new", new, root)
        self.change(new, "up.txt", "up\n", "새 바탕")
        self.change(new, "x.txt", "x\n", "lead x")
        git(new, "commit", "-q", "--allow-empty", "-m", "f9 done: 끝난 흐름")
        return old

    def test_rebase_upstream_moves_only_flow_commits(self):
        """--upstream: 리드 브랜치가 다시 쓰여도 upstream 뒤의 커밋만 옮긴다 — 옛 리드 커밋(빈 기록 포함)이 따라오지 않고,
        흐름의 빈 기록 커밋은 그대로 따라온다. base 는 upstream."""
        old = self.rewritten_lead()
        before = git(self.gig, "rev-parse", "HEAD")
        code, got = run("rebase", "--worktree", self.gig, "--onto", "new", "--upstream", old)
        self.assertEqual(code, 0, got)
        self.assertEqual((got["rebased"], got["conflict"], got["before"], got["base"]), (True, False, before, old))
        self.assertEqual(got["onto"], git(self.lead, "rev-parse", "new"))
        self.assertEqual(git(self.gig, "log", "--format=%s", "new..HEAD").splitlines(),
                         ["f1 run: #1 구현", "f1 plan-review-ask: 맡김", "f1 req: 요구"])
        self.assertEqual(git(self.gig, "rev-parse", "HEAD~3"), got["onto"])
        ask = git(self.gig, "rev-parse", "HEAD~1")
        self.assertEqual(git(self.gig, "diff-tree", "--no-commit-id", "--name-only", "-r", ask), "")

    def test_rebase_without_upstream_drags_old_lead_commits(self):
        """--upstream 없이(옛 꼴) 다시 쓴 리드 브랜치 위로 올리면 옛 빈 기록 커밋이 두 벌로 따라온다 — 흐름은 늘 upstream 을 준다."""
        self.rewritten_lead()
        code, got = run("rebase", "--worktree", self.gig, "--onto", "new")
        self.assertEqual(code, 0, got)
        self.assertIn("f9 done: 끝난 흐름", git(self.gig, "log", "--format=%s", "new..HEAD").splitlines())

    def test_rebase_upstream_same_as_before_when_lead_only_moves_on(self):
        """보통 경우(리드 브랜치에 커밋이 더해지기만 함) — upstream 을 줘도 결과가 옛 꼴과 같다(옮긴 커밋·base·건너뜀)."""
        self.change(self.gig, "req.md", "r\n", "f1 req: 요구")
        req_parent = git(self.gig, "rev-parse", "HEAD~1")
        self.change(self.gig, "g.txt", "g\n", "f1 run: #1 x")
        code, got = run("rebase", "--worktree", self.gig, "--onto", "main", "--upstream", req_parent)
        self.assertEqual((code, got["rebased"], got["base"]), (0, False, req_parent))
        self.change(self.lead, "l.txt", "l", "lead")
        code, got = run("rebase", "--worktree", self.gig, "--onto", "main", "--upstream", req_parent)
        self.assertEqual((code, got["rebased"], got["base"]), (0, True, req_parent))
        self.assertEqual(git(self.gig, "log", "--format=%s", "main..HEAD").splitlines(), ["f1 run: #1 x", "f1 req: 요구"])
        self.assertEqual(git(self.gig, "merge-base", "HEAD", "main"), git(self.lead, "rev-parse", "HEAD"))

    def test_rebase_upstream_must_be_ancestor(self):
        self.change(self.gig, "g.txt", "g", "f1 run: #1 x")
        self.change(self.lead, "l.txt", "l", "lead")
        before = git(self.gig, "rev-parse", "HEAD")
        code, err = run("rebase", "--worktree", self.gig, "--onto", "main", "--upstream", "main")
        self.assertEqual(code, 2)
        self.assertIn("조상", err)
        self.assertEqual(git(self.gig, "rev-parse", "HEAD"), before)

    def test_rebase_upstream_keep_conflict_then_continue(self):
        """--upstream 과 --keep-conflict: 흐름 커밋이 새 리드와 부딪히면 진행 중으로 남고(onto·orig-head 는 git 이 적은 그대로),
        --continue 로 끝나면 옛 리드 커밋 없이 흐름 커밋만 남는다."""
        old = self.rewritten_lead()
        new = os.path.join(self.tmp, "new")
        self.change(new, "g.txt", "lead g\n", "lead g")
        before = git(self.gig, "rev-parse", "HEAD")
        code, got = run("rebase", "--worktree", self.gig, "--onto", "new", "--upstream", old, "--keep-conflict")
        self.assertEqual(code, 0, got)
        self.assertEqual((got["conflict"], got["files"], got["base"], got["before"]), (True, ["g.txt"], old, before))
        gd = git(self.gig, "rev-parse", "--absolute-git-dir")
        with open(os.path.join(gd, "rebase-merge", "onto")) as f:
            self.assertEqual(f.read().strip(), got["onto"])
        with open(os.path.join(gd, "rebase-merge", "orig-head")) as f:
            self.assertEqual(f.read().strip(), before)
        self.write(self.gig, "g.txt", "lead g\ng\n")
        git(self.gig, "add", "g.txt")
        done = subprocess.run(["git", "-C", self.gig, "rebase", "--continue"], stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, env=dict(os.environ, GIT_EDITOR="true"))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(git(self.gig, "log", "--format=%s", "new..HEAD").splitlines(),
                         ["f1 run: #1 구현", "f1 plan-review-ask: 맡김", "f1 req: 요구"])

    def test_leftovers_command(self):
        os.makedirs(os.path.join(self.lead, "mod"))
        self.write(self.lead, "mod/a.py", "x\n")
        self.write(self.lead, ".gitignore", "build/\n")
        git(self.lead, "add", "-A")
        git(self.lead, "commit", "-qm", "mod")
        old = git(self.lead, "rev-parse", "HEAD")
        os.makedirs(os.path.join(self.lead, "mod", "build"))
        self.write(self.lead, "mod/build/x", "o")
        git(self.lead, "rm", "-rq", "mod")
        git(self.lead, "commit", "-qm", "drop")
        code, got = run("leftovers", "--worktree", self.lead, "--before", old, "--after", "HEAD")
        self.assertEqual((code, got["leftovers"]), (0, ["mod"]))

    def test_rebase_refuses_dirty(self):
        self.write(self.gig, "a.txt", "dirty\n")
        self.assertEqual(run("rebase", "--worktree", self.gig, "--onto", "main")[0], 2)

    def test_ff_and_merged(self):
        self.change(self.gig, "g.txt", "g", "f1 run: #1 x")
        code, got = run("merged", "--lead-worktree", self.lead, "--branch", "gig/l1/f1")
        self.assertEqual((got["exists"], got["merged"]), (True, False))
        self.write(self.lead, "a.txt", "dirty\n")
        self.assertEqual(run("ff", "--lead-worktree", self.lead, "--branch", "gig/l1/f1")[0], 2)
        git(self.lead, "checkout", "-q", "--", "a.txt")
        code, got = run("ff", "--lead-worktree", self.lead, "--branch", "gig/l1/f1")
        self.assertEqual(code, 0, got)
        self.assertEqual(run("merged", "--lead-worktree", self.lead, "--branch", "gig/l1/f1")[1]["merged"], True)
        self.assertEqual(run("merged", "--lead-worktree", self.lead, "--branch", "nope")[1]["exists"], False)

    def test_ff_refuses_diverged(self):
        self.change(self.gig, "g.txt", "g", "f1 run: #1 x")
        self.change(self.lead, "l.txt", "l", "lead")
        code, err = run("ff", "--lead-worktree", self.lead, "--branch", "gig/l1/f1")
        self.assertEqual(code, 2)
        self.assertIn("fast-forward", err)


class SourceTest(unittest.TestCase):
    def test_alone_no_force(self):
        for base, dirs, files in os.walk(PACKAGE_DIR):
            dirs[:] = [d for d in dirs if d not in ("tests", "__pycache__")]
            for name in files:
                if name.endswith(".py"):
                    with open(os.path.join(base, name), encoding="utf-8") as f:
                        text = f.read()
                    for word in ('"--force"', '"-D"', '"push"', '"--hard"', '"-f"'):
                        self.assertNotIn(word, text, name)
                    for other in SIBLINGS + ("agents", "tasks", "place"):
                        self.assertIsNone(re.search(r"^\s*(from|import)\s+%s\b" % re.escape(other), text, re.M))
                        self.assertNotRegex(text, r"['\"/]%s/" % re.escape(other))

    def test_no_skill_readme(self):
        self.assertFalse(os.path.exists(os.path.join(PACKAGE_DIR, "SKILL.md")))
        with open(os.path.join(PACKAGE_DIR, "README.md"), encoding="utf-8") as f:
            self.assertTrue(f.readline().startswith("이 패키지는"))


if __name__ == "__main__":
    unittest.main()
