"""add --folder <작업 폴더> --text <글> — 이력에 한 줄 덧붙인다(글은 한 줄)."""
import argparse
import json
import sys

from history.libs import log


def main(args):
    parser = argparse.ArgumentParser(prog="main.py add")
    parser.add_argument("--folder", required=True)
    parser.add_argument("--text", required=True)
    opts = parser.parse_args(args)
    seen = log.add(opts.folder, opts.text)
    sys.stdout.write(json.dumps(seen, ensure_ascii=False, indent=2) + "\n")
    return 0
