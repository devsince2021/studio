"""gate — PreToolUse 훅(Bash). 표준 입력의 훅 JSON 을 보고, 막으면 종료 2 와 까닭(표준 오류 — Claude 에게 간다), 아니면 종료 0."""
import os
import sys

from libs import hook
from open_flow_from_task.libs import gate


def main(args):
    blocked, note = gate.check(hook.payload(), os.environ)
    if note:
        sys.stderr.write(note + "\n")
    if blocked:
        return hook.block(blocked)
    return 0
