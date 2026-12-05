"""path --folder <작업 폴더> --to <상태> — 지금 상태에서 그 상태로 가는 길이 되는지와 거칠 검사.

되지 않는 길이어도 종료 코드는 0, 판정은 JSON 의 allowed.
"""
import argparse
import json
import sys

from progress.libs import flow


def main(args):
    parser = argparse.ArgumentParser(prog="main.py path")
    parser.add_argument("--folder", required=True)
    parser.add_argument("--to", required=True)
    opts = parser.parse_args(args)
    seen = flow.path(opts.folder, opts.to)
    sys.stdout.write(json.dumps(seen, ensure_ascii=False, indent=2) + "\n")
    return 0
