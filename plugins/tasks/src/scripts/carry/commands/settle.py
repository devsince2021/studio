"""settle --folder <작업 폴더> --number <N> --state taken|dropped --reason <근거> — open 인 줄만 정한다."""
import argparse
import json
import sys

from carry.libs import table


def main(args):
    parser = argparse.ArgumentParser(prog="main.py settle")
    parser.add_argument("--folder", required=True)
    parser.add_argument("--number", type=int, required=True)
    parser.add_argument("--state", required=True)
    parser.add_argument("--reason", required=True)
    opts = parser.parse_args(args)
    seen = table.settle(opts.folder, opts.number, opts.state, opts.reason)
    sys.stdout.write(json.dumps(seen, ensure_ascii=False, indent=2) + "\n")
    return 0
