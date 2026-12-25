"""terminal {put,get,remove} --id <세션 id> [--terminal <프리셋 이름> --handle <손잡이> [--tab-id <탭 id>]] --folder <작업 경로 폴더>
--exec-prefix <JSON 배열> — 그 세션을 띄운 터미널 정보를 홈에 맡겨 두고, 읽고, 지운다."""
import argparse
import json
import sys

from agent_home.libs import records, runner


def main(args):
    parser = argparse.ArgumentParser(prog="main.py terminal")
    parser.add_argument("action", choices=["put", "get", "remove"])
    parser.add_argument("--id", dest="session_id", required=True, help="세션 id(UUID)")
    parser.add_argument("--terminal", help="put: 터미널 프리셋 이름")
    parser.add_argument("--handle", help="put: 터미널 손잡이")
    parser.add_argument("--tab-id", help="put: 터미널이 되살아나도 그대로인 탭 id(있으면)")
    parser.add_argument("--folder", required=True, help="홈을 둔 작업 경로 폴더(절대 경로)")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    opts = parser.parse_args(args)
    run = runner.Runner(runner.parse(opts.exec_prefix))
    if opts.action == "put":
        if opts.terminal is None or opts.handle is None:
            parser.error("put 에는 --terminal 과 --handle 이 있어야 한다")
        result = records.put_terminal(opts.folder, run, opts.session_id, opts.terminal, opts.handle, opts.tab_id)
    elif opts.action == "get":
        result = records.get(opts.folder, run, opts.session_id, "terminal")
    else:
        result = records.remove(opts.folder, run, opts.session_id, "terminal")
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
