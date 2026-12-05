"""prepare --path <자리> [--terminal <프리셋>] --exec-prefix <JSON 배열>
— 그 기기의 그 저장소에서 탭을 열 수 있게 준비한다(프리셋의 prepare — orca 면 저장소 등록, 새로 등록할 때만 바깥 작업 경로 숨김).
이미 됐으면 아무것도 안 한다. 프리셋에 준비 단계가 없으면(tmux) prepared 가 none. 못 하면 멈춘다."""
import argparse
import json
import sys

from worker_thread.libs import runner, thread


def main(args):
    parser = argparse.ArgumentParser(prog="main.py prepare")
    parser.add_argument("--path", required=True, help="그 저장소 안의 자리(절대 경로 — 본 저장소를 거기서 찾는다)")
    parser.add_argument("--terminal", help="터미널 프리셋 이름(안 주면 terminals.json 의 기본값)")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    opts = parser.parse_args(args)
    result = thread.prepare(runner.Runner(runner.parse(opts.exec_prefix)), opts.path, opts.terminal)
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
