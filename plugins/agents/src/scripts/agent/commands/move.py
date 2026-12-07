"""move <이름> --machine <옮길 기기> [--from <지금 기기>] — 에이전트를 다른 기기로 옮긴다. 쉴 때 내리고(한도에 막혔으면 바로), 그 기기를
준비하고(reach 와 같은 코드), 가지·커밋 안 된 변경·함께 옮길 자리(세팅 agents.agent.carry — 무시된 자리도)·홈의 대화를 복사하고, 지문을 견주고, 그 기기에서 같은 대화로 이어 띄워 본 뒤에야 옛
홈을 백업 자리로 이름만 옮기고 옛 작업 경로를 치운다(가지는 남김). 어느 단계든 실패하면 새 기기에 만든 것을 걷고 옛 기기에서 다시 띄운다.
결과 JSON 의 moved 가 거짓이면 종료 1(failed_at·reason·undone·kept). 쉬길 기다리는 동안 이 명령은 돌아오지 않는다.

move <이름> --worktree — 같은 기기에서 작업 자리를 Orca 가 관리하는 워크트리로 옮긴다(사이드바에 실제 작업 가지가 보이게).
같은 이름의 터미널이 관리하는 워크트리가 이미 있으면 아무것도 하기 전에 멈춘다(종료 2 — 그 워크트리의 자리·가지·걸린 탭·고치다 만 파일을
표준 출력 JSON 의 conflict 와 오류 글에). 쉴 때 내리고, Orca 워크트리를 만들어 작업 가지를 넘기고, 함께 옮길 자리·홈의 대화를 복사하고 지문을 견주고, 새 자리를 등록 기록에
적고, 같은 대화로 이어 띄워 본 뒤에야 옛 홈을 백업 자리로 옮기고 옛 작업 경로를 치운다. 커밋 안 된 변경이 있으면 옮기지 않는다.
실패하면 가지를 옛 자리로 되돌리고 Orca 워크트리를 걷고 옛 자리에서 다시 띄운다. 가지 없는(떼어 둔) 작업 자리는 같은 커밋에 떼어 둔 채로.

move <이름> --hidden — 같은 기능의 거꾸로: --worktree 로 옮긴 에이전트, 또는 Orca 워크트리에 손으로 들인 에이전트를 숨은 작업
경로(place 가 계산한 자리)로 옮긴다(사이드바 줄이 없어진다). 등록 기록을 지워 다시 플러그인 에이전트가 되고, 홈의 대화를 함께 옮기고, 탭은 기록된 닻 그대로 따른다. Orca 워크트리는
Orca 의 제거 명령(worker-thread worktree remove)으로 치운다. 커밋 안 된 변경이 있으면 옮기지 않는다(libs/worktree.py)."""
import argparse
import json
import sys

from agent.libs import flow, worktree
from libs.errors import Stop


def main(args):
    parser = argparse.ArgumentParser(prog="main.py move")
    parser.add_argument("name")
    parser.add_argument("--machine", help="옮길 기기")
    parser.add_argument("--from", dest="source", help="지금 에이전트가 있는 기기(안 주면 지금 기기)")
    parser.add_argument("--worktree", action="store_true",
                        help="같은 기기에서 Orca 가 관리하는 워크트리로 옮긴다(--machine·--from 과 함께 주지 않는다)")
    parser.add_argument("--hidden", action="store_true",
                        help="--worktree 로 옮겼거나 Orca 워크트리에 들인 에이전트를 같은 기기의 숨은 작업 경로로 옮긴다(Orca 워크트리는 Orca 에서 치운다)")
    opts = parser.parse_args(args)
    if opts.worktree:
        if opts.machine or opts.source:
            raise Stop("--worktree 는 같은 기기 안에서만 — --machine·--from 과 함께 주지 않는다")
        if opts.hidden:
            raise Stop("--worktree 와 --hidden 은 방향이 반대다 — 하나만 준다")
        try:
            got = worktree.move_in(opts.name)
        except worktree.Taken as taken:  # 겹친 워크트리의 정보를 JSON 으로도 — 글은 입구가 표준 오류에(종료 2)
            sys.stdout.write(json.dumps({"name": opts.name, "moved": False, "conflict": taken.data},
                                        ensure_ascii=False, indent=2) + "\n")
            raise
    elif opts.hidden:
        if opts.machine or opts.source:
            raise Stop("--hidden 은 같은 기기 안에서만 — --machine·--from 과 함께 주지 않는다")
        got = worktree.move_out(opts.name)
    elif not opts.machine:
        raise Stop("--machine <옮길 기기>, --worktree 또는 --hidden 을 준다")
    else:
        got = flow.move(opts.name, opts.machine, opts.source)
    sys.stdout.write(json.dumps(got, ensure_ascii=False, indent=2) + "\n")
    return 0 if got["moved"] else 1
