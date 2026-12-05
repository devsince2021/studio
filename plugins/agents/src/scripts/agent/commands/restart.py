"""restart <이름> [--machine <기기>] [--force] [--anchor <워크트리 경로>] — stop → absent 확인 → 같은 대화로 이어 띄움. 한 번 부르면 끝까지 간다
(기본은 기다림 스크립트가 뒤 일을 이어서 한다). --force 는 stop 부분에만.
--anchor 는 내리기 전에 보이는 자리인지 보고 기록한다 — 이어 띄운 탭이 그 아래로 옮겨 가고 옛 탭은 닫힌다('' 면 기록을 지운다)."""
import json
import sys

from agent.commands.stop import parse
from agent.libs import flow, look


def main(args):
    opts = parse("main.py restart", args, cancel=False, anchor=True)
    look.refuse_self(opts.name)  # 자기 세션은 스스로 교대하지 않는다(STUDIO_AGENT — 종료 2)
    got = flow.stop(opts.name, opts.machine, force=opts.force, then="restart", anchor=opts.anchor)
    sys.stdout.write(json.dumps(got, ensure_ascii=False, indent=2) + "\n")
    return 0
