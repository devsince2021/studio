"""meta [--id <세션 id>] --folder <작업 경로 폴더> --exec-prefix <JSON 배열> — 그 홈으로 지금 떠 있는 Claude 가 누구이고 어디에 닿는지."""
import argparse
import json
import sys

from agent_home.libs import runner
from agent_home.libs import sessions


def main(args):
    parser = argparse.ArgumentParser(prog="main.py meta")
    parser.add_argument("--id", dest="session_id",
                        help="세션 id(UUID) — 주면 살아 있는 것 가운데 그 세션만 고른다")
    parser.add_argument("--folder", required=True, help="홈을 둘 작업 경로 폴더(절대 경로)")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    opts = parser.parse_args(args)
    result = sessions.meta(opts.folder, runner.Runner(runner.parse(opts.exec_prefix)),
                           opts.session_id)
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
