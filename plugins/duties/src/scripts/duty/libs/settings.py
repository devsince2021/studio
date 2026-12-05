"""세팅 — 이 패키지 칸 duties.duty 만 읽는다: {"duties": {"duty": {"stale_wait_days": 3, "tail_lines": true}}}.

- stale_wait_days: 오래된 대기 문턱(일, 양의 수, 기본 3).
- tail_lines: 답 끝 줄 검사(libs/tail) 켬·끔(true·false, 기본 true).

찾는 차례(스튜디오 패키지마다 같은 약속, 코드는 이 패키지에 한 벌):
  1. 환경 변수 STUDIO_SETTINGS — 준 경로에 파일이 없으면 다음으로 넘어가지 않는다(칸 없음과 같다).
  2. 훅 입력 cwd 가 든 git 저장소의 본 저장소 자리 아래 `.claude/studio.local.json`.
훅에서 읽으므로 멈추지 않는다 — 못 찾거나 못 읽거나 값이 틀리면 기본값과 알림 한 줄.
"""
import json
import os
import subprocess

ENV = "STUDIO_SETTINGS"
RELATIVE = os.path.join(".claude", "studio.local.json")
KEYS = ("duties", "duty")
STALE_DEFAULT = 3


def _main_repo(cwd):
    try:
        done = subprocess.run(["git", "-C", cwd, "rev-parse", "--path-format=absolute", "--git-common-dir"],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0 or not done.stdout.strip():
        return None
    return os.path.dirname(done.stdout.strip().rstrip("/"))


def _find(cwd, environ):
    given = environ.get(ENV)
    if given:
        path = os.path.abspath(os.path.expanduser(given))
        return path if os.path.isfile(path) else None
    root = _main_repo(cwd) if cwd and os.path.isdir(cwd) else None
    path = os.path.join(root, RELATIVE) if root else None
    return path if path and os.path.isfile(path) else None


def _section(cwd, environ):
    """(칸 dict 또는 None, 읽기 실패 여부)."""
    path = _find(cwd, environ)
    if path is None:
        return None, False
    try:
        with open(path, encoding="utf-8") as f:
            value = json.load(f)
    except (OSError, ValueError):
        return None, True
    for key in KEYS:
        value = value.get(key) if isinstance(value, dict) else None
    return (value if isinstance(value, dict) else None), False


def stale_wait_days(cwd, environ):
    """(일 수, 알림 한 줄 또는 None)."""
    section, broken = _section(cwd, environ)
    if broken:
        return STALE_DEFAULT, "duties: 세팅 파일을 읽지 못해 대기 문턱은 기본 %d일" % STALE_DEFAULT
    days = (section or {}).get("stale_wait_days")
    if days is None:
        return STALE_DEFAULT, None
    if isinstance(days, bool) or not isinstance(days, (int, float)) or days <= 0:
        return STALE_DEFAULT, "duties: 세팅 duties.duty.stale_wait_days 는 양의 수 — 기본 %d일로 본다" % STALE_DEFAULT
    return days, None


def tail_lines(cwd, environ):
    """(답 끝 줄 검사를 켜나, 알림 한 줄 또는 None). 못 읽거나 값이 틀리면 켬."""
    section, broken = _section(cwd, environ)
    if broken:
        return True, None  # 같은 알림은 stale_wait_days 가 한 번 낸다
    on = (section or {}).get("tail_lines")
    if on is None:
        return True, None
    if not isinstance(on, bool):
        return True, "duties: 세팅 duties.duty.tail_lines 는 true·false — 켬으로 본다"
    return on, None
