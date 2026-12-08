"""읽기 명령 — list·show·due. 아무것도 쓰지 않는다(STUDIO_DUTIES=0 이어도 돈다).

list [--all]           → {"key", "duties": [끝 빼고 — --all 이면 끝도]}
show [--home <홈>]     → {"home", "key", "store": 이 세션의 저장 전체}
show --every [--home]  → {"home", "agents": {이름: 저장}, "sessions": {세션 id: 저장}} (대시보드용 — 세션 밖에서도)
due --agent <이름> [--home] → {"agent", "home", "waits": [{id, name, who, why, check_by, late_seconds, counterpart}], "open", "idle_ok"}
                       (바깥 살핌용 — 세션 밖에서도, 저장이 없으면 빈 꼴. libs/duties.due)
"""
import json
import os
import sys

from duty.libs import duties, store
from duty.libs.errors import Stop


def _out(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False, indent=1) + "\n")
    return 0


def run(opts):
    home = store.home(getattr(opts, "home", None))
    if opts.command == "due":
        if not store.valid_name(opts.agent):
            raise Stop("--agent 이름 꼴이 틀렸다: %r" % opts.agent)
        out = {"agent": opts.agent, "home": home}
        out.update(duties.due(store.load(home, ("agents", opts.agent)) or store.fresh(), own=(opts.agent,)))
        return _out(out)
    if opts.command == "show" and opts.every:
        out = {"home": home}
        out.update(store.every(home))
        return _out(out)
    key = store.key_of(None, os.environ)
    if key is None:
        raise Stop("이 세션을 가를 길이 없다(STUDIO_AGENT·CLAUDE_CODE_SESSION_ID 없음) — 세션 밖이면 show --every")
    data = store.load(home, key) or store.fresh()
    if opts.command == "list":
        rows = (data.get("duties") or []) if opts.all else duties.opened(data)
        return _out({"key": store.label(key), "duties": rows})
    return _out({"home": home, "key": store.label(key), "store": data})
