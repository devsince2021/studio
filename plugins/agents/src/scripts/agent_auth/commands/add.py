"""add <이름> --account <계정> [--issued YYYY-MM-DD] — 토큰 값은 표준 입력으로만 받아 세팅 파일의 풀에 넣는다(커밋하지 않는다)."""
import argparse
import json
import sys

from agent_auth.libs import config, pool


def main(args):
    parser = argparse.ArgumentParser(prog="main.py add")
    parser.add_argument("name")
    parser.add_argument("--account", required=True)
    parser.add_argument("--issued")
    opts = parser.parse_args(args)
    value = sys.stdin.read().strip()
    path, section = config.read()
    tokens = section["tokens"]
    change = pool.add(tokens, opts.name, opts.account, opts.issued, value)
    written = config.save(path, section)
    shown = pool.masked(config.fill({opts.name: tokens[opts.name]})[opts.name])
    out = {"name": opts.name, "entry": shown, "change": change, "file": written, "notices": [config.COPIES]}
    sys.stdout.write(json.dumps(out, ensure_ascii=False, indent=2) + "\n")
    return 0
