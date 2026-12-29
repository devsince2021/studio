"""accept — Codex 세션의 "하위로 둬 달라" 요청을 받아 등록한다(세팅 칸 codex.codex.children 에 한 줄).

accept <이름> --tab <손잡이> --session <id> [--parent <이름>] [--folder <자리>] [--codex-home <자리>]
→ {"accepted", "child": 등록, "replaced": 앞 등록 또는 null, "tab_alive", "rollout", "notices"}

- Codex 홈은 --codex-home, 없으면 부른 쪽 환경의 CODEX_HOME, 둘 다 없으면 적지 않는다(= ~/.codex). list·resume 이 그 자리를 쓴다.

- 탭은 Orca 터미널 목록에서 찾는다. 자리는 --folder, 없으면 같은 세션의 앞 등록 자리(resume 이 부모 밑에 연 탭은 탭 자리와 Codex 가
  도는 자리가 다르다), 그것도 없으면 그 탭의 작업 경로. 탭이 없고 --folder 도 없으면 멈춘다.
- 같은 이름이 있으면 새 등록으로 바꾸고 앞 것을 replaced 로 돌려준다(탭이 바뀐 다시 요청).
- 그 세션의 대화 기록을 못 찾으면 알림 한 줄(등록은 한다 — 새 세션은 첫 턴 전까지 파일이 없을 수 있다).
"""
import datetime
import os

from codex.libs import children, orca, rollout, settings
from codex.libs.errors import Stop


def run(opts):
    child = children.name(opts.name)
    session = children.session(opts.session)
    parent = children.parent(opts.parent, os.environ)
    if not opts.tab:
        raise Stop("--tab <손잡이>가 비었다")
    path = settings.find()
    table = settings.children(path)
    notices = []
    try:
        row = orca.find(orca.terminals(), opts.tab)
        alive = row is not None
    except Stop as error:
        if not opts.folder:
            raise Stop("탭을 확인하지 못했다(%s) — --folder 를 주면 확인 없이 등록한다" % error)
        row, alive = None, None
        notices.append("탭을 확인하지 못했다(%s) — --folder 로 등록" % error)
    before = table.get(child) if isinstance(table.get(child), dict) else {}
    kept = before.get("folder") if before.get("session") == session else None
    folder = opts.folder or kept or (row or {}).get("worktreePath")
    if alive is False and not opts.folder:
        raise Stop("Orca 에 그 탭이 없다: %s — 손잡이(echo $ORCA_TERMINAL_HANDLE)를 다시 받거나 --folder 를 준다" % opts.tab)
    if not folder:
        raise Stop("자리를 모른다(탭에 작업 경로가 없다) — --folder 를 준다")
    if alive is False:
        notices.append("Orca 에 그 탭이 지금 없다 — resume 이 새 탭을 열어 자리 %s 에서 띄운다" % folder)
    if row is not None and row.get("agentIdentity") not in (None, "codex"):
        notices.append("그 탭에서 도는 것이 Codex 가 아니다(%s)" % row.get("agentIdentity"))
    codex_home = opts.codex_home or os.environ.get("CODEX_HOME") or None
    if codex_home:
        codex_home = os.path.abspath(os.path.expanduser(codex_home))
        if not os.path.isdir(codex_home):
            notices.append("Codex 홈 %s 이 없다 — 하위의 CODEX_HOME 을 다시 확인한다" % codex_home)
    found = rollout.find(session, codex_home)
    if found is None:
        notices.append("Codex 대화 기록에서 세션 %s 를 못 찾았다(%s) — list 상태는 모름으로 나온다"
                       % (session, rollout.home(codex_home)))
    record = {"parent": parent, "tab": opts.tab, "session": session, "folder": os.path.abspath(folder),
              "accepted_at": datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()}
    if codex_home:
        record["codex_home"] = codex_home
    replaced = table.get(child)
    settings.put(path, child, record)
    return {"accepted": child, "child": record, "replaced": replaced if isinstance(replaced, dict) else None,
            "tab_alive": alive, "rollout": found, "notices": notices}
