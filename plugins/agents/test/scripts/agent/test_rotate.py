"""교대 — rotate(토큰 갈아 끼우기)와 교대 직전 인계 한 턴.

시험 자리·가짜 도구는 agent_base.py(Base·FarBase), 어느 소스가 바뀌면 이 묶음을 도는지는 groups.json.
"""
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from agent_base import Base, HANDOFF_TEXT, SCRIPTS, TOKENS, rejected, usage, wait_for  # noqa: E402


class RotateTest(Base):
    """rotate 가 한도에 막힌 세션은 기다리지 않고 바로 옮기고, --all 이 이 기기의 에이전트를 한 번에 본다."""

    def blocked(self):
        self.write("usage", {"t1": rejected(), "t2": usage(0.1)})

    def busy(self):
        """한도 대기 화면처럼 쉬지 않는 꼴 — 쉼을 기다리면 끝나지 않는다."""
        self.set_busy()

    def test_blocked_session_is_moved_right_away(self):
        sid = self.started()["session_id"]
        self.busy()
        self.blocked()
        got = self.ok("rotate", "a1")
        self.assertEqual((got["result"], got["to"], got["blocked"], got["forced"]), ("switch", "t2", True, True))
        self.assertNotIn("waiter", got)
        self.assertEqual(len(got["notices"]), 1)
        self.assertIn("한도", got["notices"][0])
        self.assertIn("t2", got["done"])
        # 돌아왔을 때 이미 옮겨져 있다(기다림 스크립트 없이 같은 대화를 다음 토큰으로)
        self.assertEqual(self.ok("info", "a1")["token"], "t2")
        self.assertEqual((self.runs()[-1]["token"], self.runs()[-1]["args"][-2:]), (TOKENS["t2"], ["--resume", sid]))
        self.assertEqual((self.result(sid)["what"], self.result(sid)["outcome"]), ("rotate", "done"))
        self.assertEqual(self.state(), "busy")

    def test_switch_that_is_not_blocked_still_waits_for_rest(self):
        sid = self.started()["session_id"]
        self.busy()
        self.set_usage(t1=0.99, t2=0.1)  # 문턱만 넘음 — 아직 쓸 수 있다
        got = self.ok("rotate", "a1")
        self.assertEqual((got["result"], got["blocked"], got["forced"], got["notices"]), ("switch", False, False, []))
        self.assertTrue(got["waiter"]["waiting"])
        self.assertEqual(self.state(), "stopping")
        done = self.agent("rotate", "a1")  # 겹쳐 걸지 않는다
        self.assertEqual(done.returncode, 2)
        self.assertIn("이미 내리는 중", done.stderr)
        self.set_status("idle")
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "rotate"))
        self.assertEqual(self.ok("info", "a1")["token"], "t2")

    def test_rotate_wait_ends_when_only_background_work_is_left(self):
        sid = self.started()["session_id"]
        self.busy()
        self.set_usage(t1=0.99, t2=0.1)
        self.assertTrue(self.ok("rotate", "a1")["waiter"]["waiting"])
        self.assertEqual(self.state(), "stopping")
        self.set_status("shell")  # 턴은 끝났고 뒤 감시만 돈다 — 쉼
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "rotate"))
        self.assertEqual(self.result(sid)["outcome"], "done")
        self.assertEqual(self.ok("info", "a1")["token"], "t2")

    def test_blocked_while_waiting_takes_over_the_rotate_wait(self):
        sid = self.started()["session_id"]
        self.busy()
        self.set_usage(t1=0.99, t2=0.1)
        waiter = self.ok("rotate", "a1")["waiter"]["waiter_pid"]
        self.assertEqual(self.state(), "stopping")
        self.blocked()  # 기다리는 사이 한도에 닿았다 — 쉬지 않으니 기다림은 끝나지 않는다
        got = self.ok("rotate", "a1")
        self.assertEqual((got["result"], got["to"], got["forced"]), ("switch", "t2", True))
        self.assertTrue(any("기다림" in note for note in got["notices"]), got["notices"])
        self.assertTrue(wait_for(lambda: subprocess.run(["ps", "-p", str(waiter)],
                                                        stdout=subprocess.DEVNULL).returncode != 0))
        self.assertEqual(self.ok("info", "a1")["token"], "t2")
        self.assertEqual((self.result(sid)["what"], self.result(sid)["outcome"]), ("rotate", "done"))

    def test_blocked_does_not_take_over_a_stop_wait(self):
        sid = self.started()["session_id"]
        self.busy()
        self.ok("stop", "a1")
        self.blocked()
        done = self.agent("rotate", "a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("이미 내리는 중", done.stderr)
        self.assertEqual(self.state(), "stopping")
        self.assertEqual(self.ok("info", "a1")["token"], "t1")
        self.assertIsNone(self.result(sid))

    def test_all_moves_every_live_agent_of_this_machine(self):
        self.started()
        self.ok("start", "a2", "--branch", "feat/a2", "--prompt", "준비")
        self.ok("start", "a3", "--branch", "feat/a3", "--prompt", "준비")
        self.ok("stop", "a3", "--force")  # 내려가 있다 — 옮길 것이 아니다
        self.git(self.root, "worktree", "add", "-q", "-b", "feat/plain", os.path.join(self.projects, "repo-plain"),
                 "tech/main")  # 이 플러그인으로 띄운 적 없는 작업 경로(홈 없음)
        # 옮길 것이 없으면 조용히 — 떠 있는 것마다 kept
        done = self.agent("rotate", "--all")
        self.assertEqual(done.returncode, 0, done.stderr)
        rows = json.loads(done.stdout)["agents"]
        self.assertEqual([(r["name"], r["result"], r["from"], r["to"], r["forced"]) for r in rows],
                         [("a1", "kept", "t1", None, False), ("a2", "kept", "t1", None, False)])
        self.busy()
        self.blocked()
        done = self.agent("rotate", "--all")
        self.assertEqual(done.returncode, 0, done.stderr)
        rows = json.loads(done.stdout)["agents"]
        self.assertEqual([(r["name"], r["result"], r["from"], r["to"], r["forced"]) for r in rows],
                         [("a1", "switched", "t1", "t2", True), ("a2", "switched", "t1", "t2", True)])
        self.assertTrue(all(r["reason"] for r in rows))
        self.assertEqual([self.ok("info", n)["token"] for n in ("a1", "a2", "a3")], ["t2", "t2", "t1"])
        self.assertEqual(self.state("a3"), "absent")
        # 막히지 않은 switch 는 쉴 때를 기다린다 — waiting
        self.set_usage(t1=0.1, t2=0.99)
        rows = json.loads(self.agent("rotate", "--all").stdout)["agents"]
        self.assertEqual([(r["name"], r["result"], r["to"], r["forced"]) for r in rows],
                         [("a1", "waiting", "t1", False), ("a2", "waiting", "t1", False)])
        rows = json.loads(self.agent("rotate", "--all").stdout)["agents"]  # 다시 불러도 겹쳐 걸지 않는다
        self.assertEqual([r["result"] for r in rows], ["waiting", "waiting"])

    def test_all_goes_on_after_a_failure(self):
        sid = self.started()["session_id"]
        self.ok("start", "a2", "--branch", "feat/a2", "--prompt", "준비")
        removed = subprocess.run([sys.executable, os.path.join(SCRIPTS, "agent_home", "main.py"),
                                  "token", "remove", "--id", sid, "--folder", self.folder,
                                  "--exec-prefix", json.dumps(["sh", "-c"])],
                                 env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(removed.returncode, 0, removed.stderr)
        self.busy()
        self.blocked()
        done = self.agent("rotate", "--all")
        self.assertEqual(done.returncode, 1, done.stderr)
        rows = json.loads(done.stdout)["agents"]
        self.assertEqual([(r["name"], r["result"]) for r in rows], [("a1", "failed"), ("a2", "switched")])
        self.assertIn("토큰 이름 기록이 없다", rows[0]["reason"])
        self.assertEqual(self.ok("info", "a2")["token"], "t2")

    def test_state_and_info_say_why_a_wait_stands(self):
        """기다림 스크립트가 걸려 있으면(stopping) state·info 의 pending 에 무엇을·왜·언제부터 기다리는지 — 몇 시간 stopping 으로
        서 있어도 왜인지 보이게. 확인 창 칸 waiting 과는 따로."""
        self.started()
        self.assertIsNone(self.ok("state", "a1")["pending"])
        self.busy()
        self.set_usage(t1=0.99, t2=0.1)  # 막히지 않은 switch — 쉴 때까지 기다린다
        got = self.ok("rotate", "a1")
        self.assertTrue(got["waiter"]["waiting"], got)
        for command in ("state", "info"):
            seen = self.ok(command, "a1")
            self.assertEqual(seen["state"], "stopping")
            pending = seen["pending"]
            self.assertEqual((pending["what"], pending["pid"]), ("rotate 대기", got["waiter"]["waiter_pid"]), pending)
            self.assertIn("busy — 쉴 때까지", pending["why"])
            self.assertIn("대상 토큰 t2", pending["why"])
            self.assertTrue(pending["since"].startswith("20"), pending)
        self.ok("stop", "a1", "--cancel")
        self.assertIsNone(self.ok("state", "a1")["pending"])

    def test_the_calling_session_does_not_turn_itself(self):
        """부른 세션(STUDIO_AGENT)이 대상 자신이면 rotate·restart 를 거절한다(종료 2) — 자기 세션에서 부르면 Claude 를 내리는 순간
        명령도 함께 죽어 띄움 스크립트가 토큰을 영영 기다린다. --all 은 자신을 빼고 나머지를 돌린다."""
        self.started()
        self.ok("start", "a2", "--branch", "feat/a2", "--prompt", "준비")
        self.busy()
        self.blocked()
        self.env["STUDIO_AGENT"] = "a1"  # a1 의 세션 안에서 부른 꼴
        for args in (("rotate", "a1"), ("restart", "a1"), ("restart", "a1", "--force")):
            done = self.agent(*args)
            self.assertEqual(done.returncode, 2, args)
            self.assertIn("자기 세션은 스스로 교대하지 않는다 — 살핌 프로세스나 다른 세션이 한다", done.stderr)
        self.assertEqual(self.ok("info", "a1")["token"], "t1")  # 아무것도 하지 않았다
        done = self.agent("rotate", "--all")
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        self.assertEqual([(r["name"], r["result"]) for r in got["agents"]], [("a2", "switched")])
        self.assertEqual(got["notices"], ["부른 세션(a1)은 뺐다"])
        self.assertEqual(self.ok("info", "a1")["token"], "t1")
        del self.env["STUDIO_AGENT"]
        got = json.loads(self.agent("rotate", "--all").stdout)  # 밖에서 부르면 a1 도
        self.assertEqual([(r["name"], r["result"]) for r in got["agents"]], [("a1", "switched"), ("a2", "kept")])
        self.assertEqual(got["notices"], [])

    def test_all_with_nothing_and_bad_arguments(self):
        done = self.agent("rotate", "--all")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["agents"], [])
        self.assertEqual(self.agent("rotate", "a1", "--all").returncode, 2)
        self.assertEqual(self.agent("rotate").returncode, 2)


class HandoffTest(Base):
    """교대 직전 인계 한 턴 — 쉴 때를 기다려 옮기는 rotate(기다림 스크립트)는 내리기 전에 그 세션에 인계 글을 보내고, 그 턴이 끝나
    다시 쉴 때(상한 안)까지 기다린 뒤 내린다. 막혀 바로 옮기는 길·세팅 빈 글·대화 기록 없음은 건너뛰고, 보내지 못하면 건너뛰고 적는다.
    가짜 claude 는 bin/turn 이 있으면 받은 글마다 그만큼 busy 로 적는다(턴 흉내)."""

    def setUp(self):
        super().setUp()
        self.set_lines("turn", "1.5")
        self.set_agent({"handoff_wait_seconds": 20})  # 턴(1.5초)이 넉넉히 들어가게 — 시험 조절 값(0.3초)은 턴을 흉내 내지 않는 시험 몫

    def inbox(self):
        path = os.path.join(self.bin, "inbox.log")
        if not os.path.exists(path):
            return ""
        with open(path) as f:
            return f.read()

    def waited(self, prompt=True):
        """떠 있는 a1 을 일하는 중(busy)에 rotate(문턱만 넘음 — 쉴 때 기다림)하고 쉬게 둔 뒤 결과 기록까지. (세션 id, rotate 결과, 결과 기록)."""
        if prompt:
            sid = self.started()["session_id"]
        else:
            sid = self.ok("start", "a1", "--branch", "feat/a1")["session_id"]  # 첫 지시 없음 — 대화 기록이 없다
        self.set_busy()
        self.set_usage(t1=0.99, t2=0.1)
        got = self.ok("rotate", "a1")
        self.set_status("idle")
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "rotate", 30))
        return sid, got, self.result(sid)

    def test_waited_rotate_hands_off_and_stops_only_after_that_turn(self):
        sid = self.started()["session_id"]
        runs = len(self.runs())
        self.set_busy()
        self.set_usage(t1=0.99, t2=0.1)
        # 지금 턴(busy)이 끝나기 전에는 글을 보내지 않는다(자기 세션에서 부른 rotate 는 이제 거절 — RotateTest
        # test_the_calling_session_does_not_turn_itself — 그래서 밖에서 부른 꼴)
        got = self.ok("rotate", "a1")
        self.assertTrue(got["waiter"]["waiting"])
        self.assertIsNone(got["handoff"])  # 쉴 때 기다림이 정한다 — 결과 기록·last 의 handoff
        time.sleep(0.6)
        self.assertNotIn("곧 교대한다", self.inbox())
        self.set_status("idle")
        self.assertTrue(wait_for(lambda: "곧 교대한다" in self.inbox()))
        self.assertEqual(len(self.runs()), runs)  # 인계 턴 동안은 아직 내리지 않았다
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "rotate", 30))
        last = self.result(sid)
        self.assertEqual(last["outcome"], "done", last)
        handoff = last["handoff"]
        self.assertEqual((handoff["sent"], handoff["finished"], handoff["skipped"]), (True, True, None), last)
        self.assertGreaterEqual(handoff["waited_seconds"], 1)
        self.assertFalse(os.path.exists(os.path.join(self.bin, "turn.cut")))  # 그 턴이 끝난 뒤에 내렸다
        self.assertIn("인계", last["detail"])
        self.assertIn("[agent → a1] " + HANDOFF_TEXT, self.inbox())
        self.assertEqual(self.ok("info", "a1")["token"], "t2")
        self.assertEqual(self.runs()[-1]["args"][-2:], ["--resume", sid])
        self.assertEqual(self.ok("state", "a1")["last"]["handoff"], handoff)

    def test_background_ending_before_the_turn_is_not_taken_for_the_turn(self):
        """뒤 감시만 도는(shell) 세션에 인계 글을 보낸 뒤, 그 글로 턴이 돌기 전에 뒤 작업이 끝나 shell→idle 로만 바뀌어도
        (statusUpdatedAt 은 바뀐다) 인계 턴이 끝난 것으로 보지 않는다 — 그 턴이 돌고 끝난 뒤에 내린다."""
        self.set_lines("turn_delay", "1.5")
        sid = self.started()["session_id"]
        self.set_busy()
        self.set_usage(t1=0.99, t2=0.1)
        self.ok("rotate", "a1")
        self.set_status("shell")  # 턴은 끝났고 뒤 감시만 돈다 — 쉼이라 인계 글이 간다
        self.assertTrue(wait_for(lambda: "곧 교대한다" in self.inbox()))
        self.set_status("idle")  # 글로 턴이 돌기 전에 뒤 작업이 끝났다
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "rotate", 30))
        last = self.result(sid)
        self.assertEqual(last["outcome"], "done", last)
        self.assertEqual((last["handoff"]["sent"], last["handoff"]["finished"]), (True, True), last)
        self.assertGreaterEqual(last["handoff"]["waited_seconds"], 2.5, last)  # 늦게 돈 턴(1.5초 뒤 1.5초)이 끝날 때까지
        self.assertFalse(os.path.exists(os.path.join(self.bin, "turn.cut")))  # 턴 도중·턴 전에 내리지 않았다

    def test_an_unknown_status_alone_is_not_taken_for_the_turn(self):
        """인계 글을 보낸 뒤 표에 없는 status(합친 상태 unknown)를 한 번 본 것만으로 턴이 돌았다고 치지 않는다 —
        턴의 근거는 busy·waiting 을 본 것(또는 같은 status 로 시각만 바뀐 것). 시각(since)을 고정해 둘째 근거를 막고, 턴 동안 unknown
        만 적게 하면 끝난 것으로 보지 않고 상한까지 기다린 뒤 내린다."""
        self.set_lines("turn", "1")
        self.set_lines("turn_status", "weird")
        self.set_agent({"handoff_wait_seconds": 3})
        sid = self.started()["session_id"]
        self.set_busy()
        self.set_lines("since", str(int(time.time() * 1000)))  # statusUpdatedAt 을 고정 — 둘째 근거(같은 status·다른 시각)를 막는다
        self.set_usage(t1=0.99, t2=0.1)
        self.ok("rotate", "a1")
        self.set_status("idle")
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "rotate", 30))
        last = self.result(sid)
        self.assertEqual(last["outcome"], "done", last)
        self.assertEqual((last["handoff"]["sent"], last["handoff"]["finished"]), (True, False), last)
        self.assertGreaterEqual(last["handoff"]["waited_seconds"], 3, last)
        self.assertIn("상한", last["detail"])

    def test_turn_past_the_cap_is_stopped_anyway_and_told_once(self):
        self.set_lines("turn", "hang")
        self.set_agent({"handoff_wait_seconds": 1})
        sid, _, last = self.waited()
        self.assertEqual(last["outcome"], "done", last)
        handoff = last["handoff"]
        self.assertEqual((handoff["sent"], handoff["finished"], handoff["skipped"]), (True, False, None), last)
        self.assertTrue(1 <= handoff["waited_seconds"] < 10, handoff)
        self.assertIn("상한", last["detail"])
        with open(os.path.join(self.bin, "turn.cut")) as f:
            self.assertIn(sid, f.read())  # 턴 도중에 내렸다
        info = self.ok("info", "a1")
        self.assertEqual(info["token"], "t2")
        self.assertTrue(any("인계 턴이 상한" in note for note in info["notices"]), info["notices"])
        self.assertFalse(any("인계 턴이 상한" in note for note in self.ok("info", "a1")["notices"]))  # 한 번만

    def test_blocked_rotate_moves_right_away_without_a_handoff(self):
        self.started()
        self.set_busy()
        self.write("usage", {"t1": rejected(), "t2": usage(0.1)})
        got = self.ok("rotate", "a1")
        self.assertTrue(got["forced"])
        handoff = got["handoff"]
        self.assertEqual((handoff["sent"], handoff["finished"], handoff["waited_seconds"]), (False, False, 0))
        self.assertIn("막혀", handoff["skipped"])
        self.assertNotIn("곧 교대한다", self.inbox())

    def test_empty_prompt_in_settings_turns_it_off(self):
        self.set_agent({"handoff_prompt": "", "handoff_wait_seconds": 20})
        _, _, last = self.waited()
        self.assertEqual(last["outcome"], "done", last)
        self.assertEqual((last["handoff"]["sent"], last["handoff"]["finished"]), (False, False))
        self.assertIn("handoff_prompt", last["handoff"]["skipped"])
        self.assertNotIn("곧 교대한다", self.inbox())
        self.assertEqual(self.ok("info", "a1")["token"], "t2")

    def test_prompt_from_settings(self):
        self.set_agent({"handoff_prompt": "기록 남기고 끝내라", "handoff_wait_seconds": 20})
        _, _, last = self.waited()
        self.assertEqual((last["handoff"]["sent"], last["handoff"]["finished"]), (True, True), last)
        self.assertIn("[agent → a1] 기록 남기고 끝내라", self.inbox())
        self.assertNotIn("곧 교대한다", self.inbox())

    def test_send_failure_skips_and_is_recorded(self):
        self.started()
        self.set_lines("nosocket", "1")  # 받은 편지함 소켓이 없다 — 글을 받을 수 없는 꼴
        sid = self.ok("info", "a1")["session_id"]
        self.set_busy()
        self.set_usage(t1=0.99, t2=0.1)
        self.ok("rotate", "a1")
        self.set_status("idle")
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "rotate", 30))
        last = self.result(sid)
        self.assertEqual(last["outcome"], "done", last)
        self.assertEqual((last["handoff"]["sent"], last["handoff"]["finished"]), (False, False))
        self.assertIn("보내지 못했다", last["handoff"]["skipped"])
        self.assertIn("인계", last["detail"])
        self.assertEqual(self.ok("info", "a1")["token"], "t2")

    def test_without_a_conversation_there_is_nothing_to_hand_off(self):
        _, _, last = self.waited(prompt=False)
        self.assertEqual(last["outcome"], "done", last)
        self.assertFalse(last["handoff"]["sent"])
        self.assertIn("대화 기록", last["handoff"]["skipped"])
        self.assertNotIn("곧 교대한다", self.inbox())

    def test_config_knows_the_handoff_entries(self):
        example = self.ok("config", "example")["agents"]["agent"]
        self.assertIn("handoff_prompt", example)
        self.assertIn("handoff_wait_seconds", example)
        self.set_agent({"handoff_prompt": "", "handoff_wait_seconds": 30})
        self.assertEqual(self.agent("config", "check").returncode, 0)
        self.set_agent({"handoff_prompt": 3, "handoff_wait_seconds": 0})
        done = self.agent("config", "check")
        self.assertEqual(done.returncode, 1, done.stdout)
        said = " ".join(json.loads(done.stdout)["problems"])
        self.assertIn("handoff_prompt", said)
        self.assertIn("handoff_wait_seconds", said)


T3 = "sk-ant-oatXX-" + "FAKETHREE" * 4  # 셋째 토큰(다시 판정이 처음과 다른 토큰을 고르는 꼴) — 시험 안에서만


class RecheckTest(Base):
    """쉴 때를 기다려 옮기는 rotate 는 Claude 를 내리기 바로 전(쉼·인계 턴·살아 있는 일 기다림이 다 끝난 뒤)에 agent-auth check 를
    다시 부른다 — 기다리는 사이 판정이 바뀌었으면(그 창이 풀림) 쓸데없는 교대를 하지 않는다(2026-12-16 실측: 13:54 에 건 교대가
    14:00 리셋 뒤 14:13 에 내려 바로 다음 살핌이 되돌리는 교대를 다시 걸었다). keep·none(·to 가 지금 토큰)이면 내리지 않고 기다림을
    거두고(결과 cancelled), switch 의 to 가 바뀌면 새 to 로, 다시 판정을 못 하면(못 잼) 처음 판정대로 옮긴다."""

    def setUp(self):
        super().setUp()
        self.set_lines("turn", "1.5")
        self.set_agent({"handoff_wait_seconds": 20})

    def inbox(self):
        path = os.path.join(self.bin, "inbox.log")
        if not os.path.exists(path):
            return ""
        with open(path) as f:
            return f.read()

    def watch_log(self):
        path = os.path.join(self.home, "watch.log")
        if not os.path.exists(path):
            return ""
        with open(path) as f:
            return f.read()

    def waiting(self, **fives):
        """a1 을 띄워 일하는 중(busy)에 t1 이 문턱만 넘은 rotate 를 건다(쉴 때 기다림). (세션 id, 띄운 횟수)."""
        sid = self.started()["session_id"]
        runs = len(self.runs())
        self.set_busy()
        self.set_usage(**(fives or {"t1": 0.99, "t2": 0.1}))
        got = self.ok("rotate", "a1")
        self.assertTrue(got["waiter"]["waiting"], got)
        self.assertEqual(got["result"], "switch")
        return sid, runs

    def finished(self, sid):
        self.set_status("idle")
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "rotate", 30))
        return self.result(sid)

    def test_keep_on_the_recheck_withdraws_the_wait_without_stopping(self):
        sid, runs = self.waiting()
        self.set_usage(t1=0.05, t2=0.1)  # 기다리는 사이 t1 의 창이 풀렸다 — 다시 판정하면 keep
        last = self.finished(sid)
        self.assertEqual(last["outcome"], "cancelled", last)
        self.assertTrue(last["detail"].startswith("내리기 직전 다시 판정 — 옮기지 않음("), last)
        self.assertTrue(last["handoff"]["sent"], last)
        self.assertEqual(len(self.runs()), runs)  # 내리지도 다시 띄우지도 않았다
        self.assertFalse(os.path.exists(os.path.join(self.bin, "turn.cut")))
        # 인계 글을 보냈으니 거뒀다고 한 줄(send 와 같은 길, --from agent) — 그 글로 턴이 하나 더 돌 수 있다(가짜 turn)
        self.assertTrue(wait_for(lambda: "[agent → a1] 교대를 거뒀다 — 그대로 이어 가라" in self.inbox()), self.inbox())
        seen = self.ok("state", "a1")
        self.assertIn(seen["state"], ("idle", "busy"), seen)  # 내리는 중(stopping)이 아니다
        self.assertIsNone(seen["pending"], seen)
        info = self.ok("info", "a1")
        self.assertEqual(info["token"], "t1")
        self.assertFalse(any("실패" in note for note in info["notices"]), info["notices"])
        self.assertIn("내리기 직전 다시 판정 — 옮기지 않음", self.watch_log())

    def test_none_on_the_recheck_keeps_the_token_as_it_is(self):
        sid, runs = self.waiting()
        self.set_usage(t1=0.99, t2=0.99)  # 갈 토큰이 없어졌다 — none
        last = self.finished(sid)
        self.assertEqual(last["outcome"], "cancelled", last)
        self.assertTrue(last["detail"].startswith("내리기 직전 다시 판정 — 옮기지 않음("), last)
        self.assertEqual(len(self.runs()), runs)
        self.assertEqual(self.ok("info", "a1")["token"], "t1")
        self.assertIsNone(self.ok("state", "a1")["pending"])

    def test_another_target_on_the_recheck_moves_to_the_new_one(self):
        tokens = dict(self.parts["tokens"])
        tokens["t3"] = dict(tokens["t2"], token=T3, policy=dict(tokens["t2"]["policy"], order=3))
        self.write("tokens", tokens)
        sid, _ = self.waiting(t1=0.99, t2=0.1, t3=0.1)
        self.set_usage(t1=0.99, t2=0.99, t3=0.1)  # 기다리는 사이 t2 도 문턱을 넘었다 — 다시 고르면 t3
        last = self.finished(sid)
        self.assertEqual(last["outcome"], "done", last)
        self.assertIn("t3", last["detail"])
        self.assertIn("다시 판정", last["detail"])
        self.assertEqual(self.ok("info", "a1")["token"], "t3")
        self.assertEqual((self.runs()[-1]["token"], self.runs()[-1]["args"][-2:]), (T3, ["--resume", sid]))

    def test_an_unmeasured_recheck_moves_as_first_judged(self):
        sid, _ = self.waiting()
        self.write("usage", {"t2": usage(0.1)})  # t1 을 재지 못한다 — 다시 판정할 근거가 없다
        last = self.finished(sid)
        self.assertEqual(last["outcome"], "done", last)
        self.assertIn("처음 판정대로", last["detail"])
        self.assertEqual(self.ok("info", "a1")["token"], "t2")

    def test_the_same_judgement_on_the_recheck_moves_as_before(self):
        sid, _ = self.waiting()
        last = self.finished(sid)
        self.assertEqual(last["outcome"], "done", last)
        self.assertNotIn("다시 판정", last["detail"])
        self.assertEqual(self.ok("info", "a1")["token"], "t2")
        self.assertNotIn("교대를 거뒀다", self.inbox())
