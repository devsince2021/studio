"""live --home <Claude 홈> --name <세션 이름> [--cwd <폴더>] --exec-prefix <JSON 배열> — 아무 Claude 홈(에이전트 홈이 아니어도)에서
등록 이름이 그것이고 살아 있는 세션들(플러그인으로 띄우지 않은 세션 찾기). 읽기만 한다."""
import argparse
import json
import sys

from agent_home.libs import runner
from agent_home.libs import sessions


def main(args):
    parser = argparse.ArgumentParser(prog="main.py live")
    parser.add_argument("--home", required=True, help="그 세션의 Claude 홈(CLAUDE_CONFIG_DIR, 절대 경로)")
    parser.add_argument("--name", required=True, help="등록의 name(claude --name 으로 준 이름)")
    parser.add_argument("--cwd", help="주면 등록의 cwd 가 이 폴더(또는 그 아래)인 것만(절대 경로)")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    opts = parser.parse_args(args)
    rows = sessions.named(opts.home, runner.Runner(runner.parse(opts.exec_prefix)), opts.name, opts.cwd)
    result = {"home": opts.home, "name": opts.name, "cwd": opts.cwd, "found": len(rows), "sessions": rows}
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
