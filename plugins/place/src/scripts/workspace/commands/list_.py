"""list [--machine <기기>] — 그 기기의 본 저장소에 걸린 작업 경로(<path>/<repo>-<이름>)의 이름들을 JSON 으로."""
import argparse
import json
import sys

from workspace.libs import workspace


def main(args):
    parser = argparse.ArgumentParser(prog="main.py list")
    parser.add_argument("--machine")
    opts = parser.parse_args(args)
    seen = workspace.list_(opts.machine)
    sys.stdout.write(json.dumps(seen, ensure_ascii=False, indent=2) + "\n")
    return 0
