"""설계(plan.md 등 기록 파일)의 절 읽기와 범위 밖 절 — guard(관문 plan-outside)·coding-job(리드 알림)·inspect(경고)가 같이
쓰는 한 벌(패키지를 모른다). 절의 이름·'없음' 꼴은 규칙 파일의 plan_outside 가 정본이고, 판정·글은 부르는 쪽이 한다."""
import os
import re

PLAN = "plan.md"


def section(path, name):
    """(파일 있나, '## <name>' 아래 줄 목록 또는 None). 제목은 '#'·'##' 만 절을 가른다."""
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return False, None
    return True, section_of(text, name)


def section_of(text, name):
    """글에서 '## <name>' 아래 줄 목록 또는 None(다른 기기에서 읽어 온 글에도 같은 판정)."""
    lines = text.splitlines()
    out, inside = None, False
    for line in lines:
        m = re.match(r"^(#{1,6})\s+(.*?)\s*$", line)
        if m and len(m.group(1)) <= 2:
            inside = len(m.group(1)) == 2 and m.group(2) == name
            if inside and out is None:
                out = []
            continue
        if inside:
            out.append(line)
    return out


def outside(worktree, folder, rules):
    """plan.md 의 범위 밖 절(rules plan_outside.section) — (plan.md 가 있나, 절 줄 목록 또는 None)."""
    return section(os.path.join(worktree, folder, PLAN), rules["plan_outside"]["section"])


def items(lines):
    """절 줄 가운데 목록 줄('- …')을 다듬어서."""
    return [l.strip() for l in lines or [] if l.strip().startswith("- ")]
