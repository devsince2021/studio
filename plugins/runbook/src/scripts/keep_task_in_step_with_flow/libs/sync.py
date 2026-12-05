"""task 와 같은 이름 흐름의 짝 맞추기 — 두 훅(after·stop)이 같이 쓰는 판정과 글.

짝은 이름으로 찾는다: 흐름 이름 = task 폴더 이름 <번호>-<이름>, 리드 = task 의 에이전트. 단 task 이력에 흐름 묶음(runbook bind —
공용 libs/binding.py 의 꼴)이 있으면 그 흐름이 짝이다(이름 짝 대신 — 옛 이름으로 연 흐름). 묶음은 task show 의 이력으로 하나씩 읽는다.
흐름 상태는 coding-tools 에 묻고(coding-job state — 닫힌 흐름까지, 여럿 한 번에), task 는 tasks 에 묻는다(task list — done 이면 done 이 된 때
done_at). 짝 흐름이 없으면(none) 그 task 는 보지 않는다.
"""
import datetime

from libs import binding
from libs.errors import Stop
from keep_task_in_step_with_flow.libs import names, packages


def tasks_of(agent, cwd):
    """task list — {agent, tasks:[{number, name, state}]}. agent 가 없으면 tasks 의 규칙(작업 경로 폴더 이름)."""
    return packages.ok("task", ["list"] + (["--agent", agent] if agent else []), cwd=cwd)


def name_flow(task):
    """task 의 이름 짝 흐름 — 흐름 이름 규칙 밖이면 None(그 이름의 흐름이 있을 수 없다)."""
    flow = "%d-%s" % (task["number"], task["name"])
    return flow if names.FLOW_NAME.match(flow) else None


def flow_of(task):
    """task 의 짝 흐름 — with_flows 가 붙인 칸(묶음 또는 이름 짝), 없으면 None."""
    return task.get("flow")


def watched(tasks, now):
    """볼 task — 끝나지 않은 것과 done 이 된 지 names.DONE_DAYS 일 안의 것."""
    return [t for t in tasks if t["state"] in names.UNFINISHED or (t["state"] == names.DONE and recent_done(t, now))]


def with_flows(tasks, agent, cwd, notes):
    """task 마다 짝 흐름(칸 flow)과 묶였나(칸 bound)를 붙인다 — 묶음이 있으면 그 흐름, 없으면 이름 짝. 묶음은 task show 로 하나씩
    읽는다(이력은 tasks list 에 없다). 다른 task 에 묶인 흐름은 이름 짝으로 보지 않는다(흐름 하나 ↔ task 하나).
    task 하나 때문에 나머지를 놓지 않는다 — task show 가 실패한 task 와 묶음 이름이 흐름 이름 규칙 밖인 task(손으로 쓴 `task note`
    줄은 bind 의 거절을 건너뛴다 — 그 이름을 coding-job state 에 넘기면 coding-tools 가 멈춘다)는 짝 흐름 없이(flow None) 두고 notes 에
    한 줄씩 남긴다."""
    out = []
    for task in tasks:
        label = "%s/%d-%s" % (agent, task["number"], task["name"])
        try:
            shown = packages.ok("task", ["show", str(task["number"]), "--agent", agent], cwd=cwd)
        except Stop as stop:
            notes.append("task %s 의 묶음을 읽지 못해 이 task 는 맞추지 않는다(%s)" % (label, " ".join(str(stop).split())[:200]))
            out.append(dict(task, flow=None, bound=False))
            continue
        bound = binding.bound(shown.get("history"))
        if bound and not names.FLOW_NAME.match(bound):
            notes.append("task %s 의 묶음 이름 %r 이 흐름 이름 규칙 밖이라 이 task 는 맞추지 않는다 — 손으로 쓴 묶음 줄이면 runbook"
                         " 의 unbind %d 로 풀고 bind 로 다시 묶는다" % (label, bound, task["number"]))
            out.append(dict(task, flow=None, bound=True))
            continue
        out.append(dict(task, flow=bound or name_flow(task), bound=bool(bound)))
    taken = set(t["flow"] for t in out if t["bound"] and t["flow"])
    return [t if t["bound"] or t["flow"] not in taken else dict(t, flow=None) for t in out]


def flow_states(flows, lead, cwd):
    """coding-job state — {흐름: 상태}. 한 번에 묻는다."""
    if not flows:
        return {}
    got = packages.ok("coding-job", ["state"] + list(flows) + ["--lead", lead], cwd=cwd)
    return dict((row["flow"], row["state"]) for row in got["flows"])


def out_of_step(agent, tasks, states):
    """어긋난 짝 [(task 줄, 흐름, 흐름 상태, 있어야 할 task 상태 또는 None)] — 흐름이 있는 것만.
    끝나지 않은 task 는 짝의 상태로 옮기고, done 인 task 의 흐름이 아직 열림·멈춤이면(거꾸로 어긋남) 있어야 할 상태는 None —
    done 은 되돌리지 않으니(tasks 에 done 에서 나가는 길이 없다) 흐름을 닫는다."""
    out = []
    for task in tasks:
        flow = flow_of(task)
        state = states.get(flow)
        want = names.PAIRS.get(state)
        if flow and task["state"] in names.UNFINISHED and want and task["state"] != want:
            out.append((task, flow, state, want))
        elif flow and task["state"] == names.DONE and state in names.STILL_OPEN:
            out.append((task, flow, state, None))
    return out


def recent_done(task, now):
    """done 이 된 지 문턱(names.DONE_DAYS) 안인가 — tasks list 의 done_at 으로. 시각이 없거나 못 읽으면 아니다(보지 않는다)."""
    try:
        at = datetime.datetime.fromisoformat(task.get("done_at"))
    except (TypeError, ValueError):
        return False
    if at.tzinfo is None:
        at = at.astimezone()
    return now - at <= datetime.timedelta(days=names.DONE_DAYS)


def moves(task, want):
    """task 를 want 로 옮기는 명령들 — open 에서 done 으로는 바로 가는 길이 없어 active 를 거친다(tasks 의 받는 길)."""
    steps = ["active", want] if task["state"] == "open" and want == "done" else [want]
    return ["%s move %d %s --agent %s" % (_task_line(), task["number"], step, task["agent"]) for step in steps]


def _task_line():
    return 'python3 "%s"' % packages.entry("task")


def line(agent, task, flow, state, want):
    """어긋난 짝 하나의 글 — 'task <리드>/<번호>-<이름> 을 <상태> 로 옮긴다(…): `명령`', 거꾸로 어긋남(want None)은 흐름을 닫는 명령."""
    label = "%d-%s" % (task["number"], task["name"])
    pair = ("묶인 흐름 %s " % flow) if task.get("bound") else "같은 이름 흐름"
    if want is None:
        job = 'python3 "%s"' % packages.entry("coding-job")
        return ("- task %s/%s 은 done 인데 %s이 아직 %s(%s)이다 — 일이 끝났으면 흐름을 닫는다: `%s merge %s --lead %s`"
                " 또는 `%s abandon %s \"<까닭>\" --lead %s` (done 은 되돌리지 않는다)"
                % (agent, label, pair, names.STILL_OPEN[state], state, job, flow, agent, job, flow, agent))
    task = dict(task, agent=agent)
    return ("- task %s/%s 을 %s 로 옮긴다(지금 %s, %s은 %s): `%s`"
            % (agent, label, want, task["state"], pair, state, "` 뒤 `".join(moves(task, want))))


def key(agent, found):
    """막은 까닭의 열쇠 줄 — 같은 까닭인지 대화 기록에서 견줄 글(JSON 으로 감싸도 바뀌지 않는 글자만)."""
    return "(맞출 것: %s)" % ", ".join(
        "%s/%s done<%s" % (agent, flow, state) if want is None else "%s/%s %s>%s" % (agent, flow, task["state"], want)
        for task, flow, state, want in found)
