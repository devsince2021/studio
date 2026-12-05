"""check <이름> [--machine <기기>] — 닫을 수 있는지 미리 본다(close 와 같은 판정, 아무것도 지우지 않음)."""
import argparse
import json
import sys

from workspace.libs import workspace


def main(args):
    parser = argparse.ArgumentParser(prog="main.py check")
    parser.add_argument("name")
    parser.add_argument("--machine")
    opts = parser.parse_args(args)
    seen = workspace.check(opts.name, opts.machine)
    sys.stdout.write(json.dumps(seen, ensure_ascii=False, indent=2) + "\n")
    return 0
