"""send — 받는 쪽이 돌지 않을 때 세션 가리킴(손 세션)으로 보내는 길.

시험 자리·가짜 도구는 agent_base.py(Base·FarBase), 어느 소스가 바뀌면 이 묶음을 도는지는 groups.json.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from agent_base import Base, FarBase, SID_FORM, wait_for  # noqa: E402


class SessionPointTest(Base):
    """세팅 agents.agent.sessions 의 세션 가리킴({"home", "session"[, "folder"][, "machine"]}) — 플러그인으로 띄우지 않은 세션의
    홈에서 이름이 같고 살아 있는 등록의 소켓을 그때그때 읽어 직접 쓴다(가짜 claude 의 가짜 소켓). send 가 받는 쪽 플러그인 에이전트를
    못 찾았을 때의 길이자, 부모가 손 세션일 때(send --upward·확인 창 알림 — test_parent.py)의 길."""

    def setUp(self):
        super().setUp()
        self.up_home = os.path.join(self.top, "up-home")
        self.up_work = os.path.join(self.top, "up-work")
        os.makedirs(self.up_work)

    def upper(self, name="mgr", cwd=None):
        return self.hand_session(name, self.up_home, cwd or self.up_work)

    def down(self, proc):
        proc.terminate()
        proc.wait()
        self.assertTrue(wait_for(lambda: not os.path.exists(
            os.path.join(self.up_home, "sessions", "%d.json" % proc.pid))))

    def point(self, **extra):
        self.set_agent({"sessions": {"mgr": dict({"home": self.up_home, "session": "mgr"}, **extra)}})

    def test_session_point_writes_to_the_live_socket_and_follows_a_new_one(self):
        os.makedirs(os.path.join(self.up_home, "sessions"))
        with open(os.path.join(self.up_home, "sessions", "999999.json"), "w") as f:  # 강제로 꺼져 남은 낡은 등록
            json.dump({"pid": 999999, "name": "mgr", "procStart": "x", "messagingSocketPath": "/nowhere"}, f)
        first, sock = self.upper()
        self.point()
        got = self.ok("send", "mgr", "끝났다 — 'B-1'", "--from", "a1")
        self.assertEqual((got["to"], got["from"], got["route"], got["sent"], got["socket"]),
                         ("mgr", "a1", "upward-session", True, sock))
        self.assertEqual(got["session"]["pid"], first.pid)
        self.assertRegex(got["msg_id"], SID_FORM)
        last = self.inbox_rows()[-1]
        self.assertEqual((last["type"], last["from"], last["message"]["content"], last["msg_id"]),
                         ("user", "a1", "[a1 → mgr] 끝났다 — 'B-1'", got["msg_id"]))
        self.assertEqual(set(last), {"type", "message", "from", "msg_id"})  # 보내는 쪽 이름 말고 꾸민 칸이 없다
        # 그 세션이 다시 뜨면(소켓이 바뀌면) 그때 읽은 새 소켓으로
        self.down(first)
        second, sock2 = self.upper()
        self.assertNotEqual(sock, sock2)
        self.assertEqual(self.ok("send", "mgr", "또", "--from", "a1")["socket"], sock2)
        # 살아 있는 것이 없으면 홈·이름·찾은 수를 알리고 멈춘다
        self.down(second)
        done = self.agent("send", "mgr", "hi", "--from", "a1")
        self.assertEqual(done.returncode, 2)
        for word in (self.up_home, "mgr", "0"):
            self.assertIn(word, done.stderr)
        # 같은 이름이 둘이면 추측하지 않는다 — folder 로 좁히면 된다
        other = os.path.join(self.top, "up-other")
        os.makedirs(other)
        self.upper()
        _, sock4 = self.upper(cwd=other)
        done = self.agent("send", "mgr", "hi", "--from", "a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("2", done.stderr)
        self.point(folder=other)
        self.assertEqual(self.ok("send", "mgr", "hi", "--from", "a1")["socket"], sock4)

    def test_plain_send_falls_back_to_the_session_point_and_hints_otherwise(self):
        self.upper()
        done = self.agent("send", "mgr", "hi", "--from", "a1")  # 세팅의 세션 가리킴 표에 없다
        self.assertEqual(done.returncode, 2)
        self.assertIn("돌고 있지 않다", done.stderr)
        self.assertIn("agents.agent.sessions", done.stderr)
        self.point()
        got = self.ok("send", "mgr", "hi", "--from", "a1")
        self.assertEqual((got["route"], got["sent"], got["from"]), ("upward-session", True, "a1"))
        self.assertTrue(any("sessions" in n for n in got["notices"]), got["notices"])
        self.assertEqual(self.inbox_rows()[-1]["message"]["content"], "[a1 → mgr] hi")
        # 플러그인 에이전트에 보내는 길은 그대로(어느 길로 갔는지) — 표에 boss 가 없어 부모는 mgr 로 준다
        self.ok("start", "a1", "--branch", "feat/a1", "--prompt", "준비", "--parent", "mgr")
        got = self.ok("send", "a1", "hi", "--from", "mgr")
        self.assertEqual(got["route"], "agent")
        self.ok("stop", "a1", "--force")


class FarSessionPointTest(FarBase):
    """세션 가리킴의 세션이 다른 기기에 있을 때 — machine 으로 그 기기의 실행 앞머리(place 가 아는 닿는 길) 너머에서 찾고 쓴다."""

    def setUp(self):
        super().setUp()
        self.up_home = os.path.join(self.far, "up-home")
        self.up_work = os.path.join(self.far, "up-work")
        os.makedirs(self.up_work)

    def test_session_point_on_another_machine(self):
        _, sock = self.hand_session("mgr", self.up_home, self.up_work)
        self.set_agent({"sessions": {"mgr": {"home": self.up_home, "session": "mgr", "machine": "far"}}})
        got = self.ok("send", "mgr", "hi", "--from", "a1")
        self.assertEqual((got["route"], got["socket"], got["session"]["machine"]), ("upward-session", sock, "far"))
        self.assertEqual(self.inbox_rows()[-1]["message"]["content"], "[a1 → mgr] hi")
        self.set_agent({"sessions": {"mgr": {"home": self.up_home, "session": "mgr", "machine": "nowhere"}}})
        self.assertEqual(self.agent("send", "mgr", "hi", "--from", "a1").returncode, 2)
