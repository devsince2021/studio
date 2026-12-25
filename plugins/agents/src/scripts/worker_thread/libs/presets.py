"""터미널 프리셋(플러그인 src/presets/terminals.json) 읽기와 채우기. 시험용 파일은 환경 변수 AGENTS_WORKER_THREAD_TERMINALS_FILE.

프리셋이 맡는 것은 여는 것과 닫는 것(그리고 고르면 터미널이 관리하는 워크트리)뿐이다. 글 보내기는 어느 터미널이든 소켓으로 한다(send).
프리셋 하나: tool(그 기기에 있는지 command -v 로 보는 도구), open(여는 argv), handle(손잡이 얻는 법:
{"from":"json","path":[…]} 이면 여는 명령의 JSON 출력에서 그 길, {"from":"stdout"} 이면 출력 그대로),
close(닫는 argv), 그리고 고를 수 있는 것:
- closed: 닫기가 종료 0 일 때 탭까지 닫혔다는 답의 꼴. {"path": [JSON 길], "equals": 값} — 닫기의 JSON 출력에서 그 길의 값이
  equals 와 같아야 닫은 것. 없으면 종료 0 이 곧 닫음. 답이 없으면 닫았다고 하지 않고 알린다(thread._close_tab) — 터미널이
  탭의 프로세스만 끝내고 탭은 남긴 채 성공을 돌려줄 수 있어서(그 뒤로는 손잡이가 죽어 다시 닫을 길이 없다).
- gone: 닫기가 실패했을 때 출력에 이 글이 있으면 "탭이 이미 없다"로 본다.
- anchor: open 이 {anchor}(탭을 걸 자리)를 쓰면 꼭. {"list": argv, "rows": [JSON 길], "path": 열쇠} — 그 터미널에
  보이는 자리의 목록(orca 는 사이드바에 올리는 워크트리). 닻 후보의 git 꼭대기가 이 목록에 있어야 닻이 된다.
- attached: 연 탭이 어딘가에 걸렸는지 보는 법. {"list": argv, "rows": [JSON 길], "handle": 열쇠, "orphaned": 열쇠,
  "worktree": 열쇠, "title": 열쇠(고를 수 있음), "tab": 열쇠(고를 수 있음)} — 목록에서 그 손잡이의 줄을 찾아 orphaned 가 참이면 걸리지 않은 것.
  같은 목록으로 한 워크트리에 걸린 탭들(손잡이·제목)도 본다(tabs_at). tab: 터미널이 끊겼다 되살아나 손잡이가 바뀌어도 그대로인
  탭 id — 기록된 손잡이가 목록에 없을 때 이것으로 다시 찾는다(handles_of). ":" 가 든 값은 아직 화면에 걸리지 않은 탭의 임시 값이라
  쓰지 않는다.
- panes: 탭 id 로 그 탭의 프로세스를 찾는 법. {"list": argv, "rows": [JSON 길], "each": 열쇠, "key": 열쇠, "pid": 열쇠} — 줄마다
  each 의 목록에서 key 가 <탭 id>:<판> 인 것이 그 탭의 판이고 pid 가 그 판의 셸(pids_of). tty 동작이 없는 터미널에서 셸만
  남았는지 볼 길이다. 없으면 볼 수 없다.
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
- alive: 그 터미널이 살아 있는지 묻는 법과 멎었을 때 넘어갈 프리셋 또는 없음.
  {"check": argv, "path": [JSON 길], "equals": 값, "errors": [글, …], "fallback": 프리셋 이름} — check 를 짧은 한계
  (AGENTS_WORKER_THREAD_ALIVE_SECONDS) 안에 돌려 종료 0 이고 그 길의 값이 equals 면 산 것. 탭을 열 차례(prepare·anchor·
  start·resume 의 새 탭)에 죽었으면 fallback 으로 연다(pick). 연 뒤의 터미널 명령이 시간 한계(AGENTS_WORKER_THREAD_TERMINAL_SECONDS)를
  넘기거나, 실패(종료 0 아님)한 출력에 errors 의 글(orca: runtime_timeout·runtime_unavailable)이 있어도 같이 넘어간다(Down) —
  성공한 출력은 보지 않는다(terminal list 의 preview 처럼 탭 화면 글이 실려 올 수 있다). 멎은 것을 새로 알았을 때만 그 기기에
  표지를 남겨(ptyhost 자리의 down.<이름>) AGENTS_WORKER_THREAD_DOWN_SECONDS 동안은 묻지 않고 죽은 것으로 본다 — 한 번의 띄우기가
  prepare·anchor·start 로 나뉘어 불려도 같은 판단을 하고, 멎은 터미널을 매번 시간 한계까지 기다리지 않게. 표지가 새것이라 죽은
  것으로 본 때는 표지를 다시 찍지 않는다 — 다시 찍으면 띄우기가 이어지는 동안 표지가 늘 새것이라 돌아온 터미널을 다시 묻지 않는다.
- back: 이 프리셋으로 열 차례에 그 이름의 프리셋이 살아 있으면 그쪽으로 연다(detached → orca — 멎었던 Orca 가 돌아오면 새 탭은
  다시 Orca 에). 손잡이로 하는 일(닫기·tty·걸림 보기)은 기록된 프리셋 그대로다 — 넘어가지 않는다.
- notice: 이 프리셋으로 연 뒤 알릴 글({handle} — detached 는 붙어 보는 법).
argv 의 {folder}·{anchor}·{title}·{command}·{handle}·{root}·{name}·{base}·{worktree} 를 값으로 바꾼다. {ptyhost} 는 읽을 때
분리된 pty(이 플러그인의 src/scripts/libs/ptyhost.py)의 그 기기 쪽 경로로 바뀐다 — 실행 앞머리(runner)를 주면 그 기기의 ptyhost 자리
아래 bin/ptyhost-<글 해시>.py 에 이 기기의 사본을 놓고(없을 때만, 표준 입력으로) 그 경로를, 안 주면 이 기기의 플러그인 경로를.
다른 기기는 사용자·플러그인 판이 달라 이 기기의 경로가 없을 수 있다(표준 라이브러리뿐이라 파일 하나면 돈다).
"""
import hashlib
import json
import os

from libs import paths, tuning
from libs.errors import Stop
from worker_thread.libs.runner import TIMED_OUT, TIMEOUT_MARK

ENV = "AGENTS_WORKER_THREAD_TERMINALS_FILE"
KEYS = ("tool", "open", "handle", "close")
PTYHOST = os.path.join(paths.SRC, "scripts", "libs", "ptyhost.py")
TERMINAL = "AGENTS_WORKER_THREAD_TERMINAL_SECONDS"
ALIVE = "AGENTS_WORKER_THREAD_ALIVE_SECONDS"
DOWN = "AGENTS_WORKER_THREAD_DOWN_SECONDS"
# 멎음 표지 — 그 기기(부르는 앞머리 너머)의 ptyhost 자리에 down.<프리셋 이름>. 보기: 표지가 DOWN 초 안에 남았으면 종료 0.
_DOWN_DIR = "d = os.environ.get('STUDIO_PTY_DIR') or os.path.join(os.path.expanduser('~'), '.cache', 'studio-pty')\n"
DOWN_MARK = ("import os, sys\n" + _DOWN_DIR +
             "os.makedirs(d, mode=0o700, exist_ok=True)\nopen(os.path.join(d, 'down.' + sys.argv[1]), 'w').close()\n")
DOWN_SEEN = ("import os, sys, time\n" + _DOWN_DIR +
             "f = os.path.join(d, 'down.' + sys.argv[1])\n"
             "sys.exit(0 if os.path.isfile(f) and time.time() - os.path.getmtime(f) < float(sys.argv[2]) else 1)\n")

# 살았나 묻기 — 도구 없음·표지 있음은 표준 오류의 표지 글로 가른다(check 자신의 종료 코드 3·4 와 섞이지 않게)
NO_TOOL = "studio_probe:no_tool"
MARKED = "studio_probe:marked"
PROBE = ('command -v "$1" >/dev/null 2>&1 || { echo %s >&2; exit 3; }; '
         'python3 -c "$2" "$3" "$4" && { echo %s >&2; exit 4; }; shift 4; exec "$@"') % (NO_TOOL, MARKED)
# 그 기기에 ptyhost 사본을 놓는다(표준 입력의 글, 이미 있으면 그대로) — 놓은 경로 한 줄
ENSURE = ('d="${STUDIO_PTY_DIR:-$HOME/.cache/studio-pty}/bin"; f="$d/ptyhost-$1.py"; '
          'if [ -f "$f" ]; then cat >/dev/null; else umask 077; mkdir -p "$d" || exit 1; t="$f.$$"; '
          'cat > "$t" && mv -f "$t" "$f" || { rm -f "$t"; exit 1; }; fi; printf "%s\\n" "$f"')


class Down(Stop):
    """터미널이 멎었다(시간 한계를 넘김·멎음 글) — 프리셋에 fallback 이 있으면 부르는 쪽이 그리로 넘어간다."""


def _filled(value, host=PTYHOST):
    if isinstance(value, str):
        return value.replace("{ptyhost}", host)
    if isinstance(value, list):
        return [_filled(v, host) for v in value]
    if isinstance(value, dict):
        return dict((k, _filled(v, host)) for k, v in value.items())
    return value


def ptyhost_at(runner):
    """그 기기(runner)의 ptyhost 경로 — 사본을 놓고(없을 때만) 그 경로. runner 마다 한 번만 묻는다."""
    known = getattr(runner, "_ptyhost", None)
    if known:
        return known
    if list(runner.prefix) == ["sh", "-c"]:  # 이 기기 — 플러그인의 것 그대로
        return PTYHOST
    with open(PTYHOST, encoding="utf-8") as f:
        source = f.read()
    digest = hashlib.sha256(source.encode("utf-8")).hexdigest()[:12]
    code, out, err = runner.run(["sh", "-c", ENSURE, "sh", digest], stdin=source, timeout=tuning.seconds(TERMINAL))
    path = (out.strip().splitlines() or [""])[-1].strip()
    if code != 0 or not path.startswith("/"):
        raise Stop("그 기기에 분리된 pty(ptyhost)를 놓지 못했다(종료 코드 %d): %s" % (code, (err.strip() or out.strip())[:300]))
    runner._ptyhost = path
    return path


def _load():
    file = os.environ.get(ENV) or os.path.join(paths.PRESETS_DIR, "terminals.json")
    with open(file, encoding="utf-8") as f:
        return json.load(f)


def get(name, runner=None):
    """(이름, 프리셋). 이름이 없으면 파일의 기본값. runner 를 주면 {ptyhost} 는 그 기기의 경로(ptyhost_at)."""
    conf = _load()
    name = name or conf["default"]
    preset = conf["presets"].get(name)
    if preset is None:
        raise Stop("모르는 터미널 프리셋이다: %s (있는 것: %s)" % (name, ", ".join(sorted(conf["presets"]))))
    missing = [k for k in KEYS if k not in preset]
    if missing:
        raise Stop("터미널 프리셋 %s 에 빠진 열쇠가 있다: %s" % (name, ", ".join(missing)))
    if runner is not None and "{ptyhost}" in json.dumps(preset):
        return name, _filled(preset, ptyhost_at(runner))
    return name, _filled(preset)


def run(runner, argv):
    """터미널 명령 하나 — 시간 한계(TERMINAL 초) 안에서."""
    return runner.run(argv, timeout=tuning.seconds(TERMINAL))


def is_down(preset, code, out, err):
    """그 결과가 터미널이 멎었다는 뜻인가 — 시간 한계로 끊었거나(TIMED_OUT 와 TIMEOUT_MARK — 명령 자신의 종료 124 와 가른다),
    실패(종료 0 아님)한 출력에 프리셋 alive.errors 의 글. 성공한 출력은 보지 않는다(목록에 탭 화면 글이 실려 올 수 있다).
    alive 가 없는 프리셋은 늘 아니다."""
    how = preset.get("alive")
    if not how or code == 0:
        return False
    if code == TIMED_OUT and TIMEOUT_MARK in (err or ""):
        return True
    return any(word in (out or "") + (err or "") for word in how.get("errors") or [])


def can_fall(preset):
    return bool((preset.get("alive") or {}).get("fallback"))


def mark_down(runner, name):
    runner.run(["python3", "-c", DOWN_MARK, name], timeout=tuning.seconds(ALIVE))


def alive(runner, name, preset):
    """그 프리셋의 터미널이 살아 있나. alive 가 없으면 참. 도구가 없거나·멎음 표지가 DOWN 초 안이거나·check 가 ALIVE 초 안에
    답하지 않거나 답이 equals 가 아니면 거짓. 표지는 check 로 멎은 것을 새로 알았을 때만 남긴다(도구 없음·표지 새것은 남기지 않는다)."""
    how = preset.get("alive")
    if not how:
        return True
    # 도구·표지·check 를 그 기기에서 한 번에(다른 기기면 ssh 한 번) — 도구 없음 3, 표지 있음 4, 아니면 check 의 답
    code, out, err = runner.run(["sh", "-c", PROBE, "sh", preset["tool"], DOWN_SEEN, name, "%g" % tuning.seconds(DOWN)]
                                + how["check"], timeout=tuning.seconds(ALIVE))
    if code in (3, 4) and (NO_TOOL if code == 3 else MARKED) in (err or ""):
        return False  # 도구 없음·표지가 아직 새것 — 다시 묻지도, 표지를 새로 찍지도 않는다
    found = None
    if code == 0:
        try:
            found = json.loads(out)
            for key in how.get("path") or []:
                found = found[key]
        except (ValueError, KeyError, TypeError, IndexError):
            found = None
    ok = code == 0 and found == how.get("equals", True)
    if not ok:
        mark_down(runner, name)
    return ok


def fall(runner, name, preset, why, mark=True):
    """멎은 터미널(name)의 fallback 프리셋으로 — (이름, 프리셋, 알림). mark 면 표지를 남긴다 — 터미널 명령에서 멎은 것을 새로 알았을
    때(Down). alive 가 거짓이라 넘어갈 때(pick)는 남기지 않는다 — alive 가 이미 남겼거나 표지가 새것이라 거짓이었다."""
    if mark:
        mark_down(runner, name)
    other, found = get(preset["alive"]["fallback"], runner)
    return other, found, ["터미널 %s 가 %s — %s 로 연다(그 터미널 없이 돈다)" % (name, why, other)]


def pick(runner, name):
    """탭을 열 차례의 프리셋: (이름, 프리셋, 알림). 죽은 터미널이면 그 fallback, back 이 살아 있으면 그쪽, 아니면 그대로."""
    name, preset = get(name, runner)
    if can_fall(preset) and not alive(runner, name, preset):
        return fall(runner, name, preset, "응답하지 않는다", mark=False)
    if preset.get("back"):
        other, found = get(preset["back"], runner)
        if alive(runner, other, found):
            return other, found, []
    return name, preset, []


def notice(preset, handle):
    """그 프리셋으로 연 뒤 알릴 글(없으면 [])."""
    text = preset.get("notice")
    return [fill([text], handle=handle)[0]] if text else []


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


def _rows(runner, how, label, preset=None):
    code, out, err = run(runner, how["list"])
    if preset is not None and is_down(preset, code, out, err):
        raise Down("%s 목록을 읽지 못했다 — 터미널이 멎었다: %s" % (label, (err.strip() or out.strip())[:300]))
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
    return set(os.path.normpath(row[how["path"]]) for row in _rows(runner, how, "보이는 자리", preset)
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
    for row in _rows(runner, how, "터미널", preset):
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
    code, out, err = run(runner, fill(argv, handle=handle))
    if code != 0:
        return None, "탭의 tty 를 묻지 못했다(종료 코드 %d): %s" % (code, (err.strip() or out.strip())[:200])
    first = (out.strip().splitlines() or [""])[0].strip()
    if not first:
        return "", None
    if not first.startswith("/dev/"):
        return None, "탭의 tty 를 알아보지 못했다: %r" % first[:100]
    return first, None


def attachment(runner, preset, handle):
    """연 탭의 걸림: None(목록에 그 손잡이가 없다) 또는 {"orphaned": 참·거짓, "worktree": 걸린 자리 또는 None, "tab": 탭 id
    또는 None}. 프리셋에 attached 가 없으면 볼 길이 없으므로 {"orphaned": False, "worktree": None, "tab": None}."""
    how = preset.get("attached")
    if not how:
        return {"orphaned": False, "worktree": None, "tab": None}
    for row in _rows(runner, how, "터미널", preset):
        if row.get(how["handle"]) == handle:
            worktree = row.get(how["worktree"])
            return {"orphaned": bool(row.get(how["orphaned"])),
                    "worktree": worktree if isinstance(worktree, str) else None, "tab": _tab_id(how, row)}
    return None


def _tab_id(how, row):
    value = row.get(how.get("tab") or "")
    return value if isinstance(value, str) and value and ":" not in value else None


def knows_tabs(preset):
    """이 터미널이 바뀌지 않는 탭 id 를 주는가(프리셋 attached.tab)."""
    return bool((preset.get("attached") or {}).get("tab"))


def handles_of(runner, preset, tab_id):
    """그 탭 id 의 지금 손잡이들(판을 나눈 탭이면 여럿, 그 탭이 없으면 []). 목록이 통째로 비었으면 None — 막 뜬 터미널이 아직
    탭을 되살리지 않았을 수 있어 "없다"고 하지 않는다."""
    how = preset["attached"]
    rows = _rows(runner, how, "터미널", preset)
    if not rows:
        return None
    return [row[how["handle"]] for row in rows if _tab_id(how, row) == tab_id and isinstance(row.get(how["handle"]), str)]


def pids_of(runner, preset, tab_id):
    """그 탭의 판마다 셸의 pid(프리셋 panes). 볼 길이 없으면 None."""
    how = preset.get("panes")
    if not how or not tab_id:
        return None
    out = []
    for row in _rows(runner, how, "판", preset):
        each = row.get(how["each"])
        for pane in each if isinstance(each, list) else []:
            if isinstance(pane, dict) and str(pane.get(how["key"])).startswith(tab_id + ":"):
                out.append(pane.get(how["pid"]))
    return out
