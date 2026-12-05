"""new --folder <작업 폴더> — requirements.md 틀을 만든다. 이미 있으면 멈춘다."""
import argparse
import json
import sys

from requirements.libs import form


def main(args):
    parser = argparse.ArgumentParser(prog="main.py new")
    parser.add_argument("--folder", required=True)
    opts = parser.parse_args(args)
    sys.stdout.write(json.dumps(form.new(opts.folder), ensure_ascii=False, indent=2) + "\n")
    return 0
