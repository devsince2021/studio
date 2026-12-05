"""저장소 설정 읽기 — 스튜디오 세팅 파일의 `place.project` 칸(scripts/settings.py)."""
from project.libs import settings

KEYS = ("repo", "origin", "hub", "base")


def problems(project):
    """칸 넷(repo·origin·hub·base)이 모두 비지 않은 글인지. 문제 목록."""
    if not isinstance(project, dict):
        return ["%s: JSON 객체가 아니다" % settings.WHERE]
    found = []
    missing = [k for k in KEYS if k not in project]
    unknown = [k for k in project if k not in KEYS]
    if missing or unknown:
        found.append("%s: 열쇠가 맞지 않다 (빠짐: %s, 모름: %s)"
                     % (settings.WHERE, ", ".join(missing) or "없음", ", ".join(unknown) or "없음"))
    for key in KEYS:
        if key in project and not (isinstance(project[key], str) and project[key].strip()):
            found.append("%s.%s: 비지 않은 글이어야 한다" % (settings.WHERE, key))
    return found


def load():
    return settings.load()[1]
