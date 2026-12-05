"""move --folder <작업 폴더> --to <상태> [--passed <검사>…] — 받는 길로만 옮긴다.

길에 검사(gate)가 걸려 있으면 그 이름이 --passed 에 있어야 한다.
"""
import argparse
import json
import sys

from progress.libs import flow


def main(args):
    parser = argparse.ArgumentParser(prog="main.py move")
    parser.add_argument("--folder", required=True)
    parser.add_argument("--to", required=True)
    parser.add_argument("--passed", action="append", default=[])
    opts = parser.parse_args(args)
    seen = flow.move(opts.folder, opts.to, opts.passed)
    sys.stdout.write(json.dumps(seen, ensure_ascii=False, indent=2) + "\n")
    return 0
