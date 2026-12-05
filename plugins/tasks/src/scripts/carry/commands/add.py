"""add --folder <작업 폴더> --text <글> [--to <받는 쪽>] — 넘길 일을 open 으로 남긴다."""
import argparse
import json
import sys

from carry.libs import table


def main(args):
    parser = argparse.ArgumentParser(prog="main.py add")
    parser.add_argument("--folder", required=True)
    parser.add_argument("--text", required=True)
    parser.add_argument("--to")
    opts = parser.parse_args(args)
    seen = table.add(opts.folder, opts.text, opts.to)
    sys.stdout.write(json.dumps(seen, ensure_ascii=False, indent=2) + "\n")
    return 0
