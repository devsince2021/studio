"""마크다운 체크 줄 장부 가져오기(import --orders <파일>).

받는 꼴(줄마다):
    - [ ] <글>                                  → open
    - [ ] <글> | 대기: <상대> — <까닭>           → waiting(대기 꼬리의 " — " 가 없으면 까닭은 빈 채)
    - [x] <글>                                  → 건너뜀(끝난 것)
  <글> 앞머리가 `<YYYY-MM-DD>[ <HH:MM>] <누구>: <나머지>` 꼴이면 언제·--from 으로 읽고 나머지를 글로, 못 읽으면 글 그대로.
  그 밖의 줄은 읽지 않는다. 같은 줄(대기 꼬리 뺀 글의 해시)을 이미 가져왔으면 다시 넣지 않는다.
이름은 글의 앞 40자(넘으면 끝에 …), 받은 글 요지는 글 전체.
"""
import hashlib
import re

from duty.libs import duties, store
from duty.libs.errors import Stop

_LINE = re.compile(r"^\s*[-*]\s+\[( |x|X)\]\s+(.*?)\s*$")
_WAIT = re.compile(r"^(.*?)\s*\|\s*대기\s*:\s*(.*)$")
_HEAD = re.compile(r"^(\d{4}-\d{2}-\d{2})(?:[ T](\d{1,2}:\d{2}))?\s+([^:\s][^:]{0,40}?)\s*:\s*(.+)$")
NAME_CHARS = 40


def parse(text):
    """[{"text", "from", "at", "wait": {"who","why"}|None, "hash"}], 건너뛴 끝 줄 수."""
    rows, done = [], 0
    for line in text.splitlines():
        m = _LINE.match(line)
        if not m:
            continue
        if m.group(1) in "xX":
            done += 1
            continue
        body, wait = m.group(2), None
        w = _WAIT.match(body)
        if w:
            body = w.group(1).strip()
            who, sep, why = w.group(2).partition(" — ")
            wait = {"who": who.strip(), "why": why.strip() if sep else ""}
        if not body:
            continue
        digest = hashlib.sha1(body.encode("utf-8")).hexdigest()
        sender, at = None, None
        h = _HEAD.match(body)
        if h:
            at = h.group(1) + ("T%s:00" % h.group(2).zfill(5) if h.group(2) else "")
            sender, body = h.group(3).strip(), h.group(4).strip()
        rows.append({"text": body, "from": sender, "at": at, "wait": wait, "hash": digest})
    return rows, done


def name_of(text):
    return text if len(text) <= NAME_CHARS else text[:NAME_CHARS].rstrip() + "…"


def bring(data, path):
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError as error:
        raise Stop("장부를 읽지 못했다: %s (%s)" % (path, error.strerror))
    rows, skipped_done = parse(text)
    seen = set(d.get("source") for d in data.get("duties") or [] if d.get("source"))
    added, skipped_seen = [], 0
    for row in rows:
        if row["hash"] in seen:
            skipped_seen += 1
            continue
        seen.add(row["hash"])
        wait = None
        if row["wait"]:
            wait = dict(row["wait"], at=row["at"] or store.now())
        duty = duties.new_duty(data, name_of(row["text"]), row["from"], row["text"], row["at"],
                               "waiting" if wait else "open", wait, row["hash"])
        added.append(duty)
    return {"added": added, "skipped_done": skipped_done, "skipped_seen": skipped_seen}
