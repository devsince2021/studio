"""show [<기기>] — 그 기기의 설정을 JSON으로. 기기 이름이 없으면 전체.

기기 하나를 볼 때는 설정 값에 두 칸을 덧붙인다(설정 파일은 바꾸지 않는다).
- exec: 지금 기기에서 그 기기로 명령을 돌리는 실행 앞머리 argv(scripts/reach.py 의 약속)
- exec_error: exec 를 낼 수 없을 때(길이 없다, 지금 기기를 모른다)의 까닭. 낼 수 있으면 null
"""
import json
import sys

from machines.libs import reach
from machines.libs.config import load, machine
from libs.errors import Stop
from machines.libs.identity import current


def _with_exec(machines, name):
    value = dict(machine(machines, name))
    try:
        value["exec"] = reach.prefix(machines, current(machines), name)
        value["exec_error"] = None
    except Stop as stop:
        value["exec"] = None
        value["exec_error"] = str(stop)
    return value


def main(args):
    if len(args) > 1:
        raise Stop("쓰는 법: show [<기기>]")
    machines = load()
    value = _with_exec(machines, args[0]) if args else machines
    sys.stdout.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    return 0
