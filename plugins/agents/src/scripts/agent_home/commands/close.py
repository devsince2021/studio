"""close --folder <작업 경로 폴더> --exec-prefix <JSON 배열> — 홈을 치운다. 무시 목록 줄은 그 저장소에 남은 홈이 없을 때만 지운다."""
import argparse
import json
import sys

from agent_home.libs import close, runner


def main(args):
    parser = argparse.ArgumentParser(prog="main.py close")
    parser.add_argument("--folder", required=True, help="홈을 둔 작업 경로 폴더(절대 경로)")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    opts = parser.parse_args(args)
    result = close.close(opts.folder, runner.Runner(runner.parse(opts.exec_prefix)))
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
