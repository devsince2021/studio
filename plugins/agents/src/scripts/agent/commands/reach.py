"""reach <기기> [--branch <가지>] [--hand-settings] — 그 기기를 준비하고(본 저장소·세팅 파일·모음·가지 — 리드 쪽에서 닿는 방식으로만) 닿는 법을
JSON 으로. 축 사이 약속(.agents/rules/plugin-structure.md "축 사이에 공유하는 약속")의 명령 — agent start 가 띄운 세션의 환경
STUDIO_REACH 가 이 명령 줄이다. --hand-settings 는 부모가 읽는 세팅 파일을 그 기기 사본 자리에 통째로 다시 둔다(옛 것은 백업 하나)."""
import argparse
import json
import sys

from agent.libs import flow


def main(args):
    parser = argparse.ArgumentParser(prog="main.py reach")
    parser.add_argument("machine", help="닿을 기기 이름(place.machines)")
    parser.add_argument("--branch", help="이 기기의 본 저장소에서 그 기기의 본 저장소로 보낼 가지(앞으로만)")
    parser.add_argument("--hand-settings", action="store_true",
                        help="부모가 읽는 세팅 파일을 그 기기의 사본 자리에 통째로 다시 둔다(옛 것은 같은 폴더에 백업 하나)")
    opts = parser.parse_args(args)
    got = flow.reach(opts.machine, opts.branch, opts.hand_settings)
    sys.stdout.write(json.dumps(got, ensure_ascii=False, indent=2) + "\n")
    return 0
