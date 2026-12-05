"""init --folder <작업 폴더> — 진행 상태를 처음 값(open)으로 둔다. 이미 있으면 멈춘다."""
import argparse
import json
import sys

from progress.libs import flow


def main(args):
    parser = argparse.ArgumentParser(prog="main.py init")
    parser.add_argument("--folder", required=True)
    opts = parser.parse_args(args)
    seen = flow.init(opts.folder)
    sys.stdout.write(json.dumps(seen, ensure_ascii=False, indent=2) + "\n")
    return 0
