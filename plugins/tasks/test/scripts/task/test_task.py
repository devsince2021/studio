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
PACKAGE_DIR = os.path.join(SCRIPTS, "task")
PACKAGES_DIR = SCRIPTS
PLUGIN_ROOT = PLUGIN_DIR
ENTRY = os.path.join(PACKAGE_DIR, "main.py")
LOWER = ("requirements", "progress", "history", "carry")

GIT_ENV = {
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
}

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


class Repo(object):
    """임시 저장소 repo 와 그 옆 작업 경로 repo-w1."""

    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory()
        top = os.path.realpath(self.tmp.name)
        self.env = dict(os.environ, **GIT_ENV)
        self.root = os.path.join(top, "repo")
        os.makedirs(self.root)
        self.git(self.root, "init", "-q", "-b", "main")
        with open(os.path.join(self.root, "a.txt"), "w") as f:
            f.write("a\n")
        self.git(self.root, "add", "a.txt")
        self.git(self.root, "commit", "-q", "-m", "first")
        self.wt = os.path.join(top, "repo-w1")
        self.git(self.root, "worktree", "add", "-q", "-b", "w1", self.wt, "main")

    def git(self, where, *args):
        done = subprocess.run(["git", "-c", "core.quotepath=off", "-C", where] + list(args), env=self.env, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True)
        return done.returncode, done.stdout.strip()

    def task(self, where, *args):
        return subprocess.run([sys.executable, ENTRY] + list(args), cwd=where, env=self.env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)

    def head(self, where):
        return self.git(where, "rev-parse", "HEAD")[1]

    def files_in(self, where, rev="HEAD"):
        return self.git(where, "show", "--name-only", "--format=", rev)[1].splitlines()

    def cleanup(self):
        self.tmp.cleanup()


class TaskBase(unittest.TestCase):
    def setUp(self):
        self.repo = Repo()
        self.wt = self.repo.wt

    def tearDown(self):
        self.repo.cleanup()

    def ok(self, *args, **kw):
        done = self.repo.task(kw.get("where", self.wt), *args)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def stop(self, *args, **kw):
        done = self.repo.task(kw.get("where", self.wt), *args)
        self.assertEqual(done.returncode, 2, done.stdout)
        return done.stderr

    def folder(self, number=1, agent="w1", where=None):
        base = os.path.join(where or self.wt, ".agents", "tasks", agent)
        hits = [n for n in os.listdir(base) if n.startswith("%d-" % number)]
        return os.path.join(base, hits[0])

    def fill(self, text=GOOD, number=1):
        with open(os.path.join(self.folder(number), "requirements.md"), "w", encoding="utf-8") as f:
            f.write(text)

    def state(self, number=1):
        return self.ok("show", str(number))["state"]

    def active(self, number=1):
        self.fill(number=number)
        self.ok("move", str(number), "active")

    def rel(self, number, name):
        return os.path.relpath(os.path.join(self.folder(number), name), self.wt)


class TaskTest(TaskBase):
    # open

    def test_open_makes_files_and_one_commit(self):
        before = self.repo.head(self.wt)
        made = self.ok("open", "로그인-고침")
        self.assertEqual((made["task"], made["number"], made["state"]), ("w1/1", 1, "open"))
        folder = os.path.join(self.wt, ".agents", "tasks", "w1", "1-로그인-고침")
        self.assertEqual(made["folder"], folder)
        with open(os.path.join(folder, "task.json")) as f:
            self.assertEqual(json.load(f), {"number": 1, "name": "로그인-고침", "records": ".agents/tasks", "state": "open"})
        self.assertEqual(self.repo.git(self.wt, "rev-parse", "HEAD~1")[1], before)
        self.assertEqual(sorted(self.repo.files_in(self.wt)),
                         sorted(self.rel(1, n) for n in ("task.json", "requirements.md", "history.md", "carry.md")))
        self.assertEqual(self.repo.git(self.wt, "log", "-1", "--format=%s")[1], "task w1/1: open — 로그인-고침")
        self.assertEqual(self.repo.git(self.wt, "status", "--porcelain")[1], "")
        seen = self.ok("show", "1")
        self.assertEqual([line["text"] for line in seen["history"]], ["열림 — 로그인-고침"])
        self.assertEqual(seen["carry"], [])
        self.assertFalse(seen["requirements"]["ok"])

    def test_numbers_are_per_agent(self):
        self.assertEqual(self.ok("open", "a")["task"], "w1/1")
        self.assertEqual(self.ok("open", "b")["task"], "w1/2")
        self.assertEqual(self.ok("open", "c", "--agent", "other")["task"], "other/1")
        self.assertEqual(self.ok("open", "d", "--agent", "other")["task"], "other/2")
        self.assertEqual([t["number"] for t in self.ok("list")["tasks"]], [1, 2])
        self.assertEqual([t["name"] for t in self.ok("list", "--agent", "other")["tasks"]], ["c", "d"])

    def test_root_checkout_needs_agent(self):
        self.assertIn("--agent", self.stop("open", "x", where=self.repo.root))
        self.assertEqual(self.ok("open", "x", "--agent", "lead", where=self.repo.root)["task"], "lead/1")

    def test_outside_git_stops(self):
        with tempfile.TemporaryDirectory() as plain:
            self.assertIn("git", self.stop("list", where=plain))

    def test_bad_names(self):
        for name in ("a b", "a/b", ".x", ""):
            self.stop("open", name)
        self.stop("open", "x", "--agent", "a/b")

    # move

    def test_paths_outside_are_refused(self):
        self.ok("open", "x")
        self.assertIn("받지 않는 길", self.stop("move", "1", "done"))         # open→done
        self.ok("move", "1", "hold")                                          # open→hold
        self.assertIn("받지 않는 길", self.stop("move", "1", "open"))         # hold→open
        self.ok("move", "1", "active")                                        # hold→active: 검사 없음
        self.assertEqual(self.state(), "active")
        self.assertIn("받지 않는 길", self.stop("move", "1", "open"))         # active→open
        self.ok("move", "1", "done")
        for to in ("open", "active", "hold", "done"):
            self.assertIn("받지 않는 길", self.stop("move", "1", to))         # done→*
        self.stop("move", "1", "closed")
        self.assertEqual(self.state(), "done")

    def test_hold_to_done(self):
        """멈춰 둔 작업도 끝낼 수 있다(멈춘 채 버린 일 — hold → done)."""
        self.ok("open", "x")
        self.ok("move", "1", "hold")
        got = self.ok("move", "1", "done")
        self.assertEqual((got["from"], got["to"]), ("hold", "done"))
        self.assertEqual(self.state(), "done")

    def test_active_needs_requirements_form(self):
        self.ok("open", "x")
        head = self.repo.head(self.wt)
        cases = [
            GOOD.replace("## 범위\n\n로그인 화면만.\n\n", ""),                 # 절 하나 빠짐
            GOOD.replace("실패 까닭을 한 줄로 보인다.", "<무엇을 바라나>"),       # 안내 글 그대로
            GOOD.replace("- 요청: 사용자\n", ""),                               # 요청 줄 없음
        ]
        for text in cases:
            self.fill(text)
            self.assertIn("요구사항 꼴", self.stop("move", "1", "active"))
            self.assertEqual(self.state(), "open")
        self.assertIn("요구사항 꼴", self.stop("move", "1", "active"))
        self.assertEqual(self.repo.head(self.wt), head)
        self.fill(GOOD)
        moved = self.ok("move", "1", "active")
        self.assertEqual((moved["from"], moved["to"]), ("open", "active"))
        self.assertEqual(sorted(self.repo.files_in(self.wt)),
                         sorted(self.rel(1, n) for n in ("task.json", "history.md", "requirements.md")))
        self.assertEqual(self.repo.git(self.wt, "log", "-1", "--format=%s")[1], "task w1/1: move open → active")

    def test_other_staged_change_not_in_commit(self):
        self.ok("open", "x")
        with open(os.path.join(self.wt, "a.txt"), "w") as f:
            f.write("changed\n")
        with open(os.path.join(self.wt, "new.txt"), "w") as f:
            f.write("new\n")
        self.repo.git(self.wt, "add", "a.txt", "new.txt")
        self.fill()
        self.ok("move", "1", "active")
        self.ok("note", "1", "한 줄")
        self.ok("carry", "1", "넘길 것")
        for rev in ("HEAD", "HEAD~1", "HEAD~2"):
            files = self.repo.files_in(self.wt, rev)
            self.assertNotIn("a.txt", files)
            self.assertNotIn("new.txt", files)
        staged = self.repo.git(self.wt, "diff", "--cached", "--name-only")[1].splitlines()
        self.assertEqual(sorted(staged), ["a.txt", "new.txt"])

    def test_hand_change_in_record_stops(self):
        self.ok("open", "x")
        with open(os.path.join(self.folder(), "history.md"), "a", encoding="utf-8") as f:
            f.write("- 손으로 쓴 줄\n")
        head = self.repo.head(self.wt)
        self.assertIn("손 변경", self.stop("note", "1", "x"))
        self.assertIn("손 변경", self.stop("carry", "1", "x"))
        self.assertEqual(self.repo.head(self.wt), head)

    def test_requirements_edit_does_not_block_note(self):
        self.ok("open", "x")
        self.fill()
        self.ok("note", "1", "쓰는 중")
        self.assertNotIn(self.rel(1, "requirements.md"), self.repo.files_in(self.wt))

    def test_commit_failure_rolls_back(self):
        self.ok("open", "x")
        hook = os.path.join(self.repo.root, ".git", "hooks", "pre-commit")
        with open(hook, "w") as f:
            f.write("#!/bin/sh\nexit 1\n")
        os.chmod(hook, 0o755)
        history = os.path.join(self.folder(), "history.md")
        with open(history, "rb") as f:
            before = f.read()
        self.assertIn("되돌렸다", self.stop("note", "1", "x"))
        with open(history, "rb") as f:
            self.assertEqual(f.read(), before)
        self.assertIn("되돌렸다", self.stop("open", "y"))
        self.assertEqual(self.ok("list")["tasks"], [{"number": 1, "name": "x", "state": "open"}])
        self.assertEqual(self.repo.git(self.wt, "status", "--porcelain")[1], "")

    # carry · settle

    def test_done_with_open_carry_and_settle_after_done(self):
        self.ok("open", "x")
        self.active()
        self.assertEqual(self.ok("carry", "1", "하나 | 둘", "--to", "web")["carry"]["number"], 1)
        self.assertEqual(self.ok("carry", "1", "셋")["carry"]["number"], 2)
        self.ok("move", "1", "done")
        self.assertEqual(self.state(), "done")
        self.ok("settle", "1", "1", "taken", "web/4")
        self.assertIn("이미 taken", self.stop("settle", "1", "1", "dropped", "x"))
        self.assertIn("<에이전트 이름>/<번호>", self.stop("settle", "1", "2", "taken", "아무 글"))
        self.ok("settle", "1", "2", "dropped", "필요 없어짐")
        self.assertIn("이미 dropped", self.stop("settle", "1", "2", "dropped", "x"))
        items = self.ok("show", "1")["carry"]
        self.assertEqual([(i["text"], i["to"], i["state"], i["reason"]) for i in items],
                         [("하나 | 둘", "web", "taken", "web/4"), ("셋", None, "dropped", "필요 없어짐")])

    def test_list_collects_open_carry(self):
        self.ok("open", "a")
        self.ok("open", "b")
        self.ok("carry", "1", "a 의 하나", "--to", "web")
        self.ok("carry", "1", "a 의 둘")
        self.ok("carry", "2", "b 의 하나")
        self.ok("settle", "1", "2", "dropped", "안 함")
        self.ok("open", "z", "--agent", "other")
        self.ok("carry", "1", "다른 이의 것", "--agent", "other")
        seen = self.ok("list")
        self.assertEqual(seen["agent"], "w1")
        self.assertEqual(seen["tasks"], [{"number": 1, "name": "a", "state": "open"},
                                         {"number": 2, "name": "b", "state": "open"}])
        self.assertEqual(seen["open_carry"], [
            {"task": "w1/1", "number": 1, "to": "web", "text": "a 의 하나"},
            {"task": "w1/2", "number": 1, "to": None, "text": "b 의 하나"}])

    def test_list_tells_when_done(self):
        self.ok("open", "a")
        self.ok("open", "b")
        self.active(1)
        self.ok("move", "1", "hold")
        self.ok("move", "1", "done")
        tasks = self.ok("list")["tasks"]
        done_lines = [l for l in self.ok("show", "1")["history"] if l["text"] == "진행 상태 hold → done"]
        self.assertEqual(len(done_lines), 1)
        self.assertEqual(tasks[0], {"number": 1, "name": "a", "state": "done", "done_at": done_lines[0]["at"]})
        self.assertEqual(tasks[1], {"number": 2, "name": "b", "state": "open"})  # 끝나지 않은 작업엔 칸이 없다

    def test_note_and_carry_refuse_newline(self):
        self.ok("open", "x")
        self.stop("note", "1", "a\nb")
        self.stop("carry", "1", "a\nb")
        self.stop("note", "9", "x")

    # 끝까지 한 번

    def test_end_to_end_commit_per_command(self):
        start = self.repo.head(self.wt)
        steps = [("open", "끝까지"), None, ("move", "1", "active"), ("note", "1", "설계 정함"),
                 ("carry", "1", "문서 고칠 것", "--to", "docs"), ("carry", "1", "시험 더할 것"),
                 ("settle", "1", "1", "taken", "docs/7"), ("move", "1", "done")]
        for step in steps:
            if step is None:
                self.fill()
                continue
            self.ok(*step)
        subjects = self.repo.git(self.wt, "log", "--format=%s", "%s..HEAD" % start)[1].splitlines()[::-1]
        self.assertEqual(subjects, [
            "task w1/1: open — 끝까지",
            "task w1/1: move open → active",
            "task w1/1: note",
            "task w1/1: carry — 넘길 일 1 open",
            "task w1/1: carry — 넘길 일 2 open",
            "task w1/1: settle — 넘길 일 1 taken",
            "task w1/1: move active → done"])
        expected = [("task.json", "requirements.md", "history.md", "carry.md"),
                    ("task.json", "history.md", "requirements.md"), ("history.md",),
                    ("carry.md", "history.md"), ("carry.md", "history.md"), ("carry.md", "history.md"),
                    ("task.json", "history.md")]
        revs = self.repo.git(self.wt, "rev-list", "--reverse", "%s..HEAD" % start)[1].splitlines()
        for rev, names in zip(revs, expected):
            self.assertEqual(sorted(self.repo.files_in(self.wt, rev)), sorted(self.rel(1, n) for n in names))
        seen = self.ok("show", "1")
        self.assertEqual(seen["state"], "done")
        self.assertTrue(seen["requirements"]["ok"])
        self.assertEqual(len(seen["history"]), 7)
        self.assertEqual(seen["history"][-1]["text"], "진행 상태 active → done")
        self.assertEqual(self.ok("list")["open_carry"],
                         [{"task": "w1/1", "number": 2, "to": None, "text": "시험 더할 것"}])
        self.assertEqual(self.repo.git(self.wt, "status", "--porcelain")[1], "")


class RequirementsTest(TaskBase):
    """requirements <번호> [--from <파일>] — 요구사항을 들여놓고(또는 그 자리의 것을) 꼴 검사 뒤 그 파일만 커밋."""

    def source(self, text=GOOD):
        path = os.path.join(os.path.realpath(self.repo.tmp.name), "req-in.md")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def test_from_file_copies_checks_and_commits(self):
        self.ok("open", "로그인-고침")
        made = self.ok("requirements", "1", "--from", self.source())
        self.assertTrue(made["changed"])
        self.assertEqual(made["task"], "w1/1")
        with open(os.path.join(self.folder(), "requirements.md"), encoding="utf-8") as f:
            self.assertEqual(f.read(), GOOD)
        self.assertEqual(self.repo.files_in(self.wt), [self.rel(1, "requirements.md")])
        self.assertEqual(self.repo.git(self.wt, "log", "-1", "--format=%s")[1], "task w1/1: requirements")
        self.assertEqual(made["commit"], self.repo.head(self.wt))
        self.assertEqual(self.repo.git(self.wt, "status", "--porcelain")[1], "")
        self.assertEqual(self.state(), "open")
        self.assertTrue(self.ok("show", "1")["requirements"]["ok"])

    def test_same_content_is_no_commit(self):
        self.ok("open", "a")
        self.ok("requirements", "1", "--from", self.source())
        before = self.repo.head(self.wt)
        made = self.ok("requirements", "1", "--from", self.source())
        self.assertEqual((made["changed"], made["commit"]), (False, None))
        self.assertEqual(self.repo.head(self.wt), before)

    def test_bad_form_refuses_and_leaves_file(self):
        self.ok("open", "a")
        before = self.repo.head(self.wt)
        err = self.stop("requirements", "1", "--from", self.source("# 제목만\n"))
        self.assertIn("요구사항 꼴", err)
        self.assertIn("절 '## 문제'", err)
        self.assertEqual(self.repo.head(self.wt), before)
        self.assertEqual(self.repo.git(self.wt, "status", "--porcelain")[1], "")

    def test_untouched_template_still_checked(self):
        self.ok("open", "a")
        err = self.stop("requirements", "1")
        self.assertIn("요구사항 꼴", err)
        self.assertIn(os.path.join(self.folder(), "requirements.md"), err)

    def test_in_place_edit_commits_without_from(self):
        self.ok("open", "a")
        self.fill()
        made = self.ok("requirements", "1")
        self.assertTrue(made["changed"])
        self.assertEqual(self.repo.git(self.wt, "status", "--porcelain")[1], "")

    def test_active_task_takes_new_requirements(self):
        self.ok("open", "a")
        self.active()
        made = self.ok("requirements", "1", "--from", self.source(GOOD.replace("로그인 화면만.", "로그인·가입 화면.")))
        self.assertTrue(made["changed"])
        self.assertEqual(self.state(), "active")

    def test_done_task_refuses(self):
        self.ok("open", "a")
        self.active()
        self.ok("move", "1", "done")
        self.assertIn("끝난", self.stop("requirements", "1", "--from", self.source()))

    def test_missing_from_file_stops(self):
        self.ok("open", "a")
        self.assertIn("없다", self.stop("requirements", "1", "--from", "/nonexistent/req.md"))


class WhichTest(TaskBase):
    """which --path <파일> — 그 경로가 어느 작업의 것인가(아니면 task: null). 어느 자리에서 불러도 같다."""

    def test_task_file(self):
        self.ok("open", "refund-api")
        path = os.path.join(self.folder(), "requirements.md")
        seen = self.ok("which", "--path", path, where=os.path.realpath(self.repo.tmp.name))
        self.assertEqual(seen["task"], "w1/1")
        self.assertEqual((seen["agent"], seen["number"], seen["name"], seen["state"]), ("w1", 1, "refund-api", "open"))
        self.assertEqual(seen["folder"], self.folder())
        self.assertEqual(seen["root"], self.wt)
        self.assertEqual(seen["file"], "requirements.md")

    def test_relative_path_from_cwd(self):
        self.ok("open", "x")
        rel = os.path.relpath(os.path.join(self.folder(), "requirements.md"), self.wt)
        self.assertEqual(self.ok("which", "--path", rel)["task"], "w1/1")

    def test_folder_itself(self):
        self.ok("open", "x")
        seen = self.ok("which", "--path", self.folder())
        self.assertEqual((seen["task"], seen["file"]), ("w1/1", None))

    def test_not_a_task(self):
        self.ok("open", "x")
        for path in (os.path.join(self.wt, "a.txt"), "/nonexistent/x.md",
                     os.path.join(self.wt, ".agents", "tasks", "w1", "9-none", "requirements.md"),
                     os.path.join(os.path.realpath(self.repo.tmp.name), "req.md")):
            seen = self.ok("which", "--path", path)
            self.assertIsNone(seen["task"], path)
            self.assertTrue(seen["why"], path)

    def test_link_resolves_to_real_place(self):
        self.ok("open", "x")
        link = os.path.join(os.path.realpath(self.repo.tmp.name), "link.md")
        os.symlink(os.path.join(self.folder(), "requirements.md"), link)
        self.assertEqual(self.ok("which", "--path", link)["task"], "w1/1")


class RecordsTest(TaskBase):
    """기록 뿌리 — 스튜디오 세팅 tasks.task.records({default, by_agent})로 바꾸고, 열 때 풀어 task.json 의 records 에 박는다.
    찾을 때는 세팅의 뿌리들과 기본 뿌리를 훑는다(coding-job 의 흐름 기록 뿌리와 같은 꼴)."""

    MOD = "mod/.agents/tasks"

    def studio(self, records):
        path = os.path.join(os.path.realpath(self.repo.tmp.name), "studio.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"tasks": {"task": {"records": records}}} if records is not None else {}, f)
        self.repo.env["STUDIO_SETTINGS"] = path

    def at(self, root, agent="w1"):
        return os.path.join(self.wt, *(root.split("/") + [agent]))

    def task_json(self, folder):
        with open(os.path.join(folder, "task.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_no_settings_is_default_root(self):
        made = self.ok("open", "x")
        self.assertEqual(made["folder"], os.path.join(self.at(".agents/tasks"), "1-x"))
        self.assertEqual(self.task_json(made["folder"])["records"], ".agents/tasks")

    def test_by_agent_root_is_used_and_pinned(self):
        self.studio({"by_agent": {"w1": self.MOD + "/"}})
        made = self.ok("open", "x")
        self.assertEqual(made["folder"], os.path.join(self.at(self.MOD), "1-x"))
        self.assertEqual(self.task_json(made["folder"])["records"], self.MOD)
        self.assertIn(self.MOD + "/w1/1-x/task.json", self.repo.files_in(self.wt))
        self.assertEqual(self.repo.git(self.wt, "status", "--porcelain")[1], "")
        other = self.ok("open", "y", "--agent", "other")  # by_agent 에 없는 에이전트는 기본 뿌리
        self.assertEqual(other["folder"], os.path.join(self.at(".agents/tasks", "other"), "1-y"))

    def test_default_only(self):
        self.studio({"default": "work/tasks"})
        made = self.ok("open", "x")
        self.assertEqual(made["folder"], os.path.join(self.at("work/tasks"), "1-x"))
        self.assertEqual(self.task_json(made["folder"])["records"], "work/tasks")
        self.studio({"default": "work/tasks", "by_agent": {"w1": self.MOD}})  # by_agent 가 default 를 이긴다
        self.assertEqual(self.ok("open", "y")["folder"], os.path.join(self.at(self.MOD), "2-y"))

    def test_settings_change_keeps_task_in_place(self):
        """만든 뒤 세팅을 바꿔도 박힌 자리 그대로 — 기본 뿌리의 task 는 by_agent 를 더해도, by_agent 뿌리의 task 는 default 를
        바꿔도 찾고 옮긴다. 그 에이전트의 뿌리를 세팅에서 바꾸면 옛 뿌리는 훑지 않는다(coding-job 과 같은 결과)."""
        first = self.ok("open", "x")["folder"]
        self.studio({"by_agent": {"w1": self.MOD}})
        self.assertEqual(self.ok("show", "1")["folder"], first)
        self.ok("move", "1", "hold")
        second = self.ok("open", "y")["folder"]
        self.studio({"default": "work/tasks", "by_agent": {"w1": self.MOD}})
        self.assertEqual(self.ok("show", "2")["folder"], second)
        self.ok("move", "2", "hold")
        self.ok("note", "2", "한 줄")
        self.assertEqual(self.task_json(second)["records"], self.MOD)
        self.assertEqual([(t["number"], t["state"]) for t in self.ok("list")["tasks"]], [(1, "hold"), (2, "hold")])
        self.studio({"by_agent": {"w1": "elsewhere/tasks"}})
        self.assertIn("작업이 없다", self.stop("show", "2"))
        self.assertEqual(self.ok("show", "1")["folder"], first)

    def test_list_sees_every_root_and_numbers_do_not_overlap(self):
        self.ok("open", "a")                                     # 기본 뿌리 1
        self.studio({"default": "work/tasks"})
        self.assertEqual(self.ok("open", "b")["task"], "w1/2")   # 다른 뿌리에서도 번호를 이어 간다
        self.studio({"default": "work/tasks", "by_agent": {"w1": self.MOD}})
        self.assertEqual(self.ok("open", "c")["task"], "w1/3")
        self.ok("carry", "2", "넘길 것")
        seen = self.ok("list")
        self.assertEqual([(t["number"], t["name"]) for t in seen["tasks"]], [(1, "a"), (2, "b"), (3, "c")])
        self.assertEqual([c["task"] for c in seen["open_carry"]], ["w1/2"])
        self.assertEqual(self.ok("show", "2")["folder"], os.path.join(self.at("work/tasks"), "2-b"))
        self.assertEqual(self.ok("show", "3")["folder"], os.path.join(self.at(self.MOD), "3-c"))

    def test_which_knows_setting_root(self):
        self.studio({"by_agent": {"w1": self.MOD}})
        self.ok("open", "refund-api")
        path = os.path.join(self.at(self.MOD), "1-refund-api", "requirements.md")
        seen = self.ok("which", "--path", path, where=os.path.realpath(self.repo.tmp.name))
        self.assertEqual((seen["task"], seen["agent"], seen["number"], seen["file"]), ("w1/1", "w1", 1, "requirements.md"))
        self.assertEqual(seen["folder"], os.path.join(self.at(self.MOD), "1-refund-api"))
        self.assertEqual(seen["root"], self.wt)
        self.assertEqual(seen["records"], self.MOD)
        stray = os.path.join(self.wt, "mod", "w1", "1-refund-api")  # 뿌리가 아닌 자리의 같은 꼴은 작업이 아니다
        os.makedirs(stray)
        with open(os.path.join(stray, "task.json"), "w") as f:
            f.write('{"number": 1, "name": "refund-api", "records": "elsewhere"}\n')
        self.assertIsNone(self.ok("which", "--path", stray)["task"])

    def test_old_task_without_records_stays(self):
        made = self.ok("open", "x")
        data = self.task_json(made["folder"])
        del data["records"]
        with open(os.path.join(made["folder"], "task.json"), "w", encoding="utf-8") as f:
            f.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        self.repo.git(self.wt, "commit", "-q", "-am", "옛 꼴")
        self.studio({"by_agent": {"w1": self.MOD}})
        self.assertEqual(self.ok("show", "1")["folder"], made["folder"])
        self.ok("move", "1", "hold")
        self.assertNotIn("records", self.task_json(made["folder"]))
        self.assertEqual(self.ok("which", "--path", made["folder"])["task"], "w1/1")
        self.assertEqual(self.ok("open", "y")["task"], "w1/2")

    def test_bad_settings_stop(self):
        for records in ({"by_agent": {"w1": "../x"}}, {"default": "/abs"}, {"by_lead": {"w1": "x"}}, {"default": ""},
                        "x", {"by_agent": ["x"]}):
            self.studio(records)
            self.assertIn("tasks.task.records", self.stop("open", "x"), records)


class ShapeTest(unittest.TestCase):
    """task 만 다른 패키지를 부르고, 아래 넷은 서로·task 를 모른다. 스킬 문서는 task 에만."""

    def lower_sources(self, package):
        for base, dirs, files in os.walk(os.path.join(PACKAGES_DIR, package)):
            dirs[:] = [d for d in dirs if d not in ("tests", "__pycache__")]
            for name in files:
                if name.endswith(".py") or name.endswith(".json"):
                    with open(os.path.join(base, name), encoding="utf-8") as f:
                        yield os.path.join(base, name), f.read()

    def test_skill_doc_only_in_task(self):
        found = []
        for base, _, names in os.walk(PLUGIN_ROOT):
            found += [os.path.relpath(os.path.join(base, n), PLUGIN_ROOT) for n in names if n == "SKILL.md"]
        self.assertEqual(found, [os.path.join("src", "skills", "task", "SKILL.md")])
        for package in LOWER:
            self.assertFalse(os.path.exists(os.path.join(PACKAGES_DIR, package, "SKILL.md")), package)

    def test_lower_packages_call_nobody(self):
        for package in LOWER:
            others = [p for p in LOWER + ("task",) if p != package]
            for path, text in self.lower_sources(package):
                for word in ("subprocess", "os.system", "popen", "runpy", "importlib", "PLUGIN_DIR", "PACKAGES_DIR"):
                    self.assertNotIn(word, text, path)
                self.assertNotRegex(text, r"(?m)^\s*(?:from|import)\s+(%s)\b" % "|".join(others), path)
                for other in others:
                    self.assertNotRegex(text, r"\b%s/main\.py" % other, path)
                    self.assertNotRegex(text, r"os\.path\.join\([^)]*['\"]%s['\"]" % other, path)

    def test_task_calls_lower_only_by_entry(self):
        for base, dirs, files in os.walk(PACKAGE_DIR):
            dirs[:] = [d for d in dirs if d not in ("tests", "__pycache__")]
            for name in files:
                if name.endswith(".py"):
                    with open(os.path.join(base, name), encoding="utf-8") as f:
                        text = f.read()
                    self.assertNotRegex(text, r"(?m)^\s*(?:from|import)\s+(%s)\b" % "|".join(LOWER), name)
                    for other in ("plugins/place", "plugins/agents", "plugins/coding-tools", "plugins/runbook", "plugins/duties",
                                  "PLACE_ROOT"):
                        self.assertNotIn(other, text)


if __name__ == "__main__":
    unittest.main()
