"""agent adopt 시험 — 플러그인으로 띄우지 않은(손으로 `claude --name <이름>` 으로 띄운) 세션을 그 자리 그대로 에이전트로 들인다.

손으로 띄운 세션의 꼴: 세팅 project 의 저장소가 아닌 **다른 저장소**의 본 체크아웃(작업 경로)에서, 그 안(또는 다른 자리)의 홈으로,
이미 대화가 있는 세션 하나. 가짜 claude 를 그 홈·그 자리에서 띄워 흉내 낸다(띄움 스크립트·탭·토큰 기록이 없다).
시험 자리·가짜 도구는 test_agent.py 의 Base 를 그대로 쓴다.
"""
import json
import os
import subprocess
import sys
import time
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_agent import ENTRY, ORCA_TTY, SCRIPTS, Base, open_tty, presets_with, tty_args, wait_for  # noqa: E402

NAME = "hand"


class Hand(object):
    """손으로 띄운 Claude — 사람의 셸이 띄운 꼴처럼 시험 프로세스의 자식이 아니다(끝나면 바로 거둬진다). poll·terminate 만."""

    def __init__(self, pid):
        self.pid = pid

    def poll(self):
        try:
            os.kill(self.pid, 0)
        except OSError:
            return 0
        return None

    def terminate(self):
        try:
            os.kill(self.pid, 15)
        except OSError:
            pass


class AdoptBase(Base):
    def setUp(self):
        super().setUp()
        self.other = os.path.join(self.top, "elsewhere", "other-repo")  # 세팅 project 의 저장소가 아닌 다른 저장소
        os.makedirs(self.other)
        self.git(self.other, "init", "-q", "-b", "dev")
        self.git(self.other, "commit", "-q", "--allow-empty", "-m", "first")
        self.hand_home = os.path.join(self.other, ".agents", "home", "claude")
        self.set_lines("repos", self.root)  # 다른 저장소는 Orca 에 아직 없다 — 들인 에이전트를 띄울 때 등록되어야 한다
        self.procs = []

    def make_home(self, home=None, settings=None):
        home = home or self.hand_home
        os.makedirs(home, exist_ok=True)
        if settings is not None:
            with open(os.path.join(home, "settings.json"), "w") as f:
                json.dump(settings, f)
        return home

    def talk(self, sid, home=None, folder=None):
        """대화 기록 하나(손으로 띄웠다 내린 지난 대화)."""
        home, folder = home or self.hand_home, folder or self.other
        key = "".join(c if c.isalnum() and c.isascii() else "-" for c in os.path.realpath(folder))
        path = os.path.join(home, "projects", key, sid + ".jsonl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a") as f:
            f.write("{}\n")
        return path

    def hand(self, sid=None, home=None, folder=None, said="준비", name=NAME):
        """손으로 띄운 세션 하나(가짜 claude 를 그 홈·그 자리에서 직접) — 등록 이름은 name(기본 NAME)."""
        sid = sid or str(uuid.uuid4())
        home, folder = home or self.hand_home, folder or self.other
        env = dict(self.env, CLAUDE_CONFIG_DIR=home, FAKE_CLAUDE_NAME=name)
        env.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
        argv = [os.path.join(self.bin, "claude"), "--session-id", sid] + ([said] if said else [])
        out = subprocess.run(["sh", "-c", '"$@" >/dev/null 2>&1 & echo $!', "sh"] + argv, cwd=folder, env=env,
                             stdout=subprocess.PIPE, universal_newlines=True).stdout
        proc = Hand(int(out.strip()))
        self.procs.append(proc)
        self.addCleanup(lambda: proc.poll() is None and proc.terminate())
        reg = os.path.join(home, "sessions", "%d.json" % proc.pid)
        self.assertTrue(wait_for(lambda: os.path.exists(reg)))
        return proc, sid

    def settings_file(self):
        with open(self.files["settings"]) as f:
            return json.load(f)

    def registered(self):
        return ((self.settings_file().get("agents") or {}).get("agent") or {}).get("adopted") or {}

    def adopt(self, *extra, home=None):
        return self.agent("adopt", NAME, "--folder", self.other, "--home", home or self.hand_home, *extra)

    def hand_state(self):
        return self.ok("state", NAME)["state"]

    def launched(self):
        """플러그인이 띄운 claude(손으로 띄운 것 빼고 — 손으로 띄운 것은 첫 줄들)."""
        return [r for r in self.runs() if r["token"]]


class AdoptDefaultHomeTest(AdoptBase):
    """사용자 기본 홈은 들이지 않는다 — 들이면 홈 설정 채우기가 권한 건너뛰기·다른 세션 글 받기를 그 홈에 더한다(실제 경로로 견준다)."""

    def untouched(self, done):
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertIn("사용자 기본 홈", done.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.hand_home, "settings.json")))
        self.assertNotIn(NAME, self.registered())

    def test_plain_home_is_refused_even_through_a_link(self):
        self.make_home()
        user = os.path.join(self.top, "user")
        os.makedirs(user)
        os.symlink(self.hand_home, os.path.join(user, ".claude"))  # ~/.claude 가 그 홈을 가리킨다
        self.env["HOME"] = user
        done = self.adopt("--root")
        self.untouched(done)
        self.assertIn("~/.claude", done.stderr)

    def test_callers_config_home_is_refused_unless_root(self):
        self.make_home()
        self.env["CLAUDE_CONFIG_DIR"] = self.hand_home + "/"  # 끝 / 가 달라도 같은 자리
        done = self.adopt()
        self.untouched(done)
        self.assertIn("CLAUDE_CONFIG_DIR", done.stderr)
        self.assertIn("--root", done.stderr)
        # --root 는 부른 세션 자신을 루트로 들이는 길 — 기본 홈 판정으로는 막지 않는다
        self.assertNotIn("사용자 기본 홈", self.adopt("--root").stderr)


class AdoptTest(AdoptBase):
    def test_running_hand_session_is_registered_and_seen_without_touching_it(self):
        self.make_home(settings={"model": "sonnet", "env": {"KEEP_ME": "1"}, "hooks": {"Stop": []}})
        before = open(os.path.join(self.hand_home, "settings.json")).read()
        proc, sid = self.hand()
        self.assertEqual(self.hand_state(), "absent")  # 들이기 전에는 플러그인이 모른다
        done = self.adopt()
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        self.assertEqual((got["name"], got["folder"], got["home"], got["session_id"], got["state"], got["branch"]),
                         (NAME, self.other, self.hand_home, sid, "idle", "dev"))
        # 홈 설정: 빠진 칸만 더하고 있는 칸은 그대로, 고치기 전 백업 하나
        with open(os.path.join(self.hand_home, "settings.json")) as f:
            now = json.load(f)
        self.assertEqual((now["model"], now["env"]["KEEP_ME"], now["hooks"]), ("sonnet", "1", {"Stop": []}))
        self.assertEqual(now["crossSessionInbound"], "accept")
        self.assertEqual(now["permissions"], {"defaultMode": "bypassPermissions"})
        self.assertEqual(now["env"]["GIT_AUTHOR_NAME"], "t")
        self.assertIn("crossSessionInbound", got["settings"]["added"])
        self.assertIn("env.GIT_AUTHOR_NAME", got["settings"]["added"])
        self.assertNotIn("model", got["settings"]["added"])
        with open(got["settings"]["backup"]) as f:
            self.assertEqual(f.read(), before)
        # 등록 기록 — 세팅 파일 agents.agent.adopted.<이름>
        entry = self.registered()[NAME]
        self.assertEqual((entry["folder"], entry["home"], entry["session"], entry["machine"]),
                         (self.other, self.hand_home, sid, "me"))
        # 부른 쪽(손 세션 boss)을 부모로 — 들인 홈의 기록 자리에
        self.assertEqual((got["parent"]["name"], got["parent"]["kind"], got["parent"]["created_by"]),
                         ("boss", "session", "agent adopt"))
        with open(os.path.join(self.hand_home, "records", "hierarchy.json")) as f:
            self.assertEqual(json.load(f)["parent"], got["parent"])
        # 떠 있는 세션은 건드리지 않았다 — 같은 프로세스, 플러그인이 띄운 것 없음, 탭 없음
        self.assertIsNone(proc.poll())
        self.assertEqual(self.launched(), [])
        self.assertEqual(self.creates(), [])
        self.assertTrue(any("다시 띄운 뒤" in n for n in got["notices"]), got["notices"])
        # 그 뒤 상태·정보·살핌이 다른 에이전트처럼 붙는다
        self.assertEqual(got["watch"]["alive"], True)
        self.assertEqual(self.hand_state(), "idle")
        self.set_status("waiting")
        self.assertTrue(wait_for(lambda: self.hand_state() == "waiting"))
        info = self.ok("info", NAME)
        self.assertEqual((info["folder"], info["home"], info["session_id"], info["exists"], info["branch"]),
                         (self.other, self.hand_home, sid, True, "dev"))
        self.assertEqual(info["adopted"]["session"], sid)
        self.assertEqual(info["parent"], got["parent"])
        self.assertEqual(info["watch"]["pid"], got["watch"]["pid"])

    def test_home_outside_the_work_path_is_used_as_given(self):
        home = self.make_home(os.path.join(self.top, "hand-home"))
        proc, sid = self.hand(home=home)
        done = self.adopt(home=home)
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        self.assertEqual((got["home"], got["session_id"], got["settings"]["created"]), (home, sid, True))
        self.assertTrue(os.path.isfile(os.path.join(home, "settings.json")))
        self.assertIsNone(got["settings"]["backup"])
        self.assertFalse(os.path.exists(os.path.join(self.other, ".agents")))  # 기본 자리에 홈을 만들지 않았다
        self.assertEqual(self.ok("info", NAME)["home"], home)
        self.assertEqual(self.hand_state(), "idle")

    def test_session_is_found_from_the_one_conversation_when_nothing_runs(self):
        self.make_home()
        sid = str(uuid.uuid4())
        self.talk(sid)
        got = json.loads(self.adopt().stdout)
        self.assertEqual((got["session_id"], got["state"]), (sid, "absent"))
        self.assertEqual(got["watch"]["alive"], False)  # 내려가 있는 에이전트에는 붙이지 않는다
        # 다시 띄우면 같은 대화를 플러그인으로 잇는다(토큰·탭·띄움 스크립트)
        started = self.ok("start", NAME)
        self.assertEqual((started["session_id"], started["resumed"], started["token"]), (sid, True, "t1"))
        run = self.launched()[-1]
        self.assertEqual((run["cwd"], run["home"]), (os.path.realpath(self.other), self.hand_home))
        self.assertIn("--resume", run["args"])
        # 탭은 그 다른 저장소 아래 — Orca 에 그 저장소를 등록한 뒤
        self.assertEqual(started["anchor"], self.other)
        self.assertTrue(any(c[:2] == ["repo", "add"] and self.other in c for c in self.orca()))
        self.ok("stop", NAME, "--force")

    def test_given_anchor_beats_the_adopted_repo(self):
        # 들인 에이전트는 닻이 그 저장소 쪽으로 정해지지만, --anchor 로 준 자리가 먼저다
        self.make_home()
        self.talk(str(uuid.uuid4()))
        self.assertEqual(self.adopt().returncode, 0)
        lead = os.path.join(self.top, "lead")
        os.makedirs(lead)
        self.git(lead, "init", "-q", "-b", "main")
        with open(os.path.join(self.bin, "visible"), "a") as f:
            f.write(lead + "\n")
        started = self.ok("start", NAME, "--anchor", lead)
        self.assertEqual((started["anchor"], started["worktree"]), (lead, lead))
        self.assertEqual(self.creates()[-1][2:4], ["--worktree", "path:" + lead])
        self.ok("stop", NAME, "--force")

    def test_session_choice_stops_when_it_is_not_one(self):
        self.make_home()
        done = self.adopt()  # 대화도 떠 있는 것도 없다
        self.assertEqual(done.returncode, 2)
        self.assertIn("이을 대화", done.stderr)
        first, second = str(uuid.uuid4()), str(uuid.uuid4())
        self.talk(first)
        time.sleep(0.05)
        self.talk(second)
        done = self.adopt()  # 대화가 여럿 — 고르지 않는다
        self.assertEqual(done.returncode, 2)
        self.assertIn("--session", done.stderr)
        self.assertIn(second, done.stderr)
        self.assertEqual(self.registered(), {})
        got = json.loads(self.adopt("--session", first).stdout)
        self.assertEqual(got["session_id"], first)

    def test_given_session_must_match_the_running_one(self):
        self.make_home()
        self.hand()
        done = self.adopt("--session", str(uuid.uuid4()))
        self.assertEqual(done.returncode, 2)
        self.assertIn("떠 있는 세션", done.stderr)
        self.assertEqual(self.registered(), {})

    def test_bad_places_stop_before_anything(self):
        self.make_home(settings={"model": "sonnet"})
        self.talk(str(uuid.uuid4()))
        plain = os.path.join(self.top, "not-git")
        os.makedirs(plain)
        cases = [(["adopt", NAME, "--folder", plain, "--home", self.hand_home], "git"),
                 (["adopt", NAME, "--folder", os.path.join(self.other, "sub"), "--home", self.hand_home], "없다"),
                 (["adopt", NAME, "--folder", self.other, "--home", os.path.join(self.top, "no-home")], "홈"),
                 (["adopt", NAME, "--folder", "rel", "--home", self.hand_home], "절대"),
                 (["adopt", "a/b", "--folder", self.other, "--home", self.hand_home], "/")]
        for args, word in cases:
            done = self.agent(*args)
            self.assertEqual(done.returncode, 2, args)
            self.assertIn(word, done.stderr, args)
        self.assertEqual(self.registered(), {})
        with open(os.path.join(self.hand_home, "settings.json")) as f:
            self.assertEqual(json.load(f), {"model": "sonnet"})  # 멈추면 홈 설정도 그대로
        # 같은 이름이 이미 있으면(플러그인 에이전트·들인 에이전트) 들이지 않는다
        self.started()
        done = self.agent("adopt", "a1", "--folder", self.other, "--home", self.hand_home)
        self.assertEqual(done.returncode, 2)
        self.assertIn("이미", done.stderr)
        self.ok("stop", "a1", "--force")
        self.assertEqual(self.adopt().returncode, 0)
        done = self.adopt()
        self.assertEqual(done.returncode, 2)
        self.assertIn("이미", done.stderr)
        done = self.agent("adopt", "hand2", "--folder", self.other, "--home", self.hand_home)
        self.assertEqual(done.returncode, 2)  # 같은 작업 경로를 두 이름으로 들이지 않는다
        self.assertIn(NAME, done.stderr)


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


class AdoptPluginsTest(AdoptBase):
    """들인 홈에도 새 홈과 같은 플러그인 묶음(studio 모음의 플러그인 전부 — 질문 창 훅 등)을 켠다. 이미 들인 것은 agent fill 로.
    빠져 있으면 start·restart·state 가 알린다(저절로 채우지 않는다)."""

    def setUp(self):
        super().setUp()
        self.set_lines("plugin_writes", "1")
        with open(os.path.join(self.local_kit, ".claude-plugin", "marketplace.json")) as f:
            listing = json.load(f)
        self.bundle = ["%s@%s" % (p["name"], listing["name"]) for p in listing["plugins"]]

    def enabled(self):
        with open(os.path.join(self.hand_home, "settings.json")) as f:
            return json.load(f).get("enabledPlugins") or {}

    def missing_told(self, got):
        return [n for n in got["notices"] if "agent fill %s" % NAME in n]

    def test_adopt_turns_on_the_bundle_and_keeps_the_homes_own_plugins(self):
        self.make_home(settings={"enabledPlugins": {"mine@theirs": True}})
        self.talk(str(uuid.uuid4()))
        done = self.adopt()
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        self.assertEqual(got["settings"]["plugins"], self.bundle)
        self.assertEqual(self.enabled(), dict({"mine@theirs": True}, **{p: True for p in self.bundle}))
        self.assertTrue(os.path.isfile(got["settings"]["backup"]))
        self.assertTrue(any("다시 띄운 뒤" in n for n in got["notices"]), got["notices"])
        self.assertEqual(self.missing_told(self.ok("state", NAME)), [])

    def test_fill_refills_an_already_adopted_home_and_missing_plugins_are_told(self):
        self.make_home()
        self.talk(str(uuid.uuid4()))
        self.assertEqual(self.adopt().returncode, 0)
        with open(os.path.join(self.hand_home, "settings.json")) as f:
            value = json.load(f)
        value["enabledPlugins"] = {"mine@theirs": True}  # 0.4.3·0.4.4 로 들인 홈 — 플러그인이 없다
        with open(os.path.join(self.hand_home, "settings.json"), "w") as f:
            json.dump(value, f)
        self.assertTrue(self.missing_told(self.ok("state", NAME)))
        started = self.ok("start", NAME)
        self.assertTrue(self.missing_told(started), started["notices"])
        self.assertTrue(self.missing_told(self.ok("restart", NAME, "--force")))
        self.ok("stop", NAME, "--force")
        got = self.ok("fill", NAME)
        self.assertEqual(got["settings"]["plugins"], self.bundle)
        self.assertEqual(self.enabled(), dict({"mine@theirs": True}, **{p: True for p in self.bundle}))
        self.assertTrue(any("다시 띄운 뒤" in n for n in got["notices"]), got["notices"])
        again = self.ok("fill", NAME)
        self.assertEqual((again["settings"]["plugins"], again["settings"]["backup"]), ([], None))
        self.assertEqual(self.missing_told(self.ok("state", NAME)), [])

    def test_a_plugin_turned_off_in_the_home_stays_off(self):
        """설치 스크립트가 일부러 뺀 플러그인(enabledPlugins 에 false — 첫 쓰임은 coding-tools)은 adopt 의 채우기가 다시 켜지 않는다."""
        tools = [p for p in self.bundle if p.startswith("coding-tools@")][0]
        self.make_home(settings={"enabledPlugins": {tools: False}})
        self.hand()
        done = self.adopt("--root")
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        self.assertNotIn(tools, got["settings"]["plugins"])
        self.assertIs(self.enabled()[tools], False)
        self.assertTrue(all(self.enabled()[p] is True for p in self.bundle if p != tools))
        self.assertTrue(any(tools in n and "켜지 않았다" in n for n in got["notices"]), got["notices"])

    def test_fill_needs_a_home(self):
        """들인 기록도 홈도 없는 이름은 멈춘다(플러그인이 만든 에이전트의 홈은 받는다 — test_agent 의 GrownKitTest)."""
        done = self.agent("fill", "nobody")
        self.assertEqual(done.returncode, 2)
        self.assertIn("홈이 없다", done.stderr)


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


class AdoptAtNamedPathTest(AdoptBase):
    """이름 규칙과 정확히 맞는 자리(<path>/<repo>-<이름>)에 손으로 만든 작업 경로를 들인다 — 세션은 그 하위 폴더에서 떠 있고 홈도
    그 하위 폴더 안(예: services/api 에서 뜬 세션)."""

    def setUp(self):
        super().setUp()
        self.named = os.path.join(self.projects, "repo-" + NAME)  # 계산식 작업 경로
        self.git(self.root, "worktree", "add", "-q", "-b", "hand/work", self.named, "tech/main")
        self.sub = os.path.join(self.named, "backend", "svc")
        os.makedirs(self.sub)
        self.sub_home = os.path.join(self.sub, ".agents", "home", "claude")
        self.make_home(self.sub_home)
        self.set_lines("visible", self.root, self.named)  # 손으로 만든 작업 경로도 Orca 에 보인다(사람이 Orca 에서 연 꼴)

    def adopt_named(self, *extra):
        return self.agent("adopt", NAME, "--folder", self.named, "--home", self.sub_home, *extra)

    def test_named_path_is_adopted_and_relaunched_in_the_sub_folder(self):
        proc, sid = self.hand(home=self.sub_home, folder=self.sub)
        done = self.adopt_named()
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        self.assertEqual((got["folder"], got["session_id"], got["cwd"]), (self.named, sid, self.sub))
        entry = self.registered()[NAME]
        self.assertEqual((entry["folder"], entry["cwd"]), (self.named, self.sub))
        self.assertEqual(self.hand_state(), "idle")
        # 다시 띄우면 그 하위 폴더에서 — 대화 기록 폴더 이름이 cwd 로 정해지므로 다른 자리에서는 대화를 못 잇는다
        again = self.ok("restart", NAME, "--force")
        self.assertEqual(again["session_id"], sid)
        self.assertTrue(wait_for(lambda: proc.poll() is not None))
        self.assertEqual(self.hand_state(), "idle")
        run = self.launched()[-1]
        self.assertEqual(run["cwd"], os.path.realpath(self.sub))
        self.assertEqual(run["args"][run["args"].index("--resume") + 1], sid)
        # remove 는 등록만 푼다 — 계산식 경로와 같아도 작업 경로·가지·홈을 지우지 않는다
        done = self.agent("remove", NAME, "--force")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("등록만 풀었다", json.loads(done.stdout)["done"])
        self.assertTrue(os.path.isdir(self.sub_home))
        self.assertEqual(self.git(self.named, "rev-parse", "--abbrev-ref", "HEAD"), (0, "hand/work"))
        self.assertEqual(self.git(self.root, "rev-parse", "--verify", "-q", "hand/work")[0], 0)
        self.assertIn(self.named, self.git(self.root, "worktree", "list")[1])
        self.assertEqual(self.registered(), {})

    def test_cwd_option_when_nothing_runs(self):
        sid = str(uuid.uuid4())
        self.talk(sid, home=self.sub_home, folder=self.sub)
        done = self.adopt_named("--cwd", os.path.join(self.top, "elsewhere"))
        self.assertEqual(done.returncode, 2)
        self.assertIn("--cwd", done.stderr)
        self.assertEqual(self.registered(), {})
        done = self.adopt_named("--cwd", self.sub)
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        self.assertEqual((got["session_id"], got["cwd"]), (sid, self.sub))
        self.ok("start", NAME)
        run = self.launched()[-1]
        self.assertEqual(run["cwd"], os.path.realpath(self.sub))
        self.assertEqual(run["args"][run["args"].index("--resume") + 1], sid)
        self.ok("stop", NAME, "--force")

    def test_plugins_on_in_the_launch_folders_project_settings_are_not_missing(self):
        # 띄우는 자리의 프로젝트 설정(.claude/settings.json)에 켠 플러그인을 홈에 없다고 보고
        # state 가 agent fill 을 계속 가리켰고, fill 은 install 이 아무것도 안 했는데 "깔았다"고 했다. 띄우는 자리는 등록 기록의 cwd
        # (작업 경로가 아니다) — 작업 경로에는 프로젝트 설정을 두지 않는다
        with open(os.path.join(self.local_kit, ".claude-plugin", "marketplace.json")) as f:
            listing = json.load(f)
        bundle = ["%s@%s" % (p["name"], listing["name"]) for p in listing["plugins"]]
        os.makedirs(os.path.join(self.sub, ".claude"))
        with open(os.path.join(self.sub, ".claude", "settings.json"), "w") as f:
            json.dump({"enabledPlugins": {p: True for p in bundle}}, f)
        os.makedirs(os.path.join(self.sub_home, "plugins"), exist_ok=True)  # 그 홈에 깔려 있다(흔한 꼴 — 프로젝트 설정은 켜기만 한다)
        with open(os.path.join(self.sub_home, "plugins", "installed_plugins.json"), "w") as f:
            json.dump({"version": 2, "plugins": {p: [{"scope": "project", "projectPath": self.sub}] for p in bundle}}, f)
        self.talk(str(uuid.uuid4()), home=self.sub_home, folder=self.sub)
        done = self.adopt_named("--cwd", self.sub)
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        self.assertEqual((got["settings"]["plugins"], got["settings"]["project"]), ([], {p: p for p in bundle}))
        self.assertEqual(got["settings"]["cwd"], self.sub)
        state = self.ok("state", NAME)
        self.assertEqual([n for n in state["notices"] if "agent fill" in n], [], state["notices"])
        filled = self.ok("fill", NAME)
        self.assertEqual((filled["settings"]["plugins"], filled["settings"]["project"]), ([], {p: p for p in bundle}))
        with open(os.path.join(self.sub_home, "settings.json")) as f:
            self.assertFalse(set(bundle) & set(json.load(f).get("enabledPlugins") or {}))

    def test_named_path_still_refuses_other_folder_and_plugin_agents(self):
        self.make_home(settings={"model": "sonnet"})
        self.talk(str(uuid.uuid4()))
        done = self.agent("adopt", NAME, "--folder", self.other, "--home", self.hand_home)  # 계산식 자리에 다른 것이 있다
        self.assertEqual(done.returncode, 2)
        self.assertIn("이미 있다", done.stderr)
        self.started()  # 플러그인이 만든 에이전트 a1 — 그 작업 경로를 바로 가리켜도 들이지 않는다
        self.ok("stop", "a1", "--force")
        done = self.agent("adopt", "a1", "--folder", self.folder, "--home", self.home)
        self.assertEqual(done.returncode, 2)
        self.assertIn("플러그인", done.stderr)
        self.assertEqual(self.registered(), {})


ASK = {"session_id": "11111111-2222-3333-4444-555555555555", "hook_event_name": "PreToolUse",
       "tool_name": "AskUserQuestion", "tool_input": {"questions": []}}


class AdoptRootTest(AdoptBase):
    """adopt --root — 인자로 밝힐 때만 부모 없이 루트로 들인다(부모 기록을 만들지 않는다 — "부모 기록이 없다 = 꼭대기" 한 판정).
    질문 창 훅은 지나가고(사용자에게 그대로), 확인 창 알림은 보낼 곳이 없어 조용하다. 살핌·rotate·fill 은 다른 들인 에이전트와 같다."""

    def gate(self, home):
        payload = dict(ASK, cwd=self.other)
        return subprocess.run([sys.executable, ENTRY, "ask-gate"], input=json.dumps(payload),
                              env=dict(self.env, CLAUDE_CONFIG_DIR=home), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True)

    def test_root_is_adopted_without_a_parent(self):
        self.make_home()
        proc, sid = self.hand()
        done = self.adopt("--root")
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        self.assertEqual((got["name"], got["session_id"], got["parent"]), (NAME, sid, None))
        self.assertFalse(os.path.exists(os.path.join(self.hand_home, "records", "hierarchy.json")))
        self.assertTrue(any("루트" in n for n in got["notices"]), got["notices"])
        self.assertNotIn("root", self.registered()[NAME])  # 루트라는 사실은 부모 기록이 없다는 것 하나로
        self.assertTrue(got["watch"]["alive"])
        self.assertIsNone(self.ok("info", NAME)["parent"])
        self.assertIsNone(self.ok("state", NAME)["parent"])
        # 질문 창은 사용자에게 그대로 — 훅이 지나간다
        done = self.gate(self.hand_home)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        # 부모 없이 위로 보낼 곳은 없다
        done = self.agent("send", "boss", "물음", "--upward", "--from", NAME)
        self.assertEqual(done.returncode, 2)
        self.assertIn("부모 기록이 없다", done.stderr)
        self.assertIsNone(proc.poll())

    def test_adopted_with_a_parent_is_still_gated(self):
        self.make_home()
        self.hand()
        self.assertEqual(self.adopt().returncode, 0)
        self.assertEqual(self.gate(self.hand_home).returncode, 2)

    def test_root_and_parent_together_are_refused(self):
        self.make_home()
        self.hand()
        done = self.adopt("--root", "--parent", "boss")
        self.assertEqual(done.returncode, 2)
        self.assertIn("--root", done.stderr)
        self.assertEqual(self.registered(), {})

    def test_unknown_caller_stops_and_names_both_ways(self):
        self.make_home()
        self.hand()
        self.env["CLAUDE_CONFIG_DIR"] = os.path.join(self.top, "nobody-home")  # 세팅의 세션 가리킴과 맞지 않는 홈
        done = self.adopt()
        self.assertEqual(done.returncode, 2)
        self.assertIn("--parent", done.stderr)
        self.assertIn("--root", done.stderr)
        self.assertEqual(self.registered(), {})
        # start 는 지금처럼 늘 부모 — 루트 길은 adopt 에만
        done = self.agent("start", "a1", "--branch", "feat/a1")
        self.assertEqual(done.returncode, 2)
        self.assertIn("--parent", done.stderr)
        self.assertNotIn("--root", done.stderr)
        self.assertEqual(self.agent("start", "a1", "--branch", "feat/a1", "--root").returncode, 2)
        self.assertFalse(os.path.exists(self.folder))

    def test_root_refuses_a_home_that_has_a_parent(self):
        self.make_home()
        self.hand()
        records = os.path.join(self.hand_home, "records")
        os.makedirs(records)
        kept = {"parent": {"name": "boss", "machine": "me", "kind": "session", "created_by": "agent adopt",
                           "created_at": "2026-11-28T00:00:00+09:00"}}
        with open(os.path.join(records, "hierarchy.json"), "w") as f:
            json.dump(kept, f)
        done = self.adopt("--root")
        self.assertEqual(done.returncode, 2)
        self.assertIn("부모 기록", done.stderr)
        self.assertIn("boss", done.stderr)
        self.assertEqual(self.registered(), {})
        with open(os.path.join(records, "hierarchy.json")) as f:
            self.assertEqual(json.load(f), kept)
        self.assertFalse(os.path.exists(os.path.join(self.hand_home, "settings.json")))  # 홈 설정도 그대로

    def test_again_changes_nothing(self):
        self.make_home()
        self.hand()
        self.assertEqual(self.adopt("--root").returncode, 0)
        before = self.settings_file()
        done = self.adopt("--root")
        self.assertEqual(done.returncode, 2)
        self.assertIn("이미", done.stderr)
        self.assertEqual(self.settings_file(), before)

    def test_empty_token_pool_still_adopts_and_tells(self):
        self.write("tokens", {})
        self.make_home()
        self.hand()
        done = self.adopt("--root")
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        self.assertTrue(any("토큰" in n and "교체" in n and "agent-auth add" in n for n in got["notices"]),
                        got["notices"])
        self.assertTrue(got["watch"]["alive"])


class AdoptRootWaitingAlertTest(AdoptBase):
    """루트는 확인 창이 문턱을 넘어도 알릴 곳이 없다 — 살핌 프로세스는 로그에만 적고 아무에게도 보내지 않는다."""

    def test_box_alert_stays_quiet(self):
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = "0.3"
        self.env["AGENTS_AGENT_WAITING_ALERT_SECONDS"] = "1"
        self.hand_session("boss")  # 떠 있는 손 세션 boss — 루트는 그쪽에도 보내지 않는다
        home = self.make_home(os.path.join(self.top, "hand-home"))
        self.hand(home=home)
        got = json.loads(self.adopt("--root", home=home).stdout)
        self.assertTrue(got["watch"]["alive"])
        self.set_lines("since", str(int((time.time() - 20 * 60) * 1000)))
        self.set_lines("waiting_for", "input needed")
        self.set_status("waiting")
        log = os.path.join(home, "watch.log")
        self.assertTrue(wait_for(lambda: os.path.exists(log) and "부모 기록이 없어" in open(log).read(), 15))
        self.assertEqual([r for r in self.inbox_rows() if "확인 창" in r["message"]["content"]], [])


class AdoptSettingsTest(AdoptBase):
    """세팅 파일이 없으면 adopt 가 빈 뼈대(칸 자리만 — 값 없음, 0600, git 무시)를 그 찾는 자리에 만든다. 있으면 adopt 가 쓰는 것은
    등록 칸 agents.agent.adopted 하나뿐이다."""

    SKELETON = {"place": {"machines": {}, "project": {"repo": None, "origin": None, "hub": None, "base": None}},
                "agents": {"agent-auth": {"tokens": {}}, "agent-home": {"git": {"name": None, "email": None}, "env": {}},
                           "agent": {}}}

    def no_settings(self):
        """세팅 파일이 없는 프로젝트 — 환경 변수 없이 cwd(본 저장소)로 찾는 실제 꼴."""
        os.unlink(self.child_settings)
        self.env.pop("STUDIO_SETTINGS")
        self.caller = self.root
        return self.child_settings

    def test_missing_settings_get_a_skeleton_and_say_what_to_fill(self):
        path = self.no_settings()
        self.make_home()
        self.hand()
        done = self.adopt("--root")
        self.assertEqual(done.returncode, 2)
        for word in ("뼈대", path, "place.machines", "place.project", "agents.agent-home.git"):
            self.assertIn(word, done.stderr)
        with open(path) as f:
            self.assertEqual(json.load(f), self.SKELETON)
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        self.assertEqual(self.git(self.root, "check-ignore", "-q", ".claude/studio.local.json")[0], 0)
        with open(os.path.join(self.root, ".git", "info", "exclude")) as f:
            self.assertIn("/.claude/studio.local.json", f.read().splitlines())
        self.assertFalse(os.path.exists(os.path.join(self.hand_home, "settings.json")))  # 들이지 않았다 — 홈도 그대로
        # 뼈대는 검사에서 죽지 않는다 — 채울 것을 알린다(0 또는 1)
        for package in ("agent_auth", "agent_home", "agent"):
            entry = os.path.join(os.path.dirname(os.path.dirname(ENTRY)), package, "main.py")
            checked = subprocess.run([sys.executable, entry, "config", "check"], env=self.env, cwd=self.root,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
            self.assertIn(checked.returncode, (0, 1), (package, checked.stderr))
        # 다시 불러도 같은 결과 — 뼈대는 그대로, 같은 안내
        with open(path) as f:
            before = f.read()
        again = self.adopt("--root")
        self.assertEqual(again.returncode, 2)
        self.assertIn("place.machines", again.stderr)
        with open(path) as f:
            self.assertEqual(f.read(), before)
        # 사용자가 값을 채우면(토큰은 비운 채) 들인다
        value = json.loads(before)
        value["place"] = {"machines": self.parts["machines"], "project": self.parts["project"]}
        value["agents"]["agent-home"]["git"] = self.parts["git"]
        with open(path, "w") as f:
            json.dump(value, f)
        done = self.adopt("--root")
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        self.assertIsNone(got["parent"])
        self.assertTrue(any("agent-auth add" in n for n in got["notices"]), got["notices"])
        with open(path) as f:
            self.assertIn(NAME, json.load(f)["agents"]["agent"]["adopted"])

    def test_existing_settings_change_only_the_entry(self):
        with open(self.files["settings"]) as f:
            before = json.load(f)
        self.make_home()
        self.hand()
        self.assertEqual(self.adopt("--root").returncode, 0)
        after = self.settings_file()
        self.assertIn(NAME, after["agents"]["agent"].pop("adopted"))
        self.assertEqual(after, before)
        self.assertEqual(os.stat(self.files["settings"]).st_mode & 0o777, 0o600)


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
