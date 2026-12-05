"""after — PostToolUse 훅(Bash). 흐름 명령 뒤 task 가 흐름에 맞지 않으면 옮길 명령을 추가 맥락으로 낸다. 늘 종료 0(막지 않는다)."""
import os
import sys

from libs import hook
from keep_task_in_step_with_flow.libs import after


def main(args):
    try:
        text, note = after.check(hook.payload(), os.environ)
    except Exception as error:  # noqa: BLE001 — 알림일 뿐, 도구 결과를 흐트러뜨리지 않는다
        text, note = None, "runbook: task 를 흐름에 맞추는 알림을 건너뛴다 — %s: %s" % (type(error).__name__, error)
    if note:
        sys.stderr.write(note + "\n")
    if text:
        return hook.context(text, "PostToolUse")
    return 0
