"""살핌 프로세스와 알림 — 붙이고 내리기, 막힌 에이전트 옮기기, 확인 창·쓸 토큰 없음 알림.

시험 자리·가짜 도구는 agent_base.py(Base·FarBase), 어느 소스가 바뀌면 이 묶음을 도는지는 groups.json.
"""
import json
import os
import re
import subprocess
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from agent_base import Base, NO_TOKEN_NOTICE, SCRIPTS, TOKENS, WATCHER, box, rejected, usage, wait_for  # noqa: E402


class WatchTest(Base):
    """에이전트마다 살핌 프로세스 하나 — start 가 떼어 띄우고, 간격마다 자기 에이전트 하나만 rotate 하고, stop·discard·remove 가
    내린다. 이미 떠 있는 에이전트에는 그 에이전트를 대상으로 한 명령(state·info·send·rotate·restart, rotate --all)이 붙인다.
    시험은 간격을 짧게 준다(AGENTS_AGENT_WATCH_SECONDS — .env.test 값은 다른 시험을 흔들지 않게 길다)."""
    EVERY = "0.4"

    def setUp(self):
        super().setUp()
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = self.EVERY

    def watcher(self):
        """적힌 살핌 프로세스 pid(없으면 None). start 는 살핌 프로세스를 떼어 띄우고 바로 돌아온다 — 그것이 제 pid 를 적기까지는
        조금 걸리므로 처음 값은 wait_for(self.watcher) 로 기다린다(바로 읽어 None 을 집던 흔들림)."""
        path = os.path.join(self.home, "records", "watch.json")
        if not os.path.exists(path):
            return None
        with open(path) as f:
            return json.load(f)["pid"]

    def alive(self, pid):
        done = subprocess.run(["ps", "-o", "command=", "-p", str(pid)], stdout=subprocess.PIPE, universal_newlines=True)
        return done.returncode == 0 and WATCHER in done.stdout

    def watchers(self):
        """이 시험 자리(self.top)의 살핌 프로세스 pid 들."""
        done = subprocess.run(["pgrep", "-f", "%s.*%s" % (re.escape(WATCHER), re.escape(self.top))], stdout=subprocess.PIPE,
                              universal_newlines=True)
        return sorted(int(p) for p in done.stdout.split())

    def gone(self, pid):
        # SIGTERM 을 받은 살핌 프로세스는 하던 살핌을 마치고 끝난다 — 부하에서는 10초를 넘길 수 있어 넉넉히
        return wait_for(lambda: not self.alive(pid), 30)

    def log(self):
        path = os.path.join(self.home, "watch.log")
        if not os.path.exists(path):
            return ""
        with open(path) as f:
            return f.read()

    def inbox(self):
        path = os.path.join(self.bin, "inbox.log")
        if not os.path.exists(path):
            return ""
        with open(path) as f:
            return f.read()

    def test_start_attaches_one_watcher_that_stop_takes_down(self):
        got = self.started()
        pid = got["watch"]["pid"]
        self.assertEqual((got["watch"]["alive"], got["watch"]["every"]), (True, float(self.EVERY)))
        self.assertTrue(self.alive(pid))
        self.assertEqual(self.watcher(), pid)
        for _ in range(3):  # 다시 물어도 겹쳐 띄우지 않는다
            self.assertEqual(self.ok("state", "a1")["watch"], {"pid": pid, "alive": True, "every": float(self.EVERY)})
        self.assertEqual(self.ok("info", "a1")["watch"]["pid"], pid)
        time.sleep(1.5)  # 몇 번 살펴도(지금 토큰을 계속 써도 된다 — keep) 그대로
        self.assertEqual(self.watchers(), [pid])
        self.assertEqual(self.ok("info", "a1")["token"], "t1")
        self.ok("stop", "a1", "--force")
        self.assertTrue(self.gone(pid))
        self.assertIsNone(self.watcher())
        self.assertEqual(self.ok("state", "a1")["watch"], {"pid": None, "alive": False, "every": None})
        self.assertEqual(self.watchers(), [])  # 내려간 에이전트에는 붙이지 않는다
        self.assertIn("살핌 시작", self.log())
        self.assertIn("끝", self.log().splitlines()[-1])

    def test_watcher_moves_a_blocked_agent_by_itself_and_nudges_it(self):
        sid = self.started()["session_id"]
        pid = wait_for(self.watcher)
        self.set_status("busy")
        self.write("usage", {"t1": rejected(), "t2": usage(0.1)})
        self.assertTrue(wait_for(lambda: self.ok("info", "a1")["token"] == "t2"))
        self.assertEqual((self.runs()[-1]["token"], self.runs()[-1]["args"][-2:]), (TOKENS["t2"], ["--resume", sid]))
        self.assertTrue(wait_for(lambda: "토큰이 t1에서 t2로 바뀌어 다시 떴다 — 하던 일을 이어 가라." in self.inbox()))
        self.assertNotIn("coding", self.inbox())
        time.sleep(1.2)  # 다시 뜬 뒤에도 같은 살핌 프로세스가 이어 본다(옮긴 뒤 t2 는 keep)
        self.assertEqual((self.watcher(), self.watchers()), (pid, [pid]))
        self.assertEqual(self.ok("info", "a1")["token"], "t2")
        self.assertIn("t2", self.log())

    def test_watcher_lives_through_a_failure_and_logs_it_once(self):
        self.started()
        pid = wait_for(self.watcher)
        with open(self.files["usage"], "w") as f:
            f.write("{깨짐")  # 사용률을 못 읽는 일시 오류 — rotate 가 멈춘다
        self.assertTrue(wait_for(lambda: "실패" in self.log()))
        time.sleep(1.5)
        self.assertTrue(self.alive(pid))
        self.assertEqual(sum("실패" in line for line in self.log().splitlines()), 1)  # 같은 실패는 한 줄만
        self.set_status("busy")
        self.write("usage", {"t1": rejected(), "t2": usage(0.1)})
        self.assertTrue(wait_for(lambda: self.ok("info", "a1")["token"] == "t2"))
        self.assertEqual(self.watcher(), pid)

    def test_restart_and_rotate_renew_the_watcher_and_remove_ends_it(self):
        """손으로 부른 restart·rotate 는 살핌 프로세스도 지금 코드로 다시 붙인다(판을 반영한 뒤 restart 만으로 살핌도 새
        판이 되게, 전에는 떠 있는 살핌을 그대로 둬 stop → start 를 또 해야 했다): 떠 있던 것은 내리고 새로 띄운다 — 하나만 남는다.
        살핌이 스스로 부른 rotate 는 자기를 내리지 않는다(test_watcher_moves_a_blocked_agent_by_itself_and_nudges_it)."""
        self.started()
        pid = wait_for(self.watcher)
        self.ok("restart", "a1", "--force")
        self.assertTrue(self.gone(pid))
        new = wait_for(lambda: self.watcher() if self.watcher() not in (None, pid) else None)
        self.assertTrue(new and self.alive(new))
        self.assertEqual(self.watchers(), [new])
        self.ok("rotate", "a1")  # keep 이어도 갈아 태운다
        self.assertTrue(self.gone(new))
        newer = wait_for(lambda: self.watcher() if self.watcher() not in (None, new) else None)
        self.assertTrue(newer and self.alive(newer))
        self.assertEqual(self.watchers(), [newer])
        self.assertEqual(self.ok("remove", "a1", "--force")["then"], "remove")
        self.assertTrue(self.gone(newer))
        self.assertEqual(self.watchers(), [])

    def test_forced_restart_and_rotate_mark_relaunching_before_stopping_claude(self):
        """강제 restart·rotate 는 Claude 를 내리기 전에 '다시 띄우는 중'(starting) 표시를 건다 — 내린 뒤 다시 띄우기까지 표시가
        없으면 그 사이 살핌 프로세스가 두 번 잇따라 absent 를 보고 스스로 끝난다(토큰 교체·확인 창 알림을 조용히 잃는다)."""
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = "60"  # 손으로 부른 것만 보게
        sid = self.started()["session_id"]
        self.set_lines("term_snapshot", "1")

        def marks():
            names = sorted(n for n in os.listdir(self.bin) if n.startswith("term."))
            got = []
            for name in names:
                with open(os.path.join(self.bin, name)) as f:
                    got.append(json.loads(f.read()))
                os.remove(os.path.join(self.bin, name))
            return got
        self.ok("restart", "a1", "--force")
        got = marks()
        self.assertEqual([(m or {}).get("state") for m in got], ["starting"], got)
        self.assertEqual(self.state(), "idle")
        with open(os.path.join(self.home, "records", sid + ".json")) as f:
            self.assertNotIn("state", json.load(f))  # 다 띄운 뒤 표시는 지운다
        self.set_status("busy")
        self.write("usage", {"t1": rejected(), "t2": usage(0.1)})
        self.assertTrue(self.ok("rotate", "a1")["forced"])
        got = marks()
        self.assertEqual([(m or {}).get("state") for m in got], ["starting"], got)
        with open(os.path.join(self.home, "records", sid + ".json")) as f:
            self.assertNotIn("state", json.load(f))

    def test_discard_takes_down_a_watcher_that_is_still_there(self):
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = "60"  # 내려간 것을 스스로 알아차리기 전에
        self.started()
        pid = wait_for(self.watcher)
        self.assertTrue(pid and self.alive(pid))
        self.end_claude()
        self.ok("discard", "a1")
        self.assertTrue(self.gone(pid))

    def test_watcher_ends_by_itself_when_claude_is_gone(self):
        self.started()
        pid = wait_for(self.watcher)
        self.end_claude()  # Claude 만 스스로 끝났다(stop 을 거치지 않음)
        self.assertTrue(self.gone(pid))
        self.assertIsNone(self.watcher())
        self.assertIn("내려가", self.log().splitlines()[-1])

    def test_commands_attach_a_watcher_to_an_agent_that_has_none(self):
        self.started()
        for command in (["state", "a1"], ["info", "a1"], ["send", "a1", "안녕", "--from", "lead"], ["rotate", "a1"],
                        ["rotate", "--all"], ["restart", "a1"]):
            with self.subTest(command=command):
                old = wait_for(self.watcher)
                os.kill(old, 15)
                self.assertTrue(self.gone(old))
                self.ok(*command)
                new = wait_for(lambda: self.watcher() if self.watcher() != old and self.alive(self.watcher()) else None)
                self.assertTrue(new, command)
                self.assertEqual(self.watchers(), [new])
                self.assertTrue(wait_for(lambda: self.state() == "idle"))

    def test_rotate_says_whether_it_nudged(self):
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = "60"  # 손으로 부른 rotate 만 보게 — 살핌 프로세스는 그동안 움직이지 않는다
        sid = self.started()["session_id"]
        self.set_status("busy")
        self.write("usage", {"t1": rejected(), "t2": usage(0.1)})
        got = self.ok("rotate", "a1")
        self.assertEqual((got["forced"], got["nudged"]), (True, True))
        self.assertIn("[agent → a1] 토큰이 t1에서 t2로 바뀌어 다시 떴다 — 하던 일을 이어 가라.", self.inbox())
        self.assertEqual(self.ok("rotate", "a1")["nudged"], False)  # 옮기지 않았으면(keep) 보내지 않는다
        # 받을 수 없으면(소켓 없음) rotate 는 성공, nudged false 와 notices 한 줄
        self.set_lines("nosocket", "1")
        self.write("usage", {"t1": usage(0.1), "t2": rejected()})
        got = self.ok("rotate", "a1")
        self.assertEqual((got["forced"], got["to"], got["nudged"]), (True, "t1", False))
        self.assertTrue(any("글" in note for note in got["notices"]), got)
        self.assertEqual(self.ok("info", "a1")["token"], "t1")
        self.assertEqual((self.result(sid)["what"], self.result(sid)["outcome"]), ("rotate", "done"))

    def test_waited_rotate_nudges_after_the_relaunch(self):
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = "60"  # 손으로 부른 rotate 만 보게 — 살핌 프로세스는 그동안 움직이지 않는다
        sid = self.started()["session_id"]
        self.set_busy()
        self.set_usage(t1=0.99, t2=0.1)
        got = self.ok("rotate", "a1")
        self.assertEqual((got["forced"], got["nudged"]), (False, False))
        self.set_status("idle")
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "rotate"))
        self.assertIn("글", self.result(sid)["detail"])
        self.assertTrue(wait_for(lambda: "토큰이 t1에서 t2로" in self.inbox()))


class WaitingAlertTest(Base):
    """확인 창 기다림(Claude 의 상태 waiting — AskUserQuestion 창·권한 묻기·붙잡힌 세션 간 글) — state·info 가 몇 분째인지와 무슨 창인지
    보이고, 살핌 프로세스가 문턱(AGENTS_AGENT_WAITING_ALERT_SECONDS)을 넘으면 그 에이전트의 부모(hierarchy)에게 한 줄 알리고,
    풀릴 때까지 같은 간격으로 되풀이한다. 마지막 알린 때는 그 세션 기록(agent-home alert)에 — 살핌 프로세스가 다시 떠도 간격 안에는
    또 알리지 않는다. 가짜 claude 는 bin/status·since·waiting_for 로 등록을 적는다."""
    EVERY = "0.3"
    watcher = WatchTest.watcher
    alive = WatchTest.alive
    gone = WatchTest.gone
    log = WatchTest.log

    def setUp(self):
        super().setUp()
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = self.EVERY
        self.env["AGENTS_AGENT_WAITING_ALERT_SECONDS"] = "1"

    def route(self):
        """부모(boss — 손으로 띄운 윗선 세션, 세팅의 세션 가리킴)가 떠 있는 꼴."""
        self.hand_session("boss")

    def told(self):
        return [r["message"]["content"] for r in self.inbox_rows() if "확인 창" in r["message"]["content"]]

    def box(self, minutes, waiting_for="permission prompt"):
        self.set_lines("since", str(int((time.time() - minutes * 60) * 1000)))
        self.set_lines("waiting_for", waiting_for)
        self.set_status("waiting")

    def said(self, sid, *rows, home=None):
        """대화 기록 끝에 줄을 더한다(가짜 claude 가 첫 지시로 만든 기록)."""
        found = [os.path.join(d, sid + ".jsonl") for d in
                 [os.path.join(home or self.home, "projects", n) for n in os.listdir(os.path.join(home or self.home, "projects"))]
                 if os.path.exists(os.path.join(d, sid + ".jsonl"))]
        with open(found[0], "a") as f:
            for row in rows:
                f.write(json.dumps(row) + "\n")

    def calls(self, sid, tool, home=None):
        self.said(sid, {"type": "assistant", "message": {"role": "assistant", "content": [
            {"type": "tool_use", "id": "toolu_9", "name": tool, "input": {}}]}}, {"type": "data-flow-records"}, home=home)

    def test_state_and_info_show_how_long_and_what_box(self):
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = "60"  # 알림은 이 시험의 몫이 아니다
        sid = self.started()["session_id"]
        self.assertIsNone(self.ok("state", "a1")["waiting"])
        self.calls(sid, "Bash")
        self.box(20)
        for command in ("state", "info"):
            got = self.ok(command, "a1")
            self.assertEqual(got["state"], "waiting", command)
            box = got["waiting"]
            self.assertEqual((box["minutes"], box["for"], box["tool"], box["what"], box["told"]),
                             (20, "permission prompt", "Bash", "Bash 허락 묻기", None), command)
            self.assertTrue(box["since"].startswith("20"))
        self.calls(sid, "AskUserQuestion")
        self.set_lines("waiting_for", "input needed")
        self.assertEqual(self.ok("state", "a1")["waiting"]["what"], "질문 창(AskUserQuestion)")
        self.said(sid, {"type": "user", "message": {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "toolu_9", "content": "x"}]}})
        self.set_lines("waiting_for", "permission prompt")  # 도구 부름 없는 허락 — 붙잡힌 세션 간 글
        self.assertEqual(self.ok("info", "a1")["waiting"]["what"], "허락 묻기(도구 부름 아님 — 다른 세션의 글 받기 등)")
        self.set_status("idle")
        self.assertEqual((self.state(), self.ok("state", "a1")["waiting"], self.ok("info", "a1")["waiting"]),
                         ("idle", None, None))

    def test_watcher_tells_upward_past_the_threshold_and_again_each_interval_until_released(self):
        self.route()
        sid = self.started()["session_id"]
        self.calls(sid, "Bash")
        began = time.time()
        self.box(20)
        self.assertTrue(wait_for(lambda: self.told(), 10), self.log())
        self.assertEqual(self.told()[0], "[agent → boss] a1 이 확인 창에서 20분째 기다린다(Bash 허락 묻기 · 기기 me)")
        # 되풀이를 조건으로 기다린다(고정 3.2초는 부하에서 살핌이 느려 한 번만 알린 채 끝났다).
        # 살핌은 0.3초마다, 알림은 1초마다만 — 흐른 시간에 견줘 1초 간격보다 잦지 않다
        self.assertTrue(wait_for(lambda: len(self.told()) >= 2, 20), self.told())
        count = len(self.told())
        self.assertLessEqual(count, int(time.time() - began) + 1, self.told())
        told = self.ok("state", "a1")["waiting"]["told"]
        self.assertTrue(told["count"] >= count - 1 and told["at"].startswith("20"), told)
        self.set_status("idle")
        self.assertTrue(wait_for(lambda: "풀림" in self.log(), 5), self.log())
        after = len(self.told())
        time.sleep(1.5)
        self.assertEqual(len(self.told()), after)  # 풀리면 멈춘다
        with open(os.path.join(self.home, "records", sid + ".json")) as f:
            self.assertNotIn("alert", json.load(f))

    def test_threshold_counts_from_when_the_box_came_up(self):
        self.env["AGENTS_AGENT_WAITING_ALERT_SECONDS"] = "2.5"
        self.route()
        self.started()
        shown = time.time()
        self.box(0)
        time.sleep(1.2)
        told = self.told()
        if time.time() - shown < 2.3:  # 부하로 이 줄이 문턱(2.5초) 가까이 밀렸으면 "아직 없음"을 단정하지 않는다(일꾼 여럿에서 흔들림)
            self.assertEqual(told, [])  # 문턱 전에는 알리지 않는다
        self.assertTrue(wait_for(lambda: self.told(), 6), self.log())
        self.assertIn("0분째", self.told()[0])

    def test_a_new_watcher_does_not_tell_again_inside_the_interval(self):
        self.env["AGENTS_AGENT_WAITING_ALERT_SECONDS"] = "60"  # 창은 20분 전에 떴다 — 첫 알림은 바로, 다음은 60초 뒤
        self.route()
        self.started()
        self.box(20)
        self.assertTrue(wait_for(lambda: self.told(), 10), self.log())
        old = wait_for(self.watcher)
        os.kill(old, 15)
        self.assertTrue(self.gone(old))
        self.ok("state", "a1")  # 새 살핌 프로세스를 붙인다
        new = wait_for(lambda: self.watcher() if self.watcher() not in (None, old) else None)
        self.assertTrue(new)
        time.sleep(1.5)
        self.assertEqual(len(self.told()), 1)  # 기록에 남은 마지막 알린 때로 간격을 지킨다

    def test_without_a_parent_it_is_quiet_but_visible(self):
        self.started()
        os.remove(os.path.join(self.home, "records", "hierarchy.json"))  # 부모 없음(이 기능 전에 띄운 에이전트 꼴)
        self.box(20)
        self.assertTrue(wait_for(lambda: "부모" in self.log(), 10), self.log())
        box = self.ok("state", "a1")["waiting"]
        self.assertEqual((box["minutes"], box["told"]), (20, None))
        self.assertTrue(self.alive(self.watcher()))
        self.assertEqual(sum("부모" in line for line in self.log().splitlines()), 1)  # 같은 글은 한 줄만


class NoTokenAlertTest(Base):
    """쓸 토큰 없음(agent-auth check 의 none): 살핌이 처음 보면 그 에이전트의 부모에게 한 줄 알리고, 풀릴 때(keep·
    switch) 한 줄 더 — 그 사이에는 되풀이하지 않는다(none 은 보통 풀 전체 고갈이라 에이전트 전부가 한꺼번에 켜지고
    부모도 같은 풀이라 되풀이한 글은 쌓이기만 했다). 부모 기록이 없으면 보내지 않고 살핌 로그(같은 글은 한 줄)와 state·info 의 notices 에
    보인다. 기록은 그 세션 기록의 알림 종류 칸(agent-home alert --kind)."""
    EVERY = "0.3"
    watcher = WatchTest.watcher
    log = WatchTest.log

    def setUp(self):
        super().setUp()
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = self.EVERY
        self.env["AGENTS_AGENT_WAITING_ALERT_SECONDS"] = "1"

    def told(self):
        return [r["message"]["content"] for r in self.inbox_rows() if "쓸 토큰이 없다" in r["message"]["content"]]

    def cleared(self):
        return [r["message"]["content"] for r in self.inbox_rows() if "쓸 토큰이 다시 생겼다" in r["message"]["content"]]

    def no_token(self):
        self.write("usage", {"t1": usage(0.99), "t2": rejected()})

    def shown(self, command):
        return [n for n in self.ok(command, "a1")["notices"] if n.startswith(NO_TOKEN_NOTICE)]

    def test_watcher_tells_the_parent_once_when_it_starts_and_once_when_it_clears(self):
        self.hand_session("boss")
        sid = self.started()["session_id"]
        self.no_token()
        self.assertTrue(wait_for(lambda: self.told(), 10), self.log())
        self.assertTrue(self.told()[0].startswith("[agent → boss] a1 에 쓸 토큰이 없다(지금 토큰 t1"), self.told())
        time.sleep(3.5)  # 되풀이 간격(1초)을 몇 번 넘겨도 다시 알리지 않는다(살핌은 0.3초마다)
        self.assertEqual(len(self.told()), 1, self.told())
        for command in ("state", "info"):
            self.assertEqual(len(self.shown(command)), 1, command)
        self.assertEqual(self.cleared(), [])
        self.set_usage(t1=0.1, t2=0.1)  # 풀림(keep)
        self.assertTrue(wait_for(lambda: self.cleared(), 10), self.log())
        self.assertEqual(self.cleared(), ["[agent → boss] a1 에 쓸 토큰이 다시 생겼다(기기 me) — 토큰을 갈 수 있다"])
        self.assertTrue(wait_for(lambda: "쓸 토큰 생김" in self.log(), 10), self.log())
        time.sleep(1.5)
        self.assertEqual((len(self.told()), len(self.cleared())), (1, 1))  # 풀림도 한 번
        with open(os.path.join(self.home, "records", sid + ".json")) as f:
            self.assertNotIn("alert:no-token", json.load(f))
        self.assertEqual(self.shown("state"), [])
        self.no_token()  # 다시 켜지면 다시 처음 한 번
        self.assertTrue(wait_for(lambda: len(self.told()) == 2, 10), self.log())

    def test_unmeasured_token_holds_the_alert_without_clearing(self):
        """지금 토큰을 못 재면 check 는 keep(못 잼)을 답한다 — 풀림이 아니라 판정 보류: 켜짐 기록을 두고 풀림을 보내지 않는다(리뷰
        전에는 "쓸 토큰이 다시 생겼다"가 거짓으로 나갔다)."""
        self.hand_session("boss")
        self.started()
        self.no_token()
        self.assertTrue(wait_for(lambda: self.told(), 10), self.log())
        self.write("usage", {"t1": {"error": "network"}, "t2": rejected()})  # 지금 토큰 못 잼 → keep(못 잼)
        time.sleep(2.0)  # 살핌 여러 번(0.3초마다)
        self.assertEqual(self.cleared(), [], self.log())
        self.assertEqual(len(self.shown("state")), 1)  # 켜짐 그대로
        self.set_usage(t1=0.1, t2=0.1)  # 잰 값으로 keep — 풀림
        self.assertTrue(wait_for(lambda: self.cleared(), 10), self.log())
        self.assertEqual(len(self.told()), 1)

    def test_a_start_that_could_not_be_sent_is_sent_on_a_later_look(self):
        self.started()  # 부모 boss(손 세션)가 아직 떠 있지 않다 — 보내지 못한다
        self.no_token()
        self.assertTrue(wait_for(lambda: "쓸 토큰 없음 — 부모 boss 에 보내지 못했다" in self.log(), 10), self.log())
        self.assertEqual(self.told(), [])
        self.hand_session("boss")
        self.assertTrue(wait_for(lambda: self.told(), 10), self.log())
        time.sleep(1.5)
        self.assertEqual(len(self.told()), 1, self.told())  # 보낸 뒤에는 되풀이하지 않는다

    def test_a_clear_that_could_not_be_sent_is_sent_on_a_later_look(self):
        boss, _ = self.hand_session("boss")
        self.started()
        self.no_token()
        self.assertTrue(wait_for(lambda: self.told(), 10), self.log())
        boss.terminate()
        boss.wait()
        self.set_usage(t1=0.1, t2=0.1)  # 풀림 — 부모가 내려가 있어 보내지 못한다
        self.assertTrue(wait_for(lambda: "쓸 토큰 없음 풀림 — 부모 boss 에 보내지 못했다" in self.log(), 10), self.log())
        self.assertEqual(len(self.shown("state")), 1)  # 기록은 두고 다음 살핌에 다시
        self.hand_session("boss")
        self.assertTrue(wait_for(lambda: self.cleared(), 10), self.log())
        self.assertTrue(wait_for(lambda: "쓸 토큰 생김" in self.log(), 10), self.log())
        time.sleep(1.5)
        self.assertEqual(len(self.cleared()), 1, self.cleared())
        self.assertEqual(self.shown("state"), [])

    def test_without_a_parent_it_is_logged_once_and_shown_in_state_and_info(self):
        self.started()
        os.remove(os.path.join(self.home, "records", "hierarchy.json"))  # 부모 없음
        self.no_token()
        self.assertTrue(wait_for(lambda: "쓸 토큰 없음 — 부모 기록이 없어 알리지 않는다" in self.log(), 10), self.log())
        time.sleep(1.5)
        self.assertEqual(sum("부모 기록이 없어" in line for line in self.log().splitlines()), 1, self.log())  # 같은 글은 한 줄
        for command in ("state", "info"):
            self.assertEqual(len(self.shown(command)), 1, command)
        self.assertEqual(self.told(), [])
        self.set_usage(t1=0.1, t2=0.1)  # 알린 적이 없으면 풀림도 보내지 않는다(기록만 거둔다)
        self.assertTrue(wait_for(lambda: "쓸 토큰 생김" in self.log(), 10), self.log())
        self.assertEqual(self.cleared(), [])


class AlertTextTest(unittest.TestCase):
    """알림 표의 글 채우기: 풀림 글(cleared)은 칸 설명대로 name·machine·count 를 받고, 모르는 열쇠는 '{열쇠}'
    그대로 둔다 — 알림을 더하다 칸 이름을 틀려도 KeyError 로 한 번 보기가 죽지 않게."""

    def test_cleared_text_gets_count_and_unknown_keys_stay(self):
        sys.path.insert(0, SCRIPTS)
        from agent.libs import look, parent
        sent = []
        row = look.ALERTS[1]._replace(cleared="{name} {machine} {count}번 {nope}", to=lambda agent: {"name": "boss"})

        class Agent(object):
            name, machine = "a1", "me"

        kept = parent.deliver
        parent.deliver = lambda to, text, sender: sent.append(text)
        try:
            self.assertTrue(look._cleared(Agent(), row, look._Log([]), 3))
        finally:
            parent.deliver = kept
        self.assertEqual(sent, ["a1 me 3번 {nope}"])

    def test_every_alert_text_fills_with_its_fields(self):
        sys.path.insert(0, SCRIPTS)
        from agent.libs import look
        fields = {"name": "a1", "machine": "me", "parent": "boss", "count": 1, "why": "x", "minutes": 20, "what": "창",
                  "token": "t1", "reason": "r"}
        for row in look.ALERTS:
            for text in (row.text, row.sent, row.failed, row.nobody, row.off, row.cleared):
                if text:
                    self.assertNotIn("{", look._say(text, **fields), text)
