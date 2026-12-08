"""답 끝 줄 — 마지막 답 끝의 `대기:` 줄에 기한 없는 항목이 있나.

꼴(끝의 빈 줄·코드 울타리 줄은 건넘, 줄머리의 글머리 기호 `- `·`* `와 굵게 `**`는 걷고 본다): 답의 끝에 붙은 머리 줄
`지시: …`·`진행 중: …`·`남은 지시: …`·`대기: …`(차례·빠짐은 보지 않는다). 그 가운데 `대기:`의 값이 `없음`이 아니면 `,`로 나눈 항목마다
확인 시각 `HH:MM`(보여 주는 네 줄 꼴 `(확인 HH:MM)`)이 있어야 한다 — 없는 항목이 기한 없는 대기(턴 끝 훅 libs/turnend 가 막는다).
`대기:` 줄이 없으면 보지 않는다.
"""
import re

FENCE = re.compile(r"^(```|~~~)")
LINE = re.compile(r"^(지시|진행 중|남은 지시|대기)\s*:\s*(.*)$")
NONE = re.compile(r"^없음(?![0-9A-Za-z가-힣])")
CLOCK = re.compile(r"(?<![0-9])([01]?[0-9]|2[0-3]):[0-5][0-9](?![0-9])")


def _clean(line):
    text = line.strip()
    text = re.sub(r"^[-*]\s+", "", text)
    return text.replace("**", "").strip()


def lines_of(message):
    """답 → 끝에 붙은 머리 줄 {머리: 값}(없으면 빈 것)."""
    rows = [_clean(x) for x in (message or "").splitlines()]
    while rows and (not rows[-1] or FENCE.match(rows[-1])):
        rows.pop()
    found = {}
    for text in reversed(rows):
        match = LINE.match(text)
        if not match:
            break
        found.setdefault(match.group(1), match.group(2).strip())
    return found


def says_none(value):
    return bool(NONE.match(value or ""))


def undated(message):
    """답 끝 `대기:` 줄에서 확인 시각 없는 항목들 — 맞으면 []."""
    value = lines_of(message).get("대기")
    if not value or says_none(value):
        return []
    return [x.strip() for x in value.split(",") if x.strip() and not CLOCK.search(x)]
