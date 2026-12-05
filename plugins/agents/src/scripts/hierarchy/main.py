#!/usr/bin/env python3
"""hierarchy 입구: 명령 이름을 받아 commands/ 의 해당 명령으로 넘긴다.

    main.py parent get    --records <기록 자리> --exec-prefix <JSON 배열>
    main.py parent set    --records … --exec-prefix … --name <이름> --machine <기기> --kind <agent|session> --by <적은 쪽>
    main.py parent remove --records … --exec-prefix …

에이전트 사이의 위아래 — 지금은 부모 하나 — 를 건네받은 기록 자리의 hierarchy.json 한 파일에 맡아 두기만 한다. 기록 자리와 실행
앞머리는 부르는 쪽이 건넨다(그 자리가 누구의 홈인지·부모에게 어떻게 닿는지는 모른다). 다른 패키지를 부르지 않는다.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)  # src/scripts — 플러그인 공용 libs 와 이 패키지를 이름으로 찾는다
# 이 폴더는 import 길에서 뺀다 — 이 폴더 안 libs·commands 가 공용 libs 를 가리지 않게
sys.path[:] = [p for p in sys.path if os.path.realpath(p or os.curdir) != os.path.realpath(HERE)]
sys.path.insert(0, SCRIPTS)

from hierarchy.commands import parent  # noqa: E402
from libs.errors import Stop  # noqa: E402

COMMANDS = {
    "parent": parent.main,
}


def main(argv):
    if not argv or argv[0] not in COMMANDS:
        sys.stderr.write("쓰는 법: main.py {%s} …\n" % ",".join(COMMANDS))
        return 2
    try:
        return COMMANDS[argv[0]](argv[1:])
    except Stop as stop_:
        sys.stderr.write("hierarchy: %s\n" % stop_)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
