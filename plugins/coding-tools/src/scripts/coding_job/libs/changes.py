"""판이 바뀐 것을 리드에게 한 번 알리기 — 바뀐 것 목록(패키지 폴더의 changes.json)과 리드마다 '마지막에 본 판'.

리드 세션은 처음 읽은 SKILL 본문으로 계속 일해, 판이 올라 새 명령·바뀐 동작이 생겨도 모른다. 그래서 리드 명령의 결과
notices 에, 그 리드가 마지막에 본 coding-tools 판과 지금 판(부른 main.py 옆 — 곧 모음 폴더 — 이 플러그인의
.claude-plugin/plugin.json version, 명령마다 새로 읽는다)이 다르면 그 사이 판들의 줄을 한 번 싣고, 실은 뒤 지금 판을 적는다.

본 판 자리(커밋 안 함): <리드 작업 경로>/<그 리드의 기록 뿌리의 .local>/_seen/<리드>.json — {"version": …, "at": …}.
  흐름 기록(.local/<리드>/<흐름>/)·검증 기록(.local/_verify/)과 부딪히지 않는다(리드 이름은 '_' 로 시작하지 못한다).
기록이 없으면 이 기능이 생기기 전 판에서 온 리드로 보고 목록 전부를 한 번 알린다(새로 만든 리드도 한 번 받지만 해가 없다).
"""
import json
import os
import re
import tempfile
import time
from libs import plugin

PACKAGE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHANGES = os.path.join(PACKAGE_DIR, "changes.json")
PLUGIN_JSON = plugin.PLUGIN_JSON
SEEN = "_seen"  # 그 리드의 기록 뿌리의 .local 아래(libs/records.py)
LIMIT = 6  # 한 번에 싣는 판 수(새 판부터) — 판마다 첫 줄 앞부분 한 줄, 전체는 목록 파일에
WIDTH = 60  # 판 한 줄에 싣는 첫 줄 앞부분의 글자 수 한도
VERSION = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$")
SKILL = "SKILL(coding-tools:coding-job)을 다시 읽어라"


def key(version):
    """판 글을 견줄 수 있는 튜플로. 판 꼴이 아니면 None."""
    if not isinstance(version, str) or not VERSION.match(version):
        return None
    return tuple(int(x) for x in version.split("."))


def current():
    """지금 coding-tools 판(자기 plugin.json 의 version). 못 읽거나 꼴이 아니면 None."""
    version = plugin.version(PLUGIN_JSON)
    return version if key(version) else None


def load():
    """바뀐 것 목록 {판: [줄, …]}. 못 읽으면 {}."""
    try:
        with open(CHANGES, encoding="utf-8") as f:
            table = json.load(f).get("changes") or {}
    except (OSError, ValueError, AttributeError):
        return {}
    return dict((v, [l for l in lines if isinstance(l, str) and l.strip()])
                for v, lines in table.items() if key(v) and isinstance(lines, list))


def summary(line):
    """판 한 줄의 앞부분 — 첫 줄의 ' — ' 앞, WIDTH 글자 안쪽(넘으면 잘라 '…')."""
    head = line.split(" — ", 1)[0].strip()
    return head if len(head) <= WIDTH else head[:WIDTH - 1].rstrip() + "…"


def notice_text(old, new, table):
    """알릴 글 한 덩이(없으면 None). old 는 마지막에 본 판(없으면 None — 목록 전부), new 는 지금 판.
    내려갔으면 다시 읽으라는 말만. 판은 old 보다 크고 new 이하인 것, 새 판부터 LIMIT 개까지 — 판마다 한 줄
    '- <판>: <첫 줄의 앞부분>[ 외 N]'(N: 그 판의 나머지 줄 수), 끝에 '전체: <목록 파일>'."""
    if old is not None and key(old) is None:
        old = None
    if old == new:
        return None
    if old is not None and key(old) > key(new):
        return "coding-tools 판 %s → %s(내려감): %s" % (old, new, SKILL)
    versions = [v for v in sorted(table, key=key, reverse=True)
                if table[v] and key(v) <= key(new) and (old is None or key(v) > key(old))]
    head = "coding-tools 판 %s → %s: %s" % (old if old is not None else "(본 기록 없음)", new, SKILL)
    if not versions:
        return head
    lines = ["- %s: %s%s" % (v, summary(table[v][0]), " 외 %d" % (len(table[v]) - 1) if len(table[v]) > 1 else "")
             for v in versions[:LIMIT]]
    if len(versions) > LIMIT:
        lines.append("(나머지 %d판 — 더 옛 판)" % (len(versions) - LIMIT))
    return head + " — 바뀐 것:\n" + "\n".join(lines) + "\n전체: %s" % CHANGES


def seen_path(lead_worktree, lead, local_root):
    """local_root: 그 리드의 기록 뿌리를 따른 규칙의 local_root(저장소 꼭대기 기준)."""
    return os.path.join(lead_worktree, local_root, SEEN, lead + ".json")


def read_seen(path):
    """마지막에 본 판. 기록이 없거나 못 읽거나 꼴이 아니면 None(기록 없음으로 본다)."""
    try:
        with open(path, encoding="utf-8") as f:
            version = json.load(f).get("version")
    except (OSError, ValueError, AttributeError):
        return None
    return version if key(version) else None


def write_seen(path, version):
    """본 판을 적는다(임시 파일 뒤 바꿔 넣기). 못 쓰면 False — 부르는 쪽은 멈추지 않는다(다음에도 알림이 나간다)."""
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".seen.", dir=os.path.dirname(path))
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps({"version": version, "at": time.strftime("%Y-%m-%dT%H:%M:%S%z")},
                               ensure_ascii=False) + "\n")
        os.replace(tmp, path)
        return True
    except OSError:
        return False
