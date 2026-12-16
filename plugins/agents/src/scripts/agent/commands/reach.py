"""reach <기기> [--branch <가지>] [--hand-settings] | reach --pick [--need <명령>…] [--branch <가지>] [--hand-settings] — 그 기기를
준비하고(본 저장소·세팅 파일·모음·가지 — 리드 쪽에서 닿는 방식으로만) 닿는 법을 JSON 으로. 축 사이 약속(.agents/rules/plugin-structure.md
"축 사이에 공유하는 약속")의 명령 — agent start 가 띄운 세션의 환경 STUDIO_REACH 가 이 명령 줄이다. --hand-settings 는 부모가 읽는 세팅
파일을 그 기기 사본 자리에 통째로 다시 둔다(옛 것은 백업 하나).

--pick 은 기기를 주지 않고 고르게 한다(libs/pick.py — 후보 기기를 재어 덜 바쁜 기기, 못 고르면 이 기기, 세팅 agents.agent.pick 으로 끔).
결과에 picked 칸({machine, how, why, measured})을 더하고, 고른 까닭(잰 값) 한 줄을 notices 에 싣는다(꺼져 있으면 싣지 않는다).
--need 는 그 기기에 있어야 할 명령(없으면 건너뜀)."""
import argparse
import json
import sys

from agent.libs import flow, pick
from libs.errors import Stop


def main(args):
    parser = argparse.ArgumentParser(prog="main.py reach")
    parser.add_argument("machine", nargs="?", help="닿을 기기 이름(place.machines) — --pick 이면 주지 않는다")
    parser.add_argument("--pick", action="store_true", help="기기를 재어 덜 바쁜 기기를 고른다(세팅 agents.agent.pick)")
    parser.add_argument("--need", action="append", default=[], help="--pick 의 후보 기기에 있어야 할 명령(여러 번)")
    parser.add_argument("--branch", help="이 기기의 본 저장소에서 그 기기의 본 저장소로 보낼 가지(앞으로만)")
    parser.add_argument("--hand-settings", action="store_true",
                        help="부모가 읽는 세팅 파일을 그 기기의 사본 자리에 통째로 다시 둔다(옛 것은 같은 폴더에 백업 하나)")
    opts = parser.parse_args(args)
    if bool(opts.machine) == bool(opts.pick):
        raise Stop("기기 이름과 --pick 중 하나만 준다")
    picked = None
    machine = opts.machine
    if opts.pick:
        machine, picked = pick.choose(opts.need)
    got = flow.reach(machine, opts.branch, opts.hand_settings)
    if picked is not None:
        got["picked"] = picked
        if picked["why"]:
            got["notices"].append(picked["why"])
    sys.stdout.write(json.dumps(got, ensure_ascii=False, indent=2) + "\n")
    return 0
