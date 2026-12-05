"""put-file <상대 경로> --from <이 기기의 파일> [--machine <기기>] [--replace] — 그 기기의 본 저장소 자리 아래 그 경로에 파일
하나를 그대로 둔다(내용은 보지 않는다). 이미 있으면 두지 않고 put false(내용이 같으면 same true). --replace 면 내용이 다를 때 옛 것을
같은 폴더에 백업 하나로 남기고 덮는다(replaced true, backup). 둔 파일·백업은 주인만 읽고 쓰게(0600), 새로 만든 폴더도 주인만(0700)."""
import argparse
import json
import sys

from workspace.libs import workspace


def main(args):
    parser = argparse.ArgumentParser(prog="main.py put-file")
    parser.add_argument("path", help="본 저장소 자리 아래의 상대 경로")
    parser.add_argument("--from", dest="source", required=True, help="이 기기에 있는, 둘 파일")
    parser.add_argument("--machine", help="둘 기기(안 주면 지금 기기)")
    parser.add_argument("--replace", action="store_true", help="이미 있고 내용이 다르면 옛 것을 백업 하나로 남기고 덮는다")
    opts = parser.parse_args(args)
    done = workspace.put_file(opts.path, opts.source, opts.machine, opts.replace)
    sys.stdout.write(json.dumps(done, ensure_ascii=False, indent=2) + "\n")
    return 0
