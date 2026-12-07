"""훅 넷 — hook-prompt(UserPromptSubmit)·hook-stop(Stop)·hook-start(SessionStart)·hook-pre-compact(PreCompact). 훅은 자기
오류로 막지 않는다(열림 실패 — 표준 오류 한 줄, 종료 0).

hook-prompt: 이번 턴을 새로 연다(turn — 연 글이 사람 글인가, 쓰기 표시 비움). 이름 있는 세션은 저장이 없으면 만들고, 이름 없는
             세션은 저장이 있을 때만. 사람 글이면 이름 있는 세션에 한 줄 일깨움(열린 일·명령). 확인 시각이 지난 자기 일 대기가 있으면
             어떤 글로 연 턴이든 그것을 먼저 한 줄.
hook-stop:   libs/turnend — 막으면 종료 2 와 까닭, 아니면 네 줄을 systemMessage 로.
hook-start:  열린 duty 마다 모든 칸(notes 는 최근 10개)과 직전 세션 가리킴을 맥락으로. 정리 뒤(source=compact)면 그 앞에
             정리 전 두 줄(사람의 마지막 지시·마지막 진행 — libs/compact)을 붙이고 그 기록을 지운다. duty 저장은 쓰지 않는다.
hook-pre-compact: 정리 직전에 대화 기록 끝에서 두 줄을 뽑아 세션별 파일에 적는다(libs/compact). 맥락은 내지 않는다.
"""
import os
import sys

from duty.libs import checkby, compact, duties, hook, seat, store, turnend

# 사람이 친 글이 아닌 것 — Claude Code 가 스스로 연 턴의 글머리(작업 알림·시스템 알림·로컬 명령 출력)
AUTOMATIC = ("<task-notification", "<system-reminder", "<local-command", "<bash-input", "<bash-stdout",
             "<bash-stderr", "<scheduled-task")


def entry():
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main.py")


def human(prompt):
    text = (prompt or "").lstrip() if isinstance(prompt, str) else ""
    return bool(text) and not text.startswith(AUTOMATIC)


def _guarded(name, work):
    try:
        return work()
    except Exception as error:  # 훅은 자기 오류로 막지 않는다
        sys.stderr.write("duties: %s 건너뛴다 — %s\n" % (name, " ".join(str(error).split())[:300]))
        return 0


def prompt():
    payload = hook.payload()

    def work():
        found = seat.of(payload, os.environ)
        if found is None:
            return 0
        home, key = found
        data = store.load(home, key)
        if data is None and not seat.named(key):
            return 0
        data = data or store.fresh()
        is_human = human(payload.get("prompt"))
        data["turn"] = {"at": store.now(), "human": is_human, "writes": []}
        store.mark_session(data, payload)
        store.save(home, key, data)
        late = [d for d in data.get("duties") or [] if checkby.overdue(d)]
        parts = []
        if late:  # 어떤 글로 연 턴이든(깨움·작업 알림 포함) 확인 시각이 지난 자기 일 대기를 먼저 일깨운다
            parts.append("%s 확인 시각이 지난 대기: %s — 그 일이 아직 도는지 직접 보고 옮긴다(start/done 또는 wait --check-by)." % (
                turnend.TAG, ", ".join("%s(%s — 확인 %s)" % (duties.tag(d), d["wait"].get("who"),
                                                           checkby.local_hm(d["wait"]["check_by"])) for d in late)))
        if is_human and seat.named(key):
            rows = duties.opened(data)
            listing = ", ".join("%s(%s)" % (duties.tag(d), duties.WORD[d["state"]]) for d in rows) or "없음"
            parts.append("%s 이 글이 지시면 duty add(앞 지시에 이어진 것이면 duty note), 아니면 duty none \"<까닭>\" — 이번 턴에 "
                         "하나는 부른다. 열린 일: %s. 명령: python3 %s <명령>" % (turnend.TAG, listing, entry()))
        if not parts:
            return 0
        return hook.context("\n".join(parts), "UserPromptSubmit")
    return _guarded("턴 시작 표시를", work)


def stop():
    payload = hook.payload()
    result = {}

    def work():
        blocked, shown, notes = turnend.judge(payload, os.environ, entry())
        result.update(blocked=blocked, shown=shown, notes=notes)
        return 0
    _guarded("턴 끝 검사를", work)
    for line in result.get("notes") or []:
        sys.stderr.write(line + "\n")
    if result.get("blocked"):
        return hook.block(result["blocked"])
    if result.get("shown"):
        return hook.system_message(result["shown"])
    return 0


def start():
    payload = hook.payload()

    def work():
        found = seat.of(payload, os.environ)
        if found is None:
            return 0
        home, key = found
        data = store.load(home, key)
        if data is None and not seat.named(key):
            return 0
        parts = compact.take(home, key, payload) if payload.get("source") == "compact" else []
        rows = duties.opened(data or {})
        if rows:
            parts.append("%s 열린 duty — 이것만으로 이어받는다(바뀌면 명령으로 고친다):" % turnend.TAG)
            parts += [duties.detail(d) for d in rows]
        else:
            parts.append("%s 열린 duty 없음." % turnend.TAG)
        parts.append("받은 지시는 duty add, 시작은 start, 기다림은 wait, 끝은 done --evidence, 뒤따른 지시는 note, 지시가 아닌 턴은 "
                     "none — 명령: python3 %s <명령>. 자세한 것은 %s 스킬." % (entry(), turnend.SKILL))
        last = (data or {}).get("session") or {}
        if last.get("id") and last.get("id") != payload.get("session_id"):
            parts.append("직전 세션: %s · %s · %s — 결정·배경이 필요하면 거기서 찾는다" % (
                last.get("id"), last.get("transcript") or "기록 자리 모름", (data or {}).get("last_write_at") or "쓴 적 없음"))
        return hook.context("\n".join(parts), "SessionStart")
    return _guarded("열린 duty 넣기를", work)


def pre_compact():
    payload = hook.payload()

    def work():
        found = seat.of(payload, os.environ)
        if found is None:
            return 0
        home, key = found
        if store.load(home, key) is None and not seat.named(key):
            return 0
        compact.keep(home, key, payload)
        return 0
    return _guarded("정리 전 기록을", work)
