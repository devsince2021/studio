"""fill <이름> — 이 기기의 에이전트 홈(들인 것·플러그인이 만든 것 — 모음이 자랐을 때)에 채우기만 다시 한다(agent-home fill --studio-local — 홈 설정의 빠진 칸과
새 홈과 같은 플러그인 묶음의 빠진 것, 있는 것은 덮지 않는다, 고치기 전 백업 하나). 멱등 — 더할 것이 없으면 아무것도 쓰지 않는다.
켠 플러그인은 그 세션을 다시 띄운 뒤부터 먹는다."""
import argparse
import json
import sys

from agent.libs import adopt


def main(args):
    parser = argparse.ArgumentParser(prog="main.py fill")
    parser.add_argument("name")
    opts = parser.parse_args(args)
    sys.stdout.write(json.dumps(adopt.refill(opts.name), ensure_ascii=False, indent=2) + "\n")
    return 0
