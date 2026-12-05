"""fetch <이름> [--branch <가지>] [--as <받을 이름>] [--machine <기기>] — 자식 에이전트의 작업 가지를 부모 자리(지금 기기의
본 저장소)로 받는다. 기본 가지는 그 작업 경로에 열린 가지, 받을 이름은 같은 이름. 같은 자리면 그 가지의 지금 커밋만 돌려준다.
받을 이름의 가지가 이미 있고 갈라졌으면 덮어쓰지 않고 멈춘다(강제 갱신 없음)."""
import argparse
import json
import sys

from agent.libs import flow


def main(args):
    parser = argparse.ArgumentParser(prog="main.py fetch")
    parser.add_argument("name")
    parser.add_argument("--branch", help="받을 자식의 가지(안 주면 그 작업 경로에 열린 가지)")
    parser.add_argument("--as", dest="as_name", help="부모 자리에 둘 가지 이름(안 주면 같은 이름)")
    parser.add_argument("--machine", help="자식이 있는 기기(안 주면 지금 기기)")
    opts = parser.parse_args(args)
    got = flow.fetch(opts.name, opts.branch, opts.as_name, opts.machine)
    sys.stdout.write(json.dumps(got, ensure_ascii=False, indent=2) + "\n")
    return 0
