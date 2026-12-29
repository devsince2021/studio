#!/usr/bin/env python3
"""codex 의 입구: Claude 부모가 Codex 하위를 등록하고 글을 주고받는다. 결과는 표준 출력 JSON 하나, 거절은 종료 2 와 'codex: <까닭>'.

    main.py accept <이름> --tab <손잡이> --session <id> [--parent <이름>] [--folder <자리>] [--codex-home <자리>]   → 등록(세팅 칸 codex.codex.children)
    main.py send <이름> "<글>" [--from <이름>]                                                → 등록 탭에 글+엔터
    main.py list [--parent <이름>]                                                            → 하위와 대략 상태(쓰기 없음)
    main.py resume <이름> [--anchor <워크트리>]                                               → 등록 탭(없으면 부모 탭의 워크트리 밑 새 탭)에서 codex resume <id>

부모는 --parent, 없으면 세션 환경 STUDIO_AGENT(libs/children.py). 등록은 Codex 쪽이 부모에게 보낸 요청을 부모가 받아 적는 것 —
이 플러그인은 부모 세션에 아무것도 밀어 넣지 않는다(훅 없음).
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)  # src/scripts — 이 패키지를 이름으로 찾는다
# 이 폴더는 import 길에서 뺀다 — 이 폴더 안 libs·commands 가 다른 이름을 가리지 않게
sys.path[:] = [p for p in sys.path if os.path.realpath(p or os.curdir) != os.path.realpath(HERE)]
sys.path.insert(0, SCRIPTS)

from codex.commands import accept, resume, send, show  # noqa: E402
from codex.libs.errors import Stop  # noqa: E402

COMMANDS = {"accept": accept.run, "send": send.run, "list": show.run, "resume": resume.run}


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Stop(message)


def parser():
    p = Parser(prog="codex")
    sub = p.add_subparsers(dest="command")
    one = sub.add_parser("accept")
    one.add_argument("name")
    one.add_argument("--tab", required=True)
    one.add_argument("--session", required=True)
    one.add_argument("--parent", default=None)
    one.add_argument("--folder", default=None)
    one.add_argument("--codex-home", dest="codex_home", default=None)
    one = sub.add_parser("send")
    one.add_argument("name")
    one.add_argument("text")
    one.add_argument("--from", dest="sender", default=None)
    sub.add_parser("list").add_argument("--parent", default=None)
    one = sub.add_parser("resume")
    one.add_argument("name")
    one.add_argument("--anchor", default=None)
    return p


def main(argv):
    try:
        opts = parser().parse_args(argv)
        if not opts.command:
            raise Stop("명령이 없다 — accept·send·list·resume")
        result = COMMANDS[opts.command](opts)
    except Stop as stop:
        sys.stderr.write("codex: %s\n" % stop)
        return 2
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
