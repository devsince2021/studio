"""secret-view 의 가리기 — 비밀을 담은 글(JSON·.env 꼴)을 키 이름과 꼴만 남기고 값은 모두 `***`로 바꾼다.

값은 하나도 내지 않는다 — 길이·앞 몇 글자도 내지 않는다. 키 이름(token·password 등)과 상관없이 모든 말단 값을 가린다.
- JSON: 같은 모양(객체의 키·배열의 차례)을 두고 말단 값마다 `"***(글)"`·`"***(수)"`·`"***(참거짓)"`·`"***(null)"`.
- JSON 이 아니고 빈 줄·주석이 아닌 줄이 모두 `KEY=VAL`(앞에 `export ` 가능) 꼴이면 줄마다 `KEY=***`(주석 줄은 `# ***` — 주석에도
  값이 있을 수 있다).
- 그것도 아니면 줄 수·바이트 수만.
"""
import json
import re

MASK = "***"
KINDS = ((bool, "참거짓"), (int, "수"), (float, "수"), (str, "글"))
ENV_LINE = re.compile(r"^\s*(export\s+)?([A-Za-z_][A-Za-z0-9_.\-]*)\s*=")


def kind(value):
    if value is None:
        return "null"
    for cls, name in KINDS:
        if isinstance(value, cls):
            return name
    return "?"


def masked(value):
    """같은 모양 — 객체·배열은 두고 말단 값만 `***(꼴)`."""
    if isinstance(value, dict):
        return {key: masked(item) for key, item in value.items()}
    if isinstance(value, list):
        return [masked(item) for item in value]
    return "%s(%s)" % (MASK, kind(value))


def view(data):
    """바이트 → 보일 글(끝 줄바꿈 포함). 값은 어떤 꼴로도 담지 않는다."""
    text = data.decode("utf-8", errors="replace")
    try:
        parsed = json.loads(text)
    except ValueError:
        parsed = None
    else:
        return "JSON — 값은 모두 %s(꼴)\n%s\n" % (MASK, json.dumps(masked(parsed), ensure_ascii=False, indent=2))
    lines = text.splitlines()
    shown, keys = [], 0
    for line in lines:
        stripped = line.strip()
        if not stripped:
            shown.append("")
        elif stripped.startswith("#"):
            shown.append("# %s" % MASK)
        else:
            match = ENV_LINE.match(line)
            if match is None:
                shown = None
                break
            shown.append("%s%s=%s" % (match.group(1) or "", match.group(2), MASK))
            keys += 1
    if shown is not None and keys:
        return "KEY=VAL %d개 — 값은 모두 %s\n%s\n" % (keys, MASK, "\n".join(shown))
    return "JSON 도 KEY=VAL 도 아니다 — 줄 %d, 바이트 %d (내용은 내지 않는다)\n" % (len(lines), len(data))
