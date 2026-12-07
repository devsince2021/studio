"""resume — 등록된 하위의 Codex 대화를 다시 띄운다(`codex resume <세션 id>`).

resume <이름>
→ {"resumed", "how": "typed" | "opened", "tab", "command", "orca"}

- 등록 탭이 살아 있고 그 안에서 Codex 가 이미 돌면 멈춘다(그대로 send 로).
- 등록 탭이 살아 있으면(셸) 그 탭에 명령을 넣고 엔터(how=typed).
- 탭이 없으면 등록 자리에 새 탭을 열어 명령을 돌리고 등록의 탭을 새 손잡이로 바꾼다(how=opened).
- 등록에 codex_home 이 있으면 명령은 `CODEX_HOME=<자리> codex resume <id>`(자리는 셸 따옴표) — 같은 Codex 홈에서 이어야 대화가 있다.
"""
import shlex

from codex.libs import children, orca, settings
from codex.libs.errors import Stop


def run(opts):
    child = children.name(opts.name)
    path = settings.find()
    record = dict(children.get(settings.children(path), child))
    session = children.session(record.get("session"))
    command = "codex resume %s" % session
    if record.get("codex_home"):
        command = "CODEX_HOME=%s %s" % (shlex.quote(record["codex_home"]), command)
    tab = record.get("tab")
    row = orca.find(orca.terminals(), tab) if tab else None
    if row is not None:
        if row.get("agentIdentity") == "codex":
            raise Stop("%s 의 탭에서 Codex 가 이미 돈다(%s) — codex send %s 로 보낸다" % (child, tab, child))
        if row.get("agentIdentity"):
            raise Stop("%s 의 탭에서 다른 에이전트가 돈다(%s) — 그 탭에 넣지 않는다" % (child, row.get("agentIdentity")))
        result = orca.send(tab, command, watch=False)
        return {"resumed": child, "how": "typed", "tab": tab, "command": command, "orca": result}
    folder = record.get("folder")
    if not folder:
        raise Stop("%s 의 탭이 없고 등록 자리도 없다 — 다시 accept" % child)
    handle = orca.create(folder, child, command)  # 새 탭 제목 = 하위 이름
    record["tab"] = handle
    settings.put(path, child, record)
    return {"resumed": child, "how": "opened", "tab": handle, "command": command, "orca": None}
