"""show --folder <작업 폴더> — 넘길 일 목록을 JSON 으로."""
import argparse
import json
import sys

from carry.libs import table


def main(args):
    parser = argparse.ArgumentParser(prog="main.py show")
    parser.add_argument("--folder", required=True)
    opts = parser.parse_args(args)
    seen = table.show(opts.folder)
    sys.stdout.write(json.dumps(seen, ensure_ascii=False, indent=2) + "\n")
    return 0
