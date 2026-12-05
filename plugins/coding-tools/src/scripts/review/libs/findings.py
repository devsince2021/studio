"""지적과 처리의 꼴(이 패키지가 정본). 마크다운 파일의 '## <절>' 아래 줄을 읽는다.

지적 한 줄:  - <번호> · <무게> · <내용>      번호 P1·B2·D3·C1 꼴, 무게 꼭(꼭 고칠 것)|좋음(고치면 좋은 것)
처리 한 줄:  - <번호> · <처리> · <근거>      처리 고침(근거: 커밋 해시나 고친 자리)|안 고침(근거: 이유)
없음:        - 없음

절 안의 다른 '- ' 줄(꼴이 틀린 목록 줄)은 꼴 오류로 알린다. 빈 줄·그 밖의 글은 건너뛴다.
"""
import os
import re

from libs.errors import Stop

FINDING = re.compile(r"^-\s*(?P<id>[A-Z][A-Z0-9]*-?[0-9]+)\s*·\s*(?P<weight>꼭|좋음)\s*·\s*(?P<text>\S.*)$")
HANDLING = re.compile(r"^-\s*(?P<id>[A-Z][A-Z0-9]*-?[0-9]+)\s*·\s*(?P<how>고침|안 고침)\s*·\s*(?P<why>\S.*)$")
NONE = re.compile(r"^-\s*없음\s*$")
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*$")


def split_ref(ref):
    """'<파일>#<절>' → (파일, 절). 절이 없으면 멈춘다."""
    file, sep, section = ref.rpartition("#")
    if not sep or not file or not section:
        raise Stop("'<파일>#<절>' 꼴로 준다: %s" % ref)
    return file, section


def section_lines(path, section):
    """(있나, 절 줄 목록). 파일이 없으면 (False, None), 절이 없으면 (True, None)."""
    if not os.path.isfile(path):
        return False, None
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    out, inside, fence = None, False, False
    for line in lines:
        if line.strip().startswith("```"):
            fence = not fence
        heading = None if fence else HEADING.match(line)
        if heading and len(heading.group(1)) <= 2:
            inside = len(heading.group(1)) == 2 and heading.group(2) == section
            if inside and out is None:
                out = []
            continue
        if inside and not fence:
            out.append(line)
    return True, out


def read(path, section, pattern, kind):
    """(항목 목록, 꼴 문제 목록). 항목은 정규식 그룹 dict + 'line'."""
    exists, lines = section_lines(path, section)
    if not exists:
        return [], ["%s 가 없다" % path]
    if lines is None:
        return [], ["%s 에 '## %s' 절이 없다" % (path, section)]
    items, problems, none = [], [], False
    for line in lines:
        text = line.strip()
        if not text.startswith("- "):
            continue
        if NONE.match(text):
            none = True
            continue
        m = pattern.match(text)
        if m:
            item = m.groupdict()
            item["line"] = text
            items.append(item)
        else:
            problems.append("%s '## %s' 의 %s 줄 꼴이 틀렸다: %s" % (path, section, kind, text))
    if not items and not none:
        problems.append("%s '## %s' 가 비었다(없으면 '- 없음')" % (path, section))
    return items, problems


def check(root, finding_refs, handling_ref):
    """지적마다 처리가 있는지. root 는 파일 경로의 기준(상대 경로일 때)."""
    def where(ref):
        file, section = split_ref(ref)
        return (file if os.path.isabs(file) else os.path.join(root, file)), section

    findings, problems, seen = [], [], {}
    for ref in finding_refs:
        path, section = where(ref)
        items, found = read(path, section, FINDING, "지적")
        problems += found
        for item in items:
            if item["id"] in seen:
                problems.append("지적 번호가 겹친다: %s (%s, %s)" % (item["id"], seen[item["id"]], ref))
            seen[item["id"]] = ref
            findings.append({"id": item["id"], "weight": item["weight"], "text": item["text"], "from": ref})
    handled = []
    if handling_ref:
        path, section = where(handling_ref)
        if findings or os.path.isfile(path):
            items, found = read(path, section, HANDLING, "처리")
            problems += [p for p in found if findings or "비었다" not in p]
            for item in items:
                handled.append({"id": item["id"], "how": item["how"], "why": item["why"]})
    ids = set(h["id"] for h in handled)
    unhandled = [f["id"] for f in findings if f["id"] not in ids]
    stray = sorted(ids - set(seen))
    for one in stray:
        problems.append("지적에 없는 번호의 처리가 있다: %s" % one)
    return {"ok": not unhandled and not problems, "findings": findings, "handled": handled,
            "unhandled": unhandled, "problems": problems}
