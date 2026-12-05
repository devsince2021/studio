"""정리(compact) 전후 이어받기 — 정리 직전에 대화 기록 끝에서 '사람의 마지막 지시'와 '그 뒤 마지막 진행'을 뽑아 세션별 파일에 적고,
정리 뒤 세션 시작(SessionStart source=compact)이 그 두 줄을 한 번 꺼내 쓴다(꺼내면 지운다).

기록 자리: <Claude 홈>/studio/duties/compact/<세션 id>.json — {"session", "key", "at", "trigger", "ask", "progress"}.
꺼낼 때 파일의 session·key 가 지금 세션·열쇠와 다르거나, 파일이 없거나 깨졌으면 없는 것으로 본다(조용히 건너뜀).

사람 지시로 보는 것 — 대화 기록 JSONL 의 type "user" 줄 가운데 아래가 아닌 것의 글:
- isMeta(훅·명령이 넣은 글)·isCompactSummary(정리 요약)·isSidechain(하위 에이전트 대화)
- 도구 결과(content 조각에 tool_result)
- 글머리가 '<'(system-reminder·task-notification·command-name·local-command 처럼 감싼 자동 글),
  'Another Claude session sent'(다른 세션 메시지), 'This session is being continued'(정리 요약), '[Request interrupted'(끊김 표시)
조각 목록이면 text 조각 가운데 위 글머리가 아닌 것만 잇는다.
Claude 가 도는 중에 사람이 친 글은 type "attachment" 줄(attachment.type "queued_command", 글은 prompt 칸)로만 남는다 — 그 가운데
commandMode 가 "prompt" 이고 isMeta(다른 세션 메시지)·isSidechain 이 아닌 것의 글도 같은 글머리 거르기로 사람 지시로 본다
(commandMode "task-notification" 같은 자동 글은 아니다). 기록 차례상 더 뒤에 있는 것이 마지막 지시다. 진행은 그 지시 뒤의 마지막 어시스턴트 글(text 조각)을 한 줄로 편 것.
"""
import json
import os
import tempfile

from duty.libs import hook, store, tuning, turnend

ASK_CHARS = "DUTIES_DUTY_COMPACT_ASK_CHARS"
PROGRESS_CHARS = "DUTIES_DUTY_COMPACT_PROGRESS_CHARS"
TAIL_BYTES = "DUTIES_DUTY_COMPACT_TAIL_BYTES"
NOT_HUMAN = ("<", "Another Claude session sent", "This session is being continued", "[Request interrupted")


def path_of(home_dir, session):
    return os.path.join(store.root(home_dir), "compact", session + ".json")


def one_line(text, limit):
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def human_text(record):
    """사람이 친 글 또는 None."""
    if record.get("type") == "attachment":  # Claude 가 도는 중에 친 글 — queued_command 로만 남는다
        queued = record.get("attachment")
        if (not isinstance(queued, dict) or queued.get("type") != "queued_command" or queued.get("commandMode") != "prompt"
                or queued.get("isMeta") or record.get("isSidechain")):
            return None
        texts = [t for t in hook.texts(queued.get("prompt")) if t.strip() and not t.lstrip().startswith(NOT_HUMAN)]
        return "\n".join(texts) or None
    if record.get("type") != "user" or record.get("isMeta") or record.get("isCompactSummary") or record.get("isSidechain"):
        return None
    content = (record.get("message") or {}).get("content") if isinstance(record.get("message"), dict) else None
    if isinstance(content, list) and any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
        return None
    texts = [t for t in hook.texts(content) if t.strip() and not t.lstrip().startswith(NOT_HUMAN)]
    return "\n".join(texts) or None


def scan(tail, cut):
    """대화 기록 끝부분 → (사람의 마지막 지시, 그 뒤 마지막 진행). cut(앞이 잘린 끝부분)이면 첫 줄은 잘렸을 수 있어 버린다."""
    lines = tail.splitlines()[1 if cut else 0:]
    ask, progress = None, None
    for line in lines:
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not isinstance(record, dict):
            continue
        text = human_text(record)
        if text:
            ask, progress = text, None  # 그 지시 뒤의 진행만 본다
            continue
        text = hook.said_text(record)
        if text:
            progress = text
    return ask, progress


def keep(home_dir, key, payload):
    """PreCompact — 두 줄을 적는다(못 읽으면 적지 않는다). 세션 id 꼴이 틀리면 지나간다."""
    session = payload.get("session_id")
    if not isinstance(session, str) or not store._SESSION.match(session):
        return
    ask_limit, progress_limit = tuning.count(ASK_CHARS), tuning.count(PROGRESS_CHARS)
    size = tuning.count(TAIL_BYTES)
    tail = hook.transcript_tail(payload.get("transcript_path"), size)
    if tail is None:
        return
    ask, progress = scan(tail, len(tail.encode("utf-8", "replace")) >= size)
    data = {"session": session, "key": store.label(key), "at": store.now(),
            "trigger": payload.get("trigger") if isinstance(payload.get("trigger"), str) else None,
            "ask": one_line(ask, ask_limit) if ask else None,
            "progress": one_line(progress, progress_limit) if progress else None}
    path = path_of(home_dir, session)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".compact.", suffix=".tmp", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
            f.write("\n")
        os.replace(temp, path)
    except BaseException:
        if os.path.exists(temp):
            os.unlink(temp)
        raise


def take(home_dir, key, payload):
    """SessionStart(compact) — 이 세션·열쇠의 기록이면 두 줄(글 목록)을 내고 파일을 지운다. 아니면 []."""
    session = payload.get("session_id")
    if not isinstance(session, str) or not store._SESSION.match(session):
        return []
    path = path_of(home_dir, session)
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    if not isinstance(data, dict) or data.get("session") != session or data.get("key") != store.label(key):
        return []
    try:
        os.unlink(path)
    except OSError:
        pass
    ask, progress = data.get("ask"), data.get("progress")
    if not (isinstance(ask, str) and ask) and not (isinstance(progress, str) and progress):
        return []
    return ["%s 정리 전 사람의 마지막 지시(%s): %s" % (turnend.TAG, data.get("at") or "때 모름",
                                               ask if isinstance(ask, str) and ask else "(못 찾음)"),
            "정리 전 마지막 진행: %s" % (progress if isinstance(progress, str) and progress else "(아직 답 없음)")]
