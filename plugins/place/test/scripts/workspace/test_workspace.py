import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import unittest

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
SRC = os.path.join(PLUGIN_DIR, "src")
SCRIPTS = os.path.join(SRC, "scripts")  # import 길 — 공용 libs 와 패키지를 이름으로 찾는다
PACKAGE_DIR = os.path.join(SCRIPTS, "workspace")
ENTRY = os.path.join(PACKAGE_DIR, "main.py")

GIT_ENV = {
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
}


def box(host, path):
    return {"method": "ssh", "host": host, "user": "u", "port": 22, "via": None, "from": {},
            "kind": "mac", "use": "", "path": path, "units": []}


class WorkspaceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        top = os.path.realpath(self.tmp.name)
        self.projects = os.path.join(top, "projects")
        self.root = os.path.join(self.projects, "repo")
        os.makedirs(self.root)
        self.settings_file = os.path.join(top, "studio.local.json")
        self.machines = {"me": box("127.0.0.1", self.projects),
                         "hub": box("192.0.2.1", "/nowhere"),
                         "nopath": box("192.0.2.2", None)}
        self.set_hub("me")
        self.env = dict(os.environ, STUDIO_SETTINGS=self.settings_file, **GIT_ENV)
        self.git(self.root, "init", "-q", "-b", "main")
        self.commit(self.root, "first")
        self.git(self.root, "branch", "tech/main")
        self.git(self.root, "branch", "other")
        self.folder = os.path.join(self.projects, "repo-w1")

    def tearDown(self):
        self.tmp.cleanup()

    def set_hub(self, hub):
        """시험용 세팅 파일 — machines·project 가 각자 자기 칸(place.machines·place.project)을 읽는다."""
        project = {"repo": "repo", "origin": "x", "hub": hub, "base": "tech/main"}
        with open(self.settings_file, "w") as f:
            json.dump({"place": {"machines": self.machines, "project": project}}, f)

    def git(self, where, *args):
        done = subprocess.run(["git", "-C", where] + list(args), env=getattr(self, "env", None) or
                              dict(os.environ, **GIT_ENV), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True)
        return done.returncode, done.stdout.strip()

    def commit(self, where, message):
        self.git(where, "commit", "-q", "--allow-empty", "-m", message)
        return self.git(where, "rev-parse", "HEAD")[1]

    def ws(self, *args):
        return subprocess.run([sys.executable, ENTRY] + list(args), env=self.env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)

    def branch_exists(self, branch):
        return self.git(self.root, "rev-parse", "--verify", "--quiet", "refs/heads/" + branch)[0] == 0

    def base_of(self, branch):
        return self.git(self.root, "config", "--get", "branch.%s.workspaceBase" % branch)

    # open

    def test_open_on_hub(self):
        done = self.ws("open", "w1", "--branch", "feat/a")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout), {"machine": "me", "folder": self.folder,
                                                   "branch": "feat/a", "base": "tech/main", "adopted": None})
        self.assertTrue(os.path.isdir(self.folder))
        self.assertEqual(self.git(self.folder, "symbolic-ref", "--short", "HEAD")[1], "feat/a")
        self.assertEqual(self.base_of("feat/a"), (0, "tech/main"))
        self.assertEqual(self.git(self.root, "config", "--get", "branch.feat/a.merge")[0], 1)

    def test_open_with_base(self):
        done = self.ws("open", "w1", "--branch", "feat/a", "--base", "other", "--machine", "me")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.base_of("feat/a"), (0, "other"))

    def test_open_stops_when_folder_exists(self):
        os.makedirs(self.folder)
        done = self.ws("open", "w1", "--branch", "feat/a")
        self.assertEqual(done.returncode, 2)
        self.assertIn("폴더가 이미 있다", done.stderr)
        self.assertFalse(self.branch_exists("feat/a"))

    def tip(self, ref):
        return self.git(self.root, "rev-parse", ref)[1]

    def test_open_takes_over_an_old_branch_already_merged_into_base(self):
        # 같은 이름의 옛 가지(어디에도 안 열림, 바탕에 다 합쳐짐)는 지우지 않고 바탕 끝으로 앞으로 옮겨 연다
        self.git(self.root, "branch", "feat/a")
        old = self.tip("feat/a")
        self.git(self.root, "checkout", "-q", "tech/main")
        newer = self.commit(self.root, "newer on base")
        self.git(self.root, "checkout", "-q", "main")
        done = self.ws("open", "w1", "--branch", "feat/a")
        self.assertEqual(done.returncode, 0, done.stderr)
        seen = json.loads(done.stdout)
        self.assertEqual(seen["adopted"], {"from": old, "to": newer})
        self.assertEqual(self.tip("feat/a"), newer)
        self.assertEqual(self.git(self.folder, "symbolic-ref", "--short", "HEAD")[1], "feat/a")
        self.assertEqual(self.base_of("feat/a"), (0, "tech/main"))

    def test_open_stops_when_old_branch_has_commits_not_in_base(self):
        self.git(self.root, "checkout", "-q", "-b", "feat/a")
        self.commit(self.root, "only here one")
        self.commit(self.root, "only here two")
        self.git(self.root, "checkout", "-q", "main")
        before = self.tip("feat/a")
        done = self.ws("open", "w1", "--branch", "feat/a")
        self.assertEqual(done.returncode, 2)
        self.assertIn("브랜치가 이미 있다", done.stderr)
        self.assertIn("tech/main 에 없는 커밋 2개", done.stderr)
        self.assertIn("only here two", done.stderr)
        self.assertIn("그대로 여는 길은 없다", done.stderr)
        self.assertEqual(self.tip("feat/a"), before)
        self.assertFalse(os.path.exists(self.folder))

    def test_open_stops_when_old_branch_is_open_in_another_worktree(self):
        other = os.path.join(self.projects, "elsewhere")
        self.git(self.root, "worktree", "add", "-q", "-b", "feat/a", other, "tech/main")
        done = self.ws("open", "w1", "--branch", "feat/a")
        self.assertEqual(done.returncode, 2)
        self.assertIn("브랜치가 이미 있다", done.stderr)
        self.assertIn(other, done.stderr)
        self.assertFalse(os.path.exists(self.folder))

    def test_open_stops_when_branch_is_the_base_itself(self):
        done = self.ws("open", "w1", "--branch", "tech/main")
        self.assertEqual(done.returncode, 2)
        self.assertIn("바탕", done.stderr)
        self.assertFalse(os.path.exists(self.folder))

    def test_open_off_hub_takes_over_to_the_fetched_base(self):
        upstream = os.path.join(os.path.dirname(self.projects), "upstream")
        self.git(os.path.dirname(self.projects), "clone", "-q", self.root, upstream)
        self.git(upstream, "checkout", "-q", "tech/main")
        newer = self.commit(upstream, "newer on hub")
        self.git(self.root, "remote", "add", "origin", upstream)
        self.git(self.root, "branch", "feat/a")
        old = self.tip("feat/a")
        self.set_hub("hub")
        done = self.ws("open", "w1", "--branch", "feat/a")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["adopted"], {"from": old, "to": newer})
        self.assertEqual(self.tip("feat/a"), newer)

    def test_close_back_to_puts_a_taken_over_branch_back_and_keeps_it(self):
        # start 가 실패해 치울 때: 옮겨 연 가지는 만든 것이 아니므로 지우지 않고 원래 커밋으로 되돌린다
        self.git(self.root, "branch", "feat/a")
        old = self.tip("feat/a")
        self.git(self.root, "checkout", "-q", "tech/main")
        self.commit(self.root, "newer on base")
        self.git(self.root, "checkout", "-q", "main")
        self.assertEqual(self.ws("open", "w1", "--branch", "feat/a").returncode, 0)
        done = self.ws("close", "w1", "--back-to", old)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["back_to"], old)
        self.assertFalse(os.path.exists(self.folder))
        self.assertTrue(self.branch_exists("feat/a"))
        self.assertEqual(self.tip("feat/a"), old)

    def test_close_back_to_refuses_a_commit_that_is_not_behind(self):
        self.opened()
        self.commit(self.folder, "work")
        self.git(self.root, "branch", "-f", "tech/main", "feat/a")
        stray = self.commit(self.root, "on main only")
        done = self.ws("close", "w1", "--back-to", stray)
        self.assertEqual(done.returncode, 2)
        self.assertIn("뒤가 아니다", done.stderr)
        self.assertTrue(os.path.isdir(self.folder))
        self.assertTrue(self.branch_exists("feat/a"))

    def test_open_stops_when_machine_has_no_path(self):
        done = self.ws("open", "w1", "--branch", "feat/a", "--machine", "nopath")
        self.assertEqual(done.returncode, 2)
        self.assertIn("작업 경로를 둘 수 없다", done.stderr)

    def test_open_off_hub_fetches_base_first(self):
        upstream = os.path.join(os.path.dirname(self.projects), "upstream")
        self.git(os.path.dirname(self.projects), "clone", "-q", self.root, upstream)
        self.git(upstream, "checkout", "-q", "tech/main")
        newer = self.commit(upstream, "newer on hub")
        self.git(self.root, "remote", "add", "origin", upstream)
        self.set_hub("hub")
        done = self.ws("open", "w1", "--branch", "feat/a")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.git(self.folder, "rev-parse", "HEAD")[1], newer)
        self.assertEqual(self.base_of("feat/a"), (0, "tech/main"))

    def test_open_off_hub_stops_when_fetch_fails(self):
        self.git(self.root, "remote", "add", "origin", os.path.join(self.projects, "missing"))
        self.set_hub("hub")
        done = self.ws("open", "w1", "--branch", "feat/a")
        self.assertEqual(done.returncode, 2)
        self.assertIn("받아 오지 못했다", done.stderr)
        self.assertFalse(os.path.exists(self.folder))
        self.assertFalse(self.branch_exists("feat/a"))

    # show

    def test_show_before_and_after_open(self):
        done = self.ws("show", "w1")
        self.assertEqual(done.returncode, 0, done.stderr)
        # root = 그 기기의 본 저장소 자리, local = 부른 기기와 같은 기기인가
        self.assertEqual(json.loads(done.stdout), {"machine": "me", "folder": self.folder, "exists": False,
                                                   "branch": None, "base": None, "exec": ["sh", "-c"],
                                                   "root": self.root, "local": True})
        self.assertEqual(self.ws("open", "w1", "--branch", "feat/a").returncode, 0)
        done = self.ws("show", "w1", "--machine", "me")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout), {"machine": "me", "folder": self.folder, "exists": True,
                                                   "branch": "feat/a", "base": "tech/main", "exec": ["sh", "-c"],
                                                   "root": self.root, "local": True})

    def test_list_names_the_work_paths_of_the_machine(self):
        """list: 그 기기의 본 저장소에 걸린 작업 경로 가운데 <path>/<repo>-<이름> 꼴인 것의 이름(정렬). 본 저장소 자리·
        다른 자리의 워크트리·워크트리가 아닌 같은 꼴 폴더는 넣지 않는다."""
        done = self.ws("list")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout), {"machine": "me", "root": self.root, "names": []})
        self.assertEqual(self.ws("open", "w2", "--branch", "feat/b").returncode, 0)
        self.assertEqual(self.ws("open", "w1", "--branch", "feat/a").returncode, 0)
        os.makedirs(os.path.join(self.projects, "repo-plain"))  # 워크트리가 아니다
        elsewhere = os.path.join(os.path.dirname(self.projects), "elsewhere-x")
        self.git(self.root, "worktree", "add", "-q", "-b", "feat/x", elsewhere, "tech/main")
        done = self.ws("list", "--machine", "me")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["names"], ["w1", "w2"])
        self.assertEqual(self.ws("list", "--machine", "nopath").returncode, 2)

    def test_show_exec_runs_a_line_in_the_folder(self):
        # 약속: exec + [셸 한 줄] 을 실행하면 그 기기에서 그 한 줄이 돈다
        self.assertEqual(self.ws("open", "w1", "--branch", "feat/a").returncode, 0)
        seen = json.loads(self.ws("show", "w1").stdout)
        line = "cd %s && git symbolic-ref --short HEAD" % shlex.quote(seen["folder"])
        done = subprocess.run(seen["exec"] + [line], env=self.env, stdout=subprocess.PIPE,
                              universal_newlines=True)
        self.assertEqual(done.stdout.strip(), "feat/a")

    def test_show_stops_when_machine_has_no_path(self):
        done = self.ws("show", "w1", "--machine", "nopath")
        self.assertEqual(done.returncode, 2)
        self.assertIn("작업 경로를 둘 수 없다", done.stderr)

    # close

    def opened(self):
        done = self.ws("open", "w1", "--branch", "feat/a")
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_close_removes_worktree_branch_and_record(self):
        self.opened()
        done = self.ws("close", "w1")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["branch"], "feat/a")
        self.assertFalse(os.path.exists(self.folder))
        self.assertFalse(self.branch_exists("feat/a"))
        self.assertEqual(self.base_of("feat/a")[0], 1)
        self.assertNotIn(self.folder, self.git(self.root, "worktree", "list")[1])

    def test_close_after_merge_into_base(self):
        self.opened()
        self.commit(self.folder, "work")
        self.git(self.root, "branch", "-f", "tech/main", "feat/a")
        self.assertEqual(self.ws("close", "w1").returncode, 0)
        self.assertFalse(self.branch_exists("feat/a"))

    def test_close_stops_on_uncommitted_change(self):
        self.opened()
        with open(os.path.join(self.folder, "new.txt"), "w") as f:
            f.write("x")
        done = self.ws("close", "w1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("커밋 안 된 변경", done.stderr)
        self.assertTrue(os.path.isdir(self.folder))
        self.assertTrue(self.branch_exists("feat/a"))

    def test_close_stops_on_unmerged_commit(self):
        self.opened()
        self.commit(self.folder, "not merged yet")
        done = self.ws("close", "w1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("합쳐지지 않은 커밋", done.stderr)
        self.assertIn("not merged yet", done.stderr)
        self.assertTrue(os.path.isdir(self.folder))
        self.assertTrue(self.branch_exists("feat/a"))

    def test_close_stops_without_recorded_base(self):
        self.git(self.root, "worktree", "add", "-q", "-b", "feat/b", self.folder, "tech/main")
        done = self.ws("close", "w1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("바탕 브랜치가 없다", done.stderr)
        self.assertTrue(os.path.isdir(self.folder))
        self.assertTrue(self.branch_exists("feat/b"))

    def test_close_stops_when_base_is_the_branch_itself(self):
        self.opened()
        self.commit(self.folder, "not merged yet")
        self.git(self.root, "config", "branch.feat/a.workspaceBase", "feat/a")
        done = self.ws("close", "w1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("그 브랜치 자신", done.stderr)
        self.assertTrue(os.path.isdir(self.folder))
        self.assertTrue(self.branch_exists("feat/a"))

    def test_close_stops_when_base_branch_is_gone(self):
        self.opened()
        self.commit(self.folder, "not merged yet")
        self.git(self.root, "config", "branch.feat/a.workspaceBase", "no/such")
        done = self.ws("close", "w1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("바탕 브랜치가 이 저장소에 없다", done.stderr)
        self.assertTrue(os.path.isdir(self.folder))
        self.assertTrue(self.branch_exists("feat/a"))

    def test_close_keeps_branch_merged_elsewhere_but_not_into_base(self):
        # 다른 브랜치(other)에는 합쳐졌지만 바탕(tech/main)에는 안 합쳐진 것은 지우지 않는다
        self.opened()
        self.commit(self.folder, "only in other")
        self.git(self.root, "branch", "-f", "other", "feat/a")
        done = self.ws("close", "w1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("합쳐지지 않은 커밋", done.stderr)
        self.assertTrue(self.branch_exists("feat/a"))

    def test_delete_refuses_when_branch_moved_after_check(self):
        # 확인한 커밋과 지금 브랜치가 다르면 git 이 조건부 삭제를 거절한다(코드가 기대는 장치)
        self.opened()
        checked = self.git(self.root, "rev-parse", "refs/heads/feat/a")[1]
        self.commit(self.folder, "arrived after the check")
        code, _ = self.git(self.root, "update-ref", "-d", "refs/heads/feat/a", checked)
        self.assertNotEqual(code, 0)
        self.assertTrue(self.branch_exists("feat/a"))

    # check

    def test_check_closable_changes_nothing(self):
        self.opened()
        done = self.ws("check", "w1")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout), {"machine": "me", "folder": self.folder, "closable": True,
                                                   "reason": None, "branch": "feat/a", "base": "tech/main"})
        self.assertTrue(os.path.isdir(self.folder))
        self.assertTrue(self.branch_exists("feat/a"))

    def test_check_tells_why_not_closable_like_close(self):
        self.opened()
        self.commit(self.folder, "not merged yet")
        done = self.ws("check", "w1")
        self.assertEqual(done.returncode, 0, done.stderr)
        seen = json.loads(done.stdout)
        self.assertEqual((seen["closable"], seen["branch"], seen["base"]), (False, None, None))
        self.assertIn("합쳐지지 않은 커밋", seen["reason"])
        self.assertIn("not merged yet", seen["reason"])
        self.assertTrue(self.branch_exists("feat/a"))
        missing = json.loads(self.ws("check", "w2").stdout)
        self.assertFalse(missing["closable"])
        self.assertIn("작업 경로가 없다", missing["reason"])

    def test_close_stops_when_missing(self):
        done = self.ws("close", "w1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("작업 경로가 없다", done.stderr)


# 가짜 ssh: 다른 기기를 흉내 — 마지막 낱말(셸 한 줄)을 이 기기에서 돌린다(표준 입력·출력은 그대로).
FAKE_SSH = """#!/bin/sh
for a; do last=$a; done
exec sh -c "$last"
"""


class SkeletonTest(unittest.TestCase):
    """workspace skeleton — place 의 칸 자리만 모은 빈 뼈대(machines·project 의 config skeleton 을 엮음). 세팅 파일을 읽지 않는다."""

    def test_skeleton_joins_both_sections_without_reading_settings(self):
        env = dict(os.environ, STUDIO_SETTINGS="/nonexistent/studio.local.json", **GIT_ENV)
        done = subprocess.run([sys.executable, ENTRY, "skeleton"], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout), {"place": {"machines": {}, "project": {
            "repo": None, "origin": None, "hub": None, "base": None}}})


class FarBase(unittest.TestCase):
    """다른 기기 far(가짜 ssh) — 그 기기의 본 저장소는 <far>/repo(이 저장소를 복제한 것). 도우미는 WorkspaceTest 것을 빌린다
    (그 시험들을 다시 돌지 않게 물려받지 않는다)."""

    tearDown = WorkspaceTest.tearDown
    set_hub = WorkspaceTest.set_hub
    git = WorkspaceTest.git
    commit = WorkspaceTest.commit
    ws = WorkspaceTest.ws
    branch_exists = WorkspaceTest.branch_exists
    tip = WorkspaceTest.tip
    base_of = WorkspaceTest.base_of

    def setUp(self):
        WorkspaceTest.setUp(self)
        top = os.path.dirname(self.projects)
        self.bin = os.path.join(top, "bin")
        os.makedirs(self.bin)
        with open(os.path.join(self.bin, "ssh"), "w") as f:
            f.write(FAKE_SSH)
        os.chmod(os.path.join(self.bin, "ssh"), 0o755)
        self.env["PATH"] = self.bin + ":" + self.env["PATH"]
        self.far = os.path.join(top, "far")
        os.makedirs(self.far)
        self.far_root = os.path.join(self.far, "repo")
        self.git(self.far, "clone", "-q", self.root, self.far_root)
        self.git(self.far_root, "branch", "tech/main", "origin/tech/main")
        self.machines["far"] = box("192.0.2.9", self.far)
        self.machines["far"]["from"] = {"me": {"key": os.devnull, "host": None, "port": None}}
        self.set_hub("me")
        self.far_folder = os.path.join(self.far, "repo-w1")

    def ok(self, *args):
        done = self.ws(*args)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)


class PutFileTest(FarBase):
    SECRET = '{"place": {"x": "s3cr3t-value"}}\n'

    def source(self):
        path = os.path.join(os.path.dirname(self.projects), "give.json")
        with open(path, "w") as f:
            f.write(self.SECRET)
        return path

    def test_put_on_another_machine_whole_and_owner_only(self):
        rel = os.path.join(".claude", "x.local.json")
        done = self.ws("put-file", rel, "--from", self.source(), "--machine", "far")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("s3cr3t", done.stdout + done.stderr)  # 내용은 어디에도 내지 않는다
        got = json.loads(done.stdout)
        path = os.path.join(self.far_root, rel)
        self.assertEqual(got, {"machine": "far", "root": self.far_root, "path": path, "put": True,
                               "made": os.path.join(self.far_root, ".claude"), "same": False, "replaced": False,
                               "backup": None})
        with open(path) as f:
            self.assertEqual(f.read(), self.SECRET)
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(os.path.dirname(path)).st_mode & 0o777, 0o700)
        self.assertEqual([n for n in os.listdir(os.path.dirname(path))], ["x.local.json"])  # 임시 파일이 안 남는다

    def test_present_file_is_left_alone(self):
        rel = os.path.join(".claude", "x.local.json")
        path = os.path.join(self.far_root, rel)
        os.makedirs(os.path.dirname(path))
        with open(path, "w") as f:
            f.write("mine\n")
        os.chmod(path, 0o644)
        got = self.ok("put-file", rel, "--from", self.source(), "--machine", "far")
        self.assertEqual((got["put"], got["made"]), (False, None))
        with open(path) as f:
            self.assertEqual(f.read(), "mine\n")
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o644)
        self.assertEqual((got["same"], got["replaced"], got["backup"]), (False, False, None))  # 다르다고만 알린다

    def put_mine(self, rel, text="mine\n"):
        path = os.path.join(self.far_root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        os.chmod(path, 0o644)
        return path

    def test_present_same_file_says_same(self):
        rel = os.path.join(".claude", "x.local.json")
        path = self.put_mine(rel, self.SECRET)
        for extra in ([], ["--replace"]):
            got = self.ok("put-file", rel, "--from", self.source(), "--machine", "far", *extra)
            self.assertEqual((got["put"], got["same"], got["replaced"], got["backup"]), (False, True, False, None))
        self.assertEqual(sorted(os.listdir(os.path.dirname(path))), ["x.local.json"])  # 백업도 안 만든다
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o644)

    def test_replace_overwrites_and_keeps_one_owner_only_backup(self):
        rel = os.path.join(".claude", "x.local.json")
        path = self.put_mine(rel)
        done = self.ws("put-file", rel, "--from", self.source(), "--machine", "far", "--replace")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("s3cr3t", done.stdout + done.stderr)
        self.assertNotIn("mine", done.stdout + done.stderr)
        got = json.loads(done.stdout)
        backup = os.path.join(self.far_root, ".claude", "x.bak.local.json")  # 끝 꼴(.local.json)을 남겨 같은 무시 규칙에 걸린다
        self.assertEqual(got, {"machine": "far", "root": self.far_root, "path": path, "put": False, "made": None,
                               "same": False, "replaced": True, "backup": backup})
        with open(path) as f:
            self.assertEqual(f.read(), self.SECRET)
        with open(backup) as f:
            self.assertEqual(f.read(), "mine\n")
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(backup).st_mode & 0o777, 0o600)
        self.assertEqual(sorted(os.listdir(os.path.dirname(path))), ["x.bak.local.json", "x.local.json"])
        # 다시 덮으면 백업은 하나(최신)만
        self.put_mine(rel, "second\n")
        got = self.ok("put-file", rel, "--from", self.source(), "--machine", "far", "--replace")
        self.assertEqual(got["backup"], backup)
        with open(backup) as f:
            self.assertEqual(f.read(), "second\n")
        self.assertEqual(sorted(os.listdir(os.path.dirname(path))), ["x.bak.local.json", "x.local.json"])

    def test_replace_puts_when_missing_and_refuses_what_is_not_a_plain_file(self):
        rel = os.path.join(".claude", "x.local.json")
        got = self.ok("put-file", rel, "--from", self.source(), "--machine", "far", "--replace")
        self.assertEqual((got["put"], got["replaced"], got["backup"]), (True, False, None))
        os.remove(os.path.join(self.far_root, rel))
        os.makedirs(os.path.join(self.far_root, rel))
        done = self.ws("put-file", rel, "--from", self.source(), "--machine", "far", "--replace")
        self.assertEqual(done.returncode, 2)
        self.assertIn("보통 파일이 아니라 덮지 않았다", done.stderr)
        self.assertNotIn("s3cr3t", done.stdout + done.stderr)

    def test_replace_onto_the_very_source_file_does_nothing(self):
        rel = os.path.join(".claude", "x.local.json")
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(self.SECRET)
        before = os.stat(path)
        got = self.ok("put-file", rel, "--from", path, "--replace")
        self.assertEqual((got["put"], got["same"], got["replaced"], got["backup"]), (False, True, False, None))
        self.assertEqual(os.stat(path).st_ino, before.st_ino)
        self.assertEqual(sorted(os.listdir(os.path.dirname(path))), ["x.local.json"])

    def test_existing_folder_is_not_made_and_drop_takes_back_only_what_was_put(self):
        os.makedirs(os.path.join(self.far_root, ".claude"))
        rel = os.path.join(".claude", "x.local.json")
        got = self.ok("put-file", rel, "--from", self.source(), "--machine", "far")
        self.assertEqual((got["put"], got["made"]), (True, None))
        self.ok("drop-file", rel, "--machine", "far")
        self.assertEqual(os.listdir(os.path.join(self.far_root, ".claude")), [])  # 있던 폴더는 남는다

    def test_drop_walks_the_folders_it_made(self):
        rel = os.path.join("a", "b", "f")
        got = self.ok("put-file", rel, "--from", self.source(), "--machine", "far")
        self.assertEqual(got["made"], os.path.join(self.far_root, "a"))
        self.ok("drop-file", rel, "--machine", "far", "--made", got["made"])
        self.assertFalse(os.path.exists(os.path.join(self.far_root, "a")))
        self.assertTrue(os.path.isdir(self.far_root))

    def test_bad_paths_and_missing_things_stop(self):
        for rel in ("/abs", "../out", ".", ""):
            done = self.ws("put-file", rel, "--from", self.source(), "--machine", "far")
            self.assertEqual(done.returncode, 2, rel)
            self.assertIn("상대 경로", done.stderr)
        done = self.ws("put-file", "f", "--from", os.path.join(self.far, "none"), "--machine", "far")
        self.assertEqual(done.returncode, 2)
        self.assertIn("둘 파일을 읽지 못했다", done.stderr)
        os.rename(self.far_root, self.far_root + "-gone")
        done = self.ws("put-file", "f", "--from", self.source(), "--machine", "far")
        self.assertEqual(done.returncode, 2)
        self.assertIn("본 저장소 자리가 없다", done.stderr)
        os.rename(self.far_root + "-gone", self.far_root)
        done = self.ws("drop-file", "f", "--machine", "far", "--made", "/elsewhere")
        self.assertEqual(done.returncode, 2)
        self.assertIn("본 저장소 자리 아래가 아니다", done.stderr)
        done = self.ws("drop-file", "nothing", "--machine", "far")
        self.assertEqual(done.returncode, 2)
        self.assertIn("파일이 없다", done.stderr)


class FetchTest(FarBase):
    def far_opened(self, commits=1):
        self.ok("open", "w1", "--branch", "feat/a", "--machine", "far")
        tip = None
        for i in range(commits):
            tip = self.commit(self.far_folder, "far work %d" % i)
        return tip

    def test_branch_of_another_machine_is_taken(self):
        tip = self.far_opened(2)
        self.assertFalse(self.branch_exists("feat/a"))
        got = self.ok("fetch", "w1", "--branch", "feat/a", "--machine", "far")
        self.assertEqual(got, {"machine": "far", "folder": self.far_folder, "branch": "feat/a", "into": "feat/a",
                               "root": self.root, "sha": tip, "fetched": True, "moved": "new", "taken": True,
                               "reason": None})
        self.assertEqual(self.tip("feat/a"), tip)
        self.assertEqual(self.git(self.root, "log", "-1", "--format=%s", "feat/a")[1], "far work 1")
        # 또 부르면 옮길 것이 없다
        again = self.ok("fetch", "w1", "--branch", "feat/a", "--machine", "far")
        self.assertEqual((again["fetched"], again["moved"]), (False, "same"))
        # 앞으로 더 간 것은 앞으로만 옮긴다
        newer = self.commit(self.far_folder, "far work more")
        more = self.ok("fetch", "w1", "--branch", "feat/a", "--machine", "far")
        self.assertEqual((more["fetched"], more["moved"], self.tip("feat/a")), (True, "forward", newer))

    def test_into_another_name(self):
        tip = self.far_opened()
        got = self.ok("fetch", "w1", "--branch", "feat/a", "--into", "take/a", "--machine", "far")
        self.assertEqual((got["into"], got["moved"]), ("take/a", "new"))
        self.assertEqual(self.tip("take/a"), tip)
        self.assertFalse(self.branch_exists("feat/a"))

    def test_diverged_branch_here_is_not_moved(self):
        self.far_opened()
        self.git(self.root, "branch", "feat/a", "tech/main")
        self.git(self.root, "checkout", "-q", "feat/a")
        mine = self.commit(self.root, "here only")
        self.git(self.root, "checkout", "-q", "main")
        got = self.ok("fetch", "w1", "--branch", "feat/a", "--machine", "far")
        self.assertEqual((got["taken"], got["moved"]), (False, None))
        self.assertIn("갈라졌다", got["reason"])
        self.assertEqual(self.tip("feat/a"), mine)

    def test_same_machine_only_tells_the_tip(self):
        self.ok("open", "w1", "--branch", "feat/a")
        tip = self.commit(self.folder, "here work")
        got = self.ok("fetch", "w1", "--branch", "feat/a")
        self.assertEqual((got["machine"], got["sha"], got["fetched"], got["moved"], got["taken"]),
                         ("me", tip, False, "same", True))

    def test_missing_branch_or_workspace_stops(self):
        done = self.ws("fetch", "w1", "--branch", "feat/a", "--machine", "far")
        self.assertEqual(done.returncode, 2)
        self.assertIn("작업 경로가 없다", done.stderr)
        self.far_opened()
        done = self.ws("fetch", "w1", "--branch", "nope", "--machine", "far")
        self.assertEqual(done.returncode, 2)
        self.assertIn("가지가 없다", done.stderr)
        self.assertFalse(self.branch_exists("nope"))


class RootTest(FarBase):
    """root — 그 기기의 본 저장소 자리와 실행 앞머리, --create 면 없을 때 빈 저장소를 만들고 원격 주소를 적는다."""

    def test_far_root_tells_exec_and_root(self):
        got = self.ok("root", "--machine", "far")
        self.assertEqual((got["machine"], got["root"], got["local"], got["exists"], got["created"]),
                         ("far", self.far_root, False, True, False))
        self.assertEqual(got["exec"][0], "ssh")

    def test_here_root_is_this_repo(self):
        got = self.ok("root")
        self.assertEqual((got["machine"], got["root"], got["local"], got["exists"], got["exec"]),
                         ("me", self.root, True, True, ["sh", "-c"]))

    def test_missing_root_is_told_and_made_only_with_create(self):
        os.rename(self.far_root, self.far_root + "-old")
        got = self.ok("root", "--machine", "far")
        self.assertEqual((got["exists"], got["created"]), (False, False))
        self.assertFalse(os.path.exists(self.far_root))
        made = self.ok("root", "--machine", "far", "--create")
        self.assertEqual((made["exists"], made["created"]), (True, True))
        self.assertEqual(self.git(self.far_root, "config", "--get", "remote.origin.url"), (0, "x"))
        self.assertEqual(self.git(self.far_root, "rev-parse", "--is-bare-repository"), (0, "false"))
        again = self.ok("root", "--machine", "far", "--create")
        self.assertEqual((again["exists"], again["created"]), (True, False))

    def test_create_refuses_a_folder_that_is_not_a_repo(self):
        os.rename(self.far_root, self.far_root + "-old")
        os.makedirs(self.far_root)
        with open(os.path.join(self.far_root, "x"), "w") as f:
            f.write("x")
        done = self.ws("root", "--machine", "far", "--create")
        self.assertEqual(done.returncode, 2)
        self.assertIn("git 저장소가 아닌", done.stderr)


class MachinesTest(FarBase):
    """machines — 세팅에 적힌 기기들(적힌 차례)과 지금 기기에서 그 기기로 닿는 실행 앞머리. 그 기기에 닿아 보지는 않는다."""

    def test_lists_machines_in_settings_order_with_exec(self):
        got = self.ok("machines")
        self.assertEqual(got["current"], "me")
        self.assertEqual([m["name"] for m in got["machines"]], ["me", "hub", "nopath", "far"])  # 세팅에 적힌 차례
        me, _, nopath, far = got["machines"]
        self.assertEqual((me["local"], me["exec"], me["exec_error"], me["path"]), (True, ["sh", "-c"], None, self.projects))
        self.assertEqual((far["local"], far["exec"][0], far["exec_error"], far["path"]), (False, "ssh", None, self.far))
        self.assertEqual((nopath["local"], nopath["path"]), (False, None))
        self.assertIsNone(nopath["exec"])  # 지금 기기에서 닿는 길(from)이 없다
        self.assertTrue(nopath["exec_error"])


class SendTest(FarBase):
    """send — 이 기기의 본 저장소의 가지 하나를 그 기기의 본 저장소로(fetch 의 반대 방향, 앞으로만)."""

    def here_branch(self, name="feat/s", commits=1):
        self.git(self.root, "branch", name, "tech/main")
        self.git(self.root, "checkout", "-q", name)
        tip = None
        for i in range(commits):
            tip = self.commit(self.root, "here %s %d" % (name, i))
        self.git(self.root, "checkout", "-q", "main")
        return tip

    def far_tip(self, branch):
        code, out = self.git(self.far_root, "rev-parse", "--verify", "--quiet", "refs/heads/" + branch)
        return out if code == 0 else None

    def test_branch_goes_to_the_other_machine_forward_only(self):
        tip = self.here_branch(commits=2)
        got = self.ok("send", "--branch", "feat/s", "--machine", "far")
        self.assertEqual(got, {"machine": "far", "root": self.far_root, "branch": "feat/s", "into": "feat/s",
                               "sha": tip, "sent": True, "moved": "new", "taken": True, "reason": None,
                               "behind": False, "held": None})
        self.assertEqual(self.far_tip("feat/s"), tip)
        again = self.ok("send", "--branch", "feat/s", "--machine", "far")
        self.assertEqual((again["sent"], again["moved"]), (False, "same"))
        self.git(self.root, "checkout", "-q", "feat/s")
        newer = self.commit(self.root, "more")
        self.git(self.root, "checkout", "-q", "main")
        more = self.ok("send", "--branch", "feat/s", "--machine", "far")
        self.assertEqual((more["sent"], more["moved"], self.far_tip("feat/s")), (True, "forward", newer))

    def test_diverged_branch_there_is_not_moved(self):
        self.here_branch()
        self.git(self.far_root, "branch", "feat/s", "tech/main")
        self.git(self.far_root, "checkout", "-q", "feat/s")
        theirs = self.commit(self.far_root, "far only")
        self.git(self.far_root, "checkout", "-q", "main")
        got = self.ok("send", "--branch", "feat/s", "--machine", "far")
        self.assertEqual((got["taken"], got["moved"]), (False, None))
        self.assertIn("갈라졌다", got["reason"])
        self.assertEqual(got["behind"], False)
        self.assertEqual(self.far_tip("feat/s"), theirs)

    def test_branch_already_ahead_there_is_behind_not_diverged(self):
        tip = self.here_branch()
        self.ok("send", "--branch", "feat/s", "--machine", "far")
        self.git(self.far_root, "checkout", "-q", "feat/s")
        ahead = self.commit(self.far_root, "far ahead")
        self.git(self.far_root, "checkout", "-q", "main")
        got = self.ok("send", "--branch", "feat/s", "--machine", "far")
        self.assertEqual((got["taken"], got["moved"], got["behind"], got["sha"]), (False, None, True, tip))
        self.assertIn("앞서 있다", got["reason"])
        self.assertEqual(self.far_tip("feat/s"), ahead)  # 받는 쪽은 그대로

    def test_into_a_new_empty_repo_and_another_name(self):
        tip = self.here_branch()
        os.rename(self.far_root, self.far_root + "-old")
        self.ok("root", "--machine", "far", "--create")
        got = self.ok("send", "--branch", "feat/s", "--into", "lead/s", "--machine", "far")
        self.assertEqual((got["into"], got["moved"], got["sent"]), ("lead/s", "new", True))
        self.assertEqual(self.far_tip("lead/s"), tip)
        # 그 기기 git 의 기본 가지 이름이 무엇이든 보낼 가지가 새 저장소의 열린 가지가 아니다(받기를 거절하지 않는다)
        self.assertEqual(self.ok("send", "--branch", "main", "--machine", "far")["moved"], "new")
        self.assertEqual(self.git(self.far_root, "symbolic-ref", "HEAD"), (0, "refs/heads/workspace-unborn"))

    def test_same_machine_moves_nothing(self):
        tip = self.here_branch()
        got = self.ok("send", "--branch", "feat/s")
        self.assertEqual((got["machine"], got["sha"], got["sent"], got["moved"], got["taken"]),
                         ("me", tip, False, "same", True))

    def far_holder(self, branch="feat/s"):
        """그 기기의 옛 작업 경로가 그 가지를 쥐고 있다(체크아웃)."""
        held = os.path.join(self.far, "repo-old")
        self.assertEqual(self.git(self.far_root, "worktree", "add", "-q", held, branch)[0], 0)
        return held

    def here_more(self, branch="feat/s", name=None):
        self.git(self.root, "checkout", "-q", branch)
        if name:
            with open(os.path.join(self.root, name), "w") as f:
                f.write("here\n")
            self.git(self.root, "add", name)
        newer = self.commit(self.root, "more")
        self.git(self.root, "checkout", "-q", "main")
        return newer

    def test_clean_holder_there_is_fast_forwarded(self):
        self.here_branch()
        self.ok("send", "--branch", "feat/s", "--machine", "far")
        held = self.far_holder()
        newer = self.here_more()
        got = self.ok("send", "--branch", "feat/s", "--machine", "far")
        self.assertEqual((got["taken"], got["moved"], got["held"]),
                         (True, "forward", {"worktree": held, "action": "fast-forwarded"}))
        self.assertEqual(self.far_tip("feat/s"), newer)
        self.assertEqual(self.git(held, "rev-parse", "HEAD"), (0, newer))
        self.assertEqual(self.git(held, "status", "--porcelain"), (0, ""))

    def test_dirty_holder_there_stops_and_tells_why(self):
        self.here_branch()
        self.ok("send", "--branch", "feat/s", "--machine", "far")
        held = self.far_holder()
        before = self.far_tip("feat/s")
        with open(os.path.join(held, "staged.txt"), "w") as f:
            f.write("x\n")
        self.git(held, "add", "staged.txt")
        self.here_more()
        done = self.ws("send", "--branch", "feat/s", "--machine", "far")
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertIn(held, done.stderr)
        self.assertIn("커밋 안 된 변경 1개", done.stderr)
        self.assertEqual(self.far_tip("feat/s"), before)

    def test_diverged_holder_there_is_told(self):
        self.here_branch()
        self.git(self.far_root, "branch", "feat/s", "tech/main")
        held = self.far_holder()
        theirs = self.commit(held, "far only")
        got = self.ok("send", "--branch", "feat/s", "--machine", "far")
        self.assertEqual((got["taken"], got["moved"], got["held"]),
                         (False, None, {"worktree": held, "action": "diverged"}))
        self.assertIn(held, got["reason"])
        self.assertIn("갈라졌다", got["reason"])
        self.assertEqual(self.far_tip("feat/s"), theirs)

    def test_holder_untracked_file_in_the_way_stops(self):
        self.here_branch()
        self.ok("send", "--branch", "feat/s", "--machine", "far")
        held = self.far_holder()
        before = self.far_tip("feat/s")
        with open(os.path.join(held, "new.txt"), "w") as f:
            f.write("far untracked\n")
        self.here_more(name="new.txt")
        done = self.ws("send", "--branch", "feat/s", "--machine", "far")
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertIn(held, done.stderr)
        self.assertEqual(self.far_tip("feat/s"), before)
        with open(os.path.join(held, "new.txt")) as f:
            self.assertEqual(f.read(), "far untracked\n")

    def test_missing_branch_or_root_stops(self):
        done = self.ws("send", "--branch", "nope", "--machine", "far")
        self.assertEqual(done.returncode, 2)
        self.assertIn("가지가 없다", done.stderr)
        self.here_branch()
        os.rename(self.far_root, self.far_root + "-old")
        done = self.ws("send", "--branch", "feat/s", "--machine", "far")
        self.assertEqual(done.returncode, 2)
        self.assertIn("본 저장소가 없다", done.stderr)


class CarryTest(FarBase):
    """다른 기기로 작업 경로를 옮겨 놓는 재료(place 의 말로): 다른 기기의 가지 보내기(send --from), 있는 가지를 그대로 열기
    (open --as-is), 커밋 안 된 변경을 그 기기의 같은 이름 작업 경로에 옮겨 놓기(copy-changes), 가지는 두고 작업 경로만 치우기
    (close --keep-branch [--changes <지문>])."""

    def far_branch(self, name="feat/a", commits=2):
        self.git(self.far_root, "branch", name, "tech/main")
        self.git(self.far_root, "checkout", "-q", name)
        tip = None
        for i in range(commits):
            tip = self.commit(self.far_root, "far %s %d" % (name, i))
        self.git(self.far_root, "checkout", "-q", "main")
        return tip

    def here_open(self, branch="feat/a"):
        self.ok("open", "w1", "--branch", branch)
        with open(os.path.join(self.folder, "keep.txt"), "w") as f:
            f.write("one\ntwo\n")
        with open(os.path.join(self.folder, "gone.txt"), "w") as f:
            f.write("bye\n")
        with open(os.path.join(self.folder, ".gitignore"), "w") as f:
            f.write("*.log\n")
        self.git(self.folder, "add", "-A")
        return self.commit(self.folder, "base files")

    def dirty(self):
        """추적하는 파일 고침·지움·실행 비트, 올려 둔(staged) 새 파일, 추적 안 된 새 파일(하위 폴더·두 바이트 아닌 것), 무시된 파일."""
        with open(os.path.join(self.folder, "keep.txt"), "a") as f:
            f.write("three\n")
        os.remove(os.path.join(self.folder, "gone.txt"))
        with open(os.path.join(self.folder, "staged.txt"), "w") as f:
            f.write("staged\n")
        self.git(self.folder, "add", "staged.txt")
        os.makedirs(os.path.join(self.folder, "sub dir"))
        with open(os.path.join(self.folder, "sub dir", "new 한글.bin"), "wb") as f:
            f.write(bytes(range(256)) * 3)
        with open(os.path.join(self.folder, "run.sh"), "w") as f:
            f.write("echo hi\n")
        os.chmod(os.path.join(self.folder, "run.sh"), 0o755)
        with open(os.path.join(self.folder, "noise.log"), "w") as f:
            f.write("ignored\n")

    def status(self, folder):
        return self.git(folder, "status", "--porcelain", "--untracked-files=all")[1]

    def test_send_from_another_machine(self):
        tip = self.far_branch()
        got = self.ok("send", "--branch", "feat/a", "--from", "far")
        self.assertEqual(got, {"machine": "me", "root": self.root, "branch": "feat/a", "into": "feat/a",
                               "sha": tip, "sent": True, "moved": "new", "taken": True, "reason": None,
                               "behind": False, "held": None})
        self.assertEqual(self.tip("feat/a"), tip)
        same = self.ok("send", "--branch", "feat/a", "--from", "far", "--machine", "far")
        self.assertEqual((same["machine"], same["sent"], same["moved"]), ("far", False, "same"))
        done = self.ws("send", "--branch", "nope", "--from", "far")
        self.assertEqual(done.returncode, 2)
        self.assertIn("far 기기", done.stderr)

    def test_open_as_is_takes_an_existing_branch_without_moving_it(self):
        tip = self.far_branch()
        self.ok("send", "--branch", "feat/a", "--from", "far")
        plain = self.ws("open", "w1", "--branch", "feat/a")  # 그냥 open 은 바탕에 없는 커밋이 있으면 멈춘다(그대로)
        self.assertEqual(plain.returncode, 2)
        got = self.ok("open", "w1", "--branch", "feat/a", "--base", "other", "--as-is")
        self.assertEqual(got, {"machine": "me", "folder": self.folder, "branch": "feat/a", "base": "other",
                               "adopted": None})
        self.assertEqual(self.tip("feat/a"), tip)
        self.assertEqual(self.git(self.folder, "rev-parse", "HEAD")[1], tip)
        self.assertEqual(self.base_of("feat/a"), (0, "other"))
        self.assertEqual(self.ok("show", "w1")["base"], "other")
        done = self.ws("open", "w2", "--branch", "feat/a", "--as-is")  # 다른 작업 경로에 열려 있으면 멈춘다
        self.assertEqual(done.returncode, 2)
        self.assertIn(self.folder, done.stderr)
        done = self.ws("open", "w3", "--branch", "nope", "--as-is")
        self.assertEqual(done.returncode, 2)
        self.assertIn("가지가 없다", done.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.projects, "repo-w3")))

    def opened_both(self):
        head = self.here_open()
        self.ok("send", "--branch", "feat/a", "--machine", "far")
        self.ok("open", "w1", "--branch", "feat/a", "--machine", "far", "--as-is")
        return head

    def test_copy_changes_puts_the_same_state_there_and_leaves_here_alone(self):
        head = self.opened_both()
        self.dirty()
        before = self.status(self.folder)
        got = self.ok("copy-changes", "w1", "--to", "far")
        self.assertEqual((got["machine"], got["to"], got["folder"], got["to_folder"], got["head"], got["changed"]),
                         ("me", "far", self.folder, self.far_folder, head, True))
        self.assertRegex(got["tree"], r"^[0-9a-f]{40}$")
        self.assertEqual(self.status(self.folder), before)  # 이쪽은 그대로(올려 둔 것도)
        with open(os.path.join(self.far_folder, "keep.txt")) as f:
            self.assertEqual(f.read(), "one\ntwo\nthree\n")
        self.assertFalse(os.path.exists(os.path.join(self.far_folder, "gone.txt")))
        with open(os.path.join(self.far_folder, "sub dir", "new 한글.bin"), "rb") as f:
            self.assertEqual(f.read(), bytes(range(256)) * 3)
        self.assertTrue(os.access(os.path.join(self.far_folder, "run.sh"), os.X_OK))
        self.assertTrue(os.path.exists(os.path.join(self.far_folder, "staged.txt")))
        self.assertFalse(os.path.exists(os.path.join(self.far_folder, "noise.log")))  # 무시된 파일은 안 간다
        # 저쪽에 이미 고친 것이 있으면(같은 상태가 아니면) 바꾸지 않고 멈춘다
        done = self.ws("copy-changes", "w1", "--to", "far")
        self.assertEqual(done.returncode, 2)
        self.assertIn("커밋 안 된 변경", done.stderr)

    def test_copy_changes_with_nothing_changed_and_other_commit_stops(self):
        head = self.opened_both()
        got = self.ok("copy-changes", "w1", "--to", "far")
        self.assertEqual((got["changed"], got["head"]), (False, head))
        self.commit(self.far_folder, "far moved on")
        done = self.ws("copy-changes", "w1", "--to", "far")
        self.assertEqual(done.returncode, 2)
        self.assertIn("같은 커밋이 아니다", done.stderr)
        done = self.ws("copy-changes", "nobody", "--to", "far")
        self.assertEqual(done.returncode, 2)
        self.assertIn("작업 경로가 없다", done.stderr)

    def ops(self, folder):
        """작업 경로 안 운영 기록 폴더 하나 — 무시된 파일(*.log, 하위 폴더), 실행 비트, 걸림(링크)."""
        top = os.path.join(folder, "ops")
        os.makedirs(os.path.join(top, "deep"))
        with open(os.path.join(top, "a.log"), "w") as f:
            f.write("one\n")
        with open(os.path.join(top, "deep", "b 한글.log"), "wb") as f:
            f.write(bytes(range(256)))
        with open(os.path.join(top, "run.sh"), "w") as f:
            f.write("echo hi\n")
        os.chmod(os.path.join(top, "run.sh"), 0o755)
        os.symlink("a.log", os.path.join(top, "ln"))

    def test_copy_paths_carries_listed_places_even_ignored_and_leaves_here_alone(self):
        self.opened_both()
        self.ops(self.folder)
        got = self.ok("copy-paths", "w1", "--to", "far", "--path", "ops", "--path", "nope/dir")
        self.assertEqual((got["machine"], got["to"], got["folder"], got["to_folder"], got["copied"], got["missing"],
                          got["files"]), ("me", "far", self.folder, self.far_folder, ["ops"], ["nope/dir"], 4))
        self.assertRegex(got["digest"], r"^[0-9a-f]{40}$")
        with open(os.path.join(self.far_folder, "ops", "a.log")) as f:
            self.assertEqual(f.read(), "one\n")
        with open(os.path.join(self.far_folder, "ops", "deep", "b 한글.log"), "rb") as f:
            self.assertEqual(f.read(), bytes(range(256)))
        self.assertTrue(os.access(os.path.join(self.far_folder, "ops", "run.sh"), os.X_OK))
        self.assertEqual(os.readlink(os.path.join(self.far_folder, "ops", "ln")), "a.log")
        self.assertTrue(os.path.exists(os.path.join(self.folder, "ops", "a.log")))  # 이쪽은 그대로(복사)
        self.assertFalse(os.path.exists(os.path.join(self.far_folder, "nope")))
        # 저쪽에 다른 것이 이미 있으면 덮지 않고 지문이 달라 멈춘다
        with open(os.path.join(self.far_folder, "ops", "a.log"), "w") as f:
            f.write("theirs\n")
        done = self.ws("copy-paths", "w1", "--to", "far", "--path", "ops")
        self.assertEqual(done.returncode, 2)
        self.assertIn("지문이 다르다", done.stderr)
        with open(os.path.join(self.far_folder, "ops", "a.log")) as f:
            self.assertEqual(f.read(), "theirs\n")
        # 아무것도 없으면 옮길 것이 없다
        none = self.ok("copy-paths", "w1", "--to", "far", "--path", "nope")
        self.assertEqual((none["copied"], none["missing"], none["files"]), ([], ["nope"], 0))

    def test_copy_paths_refuses_places_outside_the_work_path(self):
        self.opened_both()
        for bad in ("../x", "/abs", ".git", ".git/hooks", "a/../../b", "", ".", "-x", "a\nb"):
            done = self.ws("copy-paths", "w1", "--to", "far", "--path", bad)
            self.assertEqual(done.returncode, 2, bad)
            self.assertIn("--path", done.stderr, bad)
        done = self.ws("copy-paths", "w1", "--to", "me", "--path", "ops")
        self.assertEqual(done.returncode, 2)
        self.assertIn("같은 기기", done.stderr)
        done = self.ws("copy-paths", "nobody", "--to", "far", "--path", "ops")
        self.assertEqual(done.returncode, 2)
        self.assertIn("작업 경로가 없다", done.stderr)

    def test_close_keep_branch_and_changes_by_fingerprint_only(self):
        tip = self.opened_both()  # 가지의 커밋(base files)은 바탕에 합쳐지지 않았다
        self.dirty()
        got = self.ok("copy-changes", "w1", "--to", "far", "--machine", "me")
        done = self.ws("close", "w1", "--keep-branch")  # 변경이 있으면 지문 없이는 치우지 않는다
        self.assertEqual(done.returncode, 2)
        self.assertIn("커밋 안 된 변경", done.stderr)
        done = self.ws("close", "w1", "--keep-branch", "--changes", "0" * 40)
        self.assertEqual(done.returncode, 2)
        self.assertIn("지문", done.stderr)
        self.assertTrue(os.path.exists(os.path.join(self.folder, "staged.txt")))
        gone = self.ok("close", "w1", "--keep-branch", "--changes", got["tree"])
        self.assertEqual(gone, {"machine": "me", "folder": self.folder, "branch": "feat/a", "base": "tech/main",
                                "kept": tip, "dropped_changes": True})
        self.assertFalse(os.path.exists(self.folder))
        self.assertEqual(self.tip("feat/a"), tip)  # 합쳐지지 않은 가지는 그대로
        self.assertEqual(self.base_of("feat/a"), (0, "tech/main"))
        # 깨끗한 작업 경로는 지문 없이도 — 저쪽(가지를 보낸 쪽 사본)도 같은 꼴로 치운다
        clean = self.ok("close", "w1", "--keep-branch", "--machine", "far", "--changes", got["tree"])
        self.assertEqual((clean["dropped_changes"], clean["kept"]), (True, self.git(self.far_root, "rev-parse", "feat/a")[1]))
        self.assertFalse(os.path.exists(self.far_folder))
        done = self.ws("close", "w1", "--back-to", "x", "--keep-branch")
        self.assertEqual(done.returncode, 2)


class NoForceTest(unittest.TestCase):
    def test_no_force_path_in_code(self):
        pattern = re.compile(r"""["'](--force|-f|-D|--delete --force)["']|(?i:force)""")
        for sub in ("commands", "libs"):
            for name in os.listdir(os.path.join(PACKAGE_DIR, sub)):
                if name.endswith(".py"):
                    with open(os.path.join(PACKAGE_DIR, sub, name), encoding="utf-8") as f:
                        self.assertIsNone(pattern.search(f.read()), name)
        with open(ENTRY, encoding="utf-8") as f:
            self.assertIsNone(pattern.search(f.read()))


class PluginShapeTest(unittest.TestCase):
    def test_skills_of_the_plugin(self):
        plugin = PLUGIN_DIR
        found = sorted(os.path.relpath(os.path.join(base, n), plugin) for base, _, names in os.walk(plugin)
                       for n in names if n == "SKILL.md")
        self.assertEqual(found, [os.path.join("src", "skills", s, "SKILL.md") for s in ("machines", "settings")])


if __name__ == "__main__":
    unittest.main()
