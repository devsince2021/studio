"""task 명령이 하는 일. 아래 넷은 packages.call 로만 부르고, 작업 폴더를 --folder 로 넘긴다.

커밋 글: 'task <에이전트>/<번호>: <동작> — <요약>'.
"""
import os
import re

from task.libs import packages, place, records, save
from libs.errors import Stop

TAKEN_REASON = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*/[1-9][0-9]*$")
DONE_LINE = re.compile(r"^진행 상태 \S+ → done$")  # move 가 남기는 이력 줄(아래 move 의 글과 같은 꼴)


class Here(object):
    """지금 자리: 작업 경로 루트와 에이전트 이름."""

    def __init__(self, agent=None):
        self.root = place.top()
        self.agent = place.agent(self.root, agent)

    def ref(self, number):
        return "%s/%d" % (self.agent, number)

    def task(self, number):
        folder, data = place.find(self.root, self.agent, number)
        return folder, data


def _one_line(name, text):
    if not text.strip():
        raise Stop("%s 이 비었다" % name)
    if "\n" in text or "\r" in text:
        raise Stop("%s 은 한 줄이어야 한다(줄바꿈이 들어 있다)" % name)
    return text.strip()


def _files(folder, names):
    return [os.path.join(folder, name) for name in names]


def open_(agent, name):
    """작업을 연다. 뿌리는 세팅의 by_agent → default → 기본 차례로 풀어 task.json 의 records 에 박는다."""
    here = Here(agent)
    place.check_name(name)
    root_name = records.root_for(here.root, here.agent)
    number = place.next_number(here.root, here.agent)
    agent_dir = place.agent_dir(here.root, here.agent, root_name)
    folder = os.path.join(agent_dir, "%d-%s" % (number, name))
    made, up = [], agent_dir
    while up != here.root and not os.path.isdir(up):  # 새로 만드는 폴더들, 바깥부터
        made.insert(0, up)
        up = os.path.dirname(up)
    made.append(folder)

    def change():
        os.makedirs(folder)
        place.write(folder, {"number": number, "name": name, "records": root_name})
        packages.call("progress", "init", folder=folder)
        packages.call("requirements", "new", folder=folder)
        packages.call("history", "new", folder=folder)
        packages.call("carry", "new", folder=folder)
        packages.call("history", "add", folder=folder, text="열림 — %s" % name)

    files = _files(folder, ("task.json", "requirements.md", "history.md", "carry.md"))
    commit = save.commit(here.root, files, "task %s: open — %s" % (here.ref(number), name), change, made)
    return {"task": here.ref(number), "folder": folder, "number": number, "name": name,
            "state": "open", "records": root_name, "commit": commit}


def move(agent, number, to):
    here = Here(agent)
    folder, _ = here.task(number)
    save.clean(here.root, folder)
    way = packages.call("progress", "path", folder=folder, to=to)
    if not way["allowed"]:
        raise Stop("받지 않는 길이다: %s → %s" % (way["from"], to))
    passed, names = [], ["task.json", "history.md"]
    if way["gate"] == "requirements":
        seen = packages.call("requirements", "check", folder=folder)
        if not seen["ok"]:
            raise Stop("요구사항 꼴이 맞지 않아 %s → %s 로 옮기지 않는다:\n- %s"
                       % (way["from"], to, "\n- ".join(seen["problems"])))
        passed.append("requirements")
        names.append("requirements.md")
    elif way["gate"]:
        raise Stop("모르는 검사다: %s" % way["gate"])

    def change():
        packages.call("progress", "move", folder=folder, to=to, passed=passed)
        packages.call("history", "add", folder=folder, text="진행 상태 %s → %s" % (way["from"], to))

    title = "task %s: move %s → %s" % (here.ref(number), way["from"], to)
    commit = save.commit(here.root, _files(folder, names), title, change)
    return {"task": here.ref(number), "from": way["from"], "to": to, "commit": commit}


def note(agent, number, text):
    here = Here(agent)
    text = _one_line("이력 글", text)
    folder, _ = here.task(number)
    save.clean(here.root, folder)

    def change():
        packages.call("history", "add", folder=folder, text=text)

    commit = save.commit(here.root, _files(folder, ["history.md"]), "task %s: note" % here.ref(number), change)
    return {"task": here.ref(number), "commit": commit}


def carry(agent, number, text, to):
    here = Here(agent)
    text = _one_line("넘길 일 내용", text)
    folder, _ = here.task(number)
    save.clean(here.root, folder)
    made = {}

    def change():
        made.update(packages.call("carry", "add", folder=folder, text=text, to=to))
        head = "넘길 일 %d 남김" % made["number"] + (" (→ %s)" % made["to"] if made["to"] else "")
        packages.call("history", "add", folder=folder, text="%s: %s" % (head, text))

    def title():
        return "task %s: carry — 넘길 일 %d open" % (here.ref(number), made["number"])

    commit = save.commit(here.root, _files(folder, ["carry.md", "history.md"]), title, change)
    return {"task": here.ref(number), "carry": made, "commit": commit}


def settle(agent, number, carry_number, state, reason):
    here = Here(agent)
    reason = _one_line("근거", reason)
    if state == "taken" and not TAKEN_REASON.match(reason):
        raise Stop("taken 의 근거는 받은 작업 '<에이전트 이름>/<번호>' 다: %s" % reason)
    folder, _ = here.task(number)
    save.clean(here.root, folder)
    made = {}

    def change():
        made.update(packages.call("carry", "settle", folder=folder, number=carry_number,
                                  state=state, reason=reason))
        packages.call("history", "add", folder=folder,
                      text="넘길 일 %d %s — %s" % (carry_number, state, reason))

    title = "task %s: settle — 넘길 일 %d %s" % (here.ref(number), carry_number, state)
    commit = save.commit(here.root, _files(folder, ["carry.md", "history.md"]), title, change)
    return {"task": here.ref(number), "carry": made, "commit": commit}


def requirements(agent, number, source):
    """요구사항을 들여놓는다 — source(파일)의 글을 그 작업의 requirements.md 로(없으면 그 자리의 글 그대로), 꼴 검사를 통과해야
    하고, 그 파일만 커밋한다. 글이 같고 커밋돼 있으면 꼴만 보고 바꾸지 않는다(changed false). 끝난 작업은 받지 않는다."""
    here = Here(agent)
    folder, _ = here.task(number)
    if packages.call("progress", "show", folder=folder)["state"] == "done":
        raise Stop("끝난 작업의 요구사항은 바꾸지 않는다: %s" % here.ref(number))
    target = os.path.join(folder, "requirements.md")
    given = target if source is None else os.path.abspath(source)
    try:
        with open(given, encoding="utf-8") as f:
            text = f.read()
    except (OSError, ValueError) as error:
        raise Stop("요구사항 파일을 읽지 못했다(없다·글이 아님): %s — %s" % (given, error))
    dirty = place.git(here.root, "status", "--porcelain", "--untracked-files=all", "--", target)
    if dirty.returncode != 0:
        raise Stop("git status 실패: %s" % dirty.stderr.strip())
    try:
        with open(target, encoding="utf-8") as f:
            same = f.read() == text
    except OSError:
        same = False
    if same and not dirty.stdout.strip():
        seen = packages.call("requirements", "check", folder=folder)
        if not seen["ok"]:
            raise Stop("요구사항 꼴이 맞지 않는다(%s):\n- %s" % (target, "\n- ".join(seen["problems"])))
        return {"task": here.ref(number), "file": target, "changed": False, "commit": None}

    def change():
        with open(target, "w", encoding="utf-8") as f:
            f.write(text)
        seen = packages.call("requirements", "check", folder=folder)
        if not seen["ok"]:
            raise Stop("요구사항 꼴이 맞지 않아 들여놓지 않는다(%s):\n- %s" % (given, "\n- ".join(seen["problems"])))

    commit = save.commit(here.root, [target], "task %s: requirements" % here.ref(number), change)
    return {"task": here.ref(number), "file": target, "changed": True, "commit": commit}


def which(path):
    """경로가 어느 작업의 것인가 — <작업 경로>/<기록 뿌리>/<에이전트>/<번호>-<이름>/[<안의 파일>]. 지금 자리와 무관하게 그 경로의
    git 꼭대기로 보고, 뿌리는 그 작업 경로에서 찾을 때와 같은 후보(세팅의 뿌리들·기본·박힌 뿌리)를 훑는다(상대 경로는 지금 자리 기준,
    링크는 실제 자리로 푼다). 작업이 아니면 task null 과 까닭."""
    real = os.path.realpath(os.path.abspath(path))
    probe = real if os.path.isdir(real) else os.path.dirname(real)
    if not os.path.isdir(probe):
        return {"task": None, "why": "없는 자리다: %s" % real}
    try:
        root = place.top(probe)
        roots = records.candidates(root)
    except Stop as stop:
        return {"task": None, "why": "%s: %s" % (stop, real)}
    parts = os.path.relpath(real, root).split(os.sep)
    near = None
    for one in roots:
        head = one.split("/")
        if len(parts) < len(head) + 2 or parts[:len(head)] != head:
            continue
        name, item = parts[len(head)], parts[len(head) + 1]
        matched = place.FOLDER.match(item)
        folder = os.path.join(root, *(head + [name, item]))
        if not place.AGENT.match(name) or not matched or not os.path.isfile(os.path.join(folder, place.TASK_FILE)):
            near = near or folder
            continue
        data = place.read(folder)
        rest = parts[len(head) + 2:]
        return {"task": "%s/%d" % (name, int(matched.group(1))), "agent": name, "number": int(matched.group(1)),
                "name": data.get("name"), "state": packages.call("progress", "show", folder=folder)["state"],
                "folder": folder, "root": root, "records": one, "file": os.path.join(*rest) if rest else None}
    if near:
        return {"task": None, "why": "작업 폴더가 아니다(%s 가 있는 <번호>-<이름> 폴더): %s" % (place.TASK_FILE, near)}
    return {"task": None, "why": "작업 기록 자리(<뿌리>/<에이전트>/<번호>-<이름>/ — 뿌리 %s) 밖이다: %s"
            % (", ".join(roots), real)}


def show(agent, number):
    here = Here(agent)
    folder, data = here.task(number)
    seen = packages.call("requirements", "show", folder=folder)
    return {
        "task": here.ref(number), "folder": folder, "number": data.get("number"), "name": data.get("name"),
        "records": records.pinned(data), "state": packages.call("progress", "show", folder=folder)["state"],
        "requirements": {"ok": seen["ok"], "problems": seen["problems"], "text": seen["text"]},
        "history": packages.call("history", "show", folder=folder)["lines"],
        "carry": packages.call("carry", "show", folder=folder)["items"],
    }


def list_(agent):
    here = Here(agent)
    tasks, open_carry = [], []
    for number, _, folder in place.all_entries(here.root, here.agent):  # 뿌리 후보마다
        data = place.read(folder)
        entry = {"number": number, "name": data.get("name"),
                 "state": packages.call("progress", "show", folder=folder)["state"]}
        if entry["state"] == "done":
            entry["done_at"] = _done_at(folder)
        tasks.append(entry)
        for item in packages.call("carry", "show", folder=folder)["items"]:
            if item["state"] == "open":
                open_carry.append({"task": here.ref(number), "number": item["number"],
                                   "to": item["to"], "text": item["text"]})
    return {"agent": here.agent, "tasks": tasks, "open_carry": open_carry}


def _done_at(folder):
    """done 이 된 때 — 이력의 마지막 '진행 상태 <앞> → done' 줄의 시각(없으면 None)."""
    hits = [line["at"] for line in packages.call("history", "show", folder=folder)["lines"]
            if DONE_LINE.match(line["text"])]
    return hits[-1] if hits else None
