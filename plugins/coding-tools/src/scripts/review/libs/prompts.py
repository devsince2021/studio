"""리뷰어 지시문. 지시문은 이 패키지의 고정 파일(reviewers/<종류>.md)이고, 부르는 쪽은 고쳐 쓰지 않는다 —
값(작업 경로·요구사항·설계·범위·보고 파일)은 지시문 뒤에 '## 값' 절로 덧붙일 뿐이다."""
import os

from libs.errors import Stop

PACKAGE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KINDS = ("plan", "behavior", "docs", "single")
LABELS = (("worktree", "작업 경로"), ("requirements", "요구사항"), ("plan", "설계"),
          ("range", "범위"), ("report", "보고 파일"))


def path_of(kind):
    if kind not in KINDS:
        raise Stop("모르는 리뷰어다: %s (있는 것: %s)" % (kind, ", ".join(KINDS)))
    return os.path.join(PACKAGE_DIR, "reviewers", kind + ".md")


def build(kind, values):
    with open(path_of(kind), encoding="utf-8") as f:
        text = f.read().rstrip("\n")
    lines = ["", "", "## 값", ""]
    for key, label in LABELS:
        if values.get(key):
            lines.append("- %s: %s" % (label, values[key]))
    return text + "\n".join(lines) + "\n"
