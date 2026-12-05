"""show <이름> [--machine <기기>] — 작업 경로의 자리와 있는지 여부를 JSON 으로."""
import argparse
import json
import sys

from workspace.libs import workspace


def main(args):
    parser = argparse.ArgumentParser(prog="main.py show")
    parser.add_argument("name")
    parser.add_argument("--machine")
    opts = parser.parse_args(args)
    seen = workspace.show(opts.name, opts.machine)
    sys.stdout.write(json.dumps(seen, ensure_ascii=False, indent=2) + "\n")
    return 0
