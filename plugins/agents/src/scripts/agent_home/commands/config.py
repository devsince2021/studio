"""config example | config skeleton | config check — 세팅 파일의 이 패키지 칸(agents.agent-home) 안내.

- example: 이 칸의 예시 JSON(값은 자리 표시). 세팅 파일의 꼭대기부터 이 칸까지의 꼴로 낸다.
- skeleton: 이 칸의 빈 뼈대 — 커밋 이름·메일의 자리(값 null)와 빈 env(홈 settings.json 의 env 에 더할 환경 변수 — 비워 둬도 된다). 세팅 파일을 읽지 않는다(세팅 파일이 없을 때 agent adopt 가 받아
  쓴다). 손으로 채운다.
- check: 찾은 세팅 파일에서 이 칸만 검사해 JSON 으로 — 값은 내지 않고 git 은 있음·없음만, env 는 열쇠 이름 목록만. 걷은 옛 칸 ask_user 가 남아 있으면 지우라고
  알린다(문제 하나 — 홈 열기는 막지 않는다).
  문제가 없으면 종료 0, 있으면 1. 세팅 파일을 못 찾거나 칸이 없으면 멈춘다(2).
"""
import json
import sys

from agent_home.libs import config, settings
from libs.errors import Stop

EXAMPLE = {"git": {"name": "<커밋 이름>", "email": "<커밋 메일>"}, "env": {"<환경 변수 이름>": "<값>"}}
OLD_ASK = ("%s.%s 는 걷었다 — 지운다(옮길 곳 없음). 질문 창은 이제 부모 기록이 없는 세션(나무의 꼭대기)만 쓰고, 부모가 있는 세션은 "
           "부모에게 묻는다(agents 플러그인의 agent 스킬 \"부모와 윗선\")")


def check():
    path, section = settings.load()
    found = list(config.problems(section))
    if isinstance(section, dict) and config.OLD_ASK in section:
        found.append(OLD_ASK % (settings.WHERE, config.OLD_ASK))
    value = section.get("git") if isinstance(section, dict) else None
    value = value if isinstance(value, dict) else {}
    shown = {key: "있음" if isinstance(value.get(key), str) and value[key].strip() else "없음" for key in config.GIT_KEYS}
    env = section.get("env") if isinstance(section, dict) else None
    report = {"file": path, "section": settings.WHERE, "ok": not found, "problems": found, "git": shown,
              "env": sorted(env) if isinstance(env, dict) else []}
    sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return 0 if not found else 1


def main(args):
    if args in (["example"], ["skeleton"]):
        value = EXAMPLE if args == ["example"] else {"git": dict((key, None) for key in config.GIT_KEYS), "env": {}}
        for key in reversed(settings.KEYS):
            value = {key: value}
        sys.stdout.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
        return 0
    if args == ["check"]:
        return check()
    raise Stop("쓰는 법: config {example,skeleton,check}")
