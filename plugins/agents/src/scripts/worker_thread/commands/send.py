"""send --socket <소켓 경로> --text <글> --from <보내는 쪽> --exec-prefix <JSON 배열>
— 떠 있는 Claude 의 받은 편지함 소켓에 글 한 건을 쓴다. 결과에 msg_id."""
import argparse
import json
import sys

from worker_thread.libs import runner, thread


def main(args):
    parser = argparse.ArgumentParser(prog="main.py send")
    parser.add_argument("--socket", required=True, help="받는 Claude 의 받은 편지함 소켓 경로")
    parser.add_argument("--text", required=True, help="보낼 글")
    parser.add_argument("--from", dest="sender", required=True, help="보내는 쪽 이름")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    opts = parser.parse_args(args)
    result = thread.send(runner.Runner(runner.parse(opts.exec_prefix)), opts.socket, opts.text, opts.sender)
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
