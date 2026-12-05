"""work --id <세션 id> --folder <작업 경로 폴더> --exec-prefix <JSON 배열> — 그 세션 안에서 아직 도는 일(세션을 내리면 함께 죽는 것):
직계 자식인 백그라운드 셸과 끝나지 않은 하위 에이전트({"home", "id", "running", "shells", "agents"}). 읽기만 한다 — 근거는
libs/sessions.py 의 WORK."""
import argparse
import json
import sys

from agent_home.libs import runner, sessions


def main(args):
    parser = argparse.ArgumentParser(prog="main.py work")
    parser.add_argument("--id", dest="session_id", required=True, help="세션 id(UUID)")
    parser.add_argument("--folder", required=True, help="홈을 둔 작업 경로 폴더(절대 경로)")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    opts = parser.parse_args(args)
    result = sessions.work(opts.folder, runner.Runner(runner.parse(opts.exec_prefix)), opts.session_id)
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
