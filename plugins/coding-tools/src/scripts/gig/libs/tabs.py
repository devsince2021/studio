"""터미널 프리셋(플러그인 src/presets/terminals.json) — 여는 것·닫는 것·화면 읽기(read, 있을 때만)·탭을 열 수 있게 준비(prepare,
있을 때만)뿐이다. 탭에 글을 쳐 넣는 명령은 두지 않는다. 띄우는 명령은 탭을 만들 때 여는 argv 의 {command} 로만 넘긴다.
시험용 파일은 환경 변수 CODING_TOOLS_GIG_TERMINALS_FILE.

tty: 손잡이로 그 탭의 tty 를 묻는 argv({handle}) 또는 null — 표준 출력 첫 줄이 /dev/… 경로, 빈 출력이면 탭이 이미 없다. 긱 탭을
닫기 전에 셸만 남았는지 볼 때, 부르는 쪽이 tty 를 건네지 못했을 때만 쓴다(close_checked). 없으면 그 탭은 볼 수 없어 닫지 않는다.

prepare: {"check": argv, "register": [argv, …], "notice": 글} 또는 null — 그 저장소에서 탭을 열 수 있게 하는 단계(orca 는 등록된
저장소에서만 탭을 연다). {root} 는 본 저장소 자리(준 자리가 든 git 저장소의 본 작업 경로 — 긱 작업 경로를 주어도 본 저장소).
check 가 종료 0 이면 이미 준비됨 — 아무것도 안 한다(이미 등록된 저장소의 설정을 바꾸지 않는다). 아니면 register 를 차례로 돌리고
notice 를 알린다. 하나라도 실패하면 멈춘다(탭을 열기 전에).

터미널 명령은 모두 시간 한계(CODING_TOOLS_GIG_TERMINAL_SECONDS) 안에서 돈다 — 넘기면 프로세스 묶음째 끊는다(멎은 터미널이 긱
띄우기·닫기를 붙잡지 않게).

alive: {"check": argv, "path": [JSON 길], "equals": 값, "errors": [글, …], "fallback": 프리셋 이름} 또는 없음 — 그 터미널이
살아 있는지 묻는 법(짧은 한계 CODING_TOOLS_GIG_ALIVE_SECONDS). 탭을 열 차례(prepare·open_tab)에 죽었거나, 여는 명령이 시간
한계를 넘기거나 실패(종료 0 아님)한 출력에 errors 의 글(orca: runtime_timeout·runtime_unavailable)이 있으면 fallback(detached —
분리된 pty)으로 연다(성공한 출력은 보지 않는다). 멎은 것을 새로 알았을 때만 ptyhost 자리에 down.<이름> 표지를 남겨
CODING_TOOLS_GIG_DOWN_SECONDS 동안은 묻지 않고 죽은 것으로 본다(표지가 새것이라 죽은 것으로 본 때는 다시 찍지 않는다).
닫기는 기록된 프리셋 그대로 하되, 그 터미널이 죽었으면 부르지 않고 알린다.
back: 이 프리셋으로 열 차례에 그 이름의 프리셋이 살아 있으면 그쪽으로 연다(detached → orca).
notice: 이 프리셋으로 연 뒤 알릴 글({handle}). {ptyhost} 는 읽을 때 이 플러그인의 src/scripts/libs/ptyhost.py 절대 경로로 바뀐다."""
import json
import os
import shlex
import shutil
import subprocess
import time
import uuid

from libs import tuning
from libs.errors import Stop
from libs import at, paths, ptyhost

ENV = "CODING_TOOLS_GIG_TERMINALS_FILE"
KEYS = ("tool", "open", "handle", "close", "gone")
PTYHOST = os.path.join(paths.SRC, "scripts", "libs", "ptyhost.py")
TERMINAL = "CODING_TOOLS_GIG_TERMINAL_SECONDS"
ALIVE = "CODING_TOOLS_GIG_ALIVE_SECONDS"
DOWN = "CODING_TOOLS_GIG_DOWN_SECONDS"
TIMED_OUT = 124
TIMEOUT_MARK = "runner_timeout"


class Down(Stop):
    """터미널이 멎었다(시간 한계를 넘김·멎음 글) — 프리셋에 fallback 이 있으면 그리로 넘어간다."""


def _filled(value):
    if isinstance(value, str):
        return value.replace("{ptyhost}", PTYHOST)
    if isinstance(value, list):
        return [_filled(v) for v in value]
    if isinstance(value, dict):
        return dict((k, _filled(v)) for k, v in value.items())
    return value


def _run(argv, seconds=None):
    """(종료 코드, 표준 출력, 표준 오류) — seconds(기본 TERMINAL) 안에 끝나지 않으면 프로세스 묶음째 끊고(libs.at) TIMED_OUT."""
    seconds = tuning.seconds(TERMINAL) if seconds is None else seconds
    try:
        done = at.LOCAL.run(argv, timeout=seconds)
    except Stop as stop:
        if "시간 한계" in str(stop):
            return TIMED_OUT, "", "%s: %s" % (TIMEOUT_MARK, stop)
        return 127, "", str(stop)
    return done.returncode, done.stdout, done.stderr


def is_down(p, code, out, err):
    """그 결과가 터미널이 멎었다는 뜻인가 — 시간 한계로 끊었거나(TIMED_OUT 와 TIMEOUT_MARK — 명령 자신의 종료 124 와 가른다),
    실패(종료 0 아님)한 출력에 alive.errors 의 글. 성공한 출력은 보지 않는다(목록·화면 읽기에 탭 화면 글이 실려 올 수 있다)."""
    how = p.get("alive")
    if not how or code == 0:
        return False
    if code == TIMED_OUT and TIMEOUT_MARK in (err or ""):
        return True
    return any(word in (out or "") + (err or "") for word in how.get("errors") or [])


def can_fall(p):
    return bool((p.get("alive") or {}).get("fallback"))


def _down_file(name):
    return os.path.join(ptyhost.root(), "down." + name)


def mark_down(name):
    try:
        os.makedirs(ptyhost.root(), mode=0o700, exist_ok=True)
        open(_down_file(name), "w").close()
    except OSError:
        pass


def alive(name, p):
    """그 프리셋의 터미널이 살아 있나. alive 가 없으면 참. 도구가 없거나·멎음 표지가 DOWN 초 안이거나·check 가 ALIVE 초 안에
    답하지 않거나 답이 equals 가 아니면 거짓. 표지는 check 로 멎은 것을 새로 알았을 때만 남긴다(도구 없음·표지 새것은 남기지 않는다)."""
    how = p.get("alive")
    if not how:
        return True
    if shutil.which(p["tool"]) is None:
        return False
    f = _down_file(name)
    if os.path.isfile(f) and time.time() - os.path.getmtime(f) < tuning.seconds(DOWN):
        return False
    code, out, _ = _run(how["check"], tuning.seconds(ALIVE))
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
        mark_down(name)
    return ok


def fall(name, p, why, mark=True):
    """멎은 터미널(name)의 fallback 프리셋으로 — (이름, 프리셋, 알림). mark 면 표지를 남긴다 — 터미널 명령에서 멎은 것을 새로
    알았을 때(Down). alive 가 거짓이라 넘어갈 때(pick)는 남기지 않는다 — alive 가 이미 남겼거나 표지가 새것이라 거짓이었다.
    다시 찍으면 띄우기가 이어지는 동안 표지가 늘 새것이라 돌아온 터미널을 다시 묻지 않는다."""
    if mark:
        mark_down(name)
    other, found = preset(p["alive"]["fallback"])
    return other, found, ["터미널 %s 가 %s — %s 로 연다(그 터미널 없이 돈다)" % (name, why, other)]


def pick(name):
    """탭을 열 차례의 프리셋: (이름, 프리셋, 알림). 죽은 터미널이면 그 fallback, back 이 살아 있으면 그쪽, 아니면 그대로."""
    name, p = preset(name)
    if can_fall(p) and not alive(name, p):
        return fall(name, p, "응답하지 않는다", mark=False)
    if p.get("back"):
        other, found = preset(p["back"])
        if alive(other, found):
            return other, found, []
    return name, p, []


def notice(p, handle):
    text = p.get("notice")
    return [fill([text], handle=handle)[0]] if text else []


def preset(name):
    with open(os.environ.get(ENV) or os.path.join(paths.PRESETS_DIR, "terminals.json"), encoding="utf-8") as f:
        conf = json.load(f)
    name = name or conf["default"]
    found = conf["presets"].get(name)
    if found is None:
        raise Stop("모르는 터미널 프리셋이다: %s (있는 것: %s)" % (name, ", ".join(sorted(conf["presets"]))))
    missing = [k for k in KEYS if k not in found]
    if missing:
        raise Stop("터미널 프리셋 %s 에 빠진 열쇠: %s" % (name, ", ".join(missing)))
    return name, _filled(found)


def fill(argv, **values):
    out = []
    for arg in argv:
        for key, value in values.items():
            arg = arg.replace("{%s}" % key, value)
        out.append(arg)
    return out


def main_root(path):
    """path 가 든 git 저장소의 본 작업 경로(공용 git 자리의 부모). git 작업 경로가 아니면 멈춘다."""
    done = subprocess.run(["git", "-C", path, "rev-parse", "--path-format=absolute", "--git-common-dir"],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    common = done.stdout.strip()
    if done.returncode != 0 or not common:
        raise Stop("탭을 열 수 있게 준비하지 못했다 — git 작업 경로가 아니다: %s" % path)
    common = os.path.realpath(common)
    return os.path.dirname(common) if os.path.basename(common) == ".git" else common


def prepare(name, path):
    """그 저장소에서 탭을 열 수 있게 준비한다(프리셋의 prepare). 돌려주는 것: {terminal, root, prepared, notices} —
    prepared 는 none(준비 단계가 없는 프리셋)·present(이미 됨)·registered(이번에 함). 터미널이 멎었으면(alive) fallback
    프리셋으로 넘어가 그 준비를 돈다(terminal 이 바뀐다 — 부르는 쪽은 그 이름으로 연다). 실패하면 멈춘다."""
    name, p, notes = pick(name)
    try:
        return _prepare(name, p, path, notes)
    except Down as down:
        name, p, more = fall(name, p, "멎었다(%s)" % str(down)[:200])
        return _prepare(name, p, path, notes + more)


def _prepare(name, p, path, notes):
    steps = p.get("prepare")
    if not steps:
        return {"terminal": name, "root": None, "prepared": "none", "notices": notes}
    if shutil.which(p["tool"]) is None:
        raise Stop("이 기기에는 %s 가 없다" % p["tool"])
    root = main_root(path)
    code, out, err = _run(fill(steps["check"], root=root))
    if is_down(p, code, out, err):
        raise Down(err.strip() or out.strip())
    if code == 0:
        return {"terminal": name, "root": root, "prepared": "present", "notices": notes}
    for argv in steps.get("register") or []:
        code, out, err = _run(fill(argv, root=root))
        if is_down(p, code, out, err):
            raise Down(err.strip() or out.strip())
        if code != 0:
            raise Stop("탭을 열 수 있게 준비하지 못했다(%s, %s, 종료 코드 %d): %s"
                       % (name, root, code, (err.strip() or out.strip())[:500]))
    text = steps.get("notice")
    return {"terminal": name, "root": root, "prepared": "registered",
            "notices": notes + ([fill([text], root=root)[0]] if text else [])}


def open_tab(name, folder, title, command, once=None):
    """탭을 연다: (프리셋 이름, 손잡이, 알림). 열 프리셋은 pick 으로 고른다(멎은 터미널이면 fallback, back 이 살아 있으면 그쪽).
    여는 명령이 시간 한계를 넘기거나 멎음 글을 내면 fallback 으로 다시 연다. once(한 줄의 한 번 잠금 칸 — launch.command_line)를
    주면 다시 열기 전에 그 칸을 이쪽이 먼저 잡는다 — 멎은 터미널 쪽에 늦게 뜬 탭은 잡힌 칸을 보고 끝나고, 다시 여는 탭은 새 칸으로
    돈다(늦은 탭이 이겨 기록되지 않은 탭에서 긱이 도는 일이 없게). 칸을 이미 남이 잡았으면 멎은 쪽 탭이 이미 긱을 띄운 것이라
    다시 열지 않고 멈춘다.
    프리셋의 retry 글(orca: selector_not_found — 새로 만든 작업 경로를 터미널 쪽이 아직 모름)로 실패하면
    조절 값 CODING_TOOLS_GIG_OPEN_RETRY_SECONDS 까지 CODING_TOOLS_GIG_OPEN_RETRY_STEP_SECONDS 간격으로 다시 시도한다(다른 실패는 다시 시도하지
    않는다). 그래도 안 되면 "아직 모른다 — 다시 부르면 이어 연다"를 까닭에 적고 멈춘다(실패한 열기는 탭을 남기지 않는다)."""
    name, p, notes = pick(name)
    try:
        handle = _open(name, p, folder, title, command)
    except Down as down:
        name, p, more = fall(name, p, "멎었다(%s)" % str(down)[:200])
        notes = notes + more
        command = _reclaim(once, command)
        handle = _open(name, p, folder, title, command)
    return name, handle, notes + notice(p, handle)


def _reclaim(once, command):
    """다시 열 한 줄 — 옛 한 번 잠금 칸(once)을 이쪽이 잡고 한 줄의 칸을 새 칸으로 바꾼다. once 가 없으면 그대로."""
    if not once:
        return command
    try:
        os.mkdir(once)
    except FileExistsError:
        raise Stop("멎은 터미널 쪽 탭이 이미 긱을 띄웠다(한 번 잠금 %s 이 잡혔다) — 다시 열지 않는다. 그 터미널이 돌아오면 그 탭을 본다"
                   % once)
    fresh = os.path.join(os.path.dirname(once), uuid.uuid4().hex)
    quoted = shlex.quote(once)
    if command.count(quoted) != 1:
        raise Stop("한 줄에서 한 번 잠금 칸을 찾지 못했다: %s" % once)
    return command.replace(quoted, shlex.quote(fresh))


def _open(name, p, folder, title, command):
    if shutil.which(p["tool"]) is None:
        if can_fall(p):
            raise Down("이 기기에는 %s 가 없다" % p["tool"])
        raise Stop("이 기기에는 %s 가 없다" % p["tool"])
    argv = fill(p["open"], folder=folder, title=title, command=command)
    tries = tuning.tries("CODING_TOOLS_GIG_OPEN_RETRY_SECONDS", "CODING_TOOLS_GIG_OPEN_RETRY_STEP_SECONDS") if p.get("retry") else 0
    attempts = 1
    while True:
        code, out, err = _run(argv)
        if is_down(p, code, out, err):
            raise Down((err.strip() or out.strip())[:300])
        if code == 0 or attempts > tries or p["retry"] not in (out + err):
            break
        attempts += 1
        time.sleep(tuning.seconds("CODING_TOOLS_GIG_OPEN_RETRY_STEP_SECONDS"))
    if code != 0:
        output = (err.strip() or out.strip())[:500]
        if p.get("retry") and p["retry"] in (out + err):
            raise Stop("%s 로 탭을 열지 못했다 — 터미널이 그 작업 경로(%s)를 아직 모른다(출력에 '%s', %g초 동안 %d번 시도). "
                       "탭은 남지 않았다 — 조금 뒤 같은 띄우기를 다시 부르면 이어 연다(coding-job 이면 같은 명령): %s"
                       % (name, folder, p["retry"], tuning.seconds("CODING_TOOLS_GIG_OPEN_RETRY_SECONDS"), attempts, output))
        raise Stop("%s 로 탭을 열지 못했다(종료 코드 %d, %d번 시도): %s" % (name, code, attempts, output))
    how = p["handle"]
    handle = None
    if how.get("from") == "stdout":
        handle = out.strip()
    else:
        try:
            handle = json.loads(out)
            for key in how["path"]:
                handle = handle[key]
        except (ValueError, KeyError, TypeError, IndexError):
            handle = None
    if not isinstance(handle, str) or not handle:
        raise Stop("탭 손잡이를 얻지 못했다(탭은 떴을 수 있다): %s" % out.strip()[:500])
    return handle


def close_tab(name, handle):
    """기록된 프리셋으로 닫는다. 그 터미널이 멎었으면(alive) 부르지 않고 멈춘다 — 부르는 쪽이 알림으로 돌린다."""
    name, p = preset(name)
    if can_fall(p) and not alive(name, p):
        raise Stop("터미널 %s 가 응답하지 않아 탭 %s 을 닫지 않았다 — 터미널이 돌아오면 손으로 닫는다" % (name, handle))
    code, out, err = _run(fill(p["close"], handle=handle))
    if code == 0:
        return {"terminal": name, "handle": handle, "closed": True, "gone": False}
    if p.get("gone") and p["gone"] in (out + err):
        return {"terminal": name, "handle": handle, "closed": True, "gone": True}
    raise Stop("탭을 닫지 못했다: %s" % (err.strip() or out.strip())[:500])


# ── 탭에 셸만 남았나(닫기 전 확인) ─────────────────────────────────────────
# 터미널과 무관하게 OS 로 본다: 그 탭의 tty 에 붙은 프로세스(좀비 빼고)가 모두 맨 셸이면 셸만 남은 것. tty 는 부르는 쪽이 건넨 것
# (긱을 띄울 때·내릴 때 그 claude 프로세스의 tty — tty_of_pid)부터, 없으면 프리셋의 tty 동작({handle} → 표준 출력 첫 줄 /dev/…, 빈
# 출력은 탭이 이미 없음). 둘 다 없으면 볼 수 없어 닫지 않는다.
SHELLS = ("sh", "bash", "zsh", "dash", "fish", "ksh", "mksh", "tcsh", "csh")
WRAPPERS = ("login",)
KEPT_BUSY = "탭 %s 에 아직 도는 것이 있어 닫지 않았다(%s) — 끝난 뒤 손으로 닫는다"
KEPT_UNKNOWN = "탭 %s 은 셸만 남았는지 확인할 수 없어 닫지 않았다(%s) — 셸만 남았으면 닫아도 된다"
NO_WAY = "이 터미널은 셸만 남았는지 물을 길이 없다"


def tty_of_pid(pid):
    """그 프로세스의 제어 터미널 경로(/dev/…), 없으면 None."""
    if not isinstance(pid, int) or pid <= 1:
        return None
    done = subprocess.run(["ps", "-o", "tty=", "-p", str(pid)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True)
    value = done.stdout.strip()
    if done.returncode != 0 or not value or value.startswith("?") or not all(c.isalnum() or c in "/._-" for c in value):
        return None
    return value if value.startswith("/dev/") else "/dev/" + value


def _bare(args):
    words = args.split()
    if not words:
        return True
    first = os.path.basename(words[0].lstrip("-"))
    if first in WRAPPERS:
        return True
    return first in SHELLS and all(word.startswith("-") for word in words[1:])


def _on_tty(tty):
    """(판정, 자세히): shell(맨 셸만 — 아무것도 없거나 tty 장치가 없어도) · busy(맨 셸이 아닌 명령 줄 목록)."""
    if not os.path.exists(tty):
        return "shell", None
    done = subprocess.run(["ps", "-ww", "-o", "stat=,args=", "-t", tty[len("/dev/"):] if tty.startswith("/dev/") else tty],
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    others = []
    for row in done.stdout.splitlines():
        parts = row.strip().split(None, 1)
        if not parts or parts[0].startswith("Z"):
            continue
        args = parts[1] if len(parts) > 1 else ""
        if not _bare(args):
            others.append(args.strip())
    return ("busy", others) if others else ("shell", None)


def ask_tty(name, handle):
    """프리셋의 tty 동작으로 그 탭의 tty: (경로, None) · ("", None)(이미 없음) · (None, 까닭 또는 None — 동작 없음)."""
    _, p = preset(name)
    argv = p.get("tty")
    if not argv:
        return None, None
    code, out, err = _run(fill(argv, handle=handle))
    if code != 0:
        return None, "탭의 tty 를 묻지 못했다(종료 코드 %d): %s" % (code, (err.strip() or out.strip())[:200])
    first = (out.strip().splitlines() or [""])[0].strip()
    if not first:
        return "", None
    if not first.startswith("/dev/"):
        return None, "탭의 tty 를 알아보지 못했다: %r" % first[:100]
    return first, None


def quiet(name, handle, tty=None, settle=0.0):
    """그 탭에 셸만 남았나: (판정, 자세히) — shell·busy·gone·unknown. settle 초 안에서는 busy 가 풀리길 다시 본다(방금 내린 긱의
    자식이 사라지는 틈)."""
    if not tty:
        tty, why = ask_tty(name, handle)
        if tty == "":
            return "gone", None
        if tty is None:
            return "unknown", why
    verdict, detail = _on_tty(tty)
    deadline = time.time() + settle
    while verdict == "busy" and time.time() < deadline:
        time.sleep(tuning.seconds("CODING_TOOLS_GIG_POLL_SECONDS"))
        verdict, detail = _on_tty(tty)
    return verdict, detail


def close_checked(name, handle, tty=None, settle=0.0):
    """기록에 있는 긱 탭 하나를 셸만 남았을 때만 닫는다. 도는 것이 있음·볼 수 없음·닫기 실패는 멈추지 않고 notices 로, 이미 없는
    것은 조용히 건너뛴다. {"terminal", "handle", "closed", "gone", "kept": None|busy|unknown, "notices"}."""
    name, _ = preset(name)
    out = {"terminal": name, "handle": handle, "closed": False, "gone": False, "kept": None, "notices": []}
    verdict, detail = quiet(name, handle, tty, settle)
    if verdict == "gone":
        out["gone"] = True
        return out
    if verdict == "busy":
        out["kept"] = "busy"
        out["notices"].append(KEPT_BUSY % (handle, ", ".join(detail[:3])))
        return out
    if verdict == "unknown":
        out["kept"] = "unknown"
        out["notices"].append(KEPT_UNKNOWN % (handle, detail or NO_WAY))
        return out
    try:
        out.update(close_tab(name, handle))
    except Stop as stop:
        out["notices"].append("탭 %s 을 닫지 못했다: %s" % (handle, stop))
    return out


def can_read(name):
    """그 프리셋에 화면 읽기(read)가 있나."""
    return bool(preset(name)[1].get("read"))


def read_tab(name, handle):
    """탭 화면 글(읽기만). 프리셋에 read 가 없거나 읽지 못하면 None."""
    name, p = preset(name)
    if not p.get("read"):
        return None
    code, out, _ = _run(fill(p["read"], handle=handle))
    if code != 0:
        return None
    return out
