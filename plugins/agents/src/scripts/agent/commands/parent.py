"""parent <이름> [--machine <기기>] [--set <부모>] — 그 에이전트의 부모 기록(hierarchy)을 본다. --set 이면 부모를 적는다(이미 있는
에이전트에 소급하거나 바꾸기 — 부모는 플러그인 에이전트 이름 또는 세팅 agents.agent.sessions 의 이름). 결과 {"name", "machine",
"parent", "file"}(--set 이면 "replaced" — 바꾼 옛 것 또는 null)."""
import argparse
import json
import sys

from agent.libs import parent


def main(args):
    parser = argparse.ArgumentParser(prog="main.py parent")
    parser.add_argument("name")
    parser.add_argument("--machine", help="그 에이전트의 기기(안 주면 지금 기기)")
    parser.add_argument("--set", dest="to", metavar="부모", help="적을 부모")
    opts = parser.parse_args(args)
    got = parent.set_(opts.name, opts.to, opts.machine) if opts.to is not None else parent.show(opts.name, opts.machine)
    sys.stdout.write(json.dumps(got, ensure_ascii=False, indent=2) + "\n")
    return 0
