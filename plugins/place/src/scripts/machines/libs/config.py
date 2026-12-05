"""기기 목록 읽기·고쳐 쓰기 — 스튜디오 세팅 파일의 `place.machines` 칸(scripts/settings.py)."""
from machines.libs import settings
from libs.errors import Stop


def _checked(path, machines):
    if not isinstance(machines, dict) or not all(isinstance(v, dict) for v in machines.values()):
        raise Stop("세팅 파일 %s 의 %s 칸이 {기기 이름: 기기} 꼴이 아니다 — config check 로 보라" % (path, settings.WHERE))
    return machines


def read():
    """(세팅 파일 경로, 기기 목록)."""
    path, machines = settings.load()
    return path, _checked(path, machines)


def load():
    return read()[1]


def save(path, machines):
    """기기 목록 칸만 고쳐 쓴다(나머지 칸은 그대로, 커밋하지 않는다). 쓴 파일 경로를 돌려준다."""
    return settings.save(path, machines)


def machine(machines, name):
    if name not in machines:
        raise Stop("설정에 없는 기기다: %s" % name)
    return machines[name]
