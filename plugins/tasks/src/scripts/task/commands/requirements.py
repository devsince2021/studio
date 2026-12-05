"""requirements <번호> [--from <파일>] [--agent <에이전트>] — 요구사항을 들여놓고(--from 이 없으면 그 자리의 글 그대로) 꼴 검사 뒤
requirements.md 만 커밋한다. 글이 같고 커밋돼 있으면 꼴만 보고 바꾸지 않는다."""
import argparse
import json
import sys

from task.libs import place, work


def main(args):
    parser = argparse.ArgumentParser(prog="main.py requirements")
    parser.add_argument("number")
    parser.add_argument("--from", dest="source")
    parser.add_argument("--agent")
    opts = parser.parse_args(args)
    seen = work.requirements(opts.agent, place.number_arg(opts.number), opts.source)
    sys.stdout.write(json.dumps(seen, ensure_ascii=False, indent=2) + "\n")
    return 0
