"""open <이름> [--agent <에이전트>] — 자기 폴더에 작업을 열고 번호를 준다(상태 open). 기록 뿌리는 세팅으로 풀어 task.json 에 박는다."""
import argparse
import json
import sys

from task.libs import work


def main(args):
    parser = argparse.ArgumentParser(prog="main.py open")
    parser.add_argument("name")
    parser.add_argument("--agent")
    opts = parser.parse_args(args)
    seen = work.open_(opts.agent, opts.name)
    sys.stdout.write(json.dumps(seen, ensure_ascii=False, indent=2) + "\n")
    return 0
