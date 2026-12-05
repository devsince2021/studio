"""부모와 윗선 — 에이전트마다 부모 하나(hierarchy 패키지가 그 홈의 기록 자리에 맡아 둔다). 이 모듈은 엮기만 한다: 홈의 기록 자리는
agent-home show 의 records 로 받아 hierarchy 에 건네고(기록 파일은 열지 않는다), 부모에게 닿는 길은 kind 로 가른다.

적는 때: agent start 가 새로 만들 때(홈을 새로 열 때)와 adopt — 부른 쪽을 부모로(decide). 이미 있는 에이전트에는 agent parent
<이름> --set <부모>(소급). 들인 에이전트의 등록을 풀 때(remove) 들일 때 적은 부모 기록도 걷는다.

부른 쪽(caller) 알기:
  ① 환경 STUDIO_AGENT(agent 가 띄우는 세션 환경에 그 에이전트 이름을 넣는다 — launch) — 그 이름의 플러그인 에이전트가 이 기기에
     있으면 kind agent. 없으면 멈춘다(환경이 틀렸다).
  ② 아니면 손으로 띄운 세션 — 지금 Claude 홈(CLAUDE_CONFIG_DIR, 없으면 ~/.claude)이 세팅 sessions 의 세션 가리킴(이 기기의 것 —
     machine 없음 또는 이 기기)의 home 과 같은 것이 하나면 그 이름(kind session). 둘 이상이면 folder 가 지금 자리(cwd)를 담는
     것으로 좁힌다. 하나가 아니면 멈춘다 — --parent <이름> 으로 준다.
꼭대기(부모 없음)는 손 세션과 adopt --root 로 밝혀 들인 루트뿐이다 — 플러그인이 만든(start) 에이전트는 늘 부모가 있다(부른 쪽을
모르면 만들지 않는다). 루트는 부모 기록이 없다는 것 하나로 안다(따로 적지 않는다).

부모에게 보내기(deliver): kind agent 면 플러그인 에이전트끼리의 send(그 기기), kind session 이면 세팅 sessions 의 세션 가리킴으로
살아 있는 소켓에(upward.to_session). 부모가 응답 없을 때 위로(조부모로) 올리지 않는다.
"""
import json
import os

from agent.libs import packages, upward
from libs.errors import Stop

ENV = "STUDIO_AGENT"  # 플러그인이 띄운 세션 환경의 제 이름 — 그 세션이 부르는 agent 가 부른 쪽을 안다
BY_START, BY_ADOPT, BY_SET = "agent start", "agent adopt", "agent parent --set"
LOCAL = ["sh", "-c"]
HOME_ENV = "CLAUDE_CONFIG_DIR"
NO_CALLER = ("부른 쪽을 모른다 — %s — 부모를 --parent <이름>(플러그인 에이전트 또는 세팅 %s 의 이름)으로 준다(꼭대기는 손 세션뿐이다 — "
             "플러그인이 만드는 에이전트는 늘 부모가 있다)")
NO_PARENT = ("에이전트 %s 에 부모 기록이 없다 — 위로 보낼 곳이 없다(이 기능 전에 만든 에이전트면 agent parent %s --set <부모> 로 "
             "적는다)")
ONLY_NEW = "--parent 는 새로 만들 때만 적는다(이미 있는 에이전트) — 바꾸려면 agent parent %s --set <부모>"


def _flow():
    from agent.libs import flow  # flow 가 이 모듈을 쓰므로 여기서
    return flow


def records(agent):
    return agent.home("show")["records"]


def _book(agent, *args):
    return packages.ok("hierarchy", ["parent"] + list(args) + ["--records", records(agent), "--exec-prefix", agent.prefix])


def get(agent):
    """그 에이전트의 부모 기록(없으면 None). 기록이 깨졌으면 hierarchy 의 까닭으로 멈춘다."""
    return _book(agent, "get")["parent"]


def peek(agent, notices):
    """info·state 몫 — 못 읽으면 멈추지 않고 notices 에 한 줄, None."""
    try:
        return get(agent)
    except Stop as stop:
        notices.append("부모 기록을 읽지 못했다 — %s" % " ".join(str(stop).split())[:300])
        return None


def put(agent, row, by):
    """부모를 적는다. hierarchy set 의 결과({"file", "parent", "replaced"})."""
    return _book(agent, "set", "--name", row["name"], "--machine", row["machine"], "--kind", row["kind"], "--by", by)


def drop(agent):
    return _book(agent, "remove")


def _here():
    """이 기기의 이름(place workspace root)."""
    return packages.ok("workspace", ["root"])["machine"]


def _agent_row(name):
    """그 이름의 플러그인 에이전트(이 기기 — 작업 경로와 홈이 있다)면 {"name", "machine", "kind": "agent"}, 아니면 None."""
    flow = _flow()
    try:
        agent = flow.Agent(name)
    except Stop:
        return None
    if not agent.exists or not agent.home("show")["exists"]:
        return None
    return {"name": name, "machine": agent.machine, "kind": "agent"}


def resolve(name):
    """준 이름(--parent·--set)의 부모 — 플러그인 에이전트가 먼저, 아니면 세팅 sessions 의 세션 가리킴. 둘 다 아니면 멈춘다."""
    if not name or "/" in name:
        raise Stop("부모 이름이 비었거나 / 가 있다: %r" % name)
    row = _agent_row(name)
    if row:
        return row
    point = upward.point_for(name)
    if point:
        return {"name": name, "machine": point.get("machine") or _here(), "kind": "session"}
    raise Stop("부모 %s 를 찾지 못했다 — 이 기기의 플러그인 에이전트도, 세팅 %s 의 세션 가리킴도 아니다" % (name, upward.WHERE))


def _inside(path, folder):
    path, folder = os.path.realpath(path), os.path.realpath(folder)
    return path == folder or path.startswith(folder.rstrip("/") + "/")


def caller():
    """이 명령을 부른 쪽 — {"name", "machine", "kind"}. 모르면 까닭과 함께 멈춘다(머리말 ①·②)."""
    name = os.environ.get(ENV)
    if name:
        row = _agent_row(name)
        if not row:
            raise Stop(NO_CALLER % ("환경 %s=%s 인데 이 기기에 그 이름의 에이전트가 없다" % (ENV, name), upward.WHERE))
        return row
    home = os.environ.get(HOME_ENV) or os.path.join(os.path.expanduser("~"), ".claude")
    here = None
    found = []
    for pname, point in sorted(upward.table().items()):
        if not upward.point_ok(point) or os.path.realpath(point["home"]) != os.path.realpath(home):
            continue
        if point.get("machine"):
            here = here or _here()
            if point["machine"] != here:
                continue
        found.append((pname, point))
    if len(found) > 1:
        cwd = os.getcwd()
        found = [(pname, point) for pname, point in found if point.get("folder") and _inside(cwd, point["folder"])]
    if len(found) != 1:
        why = ("지금 Claude 홈 %s 와 맞는 세션 가리킴이 %s" % (home, "없다" if not found else "%d개다" % len(found)))
        raise Stop(NO_CALLER % (why, upward.WHERE))
    pname = found[0][0]
    return {"name": pname, "machine": found[0][1].get("machine") or here or _here(), "kind": "session"}


def decide(given=None):
    """새로 만들 에이전트의 부모 — 준 이름(--parent)이면 그것, 아니면 부른 쪽."""
    return resolve(given) if given else caller()


def deliver(row, text, sender):
    """부모에게 한 줄 — kind 로 길을 가른다. 결과 JSON(route agent·upward-session)."""
    if row["kind"] == "agent":
        got = _flow().send(row["name"], text, sender, row["machine"], attach=False)
    else:
        point = upward.point_for(row["name"])
        if point is None:
            raise Stop(upward.missing(row["name"]))
        got = upward.to_session(row["name"], point, text, sender)
    got["upward"] = True
    got["parent"] = row
    return got


def up(to, text, sender=None):
    """send <to> <글> --upward — 보내는 쪽(--from, 없으면 환경 STUDIO_AGENT)의 부모에게. to 는 그 부모여야 한다."""
    me = sender or os.environ.get(ENV)
    if not me:
        raise Stop("--upward 는 보내는 쪽 에이전트를 알아야 한다 — --from <제 이름>(플러그인이 띄운 세션은 환경 %s 로 안다)" % ENV)
    agent = _flow().Agent(me)
    if not agent.exists or not agent.home("show")["exists"]:
        raise Stop("보내는 쪽 %s 가 이 기기의 에이전트가 아니다(작업 경로·홈이 없다) — 부모를 모른다" % me)
    row = get(agent)
    if row is None:
        raise Stop(NO_PARENT % (me, me))
    if to != row["name"]:
        raise Stop("받는 쪽 %s 는 %s 의 부모가 아니다 — 부모는 %s 다(%s)" % (to, me, row["name"], row["kind"]))
    if not text or not text.strip():
        raise Stop("보낼 글이 비었다")
    return deliver(row, text, me)


def show(name, machine=None):
    """agent parent <이름> — 그 에이전트의 부모 기록."""
    agent = _own(name, machine)
    got = _book(agent, "get")
    return {"name": name, "machine": agent.machine, "parent": got["parent"], "file": got["file"]}


def set_(name, parent_name, machine=None):
    """agent parent <이름> --set <부모> — 이미 있는 에이전트에 부모를 적는다(소급·바꾸기)."""
    if parent_name == name:
        raise Stop("자기 자신을 부모로 적지 않는다: %s" % name)
    agent = _own(name, machine)
    row = resolve(parent_name)
    got = put(agent, row, BY_SET)
    return {"name": name, "machine": agent.machine, "parent": got["parent"], "replaced": got["replaced"],
            "file": got["file"]}


def _own(name, machine):
    agent = _flow().Agent(name, machine)
    if not agent.exists or not agent.home("show")["exists"]:
        raise Stop("에이전트 %s 가 없다(%s 기기 — 작업 경로·홈)" % (name, agent.machine))
    return agent


def of_home(home, cwd):
    """질문 창 훅 몫 — 그 Claude 홈(이 기기)의 부모 기록(없으면 None). 홈의 기록 자리는 agent-home 에게 묻는다(--home)."""
    shown = packages.ok("agent-home", ["show", "--folder", cwd, "--home", home, "--exec-prefix", json.dumps(LOCAL)])
    return packages.ok("hierarchy", ["parent", "get", "--records", shown["records"],
                                     "--exec-prefix", json.dumps(LOCAL)])["parent"]
