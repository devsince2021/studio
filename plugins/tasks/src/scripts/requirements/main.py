#!/usr/bin/env python3
"""requirements 입구: 명령 이름을 받아 commands/ 의 해당 명령으로 넘긴다.

    main.py new --folder <작업 폴더>     (requirements.md 틀을 만든다, 이미 있으면 멈춤)
    main.py check --folder <작업 폴더>   (꼴 검사, JSON {ok, problems})
    main.py show --folder <작업 폴더>    (내용과 꼴 검사, JSON)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)  # src/scripts — 플러그인 공용 libs 와 이 패키지를 이름으로 찾는다
# 이 폴더는 import 길에서 뺀다 — 이 폴더 안 libs·commands 가 공용 libs 를 가리지 않게
sys.path[:] = [p for p in sys.path if os.path.realpath(p or os.curdir) != os.path.realpath(HERE)]
sys.path.insert(0, SCRIPTS)

from requirements.commands import check, new, show  # noqa: E402
from libs.errors import Stop  # noqa: E402

COMMANDS = {
    "new": new.main,
    "check": check.main,
    "show": show.main,
}


def main(argv):
    if not argv or argv[0] not in COMMANDS:
        sys.stderr.write("쓰는 법: main.py {new,check,show} …\n")
        return 2
    try:
        return COMMANDS[argv[0]](argv[1:])
    except Stop as stop:
        sys.stderr.write("requirements: %s\n" % stop)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
