"""들이기(adopt) — 손으로 띄운 세션을 그 자리 그대로 에이전트로 들인다(기본 홈·이름 붙은 자리·--root·세팅·플러그인 채우기).

손으로 띄운 세션의 꼴: 세팅 project 의 저장소가 아닌 **다른 저장소**의 본 체크아웃(작업 경로)에서, 그 안(또는 다른 자리)의 홈으로,
이미 대화가 있는 세션 하나. 가짜 claude 를 그 홈·그 자리에서 띄워 흉내 낸다(띄움 스크립트·탭·토큰 기록이 없다).

시험 자리·가짜 도구는 agent_base.py(Base·FarBase), 어느 소스가 바뀌면 이 묶음을 도는지는 groups.json.
"""
import json
import os
import subprocess
import sys
import time
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from agent_base import ENTRY, wait_for  # noqa: E402
from adopt_base import ASK, AdoptBase, NAME  # noqa: E402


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
        """들인 기록도 홈도 없는 이름은 멈춘다(플러그인이 만든 에이전트의 홈은 받는다 — test_kit.py 의 GrownKitTest)."""
        done = self.agent("fill", "nobody")
        self.assertEqual(done.returncode, 2)
        self.assertIn("홈이 없다", done.stderr)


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
