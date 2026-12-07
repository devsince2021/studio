"""하위 등록 — 이름·세션 id 꼴, 부모 이름 정하기, 등록 하나 찾기.

부모 = 부른 쪽 에이전트 이름: --parent 를 주면 그것, 아니면 세션 환경의 축 사이 약속 STUDIO_AGENT(agents 가 띄운 세션에 넣는 이름),
둘 다 없으면 멈추고 --parent 를 달라고 한다(.agents/decisions.md "부모를 아는 법").
"""
import re

from codex.libs.errors import Stop

NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
SESSION = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]*$")


def name(value):
    if not value or not NAME.match(value):
        raise Stop("이름은 영문·숫자로 시작하고 영문·숫자·. _ - 만: %r" % value)
    return value


def session(value):
    if not value or not SESSION.match(value):
        raise Stop("세션 id 는 영문·숫자·하이픈만(Codex /status 의 Session): %r" % value)
    return value


def parent(given, environ):
    if given:
        return name(given)
    mine = environ.get("STUDIO_AGENT")
    if mine:
        return mine
    raise Stop("부모를 모른다 — 세션 환경에 STUDIO_AGENT 가 없다. --parent <부르는 쪽 이름>을 준다")


def get(table, child):
    record = table.get(child)
    if not isinstance(record, dict):
        known = ", ".join(sorted(table)) or "없음"
        raise Stop("등록된 하위가 아니다: %s (등록된 것: %s) — 먼저 accept" % (child, known))
    return record
