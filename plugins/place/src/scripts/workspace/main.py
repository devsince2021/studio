#!/usr/bin/env python3
"""workspace 입구: 명령 이름을 받아 commands/ 의 해당 명령으로 넘긴다.

    main.py open <이름> --branch <브랜치> [--base <바탕>] [--machine <기기>] [--as-is]   (--as-is: 이미 있는 가지를 그대로)
    main.py close <이름> [--machine <기기>] [--back-to <커밋> | --keep-branch [--changes <지문>]]
    main.py show <이름> [--machine <기기>]
    main.py list [--machine <기기>]   (그 기기의 작업 경로 이름들)
    main.py check <이름> [--machine <기기>]   (close 와 같은 판정, 지우지 않음)
    main.py fetch <이름> --branch <가지> [--into <받을 가지>] [--machine <기기>]   (그 작업 경로의 가지를 이 기기의 본 저장소로)
    main.py put-file <상대 경로> --from <이 기기의 파일> [--machine <기기>] [--replace]   (그 기기의 본 저장소 자리에 파일 하나, 있으면 두지 않음 — --replace 면 옛 것을 백업 하나로 남기고 덮음)
    main.py drop-file <상대 경로> [--machine <기기>] [--made <폴더>]          (put-file 이 둔 것을 치움)
    main.py root [--machine <기기>] [--create]   (그 기기의 본 저장소 자리·실행 앞머리, --create 면 없을 때 빈 저장소)
    main.py send --branch <가지> [--into <받을 가지>] [--machine <기기>] [--from <기기>]   (이 기기(--from)의 본 저장소의 가지를 그 기기의 본 저장소로)
    main.py copy-changes <이름> --to <기기> [--machine <기기>]   (작업 경로의 커밋 안 된 변경을 그 기기의 같은 이름 작업 경로에 옮겨 놓는다)
    main.py copy-paths <이름> --to <기기> --path <상대 경로>… [--machine <기기>]   (작업 경로 안 자리들(무시된 자리도)을 그 기기의 같은 이름 작업 경로로 복사)
    main.py machines   (세팅에 적힌 기기들(적힌 차례)과 지금 기기에서 닿는 실행 앞머리 — 닿아 보지 않는다)
    main.py skeleton   (place 칸의 빈 뼈대 — machines·project 의 config skeleton 을 모음, 세팅 파일을 읽지 않는다)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)  # src/scripts — 플러그인 공용 libs 와 이 패키지를 이름으로 찾는다
# 이 폴더는 import 길에서 뺀다 — 이 폴더 안 libs·commands 가 공용 libs 를 가리지 않게
sys.path[:] = [p for p in sys.path if os.path.realpath(p or os.curdir) != os.path.realpath(HERE)]
sys.path.insert(0, SCRIPTS)

from libs.errors import Stop  # noqa: E402

COMMANDS = ("open", "close", "show", "list", "check", "fetch", "put-file", "drop-file", "root", "send", "copy-changes",
            "copy-paths", "machines", "skeleton")


def command(name):
    """그 명령의 main — 부를 명령 하나만 불러온다(입구를 부를 때마다 모든 명령을 불러오지 않게)."""
    if name == "open":
        from workspace.commands import open as module
    elif name == "close":
        from workspace.commands import close as module
    elif name == "show":
        from workspace.commands import show as module
    elif name == "list":
        from workspace.commands import list_ as module
    elif name == "check":
        from workspace.commands import check as module
    elif name == "fetch":
        from workspace.commands import fetch as module
    elif name == "put-file":
        from workspace.commands import put_file as module
    elif name == "drop-file":
        from workspace.commands import drop_file as module
    elif name == "root":
        from workspace.commands import root as module
    elif name == "send":
        from workspace.commands import send as module
    elif name == "copy-changes":
        from workspace.commands import copy_changes as module
    elif name == "copy-paths":
        from workspace.commands import copy_paths as module
    elif name == "machines":
        from workspace.commands import machines as module
    elif name == "skeleton":
        from workspace.commands import skeleton as module
    return module.main


def main(argv):
    if not argv or argv[0] not in COMMANDS:
        sys.stderr.write("쓰는 법: main.py {open,close,show,list,check,fetch,put-file,drop-file,root,send,copy-changes,copy-paths,machines,skeleton} …\n")
        return 2
    try:
        return command(argv[0])(argv[1:])
    except Stop as stop:
        sys.stderr.write("workspace: %s\n" % stop)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
