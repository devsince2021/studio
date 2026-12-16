#!/usr/bin/env python3
"""gig 입구: 명령 이름을 받아 commands/ 의 해당 명령으로 넘긴다.

    main.py make --lead-worktree <리드 작업 경로> --worktree <긱 작업 경로> --branch <브랜치> [--start <갈라 낼 자리> | --existing]
    main.py launch --worktree <> --home <리드 홈> --name <이름> --model <모델> --settings <설정 파일> --prompt <첫 지시>
                   [--terminal orca|tmux] [--token-dir <폴더>] [--wait <초>] [--session-id <id> | --resume <id>]
                   [--agents <하위 에이전트 정의 JSON>]
                   [--token-stdin [--account-source env|mother]]    (토큰을 표준 입력으로 — 다른 기기에서 띄울 때)
    main.py ready --root <자리> [--terminal orca|tmux]                (그 저장소에서 탭을 열 수 있게 준비 — orca 면 등록, 이미 있으면 그대로)
    main.py account --home <리드 홈> [--reveal]                      (긱에 줄 계정 — 출처·지문·마더 세션·홈 로그인, --reveal 이면 값도)
    main.py home --home <자리>                                       (다른 기기에서 긱이 쓸 홈 마련 — 없는 파일만)
    main.py transcript --home <> --session-id <id>                   (그 세션의 대화 기록이 있나)
    main.py show --home <> --worktree <> --name <>
    main.py named --home <> --name <>                                (그 이름의 살아 있는 세션, 자리 상관없이)
    main.py under --home <> --root <자리>                            (그 자리(하위 폴더 포함)에서 살아 있는 세션들, 이름 상관없이)
    main.py stop --home <> --worktree <> --name <> [--wait <초>]    (SIGTERM 하나 — 강제 종료 신호 없음)
    main.py close --handle <손잡이> [--terminal orca|tmux] [--tty <tty>] [--settle <초>]   (셸만 남았을 때만 닫는다 — 아니면 notices)
    main.py remove --lead-worktree <> --worktree <> --branch <> [--home <> --untrust] [--merged-into <가지> | --keep-branch]   (합쳐진 것만, 강제 없음)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)  # src/scripts — 플러그인 공용 libs 와 이 패키지를 이름으로 찾는다
# 이 폴더는 import 길에서 뺀다 — 이 폴더 안 libs·commands 가 공용 libs 를 가리지 않게
sys.path[:] = [p for p in sys.path if os.path.realpath(p or os.curdir) != os.path.realpath(HERE)]
sys.path.insert(0, SCRIPTS)

from gig.commands import cli  # noqa: E402
from libs.errors import Stop  # noqa: E402

COMMANDS = {"make": cli.make, "launch": cli.launch, "ready": cli.ready, "show": cli.show, "named": cli.named, "under": cli.under,
            "stop": cli.stop,
            "close": cli.close, "remove": cli.remove, "account": cli.account_, "transcript": cli.transcript,
            "home": cli.home}


def main(argv):
    if not argv or argv[0] not in COMMANDS:
        sys.stderr.write("쓰는 법: main.py {make,launch,ready,show,named,under,stop,close,remove,account,transcript,home} …\n")
        return 2
    try:
        return COMMANDS[argv[0]](argv[1:])
    except Stop as stop:
        sys.stderr.write("gig: %s\n" % stop)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
