"""history.md — '- <시각> · <무엇>' 한 줄씩 덧붙이기만 한다(있는 줄은 고치지 않는다).

시각은 지역 시각 ISO 꼴, 초까지, offset 포함(예: 2000-01-01T21:00:00+09:00).
"""
import datetime
import os
import re

from libs.errors import Stop

FILE = "history.md"
HEADER = "# 이력\n\n"
SEP = " · "
LINE = re.compile(r"^- (\S+) · (.*)$")


def _file(folder):
    if not os.path.isabs(folder):
        raise Stop("작업 폴더는 절대 경로로 준다: %s" % folder)
    if not os.path.isdir(folder):
        raise Stop("작업 폴더가 없다: %s" % folder)
    return os.path.join(folder, FILE)


def now():
    return datetime.datetime.now().astimezone().replace(microsecond=0).isoformat()


def new(folder):
    file = _file(folder)
    if os.path.exists(file):
        raise Stop("이미 있다: %s" % file)
    with open(file, "w", encoding="utf-8") as f:
        f.write(HEADER)
    return {"file": file}


def add(folder, text):
    file = _file(folder)
    if not os.path.isfile(file):
        raise Stop("%s 가 없다: %s" % (FILE, file))
    if not text.strip():
        raise Stop("이력 글이 비었다")
    if "\n" in text or "\r" in text:
        raise Stop("이력 글은 한 줄이어야 한다(줄바꿈이 들어 있다)")
    line = "- %s%s%s\n" % (now(), SEP, text.strip())
    with open(file, "rb") as f:
        before = f.read()
    with open(file, "a", encoding="utf-8") as f:
        if before and not before.endswith(b"\n"):
            f.write("\n")
        f.write(line)
    return {"file": file, "line": line.rstrip("\n")}


def show(folder):
    file = _file(folder)
    if not os.path.isfile(file):
        raise Stop("%s 가 없다: %s" % (FILE, file))
    lines = []
    with open(file, encoding="utf-8") as f:
        for raw in f:
            m = LINE.match(raw.rstrip("\n"))
            if m:
                lines.append({"at": m.group(1), "text": m.group(2)})
    return {"file": file, "lines": lines}
