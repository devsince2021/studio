"""다른 기기(--machine, 가짜 ssh) — 띄우기·내리기·fetch·물려주기, 그 기기의 옛 탭·살핌·알림.

시험 자리·가짜 도구는 agent_base.py(Base·FarBase), 어느 소스가 바뀌면 이 묶음을 도는지는 groups.json.
"""
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from agent_base import FAKE_SSH_JOIN, FarBase, ORCA_TTY, PLUGIN_DIR, WATCHER, box, open_tty, presets_with, wait_for  # noqa: E402
import test_watch  # noqa: E402


class FarTest(FarBase):
    """다른 기기(--machine): 부른 쪽 cwd 는 그 기기에 없으므로 그 기기의 본 저장소 자리부터 본다(가짜 ssh)."""

    def test_far_new_child_gets_the_settings_and_the_marketplace_once(self):
        self.set_lines("visible", self.far_root)
        got = self.ok("start", "a1", "--branch", "feat/a1", "--machine", "far", "--prompt", "준비")
        self.assertEqual((got["settings"], got["studio"]), ("handed", "handed"))
        self.assertEqual(got["made"], ["workspace", "settings", "home", "studio"])
        self.assertIn("세팅 파일을 자식 자리에 물려주었다(처음 한 번 — 그 뒤는 그 자리에서 따로 관리한다)", got["notices"])
        self.assertIn("모음을 자식 자리에 물려주었다(%s)" % self.far_kit, got["notices"])
        with open(self.files["settings"], "rb") as f, open(self.far_settings, "rb") as g:
            self.assertEqual(g.read(), f.read())  # 통째로
        self.assertEqual(os.stat(self.far_settings).st_mode & 0o777, 0o600)
        self.assertEqual(os.stat(os.path.dirname(self.far_settings)).st_mode & 0o777, 0o700)
        self.assertNotIn("FAKEONE", json.dumps(got))
        self.assertTrue(os.path.isfile(os.path.join(self.far_kit, ".claude-plugin", "marketplace.json")))
        self.assertFalse(os.path.exists(os.path.join(self.far_kit, ".git")))
        lines = self.plugin_lines()
        self.assertIn("plugin marketplace add " + self.far_kit, lines)
        self.assertEqual([l.split()[-1] for l in lines if l.startswith("plugin install")], ["place@studio", "agents@studio"])
        # 그 뒤 자식은 독립 — 다시 띄울 때는 물려주지 않는다(부모 세팅이 바뀌어도 자식 자리는 그대로)
        self.ok("stop", "a1", "--machine", "far", "--force")
        with open(self.far_settings, "w") as f:
            f.write("child's own\n")
        again = self.ok("start", "a1", "--machine", "far")
        self.assertEqual((again["settings"], again["studio"]), (None, None))
        self.assertEqual([n for n in again["notices"] if "살핌 프로세스" not in n], [])
        with open(self.far_settings) as f:
            self.assertEqual(f.read(), "child's own\n")
        self.ok("stop", "a1", "--machine", "far", "--force")

    def test_far_agent_without_the_code_in_its_kit_says_so(self):
        """다른 기기의 에이전트에는 그 기기의 모음 코드로 살핌 프로세스를 띄운다 — 그 모음에 코드가 없으면(이 시험의 작은 가짜 모음)
        못 붙이고 start·state·info 가 알린다(명령은 그대로 성공)."""
        self.set_lines("visible", self.far_root)
        got = self.ok("start", "a1", "--branch", "feat/a1", "--machine", "far", "--prompt", "준비")
        far = "살핌 프로세스를 붙이지 못했다"
        self.assertEqual(got["watch"], {"pid": None, "alive": False, "every": None})
        self.assertTrue(any(n.startswith(far) for n in got["notices"]), got["notices"])
        for command in ("state", "info"):
            seen = self.ok(command, "a1", "--machine", "far")
            self.assertEqual(seen["watch"], {"pid": None, "alive": False, "every": None})
            self.assertTrue(any(n.startswith(far) for n in seen["notices"]), seen)
        self.ok("stop", "a1", "--machine", "far", "--force")

    def test_far_agent_is_not_filled_nor_told_missing(self):
        """fill·빠짐 알림은 이 기기의 홈만(--studio-local 은 이 기기의 모음으로 견준다) — 다른 기기의 에이전트는 건드리지 않는다."""
        self.set_lines("visible", self.far_root)
        self.ok("start", "a1", "--branch", "feat/a1", "--machine", "far", "--prompt", "준비")
        self.ok("stop", "a1", "--machine", "far", "--force")
        before = self.plugin_lines()
        done = self.agent("fill", "a1")
        self.assertEqual(done.returncode, 2)
        self.assertEqual(self.plugin_lines(), before)
        seen = self.ok("state", "a1", "--machine", "far")
        self.assertEqual([n for n in seen["notices"] if "agent fill" in n], [])

    def test_far_present_things_are_left_alone(self):
        os.makedirs(os.path.dirname(self.far_settings))
        with open(self.far_settings, "w") as f:
            f.write("mine\n")
        shutil.copytree(os.path.join(self.kit, ".claude-plugin"), os.path.join(self.far_kit, ".claude-plugin"))
        self.set_lines("visible", self.far_root)
        got = self.ok("start", "a1", "--branch", "feat/a1", "--machine", "far", "--prompt", "준비")
        self.assertEqual((got["settings"], got["studio"], got["made"]), ("present", "present", ["workspace", "home"]))
        self.assertEqual([n for n in got["notices"] if "살핌 프로세스" not in n], ["있던 모음으로 깔았다(%s)" % self.far_kit])
        with open(self.far_settings) as f:
            self.assertEqual(f.read(), "mine\n")
        self.ok("stop", "a1", "--machine", "far", "--force")

    def test_far_failed_start_takes_back_only_what_it_handed(self):
        tokens = json.loads(json.dumps(self.parts["tokens"]))
        for entry in tokens.values():
            entry["policy"]["enabled"] = False
        self.write("tokens", tokens)
        self.set_lines("visible", self.far_root)
        done = self.agent("start", "a1", "--branch", "feat/a1", "--machine", "far")
        self.assertEqual(done.returncode, 2)
        self.assertIn("물려준 모음", done.stderr)
        self.assertIn("물려준 세팅 파일", done.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.far_root, ".claude")))
        self.assertFalse(os.path.exists(self.far_kit))
        self.assertFalse(os.path.exists(self.far_folder))

    def place_open(self, *args):
        entry = os.path.join(os.path.dirname(PLUGIN_DIR), "place", "src", "scripts", "workspace", "main.py")
        done = subprocess.run([sys.executable, entry, "open"] + list(args), env=self.env, cwd=self.caller,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_fetch_takes_the_far_childs_branch(self):
        self.place_open("a1", "--branch", "feat/a1", "--machine", "far")
        self.git(self.far_folder, "commit", "-q", "--allow-empty", "-m", "child work")
        tip = self.git(self.far_folder, "rev-parse", "HEAD")[1]
        got = self.ok("fetch", "a1", "--machine", "far")
        self.assertEqual(got, {"name": "a1", "machine": "far", "folder": self.far_folder, "branch": "feat/a1",
                               "as": "feat/a1", "sha": tip, "fetched": True, "moved": "new", "root": self.root})
        self.assertEqual(self.git(self.root, "rev-parse", "feat/a1")[1], tip)
        named = self.ok("fetch", "a1", "--machine", "far", "--as", "take/a1")
        self.assertEqual((named["as"], named["moved"], named["fetched"]), ("take/a1", "new", False))
        # 부모 자리의 같은 이름 가지가 갈라졌으면 덮어쓰지 않고 멈춘다
        self.git(self.root, "checkout", "-q", "feat/a1")
        self.git(self.root, "commit", "-q", "--allow-empty", "-m", "parent only")
        mine = self.git(self.root, "rev-parse", "HEAD")[1]
        self.git(self.root, "checkout", "-q", "main")
        self.git(self.far_folder, "commit", "-q", "--allow-empty", "-m", "child more")
        done = self.agent("fetch", "a1", "--machine", "far")
        self.assertEqual(done.returncode, 2)
        self.assertIn("--as", done.stderr)
        self.assertIn("갈라졌다", done.stderr)
        self.assertEqual(self.git(self.root, "rev-parse", "feat/a1")[1], mine)
        done = self.agent("fetch", "a1", "--machine", "far", "--branch", "nope")
        self.assertEqual(done.returncode, 2)
        self.assertIn("가지가 없다", done.stderr)

    def test_fetch_on_the_same_place_tells_the_tip(self):
        self.caller = self.top
        self.place_open("a1", "--branch", "feat/a1")
        folder = os.path.join(self.projects, "repo-a1")
        self.git(folder, "commit", "-q", "--allow-empty", "-m", "here work")
        tip = self.git(folder, "rev-parse", "HEAD")[1]
        got = self.ok("fetch", "a1")
        self.assertEqual((got["machine"], got["sha"], got["fetched"], got["moved"]), ("me", tip, False, "same"))
        self.assertEqual(self.agent("fetch", "nobody").returncode, 2)

    def test_far_skips_the_caller_and_stops_without_its_root(self):
        self.set_lines("visible", self.lead)  # 부른 자리는 보이지만 다른 기기의 것이 아니다
        done = self.agent("start", "a1", "--branch", "feat/a1", "--machine", "far")
        self.assertEqual(done.returncode, 2)
        self.assertIn("탭을 걸 Orca 워크트리가 없다", done.stderr)
        self.assertNotIn(self.lead, done.stderr)
        self.assertFalse(os.path.exists(self.far_folder))
        self.assertEqual(self.creates(), [])

    def test_far_child_gets_the_reach_command_of_its_own_machine(self):
        """agent start 는 리드 세션 환경에 STUDIO_REACH(그 기기의 모음 폴더에 든 agent 입구의 reach 명령 줄)를 넣는다."""
        self.set_lines("visible", self.far_root)
        self.ok("start", "a1", "--branch", "feat/a1", "--machine", "far", "--prompt", "준비")
        want = "python3 %s reach" % shlex.quote(os.path.join(self.far_kit, "plugins", "agents", "src", "scripts", "agent",
                                                              "main.py"))
        self.assertEqual(self.runs()[-1]["reach"], want)
        self.ok("stop", "a1", "--machine", "far", "--force")

    def test_far_repo_missing_from_orca_is_registered_before_the_tab(self):
        """그 기기의 Orca 에 본 저장소가 등록돼 있지 않으면 닻을 고르기 전에 등록한다(바깥 작업 경로 숨김) — 결과 notices 에 한 줄."""
        self.set_lines("visible")
        self.set_lines("repos")  # 그 기기의 Orca 에 등록된 저장소가 없다
        got = self.ok("start", "a1", "--branch", "feat/a1", "--machine", "far", "--prompt", "준비")
        self.assertIn("Orca에 저장소를 등록했다(%s, 바깥 작업 경로 숨김)" % self.far_root, got["notices"])
        self.assertEqual(got["anchor"], self.far_root)
        repo = [c for c in self.orca() if c[:1] == ["repo"]]
        self.assertEqual([c[:2] for c in repo][:3], [["repo", "show"], ["repo", "add"], ["repo", "set"]])
        self.assertEqual([c[2:4] for c in repo if c[:2] == ["repo", "add"]], [["--path", self.far_root]])  # 한 번만
        self.ok("stop", "a1", "--machine", "far", "--force")

    def test_far_tab_under_its_root(self):
        self.set_lines("visible", self.lead, self.far_root)
        got = self.ok("start", "a1", "--branch", "feat/a1", "--machine", "far")
        self.assertEqual((got["machine"], got["anchor"], got["state"]), ("far", self.far_root, "idle"))
        self.assertEqual(self.creates()[0][2:4], ["--worktree", "path:" + self.far_root])
        self.assertEqual(self.runs()[0]["cwd"], self.far_folder)
        self.ok("stop", "a1", "--machine", "far", "--force")


class FarOldTabTest(FarBase):
    """다른 기기(가짜 ssh)의 에이전트도 같은 길 — 셸만 남았는지는 그 기기에서(실행 앞머리 너머) 본다."""

    def test_far_start_closes_the_old_tab_when_only_a_shell_is_left(self):
        self.set_lines("visible", self.far_root)
        presets_with(self, tty=ORCA_TTY)
        _, shell, tty = open_tty(self, ["/bin/sh"], dict(self.env, PS1="$ "))
        sid = self.ok("start", "a1", "--branch", "feat/a1", "--machine", "far", "--prompt", "준비")["session_id"]
        old = self.ok("info", "a1", "--machine", "far")["handle"]
        home = os.path.join(self.far_folder, ".agents", "home", "claude")
        for name in os.listdir(os.path.join(home, "sessions")):
            if re.match(r"^[0-9]+\.json$", name):
                with open(os.path.join(home, "sessions", name)) as f:
                    os.kill(json.load(f)["pid"], 15)
        self.assertTrue(wait_for(lambda: self.ok("state", "a1", "--machine", "far")["state"] == "absent"))
        with open(os.path.join(home, "worker-thread", sid, "pid")) as f:
            launcher = int(f.read().strip())
        os.kill(launcher, 15)
        self.assertTrue(wait_for(lambda: subprocess.run(["kill", "-0", str(launcher)],
                                                        stderr=subprocess.DEVNULL).returncode != 0))
        self.set_lines("tty." + old, tty)
        self.set_lines("pty." + old, str(shell))  # 탭의 프로세스는 남은 셸 — 살아 있어 탭까지 닫힌다
        got = self.ok("start", "a1", "--machine", "far")
        self.assertEqual((got["session_id"], got["tab"]), (sid, "new"))
        self.assertTrue(got["old_tab"]["closed"])
        self.assertEqual([c[3] for c in self.closes()], [old])
        self.ok("stop", "a1", "--machine", "far", "--force")


class FarWatchTest(FarBase):
    """다른 기기의 에이전트의 살핌 프로세스 — 그 기기에서(실행 앞머리 너머) 그 기기의 모음 코드로 떼어 띄우고, state·info 의 watch 칸이
    그 기기 것을 보이고, stop·remove 가 그 기기에서 내린다. 그 기기의 모음은 진짜 코드(이 저장소의 플러그인을 가리키는 링크)."""

    def setUp(self):
        super().setUp()
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = "0.4"
        os.makedirs(os.path.join(self.far_kit, ".claude-plugin"))
        shutil.copy(os.path.join(self.kit, ".claude-plugin", "marketplace.json"),
                    os.path.join(self.far_kit, ".claude-plugin", "marketplace.json"))
        os.makedirs(os.path.join(self.far_kit, "plugins"))
        os.symlink(PLUGIN_DIR, os.path.join(self.far_kit, "plugins", "agents"))
        os.symlink(os.path.join(os.path.dirname(PLUGIN_DIR), "place"), os.path.join(self.far_kit, "plugins", "place"))
        self.set_lines("visible", self.far_root)
        self.far_home = os.path.join(self.far_folder, ".agents", "home", "claude")

    def command_of(self, pid):
        done = subprocess.run(["ps", "-ww", "-o", "command=", "-p", str(pid)], stdout=subprocess.PIPE, universal_newlines=True)
        return done.stdout.strip() if done.returncode == 0 else ""

    def test_watcher_lives_on_the_far_machine_from_its_kit_and_stop_takes_it_down_there(self):
        got = self.ok("start", "a1", "--branch", "feat/a1", "--machine", "far", "--prompt", "준비")
        pid = got["watch"]["pid"]
        self.assertTrue(got["watch"]["alive"], got["notices"])
        self.assertIn(os.path.join(self.far_kit, "plugins", "agents", "src", "scripts", WATCHER),
                      self.command_of(pid))  # 그 기기의 모음 코드로 돈다
        with open(os.path.join(self.far_home, "records", "watch.json")) as f:
            self.assertEqual(json.load(f)["pid"], pid)
        for command in ("state", "info"):
            seen = self.ok(command, "a1", "--machine", "far")
            self.assertEqual((seen["watch"]["pid"], seen["watch"]["alive"]), (pid, True))
        time.sleep(1.5)  # 몇 간격 돌아도 끝나지 않는다
        self.assertIn(WATCHER, self.command_of(pid))
        self.assertIn("살핌 시작", open(os.path.join(self.far_home, "watch.log")).read())
        self.ok("stop", "a1", "--machine", "far", "--force")
        self.assertTrue(wait_for(lambda: WATCHER not in self.command_of(pid), 10))
        self.assertFalse(os.path.exists(os.path.join(self.far_home, "records", "watch.json")))


    def test_watcher_on_the_far_machine_runs_with_the_python_in_its_bin(self):
        shim = os.path.join(self.top, "farbin")
        os.makedirs(shim)
        seen = os.path.join(self.top, "farbin.seen")
        with open(os.path.join(shim, "python3"), "w") as f:
            f.write('#!/bin/sh\necho "$*" >> %s\nexec %s "$@"\n' % (shlex.quote(seen), shlex.quote(sys.executable)))
        os.chmod(os.path.join(shim, "python3"), 0o755)
        with open(os.path.join(self.bin, "ssh"), "w") as f:
            f.write(FAKE_SSH_JOIN)
        machines = dict(self.parts["machines"])
        machines["far"] = dict(machines["far"], bin=[shim])
        self.write("machines", machines)
        got = self.ok("start", "a1", "--branch", "feat/a1", "--machine", "far", "--prompt", "준비")
        self.assertTrue(got["watch"]["alive"], got["notices"])
        with open(seen) as f:
            self.assertIn(WATCHER + " spawn", f.read())  # 그 기기의 bin 에 든 python3 로 떼어 띄웠다
        self.ok("stop", "a1", "--machine", "far", "--force")


class FarWaitingAlertTest(FarBase):
    """다른 기기의 에이전트 — 그 기기에서 도는 살핌 프로세스가 같은 코드로 확인 창을 재고 부모에게 알린다(그 기기의 세팅으로 —
    시험에서는 가짜 ssh 가 이 기기 환경을 물려 같은 세팅 파일을 읽는다)."""

    route = test_watch.WaitingAlertTest.route
    told = test_watch.WaitingAlertTest.told
    box = test_watch.WaitingAlertTest.box
    said = test_watch.WaitingAlertTest.said
    calls = test_watch.WaitingAlertTest.calls

    def setUp(self):
        super().setUp()
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = "0.3"
        self.env["AGENTS_AGENT_WAITING_ALERT_SECONDS"] = "1"
        os.makedirs(os.path.join(self.far_kit, ".claude-plugin"))  # 그 기기의 모음 — 진짜 코드(FarWatchTest 와 같은 꼴)
        shutil.copy(os.path.join(self.kit, ".claude-plugin", "marketplace.json"),
                    os.path.join(self.far_kit, ".claude-plugin", "marketplace.json"))
        os.makedirs(os.path.join(self.far_kit, "plugins"))
        os.symlink(PLUGIN_DIR, os.path.join(self.far_kit, "plugins", "agents"))
        os.symlink(os.path.join(os.path.dirname(PLUGIN_DIR), "place"), os.path.join(self.far_kit, "plugins", "place"))
        self.set_lines("visible", self.far_root)
        self.far_home = os.path.join(self.far_folder, ".agents", "home", "claude")

    def test_far_watcher_tells_the_parent_too(self):
        self.route()
        got = self.ok("start", "a1", "--branch", "feat/a1", "--machine", "far", "--prompt", "준비")
        self.assertTrue(got["watch"]["alive"], got["notices"])
        self.calls(got["session_id"], "AskUserQuestion", home=self.far_home)
        self.box(20, "input needed")
        self.assertTrue(wait_for(lambda: self.told(), 10))
        self.assertEqual(self.told()[0],
                         "[agent → boss] a1 이 확인 창에서 20분째 기다린다(질문 창(AskUserQuestion) · 기기 far)")
        seen = self.ok("state", "a1", "--machine", "far")
        self.assertEqual((seen["state"], seen["waiting"]["minutes"], seen["waiting"]["told"]["count"] >= 1),
                         ("waiting", 20, True))
        self.ok("stop", "a1", "--machine", "far", "--force")
