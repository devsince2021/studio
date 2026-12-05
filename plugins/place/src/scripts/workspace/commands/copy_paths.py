"""copy-paths <이름> --to <기기> --path <상대 경로>… [--machine <기기>] — 작업 경로 안 자리들(작업 경로 기준 상대 경로, git 이 무시하는
자리도)을 그 기기의 같은 이름 작업 경로의 같은 자리로 복사한다(이쪽은 그대로). 없는 자리는 건너뛰고 결과에 적는다. 저쪽에 이미 있는
파일은 덮지 않는다. 다 옮긴 뒤 양쪽 지문(파일 내용·실행 비트·걸림)이 같아야 한다. 작업 경로 밖(절대 경로·..)·.git 은 거절한다."""
import argparse
import json
import sys

from workspace.libs import workspace


def main(args):
    parser = argparse.ArgumentParser(prog="main.py copy-paths")
    parser.add_argument("name")
    parser.add_argument("--to", required=True, help="받을 기기 — 그 기기의 같은 이름 작업 경로가 열려 있어야 한다")
    parser.add_argument("--path", dest="paths", action="append", required=True,
                        help="옮길 자리(작업 경로 기준 상대 경로, 여러 번)")
    parser.add_argument("--machine", help="보낼 작업 경로의 기기(안 주면 지금 기기)")
    opts = parser.parse_args(args)
    done = workspace.copy_paths(opts.name, opts.to, opts.paths, opts.machine)
    sys.stdout.write(json.dumps(done, ensure_ascii=False, indent=2) + "\n")
    return 0
