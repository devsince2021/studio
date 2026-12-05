"""open — 코딩 흐름을 task 에서 연다. 차례:

  리드(에이전트) 이름 → 이웃 플러그인 → task 찾기·열기(--new: 같은 이름의 끝나지 않은 task 가 있으면 그것) → 흐름 이름 규칙 →
  요구사항 들여놓기(task requirements — 꼴 검사·커밋은 tasks 의 일) →
  coding-job open <번호>-<이름> --requirements <task 의 requirements.md> --lead <task 의 에이전트> [넘겨받은 인자]
관계만 본다 — task 의 상태는 옮기지 않는다(흐름에 맞춰 옮기는 것은 에이전트, 케이스 keep_task_in_step_with_flow 가 강제).

중간에 멈추면 이미 한 것은 그대로 두고, 멈춘 자리·까닭·이미 한 것을 알린다 — 같은 명령을 다시 부르면 이어 간다.
"""
import json
import os
import re

from libs import binding
from libs.errors import Stop
from open_flow_from_task.libs import names, packages

AGENT_ENV = "STUDIO_AGENT"  # 세션의 에이전트 이름(agents 가 세션을 띄울 때 넣는다 — 축 사이에 공유하는 약속)
OWN_VALUES = ("--new", "--requirements", "--lead")
TASK_ARG = re.compile(r"^([1-9][0-9]*)(?:-(.+))?$")


def parse(argv):
    """자기 칸(<task>·--new·--requirements·--lead)을 고르고 나머지는 그대로 coding-job open 에 넘긴다(`--` 뒤는 모두 넘김)."""
    got = {"task": None, "new": None, "requirements": None, "lead": None, "rest": []}
    i = 0
    while i < len(argv):
        word = argv[i]
        if word == "--":
            got["rest"] += argv[i + 1:]
            break
        key, eq, value = word.partition("=")
        if key in OWN_VALUES:
            if not eq:
                if i + 1 >= len(argv):
                    raise Stop("%s 에 값이 없다" % key)
                value = argv[i + 1]
                i += 1
            got[key[2:]] = value
        elif word.startswith("-"):
            got["rest"].append(word)
            if not eq and i + 1 < len(argv) and not argv[i + 1].startswith("-"):
                got["rest"].append(argv[i + 1])
                i += 1
        elif got["task"] is None:
            got["task"] = word
        else:
            got["rest"].append(word)
        i += 1
    return got


def _flow_name(number, name):
    flow = "%d-%s" % (number, name)
    if not names.FLOW_NAME.match(flow):
        raise Stop("흐름 이름 %r 이 흐름 이름 규칙에 맞지 않는다 — %s" % (flow, names.FLOW_RULE))
    return flow


def open_(argv):
    o = parse(argv)
    if (o["task"] is None) == (o["new"] is None):
        raise Stop("쓰는 법: open <번호>|<번호>-<이름> [--requirements <파일>] 또는 open --new <이름> --requirements <파일> "
                   "(둘 가운데 하나)")
    session = os.environ.get(AGENT_ENV) or None
    if o["lead"] and session and o["lead"] != session:
        raise Stop("지금 세션의 에이전트 이름은 %s 다 — --lead %s 로 부르거나 --lead 를 뺀다" % (session, session))
    agent = o["lead"] or session
    packages.entry("task")  # 이웃이 없으면 무엇을 하기 전에 멈춘다
    packages.entry("coding-job")
    with_agent = ["--agent", agent] if agent else []
    did = []  # 이번에 한 것(결과의 notices) — 맨 앞 칸은 찾은 task(멈춤 글에만)
    try:
        return _run(o, with_agent, did)
    except Stop as stop:
        if not did:
            raise
        found, made = did[0], did[1:]
        raise Stop("%s\n여기서 멈췄다(%s) — 이미 한 것은 그대로 둔다%s. 고친 뒤 같은 명령을 다시 부르면 이어 간다."
                   % (stop, found, ": " + "; ".join(made) if made else ""))


def _run(o, with_agent, did):
    task = packages.ok("task", ["list"] + with_agent)
    if o["new"] is not None:
        same = [t for t in task["tasks"] if t["name"] == o["new"] and t["state"] != "done"]
        if len(same) > 1:
            raise Stop("이름이 %s 인 끝나지 않은 task 가 여럿이다(%s) — 번호로 부른다"
                       % (o["new"], ", ".join(str(t["number"]) for t in same)))
        if same:
            number = same[0]["number"]
        else:
            _flow_name(max([t["number"] for t in task["tasks"]] or [0]) + 1, o["new"])  # 만들기 전에 본다
            made = packages.ok("task", ["open", o["new"]] + with_agent)
            number = made["number"]
            did += ["task %s" % made["task"], "task %s 를 열었다" % made["task"]]
    else:
        m = TASK_ARG.match(o["task"])
        if not m:
            raise Stop("task 는 번호나 <번호>-<이름> 으로 준다: %s" % o["task"])
        number = int(m.group(1))
    seen = packages.ok("task", ["show", str(number)] + with_agent)
    if not did:
        did.append("task %s" % seen["task"])
    if o["task"] is not None and TASK_ARG.match(o["task"]).group(2) not in (None, seen["name"]):
        raise Stop("task %s 의 이름은 %s 다 — %d-%s 로 부른다" % (seen["task"], seen["name"], number, seen["name"]))
    flow = _flow_name(number, seen["name"])
    if seen["state"] == "done":
        raise Stop("task %s 는 끝났다(done) — 새 task 로 연다" % seen["task"])
    bound = binding.bound(seen["history"])
    if bound:
        raise Stop("task %s 는 이미 흐름 %s 에 묶여 있다 — task 하나에 흐름 하나. 그 흐름으로 일하거나, 잘못 묶었으면 먼저 푼다: `%s %d`"
                   % (seen["task"], bound, names.UNBIND, number))
    args = ["requirements", str(number)] + (["--from", os.path.abspath(o["requirements"])] if o["requirements"] else [])
    req = packages.ok("task", args + with_agent)
    if req["changed"]:
        did.append("요구사항을 들여놓았다(커밋 %s)" % req["commit"][:12])
    # task 의 상태는 옮기지 않는다 — 이 케이스는 관계(같은 이름·이 리드의 task·요구사항 꼴)만 본다. 흐름에 맞춰 task 를 옮기는
    # 것은 에이전트이고, 케이스 keep_task_in_step_with_flow 의 훅이 강제한다.
    lead = seen["task"].split("/", 1)[0]
    code, out, err = packages.call("coding-job", ["open", flow, "--requirements", req["file"], "--lead", lead] + o["rest"])
    if code != 0:
        raise Stop("coding-job open 이 멈췄다: %s" % (err.strip() or "종료 코드 %d" % code))
    try:
        result = json.loads(out)
    except ValueError:
        result = {"output": out.strip()}
    return {"task": {"task": seen["task"], "number": number, "name": seen["name"], "state": seen["state"],
                     "folder": seen["folder"], "requirements": req["file"]},
            "flow": flow, "lead": lead, "coding_job": result, "notices": did[1:]}
