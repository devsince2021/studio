"""claude-json --folder <작업 경로 폴더> --exec-prefix <JSON 배열> [--home <홈>] [--check] — 있는 홈의 .claude.json 에 프리셋
.claude.json 칸의 빠진 꼭대기 열쇠만 더한다(있는 열쇠는 덮지 않음, 파일이 없으면 프리셋 그대로, 더할 것이 없으면 쓰지 않음 —
libs/fill.py 머리말). fill 도 같은 일을 하고, agent start 는 Claude 를 띄우기 직전에 이것만 부른다.
결과: path·created(새로 쓴 것)·added(더한 꼭대기 열쇠들)·check."""
import argparse
import json
import sys

from agent_home.libs import fill, runner
from agent_home.libs.home import Place


def main(args):
    parser = argparse.ArgumentParser(prog="main.py claude-json")
    parser.add_argument("--folder", required=True, help="홈을 둔 작업 경로 폴더(절대 경로)")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    parser.add_argument("--check", action="store_true", help="쓰지 않고 더할 것만 돌려준다")
    opts = parser.parse_args(args)
    place = Place(opts.folder, runner.Runner(runner.parse(opts.exec_prefix)))
    result = dict(fill.fill_state(place, opts.check), check=opts.check)
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
