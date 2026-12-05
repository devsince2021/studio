#!/usr/bin/env python3
"""project 입구: 명령 이름을 받아 commands/ 의 해당 명령으로 넘긴다.

    main.py show
    main.py config {example,skeleton,check}   (세팅 파일의 이 패키지 칸 안내 — skeleton: 값 없는 빈 뼈대)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)  # src/scripts — 플러그인 공용 libs 와 이 패키지를 이름으로 찾는다
# 이 폴더는 import 길에서 뺀다 — 이 폴더 안 libs·commands 가 공용 libs 를 가리지 않게
sys.path[:] = [p for p in sys.path if os.path.realpath(p or os.curdir) != os.path.realpath(HERE)]
sys.path.insert(0, SCRIPTS)

from project.commands import config, show  # noqa: E402
from libs.errors import Stop  # noqa: E402

COMMANDS = {
    "show": show.main,
    "config": config.main,
}


def main(argv):
    if not argv or argv[0] not in COMMANDS or (argv[0] == "show" and argv[1:]):
        sys.stderr.write("쓰는 법: main.py {show,config} …\n")
        return 2
    try:
        return COMMANDS[argv[0]](argv[1:])
    except Stop as stop:
        sys.stderr.write("project: %s\n" % stop)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
