"""list [--agent <에이전트>] — 자기 폴더의 작업 목록과 open 인 넘길 일 모음을 JSON 으로."""
import argparse
import json
import sys

from task.libs import work


def main(args):
    parser = argparse.ArgumentParser(prog="main.py list")
    parser.add_argument("--agent")
    opts = parser.parse_args(args)
    sys.stdout.write(json.dumps(work.list_(opts.agent), ensure_ascii=False, indent=2) + "\n")
    return 0
