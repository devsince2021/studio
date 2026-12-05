"""open-tool --id <세션 id> --folder <작업 경로 폴더> --exec-prefix <JSON 배열> — 그 세션의 대화 기록 끝에 아직 답이 없는 도구
부름이 있으면 그 이름({"home", "id", "tool"}, 없으면 tool null). 확인 창(AskUserQuestion·권한 묻기)이 무슨 도구 때문에 떴는지 — 읽기만 한다."""
import argparse
import json
import sys

from agent_home.libs import runner, sessions


def main(args):
    parser = argparse.ArgumentParser(prog="main.py open-tool")
    parser.add_argument("--id", dest="session_id", required=True, help="세션 id(UUID)")
    parser.add_argument("--folder", required=True, help="홈을 둔 작업 경로 폴더(절대 경로)")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    opts = parser.parse_args(args)
    result = sessions.open_tool(opts.folder, runner.Runner(runner.parse(opts.exec_prefix)), opts.session_id)
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
