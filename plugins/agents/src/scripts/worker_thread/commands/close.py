"""close --home <홈> --session-id <UUID> [--terminal <프리셋>] [--handle <손잡이> [--tab-id <탭 id>]] --exec-prefix <JSON 배열>
— 그 세션의 띄움 스크립트를 끝내고(SIGTERM) 띄움 자리를 걷은 뒤, 손잡이가 있으면 프리셋의 close 로 탭을 닫는다."""
import argparse
import json
import sys

from worker_thread.libs import runner, thread


def main(args):
    parser = argparse.ArgumentParser(prog="main.py close")
    parser.add_argument("--home", required=True, help="Claude 홈(띄울 때 준 값)")
    parser.add_argument("--session-id", required=True, help="세션 id(UUID, 띄울 때 준 값)")
    parser.add_argument("--terminal", help="띄울 때 쓴 터미널 프리셋 이름(안 주면 terminals.json 의 기본값)")
    parser.add_argument("--handle", help="띄울 때 받은 터미널 손잡이")
    parser.add_argument("--tab-id", help="그 탭의 탭 id(start·resume 결과의 tab_id) — 손잡이가 바뀌었으면 이것으로 다시 찾는다")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    opts = parser.parse_args(args)
    result = thread.close(runner.Runner(runner.parse(opts.exec_prefix)), opts.home, opts.session_id,
                          opts.terminal, opts.handle, tab_id=opts.tab_id)
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
