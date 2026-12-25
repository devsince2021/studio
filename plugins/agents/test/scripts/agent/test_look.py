"""살핌을 scheduler(돌리는 틀)와 agent look(한 번 보기)으로 나눈 뒤의 시험.

- `agent look` 한 번의 결과 — 지금까지 살핌 프로세스 몸통(_look)의 갈래마다. 볼 때마다 새 프로세스이므로 이어 갈 것(잇따라 내려가 본
  횟수·마지막 본 세션·같은 글 거름)은 agent-home `watch note-get·note-put`(적은 pid 의 메모)으로 잇는다 — 프로세스를 새로 띄워도
  이어지는지 본다.
- 옛 살핌 프로세스와 섞이는 기간: 판이 바뀌어도 이미 떠 있는 옛 살핌 프로세스는 옛 코드로 돈다 — 같은 에이전트에 둘이 겹쳐도
  살핌 기록(pid)으로 하나만 남는다. 옛 살핌은 가짜(OLD_WATCHER — 옛 몸통이 기록과 주고받던 것만 흉내: 자기를 적고, 잠깐 뒤
  다시 읽고, 간격마다 기록이 제 것인지 본다, SIGTERM 이면 제 기록을 지운다)로 흉내 낸다. 배포 자리에서 그 스크립트 파일이
  없어져도(옛 경로 다리를 걷은 뒤) 메모리의 코드로 돌고 stop 이 내린다.
- 옛 경로 agent/libs/watch.py(다리)는 걷었다(decisions "옛 살핌 경로와 그 다리를 걷었다") — 새로 띄우는 살핌은 늘 scheduler 이고, scheduler 가 없는
  옛 모음의 기기에는 붙이지 않고 reach 로 모음을 맞추라고 알린다.
- 뜻밖에 내려간 Claude: 두 번 잇따라 내려가 있으면 같은 대화를 이어 띄운다 — 곧 또 내려가면 알리고 끝, 일부러 내린 것은 그대로.
- 낡은 표지 이어받기: 띄우는 중·내리는 중 표지를 건 프로세스가 죽었거나 표지가 상한보다 오래면 살핌이 거두고 이어받는다.
기다림은 조건으로(wait_for) — 잠깐 자고 세지 않는다(상한을 넘기는 시험만 그 상한만큼 잔다).
"""
import datetime
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from agent_base import (  # noqa: E402
    ENTRY, PLUGIN_DIR, Base, FarBase, open_tty, presets_with, rejected, tty_args, usage, wait_for)

SCHEDULER = os.path.join("scheduler", "main.py")  # 살핌 프로세스의 명령 줄에 드는 자리
BRIDGE = os.path.join(PLUGIN_DIR, "src", "scripts", "agent", "libs", "watch.py")  # 걷은 옛 경로 다리 — 없어야 한다
FLOW = os.path.join(PLUGIN_DIR, "src", "scripts", "agent", "libs", "flow.py")
AGENT_HOME = os.path.join(PLUGIN_DIR, "src", "scripts", "agent_home", "main.py")
LOCAL = json.dumps(["sh", "-c"])
DOWN = "Claude 가 내려가 있다(stop 을 거치지 않음)"
NOT_MINE = "살핌 기록이 이 프로세스의 것이 아니다(내렸거나 다른 살핌 프로세스)"
TAKEN = "낡은 표지를 거두고 이어받았다("  # 거두고 다시 띄웠을 때
DUE_OFF = "기다림 꼴 명령이 세팅(agents.agent.due.command)에 없어 기다림 기한 검사를 건너뛴다"  # libs/due.py OFF
TAKEN_OFF = "낡은 표지를 거두었다("  # 거두기만(뒤 일이 내리려던 것)
REVIVED = "내려가 있던 Claude 를 다시 띄웠다 — 이어 띄움("  # 뜻밖에 내려간 것을 살핌이 다시 띄웠을 때
REVIVE_FAILED = "내려가 있는 Claude 를 다시 띄우지 못했다 — "
REVIVE_HELD = "다시 띄운 Claude 가 또 내려갔다 — 자동으로 띄우지 않았다, 손으로 본다"
LEFT = "Claude 가 세션 안에서 끝났다(종료 코드 0, 탭은 그대로) — 다시 띄우지 않는다"
# 옛 살핌 프로세스 흉내: old_watch.py <agent-home 입구> <작업 경로> <간격> <로그> — 옛 몸통(flow.watch)이 살핌 기록과 주고받던 것만.
# 기록·로그는 진짜 agent-home 입구로(새 판의 입구를 옛 프로세스가 부르는 꼴).
OLD_WATCHER = r'''import json, os, signal, subprocess, sys, time
entry, folder, every, log = sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4]
me, ended = os.getpid(), []
signal.signal(signal.SIGTERM, lambda *_: ended.append(True))
def home(*args):
    done = subprocess.run([sys.executable, entry, "watch"] + list(args) + ["--folder", folder, "--exec-prefix", '["sh","-c"]'],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    return json.loads(done.stdout) if done.returncode == 0 else {}
def say(text):
    with open(log, "a") as f:
        f.write("old %s\n" % text)
home("put", "--pid", str(me), "--every", repr(every))
time.sleep(0.1)
if home("get").get("pid") != me:
    say("다른 살핌 프로세스가 있어 끝")
    sys.exit(0)
say("살핌 시작")
why = None
while why is None:
    end = time.time() + every
    while not ended and time.time() < end:
        time.sleep(0.05)
    if ended:
        why = "SIGTERM"
    elif home("get").get("pid") != me:
        why = "살핌 기록이 이 프로세스의 것이 아니다"
if why == "SIGTERM":
    home("remove", "--pid", str(me))
say("끝 — %s" % why)
'''


def _ps(pid):
    done = subprocess.run(["ps", "-ww", "-o", "command=", "-p", str(pid)], stdout=subprocess.PIPE, universal_newlines=True)
    return done.stdout.strip() if done.returncode == 0 else ""


class LookBase(Base):
    def setUp(self):
        super().setUp()
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = "60"  # start 가 띄운 살핌은 그동안 보지 않는다 — 이 시험이 손으로 본다

    def record(self):
        path = os.path.join(self.home, "records", "watch.json")
        if not os.path.exists(path):
            return None
        with open(path) as f:
            return json.load(f)

    def watcher(self):
        return (self.record() or {}).get("pid")

    def log(self):
        path = os.path.join(self.home, "watch.log")
        return open(path).read() if os.path.exists(path) else ""

    def holder(self):
        """살핌 프로세스 자리에 둘 살아 있는 프로세스(그 pid 로 look 을 부른다 — 기록은 산 pid 만 받는다)."""
        proc = subprocess.Popen(["sleep", "120"])
        self.addCleanup(lambda: proc.poll() is None and (proc.terminate(), proc.wait()))
        return proc.pid

    def take_over(self):
        """start 가 띄운 살핌 프로세스를 내리고 이 시험의 자리(holder)를 살핌으로 적는다 — 그 pid."""
        old = wait_for(self.watcher)
        os.kill(old, 15)
        self.assertTrue(wait_for(lambda: not _ps(old)))
        me = self.holder()
        got = self.look("--begin", "--every", "60", pid=me)
        self.assertEqual(got, {"end": None, "lines": ["살핌 시작(pid %d, 60초마다)" % me]})
        return me

    def look(self, *extra, pid=None, home=None):
        """한 번 보기의 답 — 기다림 꼴 칸이 없다는 한 줄(살핌마다 한 번, test_watch DueAlertTest 가 본다)은 빼고 본다."""
        got = self.ok("look", "a1", "--machine", "me", "--folder", self.folder, "--home", home or self.home,
                      "--pid=%d" % pid, *extra)
        if isinstance(got, dict) and isinstance(got.get("lines"), list):
            got["lines"] = [line for line in got["lines"] if line != DUE_OFF]
        return got

    def home_call(self, *args):
        done = subprocess.run([sys.executable, AGENT_HOME] + list(args) + ["--folder", self.folder, "--exec-prefix", LOCAL],
                              env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)


class LookTest(LookBase):
    def test_begin_writes_the_record_and_end_takes_it_off(self):
        self.started()
        me = self.take_over()
        self.assertEqual((self.record()["pid"], self.record()["every"]), (me, 60.0))
        self.assertEqual(self.ok("state", "a1")["watch"], {"pid": me, "alive": True, "every": 60.0})  # 겹쳐 띄우지 않는다
        got = self.look("--end=SIGTERM 을 받았다(stop·discard·remove)", pid=me)
        self.assertEqual(got, {"end": "SIGTERM 을 받았다(stop·discard·remove)",
                               "lines": ["끝 — SIGTERM 을 받았다(stop·discard·remove)"]})
        self.assertIsNone(self.record())

    def test_begin_that_cannot_start_says_why(self):
        self.started()
        # 홈이 없어 기록을 적지 못하는 꼴. 떠 있는 가짜 claude·띄움 스크립트가 그 사이 홈에 다시 쓰면 rmtree 가 넘어지거나
        # 지운 뒤 폴더가 되살아난다(machine-b·machine-c 실측) — 먼저 내리고, 그래도 남으면 몇 번 다시 지운다.
        self.ok("stop", "a1", "--force")
        for _ in range(20):
            shutil.rmtree(self.folder, ignore_errors=True)
            if not os.path.exists(self.folder):
                break
            time.sleep(0.05)
        self.assertFalse(os.path.exists(self.folder))
        got = self.look("--begin", "--every", "60", pid=self.holder())
        self.assertTrue(got["end"].startswith("시작하지 못했다 — "), got)
        self.assertEqual(got["lines"], ["끝 — " + got["end"]])

    def test_a_quiet_look_keeps_going_and_says_nothing(self):
        self.started()
        me = self.take_over()
        for _ in range(2):
            self.assertEqual(self.look(pid=me), {"end": None, "lines": []})

    def test_a_look_by_another_pid_ends(self):
        self.started()
        self.take_over()
        self.assertEqual(self.look(pid=self.holder()), {"end": NOT_MINE, "lines": []})

    def test_gone_home_and_folder_end_it(self):
        self.started()
        me = self.take_over()
        self.assertEqual(self.look(pid=me, home=os.path.join(self.top, "nowhere"))["end"], "홈이 없어졌다")
        self.ok("stop", "a1", "--force")
        shutil.rmtree(self.folder)
        self.assertEqual(self.look(pid=me, home=self.top)["end"], "작업 경로가 없어졌다")  # 건넨 홈 자리는 있는 꼴

    def test_down_count_is_for_its_own_pid_only(self):
        """메모는 적은 pid 로만 읽힌다 — 새로 뜬 살핌은 처음부터 센다."""
        self.started()
        me = self.take_over()
        self.end_claude()
        self.assertEqual(self.look(pid=me), {"end": None, "lines": []})
        other = self.holder()
        self.home_call("watch", "put", "--pid", str(other), "--every", "60")  # 다른 살핌 프로세스가 갈아 적은 꼴
        self.assertEqual(self.look(pid=other), {"end": None, "lines": []})
        self.assertTrue(self.look(pid=other)["lines"][0].startswith(REVIVED))

    def test_relaunching_does_not_count_as_down_and_starts_the_count_over(self):
        sid = self.started()["session_id"]
        me = self.take_over()
        self.end_claude()
        self.assertIsNone(self.look(pid=me)["end"])  # 한 번
        self.home_call("state", "put", "--id", sid, "--state", "starting", "--pid", str(self.holder()))
        for _ in range(2):  # restart·rotate 가 다시 띄우는 중(starting 표시가 살아 있음) — 세지 않고 0 으로
            self.assertEqual(self.look(pid=me), {"end": None, "lines": []})
        self.home_call("state", "remove", "--id", sid)
        self.assertEqual(self.look(pid=me), {"end": None, "lines": []})  # 다시 한 번부터
        self.assertTrue(self.look(pid=me)["lines"][0].startswith(REVIVED))

    def test_the_same_failure_is_logged_once_across_processes_until_calm(self):
        self.started()
        me = self.take_over()
        with open(self.files["usage"], "w") as f:
            f.write("{깨짐")  # 사용률을 못 읽는 일시 오류 — rotate 가 멈춘다
        first = self.look(pid=me)
        self.assertIsNone(first["end"])
        self.assertEqual(len(first["lines"]), 1)
        self.assertTrue(first["lines"][0].startswith("살피다 실패 — 다음 간격에 다시 본다: "), first)
        self.assertEqual(self.look(pid=me), {"end": None, "lines": []})  # 같은 글은 한 번만
        self.set_usage(t1=0.1, t2=0.1)
        self.assertEqual(self.look(pid=me), {"end": None, "lines": []})  # keep — 거름을 푼다
        with open(self.files["usage"], "w") as f:
            f.write("{깨짐")
        self.assertEqual(self.look(pid=me)["lines"], first["lines"])  # 다시 오면 다시 적는다

    def test_no_token_to_use_is_logged_once(self):
        self.started()
        me = self.take_over()
        self.write("usage", {"t1": usage(0.99), "t2": rejected()})
        first = self.look(pid=me)
        # 둘째 줄은 쓸 토큰 없음 알림(부모 boss 가 떠 있지 않아 "보내지 못했다") — 알림은 NoTokenAlertTest 가 본다
        self.assertEqual(len(first["lines"]), 2, first)
        self.assertTrue(first["lines"][0].startswith("쓸 토큰 없음 — 그대로 둔다(토큰 t1, "), first)
        self.assertTrue(first["lines"][1].startswith("쓸 토큰 없음 — 부모 boss 에 보내지 못했다"), first)
        self.assertEqual(self.look(pid=me)["lines"], [])  # 같은 글은 한 번(로그 줄·알림 줄 따로 거른다)

    def test_a_blocked_token_is_moved_and_said(self):
        self.started()
        me = self.take_over()
        self.set_busy()
        self.write("usage", {"t1": rejected(), "t2": usage(0.1)})
        got = self.look(pid=me)
        self.assertIsNone(got["end"])
        self.assertEqual(len(got["lines"]), 1, got)
        self.assertTrue(got["lines"][0].startswith("토큰 t1 이 막혀 t2 로 바로 옮김 — "), got)
        self.assertEqual(self.ok("info", "a1")["token"], "t2")
        self.assertEqual(self.watcher(), me)  # 다시 띄워도 살핌 기록은 그대로

    def test_note_is_kept_in_the_home_records(self):
        self.started()
        me = self.take_over()
        self.end_claude()
        self.look(pid=me)
        got = self.home_call("watch", "note-get", "--pid", str(me))
        self.assertEqual((got["found"], got["note"]["down"]), (True, 1))


# 살핌 자리에 둘 대역 — SIGTERM 을 받으면(갈아 태우기) 끝나기 전에, 옛 살핌의 한 번 보기가 그 사이 기다림 스크립트를 건 꼴을 만든다:
# 그 세션에 stopping 표시(뒤 일 rotate, pid 는 건네받은 살아 있는 프로세스 — 첫 기다림 대역)를 적고 끝난다.
# stand_in.py <agent-home 입구> <작업 경로> <세션 id> <첫 기다림 pid>
STAND_IN = r"""import signal, subprocess, sys, time
entry, folder, sid, waiter = sys.argv[1:5]
local = '["sh","-c"]'
def term(*_):
    subprocess.run([sys.executable, entry, "state", "put", "--id", sid, "--state", "stopping", "--pid", waiter,
                    "--pid-exec-prefix", local, "--what", "rotate", "--folder", folder, "--exec-prefix", local],
                   stdout=subprocess.DEVNULL)
    sys.exit(0)
signal.signal(signal.SIGTERM, term)
while True:
    time.sleep(0.05)
"""

# 살핌 자리에 자기를 적고 그 아래에서 agent 명령을 부르는 대역 — 갈아 태우기(up.renew)가 부른 쪽의 부모(그 살핌)를 내리지 않는지.
# self_caller.py <agent-home 입구> <agent 입구> <작업 경로> <명령 낱말…> → {"pid", "code", "err", "term"}
SELF_CALLER = r"""import json, os, signal, subprocess, sys
home_entry, agent_entry, folder = sys.argv[1:4]
got = []
signal.signal(signal.SIGTERM, lambda *_: got.append("term"))
subprocess.run([sys.executable, home_entry, "watch", "put", "--pid", str(os.getpid()), "--every", "60", "--folder", folder,
                "--exec-prefix", '["sh","-c"]'], check=True, stdout=subprocess.DEVNULL)
done = subprocess.run([sys.executable, agent_entry] + sys.argv[4:], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                      universal_newlines=True)
print(json.dumps({"pid": os.getpid(), "code": done.returncode, "err": done.stderr, "term": got}))
"""


class TabsLeftTest(LookBase):
    """옛 탭이 남지 않게 — 탭 id 를 적고, 못 닫은 탭은 적어 두었다가 다음 살핌·다시 띄우기·내리기 때 다시 닫아 본다."""

    def shell(self):
        master, pid, tty = open_tty(self, ["/bin/sh"], dict(self.env, PS1="$ "))
        self.assertTrue(wait_for(lambda: tty_args(tty)))
        return master, pid, tty

    def tabs(self):
        with open(os.path.join(self.bin, "tabs")) as f:
            return f.read().splitlines()

    def revive(self, old, new, pid):
        """터미널 앱이 옛 탭을 새 셸·새 손잡이로 되살렸다 — 탭 id(tab-<옛 손잡이>)는 그대로."""
        self.set_lines("tabs", *[row.replace(old + "\t", new + "\t") for row in self.tabs()])
        self.set_lines("tabid." + new, "tab-" + old)
        self.set_lines("stale", old)
        self.set_lines("panes", "tab-%s:leaf\t%d" % (old, pid))

    def left(self):
        return [(t["handle"], t["tab_id"]) for t in self.home_call("tabs-left", "get")["tabs"]]

    def closed(self):
        return [c[3] for c in self.closes()]

    def kept(self, sid):
        return self.home_call("terminal", "get", "--id", sid)

    def test_start_closes_the_revived_tab(self):
        sid, old = self.crashed_launcher()
        self.assertEqual(self.kept(sid)["tab_id"], "tab-" + old)
        _, pid, _ = self.shell()
        self.revive(old, "term_again", pid)
        got = self.ok("start", "a1")
        self.assertTrue(got["old_tab"]["closed"], got)
        self.assertEqual(self.closed(), ["term_again"])
        self.assertEqual(self.left(), [])
        self.ok("stop", "a1", "--force")

    def busy_left(self):
        """되살아난 옛 탭에 도는 것이 있어 못 닫고 새 탭으로 떴다. (세션 id, 옛 손잡이, 그 탭의 pty)."""
        sid, old = self.crashed_launcher()
        master, pid, tty = self.shell()
        os.write(master, b"sleep 30\n")
        self.assertTrue(wait_for(lambda: any(a.startswith("sleep") for a in tty_args(tty))))
        self.revive(old, "term_again", pid)
        got = self.ok("start", "a1")
        self.assertEqual(got["old_tab"]["kept"], "busy")
        self.assertTrue(any("적어 두었다" in n for n in got["notices"]), got["notices"])
        self.assertEqual(self.left(), [("term_again", "tab-" + old)])
        return sid, old, master, tty

    def idle(self, master, tty):
        os.write(master, b"\x03")
        self.assertTrue(wait_for(lambda: not any(a.startswith("sleep") for a in tty_args(tty))))

    def test_a_tab_that_could_not_be_closed_is_closed_on_a_later_look(self):
        _, old, master, tty = self.busy_left()
        me = self.take_over()
        self.assertEqual(self.look(pid=me)["lines"], [])  # 아직 돈다 — 닫지 않고, 되풀이해 말하지도 않는다
        self.assertEqual((self.closed(), len(self.left())), ([], 1))
        self.idle(master, tty)
        self.assertEqual([l for l in self.look(pid=me)["lines"] if "term_again" in l], ["전에 못 닫은 탭을 닫았다: term_again"])
        self.assertEqual((self.closed(), self.left()), (["term_again"], []))
        self.ok("stop", "a1", "--force")

    def test_a_tab_that_could_not_be_closed_is_closed_on_the_next_restart(self):
        _, old, master, tty = self.busy_left()
        self.idle(master, tty)
        self.ok("restart", "a1", "--force")
        self.assertEqual((self.closed(), self.left()), (["term_again"], []))
        self.assertEqual(self.state(), "idle")
        self.ok("stop", "a1", "--force")

    def test_the_current_tab_is_never_closed_as_a_left_one(self):
        got = self.started()
        self.home_call("tabs-left", "add", "--terminal", "orca", "--handle", "term_other", "--tab-id", "tab-" + got["handle"])
        me = self.take_over()
        self.look(pid=me)
        self.assertEqual((self.closed(), self.left(), self.state()), ([], [], "idle"))
        self.ok("stop", "a1", "--force")

    def test_look_fills_the_tab_id_of_an_old_record(self):
        got = self.started()
        self.home_call("terminal", "put", "--id", got["session_id"], "--terminal", "orca", "--handle", got["handle"])
        me = self.take_over()
        self.look(pid=me)
        kept = self.kept(got["session_id"])
        self.assertEqual((kept["handle"], kept["tab_id"]), (got["handle"], "tab-" + got["handle"]))
        self.ok("stop", "a1", "--force")


class RenewRaceTest(LookBase):
    """손으로 부른 rotate·restart 는 살핌을 갈아 태운다(up.renew). 옛 살핌은 SIGTERM 을 받고도 하던 한 번 보기를 마친 뒤 끝나는데,
    그 보기가 기다림 스크립트를 걸었으면 갈아 태운 뒤의 판정은 그것을 봐야 한다 — 갈아 태우기 전에 읽은 상태로 판정하면 둘째
    기다림을 겹쳐 건다(인계 글·내리기·띄우기 두 번). 대역(STAND_IN)이 SIGTERM 을 받는 때에 표시를 건다."""

    def stand_in(self, sid):
        """start 가 띄운 살핌을 내리고 대역을 살핌으로 적는다 — (대역 pid, 첫 기다림 대역 pid)."""
        old = wait_for(self.watcher)
        os.kill(old, 15)
        self.assertTrue(wait_for(lambda: not _ps(old)))
        waiter = self.holder()
        script = os.path.join(self.top, "stand_in.py")
        with open(script, "w") as f:
            f.write(STAND_IN)
        proc = subprocess.Popen([sys.executable, script, AGENT_HOME, self.folder, sid, str(waiter)], env=self.env)
        self.addCleanup(lambda: proc.poll() is None and (proc.kill(), proc.wait()))
        threading.Thread(target=proc.wait, daemon=True).start()  # 끝나면 바로 거둔다 — 좀비로 남으면 살아 있는 것으로 보인다
        self.home_call("watch", "put", "--pid", str(proc.pid), "--every", "60")
        return proc, waiter

    def mark(self, sid):
        with open(os.path.join(self.home, "records", sid + ".json")) as f:
            return json.load(f).get("state") or {}

    def test_rotate_judges_with_the_state_read_after_renewing(self):
        sid = self.started()["session_id"]
        self.set_busy()
        self.set_usage(t1=0.99, t2=0.1)  # 막히지 않은 switch — 쉴 때 옮기는 기다림을 걸 자리
        watcher, waiter = self.stand_in(sid)
        done = self.agent("rotate", "a1")
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertIn("이미 내리는 중이다(기다림 pid %d" % waiter, done.stderr)
        self.assertIsNotNone(watcher.poll())  # 갈아 태우기는 했다(대역이 SIGTERM 을 받고 끝났다)
        self.assertEqual((self.mark(sid).get("state"), self.mark(sid).get("pid")), ("stopping", waiter))  # 겹쳐 걸지 않았다

    def test_restart_judges_with_the_state_read_after_renewing(self):
        sid = self.started()["session_id"]
        self.set_busy()
        watcher, waiter = self.stand_in(sid)
        done = self.agent("restart", "a1")
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertIn("이미 내리는 중이다(기다림 pid %d" % waiter, done.stderr)
        self.assertIsNotNone(watcher.poll())
        self.assertEqual((self.mark(sid).get("state"), self.mark(sid).get("pid")), ("stopping", waiter))

    def put_mark(self, sid, state, pid, what=None):
        args = ["state", "put", "--id", sid, "--state", state, "--pid", str(pid), "--pid-exec-prefix", LOCAL]
        self.home_call(*(args + (["--what", what] if what else [])))

    def test_restart_refused_while_starting_keeps_the_watcher(self):
        """거절될 restart 는 갈아 태우지 않는다: 기다림 스크립트가 내린 뒤 이어 띄우기 전(Claude absent +
        starting 표시)에 손 restart 가 오면, 전에는 살핌을 내리고 absent 라 다시 붙이지 않은 채 "띄우는 중"으로 거절했다."""
        sid = self.started()["session_id"]
        watcher = wait_for(self.watcher)
        self.end_claude()
        self.put_mark(sid, "starting", self.holder())
        done = self.agent("restart", "a1")
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertIn("띄우는 중이다", done.stderr)
        self.assertEqual(self.watcher(), watcher)  # 갈아 태우지 않았다 — 살핌이 그대로 살아 있다
        self.assertTrue(_ps(watcher))

    def test_restart_refused_by_a_wait_does_not_renew(self):
        sid = self.started()["session_id"]
        watcher = wait_for(self.watcher)
        self.set_busy()
        waiter = self.holder()
        self.put_mark(sid, "stopping", waiter, "rotate")
        done = self.agent("restart", "a1")
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertIn("이미 내리는 중이다(기다림 pid %d" % waiter, done.stderr)
        self.assertEqual(self.watcher(), watcher)
        self.assertTrue(_ps(watcher))

    def test_rotate_sees_a_wait_put_while_the_check_is_slow(self):
        """판정(agent-auth check — 토큰마다 요청)이 느린 사이 다른 쪽이 건 기다림도 본다: 판정 뒤에 다시 읽는다."""
        sid = self.started()["session_id"]
        first = wait_for(self.watcher)
        self.set_busy()
        slow = usage(0.99)
        slow["sleep"] = 5  # 가짜 재기가 그만큼 잔다
        self.write("usage", {"t1": slow, "t2": usage(0.1)})  # 막히지 않은 switch
        proc = subprocess.Popen([sys.executable, os.path.join(PLUGIN_DIR, "src", "scripts", "agent", "main.py"), "rotate",
                                 "a1"], env=self.env, cwd=self.caller, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                universal_newlines=True)
        self.addCleanup(lambda: proc.poll() is None and (proc.kill(), proc.wait()))
        self.assertTrue(wait_for(lambda: self.watcher() not in (None, first)))  # 갈아 태우기가 끝났다 — 이제 판정 중
        time.sleep(1.5)  # 갈아 태운 뒤 다시 읽기도 지나 check 가 자는 사이
        waiter = self.holder()
        self.put_mark(sid, "stopping", waiter, "rotate")  # 다른 rotate 가 건 기다림
        out, err = proc.communicate(timeout=60)
        self.assertEqual(proc.returncode, 2, out)
        self.assertIn("이미 내리는 중이다(기다림 pid %d" % waiter, err)
        self.assertEqual((self.mark(sid).get("state"), self.mark(sid).get("pid")), ("stopping", waiter))  # 겹쳐 걸지 않았다

    def late_stand_in(self, sid, late):
        """SIGTERM 을 받고도 late 초 뒤에야 기다림 표시를 걸고 끝나는 대역 — 옛 살핌이 CANCEL_WAIT 를 넘기는 꼴."""
        old = wait_for(self.watcher)
        os.kill(old, 15)
        self.assertTrue(wait_for(lambda: not _ps(old)))
        waiter = self.holder()
        script = os.path.join(self.top, "late_stand_in.py")
        with open(script, "w") as f:
            f.write(STAND_IN.replace("def term(*_):\n", "def term(*_):\n    time.sleep(%r)\n" % late))
        proc = subprocess.Popen([sys.executable, script, AGENT_HOME, self.folder, sid, str(waiter)], env=self.env)
        self.addCleanup(lambda: proc.poll() is None and (proc.kill(), proc.wait()))
        threading.Thread(target=proc.wait, daemon=True).start()
        self.home_call("watch", "put", "--pid", str(proc.pid), "--every", "60")
        return proc, waiter

    def test_rotate_and_restart_stop_when_the_old_watcher_outlives_cancel_wait(self):
        """옛 살핌이 CANCEL_WAIT 안에 안 끝나면 그 한 번 보기가 갈아 태운 뒤에 기다림을 걸 수 있다 — 다시 읽어도
        아직 없다. 갈아 태우기는 새 살핌을 붙이고 명령은 판정하지 않고 멈춘다(종료 2)."""
        self.env["AGENTS_AGENT_CANCEL_WAIT_SECONDS"] = "0.5"
        sid = self.started()["session_id"]
        self.set_busy()
        self.set_usage(t1=0.99, t2=0.1)  # 막히지 않은 switch
        for command in ("rotate", "restart"):
            watcher, waiter = self.late_stand_in(sid, 3)
            done = self.agent(command, "a1")
            self.assertEqual(done.returncode, 2, command + done.stdout)
            self.assertIn("옛 살핌 프로세스(pid %d)가 0.5초 안에 끝나지 않았다" % watcher.pid, done.stderr)
            self.assertTrue(wait_for(lambda: watcher.poll() is not None))
            self.assertEqual((self.mark(sid).get("state"), self.mark(sid).get("pid")), ("stopping", waiter))  # 늦은 기다림 하나
            new = self.watcher()
            self.assertTrue(new and new != watcher.pid and _ps(new), command)  # 새 살핌은 붙었다
            self.home_call("state", "remove", "--id", sid)

    def test_renew_does_not_take_down_the_watcher_that_called_it(self):
        """up.renew 의 자기 보호 — 그 살핌(이 명령의 부모 프로세스)이 부른 rotate 는 그 살핌을 내리지 않는다."""
        self.started()
        old = wait_for(self.watcher)
        os.kill(old, 15)
        self.assertTrue(wait_for(lambda: not _ps(old)))
        script = os.path.join(self.top, "self_caller.py")
        with open(script, "w") as f:
            f.write(SELF_CALLER)
        done = subprocess.run([sys.executable, script, AGENT_HOME, ENTRY, self.folder, "rotate", "a1"], env=self.env,
                              cwd=self.caller, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        self.assertEqual((got["code"], got["term"]), (0, []), got["err"])
        self.assertEqual(self.watcher(), got["pid"])  # 기록도 그대로(갈아 태우지 않았다)


class RestartNoticeTest(LookBase):
    """기본 restart(기다림 스크립트 길·내려가 있던 길)도 갈아 태우기 실패를 결과 notices 에 싣는다 — 전에는 --force(_now)만 실었다
   . 살핌 기록을 깨뜨려 갈아 태우기가 못 읽게 한다."""

    RENEW_FAILED = "살핌 프로세스를 지금 코드로 갈지 못했다"

    def broken_record(self):
        with open(os.path.join(self.home, "records", "watch.json"), "w") as f:
            f.write("{깨짐")

    def test_default_restart_tells_a_renew_failure(self):
        self.started()
        wait_for(self.watcher)
        self.broken_record()
        got = self.ok("restart", "a1")
        self.assertTrue(any(n.startswith(self.RENEW_FAILED) for n in got["notices"]), got)

    def test_restart_of_a_stopped_agent_tells_a_renew_failure(self):
        self.started()
        self.ok("stop", "a1", "--force")
        self.broken_record()
        got = self.ok("restart", "a1")
        self.assertEqual(got["was"], "absent")
        self.assertTrue(any(n.startswith(self.RENEW_FAILED) for n in got["notices"]), got)


class StaleMarkTest(LookBase):
    """낡은 '띄우는 중·내리는 중' 표지 이어받기(제 세션에서 rotate 를 부르면 Claude 와 함께 명령도 죽고,
    남은 표지 때문에 살핌이 그 에이전트를 계속 손대지 않게 된다). 표지를 건 프로세스가 살아 있지 않거나 Claude 가 내려간 채 표지가
    상한(AGENTS_AGENT_MARK_STALE_SECONDS)보다 오래 서 있으면 낡은 것 — 살핌이 거두고 그 뒤 일을 이어받는다. 살아 있고 상한 안이면
    지금처럼 건드리지 않는다."""

    def dead_pid(self):
        dead = subprocess.Popen(["true"])
        dead.wait()
        return dead.pid

    def told(self):
        """부모(boss — 손 세션)가 받은 낡은 표지 알림 글."""
        return [r["message"]["content"] for r in self.inbox_rows() if "낡은" in r["message"]["content"]]

    def mark(self, sid, state="starting", pid=None, what=None):
        args = ["state", "put", "--id", sid, "--state", state]
        if pid:
            args += ["--pid", str(pid)]
        if what:
            args += ["--what", what]
        self.home_call(*args)

    def down_with_mark(self, state="starting", pid=None, what=None):
        """띄운 에이전트의 Claude 가 내려가고(띄움 스크립트는 탭에서 다음 토큰을 기다린다) 그 세션에 표지가 남은 꼴. 부모 boss 는
        떠 있다(알림을 받는다). (세션, 살핌 pid)."""
        self.hand_session()
        sid = self.started()["session_id"]
        me = self.take_over()
        self.end_claude()
        self.mark(sid, state, pid, what)
        return sid, me

    def taken(self, sid, me, line):
        """이어받아 다시 띄운 뒤: 표지 없음·돌고 있음·결과 기록·다음 명령 notices 에 한 번·살핌 그대로."""
        self.assertIsNone(self.home_call("state", "get", "--id", sid)["ours"])
        kept = self.home_call("result", "get", "--id", sid)
        self.assertEqual((kept["what"], kept["outcome"]), ("takeover", "done"))
        self.assertEqual(kept["detail"], line)
        first = self.ok("state", "a1")
        self.assertEqual(first["state"], "idle")
        self.assertEqual([n for n in first["notices"] if n.startswith(TAKEN)], [line])
        self.assertEqual([n for n in self.ok("state", "a1")["notices"] if n.startswith(TAKEN)], [])  # 한 번만
        self.assertEqual(self.watcher(), me)
        told = self.told()
        self.assertEqual(len(told), 1, told)
        self.assertTrue(told[0].startswith("[agent → boss] a1 의 낡은 '"), told)
        self.assertTrue(told[0].endswith("를 거두고 다시 띄웠다"), told)

    def test_a_second_stale_mark_in_a_row_is_not_relaunched_but_told(self):
        """직전 자동 이어 띄우기 뒤 다른 일의 결과가 적히지 않은 채 또 낡으면 띄우지 않고 알리기만 — 평소 길로 두 번이면 살핌도 끝."""
        sid, me = self.down_with_mark(pid=self.dead_pid())
        self.assertTrue(self.look(pid=me)["lines"][0].startswith(TAKEN))
        self.end_claude()
        self.mark(sid, pid=self.dead_pid())
        got = self.look(pid=me)
        self.assertIsNone(got["end"])
        self.assertEqual(len(got["lines"]), 1, got)
        self.assertTrue(got["lines"][0].startswith("두 번째 낡은 표지 — 자동으로 띄우지 않았다, 손으로 본다("), got)
        self.assertIsNone(self.home_call("state", "get", "--id", sid)["ours"])
        self.assertEqual(self.look(pid=me)["end"], DOWN)
        self.assertEqual(self.state(), "absent")
        told = self.told()
        self.assertEqual(len(told), 2, told)
        self.assertIn("a1 의 두 번째 낡은 표지 '", told[1])
        self.assertTrue(told[1].endswith("자동으로 띄우지 않았다, 손으로 본다"), told)
        # 사람이 손으로 띄운 뒤 다음 낡은 표지는 다시 자동으로 이어받는다
        self.look("--end=" + DOWN, pid=me)  # 끝난 살핌이 제 기록을 지운 꼴(scheduler 가 --end 를 부른다)
        self.ok("start", "a1")
        me = self.take_over()
        self.end_claude()
        self.mark(sid, pid=self.dead_pid())
        self.assertTrue(self.look(pid=me)["lines"][0].startswith(TAKEN))

    def test_a_mark_whose_holder_died_is_taken_over_and_relaunched(self):
        sid, me = self.down_with_mark(pid=self.dead_pid())
        got = self.look(pid=me)
        self.assertIsNone(got["end"])
        self.assertEqual(len(got["lines"]), 1, got)
        line = got["lines"][0]
        self.assertTrue(line.startswith(TAKEN), line)
        self.assertIn("starting", line)
        self.assertIn("살아 있지 않다", line)
        self.assertIn("이어 띄움", line)
        self.taken(sid, me, line)

    def test_a_mark_older_than_the_limit_is_taken_over_though_its_holder_lives(self):
        self.env["AGENTS_AGENT_MARK_STALE_SECONDS"] = "1"
        holder = self.holder()
        sid, me = self.down_with_mark(pid=holder)
        self.assertEqual(self.look(pid=me), {"end": None, "lines": []})  # Claude 가 내려간 채 이 표지를 처음 본 때부터 잰다
        time.sleep(1.2)
        got = self.look(pid=me)
        self.assertEqual(len(got["lines"]), 1, got)
        line = got["lines"][0]
        self.assertTrue(line.startswith(TAKEN), line)
        self.assertIn("상한", line)
        self.taken(sid, me, line)
        self.assertTrue(_ps(holder))  # 표지를 건 프로세스는 내리지 않는다(거두기만)

    def test_a_live_mark_within_the_limit_is_left_alone(self):
        sid, me = self.down_with_mark(pid=self.holder())
        for _ in range(3):
            self.assertEqual(self.look(pid=me), {"end": None, "lines": []})
        self.assertEqual(self.home_call("state", "get", "--id", sid)["ours"]["state"], "starting")
        self.assertEqual(self.state(), "starting")

    def test_a_dead_rotate_wait_is_taken_over_and_relaunched(self):
        sid, me = self.down_with_mark(state="stopping", pid=self.dead_pid(), what="rotate")
        line = self.look(pid=me)["lines"][0]
        self.assertTrue(line.startswith(TAKEN), line)
        self.assertIn("stopping", line)
        self.taken(sid, me, line)

    def test_a_dead_stop_wait_is_taken_off_but_not_relaunched(self):
        """뒤 일이 내리려던 것(stop·remove·move)이면 거두기만 — 다시 띄우지 않고, 그 뒤는 내려간 에이전트를 보는 평소 길(두 번이면 끝)."""
        sid, me = self.down_with_mark(state="stopping", pid=self.dead_pid(), what="stop")
        got = self.look(pid=me)
        self.assertIsNone(got["end"])
        self.assertEqual(len(got["lines"]), 1, got)
        self.assertTrue(got["lines"][0].startswith(TAKEN_OFF), got)
        self.assertIn("이어 띄우지 않는다", got["lines"][0])
        self.assertIsNone(self.home_call("state", "get", "--id", sid)["ours"])
        self.assertEqual(self.look(pid=me)["end"], DOWN)
        notices = self.ok("state", "a1")["notices"]
        self.assertEqual([n for n in notices if n.startswith(TAKEN_OFF)], [got["lines"][0]])


class ReviveTest(LookBase):
    """뜻밖에 내려간 Claude(stop 을 거치지 않음, 우리 표지 없음)는 살핌이 start 와 같은 길로 같은 대화를 이어 띄운다."""

    def told(self):
        return [r["message"]["content"] for r in self.inbox_rows() if "내려" in r["message"]["content"]]

    def down(self):
        """부모 boss 가 떠 있고, a1 의 Claude 만 뜻밖에 내려간 꼴 — (세션, 살핌 pid)."""
        self.hand_session()
        sid = self.started()["session_id"]
        me = self.take_over()
        self.end_claude()
        return sid, me

    def twice(self, me):
        """두 번 본다 — 첫 번은 세기만 하고 둘째의 답을 돌려준다."""
        self.assertEqual(self.look(pid=me), {"end": None, "lines": []})
        return self.look(pid=me)

    def old_result(self, sid, hours):
        """그 세션의 결과 기록을 그만큼 전에 적힌 것으로."""
        path = os.path.join(self.home, "records", sid + ".json")
        with open(path) as f:
            row = json.load(f)
        row["result"]["written_at"] = datetime.datetime.fromtimestamp(
            time.time() - hours * 3600).astimezone().isoformat(timespec="seconds")
        with open(path, "w") as f:
            json.dump(row, f)

    def test_the_same_conversation_is_relaunched_once(self):
        sid, me = self.down()
        before = len(self.runs())
        got = self.twice(me)
        self.assertIsNone(got["end"])
        self.assertEqual(len(got["lines"]), 1, got)
        line = got["lines"][0]
        self.assertTrue(line.startswith(REVIVED), line)
        first = self.ok("state", "a1")
        self.assertEqual(first["state"], "idle")
        self.assertEqual(self.runs()[-1]["args"][-2:], ["--resume", sid])
        self.assertEqual([n for n in first["notices"] if n.startswith(REVIVED)], [line])
        self.assertEqual([n for n in self.ok("state", "a1")["notices"] if n.startswith(REVIVED)], [])  # 한 번만
        kept = self.home_call("result", "get", "--id", sid)
        self.assertEqual((kept["what"], kept["outcome"], kept["detail"]), ("takeover", "done", line))
        self.assertEqual(self.watcher(), me)
        self.assertEqual(self.look(pid=me), {"end": None, "lines": []})
        self.assertEqual(len(self.runs()), before + 1)
        told = self.told()
        self.assertEqual(len(told), 1, told)
        self.assertTrue(told[0].startswith("[agent → boss] a1 "), told)

    def test_going_down_again_soon_is_told_and_left_down(self):
        sid, me = self.down()
        self.assertTrue(self.twice(me)["lines"][0].startswith(REVIVED))
        before = len(self.runs())
        self.end_claude()
        got = self.twice(me)
        self.assertEqual(got["end"], DOWN)
        self.assertTrue(got["lines"][0].startswith(REVIVE_HELD), got)
        self.assertEqual(self.state(), "absent")
        self.assertEqual(len(self.runs()), before)
        self.assertEqual(self.home_call("result", "get", "--id", sid)["what"], "takeover-held")
        self.assertEqual(len(self.told()), 2, self.told())

    def test_going_down_after_running_long_is_relaunched_again(self):
        sid, me = self.down()
        self.assertTrue(self.twice(me)["lines"][0].startswith(REVIVED))
        self.old_result(sid, 3)
        self.assertIsNone(self.look(pid=me)["end"])
        self.end_claude()
        self.assertTrue(self.twice(me)["lines"][0].startswith(REVIVED))
        self.assertEqual(self.state(), "idle")

    def test_no_place_for_a_tab_keeps_trying_and_tells_once(self):
        """탭을 열 자리가 없으면(터미널이 아직 안 뜸) 끝나지 않고 간격마다 다시 — 횟수를 세지 않고, 알림은 한 번."""
        sid, me = self.down()
        self.set_lines("visible")
        got = self.twice(me)
        self.assertIsNone(got["end"])
        self.assertTrue(got["lines"][0].startswith(REVIVE_FAILED), got)
        for _ in range(3):
            self.assertEqual(self.look(pid=me), {"end": None, "lines": []})
        self.assertEqual(len(self.told()), 1, self.told())
        self.set_lines("visible", self.root)
        self.assertTrue(self.look(pid=me)["lines"][0].startswith(REVIVED))
        self.assertEqual(self.runs()[-1]["args"][-2:], ["--resume", sid])

    def test_a_claude_that_never_comes_up_is_not_launched_forever(self):
        """띄우긴 했는데 돌고 있음으로 확인되지 않는 일이 두 번이면 알리고 끝난다."""
        _, me = self.down()
        self.env["AGENTS_AGENT_START_WAIT_SECONDS"] = "1"
        with open(os.path.join(self.bin, "claude"), "w") as f:
            f.write("#!/bin/sh\nexit 1\n")
        got = self.twice(me)
        self.assertIsNone(got["end"])
        self.assertTrue(got["lines"][0].startswith(REVIVE_FAILED), got)
        got = self.look(pid=me)
        self.assertEqual(got["end"], DOWN)
        self.assertTrue(got["lines"][-1].startswith(REVIVE_HELD), got)
        self.assertEqual(self.state(), "absent")

    def detached(self):
        """진짜 탭(tty)이 있는 꼴 — 분리된 pty 로 띄운다."""
        presets_with(self, back=None)
        self.ok("start", "a1", "--branch", "feat/a1", "--prompt", "준비", "--terminal", "detached")
        return self.take_over()

    def test_a_session_ended_from_inside_is_left_down(self):
        me = self.detached()
        self.end_claude()  # 가짜 claude 는 종료 코드 0 으로 끝난다 — 탭은 그대로
        self.assertEqual(self.twice(me)["end"], LEFT)
        self.assertEqual(self.state(), "absent")

    def test_a_killed_claude_in_a_live_tab_is_relaunched(self):
        me = self.detached()
        folder = os.path.join(self.home, "sessions")
        pid = [int(n[:-5]) for n in os.listdir(folder) if n.endswith(".json")][0]
        os.kill(pid, 9)
        self.assertTrue(wait_for(lambda: self.state() == "absent"))
        self.assertTrue(self.twice(me)["lines"][0].startswith(REVIVED))
        self.assertEqual(self.state(), "idle")

    def test_stopped_agents_stay_down(self):
        """stop(기다림·--force)은 살핌을 함께 내린다 — 내려가는 것을 짧은 간격으로 보아도 다시 띄우지 않는다."""
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = "0.1"
        for args in ([], ["--force"]):
            with self.subTest(args=args):
                self.ok("start", "a1", "--branch", "feat/a1", "--prompt", "준비")
                old = wait_for(self.watcher)
                before = len(self.runs())
                self.ok("stop", "a1", *args)
                self.assertTrue(wait_for(lambda: self.state() == "absent" and self.record() is None and not _ps(old)))
                self.assertEqual((self.state(), len(self.runs())), ("absent", before))

    def test_agents_that_go_down_together_come_back_once_each(self):
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = "0.5"
        self.started()
        self.ok("start", "a2", "--branch", "feat/a2", "--prompt", "준비")
        before = len(self.runs())
        for name in ("a1", "a2"):
            folder = os.path.join(self.projects, "repo-" + name, ".agents", "home", "claude", "sessions")
            for one in os.listdir(folder):
                if one.endswith(".json"):
                    os.kill(int(one[:-5]), 9)
        self.assertTrue(wait_for(lambda: len(self.runs()) == before + 2, 60), self.log())
        self.assertTrue(wait_for(lambda: (self.state("a1"), self.state("a2")) == ("idle", "idle")))
        self.assertEqual(len(self.runs()), before + 2)


class LookUnderSchedulerTest(LookBase):
    """start 가 띄우는 살핌 프로세스는 scheduler run 이고, 그 명령 줄이 agent look 이다 — 로그 줄은 옛 살핌과 같은 글."""

    def test_start_spawns_scheduler_running_agent_look(self):
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = "0.3"
        got = self.started()
        pid = got["watch"]["pid"]
        command = _ps(pid)
        self.assertIn(SCHEDULER, command)
        self.assertIn(" run ", command)
        self.assertIn(os.path.join(self.home, "watch.log"), command)
        self.assertTrue(wait_for(lambda: "살핌 시작(pid %d, 0.3초마다)" % pid in self.log()), self.log())
        self.end_claude()
        self.assertTrue(wait_for(lambda: REVIVED in self.log(), 30), self.log())
        self.assertEqual(self.state(), "idle")
        self.end_claude()  # 다시 띄우자마자 또 내려감 — 알리고 끝난다
        self.assertTrue(wait_for(lambda: not _ps(pid), 30), self.log())
        self.assertTrue(self.log().splitlines()[-1].endswith(" 끝 — " + DOWN), self.log())
        self.assertIsNone(self.record())


class OldWatcherTest(LookBase):
    """판이 바뀌는 사이: 이미 떠 있는 옛 살핌 프로세스와 새 살핌이 같은 에이전트에 겹쳐도 하나만 남는다."""

    def old(self, every="0.2"):
        """옛 살핌 흉내를 띄운다 — (프로세스, 그 스크립트 자리)."""
        script = os.path.join(self.top, "old", "agent", "libs", "watch.py")
        os.makedirs(os.path.dirname(script), exist_ok=True)
        with open(script, "w") as f:
            f.write(OLD_WATCHER)
        proc = subprocess.Popen([sys.executable, script, AGENT_HOME, self.folder, every, os.path.join(self.home, "watch.log")],
                                env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        self.addCleanup(lambda: proc.poll() is None and (proc.terminate(), proc.wait()))
        self.assertTrue(wait_for(lambda: self.watcher() == proc.pid))
        return proc, script

    def drop_new(self):
        new = wait_for(self.watcher)
        os.kill(new, 15)
        self.assertTrue(wait_for(lambda: not _ps(new)))
        self.assertTrue(wait_for(lambda: self.record() is None))

    def test_commands_leave_a_live_old_watcher_alone_and_stop_takes_it_down(self):
        self.started()
        self.drop_new()
        old, script = self.old()
        os.remove(script)  # 옛 경로 다리를 걷은 판이 배포된 꼴 — 떠 있는 옛 살핌은 메모리의 코드로 계속 돈다
        for command in ("state", "info"):
            self.assertEqual(self.ok(command, "a1")["watch"]["pid"], old.pid)  # 살아 있으니 새로 붙이지 않는다
        self.assertEqual(self.watcher(), old.pid)
        self.assertIsNone(old.poll())
        self.ok("stop", "a1", "--force")
        self.assertEqual(old.wait(timeout=30), 0)
        self.assertIsNone(self.record())

    def test_a_new_watcher_after_an_old_one_leaves_only_the_new(self):
        self.started()
        self.drop_new()
        old, _ = self.old()
        me = self.holder()
        self.assertEqual(self.look("--begin", "--every", "60", pid=me)["end"], None)  # 새 살핌이 나중에 적은 꼴
        self.assertEqual(old.wait(timeout=30), 0)  # 옛 것은 기록이 제 것이 아님을 보고 끝
        self.assertEqual(self.watcher(), me)
        self.assertIn("old 끝 — 살핌 기록이 이 프로세스의 것이 아니다", self.log())

    def test_an_old_watcher_after_a_new_one_leaves_only_the_old(self):
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = "0.3"
        got = self.started()
        new = got["watch"]["pid"]
        self.assertTrue(wait_for(lambda: "살핌 시작(pid %d" % new in self.log()))
        old, _ = self.old(every="60")
        self.assertTrue(wait_for(lambda: not _ps(new), 30), self.log())
        self.assertIn("끝 — " + NOT_MINE, self.log())
        self.assertEqual(self.watcher(), old.pid)
        self.assertIsNone(old.poll())
        self.ok("stop", "a1", "--force")
        self.assertEqual(old.wait(timeout=30), 0)


class BridgeGoneTest(unittest.TestCase):
    """옛 경로 다리(agent/libs/watch.py, flow 의 watch_job·run_here_argv·WATCHER_REL 길)는 걷었다 — 새로 띄우는 살핌은 늘 scheduler."""

    def test_the_old_watch_path_and_its_helpers_are_gone(self):
        self.assertFalse(os.path.exists(BRIDGE))
        with open(FLOW, encoding="utf-8") as f:
            text = f.read()
        for word in ("WATCHER_REL", "def watch_job", "def run_here_argv", "libs/watch.py", '"watch.py"'):
            self.assertNotIn(word, text)


class FarOldKitTest(FarBase):
    """다른 기기의 모음이 scheduler 를 나누기 전 판이면(그 기기에 scheduler 입구가 없다) 그 기기의 옛 길(agent/libs/watch.py)로
    띄우지 않는다 — 붙이지 못했다고 알리고(명령은 성공), reach 로 그 기기의 모음을 맞추라고 가리킨다(옛 경로 다리를 걷은 뒤)."""

    def setUp(self):
        super().setUp()
        self.env["AGENTS_AGENT_WATCH_SECONDS"] = "60"
        os.makedirs(os.path.join(self.far_kit, ".claude-plugin"))
        shutil.copy(os.path.join(self.kit, ".claude-plugin", "marketplace.json"),
                    os.path.join(self.far_kit, ".claude-plugin", "marketplace.json"))
        # 옛 판 모음 흉내 — agents 코드는 이 저장소 것을 가리키되 scheduler 는 없고, agent/libs/watch.py 는 옛 살핌을 띄우는 가짜
        scripts = os.path.join(self.far_kit, "plugins", "agents", "src", "scripts")
        source = os.path.join(PLUGIN_DIR, "src", "scripts")
        os.makedirs(os.path.join(scripts, "agent", "libs"))
        for name in os.listdir(source):
            if name not in ("scheduler", "agent", "__pycache__"):
                os.symlink(os.path.join(source, name), os.path.join(scripts, name))
        self.seen = os.path.join(self.top, "old-spawn.seen")
        old = os.path.join(self.top, "old_watch.py")
        with open(old, "w") as f:
            f.write(OLD_WATCHER)
        far_home = os.path.join(self.far_folder, ".agents", "home", "claude")
        spawn = ("import json, subprocess, sys\nopen(%r, 'a').write(' '.join(sys.argv[1:]) + '\\n')\n"
                 "p = subprocess.Popen([sys.executable, %r, %r, %r, '60', %r], start_new_session=True,\n"
                 "                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
                 "print(json.dumps({'pid': p.pid}))\n"
                 % (self.seen, old, AGENT_HOME, self.far_folder, os.path.join(far_home, "watch.log")))
        with open(os.path.join(scripts, "agent", "libs", "watch.py"), "w") as f:
            f.write(spawn)
        self.set_lines("visible", self.far_root)

    def test_far_kit_without_scheduler_is_told_to_reach_not_bridged(self):
        got = self.ok("start", "a1", "--branch", "feat/a1", "--machine", "far", "--prompt", "준비")
        self.assertFalse(got["watch"]["alive"], got)
        said = [n for n in got["notices"] if n.startswith("살핌 프로세스를 붙이지 못했다")]
        self.assertEqual(len(said), 1, got["notices"])
        self.assertIn("agent reach far", said[0])
        self.assertFalse(os.path.exists(self.seen))  # 그 기기의 옛 watch.py 는 부르지 않는다
        self.ok("stop", "a1", "--machine", "far", "--force")


if __name__ == "__main__":
    unittest.main()
