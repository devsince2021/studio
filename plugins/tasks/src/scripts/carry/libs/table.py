"""carry.md — 넘길 일을 마크다운 표로 둔다.

    # 넘길 일

    | 번호 | 받는 쪽 | 내용 | 상태 | 근거 |
    |---|---|---|---|---|
    | 1 | web | 로그인 화면 문구 | open |  |

- 칸 안의 '\\' 는 '\\\\', '|' 는 '\\|' 로 적는다(GFM 표에서 그대로 보인다). 읽을 때 되돌린다.
- 줄바꿈이 든 값은 거절한다.
- 파일은 쓸 때마다 표 전체를 다시 쓴다. 번호는 그 작업 안에서 1부터.
"""
import os

from libs.errors import Stop

FILE = "carry.md"
TITLE = "# 넘길 일"
HEAD = "| 번호 | 받는 쪽 | 내용 | 상태 | 근거 |"
RULE = "|---|---|---|---|---|"
STATES = ("open", "taken", "dropped")


def _file(folder):
    if not os.path.isabs(folder):
        raise Stop("작업 폴더는 절대 경로로 준다: %s" % folder)
    if not os.path.isdir(folder):
        raise Stop("작업 폴더가 없다: %s" % folder)
    return os.path.join(folder, FILE)


def escape(value):
    return value.replace("\\", "\\\\").replace("|", "\\|")


def split_row(line):
    """'| a | b\\|c |' → ['a', 'b|c']. 이스케이프를 되돌린다."""
    line = line.strip()
    if not (line.startswith("|") and line.endswith("|")) or len(line) < 2:
        raise Stop("표 줄이 아니다: %s" % line)
    cells, cell, i, body = [], [], 0, line[1:]
    while i < len(body):
        ch = body[i]
        if ch == "\\" and i + 1 < len(body) and body[i + 1] in "\\|":
            cell.append(body[i + 1])
            i += 2
            continue
        if ch == "|":
            cells.append("".join(cell).strip())
            cell = []
        else:
            cell.append(ch)
        i += 1
    if "".join(cell).strip():
        raise Stop("표 줄이 '|' 로 끝나지 않는다: %s" % line)
    return cells


def _one_line(name, value):
    if "\n" in value or "\r" in value:
        raise Stop("%s 에 줄바꿈이 들어 있다" % name)
    return value.strip()


def render(items):
    out = [TITLE, "", HEAD, RULE]
    for item in items:
        cells = [str(item["number"]), item["to"] or "", item["text"], item["state"], item["reason"] or ""]
        out.append("| " + " | ".join(escape(c) for c in cells) + " |")
    return "\n".join(out) + "\n"


def load(folder):
    file = _file(folder)
    if not os.path.isfile(file):
        raise Stop("%s 가 없다: %s" % (FILE, file))
    with open(file, encoding="utf-8") as f:
        lines = [line.rstrip("\n") for line in f]
    try:
        start = lines.index(RULE) + 1
    except ValueError:
        raise Stop("%s 에 표 머리가 없다: %s" % (FILE, file))
    items = []
    for line in lines[start:]:
        if not line.strip():
            continue
        cells = split_row(line)
        if len(cells) != 5 or not cells[0].isdigit() or cells[3] not in STATES:
            raise Stop("%s 의 줄 꼴이 틀렸다: %s" % (FILE, line))
        items.append({"number": int(cells[0]), "to": cells[1] or None, "text": cells[2],
                      "state": cells[3], "reason": cells[4] or None})
    return file, items


def _save(file, items):
    with open(file, "w", encoding="utf-8") as f:
        f.write(render(items))


def new(folder):
    file = _file(folder)
    if os.path.exists(file):
        raise Stop("이미 있다: %s" % file)
    _save(file, [])
    return {"file": file}


def add(folder, text, to):
    text = _one_line("내용", text)
    to = _one_line("받는 쪽", to or "")
    if not text:
        raise Stop("넘길 일 내용이 비었다")
    file, items = load(folder)
    number = max([item["number"] for item in items] or [0]) + 1
    item = {"number": number, "to": to or None, "text": text, "state": "open", "reason": None}
    items.append(item)
    _save(file, items)
    return item


def settle(folder, number, state, reason):
    if state not in ("taken", "dropped"):
        raise Stop("정하는 상태는 taken 또는 dropped 다: %s" % state)
    reason = _one_line("근거", reason)
    if not reason:
        raise Stop("근거가 비었다(taken 이면 받은 작업, dropped 면 이유)")
    file, items = load(folder)
    for item in items:
        if item["number"] == number:
            if item["state"] != "open":
                raise Stop("넘길 일 %d 은 이미 %s 다(open 인 줄만 바꾼다)" % (number, item["state"]))
            item["state"], item["reason"] = state, reason
            _save(file, items)
            return item
    raise Stop("넘길 일 %d 이 없다" % number)


def show(folder):
    file, items = load(folder)
    return {"file": file, "items": items}
