"""설정 읽기.

- 플러그인 기본값 src/presets/agent-home.json(홈에 넣을 값 — 커밋해도 되는 것). 시험용은 환경 변수 AGENTS_AGENT_HOME_FILE.
- 커밋 이름·메일(커밋하지 않는 값)은 스튜디오 세팅 파일의 agents.agent-home 칸의 git(libs/settings.py) — git().
- 홈 settings.json 의 env 에 더할 환경 변수(기기·프로젝트마다 다른 값)는 같은 칸의 env(글 열쇠 → 글 값, 없어도 된다) — home_env()가
  커밋 이름·메일과 합쳐 낸다(open·fill 이 같은 값을 쓴다).
- 플러그인 규칙 src/rules/status-map.json(상태 규칙: 등록 파일 status → Claude 의 상태 이름(map), 우리의 상태와 합치는 표(combine)).
  시험용은 AGENTS_AGENT_HOME_STATUS_FILE.
"""
import json
import os
import re

from agent_home.libs import settings
from libs import paths
from libs.errors import Stop

ENV = "AGENTS_AGENT_HOME_FILE"
STATUS_ENV = "AGENTS_AGENT_HOME_STATUS_FILE"
STATES = ("idle", "busy", "waiting", "unknown")
# 내어 주는 상태는 일곱. combine 의 값 "claude" 는 "Claude 의 상태 그대로".
ALL_STATES = ("absent", "starting", "idle", "busy", "waiting", "stopping", "unknown")


def path():
    return os.environ.get(ENV) or os.path.join(paths.PRESETS_DIR, "agent-home.json")


def load():
    with open(path(), encoding="utf-8") as f:
        return json.load(f)


GIT_KEYS = ("name", "email")
OLD_ASK = "ask_user"
GIT_ENV = {"GIT_AUTHOR_NAME": "name", "GIT_COMMITTER_NAME": "name",
           "GIT_AUTHOR_EMAIL": "email", "GIT_COMMITTER_EMAIL": "email"}
ENV_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def env_problems(section):
    """세팅의 이 칸의 env(없어도 된다)의 문제 목록 — 객체, 열쇠는 환경 변수 이름 꼴, 값은 글, 커밋 이름·메일 열쇠(GIT_ENV)는 거절."""
    where = settings.WHERE
    if not isinstance(section, dict) or "env" not in section:
        return []
    value = section["env"]
    if not isinstance(value, dict):
        return ["%s.env: JSON 객체가 아니다" % where]
    found = []
    for key in sorted(value):
        if not ENV_NAME.match(key):
            found.append("%s.env 이름 꼴(영문·숫자·_, 숫자로 시작하지 않음)이 아니다: %r" % (where, key))
        elif key in GIT_ENV:
            found.append("%s.env.%s: 커밋 이름·메일은 git 칸(git.name·git.email)에 둔다" % (where, key))
        elif not isinstance(value[key], str):
            found.append("%s.env.%s: 값이 글이 아니다" % (where, key))
    return found


def problems(section):
    """세팅의 이 칸(agents.agent-home)의 문제 목록 — git 과 env."""
    return git_problems(section) + env_problems(section)


def git_problems(section):
    """세팅의 이 칸(agents.agent-home)의 git 문제 목록 — git.name·git.email 이 비지 않은 글인지(모르는 칸도)."""
    where = settings.WHERE
    if not isinstance(section, dict):
        return ["%s: JSON 객체가 아니다" % where]
    # ask_user: 걷은 옛 칸(질문 창 허용 목록) — 남아 있어도 홈 열기를 막지 않는다(config check 가 지우라고 알린다 — OLD_ASK)
    found = ["%s: 모르는 칸 %s" % (where, k) for k in section if k not in ("git", "env", OLD_ASK)]
    value = section.get("git")
    if not isinstance(value, dict):
        return found + ["%s.git: 없거나 JSON 객체가 아니다" % where]
    for key in value:
        if key not in GIT_KEYS:
            found.append("%s.git: 모르는 칸 %s" % (where, key))
    for key in GIT_KEYS:
        if not (isinstance(value.get(key), str) and value[key].strip()):
            found.append("%s.git.%s: 없거나 빈 글이다" % (where, key))
    if isinstance(value.get("email"), str) and value["email"].strip() and "@" not in value["email"]:
        found.append("%s.git.email: 메일 꼴(@)이 아니다" % where)
    return found


def home_env():
    """{이름: 값} — 홈 settings.json 의 env 에 넣을 것: 세팅 칸 env 와 커밋 이름·메일(GIT_AUTHOR_NAME…). 세팅에 없거나 틀리면 멈춘다."""
    path, section = settings.load()
    found = problems(section)
    if found:
        raise Stop("세팅 파일 %s 의 %s 칸이 맞지 않다: %s — config check 로 보라" % (path, settings.WHERE, "; ".join(found)))
    value = dict(section.get("env") or {})
    value.update((env, section["git"][key].strip()) for env, key in GIT_ENV.items())
    return value


def _rules():
    file = os.environ.get(STATUS_ENV) or os.path.join(paths.RULES_DIR, "status-map.json")
    with open(file, encoding="utf-8") as f:
        return json.load(f)


def status_map():
    """{등록 파일 status 값: Claude 의 상태 이름}. 표에 없는 값은 부르는 쪽이 unknown 으로 둔다."""
    table = _rules()["map"]
    bad = {raw: ours for raw, ours in table.items() if ours not in STATES}
    if bad:
        raise Stop("status-map.json 의 값은 %s 가운데 하나여야 한다: %r" % ("·".join(STATES), bad))
    return table


def combine_rules():
    """{우리의 상태: {"absent": 내어 줄 상태, "running": 내어 줄 상태}}. 값 "claude" 는 Claude 의 상태 그대로."""
    table = _rules().get("combine")
    if not isinstance(table, dict) or not table:
        raise Stop("status-map.json 에 combine 표가 없다")
    for ours, row in table.items():
        claude_owned = ours == "absent" or ours in STATES  # Claude 가 적는 사실은 우리의 상태가 될 수 없다
        bad_row = (not isinstance(row, dict) or sorted(row) != ["absent", "running"]
                   or any(v != "claude" and v not in ALL_STATES for v in row.values()))
        if claude_owned or bad_row:
            raise Stop("status-map.json 의 combine 줄이 맞지 않다: %r: %r" % (ours, row))
    return table
