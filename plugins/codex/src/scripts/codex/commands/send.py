"""send — 등록된 하위의 Orca 탭에 글을 넣고 엔터(orca terminal send 의 글+엔터 한 번).

send <이름> "<글>" [--from <이름>]
→ {"sent", "tab", "text", "orca": orca 결과(받음·제출 관찰)}

- 글 앞에 "[보내는 쪽 → 받는 쪽] "을 붙인다. 보내는 쪽은 --from, 없으면 STUDIO_AGENT, 없으면 등록의 부모.
- 탭이 없으면 멈춘다(resume 으로 다시 띄운다). 탭에서 도는 것이 Codex 가 아니면(셸 등) 멈춘다 — 셸에 글을 넣으면 명령으로 돈다.
"""
import os

from codex.libs import children, orca, settings
from codex.libs.errors import Stop


def run(opts):
    child = children.name(opts.name)
    if not opts.text or not opts.text.strip():
        raise Stop("보낼 글이 비었다")
    record = children.get(settings.children(settings.find()), child)
    tab = record.get("tab")
    row = orca.find(orca.terminals(), tab) if tab else None
    if row is None:
        raise Stop("%s 의 탭이 Orca 에 없다(%s) — codex resume %s 로 다시 띄운다" % (child, tab, child))
    if row.get("agentIdentity") != "codex":
        raise Stop("%s 의 탭에서 Codex 가 돌지 않는다(%s) — codex resume %s 로 다시 띄운다"
                   % (child, row.get("agentIdentity") or "셸", child))
    sender = opts.sender or os.environ.get("STUDIO_AGENT") or record.get("parent") or "부모"
    text = "[%s → %s] %s" % (sender, child, opts.text)
    result = orca.send(tab, text)
    return {"sent": child, "tab": tab, "text": text, "orca": result}
