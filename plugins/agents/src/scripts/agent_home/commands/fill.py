"""fill --folder <작업 경로 폴더> --exec-prefix <JSON 배열> [--home <홈>] [--cwd <띄우는 자리>] [--studio-local] [--check] — 있는 홈의 settings.json 에 홈 설정
프리셋의 빠진 칸만 더하고, 새 홈(open)과 같은 플러그인 묶음 중 빠진 것만 켠다(있는 칸·그 홈이 켠 다른 플러그인은 덮지 않는다, 고치기 전
백업 하나). 켜짐은 홈 설정 위에 띄우는 자리(--cwd, 없으면 작업 경로)의 프로젝트 설정(.claude/settings.json·settings.local.json)을
얹어 본다. 결과: home·settings·created·added(더한 칸 이름들)·backup·plugins(켠 것 — 깐 뒤 다시 읽어 켜진 것만)·not_enabled(깔았는데
안 켜진 것)·marketplaces(더한 모음)·elsewhere·project(프로젝트 설정에서 켜져 건너뛴 것)·cwd·studio·check·notices."""
import argparse
import json
import sys

from agent_home.libs import fill, runner


def main(args):
    parser = argparse.ArgumentParser(prog="main.py fill")
    parser.add_argument("--folder", required=True, help="홈을 둔 작업 경로 폴더(절대 경로)")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    parser.add_argument("--studio-local", action="store_true",
                        help="홈이 이 플러그인과 같은 기기에 있다 — 지금 기기의 studio 모음과 그 플러그인도 켠다(open 과 같다)")
    parser.add_argument("--check", action="store_true", help="쓰지 않고 더할 것만 돌려준다")
    parser.add_argument("--cwd", help="Claude 를 띄우는 자리(절대 경로) — 그 자리의 .claude/ 프로젝트 설정도 켜짐으로 본다(없으면 작업 경로)")
    opts = parser.parse_args(args)
    result = fill.fill(opts.folder, runner.Runner(runner.parse(opts.exec_prefix)), opts.studio_local, opts.check,
                       opts.cwd)
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
