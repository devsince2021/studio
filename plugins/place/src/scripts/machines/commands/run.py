"""run <기기> -- <명령…> — 그 기기에서 명령을 실행한다.

표준 출력·오류는 그대로 흘려 보내고, 종료 코드를 그대로 돌려준다.
실행 앞머리(지금 기기면 sh -c, 다른 기기면 ssh)에 명령을 셸 한 줄로 붙여 돌린다(scripts/reach.py).
"""
import subprocess

from machines.libs import reach
from machines.libs.config import load, machine
from libs.errors import Stop
from machines.libs.identity import current


def main(args):
    if len(args) < 3 or args[1] != "--":
        raise Stop("쓰는 법: run <기기> -- <명령…>")
    name, remote_argv = args[0], args[2:]
    machines = load()
    machine(machines, name)
    argv = reach.command(machines, current(machines), name, remote_argv)
    try:
        return subprocess.call(argv)
    except OSError as error:
        raise Stop("실행하지 못했다: %s" % error)
