"""config example | config skeleton | config check — 세팅 파일의 이 패키지 칸(agents.agent-auth) 안내.

- example: 이 칸의 예시 JSON(값은 자리 표시). 세팅 파일의 꼭대기부터 이 칸까지의 꼴로 낸다.
  policy 에는 꼭 둘 order·enabled 만 — limit·fallback·recover·reset_grace 는 빼면 src/presets/policy.json 의 기본값.
- skeleton: 이 칸의 빈 뼈대 — 빈 풀({"tokens": {}}). 세팅 파일을 읽지 않는다(세팅 파일이 없을 때 agent adopt 가 받아 쓴다).
  빈 풀은 문제가 아니다 — 토큰은 골라서 add 로 넣는다.
- check: 찾은 세팅 파일에서 이 칸만 검사해 JSON 으로. 토큰 값은 내지 않고 있음·없음·꼴 틀림만.
  문제가 없으면 종료 0, 있으면 1. 세팅 파일을 못 찾거나 칸이 없으면 멈춘다(2).
"""
import json
import sys

from agent_auth.libs import config, settings
from libs.errors import Stop

EXAMPLE = {"tokens": {"<토큰 이름>": {"token": "<셋업 토큰 값 sk-ant-oat…>", "account": "<발급한 계정>",
                                     "issued": None, "policy": {"order": 1, "enabled": True}}}}


def check():
    path, section = settings.load()
    found = config.problems(section)
    tokens = section.get("tokens") if isinstance(section, dict) else None
    summary = {}
    for name, entry in (tokens.items() if isinstance(tokens, dict) else []):
        policy = entry.get("policy") if isinstance(entry, dict) else None
        policy = policy if isinstance(policy, dict) else {}
        summary[name] = {"token": config.token_state(entry), "order": policy.get("order"),
                         "enabled": policy.get("enabled"),
                         "defaults": [p for p in config.PARTS if p not in policy
                                      or set(policy.get(p) or {}) != set(config.WINDOWS)]
                         + ([] if config.GRACE in policy else [config.GRACE])}
    report = {"file": path, "section": settings.WHERE, "ok": not found, "problems": found, "tokens": summary}
    sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return 0 if not found else 1


def main(args):
    if args in (["example"], ["skeleton"]):
        value = EXAMPLE if args == ["example"] else {"tokens": {}}
        for key in reversed(settings.KEYS):
            value = {key: value}
        sys.stdout.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
        return 0
    if args == ["check"]:
        return check()
    raise Stop("쓰는 법: config {example,skeleton,check}")
