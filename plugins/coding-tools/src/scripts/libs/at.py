"""긱이 있는 기기에서 명령 돌리기 — 패키지를 모르는 공용 자리(coding-job 이 쓴다).

실행 앞머리(prefix)의 약속은 닿는 법 명령(세션 환경 STUDIO_REACH, 루트 .agents/rules/plugin-structure.md "축 사이에 공유하는 약속")의
exec_prefix 그대로다: 앞머리 argv 뒤에 셸 한 줄(낱말을 shlex.quote 로 감싼 것)을 붙여 실행하면 그 기기에서 그 한 줄이 돈다.
빈 앞머리면 이 기기 — argv 를 그대로 돌린다(같은 함수, 같은 길). 표준 입력은 그대로 건너간다(토큰·묶음·스크립트를 프로세스
목록에 보이지 않게 넘기는 길).
"""
import os
import shlex
import signal
import subprocess
import sys

from libs.errors import Stop

# 다른 기기의 시간 한계는 그 기기 쪽에서도 건다 — 이 기기 쪽 끊기(ssh 같은 앞머리와 그 자식)는 그 기기에서 도는 명령에 닿지 않아
# (pty 없는 ssh 는 끊겨도 원격 명령을 내리지 않는다) 걸린 명령이 부를 때마다 그 기기에 쌓였다. 그 기기 쪽 한계는 이 기기 쪽보다
# FAR_GRACE 초 늦게 — 이 기기 쪽이 먼저 끊어 지금의 멈춤(Stop) 그대로이고, 그 기기 쪽은 남은 것을 거둔다.
# 감싸는 길(그 기기에 있는 것으로, 차례대로): timeout(GNU coreutils·BSD·busybox — 묶음째 끊고 -k 뒤 SIGKILL) → perl(macOS 기본에
# 있다 — 자식을 띄워 alarm 에서 자기 묶음(이 명령 하나의 것: sshd 는 명령마다 새 세션, 이 기기 쪽은 At.run 의 새 세션)에 TERM,
# FAR_KILL_AFTER 초 뒤 KILL. 새 묶음을 만들지 않아 이 기기 쪽 묶음 끊기도 그대로 닿는다) → 둘 다 없으면 감싸지 않는다(지금처럼
# 이 기기 쪽 한계만). python3 는 쓰지 않는다 — macOS 에서 개발 도구가 없으면 설치 창을 띄우는 스텁이라 걸릴 수 있다.
FAR_GRACE = 1
FAR_KILL_AFTER = 2
_PERL = ('my $t = shift; $t = int($t + 0.999); $t = 1 if $t < 1; my $p = fork; exit 126 unless defined $p; '
         'if (!$p) { exec { $ARGV[0] } @ARGV; exit 127 } '
         '$SIG{ALRM} = sub { $SIG{TERM} = "IGNORE"; kill "TERM", 0; sleep %d; kill "KILL", 0 }; alarm $t; '
         'waitpid($p, 0); exit($? & 127 ? 128 + ($? & 127) : $? >> 8)') % FAR_KILL_AFTER
_LIMITED = ('t=$1; shift; '
            'if command -v timeout >/dev/null 2>&1; then exec timeout -k %d "$t" "$@"; fi; '
            'if command -v perl >/dev/null 2>&1; then exec perl -e %s "$t" "$@"; fi; '
            'exec "$@"') % (FAR_KILL_AFTER, shlex.quote(_PERL))


UNREACHED = 255  # ssh 가 그 기기에 닿지 못했을 때의 종료 코드(원격 명령 `true` 는 이 값으로 끝나지 않는다)
# 그 기기에 닿지 못한(도달 실패) 글의 낱말 — ssh·이름 풀이·연결의 실패 글(소문자로 견준다). 명령 오류와 가르는 데만 쓴다
REACH_FAIL = ("timed out", "connection refused", "no route to host", "network is unreachable", "host is down",
              "could not resolve hostname", "name or service not known", "nodename nor servname", "connection reset",
              "connection closed", "temporary failure in name resolution", "host is unreachable")


class Unreached(Stop):
    """그 기기에 닿지 못했다(연결 시간 초과·거부 등 도달 실패) — 명령 오류(Stop)와 가른다. Stop 이라 잡는 쪽은 그대로다."""


def unreached(text):
    """글이 도달 실패(REACH_FAIL 의 낱말)를 말하는가."""
    low = (text or "").lower()
    return any(word in low for word in REACH_FAIL)


def limited(line, seconds):
    """그 기기의 셸 한 줄(line)을 그 기기 쪽 시간 한계 seconds 초로 감싼 셸 한 줄(위 감싸는 길)."""
    words = ["sh", "-c", _LIMITED, "sh", "%g" % seconds, "sh", "-c", line]
    return " ".join(shlex.quote(w) for w in words)


class Done(object):
    """subprocess.CompletedProcess 와 같은 칸(returncode·stdout·stderr)."""

    def __init__(self, code, out, err):
        self.returncode, self.stdout, self.stderr = code, out, err


class At(object):
    def __init__(self, machine=None, prefix=None, root=None, plugin=None):
        self.machine = machine
        self.prefix = list(prefix or [])
        self.root = root  # 그 기기의 본 저장소 자리
        self.plugin = plugin  # 그 기기의 이 플러그인 꼭대기(모음 폴더 안 plugins/coding-tools)

    @property
    def local(self):
        return not self.prefix

    def python(self):
        return sys.executable if self.local else "python3"

    def line(self, argv, cwd=None):
        text = " ".join(shlex.quote(a) for a in argv)
        return ("cd %s && %s" % (shlex.quote(cwd), text)) if cwd else text

    def run(self, argv, data=None, cwd=None, binary=False, env=None, timeout=None):
        """argv 를 그 기기에서 돌려 Done. data: 표준 입력(글 또는 바이트). env 는 이 기기에서만 덧붙는다(다른 기기로는 건너가지
        않는다 — 그 기기의 값은 그 기기의 플러그인이 읽는다). timeout(초): 넘으면 이 기기에서 띄운 프로세스 묶음(새 세션 —
        다른 기기면 ssh 같은 앞머리 명령과 그 자식)을 통째로 끊고 멈춘다(빈 앞머리·실행 앞머리 같은 길). 다른 기기면 그 기기 쪽
        에서도 FAR_GRACE 초 늦은 한계로 그 명령과 자식을 끊는다(limited). 기다리는 사이 다른 예외(신호 처리기가 던진 것 등)로
        나가도 묶음을 끊고 다시 던진다. 없으면 끝까지 기다린다."""
        if self.local:
            command, where = list(argv), cwd
        elif timeout is None:
            command, where = self.prefix + [self.line(argv, cwd)], None
        else:
            command, where = self.prefix + [limited(self.line(argv, cwd), timeout + FAR_GRACE)], None
        given = data if data is not None else (b"" if binary else "")
        environ = dict(os.environ, **env) if (env and self.local) else None
        if timeout is None:
            try:
                done = subprocess.run(command, input=given, cwd=where, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                      universal_newlines=not binary, env=environ)
            except OSError as error:
                raise Stop("실행하지 못했다(%s 기기): %s" % (self.machine or "이", error))
            return Done(done.returncode, done.stdout, done.stderr)
        try:
            # 새 세션 — 끊을 때 자식(셸이 띄운 명령·ssh)까지 한 번에(자식이 출력 파이프를 쥔 채 남아 기다림이 다시 걸리지 않게)
            proc = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=where,
                                    universal_newlines=not binary, env=environ, start_new_session=True)
        except OSError as error:
            raise Stop("실행하지 못했다(%s 기기): %s" % (self.machine or "이", error))
        try:
            out, err = proc.communicate(given, timeout=timeout)
        except subprocess.TimeoutExpired:
            cut(proc)
            raise Stop("시간 한계 %g초를 넘어 끊었다(%s 기기)" % (timeout, self.machine or "이"))
        except BaseException:
            cut(proc)  # 기다리다 끊겼다(지켜보기를 내리는 SIGTERM 등) — 띄운 것을 남기지 않는다
            raise
        return Done(proc.returncode, out, err)

    def need_reach(self, seconds):
        """그 기기에 닿는지 짧게 본다 — 그 기기에서 `true` 하나를 seconds 초 한계로. 한계를 넘거나 앞머리가 닿지 못했다고
        끝나면(종료 UNREACHED) Unreached, 다른 실패는 Stop. 이 기기면 보지 않는다."""
        if self.local:
            return
        try:
            done = self.run(["true"], timeout=seconds)
        except Stop as error:
            raise Unreached("%s 기기에 닿지 못했다(%g초 안에 답이 없다): %s" % (self.machine, seconds, error))
        if done.returncode == UNREACHED:
            raise Unreached("%s 기기에 닿지 못했다(종료 코드 %d): %s" % (self.machine, done.returncode,
                                                                 (done.stderr.strip() or done.stdout.strip())[:300]))
        if done.returncode != 0:
            raise Stop("%s 기기에서 true 가 실패했다(종료 코드 %d): %s" % (self.machine, done.returncode,
                                                                 (done.stderr.strip() or done.stdout.strip())[:300]))

    def ok(self, argv, data=None, cwd=None):
        done = self.run(argv, data, cwd)
        if done.returncode != 0:
            raise Stop("%s 실패(%s 기기, 종료 코드 %d): %s" % (" ".join(argv[:3]), self.machine or "이", done.returncode,
                                                         (done.stderr.strip() or done.stdout.strip())[:600]))
        return done.stdout

    def exists(self, path):
        return self.run(["test", "-e", path]).returncode == 0

    def isdir(self, path):
        return self.run(["test", "-d", path]).returncode == 0

    def read(self, path):
        """그 기기의 파일 글, 없으면 None."""
        done = self.run(["cat", path])
        return done.stdout if done.returncode == 0 else None

    def write(self, path, text):
        """그 기기에 파일 하나(주인만 — 폴더 0700·파일 0600). 임시 파일에 받아 이름 바꾸기."""
        script = ('umask 077; mkdir -p "$(dirname "$1")" || exit 1; t=$(mktemp "$1.XXXXXX") || exit 1; '
                  'cat > "$t" || { rm -f "$t"; exit 1; }; mv "$t" "$1"')
        done = self.run(["sh", "-c", script, "sh", path], data=text)
        if done.returncode != 0:
            raise Stop("파일을 두지 못했다: %s (%s 기기): %s" % (path, self.machine or "이", done.stderr.strip()))

    def remove(self, path):
        self.run(["rm", "-f", path])

    def entry(self, folder):
        """그 기기의 이 플러그인 패키지 입구(src/scripts/<폴더>/main.py)."""
        return os.path.join(self.plugin, "src", "scripts", folder, "main.py")


def cut(proc):
    """시간 한계를 넘은 프로세스 묶음을 끊고 거둔다 — 묶음 밖으로 빠져나가 파이프를 쥔 것이 있어도 오래 기다리지 않는다."""
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except OSError:
        pass
    try:
        proc.communicate(timeout=2)
    except (subprocess.TimeoutExpired, OSError, ValueError):
        for pipe in (proc.stdin, proc.stdout, proc.stderr):
            try:
                if pipe:
                    pipe.close()
            except OSError:
                pass
        proc.wait()


LOCAL = At()
