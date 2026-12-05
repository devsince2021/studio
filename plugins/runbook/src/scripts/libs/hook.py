"""훅 입출력 꼴 — 케이스 패키지들이 같이 쓴다(Claude Code 공식 hooks 문서의 꼴).

- 입력: 표준 입력의 JSON 하나(PreToolUse 는 tool_name·tool_input·cwd, SessionStart 는 source·cwd). 못 읽으면 빈 것.
- PreToolUse 막기: 종료 2, 표준 오류의 글이 까닭으로 Claude 에게 간다(agents·coding-tools 의 훅과 같은 꼴).
- Stop 막기: 같은 꼴(종료 2 — 표준 오류의 글이 decision "block" 의 reason 과 같은 길로 Claude 에게 가고 대화가 이어진다).
  입력의 stop_hook_active 는 '이미 Stop 훅 때문에 이어 도는 중'이다(끝없이 막지 않게 보는 칸).
- 맥락 넣기: 표준 출력 JSON {"hookSpecificOutput": {"hookEventName": <사건>, "additionalContext": <글>}} — SessionStart 는 세션에,
  PostToolUse 는 도구 결과 옆에 붙어 다음 요청에 Claude 가 읽는다(막지 않는다 — 도구는 이미 실행됐다).
  PostToolUse 입력의 tool_response 는 도구의 결과(Bash 는 stdout·stderr·interrupted·isImage — 종료 코드 칸은 없다).
  실패한 도구 부름은 PostToolUse 가 아니라 PostToolUseFailure 로 간다.
"""
import json
import sys

START_SOURCES = ("startup", "resume", "clear", "compact")  # 새로 뜸·이어 뜸·/clear 뒤·줄인 뒤(fork 는 앞 대화를 이어받아 빼고)


def payload(stream=None):
    try:
        data = json.loads((stream or sys.stdin).read() or "{}")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def block(text):
    sys.stderr.write(text.rstrip("\n") + "\n")
    return 2


def context(text, event="SessionStart"):
    out = {"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}
    sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
    return 0
