"""open --folder <작업 경로 폴더> --exec-prefix <JSON 배열> [--studio-local | --marketplace-dir <폴더>] — 그 폴더에 에이전트
홈을 새로 갖춘다(이미 있으면 멈춘다). --studio-local 이면 이 플러그인이 든 studio 모음과 그 플러그인 전부도 깐다.
--marketplace-dir 면 그 기기의 그 폴더의 studio 모음으로 깐다 — 없으면 지금 기기의 모음 내용(이력 없이)을 그리로 보낸 뒤."""
import argparse
import json
import sys

from agent_home.libs import runner
from agent_home.libs import home


def main(args):
    parser = argparse.ArgumentParser(prog="main.py open")
    parser.add_argument("--folder", required=True, help="홈을 둘 작업 경로 폴더(절대 경로)")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    parser.add_argument("--studio-local", action="store_true",
                        help="홈이 이 플러그인과 같은 기기에 열린다 — studio 모음(이 플러그인 자리에서 계산)과 플러그인 전부를 깐다")
    parser.add_argument("--marketplace-dir",
                        help="그 기기에서 studio 모음을 둘 폴더(절대 경로) — 있으면 그것으로, 없으면 지금 기기의 모음 내용을 보내 깐다")
    opts = parser.parse_args(args)
    result = home.open_(opts.folder, runner.Runner(runner.parse(opts.exec_prefix)), local=opts.studio_local,
                        marketplace_dir=opts.marketplace_dir)
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
