"""backup {put,show,take,drop} --folder <작업 경로 폴더> --exec-prefix <JSON 배열> [--note <JSON>] [--from-folder <폴더>]
— 홈 백업(libs/backup.py). 자리는 <작업 경로의 부모>/.agent-home-backups/<작업 경로 폴더 이름>/, 그 기기에 폴더마다 최신 하나.
  put   홈 전체를 그 자리로 이름만 옮긴다(옛 백업은 새것으로 바꾼다). 그 홈으로 살아 있는 Claude 가 있으면 멈춘다. --note 는 맡겨 둘 JSON.
  show  있는지·언제·그때의 작업 경로·맡긴 것(작업 경로가 없어도 된다).
  take  --from-folder(안 주면 --folder)의 백업에서 대화와 설정만 --folder 의 홈(이미 열린 새 홈)으로 꺼낸다. 백업은 그대로.
  drop  그 자리를 지운다."""
import argparse
import json
import sys

from agent_home.libs import backup, runner
from libs.errors import Stop


def main(args):
    parser = argparse.ArgumentParser(prog="main.py backup")
    parser.add_argument("action", choices=["put", "show", "take", "drop"])
    parser.add_argument("--folder", required=True, help="작업 경로 폴더(절대 경로 — 백업 자리는 이 경로로 정해진다)")
    parser.add_argument("--exec-prefix", required=True, help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열)")
    parser.add_argument("--note", help="put: 백업에 맡겨 둘 JSON(뜻은 모른다)")
    parser.add_argument("--from-folder", help="take: 꺼낼 백업의 작업 경로 폴더(안 주면 --folder)")
    opts = parser.parse_args(args)
    if opts.note is not None and opts.action != "put":
        parser.error("--note 는 put 에만")
    if opts.from_folder is not None and opts.action != "take":
        parser.error("--from-folder 는 take 에만")
    run = runner.Runner(runner.parse(opts.exec_prefix))
    if opts.action == "put":
        note = None
        if opts.note is not None:
            try:
                note = json.loads(opts.note)
            except ValueError:
                raise Stop("--note 는 JSON 이어야 한다")
        result = backup.put(opts.folder, run, note)
    elif opts.action == "show":
        result = backup.show(opts.folder, run)
    elif opts.action == "take":
        result = backup.take(opts.folder, run, opts.from_folder)
    else:
        result = backup.drop(opts.folder, run)
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
