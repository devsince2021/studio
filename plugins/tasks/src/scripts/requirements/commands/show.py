"""show --folder <작업 폴더> — 요구사항 글과 꼴 검사 결과를 JSON 으로."""
import argparse
import json
import sys

from requirements.libs import form


def main(args):
    parser = argparse.ArgumentParser(prog="main.py show")
    parser.add_argument("--folder", required=True)
    opts = parser.parse_args(args)
    seen = form.check(opts.folder)
    seen["text"] = form.read(opts.folder)[1]
    sys.stdout.write(json.dumps(seen, ensure_ascii=False, indent=2) + "\n")
    return 0
