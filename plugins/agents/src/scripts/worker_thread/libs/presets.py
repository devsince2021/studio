"""터미널 프리셋(플러그인 src/presets/terminals.json) 읽기와 채우기. 시험용 파일은 환경 변수 AGENTS_WORKER_THREAD_TERMINALS_FILE.

프리셋이 맡는 것은 여는 것과 닫는 것(그리고 고르면 터미널이 관리하는 워크트리)뿐이다. 글 보내기는 어느 터미널이든 소켓으로 한다(send).
프리셋 하나: tool(그 기기에 있는지 command -v 로 보는 도구), open(여는 argv), handle(손잡이 얻는 법:
{"from":"json","path":[…]} 이면 여는 명령의 JSON 출력에서 그 길, {"from":"stdout"} 이면 출력 그대로),
close(닫는 argv), 그리고 고를 수 있는 셋:
- closed: 닫기가 종료 0 일 때 탭까지 닫혔다는 답의 꼴. {"path": [JSON 길], "equals": 값} — 닫기의 JSON 출력에서 그 길의 값이
  equals 와 같아야 닫은 것. 없으면 종료 0 이 곧 닫음. 답이 없으면 닫았다고 하지 않고 알린다(thread._close_tab) — 터미널이
  탭의 프로세스만 끝내고 탭은 남긴 채 성공을 돌려줄 수 있어서(그 뒤로는 손잡이가 죽어 다시 닫을 길이 없다).
- gone: 닫기가 실패했을 때 출력에 이 글이 있으면 "탭이 이미 없다"로 본다.
- anchor: open 이 {anchor}(탭을 걸 자리)를 쓰면 꼭. {"list": argv, "rows": [JSON 길], "path": 열쇠} — 그 터미널에
  보이는 자리의 목록(orca 는 사이드바에 올리는 워크트리). 닻 후보의 git 꼭대기가 이 목록에 있어야 닻이 된다.
- attached: 연 탭이 어딘가에 걸렸는지 보는 법. {"list": argv, "rows": [JSON 길], "handle": 열쇠, "orphaned": 열쇠,
  "worktree": 열쇠, "title": 열쇠(고를 수 있음)} — 목록에서 그 손잡이의 줄을 찾아 orphaned 가 참이면 걸리지 않은 것.
  같은 목록으로 한 워크트리에 걸린 탭들(손잡이·제목)도 본다(tabs_at).
- prepare: 그 저장소에서 탭을 열 수 있게 하는 단계(orca 는 등록된 저장소에서만 탭을 열고 사이드바에 올린다) 또는 null.
  {"check": argv, "register": [argv, …], "notice": 글} — {root} 는 본 저장소 자리. check 가 종료 0 이면 이미 됨(아무것도
  안 한다 — 있는 설정을 바꾸지 않는다), 아니면 register 를 차례로 돌리고 notice 를 알린다(thread.prepare).
- tty: 손잡이로 그 탭의 tty 를 묻는 argv({handle}) 또는 null. 표준 출력 첫 줄이 /dev/… 경로, 빈 출력이면 탭이 이미 없다.
  옛 탭을 닫기 전에 셸만 남았는지 볼 길이 터미널과 무관한 길(띄움 스크립트가 적은 tty 등)에 없을 때만 쓴다. 없으면 그 탭은
  "볼 수 없음"이라 닫지 않는다(thread._quiet).
- worktree: 터미널이 관리하는 워크트리(orca 사이드바에 실제 가지로 보이는 자리)를 만들고 치우는 법 또는 null.
  {"create": argv, "path": [JSON 길], "remove": argv} — create 는 {root}(본 저장소)·{name}·{base}(갈라질 가지)로 새 가지의
  워크트리를 만들고(가지 이름은 터미널이 정한다), 그 JSON 출력의 path 길이 만든 자리. remove 는 {worktree} 를 치운다
  (thread.worktree_create·worktree_remove). 없으면 그 프리셋으로는 워크트리를 만들지 않는다.
  고를 수 있는 find: {"list": argv, "rows": [JSON 길], "path": 열쇠, "branch": 열쇠} — {root} 저장소의 관리 워크트리 목록
  (자리와 가지). 같은 이름의 관리 워크트리가 이미 있는지 볼 때 쓴다(thread.worktree_find). 없으면 볼 길이 없다.
argv 의 {folder}·{anchor}·{title}·{command}·{handle}·{root}·{name}·{base}·{worktree} 를 값으로 바꾼다.
"""
import json
import os

from libs import paths
from libs.errors import Stop

ENV = "AGENTS_WORKER_THREAD_TERMINALS_FILE"
KEYS = ("tool", "open", "handle", "close")


def _load():
    file = os.environ.get(ENV) or os.path.join(paths.PRESETS_DIR, "terminals.json")
    with open(file, encoding="utf-8") as f:
        return json.load(f)


def get(name):
    """(이름, 프리셋). 이름이 없으면 파일의 기본값."""
    conf = _load()
    name = name or conf["default"]
    preset = conf["presets"].get(name)
    if preset is None:
        raise Stop("모르는 터미널 프리셋이다: %s (있는 것: %s)" % (name, ", ".join(sorted(conf["presets"]))))
    missing = [k for k in KEYS if k not in preset]
    if missing:
        raise Stop("터미널 프리셋 %s 에 빠진 열쇠가 있다: %s" % (name, ", ".join(missing)))
    return name, preset


def fill(argv, **values):
    out = []
    for arg in argv:
        for key, value in values.items():
            arg = arg.replace("{%s}" % key, value)
        out.append(arg)
    return out


def handle_of(preset, stdout):
    how = preset["handle"]
    if how.get("from") == "stdout":
        found = stdout.strip()
    elif how.get("from") == "json":
        try:
            found = json.loads(stdout)
            for key in how["path"]:
                found = found[key]
        except (ValueError, KeyError, TypeError, IndexError):
            found = None
    else:
        raise Stop("터미널 프리셋의 handle.from 을 모른다: %r" % how.get("from"))
    if not isinstance(found, str) or not found:
        raise Stop("터미널 손잡이를 얻지 못했다(띄웠을 수는 있다): %s" % stdout.strip()[:500])
    return found


def tab_closed(preset, stdout):
    """종료 0 인 닫기의 출력이 탭까지 닫혔다고 하는가 — 프리셋에 closed 가 없으면 늘 참."""
    how = preset.get("closed")
    if not how:
        return True
    try:
        found = json.loads(stdout)
        for key in how["path"]:
            found = found[key]
    except (ValueError, KeyError, TypeError, IndexError):
        return False
    return found == how.get("equals")


def has_tool(runner, preset):
    code, _, _ = runner.run(["sh", "-c", 'command -v "$1" >/dev/null 2>&1', "sh", preset["tool"]])
    return code == 0


def needs_anchor(preset):
    """여는 명령이 {anchor} 를 쓰는가(쓰면 닻이 꼭 있어야 한다)."""
    return any("{anchor}" in arg for arg in preset["open"])


def _rows(runner, how, label):
    code, out, err = runner.run(how["list"])
    if code != 0:
        raise Stop("%s 목록을 읽지 못했다(종료 코드 %d): %s" % (label, code, (err.strip() or out.strip())[:500]))
    try:
        rows = json.loads(out)
        for key in how["rows"]:
            rows = rows[key]
    except (ValueError, KeyError, TypeError, IndexError):
        rows = None
    if not isinstance(rows, list):
        raise Stop("%s 목록의 꼴이 이상하다: %s" % (label, out.strip()[:300]))
    return [row for row in rows if isinstance(row, dict)]


def visible(runner, preset):
    """그 터미널에 보이는 자리들(정규화한 절대 경로의 집합)."""
    how = preset.get("anchor")
    if not how:
        raise Stop("터미널 프리셋이 {anchor} 를 쓰는데 anchor(보이는 자리 목록)가 없다")
    return set(os.path.normpath(row[how["path"]]) for row in _rows(runner, how, "보이는 자리")
               if isinstance(row.get(how["path"]), str))


def managed(runner, how, root):
    """그 저장소(root)의 관리 워크트리 목록(프리셋 worktree.find) — [{"path": 정규화한 절대 경로, "branch": 가지 또는 None}].
    가지는 refs/heads/ 를 뗀 이름."""
    out = []
    for row in _rows(runner, dict(how, list=fill(how["list"], root=root)), "관리 워크트리"):
        path = row.get(how["path"])
        if not isinstance(path, str) or not os.path.isabs(path):
            continue
        branch = row.get(how.get("branch") or "")
        if isinstance(branch, str) and branch:
            branch = branch[len("refs/heads/"):] if branch.startswith("refs/heads/") else branch
        else:
            branch = None
        out.append({"path": os.path.normpath(path), "branch": branch})
    return out


def tabs_at(runner, preset, worktree):
    """그 워크트리에 걸린 탭들(orphaned 는 빼고) — [{"handle", "title"}]. 프리셋에 attached 가 없으면 볼 길이 없어 []."""
    how = preset.get("attached")
    if not how:
        return []
    out = []
    for row in _rows(runner, how, "터미널"):
        place = row.get(how["worktree"])
        if row.get(how["orphaned"]) or not isinstance(place, str) or os.path.normpath(place) != worktree:
            continue
        title = row.get(how.get("title") or "")
        out.append({"handle": row.get(how["handle"]), "title": title if isinstance(title, str) else None})
    return out


def tty_of(runner, preset, handle):
    """프리셋의 tty 동작으로 그 탭의 tty 를 묻는다: (tty 경로, None) · ("", None)(탭이 이미 없다 — 동작이 빈 출력) ·
    (None, 까닭)(동작이 없거나 실패 — 볼 수 없다). 동작의 약속: {handle} 을 바꾼 argv, 표준 출력 첫 줄이 /dev/… 경로."""
    argv = preset.get("tty")
    if not argv:
        return None, None
    code, out, err = runner.run(fill(argv, handle=handle))
    if code != 0:
        return None, "탭의 tty 를 묻지 못했다(종료 코드 %d): %s" % (code, (err.strip() or out.strip())[:200])
    first = (out.strip().splitlines() or [""])[0].strip()
    if not first:
        return "", None
    if not first.startswith("/dev/"):
        return None, "탭의 tty 를 알아보지 못했다: %r" % first[:100]
    return first, None


def attachment(runner, preset, handle):
    """연 탭의 걸림: None(목록에 그 손잡이가 없다) 또는 {"orphaned": 참·거짓, "worktree": 걸린 자리 또는 None}.
    프리셋에 attached 가 없으면 볼 길이 없으므로 {"orphaned": False, "worktree": None}."""
    how = preset.get("attached")
    if not how:
        return {"orphaned": False, "worktree": None}
    for row in _rows(runner, how, "터미널"):
        if row.get(how["handle"]) == handle:
            worktree = row.get(how["worktree"])
            return {"orphaned": bool(row.get(how["orphaned"])),
                    "worktree": worktree if isinstance(worktree, str) else None}
    return None
