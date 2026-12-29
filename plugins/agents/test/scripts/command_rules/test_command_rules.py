"""명령 규칙(command_rules — libs/cmdrules.py, 훅 pre-tool, config) 시험.

예시 설정은 규칙 셋 하나다(시험 안에서만 example-repo 낱말을 쓴다):
  1 Gradle 데몬 전체 끄기 — deny, ssh 너머도
  3 orca 로 세션끼리 메시지 — deny, 예외 표지 ORCA_KEYS=1, ssh 너머는 통과
  5 단위 잠금 — (가) wrap pytest-wide, (나) protect 잠금 칸
잠금 스크립트·잠금 칸은 임시 자리(임시 HOME 아래 ~/tools/run-lock.sh, 임시 폴더의 칸)다.
"""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
SCRIPTS = os.path.join(PLUGIN_DIR, "src", "scripts")
PACKAGE_DIR = os.path.join(SCRIPTS, "command_rules")
ENTRY = os.path.join(PACKAGE_DIR, "main.py")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

from command_rules.libs import cmdrules  # noqa: E402

TAG = "[agents command-rules]"
NEW = ("agents", "command-rules")  # 세팅의 이 패키지 칸
OLD = ("tools", "guard")  # 옛 칸 — 0.9.0 한 판만 읽었다, 이제 config check 가 남은 것을 짚기만 한다
MOVED = ("coding-tools", "guard")  # 옛 칸을 통째로 옮긴 칸 — 위와 같다

LOCK = "zsh ~/tools/run-lock.sh"
QUIET = "sh .agents/skills/quiet-run/quiet-run.sh"
SEND = "orca terminal send --terminal t1 --text hi --enter"

GRADLE_MSG = ("Gradle 데몬 전체 정지(gradlew --stop, pkill/killall …Gradle)는 금지다. 다른 세션의 빌드가 끊긴다. "
              "정리는 자기 작업본 pid만 kill한다.")
_OPTS = r"\s+-\S+(?:\s+(?!send(?:\s|$)|dispatch(?:\s|$))[^-\s]\S*)?"
ORCA_ARGS = r"(?:^|\s)(?:terminal(?:%s)*\s+send|orchestration(?:%s)*\s+(?:send|dispatch))(?:\s|$)" % (_OPTS, _OPTS)
ORCA_MSG = ("같은 기기 세션에 orca 로 메시지를 보내지 않는다 — SendMessage(to: \"uds:/tmp/cc-socks/<pid>.sock\")로 보낸다. "
            "pid 찾기: /tmp/cc-socks/*.sock 의 pid 를 ps eww 로 보고 상대 홈(CLAUDE_CONFIG_DIR)으로 고른다. 다른 기기는 ssh 너머로, "
            "메시지가 아닌 키 입력(/exit·세션 켜기)과 소켓이 없는 상대(Codex)는 앞에 ORCA_KEYS=1 을 붙인다.")
PYTEST_MSG = ("시험 파일 전체·폴더·대상 없는 pytest와 병렬 되풀이는 단위 잠금 안에서 돈다 — "
              "`zsh ~/tools/run-lock.sh <이름> <그 명령>`. 잠금 밖은 이름으로 좁힌 실행(`-k <식>`이나 `<파일>::<이름>`)만.")
SLOT_MSG = "잠금 칸은 손대지 않는다 — 죽은 칸은 잠금 스크립트가 스스로 치운다."


def project_rules():
    """example-repo 1·3·5 를 옮긴 프로젝트 규칙(.agents/guard/rules.json 의 꼴)."""
    return {"rules": [
        {"name": "gradle-daemon-stop", "deny": {"names": ["gradlew", "gradle"], "args": r"(?:^|\s)--stop(?:\s|=|$)"},
         "remote": True, "message": GRADLE_MSG},
        {"name": "gradle-daemon-kill", "deny": {"names": ["pkill", "killall"], "args": "(?i)gradle"},
         "remote": True, "message": GRADLE_MSG},
        {"name": "orca-message", "deny": {"names": ["orca"], "args": ORCA_ARGS}, "unless": ["ORCA_KEYS=1"],
         "message": ORCA_MSG},
        {"name": "unit-lock-pytest", "wrap": {"kind": "pytest-wide", "with": "@lock_script"}, "message": PYTEST_MSG},
        {"name": "unit-lock-slots", "protect": {"paths": ["@lock_slots", "$RUN_LOCK_BASE"]}, "message": SLOT_MSG},
    ]}


class Env(unittest.TestCase):
    """임시 HOME(잠금 스크립트를 둔다)·임시 잠금 칸 자리·RUN_LOCK_BASE 없음."""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = os.path.join(self.tmp, "home")
        os.makedirs(os.path.join(self.home, "tools"))
        with open(os.path.join(self.home, "tools", "run-lock.sh"), "w") as f:
            f.write("#!/bin/sh\nexec \"$@\"\n")
        self.slots = os.path.join(self.tmp, "example-repo-run.slots")  # 만들지 않는다 — 글로만 쓴다
        self.cwd = os.path.join(self.tmp, "work")
        os.makedirs(self.cwd)
        self.saved = dict((k, os.environ.get(k)) for k in ("HOME", "RUN_LOCK_BASE", "ORCA_KEYS", "STUDIO_SETTINGS",
                                                            "CLAUDE_PROJECT_DIR"))
        self.addCleanup(self._restore)
        os.environ["HOME"] = self.home
        os.environ["STUDIO_SETTINGS"] = os.path.join(self.tmp, "none.json")  # 진짜 세팅 파일을 읽지 않는다
        os.environ.pop("RUN_LOCK_BASE", None)
        os.environ.pop("ORCA_KEYS", None)
        os.environ.pop("CLAUDE_PROJECT_DIR", None)  # 세션이 시작한 자리 — 시험마다 필요한 것만 둔다
        self.paths = {"lock_script": "~/tools/run-lock.sh", "lock_slots": self.slots}
        self.rules, problems = cmdrules.merge(project_rules()["rules"], [], self.paths)
        self.assertEqual(problems, [])
        self.assertEqual([r["name"] for r in self.rules], [r["name"] for r in project_rules()["rules"]])

    def _restore(self):
        for key, value in self.saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def r(self, cmd, rules=None):
        return cmdrules.judge(cmd, self.cwd, self.rules if rules is None else rules)

    def only(self, name):
        return [r for r in self.rules if r["name"] == name]


# ── 1. Gradle 데몬 전체 끄기(block-gradle-stop.sh 6행의 정규식과 그 시험 HookTest.test_gradle_unchanged) ──

class GradleStopTest(Env):
    BLOCKED = ("./gradlew --stop", "pkill -f GradleDaemon",  # HookTest 의 둘
               "gradle --stop", "./gradlew -q --stop", "/x/y/gradlew --stop", "gradlew --stop", "pkill -9 -f gradle",
               "killall gradle", "killall java Gradle", "pkill -f org.gradle.launcher.daemon.bootstrap.GradleDaemon",
               "cd x && ./gradlew --stop", "sh -c './gradlew --stop'", "echo $(./gradlew --stop)",
               "ssh machine-b './gradlew --stop'", "ssh -o BatchMode=yes machine-b 'pkill -f GradleDaemon'",
               f"{LOCK} t ./gradlew --stop", f"{QUIET} n ./gradlew --stop", "nohup ./gradlew --stop &")
    PASSED = ("./gradlew --version", "ls",  # HookTest 의 통과 둘(셋째 ./gradlew test 감싸기는 이번 대상 아님 — 아래)
              f"{QUIET} n {LOCK} t ./gradlew test", "./gradlew test", "./gradlew test --stop-on-first-failure",
              "echo './gradlew --stop'", "git commit -m 'gradlew --stop 막음'", "grep -rn 'pkill gradle' .",
              "pkill -f my-server", "kill 1234", "cat <<'E'\n./gradlew --stop\nE")

    def test_blocked(self):
        for cmd in self.BLOCKED:
            with self.subTest(cmd=cmd):
                why = self.r(cmd)
                self.assertIsNotNone(why)
                self.assertIn("Gradle 데몬 전체 정지", why)

    def test_passed(self):
        for cmd in self.PASSED:
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.r(cmd))


# ── 3. orca 메시지(test_guard_bash.py 의 orca_reason 사례) ─────────────────────────────────

class OrcaTest(Env):
    """B124OrcaTest — 명령 자리의 orca 메시지(terminal send·orchestration send·dispatch)를 막는다.
    ssh 너머·앞 지정 ORCA_KEYS=1은 둔다. echo·따옴표 안 글·heredoc 본문은 명령이 아니다."""

    def test_single_quoted_backticks_are_text(self):
        self.assertIsNone(self.r("sed -i '' '147s/x `orca terminal send`로/y/' f"))
        self.assertIsNone(self.r("grep -n '$(orca terminal send --text x)' f"))
        self.assertIsNotNone(self.r('echo "`orca terminal send --text x`"'))

    BLOCKED = (SEND, f"~/.local/bin/{SEND}", f"/home/x/.local/bin/{SEND}", "orca --json terminal send --terminal t --text hi",
               "orca orchestration send --to x --text hi", "orca orchestration dispatch --terminal t --task x",
               f"echo a && {SEND}", f"echo a; {SEND}", f"true || {SEND}", f"({SEND})", f"{{ {SEND}; }}",
               f"for i in 1; do {SEND}; done", f"if true; then {SEND}; fi", f"echo t | xargs {SEND}",
               f"env {SEND}", f"command {SEND}", f"nohup {SEND} &", f"timeout 10 {SEND}", f"exec {SEND}",
               f"sh -c '{SEND}'", f'bash -c "{SEND}"', f"zsh -lc '{SEND}'", f"eval {SEND}", f"eval '{SEND}'",
               f"echo $({SEND})", f"x=`{SEND}`", f"cat <<E\n$({SEND})\nE",
               f"caffeinate -i {SEND}", f"sh .agents/skills/quiet-run/quiet-run.sh n {SEND}", f"env -S '{SEND}'",
               f"bash <<'E'\n{SEND}\nE", f"sh <<< '{SEND}'", f"find . -maxdepth 0 -exec {SEND} \\;",
               f"ORCA_KEYS=0 {SEND}", f"echo ORCA_KEYS=1; {SEND}", f"ORCA_KEYS=1 echo x; {SEND}",
               f"ssh machine-b x; {SEND}", f"git commit -m x && {SEND}",
               "orca terminal --terminal t send --text hi", "orca terminal --worktree path:/x send --text hi",
               "orca terminal --json send --text hi", "orca orchestration --to x send --text hi",
               f"ORCA_KEYS=1 echo x && sh -c '{SEND}'", f"caffeinate -i {SEND} && ssh machine-b x")
    PASSED = ("orca terminal read --terminal t --screen", "orca terminal list --json", "orca terminal wait --terminal t --for tui-idle",
              "orca terminal create --worktree path:/x --title y --json", "orca terminal close --terminal t", "orca status",
              "orca terminal read --terminal send", "orca --help",
              f"echo {SEND}", f"echo '{SEND}'", f"printf '%s\\n' '{SEND}'", f"git commit -m '{SEND} 막음'",
              "grep -rn 'orca terminal send' .", f"cat <<'E'\n{SEND}\nE", f"cat <<E\n{SEND}\nE", f"cat <<'E'\n$({SEND})\nE",
              f"sh -c 'echo {SEND}'", f"python3 -c 'print(\"{SEND}\")'", "# orca terminal send",
              f"ssh machine-b '{SEND}'", f"ssh machine-b {SEND}", f'ssh -o BatchMode=yes machine-b "{SEND}"',
              f"ssh -o BatchMode=yes machine-b \"zsh -lic '{SEND}'\"",
              f"ORCA_KEYS=1 {SEND}", f"env ORCA_KEYS=1 {SEND}", f"export ORCA_KEYS=1; {SEND}", f"ORCA_KEYS=1; {SEND}",
              "ORCA_KEYS=1 orca terminal send --terminal t --text /exit --enter", "ls; echo ok",
              f"ORCA_KEYS=1 zsh -lic '{SEND}'", f"ORCA_KEYS=1 sh -c '{SEND}'",
              f"caffeinate -i ssh machine-b {SEND}", f"sh .agents/skills/quiet-run/quiet-run.sh n ssh machine-b {SEND}",
              "orca terminal read --terminal send --screen")

    def test_blocks_message_commands(self):
        for cmd in self.BLOCKED:
            with self.subTest(cmd=cmd):
                self.assertTrue(self.r(cmd), cmd)

    def test_passes_non_message_and_text(self):
        for cmd in self.PASSED:
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.r(cmd), cmd)

    def test_script_file_body_is_seen(self):
        path = os.path.join(self.cwd, "s.sh")
        with open(path, "w") as f:
            f.write(f"#!/bin/sh\n{SEND}\n")
        for cmd in ("sh s.sh", f"bash {path}", "source s.sh", f". {path}"):
            with self.subTest(cmd=cmd):
                self.assertTrue(self.r(cmd), cmd)

    def test_message_carries_configured_text(self):
        msg = self.r(SEND)
        for word in ("SendMessage", "uds:/tmp/cc-socks/", "/tmp/cc-socks/*.sock", "CLAUDE_CONFIG_DIR", "ORCA_KEYS=1", "ssh",
                     "terminal send", "orca-message"):
            self.assertIn(word, msg)
        self.assertIn("orchestration send", self.r("orca orchestration send --to x"))

    def test_unsplittable_blocks(self):
        self.assertTrue(self.r("orca terminal send 'x"))
        self.assertIsNone(self.r("echo 'x"))  # 규칙 낱말이 없으면 둔다(셸도 돌리지 못한다)


class OrcaHeredocTest(Env):
    """B236HeredocSubTest·B247NestedSubTest·B249(파이프 셸·만든 스크립트)의 orca 사례."""

    def bodies(self, inner):
        return (f"cat <<E\nit's $({inner})\nE", f"cat <<E\nit's `{inner}`\nE", f"cat <<-E\n\tdon't\n\t$({inner})\n\tE",
                f"cat > /tmp/f <<EOF\nwon't\n$({inner})\nEOF", f"git commit -F - <<E\nit's\n`{inner}`\nE")

    def test_blocks_after_apostrophe(self):
        for cmd in self.bodies(SEND):
            with self.subTest(cmd=cmd):
                self.assertTrue(self.r(cmd), cmd)

    def test_text_bodies_pass(self):
        for cmd in (f"cat <<'E'\nit's $({SEND})\nE", f"cat <<\"E\"\nit's `{SEND}`\nE", f"cat <<E\nit's \\$({SEND})\nE",
                    f"cat <<E\nit's {SEND}\nE", f"cat <<E\nit's \\`{SEND}\\`\nE"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.r(cmd), cmd)

    def test_unterminated_body_is_seen(self):
        for cmd in (f"cat <<E\n$({SEND})", f"cat <<E\nit's $({SEND})", f"cat <<-E\n\tdon't\n\t`{SEND}`"):
            with self.subTest(cmd=cmd):
                self.assertTrue(self.r(cmd), cmd)

    def test_after_terminator_not_hidden(self):
        for cmd in (f'cat <<E\nit\'s\nE\necho "x $({SEND})"', f"cat <<E\nit's\nE\necho `{SEND}`",
                    f'cat <<-E\n\tdon\'t\n\tE\necho "`{SEND}`" | wc -c', f"cat <<E\nit's\nE\nls; x=$({SEND})"):
            with self.subTest(cmd=cmd):
                self.assertTrue(self.r(cmd), cmd)

    def test_quoted_heredoc_word_is_text(self):
        for cmd in (f'echo "a <<E"\n$({SEND})', f"echo 'x <<E'\n`{SEND}`"):
            with self.subTest(cmd=cmd):
                self.assertTrue(self.r(cmd), cmd)
        self.assertIsNone(self.r(f"cat <<'E'\nit's $({SEND})"))

    def nested(self, inner):
        return (f'echo "$({inner} $(echo x))"', f'echo "$( ({inner}) )"', f'echo "$(case x in a) {inner};; esac)"',
                f'echo "$(case x in (a) {inner};; esac)"', f'x="$(echo "$(true)" ; {inner})"', f'echo "$(echo ")" ; {inner})"',
                f'echo "$(echo a # )\n{inner})"', f'echo "$({inner}', f'echo "$(echo \\) ; {inner})"')

    def test_blocks_nested_in_quotes(self):
        for cmd in self.nested(SEND):
            with self.subTest(cmd=cmd):
                self.assertTrue(self.r(cmd), cmd)

    def test_prefix_marks_kept_on_piped_shell(self):
        self.assertIsNone(self.r("cat <<'E' | ORCA_KEYS=1 sh\norca terminal send --terminal t --text x\nE"))
        self.assertTrue(self.r("cat <<'E' | sh\norca terminal send --terminal t --text x\nE"))

    def test_piped_bodies(self):  # B249PipedHeredocTest.piped 의 꼴들 — 파이프로 셸에 넘긴 heredoc 본문
        body = "orca terminal send --terminal t --text x"
        for cmd in (f"cat <<'E' | sh\n{body}\nE", f"cat <<E | bash -s a b\n{body}\nE", f"cat <<'E' | tr a a | sh\n{body}\nE",
                    f"cat <<'E' |& zsh -\n{body}\nE", f"tee /dev/null <<'E' | sh\n{body}\nE",
                    f"{{ cat <<'E'; }} | sh\n{body}\nE", f"(cat <<'E') | sh\n{body}\nE",
                    f"cat <<'E' | bash /dev/stdin\n{body}\nE", f"cat <<'E' | sh /dev/fd/0 a\n{body}\nE"):
            with self.subTest(cmd=cmd):
                self.assertTrue(self.r(cmd), cmd)

    def made(self, body):
        f = os.path.join(self.cwd, "run.sh")
        return (f"tee {f} <<'E' >/dev/null\n{body}\nE\nsh {f}", f"cat > {f} <<'E'\n{body}\nE\nbash {f}",
                f"cat <<'E' > {f} && . {f}\n{body}\nE")

    def test_sees_made_script(self):
        for cmd in self.made("orca terminal send --terminal t --text x"):
            with self.subTest(cmd=cmd):
                self.assertTrue(self.r(cmd), cmd)
        for cmd in self.made("echo ok"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.r(cmd), cmd)


# ── 5 (가). 단위 잠금 밖 무거운 pytest(test_lock_guard.py PytestReasonTest) ────────────────

class PytestWideTest(Env):
    BLOCKED = (
        "pytest tests/test_x.py",
        "pytest",
        "pytest -q",
        "python3 -m pytest plugins/coding-tools/test",
        "python -m pytest tests/",
        ".agents/tools/.venv/py314/bin/python -m pytest -p no:cacheprovider --import-mode=importlib plugins/coding-tools/test/scripts/guard",
        "/usr/bin/python3 -I -m pytest tests/test_a.py",
        "cd /home/x/repo && pytest tests/test_a.py -q",
        "bash -c 'pytest tests/'",
        "zsh -lc 'cd /x && python3 -m pytest tests/test_a.py'",
        "pytest -m slow tests/x.py",
        "pytest tests/a.py::T::t tests/b.py",
        "nohup python3 -m pytest tests/ > /tmp/log 2>&1 &",
        "echo $(pytest tests/)",
        "py.test tests/",
        "uv run pytest tests/",
        "env PYTHONPATH=. pytest tests/",
        "timeout 600 pytest tests/a.py",
        f"{QUIET} t pytest tests/",
        "pytest -n 8 tests/a.py::T::t",
        "zsh ~/elsewhere/run-lock.sh t pytest tests/",
    )
    PARALLEL = (
        "for i in 1 2 3 4; do pytest t.py::T::test_a & done; wait",
        "pytest a.py::T::t & pytest b.py::U::u & wait",
        "seq 8 | xargs -P 8 -I{} pytest a.py::T::t",
        "seq 8 | xargs -P8 -n1 python3 -m pytest a.py::T::t",
        "while true; do python3 -m pytest a.py::T::t & done",
        "for i in 1 2; do bash -c 'pytest a.py::T::t' & done; wait",
    )
    PASSED = (
        f"{LOCK} kit-test pytest tests/",
        f"{LOCK} kit-test python3 -m pytest tests/",
        f"{LOCK} kit-test .agents/tools/.venv/py314/bin/python -m pytest plugins/tools/test",
        f"{QUIET} t {LOCK} t pytest tests/",
        f"{LOCK} t sh -c 'for i in 1 2; do pytest a.py & done; wait'",
        f"{LOCK} t sh -c 'seq 4 | xargs -P 4 -I{{}} pytest a.py'",
        "pytest -k 'lock and not slow' tests/test_x.py",
        "pytest -kfoo tests/",
        "python3 -m pytest -k test_one",
        "pytest tests/test_x.py::T::test_a -q",
        "python3 -m pytest tests/a.py::T::t tests/b.py::U::u",
        "pytest -p no:cacheprovider tests/a.py::T::t > /tmp/out.txt 2>&1",
        "ssh machine-b 'cd ~/x && pytest tests/'",
        "ssh -o BatchMode=yes machine-b 'for i in 1 2; do pytest a.py & done'",
        "echo pytest tests/",
        "grep -rn pytest .",
        "pip install pytest",
        "pytest --version",
        "python3 -m pytest --help",
        "for i in 1 2 3; do pytest a.py::T::t; done",
        "pytest a.py::T::t &",
        "python3 -m unittest discover -s tests",
        "python3 tests/run_all.py",
        "git commit -m 'pytest 고침'",
    )

    def test_blocked(self):
        for cmd in self.BLOCKED:
            with self.subTest(cmd=cmd):
                why = self.r(cmd)
                self.assertIsNotNone(why)
                self.assertIn("run-lock.sh", why)

    def test_parallel_blocked(self):
        for cmd in self.PARALLEL:
            with self.subTest(cmd=cmd):
                why = self.r(cmd)
                self.assertIsNotNone(why)
                self.assertIn("병렬", why)

    def test_passed(self):
        for cmd in self.PASSED:
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.r(cmd))


# ── 5 (나). 잠금 칸 손대기(test_lock_guard.py SlotReasonTest) ─────────────────────────────

class ProtectTest(Env):
    def cases(self):
        slots = self.slots
        # 원래 사례 'rm -rf /private/tmp/…' — 칸을 실제 경로와 다른 꼴로 적은 것(macOS 임시 폴더는 /private 를 뗀 꼴도 같은 자리)
        other = slots[len("/private"):] if slots.startswith("/private/") else slots
        blocked = (
            f"rm {slots}/slot2/owner",
            f"rmdir {slots}/slot2",
            f"rm {slots}/slot2/owner && rmdir {slots}/slot2",
            f"rm -rf {other}/slot1",
            f"mv {slots}/slot1 /tmp/x",
            f"echo 'x pid=1' > {slots}/slot1/owner",
            f"echo x >> {slots}/slot1/owner",
            f"touch {slots}/slot3",
            f"chmod 000 {slots}/slot1",
            f"mkdir {slots}/slot1",
            f"cp /tmp/o {slots}/slot1/owner",
            f"B={slots}; rm -r $B/slot1",
            'rm -rf "$RUN_LOCK_BASE/slot1"',
            "rm -rf ${RUN_LOCK_BASE}/slot1",
            f"find {slots} -name owner -delete",
            f"find {slots} -name owner -exec rm {{}} +",
            f"ls -d {slots}/slot* | xargs rm -rf",
            f"bash -c 'rm {slots}/slot1/owner'",
            f"cd {slots} && rm slot1/owner",
            f"python3 -c \"import shutil; shutil.rmtree('{slots}/slot1')\"",
            f"ssh machine-b 'rm -rf {slots}/slot1'",
            f"echo $(rm {slots}/slot1/owner)",
        )
        passed = (
            f"ls -la {slots}",
            f"ls {slots}/slot*",
            f"cat {slots}/slot*/owner",
            f"find {slots} -name owner",
            f"stat {slots}/slot1",
            f"cat {slots}/slot1/owner > /tmp/scratch/o.txt",
            f"grep pid {slots}/slot1/owner",
            f"cp {slots}/slot1/owner /tmp/scratch/o.txt",
            f"{LOCK} t pytest tests/",
            "rm /tmp/other/file",
            f"echo 'rm {slots}/slot1' ",
            f"git commit -m 'rm {slots} 막음'",
        )
        return blocked, passed

    def test_blocked(self):
        for cmd in self.cases()[0]:
            with self.subTest(cmd=cmd):
                why = self.r(cmd)
                self.assertIsNotNone(why)
                self.assertIn("잠금 칸은 손대지 않는다", why)

    def test_passed(self):
        for cmd in self.cases()[1]:
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.r(cmd))

    def test_symlinked_form(self):
        """/tmp 처럼 링크를 거친 꼴도 실제 경로로 같게 본다(원래 사례 rm -rf /private/tmp/…)."""
        link = os.path.join(self.tmp, "link")
        os.symlink(self.tmp, link)
        self.assertTrue(self.r("rm -rf %s/example-repo-run.slots/slot1" % link))

    def test_base_from_env(self):
        os.environ["RUN_LOCK_BASE"] = os.path.join(self.tmp, "custom-slots")
        rules, problems = cmdrules.merge(project_rules()["rules"], [], self.paths)
        self.assertEqual(problems, [])
        self.assertIsNotNone(self.r("rm %s/custom-slots/slot1/owner" % self.tmp, rules))
        self.assertIsNone(self.r("ls %s/custom-slots" % self.tmp, rules))


# ── 규칙 0·합치기·꼴 ──────────────────────────────────────────────────────────────

class SubcommandTest(Env):
    """deny.sub — 하위 명령을 앞 옵션을 건너뛰고 맞춘다(git 은 값을 받는 전역 옵션 -C·-c·--git-dir 등도)."""

    def made(self, body):
        rules, problems = cmdrules.merge([{"name": "no-push", "deny": body, "message": "밀지 않는다"}], [], {})
        self.assertEqual(problems, [])
        return rules

    def test_git_push_in_every_form_is_blocked(self):
        rules = self.made({"names": ["git"], "sub": ["push"]})
        for cmd in ("git push", "git push origin main", "git -C /x/y push", "git -c k=v push -f", "/usr/bin/git push",
                    "git --git-dir=/x/.git push", "git --no-pager -C x push", "cd x && git push", "sh -c 'git push'",
                    "git -c alias.p=push p", "git -c ALIAS.x=push x"):
            with self.subTest(cmd=cmd):
                self.assertIn("밀지 않는다", self.r(cmd, rules) or "")
        for cmd in ("git commit -m push", "git log --grep push", "git -C push status", "git status", "echo git push",
                    "git pushx", "gitx push", "ssh far 'git push'"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.r(cmd, rules))

    def test_args_after_the_subcommand(self):
        rules = self.made({"names": ["git"], "sub": ["push"], "args": r"(^|\s)(-f|--force)(\s|$)"})
        self.assertIsNotNone(self.r("git -C x push -f origin", rules))
        self.assertIsNone(self.r("git -C x push origin", rules))
        self.assertIsNone(self.r("git -c f=-f push origin", rules))

    def test_other_names_take_the_first_non_option_word(self):
        rules = self.made({"names": ["tool"], "sub": ["publish", "release"]})
        self.assertIsNotNone(self.r("tool -v publish x", rules))
        self.assertIsNotNone(self.r("tool release", rules))
        self.assertIsNone(self.r("tool build publish", rules))

    def test_unreadable_command_sees_the_subcommand_word(self):
        rules = self.made({"names": ["git"], "sub": ["push"]})
        self.assertIsNotNone(self.r("git -C x push 'oops", rules))
        self.assertIsNone(self.r("git status 'oops", rules))

    def test_bad_sub_is_dropped(self):
        for sub in ("push", [], ["a b"], [1]):
            rules, problems = cmdrules.merge([{"name": "x", "deny": {"names": ["git"], "sub": sub}, "message": "m"}], [], {})
            self.assertEqual(rules, [], sub)
            self.assertIn("deny.sub", " ".join(problems))


class DenyScriptsTest(Env):
    """deny 칸 `scripts`(기본 true) — false 면 디스크 스크립트 파일 본문에서 나온 명령(in_file)은 그 규칙이 보지 않는다. 믿는
    검사 스크립트가 안에서 push 해도, push 를 막는 세션이 그 스크립트를 돌릴 수 있게. 에이전트가 명령 글에 쓴 것은 계속 막는다."""

    def made(self, **extra):
        raw = {"name": "no-push", "deny": {"names": ["git"], "sub": ["push"]}, "message": "밀지 않는다"}
        raw.update(extra)
        rules, problems = cmdrules.merge([raw], [], {})
        self.assertEqual(problems, [])
        return rules

    def setUp(self):
        super().setUp()
        path = os.path.join(self.cwd, "verify.sh")
        with open(path, "w") as f:
            f.write("#!/bin/sh\nREPO=\"$1\"\ngit -C \"$REPO\" push origin HEAD\n")
        os.chmod(path, 0o755)

    def test_default_still_sees_inside_scripts(self):
        rules = self.made()
        for cmd in ("sh ./verify.sh /x", "./verify.sh /x", "zsh ~/tools/run-lock.sh t sh ./verify.sh /x"):
            with self.subTest(cmd=cmd):
                self.assertIn("밀지 않는다", self.r(cmd, rules) or "")

    def test_scripts_false_skips_commands_from_script_files(self):
        rules = self.made(scripts=False)
        for cmd in ("sh ./verify.sh /x", "./verify.sh /x", "zsh ~/tools/run-lock.sh t sh ./verify.sh /x"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.r(cmd, rules))
        for cmd in ("git push", "git -C /x push origin", "sh -c 'git push'", "sh <<'E'\ngit push\nE",
                    "cat > ./made.sh <<'E'\ngit push\nE\nsh ./made.sh", "sh ./verify.sh /x && git push"):
            with self.subTest(cmd=cmd):
                self.assertIn("밀지 않는다", self.r(cmd, rules) or "")

    def test_bad_scripts_value_and_other_kinds(self):
        rules, problems = cmdrules.merge([{"name": "x", "deny": {"names": ["git"]}, "scripts": "no", "message": "m"}], [], {})
        self.assertIn("scripts", " ".join(problems))
        self.assertIsNotNone(self.r("sh ./verify.sh /x", rules))  # 틀린 값은 기본(스크립트 안도 봄)
        rules, problems = cmdrules.merge([{"name": "y", "glob-dotdot": {}, "scripts": False, "message": "m"}], [], {})
        self.assertEqual(len(rules), 1)
        self.assertIn("scripts 는 deny 만", " ".join(problems))


class DenyFromTest(Env):
    """deny 칸 `from` — 인자가 실행 때 정해지고(xargs·`$( )`·백틱·그것을 담은 변수), 같은 명령 글의 앞 명령이 정규식에 맞을 때만 막는다.
    찾은 결과를 그대로 kill 에 넘기는 꼴을 막고, 번호를 적은 kill 은 둔다."""
    LOOKUP = r"^(pgrep|pidof)\b|^ps\b(?!.*\s-p)"

    def made(self, **extra):
        raw = {"name": "kill-by-lookup", "deny": {"names": ["kill"], "args": r"^(?!-0\b)", "from": self.LOOKUP},
               "message": "번호를 보고 끈다"}
        raw.update(extra)
        rules, problems = cmdrules.merge([raw], [], {})
        self.assertEqual(problems, [])
        return rules

    def test_blocks_kill_fed_by_lookup(self):
        rules = self.made()
        for cmd in ("pgrep x | xargs kill", "pgrep -f x | xargs -r kill -9", "pgrep x | xargs -I{} kill {}", "kill $(pgrep x)",
                    "kill `pgrep x`", 'kill -TERM "$(pgrep -f x)"', "kill $(ps aux | grep x | awk '{print $2}')",
                    "ps aux | grep x | awk '{print $2}' | xargs kill", "/usr/bin/pgrep x | xargs /bin/kill", "kill $(pidof x)",
                    'P=$(pgrep x); kill "$P"', "P=$(pgrep x) && kill ${P}", "sh -c 'pgrep x | xargs kill'",
                    "for p in $(pgrep x); do kill $p; done", "pgrep x | while read p; do kill $p; done",
                    "pgrep x | while read -r p; do kill -9 \"$p\"; done"):
            with self.subTest(cmd=cmd):
                self.assertIn("번호를 보고 끈다", self.r(cmd, rules) or "")

    def test_leaves_fixed_numbers_and_other_sources(self):
        rules = self.made(remote=True)
        for cmd in ("kill 12345", "kill -9 12345", 'kill "$PID"', "pgrep -fl x", "pgrep -fl x; kill 12345", "ps aux | grep x; kill 12345",
                    'ps -p "$PID" && kill "$PID"', "ps -p 123 -o command= && kill 123", "kill $(cat ./x.pid)", "cat ./x.pid | xargs kill",
                    'P=$(cat ./x.pid); ps -p "$P" && kill "$P"', "sleep 9 & kill $!", "pgrep x; sleep 9 & P=$!; kill $P",
                    "kill -0 $(pgrep x)", "grep -rn 'pgrep x | xargs kill' .", "echo 'kill $(pgrep x)'", "ssh machine-b 'kill 123'",
                    "ssh machine-b 'pgrep -fl x'", "kill $(cat ./x.pid); pgrep x"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.r(cmd, rules))

    def test_remote(self):
        for cmd in ("ssh machine-b 'pgrep x | xargs kill'", "ssh machine-b 'kill $(pgrep x)'", 'ssh machine-b "kill $(pgrep x)"'):
            with self.subTest(cmd=cmd):
                self.assertIsNotNone(self.r(cmd, self.made(remote=True)))
        self.assertIsNone(self.r("ssh machine-b 'pgrep x | xargs kill'", self.made()))

    def test_unreadable_needs_the_source_too(self):
        rules = self.made()
        self.assertIsNotNone(self.r("pgrep x | xargs kill 'a", rules))
        self.assertIsNone(self.r("kill 123 'a", rules))

    def test_bad_from_drops_the_rule(self):
        for bad in ("(", "", 3, None):
            with self.subTest(bad=bad):
                rules, problems = cmdrules.merge([{"name": "x", "deny": {"names": ["kill"], "from": bad}, "message": "m"}], [], {})
                self.assertEqual(rules, [])
                self.assertIn("deny.from", " ".join(problems))


class NameKillRemoteTest(Env):
    def test_remote_flag_covers_ssh(self):
        rules, problems = cmdrules.merge([], [{"name": "kill-by-name", "deny": {"names": ["pkill", "killall"]}, "remote": True,
                                               "message": "이름으로 끄지 않는다"}], {})
        self.assertEqual(problems, [])
        for cmd in ("pkill x", "ssh machine-b 'pkill x'", "ssh machine-b pkill -f x", "ssh machine-b 'cd /a; killall x'"):
            with self.subTest(cmd=cmd):
                self.assertIsNotNone(self.r(cmd, rules))
        for cmd in ("grep -rn pkill .", "ssh machine-b 'kill 123'", "ssh machine-b 'grep -rn pkill .'"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.r(cmd, rules))


def git(where, *args):
    subprocess.run(["git", "-C", where] + list(args), check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)


class HookTest(Env):
    """훅 pre-tool 전체 — 임시 저장소·임시 세팅 파일."""

    def setUp(self):
        super().setUp()
        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(self.repo)
        git(self.repo, "init", "-q")
        self.settings = os.path.join(self.tmp, "studio.local.json")
        self.env = dict(os.environ, STUDIO_SETTINGS=os.path.join(self.tmp, "none.json"), HOME=self.home, TMPDIR=self.tmp)

    def project(self, data):
        os.makedirs(os.path.join(self.repo, ".agents", "guard"), exist_ok=True)
        with open(os.path.join(self.repo, ".agents", "guard", "rules.json"), "w", encoding="utf-8") as f:
            f.write(data if isinstance(data, str) else json.dumps(data))

    def machine(self, value, old=None, moved=None):
        """세팅 파일 — value 는 새 칸(agents.command-rules, None 이면 칸 없음), old 는 옛 칸 tools.guard(None 이면 없음),
        moved 는 옛 칸 coding-tools.guard(tools.guard 를 통째로 옮긴 칸, None 이면 없음)."""
        data = {}
        for keys, section in ((NEW, value), (OLD, old), (MOVED, moved)):
            if section is not None:
                data.setdefault(keys[0], {})[keys[1]] = section
        with open(self.settings, "w", encoding="utf-8") as f:
            json.dump(data, f)
        self.env["STUDIO_SETTINGS"] = self.settings

    def hook(self, command, cwd=None, session=None):
        payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd or self.repo}
        if session:
            payload["session_id"] = session
        return subprocess.run([sys.executable, ENTRY, "pre-tool"], input=json.dumps(payload), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, env=self.env, cwd=cwd or self.repo)

    def check(self):
        done = subprocess.run([sys.executable, ENTRY, "config", "check"], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, env=self.env, cwd=self.repo)
        return done.returncode, json.loads(done.stdout)

    def test_no_rules_passes_quietly(self):
        for cwd in (self.repo, self.tmp):  # 저장소 안(규칙 파일 없음)·저장소 밖
            for cmd in (SEND, "./gradlew --stop", "pytest", "rm -rf %s/slot1" % self.slots):
                with self.subTest(cwd=cwd, cmd=cmd):
                    done = self.hook(cmd, cwd)
                    self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(cmdrules.active(self.repo), ([], []))

    def test_bare_variable_rm_is_blocked_without_any_rules(self):
        """내장 판정은 규칙이 없어도 건다 — 막으면 종료 2와 고칠 꼴, ${VAR:?} 꼴은 지나간다."""
        for cwd in (self.repo, self.tmp):
            with self.subTest(cwd=cwd):
                done = self.hook('rm -rf "$D/x"', cwd)
                self.assertEqual(done.returncode, 2, done.stderr)
                self.assertIn("%s 명령 규칙(내장) rm-bare-var:" % TAG, done.stderr)
                self.assertIn('rm -rf "${D:?}/x"', done.stderr)
                done = self.hook('rm -rf "${D:?}/x"', cwd)
                self.assertEqual((done.returncode, done.stderr), (0, ""))

    def test_cd_then_relative_file_op_is_blocked_without_any_rules(self):
        """내장 판정 cd-file-op 도 규칙 없이 건다 — 막으면 종료 2, cd 없는 전체 경로 꼴은 지나간다."""
        done = self.hook("cd %s && rm b" % self.tmp)
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("%s 명령 규칙(내장) cd-file-op:" % TAG, done.stderr)
        done = self.hook("rm -f %s/b" % self.tmp)
        self.assertEqual((done.returncode, done.stderr), (0, ""))

    def test_repo_example_blocks_and_passes(self):
        self.project(project_rules())
        self.machine({"paths": self.paths})
        for cmd, why in ((SEND, "orca-message"), ("./gradlew --stop", "gradle-daemon-stop"), ("pytest tests/", "unit-lock-pytest"),
                         ("rm -rf %s/slot1" % self.slots, "unit-lock-slots"), ("ssh machine-b 'pkill -f GradleDaemon'", "gradle-daemon-kill")):
            with self.subTest(cmd=cmd):
                done = self.hook(cmd)
                self.assertEqual(done.returncode, 2, done.stderr)
                self.assertIn("%s 명령 규칙 %s:" % (TAG, why), done.stderr)
        for cmd in ("ls", f"ORCA_KEYS=1 {SEND}", f"{LOCK} t pytest tests/", "pytest a.py::T::t", "ls %s" % self.slots,
                    f"ssh machine-b '{SEND}'", "ssh machine-b 'pytest tests/'"):
            with self.subTest(cmd=cmd):
                done = self.hook(cmd)
                self.assertEqual((done.returncode, done.stderr), (0, ""), cmd)
        code, report = self.check()
        self.assertEqual(code, 0, report)
        self.assertEqual([r["name"] for r in report["active"]],
                         [r["name"] for r in project_rules()["rules"]])

    def test_worktree_reads_its_own_rules_and_main_settings(self):
        """작업 경로(워크트리)는 제 꼭대기의 규칙 파일을, 세팅은 본 저장소의 것을 — git 을 부르지 않고 찾는다."""
        from command_rules.libs import settings
        self.project(project_rules())
        git(self.repo, "-c", "user.email=t@t", "-c", "user.name=t", "add", "-A")
        git(self.repo, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "규칙")
        tree = os.path.join(self.tmp, "tree")
        git(self.repo, "worktree", "add", "-q", tree)
        sub = os.path.join(tree, ".agents")
        self.assertEqual(settings.quick_main_repo(sub), settings.main_repo(sub))
        self.assertEqual(settings.quick_main_repo(sub), self.repo)
        os.makedirs(os.path.join(self.repo, ".claude"))
        with open(os.path.join(self.repo, ".claude", "studio.local.json"), "w") as f:
            json.dump({"agents": {"command-rules": {"paths": self.paths}}}, f)
        self.env.pop("STUDIO_SETTINGS")
        done = self.hook("pytest tests/", sub)
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("unit-lock-pytest", done.stderr)

    def test_machine_cannot_loosen_project(self):
        self.project(project_rules())
        loosen = [{"name": "orca-message", "deny": {"names": ["nothing"]}, "message": "덮어쓰기"},
                  {"name": "orca-extra", "deny": {"names": ["orca"], "args": ORCA_ARGS}, "unless": ["ORCA_KEYS=1"],
                   "message": "기기 규칙의 예외 표지"}]
        self.machine({"paths": self.paths, "rules": loosen})
        done = self.hook(SEND)
        self.assertEqual(done.returncode, 2)
        self.assertIn("orca-message", done.stderr)
        self.assertIn("덮어쓰지 못한다", done.stderr)
        done = self.hook(f"ORCA_KEYS=1 {SEND}")  # 프로젝트 규칙의 예외는 통과, 기기 규칙의 예외는 무시되어 막힌다
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("orca-extra", done.stderr)
        code, report = self.check()
        self.assertEqual(code, 1)
        problems = " ".join(report["problems"])
        self.assertIn("unless", problems)
        self.assertIn("프로젝트 규칙에만", problems)

    def test_machine_adds_rules(self):
        self.machine({"rules": [{"name": "no-shutdown", "deny": {"names": ["shutdown"]}, "remote": True, "message": "끄지 않는다"}]})
        done = self.hook("ssh x 'shutdown -h now'")
        self.assertEqual(done.returncode, 2)
        self.assertIn("끄지 않는다", done.stderr)
        self.assertEqual(self.hook("ls").returncode, 0)

    def test_rules_scoped_to_agents_and_homes(self):
        """agents(STUDIO_AGENT 이름)·homes(세션 홈 CLAUDE_CONFIG_DIR, 없으면 ~/.claude) 가운데 하나라도 맞는 세션에만 건다."""
        lead = os.path.join(self.repo, "mod", ".agents", "home", "claude")
        os.makedirs(lead)
        self.project({"rules": [{"name": "no-push", "deny": {"names": ["git"], "sub": ["push"]}, "message": "밀지 않는다",
                                 "agents": ["lead-a"], "homes": ["mod/.agents/home/claude"]}]})
        for env, blocked in (({}, False), ({"STUDIO_AGENT": "lead-a"}, True), ({"STUDIO_AGENT": "lead-b"}, False),
                             ({"CLAUDE_CONFIG_DIR": lead}, True), ({"CLAUDE_CONFIG_DIR": lead + "/"}, True),
                             ({"CLAUDE_CONFIG_DIR": os.path.join(self.tmp, "other")}, False)):
            with self.subTest(env=env):
                self.env.pop("STUDIO_AGENT", None)
                self.env.pop("CLAUDE_CONFIG_DIR", None)
                self.env.update(env)
                done = self.hook("git -C x push")
                self.assertEqual(done.returncode, 2 if blocked else 0, done.stderr)
        self.env.pop("CLAUDE_CONFIG_DIR", None)
        self.env.pop("STUDIO_AGENT", None)
        code, report = self.check()
        self.assertEqual((code, report["active"]), (0, []))
        self.assertEqual(report["elsewhere"], [{"name": "no-push", "kind": "deny", "source": "project",
                                                "agents": ["lead-a"], "homes": [os.path.realpath(lead)]}])
        self.env["STUDIO_AGENT"] = "lead-a"
        code, report = self.check()
        self.assertEqual([r["name"] for r in report["active"]], ["no-push"])

    def test_deny_scripts_false_hook_and_check(self):
        """deny 칸 scripts:false — 훅은 디스크 스크립트 안 push 를 두고 직접 쓴 push 는 막는다, config check 는 그 칸을 안다."""
        with open(os.path.join(self.repo, "verify.sh"), "w") as f:
            f.write("#!/bin/sh\ngit -C \"$1\" push origin HEAD\n")
        rule = {"name": "no-push", "deny": {"names": ["git"], "sub": ["push"]}, "message": "밀지 않는다"}
        self.project({"rules": [rule]})
        self.assertEqual(self.hook("sh ./verify.sh /x").returncode, 2)
        self.project({"rules": [dict(rule, scripts=False)]})
        done = self.hook("sh ./verify.sh /x")
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertEqual(self.hook("git -C /x push").returncode, 2)
        code, report = self.check()
        self.assertEqual((code, report["problems"]), (0, []))
        self.assertEqual(report["active"], [{"name": "no-push", "kind": "deny", "source": "project", "scripts": False}])

    def test_machine_home_scope_and_bad_scope(self):
        home = os.path.join(self.tmp, "lead-home")
        self.machine({"paths": {"lead": home}, "rules": [
            {"name": "a", "deny": {"names": ["git"], "sub": ["push"]}, "homes": ["@lead"], "message": "기기 몫"},
            {"name": "b", "deny": {"names": ["ls"]}, "agents": "x", "message": "꼴 틀림"},
            {"name": "c", "deny": {"names": ["ls"]}, "homes": ["rel/home"], "message": "꼴 틀림"}]})
        self.env["CLAUDE_CONFIG_DIR"] = home
        done = self.hook("git push")
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("기기 몫", done.stderr)
        self.assertEqual(self.hook("ls").returncode, 0)
        code, report = self.check()
        problems = " ".join(report["problems"])
        self.assertEqual(code, 1)
        self.assertIn("agents", problems)
        self.assertIn("homes", problems)

    def test_unless_only_from_command_shell(self):
        """예외 표지는 명령의 셸 변수로만 본다 — 훅 프로세스 환경의 같은 값은 보지 않는다(지금 orca 판정과 같다)."""
        self.project(project_rules())
        self.machine({"paths": self.paths})
        self.env["ORCA_KEYS"] = "1"
        self.assertEqual(self.hook(SEND).returncode, 2)

    def test_missing_machine_value_skips_with_notice(self):
        self.project(project_rules())
        done = self.hook("pytest tests/")  # 기기 세팅이 없다 — @lock_script 값 없음
        self.assertEqual(done.returncode, 0)
        self.assertIn("lock_script", done.stderr)
        done = self.hook("rm -rf %s/slot1" % self.slots)  # @lock_slots 도 없다 — $RUN_LOCK_BASE 참조만 남는다
        self.assertEqual(done.returncode, 0)
        self.assertEqual(self.hook('rm -rf "$RUN_LOCK_BASE/slot1"').returncode, 2)
        self.assertEqual(self.hook(SEND).returncode, 2)  # 다른 규칙은 그대로
        code, report = self.check()
        self.assertEqual(code, 1)
        self.assertIn("lock_script", " ".join(report["problems"]))

    def test_broken_config_does_not_block(self):
        self.project("{ not json")
        self.machine({"rules": [{"name": "no-shutdown", "deny": {"names": ["shutdown"]}, "message": "끄지 않는다"}]})
        done = self.hook(SEND)
        self.assertEqual(done.returncode, 0)
        self.assertIn("JSON 이 아니다", done.stderr)
        self.assertEqual(self.hook("shutdown -h now").returncode, 2)  # 기기 규칙은 건다
        code, report = self.check()
        self.assertEqual(code, 1)
        self.assertIn("JSON 이 아니다", " ".join(report["problems"]))
        with open(self.settings, "w") as f:
            f.write("{")
        self.assertEqual(self.hook("shutdown -h now").returncode, 0)  # 세팅도 깨졌다 — 아무것도 막지 않는다

    def test_bad_rules_are_dropped_one_by_one(self):
        bad = {"rules": [
            {"name": "no-message", "deny": {"names": ["orca"]}},
            {"name": "two-kinds", "deny": {"names": ["orca"]}, "protect": {"paths": ["/x"]}, "message": "m"},
            {"name": "bad-regex", "deny": {"names": ["orca"], "args": "("}, "message": "m"},
            {"name": "bad-wrap", "wrap": {"kind": "make-wide", "with": "/x"}, "message": "m"},
            {"name": "relative", "protect": {"paths": ["slots"]}, "message": "m"},
            {"name": "path-name", "deny": {"names": ["/bin/orca"]}, "message": "m"},
            "not-a-rule",
            {"name": "good", "deny": {"names": ["shutdown"]}, "message": "끄지 않는다", "typo": 1},
            {"name": "good", "deny": {"names": ["reboot"]}, "message": "두 번째 같은 이름"},
        ]}
        self.project(bad)
        rules, problems = cmdrules.active(self.repo)
        self.assertEqual([r["name"] for r in rules], ["good"])
        text = " ".join(problems)
        for word in ("no-message", "two-kinds", "bad-regex", "bad-wrap", "relative", "path-name", "not-a-rule", "typo",
                     "같은 이름"):
            self.assertIn(word, text)
        self.assertEqual(self.hook(SEND).returncode, 0)
        self.assertEqual(self.hook("shutdown now").returncode, 2)
        self.project({"rules": {}})
        self.assertEqual(cmdrules.active(self.repo)[0], [])
        self.assertIn('{"rules"', " ".join(cmdrules.active(self.repo)[1]))

    def test_rules_follow_the_start_dir(self):
        """규칙 파일은 세션이 시작한 자리(CLAUDE_PROJECT_DIR)의 저장소에서 먼저 찾는다 — cd 로 저장소 밖에 나가도 꺼지지 않는다."""
        self.project(project_rules())
        self.machine({"paths": self.paths})
        outside = os.path.join(self.tmp, "outside")
        os.makedirs(outside)
        self.assertEqual(self.hook(SEND, outside).returncode, 0)  # 시작 자리를 모르면 지금처럼 cwd
        self.env["CLAUDE_PROJECT_DIR"] = self.repo
        done = self.hook(SEND, outside)
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("orca-message", done.stderr)
        other = os.path.join(self.tmp, "other")
        os.makedirs(os.path.join(other, ".agents", "guard"))
        git(other, "init", "-q")
        with open(os.path.join(other, ".agents", "guard", "rules.json"), "w") as f:
            json.dump({"rules": [{"name": "no-shutdown", "deny": {"names": ["shutdown"]}, "message": "끄지 않는다"}]}, f)
        self.assertEqual(self.hook("shutdown now", other).returncode, 0)  # 시작 자리의 규칙 파일이 이긴다
        self.env["CLAUDE_PROJECT_DIR"] = outside  # 시작 자리에 규칙 파일이 없으면 cwd 쪽
        self.assertEqual(self.hook("shutdown now", other).returncode, 2)

    def test_problems_reach_the_agent_once_per_session(self):
        """설정 문제(예: paths.lock_script 없음 — wrap 규칙 꺼짐)는 PreToolUse 추가 맥락으로 세션마다 한 번 에이전트에 보인다."""
        self.project(project_rules())
        self.env["TMPDIR"] = self.tmp

        def run(session):
            return self.hook("ls", session=session)

        first = run("s1")
        self.assertEqual(first.returncode, 0, first.stderr)
        out = json.loads(first.stdout)["hookSpecificOutput"]
        self.assertEqual(out["hookEventName"], "PreToolUse")
        self.assertIn("lock_script", out["additionalContext"])
        self.assertIn("config check", out["additionalContext"])
        self.assertNotIn("permissionDecision", out)
        again = run("s1")
        self.assertEqual((again.returncode, again.stdout), (0, ""))
        self.assertIn("lock_script", again.stderr)  # stderr 줄은 그대로
        self.assertIn("lock_script", json.loads(run("s2").stdout)["hookSpecificOutput"]["additionalContext"])
        self.machine({"paths": self.paths})
        self.assertEqual(run("s3").stdout, "")  # 문제가 없으면 내지 않는다

    def test_notice_folder_is_made_private(self):
        """표지 폴더는 0700 으로 만든다(이름이 정해진 임시 폴더라 남이 볼 수 없게)."""
        self.project(project_rules())
        self.env["TMPDIR"] = self.tmp
        self.assertEqual(self.hook("ls", session="p1").returncode, 0)
        folder = os.path.join(self.tmp, "studio-agents-command-rules-notices")
        self.assertEqual(stat.S_IMODE(os.lstat(folder).st_mode), 0o700)
        self.assertTrue(os.path.exists(os.path.join(folder, "p1.json")))

    def test_notice_folder_not_mine_is_left_alone(self):
        """남이 먼저 만든 꼴(링크·열린 권한)의 표지 폴더는 읽지도 쓰지도 않는다 — 알림은 매번 그냥 낸다."""
        self.project(project_rules())
        self.env["TMPDIR"] = self.tmp
        folder = os.path.join(self.tmp, "studio-agents-command-rules-notices")
        elsewhere = os.path.join(self.tmp, "elsewhere")
        os.mkdir(elsewhere)
        for make in ("link", "open"):
            with self.subTest(make=make):
                if make == "link":
                    os.symlink(elsewhere, folder)
                else:
                    os.unlink(folder)
                    os.mkdir(folder)
                    os.chmod(folder, 0o777)
                for _ in range(2):
                    out = self.hook("ls", session="q1")
                    self.assertEqual(out.returncode, 0, out.stderr)
                    self.assertIn("lock_script", json.loads(out.stdout)["hookSpecificOutput"]["additionalContext"])
                self.assertEqual(os.listdir(elsewhere), [])
                self.assertFalse(os.path.exists(os.path.join(folder, "q1.json")))

    def test_unknown_hook_entry_passes(self):
        """판을 되돌려 훅 줄이 아는 것보다 새 하위 명령을 부르면 — 훅 꼴 이름은 종료 0(모든 Bash 를 막지 않는다), 그 밖은 쓰는 법 2."""
        for name in ("post-tool", "some-pre-tool", "new-stop"):
            with self.subTest(name=name):
                done = subprocess.run([sys.executable, ENTRY, name], input="{}", stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                      universal_newlines=True, env=self.env)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertIn(name, done.stderr)
        done = subprocess.run([sys.executable, ENTRY, "nonsense"], input="", stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, env=self.env)
        self.assertEqual(done.returncode, 2)

    def test_unknown_hook_option_passes(self):
        """훅 줄에 새 옵션이 붙은 뒤 판을 되돌리면 — 모르는 인자는 stderr 한 줄과 함께 버리고 판정한다(종료 2 면 모든 Bash 가 막힌다)."""
        self.project(project_rules())
        payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": SEND}, "cwd": self.repo})
        done = subprocess.run([sys.executable, ENTRY, "pre-tool", "--new-flag"], input="{}", stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, env=self.env, cwd=self.tmp)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("--new-flag", done.stderr)
        done = subprocess.run([sys.executable, ENTRY, "pre-tool", "--new-flag"], input=payload, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, env=self.env, cwd=self.repo)
        self.assertEqual(done.returncode, 2, done.stderr)  # 버리고도 판정은 한다
        self.assertIn("orca-message", done.stderr)

    def test_hook_ignores_bad_input(self):
        self.project(project_rules())
        for raw in ("", "[]", "{", json.dumps({"tool_input": {"command": 3}})):
            with self.subTest(raw=raw):
                done = subprocess.run([sys.executable, ENTRY, "pre-tool"], input=raw, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, universal_newlines=True, env=self.env, cwd=self.repo)
                self.assertEqual(done.returncode, 0)


class OldKeyTest(HookTest):
    """세팅 칸 옮김 — 기기 몫은 새 칸 agents.command-rules 만 읽는다. 0.9.0 한 판 동안 읽던 옛 칸 coding-tools.guard·
    tools.guard 의 rules·paths 는 0.9.1 에 걷었다: 훅은 읽지도 알리지도 않고(모든 Bash 앞 — 자기 칸만), config check 만 남은 옛 칸을
    짚어 종료 1(조용히 꺼진 채 두지 않게 — 남의 칸을 들여다보는 것은 이 검사 하나, 값은 쓰지 않는다)."""

    SHUTDOWN = [{"name": "no-shutdown", "deny": {"names": ["shutdown"]}, "message": "끄지 않는다"}]

    def test_old_keys_are_not_read(self):
        self.project(project_rules())
        for label, kwargs in (("tools.guard", {"old": {"paths": self.paths, "lead_stop": True, "rules": self.SHUTDOWN}}),
                              ("coding-tools.guard", {"moved": {"paths": self.paths, "lead_stop": True, "rules": self.SHUTDOWN}})):
            with self.subTest(where=label):
                self.machine(None, **kwargs)
                done = self.hook("shutdown -h now", session="s-" + label)
                self.assertEqual(done.returncode, 0, done.stderr)  # 옛 칸의 규칙은 걸지 않는다
                done = self.hook("pytest tests/", session="s-" + label)
                self.assertEqual(done.returncode, 0, done.stderr)  # 옛 칸의 paths 도 쓰지 않는다 — @lock_script 값 없음
                self.assertIn("lock_script", done.stderr)
                self.assertNotIn(label, done.stderr + done.stdout)  # 훅은 옛 칸을 모른다
                code, report = self.check()
                self.assertEqual((code, report["source"]), (1, None), report)
                self.assertNotIn("no-shutdown", [r["name"] for r in report["active"]])
                left = [p for p in report["problems"] if p.startswith(label + ".")]
                self.assertEqual(len(left), 2, report["problems"])  # rules·paths 마다 한 줄
                self.assertTrue(all("agents.command-rules" in p and "읽지 않는다" in p for p in left), left)

    def test_new_key_with_old_leftover(self):
        self.project(project_rules())
        reboot = [{"name": "no-reboot", "deny": {"names": ["reboot"]}, "message": "다시 켜지 않는다"}]
        self.machine({"paths": self.paths, "rules": reboot}, old={"rules": self.SHUTDOWN}, moved={"paths": {}})
        self.assertEqual(self.hook("reboot").returncode, 2)
        done = self.hook("shutdown -h now")
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))  # 훅은 옛 칸을 모른다 — 조용하다
        code, report = self.check()
        self.assertEqual((code, report["source"]), (1, "agents.command-rules"), report)
        self.assertEqual(sorted(p.split(" ")[0] for p in report["problems"]), ["coding-tools.guard.paths", "tools.guard.rules"])

    def test_new_key_only_is_quiet(self):
        self.project(project_rules())
        self.machine({"paths": self.paths}, old={"lead_stop": True, "trusted_scripts": []})  # 옛 칸의 다른 값은 이 패키지 몫이 아니다
        done = self.hook("ls", session="s1")
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        code, report = self.check()
        self.assertEqual((code, report["problems"], report["source"]), (0, [], "agents.command-rules"))

    def test_config_example_and_skeleton(self):
        for args, want in ((["example"], {"rules", "paths", "allow_fable"}), (["skeleton"], set())):
            with self.subTest(args=args):
                done = subprocess.run([sys.executable, ENTRY, "config"] + args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                      universal_newlines=True, env=self.env)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(set(json.loads(done.stdout)["agents"]["command-rules"]), want)


class GradleFileTest(Env):
    """cwd 에 진짜 gradlew 파일(셸 shebang)이 있을 때 — 본문을 읽어도 판정이 같다."""

    BODY = ("#!/bin/sh\n# gradle wrapper\nAPP_HOME=$( cd \"${APP_HOME:-./}\" > /dev/null && pwd -P ) || exit\n"
            "case \"$( uname )\" in\n  Darwin* ) darwin=true ;;\n  CYGWIN* ) cygwin=true ;;\nesac\n"
            "if [ -n \"$JAVA_HOME\" ] ; then\n  JAVACMD=$JAVA_HOME/bin/java\nfi\n"
            "set -- -classpath \"$CLASSPATH\" org.gradle.wrapper.GradleWrapperMain \"$@\"\n"
            "eval \"set -- $( printf '%s\\n' \"$DEFAULT_JVM_OPTS $JAVA_OPTS\" | xargs -n1 | sed ' s~[^-[:alnum:]+,./:=@_]~\\\\&~g; ' | tr '\\n' ' ' )\" '\"$@\"'\n"
            "exec \"$JAVACMD\" \"$@\"\n")

    def setUp(self):
        super().setUp()
        with open(os.path.join(self.cwd, "gradlew"), "w") as f:
            f.write(self.BODY)
        os.chmod(os.path.join(self.cwd, "gradlew"), 0o755)

    def test_real_file(self):
        for cmd in ("./gradlew test", f"{QUIET} n ./gradlew test", "./gradlew -q help", "sh ./gradlew test"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.r(cmd), cmd)
        for cmd in ("./gradlew --stop", "sh ./gradlew --stop", "bash gradlew --stop", f"{QUIET} n ./gradlew --stop",
                    "zsh ./gradlew -q --stop"):
            with self.subTest(cmd=cmd):
                self.assertIn("Gradle 데몬 전체 정지", self.r(cmd) or "", cmd)


TIMED = r"""
import json, sys, time
sys.path.insert(0, sys.argv[1])
from command_rules.libs import cmdrules
data = json.loads(sys.stdin.read())
rules, _ = cmdrules.merge(data["rules"], [], data["paths"])
start = time.time()
why = cmdrules.judge(data["command"], data["cwd"], rules)
print(json.dumps({"why": why, "took": time.time() - start}))
"""


class ScanCostTest(Env):
    """wide 자리 훑기는 한 층만 — 경로 꼴 인자가 많아도 곧 판정한다(옛 풀이는 '/' 든 인자 n 개에 2^n)."""

    def timed(self, command):
        payload = json.dumps({"rules": project_rules()["rules"], "paths": self.paths, "command": command, "cwd": self.cwd})
        done = subprocess.run([sys.executable, "-c", TIMED, SCRIPTS], input=payload, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, timeout=30, env=dict(os.environ))
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_many_path_arguments_are_quick(self):
        paths = " ".join("tests/t%d.py" % i for i in range(30))
        dirs = " ".join("d%d/" % i for i in range(30))
        for command, blocked in ((f"{LOCK} t python3 -m pytest {paths}", False), (f".venv/bin/ruff check {dirs}", False),
                                 (f"./tools/x.sh {paths}", False), (f"python3 -m pytest {paths}", True),
                                 (f"{QUIET} n {LOCK} t ./gradlew test {dirs}", False)):
            with self.subTest(command=command[:60]):
                got = self.timed(command)
                self.assertLess(got["took"], 3.0, got)  # 문턱은 넉넉히 — 늘어나는 꼴은 ScanLayerTest 가 호출 수로 잰다
                self.assertEqual(got["why"] is not None, blocked, got)

    def test_argument_scripts_are_not_run(self):
        """인자로 준 셸 파일은 실행한 것으로 풀지 않는다 — 본문 때문에 막지 않고, 여럿이어도 읽지 못함이 되지 않는다."""
        os.makedirs(os.path.join(self.cwd, "scripts"))
        for i in range(8):
            with open(os.path.join(self.cwd, "scripts", "x%d.sh" % i), "w") as f:
                f.write(f"#!/bin/sh\n{SEND}\n")
        with open(os.path.join(self.cwd, "lint.sh"), "w") as f:
            f.write("#!/bin/sh\nshellcheck \"$@\"\n")
        many = " ".join("scripts/x%d.sh" % i for i in range(8))
        for cmd in ("./lint.sh scripts/x0.sh", f"./lint.sh {many}", f"sh lint.sh {many}"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.r(cmd), cmd)
        for cmd in ("sh scripts/x0.sh", "./scripts/x0.sh", f"{QUIET} n sh scripts/x0.sh"):
            with self.subTest(cmd=cmd):
                self.assertTrue(self.r(cmd), cmd)

    def test_path_ssh_is_ssh(self):
        self.assertIsNone(self.r(f"/usr/bin/ssh machine-b {SEND}"))
        self.assertIsNone(self.r(f"/usr/bin/ssh -o BatchMode=yes machine-b '{SEND}'"))
        self.assertTrue(self.r("/usr/bin/ssh machine-b './gradlew --stop'"))


class CaseInSubstitutionTest(Env):
    """'$( )' 안 명령 자리가 아닌 낱말 'case' 가 뒤 글 전체를 치환 안으로 삼키지 않는다."""

    def test_word_case_is_not_a_case(self):
        for cmd in (f"n=$(grep -c case f)\ncat <<E\nx\nE\n{SEND}", f"n=$(grep -c case f); {SEND}",
                    f"cd {self.cwd}; : $(echo case); {SEND}", f'x="$(echo case)"; {SEND}'):
            with self.subTest(cmd=cmd):
                self.assertTrue(self.r(cmd), cmd)
        self.assertIn("잠금 칸은 손대지 않는다", self.r(f"cd {self.slots}; : $(echo case); rm -rf *") or "")

    def test_real_case_still_parsed(self):
        for cmd in (f"x=$(case a in a) echo;; esac); {SEND}", f"x=$(if true; then case a in a) echo;; esac; fi); {SEND}",
                    f"x=$(case a in a) {SEND};; esac)", f"x=$(true; case a in (a) {SEND};; esac)"):
            with self.subTest(cmd=cmd):
                self.assertTrue(self.r(cmd), cmd)


class LooserThanOriginTest(Env):
    """원본 훅(lock_guard.py·block-gradle-stop.sh·guard_bash.orca_reason)보다 덜 막던 꼴."""

    def test_find_by_name(self):
        tmp = self.tmp
        for cmd in (f"find {tmp} -name 'example-repo-run.slots*' -exec rm -rf {{}} +",
                    f"find {tmp} -path '*run.slots*' -delete", f"find {tmp} -maxdepth 1 -name '*.slots' -execdir rm -r {{}} \\;",
                    f"find {tmp} -delete"):
            with self.subTest(cmd=cmd):
                self.assertIn("잠금 칸은 손대지 않는다", self.r(cmd) or "", cmd)
        for cmd in (f"find {tmp} -name '*.pyc' -delete", f"find {tmp} -name 'example-repo-run.slots*'",
                    f"find {tmp} -name 'example-repo-run.slots*' -exec ls {{}} +", f"find {self.cwd} -delete",
                    f"find {tmp} -path '*/work/*' -delete"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.r(cmd), cmd)

    def test_interpreter_env_reference(self):
        self.assertTrue(self.r("python3 -c 'import os, shutil; shutil.rmtree(os.environ[\"RUN_LOCK_BASE\"])'"))
        self.assertTrue(self.r("python3 - <<'E'\nimport os, shutil\nshutil.rmtree(os.environ.get('RUN_LOCK_BASE'))\nE"))
        self.assertIsNone(self.r("python3 -c 'import os; print(os.environ[\"RUN_LOCK_BASE\"])'"))
        self.assertIsNone(self.r("python3 -c 'import shutil; shutil.rmtree(\"/tmp/other\")'"))

    def test_zsh_precommands_and_script(self):
        for cmd in ("noglob pytest tests/", "nocorrect pytest tests/", "repeat 3 pytest tests/", "noglob python3 -m pytest tests/"):
            with self.subTest(cmd=cmd):
                self.assertIn("run-lock.sh", self.r(cmd) or "", cmd)
        self.assertIsNone(self.r("noglob pytest tests/a.py::T::t"))
        for cmd in (f"script -q /dev/null {SEND}", f"script -q /tmp/log {SEND}", "script -q /dev/null ./gradlew --stop",
                    f"script -qc '{SEND}' /dev/null"):
            with self.subTest(cmd=cmd):
                self.assertTrue(self.r(cmd), cmd)
        for cmd in ("script -q /dev/null ls", f"ORCA_KEYS=1 script -q /dev/null {SEND}", "script /tmp/log"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.r(cmd), cmd)

    def test_process_substitution(self):
        for cmd in ("cat <(./gradlew --stop)", "diff <(pytest tests/) f", f"tee >({SEND}) < f", f"diff f <( {SEND} )"):
            with self.subTest(cmd=cmd):
                self.assertTrue(self.r(cmd), cmd)
        for cmd in ("diff <(pytest a.py::T::t) f", "echo '<(./gradlew --stop)'", 'echo "<(./gradlew --stop)"',
                    "cat <(ls) <(echo x)"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.r(cmd), cmd)

    def test_shell_option_values(self):
        for cmd in (f"bash -euo pipefail -c '{SEND}'", f"bash -e -o pipefail -c '{SEND}'", f"zsh +o nomatch -c '{SEND}'",
                    "bash -eo pipefail -c 'pytest tests/'"):
            with self.subTest(cmd=cmd):
                self.assertTrue(self.r(cmd), cmd)
        self.assertIsNone(self.r("bash -euo pipefail -c 'echo ok'"))

    def test_arithmetic_shift_is_not_heredoc(self):
        for cmd in (f"echo $((1<<n))\n{SEND}", f"x=$((a<<b))\n{SEND}\necho b", f"echo \"$((1<<n))\"\n{SEND}"):
            with self.subTest(cmd=cmd):
                self.assertTrue(self.r(cmd), cmd)


class SecondReviewReadingTest(Env):
    """두 번째 리뷰 — 풀이 틈 셋(긱 울타리에도 걸린다): '$((' 로 시작하는 서브셸 치환, '$( )' 안 함수 본문 첫 case, 맨 산술."""

    def test_subshell_in_dollar_double_paren(self):
        for cmd in (f": $(({SEND}); :)", f"x=\"$(({SEND}) )\"", f": $((./gradlew --stop) | cat)"):
            with self.subTest(cmd=cmd):
                self.assertTrue(self.r(cmd), cmd)
        for cmd in ("echo $(( (1+2) * 3 ))", "echo $((1<<4))", ": $((ls); :)"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.r(cmd), cmd)

    def test_case_first_in_function_body(self):
        for cmd in (f'x="$(f() {{ case $1 in a) {SEND};; esac; }}; f a)"',
                    f'x="$(function f {{ case $1 in a) {SEND};; esac; }}; f a)"',
                    f'x="$(f() {{ case $1 in a) echo;; esac; }}; f a)"; {SEND}'):
            with self.subTest(cmd=cmd):
                self.assertTrue(self.r(cmd), cmd)
        self.assertIsNone(self.r('x="$(f() { case $1 in a) echo;; esac; }; f a)"; echo {a,b}'))

    def test_bare_arithmetic_is_not_heredoc(self):
        for cmd in (f"(( x = 1<<n ))\n{SEND}", f"for ((i = 0; i < 1<<2; i++)); do :; done\n{SEND}",
                    f"while (( n<<1 < 8 )); do n=$((n+1)); done\n{SEND}", f"x=$(( (1<<n) ))\n{SEND}"):
            with self.subTest(cmd=cmd):
                self.assertTrue(self.r(cmd), cmd)
        self.assertIsNone(self.r("(( x = 1<<n ))\nls"))

    def test_bare_arithmetic_does_not_take_next_heredoc(self):
        """맨 산술 안 '<<' 를 리다이렉트로 읽어 뒤 heredoc 셸 본문을 가져가지 않는다(heredoc 등록과 같은 판정)."""
        from command_rules.libs import shell
        heads = ("(( x = 1<<n ))", "(( x = 1<<2 ))", "for ((i = 0; i < 1<<2; i++)); do :; done", "if (( 1<<2 )); then :; fi")
        for head in heads:
            for cmd in (f"{head}\nbash <<EOF\n{SEND}\nEOF\n", f"x=$( {head}; bash <<EOF\n{SEND}\nEOF\n)",
                        f"{head}\nbash <<EOF\nrm -rf /p\nEOF\n"):
                with self.subTest(cmd=cmd):
                    if SEND in cmd:
                        self.assertTrue(self.r(cmd), cmd)
                    for wide in (True, False):
                        argvs = [c["argv"] for c in shell.parse(cmd, self.cwd, wide=wide)]
                        want = ["orca", "terminal"] if SEND in cmd else ["rm", "-rf", "/p"]
                        self.assertTrue(any(a[:len(want)] == want for a in argvs), (wide, argvs))
        self.assertIsNone(self.r("(( x = 1<<n ))\nbash <<EOF\nls\nEOF\n"))


class FindFilterTest(Env):
    """find 거르개 판정의 양쪽 빈틈 — 부정·'-o' 는 거르개 없음으로, 시작 자리는 변수를 먼저 풀고 그래도 모르면 판정하지 않는다."""

    def test_negated_or_alternative_filters(self):
        tmp = self.tmp
        for cmd in (f"find {tmp} -not -name '*.log' -delete", f"find {tmp} ! -name '*.log' -delete",
                    f"find {tmp} -name '*.log' -o -type d -delete", f"find {tmp} -name '*.log' -or -type d -exec rm -r {{}} +",
                    f"find {tmp} \\! -name '*.log' -delete"):
            with self.subTest(cmd=cmd):
                self.assertIn("잠금 칸은 손대지 않는다", self.r(cmd) or "", cmd)
        self.assertIsNone(self.r(f"find {tmp} -name '*.log' -delete"))

    def test_start_from_variable(self):
        tmp = self.tmp
        self.assertIn("잠금 칸은 손대지 않는다", self.r(f"D={tmp}; find \"$D\" -name 'example-repo-run.slots*' -delete") or "")
        self.assertIn("잠금 칸은 손대지 않는다", self.r(f"D={tmp}; find \"$D\" -delete") or "")
        for cmd in ("D=build; find \"$D\" -type f -delete", "find \"$d\" -type f -exec chmod 644 {} +",
                    "find \"$d\" -type f -delete", "find \"$(pwd)/build\" -name '*.o' -delete"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.r(cmd), cmd)
        self.assertIn("잠금 칸은 손대지 않는다", self.r("find \"$RUN_LOCK_BASE\" -name owner -delete") or "")


class ScanLayerTest(Env):
    """한 층 훑기의 남은 것 — eval 자리에서 훑기가 되살아나지 않고, 훑기 첫 경로 꼴 실행 파일은 본문을 읽는다."""

    def setUp(self):
        super().setUp()
        from command_rules.libs import shell
        self.shell = shell
        for name, body in (("x.sh", f"#!/bin/sh\n{SEND}\n"), ("ok.sh", "#!/bin/sh\necho ok\n"),
                           ("w.sh", "#!/bin/sh\nexec \"$@\"\n")):
            path = os.path.join(self.cwd, name)
            with open(path, "w") as f:
                f.write(body)
            os.chmod(path, 0o755)

    def calls(self, command):
        """판정 한 번에 단순 명령 풀이(_finish)를 몇 번 부르나 — 시간 대신 호출 수로 잰다(바쁜 기계에서 흔들리지 않게)."""
        count = [0]
        real = self.shell._finish

        def counted(*args, **kwargs):
            count[0] += 1
            return real(*args, **kwargs)
        self.shell._finish = counted
        try:
            self.r(command)
        finally:
            self.shell._finish = real
        return count[0]

    def test_wrapped_path_script_body_is_read(self):
        for cmd in (f"{QUIET} n ./x.sh", f"{QUIET} n {self.cwd}/x.sh", f"./w.sh ./x.sh"):
            with self.subTest(cmd=cmd):
                self.assertTrue(self.r(cmd), cmd)
        for cmd in (f"{QUIET} n ./ok.sh", f"{QUIET} n ./ok.sh ./x.sh"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.r(cmd), cmd)

    def test_non_shell_executables_do_not_use_the_read(self):
        """한 훑기의 '본문 읽기 하나' 몫은 셸 shebang 파일만 쓴다 — 바이너리·셸 아닌 shebang 은 건너 다음 후보를 본다."""
        for name, body in (("tool", b"\x7fELF\x02\x01\x01\x00binary"), ("p.py", b"#!/usr/bin/env python3\nprint(1)\n")):
            path = os.path.join(self.cwd, name)
            with open(path, "wb") as f:
                f.write(body)
            os.chmod(path, 0o755)
        for cmd in ("./w.sh ./tool 10 ./x.sh", "./w.sh /usr/bin/true ./x.sh", "./w.sh ./p.py ./x.sh",
                    f"{QUIET} n ./tool ./x.sh"):
            with self.subTest(cmd=cmd):
                self.assertTrue(self.r(cmd), cmd)
        for cmd in ("./w.sh ./tool ./ok.sh ./x.sh", "./w.sh ./p.py ./ok.sh ./x.sh"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.r(cmd), cmd)  # 그래도 읽는 셸 파일은 하나뿐

    def test_eval_does_not_revive_scanning(self):
        words = " ".join("a%d/" % i for i in range(20))
        chain = " ".join(["./w.sh eval"] * 8)
        cmd = f"{chain} {SEND}"
        self.shell.parse(cmd, self.cwd, wide=True)  # 깊이 한계로 읽지 못함이 되지 않는다
        self.assertTrue(self.r(cmd))
        small, big = self.calls(f"./w.sh eval ./w.sh eval {words}"), self.calls(f"./w.sh eval ./w.sh eval {words} {words}")
        self.assertLess(big, small * 2.5, (small, big))

    def test_scan_calls_are_linear(self):
        def args(n):
            return " ".join("tests/t%d.py" % i for i in range(n))
        for head in (f"{QUIET} n ./w.sh", "./w.sh", f"{QUIET} n {LOCK} t ./gradlew test"):
            with self.subTest(head=head):
                small, big = self.calls(f"{head} {args(20)}"), self.calls(f"{head} {args(40)}")
                self.assertLess(big, small * 2.5, (small, big))


class LesserTest(Env):
    """덜 급한 것 — ANSI-C 따옴표·읽지 못한 글의 wrap·같은 pytest 두 번 세기."""

    def test_ansi_c_quotes(self):
        for cmd in ("pytest tests/; echo $'\\''", f"echo $'a\\'b'; {SEND}", f"echo $'it\\'s'\n{SEND}",
                    f"x=$(echo $'a\\')'; {SEND})"):
            with self.subTest(cmd=cmd):
                self.assertTrue(self.r(cmd), cmd)
        for cmd in ("echo $'\\''; ls", f"echo $'{SEND}'", "pytest a.py::T::t; echo $'\\''"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.r(cmd), cmd)

    def test_unreadable_sees_pytest(self):
        self.assertIn("run-lock.sh", self.r("pytest tests/ 'x") or "")
        self.assertIn("run-lock.sh", self.r("python3 -m pytest tests/ \"x") or "")
        self.assertIsNone(self.r("echo 'pytest 고침"))

    def test_one_narrow_pytest_in_background(self):
        for cmd in (".venv/bin/python3.12 -m pytest a.py::T::t &", "/usr/bin/python3.12 -m pytest a.py::T::t > /tmp/o 2>&1 &",
                    ".venv/bin/pytest a.py::T::t &", f"{QUIET} n .venv/bin/python3.12 -m pytest a.py::T::t &"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.r(cmd), cmd)
        self.assertIn("병렬", self.r(".venv/bin/python3.12 -m pytest a.py::T::t & python3 -m pytest b.py::U::u &") or "")
        self.assertIn("run-lock.sh", self.r(".venv/bin/python3.12 -m pytest tests/") or "")


class BareVarRmTest(Env):
    """내장 판정 rm-bare-var — rm 대상의 맨 변수(`${VAR:?}` 꼴이 아닌 것)를 설정 없이 막고 고칠 꼴을 알린다."""

    def b(self, cmd):
        return cmdrules.bare_rm(cmd, self.cwd)

    def test_blocks_bare_variable_targets(self):
        for cmd, var in (('rm -rf "$D"', "$D"), ("rm $C/$n.head", "$C"), ('rm -f "${D}/a"', "${D}"),
                         ('rm -rf "${D:-/tmp}"', "${D:-/tmp}"), ('rm -- "$1"', "$1"), ('f() { rm "$@"; }', "$@"),
                         ('D=/tmp/x; rm -rf "$D"', "$D"), ('rm ~/x "$HOME"/y', "$HOME"),
                         ('for f in a b; do rm "$f"; done', "$f"), ('sh -c \'rm -rf "$T"\'', "$T"),
                         ('echo $(rm "$X")', "$X"), ('sudo rm $HOME/x', "$HOME"), ("ssh h 'rm -rf $W'", "$W"),
                         ('/bin/rm -r "$D"', "$D")):
            with self.subTest(cmd=cmd):
                why = self.b(cmd) or ""
                self.assertIn("rm-bare-var", why)
                self.assertIn("`%s`" % var, why)
                self.assertIn('"${VAR:?}"', why)

    def test_shows_the_fixed_form(self):
        self.assertIn('rm -rf "${D:?}"', self.b('rm -rf "$D"'))
        self.assertIn('"${C:?}/${n:?}.head"', self.b("rm $C/$n.head"))
        self.assertIn('"${D:?}"', self.b('rm -rf "${D:-/tmp}"'))

    def test_passes_guarded_or_real_paths(self):
        for cmd in ('rm -rf "${D:?}"', 'rm -f "${C:?}/${n:?}.head"', "rm -rf /tmp/x", "rm ~/x", "rm /tmp/a.$$",
                    "ls | xargs rm", "rm $(cat list)", "echo rm $x", 'git rm "$f"', 'grep -r "$x" .', "rmdir $D",
                    'rm -rf "${1:?}"', 'cp "$a" /tmp/b', "rm -rf 'unclosed"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.b(cmd), cmd)

    def _script(self, name, body, mode=0o755):
        path = os.path.join(self.cwd, name)
        with open(path, "w") as f:
            f.write(body)
        os.chmod(path, mode)
        return path

    def test_passes_rm_inside_existing_script_file(self):
        """디스크에 있는 스크립트 파일 본문의 rm 은 에이전트가 쓴 글이 아니다 — 잠금 스크립트로 감싼 pytest 가 지나간다
        (run-lock.sh 의 `rm -rf "$d"` 에 막혀 잠금 안 pytest 를 돌릴 길이 없던 일)."""
        lock = os.path.join(self.home, "tools", "run-lock.sh")
        with open(lock, "w") as f:
            f.write('#!/bin/zsh\nfor d in "$BASE"/slot*; do rm -rf "$d"; done\nsh -c \'rm -rf $Q\'\n"$@"\n')
        self._script("x.sh", '#!/bin/sh\nrm -rf "$D"\n')
        for cmd in ("RUN_UNITS=1 zsh %s t python3 -m pytest $HOME/platform/test" % lock,
                    "RUN_UNITS=1 %s t python3 -m pytest $HOME/platform/test" % LOCK,
                    "sh ./x.sh $HOME/platform", "source ./x.sh $HOME/platform", "./x.sh $HOME/platform",
                    "%s t ./x.sh $HOME/platform" % LOCK):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.b(cmd), cmd)

    def test_still_blocks_rm_written_in_the_command(self):
        """같은 명령 안에서 직접 쓴 셸 글(-c·heredoc·같은 명령에서 만든 스크립트)과 스크립트 인자 자리의 rm 은 계속 막는다."""
        lock = "zsh ~/tools/run-lock.sh"
        for cmd, var in (("rm -rf $X", "$X"), ("sh -c 'rm -rf $X'", "$X"), ("bash -c 'rm -rf \"$X\"'", "$X"),
                         ("sh <<'E'\nrm -rf $X\nE", "$X"), ("cat <<'E' | bash\nrm -rf $X\nE", "$X"),
                         ("cat > ./made.sh <<'E'\nrm -rf $X\nE\nsh ./made.sh", "$X"),
                         ("%s t rm -rf $X" % lock, "$X"), ("%s t sh -c 'rm -rf $X'" % lock, "$X")):
            with self.subTest(cmd=cmd):
                why = self.b(cmd) or ""
                self.assertIn("rm-bare-var", why)
                self.assertIn("`%s`" % var, why)

    def test_fast_path_does_not_parse(self):
        """rm 과 $ 가 함께 든 글이 아니면 명령 풀기를 부르지 않는다(모든 Bash 앞이라)."""
        import unittest.mock
        with unittest.mock.patch("command_rules.libs.shell.parse", side_effect=AssertionError("parsed")):
            for cmd in ("ls -la", "rm -rf /tmp/x", "echo $HOME"):
                self.assertIsNone(self.b(cmd), cmd)


class CdFileOpTest(Env):
    """내장 판정 cd-file-op — cd·pushd 뒤 같은 명령의 파일 바꾸기를 설정 없이 막고 cd 없이 전체 경로를 쓰게 한다."""

    def c(self, cmd):
        return cmdrules.cd_file_op(cmd, self.cwd)

    def test_blocks_file_ops_after_cd(self):
        for cmd, name in (("cd /tmp/a && rm b", "rm"), ("cd /tmp/a; rm b", "rm"), ("cd /tmp/a || rm b", "rm"),
                          ("cd /tmp/a\nrm -rf b/*", "rm"), ("cd /tmp/a && mv b c", "mv"), ("cd /tmp/a; mv b c", "mv"),
                          ("cd /tmp/a || mv b c", "mv"), ("cd /tmp/a\nmv b c", "mv"), ("pushd a && cp b c", "cp"),
                          ("(cd a && chmod +x b.sh)", "chmod"), ("cd a && rmdir b", "rmdir"), ("cd a && touch b", "touch"),
                          ("cd a && ln -s /x b", "ln"), ("cd a && chown u:g b", "chown"), ("cd a && mkdir b", "mkdir"),
                          ("cd a && ls && rm -f ./b", "rm"), ("cd a && rm /abs/b", "rm"), ("cd a && mv /abs/b /abs/c", "mv"),
                          ("cd a && rm ~/b", "rm"), ('cd a && rm -f "${D:?}/b"', "rm")):
            with self.subTest(cmd=cmd):
                why = self.c(cmd) or ""
                self.assertIn("명령 규칙(내장) cd-file-op:", why)
                self.assertIn("`%s` 로 파일을 바꾼다" % name, why)
                self.assertIn("`%s /abs/dir/file`" % name, why)
                self.assertIn("git -C <dir>", why)

    def test_passes_full_paths_and_other_forms(self):
        for cmd in ("rm /abs/file", "cd dir && ls", "git -C x rm f", "cd a && git rm f", "rm b; ls", "rm b && cd a",
                    "echo cd && rm b", "x=$(cd a && pwd); rm /abs/b", "cd a && echo rm b", "cd a && rm 'unclosed",
                    "mv /abs/a /abs/b && ls"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.c(cmd), cmd)

    def test_fast_path_does_not_parse(self):
        """글에 cd·pushd 낱말과 파일 바꾸기 이름이 함께 없으면 명령 풀기를 부르지 않는다(모든 Bash 앞이라)."""
        import unittest.mock
        with unittest.mock.patch("command_rules.libs.shell.parse", side_effect=AssertionError("parsed")):
            for cmd in ("ls -la", "rm -rf /tmp/x", "cd a && ls", "abcd && rm x"):
                self.assertIsNone(self.c(cmd), cmd)


BUILD_MSG = "빌드는 잠금 안에서 돈다 — `zsh ~/tools/run-lock.sh <이름> ./gradlew …`."


def build_rule(**wrap):
    body = {"names": ["gradlew", "gradle"], "except": ["--version", "-v"], "with": "@lock_script"}
    body.update(wrap)
    return {"name": "build-lock", "wrap": body, "message": BUILD_MSG}


class NameWrapTest(Env):
    """wrap 의 이름 목록 꼴 — 이름이 맞는 명령은 `with` 로 감쌌을 때만, `except` 인자가 있으면 그냥 통과."""

    BLOCKED = ("./gradlew test", "gradle build", "/x/y/gradlew check", "gradlew", "cd a && ./gradlew test",
               "sh -c './gradlew test'", "nohup ./gradlew test &", "echo $(./gradlew test)", f"{QUIET} n ./gradlew test",
               "env A=1 ./gradlew test", "./gradlew test --version-check")
    PASSED = ("./gradlew --version", "gradle -v", "./gradlew -q --version", f"{LOCK} t ./gradlew test",
              f"{LOCK} t gradle build", "ssh machine-b './gradlew test'", "echo ./gradlew test", "ls gradlew",
              "cat ./gradlew", "git add gradlew", "ls")

    def setUp(self):
        super().setUp()
        self.wrap_rules, problems = cmdrules.merge([build_rule()], [], self.paths)
        self.assertEqual(problems, [])

    def test_blocked(self):
        for cmd in self.BLOCKED:
            with self.subTest(cmd=cmd):
                why = self.r(cmd, self.wrap_rules)
                self.assertIsNotNone(why, cmd)
                self.assertIn("명령 규칙 build-lock: 감싸지 않은", why)
                self.assertIn(BUILD_MSG, why)

    def test_passed(self):
        for cmd in self.PASSED:
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.r(cmd, self.wrap_rules), cmd)

    def test_old_kind_still_works_beside(self):
        rules, problems = cmdrules.merge(project_rules()["rules"] + [build_rule()], [], self.paths)
        self.assertEqual(problems, [])
        self.assertIn("unit-lock-pytest", self.r("pytest tests/", rules))
        self.assertIsNone(self.r(f"{LOCK} t pytest tests/", rules))
        self.assertIn("build-lock", self.r("./gradlew test", rules))
        self.assertIn("gradle-daemon-stop", self.r("./gradlew --stop", rules))
        self.assertIsNone(self.r(f"{LOCK} t ./gradlew test", rules))

    def test_except_is_optional(self):
        rules, problems = cmdrules.merge([build_rule(**{"except": []})], [], self.paths)
        self.assertEqual(problems, [])
        self.assertIsNotNone(self.r("./gradlew --version", rules))
        body = build_rule()
        del body["wrap"]["except"]
        rules, problems = cmdrules.merge([body], [], self.paths)
        self.assertEqual(problems, [])
        self.assertIsNotNone(self.r("./gradlew --version", rules))

    def test_bad_forms_are_dropped(self):
        both = build_rule(kind="pytest-wide")
        neither = {"name": "neither", "wrap": {"with": "@lock_script"}, "message": "m"}
        slash = build_rule(names=["./gradlew"])
        empty = build_rule(names=[])
        bad_except = build_rule(**{"except": "--version"})
        for raw in (both, neither, slash, empty, bad_except):
            with self.subTest(raw=raw):
                rules, problems = cmdrules.merge([raw], [], self.paths)
                self.assertEqual(rules, [])
                self.assertTrue(problems)
        rules, problems = cmdrules.merge([build_rule(typo=1)], [], self.paths)
        self.assertEqual(len(rules), 1)
        self.assertIn("wrap.typo", " ".join(problems))

    def test_relative_wrapper_in_project_rules(self):
        """프로젝트 규칙의 상대 `with` 는 그 규칙 파일이 든 저장소 꼭대기 기준 — 작업 경로마다 제 사본을 믿는다."""
        top = os.path.join(self.tmp, "top")
        os.makedirs(os.path.join(top, "tools"))
        script = os.path.join(top, "tools", "lock.sh")
        with open(script, "w") as f:
            f.write("#!/bin/sh\nexec \"$@\"\n")
        rules, problems = cmdrules.merge([build_rule(**{"with": "tools/lock.sh"})], [], {}, top=top)
        self.assertEqual(problems, [])
        self.assertEqual(rules[0]["with"], os.path.realpath(script))
        self.assertIsNone(cmdrules.judge("sh tools/lock.sh t ./gradlew test", top, rules))
        self.assertIsNotNone(cmdrules.judge("./gradlew test", top, rules))
        rules, problems = cmdrules.merge([], [build_rule(**{"with": "tools/lock.sh"})], {}, top=top)
        self.assertEqual(rules, [])
        self.assertIn("tools/lock.sh", " ".join(problems))

    def test_missing_wrapper_value_skips(self):
        rules, problems = cmdrules.merge([build_rule()], [], {})
        self.assertEqual(rules, [])
        self.assertIn("lock_script", " ".join(problems))

    def test_unreadable(self):
        self.assertIn("build-lock", self.r("./gradlew test 'x", self.wrap_rules))
        self.assertIsNone(self.r(f"{LOCK} t ./gradlew test 'x", self.wrap_rules))
        self.assertIsNone(self.r("./gradlew --version 'x", self.wrap_rules))
        self.assertIsNone(self.r("echo 'x", self.wrap_rules))


DOTDOT_MSG = "글롭 뒤 `..` 는 쓰지 않는다 — 펼친 뒤에야 경로가 정해진다. 실제 경로를 쓴다."


class GlobDotdotTest(Env):
    """glob-dotdot — 글롭 글자(따옴표·`\\` 밖) 뒤에 `..` 마디가 오는 낱말을 막는다. 규칙이 있을 때만(켜고 끄기 = 규칙을 두고 빼기)."""

    BLOCKED = ("ls backend/*/../x", "cat a/b?/../c", "ls x/[ab]/../y", "ls a/* && ls b/*/..", "echo $(ls a/*/../b)",
               "ls a/*/../../b", "ls ./*/.. ", 'ls "a"/*/../b')
    PASSED = ("ls ../*", "ls ../../a/*", "echo {1..3}", "ls 'a*/../b'", 'ls "a/*/../b"', "ls a\\*/../b", "ls a*..b",
              "ls a/*/..b", "cat <<'EOF'\nls a/*/../b\nEOF", "ls # a/*/../b", "echo ${x:-*}/../y", "echo $((2*3))/../y",
              "ls", "cd .. && ls *")

    def setUp(self):
        super().setUp()
        self.dot_rules, problems = cmdrules.merge([{"name": "glob-dotdot", "glob-dotdot": {}, "message": DOTDOT_MSG}], [],
                                                  self.paths)
        self.assertEqual(problems, [])

    def test_blocked(self):
        for cmd in self.BLOCKED:
            with self.subTest(cmd=cmd):
                why = self.r(cmd, self.dot_rules)
                self.assertIsNotNone(why, cmd)
                self.assertIn("명령 규칙 glob-dotdot:", why)
                self.assertIn(DOTDOT_MSG, why)
        self.assertIn("backend/*/../x", self.r("ls backend/*/../x", self.dot_rules))

    def test_passed(self):
        for cmd in self.PASSED:
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.r(cmd, self.dot_rules), cmd)

    def test_off_without_rule(self):
        self.assertIsNone(self.r("ls backend/*/../x"))

    def test_unreadable(self):
        self.assertIsNotNone(self.r("ls a/*/../b 'x", self.dot_rules))
        self.assertIsNone(self.r("ls a/* 'x", self.dot_rules))

    def test_bad_form(self):
        for body in ([], {"typo": 1}):
            with self.subTest(body=body):
                rules, problems = cmdrules.merge([{"name": "g", "glob-dotdot": body, "message": "m"}], [], {})
                self.assertEqual(len(rules), 1 if isinstance(body, dict) else 0)
                self.assertTrue(problems)


DENY_MSG = "세션 권한(permissions.deny)이 막은 자리다 — 셸로 돌아 읽거나 쓰지 않는다."


class SettingsDenyTest(Env):
    """settings-deny — 세션 홈·프로젝트 설정의 permissions.deny 의 Read·Edit·Write 규칙이 잡는 경로를 셸로 읽거나 쓰면 막는다."""

    def setUp(self):
        super().setUp()
        saved = os.environ.get("CLAUDE_CONFIG_DIR")
        self.addCleanup(lambda: os.environ.__setitem__("CLAUDE_CONFIG_DIR", saved) if saved is not None
                        else os.environ.pop("CLAUDE_CONFIG_DIR", None))
        self.config = os.path.join(self.tmp, "session-home")
        os.makedirs(self.config)
        os.environ["CLAUDE_CONFIG_DIR"] = self.config
        t = self.tmp
        for rel in ("secret/a.txt", "locked/b", "z/k.txt", "z/y/k.txt", "work/ok.txt", "work/.env", "work/data/x",
                    "home/notes/n.txt", "home/notes/n.md", "secretive/x"):
            path = os.path.join(t, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write("x\n")
        self.home_settings = os.path.join(self.config, "settings.json")
        self.write(self.home_settings, ["Read(/%s/secret/**)" % t, "Edit(%s/locked/**)" % t, "Write(~/notes/*.txt)",
                                        "Read(.env)", "Read(/%s/z/**/k.txt)" % t, "Bash(rm *)", "Read"])
        self.project_settings = os.path.join(self.cwd, ".claude", "settings.local.json")
        self.write(self.project_settings, ["Read(/data/**)"])
        self.deny_rules = self.make({})

    def write(self, path, deny):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            json.dump({"permissions": {"deny": deny}}, f)

    def make(self, body):
        rules, problems = cmdrules.merge([{"name": "settings-deny", "settings-deny": body, "message": DENY_MSG}], [],
                                         self.paths)
        self.assertEqual(problems, [])
        return rules

    def blocked(self):
        t = self.tmp
        return ("cat %s/secret/a.txt" % t, "head -n 3 %s/secret/a.txt" % t, "sed -n 1p %s/secret/a.txt" % t,
                "grep x %s/secret/a.txt" % t, "grep -e x -- %s/secret/a.txt" % t, "cp %s/secret/a.txt /dev/null" % t,
                "wc -l < %s/secret/a.txt" % t, "cat %s/secret/*" % t, "cat .env", "cd %s && cat secret/a.txt" % t,
                "D=%s/secret; cat $D/a.txt" % t, "cat %s/z/k.txt" % t, "cat %s/z/y/k.txt" % t,
                "cat %s/data/x" % self.cwd, "cat data/x", "sh %s/secret/a.txt" % t, "ls | cat %s/secret/a.txt" % t,
                "echo x > %s/locked/b" % t, "echo x >> %s/locked/new" % t, "tee %s/locked/b < ok.txt" % t,
                "cp ok.txt %s/locked/" % t, "mv ok.txt %s/locked/b" % t, "touch ~/notes/new.txt",
                "sed -i s/a/b/ %s/locked/b" % t, "rm %s/locked/b" % t)

    def passed(self):
        t = self.tmp
        return ("ls %s/secret" % t, "echo %s/secret/a.txt" % t, "cat ok.txt", "echo x > %s/other" % t,
                "grep secret ok.txt", "grep %s/secret/a.txt ok.txt" % t, "cat %s/locked/b" % t,
                "echo x > %s/secret/new" % t, "ssh m 'cat %s/secret/a.txt'" % t, "cat ~/notes/n.md", "cat .envrc",
                "cat %s/secretive/x" % t, "cat %s/z/k.md" % t, "cat $UNKNOWN/a.txt", "ls", "git status")

    def test_blocked(self):
        for cmd in self.blocked():
            with self.subTest(cmd=cmd):
                why = self.r(cmd, self.deny_rules)
                self.assertIsNotNone(why, cmd)
                self.assertIn("명령 규칙 settings-deny:", why)
                self.assertIn(DENY_MSG, why)

    def test_passed(self):
        for cmd in self.passed():
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.r(cmd, self.deny_rules), cmd)

    def test_message_names_rule_and_file(self):
        why = self.r("cat %s/secret/a.txt" % self.tmp, self.deny_rules)
        self.assertIn("Read(/%s/secret/**)" % self.tmp, why)
        self.assertIn(self.home_settings, why)
        why = self.r("echo x > %s/locked/b" % self.tmp, self.deny_rules)
        self.assertIn("Edit(%s/locked/**)" % self.tmp, why)
        why = self.r("cat data/x", self.deny_rules)
        self.assertIn("Read(/data/**)", why)
        self.assertIn(self.project_settings, why)

    def test_symlinked_form(self):
        link = os.path.join(self.tmp, "link")
        os.symlink(self.tmp, link)
        self.assertIsNotNone(self.r("cat %s/secret/a.txt" % link, self.deny_rules))

    @unittest.skipUnless(sys.platform == "darwin", "대소문자를 가리지 않는 파일 시스템")
    def test_case_folded_on_darwin(self):
        self.assertIsNotNone(self.r("cat %s/SECRET/a.txt" % self.tmp, self.deny_rules))

    def test_kinds(self):
        rules = self.make({"kinds": ["Edit"]})
        self.assertIsNone(self.r("cat %s/secret/a.txt" % self.tmp, rules))
        self.assertIsNotNone(self.r("echo x > %s/locked/b" % self.tmp, rules))
        self.assertIsNone(self.r("touch ~/notes/new.txt", rules))

    def test_extra_files(self):
        extra = os.path.join(self.tmp, "extra.json")
        self.write(extra, ["Read(/%s/secretive/**)" % self.tmp])
        rules = self.make({"files": [extra]})
        why = self.r("cat %s/secretive/x" % self.tmp, rules)
        self.assertIn(extra, why)

    def test_no_settings_no_block(self):
        os.environ["CLAUDE_CONFIG_DIR"] = os.path.join(self.tmp, "empty-home")
        os.remove(self.project_settings)
        self.assertIsNone(self.r("cat %s/secret/a.txt" % self.tmp, self.deny_rules))

    def test_broken_settings_file_is_skipped(self):
        with open(self.project_settings, "w") as f:
            f.write("{")
        self.assertIsNotNone(self.r("cat %s/secret/a.txt" % self.tmp, self.deny_rules))
        self.assertIsNone(self.r("cat data/x", self.deny_rules))

    def test_unreadable(self):
        self.assertIsNotNone(self.r("cat %s/secret/a.txt 'x" % self.tmp, self.deny_rules))
        self.assertIsNone(self.r("cat ok.txt 'x", self.deny_rules))

    def test_bad_forms(self):
        for body in ({"kinds": ["Bash"]}, {"kinds": "Read"}, {"kinds": []}, {"files": "x.json"}, {"files": ["rel.json"]}):
            with self.subTest(body=body):
                rules, problems = cmdrules.merge([{"name": "d", "settings-deny": body, "message": "m"}], [], {})
                self.assertTrue(problems, body)


class NewKindsHookTest(HookTest):
    """새 꼴(이름 목록 wrap·glob-dotdot·settings-deny)이 훅 전체에서도 건다 — 프로젝트 규칙 파일의 상대 `with`."""

    def test_hook(self):
        os.makedirs(os.path.join(self.repo, "tools"))
        with open(os.path.join(self.repo, "tools", "lock.sh"), "w") as f:
            f.write("#!/bin/sh\nexec \"$@\"\n")
        config = os.path.join(self.tmp, "session-home")
        os.makedirs(config)
        with open(os.path.join(config, "settings.json"), "w") as f:
            json.dump({"permissions": {"deny": ["Read(//%s/secret/**)" % self.tmp]}}, f)
        self.env["CLAUDE_CONFIG_DIR"] = config
        self.project({"rules": [build_rule(**{"with": "tools/lock.sh"}),
                                {"name": "glob-dotdot", "glob-dotdot": {}, "message": DOTDOT_MSG},
                                {"name": "settings-deny", "settings-deny": {}, "message": DENY_MSG}]})
        for cmd, why in (("./gradlew test", "build-lock"), ("ls a/*/../b", "glob-dotdot"),
                         ("cat %s/secret/a.txt" % self.tmp, "settings-deny")):
            with self.subTest(cmd=cmd):
                done = self.hook(cmd)
                self.assertEqual(done.returncode, 2, done.stderr)
                self.assertIn("%s 명령 규칙 %s:" % (TAG, why), done.stderr)
        for cmd in ("sh tools/lock.sh t ./gradlew test", "./gradlew --version", "ls ../*", "cat README"):
            with self.subTest(cmd=cmd):
                done = self.hook(cmd)
                self.assertEqual((done.returncode, done.stderr), (0, ""), cmd)
        code, report = self.check()
        self.assertEqual(code, 0, report)
        self.assertEqual([(r["name"], r["kind"]) for r in report["active"]],
                         [("build-lock", "wrap"), ("glob-dotdot", "glob-dotdot"), ("settings-deny", "settings-deny")])


ARTIFACT_MSG = "아티팩트 금지 — 시각 자료는 로컬 HTML 파일로 만들어 브라우저에서 연다"


def tool_rule(**extra):
    rule = {"name": "no-artifacts", "tool-deny": {"names": ["mcp__claude-artifacts__*"]}, "message": ARTIFACT_MSG}
    rule.update(extra)
    return rule


class ToolDenyTest(Env):
    """도구 막기 `tool-deny` — mcp 도구 이름을 glob 으로 맞대 막는다(Bash 판정과 따로)."""

    def test_judge_tool(self):
        rules, problems = cmdrules.merge([tool_rule()], [], {})
        self.assertEqual(problems, [])
        self.assertEqual(rules[0]["kind"], "tool-deny")
        for name in ("mcp__claude-artifacts__publish_version", "mcp__claude-artifacts__read_artifact",
                     "mcp__claude-artifacts__guide"):
            with self.subTest(name=name):
                why = cmdrules.judge_tool(name, rules)
                self.assertIn("명령 규칙 no-artifacts:", why)
                self.assertIn(name, why)
                self.assertIn(ARTIFACT_MSG, why)
        for name in ("mcp__easel__chart", "mcp__claude-artifactsX__guide", "Bash", "", None):
            with self.subTest(name=name):
                self.assertIsNone(cmdrules.judge_tool(name, rules))
        self.assertIsNone(cmdrules.judge_tool("mcp__claude-artifacts__guide", []))

    def test_bash_judge_skips_tool_rules(self):
        """Bash 판정은 도구 규칙을 보지 않는다 — 같은 목록에 섞여 있어도(읽지 못한 명령도)."""
        rules, _ = cmdrules.merge([tool_rule()], [], {})
        self.assertIsNone(self.r("echo mcp__claude-artifacts__guide", rules))
        self.assertIsNone(self.r("echo 'mcp__claude-artifacts__guide", rules))
        self.assertTrue(self.r(SEND, self.rules + rules))

    def test_bad_forms_are_dropped(self):
        bad = [{"name": "no-names", "tool-deny": {}, "message": "m"},
               {"name": "empty", "tool-deny": {"names": []}, "message": "m"},
               {"name": "not-mcp", "tool-deny": {"names": ["Read"]}, "message": "m"},
               {"name": "spaced", "tool-deny": {"names": ["mcp__a b"]}, "message": "m"},
               {"name": "not-list", "tool-deny": {"names": "mcp__x__*"}, "message": "m"},
               tool_rule(name="typo", remote=True, **{"tool-deny": {"names": ["mcp__x__*"], "extra": 1}})]
        rules, problems = cmdrules.merge(bad, [], {})
        self.assertEqual([r["name"] for r in rules], ["typo"])
        text = " ".join(problems)
        for word in ("no-names", "empty", "not-mcp", "spaced", "not-list", "tool-deny.extra", "remote"):
            self.assertIn(word, text)

    def test_scope(self):
        rules, _ = cmdrules.merge([tool_rule(agents=["marketer"])], [], {})
        self.assertFalse(cmdrules.applies(rules[0], {"STUDIO_AGENT": "other"}))
        self.assertTrue(cmdrules.applies(rules[0], {"STUDIO_AGENT": "marketer"}))


class ToolDenyHookTest(HookTest):
    """도구 막기의 훅 전체 — mcp 도구 이름으로 부르면 PreToolUse JSON(permissionDecision deny + 까닭), 종료 0."""

    def tool(self, name, session=None, cwd=None):
        payload = {"tool_name": name, "tool_input": {"title": "x", "content": "<!DOCTYPE html>"}, "cwd": cwd or self.repo}
        if session:
            payload["session_id"] = session
        return subprocess.run([sys.executable, ENTRY, "pre-tool"], input=json.dumps(payload), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, env=self.env, cwd=cwd or self.repo)

    def denied(self, done):
        self.assertEqual(done.returncode, 0, done.stderr)
        out = json.loads(done.stdout)["hookSpecificOutput"]
        self.assertEqual((out["hookEventName"], out["permissionDecision"]), ("PreToolUse", "deny"))
        return out["permissionDecisionReason"]

    def test_machine_rule_denies_with_reason(self):
        self.machine({"rules": [tool_rule()]})
        why = self.denied(self.tool("mcp__claude-artifacts__publish_version"))
        self.assertIn("%s 명령 규칙 no-artifacts:" % TAG, why)
        self.assertIn(ARTIFACT_MSG, why)
        done = self.tool("mcp__easel__chart")
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))
        self.assertEqual(self.hook("ls").returncode, 0)  # Bash 는 그대로

    def test_project_rule_denies(self):
        self.project({"rules": [tool_rule()]})
        self.assertIn(ARTIFACT_MSG, self.denied(self.tool("mcp__claude-artifacts__guide")))
        code, report = self.check()
        self.assertEqual(code, 0, report)
        self.assertEqual([(r["name"], r["kind"]) for r in report["active"]], [("no-artifacts", "tool-deny")])

    def test_no_rules_passes_quietly(self):
        for cwd in (self.repo, self.tmp):
            done = self.tool("mcp__claude-artifacts__publish_version", cwd=cwd)
            self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))

    def test_broken_config_does_not_block(self):
        self.project("{ not json")
        done = self.tool("mcp__claude-artifacts__publish_version", session="t1")
        self.assertEqual(done.returncode, 0)
        self.assertIn("JSON 이 아니다", done.stderr)
        out = json.loads(done.stdout)["hookSpecificOutput"]
        self.assertNotIn("permissionDecision", out)
        self.assertIn("JSON 이 아니다", out["additionalContext"])
        with open(self.settings, "w") as f:
            f.write("{")
        self.env["STUDIO_SETTINGS"] = self.settings
        done = self.tool("mcp__claude-artifacts__publish_version", session="t2")
        self.assertEqual(done.returncode, 0)
        self.assertNotIn("permissionDecision", done.stdout)
        self.project({"rules": [tool_rule(**{"tool-deny": {"names": ["Read"]}})]})  # 꼴이 틀린 규칙 — 빼고 알림
        done = self.tool("mcp__claude-artifacts__publish_version", session="t3")
        self.assertEqual(done.returncode, 0)
        self.assertNotIn("permissionDecision", done.stdout)
        self.assertIn("mcp__", done.stderr)

    def test_scoped_to_agents(self):
        self.machine({"rules": [tool_rule(agents=["marketer"])]})
        self.env.pop("STUDIO_AGENT", None)  # 이 세션의 이름이 새지 않게
        done = self.tool("mcp__claude-artifacts__publish_version")
        self.assertEqual((done.returncode, done.stdout), (0, ""))
        self.env["STUDIO_AGENT"] = "marketer"
        self.denied(self.tool("mcp__claude-artifacts__publish_version"))


class SubagentModelHookTest(HookTest):
    """내장 판정 subagent-model — 모든 세션의 Agent·Task 부름은 model 을 적어야 하고 fable 은 세팅
    agents.command-rules.allow_fable 이 true 일 때만 지나간다. 막으면 PreToolUse JSON(permissionDecision deny + 까닭), 종료 0."""

    def spawn(self, model, tool="Agent", cwd=None, extra=None):
        data = {"description": "찾기", "prompt": "읽기만", "subagent_type": "general-purpose"}
        if model is not None:
            data["model"] = model
        data.update(extra or {})
        payload = {"tool_name": tool, "tool_input": data, "cwd": cwd or self.repo}
        return subprocess.run([sys.executable, ENTRY, "pre-tool"], input=json.dumps(payload), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, env=self.env, cwd=cwd or self.repo)

    def denied(self, done):
        self.assertEqual(done.returncode, 0, done.stderr)
        out = json.loads(done.stdout)["hookSpecificOutput"]
        self.assertEqual((out["hookEventName"], out["permissionDecision"]), ("PreToolUse", "deny"))
        return out["permissionDecisionReason"]

    def passed(self, done):
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))

    def test_missing_or_empty_model_blocked(self):
        for tool in ("Agent", "Task"):
            for model in (None, "", "   ", 3):
                with self.subTest(tool=tool, model=model):
                    why = self.denied(self.spawn(model, tool))
                    self.assertIn("%s 명령 규칙(내장) subagent-model:" % TAG, why)
                    self.assertIn("opus 나 sonnet", why)

    def test_fable_blocked_by_default(self):
        for cwd in (self.repo, self.tmp):  # 저장소 안·밖(세팅 없음)
            for model in ("fable", "Claude-FABLE-5", " fable[1m] "):
                with self.subTest(cwd=cwd, model=model):
                    why = self.denied(self.spawn(model, cwd=cwd))
                    self.assertIn("fable", why)
                    self.assertIn("agents.command-rules.allow_fable", why)

    def test_opus_sonnet_pass(self):
        for model in ("opus", "sonnet", "claude-opus-5-5", "haiku"):
            with self.subTest(model=model):
                self.passed(self.spawn(model))
                self.passed(self.spawn(model, "Task"))

    def test_allow_fable_setting(self):
        self.machine({"allow_fable": True})
        self.passed(self.spawn("fable"))
        self.passed(self.spawn("Claude-Fable-5"))
        self.assertIn("opus 나 sonnet", self.denied(self.spawn(None)))  # 빈 model 은 그대로 막는다
        code, report = self.check()
        self.assertEqual(code, 0, report)
        self.assertIs(report["allow_fable"], True)

    def test_allow_fable_off_or_wrong_shape_blocks(self):
        for value in (False, "true", 1, None):
            with self.subTest(value=value):
                self.machine({"allow_fable": value} if value is not None else {})
                self.denied(self.spawn("fable"))
                code, report = self.check()
                self.assertIs(report["allow_fable"], False)
                if value in (False, None):
                    self.assertEqual(code, 0, report)
                else:
                    self.assertEqual(code, 1, report)
                    self.assertTrue(any("allow_fable" in p for p in report["problems"]), report)

    def test_broken_settings_blocks_fable_but_not_named_models(self):
        with open(self.settings, "w") as f:
            f.write("{")
        self.env["STUDIO_SETTINGS"] = self.settings
        self.denied(self.spawn("fable"))
        done = self.spawn("opus")
        self.assertEqual((done.returncode, done.stdout), (0, ""))

    def test_other_tools_untouched(self):
        payload = {"tool_name": "Read", "tool_input": {"file_path": "/x"}, "cwd": self.repo}
        done = subprocess.run([sys.executable, ENTRY, "pre-tool"], input=json.dumps(payload), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, env=self.env, cwd=self.repo)
        self.passed(done)

    def test_judge_function(self):
        self.assertIsNone(cmdrules.subagent_model({"model": "opus"}))
        self.assertTrue(cmdrules.subagent_model({}))
        self.assertTrue(cmdrules.subagent_model({"model": "FABLE"}))
        self.assertIsNone(cmdrules.subagent_model({"model": "FABLE"}, allow_fable=True))
        self.assertTrue(cmdrules.subagent_model({"model": ""}, allow_fable=True))


# ── 내장 판정 secret-read 와 secret-view(비밀 파일·Vault 비밀을 값 그대로 읽지 않고 키 이름과 꼴만 본다) ──

FAKE_TOKEN = "sk-ant-oat-FAKE0123456789abcdef"
FAKE_PASSWORD = "hunter2"
VIEW = "python3 %s secret-view" % ENTRY

SECRET_BLOCKED = (
    # (명령, 막는 글에 나올 낱말)
    ("cat .claude/studio.local.json", ".claude/studio.local.json"),
    ("cat ~/.claude/studio.local.json", "studio.local.json"),
    ("head -n 5 tokens.json", "tokens.json"),
    ("tail .env", ".env"),
    ("less .env.local", ".env.local"),
    ("more .env.production", ".env.production"),
    ("jq . studio.local.json", "studio.local.json"),
    ("jq '.agents' /x/.claude/studio.local.json", "/x/.claude/studio.local.json"),
    ("sed -n 1,5p .env", ".env"),
    ("awk -F= '{print $2}' .env", ".env"),
    ("grep TOKEN .env", ".env"),
    ("grep -n token studio.local.json", "studio.local.json"),
    ("rg -n KEY .env.local", ".env.local"),
    ("cut -d= -f2 .env", ".env"),
    ("xxd tokens.json", "tokens.json"),
    ("base64 .env", ".env"),
    ("strings tokens.json", "tokens.json"),
    ("cat < .env", ".env"),
    ("cat a.txt .env | sort", ".env"),
    ("diff .env .env.example", ".env"),
    ("bash -c 'cat .env'", ".env"),
    ("ssh machine-b cat ~/.claude/studio.local.json", "studio.local.json"),
    ("ssh machine-b 'jq . /w/.claude/studio.local.json'", "/w/.claude/studio.local.json"),
    ("python3 -c \"import json; print(json.load(open('.claude/studio.local.json')))\"", "studio.local.json"),
    ("python3 - <<'E'\nprint(open('.env').read())\nE", ".env"),
    ("node -e \"console.log(require('fs').readFileSync('.env', 'utf8'))\"", ".env"),
    ("vault kv get secret/app", "vault kv get"),
    ("vault kv get -field=password secret/app", "vault kv get"),
    ("vault kv get -format=json secret/app | jq .", "vault kv get"),
    ("vault read secret/data/app", "vault read"),
    ("ssh machine-b vault kv get secret/app", "vault kv get"),
    ("curl -s -H 'X-Vault-Token: x' https://vault.example:8200/v1/secret/data/app", "/v1/secret/data/app"),
    ("curl -X GET https://vault.example/v1/secret/data/app", "/v1/secret/data/app"),
    ("curl -G -d version=2 https://vault.example/v1/secret/data/app", "/v1/secret/data/app"),
    ("wget -qO- https://vault.example/v1/secret/data/app", "/v1/secret/data/app"),
)

SECRET_PASSED = (
    "secret-put secret/app PASSWORD",
    "vault kv put secret/app a=b",
    "vault kv patch secret/app a=b",
    "vault kv list secret/",
    "vault kv metadata get secret/app",
    "vault read sys/health",
    "vault kv get -format=json secret/app | %s -" % VIEW,
    "vault kv get -format=json secret/app | python3 %s secret-view -" % os.path.join(".", "command_rules", "main.py"),
    "python3 /x/plugins/agents/src/scripts/agent_auth/main.py show",
    "ls -la .claude/studio.local.json",
    "stat .env",
    "test -f .env && echo y",
    "chmod 600 .claude/studio.local.json",
    "git -C /x check-ignore -q .claude/studio.local.json",
    "git status",
    "grep -l TOKEN .env",
    "grep -c TOKEN .env",
    "grep -q TOKEN .env && echo y",
    "rg -l KEY .env.local",
    "wc -l .env",
    "shasum -a 256 tokens.json",
    "cat .env.example",
    "cat .env.sample",
    "head .env.template",
    "%s .claude/studio.local.json" % VIEW,
    "%s .env" % VIEW,
    "echo 'cat .env'",
    "echo .claude/studio.local.json",
    "printf '%s\\n' 'jq . studio.local.json'",
    "git commit -m 'cat studio.local.json 을 막는다'",
    "source .env",
    "cp .env.example .env",
    "sed -i '' 's/a/b/' .env",
    "cat README.md environment.txt",
    "python3 -c 'import os; print(os.environ[\"HOME\"])'",
    "curl -X PUT -d @body.json https://vault.example/v1/secret/data/app",
    "curl -d '{}' https://vault.example/v1/secret/data/app",
    "curl https://vault.example/v1/secret/metadata/app",
    "curl -s https://vault.example/v1/secret/data/app | %s -" % VIEW,
    "wget --post-data=x https://vault.example/v1/secret/data/app",
    "cat 'unclosed .env",
)


class SecretReadTest(Env):
    """내장 판정 secret-read — 비밀 파일(studio.local.json·tokens.json·.env·.env.* — 본보기 .example·.sample·.template 빼고)과
    Vault 비밀을 값 그대로 읽는 명령을 설정 없이 막고, 막는 글에 secret-view 의 정확한 줄을 준다."""

    def s(self, cmd):
        return cmdrules.secret_read(cmd, self.cwd)

    def test_blocks_raw_reads(self):
        for cmd, word in SECRET_BLOCKED:
            with self.subTest(cmd=cmd):
                why = self.s(cmd) or ""
                self.assertIn("명령 규칙(내장) secret-read:", why)
                self.assertIn(word, why)
                self.assertIn("%s" % ENTRY, why)
                self.assertIn("secret-view", why)

    def test_passes_writes_names_and_views(self):
        for cmd in SECRET_PASSED:
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.s(cmd), cmd)

    def test_message_gives_exact_line(self):
        self.assertIn("`%s .env`" % VIEW, self.s("cat .env"))
        self.assertIn("`vault kv get -format=json secret/app | %s -`" % VIEW, self.s("vault kv get secret/app"))
        self.assertIn("`vault kv get -format=json secret/data/app | %s -`" % VIEW, self.s("vault read secret/data/app"))

    def test_glob_that_picks_a_secret_file(self):
        for name in (".env", "notes.txt"):
            with open(os.path.join(self.cwd, name), "w") as f:
                f.write("A=%s\n" % FAKE_PASSWORD)
        self.assertIn(os.path.join(self.cwd, ".env"), self.s("cat .env*") or "")
        self.assertIsNone(self.s("cat *.txt"))

    def test_names(self):
        for name in ("studio.local.json", "/a/tokens.json", ".env", "x/.env.local", ".env.production", "/a/.env/"):
            self.assertTrue(cmdrules.secret_name(name), name)
        for name in (".env.example", ".env.SAMPLE", ".env.template", "env", "a.env.txt", "environment", "tokens.json.bak",
                     "studio.json", ""):
            self.assertFalse(cmdrules.secret_name(name), name)

    def test_fast_path_does_not_parse(self):
        """비밀 이름·vault·v1/secret 글이 없으면 명령 풀기를 부르지 않는다(모든 Bash 앞이라)."""
        import unittest.mock
        with unittest.mock.patch("command_rules.libs.shell.parse", side_effect=AssertionError("parsed")):
            for cmd in ("ls -la", "cat README.md", "grep -rn x src", "curl https://example.com/v1/items"):
                self.assertIsNone(self.s(cmd), cmd)

    def test_tool_judge(self):
        for path in ("/x/.claude/studio.local.json", "/x/tokens.json", "/x/.env", "/x/.env.local"):
            with self.subTest(path=path):
                why = cmdrules.secret_tool("Read", {"file_path": path}) or ""
                self.assertIn("secret-read", why)
                self.assertIn("%s %s" % (VIEW, path), why)
        for path in ("/x/.env.example", "/x/README.md", "/x/environment.py", None):
            self.assertIsNone(cmdrules.secret_tool("Read", {"file_path": path}), path)
        for data in ({"pattern": "T", "path": "/x/.env", "output_mode": "content"},
                     {"pattern": "T", "path": "/x/.claude/studio.local.json", "output_mode": "content"},
                     {"pattern": "T", "glob": "*.env*", "output_mode": "content"},
                     {"pattern": "T", "glob": "**/tokens.json", "output_mode": "content"}):
            with self.subTest(data=data):
                self.assertIn("secret-read", cmdrules.secret_tool("Grep", data) or "")
        for data in ({"pattern": "T", "path": "/x/.env"}, {"pattern": "T", "path": "/x/.env", "output_mode": "count"},
                     {"pattern": "T", "path": "/x/.env", "output_mode": "files_with_matches"},
                     {"pattern": "T", "path": "/x/src", "output_mode": "content"},
                     {"pattern": "T", "glob": "*.py", "output_mode": "content"},
                     {"pattern": "T", "path": "/x/.env.example", "output_mode": "content"}):
            with self.subTest(data=data):
                self.assertIsNone(cmdrules.secret_tool("Grep", data))
        self.assertIsNone(cmdrules.secret_tool("Edit", {"file_path": "/x/.env"}))
        self.assertIsNone(cmdrules.secret_tool("Read", "nonsense"))


class SecretReadHookTest(HookTest):
    """훅 pre-tool 전체 — Bash 는 종료 2와 stderr 한 줄, Read·Grep 은 PreToolUse deny JSON(종료 0). 설정 없이 늘."""

    def tool(self, name, data):
        payload = {"tool_name": name, "tool_input": data, "cwd": self.repo}
        return subprocess.run([sys.executable, ENTRY, "pre-tool"], input=json.dumps(payload), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, env=self.env, cwd=self.repo)

    def test_bash_blocked_without_settings(self):
        for cmd in ("cat .claude/studio.local.json", "vault kv get secret/app", "grep TOKEN .env"):
            with self.subTest(cmd=cmd):
                done = self.hook(cmd)
                self.assertEqual(done.returncode, 2, done.stderr)
                self.assertIn("%s 명령 규칙(내장) secret-read:" % TAG, done.stderr)
                self.assertIn(VIEW, done.stderr)

    def test_bash_passes(self):
        for cmd in ("ls .claude/studio.local.json", "vault kv get -format=json secret/app | %s -" % VIEW,
                    "%s .env" % VIEW, "grep -l TOKEN .env"):
            with self.subTest(cmd=cmd):
                done = self.hook(cmd)
                self.assertEqual((done.returncode, done.stderr), (0, ""), cmd)

    def test_read_and_grep_denied(self):
        for name, data in (("Read", {"file_path": os.path.join(self.repo, ".claude", "studio.local.json")}),
                           ("Read", {"file_path": os.path.join(self.repo, ".env")}),
                           ("Grep", {"pattern": "T", "path": os.path.join(self.repo, ".env"), "output_mode": "content"})):
            with self.subTest(name=name, data=data):
                done = self.tool(name, data)
                self.assertEqual(done.returncode, 0, done.stderr)
                out = json.loads(done.stdout)["hookSpecificOutput"]
                self.assertEqual((out["hookEventName"], out["permissionDecision"]), ("PreToolUse", "deny"))
                self.assertIn("secret-read", out["permissionDecisionReason"])
                self.assertIn(VIEW, out["permissionDecisionReason"])

    def test_read_grep_edit_write_pass(self):
        for name, data in (("Read", {"file_path": os.path.join(self.repo, ".env.example")}),
                           ("Read", {"file_path": os.path.join(self.repo, "README.md")}),
                           ("Grep", {"pattern": "T", "path": os.path.join(self.repo, ".env")}),
                           ("Edit", {"file_path": os.path.join(self.repo, ".env"), "old_string": "a", "new_string": "b"}),
                           ("Write", {"file_path": os.path.join(self.repo, ".claude", "studio.local.json"), "content": "{}"})):
            with self.subTest(name=name):
                done = self.tool(name, data)
                self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))


class SecretViewTest(Env):
    """secret-view — 키 이름과 꼴만 보이고 값은 모두 ***. 가짜 값(FAKE_TOKEN·FAKE_PASSWORD)이 어떤 꼴로도 결과에 나오지 않는다."""

    def view(self, *args, stdin=""):
        return subprocess.run([sys.executable, ENTRY, "secret-view"] + list(args), input=stdin, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, cwd=self.cwd)

    def clean(self, done):
        for text in (done.stdout, done.stderr):
            for secret in (FAKE_TOKEN, FAKE_PASSWORD, FAKE_TOKEN[:12], "FAKE", "hunt"):
                self.assertNotIn(secret, text)

    def write(self, name, text):
        path = os.path.join(self.cwd, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        return path

    def test_settings_file_shape_only(self):
        data = {"agents": {"agent-auth": {"tokens": {"main": {"token": FAKE_TOKEN, "account": FAKE_PASSWORD, "issued": None,
                                                              "policy": {"order": 1, "enabled": True, "ratio": 0.5}}}}},
                "list": [FAKE_PASSWORD, 3, [FAKE_TOKEN]], "empty": {}, "none": []}
        path = self.write(os.path.join(".claude", "studio.local.json"), json.dumps(data))
        done = self.view(path)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.clean(done)
        shown = json.loads(done.stdout.split("\n", 1)[1])
        tokens = shown["agents"]["agent-auth"]["tokens"]["main"]
        self.assertEqual(tokens["token"], "***(글)")
        self.assertEqual(tokens["issued"], "***(null)")
        self.assertEqual(tokens["policy"], {"order": "***(수)", "enabled": "***(참거짓)", "ratio": "***(수)"})
        self.assertEqual(shown["list"], ["***(글)", "***(수)", ["***(글)"]])
        self.assertEqual((shown["empty"], shown["none"]), ({}, []))

    def test_vault_json_from_stdin(self):
        payload = json.dumps({"request_id": FAKE_PASSWORD, "data": {"data": {"password": FAKE_PASSWORD, "api": FAKE_TOKEN},
                                                                    "metadata": {"version": 3}}})
        done = self.view("-", stdin=payload)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.clean(done)
        self.assertIn('"password": "***(글)"', done.stdout)
        self.assertIn('"version": "***(수)"', done.stdout)

    def test_env_lines(self):
        path = self.write(".env", "# token %s\nexport API_KEY=%s\n\nPASSWORD = '%s'\nEMPTY=\n" % (FAKE_TOKEN, FAKE_TOKEN,
                                                                                                  FAKE_PASSWORD))
        done = self.view(path)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.clean(done)
        self.assertEqual(done.stdout.splitlines()[1:], ["# ***", "export API_KEY=***", "", "PASSWORD=***", "EMPTY=***"])

    def test_other_text_counts_only(self):
        for text in ("plain %s line\nA=%s\n" % (FAKE_PASSWORD, FAKE_TOKEN), "Key Value\n--- -----\npassword %s\n" % FAKE_PASSWORD):
            with self.subTest(text=text):
                done = self.view("-", stdin=text)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.clean(done)
                self.assertIn("줄 %d, 바이트 %d" % (len(text.splitlines()), len(text.encode())), done.stdout)

    def test_scalar_and_empty(self):
        done = self.view("-", stdin=json.dumps(FAKE_TOKEN))
        self.clean(done)
        self.assertIn('"***(글)"', done.stdout)
        done = self.view("-", stdin="")
        self.assertIn("줄 0, 바이트 0", done.stdout)

    def test_open_failure_and_usage(self):
        done = self.view(os.path.join(self.cwd, "missing.env"))
        self.assertEqual((done.returncode, done.stdout), (2, ""))
        self.assertIn("열지 못했다", done.stderr)
        for args in ([], ["a", "b"], ["--x"]):
            with self.subTest(args=args):
                self.assertEqual(self.view(*args).returncode, 2)

    def test_line_from_block_message_runs_clean(self):
        """막는 글이 준 줄을 그대로 셸로 돌리면 가린 꼴이 나온다 — 파일과 Vault(파이프) 둘 다."""
        import re
        self.write(".env", "API_KEY=%s\n" % FAKE_TOKEN)
        line = re.search(r"`([^`]*secret-view[^`]*)`$", cmdrules.secret_read("cat .env", self.cwd)).group(1)
        done = subprocess.run(["sh", "-c", line], stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                              cwd=self.cwd)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.clean(done)
        self.assertIn("API_KEY=***", done.stdout)
        line = re.search(r"`([^`]*secret-view[^`]*)`$", cmdrules.secret_read("vault kv get secret/app", self.cwd)).group(1)
        fake_vault = "printf '%%s' '%s'" % json.dumps({"data": {"data": {"password": FAKE_PASSWORD}}})
        done = subprocess.run(["sh", "-c", line.replace("vault kv get -format=json secret/app", fake_vault)],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, cwd=self.cwd)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.clean(done)
        self.assertIn('"password": "***(글)"', done.stdout)


class ReadmeToolDenyTest(Env):
    """command_rules README "예 — 도구 막기" 의 규칙이 꼴에 맞고 그대로 막는다."""

    def test_readme_tool_example(self):
        with open(os.path.join(PACKAGE_DIR, "README.md"), encoding="utf-8") as f:
            text = f.read()
        part = text.split("### 예 — 도구 막기", 1)[1]
        block = part.split("```json\n", 1)[1].split("```", 1)[0]
        rules, problems = cmdrules.merge(json.loads(block)["agents"]["command-rules"]["rules"], [], {})
        self.assertEqual(problems, [])
        self.assertTrue(cmdrules.judge_tool("mcp__claude-artifacts__publish_version", rules))
        self.assertIsNone(cmdrules.judge_tool("mcp__easel__chart", rules))


class ReadmeExampleTest(Env):
    """command_rules README "예 — 규칙 셋" 의 규칙 파일이 꼴에 맞고 시험의 예시와 같은 판정을 낸다(문서가 어긋나지 않게)."""

    def test_readme_example(self):
        with open(os.path.join(PACKAGE_DIR, "README.md"), encoding="utf-8") as f:
            text = f.read()
        part = text.split("### 예 — 규칙 셋", 1)[1]
        block = part.split("```json\n", 1)[1].split("```", 1)[0]
        rules, problems = cmdrules.merge(json.loads(block)["rules"], [], {"lock_script": "~/tools/run-lock.sh"})
        self.assertEqual(problems, [])
        self.assertEqual(len(rules), 8)
        saved = os.environ.get("CLAUDE_CONFIG_DIR")
        self.addCleanup(lambda: os.environ.__setitem__("CLAUDE_CONFIG_DIR", saved) if saved is not None
                        else os.environ.pop("CLAUDE_CONFIG_DIR", None))
        os.environ["CLAUDE_CONFIG_DIR"] = os.path.join(self.tmp, "session-home")
        os.makedirs(os.environ["CLAUDE_CONFIG_DIR"])
        with open(os.path.join(os.environ["CLAUDE_CONFIG_DIR"], "settings.json"), "w") as f:
            json.dump({"permissions": {"deny": ["Read(//%s/secret/**)" % self.tmp]}}, f)
        for cmd in (SEND, "orca terminal --terminal t send", "./gradlew --stop", "ssh machine-b 'pkill -f GradleDaemon'",
                    "pytest tests/", 'rm -rf "$RUN_LOCK_BASE/slot1"', "./gradlew test", f"{LOCK} t ./gradlew --stop",
                    "ls backend/*/../x", "cat %s/secret/a" % self.tmp):
            with self.subTest(cmd=cmd):
                self.assertTrue(self.r(cmd, rules), cmd)
        for cmd in ("orca terminal read --terminal send", f"ORCA_KEYS=1 {SEND}", f"ssh machine-b '{SEND}'",
                    f"{LOCK} t pytest tests/", "echo './gradlew --stop'", "./gradlew --version", f"{LOCK} t ./gradlew test",
                    "ls ../*", "ls %s/secret" % self.tmp):
            with self.subTest(cmd=cmd):
                self.assertIsNone(self.r(cmd, rules), cmd)


class PermissionRequestTest(Env):
    """훅 permission-request — bypassPermissions 에서도 뜨는 "셸이 읽는 대로 읽었는지 모르겠다" 확인 창을 deny 와 다시 쓰라는 글로 바꾼다.
    지우거나 비우는 것이 보이거나 가리지 못하면 결정을 내지 않는다(창이 그대로 뜬다). allow 는 어떤 때도 내지 않는다.
    지우는 명령은 훅 입력으로만 넣는다 — 돌리지 않는다."""

    CONFUSING = "f() { print -r -- ${(U)1}; }; f hello"

    def setUp(self):
        super().setUp()
        self.work = os.path.join(self.tmp, "ask")
        os.makedirs(self.work)
        with open(os.path.join(self.work, "old.txt"), "w", encoding="utf-8") as f:
            f.write("값")

    def ask(self, command, **over):
        payload = {"hook_event_name": "PermissionRequest", "permission_mode": "bypassPermissions", "tool_name": "Bash",
                   "tool_input": {"command": command}, "permission_suggestions": [], "cwd": self.work}
        payload.update(over)
        return self.raw(json.dumps({k: v for k, v in payload.items() if v is not None}))

    def raw(self, text, *args):
        done = subprocess.run([sys.executable, ENTRY, "permission-request"] + list(args), input=text, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, cwd=self.work,
                              env=dict(os.environ, HOME=self.home, TMPDIR=self.tmp, STUDIO_SETTINGS="/nonexistent"))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("allow", done.stdout)
        return done

    def denied(self, command):
        done = self.ask(command)
        self.assertTrue(done.stdout, command)
        out = json.loads(done.stdout)["hookSpecificOutput"]
        self.assertEqual((out["hookEventName"], out["decision"]["behavior"], sorted(out["decision"])),
                         ("PermissionRequest", "deny", ["behavior", "message"]))
        return out["decision"]["message"]

    def left(self, command, **over):
        done = self.ask(command, **over)
        self.assertEqual((done.stdout, done.stderr), ("", ""), command)

    def test_confusing_command_is_sent_back(self):
        message = self.denied(self.CONFUSING)
        for part in (TAG, "bash·zsh", "나눠", "다시 보내지 말고", "사용자에게"):
            self.assertIn(part, message)

    def test_harmless_shapes_are_sent_back(self):
        for command in (
                "files=(*(N)); echo ${#files} ${files[(r)*.md]}; cat <<'E'\n{\"a\": \"b\"}\n* item\nE",
                "echo $'a\\tb' =ls {a,b}$'\\n'c; : ${x::=5}; echo $x",
                "x=\"$(cat <<'E'\nit's odd\nE\n)\"; echo \"$x\" | awk '{ print $1 }'",
                "for f in *.md(N); do wc -l < $f; done 2>/dev/null >&2",
                "if [ -f a ] && [[ -n ${(P)x} ]]; then echo 'confirm; $go'; fi",
                "cat > new.txt <<'E'\nformat the alarm\nE",
                "echo a >> old.txt; echo b &>/dev/null",
                "ssh host 'print -r -- ${(U)x}; ls'",
                "FOO=1 python3 - <<'E'\nprint({'a': 1})\nE"):
            with self.subTest(command=command):
                self.denied(command)

    def test_deletes_keep_the_prompt(self):
        for command in (
                "rm -rf build", "/bin/rm x", "\\rm x", "r\\m x", "r''m x", "'rm' x", "r\\\nm x", "=rm x", "rmdir x", "unlink x", "shred x",
                "truncate -s 0 x", "find . -name '*.x' -delete", "find . -exec rm {} +", "git clean -fd", "git reset --hard",
                "git checkout -- .", "git restore .", "git stash drop", "git branch -D x", "git push --force", "git push -f",
                "git worktree remove x", "mv a b", "cp a b", "dd if=/dev/zero of=x", "ls | tee x", "rsync -a a/ b/", "sed -i '' s/a/b/ x",
                "docker volume prune", "docker compose down -v", "psql -c 'DROP TABLE x'", "psql -c 'delete from x'", "redis-cli FLUSHALL",
                "kubectl delete pod x", "./gradlew clean", "python3 -c 'import shutil; shutil.rmtree(\"x\")'",
                "python3 - <<'E'\nimport os\nos.remove('x')\nE", "python3 - <<E\nPath('x').unlink()\nE",
                "python3 -c 'open(\"x\", \"w\")'", "python3 -c 'p.write_text(\"\")'", "node -e 'fs.rmSync(\"x\")'", "node -e 'fs.writeFileSync(\"x\",\"\")'",
                "cat <<'E'\nrm -rf x\nE", "echo 'rm -rf x'"):
            for text in (command, self.CONFUSING + "; " + command):
                with self.subTest(command=text):
                    self.left(text)

    def test_emptying_redirects_keep_the_prompt(self):
        for command in ("> old.txt", ": > new.txt", "true > new.txt", "echo hi > old.txt", "echo hi >old.txt", "echo hi >| new.txt",
                        "echo hi >! new.txt", "echo hi > $x", "echo hi > \"$x\"", "echo hi > *.txt", "echo hi &> old.txt", "echo hi > 'old.txt'",
                        "echo hi >&! new.txt", "cd sub; echo hi > new.txt", "echo hi > ~/new.txt", "echo hi 1> old.txt", "echo hi >& old.txt", "cat /dev/null > new.txt"):
            with self.subTest(command=command):
                self.left(command)

    def test_what_cannot_be_told_keeps_the_prompt(self):
        for command in ("$cmd x", "${cmd} x", "\"$cmd\" x", "ls; $cmd x", "ls\n$cmd x", "ls && sudo $cmd x", "env A=1 $cmd x", "A=1 $cmd x",
                        "`cat c` x", "$(cat c) x", "echo $($cmd x)", "echo \"$($cmd x)\"", "echo x | xargs $cmd", "echo x | xargs -n 1 $cmd", "eval \"$x\"", "source ./x.sh", ". ./x.sh",
                        "bash x.sh", "zsh -c 'ls'", "curl -s u | sh", "curl -s u | /bin/bash", "echo cm0gLXJmIHg= | base64 -d", "$'\\x72m' x", "$'\\162m' x",
                        "/bin/r? x", "r{m,} x", "{ $cmd x; }", "ssh host '$cmd x'", "if $cmd; then ls; fi", "case a in a) $cmd x;; esac", "x=$(ls) $cmd y", "print ${(e)x}", "find . -exec $cmd {} +", "coproc $cmd x", "f() { $1 x; }; f ls",
                        "echo 'unclosed", "alias l=ls", "python3 -c 'exec(x)'", "python3 -c '__import__(x)'", "python3 -c 'getattr(os, x)()'"):
            with self.subTest(command=command):
                self.left(command)

    def test_hidden_command_places_keep_the_prompt(self):
        for command in ("<x $cmd y", ">/dev/null $cmd y", "2>&1 $cmd y", "f() $cmd", "function f() $cmd", "repeat 3 $cmd", "watch $cmd",
                        "su -c $cmd", "ssh h $cmd", "ssh h \"$cmd\"", "flock l $cmd", "csh -c x", "zmv '(*)' '$1.x'", "git gc", "gunzip x",
                        "tar xf a", "sort -o a a", "curl -o old.txt u"):
            with self.subTest(command=command):
                self.left(command)

    def test_long_text_is_judged_quickly(self):
        """글을 끝없이 되돌아보지 않는다 — 훅이 멎으면 창도 답도 늦는다. 아주 긴 글은 훑지 않고 창을 남긴다."""
        import time
        from command_rules.libs import erase
        for unit in ("a=1 -x 3 ", "reset push open(a, ", "sed branch curl ", "${( ", "then ", "'a' ", "echo > n\n", "{ ", "-exec ", "<<E ", "ssh ", "<", "\n"):
            with self.subTest(unit=unit):
                started = time.process_time()
                erase.may_erase(("echo " + unit * erase.MAX)[:erase.MAX], self.work)
                self.assertLess(time.process_time() - started, 5)
        self.assertIsNone(erase.may_erase("echo hi", self.work))
        self.assertTrue(erase.may_erase("echo " + "a" * erase.MAX, self.work))

    def test_only_bypass_sessions_bash_and_this_kind_of_prompt(self):
        for mode in ("default", "plan", "acceptEdits", "auto", "dontAsk", "", None):
            with self.subTest(mode=mode):
                self.left(self.CONFUSING, permission_mode=mode)
        self.left(self.CONFUSING, tool_name="Monitor")
        self.left(self.CONFUSING, permission_suggestions=None)  # 칸이 없다 — 사용자가 적은 ask 규칙의 창
        self.left(self.CONFUSING, permission_suggestions=[{"type": "addRules"}])  # 다른 까닭의 창

    def test_subagent_call_is_sent_back_too(self):
        self.assertTrue(self.ask(self.CONFUSING, agent_id="a1", agent_type="general-purpose").stdout)

    def test_broken_input_keeps_the_prompt(self):
        for text in ("", "{", "[]", "null", json.dumps({"permission_mode": "bypassPermissions", "tool_name": "Bash", "permission_suggestions": []}),
                     json.dumps({"permission_mode": "bypassPermissions", "tool_name": "Bash", "permission_suggestions": [], "tool_input": {"command": 3}})):
            with self.subTest(text=text):
                self.assertEqual(self.raw(text).stdout, "")

    def test_own_error_keeps_the_prompt(self):
        """판정이 터져도 종료 0·결정 없음 — stderr 한 줄."""
        from unittest import mock
        import io
        from command_rules.commands import permission_request
        from command_rules.libs import erase
        out, err = io.StringIO(), io.StringIO()
        payload = {"permission_mode": "bypassPermissions", "tool_name": "Bash", "permission_suggestions": [], "tool_input": {"command": "ls"}}
        with mock.patch.object(erase, "may_erase", side_effect=RuntimeError("x")), mock.patch("sys.stdin", io.StringIO(json.dumps(payload))), \
                mock.patch("sys.stdout", out), mock.patch("sys.stderr", err):
            self.assertEqual(permission_request.main([]), 0)
        self.assertEqual(out.getvalue(), "")
        self.assertIn("RuntimeError", err.getvalue())

    def test_newer_hook_line_on_older_code_does_not_stop(self):
        done = subprocess.run([sys.executable, ENTRY, "x-permission-request"], input="{}", stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True)
        self.assertEqual((done.returncode, done.stdout), (0, ""))

    def test_hooks_json(self):
        with open(os.path.join(PLUGIN_DIR, "src", "hooks", "hooks.json"), encoding="utf-8") as f:
            rows = json.load(f)["hooks"]["PermissionRequest"]
        self.assertEqual([r["matcher"] for r in rows], ["Bash"])
        self.assertEqual([h["command"] for h in rows[0]["hooks"]],
                         ['python3 "${CLAUDE_PLUGIN_ROOT}/src/scripts/command_rules/main.py" permission-request'])


class SourceTest(unittest.TestCase):
    """판정 종류는 코드, 내용은 설정 — example-repo 낱말이 코드에 없다."""

    def test_no_project_words_in_code(self):
        for name in ("cmdrules.py", "shell.py"):
            with open(os.path.join(PACKAGE_DIR, "libs", name), encoding="utf-8") as f:
                text = f.read().lower()
            for word in ("gradle", "orca", "run-lock", "run_lock_base", "orca_keys", "example-repo", "quiet-run"):
                self.assertNotIn(word, text, (name, word))

    def test_alone(self):
        """다른 패키지·플러그인을 부르거나 import 하지 않는다 — 훅 하나로 혼자 돈다(엮는 agent 도 부르지 않는다)."""
        import re
        for base, dirs, files in os.walk(PACKAGE_DIR):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for name in files:
                if not name.endswith(".py"):
                    continue
                with open(os.path.join(base, name), encoding="utf-8") as f:
                    text = f.read()
                for other in ("guard", "agent", "agent_home", "agent_auth", "worker_thread", "hierarchy", "scheduler", "notify"):
                    self.assertIsNone(re.search(r"^\s*(from|import)\s+%s\b" % other, text, re.M), (name, other))
                self.assertNotRegex(text, r"['\"/][a-z_]+/main\.py", name)
                self.assertNotIn("subprocess", text if name != "settings.py" else "", name)  # 세팅 찾기만 git 을 부를 수 있다

    def test_hooks_json(self):
        """agents hooks.json 이 모든 세션의 Bash 앞에 이 패키지의 pre-tool 을 건다(스위치 없음) — 그 줄을 그대로 셸로 부르면 돈다."""
        with open(os.path.join(PLUGIN_DIR, "src", "hooks", "hooks.json"), encoding="utf-8") as f:
            data = json.load(f)
        rows = [r for r in data["hooks"]["PreToolUse"] if r["matcher"] == "Bash"]
        self.assertEqual(len(rows), 1)
        self.assertEqual([h["command"] for h in rows[0]["hooks"]],
                         ['python3 "${CLAUDE_PLUGIN_ROOT}/src/scripts/command_rules/main.py" pre-tool'])
        done = subprocess.run(["sh", "-c", rows[0]["hooks"][0]["command"]], input="{}", stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True,
                              env=dict(os.environ, CLAUDE_PLUGIN_ROOT=PLUGIN_DIR, STUDIO_SETTINGS="/nonexistent"))
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))

    def test_hooks_json_tools(self):
        """agents hooks.json 이 mcp 도구(matcher mcp__.*) 앞에도 같은 pre-tool 을 건다 — 도구 막기(tool-deny). 다른 도구에는 걸지 않는다."""
        import re
        with open(os.path.join(PLUGIN_DIR, "src", "hooks", "hooks.json"), encoding="utf-8") as f:
            data = json.load(f)
        rows = [r for r in data["hooks"]["PreToolUse"] if r["matcher"] == "mcp__.*"]
        self.assertEqual(len(rows), 1)
        self.assertEqual([h["command"] for h in rows[0]["hooks"]],
                         ['python3 "${CLAUDE_PLUGIN_ROOT}/src/scripts/command_rules/main.py" pre-tool'])
        for name in ("mcp__claude-artifacts__publish_version", "mcp__easel__chart"):
            self.assertTrue(re.fullmatch(rows[0]["matcher"], name))
        for name in ("Read", "Bash", "AskUserQuestion", "Agent"):
            self.assertFalse(re.search(rows[0]["matcher"], name))

    def test_hooks_json_subagents(self):
        """agents hooks.json 이 하위 에이전트 부름(matcher Agent|Task) 앞에도 같은 pre-tool 을 건다 — 내장 판정 subagent-model."""
        import re
        with open(os.path.join(PLUGIN_DIR, "src", "hooks", "hooks.json"), encoding="utf-8") as f:
            data = json.load(f)
        rows = [r for r in data["hooks"]["PreToolUse"] if r["matcher"] == "Agent|Task"]
        self.assertEqual(len(rows), 1)
        self.assertEqual([h["command"] for h in rows[0]["hooks"]],
                         ['python3 "${CLAUDE_PLUGIN_ROOT}/src/scripts/command_rules/main.py" pre-tool'])
        for name in ("Agent", "Task"):
            self.assertTrue(re.fullmatch(rows[0]["matcher"], name))
        payload = json.dumps({"tool_name": "Agent", "tool_input": {"prompt": "x"}})
        done = subprocess.run(["sh", "-c", rows[0]["hooks"][0]["command"]], input=payload, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True,
                              env=dict(os.environ, CLAUDE_PLUGIN_ROOT=PLUGIN_DIR, STUDIO_SETTINGS="/nonexistent"))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout)["hookSpecificOutput"]["permissionDecision"], "deny")


if __name__ == "__main__":
    unittest.main()
