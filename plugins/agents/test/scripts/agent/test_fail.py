"""실패의 뒤처리 — start 가 실패하면 제가 만든 것만 걷고, remove 가 닫지 못하면 내려간 채 남기고 알린다.

시험 자리·가짜 도구는 agent_base.py(Base·FarBase), 어느 소스가 바뀌면 이 묶음을 도는지는 groups.json.
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from agent_base import Base, PLUGIN_DIR, wait_for  # noqa: E402
import test_watch  # noqa: E402


class GuardTest(Base):
    def test_failed_start_cleans_only_what_it_made(self):
        tokens = json.loads(json.dumps(self.parts["tokens"]))
        for entry in tokens.values():
            entry["policy"]["enabled"] = False
        self.write("tokens", tokens)
        done = self.agent("start", "a1", "--branch", "feat/a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("쓸 수 있는 토큰이 없다", done.stderr)
        self.assertFalse(os.path.exists(self.folder))
        self.assertFalse(self.branch_exists("feat/a1"))
        self.assertEqual(self.runs(), [])
        # 원래 있던 작업 경로는 그대로 둔다
        subprocess.run([sys.executable, os.path.join(os.path.dirname(PLUGIN_DIR),
                                                     "place", "src", "scripts", "workspace", "main.py"), "open", "a1", "--branch", "feat/a1"],
                       env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        done = self.agent("start", "a1")
        self.assertEqual(done.returncode, 2)
        self.assertTrue(os.path.isdir(self.folder))
        self.assertFalse(os.path.exists(self.home))  # 이번에 만든 홈은 치웠다

    def test_studio_skip_is_a_notice_of_start(self):
        # 모음 꼭대기를 못 찾으면 홈 열기는 건너뛰고 이어 가되, start 결과 notices 에 까닭을 알린다(조용히 넘어가지 않는다)
        self.env["AGENTS_AGENT_HOME_MARKETPLACE_DIR"] = self.top
        got = self.ok("start", "a1", "--branch", "feat/a1", "--prompt", "준비")
        self.assertEqual(got["state"], "idle")
        self.assertEqual((len(got["notices"]), got["studio"]), (1, "skipped"), got["notices"])
        self.assertTrue(got["notices"][0].startswith("studio 플러그인을 못 깔았다 — "), got["notices"])
        self.assertIn("모음 목록", got["notices"][0])

    def test_studio_install_failure_stops_start_and_says_what_was_left(self):
        # 모음은 더했는데 플러그인 하나가 실패: start 는 멈추고 무엇이 됐고 안 됐는지를 알린 뒤 이번에 연 작업 경로를 치운다
        self.set_lines("plugin_fail", "install coding-tools@studio")
        done = self.agent("start", "a1", "--branch", "feat/a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("플러그인 설치 실패", done.stderr)
        self.assertIn("plugin boom", done.stderr)
        self.assertIn("안 된 것: 플러그인 coding-tools@studio", done.stderr)
        self.assertIn("플러그인 tasks@studio", done.stderr.split("안 된 것")[0])  # 된 것 쪽
        self.assertIn("치움: 작업 경로", done.stderr)
        self.assertFalse(os.path.exists(self.folder))
        self.assertEqual(self.runs(), [])

    def old_branch(self, merged=True):
        """같은 이름의 옛 가지 feat/a1(워크트리 없음). merged 면 바탕에 다 들어 있고 바탕이 한 커밋 앞서 있다."""
        if merged:
            self.git(self.root, "branch", "feat/a1")
        else:
            self.git(self.root, "checkout", "-q", "-b", "feat/a1")
            self.git(self.root, "commit", "-q", "--allow-empty", "-m", "not in base")
        old = self.git(self.root, "rev-parse", "feat/a1")[1]
        self.git(self.root, "checkout", "-q", "tech/main")
        self.git(self.root, "commit", "-q", "--allow-empty", "-m", "newer on base")
        self.git(self.root, "checkout", "-q", "main")
        return old, self.git(self.root, "rev-parse", "tech/main")[1]

    def test_start_takes_over_an_old_merged_branch_and_says_so(self):
        self.set_lines("plugin_writes", "1")  # 진짜처럼 켠 것을 그 홈에 적는다 — 아니면 빠짐 알림(agent fill)이 notices 에 붙는다
        old, tip = self.old_branch()
        got = self.ok("start", "a1", "--branch", "feat/a1", "--base", "tech/main", "--prompt", "준비")
        self.assertEqual((got["state"], got["made"]), ("idle", ["workspace", "home"]))
        self.assertEqual(self.git(self.root, "rev-parse", "feat/a1")[1], tip)
        self.assertEqual(len(got["notices"]), 2, got["notices"])  # 둘째는 있던 모음 알림
        self.assertIn("이미 있던 가지 feat/a1(다 합쳐짐)를 tech/main 끝으로 옮겨 열었다", got["notices"][0])
        self.assertIn(old[:12], got["notices"][0])

    def test_start_stops_on_an_old_branch_with_commits_not_in_base(self):
        old, _ = self.old_branch(merged=False)
        done = self.agent("start", "a1", "--branch", "feat/a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("tech/main 에 없는 커밋 1개", done.stderr)
        self.assertIn("그대로 여는 길은 없다", done.stderr)
        self.assertEqual(self.git(self.root, "rev-parse", "feat/a1")[1], old)
        self.assertFalse(os.path.exists(self.folder))

    def test_failed_start_puts_a_taken_over_branch_back_and_keeps_it(self):
        old, _ = self.old_branch()
        tokens = json.loads(json.dumps(self.parts["tokens"]))
        for entry in tokens.values():
            entry["policy"]["enabled"] = False
        self.write("tokens", tokens)
        done = self.agent("start", "a1", "--branch", "feat/a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("쓸 수 있는 토큰이 없다", done.stderr)
        self.assertIn("작업 경로(가지 feat/a1 는 지우지 않고 %s 로 되돌림)" % old[:12], done.stderr)
        self.assertFalse(os.path.exists(self.folder))
        self.assertTrue(self.branch_exists("feat/a1"))  # 만든 것이 아니므로 지우지 않는다
        self.assertEqual(self.git(self.root, "rev-parse", "feat/a1")[1], old)

    def test_start_without_branch_or_with_other_branch_stops(self):
        done = self.agent("start", "a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("--branch", done.stderr)
        self.started()
        self.ok("stop", "a1", "--force")
        done = self.agent("start", "a1", "--branch", "feat/other")
        self.assertEqual(done.returncode, 2)
        self.assertIn("다른 브랜치", done.stderr)

    def test_discard_needs_absent_and_a_closable_workspace(self):
        self.started()
        done = self.agent("discard", "a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("absent", done.stderr)
        self.ok("stop", "a1", "--force")
        self.assertEqual(len(self.closes()), 1)  # stop 이 탭을 닫았다
        self.git(self.folder, "commit", "-q", "--allow-empty", "-m", "not merged")
        done = self.agent("discard", "a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("아무것도 치우지 않았다", done.stderr)
        self.assertTrue(os.path.isdir(self.home))
        self.assertEqual(len(self.closes()), 1)
        self.assertTrue(self.branch_exists("feat/a1"))
        self.git(self.root, "branch", "-f", "tech/main", "feat/a1")
        got = self.ok("discard", "a1")
        self.assertEqual((got["home"], got["branch"], len(got["tabs"])), (True, "feat/a1", 1))
        self.assertFalse(os.path.exists(self.folder))

    def test_state_and_info_when_nothing(self):
        self.assertEqual(self.state("zz"), "absent")
        info = self.ok("info", "zz")
        self.assertEqual((info["exists"], info["home"], info["token"]), (False, None, None))
        self.assertEqual(self.agent("rotate", "zz").returncode, 2)


class RemoveFailTest(Base):
    """remove 는 무엇을 내리기 전에 닫을 수 있는지 먼저 본다. 기다림이 끝난 뒤 닫지 못하면 내려간 채 남기고(Claude·탭·살핌 모두
    내림, 작업 경로·홈은 그대로) state·info 의 last 와 다음 명령의 notices(한 번)로 보인다."""

    watcher, alive, gone = test_watch.WatchTest.watcher, test_watch.WatchTest.alive, test_watch.WatchTest.gone

    def setUp(self):
        super().setUp()
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = "60"

    def test_remove_that_cannot_close_takes_nothing_down(self):
        self.started()
        pid = wait_for(self.watcher)
        self.git(self.folder, "commit", "-q", "--allow-empty", "-m", "not merged")
        for force in ([], ["--force"]):
            done = self.agent("remove", "a1", *force)
            self.assertEqual(done.returncode, 2, done.stdout)
            self.assertIn("아무것도 내리지 않았다", done.stderr)
            self.assertIn("합쳐지지 않은", done.stderr)
        self.assertEqual(self.state(), "idle")
        self.assertTrue(self.alive(pid))
        self.assertEqual(self.closes(), [])
        self.git(self.root, "branch", "-f", "tech/main", "feat/a1")
        with open(os.path.join(self.folder, "x.txt"), "w") as f:
            f.write("x\n")
        done = self.agent("remove", "a1")
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertIn("커밋 안 된 변경", done.stderr)
        self.assertEqual(self.state(), "idle")
        self.ok("stop", "a1", "--force")
        last = self.ok("state", "a1")["last"]
        self.assertEqual((last["what"], last["outcome"]), ("stop", "done"))

    def test_remove_that_fails_after_the_wait_leaves_it_down_and_tells_once(self):
        got = self.started()
        sid = got["session_id"]
        pid = wait_for(self.watcher)
        self.set_busy()
        self.assertTrue(self.ok("remove", "a1")["waiting"])
        with open(os.path.join(self.folder, "x.txt"), "w") as f:
            f.write("x\n")  # 기다리는 사이 생긴 변경 — 앞에서 본 것으로는 못 막는다
        self.set_status("idle")
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("outcome") == "failed"))
        detail = self.result(sid)["detail"]
        self.assertIn("내려간 채 남김", detail)
        self.assertIn("커밋 안 된 변경", detail)
        # 한 가지 상태: Claude·탭·살핌 모두 내림, 작업 경로·홈은 그대로
        self.assertTrue(self.gone(pid))
        self.assertIsNone(self.watcher())
        self.assertEqual([c[3] for c in self.closes()], [got["handle"]])
        self.assertFalse(os.path.exists(os.path.join(self.home, "worker-thread", sid)))
        self.assertTrue(os.path.isdir(self.home) and os.path.isdir(self.folder))
        seen = self.ok("state", "a1")
        self.assertEqual(seen["state"], "absent")
        self.assertEqual((seen["last"]["what"], seen["last"]["outcome"]), ("remove", "failed"))
        self.assertIn("내려간 채 남김", seen["last"]["detail"])
        told = [n for n in seen["notices"] if "실패" in n]
        self.assertEqual(len(told), 1, seen["notices"])
        self.assertIn("remove", told[0])
        again = self.ok("state", "a1")  # 알림은 한 번만, last 는 계속 보인다
        self.assertEqual(again["last"]["outcome"], "failed")
        self.assertEqual([n for n in again["notices"] if "실패" in n], [])
        info = self.ok("info", "a1")
        self.assertEqual((info["last"]["what"], info["last"]["outcome"]), ("remove", "failed"))
        self.assertEqual([n for n in info["notices"] if "실패" in n], [])
        os.remove(os.path.join(self.folder, "x.txt"))
        self.ok("remove", "a1")
        self.assertFalse(os.path.exists(self.folder))

    def test_failure_is_told_on_the_next_command_of_any_kind(self):
        got = self.started()
        sid = got["session_id"]
        self.set_busy()
        self.ok("remove", "a1")
        with open(os.path.join(self.folder, "x.txt"), "w") as f:
            f.write("x\n")
        self.set_status("idle")
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("outcome") == "failed"))
        again = self.ok("start", "a1")
        self.assertEqual(len([n for n in again["notices"] if "마지막 기다림(remove)이 실패했다" in n]), 1, again["notices"])
        self.assertEqual([n for n in self.ok("state", "a1")["notices"] if "실패" in n], [])
        self.ok("stop", "a1", "--force")
