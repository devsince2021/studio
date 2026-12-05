"""에이전트 홈의 상태 = Claude 의 상태(등록 파일, 읽기만) + 우리의 상태(기록의 state 칸)를 규칙 파일의 combine 표로 합친 값.

일곱: absent, starting, idle, busy, waiting, stopping, unknown.
우리의 상태에 pid 가 적혀 있으면 그 기기(pid_exec 가 적혀 있으면 그 앞머리의 기기, 없으면 홈의 기기)에서
그 프로세스가 살아 있는지 보고, 죽었으면 없는 것으로 보고 합친다
(파일은 고치지 않고 결과의 ours.stale 로 알린다). pid 없이 적은 표시는 그대로 믿는다.
--id 없이: 살아 있는 것이 하나면 그것(그 sessionId 의 기록과 합친다). 없으면 기록에 굳지 않은 starting 이 적힌
세션이 정확히 하나일 때만 그것(→ starting), 아니면 absent. 살아 있는 것이 둘 이상이면 멈춘다.
"""
from agent_home.libs import config, records, runner as runner_, sessions
from agent_home.libs.watch import started_at
from libs.errors import Stop

PID_ALIVE = 'ps -p "$1" >/dev/null 2>&1'


def _ours(runner, record):
    mark = (record or {}).get("state")
    if not isinstance(mark, dict):
        return None
    ours = dict(mark, stale=False)
    pid = mark.get("pid")
    if pid is not None:
        where = runner
        if mark.get("pid_exec"):
            where = runner_.Runner(mark["pid_exec"])
        if mark.get("started"):  # 적을 때 읽은 시작 시각과 다르면 pid 가 다른 프로세스에 다시 쓰인 것
            ours["stale"] = started_at(where, pid) != mark["started"]
        else:  # 시작 시각을 못 적은(또는 그 전에 적은) 표지 — 살았는지만
            code, _, _ = where.run(["sh", "-c", PID_ALIVE, "sh", str(pid)])
            ours["stale"] = code != 0
    return ours


def _combine(rules, claude, ours):
    if ours is None or ours["stale"]:
        return claude["state"]
    row = rules.get(ours.get("state"))
    if row is None:
        raise Stop("기록의 우리의 상태를 규칙 파일이 모른다: %r" % ours.get("state"))
    value = row["absent" if claude["state"] == "absent" else "running"]
    return claude["state"] if value == "claude" else value


def get(folder, runner, session_id=None):
    rules = config.combine_rules()
    book = records.Records(folder, runner)
    if session_id is not None:
        session_id = records.check_id(session_id)
        home, entry = sessions.live(folder, runner, session_id)
        ours = _ours(runner, book.read(session_id))
    else:
        home, entry = sessions.live(folder, runner)
        ours = None
        if entry is not None:
            found = entry.get("sessionId")
            session_id = found if isinstance(found, str) and records.UUID.match(found) else None
            if session_id:
                ours = _ours(runner, book.read(session_id))
        else:
            marked = [(sid, _ours(runner, record)) for sid, record in book.every()
                      if isinstance(record.get("state"), dict) and record["state"].get("state") == "starting"]
            marked = [(sid, mark) for sid, mark in marked if not mark["stale"]]
            if len(marked) == 1:
                session_id, ours = marked[0]
    claude = sessions.claude_state(entry)
    return {"home": home, "id": session_id, "state": _combine(rules, claude, ours), "claude": claude,
            "ours": ours}
