"""영역 울타리 — 작업 경로 안에서 이 에이전트가 맡는 하위 자리(영역) 밖을 홈 settings.json 의 두 칸으로 막는다.

① permissions.deny — 영역 밖 자리마다 `Read(//<절대 경로>)`·`Edit(//<절대 경로>)`(준 도구만, 폴더는 끝에 `/**`).
② claudeMdExcludes — 영역 밖 폴더 아래 지침 파일 전부(`<절대 경로>/**`).
영역의 조상 폴더(작업 경로 꼭대기부터 영역 바로 위까지)에 놓인 지침(CLAUDE.md·CLAUDE.local.md·AGENTS.md·.claude/)은 세팅으로 고른다:
   root_guides=True(기본)면 읽게 두고 Edit 만 막으며 excludes 에 넣지 않고, False 면 Read·Edit 둘 다 막고 excludes 에도 넣는다.

'밖'을 한 줄로 쓸 수 없다 — Claude Code 의 deny 는 allow 로 예외를 뚫지 못하고, `!` 되살리기는 현재 폴더 기준 상대 꼴에만 먹으며 통째로
막힌 폴더 안을 되살리지 못한다. 그래서 작업 경로 트리를 그 기기에서 읽어, 영역의 조상 폴더마다 영역도 조상도 아닌 형제를 하나씩 막는다.
경로는 `//` 절대 꼴만 쓴다(홈 settings 는 사용자 설정이라 `/…`는 홈 폴더 기준, `./…`·맨 이름은 띄우는 자리 기준이 된다).
Read 막기는 같은 자리의 Edit·Write 도 막고, Write 규칙은 따로 먹지 않는다(Edit 규칙이 쓰기 도구 전부에 먹는다) — 그래서 도구는 Read·Edit 둘.

에이전트 홈은 늘 영역 안으로 본다(작업 경로 안에 있으면) — 홈의 사용자 지침(CLAUDE.md)과 Claude 가 스스로 쓰는 기록을 막지 않게.

우리 칸과 사람 칸: 우리가 넣은 칸은 홈 기록 자리의 fence.json(<홈>/records/fence.json, 0600)에 적어 둔다. 다시 돌 때 그 목록에 든 칸만
걷거나 갈고, 사람이 넣은 칸(목록에 없는 칸)은 두며, 바라는 칸이 이미 사람 칸으로 있으면 사람 칸으로 둔다(우리 목록에 넣지 않는다 —
뒤에 영역을 빼도 지우지 않는다). 영역이 없으면 우리 칸을 모두 걷고 기록을 지운다. settings.json 에 우리 표지 칸을 두지 않는 것은
Claude Code 가 모르는 칸을 설정 오류로 볼 수 있어서다.

고칠 것이 있으면 고치기 전에 지금 파일을 옆에 백업 하나(<홈>/settings.json.bak-fence-<시각>)로 두고 갈아 끼운다(fill 과 같은 쓰기).
check 면 무엇을 더하고 뺄지만 돌려준다. 영역 밖 새로 생긴 자리는 다음 fill·start 때 막힌다(트리를 그때 읽는다).
"""
import datetime
import json
import os
import time

from agent_home.libs import fill as filling
from agent_home.libs.home import RECORDS, Place
from libs.errors import Stop

TOOLS = ("Read", "Edit")
GUIDES = ("CLAUDE.md", "CLAUDE.local.md", "AGENTS.md")  # 폴더에 놓이는 지침 파일 — 그 폴더의 .claude/ 아래(CLAUDE.md·rules)도 지침
RECORD = "fence.json"
DENY = "permissions.deny"
EXCLUDES = "claudeMdExcludes"
# 그 기기에서 도는 도우미(python3 -c): <작업 경로> <폴더들 JSON> <자리들 JSON> → {"dirs": {폴더: [[이름, 폴더인가], …] 또는 null},
# "exists": {자리: 있는가}}. 폴더인가는 링크를 따라간다.
LIST = r'''import json, os, sys
top, dirs, paths = sys.argv[1], json.loads(sys.argv[2]), json.loads(sys.argv[3])
out = {}
for d in dirs:
    p = os.path.join(top, d) if d else top
    try:
        names = sorted(os.listdir(p))
    except OSError:
        out[d] = None
        continue
    out[d] = [[n, os.path.isdir(os.path.join(p, n))] for n in names]
print(json.dumps({"dirs": out, "exists": dict((q, os.path.lexists(os.path.join(top, q))) for q in paths)}))
'''
RECORD_WRITE = ('umask 077; [ -d "$1" ] || mkdir -p "$1" || exit 1; t=$(mktemp "$1/.fence.XXXXXX") || exit 1; '
                'cat > "$t" && chmod 600 "$t" && mv -f "$t" "$1/' + RECORD + '" || { rm -f "$t"; exit 1; }')
RECORD_DROP = 'rm -f "$1"'
NO_AREA = "영역 자리가 작업 경로에 없다(그 자리는 막지 않고, 형제는 막았다): %s"
NO_DIR = "영역의 조상 폴더를 읽지 못해 그 아래 형제를 막지 못했다: %s"
CHANGED = ("영역 울타리 — permissions.deny 더함 %d·뺌 %d, claudeMdExcludes 더함 %d·뺌 %d(사람이 넣은 칸 %d 은 그대로 — "
           "띄운 세션에는 다시 띄운 뒤부터 먹는다)")


def clean(path):
    """영역 한 자리의 정리한 꼴(작업 경로 기준, 앞뒤 / 와 . 마디 없이). 꼴이 틀리면 멈춘다."""
    if not isinstance(path, str) or not path.strip() or any(c in path for c in "\n\r\0"):
        raise Stop("영역 자리는 빈 것·여러 줄이 아닌 글이어야 한다: %r" % (path,))
    if path.startswith("/") or path.startswith("~"):
        raise Stop("영역 자리는 작업 경로 기준 상대 경로여야 한다: %r" % path)
    parts = [p for p in path.split("/") if p not in ("", ".")]
    if not parts:
        raise Stop("작업 경로 자신은 영역으로 받지 않는다(울타리가 없는 것과 같다): %r" % path)
    if ".." in parts:
        raise Stop("영역 자리에 .. 은 받지 않는다: %r" % path)
    return "/".join(parts)


def _escape(path):
    """gitignore·glob 꼴에서 글자 그대로 읽히게 — \\ * ? [ ] 앞에 \\, 끝의 빈칸도."""
    out = "".join("\\" + c if c in "\\*?[]" else c for c in path)
    if out.endswith(" "):
        out = out[:-1] + "\\ "
    return out


def _under(path, top):
    return path == top or path.startswith(top + "/")


def tool_map(areas=(), tools=TOOLS, tool_areas=None):
    """도구마다 영역 {도구: [정리한 자리…]} — 옛 꼴(areas 를 tools 모두에)과 도구별 꼴(tool_areas) 가운데 하나.
    도구별 꼴에서 Read·Edit 둘 다 주면 고치는 영역은 읽는 영역 안이어야 한다(Read 막기가 같은 자리의 쓰기도 막는다)."""
    tool_areas = dict((t, list(v)) for t, v in (tool_areas or {}).items() if v)
    if tool_areas and areas:
        raise Stop("영역은 모든 도구에 거는 꼴(--area)과 도구별 꼴(--tool-area) 가운데 하나로만 준다")
    bad = [t for t in (list(tools) + list(tool_areas)) if t not in TOOLS]
    if bad or not tools:
        raise Stop("영역 울타리의 도구는 %s 가운데에서 하나 이상이다: %r" % ("·".join(TOOLS), bad or list(tools)))
    if not tool_areas:
        tool_areas = dict((t, list(areas)) for t in tools) if areas else {}
    out = dict((t, sorted(set(clean(a) for a in tool_areas[t]))) for t in TOOLS if t in tool_areas)
    if "Read" in out and "Edit" in out:
        loose = [e for e in out["Edit"] if not any(_under(e, r) for r in out["Read"])]
        if loose:
            raise Stop("고치는 영역(Edit)이 읽는 영역(Read) 밖이다 — 읽기 막기가 쓰기도 막는다: %s" % ", ".join(loose))
    return out


def deny_entry(tool, path, folder):
    """더 막을 칸 하나(도구, 자리) → permissions.deny 칸. 자리는 작업 경로 기준 상대 경로·glob(그대로 — 작업 경로만 가린다),
    `/`로 시작하면 절대 경로, `~/`로 시작하면 사용자 홈 기준."""
    if tool not in TOOLS:
        raise Stop("더 막을 칸의 도구는 %s 가운데 하나다: %r" % ("·".join(TOOLS), tool))
    if not isinstance(path, str) or not path.strip() or any(c in path for c in "\n\r\0()"):
        raise Stop("더 막을 자리는 빈 것·여러 줄·괄호가 아닌 글이어야 한다: %r" % (path,))
    parts = path.split("/")
    if ".." in parts:
        raise Stop("더 막을 자리에 .. 은 받지 않는다: %r" % path)
    if path.startswith("~/"):
        return "%s(%s)" % (tool, path)
    if path.startswith("/"):
        return "%s(//%s)" % (tool, path.lstrip("/"))
    if path.startswith("~"):
        raise Stop("사용자 홈 기준 자리는 ~/ 로 시작한다: %r" % path)
    rel = "/".join(p for p in parts if p not in ("", "."))
    if not rel:
        raise Stop("더 막을 자리가 작업 경로 자신이다: %r" % path)
    return "%s(/%s/%s)" % (tool, _escape(folder), rel)


def plan(folder, home, runner, areas, tools=TOOLS, root_guides=True, tool_areas=None, extra=()):
    """바라는 칸 (deny 목록, claudeMdExcludes 목록, notices). 영역도 더 막을 칸도 없으면 둘 다 빈 것.
    영역이 같은 도구끼리 묶어 트리를 읽고, 더 막을 칸(extra — (도구, 자리)…)은 뒤에 붙인다."""
    per_tool = tool_map(areas, tools, tool_areas)
    groups = []
    for tool, got in per_tool.items():
        for group in groups:
            if group[1] == got:
                group[0].append(tool)
                break
        else:
            groups.append(([tool], got))
    deny, excludes, notices = [], [], []
    for group_tools, group_areas in groups:
        d, e, n = _plan_one(folder, home, runner, group_areas, group_tools, root_guides)
        deny += [x for x in d if x not in deny]
        excludes += [x for x in e if x not in excludes]
        notices += [x for x in n if x not in notices]
    for tool, path in extra:
        entry = deny_entry(tool, path, folder)
        if entry not in deny:
            deny.append(entry)
    return deny, excludes, notices


def _plan_one(folder, home, runner, areas, tools, root_guides):
    """영역 하나 묶음(같은 영역을 쓰는 도구들)의 바라는 칸."""
    areas = sorted(set(areas))
    tools = [t for t in TOOLS if t in tools]
    keep = list(areas)
    if _under(home, folder) and home != folder:
        keep.append(os.path.relpath(home, folder))
    keep = sorted(k for k in set(keep) if not any(o != k and _under(k, o) for o in keep))  # 다른 영역 안의 영역은 그 영역으로
    ancestors = set()
    for k in keep:
        parts = k.split("/")
        ancestors.update("/".join(parts[:i]) for i in range(len(parts)))
    out = runner.ok(["python3", "-c", LIST, folder, json.dumps(sorted(ancestors)), json.dumps(areas)])
    try:
        seen = json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise Stop("영역 울타리 도우미의 출력이 JSON 이 아니다")
    notices = []
    missing = [a for a in areas if not seen["exists"].get(a)]
    if missing:
        notices.append(NO_AREA % ", ".join(missing))
    deny, excludes, unread = [], [], []
    for d in sorted(ancestors):
        entries = seen["dirs"].get(d)
        if entries is None:
            unread.append(d or ".")
            continue
        for name, is_dir in entries:
            rel = "%s/%s" % (d, name) if d else name
            if rel in keep or rel in ancestors:
                continue
            path = _escape(os.path.join(folder, rel))
            target = path + "/**" if is_dir else path
            guide = name == ".claude" or (name in GUIDES and not is_dir)  # 조상 폴더의 지침 파일(.claude/ 아래 포함)
            if guide and root_guides:
                deny += ["Edit(/%s)" % target] if "Edit" in tools else []  # 읽히는 지침은 읽기를 막지 않고 고치기만
                continue
            deny += ["%s(/%s)" % (tool, target) for tool in tools]
            if is_dir or guide:
                excludes.append(target)  # 영역 밖 폴더 아래 지침 파일 전부, 빼고 읽힐 조상 지침
    if unread:
        notices.append(NO_DIR % ", ".join(unread))
    return deny, excludes, notices


def _read_record(runner, path):
    mark, _, body = runner.ok(["sh", "-c", filling.READ, "sh", path]).partition("\n")
    if mark != "Y":
        return {"deny": [], EXCLUDES: []}
    try:
        value = json.loads(body)
    except ValueError:
        value = None
    if not isinstance(value, dict) or not all(isinstance(value.get(k, []), list) for k in ("deny", EXCLUDES)):
        raise Stop("영역 울타리 기록이 깨졌다(고치지 않는다 — 지우면 우리 칸을 모르게 된다): %s" % path)
    return {"deny": list(value.get("deny") or []), EXCLUDES: list(value.get(EXCLUDES) or [])}


def _swap(have, ours, want):
    """지금 목록 have 에서 우리 칸(ours) 가운데 바라지 않는 것을 빼고 바라는 것(want) 가운데 없는 것을 끝에 더한다.
    (새 목록, 새 우리 칸, 더한 수, 뺀 수, 사람 칸으로 둔 바라는 칸 수)."""
    ours, wanted = set(ours), set(want)
    dropped = [x for x in have if x in ours and x not in wanted]
    kept = [x for x in have if x not in dropped]
    added = [x for x in want if x not in kept]
    human = [x for x in want if x in kept and x not in ours]
    mine = [x for x in want if x not in human]
    return kept + added, mine, len(added), len(dropped), len(human)


def fence(folder, runner, areas, tools=TOOLS, root_guides=True, check=False, tool_areas=None, extra=()):
    """홈 settings.json 의 우리 칸을 바라는 칸으로 맞춘다. 결과: home·settings·areas·tool_areas·deny·claudeMdExcludes(각 added·
    removed·human·count)·backup·record·changed·check·notices."""
    place = Place(folder, runner)
    if not runner.exists(place.home):
        raise Stop("홈이 없다(만들지 않는다 — 새 홈은 open): %s" % place.home)
    per_tool = tool_map(areas, tools, tool_areas)
    deny_want, ex_want, notices = plan(place.folder, place.home, runner, areas, tools, root_guides, tool_areas, extra)
    path = os.path.join(place.home, filling.NAME)
    record = os.path.join(place.home, RECORDS, RECORD)
    have = filling._home_settings(runner, path) or {}
    ours = _read_record(runner, record)
    perms = have.get("permissions", {})
    if not isinstance(perms, dict):
        raise Stop("홈 settings.json 의 permissions 가 JSON 객체가 아니다(고치지 않는다): %s" % path)
    deny_have, ex_have = perms.get("deny", []), have.get(EXCLUDES, [])
    if not isinstance(deny_have, list) or not isinstance(ex_have, list):
        raise Stop("홈 settings.json 의 permissions.deny·claudeMdExcludes 가 목록이 아니다(고치지 않는다): %s" % path)
    deny_new, deny_ours, d_add, d_drop, d_human = _swap(deny_have, ours["deny"], deny_want)
    ex_new, ex_ours, e_add, e_drop, e_human = _swap(ex_have, ours[EXCLUDES], ex_want)
    changed = bool(d_add or d_drop or e_add or e_drop)
    result = {"home": place.home, "settings": path, "areas": sorted(set(a for got in per_tool.values() for a in got)),
              "tool_areas": per_tool,
              "deny": {"added": d_add, "removed": d_drop, "human": d_human, "count": len(deny_ours)},
              EXCLUDES: {"added": e_add, "removed": e_drop, "human": e_human, "count": len(ex_ours)},
              "backup": None, "record": record, "changed": changed, "check": check, "notices": notices}
    if changed:
        notices.append(CHANGED % (d_add, d_drop, e_add, e_drop, d_human + e_human))
    if check:
        return result
    if changed:
        value = dict(have)
        perms = dict(perms)
        if deny_new:
            perms["deny"] = deny_new
        else:
            perms.pop("deny", None)
        if perms:
            value["permissions"] = perms
        else:
            value.pop("permissions", None)
        if ex_new:
            value[EXCLUDES] = ex_new
        else:
            value.pop(EXCLUDES, None)
        backup = "%s.bak-fence-%s-%06d" % (path, time.strftime("%Y%m%dT%H%M%S"), datetime.datetime.now().microsecond)
        runner.ok(["sh", "-c", filling.WRITE, "sh", path, backup, json.dumps(value, ensure_ascii=False, indent=2)])
        if have:
            result["backup"] = backup
    if deny_ours or ex_ours:
        if (deny_ours, ex_ours) != (ours["deny"], ours[EXCLUDES]):
            text = json.dumps({"deny": deny_ours, EXCLUDES: ex_ours, "areas": result["areas"], "tool_areas": per_tool,
                               "written_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds")},
                              ensure_ascii=False, indent=2) + "\n"
            code, _, err = runner.pour(["sh", "-c", RECORD_WRITE, "sh", os.path.dirname(record)],
                                       lambda pipe: pipe.write(text.encode("utf-8")))
            if code != 0:
                raise Stop("영역 울타리 기록을 쓰지 못했다: %s" % err.strip())
    elif ours["deny"] or ours[EXCLUDES]:
        runner.ok(["sh", "-c", RECORD_DROP, "sh", record])
    return result
