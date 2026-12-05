#!/usr/bin/env python3
"""carry 입구: 명령 이름을 받아 commands/ 의 해당 명령으로 넘긴다.

    main.py new --folder <작업 폴더>                              (빈 carry.md, 이미 있으면 멈춤)
    main.py add --folder <작업 폴더> --text <글> [--to <받는 쪽>]  (open 으로 남김, 번호를 JSON 으로)
    main.py settle --folder <작업 폴더> --number <N> --state taken|dropped --reason <근거>
    main.py show --folder <작업 폴더>                             (줄 목록, JSON)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)  # src/scripts — 플러그인 공용 libs 와 이 패키지를 이름으로 찾는다
# 이 폴더는 import 길에서 뺀다 — 이 폴더 안 libs·commands 가 공용 libs 를 가리지 않게
sys.path[:] = [p for p in sys.path if os.path.realpath(p or os.curdir) != os.path.realpath(HERE)]
sys.path.insert(0, SCRIPTS)

from carry.commands import add, new, settle, show  # noqa: E402
from libs.errors import Stop  # noqa: E402

COMMANDS = {
    "new": new.main,
    "add": add.main,
    "settle": settle.main,
    "show": show.main,
}


def main(argv):
    if not argv or argv[0] not in COMMANDS:
        sys.stderr.write("쓰는 법: main.py {new,add,settle,show} …\n")
        return 2
    try:
        return COMMANDS[argv[0]](argv[1:])
    except Stop as stop:
        sys.stderr.write("carry: %s\n" % stop)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
