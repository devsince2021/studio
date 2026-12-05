"""copy-changes <이름> --to <기기> [--machine <기기>] — 작업 경로의 커밋 안 된 변경(추적 안 된 새 파일 포함, 무시된 파일 제외)을
그 기기의 같은 이름 작업 경로에 옮겨 놓는다(복사 — 이쪽은 그대로). 받는 쪽은 같은 커밋에 깨끗해야 하고, 다 옮긴 뒤 양쪽 지문(지금
상태의 트리 — tree)이 같아야 한다."""
import argparse
import json
import sys

from workspace.libs import workspace


def main(args):
    parser = argparse.ArgumentParser(prog="main.py copy-changes")
    parser.add_argument("name")
    parser.add_argument("--to", required=True, help="받을 기기 — 그 기기의 같은 이름 작업 경로가 같은 커밋에 깨끗하게 열려 있어야 한다")
    parser.add_argument("--machine", help="보낼 작업 경로의 기기(안 주면 지금 기기)")
    opts = parser.parse_args(args)
    done = workspace.copy_changes(opts.name, opts.to, opts.machine)
    sys.stdout.write(json.dumps(done, ensure_ascii=False, indent=2) + "\n")
    return 0
