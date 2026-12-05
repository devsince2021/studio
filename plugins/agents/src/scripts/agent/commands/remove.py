"""remove <이름> [--machine <기기>] [--force] — stop → absent 확인 → discard. 한 번 부르면 끝까지 간다
(기본은 기다림 스크립트가 뒤 일을 이어서 한다). --force 는 stop 부분에만."""
import json
import sys

from agent.commands.stop import parse
from agent.libs import flow


def main(args):
    opts = parse("main.py remove", args, cancel=False)
    got = flow.stop(opts.name, opts.machine, force=opts.force, then="remove")
    sys.stdout.write(json.dumps(got, ensure_ascii=False, indent=2) + "\n")
    return 0
