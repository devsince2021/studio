"""records --folder <작업 경로 폴더> --exec-prefix <JSON 배열> — 기록이 있는 세션 id 들과 각각 무엇이 적혀 있는지."""
import argparse
import json
import sys

from agent_home.libs import records, runner


def main(args):
    parser = argparse.ArgumentParser(prog="main.py records")
    parser.add_argument("--folder", required=True, help="홈을 둔 작업 경로 폴더(절대 경로)")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    opts = parser.parse_args(args)
    result = records.all_(opts.folder, runner.Runner(runner.parse(opts.exec_prefix)))
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
