"""note <번호> <글> [--agent <에이전트>] — 이력에 한 줄."""
import argparse
import json
import sys

from task.libs import place, work


def main(args):
    parser = argparse.ArgumentParser(prog="main.py note")
    parser.add_argument("number")
    parser.add_argument("text")
    parser.add_argument("--agent")
    opts = parser.parse_args(args)
    seen = work.note(opts.agent, place.number_arg(opts.number), opts.text)
    sys.stdout.write(json.dumps(seen, ensure_ascii=False, indent=2) + "\n")
    return 0
