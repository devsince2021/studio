"""건네받은 실행 앞머리(--exec-prefix)로 명령을 돌린다.

약속: 앞머리 argv 뒤에 셸 한 줄을 붙여 실행하면 홈이 있는 기기에서 그 한 줄이 돈다
(이 기기면 ["sh","-c"], 다른 기기면 ssh argv 같은 것). 한 줄은 shlex.quote 로 감싼 낱말만으로 짠다.
"""
import json
import shlex
import subprocess

from libs.errors import Stop


def parse(text):
    try:
        value = json.loads(text)
    except ValueError:
        value = None
    if not isinstance(value, list) or not value or not all(isinstance(a, str) and a for a in value):
        raise Stop("--exec-prefix 는 빈 칸 없는 문자열의 JSON 배열이어야 한다: %r" % text)
    return value


class Runner(object):
    def __init__(self, prefix):
        self.prefix = prefix

    def run(self, argv):
        """argv 를 그 기기에서 돌려 (종료 코드, 표준 출력, 표준 오류)."""
        line = " ".join(shlex.quote(a) for a in argv)
        try:
            done = subprocess.run(self.prefix + [line], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, universal_newlines=True)
        except OSError as error:
            raise Stop("실행하지 못했다(%s): %s" % (self.prefix[0], error))
        return done.returncode, done.stdout, done.stderr

    def pour(self, argv, write):
        """argv 를 그 기기에서 돌리며 write(파이프)로 표준 입력을 흘려 넣는다. (종료 코드, 표준 출력, 표준 오류)."""
        line = " ".join(shlex.quote(a) for a in argv)
        try:
            proc = subprocess.Popen(self.prefix + [line], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE)
        except OSError as error:
            raise Stop("실행하지 못했다(%s): %s" % (self.prefix[0], error))
        try:
            write(proc.stdin)
        except BrokenPipeError:
            pass  # 받는 쪽이 먼저 끝났다 — 종료 코드와 표준 오류로 알린다
        finally:
            try:
                proc.stdin.close()
            except BrokenPipeError:
                pass
            proc.stdin = None  # 닫은 표준 입력 — communicate 가 다시 건드리지 않게(3.9 는 닫힌 파일을 flush 한다)
        out, err = proc.communicate()
        return proc.returncode, out.decode("utf-8", "replace"), err.decode("utf-8", "replace")

    def ok(self, argv):
        code, out, err = self.run(argv)
        if code != 0:
            raise Stop("%s 실패(종료 코드 %d): %s" % (" ".join(argv[:4]), code, err.strip()))
        return out

    def exists(self, path):
        code, _, err = self.run(["test", "-e", path])
        if code in (0, 1):
            return code == 0
        raise Stop("test -e %s 실패(종료 코드 %d): %s" % (path, code, err.strip()))
