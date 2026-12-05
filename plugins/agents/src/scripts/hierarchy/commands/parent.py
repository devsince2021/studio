"""parent {get,set,remove} --records <기록 자리> --exec-prefix <JSON 배열> [--name <이름> --machine <기기> --kind <agent|session>
--by <적은 쪽>] — 그 기록 자리의 부모 기록 하나를 보고·적고·지운다.

- get: {"file", "found", "parent"(없으면 null)}. 기록이 깨졌으면 멈춘다(2).
- set: {"file", "parent"(적은 것), "replaced"(바꾼 옛 것 또는 null)}. 기록 자리의 위 폴더가 없으면 멈춘다(자리를 만들려고 그 위를
  만들지 않는다).
- remove: {"file", "removed", "parent"(지운 것 또는 null)}.
"""
import argparse
import json
import sys

from hierarchy.libs import record, runner
from libs.errors import Stop

ACTIONS = ("get", "set", "remove")


def main(args):
    parser = argparse.ArgumentParser(prog="main.py parent")
    parser.add_argument("action", choices=ACTIONS)
    parser.add_argument("--records", required=True, help="기록 자리(절대 경로) — 그 안의 hierarchy.json 을 쓴다")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기록 자리가 있는 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    parser.add_argument("--name", help="set: 부모의 이름")
    parser.add_argument("--machine", help="set: 부모가 있는 기기")
    parser.add_argument("--kind", help="set: agent(플러그인 에이전트)·session(플러그인 밖 세션)")
    parser.add_argument("--by", help="set: 이 기록을 적은 쪽(한 줄)")
    try:
        opts = parser.parse_args(args)
    except SystemExit as error:
        if error.code:
            raise Stop("쓰는 법: parent {%s} --records <자리> --exec-prefix <JSON 배열> …" % ",".join(ACTIONS))
        raise
    book = record.Book(opts.records, runner.Runner(runner.parse(opts.exec_prefix)))
    if opts.action == "get":
        result = book.get()
    elif opts.action == "set":
        result = book.set(opts.name, opts.machine, opts.kind, opts.by)
    else:
        result = book.remove()
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
