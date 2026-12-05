"""check --token <이름> — 그 토큰을 계속 써도 되는지: {token, result: keep|switch|none, to, reason, blocked}.
blocked: 그 토큰이 한도에 닿았거나(rejected) 쓸 수 없어(401) 지금은 못 쓰는가."""
import argparse
import json
import sys

from agent_auth.libs import config, pool


def main(args):
    parser = argparse.ArgumentParser(prog="main.py check")
    parser.add_argument("--token", required=True)
    opts = parser.parse_args(args)
    judged = pool.check(config.load(), opts.token)
    sys.stdout.write(json.dumps(judged, ensure_ascii=False, indent=2) + "\n")
    return 0
