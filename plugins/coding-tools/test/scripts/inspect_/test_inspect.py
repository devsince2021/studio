import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
SRC = os.path.join(PLUGIN_DIR, "src")
SCRIPTS = os.path.join(SRC, "scripts")  # import 길 — 공용 libs 와 패키지를 이름으로 찾는다
PACKAGE_DIR = os.path.join(SCRIPTS, "inspect_")
PACKAGES_DIR = SCRIPTS
PLUGIN_ROOT = PLUGIN_DIR
ENTRY = os.path.join(PACKAGE_DIR, "main.py")
RULES = os.path.join(SRC, "rules", "coding-job.json")
SIBLINGS = ("coding-job", "gig", "review", "merge", "guard")
F = os.path.join(".agents", "coding-jobs", "l1", "f1")
OLD_PLAN = "# 설계\n\nR1 은 할 일 1\n\n## 할 일\n\n- [x] 1. 더하기 — 시험: t\n- [x] 2. 문서 — TDD 예외 — 문서만\n"
PLAN = OLD_PLAN + "\n## 범위 밖에 필요한 변경\n\n- 없음\n"  # 이 절이 없는 OLD_PLAN 은 tools 0.1.11 전에 낸 설계


def git(where, *args):
    done = subprocess.run(["git", "-C", where] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True)
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


class InspectTest(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="c-inspect-"))
        self.wt = os.path.join(self.tmp, "repo")
        os.makedirs(self.wt)
        git(self.wt, "init", "-q", "-b", "gig/l1/f1")
        git(self.wt, "config", "user.email", "t@t")
        git(self.wt, "config", "user.name", "t")
        self.commit("init", {"README.md": "x"})

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def commit(self, title, files=None):
        for rel, text in (files or {}).items():
            path = os.path.join(self.wt, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        git(self.wt, "add", "-A")
        git(self.wt, "commit", "-q", "--allow-empty", "-m", title)

    def good(self, skip=(), test_after_run=False, plan=PLAN):
        steps = [
            ("f1 req: 요구", {F + "/requirements.md": "# r\n\n## 요구\n\n- R1. 하나\n- R2. 둘\n"}),
            ("f1 plan: 설계", {F + "/plan.md": plan}),
            ("f1 plan-review-ask: 맡김", None),
            ("f1 plan-review: 통과", {F + "/plan-review.md": "## 지적\n\n- 없음\n"}),
            ("f1 test: #1 시험", {"test_a.py": "t"}),
            ("f1 run: #1 구현", {"a.py": "a"}),
            ("f1 run: #2 문서", {"doc.md": "d"}),
            ("f1 review: 통과", {F + "/review.md": "x", F + "/reviewers/behavior.md": "x",
                                F + "/reviewers/docs.md": "x"}),
            ("f1 done: 끝", {F + "/retro.md": "- R2 → doc.md\n"}),
        ]
        if test_after_run:
            steps[4], steps[5] = steps[5], steps[4]
        for title, files in steps:
            if title.split(":")[0].split(" ")[1] not in skip:
                self.commit(title, files)

    def run_inspect(self):
        done = subprocess.run([sys.executable, ENTRY, "run", "--worktree", self.wt, "--lead", "l1", "--flow", "f1",
                               "--rules", RULES], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        return got, dict((c["n"], c) for c in got["checks"])

    def foreign(self, lead="l2"):
        """바탕 이력에 다른 리드의 끝난 같은 이름 흐름(f1)."""
        g = os.path.join(".agents", "coding-jobs", lead, "f1")
        self.commit("f1 req: 남의 요구", {g + "/requirements.md": "# r\n\n## 요구\n\n- R1. 남\n"})
        self.commit("f1 plan: 남의 설계", {g + "/plan.md": PLAN})
        self.commit("f1 done: 남의 끝", {g + "/retro.md": "x\n"})

    def test_other_lead_same_name_not_own(self):
        """제 req 가 없으면 다른 리드의 같은 이름 req 를 제 것으로 보지 않고 멈춘다. 제 req 뒤로는 제 흐름만 본다."""
        self.foreign()
        done = subprocess.run([sys.executable, ENTRY, "run", "--worktree", self.wt, "--lead", "l1", "--flow", "f1",
                               "--rules", RULES], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True)
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertIn("req", done.stderr)
        self.good()
        got, checks = self.run_inspect()
        self.assertTrue(got["ok"], checks)

    def test_side_rebase_record_keeps_chain(self):
        """곁 단계 rebase 기록(빈 커밋)은 어느 단계 사이·done 뒤에 와도 사슬과 '마지막 작업 긱 커밋은 done' 을 깨지 않는다."""
        self.good(skip=("done",))
        self.commit("f1 rebase: aaaaaaa → bbbbbbb")
        self.commit("f1 done: 끝", {F + "/retro.md": "- R2 → doc.md\n"})
        self.commit("f1 rebase: bbbbbbb → ccccccc, 충돌 1파일을 긱이 풂")
        got, checks = self.run_inspect()
        self.assertEqual(checks[2]["problems"], [])
        self.assertTrue(got["ok"], json.dumps(got, ensure_ascii=False))
        self.commit("f1 rebase: 내용이 든 기록", {"x.txt": "x"})
        got, checks = self.run_inspect()
        self.assertTrue(any("빈 커밋" in p for p in checks[2]["problems"]))

    def run_with_base(self, base):
        done = subprocess.run([sys.executable, ENTRY, "run", "--worktree", self.wt, "--lead", "l1", "--flow", "f1",
                               "--rules", RULES, "--base", base], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_base_warns_commits_under_req_not_in_base(self):
        """--base(리드 브랜치): 제 req 아래에 그 브랜치에 없는 커밋이 있으면 경고 한 줄(판정 ok 는 그대로) — 리드 브랜치를 다시 쓴
        뒤 옛 꼴 리베이스로 따라온 옛 리드 커밋(흐름 기록 빈 커밋은 두 벌이 된다)."""
        git(self.wt, "branch", "lead")
        self.commit("lead x", {"x.txt": "x"})
        self.commit("f9 done: 남의 끝")
        self.good()
        got = self.run_with_base("lead")
        self.assertTrue(got["ok"], json.dumps(got, ensure_ascii=False))
        self.assertEqual(len(got["warnings"]), 1, got["warnings"])
        for word in ("2개", "흐름 기록 커밋 1개", "f9 done: 남의 끝", "두 벌"):
            self.assertIn(word, got["warnings"][0])
        git(self.wt, "branch", "lead2", "HEAD~9")  # 제 req 의 부모 — 그 아래가 다 들어 있다
        self.assertEqual(self.run_with_base("lead2")["warnings"], [])
        self.assertEqual(self.run_inspect()[0]["warnings"], [])  # --base 가 없으면 보지 않는다

    def small(self, upsized=False):
        os.makedirs(os.path.join(self.wt, F), exist_ok=True)
        with open(os.path.join(self.wt, F, "requirements.md"), "w", encoding="utf-8") as f:
            f.write("# r\n\n## 요구\n\n- R1. 하나\n- R2. 둘\n")
        git(self.wt, "add", "-A")
        git(self.wt, "commit", "-q", "-m", "f1 req: 요구", "-m", "크기: small")
        self.commit("f1 plan: 설계", {F + "/plan.md": PLAN})
        self.commit("f1 test: #1 시험", {"test_a.py": "t"})
        self.commit("f1 run: #1 구현", {"a.py": "a"})
        self.commit("f1 run: #2 문서", {"doc.md": "d"})
        if upsized:
            self.commit("f1 size: normal — 올림")
        self.commit("f1 review: 통과", {F + "/review.md": "x", F + "/reviewers/single.md": "x"})
        self.commit("f1 done: 끝", {F + "/retro.md": "- R2 → doc.md\n"})

    def test_small_flow_without_plan_review(self):
        """작은 흐름(req 본문 '크기: small')은 설계 검토 없이 사슬이 맞고 리뷰어 기록은 single 하나. normal 로 올린 흐름이 설계
        검토·리뷰어 둘 없이 끝나면 걸린다."""
        self.small()
        got, checks = self.run_inspect()
        self.assertTrue(got["ok"], json.dumps(got, ensure_ascii=False))
        other = InspectTest("test_good")
        other.setUp()
        self.addCleanup(other.tearDown)
        other.small(upsized=True)
        got, _ = other.run_inspect()
        self.assertFalse(got["ok"], json.dumps(got, ensure_ascii=False))

    def test_good(self):
        self.good()
        got, checks = self.run_inspect()
        self.assertTrue(got["ok"], json.dumps(got, ensure_ascii=False))
        self.assertEqual(sorted(checks), [1, 2, 3, 5, 6])
        self.assertEqual(got["warnings"], [])

    def test_old_plan_without_outside_section_warns_only(self):
        """이 절(범위 밖에 필요한 변경)이 생기기 전에 설계를 낸 흐름 — 끝 확인은 통과하고 경고 한 줄만(멈추지 않는다)."""
        self.good(plan=OLD_PLAN)
        got, checks = self.run_inspect()
        self.assertTrue(got["ok"], json.dumps(got, ensure_ascii=False))
        self.assertEqual(len(got["warnings"]), 1, got["warnings"])
        self.assertIn("범위 밖에 필요한 변경", got["warnings"][0])
        self.assertIn("판정 아님", got["warnings"][0])

    def test_outside_lines_are_not_a_problem(self):
        self.good(plan=OLD_PLAN + "\n## 범위 밖에 필요한 변경\n\n- 빌드 목록 한 줄 · 새 모듈 · 리드\n")
        got, _ = self.run_inspect()
        self.assertTrue(got["ok"], json.dumps(got, ensure_ascii=False))
        self.assertEqual(got["warnings"], [])

    def test_records_missing(self):
        self.good()
        os.remove(os.path.join(self.wt, F, "retro.md"))
        git(self.wt, "commit", "-qam", "f1 done: 지움")
        _, checks = self.run_inspect()
        self.assertFalse(checks[1]["ok"])
        self.assertIn("retro.md", checks[1]["problems"][0])

    def test_out_of_chain_commit(self):
        self.good()
        self.commit("아무 커밋", {"b.py": "b"})
        _, checks = self.run_inspect()
        self.assertTrue(any("사슬 밖" in p for p in checks[2]["problems"]))

    def test_missing_step_and_order(self):
        self.good(skip=("plan-review-ask",))
        _, checks = self.run_inspect()
        problems = " ".join(checks[2]["problems"])
        self.assertIn("'plan-review-ask' 커밋이 없다", problems)
        self.assertIn("'plan-review-ask' 커밋이 없어 'plan-review'", problems)

    def test_empty_step_must_be_empty(self):
        self.good()
        self.commit("f1 check: 맡김", {"c.py": "c"})
        _, checks = self.run_inspect()
        self.assertTrue(any("빈 커밋" in p for p in checks[2]["problems"]))

    def test_last_work_commit_done(self):
        self.good()
        self.commit("f1 fix: 고침", {"a.py": "b"})
        _, checks = self.run_inspect()
        self.assertTrue(any("done" in p for p in checks[2]["problems"]))

    def test_test_after_run_refused(self):
        self.good(test_after_run=True)
        _, checks = self.run_inspect()
        self.assertTrue(any("시험 커밋이 구현 커밋보다 뒤" in p for p in checks[3]["problems"]))

    def test_numbers_after_leading_group_are_not_todos(self):
        """할 일 번호는 test·run 제목 콜론 뒤 맨 앞에 이어진 #N 묶음만이다. 설명 속 번호(보고서 #239·o/r#246·PR #247)는
        '할 일에 없는 번호' 로 막지 않는다 — 'test: #5 결함 대조 — #239 원자료' 가 merge 끝 확인을 멈췄다. 맨 앞 묶음의
        모르는 번호(#3)는 그대로 막는다. 묶음 속 번호 꼴 아닌 '#1a' 는 건너뛰되 뒤 '#2' 까지 읽는다."""
        self.good(skip=("review", "done"))
        self.commit("f1 test: #1 결함 대조 — #239 원자료", {"test_b.py": "t2"})
        self.commit("f1 run: #1 #1a #2 parser (owner/example-repo#246)", {"a.py": "a2"})
        self.commit("f1 review: 통과", {F + "/review.md": "x", F + "/reviewers/behavior.md": "x",
                                       F + "/reviewers/docs.md": "x"})
        self.commit("f1 fix: PR #247·owner/example-repo#248·PR 249 따라감", {"a.py": "a3"})
        self.commit("f1 done: 끝", {F + "/retro.md": "- R2 → doc.md\n"})
        got, checks = self.run_inspect()
        self.assertTrue(got["ok"], json.dumps(got, ensure_ascii=False))
        self.commit("f1 run: #3 고침", {"a.py": "a4"})
        self.commit("f1 done: 끝", {F + "/retro.md": "- R2 → doc.md\n"})
        _, checks = self.run_inspect()
        self.assertIn("할 일에 없는 번호의 커밋이 있다: run #3", checks[3]["problems"])

    def test_free_text_number_outside_todo_steps_is_not_a_todo(self):
        """할 일 번호는 규칙에서 todo 인 단계(test·run)의 제목에서만 읽는다. 다른 단계(req·plan·review·fix·done …) 제목의
        자유글에 든 '#N' 은 할 일 번호가 아니다 — '할 일에 없는 번호' 로 끝 확인(셋째 검사)을 막지 않는다."""
        steps = [
            ("f1 req: 요구 — 앞선 흐름 #57 뒤를 잇는다", {F + "/requirements.md": "# r\n\n## 요구\n\n- R1. 하나\n- R2. 둘\n"}),
            ("f1 plan: 설계 #9 반영", {F + "/plan.md": PLAN}),
            ("f1 plan-review-ask: 맡김 #8", None),
            ("f1 plan-review: 통과 #7", {F + "/plan-review.md": "## 지적\n\n- 없음\n"}),
            ("f1 test: #1 시험", {"test_a.py": "t"}),
            ("f1 run: #1 구현", {"a.py": "a"}),
            ("f1 run: #2 문서", {"doc.md": "d"}),
            ("f1 review: 지적 #4 하나", {F + "/review.md": "x", F + "/reviewers/behavior.md": "x",
                                       F + "/reviewers/docs.md": "x"}),
            ("f1 fix: 지적 #4 고침", {"a.py": "a2"}),
            ("f1 done: 끝 #5", {F + "/retro.md": "- R2 → doc.md\n"}),
        ]
        for title, files in steps:
            self.commit(title, files)
        got, checks = self.run_inspect()
        self.assertEqual(checks[3]["problems"], [])
        self.assertTrue(got["ok"], json.dumps(got, ensure_ascii=False))

    def test_unchecked_todo_and_missing_run(self):
        self.good(skip=("run",))
        _, checks = self.run_inspect()
        problems = " ".join(checks[3]["problems"])
        self.assertIn("run: #1", problems)

    def test_requirement_not_referenced(self):
        self.good()
        with open(os.path.join(self.wt, F, "retro.md"), "w") as f:
            f.write("없음\n")
        git(self.wt, "commit", "-qam", "f1 done: 회고")
        _, checks = self.run_inspect()
        self.assertEqual(checks[5]["problems"], ["요구 R2 을 설계·회고 어디서도 가리키지 않는다"])

    def test_dirty(self):
        self.good()
        with open(os.path.join(self.wt, "junk.txt"), "w") as f:
            f.write("x")
        _, checks = self.run_inspect()
        self.assertFalse(checks[6]["ok"])

    def test_no_req(self):
        done = subprocess.run([sys.executable, ENTRY, "run", "--worktree", self.wt, "--lead", "l1", "--flow", "f1",
                               "--rules", RULES], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True)
        self.assertEqual(done.returncode, 2)


class SourceTest(unittest.TestCase):
    def test_alone(self):
        for base, dirs, files in os.walk(PACKAGE_DIR):
            dirs[:] = [d for d in dirs if d not in ("tests", "__pycache__")]
            for name in files:
                if name.endswith(".py"):
                    with open(os.path.join(base, name), encoding="utf-8") as f:
                        text = f.read()
                    for other in SIBLINGS + ("agents", "tasks", "place"):
                        self.assertIsNone(re.search(r"^\s*(from|import)\s+%s\b" % re.escape(other), text, re.M))
                        self.assertNotRegex(text, r"['\"/]%s/" % re.escape(other))

    def test_no_skill_readme(self):
        self.assertFalse(os.path.exists(os.path.join(PACKAGE_DIR, "SKILL.md")))
        with open(os.path.join(PACKAGE_DIR, "README.md"), encoding="utf-8") as f:
            self.assertTrue(f.readline().startswith("이 패키지는"))


if __name__ == "__main__":
    unittest.main()
