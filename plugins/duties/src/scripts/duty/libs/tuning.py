"""이 플러그인의 조절 값(실제로 쓸 때와 시험에서 값이 다른 숫자 — 정리 전 기록의 글자 수 상한·읽는 바이트 수).

값의 정본은 플러그인의 `src/.env.production` 하나다(열쇠 앞머리 DUTIES_<패키지>_) — 처음 부를 때 읽는다. 같은 이름의 환경 변수가
프로세스에 있으면 그것이 이긴다(시험은 `.env.test` 의 값을 환경 변수로 넣는다). 파일이 없거나 열쇠가 빠졌거나 값이 양의 숫자가
아니면 다른 값으로 돌지 않고 멈춘다(Stop — 훅은 그 멈춤을 건너뜀으로 바꾼다). `.env` 꼴은 빈 줄·`#` 주석·`KEY=VALUE` 만.
"""
import os
import re

from duty.libs.errors import Stop

SRC = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
PRODUCTION = os.path.join(SRC, ".env.production")
LINE = re.compile(r"^([A-Z][A-Z0-9_]*)=(\S*)$")
_cache = {}


def parse(path):
    """`.env` 파일 → {열쇠: 글}. 꼴이 틀린 줄·같은 열쇠 두 번이면 멈춘다."""
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError as error:
        raise Stop("조절 값 파일을 읽지 못했다: %s (%s)" % (path, error))
    values = {}
    for number, line in enumerate(lines, 1):
        text = line.strip()
        if not text or text.startswith("#"):
            continue
        match = LINE.match(text)
        if not match:
            raise Stop("조절 값 파일 %s 의 %d번째 줄이 KEY=VALUE 꼴이 아니다: %r" % (path, number, line))
        if match.group(1) in values:
            raise Stop("조절 값 파일 %s 에 %s 가 두 번 있다" % (path, match.group(1)))
        values[match.group(1)] = match.group(2)
    return values


def count(key):
    """조절 값 하나(양의 정수). 환경 변수 > .env.production."""
    if "file" not in _cache:
        _cache["file"] = parse(PRODUCTION)
    text = os.environ.get(key)
    where = "환경 변수 %s" % key
    if text is None:
        if key not in _cache["file"]:
            raise Stop("조절 값 %s 가 %s 에 없다" % (key, PRODUCTION))
        text, where = _cache["file"][key], "%s 의 %s" % (PRODUCTION, key)
    try:
        value = int(text)
    except ValueError:
        value = 0
    if not value > 0:
        raise Stop("%s 가 양의 정수가 아니다: %r" % (where, text))
    return value
