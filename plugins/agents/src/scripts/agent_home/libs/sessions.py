"""홈으로 지금 떠 있는 Claude 를 읽는다(meta, state 의 Claude 쪽 재료). 읽기만 한다 — 적는 손은 Claude 자신이다.

근거: Claude Code 가 스스로 적는 등록 파일 <홈>/sessions/<pid>.json
(칸: name, pid, procStart, status, statusUpdatedAt, messagingSocketPath, sessionId, cwd, startedAt …).
강제로 꺼져 남은 낡은 파일은 그 pid 의 프로세스가 살아 있고 시작 시각이 procStart 와 같은지로 거른다.
시작 시각은 Claude 가 적는 것과 같은 방법으로 잰다: 맥은 `LC_ALL=C TZ=UTC ps -o lstart= -p <pid>`,
리눅스는 /proc/<pid>/stat 의 starttime(22번째 칸).
이 에이전트의 것 = 살아 있는 것 가운데 등록의 cwd 가 이 홈의 폴더(--folder, 실제 경로로도 견줌)인 것. 같은 홈을 다른
폴더에서 쓰는 Claude(예: 이 에이전트가 연 다른 작업 경로의 세션)는 건너뛰고 meta 의 others 로만 알린다.
이 폴더의 것이 둘 이상이면 추측하지 않고 멈춘다(작업 경로 하나에 작업 쓰레드 하나).
세션 id 를 주면 살아 있는 것 가운데 sessionId 가 그것인 것만 고른다(폴더는 보지 않는다).
"""
import datetime
import json
import os
import re

from agent_home.libs import config
from libs.errors import Stop
from agent_home.libs.home import check_folder, home_of
from agent_home.libs.records import check_id

# 등록 파일마다: @@FILE <이름>, 내용, @@START, 그 pid 의 시작 시각(죽었으면 빈 줄), @@END
# 목록을 본 뒤 읽기 전에 Claude 가 끝나 파일이 지워졌으면(읽지 못하면) 그 파일은 없는 것으로 넘어간다.
# 맨 앞에 @@REAL <폴더($2)의 실제 경로>(못 풀면 빈 글).
READ = r'''printf '@@REAL %s\n' "$(cd "$2" 2>/dev/null && pwd -P)"
d="$1/sessions"
[ -d "$d" ] || exit 0
for f in "$d"/*.json; do
  [ -f "$f" ] || continue
  b=${f##*/}; pid=${b%.json}
  case "$pid" in ""|*[!0-9]*) continue;; esac
  body=$(cat "$f" 2>/dev/null) || continue
  printf '@@FILE %s\n' "$b"
  printf '%s' "$body"
  printf '\n@@START\n'
  if [ -r "/proc/$pid/stat" ]; then
    sed 's/.*) //' "/proc/$pid/stat" | awk '{print $20}'
  else
    LC_ALL=C TZ=UTC ps -o lstart= -p "$pid" 2>/dev/null
  fi
  printf '\n@@END\n'
done'''

# 대화 기록: <홈>/projects/<폴더 열쇠>/<sessionId>.jsonl — 열쇠를 짐작하지 않고 찾아본다.
TRANSCRIPT = r'''for f in "$1"/projects/*/"$2".jsonl; do [ -f "$f" ] && printf '%s\n' "$f"; done; exit 0'''


def transcripts(runner, home, session_id):
    """그 세션 id 의 대화 기록 경로들(정렬). 폴더 이름(Claude 가 작업 경로를 바꾼 이름)은 짐작하지 않는다."""
    return sorted(runner.ok(["sh", "-c", TRANSCRIPT, "sh", home, session_id]).splitlines())


def transcript(folder, runner, session_id):
    """이을 대화가 있는가: {"home", "id", "found", "path"}. 둘 이상이면 첫 것(정렬 차례)."""
    home = home_of(folder)
    session_id = check_id(session_id)
    paths = transcripts(runner, home, session_id)
    return {"home": home, "id": session_id, "found": bool(paths), "path": paths[0] if paths else None}


def _norm(text):
    return " ".join((text or "").split())


def _parse(out):
    """READ 출력 → [(파일 이름, 등록 내용, 지금 시작 시각)]."""
    found = []
    for block in out.split("@@FILE ")[1:]:
        name, _, rest = block.partition("\n")
        body, _, rest = rest.partition("\n@@START\n")
        start, _, _ = rest.partition("\n@@END")
        try:
            entry = json.loads(body)
        except ValueError:
            raise Stop("등록 파일을 읽지 못했다(JSON 이 아니다): %s" % name.strip())
        if not isinstance(entry, dict):
            raise Stop("등록 파일이 JSON 객체가 아니다: %s" % name.strip())
        found.append((name.strip(), entry, _norm(start)))
    return found


def _clean(path):
    return os.path.normpath(path) if isinstance(path, str) and path.startswith("/") else None


def every(folder, runner):
    """(홈, 이 홈으로 살아 있는 등록 전부 [(파일 이름, 등록, 이 폴더의 것인가)]).
    이 폴더의 것 = 등록의 cwd 가 이 폴더(또는 그 아래)다 — 폴더는 준 경로와 그 기기에서 푼 실제 경로 둘 다로 견준다.
    cwd 가 없는 등록은 가려낼 수 없어 이 폴더의 것으로 친다(건너뛰지 않는다)."""
    folder = check_folder(folder)
    home = home_of(folder)
    roots, alive = _alive(runner, home, folder)
    found = []
    for name, entry in alive:
        cwd = _clean(entry.get("cwd"))
        found.append((name, entry, cwd is None or _under(cwd, roots)))
    return home, found


def _alive(runner, home, folder):
    """(이 폴더의 두 꼴 — 준 경로와 그 기기에서 푼 실제 경로, 그 홈의 살아 있는 등록 [(파일 이름, 등록)]).
    살아 있다 = 그 pid 의 프로세스가 있고 시작 시각이 등록의 procStart 와 같다(강제로 꺼져 남은 낡은 등록을 거른다)."""
    out = runner.ok(["sh", "-c", READ, "sh", home, folder])
    real = _clean(out.split("@@FILE ")[0].partition("@@REAL ")[2].strip())
    roots = [path for path in {os.path.normpath(folder), real} if path]
    alive = [(name, entry) for name, entry, start in _parse(out)
             if start and _norm(str(entry.get("procStart"))) == start]
    return roots, alive


def _under(cwd, roots):
    return any(cwd == root or cwd.startswith(root.rstrip("/") + "/") for root in roots)


def named(home, runner, name, cwd=None):
    """에이전트 홈이 아닌 아무 Claude 홈(절대 경로)에서 등록의 name 이 이것이고 살아 있는 것들 — 플러그인으로 띄우지 않은 세션(윗선)
    찾기. cwd 를 주면 등록의 cwd 가 그 폴더(또는 그 아래 — 준 경로와 그 기기에서 푼 실제 경로 둘 다로 견줌)인 것만(cwd 가 없는 등록은
    뺀다). 홈이나 sessions 폴더가 없으면 빈 목록. [{"pid", "name", "cwd", "socket", "session_id", "status"}] (pid 차례)."""
    if not isinstance(home, str) or not home.startswith("/"):
        raise Stop("--home 은 절대 경로여야 한다: %r" % home)
    if not name:
        raise Stop("--name 이 비었다")
    if cwd is not None and not cwd.startswith("/"):
        raise Stop("--cwd 는 절대 경로여야 한다: %r" % cwd)
    roots, alive = _alive(runner, os.path.normpath(home), cwd or "/")
    rows = []
    for _, entry in alive:
        if entry.get("name") != name:
            continue
        where = _clean(entry.get("cwd"))
        if cwd is not None and (where is None or not _under(where, roots)):
            continue
        rows.append({"pid": entry.get("pid"), "name": entry.get("name"), "cwd": entry.get("cwd"),
                     "socket": entry.get("messagingSocketPath"), "session_id": entry.get("sessionId"),
                     "status": entry.get("status")})
    return sorted(rows, key=lambda row: row["pid"] if isinstance(row["pid"], int) else -1)


def others(found):
    """이 홈을 같이 쓰는 다른 폴더의 살아 있는 Claude — [{"pid", "name", "cwd"}]."""
    return [{"pid": entry.get("pid"), "name": entry.get("name"), "cwd": entry.get("cwd")}
            for _, entry, mine in found if not mine]


def live(folder, runner, session_id=None, found=None):
    """이 에이전트의 살아 있는 등록 하나(또는 None). 세션 id 를 주면 그 sessionId 인 것만(폴더는 보지 않는다).
    주지 않으면 이 폴더에서 도는 것만 후보다 — 같은 홈을 다른 폴더에서 쓰는 Claude 는 이 에이전트의 것이 아니다.
    후보가 둘 이상이면 멈춘다."""
    if session_id is not None:
        session_id = check_id(session_id)
    home, found = found if found is not None else every(folder, runner)
    if session_id is not None:
        alive = [(name, entry) for name, entry, _ in found if entry.get("sessionId") == session_id]
    else:
        alive = [(name, entry) for name, entry, mine in found if mine]
    if len(alive) > 1:
        raise Stop("이 홈으로 이 폴더에서 살아 있는 Claude 가 둘 이상이다(추측하지 않는다): %s"
                   % ", ".join(name for name, _ in alive))
    return home, (alive[0][1] if alive else None)


def _time(ms):
    if not isinstance(ms, (int, float)) or isinstance(ms, bool):
        return None
    return datetime.datetime.fromtimestamp(ms / 1000.0).astimezone().isoformat(timespec="seconds")


def meta(folder, runner, session_id=None):
    seen = every(folder, runner)
    home, entry = live(folder, runner, session_id, seen)
    shared = others(seen[1])
    if entry is None:
        return {"home": home, "running": False, "others": shared}
    session = entry.get("sessionId")
    transcript = None
    if session:
        paths = transcripts(runner, home, session)
        transcript = paths[0] if len(paths) == 1 else None
    return {"home": home, "running": True, "name": entry.get("name"), "pid": entry.get("pid"),
            "started_at": _time(entry.get("startedAt")), "socket": entry.get("messagingSocketPath"),
            "session_id": session, "transcript": transcript, "cwd": _clean(entry.get("cwd")), "others": shared}


def claude_state(entry):
    """등록 하나(또는 None) → Claude 의 상태 {"state", "since", "raw", "waiting_for"}.
    waiting_for: 등록의 waitingFor(확인 창이 떠 있을 때 Claude 가 적는 칸 — 실측 Claude Code 2.1.330: AskUserQuestion 창은
    "input needed", 권한 묻기·붙잡힌 세션 간 글은 "permission prompt", 그냥 쉴 때는 칸이 없다). 글이 아니면 None."""
    if entry is None:
        return {"state": "absent", "since": None, "raw": None, "waiting_for": None}
    raw = entry.get("status")
    table = config.status_map()
    ours = table.get(raw, "unknown") if isinstance(raw, str) else "unknown"
    waiting_for = entry.get("waitingFor")
    return {"state": ours, "since": _time(entry.get("statusUpdatedAt")), "raw": raw,
            "waiting_for": waiting_for if isinstance(waiting_for, str) else None}


# 대화 기록 끝 몇 줄 — 답 없는 도구 부름을 찾는다(사이에 끼는 tools-used·data-flow-records 같은 줄을 넘을 만큼).
TAIL_LINES = 12
TAIL = r'''for f in "$1"/projects/*/"$2".jsonl; do [ -f "$f" ] && { tail -n "$3" "$f"; exit 0; }; done; exit 0'''


def _tools(row):
    """대화 기록 한 줄 → (도구 부름 이름들, 도구 답이 있는가)."""
    message = row.get("message") if isinstance(row, dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, list):
        return [], False
    calls = [c.get("name") for c in content if isinstance(c, dict) and c.get("type") == "tool_use"]
    answered = any(isinstance(c, dict) and c.get("type") == "tool_result" for c in content)
    return [name for name in calls if isinstance(name, str)], answered


def open_tool(folder, runner, session_id):
    """대화 기록 끝에 아직 답(tool_result)이 없는 도구 부름이 있으면 그 이름: {"home", "id", "tool"}.
    끝에서부터 보아 도구 부름이나 도구 답이 든 첫 줄이 부름이면 그 마지막 도구, 답이거나 둘 다 없으면 None.
    실측(Claude Code 2.1.330): AskUserQuestion 창·권한 묻기 창이 떠 있는 동안 기록 끝은 그 도구의 tool_use 다(창이 무슨 도구 때문인지).
    깨진 줄(쓰는 중)은 건너뛴다. 대화 기록이 없으면 None. 읽기만 한다."""
    home = home_of(folder)
    session_id = check_id(session_id)
    out = runner.ok(["sh", "-c", TAIL, "sh", home, session_id, str(TAIL_LINES)])
    tool = None
    for line in reversed(out.splitlines()):
        try:
            row = json.loads(line)
        except ValueError:
            continue
        calls, answered = _tools(row)
        if answered:
            break
        if calls:
            tool = calls[-1]
            break
    return {"home": home, "id": session_id, "tool": tool}


# 그 세션 안에서 아직 도는 일 — 세션을 내리면 함께 죽는 것(교대·다시 띄우기가 미룰 근거).
# 실측(Claude Code 2.1.336, macOS):
#  ① 백그라운드 셸(Bash run_in_background — 하위 에이전트가 띄운 것도)은 그 Claude 프로세스의 직계 자식이고, 명령 줄에 셸 스냅숏
#     자리(<홈>/shell-snapshots/snapshot-…)가 든다. 다른 직계 자식(caffeinate·MCP 서버)은 그 표지가 없다. nohup … & 으로 떼어 낸
#     것은 부모가 1 로 넘어가 세지 않는다(세션을 내려도 산다).
#  ② 하위 에이전트는 같은 프로세스 안에서 돈다 — 프로세스로는 못 본다. 띄울 때 <홈>/projects/<열쇠>/<세션>/subagents/
#     agent-<id>.meta.json 을 쓰고 끝나면 "finished": true 를 더한다. 옛 프로세스에서 죽은 것은 끝내 붙지 않으므로, 그 프로세스가
#     뜬 뒤(등록의 startedAt) 쓰인 것만 센다.
#  ③ 셸의 자리(cwd)와 출력 파일(표준 출력 — 진짜는 <임시>/tasks/<id>.output)은 lsof(macOS)나 /proc(리눅스)로 읽는다 — 죽인 일을 다시
#     걸 재료(flow 가 다시 뜬 세션에 넘긴다). 못 읽으면 빈다.
# 출력: @@SHELL <pid> <명령 줄>, @@CWD <pid> <자리>, @@OUT <pid> <출력 자리> 줄들, 하위 에이전트마다 @@AGENT <파일 이름>, 내용, @@END.
WORK = r'''pid=$2; since=$4
shells=$(ps -A -ww -o pid= -o ppid= -o args= 2>/dev/null | awk -v p="$pid" '$2 == p && index($0, "shell-snapshots/snapshot-") { c = $1; $1 = ""; $2 = ""; sub(/^ +/, ""); print "@@SHELL " c " " $0 }')
[ -n "$shells" ] && printf '%s\n' "$shells"
for c in $(printf '%s\n' "$shells" | awk '{ print $2 }'); do
  if [ -d "/proc/$c" ]; then
    w=$(readlink "/proc/$c/cwd" 2>/dev/null) && printf '@@CWD %s %s\n' "$c" "$w"
    o=$(readlink "/proc/$c/fd/1" 2>/dev/null) && printf '@@OUT %s %s\n' "$c" "$o"
  else
    l=$(command -v lsof 2>/dev/null || echo /usr/sbin/lsof)
    "$l" -a -p "$c" -d cwd,1 -Fn 2>/dev/null | awk -v c="$c" '/^f/ { f = substr($0, 2) } /^n/ { if (f == "cwd") print "@@CWD " c " " substr($0, 2); else if (f == "1") print "@@OUT " c " " substr($0, 2) }'
  fi
done
for f in "$1"/projects/*/"$3"/subagents/*.meta.json; do
  [ -f "$f" ] || continue
  grep -q '"finished"[[:space:]]*:[[:space:]]*true' "$f" && continue
  m=$(stat -c %Y "$f" 2>/dev/null || stat -f %m "$f" 2>/dev/null) || continue
  [ "$m" -ge "$since" ] 2>/dev/null || continue
  body=$(cat "$f" 2>/dev/null) || continue
  printf '@@AGENT %s\n%s\n@@END\n' "${f##*/}" "$body"
done
exit 0'''
SHOWN = 120  # 명령 줄을 보일 길이


def _inner(line):
    """백그라운드 셸의 명령 줄 → 사람이 돌린 명령(Claude 가 감싼 eval '<명령>' 의 안쪽), 자르지 않는다."""
    inner = re.search(r"eval '(.*)' < /dev/null", line) or re.search(r"eval '(.*?)'", line)
    return (inner.group(1).replace("'\\''", "'") if inner else line).strip()


def _shown(line):
    """백그라운드 셸의 명령 줄 → 사람이 알아볼 몫(_inner), SHOWN 자까지."""
    text = _inner(line)
    return text if len(text) <= SHOWN else text[:SHOWN - 1] + "…"


def _file(path):
    """출력 자리로 칠 것 — 절대 경로이고 장치(/dev/…)가 아닌 것만(파이프·소켓·/dev/null 은 None)."""
    path = (path or "").strip()
    return path if path.startswith("/") and not path.startswith("/dev/") else None


def work(folder, runner, session_id):
    """그 세션 안에서 아직 도는 일: {"home", "id", "running", "shells": [{"pid", "command", "full", "cwd", "output"}],
    "agents": [{"id", "description"}]}. command 는 SHOWN 자로 줄인 것, full 은 자르지 않은 명령, cwd·output 은 그 셸의 자리와
    출력 파일(못 읽으면 None).
    살아 있지 않으면 running false 와 빈 목록(내려도 죽을 것이 없다). 읽기만 한다."""
    home, entry = live(folder, runner, session_id)
    session_id = check_id(session_id)
    out = {"home": home, "id": session_id, "running": entry is not None, "shells": [], "agents": []}
    if entry is None:
        return out
    started = entry.get("startedAt")
    since = int(started / 1000) if isinstance(started, (int, float)) and not isinstance(started, bool) else 0
    text = runner.ok(["sh", "-c", WORK, "sh", home, str(entry.get("pid")), session_id, str(since)])
    where = {}
    for line in text.splitlines():
        for tag, key in (("@@CWD ", "cwd"), ("@@OUT ", "output")):
            if line.startswith(tag):
                pid, _, path = line[len(tag):].partition(" ")
                where.setdefault(pid, {})[key] = path.strip() or None
    for line in text.splitlines():
        if line.startswith("@@SHELL "):
            pid, _, command = line[len("@@SHELL "):].partition(" ")
            seen = where.get(pid, {})
            out["shells"].append({"pid": int(pid) if pid.isdigit() else pid, "command": _shown(command),
                                  "full": _inner(command), "cwd": seen.get("cwd"), "output": _file(seen.get("output"))})
    for block in text.split("@@AGENT ")[1:]:
        name, _, rest = block.partition("\n")
        body, _, _ = rest.partition("\n@@END")
        try:
            row = json.loads(body)
        except ValueError:
            row = {}  # 쓰는 중 — 이름만으로 센다
        name = name.strip()
        agent_id = name[len("agent-"):] if name.startswith("agent-") else name
        agent_id = agent_id[:-len(".meta.json")] if agent_id.endswith(".meta.json") else agent_id
        description = row.get("description") if isinstance(row, dict) else None
        out["agents"].append({"id": agent_id, "description": description if isinstance(description, str) else None})
    return out
