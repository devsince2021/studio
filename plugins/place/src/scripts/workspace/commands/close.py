"""close <이름> [--machine <기기>] [--back-to <커밋> | --keep-branch [--changes <지문>]] — 작업 경로를 닫는다(워크트리와 브랜치를
지운다). --back-to 면 브랜치는 지우지 않고 그 커밋(지금 끝의 조상)으로 되돌린다 — open 이 넘겨받아 옮긴 브랜치를 치울 때.
--keep-branch 면 브랜치는 그대로 두고(바탕에 합쳐졌는지 보지 않는다) 작업 경로만 치운다 — 커밋 안 된 변경이 있으면 --changes 로 준
지문(copy-changes 의 tree)이 지금 상태와 같을 때만 그 변경을 버리고 치운다."""
import argparse
import json
import sys

from workspace.libs import workspace


def main(args):
    parser = argparse.ArgumentParser(prog="main.py close")
    parser.add_argument("name")
    parser.add_argument("--machine")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--back-to", dest="back_to")
    group.add_argument("--keep-branch", dest="keep_branch", action="store_true",
                       help="브랜치는 그대로 두고 작업 경로만 치운다(바탕에 합쳐졌는지 보지 않는다)")
    parser.add_argument("--changes", metavar="지문",
                        help="--keep-branch 와 함께: 커밋 안 된 변경이 있으면 그 지문(copy-changes 의 tree)이 지금 상태와 "
                             "같을 때만 — 다른 자리에 같은 것을 옮겨 둔 것 — 그 변경을 버리고 치운다")
    opts = parser.parse_args(args)
    if opts.changes and not opts.keep_branch:
        parser.error("--changes 는 --keep-branch 와 함께만 쓴다")
    gone = workspace.close(opts.name, opts.machine, opts.back_to, opts.keep_branch, opts.changes)
    sys.stdout.write(json.dumps(gone, ensure_ascii=False, indent=2) + "\n")
    return 0
