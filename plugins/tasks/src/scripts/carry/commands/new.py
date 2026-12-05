"""new --folder <작업 폴더> — 빈 carry.md(표 머리만)를 만든다. 이미 있으면 멈춘다."""
import argparse
import json
import sys

from carry.libs import table


def main(args):
    parser = argparse.ArgumentParser(prog="main.py new")
    parser.add_argument("--folder", required=True)
    opts = parser.parse_args(args)
    seen = table.new(opts.folder)
    sys.stdout.write(json.dumps(seen, ensure_ascii=False, indent=2) + "\n")
    return 0
