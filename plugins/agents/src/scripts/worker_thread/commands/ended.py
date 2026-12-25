"""ended --home <홈> --session-id <UUID> --exec-prefix <JSON 배열>
— 그 세션의 Claude 가 탭이 살아 있는 채 끝났으면 그 종료 코드, 모르면 null."""
import argparse
import json
import sys

from worker_thread.libs import runner, thread


def main(args):
    parser = argparse.ArgumentParser(prog="main.py ended")
    parser.add_argument("--home", required=True, help="Claude 홈(띄울 때 준 값)")
    parser.add_argument("--session-id", required=True, help="세션 id(UUID, 띄울 때 준 값)")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    opts = parser.parse_args(args)
    result = thread.ended(runner.Runner(runner.parse(opts.exec_prefix)), opts.home, opts.session_id)
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
