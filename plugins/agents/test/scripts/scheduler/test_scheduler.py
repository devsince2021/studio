"""scheduler 시험 — 돌리는 틀만. 무엇을 돌리는지 모르는 채 건네받은 명령 줄을 간격마다 실행하고, 답({"end", "lines"})으로 계속·끝만
가리고 줄을 로그 파일에 덧붙인다. 명령은 가짜 프로그램(FAKE — 부른 것을 원자적으로 적고, 시험이 둔 답·종료 코드를 낸다).
기다림은 조건으로(wait_for) — 잠깐 자고 세지 않는다.
"""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
PACKAGE_DIR = os.path.join(PLUGIN_DIR, "src", "scripts", "scheduler")
ENTRY = os.path.join(PACKAGE_DIR, "main.py")
# 가짜 명령: fake.py <자리> <이름> [낱말…] — 부른 것(이름·낱말·cwd)을 <자리>/calls 에 한 줄로(한 번의 write — O_APPEND 라 줄이
# 섞이지 않는다), 답은 <자리>/answer.<이름>(없으면 계속·줄 없음), 종료 코드는 <자리>/code.<이름>(없으면 0, 아니면 표준 오류 한 줄).
FAKE = r'''import json, os, sys
top, name = sys.argv[1], sys.argv[2]
row = json.dumps({"name": name, "args": sys.argv[3:], "cwd": os.getcwd()}) + "\n"
fd = os.open(os.path.join(top, "calls"), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
os.write(fd, row.encode())
os.close(fd)
def read(n):
    p = os.path.join(top, n)
    return open(p).read() if os.path.exists(p) else None
code = int(read("code." + name) or 0)
if code:
    sys.stderr.write("가짜 %s 가 실패\n" % name)
    sys.exit(code)
sys.stdout.write(read("answer." + name) or json.dumps({"end": None, "lines": []}))
'''


def wait_for(check, seconds=20.0):
    end = time.time() + seconds
    while time.time() < end:
        got = check()
        if got:
            return got
        time.sleep(0.05)
    return None


class Base(unittest.TestCase):
    def setUp(self):
        self.top = os.path.realpath(tempfile.mkdtemp(prefix="sched-"))
        self.addCleanup(shutil.rmtree, self.top, True)
        self.fake = os.path.join(self.top, "fake.py")
        with open(self.fake, "w") as f:
            f.write(FAKE)
        self.log = os.path.join(self.top, "watch.log")
        self.procs = []
        self.addCleanup(self.reap)

    def reap(self):
        for pid in self.procs:  # 이 시험이 띄운 것만, pid 로
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass
        # 끝나길 기다린다 — 보내고 바로 임시 폴더를 지우면 run(과 그 자식 가짜 명령)이 남았다. 실행 줄에 이 시험 자리가
        # 든 것(run·가짜 명령 — 시험마다 새 임시 폴더)이 다 없어질 때까지, 상한을 넘기면 SIGKILL.
        end = time.time() + 5
        while True:
            pids = [p for p in _under(self.top) if not _zombie(p)]
            if not pids:
                return
            late = time.time() >= end
            for pid in pids:
                try:
                    os.kill(pid, signal.SIGKILL if late else signal.SIGTERM)
                except OSError:
                    pass
            if late and time.time() > end + 5:
                return
            time.sleep(0.05)

    def cmd(self, name, *words):
        return json.dumps([sys.executable, self.fake, self.top, name] + list(words))

    def args(self, every="0.1", begin=True, end=True, **more):
        out = ["--every", every, "--log", self.log, "--look", self.cmd("look", "--pid", "{pid}")]
        if begin:
            out += ["--begin", self.cmd("begin", "{pid}")]
        if end:
            out += ["--end", self.cmd("end", "{pid}", "--why={why}")]
        for key, value in more.items():
            out += ["--" + key.replace("_", "-"), value]
        return out

    def answer(self, name, end=None, lines=()):
        path = os.path.join(self.top, "answer." + name)
        with open(path + ".tmp", "w") as f:
            json.dump({"end": end, "lines": list(lines)}, f)
        os.replace(path + ".tmp", path)  # 가짜가 반쯤 쓴 답을 읽지 않게

    def code(self, name, value):
        path = os.path.join(self.top, "code." + name)
        with open(path + ".tmp", "w") as f:
            f.write(str(value))
        os.replace(path + ".tmp", path)

    def calls(self, name=None):
        path = os.path.join(self.top, "calls")
        if not os.path.exists(path):
            return []
        with open(path) as f:
            rows = [json.loads(l) for l in f if l.strip()]
        return [r for r in rows if name is None or r["name"] == name]

    def lines(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log) as f:
            return f.read().splitlines()

    def start(self, *args):
        proc = subprocess.Popen([sys.executable, ENTRY, "run"] + list(args), stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, universal_newlines=True)
        self.procs.append(proc.pid)
        return proc

    def finish(self, proc, seconds=20):
        out, err = proc.communicate(timeout=seconds)
        return proc.returncode, out, err


class RunTest(Base):
    def test_begin_then_look_every_interval_with_its_own_pid(self):
        self.answer("begin", lines=["시작 줄"])
        self.answer("look", lines=["본 줄"])
        proc = self.start(*self.args())
        self.assertTrue(wait_for(lambda: len(self.calls("look")) >= 3), self.lines())
        self.assertIsNone(proc.poll())  # 끝을 답하지 않으면 계속
        names = [c["name"] for c in self.calls()]
        self.assertEqual(names[0], "begin")
        self.assertEqual(self.calls("begin")[0]["args"], [str(proc.pid)])  # {pid} 는 run 의 pid
        self.assertEqual(self.calls("look")[0]["args"], ["--pid", str(proc.pid)])
        lines = self.lines()
        self.assertTrue(re.match(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d{4} 시작 줄$", lines[0]), lines)
        self.assertTrue(all(l.endswith(" 본 줄") for l in lines[1:]), lines)  # 줄은 뜻을 모른 채 그대로(거르지 않는다)
        os.kill(proc.pid, signal.SIGTERM)
        self.finish(proc)

    def test_an_end_answer_runs_end_with_the_reason_and_stops(self):
        self.answer("look", end="Claude 가 내려가 있다", lines=["마지막 본 줄"])
        self.answer("end", lines=["끝 — Claude 가 내려가 있다"])
        code, _, err = self.finish(self.start(*self.args()))
        self.assertEqual(code, 0, err)
        self.assertEqual([c["name"] for c in self.calls()], ["begin", "look", "end"])
        self.assertEqual(self.calls("end")[0]["args"][1], "--why=Claude 가 내려가 있다")
        self.assertEqual([l.split(" ", 1)[1] for l in self.lines()], ["마지막 본 줄", "끝 — Claude 가 내려가 있다"])

    def test_sigterm_wakes_the_nap_and_ends_with_the_given_reason(self):
        proc = self.start(*self.args(every="60", on_term="SIGTERM 을 받았다(내림)"))
        self.assertTrue(wait_for(lambda: self.calls("begin")))
        began = time.time()
        os.kill(proc.pid, signal.SIGTERM)
        code, _, err = self.finish(proc)
        self.assertEqual(code, 0, err)
        self.assertLess(time.time() - began, 10)  # 60초 잠을 다 자지 않는다
        self.assertEqual(self.calls("look"), [])
        self.assertEqual(self.calls("end")[0]["args"][1], "--why=SIGTERM 을 받았다(내림)")

    def test_sigterm_lets_a_running_look_finish_first(self):
        slow = os.path.join(self.top, "slow.py")
        mark = os.path.join(self.top, "slow.started")
        with open(slow, "w") as f:
            f.write("import os, sys, time\nopen(%r, 'w').close()\n"
                    "while not os.path.exists(%r):\n    time.sleep(0.05)\n"
                    "print('{\"end\": null, \"lines\": [\"다 봤다\"]}')\n" % (mark, mark + ".go"))
        args = self.args(begin=False)
        args[args.index("--look") + 1] = json.dumps([sys.executable, slow])
        proc = self.start(*args)
        self.assertTrue(wait_for(lambda: os.path.exists(mark)))
        os.kill(proc.pid, signal.SIGTERM)  # 명령이 도는 중 — 명령에는 신호를 보내지 않는다
        open(mark + ".go", "w").close()
        code, _, err = self.finish(proc)
        self.assertEqual(code, 0, err)
        self.assertEqual([l.split(" ", 1)[1] for l in self.lines()], ["다 봤다"])
        self.assertEqual(self.calls("end")[0]["args"][1], "--why=SIGTERM 을 받았다")  # 기본 까닭

    def test_a_failing_look_is_logged_and_tried_again_next_interval(self):
        self.code("look", 3)
        proc = self.start(*self.args())
        self.assertTrue(wait_for(lambda: len(self.calls("look")) >= 2))
        self.assertIsNone(proc.poll())
        self.assertTrue(any("명령이 실패했다 — 다음 간격에 다시 부른다: 종료 코드 3 — 가짜 look 가 실패" in l
                            for l in self.lines()), self.lines())
        self.code("look", 0)
        self.answer("look", end="다 됐다")
        code, _, err = self.finish(proc)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.calls("end")[0]["args"][1], "--why=다 됐다")

    def test_a_look_answer_of_the_wrong_shape_counts_as_a_failure(self):
        path = os.path.join(self.top, "answer.look")
        with open(path, "w") as f:
            f.write("아님")
        proc = self.start(*self.args())
        self.assertTrue(wait_for(lambda: any("답이 JSON 이 아니다" in l for l in self.lines())), self.lines())
        self.assertIsNone(proc.poll())
        os.kill(proc.pid, signal.SIGTERM)
        self.finish(proc)

    def test_a_begin_that_says_end_stops_without_look_or_end(self):
        self.answer("begin", end="다른 것이 있다", lines=["다른 것이 있어 끝"])
        code, _, err = self.finish(self.start(*self.args()))
        self.assertEqual(code, 0, err)
        self.assertEqual([c["name"] for c in self.calls()], ["begin"])
        self.assertEqual([l.split(" ", 1)[1] for l in self.lines()], ["다른 것이 있어 끝"])

    def test_a_failing_begin_stops_without_end(self):
        self.code("begin", 4)
        code, _, err = self.finish(self.start(*self.args()))
        self.assertEqual(code, 1, err)
        self.assertEqual([c["name"] for c in self.calls()], ["begin"])
        self.assertIn("시작 명령이 실패해 끝 — 종료 코드 4", self.lines()[0])

    def test_without_begin_and_end_it_only_looks(self):
        self.answer("look", end="끝")
        code, _, err = self.finish(self.start(*self.args(begin=False, end=False)))
        self.assertEqual(code, 0, err)
        self.assertEqual([c["name"] for c in self.calls()], ["look"])

    def test_lines_are_flattened_and_appended(self):
        with open(self.log, "w") as f:
            f.write("앞에 있던 줄\n")
        self.answer("look", end="끝", lines=["둘\n줄", "  빈칸   많음 "])
        self.finish(self.start(*self.args(begin=False, end=False)))
        self.assertEqual(self.lines()[0], "앞에 있던 줄")
        self.assertEqual([l.split(" ", 1)[1] for l in self.lines()[1:]], ["둘 줄", "빈칸 많음"])

    def test_commands_run_in_cwd(self):
        work = os.path.join(self.top, "work")
        os.makedirs(work)
        self.answer("look", end="끝")
        self.finish(self.start(*self.args(cwd=work)))
        self.assertEqual(set(os.path.realpath(c["cwd"]) for c in self.calls()), {work})

    def test_bad_arguments_stop_before_anything(self):
        for args, why in ((self.args(every="0"), "--every"), (self.args() + ["--look", "[1]"], "--look"),
                          (["--every", "1", "--log", "watch.log", "--look", "[\"x\"]"], "--log"),
                          (["--every", "1", "--log", os.path.join(self.top, "no", "x.log"), "--look", "[\"x\"]"], "폴더")):
            with self.subTest(why=why):
                code, _, err = self.finish(self.start(*args))
                self.assertEqual(code, 2)
                self.assertIn(why, err)
        self.assertEqual(self.calls(), [])


class SpawnTest(Base):
    def spawn(self, *args):
        done = subprocess.run([sys.executable, ENTRY, "spawn"] + list(args), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True)
        return done

    def alive(self, pid):
        try:
            os.kill(pid, 0)
        except OSError:
            return False
        return True

    def test_spawn_detaches_run_in_a_new_session_and_says_its_pid(self):
        self.answer("look", lines=["본 줄"])
        done = self.spawn(*self.args())
        self.assertEqual(done.returncode, 0, done.stderr)
        pid = json.loads(done.stdout)["pid"]
        self.procs.append(pid)
        self.assertTrue(self.alive(pid))
        self.assertEqual(os.getsid(pid), pid)  # 새 세션의 우두머리 — 부른 쪽(ssh 등)이 끝나도 산다
        self.assertTrue(wait_for(lambda: self.calls("begin")))
        self.assertEqual(self.calls("begin")[0]["args"], [str(pid)])  # 알린 pid 가 도는 run 의 pid
        self.assertTrue(wait_for(lambda: len(self.calls("look")) >= 2))
        os.kill(pid, signal.SIGTERM)
        self.assertTrue(wait_for(lambda: self.calls("end")))
        self.assertTrue(wait_for(lambda: not self.alive(pid) or _zombie(pid)))

    def test_spawn_trims_a_big_log_and_sends_crashes_there(self):
        with open(self.log, "w") as f:
            for i in range(5000):
                f.write("옛 줄 %05d ...........\n" % i)
        before = os.path.getsize(self.log)
        args = self.args(begin=False, end=False)
        args[args.index("--look") + 1] = json.dumps([sys.executable, "-c", "print('{\"end\": \"끝\"}')"])
        done = self.spawn(*args)
        self.assertEqual(done.returncode, 0, done.stderr)
        pid = json.loads(done.stdout)["pid"]
        self.procs.append(pid)
        self.assertTrue(wait_for(lambda: not self.alive(pid) or _zombie(pid)))
        size = os.path.getsize(self.log)
        self.assertLess(size, before)
        self.assertLessEqual(size, 64 * 1024)
        self.assertTrue(self.lines()[0].startswith("옛 줄"))  # 줄 경계부터 남긴다

    def test_spawn_checks_arguments_before_detaching(self):
        done = self.spawn(*self.args(every="-1"))
        self.assertEqual(done.returncode, 2)
        self.assertIn("--every", done.stderr)
        self.assertEqual(done.stdout, "")


def _zombie(pid):
    done = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], stdout=subprocess.PIPE, universal_newlines=True)
    return done.stdout.strip().startswith("Z")


def _under(top):
    """실행 줄에 시험 자리(top — 시험마다 새 임시 폴더)가 든 프로세스 pid 들 — 그 시험이 띄운 것만."""
    done = subprocess.run(["ps", "-axww", "-o", "pid=,command="], stdout=subprocess.PIPE, universal_newlines=True)
    found = []
    for line in done.stdout.splitlines():
        pid, _, command = line.strip().partition(" ")
        if pid.isdigit() and int(pid) != os.getpid() and (top + os.sep in command or command.endswith(top)):
            found.append(int(pid))
    return found


class SourceTest(unittest.TestCase):
    """무엇을 돌리는지 모른다 — 같은 플러그인의 다른 패키지를 부르지도 import하지도, 이름도 갖지 않는다."""

    def sources(self):
        for base, _, names in os.walk(PACKAGE_DIR):
            for name in sorted(names):
                if name.endswith(".py"):
                    with open(os.path.join(base, name), encoding="utf-8") as f:
                        yield os.path.relpath(os.path.join(base, name), PACKAGE_DIR), f.read()

    def test_knows_no_other_package(self):
        pattern = re.compile(r"agent|worker.thread|hierarchy|workspace|claude|token|records|packages\.")
        for name, text in self.sources():
            self.assertIsNone(pattern.search(text), name)

    def test_no_force_kill(self):
        for name, text in self.sources():
            self.assertIsNone(re.search(r"SIGKILL|kill -9|killpg|rm -rf", text), name)


if __name__ == "__main__":
    unittest.main()
