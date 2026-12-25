#!/usr/bin/env python3
"""worker-thread 입구: 명령 이름을 받아 commands/ 의 해당 명령으로 넘긴다.

    main.py prepare --path <자리> [--terminal <프리셋>] --exec-prefix <JSON 배열>     (그 저장소에서 탭을 열 수 있게 — orca 등록)
    main.py anchor --path <후보> [--path <후보> …] [--terminal <프리셋>] --exec-prefix <JSON 배열>
    main.py start  --folder <폴더> --home <홈> --name <이름> --session-id <UUID> --model <모델> [--prompt <첫 지시>]
                   [--terminal <프리셋>] [--anchor <닻>] [--env <이름=값>]… --exec-prefix <JSON 배열>      (토큰은 표준 입력)
    main.py resume (start 와 같은 인자) [--handle <옛 탭의 손잡이> [--tab-id <탭 id>]]     (토큰은 표준 입력)
    main.py send   --socket <소켓> --text <글> --from <보내는 쪽> --exec-prefix <JSON 배열>
    main.py stop   [--pid <pid>] [--close-tab --home <홈> --session-id <UUID> [--terminal <프리셋>] [--handle <손잡이> [--tab-id <탭 id>]]]
                   --exec-prefix <JSON 배열>
    main.py close  --home <홈> --session-id <UUID> [--terminal <프리셋>] [--handle <손잡이> [--tab-id <탭 id>]] --exec-prefix <JSON 배열>
    main.py tab {id|close} --handle <손잡이> [--terminal <프리셋>] [--tab-id <탭 id>] --exec-prefix <JSON 배열>
                   (그 탭의 탭 id 를 묻는다 / 전에 못 닫은 탭 하나를 셸만 남았으면 닫는다)
    main.py ended  --home <홈> --session-id <UUID> --exec-prefix <JSON 배열>      (탭이 살아 있는 채 끝난 Claude 의 종료 코드)
    main.py worktree {check|create --path <자리> --name <이름> --base <가지>|remove --worktree <워크트리>}
                   [--terminal <프리셋>] --exec-prefix <JSON 배열>          (터미널이 관리하는 워크트리 — orca 만)

다른 패키지를 부르지 않는다. 재료는 부르는 쪽이 건넨다.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)  # src/scripts — 플러그인 공용 libs 와 이 패키지를 이름으로 찾는다
# 이 폴더는 import 길에서 뺀다 — 이 폴더 안 libs·commands 가 공용 libs 를 가리지 않게
sys.path[:] = [p for p in sys.path if os.path.realpath(p or os.curdir) != os.path.realpath(HERE)]
sys.path.insert(0, SCRIPTS)

from libs.errors import Stop  # noqa: E402

COMMANDS = ("prepare", "anchor", "start", "resume", "send", "stop", "close", "tab", "ended", "worktree")


def command(name):
    """그 명령의 main — 부를 명령 하나만 불러온다(입구를 부를 때마다 모든 명령을 불러오지 않게)."""
    if name == "prepare":
        from worker_thread.commands import prepare as module
    elif name == "anchor":
        from worker_thread.commands import anchor as module
    elif name == "start":
        from worker_thread.commands import start as module
    elif name == "resume":
        from worker_thread.commands import resume as module
    elif name == "send":
        from worker_thread.commands import send as module
    elif name == "stop":
        from worker_thread.commands import stop as module
    elif name == "close":
        from worker_thread.commands import close as module
    elif name == "tab":
        from worker_thread.commands import tab as module
    elif name == "ended":
        from worker_thread.commands import ended as module
    elif name == "worktree":
        from worker_thread.commands import worktree as module
    return module.main


def main(argv):
    if not argv or argv[0] not in COMMANDS:
        sys.stderr.write("쓰는 법: main.py {prepare,anchor,start,resume,send,stop,close,tab,ended,worktree} …\n")
        return 2
    try:
        return command(argv[0])(argv[1:])
    except Stop as stop_:
        sys.stderr.write("worker-thread: %s\n" % stop_)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
