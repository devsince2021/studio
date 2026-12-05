"""stop — Stop 훅. task 가 같은 이름 흐름에 맞지 않으면 종료 2 와 까닭(표준 오류 — Claude 에게 가고 턴이 이어진다), 아니면 종료 0."""
import os
import sys

from libs import hook
from keep_task_in_step_with_flow.libs import stop


def main(args):
    blocked, note = stop.check(hook.payload(), os.environ)
    if note:
        sys.stderr.write(note + "\n")
    if blocked:
        return hook.block(blocked)
    return 0
