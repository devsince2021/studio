"""stop <이름> [--machine <기기>] [--force | --cancel] — 하던 일이 끝나길 기다렸다 내린다(기다림 스크립트를 떼어 냄).
--force 는 바로 내리고(SIGTERM), --cancel 은 걸어 둔 기다림을 취소한다(탭은 그대로).
내린 뒤 띄움 스크립트를 끝내고 탭까지 닫는다 — 닫지 못하면 stop 은 성공으로 두고 notices 로 알린다."""
import argparse
import json
import sys

from agent.libs import flow


def parse(prog, args, cancel=True, anchor=False):
    parser = argparse.ArgumentParser(prog=prog)
    parser.add_argument("name")
    parser.add_argument("--machine", help="기기(안 주면 지금 기기)")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--force", action="store_true", help="기다리지 않고 바로 내린다(SIGTERM)")
    if cancel:
        group.add_argument("--cancel", action="store_true", help="걸어 둔 기다림을 취소한다")
    if anchor:
        parser.add_argument("--anchor", help="탭을 걸 Orca 워크트리(이번 띄움의 닻 — 에이전트 기록에 남아 이후 이어 띄우기에서 옛 탭의 워크트리보다 먼저). "
                             "'' 면 기록을 지운다")
    return parser.parse_args(args)


def main(args):
    opts = parse("main.py stop", args)
    got = flow.stop(opts.name, opts.machine, force=opts.force, cancel=opts.cancel)
    sys.stdout.write(json.dumps(got, ensure_ascii=False, indent=2) + "\n")
    return 0
