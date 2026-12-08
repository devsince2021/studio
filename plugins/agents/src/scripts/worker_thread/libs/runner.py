"""건네받은 실행 앞머리(--exec-prefix)로 명령을 돌린다.

약속: 앞머리 argv 뒤에 셸 한 줄을 붙여 실행하면 그 기기에서 그 한 줄이 돈다
(이 기기면 ["sh","-c"], 다른 기기면 ssh argv 같은 것). 한 줄은 shlex.quote 로 감싼 낱말만으로 짠다.
표준 입력은 그 한 줄로 넘어간다(토큰처럼 인자에 두면 안 되는 값은 표준 입력으로 넘긴다).
"""
import json
import os
import shlex
import signal
import subprocess

from libs.errors import Stop

TIMED_OUT = 124  # 시간 한계(timeout)를 넘겨 끊었을 때의 종료 코드
TIMEOUT_MARK = "runner_timeout"
LOCAL = ["sh", "-c"]
# 그 기기 쪽 한계 — 다른 기기(앞머리가 ["sh","-c"] 가 아님)면 이 기기의 한계로 ssh 만 끊겨 그 기기의 명령은 남는다. 그래서
# 그 기기에서도 FAR_GRACE 초 늦은 한계로 감싼다. 감싸는 길은 coding-tools libs/at.py(limited)를 본뜬 것 — timeout → perl(자식을
# 띄워 alarm 에 자기 묶음에 TERM) → 둘 다 없으면 감싸지 않는다. 이 기기 쪽처럼 TERM 만 보낸다(강제로 죽이는 길은 stop --kill
# 하나뿐). python3 는 쓰지 않는다(macOS 에서 개발 도구가 없으면 설치 창을 띄우는 스텁이라 걸릴 수 있다).
FAR_GRACE = 1
_PERL = ('my $t = shift; $t = int($t + 0.999); $t = 1 if $t < 1; my $p = fork; exit 126 unless defined $p; '
         'if (!$p) { exec { $ARGV[0] } @ARGV; exit 127 } '
         '$SIG{ALRM} = sub { $SIG{TERM} = "IGNORE"; kill "TERM", 0 }; alarm $t; '
         'waitpid($p, 0); exit($? & 127 ? 128 + ($? & 127) : $? >> 8)')
_LIMITED = ('t=$1; shift; '
            'if command -v timeout >/dev/null 2>&1; then exec timeout "$t" "$@"; fi; '
            'if command -v perl >/dev/null 2>&1; then exec perl -e %s "$t" "$@"; fi; '
            'exec "$@"') % shlex.quote(_PERL)


def parse(text):
    try:
        value = json.loads(text)
    except ValueError:
        value = None
    if not isinstance(value, list) or not value or not all(isinstance(a, str) and a for a in value):
        raise Stop("--exec-prefix 는 빈 칸 없는 문자열의 JSON 배열이어야 한다: %r" % text)
    return value


def line(argv):
    return " ".join(shlex.quote(a) for a in argv)


def limited(text, seconds):
    """그 기기의 셸 한 줄(text)을 그 기기 쪽 시간 한계 seconds 초로 감싼 셸 한 줄."""
    return line(["sh", "-c", _LIMITED, "sh", "%g" % seconds, "sh", "-c", text])


class Runner(object):
    def __init__(self, prefix):
        self.prefix = prefix

    def run(self, argv, stdin=None, timeout=None):
        """argv 를 그 기기에서 돌려 (종료 코드, 표준 출력, 표준 오류). timeout(초)을 주면 넘길 때 그 프로세스 묶음을 통째로 끊고
        (TIMED_OUT, 그때까지의 출력, TIMEOUT_MARK 를 담은 글) — 터미널 앱이 멎어도(Orca runtime_timeout) 부른 쪽이 같이 멎지 않게.
        묶음째 끊는 까닭: 앞머리 셸이 띄운 자식이 파이프를 쥐고 남으면 출력 끝을 끝내 못 본다. 다른 기기(앞머리가 LOCAL 이 아님)면
        그 기기 쪽에서도 FAR_GRACE 초 늦은 한계로 끊는다(limited) — 이 기기 쪽이 먼저 끊어 답은 같고, 그 기기에 남은 것을 거둔다."""
        text = line(argv)
        if timeout is not None and list(self.prefix) != LOCAL:
            text = limited(text, timeout + FAR_GRACE)
        try:
            proc = subprocess.Popen(self.prefix + [text], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, universal_newlines=True,
                                    start_new_session=timeout is not None)
        except OSError as error:
            raise Stop("실행하지 못했다(%s): %s" % (self.prefix[0], error))
        try:
            out, err = proc.communicate(stdin if stdin is not None else "", timeout=timeout)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGTERM)  # 묶음째 끝내라 한다(강제로 죽이는 길은 stop --kill 하나뿐)
            except OSError:
                pass
            try:
                out, err = proc.communicate(timeout=2)
            except subprocess.TimeoutExpired:  # 듣지 않거나 묶음을 벗어난 자손이 파이프를 쥐고 있다 — 기다리지 않고 놓는다
                for pipe in (proc.stdin, proc.stdout, proc.stderr):
                    try:
                        if pipe:
                            pipe.close()
                    except OSError:
                        pass
                out, err = "", ""
            return TIMED_OUT, out or "", "%s: %g초 안에 끝나지 않아 끊었다(%s) %s" % (
                TIMEOUT_MARK, timeout, " ".join(argv[:4]), (err or "").strip()[:200])
        return proc.returncode, out, err
