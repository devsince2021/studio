"""remove <기기> — 기기 하나를 세팅 파일의 기기 목록 칸에서 뺀다(커밋하지 않는다).

- 다른 기기의 via 가 이 기기를 가리키면 멈춘다.
- 다른 기기의 from 에 이 기기가 거는 쪽으로 있으면 그 줄을 함께 뺀다.
- 지금 기기(whoami)는 빼지 않는다. 지금 기기를 알 수 없으면 whoami 처럼 멈춘다.
"""
import json
import sys

from machines.libs import config
from libs.errors import Stop
from machines.libs.identity import current


def main(args):
    if len(args) != 1:
        raise Stop("쓰는 법: remove <기기>")
    name = args[0]
    path, machines = config.read()
    config.machine(machines, name)
    if current(machines) == name:
        raise Stop("지금 기기는 뺄 수 없다: %s" % name)
    through = [other for other, m in machines.items() if m.get("via") == name]
    if through:
        raise Stop("%s 를 거쳐 가는 기기가 있다(via): %s — 그 기기부터 고치거나 빼야 한다"
                   % (name, ", ".join(through)))
    del machines[name]
    routes = []
    for other, m in machines.items():
        if name in (m.get("from") or {}):
            del m["from"][name]
            routes.append("%s.from.%s" % (other, name))
    written = config.save(path, machines)
    result = {"removed": name, "routes_removed": routes, "file": written}
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
