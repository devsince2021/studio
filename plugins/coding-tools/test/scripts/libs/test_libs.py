"""coding-tools 공용 자리(src/scripts/libs) — 패키지를 모르고, 같은 판정 한 벌을 패키지들이 같이 쓴다."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
SRC = os.path.join(PLUGIN_DIR, "src")
SCRIPTS = os.path.join(SRC, "scripts")  # import 길 — 공용 libs 와 패키지를 이름으로 찾는다
LIBS = os.path.join(SCRIPTS, "libs")
RULES = os.path.join(SRC, "rules", "coding-job.json")
sys.path.insert(0, SCRIPTS)

from libs import codetree, flowlog, plan, plugin, records, sizes, sock, verifyrec  # noqa: E402
from libs.at import Done  # noqa: E402
from libs.errors import Stop  # noqa: E402

GIT_ENV = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="t",
               GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
FOLDER = ".agents/coding-jobs/l1/f1"


def rules():
    with open(RULES, encoding="utf-8") as f:
        return json.load(f)


class RecordsTest(unittest.TestCase):
    """기록 뿌리 — 세팅 coding-tools.coding-job.records 로 바꾸고, 칸이 없으면 지금과 같다."""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="libs-rec-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.old = os.environ.get("STUDIO_SETTINGS")
        self.addCleanup(self.restore)

    def restore(self):
        if self.old is None:
            os.environ.pop("STUDIO_SETTINGS", None)
        else:
            os.environ["STUDIO_SETTINGS"] = self.old

    def studio(self, value):
        path = os.path.join(self.tmp, "studio.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(value, f)
        os.environ["STUDIO_SETTINGS"] = path

    def test_default_is_unchanged(self):
        os.environ["STUDIO_SETTINGS"] = os.path.join(self.tmp, "none.json")
        r = rules()
        self.assertEqual(records.root_for(r, self.tmp, "l1"), ".agents/coding-jobs")
        self.assertIs(records.rooted(r, None), r)
        self.assertIs(records.rooted(r, ".agents/coding-jobs"), r)
        self.assertEqual(records.candidates(r, self.tmp, "l1"), [".agents/coding-jobs"])

    def test_by_lead_root_moves_every_place(self):
        self.studio({"coding-tools": {"coding-job": {"records": {"by_lead": {"l1": "mod/.agents/coding-jobs/"}}}}})
        r = rules()
        root = records.root_for(r, self.tmp, "l1")
        self.assertEqual(root, "mod/.agents/coding-jobs")
        self.assertEqual(records.root_for(r, self.tmp, "l2"), ".agents/coding-jobs")
        got = records.rooted(r, root)
        self.assertEqual(got["folder"], "mod/.agents/coding-jobs/{lead}/{flow}")
        self.assertEqual(got["local"], "mod/.agents/coding-jobs/.local/{lead}/{flow}")
        self.assertEqual(got["local_root"], "mod/.agents/coding-jobs/.local")
        self.assertEqual(got["verify"]["record"], "mod/.agents/coding-jobs/.local/_verify/{tree}")
        self.assertEqual(r["folder"], ".agents/coding-jobs/{lead}/{flow}")  # 규칙은 그대로
        self.assertEqual(records.candidates(r, self.tmp, "l1"), ["mod/.agents/coding-jobs", ".agents/coding-jobs"])
        self.assertEqual(records.candidates(r, self.tmp), ["mod/.agents/coding-jobs", ".agents/coding-jobs"])
        self.assertEqual(codetree.records(got), "mod/.agents/coding-jobs")

    def test_bad_roots_refused(self):
        for bad in ("/abs", "../x", "a/../../b", "", ".", "~/x", 3):
            with self.subTest(bad=bad):
                self.studio({"coding-tools": {"coding-job": {"records": {"by_lead": {"l1": bad}}}}})
                with self.assertRaises(Stop):
                    records.root_for(rules(), self.tmp, "l1")
                self.assertEqual(records.candidates(rules(), self.tmp, "l1"), [".agents/coding-jobs"])

    def test_old_section_is_not_read(self):
        """옛 칸 tools.coding-job.records — 0.9.0 한 판만 읽었고 0.9.1 에 걷었다. 읽지 않고(뿌리는 새 칸이나 규칙 파일의 것),
        남아 있으면 옮기라고 알리기만 한다(records.NOTICES, 같은 글은 한 번) — 뿌리가 조용히 바뀐 것을 모르고 지나가지 않게."""
        del records.NOTICES[:]
        self.addCleanup(records.NOTICES.__delitem__, slice(None))
        self.studio({"tools": {"coding-job": {"records": {"default": "old/x"}}}})
        self.assertEqual(records.root_for(rules(), self.tmp, "l1"), ".agents/coding-jobs")
        self.assertEqual(records.candidates(rules(), self.tmp, "l1"), [".agents/coding-jobs"])
        self.assertEqual(len(records.NOTICES), 1, records.NOTICES)
        self.assertIn("읽지 않는다", records.NOTICES[0])
        self.assertIn("coding-tools.coding-job.records", records.NOTICES[0])
        del records.NOTICES[:]
        self.studio({"coding-tools": {"coding-job": {"records": {"default": "new/x"}}},
                     "tools": {"coding-job": {"records": {"default": "old/x"}}}})
        self.assertEqual(records.root_for(rules(), self.tmp, "l1"), "new/x")
        self.assertEqual(len(records.NOTICES), 1, records.NOTICES)
        del records.NOTICES[:]
        self.studio({"coding-tools": {"coding-job": {"records": {"default": "new/x"}}}})
        self.assertEqual(records.root_for(rules(), self.tmp, "l1"), "new/x")
        self.assertEqual(records.NOTICES, [])

    def test_record_root_wins_over_settings(self):
        self.studio({"coding-tools": {"coding-job": {"records": {"default": "other"}}}})
        r = rules()
        self.assertIs(records.of_record(r, {}), r)  # 옛 흐름 — 규칙 파일의 자리
        self.assertEqual(records.of_record(r, {"records": "mod/x", "root": "/far/repo"})["folder"], "mod/x/{lead}/{flow}")

    def test_exclude_folds_into_rules(self):
        """record 의 exclude 칸(검증에서 뺄 경로) — 규칙에 접어 넣고 코드 트리가 기록 뿌리와 함께 뺀다. 칸이 없으면 옛 정의."""
        r = rules()
        self.assertEqual(codetree.left_out(records.of_record(r, {})), [".agents/coding-jobs"])
        got = records.of_record(r, {"exclude": [".agents/tasks", "docs"]})
        self.assertEqual(codetree.left_out(got), [".agents/coding-jobs", ".agents/tasks", "docs"])
        self.assertEqual(got["folder"], r["folder"])
        moved = records.of_record(r, {"records": "mod/x", "exclude": [".agents/tasks"]})
        self.assertEqual(codetree.left_out(moved), ["mod/x", ".agents/tasks"])
        self.assertEqual(codetree.left_out(records.rooted(moved, "mod/x")), ["mod/x", ".agents/tasks"])  # 다시 접어도 그대로
        self.assertNotIn("exclude", r)  # 규칙은 그대로

    def test_exclude_paths_checked(self):
        self.assertEqual(records.excludes([".agents/tasks/", "a//b"], "설정"), [".agents/tasks", "a/b"])
        for bad in (["/abs"], ["../x"], ["a/../../b"], [""], ["."], ["~/x"], [3], "x", {"a": 1}):
            with self.subTest(bad=bad):
                with self.assertRaises(Stop):
                    records.excludes(bad, "설정")

    def test_exclude_glob_and_pathspec_refused(self):
        """글롭 글자(*?[)가 든 글과 ':' 로 시작하는 글(pathspec 마법)은 거절 — git rm 이 pathspec 으로 먹어 코드 트리가 비지 않게."""
        for bad in ("*", "src/*", "a?b", "x[ab]", ":(glob)**", ":!src", ":/x"):
            with self.subTest(bad=bad):
                self.assertIsNotNone(records.problem(bad))
                with self.assertRaises(Stop) as got:
                    records.excludes([bad], "설정")
                self.assertIn("verify.exclude", str(got.exception))
        self.assertEqual(records.excludes(["a:b", "docs/x.md"], "설정"), ["a:b", "docs/x.md"])  # ':' 가 가운데면 받는다


class FlowLogTest(unittest.TestCase):
    def setUp(self):
        self.repo = os.path.realpath(tempfile.mkdtemp(prefix="libs-"))
        self.addCleanup(shutil.rmtree, self.repo, True)
        self.git("init", "-q", "-b", "main")
        self.commit("base", "README.md")
        self.commit("f1 req: 다른 리드", ".agents/coding-jobs/l2/f1/requirements.md")
        self.commit("f1 req: 요구사항", FOLDER + "/requirements.md")
        self.commit("f1 plan: 설계 #1", FOLDER + "/plan.md")

    def git(self, *args):
        done = subprocess.run(["git", "-C", self.repo] + list(args), env=GIT_ENV, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.strip()

    def commit(self, title, rel):
        path = os.path.join(self.repo, rel)
        os.makedirs(os.path.dirname(path) or self.repo, exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(title + "\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", title)

    def test_with_rules_reads_steps_oldest_first(self):
        found, error = flowlog.commits(self.repo, "f1", FOLDER, rules())
        self.assertIsNone(error)
        self.assertEqual([(c["title"], c["step"], c["todos"]) for c in found],
                         [("f1 req: 요구사항", "req", []), ("f1 plan: 설계 #1", "plan", [])])

    def test_todos_only_from_todo_steps(self):
        """할 일 번호는 규칙에서 todo 인 단계(test·run)의 제목에서만 읽는다 — 다른 단계 제목 자유글의 '#N' 은 읽지 않는다."""
        self.commit("f1 req: 요구 #57 뒤", FOLDER + "/requirements.md")
        self.commit("f1 test: #1 시험", "t.py")
        self.commit("f1 run: #1 #2 구현", "a.py")
        found, _ = flowlog.commits(self.repo, "f1", FOLDER, rules())
        self.assertEqual([(c["step"], c["todos"]) for c in found], [("req", []), ("test", [1]), ("run", [1, 2])])

    def test_without_rules_only_req_by_prefix_and_since(self):
        found, _ = flowlog.commits(self.repo, "f1", FOLDER)
        self.assertEqual([c["step"] for c in found], ["req", None])
        head = self.git("rev-parse", "HEAD~1")
        self.assertEqual(flowlog.commits(self.repo, "f1", FOLDER, since=head), (None, None))

    def test_todo_rule_skips_other_repo_numbers(self):
        """규칙 todo(제목 rest 의 할 일 번호 — guard 관문·flowlog·inspect 가 같은 정규식으로 읽는다). 다른 저장소 번호는 명시적인
        꼴만 건너뛴다 — 붙은 `<이름>#N`·`<owner>/<repo>#N`, `PR`·`MR`·`issue`·`pull`(·`pull request`) 바로 뒤 `#N`(대소문자 무관,
        빈칸 있든 없든), `#` 없는 `PR N`. 그 밖의 영문 낱말 뒤(`parser #3`·`example-repo #246`)·한국어 낱말 뒤·숫자 뒤는 할 일이다 —
        할 일 번호를 놓치면 멀쩡한 test·run 커밋이 관문에 막혀 남의 번호 하나 더 읽기보다 비싸다."""
        todo = rules()["todo"]
        table = [
            ("#1 시험", [1]),
            ("#1 #2 둘", [1, 2]),
            ("#1,#2·#3 (#4)", [1, 2, 3, 4]),
            ("지적 #3 고침", [3]),
            ("고침 #3", [3]),
            ("할 일 #3", [3]),
            ("todo #3", [3]),
            ("TODO #3", [3]),
            ("implement parser #3", [3]),
            ("#1 parser, step #2", [1, 2]),
            ("implement #1 and #2", [1, 2]),
            ("fix #3", [3]),
            ("#2 문서 (example-repo #246 반영)", [2, 246]),
            ("owner/example-repo #246", [246]),
            ("PR #246 따라감", []),
            ("pr #246", []),
            ("PR 246 따라감", []),
            ("PR#246", []),
            ("MR #5·mr#6", []),
            ("issue #7·Issue#8·ISSUE #9", []),
            ("pull #10·Pull#11·pull request #12", []),
            ("(PR #13)", []),
            ("owner/example-repo#246", []),
            ("example-repo#246", []),
            ("#1 구현 — PR #247·o/r#248·issue #249 뒤", [1]),
            ("implement #1 (PR #246)", [1]),
        ]
        for rest, want in table:
            with self.subTest(rest=rest):
                self.assertEqual([int(n) for n in re.findall(todo, rest)], want)
        self.commit("f1 run: implement parser #1 (PR #246 반영)", "a.py")
        found, _ = flowlog.commits(self.repo, "f1", FOLDER, rules())
        self.assertEqual(found[-1]["todos"], [1])

    def test_not_found_and_git_failure(self):
        self.assertEqual(flowlog.commits(self.repo, "f2", FOLDER, rules()), (None, None))
        found, error = flowlog.commits(self.repo, "f1", FOLDER, rules(), rev="nope")
        self.assertIsNone(found)
        self.assertTrue(error)
        self.assertFalse(flowlog.own_req(self.repo, self.git("rev-parse", "HEAD~2"), FOLDER))


class SizesTest(unittest.TestCase):
    """크기 판정(libs/sizes.py) — req 본문·size 커밋으로 크기를 읽고, 규칙 사본을 고치고, 막을 경로 글롭을 맞춘다."""

    def rules(self):
        with open(os.path.join(SRC, "rules", "coding-job.json"), encoding="utf-8") as f:
            return json.load(f)

    def test_mark_and_kind(self):
        r = self.rules()
        commits = [{"step": "req", "body": "본문\n크기: small\n"}, {"step": "plan"}]
        sizes.mark(r, commits)
        self.assertEqual(sizes.kind(commits), "small")
        commits += [{"step": "size", "rest": "normal — 올림"}]
        sizes.mark(r, commits)
        self.assertEqual((sizes.final(commits), sizes.kind(commits)), ("normal", "upsized"))
        plain = [{"step": "req", "body": ""}]
        sizes.mark(r, plain)
        self.assertIsNone(sizes.kind(plain))

    def test_sized_rules(self):
        r = self.rules()
        small = sizes.sized(r, [{"step": "req", "size": "small"}])
        names = [s["name"] for s in small["steps"]]
        self.assertNotIn("plan-review", names)
        self.assertNotIn("plan-review-ask", names)
        self.assertIn("reviewers/single.md", small["records"])
        self.assertNotIn("reviewers/behavior.md", small["records"])
        done = [s for s in small["steps"] if s["name"] == "done"][0]
        self.assertIn("small-allowed", done["gates"])
        self.assertEqual(sizes.sized(r, [{"step": "req"}])["steps"], r["steps"])

    def test_forbidden(self):
        globs = self.rules()["sizes"]["small_forbid"]
        hit = sizes.forbidden(["a/b/proto/x.proto", "build.gradle", "svc/build.gradle.kts", "src/db/migration/V1.sql",
                               "src/a.py", "docs/x.md", "api/UserContract.java", "app/interface/x.ts"], globs)
        self.assertEqual(hit, ["a/b/proto/x.proto", "build.gradle", "svc/build.gradle.kts", "src/db/migration/V1.sql",
                               "api/UserContract.java", "app/interface/x.ts"])


class PlanTest(unittest.TestCase):
    def test_outside_section(self):
        top = os.path.realpath(tempfile.mkdtemp(prefix="libs-plan-"))
        self.addCleanup(shutil.rmtree, top, True)
        self.assertEqual(plan.outside(top, FOLDER, rules()), (False, None))
        os.makedirs(os.path.join(top, FOLDER))
        name = rules()["plan_outside"]["section"]
        with open(os.path.join(top, FOLDER, "plan.md"), "w", encoding="utf-8") as f:
            f.write("# 설계\n\n## 다른 절\n- a\n\n## %s\n- 없음\n\n### 아래 제목은 절을 가르지 않는다\n- b\n" % name)
        exists, lines = plan.outside(top, FOLDER, rules())
        self.assertTrue(exists)
        self.assertEqual(plan.items(lines), ["- 없음", "- b"])
        self.assertEqual(plan.section(os.path.join(top, FOLDER, "plan.md"), "없는 절"), (True, None))


class PluginAndVerifyTest(unittest.TestCase):
    def test_version_is_the_plugin_json(self):
        with open(os.path.join(PLUGIN_DIR, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
            self.assertEqual(plugin.version(), json.load(f)["version"])
        self.assertIsNone(plugin.version(os.path.join(PLUGIN_DIR, "없음.json")))

    def test_verify_state_at_refuses_and_reads_none(self):
        top = os.path.realpath(tempfile.mkdtemp(prefix="libs-verify-"))
        self.addCleanup(shutil.rmtree, top, True)
        tree = "a" * 40
        with self.assertRaises(Stop):
            verifyrec.state_at(rules(), top, tree)  # git 작업 경로가 아님
        subprocess.run(["git", "init", "-q", top], env=GIT_ENV, check=True)
        with self.assertRaises(Stop):
            verifyrec.state_at(rules(), top, "../x")
        self.assertEqual(verifyrec.state_at(rules(), top, tree)["state"], "none")

    def test_runner_that_ends_between_read_and_check_is_not_dead(self):
        """기록을 읽은 뒤 러너가 끝을 적고 나가면(읽기와 pid 확인 사이) dead 가 아니라 그 끝으로 판정한다."""
        top = os.path.realpath(tempfile.mkdtemp(prefix="libs-verify-"))
        self.addCleanup(shutil.rmtree, top, True)
        tree = "b" * 40
        where = verifyrec.folder(rules(), top, tree)
        os.makedirs(where)
        path = os.path.join(where, rules()["verify"]["state"])
        data = {"pid": 999999, "started": time.time() - 5, "ended": None, "exit_code": None}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)

        def ends_now(pid, at):
            with open(path, "w", encoding="utf-8") as f:
                json.dump(dict(data, ended=time.time(), exit_code=0), f)
            return False

        real = verifyrec.runner_alive
        verifyrec.runner_alive = ends_now
        self.addCleanup(setattr, verifyrec, "runner_alive", real)
        self.assertEqual(verifyrec.state(rules(), top, tree)["state"], "passed")
        verifyrec.runner_alive = lambda pid, at: False  # 끝 없이 러너가 없으면 그대로 dead
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        self.assertEqual(verifyrec.state(rules(), top, tree)["state"], "dead")


class SourceTest(unittest.TestCase):
    def test_libs_know_no_package(self):
        packages = [d for d in os.listdir(SCRIPTS) if d != "libs" and os.path.isdir(os.path.join(SCRIPTS, d))]
        self.assertIn("coding_job", packages)
        pattern = re.compile(r"(?m)^\s*(?:from|import)\s+(%s)\b" % "|".join(packages))
        for name in sorted(os.listdir(LIBS)):
            if name.endswith(".py"):
                with open(os.path.join(LIBS, name), encoding="utf-8") as f:
                    self.assertIsNone(pattern.search(f.read()), name)


class CodeTreeTest(unittest.TestCase):
    """기록 파일을 뺀 코드 트리와 pass 커밋 본문의 코드 트리 — coding-job 의 pass 유효와 guard 의 차례 판정이 같이 쓰는 한 벌."""
    setUp, git, commit = FlowLogTest.setUp, FlowLogTest.git, FlowLogTest.commit

    def test_moved_only_when_code_changes(self):
        seen = codetree.tree(self.repo, "HEAD", rules())
        self.git("commit", "-q", "--allow-empty", "-m", "f1 pass: 통과", "-m", "코드 트리: %s" % seen)
        sha = self.git("rev-parse", "HEAD")
        self.assertEqual(codetree.body(self.repo, sha), seen)
        self.assertIs(codetree.moved(self.repo, sha, rules()), False)
        self.commit("f1 done: 회고", FOLDER + "/retro.md")  # 기록 파일만 — 코드 트리 그대로
        self.assertIs(codetree.moved(self.repo, sha, rules()), False)
        self.commit("lead moves", "lead.txt")
        self.assertIs(codetree.moved(self.repo, sha, rules()), True)
        self.assertIsNone(codetree.moved(self.repo, self.git("rev-parse", "HEAD"), rules()))  # 본문에 코드 트리가 없음

    def test_many_paths_left_out(self):
        r = records.of_record(rules(), {"exclude": [".agents/tasks", "notes"]})
        seen = codetree.tree(self.repo, "HEAD", r)
        self.git("commit", "-q", "--allow-empty", "-m", "f1 pass: 통과", "-m", "코드 트리: %s" % seen)
        sha = self.git("rev-parse", "HEAD")
        self.commit("lead task", ".agents/tasks/l1/1-x/task.json")
        self.commit("lead notes", "notes/a.md")
        self.assertIs(codetree.moved(self.repo, sha, r), False)
        self.assertIs(codetree.moved(self.repo, sha, rules()), True)  # 칸 없음 — 옛 정의
        self.commit("lead code", "lead.txt")
        self.assertIs(codetree.moved(self.repo, sha, r), True)

    def test_rev_not_head_with_dirty_excluded_file(self):
        """잰 커밋이 작업 경로의 HEAD 가 아니고 뺄 경로의 작업 파일·HEAD·그 커밋 내용이 셋 다 달라도 잰다 — 임시 인덱스에서
        빼는 git rm 이 지움 전 안전 검사('staged content different from both the file and the HEAD')로 거절하지 않게
        (다른 기기의 작업 경로에서 리베이스마다 전체 재검증으로 떨어지던 것)."""
        r = records.of_record(rules(), {"exclude": [".agents/tasks"]})
        self.commit("task a", ".agents/tasks/x.md")
        self.commit("task b", ".agents/tasks/x.md")
        rev = self.git("rev-parse", "HEAD")
        self.git("rm", "-r", "-q", "--", ".agents/tasks")
        self.git("commit", "-q", "-m", "tasks out")
        want = self.git("rev-parse", "HEAD^{tree}")  # 그 경로를 뺀 rev 트리(기록 폴더는 아래에서 함께 뺀다)
        self.git("reset", "-q", "--hard", "HEAD~2")  # HEAD 는 task a
        with open(os.path.join(self.repo, ".agents/tasks/x.md"), "a", encoding="utf-8") as f:
            f.write("dirty\n")
        got = codetree.tree(self.repo, rev, r)
        self.assertEqual(got, codetree.tree(self.repo, want, r))
        self.assertEqual(got, codetree.tree(self.repo, want, rules()))  # rev 에서 그 경로를 지운 커밋과 같은 코드 트리

    def test_exclude_is_literal_pathspec(self):
        """꼴 검사를 지난 옛 record 의 글롭·pathspec 글도 코드 트리를 비우지 않는다 — git 을 GIT_LITERAL_PATHSPECS=1 로 돌려
        파일 이름 그대로만 뺀다(이중 방어)."""
        self.commit("code", "src/a.txt")
        self.commit("literal star", "src/*")
        empty = self.git("hash-object", "-t", "tree", "/dev/null")
        whole = codetree.tree(self.repo, "HEAD", dict(rules(), exclude=[]))
        for pattern in ("*", ":(glob)**", "src/a.*"):
            with self.subTest(pattern=pattern):
                got = codetree.tree(self.repo, "HEAD", dict(rules(), exclude=[pattern]))
                self.assertNotEqual(got, empty)
                self.assertEqual(got, whole)  # 그 이름의 파일이 없으니 아무것도 빠지지 않는다
        r = dict(rules(), exclude=["src/*"])  # 이름이 'src/*' 인 파일만 빠진다
        seen = codetree.tree(self.repo, "HEAD", r)
        self.assertNotEqual(seen, whole)
        self.git("commit", "-q", "--allow-empty", "-m", "f1 pass: 통과", "-m", "코드 트리: %s" % seen)
        sha = self.git("rev-parse", "HEAD")
        self.commit("literal star again", "src/*")
        self.assertIs(codetree.moved(self.repo, sha, r), False)
        self.commit("code again", "src/a.txt")
        self.assertIs(codetree.moved(self.repo, sha, r), True)


class SockTest(unittest.TestCase):
    """소켓 글은 원격 파이썬 소스(표준 입력)에 섞여 건너간다 — 소스는 ASCII 만이어야 한다(파이썬 3.9 등은 긴 비 ASCII 줄을
    읽다 'Non-UTF-8 code' 로 멈춘다). 글은 받는 쪽에서 바이트까지 같게 풀린다."""

    TEXT = ("한글 \u1100\u1161\u11a8 🙂👨‍👩‍👧 " * 400) + "끝"

    class Far(object):
        local, machine = False, "far"

        def __init__(self):
            self.seen = []

        def python(self):
            return "python3"

        def run(self, argv, data=None, cwd=None, binary=False, env=None):
            self.seen.append((argv, data))
            return Done(0, "", "")

    def test_script_is_ascii_and_carries_the_text_exactly(self):
        far = self.Far()
        got = sock.send(far, "/tmp/x.sock", self.TEXT, "l1")
        argv, script = far.seen[-1]
        self.assertEqual(argv, ["python3", "-"])
        script.encode("ascii")  # 비 ASCII 한 글자라도 있으면 UnicodeEncodeError
        self.assertTrue(all(len(l) <= 1000 for l in script.splitlines()))
        # 소켓 대신 표준 출력으로 내게 고쳐 돌려 실린 글을 본다
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        import socket as socket_
        path = os.path.join(tmp, "s")
        server = socket_.socket(socket_.AF_UNIX, socket_.SOCK_STREAM)
        server.bind(path)
        server.listen(1)
        self.addCleanup(server.close)
        far.seen.clear()
        sock.send(far, path, self.TEXT, "l1")
        script = far.seen[-1][1]
        for py in [sys.executable] + (["/usr/bin/python3"] if os.path.exists("/usr/bin/python3") else []):
            env = {k: v for k, v in os.environ.items() if not k.startswith(("LANG", "LC_", "PYTHONIO", "PYTHONUTF8"))}
            child = subprocess.Popen([py, "-"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                     env=env)
            child.stdin.write(script.encode("ascii"))
            child.stdin.close()
            conn, _ = server.accept()
            raw = b""
            while True:
                part = conn.recv(65536)
                if not part:
                    break
                raw += part
            conn.close()
            child.wait(10)
            self.assertEqual(child.returncode, 0, child.stderr.read().decode("utf-8", "replace")[-300:])
            child.stdout.close()
            child.stderr.close()
            self.assertTrue(raw.endswith(b"\n"))
            line = json.loads(raw.decode("utf-8"))
            self.assertEqual(line["message"]["content"].encode("utf-8"), self.TEXT.encode("utf-8"))
            self.assertEqual(line["from"], "l1")
            self.assertIn(self.TEXT.encode("utf-8"), raw)  # 줄은 이스케이프 없는 UTF-8 그대로(지금 받는 쪽 꼴)


class AtTimeoutTest(unittest.TestCase):
    """At.run 의 시간 한계(timeout) — 이 기기(빈 앞머리)와 다른 기기(실행 앞머리 — ssh 자리에 sh -c) 같은 길로, 넘으면 자식까지
    끊고 멈춘다(걸린 상태 명령이 지켜보기를 멈췄다). 한계를 주지 않으면 그대로 기다린다."""

    def test_limit_cuts_local_and_prefixed_runs(self):
        from libs.at import At
        mark = "29.3%d" % os.getpid()
        for at in (At(), At(machine="far", prefix=["sh", "-c"])):
            start = time.time()
            with self.assertRaises(Stop) as caught:
                at.run(["sh", "-c", "sleep %s; echo 끝" % mark], timeout=0.5)
            self.assertLess(time.time() - start, 10)
            self.assertIn("시간 한계", str(caught.exception))
            self.assertIn(at.machine or "이", str(caught.exception))
        # 이 기기에 timeout 이 있으면 그것이 제 묶음을 새로 만들어 이 기기 쪽 끊기를 비껴 간다 — 그 기기 쪽 한계(1초 늦게)가 거둔다
        ps = lambda: subprocess.run(["ps", "-ww", "-A", "-o", "command="], stdout=subprocess.PIPE, universal_newlines=True).stdout
        deadline = time.time() + 10
        while ("sleep %s" % mark) in ps() and time.time() < deadline:
            time.sleep(0.1)
        self.assertNotIn("sleep %s" % mark, ps())

    def test_within_limit_is_the_same_answer(self):
        from libs.at import At
        for at in (At(), At(machine="far", prefix=["sh", "-c"])):
            done = at.run(["sh", "-c", "cat; echo 둘 >&2; exit 3"], data="하나", timeout=10)
            self.assertEqual((done.returncode, done.stdout, done.stderr.strip()), (3, "하나", "둘"))


# 가짜 닿는 법(ssh 자리) — 받은 한 줄을 "그 기기" 쪽에서처럼 새 세션으로 띄워(이 기기 쪽 묶음 끊기가 닿지 않는다 — sshd 아래의
# 명령과 같다) 끝을 기다린다. 그 기기의 PATH 는 인자로 받고, 띄운 셸의 pid 를 파일에 남긴다(시험이 치울 때 그 묶음만 내린다).
FAKE_REACH = """import os, subprocess, sys
path, pidfile, line = sys.argv[1], sys.argv[2], sys.argv[3]
proc = subprocess.Popen(["/bin/sh", "-c", line], env=dict(os.environ, PATH=path), start_new_session=True)
with open(pidfile + ".tmp", "w") as f:
    f.write(str(proc.pid))
os.replace(pidfile + ".tmp", pidfile)
sys.exit(proc.wait())
"""


class AtRemoteLimitTest(unittest.TestCase):
    """다른 기기(실행 앞머리)의 시간 한계는 그 기기 쪽에서도 건다 — 이 기기 쪽 끊기(ssh 와 그 자식)는 그 기기에서 도는 명령에
    닿지 않아, 걸린 상태 명령이 간격마다 하나씩 그 기기에 쌓였다. 그 기기에 timeout 이 있으면 그것, 없으면 perl,
    둘 다 없으면 지금처럼 이 기기 쪽 한계만. 한계 안의 답(표준 입력·출력·오류·종료 코드)은 어느 길이든 같다."""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="libs-at-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.fake = os.path.join(self.tmp, "fake-reach.py")
        with open(self.fake, "w", encoding="utf-8") as f:
            f.write(FAKE_REACH)

    def remote_path(self, name, tools):
        """그 기기의 PATH — tools 만 담은 폴더(없는 것은 그 기기에 없다)."""
        folder = os.path.join(self.tmp, name)
        os.makedirs(folder)
        for tool in tools:
            found = shutil.which(tool)
            if found:
                os.symlink(found, os.path.join(folder, tool))
        return folder

    def far(self, name, tools):
        from libs.at import At
        pidfile = os.path.join(self.tmp, name + ".pid")
        at = At(machine="far", prefix=[sys.executable, self.fake, self.remote_path(name, tools), pidfile])
        self.addCleanup(self.reap, pidfile)
        return at, pidfile

    def reap(self, pidfile):
        """시험이 띄운 그 기기 쪽 셸의 묶음만 내린다(남았으면)."""
        try:
            with open(pidfile) as f:
                pid = int(f.read())
            os.killpg(pid, 9)
        except (OSError, ValueError):
            pass

    def ways(self):
        base = ["sh", "sleep", "cat", "echo"]
        out = [("perl", base + ["perl"])]
        if shutil.which("timeout"):
            out.append(("timeout", base + ["timeout"]))
        return out

    def test_far_command_ends_on_its_machine_too(self):
        for name, tools in self.ways():
            with self.subTest(way=name):
                at, pidfile = self.far(name, tools)
                mark = "37.4%d" % os.getpid()
                with self.assertRaises(Stop) as caught:
                    at.run(["sh", "-c", "sleep %s; echo 끝" % mark], timeout=0.5)
                self.assertIn("시간 한계", str(caught.exception))
                ps = lambda: subprocess.run(["ps", "-ww", "-A", "-o", "command="], stdout=subprocess.PIPE,
                                            universal_newlines=True).stdout
                deadline = time.time() + 15
                while ("sleep %s" % mark) in ps() and time.time() < deadline:
                    time.sleep(0.1)
                self.assertNotIn("sleep %s" % mark, ps())

    def test_within_limit_is_the_same_answer_on_every_way(self):
        ways = self.ways() + [("none", ["sh", "cat"])]  # timeout·perl 둘 다 없음 — 지금처럼 그대로 돈다
        for name, tools in ways:
            with self.subTest(way=name):
                at, _ = self.far(name, tools)
                done = at.run(["sh", "-c", "cat; echo 둘 >&2; exit 3"], data="하나", timeout=10)
                self.assertEqual((done.returncode, done.stdout, done.stderr.strip()), (3, "하나", "둘"))
                done = at.run(["sh", "-c", "kill -TERM $$"], timeout=10)
                self.assertNotEqual(done.returncode, 0)




class PtyHostTest(unittest.TestCase):
    """분리된 pty(ptyhost) — 명령에 신호·환경이 새지 않고, 남은 자리의 pid 가 남의 것이면 신호를 보내지 않고, 끝난 뒤 비우기에 상한."""
    HOST = os.path.join(LIBS, "ptyhost.py")

    def setUp(self):
        self.top = os.path.realpath(tempfile.mkdtemp(prefix="pty-"))
        self.addCleanup(shutil.rmtree, self.top, True)
        self.root = os.path.join(self.top, "pty")
        self.env = dict(os.environ, STUDIO_PTY_DIR=self.root, ORCA_TERMINAL_HANDLE="term-x", TMUX="/tmp/t,1,0",
                        TERM_PROGRAM="Orca", TERM="dumb")

    def host(self, *args):
        return subprocess.run([sys.executable, self.HOST] + list(args), env=self.env, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, timeout=30)

    def open(self, command):
        done = self.host("open", "--cwd", self.top, "--title", "t", "--command", command)
        self.assertEqual(done.returncode, 0, done.stderr)
        handle = done.stdout.strip()
        self.addCleanup(self.host, "close", handle)
        return handle

    def test_command_gets_default_signals_and_a_clean_environment(self):
        out = os.path.join(self.top, "out")
        probe = ("import os; print(os.environ.get('TERM'), "
                 "[k for k in os.environ if k.startswith('ORCA_') or k in ('TMUX', 'TERM_PROGRAM')])")
        # 파이썬은 제가 SIGPIPE 를 무시로 두므로 셸로 본다 — 무시가 물려갔으면 sh 는 그 신호를 받고도 산다
        self.open("%s -c %s > %s; sh -c 'kill -PIPE $$; echo survived' >> %s; echo done >> %s"
                  % (sys.executable, shlex_quote(probe), out, out, out))
        end = time.time() + 10
        while time.time() < end and "done" not in (open(out).read() if os.path.exists(out) else ""):
            time.sleep(0.05)
        self.assertEqual(open(out).read().splitlines(), ["xterm-256color []", "done"])

    def stale(self, **files):
        handle = os.path.join(self.root, "abcdef012345")
        os.makedirs(handle)
        values = dict(pid=str(os.getpid()), child=str(os.getpid()), stamp="Thu Jan  1 00:00:00 2001",
                      childstamp="Thu Jan  1 00:00:00 2001", title="old")
        values.update(files)
        for name, value in values.items():
            with open(os.path.join(handle, name), "w") as f:
                f.write(value + "\n")
        return handle

    def test_a_left_place_whose_pid_now_belongs_to_another_process_is_dead(self):
        # 재부팅 뒤 남은 자리 — 적은 pid(여기서는 이 시험 프로세스)가 살아 있어도 시작 시각이 다르면 죽은 것, 신호도 없다
        handle = self.stale()
        listed = self.host("list")
        self.assertIn("\tdead\t", listed.stdout)
        self.assertEqual(self.host("tty", handle).stdout, "\n")
        done = self.host("close", handle)
        self.assertEqual(done.returncode, 1)
        self.assertIn("pty_gone", done.stdout)
        self.assertFalse(os.path.exists(os.path.join(handle, "pid")))

    def test_another_boot_is_dead_and_prune_sweeps_it(self):
        handle = self.stale(boot="other-boot", stamp="", childstamp="")
        done = self.host("prune")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("pruned " + handle, done.stdout)
        self.assertFalse(os.path.exists(os.path.join(handle, "pid")))

    def test_boot_mark_does_not_follow_the_wall_clock(self):
        # 시계를 맞추면 옮겨지는 kern.boottime·리눅스 lstart 로 산 호스트를 죽은 것으로 보지 않는다
        import importlib.util
        spec = importlib.util.spec_from_file_location("ptyhost_mark", self.HOST)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        boot = mod._boot()
        if sys.platform == "darwin":
            want = subprocess.run(["sysctl", "-n", "kern.bootsessionuuid"], stdout=subprocess.PIPE,
                                  universal_newlines=True).stdout.strip()
            self.assertEqual(boot, want)
            self.assertNotIn("sec =", boot)
        started = mod._started(os.getpid())
        self.assertTrue(started)
        if os.path.exists("/proc/self/stat"):
            self.assertTrue(started.isdigit())
        handle = self.open("sleep 30")
        self.assertEqual(open(os.path.join(handle, "boot")).read().strip(), boot)

    def test_drain_after_the_command_ends_is_bounded(self):
        # 명령은 끝났는데 손자가 pty 를 쥐고 계속 쓴다 — 호스트는 상한 뒤 끝내고 자리를 걷는다
        handle = self.open("(i=0; while [ $i -lt 3000 ] && echo x; do i=$((i+1)); sleep 0.005; done) & sleep 0.2; exit 0")
        end = time.time() + 15
        while time.time() < end and os.path.exists(os.path.join(handle, "pid")):
            time.sleep(0.1)
        self.assertFalse(os.path.exists(os.path.join(handle, "pid")))


def shlex_quote(text):
    import shlex
    return shlex.quote(text)


if __name__ == "__main__":
    unittest.main()
