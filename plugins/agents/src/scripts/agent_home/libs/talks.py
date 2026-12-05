"""이 작업 경로의 대화 기록들 — <홈>/projects/<열쇠>/<세션 id>.jsonl, 새것(고친 시각)부터. 읽기만 한다.

열쇠 = 작업 경로의 실제 경로를 글자마다 영문·숫자는 그대로, 나머지는 '-'(BMP 밖 글자는 '--')로 바꾼 것 — libs/carry.py 의 열쇠와 같은
규칙이다(그 기기에서 실제 경로를 풀어야 해서 같은 꼴의 작은 도우미를 그 기기에서 돌린다). 이름이 세션 id 꼴(UUID)인 것만 센다.
"""
import datetime
import json
import os

from agent_home.libs.home import Place
from libs.errors import Stop

HELPER = r'''import json, os, re, sys
home, folder = sys.argv[1:3]
key = "".join(c if (c.isascii() and c.isalnum()) else ("--" if ord(c) > 0xFFFF else "-") for c in os.path.realpath(folder))
d = os.path.join(home, "projects", key)
rows = []
if os.path.isdir(d):
    for n in os.listdir(d):
        m = re.match(r"^([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\.jsonl$", n)
        p = os.path.join(d, n)
        if m and os.path.isfile(p):
            st = os.stat(p)
            rows.append({"id": m.group(1), "path": p, "size": st.st_size, "modified": st.st_mtime})
rows.sort(key=lambda r: (-r["modified"], r["id"]))
print(json.dumps({"key": key, "talks": rows}))'''


def talks(folder, runner, cwd=None):
    """{"home", "key", "talks": [{"id", "path", "size", "modified"(로컬 ISO 8601)}]} — 새것부터. cwd 를 주면 열쇠는 그 폴더로
    (작업 경로 안이어야 한다 — 하위 폴더에서 띄운 세션의 대화 기록)."""
    place = Place(folder, runner)
    where = place.folder
    if cwd is not None:
        if not cwd.startswith("/"):
            raise Stop("--cwd 는 절대 경로여야 한다: %r" % cwd)
        cwd = os.path.normpath(cwd)
        if cwd != place.folder and not cwd.startswith(place.folder.rstrip("/") + "/"):
            raise Stop("--cwd 는 작업 경로(%s) 안이어야 한다: %s" % (place.folder, cwd))
        where = cwd
    out = runner.ok(["python3", "-c", HELPER, place.home, where])
    try:
        got = json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise Stop("대화 기록 목록을 읽지 못했다: %s" % place.home)
    for row in got["talks"]:
        row["modified"] = datetime.datetime.fromtimestamp(row["modified"]).astimezone().isoformat(timespec="seconds")
    return {"home": place.home, "key": got["key"], "talks": got["talks"]}
