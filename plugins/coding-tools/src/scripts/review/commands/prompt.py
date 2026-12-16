"""prompt --kind plan|behavior|docs|single [--worktree] [--requirements] [--plan] [--range] [--report] — 리뷰어 지시문(고정 파일 + 값)."""
import argparse
import json
import sys

from review.libs import prompts


def main(args):
    parser = argparse.ArgumentParser(prog="main.py prompt")
    parser.add_argument("--kind", required=True)
    for key in ("worktree", "requirements", "plan", "range", "report"):
        parser.add_argument("--" + key)
    opts = vars(parser.parse_args(args))
    kind = opts.pop("kind")
    out = {"kind": kind, "file": prompts.path_of(kind), "text": prompts.build(kind, opts)}
    sys.stdout.write(json.dumps(out, ensure_ascii=False, indent=2) + "\n")
    return 0
