"""prints --folder <작업 경로 폴더> --exec-prefix <JSON 배열> [--id <세션 id> --bytes <수>] — 홈의 오래 남는 것(libs/carry.py
LASTING)의 파일마다 지문(sha256)·크기와 대화 기록 폴더 열쇠. --id 면 그 세션 대화 기록 하나의 자리·지금 크기·앞 <수> 바이트의 지문
(이어 쓰여도 앞부분이 그대로인지 보는 데). 읽기만 한다."""
import argparse
import json
import sys

from agent_home.libs import carry, runner
from agent_home.libs.home import Place
from agent_home.libs.records import check_id


def main(args):
    parser = argparse.ArgumentParser(prog="main.py prints")
    parser.add_argument("--folder", required=True, help="홈을 둔 작업 경로 폴더(절대 경로)")
    parser.add_argument("--exec-prefix", required=True, help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열)")
    parser.add_argument("--id", dest="session_id", help="그 세션의 대화 기록 하나만(--bytes 와 함께)")
    parser.add_argument("--bytes", type=int, help="--id 와 함께: 앞에서 이만큼의 지문")
    opts = parser.parse_args(args)
    place = Place(opts.folder, runner.Runner(runner.parse(opts.exec_prefix)))
    if (opts.session_id is None) != (opts.bytes is None) or (opts.bytes is not None and opts.bytes < 0):
        parser.error("--id 와 --bytes(0 이상)는 함께 준다")
    if opts.session_id:
        got = carry.head(place.runner, place.home, place.folder, check_id(opts.session_id), opts.bytes)
        result = {"home": place.home, "id": check_id(opts.session_id), "key": got["key"], "path": got["path"],
                  "size": got["size"], "head_sha256": got["head_sha256"]}
    else:
        got = carry.prints(place.runner, place.home, place.folder)
        result = {"home": place.home, "key": got["key"], "files": got["files"]}
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
