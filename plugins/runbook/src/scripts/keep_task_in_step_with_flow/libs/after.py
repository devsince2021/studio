"""after — 흐름 명령 직후 알림(PostToolUse, Bash). 막지 않는다 — 명령은 이미 실행됐다.

명령 글에 coding-job 의 open·pause·resume·merge·abandon 호출이 있으면(조각·cd·sh -c 한 층까지 — 공용 libs/shell.py) 그 흐름의
같은 이름 task 를 찾고, 흐름의 지금 상태를 coding-tools 에 물어 task 가 있어야 할 상태가 아니면 옮길 명령을 알린다(task 가 done 인데 흐름이
다시 열림·멈춤이면 흐름을 닫을 명령 — done 은 되돌리지 않는다).
'성공했나'는 명령 글이 아니라 흐름의 지금 상태로 가린다 — 실패한 명령(PostToolUseFailure 로 가서 여기 오지 않는다)도, '; echo' 처럼
묶여 종료 0 으로 끝난 실패도 흐름 상태가 그대로라 짝이 맞으면 조용하다. 끊긴 명령(tool_response.interrupted)은 묻지 않는다.
짝 task 는 그 흐름이 이름 짝이거나 묶인(task 이력 — runbook bind) task 다. 볼 task 는 턴 끝 막기와 같다(끝나지 않은 것·done 이 된 지
names.DONE_DAYS 일 안의 것 — 묶음을 읽으려 task show 를 하나씩 부른다).
짝 task 가 없거나(묶지 않은 옛 이름 흐름·task 없이 연 흐름) 이름을 풀 수 없으면 아무것도 하지 않는다.
tasks·coding-tools 가 없거나 묻다 실패하면 지나가고 stderr 에 한 줄. 다만 task 하나의 task show 실패·흐름 이름 규칙 밖 묶음 이름(손으로 쓴
묶음 줄)은 그 task 만 빼고 나머지를 맞춘다(뺀 것마다 stderr 에 한 줄 — sync.with_flows).
"""
import datetime
import os

from libs import shell
from libs.axes import Missing
from libs.errors import Stop
from keep_task_in_step_with_flow.libs import names, packages, sync

AGENT_ENV = "STUDIO_AGENT"
VALUES = ("--requirements", "--lead", "--terminal", "--machine")  # 흐름 이름 앞에 올 수 있는 값 받는 칸


def calls(text, cwd):
    """명령 글 안의 흐름 명령 호출들 — [(흐름 이름, --lead 또는 None, 그 조각의 자리)]. 못 읽으면 shell.Unclear."""
    tail = packages.coding_job_tail()
    found = []
    for words, here in shell.walk(text, cwd, tail.lstrip("/")):
        for i, word in enumerate(words):
            if (word.endswith(tail) or word == tail.lstrip("/")) and words[i + 1:i + 2] and words[i + 1] in names.FLOW_COMMANDS:
                name, lead = _args(words[i + 2:])
                if name and not shell.unclear(name) and not (lead and shell.unclear(lead)):
                    found.append((name, lead, here))
    return found


def _args(words):
    name, lead, i = None, None, 0
    while i < len(words):
        key, eq, value = words[i].partition("=")
        if key in VALUES:
            if not eq:
                value = words[i + 1] if i + 1 < len(words) else None
                i += 1
            if key == "--lead":
                lead = value
        elif not words[i].startswith("-") and name is None:
            name = words[i]
        i += 1
    return name, lead


def check(payload, environ):
    """(알릴 글 또는 None, stderr 에 남길 한 줄 또는 None)."""
    if payload.get("tool_name") != "Bash":
        return None, None
    command = (payload.get("tool_input") or {}).get("command")
    tail = packages.coding_job_tail().lstrip("/")
    if not isinstance(command, str) or tail not in command or not any(c in command for c in names.FLOW_COMMANDS):
        return None, None  # 다른 명령 — 곧바로 지나간다
    response = payload.get("tool_response")
    if isinstance(response, dict) and response.get("interrupted"):
        return None, None
    cwd = payload.get("cwd") if isinstance(payload.get("cwd"), str) and os.path.isabs(payload.get("cwd")) else os.getcwd()
    try:
        found = calls(command, cwd)
    except shell.Unclear:
        return None, None
    if not found:
        return None, None
    try:
        packages.entry("task")
        packages.entry("coding-job")
    except Missing as missing:
        return None, "runbook: task 를 흐름에 맞추는 알림을 건너뛴다 — %s" % " ".join(str(missing).split())
    lines, notes = [], []
    now = datetime.datetime.now(datetime.timezone.utc)
    try:
        for (lead, here), flows in _grouped(found, environ, cwd).items():
            listed = sync.tasks_of(lead, here)
            agent = listed["agent"]
            watched = sync.watched(listed["tasks"], now)
            mine = [t for t in sync.with_flows(watched, agent, here, notes) if sync.flow_of(t) in flows] if watched else []
            if not mine:
                continue
            states = sync.flow_states([sync.flow_of(t) for t in mine], agent, here)
            lines += [sync.line(agent, *one) for one in sync.out_of_step(agent, mine, states)]
    except Stop as stop:
        return None, "runbook: task 를 흐름에 맞추는 알림을 건너뛴다 — 묻지 못했다(%s)" % " ".join(str(stop).split())[:300]
    noted = "\n".join("runbook: %s" % n for n in notes) or None  # task 하나 때문에 뺀 것 — 나머지는 맞춘다
    if not lines:
        return None, noted
    return ("%s 흐름이 바뀌었다 — 같은 이름의 task 를 지금 맞춘다(runbook 은 대신 옮기거나 닫지 않는다, 턴 끝까지 안 맞으면 막는다):\n%s\n"
            "짝은 %s 스킬." % (names.TAG, "\n".join(lines), names.SKILL)), noted


def _grouped(found, environ, cwd):
    """{(리드 또는 None, 자리): [흐름…]} — 리드는 --lead, 없으면 세션 환경 STUDIO_AGENT, 그도 없으면 tasks 의 규칙."""
    out = {}
    for name, lead, here in found:
        group = out.setdefault((lead or environ.get(AGENT_ENV) or None, here if here and os.path.isdir(here) else cwd), [])
        if name not in group:
            group.append(name)
    return out
