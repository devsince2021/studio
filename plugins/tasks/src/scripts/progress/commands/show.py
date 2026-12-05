"""show --folder <작업 폴더> — 지금 진행 상태를 JSON 으로."""
import argparse
import json
import sys

from progress.libs import flow


def main(args):
    parser = argparse.ArgumentParser(prog="main.py show")
    parser.add_argument("--folder", required=True)
    opts = parser.parse_args(args)
    seen = {"state": flow.state(opts.folder)}
    sys.stdout.write(json.dumps(seen, ensure_ascii=False, indent=2) + "\n")
    return 0
