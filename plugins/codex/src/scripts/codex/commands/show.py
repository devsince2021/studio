"""list — 등록된 하위와 대략 상태. 아무것도 쓰지 않는다.

list [--parent <이름>]
→ {"settings", "children": [{"name", "parent", "tab", "session", "folder", "codex_home", "accepted_at", "tab_alive", "agent",
                              "state", "last_event", "last_event_at", "modified_at", "idle_seconds", "rollout"}], "notices"}

- tab_alive: Orca 터미널 목록에 그 손잡이가 있나(orca 를 못 읽으면 null), agent: 그 탭에서 도는 것(codex·claude·null=셸).
- 대화 기록은 등록의 codex_home(없으면 ~/.codex) 아래에서 찾는다.
- state: Codex 대화 기록 끝의 사건으로 일함·쉼·모름(libs/rollout.py), idle_seconds: 그 파일이 마지막으로 바뀐 뒤 지난 초.
- 세팅 파일·칸이 없으면 빈 목록과 알림 한 줄.
"""
from codex.libs import orca, rollout, settings
from codex.libs.errors import Stop


def run(opts):
    notices = []
    try:
        path = settings.find()
        table = settings.children(path)
    except Stop as error:
        return {"settings": None, "children": [], "notices": [str(error)]}
    picked = sorted((n, r) for n, r in table.items()
                    if isinstance(r, dict) and (not opts.parent or r.get("parent") == opts.parent))
    rows = None
    if picked:
        try:
            rows = orca.terminals()
        except Stop as error:
            notices.append("Orca 탭 목록을 읽지 못했다(%s) — tab_alive 는 null" % error)
    out = []
    for name, record in picked:
        row = orca.find(rows, record.get("tab")) if rows is not None else None
        found = rollout.find(record.get("session"), record.get("codex_home")) if record.get("session") else None
        item = {"name": name}
        item.update(dict((k, record.get(k)) for k in ("parent", "tab", "session", "folder", "codex_home", "accepted_at")))
        item["tab_alive"] = None if rows is None else row is not None
        item["agent"] = (row or {}).get("agentIdentity")
        item.update(rollout.state(found))
        item["rollout"] = found
        out.append(item)
    return {"settings": path, "children": out, "notices": notices}
