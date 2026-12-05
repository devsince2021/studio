"""이 훅·명령이 볼 자리 — 끄기·하위 에이전트·기록 열쇠.

- 끄기: 환경 STUDIO_DUTIES=0 이면 모든 훅이 지나간다(세팅 칸은 없다). 명령은 그대로 돈다.
- 하위 에이전트·팀원 안에서 도는 훅(입력에 agent_id)은 지나간다 — duty 는 세션의 주 대화가 다룬다.
- 열쇠: libs/store.key_of — 에이전트 이름(STUDIO_AGENT)이 있으면 이름으로, 없으면 세션 id 로.
- 기록 관문(사람 글로 연 턴에 쓰기가 없으면 막음)은 이름 있는 세션만. 이름 없는 세션(손 세션·긱)은 저장이 있을 때만 나머지를 본다 —
  같은 기기의 긱은 리드 홈을 같이 쓰지만 이름이 없고 duty 를 쓰지 않으니 아무 일도 없다.
"""
from duty.libs import store

OFF_ENV = "STUDIO_DUTIES"


def off(environ):
    return (environ.get(OFF_ENV) or "").strip() == "0"


def of(payload, environ):
    """(홈, 열쇠) 또는 None(지나감)."""
    if off(environ) or payload.get("agent_id"):
        return None
    session = payload.get("session_id") if isinstance(payload.get("session_id"), str) else ""
    key = store.key_of(session, environ)
    if key is None:
        return None
    return store.home(environ=environ), key


def named(key):
    return key[0] == "agents"
