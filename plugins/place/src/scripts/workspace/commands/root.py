"""root [--machine <기기>] [--create] — 그 기기의 본 저장소 자리와 실행 앞머리를 JSON 으로. --create 면 없을 때 빈 저장소를 만들고
원격 주소(project 의 origin)를 적어만 둔다."""
import argparse
import json
import sys

from workspace.libs import workspace


def main(args):
    parser = argparse.ArgumentParser(prog="main.py root")
    parser.add_argument("--machine", help="그 기기(안 주면 지금 기기)")
    parser.add_argument("--create", action="store_true",
                        help="본 저장소가 없으면 빈 저장소를 만들고 원격 origin 주소를 적어 둔다(받아 오지 않는다)")
    opts = parser.parse_args(args)
    seen = workspace.root_(opts.machine, opts.create)
    sys.stdout.write(json.dumps(seen, ensure_ascii=False, indent=2) + "\n")
    return 0
