"""들인 에이전트의 삶 — 들인 뒤의 send·restart·rotate·stop·remove, 탭, 살핌·알림, 숨은 자리 옮기기.

시험 자리·가짜 도구는 agent_base.py(Base·FarBase), 어느 소스가 바뀌면 이 묶음을 도는지는 groups.json.
"""
import json
import os
import subprocess
import sys
import time
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from agent_base import ORCA_TTY, SCRIPTS, open_tty, presets_with, tty_args, wait_for  # noqa: E402
from adopt_base import AdoptBase, NAME  # noqa: E402


class AdoptedLifeTest(AdoptBase):
    def adopted_running(self):
        self.make_home()
        proc, sid = self.hand()
        got = json.loads(self.adopt().stdout)
        self.assertEqual(got["session_id"], sid)
        return proc, sid

    def test_restart_moves_the_hand_session_under_the_plugin_with_the_same_conversation(self):
        proc, sid = self.adopted_running()
        got = self.ok("restart", NAME, "--force")
        self.assertEqual(got["session_id"], sid)
        self.assertTrue(wait_for(lambda: proc.poll() is not None))  # 손으로 띄운 Claude 는 내려갔다
        self.assertEqual(self.hand_state(), "idle")
        run = self.launched()[-1]
        self.assertEqual((run["home"], run["cwd"]), (self.hand_home, os.path.realpath(self.other)))
        self.assertEqual(run["args"][run["args"].index("--resume") + 1], sid)
        info = self.ok("info", NAME)
        self.assertEqual((info["session_id"], info["token"]), (sid, "t1"))
        # 이제 토큰 교체도 붙는다
        self.set_usage(t1=0.99, t2=0.1)
        self.assertEqual(self.ok("rotate", NAME)["result"], "switch")
        self.assertTrue(wait_for(lambda: self.ok("info", NAME)["token"] == "t2"))
        self.ok("stop", NAME, "--force")

    def test_rotate_of_the_untouched_hand_session_says_why(self):
        self.adopted_running()
        done = self.agent("rotate", NAME)
        self.assertEqual(done.returncode, 2)
        self.assertIn("다시 띄운 뒤", done.stderr)
        done = self.agent("rotate", "--all")
        self.assertEqual(done.returncode, 1)  # 실패한 줄이 있으면 1
        rows = json.loads(done.stdout)["agents"]
        self.assertEqual([(r["name"], r["result"]) for r in rows], [(NAME, "failed")])

    def test_send_reaches_the_hand_session(self):
        self.adopted_running()
        got = self.ok("send", NAME, "들렸나", "--from", "boss")
        self.assertTrue(got["sent"])
        with open(os.path.join(self.bin, "inbox.log")) as f:
            self.assertIn("[boss → %s] 들렸나" % NAME, f.read())

    def test_send_finds_the_agent_by_its_name_whatever_the_session_is_registered_as(self):
        """손 세션의 등록 이름(lead-hand)이 에이전트 이름과 달라도 send <에이전트 이름> 은 등록 기록의 홈·자리로 닿는다 — 들인 채로도,
        플러그인으로 다시 띄워 등록 이름이 에이전트 이름으로 바뀐 뒤에도(다른 축이 옛 등록 이름으로 찾으면 끊긴다).
        옛 등록 이름은 에이전트 이름이 아니라 찾지 않는다. 다시 띄운 세션 환경에는 에이전트 이름과 보내는 법 명령 줄이 든다."""
        self.make_home()
        proc, sid = self.hand(name="lead-hand")
        got = json.loads(self.adopt().stdout)
        self.assertTrue(any("lead-hand" in n and NAME in n for n in got["notices"]), got["notices"])
        self.assertTrue(self.ok("send", NAME, "들인 채로", "--from", "boss")["sent"])
        done = self.agent("send", "lead-hand", "옛 이름으로", "--from", "boss")
        self.assertEqual(done.returncode, 2)
        self.assertIn("돌고 있지 않다", done.stderr)
        self.ok("restart", NAME, "--force")
        self.assertTrue(wait_for(lambda: proc.poll() is not None))
        run = self.launched()[-1]
        self.assertEqual(run["agent"], NAME)
        self.assertTrue(run["send"].endswith(" send"), run["send"])
        self.assertTrue(self.ok("send", NAME, "다시 띄운 뒤", "--from", "boss")["sent"])
        with open(os.path.join(self.bin, "inbox.log")) as f:
            text = f.read()
        self.assertIn("[boss → %s] 들인 채로" % NAME, text)
        self.assertIn("[boss → %s] 다시 띄운 뒤" % NAME, text)
        self.assertNotIn("옛 이름으로", text)
        self.ok("stop", NAME, "--force")

    def test_adopt_restart_only_when_resting(self):
        self.make_home()
        proc, sid = self.hand()
        self.set_status("busy")
        self.assertTrue(wait_for(lambda: json.load(open(os.path.join(
            self.hand_home, "sessions", "%d.json" % proc.pid))).get("status") == "busy"))
        done = self.adopt("--restart")
        self.assertEqual(done.returncode, 2)
        self.assertIn("busy", done.stderr)
        self.assertEqual(self.registered(), {})  # 아무것도 하지 않았다
        self.assertIsNone(proc.poll())
        self.set_status("idle")
        self.assertTrue(wait_for(lambda: json.load(open(os.path.join(
            self.hand_home, "sessions", "%d.json" % proc.pid))).get("status") == "idle"))
        got = json.loads(self.adopt("--restart", "--model", "sonnet").stdout)
        self.assertTrue(got["restarted"]["resumed"])
        self.assertEqual(got["restarted"]["session_id"], sid)
        self.assertEqual(got["restarted"]["model"], "sonnet")
        self.assertTrue(wait_for(lambda: proc.poll() is not None))
        self.assertEqual(self.hand_state(), "idle")
        self.ok("stop", NAME, "--force")

    def test_remove_only_releases_and_keeps_the_place(self):
        proc, sid = self.adopted_running()
        self.ok("restart", NAME, "--force")
        watch = self.ok("state", NAME)["watch"]["pid"]
        done = self.agent("remove", NAME, "--force")
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        self.assertIn("등록만 풀었다", got["done"])
        self.assertTrue(os.path.isdir(self.other))
        self.assertTrue(os.path.isdir(self.hand_home))
        self.assertTrue(os.path.isfile(self.talk_path(sid)))
        self.assertEqual(self.git(self.other, "rev-parse", "--abbrev-ref", "HEAD"), (0, "dev"))
        self.assertEqual(self.registered(), {})
        # 들일 때 적은 부모 기록도 걷는다(그 손 세션은 다시 플러그인 밖 — 질문 창도 다시 열린다)
        self.assertFalse(os.path.exists(os.path.join(self.hand_home, "records", "hierarchy.json")))
        self.assertTrue(wait_for(lambda: subprocess.run(["kill", "-0", str(watch)],
                                                        stderr=subprocess.DEVNULL).returncode != 0))
        self.assertEqual(self.hand_state(), "absent")  # 이제 플러그인은 그 이름을 모른다
        self.assertTrue(self.closes())  # 플러그인이 연 탭은 닫았다

    def talk_path(self, sid):
        key = "".join(c if c.isalnum() and c.isascii() else "-" for c in os.path.realpath(self.other))
        return os.path.join(self.hand_home, "projects", key, sid + ".jsonl")

    def test_move_fetch_restore_are_refused_with_a_reason(self):
        self.adopted_running()
        for args in (["move", NAME, "--machine", "me2"], ["fetch", NAME], ["restore", NAME]):
            done = self.agent(*args)
            self.assertEqual(done.returncode, 2, args)
            self.assertIn("들인 에이전트", done.stderr, args)
        self.assertTrue(os.path.isdir(self.hand_home))

    def test_config_check_knows_the_adopted_entries(self):
        self.adopted_running()
        done = self.agent("config", "check")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(json.loads(done.stdout)["adopted"], {NAME: "있음"})


class AdoptedTabTest(AdoptBase):
    """들인 손 세션이 돌던 탭(사람이 연 탭). 기준은 '누가 열었나'가 아니라 '그 에이전트 기록에 탭으로 올라 있던 손잡이인가' —
    기록에 있으면(손 탭이어도) 새 탭이 뜬 뒤 셸만 남았을 때 닫고, 기록에 없으면 닫지 않고 tty 로 알린다. 기록에 없는 다른 탭은 그대로."""

    def hand_in_tab(self, before=b""):
        """대화형 셸 탭(pty)에서 사람이 claude 를 친 꼴. (셸 pid, tty, 세션 id)."""
        sid = str(uuid.uuid4())
        env = dict(self.env, CLAUDE_CONFIG_DIR=self.hand_home, FAKE_CLAUDE_NAME=NAME, PS1="$ ")
        env.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
        master, shell, tty = open_tty(self, ["/bin/sh"], env, cwd=self.other)
        os.write(master, before + ("%s --session-id %s ready\n" % (os.path.join(self.bin, "claude"), sid)).encode())
        folder = os.path.join(self.hand_home, "sessions")
        self.assertTrue(wait_for(lambda: os.path.isdir(folder) and any(n.endswith(".json") for n in os.listdir(folder))))
        return shell, tty, sid

    def record_tab(self, sid, handle):
        """그 세션의 탭 손잡이를 에이전트 기록에 올린다(들일 때 손 탭의 손잡이가 기록에 올라 있던 꼴) — 가짜 터미널 목록에도."""
        done = subprocess.run([sys.executable, os.path.join(SCRIPTS, "agent_home", "main.py"), "terminal", "put", "--id", sid,
                               "--terminal", "orca", "--handle", handle, "--folder", self.other, "--home", self.hand_home,
                               "--exec-prefix", json.dumps(["sh", "-c"])], env=self.env, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.set_lines("tabs", handle + "\t" + self.other, "term_other\t" + self.other)  # term_other: 기록에 없는 손 탭

    def alive(self, pid):
        try:
            os.kill(pid, 0)
        except OSError:
            return False
        return True

    def test_adopt_restart_names_the_unrecorded_hand_tab_and_leaves_it(self):
        self.make_home()
        shell, tty, sid = self.hand_in_tab()
        got = json.loads(self.adopt("--restart").stdout)
        self.assertEqual(got["restarted"]["session_id"], sid)
        self.assertTrue(any(tty in n and "탭 기록이 없어" in n for n in got["notices"]), got["notices"])
        self.assertEqual(self.closes(), [])
        self.assertTrue(self.alive(shell))  # 손 탭의 셸은 그대로
        self.ok("stop", NAME, "--force")

    def test_recorded_hand_tab_is_closed_after_restart_when_only_the_shell_is_left(self):
        self.make_home()
        _, tty, sid = self.hand_in_tab()
        self.assertEqual(self.adopt().returncode, 0)
        self.record_tab(sid, "term_hand")
        got = self.ok("restart", NAME, "--force")
        self.assertEqual(got["session_id"], sid)
        self.assertEqual([c[3] for c in self.closes()], ["term_hand"])  # 기록에 없는 term_other 는 그대로
        self.assertNotEqual(self.ok("info", NAME)["handle"], "term_hand")
        self.ok("stop", NAME, "--force")

    def test_recorded_hand_tab_with_something_running_is_kept(self):
        self.make_home()
        _, tty, sid = self.hand_in_tab(b"sleep 30 &\n")
        self.assertTrue(wait_for(lambda: any(a.startswith("sleep") for a in tty_args(tty))))
        self.assertEqual(self.adopt().returncode, 0)
        self.record_tab(sid, "term_hand")
        got = self.ok("restart", NAME, "--force")
        self.assertTrue(any("term_hand" in n and "sleep 30" in n for n in got["notices"]), got)
        self.assertEqual(self.closes(), [])
        self.ok("stop", NAME, "--force")

    def test_recorded_hand_tab_is_kept_when_it_cannot_be_seen(self):
        # 손 세션이 tty 없이 돌았고(내린 Claude 의 tty 없음) 프리셋에도 tty 동작이 없다 — 닫지 않고 알린다
        self.make_home()
        proc, sid = self.hand()
        self.assertEqual(self.adopt().returncode, 0)
        self.record_tab(sid, "term_hand")
        got = self.ok("restart", NAME, "--force")
        self.assertTrue(wait_for(lambda: proc.poll() is not None))
        self.assertTrue(any("term_hand" in n and "확인할 수 없어" in n for n in got["notices"]), got)
        self.assertEqual(self.closes(), [])
        self.ok("stop", NAME, "--force")

    def test_recorded_hand_tab_is_asked_through_the_preset_when_the_tty_is_unknown(self):
        # 같은 꼴이지만 프리셋에 tty 동작이 있다(바꿔 끼운 프리셋) — 그 동작이 낸 tty 가 셸만이면 닫는다
        presets_with(self, tty=ORCA_TTY)
        _, _, shell_tty = open_tty(self, ["/bin/sh"], dict(self.env, PS1="$ "))
        self.make_home()
        proc, sid = self.hand()
        self.assertEqual(self.adopt().returncode, 0)
        self.record_tab(sid, "term_hand")
        self.set_lines("tty.term_hand", shell_tty)
        self.ok("restart", NAME, "--force")
        self.assertEqual([c[3] for c in self.closes()], ["term_hand"])
        self.ok("stop", NAME, "--force")


class AdoptedWatchTest(AdoptBase):
    """살핌 프로세스는 들인 에이전트의 작업 경로(다른 저장소)가 아니라 세팅 파일이 든 본 저장소에서 돈다 — 등록 기록을 다시 찾게."""

    def setUp(self):
        super().setUp()
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = "0.4"
        with open(self.files["settings"]) as f:
            text = f.read()
        with open(self.child_settings, "w") as f:  # 세팅 파일을 본 저장소 자리에 — 환경 변수 없이 cwd 로 찾는 실제 꼴
            f.write(text)
        self.files["settings"] = self.child_settings
        self.env.pop("STUDIO_SETTINGS")
        self.caller = self.root

    def test_watcher_keeps_watching_the_adopted_agent(self):
        self.make_home()
        self.hand()
        got = json.loads(self.adopt().stdout)
        pid = got["watch"]["pid"]
        time.sleep(1.5)
        with open(os.path.join(self.hand_home, "watch.log")) as f:
            log = f.read()
        self.assertNotIn("작업 경로가 없어졌다", log)
        self.assertEqual(subprocess.run(["kill", "-0", str(pid)]).returncode, 0, log)
        self.assertEqual(self.ok("state", NAME)["watch"]["pid"], pid)


class AdoptedWaitingAlertTest(AdoptBase):
    """확인 창 알림(살핌 프로세스가 waiting 이 문턱을 넘으면 부모에게)이 들인 에이전트에서도 같은 길로 돈다 — 홈을 작업 경로
    밖에 두어 살핌 프로세스가 들인 홈(--home)의 부모 기록을 읽는지 본다. 알린 기록도 그 홈에 남는다."""

    def test_watcher_tells_the_parent_about_the_hand_sessions_box(self):
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = "0.3"
        self.env["AGENTS_AGENT_WAITING_ALERT_SECONDS"] = "1"
        self.hand_session("boss")  # 부모(들인 쪽 — 손 세션 boss)
        home = self.make_home(os.path.join(self.top, "hand-home"))
        proc, sid = self.hand(home=home)
        got = json.loads(self.adopt(home=home).stdout)
        self.assertTrue(got["watch"]["alive"])
        self.set_lines("since", str(int((time.time() - 20 * 60) * 1000)))
        self.set_lines("waiting_for", "input needed")
        self.set_status("waiting")
        state = self.ok("state", NAME)
        self.assertEqual((state["state"], state["waiting"]["minutes"]), ("waiting", 20))

        def told():
            return [r["message"]["content"] for r in self.inbox_rows() if "확인 창" in r["message"]["content"]]
        text = wait_for(told, 15)
        self.assertTrue(text, open(os.path.join(home, "watch.log")).read())
        self.assertTrue(text[0].startswith("[agent → boss] %s 이 확인 창" % NAME), text)
        records = os.path.join(home, "records", sid + ".json")
        self.assertTrue(wait_for(lambda: os.path.exists(records) and "alert" in json.load(open(records))))
        self.assertFalse(os.path.exists(os.path.join(self.other, ".agents")))
        self.assertIsNone(proc.poll())  # 알리기만 — 떠 있는 세션은 그대로


class AdoptedHiddenTest(AdoptBase):
    """agent move <이름> --hidden — 관리 워크트리(세팅 project 저장소의 연결 워크트리)에 손으로 들인 에이전트를 계산식 숨은 작업 경로로
    옮긴다: 가지가 있으면 그 가지, 떼어 둔 자리면 그 커밋으로 숨은 자리를 열고, 홈과 대화를 옮겨 같은 세션으로 이어 띄운 뒤에야 옛 홈을
    백업으로. 등록 기록은 지워 플러그인 에이전트가 되고, 관리 워크트리는 터미널의 제거 명령으로 치운다. 탭은 기록된 닻 그대로."""

    def setUp(self):
        super().setUp()
        self.orca_wt = os.path.join(self.bin, "orca-workspaces", "repo", NAME)
        self.orca_home = os.path.join(self.orca_wt, ".agents", "home", "claude")
        self.hidden = os.path.join(self.projects, "repo-" + NAME)
        self.hidden_home = os.path.join(self.hidden, ".agents", "home", "claude")
        with open(os.path.join(self.root, ".git", "info", "exclude"), "a") as f:
            f.write("/.agents/home/\n")  # 홈은 저장소가 무시하는 자리(진짜 저장소처럼)
        self.lead = os.path.join(self.top, "lead")
        os.makedirs(self.lead)
        self.git(self.lead, "init", "-q", "-b", "main")
        self.set_lines("visible", self.root, self.lead, self.orca_wt)

    def adopt_in_orca(self, *where):
        """관리 워크트리(where — 기본은 새 가지 feat/hand)에 손으로 띄웠다 내린 세션 하나를 들인다. 세션 id."""
        self.git(self.root, "worktree", "add", "-q", *(where or ("-b", "feat/hand")), self.orca_wt, *([] if where else ["main"]))
        with open(os.path.join(self.orca_wt, "a.txt"), "w") as f:
            f.write("one\n")
        self.git(self.orca_wt, "add", "a.txt")
        self.git(self.orca_wt, "commit", "-q", "-m", "a")
        self.make_home(self.orca_home)
        sid = str(uuid.uuid4())
        self.talk(sid, self.orca_home, self.orca_wt)
        done = self.agent("adopt", NAME, "--folder", self.orca_wt, "--home", self.orca_home, "--session", sid)
        self.assertEqual(done.returncode, 0, done.stderr)
        return sid

    def transcript(self, home, folder, sid):
        key = "".join(c if c.isalnum() and c.isascii() else "-" for c in os.path.realpath(folder))
        return os.path.join(home, "projects", key, sid + ".jsonl")

    def test_adopted_agent_in_an_orca_worktree_moves_to_the_hidden_folder(self):
        sid = self.adopt_in_orca()
        self.ok("start", NAME, "--anchor", self.lead)  # 기록된 닻 — 옮긴 뒤에도 탭은 그 아래
        head = self.git(self.orca_wt, "rev-parse", "HEAD")[1]
        with open(self.transcript(self.orca_home, self.orca_wt, sid), "rb") as f:
            talk = f.read()
        back = self.ok("move", NAME, "--hidden")
        self.assertEqual((back["from"], back["to"], back["moved"], back["session_id"], back["undone"]),
                         (self.orca_wt, self.hidden, True, sid, []), back)
        # 숨은 자리: 같은 가지·같은 커밋, 등록 기록은 지워 플러그인 에이전트로
        self.assertEqual(self.git(self.hidden, "symbolic-ref", "--short", "HEAD")[1], "feat/hand")
        self.assertEqual(self.git(self.hidden, "rev-parse", "HEAD")[1], head)
        self.assertNotIn(NAME, self.registered())
        with open(self.transcript(self.hidden_home, self.hidden, sid), "rb") as f:
            self.assertTrue(f.read().startswith(talk))
        last = self.runs()[-1]
        self.assertEqual((last["cwd"], last["home"]), (self.hidden, self.hidden_home))
        self.assertEqual(last["args"][last["args"].index("--resume") + 1], sid)
        self.assertEqual(self.creates()[-1][2:4], ["--worktree", "path:" + self.lead])
        info = self.ok("info", NAME)
        self.assertEqual((info["folder"], info["home"], info["session_id"]), (self.hidden, self.hidden_home, sid))
        # 관리 워크트리는 터미널의 제거 명령으로 — 가지는 숨은 자리에 남는다, 옛 홈은 백업에
        self.assertIn(["worktree", "rm", "--worktree", "path:" + self.orca_wt, "--json"], self.orca())
        self.assertFalse(os.path.exists(self.orca_wt))
        self.assertTrue(self.branch_exists("feat/hand"))
        with open(self.transcript(os.path.join(back["backup"], "claude"), self.orca_wt, sid), "rb") as f:
            self.assertTrue(f.read().startswith(talk))
        # 그 뒤 명령이 숨은 자리로 붙는다
        self.ok("restart", NAME, "--force")
        self.assertEqual((self.runs()[-1]["cwd"], self.runs()[-1]["home"]), (self.hidden, self.hidden_home))
        self.ok("stop", NAME, "--force")

    def test_detached_adopted_agent_and_refusals(self):
        # 다른 저장소(세팅 project 가 아닌)의 들인 에이전트는 숨은 자리가 없다 — 거절
        self.make_home()
        self.talk(str(uuid.uuid4()))
        self.assertEqual(self.adopt().returncode, 0)
        done = self.agent("move", NAME, "--hidden")
        self.assertEqual(done.returncode, 2)
        self.assertIn("터미널이 관리하는 워크트리", done.stderr)
        self.ok("remove", NAME)
        # 떼어 둔 관리 워크트리에 들인 에이전트 — 커밋 안 된 변경이 있으면 멈춤, 치우면 같은 커밋에 떼어 둔 숨은 자리로
        sid = self.adopt_in_orca("--detach")
        head = self.git(self.orca_wt, "rev-parse", "HEAD")[1]
        with open(os.path.join(self.orca_wt, "a.txt"), "a") as f:
            f.write("two\n")
        done = self.agent("move", NAME, "--hidden")
        self.assertEqual(done.returncode, 2)
        self.assertIn("커밋 안 된 변경", done.stderr)
        self.assertEqual(self.registered()[NAME]["folder"], self.orca_wt)
        self.git(self.orca_wt, "checkout", "-q", "a.txt")
        back = self.ok("move", NAME, "--hidden")
        self.assertTrue(back["moved"], back)
        self.assertNotEqual(self.git(self.hidden, "symbolic-ref", "-q", "HEAD")[0], 0)
        self.assertEqual(self.git(self.hidden, "rev-parse", "HEAD")[1], head)
        self.assertFalse(os.path.exists(self.orca_wt))
        self.assertNotIn(NAME, self.registered())
        self.assertEqual(self.ok("info", NAME)["session_id"], sid)
        self.ok("stop", NAME, "--force")
