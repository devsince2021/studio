"""흐름 묶음 — 이름 규칙과 다른 흐름을 task 에 묶은 기록의 꼴. 케이스들이 같이 쓴다(패키지를 모른다, 축을 부르지 않는다).

runbook 은 상태를 두지 않으니 묶음은 task 의 이력(tasks 의 `task note` — 한 줄 덧붙이기, 커밋)에 적고 `task show`의 history 로 읽는다:
    runbook 흐름 묶음 — <흐름>        묶음
    runbook 흐름 묶음 풀림 — <흐름>   풀림(그 흐름의 묶음을 푼다)
지금 묶음은 이력의 마지막 묶음·풀림 줄이 정한다 — 이력은 덧붙이기만 하니 지난 묶음과 푼 까닭이 그대로 남는다.
묶음이 있으면 그 흐름이 task 의 짝이다(이름 짝 <번호>-<이름> 대신 — task 하나 ↔ 흐름 하나).
"""
import re

BIND = "runbook 흐름 묶음 — "
UNBIND = "runbook 흐름 묶음 풀림 — "
_LINE = re.compile(r"^(%s|%s)(\S+)$" % (re.escape(BIND), re.escape(UNBIND)))


def bind_line(flow):
    return BIND + flow


def unbind_line(flow):
    return UNBIND + flow


def bound(history):
    """task show 의 history([{at, text}]) → 지금 묶인 흐름 또는 None. 묶인 흐름이 아닌 것의 풀림 줄은 묶음을 바꾸지 않는다."""
    flow = None
    for line in history or []:
        m = _LINE.match((line.get("text") or "").strip())
        if not m:
            continue
        if m.group(1) == BIND:
            flow = m.group(2)
        elif m.group(2) == flow:
            flow = None
    return flow
