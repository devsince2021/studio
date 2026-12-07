"""영역 울타리 — 세팅 파일 agents.agent.areas.<에이전트 이름> = {"paths": …, "tools": ["Read","Edit"], "root_guides": true,
"deny": {"Read": […], "Edit": […]}}. 에이전트가 맡는 자리(영역) 밖을 그 에이전트 홈 settings.json 의 permissions.deny 와
claudeMdExcludes 로 막는다(agent-home fence — 트리를 읽어 칸을 만들고, 우리 칸만 갈고 사람 칸은 둔다).

paths 는 두 꼴: 목록(작업 경로 기준 자리 — tools 의 도구 모두에, tools 는 없으면 Read·Edit 둘)이나 도구별 객체
{"Read": [넓은 자리…], "Edit": [좁은 자리…]}(적은 도구에만 — tools 를 함께 쓰지 않는다, 둘 다 적으면 Edit 자리는 Read 자리 안 —
Read 막기가 같은 자리의 쓰기도 막는다). deny 는 영역과 따로 더 막을 자리 — 도구마다 목록(작업 경로 기준 상대 경로·glob,
`/`로 시작하면 절대 경로, `~/`로 시작하면 사용자 홈 기준). paths 와 deny 가운데 하나는 있어야 한다. root_guides 는 없으면 true
(작업 경로 꼭대기와 영역의 조상 폴더의 지침 파일 — CLAUDE.md·AGENTS.md·.claude/ — 을 읽힌다, false 면 빼고 읽히고 읽기도 막는다).
모르는 칸은 꼴 틀림.

언제 맞추나: start(띄우기 직전 — restart 도 start 를 지난다)·adopt·fill. 세팅에서 그 에이전트를 빼면 다음 그때 우리 칸을 걷는다.
꼴이 틀리면 무엇을 만들기 전에 멈춘다. 쓰는 프로젝트의 사정(어느 에이전트가 어느 자리를 맡나)이라 세팅 파일로 받는다(경계 8).
"""
from agent.libs import carry, settings
from libs.errors import Stop

KEY = "areas"
WHERE = "%s.%s" % (settings.WHERE, KEY)
TOOLS = ("Read", "Edit")
FIELDS = ("paths", "tools", "root_guides", "deny")


def _under(path, top):
    return path == top or path.startswith(top + "/")


def deny_problem(path):
    """더 막을 자리 하나의 꼴 문제(글) 또는 None."""
    if not isinstance(path, str) or not path.strip() or any(c in path for c in "\n\r\0()"):
        return "빈 것·여러 줄·괄호·글 아닌 것은 받지 않는다"
    if ".." in path.split("/"):
        return ".. 은 받지 않는다"
    if path.startswith("~") and not path.startswith("~/"):
        return "사용자 홈 기준 자리는 ~/ 로 시작한다"
    if not path.startswith(("/", "~/")) and not carry.clean(path):
        return "작업 경로 자신은 받지 않는다"
    return None


def _tool_lists(name, entry, field, check):
    """도구별 객체 칸(paths 의 객체 꼴·deny)의 꼴 문제(글 목록)."""
    value = entry[field]
    if not isinstance(value, dict) or not value:
        return ["%s %r: %s 는 {도구: [자리…]} 객체여야 한다(도구는 %s)" % (KEY, name, field, "·".join(TOOLS))]
    found = []
    for tool in sorted(value):
        paths = value[tool]
        if tool not in TOOLS:
            found.append("%s %r 의 %s: 도구 %r 는 %s 가운데 하나여야 한다" % (KEY, name, field, tool, "·".join(TOOLS)))
        elif not isinstance(paths, list) or not paths:
            found.append("%s %r 의 %s.%s: 자리 하나 이상의 목록이어야 한다" % (KEY, name, field, tool))
        else:
            found += ["%s %r 의 %s.%s %r: %s" % (KEY, name, field, tool, p, check(p)) for p in paths if check(p)]
    return found


def entry_problems(name, entry):
    """한 에이전트 칸의 꼴 문제(글 목록)."""
    if not isinstance(entry, dict):
        return ["%s %r: {paths, tools, root_guides, deny} JSON 객체여야 한다" % (KEY, name)]
    found = ["%s %r: 모르는 칸 %r" % (KEY, name, k) for k in sorted(entry) if k not in FIELDS]
    paths = entry.get("paths")
    if "paths" not in entry and "deny" not in entry:
        found.append("%s %r: paths(맡는 자리)와 deny(더 막을 자리) 가운데 하나는 있어야 한다" % (KEY, name))
    elif isinstance(paths, dict):
        more = _tool_lists(name, entry, "paths", carry.problem)
        found += more
        if "tools" in entry:
            found.append("%s %r: paths 가 도구별 객체면 tools 를 함께 쓰지 않는다" % (KEY, name))
        if not more and "Read" in paths and "Edit" in paths:
            loose = [e for e in paths["Edit"] if not any(_under(carry.clean(e), carry.clean(r)) for r in paths["Read"])]
            if loose:
                found.append("%s %r: paths.Edit %s 가 paths.Read 밖이다(Read 막기가 쓰기도 막는다)" % (KEY, name, loose))
    elif "paths" in entry:
        if not isinstance(paths, list) or not paths:
            found.append("%s %r: paths 는 작업 경로 기준 상대 경로 하나 이상의 목록이나 도구별 객체여야 한다" % (KEY, name))
        else:
            for path in paths:
                why = carry.problem(path)
                if why:
                    found.append("%s %r 의 paths %r: %s" % (KEY, name, path, why))
    if "deny" in entry:
        found += _tool_lists(name, entry, "deny", deny_problem)
    if "tools" in entry:
        tools = entry["tools"]
        if not isinstance(tools, list) or not tools or any(t not in TOOLS for t in tools):
            found.append("%s %r: tools 는 %s 가운데 하나 이상의 목록이어야 한다" % (KEY, name, "·".join(TOOLS)))
    if "root_guides" in entry and not isinstance(entry["root_guides"], bool):
        found.append("%s %r: root_guides 는 true·false 여야 한다" % (KEY, name))
    return found


def problems(value):
    """areas 칸의 꼴 검사 — (이름마다 "있음"·"꼴 틀림", 문제 글 목록)."""
    if not isinstance(value, dict):
        return {}, ["%s 는 {에이전트 이름: {paths, tools, root_guides, deny}} JSON 객체여야 한다" % KEY]
    shown, found = {}, []
    for name in sorted(value):
        more = entry_problems(name, value[name])
        shown[name] = "꼴 틀림" if more else "있음"
        found += more
    return shown, found


def of(name):
    """그 에이전트의 영역 칸(없으면 None). 칸의 꼴이 틀리면 무엇을 하기 전에 멈춘다."""
    try:
        _, section = settings.load()
    except Stop:
        return None
    if not isinstance(section, dict) or KEY not in section:
        return None
    _, found = problems(section[KEY])
    if found:
        raise Stop("세팅 %s 의 꼴이 틀렸다 — %s (config check 로 본다)" % (WHERE, "; ".join(found)))
    return section[KEY].get(name)


def args(entry):
    """agent-home fence 에 건넬 인자 — 칸이 없으면 [](우리 칸을 걷는다)."""
    if not entry:
        return []
    out = []
    paths = entry.get("paths") or []
    if isinstance(paths, dict):
        for tool in TOOLS:
            for path in paths.get(tool) or ():
                out += ["--tool-area", "%s=%s" % (tool, carry.clean(path))]
    else:
        for path in paths:
            out += ["--area", carry.clean(path)]
        for tool in entry.get("tools") or ():
            out += ["--tool", tool]
    deny = entry.get("deny") or {}
    for tool in TOOLS:
        for path in deny.get(tool) or ():
            out += ["--deny", "%s=%s" % (tool, path)]
    if entry.get("root_guides") is False:
        out.append("--drop-root-guides")
    return out


def fence(agent, notices, entry=None):
    """그 에이전트 홈의 울타리를 세팅에 맞춘다(entry 를 이미 읽었으면 건넨다). 결과를 돌려주고 알림은 notices 에 더한다."""
    if entry is None:
        entry = of(agent.name)
    got = agent.home("fence", *args(entry))
    notices.extend(t for t in got.get("notices") or [] if t not in notices)
    return {k: got.get(k) for k in ("areas", "deny", "claudeMdExcludes", "changed", "backup")}
