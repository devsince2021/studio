"""anchor --path <후보> [--path <후보> …] [--handle <옛 탭 손잡이>] [--terminal <프리셋>] --exec-prefix <JSON 배열>
— 탭을 걸 자리 고르기. 후보를 차례로 보고, 그 git 꼭대기가 터미널에 보이는 자리(orca: Orca 사이드바의 워크트리)인
첫 것을 anchor 로 돌려준다. --handle 이면 그 탭이 걸린 자리를 맨 앞 후보로(이어 띄울 때 옛 탭의 워크트리를 잇게). 아무것도 아니면 anchor 는 null(멈출지는 부르는 쪽이 정한다).
프리셋이 닻을 쓰지 않으면(tmux) needed 가 false 이고 첫 후보를 그대로 돌려준다."""
import argparse
import json
import sys

from worker_thread.libs import runner, thread


def main(args):
    parser = argparse.ArgumentParser(prog="main.py anchor")
    parser.add_argument("--path", action="append", default=[], help="닻 후보(절대 경로, 차례대로 본다)")
    parser.add_argument("--handle", help="옛 탭의 손잡이 — 그 탭이 걸린 자리를 맨 앞 후보로")
    parser.add_argument("--terminal", help="터미널 프리셋 이름(안 주면 terminals.json 의 기본값)")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    opts = parser.parse_args(args)
    result = thread.anchor(runner.Runner(runner.parse(opts.exec_prefix)), opts.path, opts.terminal, opts.handle)
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
