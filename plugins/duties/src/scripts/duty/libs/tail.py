"""답 끝 줄 — 마지막 답 끝의 `대기:` 줄에 기한 없는 항목이 있나.

꼴(끝의 빈 줄·코드 울타리 줄은 건넘, 줄머리의 글머리 기호 `- `·`* `와 굵게 `**`는 걷고 본다): 답의 끝에 붙은 머리 줄
`지시: …`·`진행 중: …`·`남은 지시: …`·`대기: …`(차례·빠짐은 보지 않는다). 그 가운데 `대기:`의 값이 `없음`이 아니면 `,`로 나눈 항목마다
확인 시각 `HH:MM`(보여 주는 네 줄 꼴 `(확인 HH:MM)`)이 있어야 한다 — 없는 항목이 기한 없는 대기(턴 끝 훅 libs/turnend 가 막는다).
`대기:` 줄이 없으면 보지 않는다.

다음 일 문장(next_work): 답 끝 머리 줄과 그 앞의 빈 줄·코드 울타리를 걷은 뒤 마지막 NEXT_LINES 줄(빈 줄 빼고)에서, 코드 울타리 안·
인용(`>`)·물음(`?`로 끝남)이 아닌 줄 가운데 스스로 정한 다음 일의 꼴을 찾는다:
- `…겠다`·`…겠습니다`(뒤가 문장 끝 — `좋겠다`·`알겠다`·`있겠다`·`없겠다`·`되겠다`는 바람·짐작이라 뺀다),
- `… 예정`·`… 예정이다`·`… 예정입니다`(줄 끝),
- `다음은`·`다음으로`·`이어서`로 시작해 `ㄴ다`·`는다`·`ㅂ니다`로 끝나는 줄(`이어서 시험을 돌린다` — `다음은 확인 차례다`는 아님).
줄에 끝나지 않은 duty 번호(`#<번호>`)가 있으면 이미 올라간 일이라 보지 않는다(넘긴 번호들 — known).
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


NEXT_LINES = 5  # 다음 일 문장을 찾는 답 끝 줄 수(머리 줄 앞, 빈 줄 빼고)
WILL = re.compile(r"(?<!좋)(?<!알)(?<!있)(?<!없)(?<!되)겠(다|습니다)(?=[.!…\s)]|$)")
PLANNED = re.compile(r"\S\s예정(이다|입니다)?[.!]?$")
LEAD = re.compile(r"^(다음은|다음으로|이어서)\s")
DUTY_NO = re.compile(r"#([0-9]+)")


def _final(char, jong):
    """한글 음절의 받침 번호가 jong 인가(ㄴ=4, ㅂ=17)."""
    code = ord(char) - 0xAC00
    return 0 <= code < 11172 and code % 28 == jong


def _states_next(text):
    if WILL.search(text) or PLANNED.search(text):
        return True
    if not LEAD.match(text):
        return False
    end = text.rstrip(".! ")
    if end.endswith("니다") and len(end) > 2:
        return _final(end[-3], 17)
    return end.endswith("다") and len(end) > 1 and _final(end[-2], 4)


def next_work(message, known=()):
    """답 끝에 적은 다음 일 문장(머리 줄 앞 NEXT_LINES 줄 안) — 첫 것 하나 또는 None. known: 끝나지 않은 duty 번호들."""
    rows = (message or "").splitlines()
    while rows and (not _clean(rows[-1]) or FENCE.match(_clean(rows[-1])) or LINE.match(_clean(rows[-1]))):
        rows.pop()
    fenced, kept = False, []
    for raw in rows:
        text = _clean(raw)
        if FENCE.match(text):
            fenced = not fenced
            continue
        if text and not fenced and not text.startswith(">"):
            kept.append(text)
    for text in kept[-NEXT_LINES:]:
        if text.endswith("?") or any(int(n) in known for n in DUTY_NO.findall(text)):
            continue
        if _states_next(text):
            return text
    return None
