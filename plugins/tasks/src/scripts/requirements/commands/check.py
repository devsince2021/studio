"""check --folder <작업 폴더> — 꼴 검사. 꼴이 틀려도 종료 코드는 0, 판정은 JSON 의 ok."""
import argparse
import json
import sys

from requirements.libs import form


def main(args):
    parser = argparse.ArgumentParser(prog="main.py check")
    parser.add_argument("--folder", required=True)
    opts = parser.parse_args(args)
    sys.stdout.write(json.dumps(form.check(opts.folder), ensure_ascii=False, indent=2) + "\n")
    return 0
