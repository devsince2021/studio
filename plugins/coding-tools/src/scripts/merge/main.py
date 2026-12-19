#!/usr/bin/env python3
"""merge 입구: 명령 이름을 받아 commands/ 의 해당 명령으로 넘긴다.

    main.py rebase --worktree <작업 경로> --onto <브랜치> [--upstream <rev>] [--keep-conflict] [--exact]
            (--upstream 이면 그 뒤 커밋만 옮김 — git rebase --onto <브랜치> <rev>. 부딪히면 rebase --abort 로 되돌리고 멈춤 —
            --keep-conflict 면 진행 중인 채로 두고 conflict·files 를 돌려줌. --exact 면 upstream 이 onto 일 때만 건너뜀 —
            onto 가 HEAD 의 조상이어도 그 사이 커밋을 뺀다)
    main.py leftovers --worktree <작업 경로> --before <rev> --after <rev>    (바탕이 바뀌며 남은 무시된 산출물 폴더)
    main.py record --worktree <작업 경로> --title <제목> [--body <본문>]   (빈 기록 커밋)
    main.py merged --lead-worktree <리드 작업 경로> --branch <브랜치>      (리드 HEAD 에 들어갔나)
    main.py ff --lead-worktree <리드 작업 경로> --branch <브랜치>          (merge --ff-only)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)  # src/scripts — 플러그인 공용 libs 와 이 패키지를 이름으로 찾는다
# 이 폴더는 import 길에서 뺀다 — 이 폴더 안 libs·commands 가 공용 libs 를 가리지 않게
sys.path[:] = [p for p in sys.path if os.path.realpath(p or os.curdir) != os.path.realpath(HERE)]
sys.path.insert(0, SCRIPTS)

from merge.commands import cli  # noqa: E402
from libs.errors import Stop  # noqa: E402

COMMANDS = {"rebase": cli.rebase, "leftovers": cli.leftovers, "record": cli.record, "merged": cli.merged, "ff": cli.ff}


def main(argv):
    if not argv or argv[0] not in COMMANDS:
        sys.stderr.write("쓰는 법: main.py {rebase,leftovers,record,merged,ff} …\n")
        return 2
    try:
        return COMMANDS[argv[0]](argv[1:])
    except Stop as stop:
        sys.stderr.write("merge: %s\n" % stop)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
