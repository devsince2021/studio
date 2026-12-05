"""open <이름> --branch <브랜치> [--base <바탕>] [--machine <기기>] [--as-is] — 작업 경로를 연다.
--as-is 면 그 기기에 이미 있는 가지를 그대로 연다(옮기지 않고, 바탕에 합쳐졌는지 보지 않는다 — 다른 기기에서 보내 온 가지)."""
import argparse
import json
import sys

from workspace.libs import workspace


def main(args):
    parser = argparse.ArgumentParser(prog="main.py open")
    parser.add_argument("name")
    parser.add_argument("--branch", required=True)
    parser.add_argument("--base")
    parser.add_argument("--machine")
    parser.add_argument("--as-is", dest="as_is", action="store_true",
                        help="그 기기에 이미 있는 가지를 그대로 연다(옮기지 않고, 바탕에 합쳐졌는지 보지 않는다) — "
                             "가지가 없거나 다른 작업 경로에 열려 있으면 멈춘다. 바탕은 적기만 한다")
    opts = parser.parse_args(args)
    made = workspace.open_(opts.name, opts.branch, opts.base, opts.machine, opts.as_is)
    sys.stdout.write(json.dumps(made, ensure_ascii=False, indent=2) + "\n")
    return 0
