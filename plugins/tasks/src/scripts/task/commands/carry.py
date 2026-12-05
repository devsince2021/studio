"""carry <번호> <글> [--to <받는 쪽>] [--agent <에이전트>] — 넘길 일을 open 으로 남기고 이력에 한 줄."""
import argparse
import json
import sys

from task.libs import place, work


def main(args):
    parser = argparse.ArgumentParser(prog="main.py carry")
    parser.add_argument("number")
    parser.add_argument("text")
    parser.add_argument("--to")
    parser.add_argument("--agent")
    opts = parser.parse_args(args)
    seen = work.carry(opts.agent, place.number_arg(opts.number), opts.text, opts.to)
    sys.stdout.write(json.dumps(seen, ensure_ascii=False, indent=2) + "\n")
    return 0
