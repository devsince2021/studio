"""토큰 풀 읽기·고쳐 쓰기 — 스튜디오 세팅 파일의 `agents.agent-auth` 칸(libs/settings.py)의 `tokens`.

정책의 기본 숫자(limit·fallback·recover·reset_grace)는 플러그인 기본값 src/presets/policy.json. 세팅의 토큰 항목에 없거나 일부만 있으면 채운다.
검사(problems)·오류 글에 토큰 값은 싣지 않는다.
"""
import copy
import json
import os
import re
from datetime import datetime

from agent_auth.libs import settings
from libs import paths
from libs.errors import Stop

POLICY_FILE = os.path.join(paths.PRESETS_DIR, "policy.json")
PARTS = ("limit", "fallback", "recover")
GRACE = "reset_grace"  # 리셋 유예(분) — 창마다가 아니라 토큰마다 숫자 하나
WINDOWS = ("five_hour", "seven_day")
ENTRY_KEYS = ("token", "account", "issued", "policy")
NAME = re.compile(r"^[A-Za-z0-9._-]+$")
TOKEN = re.compile(r"^sk-ant-oat[A-Za-z0-9_-]+$")
# 바꾸는 명령(set·add·remove)의 결과 notices — 다른 기기에 물려준 세팅 사본은 저절로 맞지 않는다. 이 패키지는
# 기기를 모르고(남의 칸·패키지를 부르지 않는다) 견주지 않는다 — 맞추는 법만 알린다. 견주기는 agent reach 의 notices.
COPIES = ("세팅 파일을 바꿨다 — 다른 기기에 물려준 세팅 사본(agent reach·start --machine·move 가 둔 것)이 있으면 "
          "이 판과 다르다(저절로 맞지 않는다). 그 기기마다 `agent reach <기기> --hand-settings` 로 맞춘다")


def defaults():
    with open(POLICY_FILE, encoding="utf-8") as f:
        value = json.load(f)
    out = {part: dict(value[part]) for part in PARTS}
    out[GRACE] = value[GRACE]
    return out


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 100


def _minutes(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0


def _date(value):
    try:
        datetime.strptime(value, "%Y-%m-%d")
        return True
    except (TypeError, ValueError):
        return False


def token_state(entry):
    """토큰 값을 내지 않고 상태만: 있음 · 없음 · 꼴 틀림."""
    if not isinstance(entry, dict) or not entry.get("token"):
        return "없음"
    return "있음" if isinstance(entry["token"], str) and TOKEN.match(entry["token"]) else "꼴 틀림"


def _entry_problems(where, entry):
    if not isinstance(entry, dict):
        return ["%s: JSON 객체가 아니다" % where]
    found = []
    missing = [k for k in ENTRY_KEYS if k not in entry]
    unknown = [k for k in entry if k not in ENTRY_KEYS]
    if missing or unknown:
        found.append("%s: 열쇠가 맞지 않다 (빠짐: %s, 모름: %s)"
                     % (where, ", ".join(missing) or "없음", ", ".join(unknown) or "없음"))
    if "token" in entry and token_state(entry) != "있음":
        found.append("%s.token: %s(sk-ant-oat… 한 줄이어야 한다)" % (where, token_state(entry)))
    if "account" in entry and not (isinstance(entry["account"], str) and entry["account"].strip()):
        found.append("%s.account: 비지 않은 글이어야 한다" % where)
    if "issued" in entry and entry["issued"] is not None and not _date(entry["issued"]):
        found.append("%s.issued: null 이거나 YYYY-MM-DD 여야 한다" % where)
    policy = entry.get("policy")
    if "policy" not in entry:
        return found
    if not isinstance(policy, dict):
        return found + ["%s.policy: JSON 객체가 아니다" % where]
    for key, check, words in (("order", lambda v: isinstance(v, int) and not isinstance(v, bool) and v >= 1,
                               "1 이상의 정수"), ("enabled", lambda v: isinstance(v, bool), "true·false")):
        if key not in policy:
            found.append("%s.policy.%s: 없다(꼭 둔다)" % (where, key))
        elif not check(policy[key]):
            found.append("%s.policy.%s: %s 여야 한다" % (where, key, words))
    for key in policy:
        if key not in ("order", "enabled", GRACE) + PARTS:
            found.append("%s.policy: 모르는 칸 %s" % (where, key))
    if GRACE in policy and not _minutes(policy[GRACE]):
        found.append("%s.policy.%s: 0 이상의 숫자(분)여야 한다" % (where, GRACE))
    for part in PARTS:
        caps = policy.get(part)
        if part not in policy:
            continue
        if not isinstance(caps, dict) or any(k not in WINDOWS for k in caps):
            found.append("%s.policy.%s: {five_hour, seven_day} 가운데 칸만 둔다" % (where, part))
            continue
        for window, value in caps.items():
            if not _number(value):
                found.append("%s.policy.%s.%s: 0~100 숫자여야 한다" % (where, part, window))
    return found


def problems(section):
    """이 칸(agents.agent-auth)의 문제 목록. 토큰 값은 싣지 않는다."""
    where = settings.WHERE
    if not isinstance(section, dict):
        return ["%s: JSON 객체가 아니다" % where]
    found = ["%s: 모르는 칸 %s" % (where, k) for k in section if k != "tokens"]
    tokens = section.get("tokens")
    if not isinstance(tokens, dict):
        return found + ["%s.tokens: 없거나 JSON 객체가 아니다" % where]
    for name, entry in tokens.items():
        if not NAME.match(name):
            found.append("%s.tokens: 이름 꼴이 틀렸다(영문·숫자·. _ -): %s" % (where, name))
        found += _entry_problems("%s.tokens.%s" % (where, name), entry)
    orders = [e["policy"]["order"] for e in tokens.values()
              if isinstance(e, dict) and isinstance(e.get("policy"), dict) and "order" in e["policy"]]
    if len(orders) == len(tokens) and sorted(orders) != list(range(1, len(tokens) + 1)):
        found.append("%s.tokens: policy.order 가 1부터 겹치지 않게 이어지지 않는다" % where)
    values = [e.get("token") for e in tokens.values() if isinstance(e, dict) and e.get("token")]
    if len(values) != len(set(values)):
        found.append("%s.tokens: 같은 토큰 값이 둘 이상의 이름에 있다" % where)
    return found


def read():
    """(세팅 파일 경로, 이 칸의 값 그대로). 칸이 맞지 않으면 멈춘다(값은 알리지 않는다)."""
    path, section = settings.load()
    found = problems(section)
    if found:
        raise Stop("세팅 파일 %s 의 %s 칸이 맞지 않다: %s — config check 로 보라"
                   % (path, settings.WHERE, "; ".join(found[:3]) + (" 외 %d" % (len(found) - 3) if len(found) > 3 else "")))
    return path, section


def fill(tokens):
    """정책 빈 칸을 기본값으로 채운 사본."""
    base = defaults()
    out = copy.deepcopy(tokens)
    for entry in out.values():
        policy = entry["policy"]
        for part in PARTS:
            policy[part] = dict(base[part], **(policy.get(part) or {}))
        policy.setdefault(GRACE, base[GRACE])
    return out


def load():
    """기본값을 채운 토큰 풀."""
    return fill(read()[1]["tokens"])


def save(path, section):
    """이 칸만 고쳐 쓴다(나머지 칸은 그대로, 커밋하지 않는다). 쓴 파일 경로를 돌려준다."""
    return settings.save(path, section)


def entry(pool, name):
    if name not in pool:
        raise Stop("풀에 없는 토큰: %s" % name)
    return pool[name]


def ordered(pool):
    """(이름, 항목)을 order 순으로."""
    return sorted(pool.items(), key=lambda item: item[1]["policy"]["order"])
