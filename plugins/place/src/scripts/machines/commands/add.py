"""add <기기> [--file <경로>] — 새 기기 하나를 세팅 파일의 기기 목록 칸에 더한다(커밋하지 않는다).

기기 내용은 JSON 객체로 표준 입력(기본) 또는 --file 에서 받는다.
"""
import json
import sys

from machines.libs import config
from libs.errors import Stop
from machines.libs.schema import KEYS, OPTIONAL_KEYS, check_machine, check_name

USAGE = "쓰는 법: add <기기> [--file <경로>]"


def _read(args):
    if not args:
        return sys.stdin.read()
    if len(args) == 2 and args[0] == "--file":
        try:
            with open(args[1], encoding="utf-8") as f:
                return f.read()
        except OSError as error:
            raise Stop("기기 내용을 읽지 못했다: %s" % error)
    raise Stop(USAGE)


def main(args):
    if not args:
        raise Stop(USAGE)
    name, text = args[0], _read(args[1:])
    check_name(name)
    try:
        value = json.loads(text)
    except ValueError as error:
        raise Stop("기기 내용이 JSON 이 아니다: %s" % error)
    path, machines = config.read()
    if name in machines:
        raise Stop("이미 있는 기기다: %s" % name)
    check_machine(machines, name, value)
    machines[name] = {key: value[key] for key in KEYS + OPTIONAL_KEYS if key in value}  # 선택 칸은 있을 때만
    written = config.save(path, machines)
    sys.stdout.write(json.dumps({"added": name, "file": written}, ensure_ascii=False, indent=2) + "\n")
    return 0
