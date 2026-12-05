"""run --worktree <긱 작업 경로> --lead <리드> --flow <흐름> --rules <coding-job.json> [--base <리드 브랜치>] [--records <뿌리>] — 끝 확인 1·2·3·5·6
(--base 면 제 req 아래에 그 브랜치에 없는 커밋을 경고로)."""
import argparse
import json
import os
import sys

from inspect_.libs import chain, checks
from libs import records
from libs.errors import Stop


def main(args):
    parser = argparse.ArgumentParser(prog="main.py run")
    for key in ("worktree", "lead", "flow", "rules"):
        parser.add_argument("--" + key, required=True)
    parser.add_argument("--base")
    parser.add_argument("--records", help="흐름의 기록 뿌리(저장소 꼭대기 기준 — 기본이 아닐 때만, libs/records.py)")
    opts = parser.parse_args(args)
    if not os.path.isabs(opts.worktree) or not os.path.isdir(opts.worktree):
        raise Stop("--worktree 는 있는 폴더의 절대 경로다: %s" % opts.worktree)
    rules = records.rooted(chain.load_rules(opts.rules), opts.records)
    out = checks.run(opts.worktree, rules, opts.lead, opts.flow, opts.base)
    sys.stdout.write(json.dumps(out, ensure_ascii=False, indent=2) + "\n")
    return 0
