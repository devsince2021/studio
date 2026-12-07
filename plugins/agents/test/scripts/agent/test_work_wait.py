"""내리기 전 살아 있는 일 — 백그라운드 셸·하위 에이전트가 끝날 때까지(상한 안) 미룬다.

시험 자리·가짜 도구는 agent_base.py(Base·FarBase), 어느 소스가 바뀌면 이 묶음을 도는지는 groups.json.
"""
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from agent_base import Base, rejected, usage, wait_for  # noqa: E402


class WorkWaitTest(Base):
    """세션 안에서 아직 도는 일(직계 자식 백그라운드 셸·끝나지 않은 하위 에이전트)이 있으면 기다림 스크립트(stop·restart·remove·rotate)는
    쉼 뒤에도 그 일이 끝날 때까지(상한 안) 내리지 않는다. 상한을 넘기면 내리고, 죽인 일을 결과·부모·다시 뜬 세션에 알린다.
    손으로 부른 명령은 결과 notices 에 미룬다고 알리고, --force 는 죽인 일을 알린다(교대가 긴 시험을 함께 죽이지 않게).
    가짜 claude 는 bin/work_shell 이 있으면 직계 자식으로 셸 스냅숏 표지가 든 셸을 띄우고, 지우면 그 셸이 끝난다."""

    def setUp(self):
        super().setUp()
        self.set_agent({"work_wait_seconds": 30})

    def inbox(self):
        path = os.path.join(self.bin, "inbox.log")
        if not os.path.exists(path):
            return ""
        with open(path) as f:
            return f.read()

    def work_on(self):
        self.set_lines("work_shell", "repo-a1")
        self.assertTrue(wait_for(lambda: os.path.exists(os.path.join(self.bin, "work.pid"))))

    def work_off(self):
        os.remove(os.path.join(self.bin, "work_shell"))

    def cut(self):
        return os.path.exists(os.path.join(self.bin, "work.cut"))

    def subagent(self, sid, name, body):
        """그 세션의 하위 에이전트 기록(<홈>/projects/<열쇠>/<세션>/subagents/agent-<id>.meta.json — 실측 자리)."""
        key = re.sub(r"[^A-Za-z0-9]", "-", self.runs()[-1]["cwd"])
        folder = os.path.join(self.home, "projects", key, sid, "subagents")
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "agent-%s.meta.json" % name), "w") as f:
            json.dump(body, f)

    def test_restart_waits_for_a_background_shell_then_stops(self):
        sid = self.started()["session_id"]
        runs = len(self.runs())
        self.work_on()
        got = self.ok("restart", "a1")
        self.assertTrue(got["waiting"], got)
        said = " ".join(got["notices"])
        self.assertIn("살아 있는 일", said)
        self.assertIn("long test", said)
        self.assertIn("--force", said)
        time.sleep(1.5)
        self.assertEqual(len(self.runs()), runs)  # 쉬고 있어도 일이 도는 동안은 내리지 않았다
        self.assertIsNone(self.result(sid))
        self.work_off()
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "restart", 30))
        last = self.result(sid)
        self.assertEqual(last["outcome"], "done", last)
        self.assertIn("살아 있는 일이 끝난 뒤", last["detail"])
        self.assertFalse(self.cut())
        self.assertEqual(len(self.runs()), runs + 1)

    def pending_why(self):
        return ((self.ok("state", "a1").get("pending")) or {}).get("why") or ""

    def test_state_and_info_say_it_waits_for_live_work(self):
        """살아 있는 일 단계에서는 pending.why 가 "곧 내린다"가 아니라 그 단계 한 줄 — 무엇을(개수·첫 일), 늦어도 언제(상한), --force.
        stopping 으로 오래 서 있어도 멈춘 것으로 보이지 않게."""
        sid = self.started()["session_id"]
        self.work_on()
        self.ok("restart", "a1")
        self.assertTrue(wait_for(lambda: "살아 있는 일이 끝나길 기다림" in self.pending_why(), 15), self.pending_why())
        for command in ("state", "info"):
            pending = self.ok(command, "a1")["pending"]
            why = pending["why"]
            self.assertEqual(pending["what"], "restart 대기", pending)
            self.assertNotIn("곧 내린다", why)
            self.assertIn("1개", why)
            self.assertIn("셸 pid", why)
            self.assertRegex(why, r"늦어도 \d\d:\d\d")
            self.assertIn("상한 30초", why)
            self.assertIn("--force", why)
        self.work_off()
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "restart", 30))
        self.assertEqual(self.result(sid)["outcome"], "done")

    def test_rotate_live_work_line_keeps_the_target_token(self):
        """rotate 의 살아 있는 일 단계 한 줄은 원래 붙여 둔 대상 토큰을 잃지 않고, --force 대신 거두는 법(stop --cancel)을 알린다."""
        sid = self.started()["session_id"]
        self.work_on()
        self.set_busy()
        self.set_usage(t1=0.99, t2=0.1)
        self.ok("rotate", "a1")
        self.set_status("idle")
        self.assertTrue(wait_for(lambda: "살아 있는 일이 끝나길 기다림" in self.pending_why(), 30), self.pending_why())
        why = self.pending_why()
        self.assertIn("대상 토큰 t2", why)
        self.assertIn("stop --cancel", why)
        self.assertNotIn("곧 내린다", why)
        self.work_off()
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "rotate", 30))
        self.assertEqual(self.result(sid)["outcome"], "done")

    def test_stop_waits_for_an_unfinished_subagent(self):
        sid = self.started()["session_id"]
        self.subagent(sid, "x1", {"description": "긴 검토", "requestShape": "background"})
        self.subagent(sid, "x2", {"description": "끝난 검토", "finished": True})
        got = self.ok("stop", "a1")
        said = " ".join(got["notices"])
        self.assertIn("긴 검토", said)
        self.assertNotIn("끝난 검토", said)
        time.sleep(1.5)
        self.assertEqual(self.state(), "stopping")
        self.subagent(sid, "x1", {"description": "긴 검토", "finished": True})
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "stop", 30))
        last = self.result(sid)
        self.assertEqual(last["outcome"], "done", last)
        self.assertIn("살아 있는 일이 끝난 뒤", last["detail"])
        self.assertEqual(self.state(), "absent")

    def test_rotate_hands_off_then_waits_for_work(self):
        sid = self.started()["session_id"]
        runs = len(self.runs())
        self.work_on()
        self.set_busy()
        self.set_usage(t1=0.99, t2=0.1)
        self.ok("rotate", "a1")
        self.set_status("idle")
        self.assertTrue(wait_for(lambda: "곧 교대한다" in self.inbox()))
        self.assertIn("하위 에이전트", self.inbox())  # 인계 글이 도는 일을 끝내거나 밖으로 옮기라고 한다
        time.sleep(1.5)
        self.assertEqual(len(self.runs()), runs)
        self.work_off()
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "rotate", 30))
        self.assertEqual(self.result(sid)["outcome"], "done")
        self.assertFalse(self.cut())
        self.assertEqual(self.ok("info", "a1")["token"], "t2")

    def test_past_the_cap_it_stops_and_tells_what_it_killed(self):
        self.set_agent({"work_wait_seconds": 1})
        self.hand_session("boss")  # 부모(손 세션) — 죽인 일을 알린다
        sid = self.started()["session_id"]
        self.work_on()
        self.ok("restart", "a1")
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "restart", 30))
        last = self.result(sid)
        self.assertEqual(last["outcome"], "done", last)
        self.assertIn("상한", last["detail"])
        self.assertIn("long test", last["detail"])
        self.assertTrue(self.cut())  # 그 일이 Claude 와 함께 죽었다
        self.assertTrue(wait_for(lambda: "[agent → boss]" in self.inbox() and "long test" in self.inbox()))
        self.assertTrue(wait_for(lambda: "[agent → a1]" in self.inbox() and "다시 돌려라" in self.inbox()))

    def test_past_the_cap_the_relaunched_session_gets_how_to_run_it_again(self):
        # 다시 뜬 세션에는 죽은 일을 다시 걸 재료를 준다 — 잘리지 않은 명령 줄 전체·그 셸의 자리(cwd)·출력 파일 자리
        self.set_agent({"work_wait_seconds": 1})
        whole = "long test " + " ".join("part%02d" % i for i in range(40)) + " the-end"
        self.set_lines("work_cmd", whole)
        sid = self.started()["session_id"]
        self.work_on()
        self.ok("restart", "a1")
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "restart", 30))
        self.assertEqual(self.result(sid)["outcome"], "done", self.result(sid))
        told = lambda: [r["message"]["content"] for r in self.inbox_rows()  # noqa: E731
                        if "살아 있던 일이 죽었다" in r["message"]["content"]]
        self.assertTrue(wait_for(lambda: told(), 30))
        said = told()[0]
        self.assertIn(whole, said)
        self.assertIn(os.path.realpath(self.folder), said)
        self.assertIn(os.path.realpath(os.path.join(self.bin, "tasks", "w1.output")), said)

    def test_a_claude_deaf_to_sigterm_is_killed_and_relaunched(self):
        # SIGTERM 을 듣지 않고 버티는 옛 Claude — 기다림이 다하면 SIGKILL 로 끝내고 다시 띄운다(내려간 채 두지 않는다)
        sid = self.started()["session_id"]
        self.set_lines("term_ignore", "1")
        self.ok("restart", "a1")
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "restart", 60))
        last = self.result(sid)
        self.assertEqual(last["outcome"], "done", last)
        self.assertTrue(os.path.exists(os.path.join(self.bin, "term.ignored")))
        self.assertEqual(len(self.runs()), 2)
        self.assertTrue(wait_for(lambda: self.state() != "absent", 30))

    def test_relaunch_failure_tells_the_parent_and_the_person(self):
        # 내린 뒤 다시 띄우지 못하면 조용히 끝나지 않는다 — 부모에게 바로, 사람에게는 Discord 알림 한 건
        calls = self.fake_discord()
        self.hand_session("boss")
        sid = self.started()["session_id"]
        self.set_busy()
        self.ok("restart", "a1")
        tokens = json.loads(json.dumps(self.parts["tokens"]))
        for entry in tokens.values():
            entry["policy"]["enabled"] = False
        self.write("tokens", tokens)  # 쉬기를 기다리는 사이 쓸 토큰이 없어졌다 — 다시 띄우기가 실패한다
        self.set_status("idle")
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "restart", 30))
        self.assertEqual(self.result(sid)["outcome"], "failed", self.result(sid))
        self.assertTrue(wait_for(lambda: "[agent → boss]" in self.inbox() and "다시 띄우지 못했다" in self.inbox(), 30))
        self.assertTrue(wait_for(lambda: len(calls) == 1, 30), calls)
        self.assertIn("a1", calls[0]["body"]["content"])

    def fake_discord(self):
        """사람 알림(notify)의 가짜 Discord(AGENTS_NOTIFY_FAKE_BASE 의 로컬 HTTP 서버)와 웹훅 파일 — 받은 글 목록."""
        from http.server import BaseHTTPRequestHandler, HTTPServer
        import threading
        calls = []

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                size = int(self.headers.get("Content-Length") or 0)
                calls.append({"path": self.path, "body": json.loads(self.rfile.read(size).decode("utf-8"))})
                reply = json.dumps({"id": "9", "channel_id": "8"}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(reply)))
                self.end_headers()
                self.wfile.write(reply)

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever)
        thread.daemon = True
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        hook = os.path.join(self.top, "discord-webhook")
        with open(hook, "w") as f:
            f.write("https://discord.com/api/webhooks/123/fake_TOKEN\n")
        os.chmod(hook, 0o600)
        self.SETTINGS = dict(self.SETTINGS, notify=("agents", "notify"))
        self.write("notify", {"webhook_file": hook})
        self.env.update(AGENTS_NOTIFY_FAKE_BASE="http://127.0.0.1:%d" % server.server_address[1],
                        AGENTS_NOTIFY_STATE_DIR=os.path.join(self.top, "notify-state"))
        return calls

    def test_without_work_it_stops_right_away(self):
        sid = self.started()["session_id"]
        got = self.ok("restart", "a1")
        self.assertFalse(any("살아 있는 일" in n for n in got.get("notices") or []), got)
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "restart", 10))
        self.assertNotIn("살아 있는 일", self.result(sid)["detail"])

    def test_force_kills_and_says_so(self):
        self.started()
        self.work_on()
        got = self.ok("restart", "a1", "--force")
        said = " ".join(got["notices"])
        self.assertIn("죽였다", said)
        self.assertIn("long test", said)
        self.assertTrue(self.cut())

    def test_blocked_rotate_moves_right_away_and_says_what_it_killed(self):
        self.hand_session("boss")
        self.started()
        self.work_on()
        self.set_busy()
        self.write("usage", {"t1": rejected(), "t2": usage(0.1)})
        got = self.ok("rotate", "a1")
        self.assertTrue(got["forced"])
        self.assertTrue(any("죽였다" in n and "long test" in n for n in got["notices"]), got["notices"])
        self.assertTrue(self.cut())
        self.assertTrue(wait_for(lambda: "[agent → boss]" in self.inbox() and "long test" in self.inbox()))

    def test_config_knows_the_work_entry(self):
        self.assertIn("work_wait_seconds", self.ok("config", "example")["agents"]["agent"])
        self.set_agent({"work_wait_seconds": 60})
        self.assertEqual(self.agent("config", "check").returncode, 0)
        self.set_agent({"work_wait_seconds": "x"})
        done = self.agent("config", "check")
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertIn("work_wait_seconds", " ".join(json.loads(done.stdout)["problems"]))
