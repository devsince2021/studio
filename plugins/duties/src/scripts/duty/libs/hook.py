"""훅 입출력 꼴(Claude Code 공식 hooks 문서의 꼴).

- 입력: 표준 입력의 JSON 하나. 공통 칸 session_id·transcript_path·cwd·hook_event_name, 하위 에이전트·팀원 안에서 돌면
  agent_id·agent_type. Stop 은 stop_hook_active(이미 Stop 훅 때문에 이어 도는 중), SessionStart 는 source,
  UserPromptSubmit 는 prompt(사람이 친 글만이 아니다 — 예약 작업·뒤에서 돈 하위 에이전트의 보고·다른 세션의 메시지에도 분다).
  못 읽으면 빈 것.
- Stop 막기: 종료 2, 표준 오류의 글이 까닭으로 Claude 에게 가고 대화가 이어진다. (표준 출력이 비고 표준 오류에 파일을 못 찾았다는
  꼴의 글이 있으면 Claude Code 가 스크립트가 없는 것으로 보고 막지 않는다 — 막는 글에 그런 말을 쓰지 않는다.)
- Stop 을 막지 않고 사용자에게 글 보이기: 종료 0 과 표준 출력 JSON {"systemMessage": <글>}(공통 출력 칸 — 사용자에게 보이는 알림).
- 맥락 넣기: 표준 출력 JSON {"hookSpecificOutput": {"hookEventName": <사건>, "additionalContext": <글>}} — SessionStart·
  UserPromptSubmit 둘 다 이 꼴을 받는다.
- 대화 기록(transcript_path)은 JSONL — 도구 부름은 {"type": "tool_use", …} 조각으로 남는다. 막은 글(표준 오류)도 기록에 남는다.
"""
import json
import os
import re
import sys

TAIL_BYTES = 512 * 1024  # 대화 기록은 끝부분만 본다
_TOOL_USE = re.compile(r'"type"\s*:\s*"tool_use"')


def payload(stream=None):
    try:
        data = json.loads((stream or sys.stdin).read() or "{}")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def block(text):
    sys.stderr.write(text.rstrip("\n") + "\n")
    return 2


def context(text, event):
    out = {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}
    sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
    return 0


def system_message(text):
    sys.stdout.write(json.dumps({"systemMessage": text}, ensure_ascii=False) + "\n")
    return 0


def transcript_tail(path, size=TAIL_BYTES):
    """대화 기록의 끝 size 바이트(글) — 못 읽으면 None."""
    if not isinstance(path, str) or not os.path.isfile(path):
        return None
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            end = f.tell()
            f.seek(max(0, end - size))
            return f.read().decode("utf-8", "replace")
    except OSError:
        return None


def texts(content):
    """메시지 content(글 또는 조각 목록) → text 조각들의 글."""
    if isinstance(content, str):
        return [content]
    if not isinstance(content, list):
        return []
    return [b.get("text") for b in content if isinstance(b, dict) and b.get("type") == "text" and isinstance(b.get("text"), str)]


def said_text(record):
    """대화 기록 한 줄 → 어시스턴트 글(text 조각) 또는 None — 도구 부름만 있는 줄은 None."""
    if record.get("type") != "assistant" or record.get("isSidechain") or not isinstance(record.get("message"), dict):
        return None
    content = record["message"].get("content")
    found = [t for t in texts(content) if t.strip()] if isinstance(content, list) else []
    return "\n".join(found) or None


def last_said(path):
    """대화 기록 끝부분에서 마지막 어시스턴트 글 — 그 뒤에 도구 부름이 있으면 마지막 답이 아니니 None. 못 읽으면 None."""
    tail = transcript_tail(path)
    if tail is None:
        return None
    for line in reversed(tail.splitlines()):
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if not isinstance(record, dict) or record.get("type") != "assistant" or record.get("isSidechain"):
            continue
        content = (record.get("message") or {}).get("content") if isinstance(record.get("message"), dict) else None
        if isinstance(content, list) and any(isinstance(b, dict) and b.get("type") == "tool_use" for b in content):
            return None
        text = said_text(record)
        if text:
            return text
    return None


def tool_used_after(tail, key):
    """대화 기록 끝부분에서 key 가 마지막으로 나온 뒤에 도구 부름(tool_use)이 있나."""
    at = tail.rfind(key)
    return at >= 0 and bool(_TOOL_USE.search(tail, at + len(key)))
