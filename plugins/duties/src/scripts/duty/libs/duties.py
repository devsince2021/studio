"""duty 다루기 — 쓰기 명령의 일(add·start·wait·done·note·none·import)과 보여 줄 글(네 줄·열린 duty 목록).

상태: open(열림 — 남은 지시) · active(진행) · waiting(대기) · done(끝 — 취소도 근거 "취소: 까닭"으로).
쓰기 명령은 이번 턴 표시(turn.writes)에 한 줄 남긴다 — 턴 끝 훅의 기록 관문이 본다. turn 은 UserPromptSubmit 이 턴마다 새로 만든다.
"""
from duty.libs import checkby, store
from duty.libs.errors import Stop

STATES = ("open", "active", "waiting", "done")
WORD = {"open": "열림", "active": "진행", "waiting": "대기", "done": "끝"}
WRITES = ("add", "start", "wait", "done", "note", "none")
NOTES_SHOWN = 10  # 세션 시작 글에 duty 마다 넣는 notes 의 최근 개수


def find(data, n):
    for duty in data.get("duties") or []:
        if duty.get("n") == n:
            return duty
    raise Stop("#%d 이 없다 — duty list 로 번호를 본다" % n)


def wrote(data, cmd, n=None):
    at = store.now()
    turn = data.get("turn")
    if not isinstance(turn, dict):
        turn = data["turn"] = {"at": at, "human": None, "writes": []}
    turn.setdefault("writes", []).append({"cmd": cmd, "n": n, "at": at})
    data["last_write_at"] = at


def new_duty(data, name, sender=None, text=None, at=None, state="open", wait=None, source=None):
    name = (name or "").strip()
    if not name:
        raise Stop("이름이 비었다")
    n = int(data.get("next_number") or 1)
    data["next_number"] = n + 1
    duty = {"n": n, "name": name, "text": (text or "").strip() or None, "from": sender or None, "at": at or store.now(),
            "state": state, "wait": wait, "done": None, "notes": [], "spins": [], "source": source}
    data.setdefault("duties", []).append(duty)
    return duty


def add(data, name, sender=None, text=None):
    duty = new_duty(data, name, sender, text)
    wrote(data, "add", duty["n"])
    return duty


def start(data, n):
    duty = find(data, n)
    if duty["state"] == "done":
        raise Stop("#%d 은 끝났다 — 다시 열지 않는다, 새로 add" % n)
    duty["state"], duty["wait"] = "active", None
    wrote(data, "start", n)
    return duty


def wait(data, n, who, why, check_by=None):
    """check_by: 확인 시각(UTC ISO — libs/checkby.parse) 또는 None. 자기 일(checkby.is_self)이면 꼭 있어야 한다.
    깨움(wait.wake)은 저장 뒤 쓰기 명령이 띄우고 적는다 — 여기서는 비운다."""
    duty = find(data, n)
    if duty["state"] == "done":
        raise Stop("#%d 은 끝났다" % n)
    if not (who or "").strip():
        raise Stop("--who(기다리는 상대)가 비었다")
    if check_by is None and checkby.is_self(who):
        raise Stop("자기 일(%s)을 기다리면 확인 시각을 꼭 준다 — --check-by <분|HH:MM>(그 시각에 이 세션을 깨워 그 일이 도는지 "
                   "직접 보게 한다). 사람·다른 세션을 기다리는 것이면 --who 에 그 상대를 적는다" % who.strip())
    duty["state"], duty["wait"] = "waiting", {"who": who.strip(), "why": (why or "").strip(), "at": store.now(),
                                              "check_by": check_by, "wake": None}
    wrote(data, "wait", n)
    return duty


def done(data, n, evidence):
    duty = find(data, n)
    if not (evidence or "").strip():
        raise Stop("근거가 없다 — --evidence \"<커밋·결과·검사 끝 줄>\"(취소면 \"취소: 까닭\")")
    duty["state"], duty["done"] = "done", {"evidence": evidence.strip(), "at": store.now()}
    wrote(data, "done", n)
    return duty


def note(data, n, text):
    duty = find(data, n)
    if not (text or "").strip():
        raise Stop("덧붙일 말이 비었다")
    duty.setdefault("notes", []).append({"at": store.now(), "text": text.strip()})
    wrote(data, "note", n)
    return duty


def none(data, why):
    if not (why or "").strip():
        raise Stop("까닭이 비었다 — none \"<왜 지시가 아닌가>\"")
    wrote(data, "none")
    data["turn"]["writes"][-1]["why"] = why.strip()


def opened(data):
    return [d for d in data.get("duties") or [] if d.get("state") != "done"]


def tag(duty):
    return "#%s %s" % (duty.get("n"), duty.get("name"))


def four_lines(data):
    """사용자에게 보이는 네 줄 — 지시(이번 턴 add·note·none)·진행 중(active)·남은 지시(open)·대기(waiting)."""
    turn = data.get("turn") or {}
    order, seen = [], set()
    for row in turn.get("writes") or []:
        if row.get("cmd") in ("add", "note") and row.get("n") not in seen:
            seen.add(row.get("n"))
            try:
                order.append(tag(find(data, row.get("n"))))
            except Stop:
                continue
        elif row.get("cmd") == "none":
            order.append("없음 — %s" % row.get("why"))
    duties = data.get("duties") or []

    def of(state):
        return [d for d in duties if d.get("state") == state]
    waiting = ["%s — %s%s" % ((d.get("wait") or {}).get("who") or "?", tag(d), checked(d)) for d in of("waiting")]
    return "\n".join([
        "지시: %s" % (", ".join(order) or "없음"),
        "진행 중: %s" % (", ".join(tag(d) for d in of("active")) or "없음"),
        "남은 지시: %s" % (", ".join(tag(d) for d in of("open")) or "없음"),
        "대기: %s" % (", ".join(waiting) or "없음"),
    ])


def checked(duty):
    """대기 duty 의 확인 시각 꼬리 — 없으면 빈 글."""
    at = (duty.get("wait") or {}).get("check_by")
    return " (확인 %s)" % checkby.local_hm(at) if at else ""


def detail(duty):
    """세션 시작 글 — duty 하나의 모든 칸(notes 는 시각 순, 최근 NOTES_SHOWN 개)."""
    out = ["- %s [%s]" % (tag(duty), WORD.get(duty.get("state"), duty.get("state")))]
    got = "받음: %s" % (duty.get("at") or "때 모름")
    if duty.get("from"):
        got += " · %s" % duty["from"]
    out.append("  " + got)
    if duty.get("text"):
        out.append("  요지: %s" % duty["text"])
    wait_ = duty.get("wait")
    if duty.get("state") == "waiting" and wait_:
        out.append("  대기: %s — %s (%s 부터)%s" % (wait_.get("who"), wait_.get("why") or "까닭 없음", (wait_.get("at") or "")[:10],
                                               checked(duty)))
    notes = sorted(duty.get("notes") or [], key=lambda x: x.get("at") or "")
    if len(notes) > NOTES_SHOWN:
        out.append("  (앞 notes %d개 더 있음: duty show)" % (len(notes) - NOTES_SHOWN))
        notes = notes[-NOTES_SHOWN:]
    out += ["  note %s: %s" % (x.get("at"), x.get("text")) for x in notes]
    return "\n".join(out)
