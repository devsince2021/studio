"""send --branch <가지> [--into <받을 가지>] [--machine <기기>] [--from <기기>] — 이 기기(--from 이면 그 기기)의 본 저장소의 가지
하나를 그 기기의 본 저장소로 보낸다(fetch 의 반대 방향). 받을 가지가 이미 있으면 앞으로만 옮기고, 갈라졌으면 바꾸지 않고 taken false."""
import argparse
import json
import sys

from workspace.libs import workspace


def main(args):
    parser = argparse.ArgumentParser(prog="main.py send")
    parser.add_argument("--branch", required=True, help="보낼 쪽 본 저장소에서 보낼 가지")
    parser.add_argument("--into", help="그 기기의 본 저장소에 둘 가지 이름(안 주면 같은 이름)")
    parser.add_argument("--machine", help="받을 기기(안 주면 지금 기기)")
    parser.add_argument("--from", dest="source", help="보낼 기기(안 주면 지금 기기) — 그 기기의 본 저장소의 가지를 보낸다")
    opts = parser.parse_args(args)
    done = workspace.send(opts.branch, opts.into, opts.machine, opts.source)
    sys.stdout.write(json.dumps(done, ensure_ascii=False, indent=2) + "\n")
    return 0
