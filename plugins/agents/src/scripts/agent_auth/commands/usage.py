"""usage [--token <이름>] — 토큰마다(또는 하나만) 지금 5시간·7일 사용률·풀리는 시각·상태를 JSON 으로.
전체를 볼 때는 줄마다 turn — 지금 쓰는 차례(7일 창 리셋이 가까운 것 먼저, 켜진 토큰만 1부터, 꺼진 것은 null)."""
import argparse
import json
import sys

from agent_auth.libs import config, pool


def main(args):
    parser = argparse.ArgumentParser(prog="main.py usage")
    parser.add_argument("--token")
    opts = parser.parse_args(args)
    rows = pool.usage(config.load(), opts.token)
    sys.stdout.write(json.dumps(rows, ensure_ascii=False, indent=2) + "\n")
    return 0
