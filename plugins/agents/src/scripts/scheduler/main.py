#!/usr/bin/env python3
"""scheduler 입구: 명령 이름을 받아 commands/ 의 해당 명령으로 넘긴다.

    main.py run   --every <초> --log <로그 파일> --look <JSON 배열> [--begin <JSON 배열>] [--end <JSON 배열>]
                  [--cwd <폴더>] [--on-term <까닭>]
                  (이 프로세스가 간격마다 건네받은 명령 줄을 돌린다 — 끝날 때까지 돌아오지 않는다)
    main.py spawn (run 과 같은 인자)
                  (run 을 새 세션으로 떼어 띄우고 {"pid"} 한 줄을 내고 끝 — 로그 파일이 크면 줄여 두고, 떼어 낸 것의 출력도 그 파일로)

간격마다 자고 깨어 건네받은 명령 줄 하나를 실행하고, 돌아온 답(표준 출력 JSON {"end": null | "<까닭>", "lines": [<줄>…]})으로
"계속 / 끝"만 가리고 줄을 로그 파일에 덧붙인다. 무엇을 돌리는지 모른다 — 다른 패키지를 부르지도 import하지도 않는다.
명령 줄의 낱말 안 {pid} 는 이 프로세스(run)의 pid 로, --end 의 {why} 는 끝낸 까닭으로 바꿔 넣는다. 꼴은 README.md.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)  # src/scripts — 플러그인 공용 libs 와 이 패키지를 이름으로 찾는다
# 이 폴더는 import 길에서 뺀다 — 이 폴더 안 libs·commands 가 공용 libs 를 가리지 않게
sys.path[:] = [p for p in sys.path if os.path.realpath(p or os.curdir) != os.path.realpath(HERE)]
sys.path.insert(0, SCRIPTS)

from scheduler.commands import run, spawn  # noqa: E402
from libs.errors import Stop  # noqa: E402

COMMANDS = {
    "run": run.main,
    "spawn": spawn.main,
}


def main(argv):
    if not argv or argv[0] not in COMMANDS:
        sys.stderr.write("쓰는 법: main.py {%s} …\n" % ",".join(COMMANDS))
        return 2
    try:
        return COMMANDS[argv[0]](argv[1:])
    except Stop as stop_:
        sys.stderr.write("scheduler: %s\n" % stop_)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
