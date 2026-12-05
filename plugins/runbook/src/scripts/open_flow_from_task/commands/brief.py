"""brief — SessionStart 훅(startup·resume·clear·compact). 긱이 아닌 세션에 이 케이스의 안내를 추가 맥락으로. 늘 종료 0."""
import sys

from libs import hook
from open_flow_from_task.libs import brief


def main(args):
    try:
        line, note = brief.decide(hook.payload())
    except Exception as error:  # noqa: BLE001 — 세션 시작을 막지 않는다
        line, note = None, "runbook: 세션 시작 안내를 건너뛴다 — %s: %s" % (type(error).__name__, error)
    if note:
        sys.stderr.write(note + "\n")
    if line:
        return hook.context(line)
    return 0
