"""talks --folder <작업 경로 폴더> --exec-prefix <JSON 배열> [--home <홈>] [--cwd <작업 경로 안 폴더>] — 이 작업 경로(--cwd 면 그
하위 폴더 — Claude 를 띄운 자리)의 대화 기록들(새것부터). 읽기만 한다."""
import argparse
import json
import sys

from agent_home.libs import runner, talks


def main(args):
    parser = argparse.ArgumentParser(prog="main.py talks")
    parser.add_argument("--folder", required=True, help="홈을 둔 작업 경로 폴더(절대 경로)")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    parser.add_argument("--cwd", help="대화 기록 열쇠를 이 폴더(작업 경로 안, 절대 경로)로 — 하위 폴더에서 띄운 세션")
    opts = parser.parse_args(args)
    result = talks.talks(opts.folder, runner.Runner(runner.parse(opts.exec_prefix)), opts.cwd)
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
