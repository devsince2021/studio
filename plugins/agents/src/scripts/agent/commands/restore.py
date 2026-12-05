"""restore <이름> [--machine <기기>] — 그 기기(안 주면 지금 기기)의 백업에서 대화와 설정만 꺼내 새 홈으로 같은 대화를 이어 띄운다
(백업한 홈을 그대로 다시 쓰지 않는다 — 그때의 프로세스 번호·살핌 기록 등은 가져오지 않는다). 작업 경로가 없으면 백업에 적힌 가지를
그대로 연다. 홈이 이미 있으면 멈춘다. 백업은 그대로 둔다."""
import argparse
import json
import sys

from agent.libs import flow


def main(args):
    parser = argparse.ArgumentParser(prog="main.py restore")
    parser.add_argument("name")
    parser.add_argument("--machine", help="백업이 있는 기기(안 주면 지금 기기)")
    opts = parser.parse_args(args)
    got = flow.restore(opts.name, opts.machine)
    sys.stdout.write(json.dumps(got, ensure_ascii=False, indent=2) + "\n")
    return 0
