"""marketplace show — 지금 기기의 studio 모음 꼭대기(찾는 차례는 libs/home.py marketplace_root)와 그 폴더 이름.
marketplace put --dir <폴더> --exec-prefix <JSON 배열> — 그 기기의 그 폴더에 모음이 없으면 지금 기기의 모음 내용을 보낸다
(open --marketplace-dir 과 같은 코드, 홈은 만들지 않는다 — 있으면 손대지 않는다).
marketplace drop --dir <폴더> --exec-prefix <JSON 배열> — open --marketplace-dir 가 보낸 모음 폴더를 그 기기에서 치운다
(모음 목록이 있고 git 저장소가 아닌 것만)."""
import argparse
import json
import os
import sys

from agent_home.libs import home, runner
from libs.errors import Stop


def main(args):
    if args[:1] == ["show"]:
        argparse.ArgumentParser(prog="main.py marketplace show").parse_args(args[1:])
        root, why = home.marketplace_root()
        if root and not os.path.isfile(os.path.join(root, home.MARKETPLACE_LIST)):
            root, why = None, "모음 목록이 없다: %s" % os.path.join(root, home.MARKETPLACE_LIST)
        value = {"source": root, "name": os.path.basename(root.rstrip("/")) if root else None, "reason": why}
    elif args[:1] == ["put"]:
        parser = argparse.ArgumentParser(prog="main.py marketplace put")
        parser.add_argument("--dir", required=True, help="그 기기에서 모음을 둘 폴더(절대 경로)")
        parser.add_argument("--exec-prefix", required=True, help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열)")
        opts = parser.parse_args(args[1:])
        value = home.put_kit(runner.Runner(runner.parse(opts.exec_prefix)), opts.dir)
    elif args[:1] == ["drop"]:
        parser = argparse.ArgumentParser(prog="main.py marketplace drop")
        parser.add_argument("--dir", required=True, help="그 기기의 보낸 모음 폴더(절대 경로)")
        parser.add_argument("--exec-prefix", required=True, help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열)")
        opts = parser.parse_args(args[1:])
        value = home.drop_sent(runner.Runner(runner.parse(opts.exec_prefix)), opts.dir)
    else:
        raise Stop("쓰는 법: marketplace {show,put,drop} …")
    sys.stdout.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    return 0
