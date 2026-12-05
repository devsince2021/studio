"""check --root <기준 폴더> --findings <파일>#<절> [...] [--handling <파일>#<절>] — 지적마다 처리가 있는지."""
import argparse
import json
import os
import sys

from review.libs import findings
from libs.errors import Stop


def main(args):
    parser = argparse.ArgumentParser(prog="main.py check")
    parser.add_argument("--root", required=True)
    parser.add_argument("--findings", action="append", required=True)
    parser.add_argument("--handling")
    opts = parser.parse_args(args)
    if not os.path.isabs(opts.root):
        raise Stop("--root 는 절대 경로로 준다: %s" % opts.root)
    out = findings.check(opts.root, opts.findings, opts.handling)
    sys.stdout.write(json.dumps(out, ensure_ascii=False, indent=2) + "\n")
    return 0
