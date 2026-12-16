"""흐름 크기(small·normal) — coding-job·guard·inspect 가 같이 쓰는 한 벌(패키지를 모른다).

크기는 커밋으로만 안다: req 커밋 본문의 줄(규칙 sizes.line — open --size small 이 '크기: small' 을 싣는다, 없으면 normal),
그 뒤 곁 단계 size 커밋('<흐름> size: <small|normal> …')의 제목 첫 낱말. mark 가 커밋마다 그때 크기(size 칸)를 채우고,
sized 가 규칙 사본을 그 크기에 맞게 고친다(규칙 sizes 절 — small·upsized). 규칙에 sizes 가 없으면(옛 규칙) 그대로.
"""
import copy
import fnmatch
import os
import re

SIZES = ("small", "normal")
DEFAULT = "normal"
LINE = r"^크기:\s*(?P<size>small|normal)\s*$"


def mark(rules, commits):
    """commits(오래된 것부터, 칸 step·body·rest)에 size 칸을 채운다 — 그 커밋 뒤의 크기."""
    conf = (rules or {}).get("sizes") or {}
    line = re.compile(conf.get("line") or LINE, re.M)
    size = DEFAULT
    for c in commits:
        if c.get("step") == "req":
            m = line.search(c.get("body") or "")
            size = m.group("size") if m else DEFAULT
        elif c.get("step") == "size":
            word = (c.get("rest") or "").split()
            if word and word[0] in SIZES:
                size = word[0]
        c["size"] = size
    return commits


def final(steps):
    """마지막 크기 — steps(커밋 칸 size 가 있는 것, 오래된 것부터). 칸이 없으면(옛 판의 사실) normal."""
    for c in reversed(steps or []):
        if c.get("size") in SIZES:
            return c["size"]
    return DEFAULT


def was_small(steps):
    return any(c.get("size") == "small" for c in steps or [])


def kind(steps):
    """규칙을 고칠 꼴 — "small"(지금 작음), "upsized"(작음을 거쳐 normal 로 올림), None(처음부터 normal)."""
    now = final(steps)
    if now == "small":
        return "small"
    return "upsized" if was_small(steps) else None


def sized(rules, steps):
    """steps 의 크기에 맞게 고친 규칙 사본(바꿀 것이 없으면 그대로). 고친 사본에는 _size(small·upsized)를 단다."""
    return adjust(rules, kind(steps))


def adjust(rules, how):
    conf = (rules or {}).get("sizes") or {}
    change = conf.get(how) if how else None
    if not change:
        return rules
    out = copy.deepcopy(rules)
    drop = set(change.get("drop") or [])
    gates_drop = set(change.get("gates_drop") or [])
    steps = []
    for s in out["steps"]:
        if s["name"] in drop:
            continue
        if s["name"] in (change.get("needs") or {}):
            s["needs"] = list(change["needs"][s["name"]])
        if s["name"] in (change.get("turn") or {}):
            s["turn"] = change["turn"][s["name"]]
        s["gates"] = [g for g in s.get("gates", []) if g not in gates_drop]
        for g in (change.get("gates_add") or {}).get(s["name"], []):
            if g not in s["gates"]:
                s["gates"].append(g)
        steps.append(s)
    out["steps"] = steps
    if "records" in out:
        gone = set(change.get("records_drop") or [])
        out["records"] = [r for r in out["records"] if r not in gone] + [
            r for r in change.get("records_add") or [] if r not in out["records"]]
    out["_size"] = how
    return out


def forbidden(files, globs):
    """files(저장소 꼭대기 기준 경로) 가운데 globs 에 걸리는 것 — '/' 가 없는 글롭은 파일 이름에, 있으면 경로 전체에 맞춘다."""
    out = []
    for path in files:
        name = os.path.basename(path)
        for g in globs:
            if fnmatch.fnmatchcase(path if "/" in g else name, g):
                out.append(path)
                break
    return out
