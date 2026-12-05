"""config example | config skeleton | config check — 세팅 파일의 이 패키지 칸(place.machines) 안내.

- example: 이 칸의 예시 JSON(값은 자리 표시, 필수 열쇠만 — 선택 칸 units 는 빼고). 세팅 파일의 꼭대기부터 이 칸까지의 꼴로 낸다.
- skeleton: 이 칸의 빈 뼈대(칸 자리만, 기기 없음 — {}). 세팅 파일을 읽지 않는다. 세팅 파일이 없을 때 뼈대를 만드는 쪽(agents
  `agent adopt` — workspace skeleton 을 거쳐)이 받아 쓴다. 기기는 `machines add` 로 채운다.
- check: 찾은 세팅 파일에서 이 칸만 검사해 JSON 으로 — 빠진 칸·모르는 칸·꼴 틀린 값, 지금 기기.
  문제가 없으면 종료 0, 있으면 1. 세팅 파일을 못 찾으면 멈춘다(2).
"""
import json
import sys

from machines.libs import identity, settings
from libs.errors import Stop
from machines.libs.schema import check_machine, check_name

EXAMPLE = {
    "<기기 이름>": {
        "method": "ssh", "host": "<주소>", "user": "<사용자>", "port": 22, "via": None,
        "from": {"<거는 기기 이름>": {"key": "~/.ssh/<키 파일>", "host": None, "port": None, "allow": None}},
        "kind": "mac", "use": "<쓰임 한 줄>", "path": "/<작업 경로를 둘 폴더>", "bin": ["/<명령을 찾을 폴더>"],
        "init": "<다른 기기에서 이 기기로 명령을 돌릴 때 먼저 돌 셸 한 줄(예: . ~/<환경 파일>), 없으면 null>",
    },
}


def _nest(value):
    for key in reversed(settings.KEYS):
        value = {key: value}
    return value


def problems(machines):
    if not isinstance(machines, dict):
        return ["%s: JSON 객체가 아니다" % settings.WHERE]
    if not machines:
        return ["%s: 기기가 하나도 없다" % settings.WHERE]
    found = []
    for name, value in machines.items():
        others = {k: v for k, v in machines.items() if k != name}
        try:
            check_name(name)
            check_machine(others, name, value)
        except Stop as stop:
            found.append(str(stop))
    return found


def check():
    path, machines = settings.load()
    found = problems(machines)
    report = {"file": path, "section": settings.WHERE, "ok": not found, "problems": found,
              "machines": sorted(machines) if isinstance(machines, dict) else []}
    if not found:
        try:
            report["current"] = identity.current(machines)
        except Stop as stop:
            report["current"] = None
            report["current_error"] = str(stop)
    sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return 0 if not found else 1


def main(args):
    if args == ["example"]:
        sys.stdout.write(json.dumps(_nest(EXAMPLE), ensure_ascii=False, indent=2) + "\n")
        return 0
    if args == ["skeleton"]:
        sys.stdout.write(json.dumps(_nest({}), ensure_ascii=False, indent=2) + "\n")
        return 0
    if args == ["check"]:
        return check()
    raise Stop("쓰는 법: config {example,skeleton,check}")
