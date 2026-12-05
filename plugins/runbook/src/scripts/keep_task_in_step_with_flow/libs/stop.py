"""stop — 턴 끝 막기(Stop). 이 세션 리드의 끝나지 않은 task(open·active·hold)와 최근에 끝난 task(done 이 된 지 names.DONE_DAYS 일
안 — tasks list 의 done_at)마다 같은 이름 흐름의 지금 상태를 coding-tools 에 한 번에 묻고, 있어야 할 상태와 다르면 막는다(무엇을 어디로 —
옮길 명령 그대로). done 인 task 의 흐름이 아직 열림·멈춤이면(거꾸로 어긋남) 흐름을 닫으라고 막는다(done 은 되돌리지 않는다).
흐름이 없으면(none) 그 task 는 보지 않는다. 짝 흐름은 묶음(task 이력 — runbook bind)이 있으면 그것, 없으면 이름 짝(sync.with_flows).

- 볼 task 가 없으면 아무것도 묻지 않는다. 있으면 먼저 긱인지 묻고(coding-job whoami — 1번 케이스의 brief 와 같은 입구) 긱 세션이면
  지나간다 — 긱은 턴마다 지나가니 task show 를 띄우지 않는다. 그다음 볼 task 마다 묶음을 읽으려 task show 를 하나씩 부르고, 짝
  흐름(묶음이나 흐름 이름 규칙 안의 이름 짝)이 있는 것이 없으면 coding-tools 에 상태를 묻지 않는다(턴마다 도는 훅).
- task 하나 때문에 나머지를 놓지 않는다 — task show 가 실패한 task 와 묶음 이름이 흐름 이름 규칙 밖인 task(손으로 쓴 묶음 줄)는
  빼고 나머지를 맞추고, 뺀 것마다 stderr 에 한 줄(sync.with_flows).
- tasks·coding-tools 가 없거나 그 밖의 물음(task list·whoami·state)이 실패하면 지나가고 stderr 에 한 줄.
- 안전판: stop_hook_active(훅 때문에 이어 도는 중)이고 대화 기록(transcript_path)에 이 훅이 막은 같은 까닭(열쇠 줄)이 이미 있으면
  두 번째다 — 지나가고 stderr 에 한 줄. 기록을 못 읽으면 이어 도는 중에는 지나간다(끝없이 막지 않는다). 이어 도는 중이어도 기록에
  없는 까닭이면 막는다(다른 훅의 이어 돌기에 묻히지 않게).
"""
import datetime
import os

from libs.axes import Missing
from libs.errors import Stop
from keep_task_in_step_with_flow.libs import names, packages, sync

AGENT_ENV = "STUDIO_AGENT"
TAIL_BYTES = 512 * 1024  # 대화 기록은 끝부분만 본다


def check(payload, environ):
    """(막을 글 또는 None, stderr 에 남길 한 줄 또는 None)."""
    cwd = payload.get("cwd") if isinstance(payload.get("cwd"), str) and os.path.isabs(payload.get("cwd")) else os.getcwd()
    try:
        packages.entry("task")
        packages.entry("coding-job")
    except Missing as missing:
        return None, "runbook: task 를 흐름에 맞추는 턴 끝 검사를 건너뛴다 — %s" % " ".join(str(missing).split())
    notes = []
    try:
        listed = sync.tasks_of(environ.get(AGENT_ENV) or None, cwd)
        agent = listed["agent"]
        now = datetime.datetime.now(datetime.timezone.utc)
        watched = sync.watched(listed["tasks"], now)
        if not watched:
            return None, None
        # 긱 판정이 먼저 — 긱 세션은 턴마다 지나가니 볼 task 수만큼의 task show 를 띄우지 않는다
        if packages.ok("coding-job", ["whoami", "--cwd", cwd]).get("gig"):
            return None, None
        mine = [t for t in sync.with_flows(watched, agent, cwd, notes) if sync.flow_of(t)]
        if not mine:
            return None, _notes(notes)
        states = sync.flow_states([sync.flow_of(t) for t in mine], agent, cwd)
        found = sync.out_of_step(agent, mine, states)
        if not found:
            return None, _notes(notes)
        text = message(agent, found)
    except Stop as stop:
        return None, "runbook: task 를 흐름에 맞추는 턴 끝 검사를 건너뛴다 — 묻지 못했다(%s)" % " ".join(str(stop).split())[:300]
    if payload.get("stop_hook_active"):
        seen = _transcript_tail(payload.get("transcript_path"))
        if seen is None or sync.key(agent, found) in seen:
            return None, "\n".join(filter(None, [_notes(notes), "runbook: task 를 흐름에 맞추라고 이미 막았다 — 같은 까닭으로 "
                                                 "두 번째라 지나간다 %s" % sync.key(agent, found)]))
    return text, _notes(notes)


def _notes(notes):
    """task 하나 때문에 뺀 것들(sync.with_flows) — stderr 에 한 줄씩, 없으면 None."""
    return "\n".join("runbook: %s" % n for n in notes) or None


def message(agent, found):
    return ("%s 턴을 끝내기 전에 task 를 같은 이름 흐름에 맞춘다(옮기는 것은 에이전트 — runbook 은 대신 옮기지 않는다):\n%s\n"
            "%s\n짝(흐름 → task): 열림 → active, 멈춤 → hold, 합쳐짐·버림 → done. done 인 task 는 되돌리지 않는다 — 흐름을 닫는다."
            " 자세한 것은 %s 스킬."
            % (names.TAG, "\n".join(sync.line(agent, *one) for one in found), sync.key(agent, found), names.SKILL))


def _transcript_tail(path):
    """대화 기록의 끝부분(글) — 못 읽으면 None."""
    if not isinstance(path, str) or not os.path.isfile(path):
        return None
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - TAIL_BYTES))
            return f.read().decode("utf-8", "replace")
    except OSError:
        return None
