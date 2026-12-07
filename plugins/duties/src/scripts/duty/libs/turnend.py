"""턴 끝(Stop) 판정 — 막는 까닭 넷과 헛돌기 안전판, 통과할 때 보일 네 줄.

① 기록 관문(이름 있는 세션만): 사람 글(또는 세션 메시지)로 연 턴인데 이번 턴에 쓰기 명령(add·start·wait·done·note·none)이 없다.
② 랄프 루프: open·active 인 duty 가 있다 — 이어 하거나 wait·done 으로.
③ 오래된 대기: waiting 의 건 시각이 문턱(세팅 duties.duty.stale_wait_days, 기본 3일)을 넘었다.
⑤ 자기 일 대기(libs/checkby) — 셋:
   - 확인 시각이 지난 대기(overdue=<번호>@<확인 시각 초>): 그 일이 아직 도는지 직접 보고 옮기라고.
   - 입력 background_tasks(이 세션에서 도는 백그라운드 일)가 있는데 확인 시각이 앞날인 대기 duty 가 없다(self): 자기 일을 기다리며
     턴을 끝내면 그 일이 걸렸을 때 깨울 것이 없다 — wait --check-by 로.
   - 확인 시각이 앞날인데 깨울 길이 없다(wake=<번호> — wait.wake 가 null): 하네스 타이머(Bash run_in_background 의 sleep)를 걸라고.
④ 답 끝 줄(세팅 duties.duty.tail_lines, 기본 켬): 마지막 답(입력 last_assistant_message, 없으면 대화 기록의 마지막 어시스턴트 글)의
   끝이 `지시:`·[`진행 중:`]·`남은 지시:`·`대기:` 꼴이 아니거나 열린 duty 장부와 어긋난다(libs/tail). 답을 못 읽으면 보지 않고 한 줄.
안전판(이어 도는 중 — stop_hook_active — 이고 대화 기록 끝에 같은 까닭의 열쇠 줄이 이미 있을 때):
- ①·③·④: 두 번째라 지나가고 표준 오류에 한 줄.
- ②: 그 열쇠 뒤에 도구 부름이 있으면 일을 한 것이라 다시 막는다. 없으면 헛돌기 — 지나가되 그 duty 들에 헛돌기 표지(시각)를 남기고
  부모 에이전트에 한 줄 알린다(축 사이 약속 STUDIO_SEND·STUDIO_PARENT·STUDIO_AGENT — `<STUDIO_SEND> <부모> <글> --from <이름>`).
  부모가 없거나 보내기 실패면 표지와 표준 오류 한 줄.
- 대화 기록을 못 읽으면 이어 도는 중에는 지나간다(끝없이 막지 않는다).
"""
import shlex
import subprocess

from duty.libs import checkby, duties, hook, seat, settings, store, tail

TAG = "[duties]"
SKILL = "duties:duty"
SEND_ENV, PARENT_ENV = "STUDIO_SEND", "STUDIO_PARENT"
SEND_SECONDS = 30


def key_line(kind, ns=None):
    """막은 까닭의 열쇠 줄 — 대화 기록 JSON 에서도 그대로 견주게 영문·숫자·기호만."""
    return "(duties-key: %s)" % (kind if ns is None else "%s=%s" % (kind, ",".join(str(n) for n in ns)))


def answer(payload):
    """마지막 답 — 입력 last_assistant_message, 없으면 대화 기록의 마지막 어시스턴트 글, 못 읽으면 None."""
    text = payload.get("last_assistant_message")
    if isinstance(text, str) and text.strip():
        return text
    return hook.last_said(payload.get("transcript_path"))


def tail_reason(data, payload, cwd, environ, notes):
    """답 끝 줄 까닭 하나 또는 None."""
    on, why = settings.tail_lines(cwd, environ)
    if why:
        notes.append(why)
    if not on:
        return None
    text = answer(payload)
    if text is None:
        notes.append("duties: 마지막 답을 읽지 못해 답 끝 줄은 보지 않았다")
        return None
    found = tail.problems(text, data.get("duties") or [])
    if not found:
        return None
    left = [d for d in data.get("duties") or [] if d.get("state") in ("open", "active", "waiting")]
    return ("tail", key_line("tail", [k for k, _ in found]),
            "%s 답 끝 줄: %s. 열린 duty: %s — 답 끝을 `지시: …`·`남은 지시: <열린 duty>`·`대기: <상대 — 대기 duty>`로." % (
                TAG, "; ".join(t for _, t in found),
                ", ".join("%s(%s)" % (duties.tag(d), duties.WORD[d["state"]]) for d in left) or "없음"), [])


def reasons(data, key, cwd, environ, notes, payload=None):
    """[(종류, 열쇠 줄, 글, duty 들)…]"""
    out = []
    turn = data.get("turn") or {}
    if seat.named(key) and turn.get("human") and not turn.get("writes"):
        out.append(("gate", key_line("gate"),
                    "%s 사람 글로 연 턴인데 이번 턴에 duty 기록이 없다 — 받은 지시면 duty add \"<이름>\" --from <누구> --text \"<요지>\""
                    "(앞 지시에 이어진 것이면 duty note <번호> \"<말>\"), 지시가 아니면 duty none \"<까닭>\"." % TAG, []))
    days, why = settings.stale_wait_days(cwd, environ)
    if why:
        notes.append(why)
    now = store.parse_time(store.now())
    stale = []
    for duty in data.get("duties") or []:
        at = store.parse_time((duty.get("wait") or {}).get("at"))
        if duty.get("state") == "waiting" and at and (now - at).total_seconds() > days * 86400:
            stale.append(duty)
    if stale:
        out.append(("stale", key_line("stale", [d["n"] for d in stale]),
                    "%s 대기가 %g일을 넘었다: %s. 아직 기다리는 게 맞나 — 맞으면 다시 duty wait <번호> --who <상대> --why \"<까닭>\"(건 시각을 새로), "
                    "아니면 duty done <번호> --evidence \"<근거>\" 또는 duty start <번호>." % (TAG, days, ", ".join(
                        "%s(%s — %s, %s 부터)" % (duties.tag(d), d["wait"].get("who"), d["wait"].get("why") or "까닭 없음",
                                                (d["wait"].get("at") or "")[:10]) for d in stale)), stale))
    out += self_wait(data, now, payload or {})
    loop = [d for d in data.get("duties") or [] if d.get("state") in ("open", "active")]
    if loop:
        out.append(("loop", key_line("loop", [d["n"] for d in loop]),
                    "%s 열린 일이 남았다: %s. 이어 하거나 duty wait <번호> --who <상대> --why \"<까닭>\"·duty done <번호> --evidence \"<근거>\" "
                    "으로 옮긴다." % (TAG, ", ".join("%s(%s)" % (duties.tag(d), duties.WORD[d["state"]]) for d in loop)), loop))
    found = tail_reason(data, payload or {}, cwd, environ, notes)
    if found:
        out.append(found)
    return out


def self_wait(data, now, payload):
    """⑤ 자기 일 대기의 까닭들."""
    out = []
    rows = [d for d in data.get("duties") or [] if d.get("state") == "waiting"]
    late = [d for d in rows if checkby.overdue(d, now)]
    if late:
        stamp = ",".join("%s@%d" % (d["n"], int(store.parse_time(d["wait"]["check_by"]).timestamp())) for d in late)
        out.append(("overdue", "(duties-key: overdue=%s)" % stamp,
                    "%s 확인 시각이 지났다: %s. 기다리던 자기 일이 아직 도는지 직접 본다(경과·CPU·출력이 늘었는지 — 멈췄으면 그 pid 로 "
                    "내리고 좁혀 다시). 그 뒤 duty start/done 으로 옮기거나, 더 기다리면 duty wait <번호> --who … --why … "
                    "--check-by <분|HH:MM> 로 확인 시각을 새로." % (TAG, ", ".join(
                        "%s(%s — 확인 %s)" % (duties.tag(d), d["wait"].get("who"), checkby.local_hm(d["wait"]["check_by"]))
                        for d in late)), late))
    ahead = [d for d in rows if (d.get("wait") or {}).get("check_by") and not checkby.overdue(d, now)]
    tasks = payload.get("background_tasks")
    if isinstance(tasks, list) and tasks and not ahead:
        out.append(("self", key_line("self"),
                    "%s 이 세션의 백그라운드 일 %d개가 도는 채로 턴을 끝내려 한다 — 그 일이 걸리면 끝 알림이 오지 않아 아무도 깨우지 않는다. "
                    "기다리면 duty wait <번호> --who <그 일> --why \"<까닭>\" --check-by <분|HH:MM>(그 시각에 이 세션을 깨운다), "
                    "기다리지 않을 일이면 지금 내린다." % (TAG, len(tasks)), []))
    blind = [d for d in ahead if not (d.get("wait") or {}).get("wake")]
    if blind:
        out.append(("wake", key_line("wake", [d["n"] for d in blind]),
                    "%s 확인 시각을 걸었지만 깨울 길이 없다(세션 환경에 STUDIO_SEND·STUDIO_AGENT 가 없다): %s. 세션이 쉬는 동안 깨어나게 "
                    "Bash run_in_background 로 sleep <확인 시각까지 남은 초> 를 걸어 둔다(끝나면 하네스가 이 세션을 깨운다)." % (
                        TAG, ", ".join("%s(확인 %s)" % (duties.tag(d), checkby.local_hm(d["wait"]["check_by"])) for d in blind)), blind))
    return out


def tell_parent(agent, spun, environ):
    """(알린 부모 이름 또는 None, 표준 오류 한 줄 또는 None)."""
    send, parent = (environ.get(SEND_ENV) or "").strip(), (environ.get(PARENT_ENV) or "").strip()
    if not send or not parent or not agent:
        return None, "duties: 헛돌기 — 부모(STUDIO_PARENT)나 보내는 법(STUDIO_SEND)이 없어 알리지 못했다(표지만 남김)"
    text = "%s %s 가 열린 일에서 헛돈다 — 막힌 뒤 도구 없이 같은 까닭으로 끝내려 했다: %s" % (
        TAG, agent, ", ".join(duties.tag(d) for d in spun))
    try:
        done = subprocess.run(shlex.split(send) + [parent, text, "--from", agent], stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=SEND_SECONDS)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        return None, "duties: 헛돌기 — 부모 %s 에 알리지 못했다(%s)" % (parent, error)
    if done.returncode != 0:
        first = (done.stderr.strip().splitlines() or ["종료 %d" % done.returncode])[0]
        return None, "duties: 헛돌기 — 부모 %s 에 알리지 못했다(%s)" % (parent, first[:200])
    return parent, None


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
    tail = hook.transcript_tail(payload.get("transcript_path")) if active else None
    blocking, spun = [], []
    for kind, line, text, rows in reasons(data, key, cwd, environ, notes, payload):
        if not active:
            blocking.append("%s\n%s" % (text, line))
        elif tail is not None and line not in tail:
            blocking.append("%s\n%s" % (text, line))  # 이어 도는 중이어도 새 까닭이면 막는다
        elif kind == "loop" and tail is not None and hook.tool_used_after(tail, line):
            blocking.append("%s\n%s" % (text, line))  # 막힌 뒤 일을 했다 — 다시 막는다
        elif kind == "loop":
            spun = rows
        else:
            notes.append("duties: 같은 까닭으로 이미 막았다 — 두 번째라 지나간다 %s" % line)
    shown = None
    if blocking:
        text = "\n".join(blocking) + "\n자세한 것은 %s 스킬. 명령: python3 %s <명령>" % (SKILL, entry)
    else:
        text = None
        extra = ""
        if spun:
            at = store.now()
            for duty in spun:
                duty.setdefault("spins", []).append(at)
            agent = key[1] if seat.named(key) else (environ.get(store.AGENT_ENV) or "").strip()
            told, why = tell_parent(agent, spun, environ)
            if why:
                notes.append(why)
            extra = "\n헛돌기: %s — %s" % (", ".join(duties.tag(d) for d in spun),
                                         "부모 %s 에 알림" % told if told else "부모에 알리지 못함")
        shown = duties.four_lines(data) + extra
    store.save(home, key, data)
    return text, shown, notes
