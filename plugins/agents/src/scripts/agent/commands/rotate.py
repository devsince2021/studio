"""rotate <이름> [--machine <기기>] — 지금 토큰을 계속 써도 되는지 agent-auth check 로 묻고, switch 면 받은 토큰으로
갈아 끼운다. 지금 토큰이 막혔으면(check 의 blocked) 쉼을 기다리지 않고 바로 내려 이어 띄우고(forced), 아니면 기다림
스크립트가 쉴 때 내려 이어 띄운다. none 이면 그대로 둔다.
rotate --all [--machine <기기>] — 그 기기에서 이 플러그인으로 띄워 떠 있는 에이전트를 모두 위처럼(에이전트마다 한 줄,
하나라도 failed 면 종료 1). 주기로 부르는 것은 쓰는 쪽이 건다.
부른 세션이 대상 자신이면(STUDIO_AGENT) 거절(종료 2), --all 이면 자신을 빼고 notices 에 한 줄."""
import argparse
import json
import sys

from agent.libs import flow, look


def main(args):
    parser = argparse.ArgumentParser(prog="main.py rotate")
    parser.add_argument("name", nargs="?")
    parser.add_argument("--all", action="store_true", help="떠 있는 에이전트를 모두")
    parser.add_argument("--machine", help="기기(안 주면 지금 기기)")
    opts = parser.parse_args(args)
    if bool(opts.name) == opts.all:
        parser.error("이름 하나나 --all 가운데 하나를 준다")
    if opts.all:
        got = flow.rotate_all(opts.machine, skip=look.caller())  # 부른 세션 자신은 빼고(notices 에 한 줄)
        sys.stdout.write(json.dumps(got, ensure_ascii=False, indent=2) + "\n")
        return 1 if any(row["result"] == "failed" for row in got["agents"]) else 0
    look.refuse_self(opts.name)  # 자기 세션은 스스로 교대하지 않는다
    sys.stdout.write(json.dumps(flow.rotate(opts.name, opts.machine), ensure_ascii=False, indent=2) + "\n")
    return 0
