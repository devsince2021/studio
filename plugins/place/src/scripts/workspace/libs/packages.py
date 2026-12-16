"""같은 플러그인의 다른 패키지(machines, project)를 입구 명령으로 부른다.

파이썬 import 나 설정 파일 직접 읽기 없이 옆 폴더의 main.py 를 프로세스로 실행한다.
"""
import json
import os
import subprocess
import sys

from libs.errors import Stop

PACKAGES_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _argv(package, args):
    return [sys.executable, os.path.join(PACKAGES_DIR, package, "main.py")] + list(args)


def _entry(package, args):
    argv = _argv(package, args)
    done = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    return done.returncode, done.stdout, done.stderr


def _ok(package, args):
    code, out, err = _entry(package, args)
    if code != 0:
        raise Stop(err.strip() or "%s %s 실패(종료 코드 %d)" % (package, args[0], code))
    return out


def project():
    return json.loads(_ok("project", ["show"]))


def skeleton(package):
    """그 패키지 칸의 빈 뼈대(config skeleton 의 JSON 글)."""
    return _ok(package, ["config", "skeleton"])


def machines():
    """세팅에 적힌 기기 이름들(적힌 차례)."""
    return list(json.loads(_ok("machines", ["show"])))


def machine(name):
    return json.loads(_ok("machines", ["show", name]))


def whoami():
    return _ok("machines", ["whoami"]).strip()


def run(name, argv):
    """machines run <기기> -- argv. (종료 코드, 표준 출력, 표준 오류)."""
    return _entry("machines", ["run", name, "--"] + list(argv))


def feed(name, argv, data):
    """machines run <기기> -- argv 에 data(바이트)를 표준 입력으로. (종료 코드, 표준 출력, 표준 오류) — 출력은 글."""
    done = subprocess.run(_argv("machines", ["run", name, "--"] + list(argv)), input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return done.returncode, done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace")


def run_into(name, argv, sink):
    """machines run <기기> -- argv 의 표준 출력을 그대로(바이트) 열린 파일 sink 에 쓴다. (종료 코드, 표준 오류)."""
    done = subprocess.run(_argv("machines", ["run", name, "--"] + list(argv)), stdin=subprocess.DEVNULL, stdout=sink, stderr=subprocess.PIPE)
    return done.returncode, done.stderr.decode("utf-8", "replace")
