#!/usr/bin/env python3
"""progress 입구: 명령 이름을 받아 commands/ 의 해당 명령으로 넘긴다.

    main.py init --folder <작업 폴더>                 (진행 상태를 처음 값 open 으로)
    main.py show --folder <작업 폴더>                 (지금 진행 상태, JSON)
    main.py path --folder <작업 폴더> --to <상태>     (그 길이 되는지와 거쳐야 할 검사, JSON)
    main.py move --folder <작업 폴더> --to <상태> [--passed <검사>…]
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)  # src/scripts — 플러그인 공용 libs 와 이 패키지를 이름으로 찾는다
# 이 폴더는 import 길에서 뺀다 — 이 폴더 안 libs·commands 가 공용 libs 를 가리지 않게
sys.path[:] = [p for p in sys.path if os.path.realpath(p or os.curdir) != os.path.realpath(HERE)]
sys.path.insert(0, SCRIPTS)

from progress.commands import init, move, path, show  # noqa: E402
from libs.errors import Stop  # noqa: E402

COMMANDS = {
    "init": init.main,
    "show": show.main,
    "path": path.main,
    "move": move.main,
}


def main(argv):
    if not argv or argv[0] not in COMMANDS:
        sys.stderr.write("쓰는 법: main.py {init,show,path,move} …\n")
        return 2
    try:
        return COMMANDS[argv[0]](argv[1:])
    except Stop as stop:
        sys.stderr.write("progress: %s\n" % stop)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
