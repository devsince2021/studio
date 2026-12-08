#!/usr/bin/env python3
"""duty 의 입구: 명령 이름을 받아 commands/ 의 해당 명령으로 넘긴다. 결과는 표준 출력 JSON 하나, 거절은 종료 2 와 'duty: <까닭>'.

쓰기(이 세션의 저장 — 에이전트 이름 STUDIO_AGENT, 없으면 CLAUDE_CODE_SESSION_ID):
    main.py add "<이름>" [--from <누구>] [--text "<받은 글 요지>"]     → open, 번호 매김
    main.py start <번호>                                              → active
    main.py wait <번호> --who <상대> --why "<까닭>" --check-by <분|HH:MM> → waiting(건 시각과 확인 시각 — 확인 시각은 꼭, libs/checkby)
    main.py done <번호> --evidence "<근거>"                            → done(근거 없으면 거절, 취소는 "취소: 까닭")
    main.py note <번호> "<말>"                                         → 뒤따른 지시 덧붙임
    main.py none "<까닭>"                                              → 이번 턴은 지시가 아님(이번 턴에만)
    main.py import --orders <파일>                                     → 마크다운 체크 줄 장부 가져오기(libs/orders.py)
읽기:
    main.py list [--all]   ·   main.py show [--every] [--home <Claude 홈>]
    main.py due --agent <이름> [--home <Claude 홈>]   → 그 에이전트의 기다림 꼴(바깥 살핌용 — 축 사이 약속 "기다림 꼴")
훅(hooks.json 이 부른다):
    main.py hook-prompt (UserPromptSubmit) · hook-stop (Stop) · hook-start (SessionStart) · hook-pre-compact (PreCompact)
깨움(wait --check-by 가 떼어 띄운다):
    main.py wake --home <Claude 홈> --key agents/<이름> --n <번호> --at <확인 시각 ISO>
기록 자리 <Claude 홈>/studio/duties/ (libs/store.py). 훅 끄기: 환경 STUDIO_DUTIES=0.
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)  # src/scripts — 이 패키지를 이름으로 찾는다
# 이 폴더는 import 길에서 뺀다 — 이 폴더 안 libs·commands 가 다른 이름을 가리지 않게
sys.path[:] = [p for p in sys.path if os.path.realpath(p or os.curdir) != os.path.realpath(HERE)]
sys.path.insert(0, SCRIPTS)

from duty.commands import hooks, read, write  # noqa: E402
from duty.libs import checkby  # noqa: E402
from duty.libs.errors import Stop  # noqa: E402

HOOKS = {"hook-prompt": hooks.prompt, "hook-stop": hooks.stop, "hook-start": hooks.start,
         "hook-pre-compact": hooks.pre_compact}


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Stop(message)


def parser():
    p = Parser(prog="duty")
    sub = p.add_subparsers(dest="command")
    one = sub.add_parser("add")
    one.add_argument("name")
    one.add_argument("--from", default=None)
    one.add_argument("--text", default=None)
    sub.add_parser("start").add_argument("n", type=int)
    one = sub.add_parser("wait")
    one.add_argument("n", type=int)
    one.add_argument("--who", required=True)
    one.add_argument("--why", required=True)
    one.add_argument("--check-by", default=None, help="확인 시각 — <분>·<N>m·<N>h·<N>s·HH:MM(꼭)")
    one = sub.add_parser("done")
    one.add_argument("n", type=int)
    one.add_argument("--evidence", default=None, help="근거 — 없으면 거절")
    one = sub.add_parser("note")
    one.add_argument("n", type=int)
    one.add_argument("text")
    sub.add_parser("none").add_argument("why")
    sub.add_parser("import").add_argument("--orders", required=True)
    sub.add_parser("list").add_argument("--all", action="store_true")
    one = sub.add_parser("show")
    one.add_argument("--every", action="store_true")
    one.add_argument("--home", default=None)
    one = sub.add_parser("due")
    one.add_argument("--agent", required=True)
    one.add_argument("--home", default=None)
    return p


def wake(argv):
    p = Parser(prog="duty wake")
    p.add_argument("--home", required=True)
    p.add_argument("--key", required=True)
    p.add_argument("--n", type=int, required=True)
    p.add_argument("--at", required=True)
    opts = p.parse_args(argv)
    return checkby.wake(opts.home, opts.key, opts.n, opts.at, os.environ)


def main(argv):
    if argv and argv[0] in HOOKS:
        return HOOKS[argv[0]]()
    if argv and argv[0] == "wake":
        try:
            return wake(argv[1:])
        except Stop as stop:
            sys.stderr.write("duty: %s\n" % stop)
            return 2
    try:
        opts = parser().parse_args(argv)
        if not opts.command:
            raise Stop("명령이 없다 — add·start·wait·done·note·none·import·list·show·due")
        if opts.command in ("list", "show", "due"):
            return read.run(opts)
        return write.run(opts)
    except Stop as stop:
        sys.stderr.write("duty: %s\n" % stop)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
