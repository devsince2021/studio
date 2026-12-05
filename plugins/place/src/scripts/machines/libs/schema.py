"""기기 하나의 꼴 확인. 걸리면 Stop."""
import re
import socket

from libs.errors import Stop

KEYS = ["method", "host", "user", "port", "via", "from", "kind", "use", "path", "bin", "init"]
OPTIONAL_KEYS = ["units"]  # 선택 칸 — 없어도 받고, 있으면 꼴을 본다(읽는 코드는 없다)
ROUTE_KEYS = ["key", "host", "port", "allow"]
UNIT_KEYS = ["days", "hours", "count", "only", "firm"]
KINDS = ["mac", "vm"]
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]

NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
DAYS_FORM = re.compile(r"^(%s)-(%s)$" % ("|".join(DAYS), "|".join(DAYS)))
HOURS_FORM = re.compile(r"^(\d\d):(\d\d)-(\d\d):(\d\d)$")
SSH_WORD = re.compile(r"^[A-Za-z0-9._-]+$")


def check_name(name):
    if not NAME.match(name):
        raise Stop("이름 꼴이 틀렸다(소문자·숫자·하이픈): %s" % name)


def _keys(where, value, keys, optional=()):
    if not isinstance(value, dict):
        raise Stop("%s: JSON 객체가 아니다" % where)
    missing = [k for k in keys if k not in value]
    unknown = [k for k in value if k not in keys and k not in optional]
    if missing or unknown:
        raise Stop("%s: 열쇠가 맞지 않다 (빠짐: %s, 모름: %s)"
                   % (where, ", ".join(missing) or "없음", ", ".join(unknown) or "없음"))


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _is_str(value):
    return isinstance(value, str)


def _opt(check):
    return lambda value: value is None or check(value)


def _hours(value):
    found = _is_str(value) and HOURS_FORM.match(value)
    if not found:
        return False
    h1, m1, h2, m2 = (int(x) for x in found.groups())
    return h1 <= 24 and h2 <= 24 and m1 <= 59 and m2 <= 59


def _abs_path(value):
    return _is_str(value) and value.startswith("/")


def _list_of_str(value):
    return isinstance(value, list) and all(_is_str(v) for v in value)


def _bin_dirs(value):
    """PATH 앞에 둘 디렉터리: 절대 경로의 배열(빈 배열 가능). PATH 를 가르는 ':' 는 안 된다."""
    return isinstance(value, list) and all(_abs_path(v) and ":" not in v for v in value)


def ssh_word(value):
    """ssh 대상의 user·host 한 낱말: 영문·숫자·`._-` 이고 `-`로 시작하지 않는다, 또는 IP 주소(IPv6 포함)."""
    if not _is_str(value) or value == "":
        return False
    for family in (socket.AF_INET, socket.AF_INET6):
        try:
            socket.inet_pton(family, value)
            return True
        except (OSError, ValueError):
            pass
    return bool(SSH_WORD.match(value)) and not value.startswith("-")


def _one_line(value):
    """다른 기기에서 명령 앞에 먼저 돌 셸 한 줄: 빈 글자가 아니고 줄바꿈이 없다(내용은 판정하지 않는다)."""
    return _is_str(value) and value != "" and "\n" not in value and "\r" not in value


FIELD_CHECKS = {
    "method": _is_str,
    "host": ssh_word,
    "user": ssh_word,
    "port": _is_int,
    "via": _opt(_is_str),
    "kind": lambda v: v in KINDS,
    "use": _is_str,
    "path": _opt(_abs_path),
    "bin": _bin_dirs,
    "init": _opt(_one_line),
}
ROUTE_CHECKS = {
    "key": _is_str,
    "host": _opt(ssh_word),
    "port": _opt(_is_int),
    "allow": _opt(_is_str),
}
UNIT_CHECKS = {
    "days": lambda v: _is_str(v) and bool(DAYS_FORM.match(v)),
    "hours": _hours,
    "count": _is_int,
    "only": _opt(_list_of_str),
    "firm": lambda v: isinstance(v, bool),
}


def _values(where, value, checks):
    for key, check in checks.items():
        if not check(value[key]):
            raise Stop("%s.%s: 값의 꼴이 틀렸다: %r" % (where, key, value[key]))


def check_machine(machines, name, value):
    """machines(지금 설정)에 name 으로 value 를 더해도 되는지."""
    _keys(name, value, KEYS, OPTIONAL_KEYS)
    _values(name, value, FIELD_CHECKS)
    if value["via"] is not None and value["via"] not in machines:
        raise Stop("%s.via: 없는 기기를 가리킨다: %s" % (name, value["via"]))
    if not isinstance(value["from"], dict):
        raise Stop("%s.from: JSON 객체가 아니다" % name)
    for caller, route in value["from"].items():
        where = "%s.from.%s" % (name, caller)
        if caller not in machines:
            raise Stop("%s: 없는 기기다(자기 자신도 안 된다)" % where)
        _keys(where, route, ROUTE_KEYS)
        _values(where, route, ROUTE_CHECKS)
    if "units" not in value:
        return
    if not isinstance(value["units"], list):
        raise Stop("%s.units: 배열이 아니다" % name)
    for i, unit in enumerate(value["units"]):
        where = "%s.units[%d]" % (name, i)
        _keys(where, unit, UNIT_KEYS)
        _values(where, unit, UNIT_CHECKS)
