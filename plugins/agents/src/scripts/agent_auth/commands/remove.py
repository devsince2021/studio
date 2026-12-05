"""remove <이름> — 세팅 파일의 풀에서 빼고 나머지 차례를 1부터 다시 매긴다(커밋하지 않는다). 취소 안내를 함께 낸다."""
import argparse
import json
import sys

from agent_auth.libs import config, pool


def main(args):
    parser = argparse.ArgumentParser(prog="main.py remove")
    parser.add_argument("name")
    opts = parser.parse_args(args)
    path, section = config.read()
    tokens = section["tokens"]
    change, note = pool.remove(tokens, opts.name)
    written = config.save(path, section)
    out = {"name": opts.name, "removed": True,
           "order": {name: entry["policy"]["order"] for name, entry in config.ordered(tokens)},
           "change": change, "note": note, "file": written, "notices": [config.COPIES]}
    sys.stdout.write(json.dumps(out, ensure_ascii=False, indent=2) + "\n")
    return 0
