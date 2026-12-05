"""drop-file <상대 경로> [--machine <기기>] [--made <폴더>] — put-file 이 둔 파일을 치운다. --made 는 그때 put-file 이
새로 만든 맨 위 폴더(결과의 made) — 비었으면 거기까지 rmdir 로 걷는다."""
import argparse
import json
import sys

from workspace.libs import workspace


def main(args):
    parser = argparse.ArgumentParser(prog="main.py drop-file")
    parser.add_argument("path", help="본 저장소 자리 아래의 상대 경로")
    parser.add_argument("--machine", help="그 기기(안 주면 지금 기기)")
    parser.add_argument("--made", help="put-file 이 새로 만든 맨 위 폴더(비었으면 걷는다)")
    opts = parser.parse_args(args)
    done = workspace.drop_file(opts.path, opts.machine, opts.made)
    sys.stdout.write(json.dumps(done, ensure_ascii=False, indent=2) + "\n")
    return 0
