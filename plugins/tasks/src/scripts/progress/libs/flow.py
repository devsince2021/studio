"""진행 상태와 그 길.

상태는 작업 폴더의 task.json 의 "state" 칸 하나에 둔다. 다른 칸은 읽지도 바꾸지도 않고
그대로 둔다. 받는 길과 그 길에서 거쳐야 할 검사(gate)는 플러그인 규칙 src/rules/progress.json 에 있다.
gate 는 이름일 뿐이다 — 검사는 부르는 쪽이 돌리고, 통과했으면 move 에 --passed 로 알린다.
"""
import json
import os

from libs import paths
from libs.errors import Stop

RULES = os.path.join(paths.RULES_DIR, "progress.json")
FILE = "task.json"


def rules():
    with open(RULES, encoding="utf-8") as f:
        return json.load(f)


def _file(folder):
    if not os.path.isabs(folder):
        raise Stop("작업 폴더는 절대 경로로 준다: %s" % folder)
    if not os.path.isdir(folder):
        raise Stop("작업 폴더가 없다: %s" % folder)
    return os.path.join(folder, FILE)


def _load(folder):
    file = _file(folder)
    if not os.path.isfile(file):
        return file, None
    try:
        with open(file, encoding="utf-8") as f:
            data = json.load(f)
    except ValueError as error:
        raise Stop("%s 가 JSON 이 아니다: %s" % (file, error))
    if not isinstance(data, dict):
        raise Stop("%s 가 JSON 객체가 아니다" % file)
    return file, data


def _save(file, data):
    with open(file, "w", encoding="utf-8") as f:
        f.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def state(folder):
    file, data = _load(folder)
    if data is None or "state" not in data:
        raise Stop("진행 상태가 없다: %s" % file)
    if data["state"] not in rules()["states"]:
        raise Stop("모르는 진행 상태다: %s" % data["state"])
    return data["state"]


def init(folder):
    file, data = _load(folder)
    data = data if data is not None else {}
    if "state" in data:
        raise Stop("진행 상태가 이미 있다: %s" % data["state"])
    data["state"] = rules()["start"]
    _save(file, data)
    return {"state": data["state"]}


def path(folder, to):
    table = rules()
    if to not in table["states"]:
        raise Stop("모르는 진행 상태다: %s (있는 것: %s)" % (to, ", ".join(table["states"])))
    now = state(folder)
    for entry in table["paths"]:
        if entry["from"] == now and entry["to"] == to:
            return {"from": now, "to": to, "allowed": True, "gate": entry["gate"]}
    return {"from": now, "to": to, "allowed": False, "gate": None}


def move(folder, to, passed):
    seen = path(folder, to)
    if not seen["allowed"]:
        ways = ", ".join("%s → %s" % (e["from"], e["to"]) for e in rules()["paths"])
        raise Stop("받지 않는 길이다: %s → %s (받는 길: %s)" % (seen["from"], to, ways))
    if seen["gate"] and seen["gate"] not in passed:
        raise Stop("%s → %s 는 %s 검사를 통과해야 한다" % (seen["from"], to, seen["gate"]))
    file, data = _load(folder)
    data["state"] = to
    _save(file, data)
    return {"from": seen["from"], "to": to}
