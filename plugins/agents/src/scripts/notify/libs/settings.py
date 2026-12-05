"""스튜디오 세팅 파일에서 이 패키지의 칸 `agents.notify` 만 읽는다 — 찾는 약속(찾는 차례·읽기)은 플러그인 공용 `libs/settings.py` 한 벌을
같이 쓰고, 칸은 여기 KEYS 로 정해 자기 칸만 준다(남의 칸은 읽지도 알지도 않는다).

칸: `webhook_file` — Discord 웹훅 주소 한 줄을 담은 파일의 절대 경로(그 기기의 것). 주소는 비밀이라 세팅에 값을 넣지 않는다 —
세팅은 `agent reach`가 다른 기기로 통째로 물려주는 파일이다. 칸이 없거나 비었으면(세팅 파일·이 칸이 없어도) 알림이 꺼진 것.
"""
import os

from libs import settings as studio
from libs.errors import Stop

KEYS = ("agents", "notify")
WHERE = ".".join(KEYS)
FIELD = "webhook_file"
SKELETON = {}  # 빈 뼈대의 이 칸 — webhook_file 은 골라서(없으면 꺼짐)
EXAMPLE = {FIELD: "<골라서: Discord 웹훅 주소 한 줄을 담은 파일의 절대 경로(0600) — 없거나 비면 알림 꺼짐>"}


def skeleton():
    """세팅 꼭대기부터 이 칸까지의 빈 뼈대."""
    value = dict(SKELETON)
    for key in reversed(KEYS):
        value = {key: value}
    return value


def example():
    value = dict(EXAMPLE)
    for key in reversed(KEYS):
        value = {key: value}
    return value


def load():
    """(경로, 자기 칸의 값). 칸이 없으면 멈춘다."""
    return studio.load(KEYS)


def webhook_file():
    """(웹훅 파일 절대 경로 또는 None — 꺼짐, 꺼진 까닭 또는 None). 꼴이 틀리면 멈춘다."""
    try:
        _, section = load()
    except Stop as why:
        return None, "세팅을 찾지 못했다(%s)" % why
    if not isinstance(section, dict):
        raise Stop("세팅 %s 는 JSON 객체여야 한다" % WHERE)
    value = section.get(FIELD)
    if value is None or (isinstance(value, str) and not value.strip()):
        return None, "세팅 %s.%s 가 비었다" % (WHERE, FIELD)
    return path_of(value), None


def path_of(value):
    """칸 값의 꼴 검사 — 절대 경로 글이어야 한다."""
    if not isinstance(value, str):
        raise Stop("세팅 %s.%s 는 글(웹훅 파일의 절대 경로)이어야 한다" % (WHERE, FIELD))
    value = value.strip()
    if not os.path.isabs(value):
        raise Stop("세팅 %s.%s 는 절대 경로여야 한다(~·상대 경로 거절)" % (WHERE, FIELD))
    return value
