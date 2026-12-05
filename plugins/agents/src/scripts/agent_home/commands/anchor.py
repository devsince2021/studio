"""anchor {get,put,remove} [--path <절대 경로>] --folder <작업 경로 폴더> --exec-prefix <JSON 배열>
— 에이전트의 탭을 걸 자리(<홈>/records/anchor.json, 0600)를 읽고(get) 쓰고(put) 지운다(remove). 맡아 두기만 한다."""
import argparse
import json
import sys

from agent_home.libs import anchor, runner


def main(args):
    parser = argparse.ArgumentParser(prog="main.py anchor")
    parser.add_argument("action", choices=["get", "put", "remove"])
    parser.add_argument("--path", help="put: 기록할 자리(절대 경로)")
    parser.add_argument("--folder", required=True, help="홈을 둔 작업 경로 폴더(절대 경로)")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    opts = parser.parse_args(args)
    if (opts.action == "put") != (opts.path is not None):
        parser.error("--path 는 put 에만, put 에는 꼭 준다")
    book = anchor.Anchor(opts.folder, runner.Runner(runner.parse(opts.exec_prefix)))
    if opts.action == "get":
        result = {"home": book.home, "anchor": book.get()}
    elif opts.action == "put":
        result = {"home": book.home, "anchor": book.put(opts.path)}
    else:
        result = {"home": book.home, "anchor": None, "removed": book.remove()}
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
