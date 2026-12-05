"""transcript --id <세션 id> --folder <작업 경로 폴더> --exec-prefix <JSON 배열> — 그 세션의 대화 기록이 홈에 있는가
(이을 대화가 있는가). 자리는 <홈>/projects/<아무 폴더>/<세션 id>.jsonl — 폴더 이름에 기대지 않고 세션 id 로 찾는다. 읽기만 한다."""
import argparse
import json
import sys

from agent_home.libs import runner, sessions


def main(args):
    parser = argparse.ArgumentParser(prog="main.py transcript")
    parser.add_argument("--id", dest="session_id", required=True, help="세션 id(UUID)")
    parser.add_argument("--folder", required=True, help="홈을 둔 작업 경로 폴더(절대 경로)")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    opts = parser.parse_args(args)
    result = sessions.transcript(opts.folder, runner.Runner(runner.parse(opts.exec_prefix)), opts.session_id)
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
