"""띄우기·내리기 — start·stop·restart·state·info·remove 의 기본 길과 옛 탭.

시험 자리·가짜 도구는 agent_base.py(Base·FarBase), 어느 소스가 바뀌면 이 묶음을 도는지는 groups.json.
"""
import json
import os
import shlex
import subprocess
import sys
import time
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from agent_base import (  # noqa: E402
    Base, ORCA_TTY, PLUGIN_DIR, SCRIPTS, SID_FORM, TOKENS, open_tty, presets_with, tty_args, wait_for)


class LifeTest(Base):
    def test_state_of_an_unadopted_hand_session_says_so(self):
        """들이지 않은 손 세션(떠 있는데 에이전트 기록 없음)은 absent 로만 보이지 않게 — 세팅의 세션 가리킴(agents.agent.sessions)에
        그 이름이 있고 그 홈에 그 이름으로 살아 있으면 hand_session true 와 알림 한 줄."""
        proc, _ = self.hand_session()  # boss — 시험 세팅의 세션 가리킴 표에 있다
        got = self.ok("state", "boss")
        self.assertEqual((got["state"], got["hand_session"]), ("absent", True))
        self.assertIn("손 세션 — 살핌 밖(살피려면 adopt)", got["notices"])
        proc.terminate()
        proc.wait()
        got = self.ok("state", "boss")
        self.assertEqual((got["state"], got["hand_session"]), ("absent", False))
        self.assertNotIn("손 세션 — 살핌 밖(살피려면 adopt)", got["notices"])
        self.started()
        self.assertEqual(self.ok("state", "a1")["hand_session"], False)  # 플러그인 에이전트

    def test_start_hands_the_reach_command_to_the_session(self):
        """리드 세션 환경에 STUDIO_REACH — 이 기기면 이 agents 입구의 reach 명령 줄(그대로 실행할 수 있는 글)."""
        self.started()
        want = "python3 %s reach" % shlex.quote(os.path.join(PLUGIN_DIR, "src", "scripts", "agent", "main.py"))
        self.assertEqual(self.runs()[-1]["reach"], want)
        self.ok("stop", "a1", "--force")

    def test_start_hands_the_agent_name_and_the_send_command_to_the_session(self):
        """리드 세션 환경에 STUDIO_AGENT(그 에이전트 이름)와 STUDIO_SEND(이름으로 글 한 줄을 보내는 명령 줄 — 이 agents 입구의 send) —
        다른 축이 리드를 등록 이름이 아니라 에이전트 이름으로 찾게(축 사이 약속). 다시 띄울 때도 넣는다."""
        self.started()
        want = "python3 %s send" % shlex.quote(os.path.join(PLUGIN_DIR, "src", "scripts", "agent", "main.py"))
        self.assertEqual((self.runs()[-1]["agent"], self.runs()[-1]["send"]), ("a1", want))
        self.ok("restart", "a1", "--force")
        self.assertEqual((self.runs()[-1]["agent"], self.runs()[-1]["send"]), ("a1", want))
        self.ok("stop", "a1", "--force")

    def test_start_hands_the_parent_name_to_the_session(self):
        """리드 세션 환경에 STUDIO_PARENT(부모 에이전트 이름 — hierarchy 의 부모, 축 사이 약속) — 다른 축이 STUDIO_SEND 로 부모에게
        보낼 받는 쪽. 다시 띄울 때도 넣고, 부모 기록이 없으면 넣지 않는다. --env 로는 줄 수 없다."""
        self.started()
        up = self.ok("info", "a1")["parent"]["name"]  # 부른 쪽이 부모로 적혔다
        self.assertTrue(up)
        self.assertEqual(self.runs()[-1]["parent"], up)
        self.ok("restart", "a1", "--force")
        self.assertEqual(self.runs()[-1]["parent"], up)
        self.ok("stop", "a1", "--force")
        os.remove(os.path.join(self.home, "records", "hierarchy.json"))
        self.ok("start", "a1")
        self.assertIsNone(self.runs()[-1]["parent"])
        self.ok("stop", "a1", "--force")
        done = self.agent("start", "a2", "--branch", "feat/a2", "--env", "STUDIO_PARENT=x")
        self.assertEqual(done.returncode, 2)

    def other_folder_claude(self):
        """같은 홈을 다른 폴더에서 쓰는 Claude 하나(이 에이전트가 연 다른 작업 경로의 세션 흉내)를 띄운다."""
        elsewhere = os.path.join(self.top, "elsewhere")
        os.makedirs(elsewhere, exist_ok=True)
        env = dict(self.env, CLAUDE_CONFIG_DIR=self.home)
        env.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
        proc = subprocess.Popen([os.path.join(self.bin, "claude"), "--session-id", str(uuid.uuid4()), "남"],
                                cwd=elsewhere, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: proc.poll() is None and proc.terminate())
        reg = os.path.join(self.home, "sessions", "%d.json" % proc.pid)
        self.assertTrue(wait_for(lambda: os.path.exists(reg)))
        return proc, elsewhere

    def test_another_folder_sharing_the_home_is_not_this_agent(self):
        sid = self.started()["session_id"]
        other, elsewhere = self.other_folder_claude()
        self.assertEqual(self.state(), "idle")
        self.assertEqual(self.ok("info", "a1")["session_id"], sid)
        # stop·start·restart·rotate 가 이 에이전트의 Claude 에만 — 다른 세션은 그대로 산다
        self.ok("stop", "a1", "--force")
        self.assertEqual(self.state(), "absent")
        self.assertIsNone(other.poll())
        self.assertEqual(self.ok("start", "a1")["session_id"], sid)
        self.ok("restart", "a1", "--force")
        self.assertEqual(self.state(), "idle")
        self.set_usage(t1=0.99, t2=0.1)
        self.assertEqual(self.ok("rotate", "a1")["result"], "switch")
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "rotate"))
        self.assertEqual(self.state(), "idle")
        self.assertIsNone(other.poll())
        # 그 세션이 살아 있는 동안 remove 는 홈을 치우지 않고 멈춘다(아무것도 치우기 전에)
        closes = len(self.closes())  # 앞의 stop 이 닫은 탭
        done = self.agent("remove", "a1", "--force")
        self.assertEqual(done.returncode, 2)
        self.assertIn("이 홈을 쓰는 다른 Claude 가 살아 있다", done.stderr)
        self.assertIn(elsewhere, done.stderr)
        self.assertTrue(os.path.isdir(self.home))
        self.assertTrue(os.path.isdir(self.folder))
        self.assertIsNone(other.poll())
        self.assertEqual(len(self.closes()), closes)
        self.assertEqual(self.state(), "idle")  # 내리기 전에 멈췄다 — 이 에이전트도 그대로
        # 그 세션을 내리면 치운다
        other.terminate()
        other.wait()
        self.assertTrue(wait_for(lambda: not os.path.exists(
            os.path.join(self.home, "sessions", "%d.json" % other.pid))))
        done = self.agent("remove", "a1", "--force")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertFalse(os.path.exists(self.folder))

    def test_only_another_folder_sharing_the_home_is_absent(self):
        self.started()
        self.ok("stop", "a1", "--force")
        other, _ = self.other_folder_claude()
        self.assertEqual(self.state(), "absent")
        self.assertEqual(self.ok("start", "a1")["state"], "idle")
        self.assertIsNone(other.poll())

    def test_start_env_is_kept_for_every_launch_and_only_our_names(self):
        """agent start --env 이름=값 — worker-thread --env 로 그대로 넘기고 에이전트 기록(홈의 records/env.json, 0600)에 남겨 다시 띄울
        때도(restart 등) 넣는다. 이름은 STUDIO_·CODING_TOOLS_·AGENTS_·PLACE_ 로 시작하는 것만(옛 앞머리 TOOLS_ 는 0.9.0 한 판만 받았다), 토큰류
        이름·STUDIO_REACH 는 거절."""
        got = self.ok("start", "a1", "--branch", "feat/a1", "--prompt", "준비", "--env", "AGENTS_TEST_ONE=1",
                      "--env", "CODING_TOOLS_TEST_TWO=두 낱말")
        self.assertEqual((self.runs()[-1]["one"], self.runs()[-1]["two"]), ("1", "두 낱말"))
        kept = os.path.join(got["home"], "records", "env.json")
        self.assertEqual(os.stat(kept).st_mode & 0o777, 0o600)
        self.ok("restart", "a1", "--force")
        self.assertEqual((self.runs()[-1]["one"], self.runs()[-1]["two"]), ("1", "두 낱말"))
        self.ok("stop", "a1", "--force")
        self.ok("start", "a1", "--env", "AGENTS_TEST_ONE=2")  # 준 이름만 바꾸고 나머지는 그대로
        self.assertEqual((self.runs()[-1]["one"], self.runs()[-1]["two"]), ("2", "두 낱말"))
        self.ok("stop", "a1", "--force")
        for bad in ("HOME=/x", "AGENTS_NOVALUE", "TOOLS_TEST_TWO=x", "CODING_TOOLS_GIG_TOKEN=x", "AGENTS_SECRET=y", "STUDIO_REACH=x", "STUDIO_SEND=x",
                    "PLACE_API_KEY=z", "AGENTS_TEST_ONE=sk-ant-oat01-abc",
                    "AGENTS_NOTIFY_FAKE_BASE=http://127.0.0.1:1"):  # 시험용 바꾸기는 세션 기록에 남기지 않는다
            done = self.agent("start", "a2", "--branch", "feat/a2", "--env", bad)
            self.assertEqual(done.returncode, 2, bad)
            self.assertIn("--env", done.stderr)
            self.assertFalse(self.branch_exists("feat/a2"), bad)

    def test_start_stop_start_restart_remove(self):
        self.set_lines("plugin_writes", "1")  # 진짜처럼 켠 것을 그 홈에 적는다 — 아니면 빠짐 알림(agent fill)이 notices 에 붙는다
        got = self.started()
        sid = got["session_id"]
        self.assertTrue(SID_FORM.match(sid))
        # 탭은 Orca 에 보이는 본 저장소 자리 아래, Claude 는 작업 경로에서
        self.assertEqual(self.creates()[0][2:4], ["--worktree", "path:" + self.root])
        self.assertEqual((got["anchor"], got["worktree"]), (self.root, self.root))
        self.assertEqual((got["resumed"], got["tab"], got["token"], got["made"]), (False, "new", "t1",
                                                                                     ["workspace", "home"]))
        run = self.runs()[0]
        self.assertEqual(run["args"][-3:], ["--session-id", sid, "준비"])
        # 같은 기기에 연 홈에는 studio 모음과 그 플러그인 전부(목록 파일에서)를 깐다
        with open(os.path.join(self.bin, "plugin.seen")) as f:
            installs = [line.split()[-1] for line in f.read().splitlines() if line.startswith("plugin install")]
        with open(os.path.join(self.local_kit, ".claude-plugin", "marketplace.json")) as f:
            kit = json.load(f)
        listed = ["%s@%s" % (p["name"], kit["name"]) for p in kit["plugins"]]
        self.assertEqual(installs, listed)
        self.assertEqual(listed[:2], ["place@studio", "agents@studio"])
        self.assertEqual(got["notices"], ["있던 모음으로 깔았다(%s)" % self.local_kit])
        self.assertEqual((got["settings"], got["studio"]), ("present", "present"))  # 같은 자리에 이미 있다
        self.assertEqual(run["args"][run["args"].index("--model") + 1], "opus")  # agent-home 설정의 model
        self.assertEqual((run["home"], run["cwd"], run["token"]), (self.home, self.folder, TOKENS["t1"]))
        info = self.ok("info", "a1")
        self.assertEqual((info["branch"], info["home"], info["session_id"], info["terminal"], info["token"]),
                         ("feat/a1", self.home, sid, "orca", "t1"))
        self.assertNotIn("sk-ant", json.dumps(info))
        # 일하는 중에 stop: 기다림 스크립트가 stopping 을 걸고, 쉬면 내린 뒤 띄움 스크립트를 끝내고 탭까지 닫는다.
        self.set_busy()
        waiting = self.ok("stop", "a1")
        self.assertTrue(waiting["waiting"])
        self.assertEqual(self.state(), "stopping")
        time.sleep(1.5)
        self.assertEqual(self.state(), "stopping")
        self.assertEqual(self.agent("stop", "a1").returncode, 2)  # 이미 내리는 중
        self.set_status("idle")
        self.assertTrue(wait_for(lambda: self.state() == "absent"))
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("outcome") == "done"))
        self.assertEqual(self.result(sid)["what"], "stop")
        self.assertIn("탭 닫음", self.result(sid)["detail"])
        self.assertEqual([c[3] for c in self.closes()], [got["handle"]])
        self.assertFalse(os.path.exists(os.path.join(self.home, "worker-thread", sid)))  # 띄움 스크립트도 끝났다
        # 다시 start: 같은 세션을 새 탭에서 잇는다(대화는 --resume)
        again = self.ok("start", "a1", "--branch", "feat/a1")
        self.assertEqual((again["session_id"], again["resumed"], again["tab"], again["made"]),
                         (sid, True, "new", []))
        self.assertNotEqual(again["handle"], got["handle"])
        self.assertEqual(self.ok("info", "a1")["handle"], again["handle"])
        self.assertEqual(self.runs()[-1]["args"][-2:], ["--resume", sid])
        self.assertEqual(len(self.creates()), 2)
        self.assertEqual(self.agent("start", "a1").returncode, 2)  # 이미 돌고 있다
        # restart --force: 바로 내리고 같은 탭에서 잇는다(탭을 닫지 않는다)
        forced = self.ok("restart", "a1", "--force")
        self.assertTrue(forced["forced"])
        self.assertEqual(self.state(), "idle")
        self.assertEqual(self.runs()[-1]["args"][-2:], ["--resume", sid])
        self.assertIn("reused", forced["done"])
        # restart(기다림): 쉬는 중이라 곧 내리고 같은 탭에서 잇는다
        count = len(self.runs())
        self.ok("restart", "a1")
        self.assertTrue(wait_for(lambda: len(self.runs()) == count + 1 and self.state() == "idle"))
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "restart"))
        self.assertEqual(self.result(sid)["outcome"], "done")
        self.assertIn("reused", self.result(sid)["detail"])
        self.assertEqual((len(self.creates()), len(self.closes())), (2, 1))
        # remove: 내리고 → 탭·홈·작업 경로·브랜치까지
        self.ok("remove", "a1")
        # workspace close 는 워크트리를 먼저 지우고 브랜치를 나중에 지운다 — 둘 다 사라질 때까지 기다린다
        self.assertTrue(wait_for(lambda: not os.path.exists(self.folder) and not self.branch_exists("feat/a1")))
        self.assertEqual([c[3] for c in self.closes()], [got["handle"], again["handle"]])
        self.assertEqual(self.state(), "absent")

    def test_model_on_every_launch_and_fable_refused(self):
        for model in ("fable", "Claude-FABLE-5"):
            done = self.agent("start", "a1", "--branch", "feat/a1", "--model", model)
            self.assertEqual(done.returncode, 2)
            self.assertIn("fable은 띄우지 않는다", done.stderr)
        self.assertFalse(os.path.exists(self.folder))  # 띄우기 전에, 아무것도 만들지 않고
        got = self.ok("start", "a1", "--branch", "feat/a1", "--model", "sonnet", "--prompt", "준비")
        args = self.runs()[-1]["args"]
        self.assertEqual(args[args.index("--model") + 1], "sonnet")
        # 설정이 fable 이면 restart 는 내리기 전에 거절한다
        self.write("agent-home", {"claude": "claude", "marketplaces": [], "plugins": [],
                                  ".claude.json": {"hasCompletedOnboarding": True},
                                  "settings.json": {"model": "fable"}})
        for command in (["restart", "a1"], ["restart", "a1", "--force"]):
            done = self.agent(*command)
            self.assertEqual(done.returncode, 2)
            self.assertIn("fable", done.stderr)
        self.assertEqual(self.state(), "idle")
        self.ok("stop", "a1", "--force")
        self.assertIn("fable", self.agent("start", "a1").stderr)
        self.write("agent-home", {"claude": "claude", "marketplaces": [], "plugins": [],
                                  ".claude.json": {"hasCompletedOnboarding": True},
                                  "settings.json": {"model": "claude-opus-5-5"}})
        again = self.ok("start", "a1")
        self.assertEqual(again["session_id"], got["session_id"])
        args = self.runs()[-1]["args"]
        self.assertEqual(args[args.index("--model") + 1], "claude-opus-5-5")

    def test_new_starts_a_new_conversation(self):
        sid = self.started()["session_id"]
        self.ok("stop", "a1", "--force")
        fresh = self.ok("start", "a1", "--new", "--prompt", "새 일")
        self.assertNotEqual(fresh["session_id"], sid)
        self.assertEqual((fresh["resumed"], fresh["tab"]), (False, "new"))
        self.assertEqual(self.runs()[-1]["args"][-3:], ["--session-id", fresh["session_id"], "새 일"])
        self.ok("stop", "a1", "--force")
        self.assertEqual(self.ok("start", "a1")["session_id"], fresh["session_id"])  # 가장 최근 것을 잇는다
        self.assertEqual(self.runs()[-1]["args"][-2:], ["--resume", fresh["session_id"]])

    def test_start_resumes_only_when_there_is_a_conversation(self):
        """첫 지시 없이 띄우면 대화 기록이 없다 — 다시 띄울 때 이을 대화가 없으면 새 대화로(옛 탭·띄움 자리 정리)."""
        first = self.ok("start", "a1", "--branch", "feat/a1")
        old_sid, old_tab = first["session_id"], first["handle"]
        self.assertEqual((first["fresh"], first["old_session_id"]), (None, None))
        self.ok("stop", "a1", "--force")
        again = self.ok("start", "a1")
        sid = again["session_id"]
        self.assertNotEqual(sid, old_sid)
        self.assertEqual((again["resumed"], again["tab"], again["state"], again["old_session_id"]),
                         (False, "new", "idle", old_sid))
        self.assertEqual(again["fresh"], "이을 대화가 없어 새 대화로 띄움")
        # 옛 탭은 stop 이 이미 닫았다(띄움 스크립트도 끝남) — 거둘 때 터미널의 탭 목록에 없으니 조용히 건너뛴다
        self.assertEqual((again["old_tab"]["handle"], again["old_tab"]["launcher"], again["old_tab"]["gone"]),
                         (old_tab, "absent", True))
        self.assertEqual(self.runs()[-1]["args"][-2:], ["--session-id", sid])  # worker-thread start
        self.assertEqual([c[3] for c in self.closes()], [old_tab])
        self.assertEqual(len(self.creates()), 2)
        self.assertFalse(os.path.exists(os.path.join(self.home, "worker-thread", old_sid)))  # 띄움 자리도
        self.assertFalse(os.path.exists(os.path.join(self.home, "records", old_sid + ".json")))
        self.assertEqual(self.ok("info", "a1")["session_id"], sid)
        # 말을 걸면 대화 기록이 생긴다 → 다음에는 같은 세션을 같은 탭에서 잇는다
        self.ok("send", "a1", "안녕", "--from", "boss")
        self.ok("stop", "a1", "--force")
        kept = self.ok("start", "a1")
        self.assertEqual((kept["session_id"], kept["resumed"], kept["tab"], kept["fresh"]), (sid, True, "new", None))
        self.assertEqual(self.runs()[-1]["args"][-2:], ["--resume", sid])
        self.assertEqual([c[3] for c in self.closes()], [old_tab, again["handle"]])

    def test_restart_and_rotate_start_fresh_without_a_conversation(self):
        first = self.ok("start", "a1", "--branch", "feat/a1")["session_id"]
        forced = self.ok("restart", "a1", "--force")
        self.assertIn("이을 대화가 없어 새 대화로 띄움", forced["done"])
        second = self.ok("info", "a1")["session_id"]
        self.assertNotEqual(second, first)
        self.assertIn(second, forced["done"])
        self.assertEqual(self.runs()[-1]["args"][-2:], ["--session-id", second])
        self.assertEqual(self.state(), "idle")
        # 기다림 스크립트가 이어 가는 길: 결과는 옛 세션 기록에, 옛 세션은 다시 고르지 않는다
        self.ok("restart", "a1")
        self.assertTrue(wait_for(lambda: (self.result(second) or {}).get("what") == "restart"))
        self.assertEqual(self.result(second)["outcome"], "done", self.result(second))
        self.assertIn("새 대화", self.result(second)["detail"])
        third = self.ok("info", "a1")["session_id"]
        self.assertNotIn(third, (first, second))
        self.assertTrue(wait_for(lambda: self.state() == "idle"))
        rows = self.ok("info", "a1")
        self.assertEqual(rows["session_id"], third)
        self.set_usage(t1=0.99, t2=0.1)
        self.assertEqual(self.ok("rotate", "a1")["result"], "switch")
        self.assertTrue(wait_for(lambda: (self.result(third) or {}).get("what") == "rotate"))
        self.assertIn("새 대화", self.result(third)["detail"])
        self.assertTrue(wait_for(lambda: self.state() == "idle"))
        info = self.ok("info", "a1")
        self.assertNotIn(info["session_id"], (first, second, third))
        self.assertEqual((info["token"], self.runs()[-1]["token"]), ("t2", TOKENS["t2"]))
        self.assertEqual(len(self.closes()), 3)  # 옛 탭 셋을 닫았다

    def test_claude_ending_right_away_is_caught_by_the_start_wait(self):
        """판정(대화 기록 있음)과 실제가 어긋나 Claude 가 바로 끝나면 10초 확인에서 실패하고 이번 것만 치운다."""
        sid = self.started()["session_id"]
        self.ok("stop", "a1", "--force")
        self.set_lines("forget", "1")
        done = self.agent("start", "a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("돌고 있음으로 확인되지 않았다", done.stderr)
        self.assertIn("치움", done.stderr)
        self.assertEqual(self.state(), "absent")
        self.assertEqual(self.ok("info", "a1")["session_id"], sid)  # 기록은 그대로

    def test_send(self):
        self.started()
        sent = self.ok("send", "a1", "안녕", "--from", "boss")
        with open(os.path.join(self.bin, "inbox.log")) as f:
            line = json.loads(f.read().splitlines()[0])
        self.assertEqual(line["message"]["content"], "[boss → a1] 안녕")
        self.assertEqual((line["from"], line["msg_id"]), ("boss", sent["msg_id"]))
        self.assertEqual(self.agent("send", "a1", "x").returncode, 2)  # --from 필수
        done = self.agent("send", "nobody", "x", "--from", "boss")
        self.assertEqual(done.returncode, 2)
        self.assertIn("돌고 있지 않다", done.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.projects, "repo-nobody")))  # 띄우지 않는다

    def test_stop_force_closes_the_tab(self):
        got = self.started()
        sid = got["session_id"]
        done = self.ok("stop", "a1", "--force")
        self.assertEqual((done["forced"], done["notices"]), (True, []))
        self.assertEqual((done["tab"]["handle"], done["tab"]["closed"], done["tab"]["launcher"]),
                         (got["handle"], True, "ended"))
        self.assertIn("탭 닫음", done["done"])
        self.assertEqual([c[3] for c in self.closes()], [got["handle"]])
        self.assertFalse(os.path.exists(os.path.join(self.home, "worker-thread", sid)))
        self.assertEqual(self.state(), "absent")
        # 이미 내린 것을 또 stop: 내릴 것이 없다 — 탭도 다시 닫지 않는다
        again = self.ok("stop", "a1")
        self.assertEqual((again["was"], again["stopped"]), ("absent", False))
        self.assertEqual(len(self.closes()), 1)

    def test_stop_closes_the_tab_while_the_launcher_still_holds_it(self):
        # 탭의 프로세스가 띄움 스크립트와 함께 끝나는 터미널에서, 띄움 스크립트를 먼저 끝내고 닫으면 닫기는 성공을 돌려주지만
        # 탭은 남는다. 기다림 길(쉴 때까지 기다렸다 내림)·바로 내림 모두
        sid = self.started()["session_id"]
        self.assertTrue(self.ok("stop", "a1")["waiting"])
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("outcome") == "done"))
        self.assertIn("탭 닫음", self.result(sid)["detail"])
        self.assertEqual(self.ghosts(), [])
        self.assertEqual(self.ok("start", "a1")["tab"], "new")
        done = self.ok("stop", "a1", "--force")
        self.assertIn("탭 닫음", done["done"])
        self.assertEqual(self.ghosts(), [])
        self.assertEqual(len(self.closes()), 2)

    def ghosts(self):
        path = os.path.join(self.bin, "ghosts")
        return open(path).read().split() if os.path.exists(path) else []

    def test_stop_close_failure_is_a_notice(self):
        got = self.started()
        self.set_lines("close_fail", "1")
        done = self.ok("stop", "a1", "--force")
        self.assertEqual(self.state(), "absent")  # stop 자체는 성공
        self.assertEqual(done["tab"]["closed"], False)
        self.assertEqual(len(done["notices"]), 1)
        self.assertIn("탭을 닫지 못했다", done["notices"][0])
        self.assertIn("close boom", done["notices"][0])
        self.assertIn("알림", done["done"])
        os.remove(os.path.join(self.bin, "close_fail"))
        # 다음 start 는 새 탭(띄움 스크립트는 끝났다)
        again = self.ok("start", "a1")
        self.assertEqual((again["session_id"], again["tab"]), (got["session_id"], "new"))

    def test_stop_without_a_tab_record_says_so(self):
        got = self.started()
        sid = got["session_id"]
        os.remove(os.path.join(self.bin, "orca.argv"))
        # 탭 기록(손잡이)을 지운다 — 우리가 연 탭인지 알 길이 없다
        removed = subprocess.run([sys.executable, os.path.join(SCRIPTS, "agent_home", "main.py"),
                                  "terminal", "remove", "--id", sid, "--folder", self.folder,
                                  "--exec-prefix", json.dumps(["sh", "-c"])],
                                 env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(removed.returncode, 0, removed.stderr)
        self.ok("stop", "a1")  # 기다림 스크립트 길
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("outcome") == "done"))
        self.assertIn("탭의 기록(손잡이)이 없어", self.result(sid)["detail"])
        self.assertEqual(self.closes(), [])
        self.assertFalse(os.path.exists(os.path.join(self.home, "worker-thread", sid)))  # 띄움 스크립트는 끝냈다

    def test_cancel(self):
        sid = self.started()["session_id"]
        self.set_busy()
        self.ok("stop", "a1")
        self.assertEqual(self.state(), "stopping")
        got = self.ok("stop", "a1", "--cancel")
        self.assertEqual((got["cancelled"], got["result"]["outcome"]), (True, "cancelled"))
        self.assertEqual(self.state(), "busy")
        self.assertEqual(self.agent("stop", "a1", "--cancel").returncode, 2)
        self.assertEqual(self.result(sid)["what"], "stop")
        self.assertEqual(self.closes(), [])  # 취소되면 탭을 닫지 않는다
        self.assertTrue(os.path.exists(os.path.join(self.home, "worker-thread", sid)))

    def test_stop_ends_when_the_turn_is_over_and_only_background_work_is_left(self):
        """턴은 끝났고 뒤 감시(Monitor·뒤 Bash)만 도는 세션은 등록 status 가 shell 이다 — 쉼으로 보고 내린다
        (shell 을 busy 로 보아 stopping 에 서 있었다)."""
        sid = self.started()["session_id"]
        self.set_busy()
        self.ok("stop", "a1")
        self.assertEqual(self.state(), "stopping")
        self.set_status("shell")
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("outcome") == "done"))
        self.assertEqual((self.result(sid)["what"], self.state()), ("stop", "absent"))

    def test_rotate(self):
        sid = self.started()["session_id"]
        self.assertEqual(self.ok("rotate", "a1")["result"], "keep")
        self.set_usage(t1=0.99, t2=0.1)
        got = self.ok("rotate", "a1")
        self.assertEqual((got["result"], got["to"]), ("switch", "t2"))
        self.assertTrue(wait_for(lambda: (self.result(sid) or {}).get("what") == "rotate"))
        self.assertEqual(self.result(sid)["outcome"], "done")
        self.assertEqual(self.state(), "idle")
        self.assertEqual(self.ok("info", "a1")["token"], "t2")
        self.assertEqual(self.runs()[-1]["token"], TOKENS["t2"])
        self.set_usage(t1=0.99, t2=0.99)
        none = self.ok("rotate", "a1")
        self.assertEqual(none["result"], "none")
        self.assertIn("쓸 토큰 없음", none["note"])
        self.assertEqual(self.state(), "idle")


class OldTabTest(Base):
    """띄움 스크립트가 끝났는데(탭에 셸만) 기록에 손잡이가 남은 옛 탭 — 다시 띄우면 새 탭이 뜬 뒤, 셸만 남았을 때만 닫는다."""

    def crashed_launcher(self):
        """Claude 가 끝나고 띄움 스크립트도 끝난 꼴(사람이 띄움 스크립트를 끊음 등) — 탭은 목록에 남는다. (세션 id, 옛 손잡이)."""
        sid = self.started()["session_id"]
        self.end_claude()
        launch = os.path.join(self.home, "worker-thread", sid)
        with open(os.path.join(launch, "pid")) as f:
            launcher = int(f.read().strip())  # 이 시험의 가짜 터미널이 띄운 띄움 스크립트
        os.kill(launcher, 15)
        self.assertTrue(wait_for(lambda: subprocess.run(["kill", "-0", str(launcher)],
                                                        stderr=subprocess.DEVNULL).returncode != 0))
        return sid, self.ok("info", "a1")["handle"]

    def test_start_closes_the_old_tab_when_only_a_shell_is_left(self):
        presets_with(self, tty=ORCA_TTY)
        _, shell, tty = open_tty(self, ["/bin/sh"], dict(self.env, PS1="$ "))
        sid, old = self.crashed_launcher()
        self.set_lines("tty." + old, tty)
        self.set_lines("pty." + old, str(shell))  # 탭의 프로세스는 남은 셸 — 살아 있어 탭까지 닫힌다
        self.set_lines("tabs", *(open(os.path.join(self.bin, "tabs")).read().splitlines() + ["term_hand\t" + self.top]))
        got = self.ok("start", "a1")
        self.assertEqual((got["session_id"], got["tab"]), (sid, "new"))
        self.assertTrue(got["old_tab"]["closed"])
        self.assertEqual([c[3] for c in self.closes()], [old])  # 기록에 없는 손 탭(term_hand)은 그대로
        self.assertNotEqual(self.ok("info", "a1")["handle"], old)
        creates = [i for i, c in enumerate(self.orca()) if c[:2] == ["terminal", "create"]]
        closes = [i for i, c in enumerate(self.orca()) if c[:2] == ["terminal", "close"]]
        self.assertLess(creates[-1], closes[-1])  # 새 탭을 연 뒤에 닫았다
        self.ok("stop", "a1", "--force")

    def test_start_keeps_the_old_tab_when_the_terminal_cannot_tell(self):
        _, old = self.crashed_launcher()
        got = self.ok("start", "a1")
        self.assertEqual(got["old_tab"]["kept"], "unknown")
        self.assertTrue(any(old in n and "확인할 수 없어" in n for n in got["notices"]), got["notices"])
        self.assertEqual(self.closes(), [])
        self.ok("stop", "a1", "--force")

    def test_restart_keeps_an_old_tab_with_something_running(self):
        presets_with(self, tty=ORCA_TTY)
        master, _, tty = open_tty(self, ["/bin/sh"], dict(self.env, PS1="$ "))
        os.write(master, b"sleep 30\n")
        self.assertTrue(wait_for(lambda: any(a.startswith("sleep") for a in tty_args(tty))))
        _, old = self.crashed_launcher()
        self.set_lines("tty." + old, tty)
        got = self.ok("restart", "a1", "--force")  # 내려가 있던 에이전트 — restart 는 start 로 잇는다(결과는 done)
        notices = (got.get("notices") or []) + ((got.get("done") or {}).get("notices") or [])
        self.assertTrue(any(old in n and "sleep 30" in n for n in notices), got)
        self.assertEqual(self.closes(), [])
        self.ok("stop", "a1", "--force")

    def test_after_stop_start_skips_the_closed_tab_quietly(self):
        self.started()
        self.ok("stop", "a1", "--force")  # 탭을 닫았다 — 기록의 손잡이는 이제 없는 탭
        got = self.ok("start", "a1")
        self.assertTrue(got["old_tab"]["gone"])
        self.assertFalse(any("탭" in n and "닫지 않았다" in n for n in got["notices"]), got["notices"])
        self.assertEqual(len(self.closes()), 1)
        self.ok("stop", "a1", "--force")
