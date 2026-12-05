"""state {get,put,remove} [--id <세션 id>] [--state <starting|stopping>] [--pid <프로세스 번호>] [--pid-exec-prefix <JSON 배열>]
[--what <낱말>] [--note <한 줄>]
--folder <작업 경로 폴더> --exec-prefix <JSON 배열>
— get: Claude 의 상태와 우리의 상태를 합친 홈의 상태(absent·starting·idle·busy·waiting·stopping·unknown).
  put·remove: 우리의 상태만 적고 지운다(Claude 의 상태는 Claude 가 적는 사실이라 받지 않는다).
  --pid-exec-prefix: --pid 의 프로세스가 홈과 다른 기기에서 돌 때, 그 기기의 실행 앞머리(살았는지 거기서 본다).
  --what: 그 표시를 남긴 쪽이 무엇을 하려는지 한 낱말(맡아 두기만 한다 — get 의 ours.what)."""
import argparse
import json
import sys

from agent_home.libs import config, records, runner, status


def main(args):
    parser = argparse.ArgumentParser(prog="main.py state")
    parser.add_argument("action", choices=["get", "put", "remove"])
    parser.add_argument("--id", dest="session_id",
                        help="세션 id(UUID) — get 은 선택(주면 그 세션), put·remove 는 꼭")
    parser.add_argument("--state", help="put: 우리의 상태(규칙 파일 combine 의 열쇠: starting·stopping)")
    parser.add_argument("--pid", type=int, help="put: 그 일을 맡아 뒤에서 도는 프로세스 번호(선택)")
    parser.add_argument("--pid-exec-prefix",
                        help="put: 그 프로세스가 도는 기기의 실행 앞머리(JSON 배열, 안 주면 --exec-prefix 의 기기)")
    parser.add_argument("--what", help="put: 그 표시를 남긴 쪽이 무엇을 하려는지 한 낱말(선택, 맡아 두기만 한다)")
    parser.add_argument("--note", help="put: 그 표시에 붙여 둘 한 줄(선택, 맡아 두기만 한다 — get 의 ours.note)")
    parser.add_argument("--folder", required=True, help="홈을 둔 작업 경로 폴더(절대 경로)")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    opts = parser.parse_args(args)
    run = runner.Runner(runner.parse(opts.exec_prefix))
    if opts.action == "get":
        if opts.state is not None or opts.pid is not None or opts.pid_exec_prefix is not None \
                or opts.what is not None or opts.note is not None:
            parser.error("get 에는 --state·--pid·--pid-exec-prefix·--what·--note 를 주지 않는다")
        result = status.get(opts.folder, run, opts.session_id)
    else:
        if opts.session_id is None:
            parser.error("%s 에는 --id 가 있어야 한다" % opts.action)
        if opts.action == "put":
            if opts.state is None:
                parser.error("put 에는 --state 가 있어야 한다")
            if opts.pid_exec_prefix is not None and opts.pid is None:
                parser.error("--pid-exec-prefix 는 --pid 와 함께 준다")
            pid_exec = runner.parse(opts.pid_exec_prefix) if opts.pid_exec_prefix is not None else None
            result = records.put_state(opts.folder, run, opts.session_id, opts.state, opts.pid,
                                       config.combine_rules(), pid_exec, opts.what, opts.note)
        else:
            result = records.remove(opts.folder, run, opts.session_id, "state")
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
