"""requirements.md 의 틀과 꼴 검사.

꼴:
    # <한 줄 제목>

    - 요청: <누가 요청했나>
    - 출발: <어디서 왔나>

    ## 문제 / ## 요구 / ## 범위 / ## 수용 기준   (각 절에 내용 한 줄 이상)

틀의 안내 글(값 전체가 `<…>` 하나인 것)은 빈 것으로 본다.
"""
import os
import re

from libs.errors import Stop

FILE = "requirements.md"
LINES = ("요청", "출발")
SECTIONS = ("문제", "요구", "범위", "수용 기준")

TEMPLATE = """# <한 줄 제목>

- 요청: <누가 요청했나>
- 출발: <어디서 왔나. 받은 넘길 일에서 왔으면 `에이전트 이름/번호 넘길 일 N` 꼴로, 예: `web/3 넘길 일 2`>

## 문제

<무엇이 문제인가>

## 요구

<무엇을 바라나>

## 범위

<어디까지 하나, 무엇은 하지 않나>

## 수용 기준

<무엇을 보면 풀렸다고 보나>
"""

PLACEHOLDER = re.compile(r"^<[^<>]*>$")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*$")


def file_of(folder):
    if not os.path.isabs(folder):
        raise Stop("작업 폴더는 절대 경로로 준다: %s" % folder)
    if not os.path.isdir(folder):
        raise Stop("작업 폴더가 없다: %s" % folder)
    return os.path.join(folder, FILE)


def _blank(value):
    value = value.strip()
    return not value or PLACEHOLDER.match(value) is not None


def problems(text):
    """꼴에 맞지 않는 곳의 목록. 빈 목록이면 꼴이 맞다."""
    lines = text.splitlines()
    found = []
    first = next((line for line in lines if line.strip()), "")
    heading = HEADING.match(first)
    if not heading or len(heading.group(1)) != 1 or _blank(heading.group(2)):
        found.append("제목(맨 위 '# …' 한 줄)이 없거나 비었다")
    for key in LINES:
        pattern = re.compile(r"^\s*[-*]\s*%s\s*:(.*)$" % re.escape(key))
        values = [m.group(1) for m in (pattern.match(line) for line in lines) if m]
        if not values:
            found.append("'- %s:' 줄이 없다" % key)
        elif all(_blank(value) for value in values):
            found.append("'- %s:' 줄이 비었다" % key)
    bodies = {}
    current = None
    for line in lines:
        heading = HEADING.match(line)
        if heading:
            current = heading.group(2) if len(heading.group(1)) == 2 else None
            if current is not None:
                bodies.setdefault(current, [])
            continue
        if current is not None:
            bodies[current].append(line)
    for section in SECTIONS:
        if section not in bodies:
            found.append("절 '## %s'가 없다" % section)
        elif all(_blank(line) for line in bodies[section]):
            found.append("절 '## %s'에 내용이 없다" % section)
    return found


def read(folder):
    file = file_of(folder)
    if not os.path.isfile(file):
        return file, None
    with open(file, encoding="utf-8") as f:
        return file, f.read()


def check(folder):
    file, text = read(folder)
    if text is None:
        return {"file": file, "ok": False, "problems": ["%s 가 없다" % FILE]}
    found = problems(text)
    return {"file": file, "ok": not found, "problems": found}


def new(folder):
    file = file_of(folder)
    if os.path.exists(file):
        raise Stop("이미 있다: %s" % file)
    with open(file, "w", encoding="utf-8") as f:
        f.write(TEMPLATE)
    return {"file": file}
