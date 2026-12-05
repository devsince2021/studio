"""show <번호> [--agent <에이전트>] — 요구사항·진행 상태·이력·넘길 일을 한 번에 JSON 으로."""
import argparse
import json
import sys

from task.libs import place, work


def main(args):
    parser = argparse.ArgumentParser(prog="main.py show")
    parser.add_argument("number")
    parser.add_argument("--agent")
    opts = parser.parse_args(args)
    seen = work.show(opts.agent, place.number_arg(opts.number))
    sys.stdout.write(json.dumps(seen, ensure_ascii=False, indent=2) + "\n")
    return 0
