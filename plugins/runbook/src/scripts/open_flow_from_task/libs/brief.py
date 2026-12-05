"""brief — 세션 시작 때 넣는 이 케이스의 안내(서너 줄). 긱 세션에는 넣지 않는다(흐름을 여는 쪽만).

긱인가는 coding-tools 에 묻는다(coding-job whoami — 긱 훅과 같은 판정). coding-tools 가 없으면 긱이 있을 수 없으니 넣는다.
물어보다 실패하면 넣지 않고 stderr 에 한 줄(세션 시작은 막지 않는다).
"""
import os

from libs import hook
from libs.axes import Missing
from libs.errors import Stop
from open_flow_from_task.libs import names, packages

TEXT = ("[runbook · 코딩 흐름을 task 에서 연다] 코딩 작업은 task 에서 연다 — task 하나 ↔ 흐름 하나.\n"
        "여는 명령 하나: `%s <번호>` 또는 `%s --new <영문 이름> --requirements <파일>` "
        "(task 를 찾거나 열고, 요구사항을 들여놓고, 흐름을 연다 — task 상태는 흐름에 맞춰 직접 옮긴다).\n"
        "흐름 이름은 task 폴더 이름(<번호>-<이름>)과 같다 — coding-job open 을 직접 부르면 훅이 그 짝을 본다.\n"
        "자세한 것은 %s 스킬.")


def text():
    return TEXT % (names.OPEN, names.OPEN, names.SKILL)


def decide(payload):
    """(넣을 글 또는 None, stderr 에 남길 한 줄 또는 None)."""
    if payload.get("source") not in hook.START_SOURCES:
        return None, None
    cwd = payload.get("cwd") if isinstance(payload.get("cwd"), str) and os.path.isabs(payload.get("cwd")) else os.getcwd()
    try:
        seen = packages.ok("coding-job", ["whoami", "--cwd", cwd])
    except Missing:
        return text(), None
    except (Stop, ValueError) as error:
        return None, "runbook: 세션 시작 안내를 건너뛴다 — 긱인지 묻지 못했다(%s)" % " ".join(str(error).split())[:300]
    if seen.get("gig"):
        return None, None
    return text(), None
