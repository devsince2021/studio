"""탭의 닻 — 에이전트 탭을 띄운 쪽의 Orca 워크트리 아래에 건다(--anchor 로 박기 포함).

시험 자리·가짜 도구는 agent_base.py(Base·FarBase), 어느 소스가 바뀌면 이 묶음을 도는지는 groups.json.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from agent_base import Base, wait_for  # noqa: E402


class AnchorTest(Base):
    """에이전트 탭은 띄운 쪽의 Orca 워크트리 아래에 건다 — 부른 자리(cwd)의 꼭대기 → 본 저장소 자리 → 없으면 멈춤."""

    def lead(self):
        lead = os.path.join(self.top, "lead")
        os.makedirs(os.path.join(lead, "sub"))
        self.git(lead, "init", "-q", "-b", "main")
        self.caller = os.path.join(lead, "sub")
        return lead

    def test_tab_under_the_callers_orca_worktree(self):
        lead = self.lead()
        self.set_lines("visible", lead, self.root)
        got = self.started()
        self.assertEqual(self.creates()[0][2:4], ["--worktree", "path:" + lead])
        self.assertEqual((got["anchor"], got["worktree"]), (lead, lead))
        self.assertEqual(self.runs()[0]["cwd"], self.folder)  # 탭은 리드 쪽, Claude 는 에이전트 작업 경로

    def test_relaunch_keeps_the_old_tabs_worktree(self):
        # 리드 아래 뜬 에이전트를 살핌 프로세스(cwd = 에이전트 작업 경로 — Orca 에 안 보임)가 교대·다시 띄움으로 새 탭에
        # 이어 띄워도, 새 탭은 본 저장소가 아니라 옛 탭이 걸려 있던 리드 워크트리 아래(결함)
        lead = self.lead()
        self.set_lines("visible", lead, self.root)
        sid = self.started()["session_id"]
        self.caller = self.folder
        self.end_claude()
        self.old_launcher(sid)  # 새 탭을 열게(옛 판 띄움 스크립트)
        again = self.ok("start", "a1")
        self.assertEqual((again["tab"], again["replaced_reason"], again["anchor"]), ("new", "launcher", lead))
        self.assertEqual(self.creates()[-1][2:4], ["--worktree", "path:" + lead])
        self.old_launcher(sid)
        self.ok("restart", "a1", "--force")
        self.assertEqual(self.creates()[-1][2:4], ["--worktree", "path:" + lead])
        self.old_launcher(sid)
        self.set_usage(t1=0.99, t2=0.1)
        count = len(self.creates())
        self.ok("rotate", "a1")
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "rotate"))
        self.assertEqual(self.result(sid)["outcome"], "done")
        self.assertEqual(len(self.creates()), count + 1)
        self.assertEqual(self.creates()[-1][2:4], ["--worktree", "path:" + lead])

    def old_launcher(self, sid):
        with open(os.path.join(self.home, "worker-thread", sid, "version"), "w") as f:
            f.write("0123456789ab\n")

    def test_falls_back_to_the_project_root(self):
        self.lead()  # 부른 자리는 git 저장소지만 Orca 에 안 보인다
        got = self.started()
        self.assertEqual(self.creates()[0][2:4], ["--worktree", "path:" + self.root])
        self.assertEqual(got["anchor"], self.root)

    def test_no_orca_worktree_stops_before_making_anything(self):
        lead = self.lead()
        self.set_lines("visible")
        done = self.agent("start", "a1", "--branch", "feat/a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("탭을 걸 Orca 워크트리가 없다", done.stderr)
        self.assertIn(lead, done.stderr)  # 어디를 봤는지
        self.assertIn(self.root, done.stderr)
        self.assertFalse(os.path.exists(self.folder))
        self.assertFalse(self.branch_exists("feat/a1"))
        self.assertEqual((self.creates(), self.runs()), ([], []))

    def test_orphaned_tab_after_open_fails_and_cleans(self):
        self.env["FAKE_ORPHAN_ALL"] = "1"
        done = self.agent("start", "a1", "--branch", "feat/a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("orphaned", done.stderr)
        self.assertIn("치움", done.stderr)
        self.assertEqual(len(self.creates()), 1)
        self.assertEqual(len(self.closes()), 1)
        self.assertEqual(self.runs(), [])  # 토큰은 걸리지 않은 탭에 닿지 않았다
        self.assertFalse(os.path.exists(self.folder))
        self.assertFalse(self.branch_exists("feat/a1"))

    def test_orphaned_old_tab_is_replaced_on_start_and_restart(self):
        sid = self.started()["session_id"]
        self.end_claude()  # stop 은 탭을 닫으므로, 기다리는 옛 탭은 Claude 만 끝난 꼴로 만든다
        old = self.ok("info", "a1")["handle"]
        self.set_lines("orphaned", old)  # 이 결함으로 만들어진 옛 탭
        again = self.ok("start", "a1")
        self.assertEqual((again["session_id"], again["resumed"], again["tab"], again["replaced"],
                          again["replaced_reason"]), (sid, True, "new", old, "hidden"))
        self.assertEqual([c[3] for c in self.closes()], [old])
        self.assertEqual(len(self.creates()), 2)
        self.assertEqual(self.runs()[-1]["args"][-2:], ["--resume", sid])
        self.assertEqual(self.runs()[-1]["cwd"], self.folder)
        new = self.ok("info", "a1")["handle"]
        self.assertNotEqual(new, old)
        # 걸린 탭은 그대로 다시 쓴다
        self.end_claude()
        self.assertEqual(self.ok("start", "a1")["tab"], "reused")
        # restart 도 같은 길: 고치기 전의 꼴(작업 경로에 건 탭 — orphaned 는 아니지만 사이드바에 없음)이면 닫고 새로
        with open(os.path.join(self.bin, "tabs")) as f:
            rows = f.read().replace("%s\t%s\n" % (new, self.root), "%s\t%s\n" % (new, self.folder))
        self.set_lines("tabs", *rows.splitlines())
        self.ok("restart", "a1", "--force")
        self.assertEqual(self.state(), "idle")
        self.assertEqual([c[3] for c in self.closes()], [old, new])
        self.assertEqual(len(self.creates()), 3)
        self.assertNotIn(self.ok("info", "a1")["handle"], (old, new))

    def old_launcher(self, sid):
        """기다리는 띄움 스크립트를 옛 판으로 흉내 낸다(판 표시를 다른 값으로)."""
        with open(os.path.join(self.home, "worker-thread", sid, "version"), "w") as f:
            f.write("0123456789ab\n")

    def test_old_launcher_is_replaced_on_start_restart_and_rotate(self):
        sid = self.started()["session_id"]
        self.end_claude()
        old = self.ok("info", "a1")["handle"]
        # start 의 이어 띄움
        self.old_launcher(sid)
        again = self.ok("start", "a1")
        self.assertEqual((again["session_id"], again["tab"], again["replaced"], again["replaced_reason"]),
                         (sid, "new", old, "launcher"))
        self.assertEqual(self.runs()[-1]["args"][-2:], ["--resume", sid])
        second = self.ok("info", "a1")["handle"]
        self.assertNotEqual(second, old)  # 새 손잡이를 적었다
        # restart(바로)
        self.old_launcher(sid)
        self.ok("restart", "a1", "--force")
        self.assertEqual(self.state(), "idle")
        third = self.ok("info", "a1")["handle"]
        self.assertNotIn(third, (old, second))
        # rotate: 토큰을 바꿔 이어 띄울 때도
        self.old_launcher(sid)
        self.set_usage(t1=0.99, t2=0.1)
        count = len(self.runs())
        self.ok("rotate", "a1")
        self.assertTrue(wait_for(lambda: len(self.runs()) == count + 1 and self.state() == "idle"))
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "rotate"))
        self.assertEqual(self.result(sid)["outcome"], "done")
        self.assertNotIn(self.ok("info", "a1")["handle"], (old, second, third))
        self.assertEqual([c[3] for c in self.closes()], [old, second, third])
        self.assertEqual(self.runs()[-1]["args"][-2:], ["--resume", sid])


class PinnedAnchorTest(Base):
    """--anchor 로 정한 닻: 이번 띄움의 닻이고, 기록에 남아 이후 이어 띄우기의 닻으로 옛 탭의 워크트리보다 먼저.
    차례: --anchor > 기록된 닻 > 옛 탭의 워크트리 > 부른 자리(cwd) → 본 저장소 자리."""

    def worktree(self, name):
        path = os.path.join(self.top, name)
        os.makedirs(path)
        self.git(path, "init", "-q", "-b", "main")
        return path

    def setUp(self):
        Base.setUp(self)
        self.lead = self.worktree("lead")
        self.other = self.worktree("other")
        self.set_lines("visible", self.lead, self.other, self.root)
        self.record = os.path.join(self.home, "records", "anchor.json")

    def kept(self):
        if not os.path.exists(self.record):
            return None
        with open(self.record) as f:
            return json.load(f)["anchor"]

    def tab_at(self, path):
        """기록된 탭을 path 에 걸린 꼴로 바꾼다(가짜 orca 의 탭 목록)."""
        handle = self.ok("info", "a1")["handle"]
        with open(os.path.join(self.bin, "tabs")) as f:
            rows = [r for r in f.read().splitlines() if not r.startswith(handle + "\t")]
        self.set_lines("tabs", *(rows + ["%s\t%s" % (handle, path)]))
        return handle

    def test_start_anchor_is_used_and_kept(self):
        self.caller = self.lead  # 부른 자리보다 --anchor 가 먼저
        got = self.ok("start", "a1", "--branch", "feat/a1", "--anchor", os.path.join(self.other, "."))
        self.assertEqual((got["anchor"], got["worktree"]), (self.other, self.other))
        self.assertEqual(self.creates()[-1][2:4], ["--worktree", "path:" + self.other])
        self.assertEqual(self.kept(), self.other)
        self.assertEqual(self.runs()[-1]["cwd"], self.folder)  # Claude 는 에이전트 작업 경로

    def test_kept_anchor_beats_the_old_tabs_worktree(self):
        sid = self.started()["session_id"]  # 본 저장소 아래
        old = self.tab_at(self.lead)  # 옛 탭은 리드 아래(보임) — 기록 없으면 이 자리를 잇는다
        self.end_claude()
        self.ok("restart", "a1", "--anchor", self.other, "--force")
        self.assertEqual(self.state(), "idle")
        self.assertEqual(self.creates()[-1][2:4], ["--worktree", "path:" + self.other])
        self.assertIn(old, [c[3] for c in self.closes()])
        self.assertEqual(self.kept(), self.other)
        # 기록된 닻은 다음 이어 띄우기에도 — 옛 탭이 다른 보이는 자리에 걸려 있어도 기록된 닻 아래로 옮긴다
        moved = self.tab_at(self.lead)
        count = len(self.creates())
        self.ok("restart", "a1", "--force")
        self.assertEqual(self.state(), "idle")
        self.assertEqual(len(self.creates()), count + 1)
        self.assertEqual(self.creates()[-1][2:4], ["--worktree", "path:" + self.other])
        self.assertIn(moved, [c[3] for c in self.closes()])
        self.assertEqual(self.runs()[-1]["args"][-2:], ["--resume", sid])
        # 교대(rotate)도 기록된 닻 아래
        moved = self.tab_at(self.lead)
        self.set_usage(t1=0.99, t2=0.1)
        count = len(self.creates())
        self.ok("rotate", "a1")
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "rotate"))
        self.assertEqual(self.result(sid)["outcome"], "done")
        self.assertEqual(len(self.creates()), count + 1)
        self.assertEqual(self.creates()[-1][2:4], ["--worktree", "path:" + self.other])

    def test_restart_moves_a_running_session_under_the_new_anchor(self):
        sid = self.started()["session_id"]
        old = self.ok("info", "a1")["handle"]
        self.ok("restart", "a1", "--anchor", self.lead)  # 기다림 스크립트 길(떠 있는 세션 — 쉬면 내리고 이어 띄움)
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "restart"))
        self.assertEqual(self.result(sid)["outcome"], "done", self.result(sid))
        self.assertEqual(self.state(), "idle")
        self.assertEqual(self.creates()[-1][2:4], ["--worktree", "path:" + self.lead])
        self.assertEqual([c[3] for c in self.closes()], [old])  # 옛 탭은 닫았다
        self.assertNotEqual(self.ok("info", "a1")["handle"], old)
        self.assertEqual(self.runs()[-1]["args"][-2:], ["--resume", sid])  # 같은 대화
        self.assertEqual(self.kept(), self.lead)

    def test_given_anchor_beats_the_kept_one(self):
        self.ok("start", "a1", "--branch", "feat/a1", "--anchor", self.other)
        self.ok("restart", "a1", "--anchor", self.lead, "--force")
        self.assertEqual(self.creates()[-1][2:4], ["--worktree", "path:" + self.lead])
        self.assertEqual(self.kept(), self.lead)

    def test_invisible_anchor_is_refused_before_anything(self):
        hidden = self.worktree("hidden")  # git 작업 경로지만 Orca 에 안 보인다
        for path, why in ((hidden, "Orca 에 안 보임"), (os.path.join(self.top, "nowhere"), "git 작업 경로가 아님")):
            done = self.agent("start", "a1", "--branch", "feat/a1", "--anchor", path)
            self.assertEqual(done.returncode, 2, done.stdout)
            self.assertIn("--anchor %s" % path, done.stderr)
            self.assertIn(why, done.stderr)
            # Orca 에 안 보이는 git 작업 경로면 까닭(Orca 가 모른다)과 길(Orca 관리 워크트리)을 함께
            self.assertEqual("Orca 가 이 워크트리를 모른다" in done.stderr, path == hidden)
            self.assertEqual("orca worktree create" in done.stderr, path == hidden)
            self.assertFalse(os.path.exists(self.folder))
            self.assertFalse(self.branch_exists("feat/a1"))
            self.assertEqual((self.creates(), self.runs()), ([], []))
        # 떠 있는 에이전트의 restart 도 내리기 전에 멈춘다
        self.started()
        done = self.agent("restart", "a1", "--anchor", hidden, "--force")
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertIn("Orca 에 안 보임", done.stderr)
        self.assertEqual((self.state(), len(self.creates()), self.closes()), ("idle", 1, []))
        self.assertIsNone(self.kept())

    def test_kept_anchor_gone_falls_back_with_a_notice(self):
        self.ok("start", "a1", "--branch", "feat/a1", "--anchor", self.other)
        self.ok("stop", "a1", "--force")
        self.set_lines("visible", self.lead, self.root)  # 기록된 닻이 Orca 에서 사라졌다
        self.caller = self.lead
        got = self.ok("start", "a1")
        self.assertEqual(got["anchor"], self.lead)
        self.assertTrue(any(self.other in t and "기록된 닻" in t for t in got["notices"]), got["notices"])
        self.assertEqual(self.kept(), self.other)  # 기록은 그대로(지우는 것은 --anchor '')

    def test_empty_anchor_clears_the_record(self):
        self.ok("start", "a1", "--branch", "feat/a1", "--anchor", self.other, "--prompt", "준비")  # 이을 대화가 있게
        old = self.tab_at(self.lead)
        self.end_claude()
        self.ok("restart", "a1", "--anchor", "", "--force")
        self.assertIsNone(self.kept())
        self.assertNotIn(old, [c[3] for c in self.closes()])  # 기존 규칙 — 옛 탭(리드 아래)을 그대로 다시 쓴다
        self.ok("stop", "a1", "--force")
        self.ok("start", "a1", "--anchor", "")  # 기록이 없어도 된다
        self.assertEqual(self.creates()[-1][2:4], ["--worktree", "path:" + self.root])
