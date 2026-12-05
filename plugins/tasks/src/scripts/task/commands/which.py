"""which --path <경로> — 그 경로가 어느 작업의 것인가를 JSON 으로(작업이 아니면 task null 과 까닭, 종료 0)."""
import argparse
import json
import sys

from task.libs import work


def main(args):
    parser = argparse.ArgumentParser(prog="main.py which")
    parser.add_argument("--path", required=True)
    opts = parser.parse_args(args)
    sys.stdout.write(json.dumps(work.which(opts.path), ensure_ascii=False, indent=2) + "\n")
    return 0
