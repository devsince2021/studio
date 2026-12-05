"""merge 의 명령 — rebase·leftovers·record·merged·ff."""
import argparse
import json
import sys

from merge.libs import gitwork


def _out(data):
    sys.stdout.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    return 0


def rebase(args):
    p = argparse.ArgumentParser(prog="main.py rebase")
    p.add_argument("--worktree", required=True)
    p.add_argument("--onto", required=True)
    p.add_argument("--upstream", help="이 커밋 뒤의 커밋만 옮긴다(git rebase --onto <onto> <upstream>) — HEAD 의 조상")
    p.add_argument("--keep-conflict", action="store_true", help="부딪히면 되돌리지 않고 진행 중인 채로 둔다")
    o = p.parse_args(args)
    return _out(gitwork.rebase(o.worktree, o.onto, o.keep_conflict, o.upstream))


def leftovers(args):
    p = argparse.ArgumentParser(prog="main.py leftovers")
    p.add_argument("--worktree", required=True)
    p.add_argument("--before", required=True)
    p.add_argument("--after", required=True)
    o = p.parse_args(args)
    gitwork.folder(o.worktree, "--worktree")
    return _out({"leftovers": gitwork.leftovers(o.worktree, o.before, o.after)})


def record(args):
    p = argparse.ArgumentParser(prog="main.py record")
    p.add_argument("--worktree", required=True)
    p.add_argument("--title", required=True)
    p.add_argument("--body")
    o = p.parse_args(args)
    return _out(gitwork.record(o.worktree, o.title, o.body))


def merged(args):
    p = argparse.ArgumentParser(prog="main.py merged")
    p.add_argument("--lead-worktree", required=True)
    p.add_argument("--branch", required=True)
    o = p.parse_args(args)
    return _out(gitwork.merged(o.lead_worktree, o.branch))


def ff(args):
    p = argparse.ArgumentParser(prog="main.py ff")
    p.add_argument("--lead-worktree", required=True)
    p.add_argument("--branch", required=True)
    o = p.parse_args(args)
    return _out(gitwork.ff(o.lead_worktree, o.branch))
