"""토큰 풀: 보기(값 가림), 재기, 고르기, 판정, 정책 바꾸기·더하기·빼기.

토큰 값은 pick 결과의 token 칸 말고는 어디에도 내지 않는다.
보기·재기·고르기·판정은 기본값을 채운 풀(config.load), 바꾸기·더하기·빼기는 세팅 파일의 칸 그대로(config.read)를 다룬다.
"""
import hashlib
from datetime import datetime

from agent_auth.libs import config, measure as measure_
from libs.errors import Stop

WINDOWS = (("five_hour", "5시간"), ("seven_day", "7일"))
FIRST = "limit"
SECOND = "fallback"
RECOVER = "recover"


# ---- 보기 --------------------------------------------------------------------

def mask(value):
    """값 → 앞 10글자와 지문(sha256 앞 8자리)."""
    return {"head": value[:10], "sha256": hashlib.sha256(value.encode("utf-8")).hexdigest()[:8]}


def masked(entry):
    out = dict(entry)
    out["token"] = mask(entry["token"])
    return out


def show(pool):
    return {name: masked(entry) for name, entry in config.ordered(pool)}


# ---- 재기 --------------------------------------------------------------------

class Meter(object):
    """토큰마다 한 번만 잰다."""

    def __init__(self, pool):
        self.pool = pool
        self.seen = {}

    def __call__(self, name):
        if name not in self.seen:
            self.seen[name] = measure_.measure(name, self.pool[name]["token"])
        return self.seen[name]


def usage(pool, name=None):
    meter = Meter(pool)
    if name:
        config.entry(pool, name)
    names = [name] if name else [n for n, _ in config.ordered(pool)]
    return [dict({"name": n}, **meter(n)) for n in names]


def _blocked(found):
    """rejected·쓸 수 없음·못 잼이면 그 까닭, 아니면 None."""
    if found["state"] != measure_.MEASURED:
        return found["state"]
    if found["status"] == "rejected" or any(found[key]["status"] == "rejected" for key, _ in WINDOWS):
        return "rejected"
    return None


def _within(found, caps, less=None):
    """5시간 ≤ caps.five_hour − less.five_hour 이고 7일 ≤ caps.seven_day − less.seven_day."""
    return all(found[key]["used"] <= caps[key] - (less or {}).get(key, 0) for key, _ in WINDOWS)


def _numbers(found):
    return ", ".join("%s %s%%" % (label, _plain(found[key]["used"])) for key, label in WINDOWS)


def _plain(number):
    return int(number) if float(number).is_integer() else number


# ---- 고르기 ------------------------------------------------------------------

def choose(pool, meter):
    """켜진 토큰을 order 순으로 재서 첫째 문턱 안 첫 토큰, 없으면 잰 것 가운데 둘째 문턱 안 첫 토큰.
    (이름, 까닭) 또는 None."""
    measured = []
    for name, entry in config.ordered(pool):
        if not entry["policy"]["enabled"]:
            continue
        found = meter(name)
        if _blocked(found):
            continue
        if _within(found, entry["policy"][FIRST]):
            return name, "첫째 문턱 안(%s)" % _numbers(found)
        measured.append((name, entry, found))
    for name, entry, found in measured:
        if _within(found, entry["policy"][SECOND]):
            return name, "둘째 문턱 안(%s)" % _numbers(found)
    return None


def pick(pool, name=None):
    """{name, token, reason}. 고를 것이 없으면 멈춘다."""
    if name:
        entry = config.entry(pool, name)
        if not entry["policy"]["enabled"]:
            raise Stop("꺼진 토큰은 내주지 않는다: %s" % name)
        return {"name": name, "token": entry["token"], "reason": "지정(--token, 재지 않음)"}
    chosen = choose(pool, Meter(pool))
    if chosen is None:
        raise Stop("쓸 수 있는 토큰이 없다")
    return {"name": chosen[0], "token": pool[chosen[0]]["token"], "reason": chosen[1]}


# ---- 판정 --------------------------------------------------------------------

def _need_switch(entry, found):
    if not entry["policy"]["enabled"]:
        return "꺼짐"
    blocked = _blocked(found())
    if blocked in (measure_.UNUSABLE, "rejected"):
        return blocked
    if blocked == measure_.UNMEASURED:
        return None
    if not _within(found(), entry["policy"][FIRST]):
        return "첫째 문턱 넘음(%s)" % _numbers(found())
    return None


def _recovered(pool, name, meter):
    """name 보다 차례가 앞선 켜진 토큰 가운데 첫째 문턱 − 여유 안으로 내려온 첫 토큰. (이름, 잰 값) 또는 None."""
    mine = pool[name]["policy"]["order"]
    for other, entry in config.ordered(pool):
        policy = entry["policy"]
        if other == name or policy["order"] >= mine or not policy["enabled"]:
            continue
        found = meter(other)
        if not _blocked(found) and _within(found, policy[FIRST], policy[RECOVER]):
            return other, found
    return None


def _keep_or_recover(pool, name, meter, reason):
    back = _recovered(pool, name, meter)
    if back:
        return {"token": name, "result": "switch", "to": back[0],
                "reason": "앞 차례 회복: %s(%s)" % (back[0], _numbers(back[1]))}
    return {"token": name, "result": "keep", "to": None, "reason": reason}


def check(pool, name):
    """name 을 쓰는 쪽이 계속 써도 되는지: keep · switch(to) · none, 그리고 blocked — 그 토큰이 지금 못 쓰는가, measured — 그 토큰을
    재서 답을 얻었는가(못 잼이면 false — keep 이어도 "판정할 근거가 없어 그대로"다)."""
    entry = config.entry(pool, name)
    meter = Meter(pool)
    judged = _check(pool, name, entry, meter)
    judged["blocked"] = blocked_now(meter(name))
    judged["measured"] = meter(name)["state"] != measure_.UNMEASURED
    return judged


def blocked_now(found):
    """한도에 닿았거나(rejected) 쓸 수 없어(401) 그 토큰으로는 지금 일을 못 하는가. 문턱을 넘었을 뿐·못 잼·꺼짐은 아니다
    (꺼짐은 정책이지 토큰의 사정이 아니다)."""
    return _blocked(found) in (measure_.UNUSABLE, "rejected")


def _check(pool, name, entry, meter):
    why = _need_switch(entry, lambda: meter(name))
    if why is None:
        found = meter(name)
        if found["state"] == measure_.MEASURED:
            reason = "첫째 문턱 안(%s)" % _numbers(found)
        else:
            reason = "못 잼(판정할 근거가 없어 그대로)"
        return _keep_or_recover(pool, name, meter, reason)
    chosen = choose(pool, meter)
    if chosen is None:
        return {"token": name, "result": "none", "to": None, "reason": why + ", 갈 토큰이 없다"}
    if chosen[0] == name:
        return _keep_or_recover(pool, name, meter, why + ", 다시 골라도 자신: " + chosen[1])
    return {"token": name, "result": "switch", "to": chosen[0], "reason": why + ", 고른 것: " + chosen[1]}


# ---- 바꾸기 ------------------------------------------------------------------

def _renumber(pool, first=None, at=None):
    """order 를 1부터 겹치지 않게. first 가 있으면 그 토큰을 at 자리에 둔다."""
    names = [n for n, _ in config.ordered(pool) if n != first]
    if first is not None:
        names.insert(at - 1, first)
    for index, name in enumerate(names):
        pool[name]["policy"]["order"] = index + 1


def _percent(text, flag):
    try:
        value = float(text)
    except ValueError:
        raise Stop("%s 는 숫자여야 한다: %s" % (flag, text))
    if not 0 <= value <= 100:
        raise Stop("%s 는 0~100 사이여야 한다: %s" % (flag, text))
    return _plain(value)


PERCENT_FLAGS = (  # (옵션 속성, 정책 칸, 창, 제목 말)
    ("limit_5h", FIRST, "five_hour", "첫째 문턱 5시간"),
    ("limit_7d", FIRST, "seven_day", "첫째 문턱 7일"),
    ("fallback_5h", SECOND, "five_hour", "둘째 문턱 5시간"),
    ("fallback_7d", SECOND, "seven_day", "둘째 문턱 7일"),
    ("recover_5h", RECOVER, "five_hour", "되돌리기 여유 5시간"),
    ("recover_7d", RECOVER, "seven_day", "되돌리기 여유 7일"),
)


def set_(pool, name, opts):
    """세팅의 풀(기본값을 채우지 않은 그대로)에서 정책을 바꾸고 바뀐 것 한 줄을 돌려준다.
    확인에 걸리면 아무것도 안 바꾸고 멈춘다. 바뀌었는지는 기본값을 채운 값과 견준다."""
    policy = config.entry(pool, name)["policy"]
    now = config.fill({name: pool[name]})[name]["policy"]
    given = [opts.enabled, opts.order] + [getattr(opts, attr) for attr, _, _, _ in PERCENT_FLAGS]
    if all(value is None for value in given):
        raise Stop("바꿀 것을 하나도 주지 않았다")
    changes = []
    updates = []
    for attr, part, key, words in PERCENT_FLAGS:
        text = getattr(opts, attr)
        if text is None:
            continue
        value = _percent(text, "--" + attr.replace("_", "-"))
        updates.append((part, key, value))
        if now[part][key] != value:
            changes.append("%s %s" % (words, value))
    if opts.order is not None and not 1 <= opts.order <= len(pool):
        raise Stop("--order 는 1~%d 사이여야 한다: %d" % (len(pool), opts.order))
    for part, key, value in updates:
        policy.setdefault(part, {})[key] = value
    if opts.enabled is not None:
        enabled = opts.enabled == "true"
        if policy["enabled"] != enabled:
            changes.insert(0, "켬" if enabled else "끔")
        policy["enabled"] = enabled
    if opts.order is not None:
        if policy["order"] != opts.order:
            changes.append("차례 %d" % opts.order)
        _renumber(pool, name, opts.order)
    if not changes:
        raise Stop("바뀌는 것이 없다")
    return "agent-auth: %s %s" % (name, ", ".join(changes))


def _date(text):
    try:
        datetime.strptime(text, "%Y-%m-%d")
    except ValueError:
        raise Stop("--issued 는 YYYY-MM-DD 꼴이어야 한다: %s" % text)
    return text


def add(pool, name, account, issued, value):
    """value 를 풀에 넣는다. 정책은 맨 뒤 차례·켬만 적고, 문턱·여유는 기본값(policy.json)을 따른다."""
    if not config.NAME.match(name):
        raise Stop("이름은 영문·숫자·. _ - 만: %s" % name)
    if name in pool:
        raise Stop("이미 있는 이름: %s" % name)
    if not account:
        raise Stop("--account 가 비었다")
    if issued is not None:
        issued = _date(issued)
    if not config.TOKEN.match(value):
        raise Stop("토큰 값의 꼴이 아니다(sk-ant-oat… 한 줄)")
    for other, entry in pool.items():
        if entry["token"] == value:
            raise Stop("같은 값이 이미 풀에 있다: %s" % other)
    policy = {"order": len(pool) + 1, "enabled": True}
    pool[name] = {"token": value, "account": account, "issued": issued, "policy": policy}
    _renumber(pool)
    return "agent-auth: %s 더함" % name


def remove(pool, name):
    entry = config.entry(pool, name)
    del pool[name]
    _renumber(pool)
    note = ("이 토큰은 만료되지 않았다 — claude.ai 설정의 인증 토큰 목록에서 취소하라"
            "(계정: %s, 발급한 때: %s, 범위가 user:inference 하나뿐인 줄)"
            % (entry["account"], entry["issued"] or "모름"))
    return "agent-auth: %s 뺌" % name, note
