"""duty 다루기 — 쓰기 명령의 일(add·start·wait·done·note·none·import)과 보여 줄 글(네 줄·열린 duty 목록).

상태: open(열림 — 남은 지시) · active(진행) · waiting(대기) · done(끝 — 취소도 근거 "취소: 까닭"으로).
쓰기 명령은 이번 턴 표시(turn.writes)에 한 줄 남긴다 — 턴 끝 훅의 기록 관문이 본다. turn 은 UserPromptSubmit 이 턴마다 새로 만든다.
"""
import re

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
            "state": state, "wait": wait, "done": None, "notes": [], "source": source}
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


def wait(data, n, who, why, check_by=None, own=()):
    """check_by: 확인 시각(UTC ISO — libs/checkby.parse). 모든 대기에 꼭 있어야 한다 — 그 시각이 지나면 바깥 살핌이 본다(due).
    own: 이 세션의 에이전트 이름들 — who 가 자기 자신만 가리키면(checkby.bare_self) 거절한다.
    깨움(wait.wake)은 저장 뒤 쓰기 명령이 띄우고 적는다 — 여기서는 비운다."""
    duty = find(data, n)
    if duty["state"] == "done":
        raise Stop("#%d 은 끝났다" % n)
    if not (who or "").strip():
        raise Stop("--who(기다리는 상대)가 비었다")
    if checkby.bare_self(who, own):
        raise Stop("--who 가 자기 자신(%s)이다 — 쉬는 게 아니라 이어서 돌린다. 기다릴 것은 그 일이다: 지금 Bash run_in_background 로 "
                   "걸고 --who \"<그 일 — 시험·검사 …>\" --check-by <분|HH:MM>. 사람·다른 세션을 기다리면 --who 에 그 상대를 "
                   "적는다" % who.strip())
    if check_by is None and checkby.is_self(who):
        raise Stop("자기 일(%s)을 기다리면 확인 시각을 꼭 준다 — --check-by <분|HH:MM>(그 시각에 이 세션을 깨워 그 일이 도는지 "
                   "직접 보게 한다). 사람·다른 세션을 기다리는 것이면 --who 에 그 상대를 적는다" % who.strip())
    if check_by is None:
        raise Stop("대기에는 확인 시각을 꼭 준다 — --check-by <분|HH:MM>(그 시각까지 %s 의 답이 없으면 깨워 상대를 다시 보게 한다)"
                   % who.strip())
    duty["state"], duty["wait"] = "waiting", {"who": who.strip(), "why": (why or "").strip(), "at": store.now(),
                                              "check_by": check_by, "wake": None}
    wrote(data, "wait", n)
    return duty


# 이름 뒤에 이름 글자·한글이 붙으면 이름 꼴이 아니다(`4차 시험`의 `4`를 이름으로 떼지 않는다 — checkby.names_self 와 같은 경계)
_COUNTERPART = re.compile(r"^\s*([A-Za-z0-9][%s]{0,127})(?![가-힣%s])" % (store.NAME_CHARS, store.NAME_CHARS))


def counterpart(who, own=()):
    """기다리는 상대의 에이전트 이름 꼴 글머리(`lead2`·`billing-lead (리뷰)`·`shop 리드`) — 이름 꼴이 아니면(`사용자`) None, 글머리가
    자기 자신(checkby.names_self — SELF_NAMES·own)이면 None. 자기 일 낱말(checkby.is_self)은 보지 않는다 — `checker-lead`·
    `coding-job-lead`·`shop 리드`처럼 이름에 check·job·run 이 든 상대를 자기 일로 잘못 가르지 않게(이름 꼴이 아닌 자기 일 대기
    `시험 …`은 어차피 None, 이름 꼴인 `pytest …`은 그런 에이전트가 없으니 읽는 쪽이 거른다).
    이름 꼴일 뿐 그런 에이전트가 있는지는 모른다 — 읽는 쪽이 가린다."""
    found = _COUNTERPART.match(who or "")
    if not found or checkby.names_self(found.group(1), own):
        return None
    return found.group(1)


def due(data, now=None, own=()):
    """바깥 살핌이 읽는 이 저장의 기다림 꼴(명령 due) — 쓰지 않는다.
    waits: 대기 duty 마다 {id, name, who, why, check_by, late_seconds(확인 시각부터 지난 초 — 아직이면 음수, 확인 시각 없으면 null),
    counterpart}. open: 끝나지 않은 duty 수. idle_ok: 쉬어도 되나 — 끝나지 않은 duty 가 없거나, 남은 것이 모두 대기이고 대기마다
    확인 시각이 있다(열림·진행이 하나라도 있으면 거짓 — 지난 확인 시각은 late_seconds 로 따로 본다). own: 그 에이전트 이름들 —
    counterpart 에서 자기 자신을 뺀다."""
    now = now or store.parse_time(store.now())
    waits = []
    for duty in data.get("duties") or []:
        if duty.get("state") != "waiting":
            continue
        wait_ = duty.get("wait") or {}
        at = store.parse_time(wait_.get("check_by"))
        waits.append({"id": duty.get("n"), "name": duty.get("name"), "who": wait_.get("who"), "why": wait_.get("why"),
                      "check_by": checkby.iso(at) if at else None,
                      "late_seconds": int((now - at).total_seconds()) if at else None,
                      "counterpart": counterpart(wait_.get("who"), own)})
    left = opened(data)
    return {"waits": waits, "open": len(left), "idle_ok": not busy(data) and all(w["check_by"] for w in waits)}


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


def busy(data):
    """남은 일 — 열림·진행 duty(대기·끝이 아닌 것). 있으면 쉬지 않는다(턴 끝 막기·due 의 idle_ok)."""
    return [d for d in opened(data) if d.get("state") != "waiting"]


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
