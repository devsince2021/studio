#!/usr/bin/env python3
"""agent-auth 입구: 명령 이름을 받아 commands/ 의 해당 명령으로 넘긴다.

    main.py show
    main.py usage [--token <이름>]
    main.py pick [--token <이름>] [--name-only]
    main.py check --token <이름>
    main.py set <이름> [--enabled true|false] [--order N] [--limit-5h N] [--limit-7d N]
                       [--fallback-5h N] [--fallback-7d N]
    main.py add <이름> --account <계정> [--issued <날짜>]   (토큰 값은 표준 입력)
    main.py remove <이름>
    main.py config {example,skeleton,check}             (세팅 파일의 이 패키지 칸 안내 — skeleton: 값 없는 빈 뼈대)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)  # src/scripts — 플러그인 공용 libs 와 이 패키지를 이름으로 찾는다
# 이 폴더는 import 길에서 뺀다 — 이 폴더 안 libs·commands 가 공용 libs 를 가리지 않게
sys.path[:] = [p for p in sys.path if os.path.realpath(p or os.curdir) != os.path.realpath(HERE)]
sys.path.insert(0, SCRIPTS)

from libs.errors import Stop  # noqa: E402

COMMANDS = ("show", "usage", "pick", "check", "set", "add", "remove", "config")


def command(name):
    """그 명령의 main — 부를 명령 하나만 불러온다(입구를 부를 때마다 모든 명령을 불러오지 않게)."""
    if name == "show":
        from agent_auth.commands import show as module
    elif name == "usage":
        from agent_auth.commands import usage as module
    elif name == "pick":
        from agent_auth.commands import pick as module
    elif name == "check":
        from agent_auth.commands import check as module
    elif name == "set":
        from agent_auth.commands import set as module
    elif name == "add":
        from agent_auth.commands import add as module
    elif name == "remove":
        from agent_auth.commands import remove as module
    elif name == "config":
        from agent_auth.commands import config as module
    return module.main


def main(argv):
    if not argv or argv[0] not in COMMANDS:
        sys.stderr.write("쓰는 법: main.py {show,usage,pick,check,set,add,remove,config} …\n")
        return 2
    try:
        return command(argv[0])(argv[1:])
    except Stop as stop:
        sys.stderr.write("agent-auth: %s\n" % stop)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
