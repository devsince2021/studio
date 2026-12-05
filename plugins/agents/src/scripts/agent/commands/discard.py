"""discard <이름> [--machine <기기>] — absent 일 때만: 작업 경로를 닫을 수 있는지 먼저 보고 → 탭 닫기 → 홈 치우기 →
작업 경로 닫기. 강제 길은 없다(합쳐지지 않은 브랜치는 지우지 않는다)."""
import argparse
import json
import sys

from agent.libs import flow


def main(args):
    parser = argparse.ArgumentParser(prog="main.py discard")
    parser.add_argument("name")
    parser.add_argument("--machine", help="기기(안 주면 지금 기기)")
    opts = parser.parse_args(args)
    got = flow.discard_named(opts.name, opts.machine)
    sys.stdout.write(json.dumps(got, ensure_ascii=False, indent=2) + "\n")
    return 0
