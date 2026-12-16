"""턴 끝(Stop) 판정 — 막는 까닭은 넷, 통과할 때 보일 네 줄.

① 기록 관문(이름 있는 세션만): 사람 글(또는 세션 메시지)로 연 턴인데 이번 턴에 쓰기 명령(add·start·wait·done·note·none)이 없다
   — 턴마다 duty 명령 하나(지시면 add·note, 아니면 none).
② 기한 없는 대기: 열린 duty(열림·진행·대기)가 있는데 확인 시각 없는 대기가 있다 — 둘 가운데 하나라도:
   - 장부: 대기 duty 의 wait.check_by 가 없다(nodue=<번호> — 확인 시각을 꼭 받기 전에 적은 옛 대기·장부 가져오기).
   - 답 끝 `대기:` 줄(세팅 duties.duty.tail_lines, 기본 켬 — libs/tail): 항목(`,`로 나눔)에 확인 시각 `HH:MM`이 없다
     (nodue-tail). 마지막 답은 입력 last_assistant_message, 없으면 대화 기록의 마지막 어시스턴트 글 — 못 읽으면 보지 않고 한 줄.
③ 남은 일: 열림·진행 duty 가 하나라도 있다(busy=<번호> — 대기가 있어도 막는다). 쉬어도 되는 것은 끝나지 않은 duty 가 없거나
   남은 것이 모두 확인 시각 있는 대기일 때뿐.
④ 올리지 않은 다음 일: 마지막 답 끝에 스스로 정한 다음 일 문장이 있는데(libs/tail.next_work) 이번 턴에 add·note 가 없다(next).
기다림의 나머지(지난 확인 시각·내려간 상대·기한 없는 쉼)는 턴이 끝나지 않아도 도는 바깥 살핌이 기다림 꼴(due)로 본다 — 여기서
사례별로 늘어놓지 않는다(걷은 판정은 결정 기록 "걷은 턴 끝 판정").
안전판: 이어 도는 중(stop_hook_active)이고 대화 기록 끝에 같은 까닭의 열쇠 줄이 이미 있으면 두 번째라 지나가고 표준 오류에 한 줄.
대화 기록을 못 읽으면 이어 도는 중에는 지나간다(끝없이 막지 않는다).
"""
from duty.libs import duties, hook, seat, settings, store, tail

TAG = "[duties]"
SKILL = "duties:duty"
WAIT_CMD = "duty wait <번호> --who <상대> --why \"<까닭>\" --check-by <분|HH:MM>"


def key_line(kind, ns=None):
    """막은 까닭의 열쇠 줄 — 대화 기록 JSON 에서도 그대로 견주게 영문·숫자·기호만."""
    return "(duties-key: %s)" % (kind if ns is None else "%s=%s" % (kind, ",".join(str(n) for n in ns)))


def answer(payload):
    """마지막 답 — 입력 last_assistant_message, 없으면 대화 기록의 마지막 어시스턴트 글, 못 읽으면 None."""
    text = payload.get("last_assistant_message")
    if isinstance(text, str) and text.strip():
        return text
    return hook.last_said(payload.get("transcript_path"))


def tail_reason(text, notes):
    """답 끝 `대기:` 줄의 기한 없는 항목 까닭 하나 또는 None."""
    if text is None:
        notes.append("duties: 마지막 답을 읽지 못해 답 끝 `대기:` 줄은 보지 않았다")
        return None
    bare = tail.undated(text)
    if not bare:
        return None
    return ("nodue-tail", key_line("nodue-tail"),
            "%s 답 끝 `대기:`에 확인 시각 없는 항목: %s. 기한 없는 대기는 두지 않는다 — 항목마다 `(확인 HH:MM)`을 단다(duty 면 %s 로 "
            "건 시각, 아니면 다시 볼 시각). 기다리지 않을 것이면 줄에서 뺀다." % (TAG, " / ".join(bare), WAIT_CMD), [])


def busy_reason(data):
    """남은 열림·진행 duty 까닭 하나 또는 None."""
    rows = duties.busy(data)
    if not rows:
        return None
    return ("busy", key_line("busy", [d["n"] for d in rows]),
            "%s 남은 일: %s. 남은 일이 있으면 멈추지 않는다 — 할 일이면 duty start <번호> 로 시작해 이어 하고, 남의 일이면 %s, "
            "끝났으면 duty done <번호> --evidence \"<근거>\"." % (TAG, ", ".join(
                "%s(%s)" % (duties.tag(d), duties.WORD.get(d.get("state"), d.get("state"))) for d in rows), WAIT_CMD), rows)


def next_reason(data, text):
    """답 끝에 적은 다음 일 문장이 duty 로 올라가지 않은 까닭 하나 또는 None — 이번 턴에 add·note 가 있으면 보지 않는다."""
    if text is None or any(row.get("cmd") in ("add", "note") for row in (data.get("turn") or {}).get("writes") or []):
        return None
    found = tail.next_work(text, {d.get("n") for d in duties.opened(data)})
    if found is None:
        return None
    return ("next", key_line("next"),
            "%s 답 끝에 다음 일을 적었는데(\"%s\") 이번 턴에 duty add·note 가 없다 — duty add \"<이름>\" 로 올리거나(앞 일에 "
            "이어진 것이면 duty note <번호> \"<말>\") 지금 한다." % (TAG, found[:120]), [])


def reasons(data, key, cwd, environ, notes, payload=None):
    """[(종류, 열쇠 줄, 글, duty 들)…]"""
    out = []
    on, why = settings.tail_lines(cwd, environ)  # 세팅 알림(걷은 옛 칸 포함)은 열린 duty 가 없어도 낸다
    notes.extend(why)
    turn = data.get("turn") or {}
    if seat.named(key) and turn.get("human") and not turn.get("writes"):
        out.append(("gate", key_line("gate"),
                    "%s 사람 글로 연 턴인데 이번 턴에 duty 기록이 없다 — 받은 지시면 duty add \"<이름>\" --from <누구> --text \"<요지>\""
                    "(앞 지시에 이어진 것이면 duty note <번호> \"<말>\"), 지시가 아니면 duty none \"<까닭>\"." % TAG, []))
    text = answer(payload or {})
    found = next_reason(data, text)
    if found:
        out.append(found)
    if not duties.opened(data):
        return out
    found = busy_reason(data)
    if found:
        out.append(found)
    bare = [d for d in data.get("duties") or [] if d.get("state") == "waiting" and not (d.get("wait") or {}).get("check_by")]
    if bare:
        out.append(("nodue", key_line("nodue", [d["n"] for d in bare]),
                    "%s 확인 시각 없는 대기: %s. 기한 없는 대기는 두지 않는다 — 아직 기다리면 %s 로 다시 걸고, 끝났으면 duty done <번호> "
                    "--evidence \"<근거>\", 이어 하면 duty start <번호>." % (TAG, ", ".join(
                        "%s(%s)" % (duties.tag(d), (d.get("wait") or {}).get("who") or "?") for d in bare), WAIT_CMD), bare))
    found = tail_reason(text, notes) if on else None
    if found:
        out.append(found)
    return out


def judge(payload, environ, entry):
    """(막을 글 또는 None, 사용자에게 보일 글 또는 None, 표준 오류 줄들)."""
    notes = []
    found = seat.of(payload, environ)
    if found is None:
        return None, None, notes
    home, key = found
    data = store.load(home, key)
    if data is None:
        return None, None, notes
    store.mark_session(data, payload)
    cwd = payload.get("cwd") if isinstance(payload.get("cwd"), str) else None
    active = bool(payload.get("stop_hook_active"))
    seen = hook.transcript_tail(payload.get("transcript_path")) if active else None
    blocking = []
    for kind, line, text, rows in reasons(data, key, cwd, environ, notes, payload):
        if not active or (seen is not None and line not in seen):
            blocking.append("%s\n%s" % (text, line))  # 이어 도는 중이어도 새 까닭이면 막는다
        else:
            notes.append("duties: 같은 까닭으로 이미 막았다 — 두 번째라 지나간다 %s" % line)
    shown = None
    if blocking:
        text = "\n".join(blocking) + "\n자세한 것은 %s 스킬. 명령: python3 %s <명령>" % (SKILL, entry)
    else:
        text = None
        shown = duties.four_lines(data)
    store.save(home, key, data)
    return text, shown, notes
