"""move <번호> <상태> [--agent <에이전트>] — 받는 길로만 옮기고 이력에 한 줄."""
import argparse
import json
import sys

from task.libs import place, work


def main(args):
    parser = argparse.ArgumentParser(prog="main.py move")
    parser.add_argument("number")
    parser.add_argument("state")
    parser.add_argument("--agent")
    opts = parser.parse_args(args)
    seen = work.move(opts.agent, place.number_arg(opts.number), opts.state)
    sys.stdout.write(json.dumps(seen, ensure_ascii=False, indent=2) + "\n")
    return 0
