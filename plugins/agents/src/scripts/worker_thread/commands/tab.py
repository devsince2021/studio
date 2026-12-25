"""tab {id|close} --handle <손잡이> [--terminal <프리셋>] [--tab-id <탭 id>] --exec-prefix <JSON 배열>
— id: 그 탭의 탭 id(터미널이 되살아나도 그대로인 값)를 묻는다. close: 전에 못 닫은 탭 하나를 셸만 남았으면 닫는다(띄움 스크립트는
건드리지 않는다). 손잡이가 바뀌었으면 --tab-id 로 다시 찾는다. 닫지 못한 까닭은 멈추지 않고 notices 로."""
import argparse
import json
import sys

from worker_thread.libs import runner, thread


def main(args):
    parser = argparse.ArgumentParser(prog="main.py tab")
    parser.add_argument("action", choices=["id", "close"])
    parser.add_argument("--handle", required=True, help="그 탭의 터미널 손잡이")
    parser.add_argument("--terminal", help="그 탭을 연 터미널 프리셋 이름(안 주면 terminals.json 의 기본값)")
    parser.add_argument("--tab-id", help="close: 그 탭의 탭 id — 손잡이가 바뀌었으면 이것으로 다시 찾는다")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    opts = parser.parse_args(args)
    run = runner.Runner(runner.parse(opts.exec_prefix))
    if opts.action == "id":
        result = thread.tab_id_of(run, opts.terminal, opts.handle)
    else:
        result = thread.close_left(run, opts.terminal, opts.handle, opts.tab_id)
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
