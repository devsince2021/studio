"""bind·unbind — 이미 열린 흐름(이름이 task 폴더 이름과 달라도)을 있는 task 에 묶고, 틀린 묶음을 푼다.

runbook 이 생기기 전에 옛 이름으로 연 흐름은 이름 짝(흐름 이름 = task 폴더 이름 <번호>-<이름>)이 없어 task 와 잇지 못한다. 묶음은
task 의 이력에 한 줄로 적는다(tasks 의 `task note` — 공용 libs/binding.py 의 꼴). runbook 은 자기 기록을 두지 않고, 흐름(coding-tools)은
건드리지 않는다 — 흐름이 있는지·지금 상태는 `coding-job state`로 묻기만 한다.

bind 의 거절(아무것도 쓰기 전에):
  - 흐름 이름이 흐름 이름 규칙 밖 · task 가 없음 · task 가 done
  - 흐름이 없음(coding-job state 가 none — 리드는 task 의 에이전트)
  - task 가 이미 다른 흐름에 묶임(먼저 unbind) · task 의 이름 짝 흐름이 이미 있음(task 하나 ↔ 흐름 하나)
  - 그 흐름이 이미 다른 task 에 묶임 · 그 흐름이 다른 task 의 이름 짝
unbind 의 거절: 묶인 흐름이 없음(이름 짝은 풀 수 없다 — 이름이 곧 짝이다).
"""
import os
import re

from libs import binding
from libs.errors import Stop
from open_flow_from_task.libs import names, packages

AGENT_ENV = "STUDIO_AGENT"
TASK_ARG = re.compile(r"^([1-9][0-9]*)(?:-(.+))?$")
USAGE = "쓰는 법: bind <번호>|<번호>-<이름> <흐름> [--lead <이름>] · unbind <번호>|<번호>-<이름> [--lead <이름>]"


def _parse(argv, want):
    """(위치 인자들, --lead). 위치 인자 수가 want 가 아니면 멈춘다."""
    words, lead, i = [], None, 0
    while i < len(argv):
        key, eq, value = argv[i].partition("=")
        if key == "--lead":
            if not eq:
                if i + 1 >= len(argv):
                    raise Stop("--lead 에 값이 없다")
                value = argv[i + 1]
                i += 1
            lead = value
        elif argv[i].startswith("-"):
            raise Stop("모르는 칸: %s — %s" % (argv[i], USAGE))
        else:
            words.append(argv[i])
        i += 1
    if len(words) != want:
        raise Stop(USAGE)
    return words, lead


def _agent(lead):
    session = os.environ.get(AGENT_ENV) or None
    if lead and session and lead != session:
        raise Stop("지금 세션의 에이전트 이름은 %s 다 — --lead %s 로 부르거나 --lead 를 뺀다" % (session, session))
    return lead or session


def _task(arg, agent):
    """task show 의 결과 — 번호나 <번호>-<이름> 으로. 이름이 다르면 멈춘다."""
    m = TASK_ARG.match(arg)
    if not m:
        raise Stop("task 는 번호나 <번호>-<이름> 으로 준다: %s" % arg)
    number = int(m.group(1))
    seen = packages.ok("task", ["show", str(number)] + (["--agent", agent] if agent else []))
    if m.group(2) not in (None, seen["name"]):
        raise Stop("task %s 의 이름은 %s 다 — %d-%s 로 부른다" % (seen["task"], seen["name"], number, seen["name"]))
    return seen


def _name_flow(number, name):
    flow = "%d-%s" % (number, name)
    return flow if names.FLOW_NAME.match(flow) else None


def _states(flows, lead):
    got = packages.ok("coding-job", ["state"] + list(flows) + ["--lead", lead])
    return dict((row["flow"], row["state"]) for row in got["flows"])


def bind_(argv):
    (arg, flow), lead = _parse(argv, 2)
    if not names.FLOW_NAME.match(flow):
        raise Stop("흐름 이름 %r 이 흐름 이름 규칙에 맞지 않는다(영문·숫자·'-', 64자까지) — coding-job 의 흐름 이름을 그대로 준다" % flow)
    agent = _agent(lead)
    packages.entry("task")
    packages.entry("coding-job")
    seen = _task(arg, agent)
    owner = seen["task"].split("/", 1)[0]
    if seen["state"] == "done":
        raise Stop("task %s 는 끝났다(done) — 끝난 task 에는 흐름을 묶지 않는다" % seen["task"])
    already = binding.bound(seen["history"])
    if already == flow:
        raise Stop("task %s 는 이미 흐름 %s 에 묶여 있다" % (seen["task"], flow))
    if already:
        raise Stop("task %s 는 이미 흐름 %s 에 묶여 있다 — task 하나에 흐름 하나. 잘못 묶었으면 먼저 푼다: `%s %d`"
                   % (seen["task"], already, names.UNBIND, seen["number"]))
    own = _name_flow(seen["number"], seen["name"])
    states = _states([flow] + ([own] if own and own != flow else []), owner)
    if own == flow:
        raise Stop("흐름 %s 는 task %s 의 이름 짝이다 — 묶지 않아도 짝이다" % (flow, seen["task"]))
    _not_taken(flow, seen, owner)
    if states.get(flow, "none") == "none":
        raise Stop("흐름 %s 가 없다(리드 %s 의 흐름 가운데 연 적이 없다 — coding-job state 가 none) — 있는 흐름만 묶는다"
                   % (flow, owner))
    if own and states.get(own, "none") != "none":
        raise Stop("task %s 는 이미 이름 짝 흐름 %s 가 있다(%s) — task 하나에 흐름 하나" % (seen["task"], own, states[own]))
    made = packages.ok("task", ["note", str(seen["number"]), binding.bind_line(flow), "--agent", owner])
    return {"task": seen["task"], "number": seen["number"], "name": seen["name"], "state": seen["state"],
            "flow": flow, "flow_state": states[flow], "lead": owner, "commit": made["commit"]}


def _not_taken(flow, seen, owner):
    """그 흐름이 이 리드의 다른 task 의 짝(이름 짝이나 묶음)이면 멈춘다 — 끝난 task 까지 본다(task 마다 show 한 번)."""
    for other in packages.ok("task", ["list", "--agent", owner])["tasks"]:
        if other["number"] == seen["number"]:
            continue
        ref = "%s/%d" % (owner, other["number"])
        if _name_flow(other["number"], other["name"]) == flow:
            raise Stop("흐름 %s 는 task %s 의 이름 짝이다 — 다른 task 에 묶지 않는다" % (flow, ref))
        shown = packages.ok("task", ["show", str(other["number"]), "--agent", owner])
        if binding.bound(shown["history"]) == flow:
            raise Stop("흐름 %s 는 이미 task %s 에 묶여 있다 — 잘못 묶었으면 먼저 푼다: `%s %d`"
                       % (flow, ref, names.UNBIND, other["number"]))


def unbind_(argv):
    (arg,), lead = _parse(argv, 1)
    agent = _agent(lead)
    packages.entry("task")
    seen = _task(arg, agent)
    owner = seen["task"].split("/", 1)[0]
    flow = binding.bound(seen["history"])
    if flow is None:
        raise Stop("task %s 는 묶인 흐름이 없다(이름 짝 %d-%s 는 풀 수 없다 — 이름이 곧 짝이다)"
                   % (seen["task"], seen["number"], seen["name"]))
    made = packages.ok("task", ["note", str(seen["number"]), binding.unbind_line(flow), "--agent", owner])
    return {"task": seen["task"], "number": seen["number"], "name": seen["name"], "state": seen["state"],
            "flow": flow, "lead": owner, "commit": made["commit"]}
