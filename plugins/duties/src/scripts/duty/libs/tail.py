"""답 끝 줄 — 마지막 답의 끝이 열린 duty 장부와 맞는 줄인가.

꼴(끝의 빈 줄·코드 울타리 줄은 건넘, 줄머리의 글머리 기호 `- `·`* `와 굵게 `**`는 걷고 본다):
    지시: …
    진행 중: …        ← 있어도 없어도 된다(보여 주는 네 줄과 같은 차례)
    남은 지시: …
    대기: …
맞춤(열린 duty = 열림·진행·대기, 대기 duty = 대기):
- 위 꼴이 답의 끝에 없다 → lines
- 열린 duty 가 있는데 `남은 지시: 없음` → remaining
- 열린 duty 가 없는데 `남은 지시:`가 `없음`이 아니다(장부에 없는 지시) → unrecorded
- 대기 duty 가 있는데 `대기: 없음` → wait (대기 duty 가 없을 때 `대기:`는 아무 값이나 — duty 가 아닌 기다림도 적는다)
"""
import re

FENCE = re.compile(r"^(```|~~~)")
LINE = re.compile(r"^(지시|진행 중|남은 지시|대기)\s*:\s*(.*)$")
NONE = re.compile(r"^없음(?![0-9A-Za-z가-힣])")


def _clean(line):
    text = line.strip()
    text = re.sub(r"^[-*]\s+", "", text)
    return text.replace("**", "").strip()


def lines_of(message):
    """답 → {머리: 값} 또는 None(꼴이 끝에 없음)."""
    rows = [_clean(x) for x in (message or "").splitlines()]
    while rows and (not rows[-1] or FENCE.match(rows[-1])):
        rows.pop()
    found = []
    for text in reversed(rows):
        match = LINE.match(text)
        if not match:
            break
        found.insert(0, (match.group(1), match.group(2).strip()))
        if match.group(1) == "지시":
            break
    heads = [h for h, _ in found]
    if heads not in (["지시", "남은 지시", "대기"], ["지시", "진행 중", "남은 지시", "대기"]):
        return None
    return dict(found)


def says_none(value):
    return bool(NONE.match(value or ""))


def problems(message, duties):
    """[(열쇠 낱말, 글)…] — 맞으면 []."""
    got = lines_of(message)
    left = [d for d in duties if d.get("state") in ("open", "active", "waiting")]
    waiting = [d for d in left if d.get("state") == "waiting"]
    if got is None:
        return [("lines", "답 끝에 `지시:`·`남은 지시:`·`대기:` 세 줄이 없다(사이 `진행 중:`은 있어도 된다)")]
    out = []
    if left and says_none(got["남은 지시"]):
        out.append(("remaining", "열린 duty 가 있는데 `남은 지시: 없음`"))
    if not left and not says_none(got["남은 지시"]):
        out.append(("unrecorded", "열린 duty 가 없는데 `남은 지시:`가 `없음`이 아니다 — 지시면 duty add, 아니면 `남은 지시: 없음`"))
    if waiting and says_none(got["대기"]):
        out.append(("wait", "대기 duty 가 있는데 `대기: 없음`"))
    return out
