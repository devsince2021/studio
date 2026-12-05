"""env {get,put} [--pair <이름=값>]… --folder <작업 경로 폴더> --exec-prefix <JSON 배열>
— 에이전트에 늘 더할 환경(<홈>/records/env.json, 0600)을 읽고(get) 준 이름만 바꿔 쓴다(put). 뜻은 모르고 맡아 두기만 한다."""
import argparse
import json
import sys

from agent_home.libs import env, runner


def main(args):
    parser = argparse.ArgumentParser(prog="main.py env")
    parser.add_argument("action", choices=["get", "put"])
    parser.add_argument("--pair", action="append", default=[], metavar="이름=값", help="put: 바꿀 이름=값(되풀이)")
    parser.add_argument("--folder", required=True, help="홈을 둔 작업 경로 폴더(절대 경로)")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    opts = parser.parse_args(args)
    book = env.Env(opts.folder, runner.Runner(runner.parse(opts.exec_prefix)))
    if opts.action == "get":
        if opts.pair:
            parser.error("get 에는 --pair 를 주지 않는다")
        result = {"env": book.get()}
    else:
        if not opts.pair:
            parser.error("put 에는 --pair 가 있어야 한다")
        result = {"env": book.put(env.parse(opts.pair))}
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
