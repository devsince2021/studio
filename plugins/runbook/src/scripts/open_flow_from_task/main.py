#!/usr/bin/env python3
"""케이스 '코딩 흐름을 task 에서 연다'의 입구: 명령 이름을 받아 commands/ 의 해당 명령으로 넘긴다.

    main.py open <번호>|<번호>-<이름> [--requirements <파일>] [--lead <이름>] [coding-job open 에 넘길 인자…]
    main.py open --new <이름> --requirements <파일> [--lead <이름>] [coding-job open 에 넘길 인자…]
        코딩 흐름을 task 에서 연다 — task 를 찾거나 열고, 요구사항을 들여놓고, 같은 이름(<번호>-<이름>)의 흐름을 coding-job open
        으로 연다(관계만 — task 상태는 옮기지 않는다). 결과 JSON 하나. 멈추면 종료 2 와 까닭(이미 만든 것은 남고, 같은 명령으로 이어 간다).
    main.py bind <번호>|<번호>-<이름> <흐름> [--lead <이름>]
        이미 열린 흐름(이름이 task 폴더 이름과 달라도 — runbook 이전에 옛 이름으로 연 것)을 있는 task 에 묶는다. 묶음은 task 이력의
        한 줄(task note). 없는 흐름·없는/끝난 task·이미 묶인 task·다른 task 의 짝인 흐름은 거절(종료 2). 결과 JSON 하나.
    main.py unbind <번호>|<번호>-<이름> [--lead <이름>]
        task 에 묶인 흐름을 푼다(이력에 풀림 한 줄). 묶인 흐름이 없으면 거절. 결과 JSON 하나.
    main.py gate     (PreToolUse 훅, Bash — coding-job open 이 task 의 요구사항·같은 이름·이 리드의 task·꼴 검사를 채웠나)
    main.py brief    (SessionStart 훅 — 긱이 아닌 세션에 이 케이스의 안내 서너 줄)
상태를 두지 않는다 — 기록은 task(tasks)와 흐름(coding-tools)에만 있다.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)  # src/scripts — 플러그인 공용 libs 와 이 패키지를 이름으로 찾는다
# 이 폴더는 import 길에서 뺀다 — 이 폴더 안 libs·commands 가 공용 libs 를 가리지 않게
sys.path[:] = [p for p in sys.path if os.path.realpath(p or os.curdir) != os.path.realpath(HERE)]
sys.path.insert(0, SCRIPTS)

from open_flow_from_task.commands import bind, brief, gate, open as open_, unbind  # noqa: E402
from libs.errors import Stop  # noqa: E402

COMMANDS = {"open": open_.main, "bind": bind.main, "unbind": unbind.main, "gate": gate.main, "brief": brief.main}


def main(argv):
    if len(argv) == 1 and argv[0] not in COMMANDS:
        # 훅 줄의 꼴(인자 없는 입구 하나) — 판을 되돌려 훅 줄이 이 판에 없는 입구를 부르면 종료 2 가 도구를 막으니 지나간다.
        # 인자가 붙은 모르는 이름은 잘못 친 명령으로 보고 아래 쓰는 법(종료 2)
        sys.stderr.write("runbook: 모르는 입구 %s — 이 판에 없어 판정 없이 지나간다(훅이면 플러그인 판과 훅 줄을 맞춘다)\n" % argv[0])
        return 0
    if not argv or argv[0] not in COMMANDS:
        sys.stderr.write("쓰는 법: main.py {open,bind,unbind,gate,brief} …\n")
        return 2
    try:
        return COMMANDS[argv[0]](argv[1:])
    except Stop as stop:
        sys.stderr.write("runbook: %s\n" % stop)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
