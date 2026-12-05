import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
SRC = os.path.join(PLUGIN_DIR, "src")
SCRIPTS = os.path.join(SRC, "scripts")  # import 길 — 공용 libs 와 패키지를 이름으로 찾는다
PACKAGE_DIR = os.path.join(SCRIPTS, "machines")
sys.path.insert(0, SCRIPTS)

from machines.libs import identity, reach, ssh  # noqa: E402
from libs.errors import Stop  # noqa: E402
from machines.libs.schema import KEYS  # noqa: E402

KEY = os.path.expanduser("~/.ssh/k_here")
OPTS = ["-F", "none", "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes", "-o", "ConnectTimeout=10"]


def box(host, user="u", port=22, via=None, frm=None, path=None, bin=None, init=None):
    return {"method": "ssh", "host": host, "user": user, "port": port, "via": via,
            "from": frm or {}, "kind": "vm", "use": "", "path": path, "bin": bin or [], "init": init,
            "units": []}


def route(key="~/.ssh/k_here", host=None, port=None):
    return {"key": key, "host": host, "port": port, "allow": None}


MACHINES = {
    "here": box("127.0.0.1", frm={"far": route()}),
    "far": box("203.0.113.2", user="far", frm={"here": route()}),
    "back": box("10.0.0.9", user="admin", port=22, frm={"here": route(host="127.0.0.1", port=2222)}),
    "gate": box("203.0.113.3", user="admin", frm={"here": route(key="~/.ssh/k_gate")}),
    "inner": box("10.9.9.5", user="admin", via="gate", frm={"here": route()}),
    "lonely": box("203.0.113.4", frm={"far": route()}),
    "gate_closed": box("203.0.113.5", frm={}),
    "inner_closed": box("10.9.9.6", via="gate_closed", frm={"here": route()}),
    "tooled": box("203.0.113.6", user="t", frm={"here": route()}, bin=["/opt/x bin", "/usr/local/y"]),
}


def write_settings(path, machines, extra=None):
    """시험용 세팅 파일 — 이 패키지 칸(place.machines)과 남의 칸·모르는 칸."""
    value = {"place": {"machines": machines, "project": {"repo": "r"}}}
    value.update(extra or {})
    with open(path, "w", encoding="utf-8") as f:
        f.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    os.chmod(path, 0o600)


def opts_of(argv):
    """ssh 인자를 (옵션 묶음, 대상, 원격 명령)으로 가른다."""
    return argv[:-2], argv[-2], argv[-1]


class SshCommandTest(unittest.TestCase):
    def test_direct(self):
        argv = ssh.command(MACHINES, "here", "far", ["git", "-C", "/a b", "remote", "-v"])
        self.assertEqual(argv[0], "ssh")
        head, dest, remote = opts_of(argv)
        self.assertEqual(dest, "far@203.0.113.2")
        self.assertIn("-i", head)
        self.assertEqual(head[head.index("-i") + 1], KEY)
        self.assertEqual(head[head.index("-p") + 1], "22")
        for opt in OPTS:
            self.assertIn(opt, head)
        self.assertEqual(shlex.split(remote), ["git", "-C", "/a b", "remote", "-v"])
        self.assertFalse(any(a.startswith("ProxyCommand") for a in head))

    def test_from_overrides_host_and_port(self):
        head, dest, _ = opts_of(ssh.command(MACHINES, "here", "back", ["hostname"]))
        self.assertEqual(dest, "admin@127.0.0.1")
        self.assertEqual(head[head.index("-p") + 1], "2222")

    def test_via(self):
        head, dest, _ = opts_of(ssh.command(MACHINES, "here", "inner", ["hostname"]))
        self.assertEqual(dest, "admin@10.9.9.5")
        proxy = [a for a in head if a.startswith("ProxyCommand=")]
        self.assertEqual(len(proxy), 1)
        inner = shlex.split(proxy[0][len("ProxyCommand="):])
        self.assertEqual(inner[0], "ssh")
        self.assertEqual(inner[-4:], ["-W", "%h:%p", "--", "admin@203.0.113.3"])
        self.assertEqual(inner[inner.index("-i") + 1], os.path.expanduser("~/.ssh/k_gate"))
        for opt in OPTS:
            self.assertIn(opt, inner)

    def test_no_route(self):
        with self.assertRaises(Stop) as caught:
            ssh.command(MACHINES, "here", "lonely", ["hostname"])
        self.assertIn("길이 없다", str(caught.exception))

    def test_no_route_to_via(self):
        with self.assertRaises(Stop) as caught:
            ssh.command(MACHINES, "here", "inner_closed", ["hostname"])
        self.assertIn("길이 없다", str(caught.exception))

    def test_unknown_machine(self):
        with self.assertRaises(Stop):
            ssh.command(MACHINES, "here", "nowhere", ["hostname"])

    def test_target_after_double_dash(self):
        """대상 앞에 `--` — 대상 낱말이 ssh 옵션으로 읽히지 않는다."""
        argv = ssh.command(MACHINES, "here", "far", ["hostname"])
        self.assertEqual(argv[-3:-1], ["--", "far@203.0.113.2"])
        self.assertEqual(argv.count("--"), 1)

    def test_bad_user_or_host_stops(self):
        """손으로 고친 설정의 user·host 가 옵션·셸 글자를 품으면 ssh 를 짜지 않고 멈춘다."""
        for user, host, frm_host in (("-oProxyCommand=touch x", "203.0.113.2", None),
                                     ("u", "-oProxyCommand=sh", None),
                                     ("u u", "203.0.113.2", None),
                                     ("u", "host;rm", None),
                                     ("u", "203.0.113.2", "-p1"),
                                     ("", "203.0.113.2", None)):
            with self.subTest(user=user, host=host, frm_host=frm_host):
                machines = dict(MACHINES, bad=box(host, user=user, frm={"here": route(host=frm_host)}))
                with self.assertRaises(Stop) as caught:
                    ssh.command(machines, "here", "bad", ["hostname"])
                self.assertIn("ssh 대상 꼴이 아니다", str(caught.exception))

    def test_bad_via_host_stops(self):
        machines = dict(MACHINES, gate=box("-oX=y", user="admin", frm={"here": route(key="~/.ssh/k_gate")}))
        with self.assertRaises(Stop):
            ssh.command(machines, "here", "inner", ["hostname"])

    def test_names_and_ip_addresses_pass(self):
        for host in ("machine-b.local", "host_1", "10.0.0.1", "::1", "fe80::1"):
            with self.subTest(host=host):
                machines = dict(MACHINES, ok=box(host, user="a.b-c_d", frm={"here": route()}))
                self.assertEqual(ssh.command(machines, "here", "ok", ["x"])[-2], "a.b-c_d@" + host)


class SshWordSchemaTest(unittest.TestCase):
    def test_check_machine_rejects_bad_user_and_host(self):
        from machines.libs.schema import check_machine
        for value in (box("-oProxyCommand=x"), box("203.0.113.9", user="a b"),
                      box("203.0.113.9", frm={"here": route(host="$(id)")})):
            with self.subTest(value=value):
                with self.assertRaises(Stop) as caught:
                    check_machine(MACHINES, "bad", value)
                self.assertIn("값의 꼴이 틀렸다", str(caught.exception))
        check_machine(MACHINES, "good", box("2001:db8::1", user="admin", frm={"here": route(host="gate.lan")}))


class ReachTest(unittest.TestCase):
    def test_local_prefix_is_sh_c(self):
        self.assertEqual(reach.prefix(MACHINES, "here", "here"), ["sh", "-c"])
        argv = reach.command(MACHINES, "here", "here", ["printf", "%s|", "a b", "it's"])
        self.assertEqual(argv[:2], ["sh", "-c"])
        out = subprocess.run(argv, stdout=subprocess.PIPE, universal_newlines=True).stdout
        self.assertEqual(out, "a b|it's|")

    def test_remote_prefix_is_ssh_without_command(self):
        prefix = reach.prefix(MACHINES, "here", "inner")
        self.assertEqual(prefix, ssh.command(MACHINES, "here", "inner", ["x"])[:-1])
        self.assertEqual(prefix[-1], "admin@10.9.9.5")
        self.assertEqual(reach.command(MACHINES, "here", "far", ["a", "b c"]),
                         ssh.command(MACHINES, "here", "far", ["a", "b c"]))

    def test_no_route(self):
        with self.assertRaises(Stop):
            reach.prefix(MACHINES, "here", "lonely")

    def test_remote_bin_goes_before_path_as_one_more_word(self):
        prefix = reach.prefix(MACHINES, "here", "tooled")
        self.assertEqual(prefix[:-1], ssh.base(MACHINES, "here", "tooled"))
        self.assertEqual(prefix[-1], 'PATH=\'/opt/x bin\':/usr/local/y:"$PATH"; export PATH;')
        # ssh 처럼 낱말을 빈칸으로 이어 셸에 넘기면, 그 셸은 문장 뒤의 한 줄을 늘린 PATH 로 돈다
        joined = " ".join(prefix[-1:] + [reach.line(["sh", "-c", 'printf "%s|" "$PATH" "$1"', "sh", "a b"])])
        env = dict(os.environ, PATH="/usr/bin:/bin")
        out = subprocess.run(["sh", "-c", joined], env=env, stdout=subprocess.PIPE,
                             universal_newlines=True).stdout
        self.assertEqual(out, "/opt/x bin:/usr/local/y:/usr/bin:/bin|a b|")

    def joined_run(self, shell, prefix, argv, env):
        """ssh 처럼 앞머리 뒤 낱말(대상 user@host 다음)을 빈칸으로 이어 그 셸에 넘긴다."""
        words = prefix[prefix.index("t@203.0.113.6") + 1:] + [reach.line(argv)]
        return subprocess.run([shell, "-c", " ".join(words)], env=env, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True)

    def shells(self):
        return [s for s in ("sh", "zsh", "bash") if shutil.which(s)]

    def test_remote_init_runs_first_then_bin_then_the_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            tools = os.path.join(tmp, "도구 '모음'")
            os.mkdir(tools)
            env_file = os.path.join(tools, "셸 환경.sh")
            with open(env_file, "w", encoding="utf-8") as f:
                f.write('PATH=%s:"$PATH"; export PATH\nTOOL_READY=yes; export TOOL_READY\n' % shlex.quote(tools))
            init = ". %s && test -n \"$TOOL_READY\"" % shlex.quote(env_file)
            machines = dict(MACHINES, tooled=box("203.0.113.6", user="t", frm={"here": route()},
                                                  bin=["/opt/x bin"], init=init))
            prefix = reach.prefix(machines, "here", "tooled")
            self.assertEqual(prefix[:-2], ssh.base(machines, "here", "tooled"))
            self.assertTrue(prefix[-2].startswith("eval " + shlex.quote(init) + " || "), prefix[-2])
            self.assertEqual(prefix[-1], 'PATH=\'/opt/x bin\':"$PATH"; export PATH;')
            argv = ["sh", "-c", 'printf "%s|" "$PATH" "$TOOL_READY" "$@"', "sh", "a b", "it's", "한글 \"x\""]
            env = dict(os.environ, PATH="/usr/bin:/bin")
            for shell in self.shells():
                with self.subTest(shell=shell):
                    done = self.joined_run(shell, prefix, argv, env)
                    self.assertEqual(done.returncode, 0, done.stderr)
                    self.assertEqual(done.stdout, "/opt/x bin:%s:/usr/bin:/bin|yes|a b|it's|한글 \"x\"|" % tools)

    def test_remote_init_failure_stops_before_the_line(self):
        env = dict(os.environ, PATH="/usr/bin:/bin")
        for init, code in (("false", 125), (". /없는/자리/셸 환경.sh", None)):
            machines = dict(MACHINES, tooled=box("203.0.113.6", user="t", frm={"here": route()}, init=init))
            prefix = reach.prefix(machines, "here", "tooled")
            for shell in self.shells():
                with self.subTest(init=init, shell=shell):
                    done = self.joined_run(shell, prefix, ["echo", "RAN"], env)
                    self.assertNotIn("RAN", done.stdout)
                    self.assertNotEqual(done.returncode, 0)
                    if code is not None or shell != "sh":
                        # sh 는 '.' 가 못 읽으면 그 자리에서 셸을 끝낸다(제 까닭을 표준 오류에) — 나머지는 우리 까닭으로 125
                        self.assertEqual(done.returncode, 125, done.stderr)
                        self.assertIn("tooled 기기의 init 이 실패했다", done.stderr)

    def test_init_with_newline_is_refused(self):
        for bad in ("a\nb", "a\rb"):
            machines = dict(MACHINES, tooled=box("203.0.113.6", user="t", frm={"here": route()}, init=bad))
            with self.subTest(bad=bad), self.assertRaises(Stop) as caught:
                reach.prefix(machines, "here", "tooled")
            self.assertIn("줄바꿈", str(caught.exception))

    def test_local_ignores_init(self):
        machines = dict(MACHINES, here=box("127.0.0.1", init="false"))
        self.assertEqual(reach.prefix(machines, "here", "here"), ["sh", "-c"])
        machines = dict(MACHINES, here=box("127.0.0.1", bin=["/opt/x"], init="false"))
        self.assertEqual(reach.prefix(machines, "here", "here"),
                         ["sh", "-c", 'PATH=/opt/x:"$PATH"; export PATH; eval "$1"', "sh"])

    def test_local_bin_keeps_the_promise(self):
        machines = dict(MACHINES, here=box("127.0.0.1", bin=["/opt/x bin", "/usr/local/y"]))
        prefix = reach.prefix(machines, "here", "here")
        self.assertEqual(prefix, ["sh", "-c", 'PATH=\'/opt/x bin\':/usr/local/y:"$PATH"; export PATH; eval "$1"',
                                  "sh"])
        env = dict(os.environ, PATH="/usr/bin:/bin")
        argv = reach.command(machines, "here", "here", ["sh", "-c", 'printf "%s|" "$PATH" "$@"; exit 3',
                                                        "sh", "a b", "it's"])
        done = subprocess.run(argv, env=env, stdout=subprocess.PIPE, universal_newlines=True)
        self.assertEqual((done.returncode, done.stdout), (3, "/opt/x bin:/usr/local/y:/usr/bin:/bin|a b|it's|"))
        line = "cd / && printf '%s' \"$PATH\""
        out = subprocess.run(prefix + [line], env=env, stdout=subprocess.PIPE, universal_newlines=True).stdout
        self.assertEqual(out, "/opt/x bin:/usr/local/y:/usr/bin:/bin")


class IdentityTest(unittest.TestCase):
    def test_one_match(self):
        machines = {"me": box("127.0.0.1"), "other": box("192.0.2.1")}
        self.assertEqual(identity.current(machines), "me")

    def test_no_match(self):
        with self.assertRaises(Stop) as caught:
            identity.current({"a": box("192.0.2.1"), "b": box("192.0.2.2")})
        self.assertIn("알 수 없다", str(caught.exception))

    def test_two_matches(self):
        with self.assertRaises(Stop) as caught:
            identity.current({"a": box("127.0.0.1"), "b": box("127.0.0.1")})
        self.assertIn("알 수 없다", str(caught.exception))


class EntryTest(unittest.TestCase):
    """입구(main.py)를 시험용 세팅 파일(STUDIO_SETTINGS)로 프로세스 실행."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        path = os.path.join(self.tmp.name, "studio.local.json")
        machines = {"me": box("127.0.0.1", path="/x"), "other": box("192.0.2.1", frm={})}
        write_settings(path, machines)
        self.env = dict(os.environ, STUDIO_SETTINGS=path)

    def tearDown(self):
        self.tmp.cleanup()

    def entry(self, *args):
        argv = [sys.executable, os.path.join(PACKAGE_DIR, "main.py")] + list(args)
        return subprocess.run(argv, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True)

    def test_whoami(self):
        done = self.entry("whoami")
        self.assertEqual((done.returncode, done.stdout), (0, "me\n"))

    def test_show_one_and_all(self):
        self.assertEqual(json.loads(self.entry("show", "me").stdout)["path"], "/x")
        self.assertEqual(sorted(json.loads(self.entry("show").stdout)), ["me", "other"])

    def test_show_one_adds_exec(self):
        done = self.entry("show", "me")
        value = json.loads(done.stdout)
        self.assertEqual((value["exec"], value["exec_error"]), (["sh", "-c"], None))
        self.assertNotIn("exec", json.loads(self.entry("show").stdout)["me"])

    def test_show_without_route_gives_null_and_reason(self):
        done = self.entry("show", "other")
        self.assertEqual(done.returncode, 0, done.stderr)
        value = json.loads(done.stdout)
        self.assertIsNone(value["exec"])
        self.assertIn("길이 없다", value["exec_error"])

    def test_show_when_current_unknown_gives_null_and_reason(self):
        write_settings(self.env["STUDIO_SETTINGS"], {"a": box("192.0.2.5"), "b": box("192.0.2.6")})
        done = self.entry("show", "a")
        self.assertEqual(done.returncode, 0, done.stderr)
        value = json.loads(done.stdout)
        self.assertIsNone(value["exec"])
        self.assertIn("알 수 없다", value["exec_error"])

    def test_run_here_passes_output_and_code(self):
        done = self.entry("run", "me", "--", sys.executable, "-c",
                          "import sys; print('out'); sys.stderr.write('err'); sys.exit(7)")
        self.assertEqual((done.returncode, done.stdout, done.stderr), (7, "out\n", "err"))

    def test_run_remote_finds_tools_through_init(self):
        """다른 기기의 비대화 셸(로그인 셸 환경 없음)에서도 init 이 잡은 도구를 찾는다 — 가짜 ssh 로."""
        fake = os.path.join(self.tmp.name, "가짜 bin")
        tools = os.path.join(self.tmp.name, "그 기기 도구")
        os.mkdir(fake)
        os.mkdir(tools)
        with open(os.path.join(fake, "ssh"), "w") as f:
            f.write('#!/bin/sh\n'
                    'while [ $# -gt 0 ]; do case "$1" in -F|-i|-p|-o) shift 2;; *@*) shift; break;; *) shift;; esac; done\n'
                    'exec env -i HOME="$HOME" PATH=/usr/bin:/bin sh -c "$*"\n')
        with open(os.path.join(tools, "node"), "w") as f:
            f.write('#!/bin/sh\nprintf "node|"; printf "%s|" "$@"\n')
        os.chmod(os.path.join(fake, "ssh"), 0o755)
        os.chmod(os.path.join(tools, "node"), 0o755)
        env_file = os.path.join(tools, "env.sh")
        with open(env_file, "w") as f:
            f.write('PATH=%s:"$PATH"; export PATH\n' % shlex.quote(tools))
        machines = {"me": box("127.0.0.1", path="/x"), "other": box("192.0.2.1", frm={"me": route()})}
        write_settings(self.env["STUDIO_SETTINGS"], machines)
        self.env["PATH"] = fake + os.pathsep + self.env["PATH"]
        done = self.entry("run", "other", "--", "node", "a b", "it's")
        self.assertNotEqual(done.returncode, 0)  # init 이 없으면 비대화 셸에서 못 찾는다
        machines["other"]["init"] = ". " + shlex.quote(env_file)
        write_settings(self.env["STUDIO_SETTINGS"], machines)
        done = self.entry("run", "other", "--", "node", "a b", "it's")
        self.assertEqual((done.returncode, done.stdout), (0, "node|a b|it's|"), done.stderr)

    def test_run_no_route_stops(self):
        done = self.entry("run", "other", "--", "hostname")
        self.assertEqual(done.returncode, 2)
        self.assertIn("길이 없다", done.stderr)


def git(cwd, *args):
    done = subprocess.run(["git", "-C", cwd] + list(args), stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, universal_newlines=True, env=GIT_ENV)
    if done.returncode != 0:
        raise AssertionError("git %s: %s" % (" ".join(args), done.stderr))
    return done.stdout


def unit(days="mon-sun", hours="00:00-24:00", count=2, only=None, firm=True):
    return {"days": days, "hours": hours, "count": count, "only": only, "firm": firm}


def mac(host, frm=None, via=None, units=None):
    value = box(host, frm=frm, via=via, path="/home/u/orca")
    value.update(kind="mac", use="리드 세션, 작업", units=units if units is not None else [unit()])
    return value


EDIT_MACHINES = {
    "me": mac("127.0.0.1", frm={"far": dict(route(), allow="문지기: 저장소 받기")},
              units=[unit(), unit(hours="02:00-05:00", count=0, firm=False)]),
    "gate": box("192.0.2.1", frm={"me": route(), "far": route()}),
    "inner": box("10.9.9.5", via="gate", frm={"me": route()}),
    "far": mac("192.0.2.2", frm={"me": route()},
               units=[unit(days="sat-sun", hours="06:00-08:00", only=["work"])]),
}

NEW = {"method": "ssh", "host": "192.0.2.9", "user": "admin", "port": 22, "via": "gate",
       "from": {"me": dict(route(), allow="검사만")}, "kind": "vm", "use": "새 기기",
       "path": "/home/admin", "bin": ["/usr/local/x/bin"], "init": ". ~/.x/env.sh",
       "units": [unit(only=["check", "work"])]}

GIT_ENV = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
               # 전역 설정을 지우면 git 이 커밋 이름을 추측해야 한다 — 맥은 추측하지만 메일 도메인 없는 리눅스는 멈춘다(검사 VM 실측)
               GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")


def dump(machines):
    return json.dumps(machines, ensure_ascii=False, indent=2) + "\n"


OTHERS = {"agents": {"agent-auth": {"tokens": {}}, "agent-home": {"git": {"name": "n", "email": "e"}}},
          "someone-else": {"x": [1, 2]}}


class EditTest(unittest.TestCase):
    """add·remove — 세팅 파일(git 저장소의 .claude/studio.local.json)에서 자기 칸만 고쳐 쓴다. 커밋하지 않는다."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = os.path.realpath(self.tmp.name)
        self.path = os.path.join(self.repo, ".claude", "studio.local.json")
        os.mkdir(os.path.dirname(self.path))
        git(self.repo, "init", "-q")
        git(self.repo, "config", "user.name", "t")
        git(self.repo, "config", "user.email", "t@example.com")
        with open(os.path.join(self.repo, ".gitignore"), "w") as f:
            f.write(".claude/*.local.json\n")
        with open(os.path.join(self.repo, "other.txt"), "w") as f:
            f.write("first\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "init")
        with open(os.path.join(self.repo, "other.txt"), "w") as f:
            f.write("changed\n")
        self.write(EDIT_MACHINES)
        self.env = {k: v for k, v in GIT_ENV.items() if k != "STUDIO_SETTINGS"}

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, machines):
        write_settings(self.path, machines, OTHERS)

    def text(self):
        with open(self.path, encoding="utf-8") as f:
            return f.read()

    def whole(self):
        return json.loads(self.text())

    def entry(self, *args, stdin=""):
        argv = [sys.executable, os.path.join(PACKAGE_DIR, "main.py")] + list(args)
        return subprocess.run(argv, env=self.env, input=stdin, cwd=self.repo, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True)

    def assert_written(self, machines):
        whole = self.whole()
        self.assertEqual(whole["place"]["machines"], machines)
        self.assertEqual(list(whole["place"]["machines"]), list(machines))
        self.assertEqual(whole["place"]["project"], {"repo": "r"})
        for key, value in OTHERS.items():
            self.assertEqual(whole[key], value)
        self.assertEqual(list(whole), ["place"] + list(OTHERS))
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o600)
        self.assertEqual(git(self.repo, "log", "--format=%s").split(), ["init"])
        self.assertEqual(git(self.repo, "status", "--porcelain").splitlines(), [" M other.txt"])
        self.assertEqual([n for n in os.listdir(os.path.dirname(self.path))], ["studio.local.json"])

    def assert_stopped(self, done, words):
        before = self.text()
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn(words, done.stderr)
        self.assertEqual(self.text(), before)
        self.assertEqual(git(self.repo, "log", "--format=%s").split(), ["init"])

    def test_add_from_stdin(self):
        done = self.entry("add", "new-box1", stdin=json.dumps(NEW))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout), {"added": "new-box1", "file": self.path})
        self.assert_written(dict(EDIT_MACHINES, **{"new-box1": NEW}))

    def test_add_from_file_keeps_key_order(self):
        shuffled = {key: NEW[key] for key in reversed(list(NEW))}
        source = os.path.join(self.tmp.name, "nb-input.json")
        with open(source, "w", encoding="utf-8") as f:
            json.dump(shuffled, f, ensure_ascii=False)
        done = self.entry("add", "nb", "--file", source)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(list(self.whole()["place"]["machines"]["nb"]), list(NEW))

    def test_add_from_worktree_writes_main_repo_file(self):
        tree = os.path.join(self.repo + "-wt")
        git(self.repo, "worktree", "add", "-q", "-b", "w", tree)
        self.addCleanup(shutil.rmtree, tree, True)
        argv = [sys.executable, os.path.join(PACKAGE_DIR, "main.py"), "add", "nb"]
        done = subprocess.run(argv, env=self.env, input=json.dumps(NEW), cwd=tree, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["file"], self.path)
        self.assertIn("nb", self.whole()["place"]["machines"])
        self.assertFalse(os.path.exists(os.path.join(tree, ".claude", "studio.local.json")))

    def test_add_keeps_mode_0600_even_if_loosened(self):
        os.chmod(self.path, 0o644)
        self.assertEqual(self.entry("add", "nb", stdin=json.dumps(NEW)).returncode, 0)
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o600)

    def bad(self, **changes):
        value = json.loads(json.dumps(NEW))
        for key, item in changes.items():
            if item is DROP:
                del value[key]
            else:
                value[key] = item
        return json.dumps(value)

    def test_add_stops(self):
        cases = [
            ("gate", json.dumps(NEW), "이미 있는"),
            ("Bad_Name", json.dumps(NEW), "이름 꼴"),
            ("x", "{nope", "JSON 이 아니다"),
            ("x", "[]", "JSON 객체가 아니다"),
            ("x", self.bad(extra=1), "모름: extra"),
            ("x", self.bad(port="22"), "port"),
            ("x", self.bad(port=True), "port"),
            ("x", self.bad(kind="pc"), "kind"),
            ("x", self.bad(path="rel/x"), "path"),
            ("x", self.bad(bin=DROP), "빠짐: bin"),
            ("x", self.bad(bin=None), "bin"),
            ("x", self.bad(bin="/usr/bin"), "bin"),
            ("x", self.bad(bin=["rel/bin"]), "bin"),
            ("x", self.bad(bin=["/a:/b"]), "bin"),
            ("x", self.bad(bin=[1]), "bin"),
            ("x", self.bad(init=DROP), "빠짐: init"),
            ("x", self.bad(init=""), "init"),
            ("x", self.bad(init=1), "init"),
            ("x", self.bad(init=". a\n. b"), "init"),
            ("x", self.bad(init=". a\r"), "init"),
            ("x", self.bad(via="nowhere"), "via"),
            ("x", self.bad(**{"from": {"nowhere": route()}}), "from.nowhere"),
            ("x", self.bad(**{"from": {"x": route()}}), "from.x"),
            ("x", self.bad(**{"from": {"me": {"key": "k", "host": None, "port": None}}}), "빠짐: allow"),
            ("x", self.bad(**{"from": {"me": dict(route(), port="22")}}), "port"),
            ("x", self.bad(units=[{"days": "mon-sun", "hours": "00:00-24:00", "count": 1,
                                   "only": None}]), "빠짐: firm"),
            ("x", self.bad(units=[unit(hours="9-18")]), "hours"),
            ("x", self.bad(units=[unit(hours="25:00-26:00")]), "hours"),
            ("x", self.bad(units=[unit(days="weekday")]), "days"),
            ("x", self.bad(units=[unit(count="2")]), "count"),
            ("x", self.bad(units=[unit(only="work")]), "only"),
            ("x", self.bad(units=[unit(firm="yes")]), "firm"),
            ("x", self.bad(units={}), "units"),
        ]
        for name, stdin, words in cases:
            with self.subTest(name=name, words=words, stdin=stdin):
                self.assert_stopped(self.entry("add", name, stdin=stdin), words)

    def test_add_without_units_passes(self):
        """units 는 선택 칸 — 없어도 받고, 있으면 꼴을 본다(test_add_stops)."""
        value = json.loads(self.bad(units=DROP))
        done = self.entry("add", "nb", stdin=json.dumps(value))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assert_written(dict(EDIT_MACHINES, nb=value))

    def test_remove_drops_routes_from_others(self):
        done = self.entry("remove", "far")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout), {"removed": "far",
                                                   "routes_removed": ["me.from.far", "gate.from.far"],
                                                   "file": self.path})
        expected = json.loads(json.dumps(EDIT_MACHINES))
        del expected["far"]
        del expected["me"]["from"]["far"]
        del expected["gate"]["from"]["far"]
        self.assert_written(expected)

    def test_remove_stops(self):
        self.assert_stopped(self.entry("remove", "nowhere"), "설정에 없는 기기")
        self.assert_stopped(self.entry("remove", "gate"), "inner")
        self.assert_stopped(self.entry("remove", "me"), "지금 기기는 뺄 수 없다")

    def test_remove_stops_when_current_unknown(self):
        machines = json.loads(json.dumps(EDIT_MACHINES))
        machines["me"]["host"] = "192.0.2.7"
        self.write(machines)
        self.assert_stopped(self.entry("remove", "far"), "알 수 없다")

    def test_write_failure_leaves_file(self):
        folder = os.path.dirname(self.path)
        os.chmod(folder, 0o500)
        try:
            self.assert_stopped(self.entry("add", "nb", stdin=json.dumps(NEW)), "쓰지 못했다")
        finally:
            os.chmod(folder, 0o700)
        self.assertEqual(os.listdir(folder), ["studio.local.json"])

    def test_missing_section_stops(self):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(OTHERS, f)
        self.assert_stopped(self.entry("add", "nb", stdin=json.dumps(NEW)), "place.machines 칸이 없다")
        self.assert_stopped(self.entry("show"), "config example")


class FindTest(unittest.TestCase):
    """세팅 파일 찾기 — STUDIO_SETTINGS, 아니면 지금 자리가 든 git 저장소의 본 저장소 자리."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.top = os.path.realpath(self.tmp.name)
        self.repo = os.path.join(self.top, "repo")
        os.makedirs(os.path.join(self.repo, ".claude"))
        git(self.repo, "init", "-q")
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "init")
        self.tree = os.path.join(self.top, "repo-wt")
        git(self.repo, "worktree", "add", "-q", "-b", "w", self.tree)
        self.path = os.path.join(self.repo, ".claude", "studio.local.json")
        write_settings(self.path, {"me": box("127.0.0.1")})
        self.env = {k: v for k, v in GIT_ENV.items() if k != "STUDIO_SETTINGS"}
        self.env["GIT_CEILING_DIRECTORIES"] = self.top

    def tearDown(self):
        self.tmp.cleanup()

    def entry(self, cwd, *args, **env):
        argv = [sys.executable, os.path.join(PACKAGE_DIR, "main.py")] + list(args)
        return subprocess.run(argv, env=dict(self.env, **env), cwd=cwd, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True)

    def test_main_repo_and_worktree_read_the_same_file(self):
        for cwd in (self.repo, os.path.join(self.repo, ".claude"), self.tree):
            with self.subTest(cwd=cwd):
                done = self.entry(cwd, "show")
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(sorted(json.loads(done.stdout)), ["me"])

    def test_env_wins_and_does_not_fall_back(self):
        other = os.path.join(self.top, "other.json")
        write_settings(other, {"them": box("192.0.2.3")})
        self.assertEqual(sorted(json.loads(self.entry(self.tree, "show", STUDIO_SETTINGS=other).stdout)), ["them"])
        missing = os.path.join(self.top, "missing.json")
        done = self.entry(self.tree, "show", STUDIO_SETTINGS=missing)
        self.assertEqual(done.returncode, 2)
        self.assertIn("STUDIO_SETTINGS 가 가리키는 세팅 파일이 없다: " + missing, done.stderr)
        self.assertIn("settings 스킬", done.stderr)

    def test_no_file_in_main_repo_stops(self):
        os.unlink(self.path)
        done = self.entry(self.tree, "show")
        self.assertEqual(done.returncode, 2)
        self.assertIn("세팅 파일이 없다: " + self.path, done.stderr)
        self.assertIn("본 저장소 " + self.repo, done.stderr)
        self.assertIn("place 플러그인의 settings 스킬", done.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.tree, ".claude", "studio.local.json")))

    def test_outside_git_stops(self):
        outside = os.path.join(self.top, "loose")
        os.makedirs(outside)
        done = self.entry(outside, "whoami")
        self.assertEqual(done.returncode, 2)
        self.assertIn("git 저장소 안이 아니다", done.stderr)
        self.assertIn("settings 스킬", done.stderr)

    def test_not_json_stops(self):
        with open(self.path, "w") as f:
            f.write("{nope\n")
        done = self.entry(self.repo, "show")
        self.assertEqual(done.returncode, 2)
        self.assertIn("JSON 이 아니다", done.stderr)


class ConfigCommandTest(unittest.TestCase):
    """config example·check — 이 패키지 칸만 안내하고 검사한다."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "studio.local.json")
        self.env = dict(GIT_ENV, STUDIO_SETTINGS=self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def entry(self, *args):
        argv = [sys.executable, os.path.join(PACKAGE_DIR, "main.py")] + list(args)
        return subprocess.run(argv, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True)

    def test_example_is_only_this_section_with_placeholders(self):
        done = self.entry("config", "example")
        self.assertEqual(done.returncode, 0, done.stderr)
        value = json.loads(done.stdout)
        self.assertEqual(list(value), ["place"])
        self.assertEqual(list(value["place"]), ["machines"])
        (name, machine), = value["place"]["machines"].items()
        self.assertEqual(list(machine), KEYS)
        self.assertTrue(name.startswith("<") and machine["host"].startswith("<"))

    def test_skeleton_is_this_section_without_values(self):
        """config skeleton — 세팅 파일이 없을 때 agent adopt 가 만드는 빈 뼈대의 이 칸(칸 자리만, 값 없음). 세팅 파일을 읽지 않는다."""
        done = self.entry("config", "skeleton")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout), {"place": {"machines": {}}})
        self.assertFalse(os.path.exists(self.path))
        with open(self.path, "w") as f:
            json.dump(json.loads(done.stdout), f)
        done = self.entry("config", "check")  # 뼈대는 오류로 죽지 않고 "채워라"(1)
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn("기기가 하나도 없다", done.stdout)

    def test_check_good(self):
        write_settings(self.path, EDIT_MACHINES, OTHERS)
        done = self.entry("config", "check")
        self.assertEqual(done.returncode, 0, done.stdout)
        report = json.loads(done.stdout)
        self.assertEqual((report["ok"], report["problems"], report["current"]), (True, [], "me"))
        self.assertEqual((report["file"], report["section"]), (self.path, "place.machines"))

    def test_check_reports_missing_and_bad(self):
        machines = json.loads(json.dumps(EDIT_MACHINES))
        del machines["gate"]["init"]
        machines["far"]["port"] = "22"
        machines["Bad"] = machines.pop("inner")
        write_settings(self.path, machines)
        done = self.entry("config", "check")
        self.assertEqual(done.returncode, 1)
        problems = json.loads(done.stdout)["problems"]
        self.assertEqual(len(problems), 3, problems)
        joined = "\n".join(problems)
        for words in ("빠짐: init", "far.port", "이름 꼴"):
            self.assertIn(words, joined)

    def test_check_good_without_units(self):
        """units 는 선택 칸 — 어느 기기에 없어도 check 는 통과한다."""
        machines = json.loads(json.dumps(EDIT_MACHINES))
        del machines["gate"]["units"]
        del machines["me"]["units"]
        write_settings(self.path, machines, OTHERS)
        done = self.entry("config", "check")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertEqual(json.loads(done.stdout)["problems"], [])

    def test_check_without_section_or_file(self):
        with open(self.path, "w") as f:
            json.dump(OTHERS, f)
        done = self.entry("config", "check")
        self.assertEqual(done.returncode, 2)
        self.assertIn("place.machines 칸이 없다", done.stderr)
        os.unlink(self.path)
        self.assertEqual(self.entry("config", "check").returncode, 2)
        self.assertEqual(self.entry("config", "nope").returncode, 2)


class IndependenceTest(unittest.TestCase):
    """세팅 찾기 코드는 이 패키지 안에 따로 둔다 — 다른 패키지·플러그인의 코드를 불러 쓰지 않고 남의 칸을 모른다."""

    def sources(self):
        paths = [os.path.join(PACKAGE_DIR, "main.py")]
        for sub in ("commands", "libs"):
            folder = os.path.join(PACKAGE_DIR, sub)
            paths += [os.path.join(folder, n) for n in sorted(os.listdir(folder)) if n.endswith(".py")]
        for path in paths:
            with open(path, encoding="utf-8") as f:
                yield os.path.relpath(path, PACKAGE_DIR), f.read()

    def test_settings_code_is_its_own(self):
        from machines.libs import settings
        self.assertEqual(settings.KEYS, ("place", "machines"))
        pattern = re.compile(r"importlib|\.\./|packages/|plugins/|project|agent-auth|agent-home|tokens")
        for name, text in self.sources():
            self.assertIsNone(pattern.search(text), name)
            paths = re.findall(r"sys\.path\.[a-z]+\([^)]*\)", text)
            self.assertEqual(paths, ["sys.path.insert(0, SCRIPTS)"] if name == "main.py" else [], name)
            for line in text.splitlines():
                if line.startswith(("import ", "from ")):
                    self.assertRegex(line, r"^(import (json|os|re|shlex|socket|subprocess|sys|tempfile)$"
                                           r"|from (libs|machines)[ .])", name)

    def test_no_save_or_commit(self):
        self.assertFalse(os.path.exists(os.path.join(PACKAGE_DIR, "libs", "save.py")))
        for name, text in self.sources():
            self.assertNotRegex(text, r"\bcommit\b", name)


DROP = object()


if __name__ == "__main__":
    unittest.main()
