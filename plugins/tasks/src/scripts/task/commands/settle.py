"""settle <번호> <넘길 일 번호> taken|dropped <근거> [--agent <에이전트>] — open 인 넘길 일을 정하고 이력에 한 줄."""
import argparse
import json
import sys

from task.libs import place, work


def main(args):
    parser = argparse.ArgumentParser(prog="main.py settle")
    parser.add_argument("number")
    parser.add_argument("carry")
    parser.add_argument("state", choices=["taken", "dropped"])
    parser.add_argument("reason")
    parser.add_argument("--agent")
    opts = parser.parse_args(args)
    seen = work.settle(opts.agent, place.number_arg(opts.number), place.number_arg(opts.carry),
                       opts.state, opts.reason)
    sys.stdout.write(json.dumps(seen, ensure_ascii=False, indent=2) + "\n")
    return 0
