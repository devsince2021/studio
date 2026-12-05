"""쓰기 명령 — add·start·wait·done·note·none·import. 이 세션의 저장(libs/store — 에이전트 이름 또는 세션 id)을 읽고 고쳐 쓴다.
결과는 표준 출력 JSON 하나: {"key", "duty": {…}} (none 은 {"key", "none": <까닭>}, import 는 {"key", "added": [...], "skipped_done",
"skipped_seen"})."""
import json
import os
import sys

from duty.libs import duties, orders, store
from duty.libs.errors import Stop


def _open():
    key = store.key_of(None, os.environ)
    if key is None:
        raise Stop("이 세션을 가를 길이 없다 — 세션 환경에 STUDIO_AGENT 도 CLAUDE_CODE_SESSION_ID 도 없다(Claude Code 세션 안에서 부른다)")
    home = store.home()
    return home, key, store.load(home, key) or store.fresh()


def _out(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False, indent=1) + "\n")
    return 0


def run(opts):
    home, key, data = _open()
    out = {"key": store.label(key)}
    if opts.command == "add":
        out["duty"] = duties.add(data, opts.name, getattr(opts, "from"), opts.text)
    elif opts.command == "start":
        out["duty"] = duties.start(data, opts.n)
    elif opts.command == "wait":
        out["duty"] = duties.wait(data, opts.n, opts.who, opts.why)
    elif opts.command == "done":
        out["duty"] = duties.done(data, opts.n, opts.evidence)
    elif opts.command == "note":
        out["duty"] = duties.note(data, opts.n, opts.text)
    elif opts.command == "none":
        duties.none(data, opts.why)
        out["none"] = opts.why.strip()
    elif opts.command == "import":
        out.update(orders.bring(data, opts.orders))
    store.save(home, key, data)
    return _out(out)
