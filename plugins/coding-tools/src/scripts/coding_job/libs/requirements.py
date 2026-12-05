"""0번 요구사항의 꼴(C축 자기 것). '# 제목', '- 요청:', '- 출발:', '## 문제', '## 요구'(R1, R2…), '## 범위', '## 수용 기준'
— 다 채워져야 긱을 연다. 값 전체가 '<…>' 인 안내 글은 빈 것으로 본다.
고를 수 있는 절 '## 기다리는 것'(긱이 손댈 수 없고 다른 쪽이 해 줘야 하는 것, 없으면 '없음')은 없어도 되고, 있으면 내용이 있어야 한다."""
import re

LINES = ("요청", "출발")
SECTIONS = ("문제", "요구", "범위", "수용 기준")
OPTIONAL = ("기다리는 것",)
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
PLACEHOLDER = re.compile(r"^<[^<>]*>$")
REF = re.compile(r"\bR([1-9][0-9]*)\b")


def _blank(value):
    value = value.strip()
    return not value or PLACEHOLDER.match(value) is not None


def title(text):
    first = next((l for l in text.splitlines() if l.strip()), "")
    m = HEADING.match(first)
    return m.group(2) if m and len(m.group(1)) == 1 and not _blank(m.group(2)) else None


def problems(text):
    lines = text.splitlines()
    found = []
    if title(text) is None:
        found.append("제목(맨 위 '# …' 한 줄)이 없거나 비었다")
    for key in LINES:
        pattern = re.compile(r"^\s*[-*]\s*%s\s*:(.*)$" % re.escape(key))
        values = [m.group(1) for m in (pattern.match(l) for l in lines) if m]
        if not values:
            found.append("'- %s:' 줄이 없다" % key)
        elif all(_blank(v) for v in values):
            found.append("'- %s:' 줄이 비었다" % key)
    bodies, current = {}, None
    for line in lines:
        m = HEADING.match(line)
        if m:
            current = m.group(2) if len(m.group(1)) == 2 else None
            if current is not None:
                bodies.setdefault(current, [])
            continue
        if current is not None:
            bodies[current].append(line)
    for section in SECTIONS:
        if section not in bodies:
            found.append("절 '## %s'가 없다" % section)
        elif all(_blank(l) for l in bodies[section]):
            found.append("절 '## %s'에 내용이 없다" % section)
    for section in OPTIONAL:
        if section in bodies and all(_blank(l) for l in bodies[section]):
            found.append("절 '## %s'에 내용이 없다(없으면 '없음' 이라 적거나 절을 뺀다)" % section)
    if "요구" in bodies and not any(REF.search(l) for l in bodies["요구"]):
        found.append("절 '## 요구'에 요구 번호(R1, R2…)가 없다")
    return found
