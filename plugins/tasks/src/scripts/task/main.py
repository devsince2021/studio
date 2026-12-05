#!/usr/bin/env python3
"""task 입구: 명령 이름을 받아 commands/ 의 해당 명령으로 넘긴다.

    main.py open <이름>
    main.py move <번호> <상태>
    main.py show <번호>
    main.py list
    main.py note <번호> <글>
    main.py carry <번호> <글> [--to <받는 쪽>]
    main.py settle <번호> <넘길 일 번호> taken|dropped <근거>
    main.py requirements <번호> [--from <파일>]   (요구사항을 들여놓고 꼴 검사 뒤 그 파일만 커밋)
    main.py which --path <경로>                  (그 경로가 어느 작업의 것인가 — 아니면 task null)
    (모두 [--agent <에이전트 이름>])
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)  # src/scripts — 플러그인 공용 libs 와 이 패키지를 이름으로 찾는다
# 이 폴더는 import 길에서 뺀다 — 이 폴더 안 libs·commands 가 공용 libs 를 가리지 않게
sys.path[:] = [p for p in sys.path if os.path.realpath(p or os.curdir) != os.path.realpath(HERE)]
sys.path.insert(0, SCRIPTS)

from task.commands import carry, list as list_, move, note, open as open_, requirements, settle, show, which  # noqa: E402
from libs.errors import Stop  # noqa: E402

COMMANDS = {
    "open": open_.main,
    "move": move.main,
    "show": show.main,
    "list": list_.main,
    "note": note.main,
    "carry": carry.main,
    "settle": settle.main,
    "requirements": requirements.main,
    "which": which.main,
}


def main(argv):
    if not argv or argv[0] not in COMMANDS:
        sys.stderr.write("쓰는 법: main.py {open,move,show,list,note,carry,settle,requirements,which} …\n")
        return 2
    try:
        return COMMANDS[argv[0]](argv[1:])
    except Stop as stop:
        sys.stderr.write("task: %s\n" % stop)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
