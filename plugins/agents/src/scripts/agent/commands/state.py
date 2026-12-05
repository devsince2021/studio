"""state <이름> [--machine <기기>] — 상태 하나(absent·starting·idle·busy·waiting·stopping·unknown)."""
import argparse
import json
import sys

from agent.libs import flow


def main(args):
    parser = argparse.ArgumentParser(prog="main.py state")
    parser.add_argument("name")
    parser.add_argument("--machine", help="기기(안 주면 지금 기기)")
    opts = parser.parse_args(args)
    sys.stdout.write(json.dumps(flow.state(opts.name, opts.machine), ensure_ascii=False, indent=2) + "\n")
    return 0
