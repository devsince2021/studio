"""스튜디오 세팅 파일에서 이 패키지의 칸 `agents.agent-auth` 만 읽고 고쳐 쓴다 — 찾는 약속(찾는 차례·읽기·고쳐 쓰기)은 플러그인 공용
`libs/settings.py` 한 벌을 같이 쓰고, 칸은 여기 KEYS 로 정해 자기 칸만 준다(남의 칸은 읽지도 알지도 않는다).
"""
from libs import settings as studio

KEYS = ("agents", "agent-auth")
WHERE = ".".join(KEYS)


def load():
    """(경로, 자기 칸의 값). 칸이 없으면 멈춘다."""
    return studio.load(KEYS)


def save(path, value):
    """자기 칸만 value 로 바꿔 쓴다. 나머지 칸은 지금 파일에서 읽은 그대로."""
    return studio.save(path, KEYS, value)
