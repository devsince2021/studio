"""info <이름> [--machine <기기>] — 기기·작업 경로·브랜치·홈·세션 id·탭·토큰 이름(값은 아니다)."""
import argparse
import json
import sys

from agent.libs import flow


def main(args):
    parser = argparse.ArgumentParser(prog="main.py info")
    parser.add_argument("name")
    parser.add_argument("--machine", help="기기(안 주면 지금 기기)")
    opts = parser.parse_args(args)
    sys.stdout.write(json.dumps(flow.info(opts.name, opts.machine), ensure_ascii=False, indent=2) + "\n")
    return 0
