"""result {put,get,remove,told} --id <세션 id> [--what <한 일> --outcome <done|failed|cancelled> [--detail <한 줄>]
[--handoff <JSON 객체>]]
--folder <작업 경로 폴더> --exec-prefix <JSON 배열> — 뒤에서 한 일의 결과를 그 세션의 기록에 맡겨 두고, 읽고, 지운다.
told 는 그 결과를 알렸다고 적는다(결과에 "told": true — 다음 put 이 지운다)."""
import argparse
import json
import sys

from agent_home.libs import records, runner


def main(args):
    parser = argparse.ArgumentParser(prog="main.py result")
    parser.add_argument("action", choices=["put", "get", "remove", "told"])
    parser.add_argument("--id", dest="session_id", required=True, help="세션 id(UUID)")
    parser.add_argument("--what", help="put: 한 일(예: stop)")
    parser.add_argument("--outcome", help="put: done·failed·cancelled")
    parser.add_argument("--detail", help="put: 한 줄 설명(선택)")
    parser.add_argument("--handoff", help="put: 교대 직전 인계 걸음의 결과(JSON 객체, 선택 — 맡아 두기만 한다)")
    parser.add_argument("--folder", required=True, help="홈을 둔 작업 경로 폴더(절대 경로)")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    opts = parser.parse_args(args)
    run = runner.Runner(runner.parse(opts.exec_prefix))
    if opts.action == "put":
        if opts.what is None or opts.outcome is None:
            parser.error("put 에는 --what 과 --outcome 이 있어야 한다")
        result = records.put_result(opts.folder, run, opts.session_id, opts.what, opts.outcome, opts.detail,
                                    opts.handoff)
    elif opts.action == "get":
        result = records.get(opts.folder, run, opts.session_id, "result")
    elif opts.action == "told":
        result = records.told(opts.folder, run, opts.session_id)
    else:
        result = records.remove(opts.folder, run, opts.session_id, "result")
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
