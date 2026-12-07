#!/usr/bin/env python3
"""agent 입구: 명령 이름을 받아 commands/ 의 해당 명령으로 넘긴다.

    main.py start   <이름> [--branch <브랜치>] [--base <바탕>] [--machine <기기>] [--token <토큰 이름>]
                    [--terminal <프리셋>] [--prompt <첫 지시>] [--new] [--model <모델>] [--env <이름=값>]… [--parent <부모>]
                    (새로 만들 때 부른 쪽 — 또는 --parent — 를 부모로 적는다)
    main.py stop    <이름> [--machine <기기>] [--force | --cancel]
    main.py restart <이름> [--machine <기기>] [--force]
    main.py remove  <이름> [--machine <기기>] [--force]
    main.py discard <이름> [--machine <기기>]
    main.py state   <이름> [--machine <기기>]
    main.py info    <이름> [--machine <기기>]
    main.py send    <받는 쪽> <글> --from <보내는 쪽> [--machine <기기>]
    main.py send    <부모> <글> --upward [--from <보내는 쪽>]    (보내는 쪽의 부모에게 — hierarchy 의 부모 기록)
    main.py parent  <이름> [--machine <기기>] [--set <부모>]     (그 에이전트의 부모 기록 보기·적기 — 소급)
    main.py rotate  <이름> [--machine <기기>]
    main.py rotate  --all [--machine <기기>]
    main.py fetch   <이름> [--branch <가지>] [--as <받을 이름>] [--machine <기기>]
    main.py reach   <기기> [--branch <가지>]      (그 기기를 준비하고 닿는 법 — 축 사이 약속, 리드 세션의 STUDIO_REACH)
    main.py move    <이름> --machine <옮길 기기> [--from <지금 기기>]   (다른 기기로 옮기기 — 확인한 뒤에야 옛 것을 백업으로)
    main.py move    <이름> --worktree                                (같은 기기에서 Orca 관리 워크트리로 — 사이드바에 실제 가지)
    main.py move    <이름> --hidden                                  (거꾸로 — Orca 관리 워크트리에서 숨은 작업 경로로)
    main.py restore <이름> [--machine <기기>]     (그 기기의 백업에서 대화와 설정만 꺼내 다시 띄우기)
    main.py adopt   <이름> --folder <작업 경로> --home <홈> [--cwd <하위 폴더>] [--session <세션 id>] [--env <이름=값>]… [--restart [--model <모델>]]
                    [--parent <부모> | --root]
                    (플러그인으로 띄우지 않은 세션의 자리를 그대로 에이전트로 등록 — 세팅 파일 agents.agent.adopted, 부른 쪽을 부모로,
                     --root 면 부모 없이 루트로. 세팅 파일이 없으면 빈 뼈대를 만든다 — 플러그인에서 세팅 파일을 만드는 곳은 여기 하나)
    main.py fill    <이름>                        (이 기기의 에이전트 홈에 홈 설정·플러그인 묶음의 빠진 것만 다시 채우기 — 멱등)
    main.py config  {example,skeleton,check}      (세팅 파일의 이 패키지 칸 agents.agent 안내)
    main.py ask-gate                              (PreToolUse 훅 — 질문 창: 부모 기록이 있으면 막고 부모에게 묻는 길을 알린다)
    main.py notify  --key <열쇠> [--from <보내는 쪽>] --title <제목> --body <본문> [--dry-run]
                    (사람에게 알림 한 건 — Discord 웹훅, 세팅 agents.notify. --from 이 없으면 STUDIO_AGENT. 같은 key 는 한 번만)
    main.py look    <이름> --machine … --folder … --home … --pid <살핌 pid> [--begin --every <초> | --end <까닭>]
                    (살핌 프로세스 — scheduler — 가 부르는 한 번 보기. 사람이 부르지 않는다)

workspace·agent-home·agent-auth·worker-thread·hierarchy·scheduler·notify 의 입구를 명령으로 불러 값을 옮겨 맞춘다.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)  # src/scripts — 플러그인 공용 libs 와 이 패키지를 이름으로 찾는다
# 이 폴더는 import 길에서 뺀다 — 이 폴더 안 libs·commands 가 공용 libs 를 가리지 않게
sys.path[:] = [p for p in sys.path if os.path.realpath(p or os.curdir) != os.path.realpath(HERE)]
sys.path.insert(0, SCRIPTS)

from libs.errors import Stop  # noqa: E402

COMMANDS = ("start", "stop", "restart", "remove", "discard", "state", "info", "send", "parent", "rotate", "fetch",
            "reach", "move", "restore", "adopt", "fill", "config", "ask-gate", "look", "notify")


def command(name):
    """그 명령의 main — 부를 명령 하나만 불러온다(입구를 부를 때마다 모든 명령을 불러오지 않게)."""
    if name == "start":
        from agent.commands import start as module
    elif name == "stop":
        from agent.commands import stop as module
    elif name == "restart":
        from agent.commands import restart as module
    elif name == "remove":
        from agent.commands import remove as module
    elif name == "discard":
        from agent.commands import discard as module
    elif name == "state":
        from agent.commands import state as module
    elif name == "info":
        from agent.commands import info as module
    elif name == "send":
        from agent.commands import send as module
    elif name == "parent":
        from agent.commands import parent as module
    elif name == "rotate":
        from agent.commands import rotate as module
    elif name == "fetch":
        from agent.commands import fetch as module
    elif name == "reach":
        from agent.commands import reach as module
    elif name == "move":
        from agent.commands import move as module
    elif name == "restore":
        from agent.commands import restore as module
    elif name == "adopt":
        from agent.commands import adopt as module
    elif name == "fill":
        from agent.commands import fill as module
    elif name == "config":
        from agent.commands import config as module
    elif name == "ask-gate":
        from agent.commands import ask_gate as module
    elif name == "look":
        from agent.commands import look as module
    elif name == "notify":
        from agent.commands import notify as module
    return module.main


def main(argv):
    if not argv or argv[0] not in COMMANDS:
        sys.stderr.write("쓰는 법: main.py {%s} …\n" % ",".join(COMMANDS))
        return 2
    try:
        return command(argv[0])(argv[1:])
    except Stop as stop_:
        sys.stderr.write("agent: %s\n" % stop_)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
