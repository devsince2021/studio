"""fetch <이름> --branch <가지> [--into <받을 가지>] [--machine <기기>] — 그 기기의 그 작업 경로에서 가지 하나를 이 기기의
본 저장소로 가져온다(당기는 방향만). 받을 가지가 이미 있으면 앞으로만 옮기고, 갈라졌으면 바꾸지 않고 taken false."""
import argparse
import json
import sys

from workspace.libs import workspace


def main(args):
    parser = argparse.ArgumentParser(prog="main.py fetch")
    parser.add_argument("name")
    parser.add_argument("--branch", required=True, help="그 작업 경로의 가져올 가지")
    parser.add_argument("--into", help="이 기기의 본 저장소에 둘 가지 이름(안 주면 같은 이름)")
    parser.add_argument("--machine", help="그 작업 경로가 있는 기기(안 주면 지금 기기)")
    opts = parser.parse_args(args)
    done = workspace.fetch(opts.name, opts.branch, opts.into, opts.machine)
    sys.stdout.write(json.dumps(done, ensure_ascii=False, indent=2) + "\n")
    return 0
