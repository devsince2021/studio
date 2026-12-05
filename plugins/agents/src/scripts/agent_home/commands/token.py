"""token {put,get,remove} --id <세션 id> [--name <토큰 이름>] --folder <작업 경로 폴더> --exec-prefix <JSON 배열>
— 그 세션을 띄울 때 쓴 토큰의 이름(값이 아니다)을 홈에 맡겨 두고, 읽고, 지운다."""
import argparse
import json
import sys

from agent_home.libs import records, runner


def main(args):
    parser = argparse.ArgumentParser(prog="main.py token")
    parser.add_argument("action", choices=["put", "get", "remove"])
    parser.add_argument("--id", dest="session_id", required=True, help="세션 id(UUID)")
    parser.add_argument("--name", help="put: 토큰의 이름(값이 아니다)")
    parser.add_argument("--folder", required=True, help="홈을 둔 작업 경로 폴더(절대 경로)")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    opts = parser.parse_args(args)
    run = runner.Runner(runner.parse(opts.exec_prefix))
    if opts.action == "put":
        if opts.name is None:
            parser.error("put 에는 --name 이 있어야 한다")
        result = records.put_token(opts.folder, run, opts.session_id, opts.name)
    elif opts.action == "get":
        result = records.get(opts.folder, run, opts.session_id, "token")
    else:
        result = records.remove(opts.folder, run, opts.session_id, "token")
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
