"""worktree check [--terminal <프리셋>] --exec-prefix <JSON 배열>
worktree find --path <자리> --name <이름> [--terminal <프리셋>] --exec-prefix <JSON 배열>
worktree create --path <자리> --name <이름> --base <가지> [--terminal <프리셋>] --exec-prefix <JSON 배열>
worktree remove --worktree <워크트리> [--terminal <프리셋>] --exec-prefix <JSON 배열>
— 터미널이 관리하는 워크트리(터미널 사이드바에 실제 가지로 보이는 자리)를 만들고 치운다(프리셋의 worktree — 그 칸이 있는 프리셋만).
check 는 {terminal, can}, find 는 {terminal, root, checked, found}(그 저장소에 그 이름의 관리 워크트리가 이미 있으면 found 에
자리·가지·걸린 탭 — 터미널은 이름이 겹치면 다른 이름을 말없이 붙이므로 만들기 전에 본다), create 는 {terminal, root, path}(가지
이름은 터미널이 정한다 — 부르는 쪽이 git 으로 읽는다), remove 는 {terminal, removed}. 프리셋에 worktree 가 없거나(tmux) 못 하면
멈춘다(find 는 볼 길이 없으면 checked 거짓)."""
import argparse
import json
import sys

from worker_thread.libs import runner, thread


def main(args):
    parser = argparse.ArgumentParser(prog="main.py worktree")
    parser.add_argument("action", choices=("check", "find", "create", "remove"))
    parser.add_argument("--path", help="find·create: 그 저장소 안의 자리(절대 경로 — 본 저장소를 거기서 찾는다)")
    parser.add_argument("--name", help="find·create: 워크트리 이름(영문·숫자·.-_)")
    parser.add_argument("--base", help="create: 새 워크트리가 갈라질 가지")
    parser.add_argument("--worktree", help="remove: 치울 워크트리(절대 경로)")
    parser.add_argument("--terminal", help="터미널 프리셋 이름(안 주면 terminals.json 의 기본값)")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    opts = parser.parse_args(args)
    run = runner.Runner(runner.parse(opts.exec_prefix))
    if opts.action == "check":
        result = thread.worktree_check(run, opts.terminal)
    elif opts.action == "find":
        result = thread.worktree_find(run, opts.path, opts.name, opts.terminal)
    elif opts.action == "create":
        result = thread.worktree_create(run, opts.path, opts.name, opts.base, opts.terminal)
    else:
        result = thread.worktree_remove(run, opts.worktree, opts.terminal)
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
