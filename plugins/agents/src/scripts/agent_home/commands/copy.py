"""copy --folder <옛 작업 경로> --exec-prefix <JSON 배열> --to-folder <새 작업 경로> --to-exec-prefix <JSON 배열>
— 옛 홈의 오래 남는 것(대화 기록·이어 쓰는 기록·에이전트 환경 — libs/carry.py LASTING)을 새 홈(이미 열린 것)으로 옮겨 담는다.
대화 기록 폴더는 새 작업 경로의 열쇠 이름으로 바꾼다. 옛 홈은 그대로 둔다. 받는 홈에 이미 있으면 아무것도 받지 않고 멈춘다."""
import argparse
import json
import sys

from agent_home.libs import carry, runner
from agent_home.libs.home import Place
from libs.errors import Stop


def main(args):
    parser = argparse.ArgumentParser(prog="main.py copy")
    parser.add_argument("--folder", required=True, help="옛 홈을 둔 작업 경로 폴더(절대 경로)")
    parser.add_argument("--exec-prefix", required=True, help="옛 홈의 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열)")
    parser.add_argument("--to-folder", required=True, help="새 홈을 둔 작업 경로 폴더(절대 경로 — 홈은 이미 열려 있어야 한다)")
    parser.add_argument("--to-exec-prefix", required=True, help="새 홈의 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열)")
    opts = parser.parse_args(args)
    src = Place(opts.folder, runner.Runner(runner.parse(opts.exec_prefix)))
    dst = Place(opts.to_folder, runner.Runner(runner.parse(opts.to_exec_prefix)))
    to = carry.key_of(dst.runner, dst.home, dst.folder)
    if not to["home"]:
        raise Stop("받는 홈이 없다(먼저 연다): %s" % dst.home)
    frm = carry.key_of(src.runner, src.home, src.folder)
    if not frm["home"]:
        raise Stop("옮길 홈이 없다: %s" % src.home)
    entries, count = carry.carry(src.runner, src.home, frm["key"], dst.runner, dst.home, to["key"])
    result = {"from": src.home, "to": dst.home, "key_from": frm["key"], "key_to": to["key"], "entries": entries,
              "files": count}
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0

