"""pick [--token <이름>] [--name-only] — 토큰 하나를 골라 {name, token, reason} 으로. 출력에 토큰 값이 든다.
--name-only 면 값 없이 {name, reason}."""
import argparse
import json
import sys

from agent_auth.libs import config, pool


def main(args):
    parser = argparse.ArgumentParser(prog="main.py pick")
    parser.add_argument("--token")
    parser.add_argument("--name-only", action="store_true")
    opts = parser.parse_args(args)
    chosen = pool.pick(config.load(), opts.token)
    if opts.name_only:
        del chosen["token"]
    sys.stdout.write(json.dumps(chosen, ensure_ascii=False) + "\n")
    return 0
