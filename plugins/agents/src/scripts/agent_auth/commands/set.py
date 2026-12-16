"""set <이름> [--enabled true|false] [--order N] [--limit-5h N] [--limit-7d N] [--fallback-5h N] [--fallback-7d N]
[--recover-5h N] [--recover-7d N] [--reset-grace 분] — 세팅 파일의 그 토큰 정책을 바꾼다(커밋하지 않는다). 준 칸만 적고 나머지 빈 칸은 기본값."""
import argparse
import json
import sys

from agent_auth.libs import config, pool


def main(args):
    parser = argparse.ArgumentParser(prog="main.py set")
    parser.add_argument("name")
    parser.add_argument("--enabled", choices=["true", "false"])
    parser.add_argument("--order", type=int)
    for attr, _, _, _ in pool.PERCENT_FLAGS:
        parser.add_argument("--" + attr.replace("_", "-"), dest=attr)
    parser.add_argument("--reset-grace", dest="reset_grace")
    opts = parser.parse_args(args)
    path, section = config.read()
    tokens = section["tokens"]
    change = pool.set_(tokens, opts.name, opts)
    written = config.save(path, section)
    out = {"name": opts.name, "policy": config.fill({opts.name: tokens[opts.name]})[opts.name]["policy"],
           "order": {name: entry["policy"]["order"] for name, entry in config.ordered(tokens)},
           "change": change, "file": written, "notices": [config.COPIES]}
    sys.stdout.write(json.dumps(out, ensure_ascii=False, indent=2) + "\n")
    return 0
