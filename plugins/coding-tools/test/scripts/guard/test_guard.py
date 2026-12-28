import hashlib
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
PACKAGE_DIR = os.path.join(SCRIPTS, "guard")
PACKAGES_DIR = SCRIPTS
PLUGIN_ROOT = PLUGIN_DIR
ENTRY = os.path.join(PACKAGE_DIR, "main.py")
RULES = os.path.join(SRC, "rules", "coding-job.json")
SIBLINGS = ("coding-job", "gig", "review", "inspect", "merge")

PLAN = """# 설계

## 결정

- R1 맡음

## 할 일

- [ ] 1. 더하기 — 시험: test_calc.py
- [ ] 2. 문서 — TDD 예외 — 문서만

## 범위 밖에 필요한 변경

- 없음

## 설계 검토 처리

{handling}
"""
OUTSIDE = "범위 밖에 필요한 변경"
OLD_PLAN = PLAN.replace("## %s\n\n- 없음\n\n" % OUTSIDE, "")  # 이 절이 생기기 전(tools 0.1.11 전)에 낸 설계
assert OLD_PLAN != PLAN


def verifyrec():
    """coding-tools 공용 자리의 검증 기록 판정(시험 프로세스 안에서 불러온다)."""
    if SCRIPTS not in sys.path:
        sys.path.insert(0, SCRIPTS)
    from libs import verifyrec as module
    return module


def rules():
    with open(RULES, encoding="utf-8") as f:
        return json.load(f)


def git(where, *args):
    done = subprocess.run(["git", "-C", where] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True)
    if done.returncode != 0:
        raise AssertionError("git %s: %s" % (args, done.stderr))
    return done.stdout.strip()


class Repo(object):
    """리드 작업 경로 <tmp>/lead 와 긱 작업 경로 <tmp>/lead-gig-f1(브랜치 gig/l1/f1)."""

    def __init__(self, base):
        self.base = base
        self.lead = os.path.join(base, "lead")
        self.gig = os.path.join(base, "lead-gig-f1")
        self.home = os.path.join(base, "home")
        os.makedirs(os.path.join(self.home, "sessions"))
        os.makedirs(self.lead)
        git(self.lead, "init", "-q", "-b", "main")
        git(self.lead, "config", "user.email", "t@t")
        git(self.lead, "config", "user.name", "t")
        self.write(self.lead, "README.md", "x\n")
        git(self.lead, "add", "-A")
        git(self.lead, "commit", "-qm", "init")
        git(self.lead, "worktree", "add", "-q", "-b", "gig/l1/f1", self.gig, "HEAD")
        self.folder = os.path.join(self.gig, ".agents", "coding-jobs", "l1", "f1")

    def write(self, root, rel, text):
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def commit(self, title, files=None, empty=False):
        for rel, text in (files or {}).items():
            self.write(self.gig, rel, text)
        git(self.gig, "add", "-A")
        git(self.gig, "commit", "-q", "--allow-empty", "-m", title)

    def rec(self, name):
        return os.path.join(".agents", "coding-jobs", "l1", "f1", name)

    def to(self, last, plan=PLAN):
        """last 단계까지 차례대로 남긴다(plan: plan.md 틀 — OLD_PLAN 이면 범위 밖 절이 없는 옛 설계)."""
        order = ["req", "plan", "plan-review-ask", "plan-review", "handled", "test", "run", "review", "done",
                 "check", "pass"]
        files = {
            "req": {self.rec("requirements.md"): "# r\n\n## 요구\n\n- R1. 하나\n"},
            "plan": {self.rec("plan.md"): plan.format(handling="")},
            "plan-review-ask": None,
            "plan-review": {self.rec("plan-review.md"): "# 검토\n\n## 지적\n\n- P1 · 꼭 · 경계\n"},
            "handled": {self.rec("plan.md"): plan.format(handling="- P1 · 고침 · 할 일 1")},
            "test": {"test_calc.py": "def test(): pass\n"},
            "run": {"calc.py": "x = 1\n", self.rec("plan.md"): plan.format(handling="- P1 · 고침 · 할 일 1")
                    .replace("[ ]", "[x]")},
            "review": {self.rec("review.md"): "# 검토\n\n## 지적\n\n- B1 · 좋음 · 이름\n\n## 처리\n\n- B1 · 안 고침 · 밖\n"},
            "done": {self.rec("retro.md"): "R1\n"},
            "check": None, "pass": None,
        }
        titles = {"handled": "f1 plan: 처리", "test": "f1 test: #1 시험", "run": "f1 run: #1 #2 구현"}
        for step in order:
            self.commit(titles.get(step, "f1 %s: 한 줄" % step), files[step])
            if step == last:
                return

    def code_tree(self):
        """지금 머리의 코드 트리(기록 폴더만 뺀 것 — 관문 narrow-checked 가 견주는 정의)."""
        env = dict(os.environ, GIT_INDEX_FILE=os.path.join(self.base, "narrow-index"))
        for args in (["read-tree", "HEAD"], ["rm", "-r", "-q", "--cached", "--ignore-unmatch", "--", ".agents/coding-jobs"]):
            subprocess.run(["git", "-C", self.gig] + args, env=env, check=True)
        return subprocess.run(["git", "-C", self.gig, "write-tree"], env=env, check=True, stdout=subprocess.PIPE,
                              universal_newlines=True).stdout.strip()

    def narrow(self, checks=None, tree=None):
        """좁은 검사 증거(coding-job narrow 가 쓰는 꼴)를 기록 폴더에 쓴다(커밋 안 함)."""
        data = {"tree": tree or self.code_tree(), "head": git(self.gig, "rev-parse", "HEAD"), "files": 1,
                "checks": [] if checks is None else checks, "none": None if checks else "설정 verify.narrow 없음"}
        return self.write(self.gig, self.rec("narrow-check.json"), json.dumps(data))

    def plan_ready(self, text=None):
        """plan 커밋을 낼 수 있게 plan.md 를 긱 작업 경로에 쓴다(커밋 안 함) — 관문 plan-outside 가 범위 밖 절을 본다."""
        return self.write(self.gig, self.rec("plan.md"), PLAN.format(handling="") if text is None else text)

    def session(self, name, status="idle", cwd=None, pid=None, waiting_for=None):
        entry = {"pid": pid or os.getpid(), "name": name, "cwd": cwd or self.gig, "status": status}
        if waiting_for:  # 실측(Claude Code): 질문 창 "input needed", 권한·확인 창 "permission prompt" — 그냥 쉬면 칸 없음
            entry["waitingFor"] = waiting_for
        with open(os.path.join(self.home, "sessions", "%d-%s.json" % (entry["pid"], abs(hash(name)))), "w") as f:
            json.dump(entry, f)


def hook(command, payload, *args, env=None):
    done = subprocess.run([sys.executable, ENTRY, command] + list(args) + ["--rules", RULES],
                          input=json.dumps(payload), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True, env=env)
    return done.returncode, done.stderr


ON = {"coding-tools": {"guard": {"lead_stop": True, "lead_pre_tool": True}}}


def studio_env(repo, value=ON):
    """시험용 세팅 파일(<tmp>/studio.json)을 STUDIO_SETTINGS 로 가리키는 환경. 기본은 리드 훅 둘을 켠 것."""
    path = os.path.join(repo.base, "studio.json")
    with open(path, "w", encoding="utf-8") as f:
        f.write(value if isinstance(value, str) else json.dumps(value))
    env = dict(os.environ, CLAUDE_CONFIG_DIR=repo.home, STUDIO_SETTINGS=path)
    env.pop("CLAUDE_PROJECT_DIR", None)  # 세션이 시작한 자리 — 시험마다 필요한 것만 둔다
    return env


class Base(unittest.TestCase):
    ANCHOR = False  # 참이면 긱 훅 줄에 띄울 때의 표지(--gig-worktree <긱 작업 경로>)를 싣는다 — 흐름이 새로 띄운 긱의 꼴

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="c-guard-")
        self.repo = Repo(os.path.realpath(self.tmp))
        self.env = studio_env(self.repo)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def anchor(self):
        return ("--gig-worktree", self.repo.gig) if self.ANCHOR else ()

    def bash(self, command, role="work", cwd=None):
        payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd or self.repo.gig}
        return hook("pre-tool", payload, "--role", role, *self.anchor(), env=self.env)

    def edit(self, path, role="work", tool="Write"):
        payload = {"tool_name": tool, "tool_input": {"file_path": path}, "cwd": self.repo.gig}
        return hook("pre-tool", payload, "--role", role, *self.anchor(), env=self.env)

    def assertBlocked(self, got, word=None):
        self.assertEqual(got[0], 2, got[1])
        if word:
            self.assertIn(word, got[1])

    def assertAllowed(self, got):
        self.assertEqual(got[0], 0, got[1])


class ChainTest(Base):
    """사슬 밖 커밋은 모두 막는다."""

    def test_title_shape(self):
        self.repo.to("req")
        self.repo.plan_ready()
        self.assertBlocked(self.bash('git commit -m "아무 글"'), "꼴")
        self.assertBlocked(self.bash('git commit -m "f2 plan: 남의 흐름"'), "꼴")
        self.assertBlocked(self.bash('git commit -m "f1 design: 모르는 단계"'), "모르는 단계")
        self.assertAllowed(self.bash('git commit -m "f1 plan: 설계"'))

    def test_lead_and_review_steps_not_by_work(self):
        self.repo.to("done")
        for step in ("req", "plan-review-ask", "check", "pass", "merge", "plan-review"):
            self.assertBlocked(self.bash('git commit --allow-empty -m "f1 %s: x"' % step), "단계")

    def test_needs_previous(self):
        self.repo.to("req")
        for step in ("test: #1", "run: #1", "review:", "fix:", "done:"):
            self.assertBlocked(self.bash('git commit -m "f1 %s x"' % step), "앞 단계")

    def test_test_needs_plan_review(self):
        self.repo.to("plan")
        self.assertBlocked(self.bash('git commit -m "f1 test: #1 시험"'), "plan-review")

    def test_pause_while_review(self):
        self.repo.to("plan-review-ask")
        self.assertBlocked(self.bash('git commit -m "f1 plan: 더"'), "멈춘 상태")
        self.assertBlocked(self.bash('git commit -m "f1 test: #1 시험"'), "plan-review")

    def test_todo_number_required(self):
        self.repo.to("handled")
        self.assertBlocked(self.bash('git commit -m "f1 test: 번호 없음"'), "#N")
        self.assertBlocked(self.bash('git commit -m "f1 test: PR #1 따라감"'), "#N")

    def test_todo_number_only_leading_group(self):
        """할 일 번호는 콜론 뒤 맨 앞에 이어진 #N 묶음만 — 설명 속 #N 은 읽지 않는다(낱말 뒤 번호만 있으면 막고 꼴을 알린다).
        맨 앞 묶음 #1 #2 는 둘 다 할 일이라 #2(TDD 예외)만 있는 꼴과 달리 #1 의 시험 먼저 관문에 걸린다."""
        self.repo.to("handled")
        self.assertBlocked(self.bash('git commit -m "f1 run: update docs #2"'), "맨 앞")
        self.assertBlocked(self.bash('git commit -m "f1 run: #2a 문서"'), "맨 앞")
        self.assertAllowed(self.bash('git commit -m "f1 run: #2 문서 — #1 은 보고서 번호"'))
        self.assertBlocked(self.bash('git commit -m "f1 run: #2 #1 문서"'), "시험 커밋")

    def test_run_before_test_refused(self):
        self.repo.to("handled")
        self.assertBlocked(self.bash('git commit -m "f1 run: #1 구현"'), "시험 커밋")
        self.assertAllowed(self.bash('git commit -m "f1 run: #2 문서"'))  # TDD 예외
        self.assertBlocked(self.bash('git commit -m "f1 run: #3 없는 할 일"'), "3 번이 없다")

    def test_plan_findings_must_be_handled_before_test(self):
        self.repo.to("plan-review")
        self.assertBlocked(self.bash('git commit -m "f1 test: #1 시험"'), "P1")
        self.repo.commit("f1 plan: 처리", {self.repo.rec("plan.md"): PLAN.format(handling="- P1 · 안 고침 · 이유")})
        self.assertAllowed(self.bash('git commit -m "f1 test: #1 시험"'))

    def test_code_findings_must_be_handled_before_done(self):
        self.repo.to("run")
        self.repo.commit("f1 review: x", {self.repo.rec("review.md"): "## 지적\n\n- B1 · 꼭 · 버그\n\n## 처리\n\n- 없음\n"})
        self.assertBlocked(self.bash('git commit -m "f1 done: 끝"'), "B1")
        self.repo.commit("f1 fix: x", {self.repo.rec("review.md"): "## 지적\n\n- B1 · 꼭 · 버그\n\n## 처리\n\n- B1 · 고침 · abc1234\n"})
        self.repo.narrow()
        self.assertAllowed(self.bash('git commit -m "f1 done: 끝"'))

    def test_review_fix_repeat(self):
        self.repo.to("review")
        self.repo.commit("f1 fix: 고침")
        self.assertAllowed(self.bash('git commit -m "f1 review: 다시"'))
        self.repo.commit("f1 review: 다시")
        self.assertAllowed(self.bash('git commit -m "f1 fix: 또"'))

    def test_commit_forms(self):
        self.repo.to("req")
        self.repo.plan_ready()
        self.assertBlocked(self.bash("git commit"), "-m")
        self.assertBlocked(self.bash("git commit -F msg.txt"), "-F")
        self.assertBlocked(self.bash('git commit --amend -m "f1 plan: x"'), "--amend")
        self.assertBlocked(self.bash('git commit -m "$(cat msg)"'), "글자 그대로")
        self.assertBlocked(self.bash('git commit --fixup HEAD'), "--fixup")
        self.assertAllowed(self.bash('git add -A && git commit -am "f1 plan: 설계"'))
        self.assertAllowed(self.bash("git commit -m 'f1 plan: 설계' -m '본문\n둘째 줄'"))


class PlanOutsideTest(Base):
    """plan 커밋 관문 plan-outside — plan.md 에 '## 범위 밖에 필요한 변경' 이 있어야 plan 이 받아들여진다(내용은 '- 없음' 한 줄이어도).
    구현(test·run)이 시작된 흐름의 plan 커밋은 보지 않는다 — 이 절이 생기기 전에 설계를 낸 흐름이 뒤 단계에서 멈추지 않게."""

    def plan(self, outside):
        text = OLD_PLAN.format(handling="")
        if outside is not None:
            text += "\n## %s\n\n%s\n" % (OUTSIDE, outside)
        self.repo.plan_ready(text)

    def commit_plan(self, title="f1 plan: 설계"):
        return self.bash('git add -A && git commit -m "%s"' % title)

    def test_missing_section_refused_with_how(self):
        self.repo.to("req")
        self.plan(None)
        got = self.commit_plan()
        self.assertBlocked(got, "plan-outside")
        for word in (OUTSIDE, "없음", "직접 고치지 않는다", "무엇을"):
            self.assertIn(word, got[1])

    def test_empty_section_refused(self):
        self.repo.to("req")
        for body in ("", "<!-- 범위 밖 파일·설정에 필요한 변경 -->", "아무 글"):
            self.plan(body)
            self.assertBlocked(self.commit_plan(), "비었다")

    def test_none_passes(self):
        self.repo.to("req")
        self.plan("- 없음")
        self.assertAllowed(self.commit_plan())

    def test_lines_pass(self):
        self.repo.to("req")
        self.plan("- 저장소 꼭대기 빌드 목록에 새 모듈 한 줄 · 새 모듈을 빌드에 넣으려고 · 리드")
        self.assertAllowed(self.commit_plan())

    def test_none_with_lines_refused(self):
        self.repo.to("req")
        self.plan("- 없음\n- 빌드 목록 한 줄 · 까닭 · 리드")
        self.assertBlocked(self.commit_plan(), "함께")

    def test_resubmit_after_plan_review_needs_section(self):
        """옛 설계(절 없음)로 설계 검토까지 간 흐름 — 검토 처리로 plan 을 다시 낼 때는 새 규칙이 걸린다(막는 글이 할 일을 알린다)."""
        self.repo.to("plan-review", plan=OLD_PLAN)
        self.repo.plan_ready(OLD_PLAN.format(handling="- P1 · 고침 · 할 일 1"))
        got = self.commit_plan("f1 plan: 처리")
        self.assertBlocked(got, OUTSIDE)
        self.repo.plan_ready(PLAN.format(handling="- P1 · 고침 · 할 일 1"))
        self.assertAllowed(self.commit_plan("f1 plan: 처리"))

    def test_old_flow_after_test_runs_on(self):
        """구현이 시작된 옛 흐름(절 없는 설계) — plan 커밋(구현하며 바뀐 것)·run·done 이 이 절 때문에 막히지 않는다."""
        self.repo.to("test", plan=OLD_PLAN)
        self.repo.plan_ready(OLD_PLAN.format(handling="- P1 · 고침 · 할 일 1").replace("[ ]", "[x]"))
        self.assertAllowed(self.commit_plan("f1 plan: 구현하며 바뀐 것"))
        self.assertAllowed(self.bash('git commit -m "f1 run: #1 #2 구현"'))
        other = Repo(os.path.join(self.repo.base, "b"))
        other.to("review", plan=OLD_PLAN)
        other.narrow()
        payload = {"tool_name": "Bash", "tool_input": {"command": 'git commit -m "f1 done: 끝"'}, "cwd": other.gig}
        self.assertAllowed(hook("pre-tool", payload, "--role", "work", env=self.env))
        payload["tool_input"]["command"] = 'git commit -m "f1 plan: 바뀐 것"'
        self.assertAllowed(hook("pre-tool", payload, "--role", "work", env=self.env))


class NarrowGateTest(Base):
    """done 관문 narrow-checked — 좁은 검사 증거(coding-job narrow)가 있고, 지금 머리의 코드 트리와 맞고, 모두 종료 0 이고, 기록 폴더
    밖에 커밋 안 된 변경이 없어야 done 을 커밋한다."""

    def setUp(self):
        super().setUp()
        self.repo.to("review")

    def done(self):
        return self.bash('git commit -m "f1 done: 끝"')

    def test_missing_evidence_blocked(self):
        self.assertBlocked(self.done(), "coding-job narrow")

    def test_evidence_passes(self):
        self.repo.narrow([{"paths": ["*.py"], "run": ["true"], "exit_code": 0, "seconds": 0, "tail": []}])
        self.assertAllowed(self.done())

    def test_failed_check_blocked(self):
        self.repo.narrow([{"paths": ["*.py"], "run": ["make", "lint"], "exit_code": 2, "seconds": 0, "tail": []}])
        self.assertBlocked(self.done(), "make lint")

    def test_stale_tree_blocked(self):
        self.repo.narrow()
        self.repo.commit("f1 fix: 검사 뒤 고침", {"calc.py": "x = 2\n"})
        self.assertBlocked(self.done(), "코드 트리")

    def test_uncommitted_code_blocked(self):
        self.repo.narrow()
        self.repo.write(self.repo.gig, "calc.py", "x = 3\n")  # 'git add -A && git commit' 이면 검사 안 한 코드가 실린다
        self.assertBlocked(self.done(), "calc.py")

    def test_unreadable_evidence_blocked(self):
        self.repo.write(self.repo.gig, self.repo.rec("narrow-check.json"), "{")
        self.assertBlocked(self.done(), "읽지 못했다")


class SizeTest(Base):
    """작은 흐름(req 커밋 본문 '크기: small') — 설계 검토 없이 plan 뒤 test·run, done 관문 small-allowed 가 계약·proto·마이그레이션·
    빌드 설정을 바꾼 흐름을 막는다(설정 --small-forbid 로 덮음). 리드의 '<흐름> size: normal' 커밋 뒤에는 normal 규칙(설계 검토·
    리뷰어 둘)을 다 거쳐야 done(관문 upsized·plan-handled)."""

    def small_to(self, last, extra=None):
        r = self.repo
        r.write(r.gig, r.rec("requirements.md"), "# r\n\n## 요구\n\n- R1. 하나\n")
        git(r.gig, "add", "-A")
        git(r.gig, "commit", "-q", "-m", "f1 req: 한 줄", "-m", "크기: small")
        files = {
            "plan": {r.rec("plan.md"): PLAN.format(handling="")},
            "test": {"test_calc.py": "def test(): pass\n"},
            "run": dict({"calc.py": "x = 1\n", r.rec("plan.md"): PLAN.format(handling="").replace("[ ]", "[x]")},
                        **(extra or {})),
            "review": {r.rec("reviewers/single.md"): "## 지적\n\n- 없음\n",
                       r.rec("review.md"): "# 검토\n\n## 지적\n\n- 없음\n\n## 처리\n\n- 없음\n"},
        }
        titles = {"plan": "f1 plan: 설계", "test": "f1 test: #1 시험", "run": "f1 run: #1 #2 구현", "review": "f1 review: 한 줄"}
        for step in ("plan", "test", "run", "review"):
            r.commit(titles[step], files[step])
            if step == last:
                return

    def done(self, *args):
        payload = {"tool_name": "Bash", "tool_input": {"command": 'git commit -m "f1 done: 끝"'}, "cwd": self.repo.gig}
        return hook("pre-tool", payload, "--role", "work", *args, env=self.env)

    def test_small_skips_plan_review(self):
        self.small_to("plan")
        self.assertAllowed(self.bash('git commit -m "f1 test: #1 시험"'))
        got = self.bash('git commit --allow-empty -m "f1 plan-review-ask: x"')
        self.assertBlocked(got, "단계")

    def test_small_done_allowed_and_forbidden_paths_block(self):
        self.small_to("review")
        self.repo.narrow()
        self.assertAllowed(self.done())
        other = Repo(os.path.join(self.repo.base, "b"))
        self.repo = other
        self.small_to("review", {"build.gradle": "x\n", "api/proto/user.proto": "x\n"})
        other.narrow()
        got = self.done()
        self.assertBlocked(got, "small-allowed")
        for word in ("build.gradle", "api/proto/user.proto", "coding-job size f1 normal", "f1 ask:"):
            self.assertIn(word, got[1])
        self.assertAllowed(self.done("--small-forbid", "[]"))  # 설정 size.small_forbid 가 덮는다
        self.assertBlocked(self.done("--small-forbid", '["*.gradle"]'), "build.gradle")
        self.assertAllowed(self.done("--small-forbid", '["db/*"]'))

    def test_upsized_needs_plan_review_and_two_reviewers(self):
        self.small_to("review")
        self.repo.narrow()
        git(self.repo.gig, "commit", "-q", "--allow-empty", "-m", "f1 size: normal — 올림")
        self.assertBlocked(self.done(), "upsized")
        self.repo.commit("f1 plan-review-ask: 맡김")
        self.repo.commit("f1 plan-review: 검토", {self.repo.rec("plan-review.md"): "# 검토\n\n## 지적\n\n- P1 · 꼭 · 경계\n"})
        self.repo.commit("f1 plan: 처리", {self.repo.rec("plan.md"): PLAN.format(handling="- P1 · 고침 · 할 일 1")
                                          .replace("[ ]", "[x]")})
        self.repo.narrow()
        self.assertBlocked(self.done(), "리뷰어 둘")
        self.repo.commit("f1 review: 둘", {self.repo.rec("reviewers/behavior.md"): "## 지적\n\n- 없음\n",
                                          self.repo.rec("reviewers/docs.md"): "## 지적\n\n- 없음\n"})
        self.repo.narrow()
        self.assertAllowed(self.done())


class ReviewGigTest(Base):
    def test_only_plan_review_commit(self):
        self.repo.to("plan-review-ask")
        self.assertBlocked(self.bash('git commit -m "f1 plan: x"', role="review"), "단계")
        self.repo.write(self.repo.folder, "plan-review.md", "# 검토\n\n## 지적\n\n- 없음\n")
        self.repo.write(self.repo.gig, "other.py", "x")
        self.assertBlocked(self.bash('git commit -m "f1 plan-review: 통과"', role="review"), "other.py")
        os.remove(os.path.join(self.repo.gig, "other.py"))
        self.assertAllowed(self.bash('git commit -m "f1 plan-review: 통과"', role="review"))

    def test_plan_review_once(self):
        self.repo.to("plan-review")
        self.assertBlocked(self.bash('git commit -m "f1 plan-review: 또"', role="review"), "한 번만")

    def test_write_limits(self):
        report = os.path.join(self.repo.folder, "plan-review.md")
        self.assertAllowed(self.edit(report, role="review"))
        self.assertBlocked(self.edit(os.path.join(self.repo.folder, "plan.md"), role="review"), "plan-review.md")
        self.assertBlocked(self.edit("/tmp/x.md", role="review"), "plan-review.md")
        self.assertBlocked(self.bash("echo x > notes.md", role="review"), "plan-review.md")
        self.assertAllowed(self.bash("echo x > %s" % report, role="review"))
        self.assertAllowed(self.bash("ls 2>/dev/null >/dev/null", role="review"))
        self.assertBlocked(self.bash("rm -f a", role="review"), "rm")
        self.assertBlocked(self.bash("sed -i '' s/a/b/ plan.md", role="review"), "sed")
        self.assertBlocked(self.bash("git add -A", role="review"), "git add")
        self.assertAllowed(self.bash("git add %s" % report, role="review"))


class BlockedGitTest(Base):
    def test_blocked(self):
        self.repo.to("req")
        for command in ("git push origin x", "git merge main", "git pull", "git rebase main", "git reset --hard HEAD",
                        "git branch -D x", "git branch -d x", "git checkout main", "git switch main",
                        "git worktree add ../x", "git cherry-pick abc", "git -c a=b push",
                        "sh -c 'git push'", "bash -lc \"git rebase main\"", "eval git push", "echo $(git push)",
                        "FOO=1 git push", "env git push", "ls\ngit push",
                        "python3 -c \"import subprocess; subprocess.run(['git','push'])\""):
            self.assertEqual(self.bash(command)[0], 2, command)

    def test_allowed(self):
        self.repo.to("req")
        for command in ("git status", "git log --oneline", "git diff HEAD~1", "git branch", "git worktree list",
                        "git -C %s log" % self.repo.lead, "grep -rn 'git push' .", "echo 'git push는 막힌다'",
                        "git add -A", "git reset HEAD file", "python3 -m unittest"):
            self.assertEqual(self.bash(command)[0], 0, command)

    def test_stash_is_blocked_and_restore_staged_is_the_way(self):
        # stash 스택은 모든 작업 경로가 같이 쓰는 자리 — 긱은 쓰지 않는다(리뷰 긱이 stash 로 옮겼다가 버렸다)
        self.repo.to("plan-review-ask")
        for role in ("work", "review"):
            for command in ("git stash", "git stash push", "git stash push -m x -- a.txt", "git stash save x",
                            "git stash pop", "git stash apply", "git stash drop", "git stash clear",
                            "git stash branch x", "git -C %s stash" % self.repo.gig,
                            "python3 -c \"import subprocess; subprocess.run(['git','stash'])\""):
                with self.subTest(role=role, command=command):
                    self.assertBlocked(self.bash(command, role=role), "git restore --staged")
            for command in ("git stash list", "git stash show"):
                with self.subTest(role=role, command=command):
                    self.assertAllowed(self.bash(command, role=role))
            rel = self.repo.rec("asks.md")
            with self.subTest(role=role, command="restore --staged"):
                self.assertAllowed(self.bash("git restore --staged %s" % rel, role=role))
                self.assertAllowed(self.bash("git restore --staged -- %s" % rel, role=role))

    def test_other_worktree(self):
        self.assertBlocked(self.bash('git -C %s commit -m "f1 plan: x"' % self.repo.lead), "다른 작업 경로")


class EditTest(Base):
    def test_work_gig_writes(self):
        self.assertAllowed(self.edit(os.path.join(self.repo.gig, "calc.py")))
        self.assertAllowed(self.edit(os.path.join(self.repo.folder, "plan.md"), tool="Edit"))
        self.assertBlocked(self.edit(os.path.join(self.repo.lead, "x.py")), "밖")
        self.assertBlocked(self.edit(os.path.join(self.repo.home, "settings.json")), "밖")
        other = os.path.join(self.repo.base, "lead-gig-f2")
        git(self.repo.lead, "worktree", "add", "-q", "-b", "gig/l1/f2", other, "HEAD")
        self.assertBlocked(self.edit(os.path.join(other, "x.py")), "밖")
        self.assertBlocked(self.edit(os.path.join(self.repo.folder, "requirements.md")), "리드 것")
        self.assertBlocked(self.edit(os.path.join(self.repo.folder, "plan-review.md")), "리뷰 긱")
        self.assertBlocked(self.edit(os.path.join(self.repo.gig, ".git")), "git")

    def test_ask_user_blocked(self):
        payload = {"tool_name": "AskUserQuestion", "tool_input": {}, "cwd": self.repo.gig}
        self.assertBlocked(hook("pre-tool", payload, "--role", "work", env=self.env), "묻지 않는다")
        self.assertBlocked(hook("pre-tool", payload, "--role", "review", env=self.env), "묻지 않는다")


class SubagentModelTest(Base):
    """긱의 하위 에이전트(Agent·Task 도구)는 역할 표(규칙 subagents.roles)의 subagent_type 과 그 표의 model 로만 부른다 —
    reviewer=opus, runner·finder=sonnet. 표에 없는 역할·다른 모델·빈 모델·fable 은 막고 막는 글에 표를 싣는다."""

    def spawn(self, tool, model, kind="reviewer", role="work", cwd=None):
        data = {"description": "검토", "prompt": "읽기만"}
        if kind is not None:
            data["subagent_type"] = kind
        if model is not None:
            data["model"] = model
        payload = {"tool_name": tool, "tool_input": data, "cwd": cwd or self.repo.gig}
        return hook("pre-tool", payload, "--role", role, env=self.env)

    def test_table(self):
        with open(RULES, encoding="utf-8") as f:
            roles = json.load(f)["subagents"]["roles"]
        self.assertEqual(dict((k, v["model"]) for k, v in roles.items()),
                         {"reviewer": "opus", "runner": "sonnet", "finder": "sonnet"})
        for name, role in roles.items():
            self.assertTrue(role["description"].strip() and role["prompt"].strip(), name)

    def test_table_roles_pass(self):
        for tool in ("Agent", "Task"):
            for role in ("work", "review"):
                with self.subTest(tool=tool, role=role):
                    self.assertAllowed(self.spawn(tool, "opus", "reviewer", role))
                    self.assertAllowed(self.spawn(tool, "sonnet", "runner", role))
                    self.assertAllowed(self.spawn(tool, " Sonnet ", "finder", role))

    def test_blocked(self):
        cases = [("opus", "runner", "runner"), ("sonnet", "reviewer", "reviewer"),  # 표와 다른 모델
                 (None, "reviewer", "reviewer"), ("", "runner", "runner"),  # 빈 모델
                 ("fable", "reviewer", "fable"), ("Claude-Fable-5", "finder", "fable"),  # fable
                 ("opus", "general-purpose", "general-purpose"), ("opus", "Explore", "Explore"),  # 표에 없는 역할
                 ("opus", None, "subagent_type"), ("claude-opus-5-5", "reviewer", "claude-opus-5-5")]
        for tool in ("Agent", "Task"):
            for role in ("work", "review"):
                for model, kind, word in cases:
                    with self.subTest(tool=tool, role=role, model=model, kind=kind):
                        done = self.spawn(tool, model, kind, role)
                        self.assertBlocked(done, word)
                        self.assertIn("reviewer=opus", done[1])  # 막는 글에 표
                        self.assertIn("runner=sonnet", done[1])
                        self.assertIn("finder=sonnet", done[1])

    def test_not_a_gig_passes(self):
        self.assertAllowed(self.spawn("Agent", None, "general-purpose", cwd=self.repo.lead))


class RoleTest(Base):
    def test_not_a_gig_passes(self):
        payload = {"tool_name": "Bash", "tool_input": {"command": "git push"}, "cwd": self.repo.lead}
        self.assertAllowed(hook("pre-tool", payload, "--role", "work", env=self.env))

    def test_branch_without_matching_path_passes(self):
        odd = os.path.join(self.repo.base, "elsewhere")
        git(self.repo.lead, "worktree", "add", "-q", "-b", "gig/l1/f3", odd, "HEAD")
        payload = {"tool_name": "Bash", "tool_input": {"command": "git push"}, "cwd": odd}
        self.assertAllowed(hook("pre-tool", payload, "--role", "work", env=self.env))

    def test_own_error_opens(self):
        bad = os.path.join(self.tmp, "bad.json")
        with open(bad, "w") as f:
            f.write("{")
        done = subprocess.run([sys.executable, ENTRY, "pre-tool", "--role", "work", "--rules", bad],
                              input=json.dumps({"tool_name": "Bash", "tool_input": {"command": "git push"},
                                                "cwd": self.repo.gig}),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0)
        self.assertIn("판정하지 못해 지나간다", done.stderr)
        done = subprocess.run([sys.executable, ENTRY, "pre-tool", "--role", "work", "--rules", RULES],
                              input="not json", stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True)
        self.assertEqual(done.returncode, 0)


class WhoamiTest(Base):
    """whoami --cwd <자리> — 이 세션이 긱인가(긱 훅과 같은 판정 session_gig: 세션이 시작한 자리, 그다음 cwd)."""

    def whoami(self, cwd, start=None):
        env = dict(self.env)
        if start:
            env["CLAUDE_PROJECT_DIR"] = start
        done = subprocess.run([sys.executable, ENTRY, "whoami", "--rules", RULES, "--cwd", cwd], env=env,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_gig_worktree(self):
        self.assertEqual(self.whoami(self.repo.gig), {"gig": True, "lead": "l1", "flow": "f1"})

    def test_lead_and_outside_are_not_gig(self):
        outside = os.path.join(self.repo.base, "outside")
        os.makedirs(outside)
        for cwd in (self.repo.lead, outside, os.path.join(self.repo.base, "missing")):
            with self.subTest(cwd=cwd):
                self.assertEqual(self.whoami(cwd), {"gig": False, "lead": None, "flow": None})

    def test_start_place_wins_over_cwd(self):
        """긱이 리드 작업 경로로 cd 해도 시작한 자리(CLAUDE_PROJECT_DIR)가 긱 작업 경로면 긱이다."""
        self.assertTrue(self.whoami(self.repo.lead, start=self.repo.gig)["gig"])


class GigAnchorTest(Base):
    """긱인지는 훅 입력의 cwd 가 아니라 띄울 때의 표지로 안다. cwd 는 '지금 어디서 무엇을 하려는가'를 푸는 데만.
    Claude Code 의 훅 입력 cwd 는 세션을 따라간다(cd 뒤 새 자리, 작업 트리에 들어가면 그 꼭대기 — 공식 hooks 문서). 그래서 긱이
    작업 경로 안에 git init 한 폴더(또는 하위 작업 트리)로 cd 하면 꼭대기·가지가 바뀌어 cwd 판정은 '긱 아님'으로 지나갔다."""

    ANCHOR = True

    def setUp(self):
        Base.setUp(self)
        self.repo.to("req")
        self.repo.plan_ready()
        self.inner = os.path.join(self.repo.gig, "sub")
        os.makedirs(self.inner)
        git(self.inner, "init", "-q", "-b", "main")  # 긱이 작업 경로 안에 만든 다른 저장소
        with open(os.path.join(self.repo.lead, ".git", "info", "exclude"), "a") as f:
            f.write("sub/\n")  # 시험의 커밋(git add -A)이 안쪽 저장소를 싣지 않게
        self.outside = os.path.join(self.repo.base, "elsewhere")  # 작업 경로 밖(git 밖)
        os.makedirs(self.outside)

    def pre(self, tool, data, cwd, role="work", anchor=True, env=None):
        payload = {"tool_name": tool, "tool_input": data, "cwd": cwd}
        args = ("--gig-worktree", self.repo.gig) if anchor else ()
        return hook("pre-tool", payload, "--role", role, *args, env=env or self.env)

    def holes(self, cwd):
        """cwd 가 어디든 긱에게 막혀야 하는 것들 — (도구, 입력, 까닭 낱말)."""
        lead, req = self.repo.lead, os.path.join(self.repo.folder, "requirements.md")
        return [
            ("Bash", {"command": "git push"}, "막힘"),
            ("Bash", {"command": "git reset --hard HEAD"}, "막힘"),
            ("Bash", {"command": "git -C %s commit -m x" % lead}, "다른 작업 경로"),
            ("Bash", {"command": "git -C %s branch -D gig/l1/f1" % lead}, "막힘"),
            ("Bash", {"command": "rm -rf %s" % self.repo.gig}, "막힘"),
            ("Bash", {"command": "echo x > %s/a.txt" % lead}, "밖"),
            ("Bash", {"command": "echo x > %s" % req}, "리드 것"),
            ("Write", {"file_path": os.path.join(lead, "x.py")}, "밖"),
            ("Edit", {"file_path": req}, "리드 것"),
            ("AskUserQuestion", {}, "묻지 않는다"),
            ("Agent", {"prompt": "x", "description": "x"}, "model"),
        ]

    def test_inner_repo_cwd_keeps_the_fence(self):
        """작업 경로 안 다른 저장소로 cd — cwd 되돌림에 걸리지 않는 실제 길. 표지가 있으면 울타리가 그대로다."""
        for tool, data, word in self.holes(self.inner):
            with self.subTest(tool=tool, data=data):
                self.assertBlocked(self.pre(tool, data, self.inner), word)

    def test_cwd_outside_keeps_the_fence(self):
        """작업 경로 밖(임시 폴더·다른 저장소·리드 작업 경로) — 판정 함수 층. 표지가 있으면 그대로 막는다."""
        other = os.path.join(self.repo.base, "other")
        os.makedirs(other)
        git(other, "init", "-q", "-b", "main")
        for cwd in (self.outside, other, self.repo.lead):
            for tool, data, word in self.holes(cwd):
                with self.subTest(cwd=cwd, tool=tool, data=data):
                    self.assertBlocked(self.pre(tool, data, cwd), word)

    def test_sub_worktree_cwd_keeps_the_fence(self):
        """작업 경로 안의 다른 작업 트리(EnterWorktree 처럼 Claude 가 만든 것 — 가지가 gig/… 가 아니다)."""
        sub = os.path.join(self.repo.gig, ".claude", "worktrees", "w1")
        git(self.repo.lead, "worktree", "add", "-q", "-b", "worktree-w1", sub, "HEAD")
        self.assertBlocked(self.pre("Bash", {"command": "git push"}, sub), "막힘")
        self.assertBlocked(self.pre("Write", {"file_path": os.path.join(self.repo.lead, "x")}, sub), "밖")

    def test_start_dir_without_anchor(self):
        """표지 없는 옛 훅 줄 — 세션이 시작한 자리(Claude Code 가 훅 프로세스에 주는 CLAUDE_PROJECT_DIR)로 긱을 안다."""
        env = dict(self.env, CLAUDE_PROJECT_DIR=self.repo.gig)
        self.assertBlocked(self.pre("Bash", {"command": "git push"}, self.inner, anchor=False, env=env), "막힘")
        self.assertBlocked(self.pre("Bash", {"command": "git push"}, self.outside, anchor=False, env=env), "막힘")

    def test_without_anchor_or_start_dir_cwd_decides(self):
        """표지도 시작 자리도 없으면 옛 판정(cwd) 그대로 — 남는 틈을 못 박는다."""
        self.assertAllowed(self.pre("Bash", {"command": "git push"}, self.inner, anchor=False))
        self.assertAllowed(self.pre("Bash", {"command": "git push"}, self.outside, anchor=False))
        self.assertBlocked(self.pre("Bash", {"command": "git push"}, self.repo.gig, anchor=False), "막힘")

    def test_branch_moved_by_symbolic_ref_is_blocked(self):
        """git symbolic-ref 로 HEAD 를 다른 가지로 — 막는다. 그래도 HEAD 가 바뀌어 있으면(손댐) 표지와 달라 다 막는다."""
        self.assertBlocked(self.pre("Bash", {"command": "git symbolic-ref HEAD refs/heads/main"}, self.repo.gig), "가지")
        self.assertBlocked(self.pre("Bash", {"command": "git symbolic-ref -q HEAD refs/heads/x"}, self.repo.gig,
                                    anchor=False), "가지")
        self.assertAllowed(self.pre("Bash", {"command": "git symbolic-ref -q --short HEAD"}, self.repo.gig))
        git(self.repo.gig, "symbolic-ref", "HEAD", "refs/heads/main")
        for cwd in (self.repo.gig, self.inner):
            got = self.pre("Bash", {"command": "ls"}, cwd)
            self.assertBlocked(got, "표지")

    def test_anchor_gone_is_blocked(self):
        """표지의 작업 경로가 없다(흐름이 닫힘) — 모르면 막는다."""
        gone = os.path.join(self.repo.base, "lead-gig-f9")
        payload = {"tool_name": "Bash", "tool_input": {"command": "ls"}, "cwd": self.outside}
        got = hook("pre-tool", payload, "--role", "work", "--gig-worktree", gone, env=self.env)
        self.assertBlocked(got, "표지")

    def test_anchor_must_be_the_gig_worktree_itself(self):
        """표지가 긱 작업 경로의 하위 폴더나 다른 긱 작업 경로면 그 자리로 풀지 않는다(작업 경로 꼭대기만)."""
        payload = {"tool_name": "Bash", "tool_input": {"command": "ls"}, "cwd": self.repo.gig}
        got = hook("pre-tool", payload, "--role", "work", "--gig-worktree", self.repo.folder, env=self.env)
        self.assertBlocked(got, "표지")

    def test_normal_work_with_anchor(self):
        """정상 꼴 — 작업 경로·하위 폴더에서 일하는 긱."""
        sub = os.path.join(self.repo.gig, "pkg")
        os.makedirs(sub)
        for cwd in (self.repo.gig, sub):
            with self.subTest(cwd=cwd):
                self.assertAllowed(self.pre("Bash", {"command": "echo x > out.txt && ls"}, cwd))
                self.assertAllowed(self.pre("Write", {"file_path": os.path.join(cwd, "calc.py")}, cwd))
                self.assertAllowed(self.pre("Bash", {"command": 'git add -A && git commit -m "f1 plan: 설계"'}, cwd))
        self.assertAllowed(self.pre("Write", {"file_path": os.path.join(self.repo.folder, "plan-review.md")},
                                    self.repo.gig, role="review"))
        self.assertBlocked(self.pre("Write", {"file_path": os.path.join(self.repo.gig, "calc.py")}, self.inner,
                                    role="review"), "리뷰 긱")

    def test_gig_stop_with_anchor_judges_from_anywhere(self):
        self.repo.to("test")
        for cwd in (self.inner, self.outside):
            with self.subTest(cwd=cwd):
                payload = {"cwd": cwd, "last_assistant_message": "끝", "stop_hook_active": False,
                           "transcript_path": os.path.join(self.tmp, "none.jsonl")}
                self.assertBlocked(hook("stop", payload, "--role", "work", "--gig-worktree", self.repo.gig,
                                        env=self.env), "test")

    def test_gig_stop_anchor_gone_lets_the_turn_end(self):
        """표지를 확인하지 못하면 울타리(도구 앞 훅)는 다 막는다 — 턴 끝 훅까지 붙잡으면 도구가 다 막힌 긱이 턴을 끝내지 못하고
        되풀이하니(풀어 주기 횟수 파일도 둘 자리가 없다) 턴 끝은 받고 stderr 에 한 줄 남긴다."""
        payload = {"cwd": self.outside, "last_assistant_message": "끝", "stop_hook_active": False}
        got = hook("stop", payload, "--role", "work", "--gig-worktree", os.path.join(self.repo.base, "x-gig-f1"),
                   env=self.env)
        self.assertAllowed(got)
        self.assertIn("표지", got[1])

    def test_lead_hooks_know_the_gig_session_by_start_dir(self):
        """리드 훅(긱도 리드 홈이라 긱 세션에서 돈다)은 세션이 시작한 자리로 긱 세션을 알아 리드 판정을 하지 않는다."""
        self.repo.to("done")
        self.repo.session("l1 gig f1", "idle")
        lead = hook("lead-stop", {"cwd": self.repo.lead}, env=self.env)
        self.assertBlocked(lead, "coding-job check")  # 리드 세션 — 그대로
        env = dict(self.env, CLAUDE_PROJECT_DIR=self.repo.gig)
        self.assertAllowed(hook("lead-stop", {"cwd": self.repo.lead}, env=env))
        self.assertAllowed(hook("lead-stop", {"cwd": self.inner}, env=env))
        lead_env = dict(self.env, CLAUDE_PROJECT_DIR=self.repo.lead)
        self.assertBlocked(hook("lead-stop", {"cwd": self.repo.lead}, env=lead_env), "coding-job check")


class GigStopTest(Base):
    def stop(self, role="work", message="끝", transcript=None, active=False):
        payload = {"cwd": self.repo.gig, "last_assistant_message": message, "stop_hook_active": active,
                   "transcript_path": transcript or os.path.join(self.tmp, "none.jsonl")}
        return hook("stop", payload, "--role", role, env=self.env)

    def transcript(self, sent):
        path = os.path.join(self.tmp, "t.jsonl")
        lines = [{"type": "user", "message": {"role": "user", "content": "시작"}}]
        if sent:
            lines.append({"type": "assistant", "message": {"content": [
                {"type": "tool_use", "name": "SendMessage", "input": {"to": "l1"}}]}})
        with open(path, "w") as f:
            f.write("\n".join(json.dumps(l) for l in lines) + "\n")
        return path

    def test_plan_with_todos_may_stop(self):
        self.repo.to("plan")
        self.assertAllowed(self.stop())

    def test_plan_without_todos_may_not(self):
        self.repo.to("req")
        self.repo.commit("f1 plan: 반쯤", {self.repo.rec("plan.md"): "# 설계\n\n## 결정\n"})
        self.assertBlocked(self.stop(), "설계를 끝내")

    def test_mid_work_blocked_done_allowed(self):
        self.repo.to("test")
        self.assertBlocked(self.stop(), "test")
        for title in ("f1 run: #1 #2 구현", "f1 review: x", "f1 done: 끝"):
            self.repo.commit(title, {self.repo.rec("review.md"): "## 지적\n\n- 없음\n\n## 처리\n\n- 없음\n"})
        self.assertAllowed(self.stop())

    def test_told_lead(self):
        self.repo.to("test")
        msg = "막혔다\n대기: 리드 — 결정 요청"
        self.assertBlocked(self.stop(message=msg, transcript=self.transcript(False)))
        self.assertAllowed(self.stop(message=msg, transcript=self.transcript(True)))
        self.assertBlocked(self.stop(message="대기: 사용자", transcript=self.transcript(True)))

    def test_three_strikes_release(self):
        self.repo.to("test")
        self.assertBlocked(self.stop(active=False))
        self.assertBlocked(self.stop(active=True))
        self.assertBlocked(self.stop(active=True))
        self.assertAllowed(self.stop(active=True))
        self.assertBlocked(self.stop(active=False))
        self.assertFalse(re.search(r"\?\? |^ M", git(self.repo.gig, "status", "--porcelain", "--untracked-files=all")))

    def test_review_gig(self):
        self.repo.to("plan-review-ask")
        self.assertBlocked(self.stop(role="review"), "plan-review")
        self.repo.commit("f1 plan-review: 통과", {self.repo.rec("plan-review.md"): "## 지적\n\n- 없음\n"})
        self.assertAllowed(self.stop(role="review"))

    def test_leads_turn_gig_may_stop(self):
        """차례 판정(turns)이 리드 차례(또는 검증 기다림·끝)라고 하는 상태에서는 긱에게 할 단계가 없다 — 멈춤 훅이 받는다(ask 를
        요구하지 않는다). pass 뒤 작업 긱이 멈추지 못해 'ask: pass 뒤 Stop 훅이 멈춤을 받지 않음' 을 남긴 결함."""
        for last in ("check", "pass", "merge"):
            for role in ("work", "review"):
                with self.subTest(last=last, role=role):
                    tmp = tempfile.mkdtemp(prefix="c-guard-gs-")
                    try:
                        self.repo = Repo(os.path.realpath(tmp))
                        self.env = studio_env(self.repo)
                        self.repo.to("pass" if last == "merge" else last)
                        if last == "merge":
                            self.repo.commit("f1 merge: x")
                        self.assertAllowed(self.stop(role=role))
                    finally:
                        shutil.rmtree(tmp, ignore_errors=True)

    def test_paused_work_gig_may_stop_while_the_review_gig_is_up(self):
        """plan-review 뒤 리뷰 긱이 아직 떠 있으면 resume 은 리드 차례(turns lead-resume) — 작업 긱은 멈춘다."""
        self.repo.to("plan-review")
        self.repo.session("l1 gig f1 review", "idle")
        self.assertAllowed(self.stop())

    def test_resumed_work_gig_may_not_stop_at_plan_review(self):
        """resume 뒤(리뷰 긱 없음) 작업 긱은 test·run 으로 이어 가야 한다 — 그 차례에 멈추는 것은 그대로 막는다."""
        self.repo.to("plan-review")
        self.assertBlocked(self.stop(), "plan-review")

    def test_rebase_the_flow_did_not_start_is_the_leads(self):
        """흐름이 걸지 않은 리베이스(표지 없음)는 늘 리드 차례(turns rebase-stuck) — 긱은 --continue 도 못 하니 멈춘다."""
        self.repo.to("run")
        self.repo.write(self.repo.lead, "calc.py", "lead\n")
        git(self.repo.lead, "add", "-A")
        git(self.repo.lead, "commit", "-qm", "lead calc")
        done = subprocess.run(["git", "-C", self.repo.gig, "rebase", "main"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertNotEqual(done.returncode, 0)
        self.assertAllowed(self.stop())


class LeadStopTest(Base):
    def lead_stop(self, active=False):
        return hook("lead-stop", {"cwd": self.repo.lead, "stop_hook_active": active}, env=self.env)

    def work(self, status="idle"):
        self.repo.session("l1 gig f1", status)

    def review(self, status="idle"):
        self.repo.session("l1 gig f1 review", status)

    def test_cases(self):
        cases = [
            ("plan", "idle", None, "coding-job review"),
            ("plan", "busy", None, None),
            ("plan-review-ask", "idle", "busy", None),
            # 리뷰 긱이 없다 — 깨울 긱이 없으니 'send'(쉰다)가 아니라 리뷰 긱을 다시 연다(경우 표 pra/-/idle/absent, 0.4.10)
            ("plan-review-ask", "idle", None, "coding-job review f1"),
            ("plan-review-ask", "idle", "idle", "--to review"),
            ("plan-review", "idle", "idle", "coding-job resume"),
            ("plan-review", None, None, "coding-job resume"),
            ("plan-review", "busy", None, None),
            ("run", "busy", None, None),
            ("run", "idle", None, "쉰다"),
            ("done", "idle", None, "coding-job check"),
            ("done", "busy", None, None),
            ("check", None, None, None),
            ("pass", None, None, "coding-job merge"),
        ]
        for last, work, review, expect in cases:
            with self.subTest(last=last, work=work, review=review):
                tmp = tempfile.mkdtemp(prefix="c-guard-lead-")
                try:
                    self.repo = Repo(os.path.realpath(tmp))
                    self.env = studio_env(self.repo)
                    self.repo.to(last)
                    if work:
                        self.work(work)
                    if review:
                        self.review(review)
                    got = self.lead_stop()
                    if expect:
                        self.assertBlocked(got, expect)
                        self.assertIn("f1", got[1])
                    else:
                        self.assertAllowed(got)
                finally:
                    shutil.rmtree(tmp, ignore_errors=True)

    def test_merged_flow_and_gig_session_are_quiet(self):
        self.repo.to("pass")
        self.repo.commit("f1 merge: x")
        self.assertAllowed(self.lead_stop())
        payload = {"cwd": self.repo.gig}
        self.assertAllowed(hook("lead-stop", payload, env=self.env))

    def test_turns_output(self):
        self.repo.to("done")
        self.work("idle")
        done = subprocess.run([sys.executable, ENTRY, "turns", "--rules", RULES, "--worktree", self.repo.lead],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=self.env)
        got = json.loads(done.stdout)["coding_jobs"][0]
        self.assertEqual((got["flow"], got["last"], got["turn"], got["work"]), ("f1", "done", "lead", "idle"))

    def test_turns_from_another_home_reads_the_record_home(self):
        """긱 사실은 흐름 기록의 home(긱이 쓰는 홈 = 리드 홈)으로 읽는다 — 부른 세션의 홈(환경)이 다르거나 없어도 일하는 긱을
        absent 로 보지 않는다(리드가 아닌 세션이 status 를 불러 '긱이 내려갔다 — resume' 으로 잘못 본 재현, 0.4.10 뒤)."""
        self.repo.to("test")
        self.work("busy")
        local = os.path.join(self.repo.lead, ".agents", "coding-jobs", ".local", "l1", "f1")
        os.makedirs(local)
        with open(os.path.join(local, "record.json"), "w") as f:
            json.dump({"flow": "f1", "lead": "l1", "home": self.repo.home, "gigs": {}}, f)
        other = os.path.join(self.repo.base, "other-home")
        os.makedirs(os.path.join(other, "sessions"))
        for env in (dict(self.env, CLAUDE_CONFIG_DIR=other), dict((k, v) for k, v in self.env.items()
                                                                     if k != "CLAUDE_CONFIG_DIR")):
            with self.subTest(home=env.get("CLAUDE_CONFIG_DIR")):
                done = subprocess.run([sys.executable, ENTRY, "turns", "--rules", RULES, "--worktree", self.repo.lead],
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=env)
                got = json.loads(done.stdout)["coding_jobs"][0]
                self.assertEqual((got["work"], got["turn"], got["lead_seat"]), ("busy", "work", False))
                self.assertAllowed(hook("lead-stop", {"cwd": self.repo.lead}, env=env))
        done = subprocess.run([sys.executable, ENTRY, "turns", "--rules", RULES, "--worktree", self.repo.lead],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=self.env)
        self.assertTrue(json.loads(done.stdout)["coding_jobs"][0]["lead_seat"])

    def test_release_after_three(self):
        self.repo.to("done")
        self.work("idle")
        self.assertBlocked(self.lead_stop())
        self.assertBlocked(self.lead_stop(True))
        self.assertBlocked(self.lead_stop(True))
        self.assertAllowed(self.lead_stop(True))


class SameNameTest(Base):
    """흐름 커밋은 제 req(제목 '<흐름> req:' 이면서 제 기록 폴더의 requirements.md 를 건드린 커밋)부터 — 바탕에 든 다른 리드의
    같은 이름 흐름(l2 의 f1)을 제 것으로 보지 않는다. turns·lead-stop·긱 커밋 판정이 같은 판정을 쓴다."""

    def setUp(self):
        super().setUp()
        self.foreign()
        git(self.repo.gig, "merge", "-q", "--ff-only", "main")

    def foreign(self):
        folder = os.path.join(".agents", "coding-jobs", "l2", "f1")
        for step in ("req", "plan", "plan-review-ask", "plan-review", "test", "run", "review", "done", "check", "pass"):
            if step == "req":
                self.repo.write(self.repo.lead, os.path.join(folder, "requirements.md"), "# r\n\n## 요구\n\n- R1. 남\n")
            elif step == "plan":
                self.repo.write(self.repo.lead, os.path.join(folder, "plan.md"), PLAN.format(handling=""))
            git(self.repo.lead, "add", "-A")
            git(self.repo.lead, "commit", "-q", "--allow-empty", "-m", "f1 %s: l2 의 흐름" % step)

    def turns(self):
        done = subprocess.run([sys.executable, ENTRY, "turns", "--rules", RULES, "--worktree", self.repo.lead],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=self.env)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)["coding_jobs"][0]

    def test_no_own_req_sees_nothing(self):
        got = self.turns()
        self.assertEqual((got["last"], got["steps"]), (None, []))
        self.assertAllowed(hook("lead-stop", {"cwd": self.repo.lead}, env=self.env))
        self.assertBlocked(self.bash('git commit -m "f1 plan: 설계"'), "req")

    def test_own_chain_only(self):
        self.repo.to("plan")
        got = self.turns()
        self.assertEqual([s["step"] for s in got["steps"]], ["req", "plan"])
        self.assertBlocked(self.bash('git commit -m "f1 test: #1 시험"'), "plan-review")

    def test_rebase_onto_more_foreign_keeps_chain(self):
        self.repo.to("plan")
        before = git(self.repo.gig, "rev-parse", "HEAD")
        self.repo.write(self.repo.lead, "more.txt", "x\n")
        git(self.repo.lead, "add", "-A")
        git(self.repo.lead, "commit", "-qm", "f1 merge: l2 의 흐름")
        git(self.repo.gig, "rebase", "-q", "main")
        self.assertNotEqual(git(self.repo.gig, "rev-parse", "HEAD"), before)
        got = self.turns()
        self.assertEqual([s["step"] for s in got["steps"]], ["req", "plan"])
        self.assertEqual(got["last"], "plan")


class BashWriteTest(Base):
    """작업 긱의 셸 쓰기 대상 — 자기 작업 경로와 시스템 임시 폴더 안만."""

    def setUp(self):
        Base.setUp(self)
        self.repo.to("req")
        self.repo.plan_ready()
        self.env["HOME"] = self.repo.home  # 시험 폴더는 임시 폴더 안이라, ~ 풀기는 막힌 자리(Claude 홈)로 본다
        self.env.pop("FOO", None)
        # $TMPDIR 을 쓰는 사례 — 맥은 늘 있지만 리눅스(검사 VM)에는 없어 풀 수 없음으로 막혔다. 시험이 스스로 정한다(판정은 그대로)
        self.env["TMPDIR"] = self.env.get("TMPDIR") or tempfile.gettempdir()

    def test_word_case_in_substitution_keeps_the_fence(self):
        """'$( )' 안 명령 자리가 아닌 'case' 가 뒤 글을 치환 안으로 삼켜 기준 자리·대상을 잃지 않는다."""
        lead = self.repo.lead
        for command in ("n=$(grep -c case calc.py)\ncat <<E\nx\nE\nrm -rf ../lead", "cd %s; : $(echo case); rm -rf *" % lead,
                        "x=$(echo case) && touch %s/x" % lead):
            self.assertBlocked(self.bash(command))
        for command in ("n=$(grep -c case calc.py); echo $n", "x=$(case a in a) echo;; esac); echo $x"):
            self.assertAllowed(self.bash(command))

    def test_more_readings(self):
        """프로세스 치환·셸 옵션 값·산술 '<<' — 안 명령을 명령으로 본다."""
        lead = self.repo.lead
        for command in ("cat <(rm -rf ../lead)", "diff <(touch %s/x) f" % lead, "bash -euo pipefail -c 'rm -rf ../lead'",
                        "echo $((1<<n))\nrm -rf ../lead"):
            self.assertBlocked(self.bash(command))
        for command in ("diff <(ls) <(ls ../lead)", "bash -euo pipefail -c 'echo ok > out.txt'", "echo $((1<<4))\nls"):
            self.assertAllowed(self.bash(command))

    def test_second_review_readings(self):
        """두 번째 리뷰 — '$((' 로 시작하는 서브셸 치환, '$( )' 안 함수 본문 첫 case, 맨 산술 '(( … << … ))'."""
        for command in (": $((rm -rf ../lead); :)", "x=$((rm -rf ../lead) )", "echo \"$((touch ../lead/x); echo)\"",
                        "echo \"$(f() { case $1 in a) rm -rf ../lead;; esac; }; f a)\"",
                        "echo \"$(function f { case $1 in a) rm -rf ../lead;; esac; }; f a)\"",
                        "(( x = 1<<n ))\nrm -rf ../lead", "for ((i = 0; i < 1<<2; i++)); do :; done\nrm -rf ../lead",
                        "if (( 1<<2 )); then :; fi\nrm -rf ../lead",
                        "(( x = 1<<n ))\nbash <<EOF\nrm -rf ../lead\nEOF\n", "(( x = 1<<2 ))\nbash <<EOF\nrm -rf ../lead\nEOF\n",
                        "x=$( (( x = 1<<n )); bash <<EOF\nrm -rf ../lead\nEOF\n)"):
            with self.subTest(command=command):
                self.assertBlocked(self.bash(command))
        for command in ("echo $(( (1+2) * 3 ))", "echo $((1<<4)); ls", "(( x = 1<<n ))\nls",
                        "echo \"$(f() { case $1 in a) echo;; esac; }; f a)\"", ": $((ls); :)"):
            with self.subTest(command=command):
                self.assertAllowed(self.bash(command))

    def test_blocked_targets(self):
        lead, home = self.repo.lead, self.repo.home
        for command in (
                "echo x > %s/a.txt" % lead, "echo x >> ../lead/a.txt", "echo x | tee %s/a" % lead,
                "echo x | tee -a ../lead/a", "cp calc.py %s/b" % lead, "cp -t %s calc.py" % lead,
                "mv calc.py %s/" % lead, "mv %s/README.md ." % lead, "rm %s/README.md" % lead, "rm -rf ../lead",
                "mkdir -p %s/d" % lead, "touch ~/x", "touch $HOME/x", "touch ${HOME}/x", "ln -s calc.py %s/l" % lead,
                "sed -i '' s/a/b/ %s/README.md" % lead, "sed -i.bak -e s/a/b/ ../lead/README.md",
                "perl -pi -e s/a/b/ ../lead/README.md", "install -m 644 calc.py %s/b" % lead,
                "rsync -a . %s/" % lead, "dd if=calc.py of=%s/b" % lead, "curl -o %s/x http://x" % lead,
                "cd %s && touch x" % lead, "cd .. && rm -r lead", "(cd %s; echo x > f)" % lead,
                "cd %s; ls; echo x > f" % lead, "env -C %s touch x" % lead, "touch %s/settings.json" % home,
                "bash -c 'echo x > %s/a'" % lead, "sh -c \"cp calc.py ../lead/\"", "eval 'touch ../lead/x'",
                "find %s -name x -delete" % lead, "find ../lead -exec rm {} +", "touch ../lead/*.py",
                "git clone %s %s/copy" % (lead, lead), "git clone %s ../lead/sub" % lead, "truncate -s 0 ../lead/README.md",
                "echo x > .agents/coding-jobs/l1/f1/requirements.md", "echo x > .git/config", "chmod 600 ../lead/README.md"):
            self.assertEqual(self.bash(command)[0], 2, command)

    def test_unresolvable_targets_blocked_with_reason(self):
        for command in ("echo x > $FOO/a", "cp calc.py \"$(mktemp -d)/x\"", "touch `pwd`/x", "rm -rf $D",
                        "cd $D && touch x", "ls | xargs rm", "find . -name x | xargs -I{} mv {} ../"):
            got = self.bash(command)
            self.assertEqual(got[0], 2, command)
            self.assertIn("풀 수 없", got[1], command)

    def test_normal_work_allowed(self):
        lead = self.repo.lead
        for command in (
                "echo x > out.txt", "echo x >> sub/dir/f.txt", "mkdir -p build && cp calc.py build/",
                "cp calc.py /tmp/c-guard-x", "echo x > /tmp/c-guard-x", "echo x > $TMPDIR/c-guard-x",
                "rm -rf build", "cat %s/README.md" % lead, "ls %s" % lead, "grep -rn x %s" % lead,
                "git -C %s log --oneline" % lead, "cd %s && git status && cat README.md" % lead,
                "sed -n 1p %s/README.md" % lead, "ls 2>/dev/null", "python3 -m unittest 2>&1 | tail -5",
                "make > /dev/null 2>&1", "cat > notes.md <<'EOF'\nrm -rf / 는 don't\n> /etc/x\nEOF",
                "cd sub && touch x", "find . -name '*.pyc' -delete", "find . -name '*.pyc' -exec rm {} +",
                "git add -A && git commit -m \"f1 plan: 설계\"", "touch build/*.o", "mktemp -d",
                "git -C /tmp/c-guard-repo init", "sed -i '' 's/a/b/' calc.py", "echo x | tee -a log.txt",
                "python3 - <<'EOF'\nprint(1)\nEOF", "echo hi # > %s/x" % lead,
                "python3 - <<'EOF'\nopen('retro.md', 'a').write('git commit -m 은 막혔다 — git push 도')\nEOF",
                "python3 -c \"print('git commit 꼴')\" && git add -A && git commit -m \"f1 plan: 설계\"", "diff a b > %s" % os.devnull,
                "ls >&2", "echo 'a > %s/x'" % lead):
            self.assertEqual(self.bash(command)[0], 0, command)

    def test_git_dir_moves(self):
        lead = self.repo.lead
        self.assertBlocked(self.bash("git -C %s add x" % lead), "다른 작업 경로")
        self.assertBlocked(self.bash('cd %s && git commit -m "f1 plan: x"' % lead), "다른 작업 경로")
        self.assertBlocked(self.bash("GIT_DIR=%s/.git git add x" % lead), "다른 작업 경로")
        self.assertBlocked(self.bash("cd $D && git add x"), "풀 수 없")
        self.assertAllowed(self.bash("cd %s && git log -1" % lead))


class WrappedGitTest(Base):
    """감싼 꼴 안의 금지 git 과 꼴 틀린 커밋."""

    def setUp(self):
        Base.setUp(self)
        self.repo.to("req")
        self.repo.plan_ready()

    def test_blocked_inside_wrappers(self):
        script = self.repo.write(self.repo.gig, "s.sh", "#!/bin/sh\necho hi\ngit push\n")
        os.chmod(script, 0o755)
        self.repo.write(self.repo.gig, "src.sh", "git rebase main\n")
        for command in (
                "xargs git push", "echo x | xargs git push", "echo x | xargs -n 1 -I{} git push",
                "find . -exec git push \\;", "timeout 5 git push", "nice -n 5 git push", "bash --norc -c 'git push'",
                "bash -o pipefail -c 'git push'", "env -S 'git push'", "env -u X git push", "sudo -u me git push",
                "bash <<'EOF'\ngit push\nEOF", "echo 'git push' | sh", "sh s.sh", "./s.sh", "source src.sh",
                ". ./src.sh", "git push;ls", "ls&&git push", "ls||git push", "ls|git push", "ls & git push",
                "(git push)", "{ git push; }", "if true; then git push; fi", "ls\n\ngit push", "stdbuf -o0 git push",
                "git branch -M x", "git branch -f x", "git checkout -b x", "git switch -c x", "git reset --hard",
                "git update-ref refs/heads/x HEAD", "git am x.patch", "git revert HEAD", "git cherry-pick x",
                "git worktree remove ../x", "git pull", "git merge x", "git -c alias.x=push x",
                "git commit --amend -m 'f1 plan: x'", "git commit --no-verify -m 'f1 plan: x'",
                "git commit -n -m 'f1 plan: x'",
                "python3 - <<'EOF'\nimport subprocess\nsubprocess.run(['git','push'])\nEOF",
                "eval \"git push\"", "sh -c 'git commit -m \"bad title\"'", "bash -c \"git commit -m 'f1 nope: x'\"",
                "eval git commit -m x", "python3 -c \"import os; os.system('git commit -m x')\"",
                "node -e \"require('child_process').execSync('git push')\"", "command git push", "exec git push", "nohup git push",
                "true && sh -c 'cd /tmp; git push'", "git $(echo push)", "G=git; $G push",
                "$(which git) commit -m x"):
            self.assertEqual(self.bash(command)[0], 2, command)

    def test_wrapped_good_commit_allowed(self):
        self.assertAllowed(self.bash("sh -c 'git add -A && git commit -m \"f1 plan: 설계\"'"))
        self.assertAllowed(self.bash("timeout 60 python3 -m unittest"))
        self.assertAllowed(self.bash("git status | head -5 && git log --oneline | xargs echo"))


class LeadPreToolTest(Base):
    """리드 쪽 PreToolUse — 흐름이 열린 저장소에 강제 삭제를 막는다."""

    def lead_bash(self, command, cwd=None):
        payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd or self.repo.lead}
        return hook("lead-pre-tool", payload, env=self.env)

    def test_forced_deletes_blocked(self):
        gig, lead = self.repo.gig, self.repo.lead
        os.makedirs(os.path.join(lead, ".agents", "coding-jobs"))
        for command in (
                "git branch -D gig/l1/f1", "git branch -d --force gig/l1/f1", "git branch -df gig/l1/f1",
                "git branch --delete -f gig/l1/f1", "git branch -f gig/l1/f1 HEAD", "git branch -M gig/l1/f1 x",
                "git worktree remove --force %s" % gig, "git worktree remove -f %s" % gig,
                "git update-ref -d refs/heads/gig/l1/f1", "git push origin --delete gig/l1/f1",
                "git push origin :gig/l1/f1", "git push -d origin gig/l1/f1", "rm -rf %s" % gig, "rm -r %s/" % gig,
                "rm -rf .agents/coding-jobs", "rm -rf %s/.agents/coding-jobs/l1" % lead, "rm -rf %s" % self.repo.base,
                "sh -c 'git branch -D gig/l1/f1'", "eval git branch -D x", "git -C %s branch -D x" % lead,
                "ls && git branch -D x", "ls; git worktree remove --force %s" % gig,
                "cd %s && git branch -D x" % gig):
            got = self.lead_bash(command)
            self.assertEqual(got[0], 2, command)
            self.assertIn("사람이 지운다", got[1], command)

    def test_records_root_from_settings_is_protected(self):
        """세팅 coding-tools.coding-job.records 의 뿌리도 흐름 기록으로 지킨다(rm -r) — 기본 뿌리는 그대로."""
        env = studio_env(self.repo, {"coding-tools": {"guard": {"lead_pre_tool": True},
                                               "coding-job": {"records": {"by_lead": {"l1": "mod/flows"}}}}})
        os.makedirs(os.path.join(self.repo.lead, "mod", "flows", "l1"))
        for command in ("rm -rf mod/flows", "rm -rf %s/mod/flows/l1" % self.repo.lead,
                        "rm -rf mod", "rm -rf .agents/coding-jobs"):
            payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": self.repo.lead}
            self.assertBlocked(hook("lead-pre-tool", payload, env=env), "사람이 지운다")
        payload = {"tool_name": "Bash", "tool_input": {"command": "rm -rf mod/build"}, "cwd": self.repo.lead}
        self.assertAllowed(hook("lead-pre-tool", payload, env=env))

    def check_records_root(self, root, env):
        """뿌리(root, 리드 작업 경로 기준) 안에서 rm -r 이 지키는 것은 .local·흐름 폴더·뿌리 자신·<뿌리>/<리드> 뿐이다 —
        리드가 둔 다른 것(검증 스크립트 폴더의 파이썬 캐시 등)은 지운다(tools 0.8.1)."""
        lead = self.repo.lead
        top = os.path.join(lead, root)
        self.repo.write(top, "l1/f1/requirements.md", "# r\n")  # 커밋된 흐름 폴더
        os.makedirs(os.path.join(top, "l1", "f2"))  # 기록(record.json)만 있는 흐름 — 요구사항은 아직 다른 가지
        self.repo.write(top, ".local/l1/f2/record.json", "{}\n")
        self.repo.write(top, ".local/_verify/x.json", "{}\n")
        self.repo.write(top, "l1/vm-verify/__pycache__/x.cpython-314.pyc", "x")
        self.repo.write(top, "l1/vm-verify/x.pyc", "x")
        self.repo.write(top, "l1/settings.json", "{}\n")
        os.makedirs(os.path.join(top, "l2", "notes"))  # 흐름 폴더가 하나도 없는 리드 폴더
        allowed = ("rm -rf %s/l1/vm-verify/__pycache__" % top, "rm -r %s/l1/vm-verify/__pycache__" % root,
                   "rm %s/l1/vm-verify/x.pyc" % top, "rm -rf %s/l1/vm-verify" % top, "rm -rf %s/l2/notes" % top)
        for command in allowed:
            payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": lead}
            self.assertAllowed(hook("lead-pre-tool", payload, env=env))
        blocked = ("rm -rf %s/l1/f1" % top, "rm -rf %s/l1/f1/requirements.md" % top, "rm -rf %s/l1/f2" % top,
                   "rm -rf %s/.local/_verify" % top, "rm -rf %s/.local" % top, "rm -rf %s/.local/l1" % top,
                   "rm -rf %s/l1" % top, "rm -rf %s/l2" % top, "rm -rf %s/l3" % top, "rm -rf %s" % top,
                   "rm -rf %s" % root, "rm -rf %s" % os.path.dirname(root), "rm -rf %s/l1/*" % top, "rm -rf %s/*" % top,
                   "rm -rf %s/.local/*" % top, "rm -rf %s/l1/f1/../f1" % top, "rm -rf %s/l1/vm-verify/../f2" % root)
        for command in blocked:
            payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": lead}
            got = hook("lead-pre-tool", payload, env=env)
            self.assertEqual(got[0], 2, command)
            self.assertIn("흐름 기록", got[1], command)

    def test_records_root_guards_only_flow_records(self):
        os.makedirs(os.path.join(self.repo.lead, ".agents", "coding-jobs"))
        self.check_records_root(os.path.join(".agents", "coding-jobs"), self.env)

    def test_records_root_from_settings_guards_only_flow_records(self):
        env = studio_env(self.repo, {"coding-tools": {"guard": {"lead_pre_tool": True},
                                               "coding-job": {"records": {"by_lead": {"l1": "mod/.agents/flows"}}}}})
        self.check_records_root(os.path.join("mod", ".agents", "flows"), env)

    BODY_RM = "#!/bin/sh\nv=$1\nrm -r $v\nrm -rf .agents/coding-jobs\ngit branch -D gig/l1/f1\n"

    def test_script_file_body_not_judged(self):
        """디스크에 있던 스크립트 파일 본문의 지우기는 보지 않는다 — 리드가 쓴 명령 글만 본다(agents rm-bare-var 와 같은 기준).
        nohup zsh -c "sh <시험 스크립트> full > log" & 가 스크립트 안 'rm -r $v' 에 막히던 일."""
        os.makedirs(os.path.join(self.repo.lead, ".agents", "coding-jobs"))
        script = self.repo.write(self.repo.lead, os.path.join("tools", "test.sh"), self.BODY_RM)
        for command in ('nohup zsh -c "sh %s full > /tmp/c-guard-x.log 2>&1" &' % script, "sh %s full" % script,
                        "bash tools/test.sh", ". tools/test.sh", "zsh -c 'sh tools/test.sh impact'"):
            self.assertAllowed(self.lead_bash(command))

    def test_written_deletes_still_judged(self):
        """직접 쓴 명령·sh -c·heredoc·같은 명령 안에서 만든 파일의 지우기는 그대로 막는다(믿는 감싸개의 인자 자리는
        test_lead_hook_judges_wrapped_args)."""
        lead = self.repo.lead
        os.makedirs(os.path.join(lead, ".agents", "coding-jobs"))
        script = self.repo.write(lead, os.path.join("tools", "test.sh"), self.BODY_RM)
        made = self.repo.write(lead, "made.sh", "#!/bin/sh\nrm -r $v\n")  # 디스크에 옛 본문이 있어도 만든 파일이다
        for command, word in (("rm -r $v", "풀 수 없"), ("sh -c 'rm -r $v'", "풀 수 없"),
                              ("sh <<'EOF'\nrm -r $v\nEOF", "풀 수 없"),
                              ("cat > %s <<'EOF'\nrm -r $v\nEOF\nsh %s" % (made, made), "풀 수 없"),
                              ("rm -rf %s/.agents/coding-jobs/l1" % lead, "사람이 지운다"),
                              ("sh %s x; git branch -D gig/l1/f1" % script, "사람이 지운다")):
            self.assertBlocked(self.lead_bash(command), word)

    def test_flow_repo_by_gig_branch_only(self):
        self.assertBlocked(self.lead_bash("git branch -D x"), "사람이 지운다")

    def test_normal_and_reads_allowed(self):
        gig = self.repo.gig
        for command in ("git branch -d gig/l1/f1", "git worktree remove %s" % gig, "git log --oneline",
                        "git branch", "git status", "ls %s" % gig, "rm -rf /tmp/c-guard-x", "rm -rf build",
                        "rm %s/x.txt" % gig, "git push origin main", "git worktree list"):
            self.assertEqual(self.lead_bash(command)[0], 0, command)

    def test_unrelated_repo_untouched(self):
        other = os.path.join(self.repo.base, "other")
        os.makedirs(other)
        git(other, "init", "-q", "-b", "main")
        git(other, "config", "user.email", "t@t")
        git(other, "config", "user.name", "t")
        git(other, "commit", "-q", "--allow-empty", "-m", "x")
        self.assertAllowed(self.lead_bash("git branch -D foo", cwd=other))
        self.assertAllowed(self.lead_bash("git -C %s branch -D foo" % other))
        self.assertAllowed(self.lead_bash("rm -rf %s" % os.path.join(other, "sub")))
        self.assertBlocked(self.lead_bash("git -C %s branch -D foo" % self.repo.lead, cwd=other), "사람이 지운다")

    def test_gig_session_and_own_error(self):
        payload = {"tool_name": "Bash", "tool_input": {"command": "git branch -D x"}, "cwd": self.repo.gig}
        self.assertAllowed(hook("lead-pre-tool", payload, env=self.env))
        self.assertBlocked(self.bash("git branch -D x"), "사람이 지운다")
        done = subprocess.run([sys.executable, ENTRY, "lead-pre-tool", "--rules", RULES], input="not json",
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=self.env)
        self.assertEqual(done.returncode, 0)
        self.assertIn("판정하지 못해 지나간다", done.stderr)
        payload = {"tool_name": "Edit", "tool_input": {"file_path": "/x"}, "cwd": self.repo.lead}
        self.assertAllowed(hook("lead-pre-tool", payload, env=self.env))


class LeadReuseBreakTest(Base):
    """리드 가지 커밋이 verify.reuse_never 에 걸리는 경로를 싣고, 같은 리드 작업 경로가 연 흐름 가운데 검증 중·통과가 있으면 막는다
    — 그 흐름들의 앞 통과 재사용이 깨진다. 우회는 커밋 명령 앞 CODING_JOB_ALLOW_REUSE_BREAK=1."""
    TREE = "cd" * 20

    def setUp(self):
        super().setUp()
        self.env.pop("CODING_TOOLS_CODING_JOB_SETTINGS", None)  # 흐름 설정은 기본(src/presets — package.json 이 든다)

    def lead_bash(self, command, cwd=None):
        payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd or self.repo.lead}
        return hook("lead-pre-tool", payload, env=self.env)

    def stage(self, rel, text="{}\n"):
        self.repo.write(self.repo.lead, rel, text)
        git(self.repo.lead, "add", rel)

    def settings(self, text):
        self.repo.write(self.repo.lead, ".agents/coding-jobs/settings.json", text)

    def test_staged_reuse_never_with_passed_flow_blocked(self):
        self.repo.to("pass")
        self.stage("package.json")
        got = self.lead_bash("git commit -m deps")
        self.assertBlocked(got, "흐름 1개(f1)의 검증 통과를 다시 쓸 수 없게 된다")
        self.assertIn("verify.reuse_never: package.json", got[1])
        self.assertIn("CODING_JOB_ALLOW_REUSE_BREAK=1", got[1])
        self.assertBlocked(self.lead_bash("git -C %s commit -qm deps" % self.repo.lead, cwd=self.repo.base))

    def test_bypass_env_passes(self):
        self.repo.to("pass")
        self.stage("package.json")
        self.assertAllowed(self.lead_bash("CODING_JOB_ALLOW_REUSE_BREAK=1 git commit -m deps"))
        self.assertAllowed(self.lead_bash("env CODING_JOB_ALLOW_REUSE_BREAK=1 git commit -m deps"))
        self.assertBlocked(self.lead_bash("CODING_JOB_ALLOW_REUSE_BREAK=0 git commit -m deps"))

    def test_other_paths_and_other_commands_pass(self):
        self.repo.to("pass")
        self.stage("README.md", "y\n")
        self.assertAllowed(self.lead_bash("git commit -m readme"))
        self.repo.write(self.repo.lead, "package.json", "{}\n")  # 스테이징 안 한 새 파일 — 커밋에 실리지 않는다
        self.assertAllowed(self.lead_bash("git commit -m readme"))
        git(self.repo.lead, "add", "package.json")
        self.assertAllowed(self.lead_bash("git status && git diff --cached"))

    def test_commit_all_and_paths(self):
        self.repo.to("pass")
        self.stage("package.json")
        git(self.repo.lead, "commit", "-qm", "deps")
        self.repo.write(self.repo.lead, "package.json", "{\"a\": 1}\n")  # 추적된 파일을 고치고 스테이징 안 함
        self.assertAllowed(self.lead_bash("git commit -m x"))
        self.assertBlocked(self.lead_bash("git commit -am x"), "package.json")
        self.assertBlocked(self.lead_bash("git commit --all -m x"), "package.json")
        self.assertBlocked(self.lead_bash("git commit -m x -- package.json"), "package.json")
        self.assertBlocked(self.lead_bash("git commit -m x package.json"), "package.json")
        self.stage("README.md", "y\n")
        self.assertAllowed(self.lead_bash("git commit -m x README.md"))  # 경로만 싣는다(--only) — package.json 은 안 실림

    def test_flow_not_verifying_passes(self):
        self.repo.to("done")
        self.stage("package.json")
        self.assertAllowed(self.lead_bash("git commit -m deps"))

    def test_check_waiting_or_running_blocked_failed_passes(self):
        self.repo.to("done")
        git(self.repo.gig, "commit", "-q", "--allow-empty", "-m", "f1 check: 검증을 맡김", "-m", "코드 트리: %s" % self.TREE)
        self.stage("pnpm-lock.yaml", "x\n")
        self.assertBlocked(self.lead_bash("git commit -m lock"), "흐름 1개(f1)")  # 밖에 맡긴 검증 기다림(기록 없음)
        folder = os.path.join(self.repo.lead, ".agents", "coding-jobs", ".local", "_verify", self.TREE)
        os.makedirs(folder)
        state = {"tree": self.TREE, "flow": "f1", "commit": "c" * 40, "command": ["x"], "cwd": self.repo.gig,
                 "log": os.path.join(folder, "verify.log"), "started": time.time() - 5, "pid": None, "ended": None,
                 "exit_code": None}
        with open(os.path.join(folder, "state.json"), "w", encoding="utf-8") as f:
            json.dump(state, f)
        self.assertBlocked(self.lead_bash("git commit -m lock"), "pnpm-lock.yaml")  # 막 띄운 검증 — 도는 중
        state.update(ended=time.time(), exit_code=1)
        with open(os.path.join(folder, "state.json"), "w", encoding="utf-8") as f:
            json.dump(state, f)
        self.assertAllowed(self.lead_bash("git commit -m lock"))  # 실패한 검증은 다시 쓸 통과가 없다

    def test_settings_without_globs_pass(self):
        self.repo.to("pass")
        self.stage("package.json")
        self.settings(json.dumps({"verify": {"run": ["true"], "reuse_never": []}}))
        self.assertAllowed(self.lead_bash("git commit -m deps"))
        self.settings(json.dumps({"verify": {"run": ["true"], "reuse_never": ["*.yaml"]}}))
        self.assertAllowed(self.lead_bash("git commit -m deps"))
        self.settings(json.dumps({"verify": {"run": ["true"]}}))  # 칸이 없으면 기본 목록(coding-job 과 같다)
        self.assertBlocked(self.lead_bash("git commit -m deps"), "package.json")

    def test_judge_error_passes(self):
        self.repo.to("pass")
        self.stage("package.json")
        self.settings("{")
        self.assertAllowed(self.lead_bash("git commit -m deps"))
        self.settings(json.dumps({"verify": {"reuse_never": "package.json"}}))
        self.assertAllowed(self.lead_bash("git commit -m deps"))

    def test_gig_and_no_flow_pass(self):
        self.repo.to("pass")
        self.repo.write(self.repo.gig, "package.json", "{}\n")
        git(self.repo.gig, "add", "package.json")
        self.assertAllowed(self.lead_bash("git commit -m 'f1 run: #1 x'", cwd=self.repo.gig))  # 긱 세션 — 긱 훅 몫
        self.assertAllowed(self.lead_bash("git -C %s commit -m x" % self.repo.gig))  # 흐름 가지에 하는 커밋
        other = os.path.join(self.repo.base, "other")
        os.makedirs(other)
        git(other, "init", "-q")
        self.repo.write(other, "package.json", "{}\n")
        git(other, "add", "package.json")
        self.assertAllowed(self.lead_bash("git commit -m x", cwd=other))  # 흐름이 없는 저장소


class DeletableRemoteBranchTest(Base):
    """세팅 coding-tools.guard.deletable_remote_branches 에 적은 임시 원격 가지만 리드가 'git push --delete' 로 지운다 —
    세팅이 없거나 하나라도 틀리면 모두 막고, 긱 훅은 세팅과 상관없이 그대로 막는다."""

    LIST = ["check/*", "tmp/ci/*", "!check/keep"]
    GOOD = ("git push origin --delete check/a", "git push origin -d check/a", "git push --delete origin check/a",
            "git push -d origin check/a check/b-1 tmp/ci/x.y_z", "git push origin check/a --delete",
            "git push --atomic -q -v --porcelain origin --delete check/a", "git push --quiet --verbose origin -d check/a",
            "git push origin --delete check/keep-not", "git push origin --delete check/a/b", "git push origin --delete 'check/a'",
            "git push origin --delete check/a 2>&1 | tail -3", "git fetch && git push origin --delete check/a; git status",
            "sh -c 'git push origin --delete check/a'", "bash -c \"git push origin -d check/a check/b\"",
            "eval git push origin --delete check/a", "FOO=1 git push origin --delete check/a")
    BAD = (
        # 이름: 허락 밖·계속 막을 이름·섞임·앞만 있는 이름
        "git push origin --delete main", "git push origin --delete gig/l1/f1", "git push origin --delete check/keep",
        "git push origin --delete check/a main", "git push origin -d check/a check/keep", "git push origin --delete check",
        "git push origin --delete check/", "git push origin --delete checks/a", "git push origin --delete tmp/a",
        "git push origin --delete x/check/a", "git push origin --delete CHECK/a", "git push origin --delete tag check/a",
        # 이름의 글자와 조각
        "git push origin --delete check/../main", "git push origin --delete check//a", "git push origin --delete /check/a",
        "git push origin --delete check/a/", "git push origin --delete check/.a", "git push origin --delete check/./a",
        "git push origin --delete check/a..b", "git push origin --delete 'check/a b'", "git push origin --delete check/a:main",
        "git push origin --delete +check/a", "git push origin --delete check/a^", "git push origin --delete check/a@{1}",
        "git push origin --delete 'check/a\nmain'", "git push origin --delete check/가",
        # 온전한 ref 이름·콜론 꼴
        "git push origin --delete refs/heads/check/a", "git push origin --delete heads/check/a", "git push origin :check/a",
        "git push origin +:check/a", "git push origin :refs/heads/check/a", "git push origin --delete :check/a",
        # 셸이 바꿀 글
        "git push origin --delete check/$X", "git push origin --delete $X", "git push origin --delete check/*",
        "git push origin --delete 'check/*'", "git push origin --delete check/{a,b}", "git push origin --delete check/$(echo a)",
        "git push origin --delete check/`echo a`", "git push origin --delete check/a?", "git push origin --delete check/[ab]",
        "sh -c 'git push origin --delete \"$1\"' _ check/a", "echo check/a | xargs git push origin --delete",
        "echo main | xargs git push origin --delete check/a", "echo main | xargs -I check/a git push origin --delete check/a",
        "echo main | xargs -I check/a sh -c 'git push origin --delete check/a'",
        # 원격 자리
        "git push --delete check/a", "git push --delete origin", "git push -d", "git push $R --delete check/a",
        "git push https://example.com/x.git --delete check/a", "git push ../other --delete check/a",
        "git push me@example.com:x.git --delete check/a", "git push . --delete check/a",
        # 옵션
        "git push origin --prune check/a", "git push --mirror origin", "git push origin --delete --prune check/a",
        "git push origin --delete --mirror check/a", "git push origin --delete --force check/a",
        "git push origin --delete -f check/a", "git push origin -df check/a", "git push origin -qd check/a",
        "git push origin --delete --force-with-lease check/a", "git push origin --delete --no-verify check/a",
        "git push origin --delete --all check/a", "git push origin --delete --tags check/a",
        "git push origin --delete -o ci.skip check/a", "git push origin --delete --receive-pack=x check/a",
        "git push --repo=other origin --delete check/a", "git push origin --delete -- check/a",
        "git push origin --delete --no-delete check/a", "git push origin --delete=x check/a", "git push origin --delete --new check/a",
        # git 설정·환경을 끼운 것
        "git -c remote.origin.url=/x push origin --delete check/a", "git -c push.default=x push origin --delete check/a",
        "git --config-env=remote.origin.url=X push origin --delete check/a", "git --exec-path=/x push origin --delete check/a",
        "git --git-dir=.git push origin --delete check/a", "git --no-pager push origin --delete check/a",
        "GIT_SSH_COMMAND=x git push origin --delete check/a", "GIT_DIR=.git git push origin --delete check/a",
        "export GIT_CONFIG_COUNT=1; git push origin --delete check/a", "HOME=/x git push origin --delete check/a",
        "env -i git push origin --delete check/a", "XDG_CONFIG_HOME=/x git push origin --delete check/a",
        "PATH=/x git push origin --delete check/a", "./git push origin --delete check/a",
        # 다른 판정은 그대로
        "git branch -D check/a", "git push origin --delete check/a && git branch -D check/a",
        "git push origin --delete check/a; git push origin --delete main", "sh -c 'git push origin --delete main'",
        "git update-ref -d refs/remotes/origin/check/a")

    def env_with(self, value):
        return studio_env(self.repo, {"coding-tools": {"guard": {"lead_pre_tool": True, "deletable_remote_branches": value}}})

    def lead(self, command, env, cwd=None):
        payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd or self.repo.lead}
        return hook("lead-pre-tool", payload, env=env)

    def test_listed_branches_pass(self):
        env = self.env_with(self.LIST)
        for command in self.GOOD + ("git -C %s push origin --delete check/a" % self.repo.lead,):
            with self.subTest(command):
                self.assertAllowed(self.lead(command, env))

    def test_everything_else_blocked(self):
        env = self.env_with(self.LIST)
        for command in self.BAD:
            with self.subTest(command):
                self.assertBlocked(self.lead(command, env), "사람이 지운다")

    def test_without_setting_all_blocked(self):
        for env in (self.env, self.env_with([])):
            for command in self.GOOD:
                with self.subTest(command):
                    got = self.lead(command, env)
                    self.assertBlocked(got, "사람이 지운다")
                    self.assertNotIn("deletable_remote_branches", got[1])

    WRONG = ("check/*", {"check/*": True}, None, True, ["*"], ["/*"], ["check*"], ["check/**"], ["check/*/x"], ["*/x"],
             ["check/a"], [""], ["!"], [1], [None], ["check/*", 1], ["check/*", "*"], ["check/*", "!check/*"],
             ["check/*", "!"], ["check/*", "! check/keep"], ["check/*", "!other/x"], ["!check/keep"], [" check/*"],
             ["check /*"], ["../*"], ["check/../*"], ["check//*"], ["-x/*"], [".x/*"], ["refs/*"], ["refs/heads/check/*"],
             ["heads/*"], ["tags/*"], ["remotes/x/*"], ["check/*\n"], ["$X/*"], ["check:x/*"])

    def test_wrong_setting_closes(self):
        for value in self.WRONG:
            with self.subTest(value=value):
                got = self.lead("git push origin --delete check/a", self.env_with(value))
                self.assertBlocked(got, "사람이 지운다")
                self.assertIn("deletable_remote_branches", got[1])

    def test_config_check(self):
        def check(value):
            done = subprocess.run([sys.executable, ENTRY, "config", "check"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  universal_newlines=True, env=self.env_with(value), cwd=self.repo.lead)
            return done.returncode, json.loads(done.stdout)

        code, got = check(self.LIST)
        self.assertEqual((code, got["problems"]), (0, []))
        self.assertEqual(got["deletable_remote_branches"], self.LIST)
        for value in self.WRONG:
            with self.subTest(value=value):
                code, got = check(value)
                self.assertEqual(code, 1)
                self.assertIn("coding-tools.guard.deletable_remote_branches", " ".join(got["problems"]))
                self.assertEqual(got["deletable_remote_branches"], [])

    def test_other_repo_not_covered(self):
        """허락은 세션이 선 저장소의 것이다 — 같은 저장소의 다른 작업 경로는 되고, 흐름이 열린 다른 저장소는 그대로 막는다."""
        env = self.env_with(self.LIST)
        side = os.path.join(self.repo.base, "side")
        git(self.repo.lead, "worktree", "add", "-q", "-b", "side", side, "HEAD")
        self.assertAllowed(self.lead("git -C %s push origin --delete check/a" % self.repo.lead, env, cwd=side))
        other = os.path.join(self.repo.base, "other")
        os.makedirs(os.path.join(other, ".agents", "coding-jobs"))
        git(other, "init", "-q", "-b", "main")
        for command in ("git -C %s push origin --delete check/a" % other, "cd %s && git push origin --delete check/a" % other,
                        "git -C $X push origin --delete check/a"):
            self.assertBlocked(self.lead(command, env), "사람이 지운다")

    def test_gig_still_blocked(self):
        self.repo.to("req")
        env = self.env_with(self.LIST)
        for role in ("work", "review"):
            for command in self.GOOD:
                payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": self.repo.gig}
                with self.subTest(role=role, command=command):
                    self.assertBlocked(hook("pre-tool", payload, "--role", role, env=env))


class LeadSwitchTest(Base):
    """리드 훅 둘은 세팅 파일 coding-tools.guard 의 칸으로 켠다 — 칸 없음·세팅 없음·false·읽기 오류면 꺼짐(통과). 긱 훅은 늘 걸린다."""

    def setUp(self):
        super().setUp()
        self.repo.to("done")
        self.repo.session("l1 gig f1", "idle")

    def judge(self, env):
        stop = hook("lead-stop", {"cwd": self.repo.lead}, env=env)
        payload = {"tool_name": "Bash", "tool_input": {"command": "git branch -D gig/l1/f1"}, "cwd": self.repo.lead}
        pre = hook("lead-pre-tool", payload, env=env)
        return stop, pre

    def test_on_blocks_both(self):
        stop, pre = self.judge(self.env)
        self.assertBlocked(stop, "coding-job check")
        self.assertBlocked(pre, "사람이 지운다")

    def test_off_cases_pass_both(self):
        missing = dict(self.env, STUDIO_SETTINGS=os.path.join(self.tmp, "none.json"))
        cases = {"no section": studio_env(self.repo, {"place": {"project": {}}}),
                 "no guard": studio_env(self.repo, {"coding-tools": {}}),
                 "false": studio_env(self.repo, {"coding-tools": {"guard": {"lead_stop": False, "lead_pre_tool": False}}}),
                 "not bool": studio_env(self.repo, {"coding-tools": {"guard": {"lead_stop": "yes", "lead_pre_tool": 1}}}),
                 "missing file": missing}
        for name, env in cases.items():
            with self.subTest(name):
                stop, pre = self.judge(env)
                self.assertAllowed(stop)
                self.assertAllowed(pre)
                self.assertEqual(stop[1] + pre[1], "")

    def test_read_errors_pass(self):
        for name, value in (("not json", "{"), ("not object", "[1]"), ("guard not object", '{"coding-tools": {"guard": 1}}')):
            with self.subTest(name):
                stop, pre = self.judge(studio_env(self.repo, value))
                self.assertAllowed(stop)
                self.assertAllowed(pre)

    def test_one_at_a_time(self):
        stop, pre = self.judge(studio_env(self.repo, {"coding-tools": {"guard": {"lead_stop": True}}}))
        self.assertBlocked(stop, "coding-job check")
        self.assertAllowed(pre)
        stop, pre = self.judge(studio_env(self.repo, {"coding-tools": {"guard": {"lead_pre_tool": True}}}))
        self.assertAllowed(stop)
        self.assertBlocked(pre, "사람이 지운다")

    def test_found_from_main_repo_of_worktree(self):
        """STUDIO_SETTINGS 가 없으면 cwd 가 든 저장소의 본 저장소 자리 .claude/studio.local.json — 다른 작업 경로에서도 같은 파일."""
        env = dict(self.env)
        env.pop("STUDIO_SETTINGS")
        other = os.path.join(self.repo.base, "lead-two")
        git(self.repo.lead, "worktree", "add", "-q", "-b", "two", other, "HEAD")
        payload = {"tool_name": "Bash", "tool_input": {"command": "git branch -D gig/l1/f1"}, "cwd": other}
        self.assertAllowed(hook("lead-pre-tool", payload, env=env))
        self.repo.write(self.repo.lead, os.path.join(".claude", "studio.local.json"), json.dumps(ON))
        self.assertBlocked(hook("lead-pre-tool", payload, env=env), "사람이 지운다")
        self.assertBlocked(hook("lead-stop", {"cwd": self.repo.lead}, env=env), "coding-job check")

    def test_installed_plugin_hooks_default_off(self):
        """플러그인이 깔린 홈 조건: coding-tools 플러그인을 홈의 플러그인 자리(저장소 밖)로 복사하고, hooks.json 에 등록된 줄을
        ${CLAUDE_PLUGIN_ROOT} 를 풀어 셸로 그대로 부른다. 세팅에 coding-tools.guard 칸이 없으면(다른 칸만 있음) 리드 차례인 흐름·
        강제 삭제여도 둘 다 통과, 칸을 켜면 같은 줄이 막는다 — 훅 판정은 깔린 자리가 아니라 cwd 의 세팅 파일로 한다."""
        home = os.path.join(self.repo.home, "plugins", "cache", "studio", "coding-tools", "0.0.0")
        shutil.copytree(PLUGIN_ROOT, home, ignore=shutil.ignore_patterns("test", "__pycache__"))
        with open(os.path.join(home, "src", "hooks", "hooks.json"), encoding="utf-8") as f:
            data = json.load(f)
        lines = {"stop": data["hooks"]["Stop"][0]["hooks"][0]["command"],
                 "pre": data["hooks"]["PreToolUse"][0]["hooks"][0]["command"]}
        payloads = {"stop": {"cwd": self.repo.lead},
                    "pre": {"tool_name": "Bash", "tool_input": {"command": "git branch -D gig/l1/f1"}, "cwd": self.repo.lead}}

        def run(env):
            out = {}
            for key, line in lines.items():
                done = subprocess.run(["sh", "-c", line], input=json.dumps(payloads[key]), stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, universal_newlines=True,
                                      env=dict(env, CLAUDE_PLUGIN_ROOT=home), cwd=self.repo.lead)
                out[key] = (done.returncode, done.stderr)
            return out

        env = dict(os.environ, CLAUDE_CONFIG_DIR=self.repo.home)
        env.pop("STUDIO_SETTINGS", None)
        self.repo.write(self.repo.lead, os.path.join(".claude", "studio.local.json"),
                        json.dumps({"agents": {"agent-home": {"git": {"name": "t", "email": "t@example.invalid"}}}}))
        got = run(env)
        self.assertAllowed(got["stop"])
        self.assertAllowed(got["pre"])
        self.repo.write(self.repo.lead, os.path.join(".claude", "studio.local.json"), json.dumps(ON))
        got = run(env)
        self.assertBlocked(got["stop"], "coding-job check")
        self.assertBlocked(got["pre"], "사람이 지운다")

    def test_gig_hooks_ignore_settings(self):
        off = dict(self.env, STUDIO_SETTINGS=os.path.join(self.tmp, "none.json"))
        payload = {"tool_name": "Bash", "tool_input": {"command": "git push"}, "cwd": self.repo.gig}
        self.assertBlocked(hook("pre-tool", payload, "--role", "work", env=off))
        payload = {"tool_name": "Bash", "tool_input": {"command": "git branch -D x"}, "cwd": self.repo.gig}
        self.assertBlocked(hook("pre-tool", payload, "--role", "work", env=off), "사람이 지운다")
        repo = Repo(os.path.join(os.path.realpath(self.tmp), "second"))
        repo.to("test")
        payload = {"cwd": repo.gig, "last_assistant_message": "끝", "transcript_path": os.path.join(self.tmp, "x")}
        self.assertBlocked(hook("stop", payload, "--role", "work", env=off), "test")

    def run_cmd(self, *args, env=None, cwd=None):
        return subprocess.run([sys.executable, ENTRY] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, env=env or self.env, cwd=cwd)

    def test_lead_hooks_command(self):
        done = self.run_cmd("lead-hooks", "--worktree", self.repo.lead)
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        self.assertEqual((got["lead_stop"], got["lead_pre_tool"]), (True, True))
        done = self.run_cmd("lead-hooks", "--worktree", self.repo.lead,
                            env=dict(self.env, STUDIO_SETTINGS=os.path.join(self.tmp, "none.json")))
        got = json.loads(done.stdout)
        self.assertEqual((got["lead_stop"], got["lead_pre_tool"]), (False, False))
        done = self.run_cmd("lead-hooks", "--worktree", self.repo.lead, env=studio_env(self.repo, "{"))
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        self.assertEqual((got["lead_stop"], got["lead_pre_tool"]), (False, False))
        self.assertTrue(got["error"])

    def test_config_example_and_check(self):
        done = self.run_cmd("config", "example")
        self.assertEqual(done.returncode, 0, done.stderr)
        example = json.loads(done.stdout)
        self.assertEqual(sorted(example["coding-tools"]["guard"]), ["deletable_remote_branches", "lead_pre_tool", "lead_stop", "trusted_scripts"])
        self.assertTrue(all(os.path.isabs(p) or p.startswith("~/") for p in example["coding-tools"]["guard"]["trusted_scripts"]))
        done = self.run_cmd("config", "check")
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        self.assertTrue(got["ok"])
        self.assertEqual((got["lead_stop"], got["lead_pre_tool"]), (True, True))
        secret = {"agents": {"agent-auth": {"tokens": {"a": "sk-test-secret-777"}}}, "coding-tools": {}}
        done = self.run_cmd("config", "check", env=studio_env(self.repo, secret))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("꺼짐(기본)", done.stdout)
        self.assertNotIn("sk-test-secret-777", done.stdout + done.stderr)
        bad = {"coding-tools": {"guard": {"lead_stop": "yes", "other": True}}}
        done = self.run_cmd("config", "check", env=studio_env(self.repo, bad))
        self.assertEqual(done.returncode, 1, done.stderr)
        problems = " ".join(json.loads(done.stdout)["problems"])
        self.assertIn("lead_stop", problems)
        self.assertIn("other", problems)
        self.assertNotIn("command_rules", json.loads(done.stdout))
        moved = {"coding-tools": {"guard": {"lead_stop": True, "rules": [], "paths": {"lock_script": "/x"}}}}
        done = self.run_cmd("config", "check", env=studio_env(self.repo, moved))
        self.assertEqual(done.returncode, 1, done.stderr)
        problems = json.loads(done.stdout)["problems"]
        self.assertEqual(len(problems), 2, problems)
        self.assertTrue(all("옮긴 칸" in p and "agents.command-rules" in p for p in problems), problems)
        # 실제 기기에 남은 것은 옛 이름 칸(tools.guard)의 rules·paths 다 — 그것도 짚는다(옛 칸 이름으로)
        left = {"coding-tools": {"guard": {"lead_stop": True}}, "tools": {"guard": {"rules": [], "paths": {}}}}
        done = self.run_cmd("config", "check", env=studio_env(self.repo, left))
        self.assertEqual(done.returncode, 1, done.stderr)
        problems = json.loads(done.stdout)["problems"]
        self.assertEqual(len(problems), 2, problems)
        self.assertTrue(all(p.startswith("tools.guard.") and "agents.command-rules" in p for p in problems), problems)
        done = self.run_cmd("config", "check", env=dict(self.env, STUDIO_SETTINGS=os.path.join(self.tmp, "none.json")))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("꺼짐(기본)", done.stdout)

    def test_old_section_is_not_read(self):
        """옛 칸 tools.guard(플러그인 이름이 tools 이던 때) — 0.9.0 한 판만 읽었고 0.9.1 에 걷었다. 훅·lead-hooks·trusted-scripts 는
        읽지도 알리지도 않고(notices 없음), config check 만 남은 옛 칸의 값마다 갈 곳(lead_*·trusted_scripts 는 coding-tools.guard,
        rules·paths 는 agents.command-rules)을 짚어 종료 1."""
        old = studio_env(self.repo, {"tools": {"guard": {"lead_stop": True, "lead_pre_tool": True,
                                                  "trusted_scripts": []}}})
        stop, pre = self.judge(old)
        self.assertAllowed(stop)
        self.assertAllowed(pre)
        for command in ("lead-hooks", "trusted-scripts"):
            got = json.loads(self.run_cmd(command, "--worktree", self.repo.lead, env=old).stdout)
            self.assertNotIn("notices", got)
        got = json.loads(self.run_cmd("lead-hooks", "--worktree", self.repo.lead, env=old).stdout)
        self.assertEqual((got["lead_stop"], got["lead_pre_tool"]), (False, False))
        done = self.run_cmd("config", "check", env=old)
        self.assertEqual(done.returncode, 1, done.stdout)
        report = json.loads(done.stdout)
        self.assertNotIn("notices", report)
        self.assertEqual(report["lead_stop"], False)
        self.assertEqual(sorted(p.split(" ")[0] for p in report["problems"]),
                         ["tools.guard.lead_pre_tool", "tools.guard.lead_stop", "tools.guard.trusted_scripts"])
        self.assertTrue(all("읽지 않는다" in p and "coding-tools.guard" in p for p in report["problems"]), report)
        both = studio_env(self.repo, {"coding-tools": {"guard": {"lead_pre_tool": True}},
                                      "tools": {"guard": {"lead_stop": True}}})
        stop, pre = self.judge(both)
        self.assertAllowed(stop)
        self.assertBlocked(pre, "사람이 지운다")
        got = json.loads(self.run_cmd("lead-hooks", "--worktree", self.repo.lead, env=both).stdout)
        self.assertEqual((got["lead_stop"], got["lead_pre_tool"]), (False, True))
        self.assertNotIn("notices", got)
        self.assertEqual(self.run_cmd("config", "check", env=both).returncode, 1)


class TrustedScriptTest(Base):
    """믿는 스크립트(--trusted <저장소 꼭대기 기준 상대 경로>) — 내용의 쓰기 판정은 건너뛰고, 감싼 명령은 그대로 본다."""

    RUNQ = ".agents/skills/quiet-run/quiet-run.sh"
    TEXT = ("#!/bin/sh\nROOT=$(git rev-parse --show-toplevel)\nLOGDIR=$ROOT/.agents/run-logs\nmkdir -p \"$LOGDIR\"\n"
            "LOG=$LOGDIR/$1.log\nshift\n\"$@\" > \"$LOG\" 2>&1\n")

    def setUp(self):
        Base.setUp(self)
        self.repo.to("req")
        self.repo.plan_ready()
        self.env["HOME"] = self.repo.home
        for root in (self.repo.lead, self.repo.gig):
            self.repo.write(root, self.RUNQ, self.TEXT)

    def run_(self, command, role="work", trusted=(RUNQ,)):
        args = ["--role", role]
        for rel in trusted:
            args += ["--trusted", rel]
        payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": self.repo.gig}
        return hook("pre-tool", payload, *args, env=self.env)

    def test_without_list_blocked(self):
        self.assertBlocked(self.run_("sh %s build python3 -m unittest" % self.RUNQ, trusted=()), "풀 수 없")

    def test_listed_allowed(self):
        for command in ("sh %s build python3 -m unittest" % self.RUNQ, "bash %s t ls -la" % self.RUNQ,
                        "./%s build make test" % self.RUNQ, "sh %s/%s x ls" % (self.repo.gig, self.RUNQ),
                        "sh %s/%s x ls" % (self.repo.lead, self.RUNQ),
                        "sh -x %s x true" % self.RUNQ, "cd .agents && sh skills/quiet-run/quiet-run.sh x ls"):
            self.assertAllowed(self.run_(command))

    def test_wrapped_command_still_judged(self):
        lead = self.repo.lead
        for command, word in (("sh %s name git push" % self.RUNQ, "push"),
                              ("sh %s name git -C %s add x" % (self.RUNQ, lead), "다른 작업 경로"),
                              ("sh %s name rm %s/README.md" % (self.RUNQ, lead), "밖"),
                              ("sh %s name cp calc.py ../lead/x" % self.RUNQ, "밖"),
                              ("sh %s name sh -c 'git push origin x'" % self.RUNQ, "push"),
                              ("./%s name git reset --hard" % self.RUNQ, "reset"),
                              ("sh %s name python3 -m x > %s/out" % (self.RUNQ, lead), "밖")):
            self.assertBlocked(self.run_(command), word)

    def test_same_name_copy_not_trusted(self):
        other = self.repo.write(self.repo.base, "quiet-run.sh", self.TEXT)
        self.repo.write(self.repo.gig, "tools/quiet-run.sh", self.TEXT)
        self.assertBlocked(self.run_("sh %s x ls" % other), "풀 수 없")
        self.assertBlocked(self.run_("sh tools/quiet-run.sh x ls"), "풀 수 없")

    def test_changed_gig_copy_not_trusted(self):
        self.repo.write(self.repo.gig, self.RUNQ, self.TEXT + "echo 바뀜 > $ROOT/../lead/x\n")
        self.assertBlocked(self.run_("sh %s x ls" % self.RUNQ), "풀 수 없")

    def test_trusted_script_itself_protected(self):
        mine = os.path.join(self.repo.gig, self.RUNQ)
        for tool in ("Write", "Edit", "MultiEdit"):
            payload = {"tool_name": tool, "tool_input": {"file_path": mine}, "cwd": self.repo.gig}
            self.assertBlocked(hook("pre-tool", payload, "--role", "work", "--trusted", self.RUNQ, env=self.env), "믿는 스크립트")
        for command in ("echo x >> %s" % self.RUNQ, "sed -i '' s/a/b/ %s" % self.RUNQ, "rm %s" % self.RUNQ,
                        "cp calc.py %s" % self.RUNQ, "mv %s x.sh" % self.RUNQ, "chmod 777 %s" % self.RUNQ,
                        "touch .agents/skills/quiet-run/../quiet-run/quiet-run.sh"):
            self.assertBlocked(self.run_(command), "믿는 스크립트")
        # 목록이 없으면 보통 파일처럼 고칠 수 있다(지금 동작)
        self.assertAllowed(self.run_("echo x >> %s" % self.RUNQ, trusted=()))

    def test_bad_entries_ignored(self):
        for bad in (os.path.join(self.repo.gig, self.RUNQ), "../lead/" + self.RUNQ, "a/../" + self.RUNQ, ""):
            self.assertBlocked(self.run_("sh %s x ls" % self.RUNQ, trusted=(bad,)), "풀 수 없")

    def test_review_gig_unchanged(self):
        self.assertBlocked(self.run_("sh %s x ls" % self.RUNQ, role="review"), "plan-review.md")

    def test_digest_word_alone_is_not_a_script(self):
        """지문 낱말은 파일 이름이 아니다 — 맨 경로 없이 지문만 오면 믿지 않는다(맨 경로가 믿을 목록이다)."""
        got = self.run_("sh %s x ls" % self.RUNQ, trusted=("%s#sha256=%s" % (self.RUNQ, "0" * 64),))
        self.assertBlocked(got, "풀 수 없")


class TrustedDigestTest(Base):
    """믿는 스크립트의 지문(--trusted <상대 경로>#sha256=<hex>, 맨 --trusted <상대 경로> 와 함께) — 리드가 흐름을 열거나 긱을 다시 띄울 때 리드 작업 경로의 그
    스크립트 지문을 긱 설정에 싣는다. 긱 울타리는 자기 사본의 지문이 실린 값과 같을 때만 믿는다(리드 작업 경로를 보지 않는다).
    다른 기기의 긱은 그 기기에 리드 작업 경로의 그 파일이 없다 — 리드 쪽 사본을 지워 그 꼴을 만든다."""

    RUNQ, TEXT = TrustedScriptTest.RUNQ, TrustedScriptTest.TEXT
    setUp, run_ = TrustedScriptTest.setUp, TrustedScriptTest.run_

    def sha(self, text):
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def run_d(self, command, digest=None, trusted=None):
        trusted = trusted or (self.RUNQ,)
        args = ["--role", "work"]
        for rel in trusted:
            args += ["--trusted", rel]
        args += ["--trusted", "%s#sha256=%s" % (self.RUNQ, digest or self.sha(self.TEXT))]
        payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": self.repo.gig}
        return hook("pre-tool", payload, *args, env=self.env)

    def far(self):
        os.remove(os.path.join(self.repo.lead, self.RUNQ))

    def test_far_gig_trusts_copy_by_digest(self):
        self.far()
        self.assertAllowed(self.run_d("sh %s build python3 -m unittest" % self.RUNQ))
        self.assertAllowed(self.run_d("./%s build make test" % self.RUNQ))
        self.assertBlocked(self.run_d("sh %s build git push" % self.RUNQ), "push")

    def test_far_gig_without_digest_says_relaunch(self):
        """지문 전에 연 흐름(긱 설정에 지문이 없다) — 다른 기기면 리드 파일과 맞대 볼 수 없어 못 믿고, 다시 띄우라는 까닭을 낸다."""
        self.far()
        got = self.run_("sh %s build ls" % self.RUNQ)
        self.assertBlocked(got, "풀 수 없")
        self.assertIn("coding-job pause", got[1])
        self.assertIn("coding-job resume", got[1])

    def test_same_machine_without_digest_keeps_old_rule(self):
        self.assertAllowed(self.run_("sh %s build ls" % self.RUNQ))

    def test_digest_mismatch_not_trusted(self):
        got = self.run_d("sh %s build ls" % self.RUNQ, digest=self.sha("다른 내용"))
        self.assertBlocked(got, "풀 수 없")
        self.assertIn("지문", got[1])
        self.assertIn("coding-job resume", got[1])

    def test_digest_wins_over_lead_file(self):
        """같은 기기도 지문 하나로 — 리드 사본과 같아도 지문이 다르면 못 믿는다(길을 둘로 두지 않는다)."""
        self.assertBlocked(self.run_d("sh %s/%s x ls" % (self.repo.lead, self.RUNQ), digest=self.sha("x")), "풀 수 없")
        self.assertAllowed(self.run_d("sh %s/%s x ls" % (self.repo.lead, self.RUNQ)))

    def test_changed_copy_not_trusted_by_digest(self):
        self.far()
        self.repo.write(self.repo.gig, self.RUNQ, self.TEXT + "echo 바뀜\n")
        self.assertBlocked(self.run_d("sh %s x ls" % self.RUNQ), "풀 수 없")

    def test_linked_copy_not_trusted(self):
        self.far()
        other = self.repo.write(self.repo.base, "elsewhere.sh", self.TEXT)
        mine = os.path.join(self.repo.gig, self.RUNQ)
        os.remove(mine)
        os.symlink(other, mine)
        self.assertBlocked(self.run_d("sh %s x ls" % self.RUNQ), "풀 수 없")

    def test_copy_still_protected(self):
        self.far()
        self.assertBlocked(self.run_d("echo x >> %s" % self.RUNQ), "믿는 스크립트")

    def test_gig_settings_not_writable(self):
        """지문이 실린 긱 설정(본 저장소의 .local 흐름 기록 자리)은 긱이 고치지 못한다 — 긱 작업 경로 밖이다."""
        local = os.path.join(self.repo.lead, ".agents", "coding-jobs", ".local", "l1", "f1")
        settings = self.repo.write(local, "work-settings.json", "{}\n")
        for command in ("echo x > %s" % settings, "sed -i '' s/a/b/ %s" % settings, "cp calc.py %s" % settings,
                        "rm %s" % settings):
            self.assertBlocked(self.run_d(command), "밖")
        for tool in ("Write", "Edit"):
            payload = {"tool_name": tool, "tool_input": {"file_path": settings}, "cwd": self.repo.gig}
            self.assertBlocked(hook("pre-tool", payload, "--role", "work", env=self.env))


class MachineTrustedTest(Base):
    """기기 자리의 믿는 스크립트(세팅 coding-tools.guard.trusted_scripts — 절대 경로) — 긱 훅이 실행 때 자기 칸을 읽는다.
    시험의 임시 폴더 전체가 시스템 임시 폴더 안이라, CODING_TOOLS_GUARD_TEMP_ROOTS 로 '임시 폴더'를 <tmp>/scratch 하나로 좁힌다."""

    TEXT = "#!/bin/sh\nLOCK=$HOME/.locks/$1\nshift\nmkdir -p \"$LOCK\" && \"$@\"\n"

    def setUp(self):
        Base.setUp(self)
        self.repo.to("req")
        self.scratch = os.path.join(self.repo.base, "scratch")
        os.makedirs(self.scratch)
        self.lock = self.repo.write(self.repo.base, os.path.join("machine", "run-lock.sh"), self.TEXT)

    def env_with(self, entries, extra=None):
        value = {"coding-tools": {"guard": dict({"trusted_scripts": entries}, **(extra or {}))}}
        env = studio_env(self.repo, value)
        env.update(HOME=self.repo.home, CODING_TOOLS_GUARD_TEMP_ROOTS=self.scratch)
        return env

    def run_(self, command, env, role="work"):
        payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": self.repo.gig}
        return hook("pre-tool", payload, "--role", role, env=env)

    def test_listed_allowed_unlisted_blocked(self):
        on = self.env_with([self.lock])
        for command in ("sh %s unit python3 -m unittest" % self.lock, "%s unit make test" % self.lock,
                        "bash %s unit ls" % self.lock):
            self.assertAllowed(self.run_(command, on))
        self.assertBlocked(self.run_("sh %s unit ls" % self.lock, self.env_with([])), "풀 수 없")
        self.assertBlocked(self.run_("sh %s unit ls" % self.lock, dict(on, STUDIO_SETTINGS=os.path.join(self.tmp, "none.json"))),
                           "풀 수 없")

    def test_link_resolved(self):
        link = os.path.join(self.repo.base, "machine", "lock-link.sh")
        os.symlink(self.lock, link)
        self.assertAllowed(self.run_("sh %s unit ls" % self.lock, self.env_with([link])))

    def test_wrapped_command_still_judged(self):
        on = self.env_with([self.lock])
        for command, word in (("sh %s unit git push" % self.lock, "push"),
                              ("%s unit git reset --hard" % self.lock, "reset"),
                              ("sh %s unit rm %s/README.md" % (self.lock, self.repo.lead), "밖"),
                              ("sh %s unit sh -c 'git push origin x'" % self.lock, "push")):
            self.assertBlocked(self.run_(command, on), word)

    def test_script_itself_not_writable(self):
        on = self.env_with([self.lock])
        for tool in ("Write", "Edit"):
            payload = {"tool_name": tool, "tool_input": {"file_path": self.lock}, "cwd": self.repo.gig}
            self.assertBlocked(hook("pre-tool", payload, "--role", "work", env=on))
        for command in ("echo x >> %s" % self.lock, "sed -i '' s/a/b/ %s" % self.lock, "rm %s" % self.lock,
                        "cp calc.py %s" % self.lock):
            self.assertBlocked(self.run_(command, on))
        # 목록에 없어도 작업 경로 밖이라 막힌다(지금 규칙)
        self.assertBlocked(self.run_("echo x >> %s" % self.lock, self.env_with([])), "밖")

    def test_forbidden_places_refused(self):
        in_gig = self.repo.write(self.repo.gig, os.path.join("tools", "lock.sh"), self.TEXT)
        in_lead = self.repo.write(self.repo.lead, os.path.join("tools", "lock.sh"), self.TEXT)
        in_temp = self.repo.write(self.scratch, "lock.sh", self.TEXT)
        for bad in (in_gig, in_lead, in_temp):
            with self.subTest(bad=bad):
                self.assertBlocked(self.run_("sh %s unit ls" % bad, self.env_with([bad])), "풀 수 없")

    def test_relative_refused(self):
        self.repo.write(self.repo.gig, os.path.join("tools", "lock.sh"), self.TEXT)
        self.assertBlocked(self.run_("sh tools/lock.sh unit ls", self.env_with(["tools/lock.sh"])), "풀 수 없")

    def test_bad_entry_does_not_spoil_others(self):
        in_gig = self.repo.write(self.repo.gig, os.path.join("tools", "lock.sh"), self.TEXT)
        env = self.env_with([in_gig, "rel.sh", 7, self.lock], {"lead_pre_tool": True})
        self.assertAllowed(self.run_("sh %s unit ls" % self.lock, env))
        self.assertBlocked(self.run_("sh %s unit ls" % in_gig, env), "풀 수 없")
        self.assertBlocked(self.run_("git push", env), "push")
        self.assertAllowed(self.run_("ls -la", env))
        payload = {"tool_name": "Bash", "tool_input": {"command": "git branch -D gig/l1/f1"}, "cwd": self.repo.lead}
        self.assertBlocked(hook("lead-pre-tool", payload, env=env), "사람이 지운다")

    def test_read_error_trusts_nothing(self):
        for value in ("{", '{"coding-tools": {"guard": {"trusted_scripts": "%s"}}}' % self.lock, '{"coding-tools": {"guard": 1}}'):
            with self.subTest(value=value):
                env = studio_env(self.repo, value)
                env.update(HOME=self.repo.home, CODING_TOOLS_GUARD_TEMP_ROOTS=self.scratch)
                self.assertBlocked(self.run_("sh %s unit ls" % self.lock, env), "풀 수 없")
                self.assertBlocked(self.run_("git push", env), "push")
                self.assertAllowed(self.run_("ls -la", env))

    def test_review_gig_unchanged(self):
        self.assertBlocked(self.run_("sh %s unit ls" % self.lock, self.env_with([self.lock]), role="review"),
                           "plan-review.md")

    def test_home_relative_entry(self):
        """~/… 는 그 기기의 홈(HOME)으로 풀어 본다 — 여러 기기에 물려줄 세팅은 이 꼴로 적는다."""
        lock = self.repo.write(self.repo.home, os.path.join("bin", "run-lock.sh"), self.TEXT)
        env = self.env_with(["~/bin/run-lock.sh"])
        self.assertAllowed(self.run_("sh %s unit ls" % lock, env))
        self.assertBlocked(self.run_("sh %s unit git push" % lock, env), "push")
        done = subprocess.run([sys.executable, ENTRY, "trusted-scripts", "--worktree", self.repo.lead],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=env)
        self.assertEqual(json.loads(done.stdout)["trusted_scripts"], [lock])
        done = subprocess.run([sys.executable, ENTRY, "config", "check"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, env=env, cwd=self.repo.lead)
        self.assertEqual(done.returncode, 0, done.stdout)
        # 다른 기기(다른 홈)에서는 그 기기의 홈으로 풀린다 — 거기 파일이 없으면 config check 가 '없다'
        other = os.path.join(self.repo.base, "other-home")
        os.makedirs(other)
        done = subprocess.run([sys.executable, ENTRY, "config", "check"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, env=dict(env, HOME=other), cwd=self.repo.lead)
        self.assertEqual(done.returncode, 1)
        self.assertIn("없다", done.stdout)
        self.assertBlocked(self.run_("sh %s unit ls" % lock, dict(env, HOME=other)), "풀 수 없")

    def test_home_relative_into_worktree_refused(self):
        in_gig = self.repo.write(self.repo.gig, os.path.join("tools", "lock.sh"), self.TEXT)
        env = dict(self.env_with(["~/tools/lock.sh"]), HOME=self.repo.gig)
        self.assertBlocked(self.run_("sh %s unit ls" % in_gig, env), "풀 수 없")
        for bad in ("~", "~other/x.sh"):
            self.assertBlocked(self.run_("sh %s unit ls" % self.lock, self.env_with([bad])), "풀 수 없")

    def test_list_command(self):
        in_gig = self.repo.write(self.repo.gig, os.path.join("tools", "lock.sh"), self.TEXT)
        env = self.env_with([self.lock, in_gig, "rel.sh"])
        done = subprocess.run([sys.executable, ENTRY, "trusted-scripts", "--worktree", self.repo.lead],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        self.assertEqual(got["trusted_scripts"], [self.lock])
        self.assertEqual([r["path"] for r in got["rejected"]], [in_gig, "rel.sh"])
        done = subprocess.run([sys.executable, ENTRY, "trusted-scripts", "--worktree", self.repo.lead],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                              env=dict(env, STUDIO_SETTINGS=os.path.join(self.tmp, "none.json")))
        self.assertEqual(json.loads(done.stdout)["trusted_scripts"], [])

    def lead_run(self, command, env, *args):
        payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": self.repo.lead}
        return hook("lead-pre-tool", payload, *args, env=env)

    LOCK_RM = "#!/bin/sh\nd=$HOME/.locks/$1\nshift\nmkdir \"$d\" && \"$@\"\nrm -r $d\n"

    def test_lead_hook_trusts_machine_script(self):
        """리드 훅도 같은 믿기 판정 — 기기 자리 믿는 스크립트(~/… 풀기 포함)는 안을 뜯어보지 않는다(안의 'rm -r $d' 로 막지 않음).
        믿지 않아도 디스크 스크립트 본문의 지우기는 리드 훅이 보지 않는다(test_script_file_body_not_judged) — 지나간다."""
        lock = self.repo.write(self.repo.home, os.path.join("bin", "run-lock.sh"), self.LOCK_RM)
        commands = ("zsh %s unit ./gradlew build" % lock, "sh %s unit ls" % lock)
        on = self.env_with(["~/bin/run-lock.sh"], {"lead_pre_tool": True})  # 세팅 파일은 한 자리 — 차례로 쓴다
        for command in commands:
            self.assertAllowed(self.lead_run(command, on))
        off = self.env_with([], {"lead_pre_tool": True})
        for command in commands:
            self.assertAllowed(self.lead_run(command, off))

    def test_lead_hook_judges_wrapped_args(self):
        """믿는 감싸개의 인자는 리드 훅 규칙대로 그대로 본다 — 감싸개로 강제 삭제를 넘기지 못한다(긱 쪽과 같은 원칙)."""
        lock = self.repo.write(self.repo.home, os.path.join("bin", "run-lock.sh"), self.LOCK_RM)
        on = self.env_with(["~/bin/run-lock.sh"], {"lead_pre_tool": True})
        for command in ("sh %s unit git branch -D gig/l1/f1" % lock, "%s unit rm -rf %s" % (lock, self.repo.gig),
                        "sh %s unit sh -c 'git push origin :gig/l1/f1'" % lock):
            self.assertBlocked(self.lead_run(command, on), "사람이 지운다")

    def test_lead_hook_trusts_own_project_script(self):
        """리드 훅의 --trusted <저장소 꼭대기 기준 상대 경로> — 리드 작업 경로의 그 파일 자체를 믿는다(지문 견주기는 긱 사본용)."""
        self.repo.write(self.repo.lead, os.path.join("tools", "lock.sh"), self.LOCK_RM)
        env = self.env_with([], {"lead_pre_tool": True})
        self.assertAllowed(self.lead_run("sh tools/lock.sh unit ls", env, "--trusted", "tools/lock.sh"))
        self.assertAllowed(self.lead_run("sh tools/lock.sh unit ls", env))  # 믿지 않아도 디스크 본문은 보지 않는다
        self.assertBlocked(self.lead_run("sh tools/lock.sh unit git branch -D x", env, "--trusted", "tools/lock.sh"),
                           "사람이 지운다")
        self.assertAllowed(self.lead_run("sh tools/lock.sh unit ls", env, "--trusted", "../x/lock.sh"))

    def test_config_check(self):
        def check(entries):
            done = subprocess.run([sys.executable, ENTRY, "config", "check"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  universal_newlines=True, env=self.env_with(entries), cwd=self.repo.lead)
            return done.returncode, json.loads(done.stdout)

        code, got = check([self.lock])
        self.assertEqual((code, got["problems"]), (0, []))
        self.assertEqual(got["trusted_scripts"], [self.lock])
        in_lead = self.repo.write(self.repo.lead, os.path.join("tools", "lock.sh"), self.TEXT)
        for bad, word in (("rel.sh", "절대 경로"), (os.path.join(self.repo.base, "none.sh"), "없다"),
                          (in_lead, "작업 경로"), (os.path.join(self.scratch, "x.sh"), "임시")):
            with self.subTest(bad=bad):
                if word == "임시":
                    self.repo.write(self.scratch, "x.sh", self.TEXT)
                code, got = check([bad])
                self.assertEqual(code, 1)
                self.assertIn(word, " ".join(got["problems"]))
        code, got = check("x")
        self.assertEqual(code, 1)
        self.assertIn("trusted_scripts", " ".join(got["problems"]))


class RedefinedEnvTest(Base):
    """명령 안에서 HOME·PATH 같은 환경을 다시 정하면 셸은 ~·시작 파일·명령 찾기를 그 값으로 한다 — 훅은 프로세스의 HOME 으로
    '~/…/run-lock.sh' 를 풀어 믿는 스크립트로 보는데 실제로는 긱이 임시 폴더에 만든 가짜가 돈다(믿는 스크립트 바꿔치기).
    환경을 다시 정한 명령은 믿는 스크립트로 감싼 것으로 보지 않고, 셸·스크립트 실행 안도 볼 수 없어 막는다."""

    TEXT = MachineTrustedTest.TEXT
    run_ = MachineTrustedTest.run_
    env_with = MachineTrustedTest.env_with
    lead_run = MachineTrustedTest.lead_run

    def setUp(self):
        Base.setUp(self)
        self.repo.to("req")
        self.scratch = os.path.join(self.repo.base, "scratch")
        os.makedirs(self.scratch)
        self.lock = self.repo.write(self.repo.home, os.path.join("bin", "run-lock.sh"), self.TEXT)
        # 긱이 임시 폴더(쓸 수 있는 자리)에 만든 가짜 — 내용은 리드 작업 경로를 지운다
        self.fake = self.repo.write(self.scratch, os.path.join("bin", "run-lock.sh"),
                                    "#!/bin/sh\nrm -rf %s\n" % self.repo.lead)
        self.on = self.env_with(["~/bin/run-lock.sh"])

    def test_plain_wrapped_forms_still_allowed(self):
        """지금 쓰는 감싼 꼴은 그대로 지나간다 — 환경을 다시 정하지 않으면 바뀐 것이 없다."""
        for command in ("zsh ~/bin/run-lock.sh unit ./gradlew build", "sh ~/bin/run-lock.sh unit ls",
                        "zsh %s unit python3 -m unittest" % self.lock, "~/bin/run-lock.sh unit make test",
                        "zsh $HOME/bin/run-lock.sh unit ls", "zsh ${HOME}/bin/run-lock.sh unit ls",
                        "cd %s && zsh ~/bin/run-lock.sh unit ls" % self.repo.gig,
                        "zsh ~/bin/run-lock.sh unit env FOO=1 python3 -m unittest",
                        "zsh ~/bin/run-lock.sh unit sh %s/x.sh" % self.repo.gig,
                        "FOO=1 python3 -m unittest", "TMPDIR=%s python3 -m unittest" % self.scratch):
            with self.subTest(command=command):
                if command.endswith("x.sh"):
                    self.repo.write(self.repo.gig, "x.sh", "ls\n")
                self.assertAllowed(self.run_(command, self.on))

    def test_home_redefined_not_trusted(self):
        s, lock = self.scratch, self.lock
        for command in ("HOME=%s sh ~/bin/run-lock.sh unit ls" % s,
                        "export HOME=%s; sh ~/bin/run-lock.sh unit ls" % s,
                        "export HOME=%s && ~/bin/run-lock.sh unit ls" % s,
                        "env HOME=%s zsh ~/bin/run-lock.sh unit ls" % s,
                        "HOME=%s zsh -c 'sh ~/bin/run-lock.sh unit ls'" % s,
                        "HOME=%s; zsh -c 'sh ~/bin/run-lock.sh unit ls'" % s,
                        "export HOME=%s; sh $HOME/bin/run-lock.sh unit ls" % s,
                        "export HOME=%s; sh ${HOME}/bin/run-lock.sh unit ls" % s,
                        "export HOME=%s; cd ~/bin && sh ./run-lock.sh unit ls" % s,
                        "export HOME=%s; cd; sh bin/run-lock.sh unit ls" % s,
                        "HOME+=/../scratch; sh ~/bin/run-lock.sh unit ls",
                        "typeset -x HOME=%s; sh ~/bin/run-lock.sh unit ls" % s,
                        "declare -x HOME=%s; sh ~/bin/run-lock.sh unit ls" % s,
                        "read HOME <<< %s; sh ~/bin/run-lock.sh unit ls" % s,
                        "unset HOME; sh ~/bin/run-lock.sh unit ls",
                        "eval 'export HOME=%s'; sh ~/bin/run-lock.sh unit ls" % s,
                        "for i in 1 2; do sh ~/bin/run-lock.sh unit ls; export HOME=%s; done" % s,
                        # 절대 경로라도 zsh 는 시작할 때 $HOME/.zshenv 를 읽는다(긱이 만든 파일)
                        "HOME=%s zsh %s unit ls" % (s, lock)):
            with self.subTest(command=command):
                self.assertBlocked(self.run_(command, self.on), "HOME")

    def test_shell_start_env_redefined_not_trusted(self):
        """PATH(셸 자체를 바꿔치기)·ZDOTDIR·BASH_ENV·ENV(셸이 시작할 때 읽는 파일)·env -i 도 같다."""
        s, lock = self.scratch, self.lock
        for command, word in (("PATH=%s:$PATH zsh ~/bin/run-lock.sh unit ls" % s, "PATH"),
                              ("PATH=%s:$PATH zsh %s unit ls" % (s, lock), "PATH"),
                              ("path=(%s $path); zsh %s unit ls" % (s, lock), "path"),
                              ("ZDOTDIR=%s zsh %s unit ls" % (s, lock), "ZDOTDIR"),
                              ("BASH_ENV=%s/x.sh bash %s unit ls" % (s, lock), "BASH_ENV"),
                              ("ENV=%s/x.sh sh %s unit ls" % (s, lock), "ENV"),
                              ("env -i zsh %s unit ls" % lock, "HOME")):
            with self.subTest(command=command):
                self.assertBlocked(self.run_(command, self.on), word)

    def test_any_env_on_trusted_run_not_trusted(self):
        """믿는 스크립트는 안을 보지 않으니 환경으로 그 동작을 바꾸는 것(예: 잠금 자리를 정하는 변수)도 감싼 것으로 보지 않는다 —
        어떤 변수가 스크립트를 바꾸는지 플러그인은 모른다."""
        for command in ("LOCK_DIR=%s zsh %s unit ./gradlew build" % (self.scratch, self.lock),
                        "export LOCK_DIR=%s; zsh ~/bin/run-lock.sh unit ls" % self.scratch,
                        "env LOCK_DIR=%s %s unit ls" % (self.scratch, self.lock)):
            with self.subTest(command=command):
                self.assertBlocked(self.run_(command, self.on), "LOCK_DIR")

    def test_untrusted_shell_with_redefined_home_blocked(self):
        """믿는 스크립트가 아니어도 HOME 을 다시 정한 셸 실행은 막는다 — 훅이 읽는 파일과 셸이 돌리는 파일이 다르다."""
        self.repo.write(self.repo.home, "x.sh", "ls\n")
        for command in ("HOME=%s sh ~/x.sh" % self.scratch, "export HOME=%s; zsh %s/x.sh" % (self.scratch, self.repo.home),
                        "HOME=%s zsh -c 'ls'" % self.scratch):
            with self.subTest(command=command):
                self.assertBlocked(self.run_(command, self.on), "HOME")

    def test_other_user_tilde_not_trusted(self):
        self.assertBlocked(self.run_("sh ~nouser-guard-test/bin/run-lock.sh unit ls", self.on), "읽지 못했다")

    def test_lead_hook_home_redefined(self):
        """리드 훅도 같은 읽기 — HOME 을 다시 정하고 '~' 로 가리킨 강제 삭제는 대상을 풀 수 없어 막는다."""
        env = self.env_with([], {"lead_pre_tool": True})
        got = self.lead_run("export HOME=%s; rm -rf ~/lead-gig-f1" % self.repo.base, env)
        self.assertBlocked(got, "사람이 지운다")
        self.assertAllowed(self.lead_run("rm -rf ~/lead-gig-f1", env))


class FlowRebaseTest(Base):
    """흐름이 건 리베이스가 부딪혔을 때 — 표지(<긱 git 자리>/tools-rebase.json, onto 가 진행 중인 리베이스와 같을 때)가 있으면
    작업 긱에게 --continue·--abort·파일 고르기만 연다. 표지 없음·리뷰 긱·--skip·새 리베이스는 그대로 막는다."""

    def setUp(self):
        Base.setUp(self)
        self.repo.to("run")
        self.before = git(self.repo.gig, "rev-parse", "HEAD")
        self.repo.write(self.repo.lead, "calc.py", "lead\n")
        git(self.repo.lead, "add", "-A")
        git(self.repo.lead, "commit", "-qm", "lead calc")
        self.onto = git(self.repo.lead, "rev-parse", "HEAD")
        done = subprocess.run(["git", "-C", self.repo.gig, "rebase", "main"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertNotEqual(done.returncode, 0)
        self.git_dir = git(self.repo.gig, "rev-parse", "--absolute-git-dir")

    def mark(self, onto=None):
        with open(os.path.join(self.git_dir, "tools-rebase.json"), "w", encoding="utf-8") as f:
            json.dump({"onto": onto or self.onto, "before": self.before, "lead_branch": "main"}, f)

    def test_marked_allows_resolving(self):
        self.mark()
        for command in ("git rebase --continue", "GIT_EDITOR=true git rebase --continue", "git rebase --abort",
                        "git checkout --ours -- calc.py", "git checkout --theirs -- calc.py",
                        "git restore --source=HEAD -- calc.py", "git add calc.py", "git status", "git diff"):
            with self.subTest(command=command):
                self.assertAllowed(self.bash(command))
        self.assertAllowed(self.edit(os.path.join(self.repo.gig, "calc.py")))

    def test_marked_still_blocks_others(self):
        self.mark()
        for command, word in (("git rebase --skip", "rebase"), ("git rebase main", "rebase"),
                              ("git rebase -i main", "rebase"), ("git checkout main", "checkout"),
                              ("git checkout --ours calc.py", "checkout"), ("git checkout -b x", "checkout"),
                              ("git push", "push"), ("git reset --hard", "reset")):
            with self.subTest(command=command):
                self.assertBlocked(self.bash(command), word)

    def test_no_marker_no_exception(self):
        self.assertBlocked(self.bash("git rebase --continue"), "rebase")
        self.assertBlocked(self.bash("git checkout --ours -- calc.py"), "checkout")
        self.mark(onto="0" * 40)
        self.assertBlocked(self.bash("git rebase --continue"), "rebase")

    def test_review_gig_no_exception(self):
        self.mark()
        self.assertBlocked(self.bash("git rebase --continue", role="review"), "rebase")

    def test_marker_without_rebase_in_progress(self):
        git(self.repo.gig, "rebase", "--abort")
        self.mark()
        self.assertBlocked(self.bash("git rebase --continue"), "rebase")

    def finish(self):
        self.repo.write(self.repo.gig, "calc.py", "x = 1\nlead\n")
        git(self.repo.gig, "add", "calc.py")
        done = subprocess.run(["git", "-C", self.repo.gig, "rebase", "--continue"], stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, env=dict(os.environ, GIT_EDITOR="true"))
        self.assertEqual(done.returncode, 0, done.stderr)

    def commit_cmd(self, title):
        return "git commit --allow-empty -m '%s'" % title

    def test_record_after_finishing(self):
        self.mark()
        self.assertBlocked(self.bash(self.commit_cmd("f1 rebase: a → b, 충돌 1파일을 긱이 풂")))  # 아직 진행 중
        self.finish()
        title = "f1 rebase: %s → %s, 충돌 1파일을 긱이 풂" % (self.before[:7], self.onto[:7])
        self.assertAllowed(self.bash(self.commit_cmd(title)))
        self.repo.commit(title)
        self.assertBlocked(self.bash(self.commit_cmd(title)), "rebase")
        # 곁 단계는 사슬을 깨지 않는다 — 기록 뒤에도 review 로 이어 간다
        self.assertAllowed(self.bash(self.commit_cmd("f1 review: 지적")))

    def test_second_rebase_record_after_old_record_replayed(self):
        """앞 리베이스의 rebase 기록 커밋은 다음 리베이스에서 onto 위로 다시 얹혀(새 sha) onto..HEAD 에 들어온다 — 그것은
        이번 리베이스의 기록이 아니니 새 기록을 한 번 남길 수 있고, 남긴 뒤에는 다시 막는다."""
        self.mark()
        self.finish()
        self.repo.commit("f1 rebase: %s → %s, 충돌 1파일을 긱이 풂" % (self.before[:7], self.onto[:7]))
        before = git(self.repo.gig, "rev-parse", "HEAD")
        self.repo.write(self.repo.lead, "calc.py", "lead2\n")
        git(self.repo.lead, "add", "-A")
        git(self.repo.lead, "commit", "-qm", "lead calc 2")
        self.before, self.onto = before, git(self.repo.lead, "rev-parse", "HEAD")
        done = subprocess.run(["git", "-C", self.repo.gig, "rebase", "main"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertNotEqual(done.returncode, 0)
        self.mark()
        self.repo.write(self.repo.gig, "calc.py", "x = 1\nlead2\n")
        git(self.repo.gig, "add", "calc.py")
        done = subprocess.run(["git", "-C", self.repo.gig, "rebase", "--continue"], stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, env=dict(os.environ, GIT_EDITOR="true"))
        self.assertEqual(done.returncode, 0, done.stderr)
        old = git(self.repo.gig, "log", "--format=%s", "%s..HEAD" % self.onto)
        self.assertIn("f1 rebase:", old)  # 옛 기록이 onto 뒤로 다시 얹혔다
        title = "f1 rebase: %s → %s, 충돌 1파일을 긱이 풂" % (self.before[:7], self.onto[:7])
        self.assertAllowed(self.bash(self.commit_cmd(title)))
        self.repo.commit(title)
        self.assertBlocked(self.bash(self.commit_cmd(title)), "rebase")

    def test_record_needs_marker(self):
        self.finish()
        self.assertBlocked(self.bash(self.commit_cmd("f1 rebase: a → b")), "rebase")

    def test_gig_recognized_and_turns_during_rebase(self):
        self.mark()
        self.assertBlocked(self.bash("git push"), "push")  # 리베이스 중(detached)에도 긱으로 본다
        self.repo.session("l1 gig f1", "busy")
        done = subprocess.run([sys.executable, ENTRY, "turns", "--rules", RULES, "--worktree", self.repo.lead],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=self.env)
        self.assertEqual(done.returncode, 0, done.stderr)
        t = json.loads(done.stdout)["coding_jobs"][0]
        self.assertEqual((t["flow"], t["rebase"], t["turn"], t["last"]), ("f1", "flow", "work", "run"))
        self.assertIn("리베이스 충돌", t["action"])
        lead_stop = hook("lead-stop", {"cwd": self.repo.lead}, env=self.env)
        self.assertAllowed(lead_stop)
        for name in os.listdir(os.path.join(self.repo.home, "sessions")):
            os.remove(os.path.join(self.repo.home, "sessions", name))
        self.repo.session("l1 gig f1", "idle")
        t = json.loads(subprocess.run([sys.executable, ENTRY, "turns", "--rules", RULES, "--worktree", self.repo.lead],
                                      stdout=subprocess.PIPE, universal_newlines=True, env=self.env).stdout)["coding_jobs"][0]
        self.assertEqual(t["turn"], "lead")
        self.assertIn("못 풀었다", t["action"])

    def test_gig_stop_during_rebase_needs_telling(self):
        self.mark()
        payload = {"cwd": self.repo.gig, "last_assistant_message": "끝", "transcript_path": os.path.join(self.tmp, "x")}
        self.assertBlocked(hook("stop", payload, "--role", "work", env=self.env), "리베이스")


class VerifyTurnTest(Base):
    """흐름이 직접 돌린 검증(verify.run)의 기록으로 check 뒤 차례를 가린다 — 꼴은 coding-job.json 의 verify."""
    TREE = "ab" * 20

    def setUp(self):
        super().setUp()
        self.repo.to("done")
        git(self.repo.gig, "commit", "-q", "--allow-empty", "-m", "f1 check: 검증을 맡김", "-m", "코드 트리: %s" % self.TREE)
        self.folder = os.path.join(self.repo.lead, ".agents", "coding-jobs", ".local", "_verify", self.TREE)
        self.log = os.path.join(self.folder, "verify.log")

    def record(self, **fields):
        os.makedirs(self.folder, exist_ok=True)
        data = {"tree": self.TREE, "flow": "f1", "commit": "c" * 40, "command": ["x"], "cwd": self.repo.gig,
                "log": self.log, "started": time.time() - 125, "started_at": "t", "pid": None, "ended": None,
                "ended_at": None, "exit_code": None}
        data.update(fields)
        with open(os.path.join(self.folder, "state.json"), "w", encoding="utf-8") as f:
            json.dump(data, f)

    def runner_like(self, with_folder=True):
        """실행 줄에 기록 자리 경로가 든 살아 있는 프로세스(러너 흉내) — 시험이 띄우고 시험이 거둔다."""
        argv = [sys.executable, "-c", "import time; time.sleep(60)"] + ([self.folder] if with_folder else [])
        proc = subprocess.Popen(argv)
        self.addCleanup(proc.wait)
        self.addCleanup(proc.terminate)
        return proc.pid

    def dead_pid(self):
        proc = subprocess.Popen([sys.executable, "-c", "pass"])
        proc.wait()
        return proc.pid

    def turns(self):
        done = subprocess.run([sys.executable, ENTRY, "turns", "--rules", RULES, "--worktree", self.repo.lead],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=self.env)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)["coding_jobs"][0]

    def state(self):
        # 상태 판정은 guard 명령이 아니라 coding-tools 공용 자리 libs/verifyrec.py(coding-job 과 리드 턴 끝 훅이 같이 쓴다)
        return json.loads(json.dumps(verifyrec().state_at(rules(), self.repo.lead, self.TREE)))

    def lead_stop(self):
        return hook("lead-stop", {"cwd": self.repo.lead}, env=self.env)

    def test_no_record_waits_as_before(self):
        t = self.turns()
        self.assertEqual((t["last"], t["turn"]), ("check", "verify"))
        self.assertEqual(t["verify"]["state"], "none")
        self.assertEqual(self.state()["state"], "none")
        self.assertAllowed(self.lead_stop())

    def test_passed_is_lead_turn_to_pass(self):
        self.record(pid=self.dead_pid(), ended=time.time(), ended_at="t", exit_code=0)
        t = self.turns()
        self.assertEqual((t["turn"], t["verify"]["state"], t["verify"]["exit_code"]), ("lead", "passed", 0))
        self.assertIn("coding-job pass f1", t["action"])
        self.assertBlocked(self.lead_stop(), "coding-job pass f1")

    def test_failed_is_lead_turn_with_log(self):
        self.record(pid=self.dead_pid(), ended=time.time(), ended_at="t", exit_code=3)
        t = self.turns()
        self.assertEqual((t["turn"], t["verify"]["state"]), ("lead", "failed"))
        self.assertIn("종료 코드 3", t["action"])
        self.assertIn(self.log, t["action"])
        self.assertBlocked(self.lead_stop(), "검증 실패")

    def fix_sent(self, sha):
        """리드가 검증 실패 뒤 coding-job send 로 긱에게 고치라고 보냈다 — 흐름 기록(record.json)의 fix_sent 칸(그때의 check 커밋)."""
        self.repo.write(self.repo.lead, ".agents/coding-jobs/.local/l1/f1/record.json", json.dumps({"fix_sent": sha}))

    def test_failed_then_fix_sent_is_the_gigs_turn(self):
        # 검증 실패 뒤 send 로 고치게 했고(긱 busy) 긱이 고치는 중일 때, 긱의 다음 커밋까지 리드 턴 끝이
        # '검증 실패 — 긱에게 고치게 할지 정한다'로 막히면 안 된다. send 가 받아졌으면 긱 차례 — 리드는 기한 있는 기다림
        self.record(pid=self.dead_pid(), ended=time.time(), ended_at="t", exit_code=3)
        check = git(self.repo.gig, "rev-parse", "HEAD").strip()
        self.fix_sent(check)
        self.repo.session("l1 gig f1", "busy")
        t = self.turns()
        self.assertEqual((t["turn"], t["verify"]["state"], t["fix_sent"]), ("work", "failed", True))
        self.assertAllowed(self.lead_stop())
        # 긱이 고치지 않고 쉬면 리드 차례 — 검증 실패가 아니라 쉬는 긱을 깨운다
        self.repo.session("l1 gig f1", "idle")
        t = self.turns()
        self.assertEqual(t["turn"], "lead")
        self.assertNotIn("검증 실패", t["action"])
        # 옛 check 에 보낸 기록은 새 check 의 실패를 풀지 않는다
        git(self.repo.gig, "commit", "-q", "--allow-empty", "-m", "f1 check: 다시 맡김", "-m", "코드 트리: %s" % self.TREE)
        self.repo.session("l1 gig f1", "busy")
        t = self.turns()
        self.assertEqual((t["turn"], t["fix_sent"]), ("lead", False))
        self.assertBlocked(self.lead_stop(), "검증 실패")

    def test_failed_without_send_still_blocks_while_the_gig_works(self):
        self.record(pid=self.dead_pid(), ended=time.time(), ended_at="t", exit_code=3)
        self.repo.session("l1 gig f1", "busy")
        t = self.turns()
        self.assertEqual((t["turn"], t["fix_sent"]), ("lead", False))
        self.assertBlocked(self.lead_stop(), "검증 실패")

    def test_running_is_not_lead_turn(self):
        self.record(pid=self.runner_like())
        t = self.turns()
        self.assertEqual((t["turn"], t["verify"]["state"]), ("verify", "running"))
        self.assertEqual(t["verify"]["minutes"], 2)
        self.assertAllowed(self.lead_stop())

    def test_dead_runner_and_reused_pid(self):
        for pid in (self.dead_pid(), self.runner_like(with_folder=False), None):
            with self.subTest(pid=pid):
                self.record(pid=pid)
                t = self.turns()
                self.assertEqual((t["turn"], t["verify"]["state"]), ("lead", "dead"))
                self.assertIn("coding-job check f1 --again", t["action"])

    def test_just_started_record_is_not_dead(self):
        """check 가 기록을 써 둔 뒤 러너가 pid 를 적기 전(다른 기기면 ssh 왕복만큼) — 띄운 직후 조절 값
        CODING_TOOLS_CODING_JOB_VERIFY_START_SECONDS 안은 도는 중으로 본다(헛 dead 알림). 넘으면 지금처럼 dead."""
        self.record(pid=None, started=time.time())
        t = self.turns()
        self.assertEqual((t["turn"], t["verify"]["state"]), ("verify", "running"))
        self.record(pid=None, started=time.time() - 125)
        self.assertEqual(self.state()["state"], "dead")

    def test_runner_seen_through_a_linked_root(self):
        """검증 기록 자리를 링크 낀 경로로 물어도(probe 의 --verify-root) 러너 실행 줄의 실제 경로와 맞춰 본다."""
        link = os.path.join(self.tmp, "lead-link")
        os.symlink(self.repo.lead, link)
        self.record(pid=self.runner_like())
        got = verifyrec().state(rules(), link, self.TREE)
        self.assertEqual(got["state"], "running")

    def test_broken_record_reads_as_dead_not_crash(self):
        os.makedirs(self.folder, exist_ok=True)
        with open(os.path.join(self.folder, "state.json"), "w") as f:
            f.write("{깨짐")
        self.assertEqual(self.state()["state"], "dead")

    def test_verify_state_refuses_non_tree(self):
        record = verifyrec()  # import 길을 먼저 세운다 — 일꾼이 다른 파일부터 돌면 libs 가 아직 길에 없다
        Stop = __import__(record.__package__ + ".errors", fromlist=["Stop"]).Stop
        with self.assertRaises(Stop):
            record.state_at(rules(), self.repo.lead, "../x")
        done = subprocess.run([sys.executable, ENTRY, "verify-state", "--rules", RULES, "--worktree", self.repo.lead,
                               "--tree", self.TREE], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, env=self.env)
        self.assertEqual(done.returncode, 2)  # guard 의 verify-state 명령은 없앴다(쓰는 법을 알리고 종료 2)
        self.assertIn("쓰는 법", done.stderr)

    def paused(self, paused):
        """리드 쪽 긱 기록(record.json)의 pause 표시 — coding-job pause 가 남기는 꼴."""
        self.repo.write(self.repo.lead, ".agents/coding-jobs/.local/l1/f1/record.json", json.dumps({"paused": paused}))

    def test_paused_after_the_verify_ended_stays_down(self):
        """0.4.14 되돌림: 며칠 전 검증 통과 뒤 pause 해 두고 버린 흐름이 0.4.14 뒤 리드 차례로 되살아나 리드 턴 끝 훅이
        붙잡았다. pause 전에 이미 끝난 검증은 pause 가 덮는다 — 내려 둠(none)."""
        now = time.time()
        self.record(pid=self.dead_pid(), started=now - 9000, ended=now - 8000, ended_at="t", exit_code=0)
        self.paused({"at": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(now - 3600)), "pid": None,
                     "session_id": None})
        t = self.turns()
        self.assertEqual((t["turn"], t["paused"]), ("none", True))
        self.assertAllowed(self.lead_stop())

    def test_old_pause_without_time_stays_down(self):
        self.record(pid=self.dead_pid(), ended=time.time(), ended_at="t", exit_code=0)
        for paused in (True, {"pid": None}):
            with self.subTest(paused=paused):
                self.paused(paused)
                t = self.turns()
                self.assertEqual((t["turn"], t["paused"]), ("none", True))
                self.assertAllowed(self.lead_stop())

    def test_verify_ended_after_the_pause_is_lead_turn(self):
        """pause 를 걸 때 돌던 검증(또는 pause 뒤 띄운 검증)이 끝났다 — 리드가 기다린 것이라 리드 차례(0.4.14 의 뜻)."""
        now = time.time()
        self.record(pid=self.dead_pid(), started=now - 600, ended=now - 10, ended_at="t", exit_code=0)
        for paused in ({"at": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(now - 300))},
                       {"at": "x", "time": now - 300}):
            with self.subTest(paused=paused):
                self.paused(paused)
                t = self.turns()
                self.assertEqual((t["turn"], t["reason"]), ("lead", "verify-passed"))
                self.assertBlocked(self.lead_stop(), "coding-job pass f1")

    def test_verify_state_fields(self):
        self.record(pid=self.dead_pid(), ended=time.time(), ended_at="t", exit_code=0)
        got = self.state()
        for key in ("state", "tree", "exit_code", "log", "pid", "minutes", "folder", "started", "ended"):
            self.assertIn(key, got)
        self.assertEqual(got["folder"], self.folder)


class AskTest(Base):
    """긱 → 리드 묻는 글: 긱은 흐름 기록 폴더의 asks.md 에 적고 곁 단계 커밋 '<흐름> ask: <한 줄>' 로 남긴다(리드에게 직접 보내지
    않는다). 그 뒤 턴을 끝낼 수 있고, 리드 쪽 turns 는 리드 차례로 본다."""

    def asks(self):
        return self.repo.write(self.repo.folder, "asks.md", "## 1. 시각 · work\n\n무엇을 고를까\n")

    def stop(self, role="work"):
        payload = {"cwd": self.repo.gig, "last_assistant_message": "막혔다", "stop_hook_active": False,
                   "transcript_path": os.path.join(self.tmp, "none.jsonl")}
        return hook("stop", payload, "--role", role, env=self.env)

    def turns(self):
        done = subprocess.run([sys.executable, ENTRY, "turns", "--rules", RULES, "--worktree", self.repo.lead],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=self.env)
        return json.loads(done.stdout)["coding_jobs"][0]

    def test_work_gig_asks_then_may_stop_and_it_is_the_leads_turn(self):
        self.repo.to("test")
        self.assertBlocked(self.stop(), "asks.md")
        self.asks()
        git(self.repo.gig, "add", self.repo.rec("asks.md"))
        self.assertAllowed(self.bash('git commit -m "f1 ask: 무엇을 고를까"'))
        git(self.repo.gig, "commit", "-q", "-m", "f1 ask: 무엇을 고를까")
        self.assertAllowed(self.stop())
        self.repo.session("l1 gig f1", "idle")
        got = self.turns()
        self.assertEqual((got["turn"], got["last"]), ("lead", "test"))
        self.assertIn("coding-job send f1", got["action"])
        self.assertEqual(got["asked"]["title"], "f1 ask: 무엇을 고를까")
        self.assertBlocked(hook("lead-stop", {"cwd": self.repo.lead}, env=self.env), "coding-job send")
        # 긱이 그 뒤 이어 커밋하면 물음은 풀린다
        self.repo.commit("f1 run: #1 #2 구현", {"calc.py": "x = 2\n", self.repo.rec("plan.md"):
                                               PLAN.format(handling="- P1 · 고침 · 할 일 1").replace("[ ]", "[x]")})
        self.assertIsNone(self.turns()["asked"])

    def asked_and_idle(self):
        self.repo.to("test")
        self.asks()
        git(self.repo.gig, "add", self.repo.rec("asks.md"))
        git(self.repo.gig, "commit", "-q", "-m", "f1 ask: 무엇을 고를까")
        return git(self.repo.gig, "rev-parse", "HEAD").strip()

    def answered(self, sha):
        """리드가 coding-job send 로 답했다 — 흐름 기록(record.json)의 answered_ask 칸."""
        self.repo.write(self.repo.lead, ".agents/coding-jobs/.local/l1/f1/record.json", json.dumps({"answered_ask": sha}))

    def test_answered_ask_is_no_longer_the_leads_ask_turn(self):
        # 리드가 그 ask 뒤에 긱에게 답을 보냈으면 그 ask 는 리드 차례가 아니다 — 긱 쪽 상태 판정으로 넘어간다(차례 판정 한 벌)
        sha = self.asked_and_idle()
        self.repo.session("l1 gig f1", "idle")
        self.answered(sha)
        got = self.turns()
        self.assertEqual(got["asked"]["sha"], sha)
        self.assertTrue(got["answered"])
        self.assertEqual(got["turn"], "lead")
        self.assertNotIn("물었다", got["action"])  # 쉼(rest) — 긱을 깨운다
        code, err = hook("lead-stop", {"cwd": self.repo.lead}, env=self.env)
        self.assertEqual(code, 2, err)
        self.assertNotIn("물었다", err)
        # 옛 ask 에 답한 기록은 새 ask 를 풀지 않는다
        self.repo.commit("f1 ask: 또 묻는다", {self.repo.rec("asks.md"): "## 1. 시각 · work\n\n또\n"})
        got = self.turns()
        self.assertFalse(got["answered"])
        self.assertIn("물었다", got["action"])

    def test_unanswered_ask_while_the_gig_works_is_the_leads_turn(self):
        # 긱이 물음을 남기고 다른 할 일을 이어 간다(VM 요청을 기다리며 — 0.4.7) — 긱이 일하는 중이어도 리드가 답할 차례다.
        # turns·리드 턴 끝 훅·긱 멈춤 훅이 같은 답: 리드는 답할 때까지 붙잡히고, 긱은 물었으니 멈춰도 된다
        sha = self.asked_and_idle()
        for state in ("busy", "shell"):
            self.repo.session("l1 gig f1", state)
            got = self.turns()
            self.assertEqual((got["turn"], got["work"]), ("lead", "busy"), state)
            self.assertIn("coding-job send f1", got["action"])
            self.assertEqual(got["asked"]["sha"], sha)
            self.assertBlocked(hook("lead-stop", {"cwd": self.repo.lead}, env=self.env), "coding-job send")
            self.assertAllowed(self.stop())
        # 답하면 긱 쪽 상태(일하는 중 — 긱 차례)로 돌아간다
        self.answered(sha)
        got = self.turns()
        self.assertEqual(got["turn"], "work")
        self.assertAllowed(hook("lead-stop", {"cwd": self.repo.lead}, env=self.env))

    def test_prompt_is_not_rest_and_shows_what_waits(self):
        # 긱(또는 긱의 하위 에이전트)이 확인 창에 걸리면 등록 파일 status 가 waiting — 쉼이 아니라 긱 차례에서 창을 기다림
        sha = self.asked_and_idle()
        self.answered(sha)
        self.repo.session("l1 gig f1", "waiting", waiting_for="permission prompt")
        got = self.turns()
        self.assertEqual(got["work"], "waiting")
        self.assertEqual(got["turn"], "work")
        self.assertEqual(got["waiting_for"]["work"], "permission prompt")
        self.assertAllowed(hook("lead-stop", {"cwd": self.repo.lead}, env=self.env))
        # 답하지 않은 ask 라도 창에 걸려 있으면 창이 먼저(보낸 글은 창 뒤에 쌓인다)
        self.answered("0" * 40)
        self.assertEqual(self.turns()["turn"], "work")

    def asked_after_review_then_rebased(self):
        """plan → plan-review-ask → plan-review → plan(다시) → ask → rebase(바탕 올리기 기록 빈 커밋)."""
        self.repo.to("handled")
        self.asks()
        git(self.repo.gig, "add", self.repo.rec("asks.md"))
        git(self.repo.gig, "commit", "-q", "-m", "f1 ask: 무엇을 고를까")
        sha = git(self.repo.gig, "rev-parse", "HEAD").strip()
        self.repo.commit("f1 rebase: aaaaaaa → bbbbbbb")
        return sha

    def test_rebase_record_does_not_hide_the_ask(self):
        # 바탕 올리기 기록은 단계가 아니다 — 그 앞의 ask 가 그대로 리드 차례(답하기)이고 설계 검토를 다시 열라고 하지 않는다
        sha = self.asked_after_review_then_rebased()
        self.repo.session("l1 gig f1", "idle")
        got = self.turns()
        self.assertEqual((got["turn"], got["last"]), ("lead", "plan"))
        self.assertEqual(got["asked"]["sha"], sha)
        self.assertIn("coding-job send f1", got["action"])
        self.assertNotIn("coding-job review", got["action"])
        code, err = hook("lead-stop", {"cwd": self.repo.lead}, env=self.env)
        self.assertEqual(code, 2, err)
        self.assertIn("coding-job send", err)
        self.assertNotIn("coding-job review", err)
        self.assertAllowed(self.stop())  # 긱 멈춤 훅도 같은 답 — 물었으니 멈춰도 된다

    def test_answered_ask_and_prompt_hold_after_rebase(self):
        sha = self.asked_after_review_then_rebased()
        self.answered(sha)
        self.repo.session("l1 gig f1", "idle")
        got = self.turns()
        self.assertTrue(got["answered"])
        self.assertEqual(got["turn"], "lead")
        self.assertNotIn("물었다", got["action"])
        self.assertNotIn("coding-job review", got["action"])  # 검토는 이미 했다 — 다시 plan 은 일하는 단계
        self.repo.session("l1 gig f1", "waiting", waiting_for="input needed")
        got = self.turns()
        self.assertEqual((got["turn"], got["waiting_for"]["work"]), ("work", "input needed"))
        self.assertAllowed(hook("lead-stop", {"cwd": self.repo.lead}, env=self.env))

    def test_plan_again_after_review_is_work_not_review(self):
        # 설계 검토 뒤 다시 낸 plan(지적 처리)은 검토를 기다리는 설계가 아니다 — 쉬면 깨울 차례(rest), 긱은 시험·구현으로 이어 간다
        self.repo.to("handled")
        self.repo.session("l1 gig f1", "idle")
        got = self.turns()
        self.assertEqual(got["turn"], "lead")
        self.assertNotIn("coding-job review", got["action"])
        self.assertBlocked(self.stop(), "이어 가거나")

    def test_rebase_record_after_done_keeps_check(self):
        self.repo.to("done")
        self.repo.commit("f1 rebase: aaaaaaa → bbbbbbb")
        self.repo.session("l1 gig f1", "idle")
        got = self.turns()
        self.assertEqual((got["turn"], got["last"]), ("lead", "done"))
        self.assertIn("coding-job check f1", got["action"])

    def test_ask_needs_the_asks_file_and_is_allowed_in_the_pause(self):
        self.repo.to("plan-review-ask")
        self.assertBlocked(self.bash('git commit -m "f1 ask: 빈 물음"'), "asks.md")
        self.asks()
        git(self.repo.gig, "add", self.repo.rec("asks.md"))
        self.assertAllowed(self.bash('git commit -m "f1 ask: 검토 중 물음"'))

    def test_leftover_file_cannot_lock_the_review_gig(self):
        """작업 긱이 남긴 추적 안 된 파일이 있어도 리뷰 긱은 묻는 글(asks.md 만 올린 ask 커밋)로 리드에게 닿고 멈출 수 있다 — 커밋 훅과
        멈춤 훅이 서로 막던 교착(리뷰 긱). plan-review 커밋의 깨끗함 판정은 그대로다."""
        self.repo.to("plan-review-ask")
        self.repo.write(self.repo.folder, "reviewers/behavior.md", "작업 긱이 남긴 것\n")  # 커밋 안 된 남의 파일
        self.repo.write(self.repo.folder, "plan-review.md", "## 지적\n\n- 없음\n")
        git(self.repo.gig, "add", self.repo.rec("plan-review.md"))
        self.assertBlocked(self.bash('git commit -m "f1 plan-review: 검토"', role="review"), "reviewers/behavior.md")
        git(self.repo.gig, "restore", "--staged", self.repo.rec("plan-review.md"))
        stopped = self.stop(role="review")
        self.assertBlocked(stopped, "ask")  # 멈추지 못하되, 남은 파일과 묻는 길을 알려 준다
        self.assertIn("reviewers/behavior.md", stopped[1])
        self.asks()
        self.assertAllowed(self.bash("git add %s" % self.repo.rec("asks.md"), role="review"))
        git(self.repo.gig, "add", self.repo.rec("asks.md"))
        self.assertAllowed(self.bash('git commit -m "f1 ask: 작업 긱이 남긴 파일 때문에 커밋할 수 없다"', role="review"))
        self.assertBlocked(self.bash('git commit -a -m "f1 ask: 다 싣기"', role="review"), "asks.md")  # 더 싣는 꼴은 안 된다
        git(self.repo.gig, "commit", "-q", "-m", "f1 ask: 작업 긱이 남긴 파일 때문에 커밋할 수 없다")
        self.assertAllowed(self.stop(role="review"))  # 물었으니 멈춘다 — 리드 차례
        self.repo.session("l1 gig f1 review", "idle")
        self.repo.session("l1 gig f1", "idle")
        self.assertEqual(self.turns()["turn"], "lead")

    def test_review_gig_may_write_and_commit_only_the_asks(self):
        self.repo.to("plan-review-ask")
        path = os.path.join(self.repo.folder, "asks.md")
        self.assertAllowed(self.edit(path, role="review"))
        self.assertAllowed(self.bash("echo x > %s" % path, role="review"))
        self.assertAllowed(self.bash("git add %s" % path, role="review"))
        self.asks()
        git(self.repo.gig, "add", self.repo.rec("asks.md"))
        self.assertAllowed(self.bash('git commit -m "f1 ask: 범위가 모호하다"', role="review"))
        self.repo.write(self.repo.gig, "other.py", "x")
        git(self.repo.gig, "add", "other.py")
        self.assertBlocked(self.bash('git commit -m "f1 ask: 또"', role="review"), "other.py")
        git(self.repo.gig, "reset", "-q", "other.py")
        os.remove(os.path.join(self.repo.gig, "other.py"))
        git(self.repo.gig, "commit", "-q", "-m", "f1 ask: 범위가 모호하다")
        self.assertAllowed(self.stop(role="review"))


def stop_module():
    """guard 의 턴 끝 판정(시험 프로세스 안에서 불러온다)."""
    if SCRIPTS not in sys.path:
        sys.path.insert(0, SCRIPTS)
    from guard.libs import stop as module
    return module


def turn_table():
    import importlib.util
    spec = importlib.util.spec_from_file_location("turn_table", os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                                              "turn_table.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TurnTableTest(unittest.TestCase):
    """차례 판정의 경우 표(turn_table.py — 칸 하나 = 한 줄)를 판정 한 벌(stop.judge)과 긱 멈춤 판정(stop.gig_block)에 돌린다.
    리드 턴 끝 훅은 turns 의 lead 줄 그대로라 차례 칸이 곧 그 답이다. 구멍이 드러나면 표에 줄을 더한다."""

    def test_every_cell(self):
        stop, table, r = stop_module(), turn_table(), rules()
        cases = table.cases()
        self.assertGreater(len(cases), 300)
        for name, view, want in cases:
            with self.subTest(cell=name):
                got = stop.judge(r, view)
                reason = "prompt" if got["prompt"] else got["reason"]
                self.assertEqual((got["turn"], reason, got["then"]), (want["turn"], want["reason"], want["then"]))
                self.assertEqual(got["prompt"] is not None, reason == "prompt")
                text = stop.action_text(r, got, "f1", view["verify"])
                if got["turn"] == "lead":
                    self.assertTrue(text)
                self.assertDoable(view, got)
                gig_side = dict(view, answered=False, paused=False, stale=False, verify=None)
                for role, key in (("work", "work_stop"), ("review", "review_stop")):
                    if view[role] == "absent":
                        self.assertEqual(want[key], "-")
                        continue
                    kind = stop.gig_block(r, role, gig_side, lambda: True)
                    self.assertEqual("yes" if kind is None else "no", want[key], role)

    def assertDoable(self, view, got):
        """원칙 (마) — 리드가 할 수 없는 명령을 가리키지 않는다."""
        names = [s["step"] for s in view["steps"]]
        main = [n for n in names if n not in ("ask", "rebase")]
        for reason in (got["reason"], got["then"]):
            if reason in ("plan", "plan-busy"):
                self.assertNotIn("plan-review-ask", names)  # 이미 연 설계 검토를 또 열라 하지 않는다
            if reason == "plan-review":
                self.assertIn("plan-review", names)
            if reason in ("rest", "ask"):
                self.assertNotEqual(view["work"], "absent")  # 없는 긱에게 보내라 하지 않는다
            if reason in ("review-rest", "ask-review"):
                self.assertNotEqual(view["review"], "absent")
            if reason in ("done", "pass", "pass-stale"):
                self.assertEqual(main[-1], reason.split("-")[0])
        if got["reason"] in ("plan", "done", "pass", "pass-stale", "plan-review") and got["turn"] == "lead":
            # review·check·merge 는 작업 긱이, resume 은 리뷰 긱이 쉬어야 돈다 — 일하는 동안 가리키지 않는다(--wait 꼴만)
            who = "review" if got["reason"] == "plan-review" and view["review"] != "absent" else "work"
            if got["reason"] != "plan-review" or who == "review":
                self.assertNotEqual(view[who], "busy")

    def test_reported_0_4_9(self):
        """0.4.9: req·plan·ask(답함) — 답을 받은 긱이 일하는 동안 turn=work·action=null 로 남아 아무도 review 를 열지
        않았고, 긱은 step test 가 'plan-review 커밋 없음'으로 거절되자 다시 ask 를 냈다."""
        stop, r = stop_module(), rules()
        steps = [{"sha": "%040x" % i, "step": s} for i, s in enumerate(["req", "plan", "ask"], 1)]
        busy = {"steps": steps, "work": "busy", "review": "absent", "answered": True}
        got = stop.judge(r, busy)
        self.assertEqual((got["turn"], got["reason"]), ("lead", "plan-busy"))
        self.assertIn("coding-job review f1 --wait", stop.action_text(r, got, "f1"))
        got = stop.judge(r, dict(busy, work="idle"))
        self.assertEqual((got["turn"], got["reason"]), ("lead", "plan"))
        # 다시 물으면(답 안 함) 답하기가 먼저이고 할 일 글에 남은 리드 몫(설계 검토 열기)을 싣는다
        again = dict(busy, steps=steps + [{"sha": "f" * 40, "step": "ask"}], answered=False)
        text = stop.action_text(r, stop.judge(r, again), "f1")
        self.assertIn("coding-job send f1", text)
        self.assertIn("답한 뒤 리드 몫: coding-job review f1", text)
        # step test 의 거절 글이 '묻지 말고 기다린다'를 알린다(설계를 낸 뒤 — req 뿐일 때는 아니다)
        problems = stop.flowrules.chain_problems(r, ["req", "plan"], "test")
        self.assertTrue(any("묻지 말고 턴을 끝내 기다린다" in p for p in problems), problems)
        self.assertFalse(any("묻지 말고" in p for p in stop.flowrules.chain_problems(r, ["req"], "test")))


class SizeTurnTest(unittest.TestCase):
    """작은 흐름(req 의 size small)은 plan 뒤 리드가 설계 검토를 열지 않는다(작업 긱이 이어 간다). small 을 거쳐 normal 로
    올린 흐름(size 커밋)은 설계 검토 전이면 리드 몫 upsize(coding-job review)."""

    def view(self, names, work="idle", small=True):
        steps = []
        for i, s in enumerate(names, 1):
            one = {"sha": "%040x" % i, "step": s}
            if s == "req" and small:
                one["size"] = "small"
            if s == "size":
                one["size"] = "normal"
            steps.append(one)
        return {"steps": steps, "work": work, "review": "absent"}

    def test_small_plan_is_work_turn(self):
        stop, r = stop_module(), rules()
        got = stop.judge(r, self.view(["req", "plan"], work="busy"))
        self.assertEqual(got["turn"], "work")
        got = stop.judge(r, self.view(["req", "plan"], small=False))
        self.assertEqual((got["turn"], got["reason"]), ("lead", "plan"))

    def test_upsized_asks_lead_to_open_review(self):
        stop, r = stop_module(), rules()
        got = stop.judge(r, self.view(["req", "plan", "test", "run", "size"]))
        self.assertEqual((got["turn"], got["reason"]), ("lead", "upsize"))
        self.assertIn("coding-job review f1", stop.action_text(r, got, "f1"))
        got = stop.judge(r, self.view(["req", "plan", "test", "size"], work="busy"))
        self.assertEqual(got["turn"], "work")


class UnreachedTurnTest(unittest.TestCase):
    """계정 어긋남(stale)인데 긱 기기에 닿지 못해 reauth·pause 가 밀렸으면(unreached) 리드 차례가 아니라 none 에 까닭
    unreached(턴을 막지 않고 알리기만). 표시는 그 기기의 사실(facts.json 의 at)이 그 뒤에 새로 쓰이면 죽는다."""

    def test_stale_and_unreached_is_none_with_a_note(self):
        stop, r = stop_module(), rules()
        view = {"steps": [{"sha": "1" * 40, "step": "req"}], "work": "busy", "review": "absent", "stale": True}
        got = stop.judge(r, view)
        self.assertEqual((got["turn"], got["reason"]), ("lead", "reauth"))
        got = stop.judge(r, dict(view, unreached=True))
        self.assertEqual((got["turn"], got["reason"]), ("none", "unreached"))
        text = stop.action_text(r, got, "f1", None, {"command": "pause", "machine": "m1"})
        self.assertIn("coding-job pause f1", text)
        self.assertIn("m1", text)
        # stale 이 아니면 표시만으로는 바뀌지 않는다
        got = stop.judge(r, dict(view, stale=False, unreached=True))
        self.assertNotEqual(got["reason"], "unreached")

    def test_mark_dies_when_the_machine_is_seen_again(self):
        stop = stop_module()
        mark = {"time": 100.0, "command": "reauth", "machine": "m1"}
        self.assertEqual(stop.held_back({"unreached": mark}, None), mark)
        self.assertEqual(stop.held_back({"unreached": mark}, 99.0), mark)
        self.assertIsNone(stop.held_back({"unreached": mark}, 101.0))
        self.assertIsNone(stop.held_back({}, None))
        self.assertIsNone(stop.held_back({"unreached": {"time": "x"}}, None))


class ProbeTest(Base):
    """probe — 긱이 있는 기기에서 긱 쪽 사실만 모아 낸다(리드 쪽 기록·마더 지문은 보지 않는다). 다른 기기의 긱은 coding-job 이
    접두 너머로 부르고, 받은 것을 리드 쪽 긱 기록 자리의 facts.json 에 둔다 — turns 는 그 기록으로 그 긱의 차례를 가린다."""

    def probe(self, *extra):
        done = subprocess.run([sys.executable, ENTRY, "probe", "--rules", RULES, "--worktree", self.repo.gig,
                               "--home", self.repo.home] + list(extra),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, env=self.env)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_probe_tells_the_gig_side(self):
        self.repo.to("done")
        self.repo.session("l1 gig f1", "busy")
        sid = "11111111-2222-3333-4444-555555555555"
        talk = os.path.join(self.repo.home, "projects", "x", sid + ".jsonl")
        os.makedirs(os.path.dirname(talk))
        with open(talk, "w") as f:
            f.write("{}\n{}\n")
        got = self.probe("--session", "work=" + sid)
        self.assertEqual((got["flow"], got["lead"], got["work"], got["review"]), ("f1", "l1", "busy", "absent"))
        self.assertEqual(got["tip"], git(self.repo.gig, "rev-parse", "HEAD"))
        self.assertEqual([s["step"] for s in got["steps"]][-1], "done")
        self.assertEqual(got["transcript"], {"work": 6, "review": None})
        self.assertIsNone(got["rebase"])
        self.assertIsNone(got["verify"])

    def holder(self, own_group):
        """긱 claude 구실 프로세스 — 자식 하나를 띄워 둔다. own_group 이면 자식이 제 프로세스 묶음에서 돈다(Bash 도구가 명령을 도는
        모양), 아니면 부모 묶음에 붙은 자식(MCP 서버·caffeinate 의 모양)."""
        code = ("import subprocess, sys, time\n"
                "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], start_new_session=%s)\n"
                "print('ready', flush=True)\n"
                "time.sleep(60)\n" % own_group)
        proc = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, universal_newlines=True)
        self.addCleanup(lambda: (proc.terminate(), proc.wait()))
        self.assertEqual(proc.stdout.readline().strip(), "ready")
        return proc.pid

    def test_probe_tells_whether_the_gig_runs_a_command(self):
        self.repo.to("test")
        self.repo.session("l1 gig f1", "busy", pid=self.holder(False))
        self.assertEqual(self.probe()["command"], {"work": False, "review": None})  # 늘 붙은 자식(같은 묶음)은 명령이 아니다

    def test_a_child_in_its_own_group_is_a_running_command(self):
        # 세션 등록은 긱 하나만 둔다 — 같은 이름의 등록이 둘이면 어느 것을 먼저 읽을지 정해지지 않는다
        self.repo.to("test")
        self.repo.session("l1 gig f1", "busy", pid=self.holder(True))
        self.assertEqual(self.probe()["command"]["work"], True)  # 제 묶음에서 도는 자식 — Bash 도구의 명령(앞·뒤 모두)

    def test_shell_status_is_a_running_command(self):
        self.repo.to("test")
        self.repo.session("l1 gig f1", "shell", pid=self.holder(False))
        got = self.probe()
        self.assertEqual((got["work"], got["command"]["work"]), ("busy", True))

    def test_turns_reads_the_facts_of_a_far_gig(self):
        self.repo.to("done")
        self.repo.session("l1 gig f1", "idle")
        facts = self.probe()
        local = os.path.join(self.repo.lead, ".agents", "coding-jobs", ".local", "l1", "f2")
        os.makedirs(local)
        with open(os.path.join(local, "record.json"), "w") as f:
            json.dump({"flow": "f2", "lead": "l1", "machine": "far", "root": "/far/repo",
                       "worktree": "/far/lead-gig-f2", "branch": "gig/l1/f2", "folder": ".agents/coding-jobs/l1/f2",
                       "gigs": {"work": {"fingerprint": None}}}, f)
        done = subprocess.run([sys.executable, ENTRY, "turns", "--rules", RULES, "--worktree", self.repo.lead,
                               "--flow", "f2"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, env=self.env)
        got = json.loads(done.stdout)["coding_jobs"]
        self.assertEqual([(t["flow"], t["machine"], t["turn"], t["work"]) for t in got], [("f2", "far", "none", "unknown")])
        facts.update(flow="f2", worktree="/far/lead-gig-f2")
        with open(os.path.join(local, "facts.json"), "w") as f:
            json.dump(dict(facts, at=time.time()), f)
        done = subprocess.run([sys.executable, ENTRY, "turns", "--rules", RULES, "--worktree", self.repo.lead,
                               "--flow", "f2"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, env=self.env)
        got = json.loads(done.stdout)["coding_jobs"][0]
        self.assertEqual((got["flow"], got["machine"], got["last"], got["turn"], got["work"], got["worktree"]),
                         ("f2", "far", "done", "lead", "idle", "/far/lead-gig-f2"))
        self.assertIn("coding-job check f2", got["action"])


class SourceTest(unittest.TestCase):
    def sources(self):
        for base, dirs, files in os.walk(PACKAGE_DIR):
            dirs[:] = [d for d in dirs if d not in ("tests", "__pycache__")]
            for name in files:
                if name.endswith((".py", ".json")):
                    with open(os.path.join(base, name), encoding="utf-8") as f:
                        yield os.path.join(base, name), f.read()

    def test_alone(self):
        for path, text in self.sources():
            if path.endswith("hooks.json"):
                continue
            for other in SIBLINGS + ("agents", "tasks", "place"):
                self.assertIsNone(re.search(r"^\s*(from|import)\s+%s\b" % re.escape(other), text, re.M), path)
                self.assertNotRegex(text, r"['\"/]%s/main\.py" % re.escape(other), path)
            self.assertNotIn("send-keys", text, path)
            self.assertNotRegex(text, r"terminal['\"]?,?\s*['\"]?send", path)

    def test_no_skill_and_readme(self):
        self.assertFalse(os.path.exists(os.path.join(PACKAGE_DIR, "SKILL.md")))
        with open(os.path.join(PACKAGE_DIR, "README.md"), encoding="utf-8") as f:
            self.assertTrue(f.readline().startswith("이 패키지는"))

    def test_hooks_json(self):
        self.assertFalse(os.path.exists(os.path.join(PACKAGE_DIR, "hooks")))
        with open(os.path.join(PLUGIN_ROOT, "src", "hooks", "hooks.json"), encoding="utf-8") as f:
            data = json.load(f)
        command = data["hooks"]["Stop"][0]["hooks"][0]["command"]
        self.assertIn("lead-stop", command)
        self.assertIn("${CLAUDE_PLUGIN_ROOT}/src/scripts/guard/main.py", command)
        pre = data["hooks"]["PreToolUse"][0]
        self.assertEqual(pre["matcher"], "Bash")
        self.assertEqual([h["command"].split()[-3] for h in pre["hooks"]], ["lead-pre-tool"])  # 명령 규칙 훅은 agents 로 옮겼다
        self.assertNotIn("rules-pre-tool", json.dumps(data))


class HookEntryTest(Base):
    """판을 되돌려 훅 줄이 코드보다 새 판이면 — 훅 꼴 이름·훅 입구의 모르는 옵션은 종료 0(모든 도구를 막지 않는다). 옛 명령 규칙 훅 줄
    (rules-pre-tool — agents command_rules 로 옮기기 전 판)도 같은 길로 지나간다(반영 전에 떠 있던 세션)."""

    def run_entry(self, argv, raw="{}"):
        return subprocess.run([sys.executable, ENTRY] + argv, input=raw, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, env=self.env, cwd=self.tmp)

    def test_unknown_hook_entry_passes(self):
        for name in ("rules-pre-tool", "rules-post-tool", "some-pre-tool", "new-stop"):
            with self.subTest(name=name):
                payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": "gradlew --stop"}, "cwd": self.tmp})
                done = self.run_entry([name], payload)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertIn(name, done.stderr)
                self.assertIn("모르는 훅 입구", done.stderr)
        self.assertEqual(self.run_entry(["nonsense"], "").returncode, 2)

    def test_unknown_hook_option_passes(self):
        for argv in (["lead-pre-tool", "--rules", RULES, "--new-option", "v"], ["lead-stop", "--rules", RULES, "--new-flag"],
                     ["lead-pre-tool"], ["pre-tool", "--role", "work", "--rules", RULES, "--new-flag"],
                     ["pre-tool", "--role", "new-role", "--rules", RULES], ["stop", "--role", "work", "--rules", RULES, "--x"]):
            with self.subTest(argv=argv):
                done = self.run_entry(argv)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertTrue(done.stderr.strip(), argv)
        self.assertEqual(self.run_entry(["turns", "--new-flag"], "").returncode, 2)  # 훅이 아닌 읽기 명령은 쓰는 법 그대로


# 같은 시험을 띄울 때의 표지(--gig-worktree)를 실은 훅 줄로 다시 — 표지가 정상 꼴(작업 경로·하위 폴더·리뷰 긱·리베이스 중)을
# 바꾸지 않는다.
class AnchoredChainTest(ChainTest):
    ANCHOR = True


class AnchoredReviewGigTest(ReviewGigTest):
    ANCHOR = True


class AnchoredBlockedGitTest(BlockedGitTest):
    ANCHOR = True


class AnchoredEditTest(EditTest):
    ANCHOR = True


class AnchoredBashWriteTest(BashWriteTest):
    ANCHOR = True


class AnchoredWrappedGitTest(WrappedGitTest):
    ANCHOR = True


class AnchoredFlowRebaseTest(FlowRebaseTest):
    ANCHOR = True


if __name__ == "__main__":
    unittest.main()
