"""영향 검사(.agents/tools/impact.py · test.sh impact)의 범위 계산 시험.

범위 계산(impact.targets)은 이 저장소의 실제 시험 폴더 배치를 두고 바뀐 파일 목록만 바꿔 본다(파일을 고치지 않는다).
끝에서 끝(test.sh impact --base)은 가짜 플러그인 하나를 둔 임시 git 저장소에서 차례 실행(--serial)으로 돈다.
"""
import importlib.util
import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(HERE))))
TOOLS = os.path.join(ROOT, ".agents", "tools")


def load(name):
    spec = importlib.util.spec_from_file_location("impact_test_" + name, os.path.join(TOOLS, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


impact = load("impact")

TASKS = ["tasks/carry", "tasks/history", "tasks/progress", "tasks/requirements", "tasks/task"]
RUNBOOK_CASES = ["runbook/keep_task_in_step_with_flow", "runbook/open_flow_from_task"]
CODING_TOOLS = ["coding-tools/coding_job", "coding-tools/gig", "coding-tools/guard", "coding-tools/inspect_",
                "coding-tools/libs", "coding-tools/merge", "coding-tools/review"]


DEV = os.path.isfile(os.path.join(TOOLS, "structure.py"))  # 개발 저장소(공개판엔 구조 검사·저장소 도구 시험·훅 시험이 없다)


@unittest.skipUnless(DEV, "기대값이 개발 저장소의 시험 폴더 배치(install·kit·훅 시험 포함)에 묶여 있다 — 공개판은 MissingFoldersTest 가 본다")
class TargetsTest(unittest.TestCase):
    def targets(self, *files):
        found, _notes = impact.targets(ROOT, list(files))
        return sorted(found)

    def test_nothing_changed_runs_no_test_folder(self):
        self.assertEqual(self.targets(), [])

    def test_package_code_runs_itself_and_its_callers_transitively(self):
        """place machines 는 workspace 가, workspace 는 agents agent 가 진짜로 부른다(agent 시험은 진짜 place workspace 를 쓴다)."""
        self.assertEqual(self.targets("plugins/place/src/scripts/machines/libs/settings.py"),
                         ["agents/agent", "place/machines", "place/workspace"])

    def test_callee_in_same_plugin_runs_the_weaver(self):
        self.assertEqual(self.targets("plugins/agents/src/scripts/worker_thread/main.py"),
                         ["agents/agent", "agents/worker_thread"])

    def test_package_nobody_calls_runs_only_itself(self):
        self.assertEqual(self.targets("plugins/agents/src/scripts/command_rules/libs/rules.py"), ["agents/command_rules"])
        self.assertEqual(self.targets("plugins/duties/src/scripts/duty/main.py"), ["duties/duty"])

    def test_weaver_called_from_runbook_runs_runbook_cases(self):
        self.assertEqual(self.targets("plugins/tasks/src/scripts/progress/main.py"),
                         ["runbook/keep_task_in_step_with_flow", "runbook/open_flow_from_task", "tasks/progress", "tasks/task"])

    def test_guard_runs_repo_hook_tests(self):
        """이 저장소 훅(.claude/hooks)이 guard 의 libs 를 불러 쓴다."""
        self.assertEqual(self.targets("plugins/coding-tools/src/scripts/guard/libs/shell.py"),
                         sorted(["coding-tools/guard", "coding-tools/coding_job", "hooks"] + RUNBOOK_CASES))

    def test_plugin_libs_runs_whole_plugin_and_outside_callers(self):
        self.assertEqual(self.targets("plugins/tasks/src/scripts/libs/paths.py"), sorted(TASKS + RUNBOOK_CASES))
        self.assertEqual(self.targets("plugins/place/src/scripts/libs/errors.py"),
                         ["agents/agent", "place/machines", "place/project", "place/workspace"])

    def test_plugin_wide_files_run_whole_plugin(self):
        """규칙·프리셋·조절 값·스킬·훅 묶음·plugin.json 은 플러그인 한 자리 — 그 플러그인 전부(와 밖에서 부르는 쪽)."""
        whole = sorted(CODING_TOOLS + RUNBOOK_CASES + ["hooks"])
        for rel in ("plugins/coding-tools/src/rules/coding-job.json", "plugins/coding-tools/src/.env.test",
                    "plugins/coding-tools/src/skills/coding-job/SKILL.md", "plugins/coding-tools/src/hooks/hooks.json"):
            self.assertEqual(self.targets(rel), whole, rel)
        self.assertEqual(self.targets("plugins/coding-tools/.claude-plugin/plugin.json"), sorted(whole + ["install"]))

    def test_test_only_change_runs_that_folder_only(self):
        self.assertEqual(self.targets("plugins/agents/test/scripts/agent/test_look.py"), ["agents/agent:look"])
        self.assertEqual(self.targets("plugins/place/test/scripts/machines/test_machines.py"), ["place/machines"])
        self.assertEqual(self.targets("plugins/coding-tools/test/scripts/coding_job/fake-claude"), ["coding-tools/coding_job"])

    def test_plugin_docs_run_no_test_folder(self):
        """플러그인 꼭대기 문서·개발 기록은 시험이 읽지 않는다(구조 검사만). 패키지 README·스킬 문서는 시험이 읽으니 여기 들지 않는다."""
        for rel in ("plugins/agents/README.md", "plugins/agents/AGENTS.md", "plugins/agents/CLAUDE.md",
                    "plugins/agents/.agents/decisions.md", "plugins/tasks/.agents/todo/x.md"):
            self.assertEqual(self.targets(rel), [], rel)
        self.assertEqual(self.targets("plugins/coding-tools/src/scripts/review/README.md"),
                         sorted(["coding-tools/review", "coding-tools/coding_job"] + RUNBOOK_CASES))

    def test_repo_docs_run_no_test_folder(self):
        for rel in ("README.md", "AGENTS.md", "CLAUDE.md", "LICENSE", ".gitignore", ".agents/decisions.md",
                    ".agents/rules/plugin-structure.md", ".agents/guides/real-run.md", ".agents/todo/x.md",
                    ".agents/tools/in_test.sh"):
            self.assertEqual(self.targets(rel), [], rel)

    def test_repo_tools_run_their_own_tests(self):
        table = {
            ".agents/tools/structure.py": ["kit/structure"],
            ".agents/tools/bundle_hooks.py": ["kit/bundle_hooks", "kit/structure"],
            ".agents/tools/import_check.py": ["kit/import_check"],
            ".agents/tools/test.sh": ["kit/test_sh"],
            ".agents/tools/impact.py": ["kit/test_sh"],
            ".agents/tools/publish/scope.txt": ["kit/publish"],
            ".agents/tools/tests/publish/test_publish.py": ["kit/publish"],
            ".agents/tools/tests/install/test_install.py": ["install"],
            "install.sh": ["install"],
            ".claude/hooks/bash_guard.py": ["hooks"],
            ".claude/settings.json": ["hooks"],
        }
        for rel, want in table.items():
            self.assertEqual(self.targets(rel), sorted(want), rel)

    def test_data_files_read_across_plugins(self):
        """모음 목록은 install 시험과 agents agent·agent-home 시험이, agent-home 프리셋은 install 시험이 읽는다."""
        self.assertEqual(self.targets(".claude-plugin/marketplace.json"), ["agents/agent", "agents/agent_home", "install"])
        self.assertIn("install", self.targets("plugins/agents/src/presets/agent-home.json"))

    def test_runbook_hook_declarations_run_bundle_tests(self):
        self.assertIn("kit/bundle_hooks", self.targets("plugins/runbook/src/scripts/open_flow_from_task/hooks.json"))
        self.assertIn("kit/bundle_hooks", self.targets("plugins/runbook/src/hooks/hooks.json"))

    def test_shared_test_setup_runs_everything(self):
        for rel in ("conftest.py", ".agents/tools/requirements-test.txt"):
            found, notes = impact.targets(ROOT, [rel])
            self.assertEqual(found, [impact.FULL], rel)
            self.assertTrue(notes, rel)

    def test_unknown_place_runs_everything(self):
        found, notes = impact.targets(ROOT, ["somewhere/new.py"])
        self.assertEqual(found, [impact.FULL])
        self.assertTrue(any("somewhere/new.py" in n for n in notes), notes)

    def test_new_package_without_tests_runs_whole_plugin(self):
        found, _ = impact.targets(ROOT, ["plugins/duties/src/scripts/newpkg/main.py"])
        self.assertEqual(found, ["duties/duty"])

    def test_union_of_several_changes(self):
        self.assertEqual(self.targets("plugins/duties/src/scripts/duty/main.py", "README.md",
                                      "plugins/agents/test/scripts/notify/test_notify.py"),
                         ["agents/notify", "duties/duty"])

    def test_group_table_narrows_source_changes(self):
        """agent 시험의 묶음 표(groups.json) — 표에 있는 소스는 그 묶음과 늘 도는 묶음만, 없는 소스는 폴더 전부."""
        self.assertEqual(self.targets("plugins/agents/src/scripts/agent/libs/worktree.py"),
                         ["agents/agent:adopted", "agents/agent:move_worktree", "agents/agent:source"])
        self.assertEqual(self.targets("plugins/agents/src/scripts/agent/commands/look.py"),
                         ["agents/agent:look", "agents/agent:source"])
        self.assertEqual(self.targets("plugins/agents/src/scripts/agent/main.py"), ["agents/agent"])

    def test_group_table_narrows_callee_changes(self):
        """callees 에 있는 아래 패키지는 그 묶음만, 없는 것(worker_thread)은 폴더 전부."""
        self.assertEqual(self.targets("plugins/agents/src/scripts/notify/main.py"),
                         ["agents/agent:agent_notify", "agents/notify"])

    def test_group_file_brings_its_importers(self):
        """다른 묶음 파일이 가져다 쓰는 묶음 파일은 그 묶음들까지, 거슬러 끝까지(test_watch 를 fail·far·parent 가, test_far 를 reach 가)."""
        self.assertEqual(self.targets("plugins/agents/test/scripts/agent/test_far.py"),
                         ["agents/agent:far", "agents/agent:reach"])
        self.assertEqual(self.targets("plugins/agents/test/scripts/agent/test_watch.py"),
                         ["agents/agent:fail", "agents/agent:far", "agents/agent:parent", "agents/agent:reach",
                          "agents/agent:watch"])

    def test_shared_helper_runs_whole_folder(self):
        self.assertEqual(self.targets("plugins/agents/test/scripts/agent/agent_base.py"), ["agents/agent"])

    def test_group_and_whole_folder_merge_to_folder(self):
        self.assertEqual(self.targets("plugins/agents/test/scripts/agent/test_look.py",
                                      "plugins/agents/src/scripts/agent/main.py"), ["agents/agent"])

    def test_group_table_matches_files(self):
        """묶음 열쇠 = 시험 파일 test_<묶음>.py 들, sources 의 경로는 다 있는 소스, 묶음 이름은 다 groups 에 있다."""
        folder = os.path.join(ROOT, "plugins", "agents", "test", "scripts", "agent")
        src = os.path.join(ROOT, "plugins", "agents", "src", "scripts", "agent")
        table = impact.groups_of(ROOT, "agents", "agent")
        names = set(table["groups"])
        files = {f[len("test_"):-len(".py")] for f in os.listdir(folder) if f.startswith("test_") and f.endswith(".py")}
        self.assertEqual(names, files)
        for name in table.get("always", []):
            self.assertIn(name, names)
        for rel, picked in table["sources"].items():
            self.assertTrue(os.path.isfile(os.path.join(src, rel)), rel)
            self.assertLessEqual(set(picked), names, rel)
        for callee, picked in table["callees"].items():
            self.assertTrue(os.path.isdir(os.path.join(ROOT, "plugins", "agents", "src", "scripts", callee)), callee)
            self.assertLessEqual(set(picked), names, callee)

    @unittest.skipUnless(os.path.isfile(os.path.join(TOOLS, "structure.py")), "구조 검사가 없는 꼭대기(공개판)")
    def test_weavers_match_structure_check(self):
        """부르는 관계의 정본은 구조 검사의 WEAVERS(경계 3) — 영향 계산의 표가 어긋나면 기대는 쪽을 놓친다."""
        self.assertEqual(impact.WEAVERS, load("structure").WEAVERS)


class MissingFoldersTest(unittest.TestCase):
    """시험 폴더가 없는 대상(공개판의 install·kit·훅 시험)은 고르지 않는다 — test.sh 가 없는 대상으로 멈추지 않게."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        os.makedirs(os.path.join(self.root, "plugins", "agents", "test", "scripts", "agent"))
        os.makedirs(os.path.join(self.root, "plugins", "runbook", "test", "scripts", "open_flow_from_task"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_marketplace_without_install_tests(self):
        found, _ = impact.targets(self.root, [".claude-plugin/marketplace.json"])
        self.assertEqual(found, ["agents/agent"])

    def test_runbook_hooks_without_kit_tests(self):
        found, _ = impact.targets(self.root, ["plugins/runbook/src/hooks/hooks.json"])
        self.assertEqual(found, ["runbook/open_flow_from_task"])


class ChangedFilesTest(unittest.TestCase):
    """바뀐 파일 = 기준과 HEAD 의 갈림점 대비 작업본(커밋·스테이지·고침·지움·새 파일, 옮김은 두 쪽 다)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "t@t")
        self.git("config", "user.name", "t")
        for rel in ("a.txt", "b.txt", "c.txt", "d.txt"):
            self.write(rel, rel)
        self.git("add", "-A")
        self.git("commit", "-qm", "base")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        return subprocess.run(["git", "-C", self.root] + list(args), check=True, stdout=subprocess.PIPE,
                              universal_newlines=True).stdout

    def write(self, rel, text):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def test_committed_staged_unstaged_untracked_and_moved(self):
        self.git("checkout", "-qb", "work")
        self.write("a.txt", "커밋")
        self.git("commit", "-qam", "a")
        self.git("checkout", "-q", "main")
        self.write("main-only.txt", "x")  # 기준 쪽에만 생긴 것은 바뀐 것이 아니다(갈림점 대비)
        self.git("add", "-A")
        self.git("commit", "-qm", "main moves on")
        self.git("checkout", "-q", "work")
        self.write("b.txt", "스테이지")
        self.git("add", "b.txt")
        self.write("c.txt", "고침")
        os.makedirs(os.path.join(self.root, "moved"))
        self.git("mv", "d.txt", "moved/d.txt")
        self.write("new/e.txt", "새것")
        self.assertEqual(impact.changed(self.root, "main"),
                         ["a.txt", "b.txt", "c.txt", "d.txt", "moved/d.txt", "new/e.txt"])

    def test_unknown_base_is_an_error(self):
        with self.assertRaises(impact.BaseError):
            impact.changed(self.root, "no-such-ref")


class ImpactRunTest(unittest.TestCase):
    """test.sh impact — 바뀐 패키지만 돌고, 공통 가벼운 검사는 늘, 시간 열이 붙는다."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = os.path.realpath(self.tmp.name)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "t@t")
        self.git("config", "user.name", "t")
        for name in ("test.sh", "import_check.py", "impact.py"):
            os.makedirs(os.path.join(self.root, ".agents", "tools"), exist_ok=True)
            shutil.copy(os.path.join(TOOLS, name), os.path.join(self.root, ".agents", "tools", name))
        for pkg in ("one", "two"):
            self.write("plugins/demo/src/scripts/%s/__init__.py" % pkg, "")
            self.write("plugins/demo/test/scripts/%s/test_%s.py" % (pkg, pkg),
                       "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_ok(self):\n        pass\n")
        for i in range(11):  # 공통 검사의 스킬 수(SKILL_COUNT=11)를 맞춘다
            self.write("plugins/demo/src/skills/s%d/SKILL.md" % i, "# s\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        self.git("checkout", "-qb", "work")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        subprocess.run(["git", "-C", self.root] + list(args), check=True, stdout=subprocess.DEVNULL)

    def write(self, rel, text):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def run_sh(self, *args):
        env = dict(os.environ)
        env.pop("RUN_UNITS", None)
        return subprocess.run(["sh", os.path.join(self.root, ".agents", "tools", "test.sh"), "--serial", "--no-validate"]
                              + list(args), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              stdin=subprocess.DEVNULL, universal_newlines=True, env=env)

    def rows(self, out):
        return [line.split()[0] for line in out.splitlines() if line.startswith("demo/")]

    def test_runs_only_the_changed_package_with_seconds(self):
        self.write("plugins/demo/src/scripts/two/__init__.py", "X = 1\n")
        done = self.run_sh("impact")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertEqual(self.rows(done.stdout), ["demo/two"], done.stdout)
        row = next(line for line in done.stdout.splitlines() if line.startswith("demo/two "))
        self.assertRegex(row, r"^demo/two \S+ 1 \d+\.\ds OK$")
        self.assertRegex(done.stdout, r"(?m)^import-check \S+ \d+ OK$")
        self.assertRegex(done.stdout, r"(?m)^time \d+s$")

    def group_table(self):
        """two 의 시험을 묶음 둘(a·b)로 나누고 표를 둔다 — libs/a.py 는 묶음 a 만, 늘 도는 묶음은 없다."""
        os.remove(os.path.join(self.root, "plugins/demo/test/scripts/two/test_two.py"))
        for name in ("a", "b"):
            self.write("plugins/demo/test/scripts/two/test_%s.py" % name,
                       "import unittest\n\n\nclass T%s(unittest.TestCase):\n    def test_ok(self):\n        pass\n" % name)
        self.write("plugins/demo/src/scripts/two/libs/a.py", "")
        self.write("plugins/demo/test/scripts/two/groups.json",
                   '{"groups": {"a": "a", "b": "b"}, "always": [], "sources": {"libs/a.py": ["a"]}, "callees": {}}\n')
        self.git("add", "-A")
        self.git("commit", "-qm", "groups")

    def test_group_table_runs_only_the_group(self):
        self.group_table()
        self.write("plugins/demo/src/scripts/two/libs/a.py", "A = 1\n")
        done = self.run_sh("impact", "--base", "HEAD")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertEqual(self.rows(done.stdout), ["demo/two:a"], done.stdout)

    def test_list_prints_targets_without_running(self):
        self.group_table()
        self.write("plugins/demo/src/scripts/two/libs/a.py", "A = 1\n")
        done = self.run_sh("impact", "--base", "HEAD", "--list")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertIn("demo/two:a", done.stdout.split())
        self.assertNotIn("import-check", done.stdout)

    def test_group_target_by_name(self):
        self.group_table()
        done = self.run_sh("demo/two:b")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertEqual(self.rows(done.stdout), ["demo/two:b"], done.stdout)

    def test_nothing_to_test_still_runs_common_checks(self):
        self.write("README.md", "문서만\n")
        done = self.run_sh("impact")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertEqual(self.rows(done.stdout), [], done.stdout)
        self.assertRegex(done.stdout, r"(?m)^import-check \S+ \d+ OK$")
        self.assertIn("impact:", done.stdout)

    def test_base_option_moves_the_base(self):
        self.write("plugins/demo/src/scripts/one/__init__.py", "Y = 1\n")
        self.git("commit", "-qam", "one")
        self.write("plugins/demo/src/scripts/two/__init__.py", "X = 1\n")
        self.git("commit", "-qam", "two")
        done = self.run_sh("impact", "--base", "HEAD~1")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertEqual(self.rows(done.stdout), ["demo/two"], done.stdout)

    def test_unknown_base_exits_2(self):
        done = self.run_sh("impact", "--base", "no-such-ref")
        self.assertEqual(done.returncode, 2, done.stdout)

    def test_base_without_impact_is_refused(self):
        done = self.run_sh("--base", "main")
        self.assertEqual(done.returncode, 2, done.stdout)

    def test_mode_with_targets_is_refused(self):
        """impact·full 은 범위를 스스로 정한다 — 대상 이름과 함께 주면 종료 2."""
        for mode in ("impact", "full"):
            done = self.run_sh(mode, "demo")
            self.assertEqual(done.returncode, 2, done.stdout)


if __name__ == "__main__":
    unittest.main()
