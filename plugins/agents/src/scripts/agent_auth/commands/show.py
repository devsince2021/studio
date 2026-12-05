"""show — 풀의 토큰 목록과 정책을 JSON 으로. 값은 가린다(앞 10글자와 sha256 앞 8자리)."""
import argparse
import json
import sys

from agent_auth.libs import config, pool


def main(args):
    argparse.ArgumentParser(prog="main.py show").parse_args(args)
    sys.stdout.write(json.dumps(pool.show(config.load()), ensure_ascii=False, indent=2) + "\n")
    return 0
