"""resume — 등록된 하위의 Codex 대화를 다시 띄운다(`codex resume <세션 id>`).

resume <이름> [--anchor <워크트리>]
→ {"resumed", "how": "typed" | "opened", "tab", "command", "anchor"(새 탭을 연 워크트리, typed 면 null), "left_tab", "orca"}

- 등록 탭이 살아 있고 그 안에서 Codex 가 이미 돌면 멈춘다(그대로 send 로).
- 등록 탭이 살아 있으면(셸) 그 탭에 명령을 넣고 엔터(how=typed). 그 탭이 사이드바에 보이지 않는 자리에 걸려 있으면 두고 새 탭을 연다
  (left_tab 에 옛 손잡이).
- 탭이 없으면 새 탭을 열어 명령을 돌리고 등록의 탭을 새 손잡이로 바꾼다(how=opened). 여는 워크트리는 --anchor > 부모 탭의 워크트리
  (부른 세션이 부모면 제 탭 ORCA_TERMINAL_HANDLE, 아니면 제목이 부모 이름인 탭) > 등록 자리 가운데 Orca 워크트리 목록에 있는 첫 것.
  없으면 열지 않고 멈춘다. 등록 자리(folder)는 바꾸지 않는다.
- 탭 자리가 등록 자리와 다르면 명령 앞에 `cd <등록 자리> && ` — Codex 는 늘 제 작업 경로에서 돈다.
- 등록에 codex_home 이 있으면 명령은 `CODEX_HOME=<자리> codex resume <id>`(자리는 셸 따옴표) — 같은 Codex 홈에서 이어야 대화가 있다.
"""
import os
import shlex

from codex.libs import children, orca, settings
from codex.libs.errors import Stop


def _same(one, other):
    return bool(one and other) and os.path.realpath(one) == os.path.realpath(other)


def _at(folder, place, command):
    """탭 자리(place)가 등록 자리와 다르면 등록 자리로 옮겨 돌리는 명령."""
    return command if not folder or not place or _same(folder, place) else "cd %s && %s" % (shlex.quote(folder), command)


def _parent_place(rows, parent):
    """부모 탭의 워크트리 — 부른 세션이 부모면 제 탭, 아니면 제목이 부모 이름인 탭. 자리가 갈리면 고르지 않는다."""
    if parent and parent == os.environ.get("STUDIO_AGENT"):
        mine = orca.find(rows, os.environ.get("ORCA_TERMINAL_HANDLE"))
        if mine is not None:
            return mine.get("worktreePath")
    places = {row.get("worktreePath") for row in rows if parent and row.get("title") == parent}
    return places.pop() if len(places) == 1 else None


def _anchor(given, rows, record, seen):
    """새 탭을 걸 워크트리(Orca 가 아는 경로 글 그대로)."""
    def visible(place):
        return next((path for path in seen if _same(path, place)), None)
    if given:
        found = visible(os.path.abspath(os.path.expanduser(given)))
        if not found:
            raise Stop("--anchor %s 가 Orca 워크트리 목록에 없다 — 거기 연 탭은 보이지 않는다" % given)
        return found
    found = visible(_parent_place(rows, record.get("parent"))) or visible(record.get("folder"))
    if not found:
        raise Stop("새 탭을 걸 보이는 워크트리를 못 찾았다(부모 %s 의 탭 하나를 못 정했고 등록 자리 %s 는 Orca 목록에 없다)"
                   " — --anchor <부모의 워크트리>를 준다" % (record.get("parent"), record.get("folder")))
    return found


def run(opts):
    child = children.name(opts.name)
    path = settings.find()
    record = dict(children.get(settings.children(path), child))
    session = children.session(record.get("session"))
    command = "codex resume %s" % session
    if record.get("codex_home"):
        command = "CODEX_HOME=%s %s" % (shlex.quote(record["codex_home"]), command)
    tab = record.get("tab")
    folder = record.get("folder")
    rows = orca.terminals()
    row = orca.find(rows, tab) if tab else None
    seen = None
    if row is not None:
        if row.get("agentIdentity") == "codex":
            raise Stop("%s 의 탭에서 Codex 가 이미 돈다(%s) — codex send %s 로 보낸다" % (child, tab, child))
        if row.get("agentIdentity"):
            raise Stop("%s 의 탭에서 다른 에이전트가 돈다(%s) — 그 탭에 넣지 않는다" % (child, row.get("agentIdentity")))
        place = row.get("worktreePath")
        try:
            seen = orca.worktrees()
        except Stop:  # 보이는지 모르면 산 탭을 그대로 쓴다
            seen = None
        if opts.anchor is None and (seen is None or not place or any(_same(path, place) for path in seen)):
            command = _at(folder, place, command)
            result = orca.send(tab, command, watch=False)
            return {"resumed": child, "how": "typed", "tab": tab, "command": command, "anchor": None, "left_tab": None,
                    "orca": result}
    if not folder:
        raise Stop("%s 의 탭이 없고 등록 자리도 없다 — 다시 accept" % child)
    anchor = _anchor(opts.anchor, rows, record, orca.worktrees() if seen is None else seen)
    command = _at(folder, anchor, command)
    handle = orca.create(anchor, child, command)  # 새 탭 제목 = 하위 이름
    record["tab"] = handle
    settings.put(path, child, record)
    return {"resumed": child, "how": "opened", "tab": handle, "command": command, "anchor": anchor,
            "left_tab": tab if row is not None else None, "orca": None}
