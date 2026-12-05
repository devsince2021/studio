#!/usr/bin/env python3
"""notify 입구: 명령 이름을 받아 commands/ 의 해당 명령으로 넘긴다.

    main.py send   --key <열쇠> --from <보내는 쪽> --title <제목> --body <본문> [--dry-run]
                   (사람에게 알림 한 건 — Discord 웹훅. 같은 key 는 한 번만, 답·읽음은 추정하지 않는다)
    main.py config {example,skeleton,check}      (세팅 파일의 이 패키지 칸 agents.notify 안내)

세팅의 자기 칸(agents.notify.webhook_file — 웹훅 주소를 담은 파일의 절대 경로)만 읽는다. 다른 패키지를 부르지 않는다 — 부르는 쪽은
agent 하나(agent notify)다.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)  # src/scripts — 플러그인 공용 libs 와 이 패키지를 이름으로 찾는다
# 이 폴더는 import 길에서 뺀다 — 이 폴더 안 libs·commands 가 공용 libs 를 가리지 않게
sys.path[:] = [p for p in sys.path if os.path.realpath(p or os.curdir) != os.path.realpath(HERE)]
sys.path.insert(0, SCRIPTS)

from notify.commands import config, send  # noqa: E402
from libs.errors import Stop  # noqa: E402

COMMANDS = {
    "send": send.main,
    "config": config.main,
}


def main(argv):
    if not argv or argv[0] not in COMMANDS:
        sys.stderr.write("쓰는 법: main.py {%s} …\n" % ",".join(COMMANDS))
        return 2
    try:
        return COMMANDS[argv[0]](argv[1:])
    except Stop as stop_:
        sys.stderr.write("notify: %s\n" % stop_)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
