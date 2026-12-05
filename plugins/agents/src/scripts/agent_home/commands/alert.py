"""alert {put,get,remove} --id <세션 id> [--kind <종류>] [--since <글> --count <수>] --folder <작업 경로 폴더> --exec-prefix <JSON 배열>
— 알린 것의 기록을 그 세션의 기록에 맡아 두고, 읽고, 지운다: 같은 일(since — 그 일이 시작된 때를 적은 글)을 몇 번(count) 알렸고
마지막이 언제인지(written_at). 무엇을 누구에게 알렸는지는 모른다 — 맡아 두기만 한다. --kind 를 주면 그 알림 종류의 칸(alert:<종류>)에
따로(없으면 종류 없는 칸 alert), 종류 칸은 count 0(켜졌으나 아직 알리지 못함)도 받는다."""
import argparse
import json
import sys

from agent_home.libs import records, runner


def main(args):
    parser = argparse.ArgumentParser(prog="main.py alert")
    parser.add_argument("action", choices=["put", "get", "remove"])
    parser.add_argument("--id", dest="session_id", required=True, help="세션 id(UUID)")
    parser.add_argument("--kind", help="알림 종류 — 그 종류의 칸에 따로(없으면 종류 없는 칸)")
    parser.add_argument("--since", help="put: 알린 일이 시작된 때(같은 일인지 가르는 한 줄)")
    parser.add_argument("--count", type=int, help="put: 그 일을 알린 횟수(1 이상)")
    parser.add_argument("--folder", required=True, help="홈을 둔 작업 경로 폴더(절대 경로)")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    opts = parser.parse_args(args)
    run = runner.Runner(runner.parse(opts.exec_prefix))
    slot = records.alert_slot(opts.kind)
    if opts.action == "put":
        if opts.since is None or opts.count is None:
            parser.error("put 에는 --since 와 --count 가 있어야 한다")
        result = records.put_alert(opts.folder, run, opts.session_id, opts.since, opts.count, opts.kind)
    elif opts.action == "get":
        result = records.get(opts.folder, run, opts.session_id, slot)
    else:
        result = records.remove(opts.folder, run, opts.session_id, slot)
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
