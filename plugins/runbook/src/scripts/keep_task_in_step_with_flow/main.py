#!/usr/bin/env python3
"""케이스 'task 를 흐름에 맞춘다'의 입구: 명령 이름을 받아 commands/ 의 해당 명령으로 넘긴다.

    main.py after    (PostToolUse 훅, Bash — 명령 글에 coding-job open·pause·resume·merge·abandon 이 있으면, 같은 이름 task 가
                      흐름의 지금 상태에 맞지 않을 때 옮길 명령을 추가 맥락으로 알린다. 막지 않는다 — 이미 실행됐다. 늘 종료 0)
    main.py stop     (Stop 훅 — 이 리드의 끝나지 않은 task·최근 7일 안에 끝난 task 마다 같은 이름 흐름의 상태를 묻고, 어긋나면 막고
                      옮길 명령을 준다 — done 인데 흐름이 열림·멈춤이면 흐름을 닫을 명령)
짝(흐름 → task): open → active, paused → hold, merged → done, abandoned → done. 옮기는 것은 에이전트다 — runbook 은 옮기지 않는다.
상태를 두지 않는다 — 그때그때 축(task list·coding-job state)에 묻는다.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)  # src/scripts — 플러그인 공용 libs 와 이 패키지를 이름으로 찾는다
# 이 폴더는 import 길에서 뺀다 — 이 폴더 안 libs·commands 가 공용 libs 를 가리지 않게
sys.path[:] = [p for p in sys.path if os.path.realpath(p or os.curdir) != os.path.realpath(HERE)]
sys.path.insert(0, SCRIPTS)

from keep_task_in_step_with_flow.commands import after, stop  # noqa: E402
from libs.errors import Stop  # noqa: E402

COMMANDS = {"after": after.main, "stop": stop.main}


def main(argv):
    if argv and argv[0] not in COMMANDS:
        # 입구가 모두 훅이다 — 판을 되돌려 훅 줄이 이 판에 없는 입구를 부르면 종료 2 가 도구·턴 끝을 막으니 지나간다
        sys.stderr.write("runbook: 모르는 훅 입구 %s — 이 판에 없어 판정 없이 지나간다(플러그인 판과 훅 줄을 맞춘다)\n" % argv[0])
        return 0
    if not argv:
        sys.stderr.write("쓰는 법: main.py {after,stop}\n")
        return 2
    try:
        return COMMANDS[argv[0]](argv[1:])
    except Stop as stop_:
        sys.stderr.write("runbook: %s\n" % stop_)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
