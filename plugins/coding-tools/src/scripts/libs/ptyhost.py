#!/usr/bin/env python3
"""분리된 pty(ptyhost) — 터미널 앱(Orca 등) 없이 명령을 제 pty 에서 백그라운드로 돌린다. 보기는 나중에 붙어서(attach) 한다.

터미널 프리셋 "detached" 가 이 파일을 `python3 <이 파일> …` 로 부른다(표준 라이브러리만 — 다른 모듈을 읽지 않는다).
까닭: 탭을 터미널 앱에 맡기면 앱이 멎을 때(Orca runtime_timeout) 띄우기·이어 띄우기가 같이 멎고, 앱이 pty 를 비워 주지 않으면
그 안의 Claude 도 출력에 막혀 멈춘다. 여기서는 pty 를 늘 이 호스트가 비우므로(보는 쪽이 없어도·느려도) 세션이 앱에 매이지 않는다.

    open --cwd <폴더> --title <이름> --command <셸 한 줄>   자리를 만들고 떼어 낸 호스트를 띄운다 — 준비되면 손잡이(자리 경로) 한 줄
    close <손잡이>    호스트를 끝낸다(그 pty 의 프로세스 묶음에 HUP) — 이미 없으면 자리를 걷고 pty_gone 을 내고 종료 1
    tty <손잡이>      그 pty 의 tty 경로(호스트가 없으면 빈 줄)
    read <손잡이>     최근 출력의 끝(제어 글자를 뺀 글) — 없으면 종료 1
    attach <손잡이>   지금 터미널을 그 pty 에 붙인다(보기·입력). 떼기는 Ctrl-]
    list              자리들(손잡이·이름·살아 있나)
    prune             죽은 자리(호스트가 없다 — 재부팅·강제 종료 뒤 남은 것)를 걷는다. open 도 열기 전에 오래된 죽은 자리를 걷는다

자리: 환경 변수 STUDIO_PTY_DIR(없으면 ~/.cache/studio-pty) 아래 <12자 16진>/ — pid(호스트)·child(명령)·tty·title·log·sock,
그리고 boot(띄운 때의 부팅 표지)·stamp·childstamp(호스트·명령 프로세스의 시작 시각). 살았나는 pid 가 살아 있고 부팅 표지와 시작
시각이 적은 것과 같을 때만 참이다 — 재부팅 뒤 같은 pid 를 받은 엉뚱한 프로세스에 신호를 보내지 않게.
소켓은 자리 안에서 상대 이름으로 잇는다(유닉스 소켓 경로 길이 한계 약 104바이트를 피하려고). log 는 LOG_CAP 을 넘으면 끝 KEEP 만 남긴다.
명령의 환경은 부른 쪽 환경에서 CLAUDE*·ANTHROPIC_*·STUDIO_*·ORCA_* 와 터미널 표지(TMUX·TERM_PROGRAM 등 SCRUB_NAMES)를 뺀 것
(부른 세션의 표지·토큰·훅 자리가 새 세션에 새지 않게 — 새지 않으면 자식의 훅 보고가 부른 쪽 탭에 붙는다. Orca 탭도 앱의 환경에서
시작한다). TERM 은 xterm-256color. 부른 쪽 파이썬이 무시로 둔 신호(SIGPIPE 등)는 명령에 기본 동작으로 돌려준다.
붙은 쪽이 보낸 첫 줄 "<행> <열>" 로 창 크기를 맞춘다.

이 파일은 coding-tools(정본)과 agents 에 같은 글로 둔다(.agents/tools/structure.py 의 COPIES).
"""
import errno
import fcntl
import os
import re
import select
import signal
import socket
import struct
import sys
import termios
import time
import uuid

ROOT_ENV = "STUDIO_PTY_DIR"
NAME = re.compile(r"^[0-9a-f]{12}$")
FILES = ("pid", "child", "tty", "title", "log", "sock", "error", "boot", "stamp", "childstamp")
LOG_CAP = 1 << 20
KEEP = 256 * 1024
TAIL = 64 * 1024
OUT_CAP = 1 << 20
ROWS, COLS = 50, 200
READY_SECONDS = 5.0
CLOSE_SECONDS = 3.0
SCRUB = ("CLAUDE", "ANTHROPIC_", "STUDIO_", "ORCA_")
# 부른 쪽 터미널의 표지 — 분리된 pty 는 그 터미널이 아니다
SCRUB_NAMES = ("TMUX", "TMUX_PANE", "STY", "WINDOW", "TERM_PROGRAM", "TERM_PROGRAM_VERSION", "TERM_SESSION_ID",
               "ITERM_SESSION_ID", "ITERM_PROFILE", "LC_TERMINAL", "LC_TERMINAL_VERSION", "WEZTERM_PANE",
               "WEZTERM_UNIX_SOCKET", "KITTY_WINDOW_ID", "KITTY_PID", "KITTY_LISTEN_ON", "ALACRITTY_WINDOW_ID",
               "ALACRITTY_SOCKET", "VSCODE_INJECTION", "VTE_VERSION", "WT_SESSION")
# 명령에 기본 동작으로 돌려줄 신호(파이썬은 SIGPIPE·SIGXFSZ 를 무시로 두고, 무시는 exec 너머 물려간다 — `yes | head -1` 이 깨진다)
RESET = ("SIGPIPE", "SIGXFSZ", "SIGHUP", "SIGINT", "SIGQUIT", "SIGTERM")
DRAIN_SECONDS = 2.0  # 명령이 끝난 뒤 남은 출력을 비우는 상한(손자가 pty 를 쥐고 계속 쓰면 끝없이 돈다)
PRUNE_AGE = 60.0  # open 이 걷는 죽은 자리의 나이 하한(막 만드는 중인 자리를 걷지 않게)
DETACH = b"\x1d"  # Ctrl-]


def root():
    return os.environ.get(ROOT_ENV) or os.path.join(os.path.expanduser("~"), ".cache", "studio-pty")


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().strip()
    except OSError:
        return ""


def _write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


_BOOT = []


def _boot():
    """이 부팅의 표지(리눅스 boot_id, 맥 kern.bootsessionuuid) — 모르면 빈 글.
    kern.boottime 은 쓰지 않는다 — 시계를 맞추면(잠자기 뒤 NTP 등) 그만큼 옮겨져 산 호스트를 죽은 것으로 본다."""
    if not _BOOT:
        text = _read("/proc/sys/kernel/random/boot_id")
        if not text:
            try:
                import subprocess
                text = subprocess.run(["sysctl", "-n", "kern.bootsessionuuid"], stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL, universal_newlines=True, timeout=5).stdout.strip()
            except Exception:
                text = ""
        _BOOT.append(text)
    return _BOOT[0]


def _started(pid):
    """그 프로세스의 시작 표지 — 리눅스는 /proc/<pid>/stat 의 starttime(부팅 뒤 틱, 시계를 맞춰도 그대로),
    아니면 ps lstart(UTC·C 로캘로 고정 — 부르는 쪽 TZ 가 달라도 같은 글). 없거나 모르면 빈 글."""
    stat = _read("/proc/%d/stat" % pid)
    if stat and ")" in stat:
        fields = stat.rsplit(")", 1)[1].split()
        if len(fields) > 19:
            return fields[19]
    try:
        import subprocess
        return subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              universal_newlines=True, timeout=5,
                              env=dict(os.environ, LC_ALL="C", TZ="UTC")).stdout.strip()
    except Exception:
        return ""


def _same(handle, pid, stamp_file):
    """살아 있는 pid 가 그 자리가 적은 프로세스와 같은가 — 부팅 표지·시작 시각이 적혀 있으면 지금 것과 같아야 한다
    (재부팅 뒤 남은 자리의 pid 를 다른 프로세스가 받았을 수 있다). 적힌 것이 없거나 지금 것을 모르면 따지지 않는다."""
    if not _alive(pid):
        return False
    boot = _read(os.path.join(handle, "boot"))
    if boot and _boot() and boot != _boot():
        return False
    stamp = _read(os.path.join(handle, stamp_file))
    now = _started(pid) if stamp else ""
    return not (stamp and now and stamp != now)


def _host(handle):
    """살아 있는 호스트의 pid 또는 None(자리가 없거나·pid 가 없거나·죽었거나·같은 pid 의 다른 프로세스)."""
    text = _read(os.path.join(handle, "pid"))
    if not text.isdigit():
        return None
    pid = int(text)
    return pid if _same(handle, pid, "stamp") else None


def _child(handle):
    """그 자리 명령(프로세스 묶음 우두머리)의 pid — 살아 있고 적은 것과 같을 때만, 아니면 None."""
    text = _read(os.path.join(handle, "child"))
    if not text.isdigit():
        return None
    pid = int(text)
    return pid if _same(handle, pid, "childstamp") else None


def _checked(handle):
    """손잡이가 이 꼴의 자리인가(끝 이름이 12자 16진) — 아니면 멈춘다(엉뚱한 자리를 지우지 않게)."""
    handle = os.path.abspath(handle or "")
    if not NAME.match(os.path.basename(handle)):
        sys.stderr.write("ptyhost: 손잡이가 아니다: %r\n" % handle)
        sys.exit(2)
    return handle


def _sweep(handle):
    for name in FILES:
        try:
            os.remove(os.path.join(handle, name))
        except OSError:
            pass
    try:
        os.rmdir(handle)
    except OSError:
        pass


def _winsize(fd, rows, cols):
    try:
        fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
    except OSError:
        pass


def _env():
    env = dict((k, v) for k, v in os.environ.items() if not k.startswith(SCRUB) and k not in SCRUB_NAMES)
    env["TERM"] = "xterm-256color"
    return env


def _reset_signals():
    for name in RESET:
        sig = getattr(signal, name, None)
        if sig is not None:
            signal.signal(sig, signal.SIG_DFL)


def _killpg(pid, sig):
    try:
        os.killpg(pid, sig)
    except OSError:
        pass


def _serve(handle, cwd, command, ready):
    """떼어 낸 호스트 — pty 를 열어 명령을 띄우고, 출력을 늘 비워 log·붙은 쪽에 나눈다. 명령이 끝나면 자리를 걷는다."""
    null = os.open(os.devnull, os.O_RDWR)
    for fd in (0, 1, 2):
        os.dup2(null, fd)  # 부른 쪽의 파이프를 쥐고 있지 않게(쥐고 있으면 부른 쪽이 끝을 못 본다)
    if null > 2:
        os.close(null)
    master, slave = os.openpty()
    _winsize(slave, ROWS, COLS)
    child = os.fork()
    if child == 0:
        try:
            os.close(master)
            os.close(ready)
            os.setsid()
            fcntl.ioctl(slave, termios.TIOCSCTTY, 0)
            for fd in (0, 1, 2):
                os.dup2(slave, fd)
            if slave > 2:
                os.close(slave)
            try:
                os.chdir(cwd)
            except OSError:
                pass
            _reset_signals()
            os.execve("/bin/sh", ["sh", "-c", command], _env())
        finally:
            os._exit(127)
    tty_name = os.ttyname(slave)
    os.close(slave)
    os.chdir(handle)
    flags = fcntl.fcntl(master, fcntl.F_GETFL)
    fcntl.fcntl(master, fcntl.F_SETFL, flags | os.O_NONBLOCK)  # 넣기가 막히지 않게(명령이 입력을 안 읽어도 호스트는 돈다)
    _write(os.path.join(handle, "boot"), _boot())
    _write(os.path.join(handle, "childstamp"), _started(child))
    _write(os.path.join(handle, "stamp"), _started(os.getpid()))
    listen = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listen.bind("sock")  # 상대 이름 — 긴 자리 경로에서도 소켓 경로 길이 한계에 걸리지 않게
    os.chmod("sock", 0o600)
    listen.listen(8)
    _write(os.path.join(handle, "child"), str(child))
    _write(os.path.join(handle, "tty"), tty_name)
    _write(os.path.join(handle, "pid"), str(os.getpid()))
    stop = []
    signal.signal(signal.SIGTERM, lambda *_: stop.append(True))
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    os.write(ready, b"ok")
    os.close(ready)
    log = open(os.path.join(handle, "log"), "ab")
    clients = {}  # 소켓 → {"head": 크기 줄 받는 중의 글 또는 None, "out": 보낼 글}
    pending = [b""]  # pty 에 아직 못 넣은 입력(붙은 쪽이 친 것)
    reaped = False
    while not stop:
        watch = [master, listen] + [c for c in clients if len(pending[0]) < OUT_CAP]
        writing = [c for c, s in clients.items() if s["out"]] + ([master] if pending[0] else [])
        try:
            readable, writable, _ = select.select(watch, writing, [], 1.0)
        except (InterruptedError, OSError) as error:
            if getattr(error, "errno", None) in (errno.EINTR, None):
                continue
            raise
        if master in writable and pending[0]:
            try:
                sent = os.write(master, pending[0])
                pending[0] = pending[0][sent:]
            except (BlockingIOError, InterruptedError):
                pass
            except OSError:
                pending[0] = b""
        if master in readable:
            try:
                data = os.read(master, 65536)
            except (BlockingIOError, InterruptedError):
                data = None
            except OSError:
                data = b""
            if data == b"":
                break
            data = data or b""
            log.write(data)
            log.flush()
            if log.tell() > LOG_CAP:
                log.close()
                path = os.path.join(handle, "log")
                with open(path, "rb") as f:
                    f.seek(-KEEP, os.SEEK_END)
                    tail = f.read()
                with open(path, "wb") as f:
                    f.write(tail)
                log = open(path, "ab")
            for c, s in list(clients.items()):
                if s["head"] is None:
                    s["out"] += data
                    if len(s["out"]) > OUT_CAP:
                        s["out"] = s["out"][-OUT_CAP:]
        if listen in readable:
            try:
                c, _ = listen.accept()
                c.setblocking(False)
                clients[c] = {"head": b"", "out": b""}
            except OSError:
                pass
        for c in list(clients):
            if c in readable:
                try:
                    data = c.recv(4096)
                except OSError:
                    data = b""
                if not data:
                    c.close()
                    clients.pop(c)
                    continue
                s = clients[c]
                if s["head"] is not None:
                    s["head"] += data
                    if b"\n" not in s["head"]:
                        continue
                    first, data = s["head"].split(b"\n", 1)
                    s["head"] = None
                    words = first.split()
                    if len(words) == 2 and all(w.isdigit() for w in words) and int(words[0]) and int(words[1]):
                        _winsize(master, int(words[0]), int(words[1]))
                    with open(os.path.join(handle, "log"), "rb") as f:
                        f.seek(0, os.SEEK_END)
                        f.seek(max(0, f.tell() - TAIL))
                        s["out"] += f.read()
                if data:
                    pending[0] += data
            if c in writable and c in clients:
                s = clients[c]
                try:
                    sent = c.send(s["out"])
                    s["out"] = s["out"][sent:]
                except (BlockingIOError, InterruptedError):
                    pass
                except OSError:
                    c.close()
                    clients.pop(c)
        if not reaped:
            try:
                done, _ = os.waitpid(child, os.WNOHANG)
            except ChildProcessError:
                done = child
            if done == child:
                reaped = True
                # 명령이 끝났다 — 남은 출력만 비우고 끝낸다(DRAIN_SECONDS 까지 — 손자가 pty 를 쥐고 계속 쓰면 거기서 멈춘다)
                drain_end = time.time() + DRAIN_SECONDS
                while time.time() < drain_end and select.select([master], [], [], 0.2)[0]:
                    try:
                        data = os.read(master, 65536)
                    except (BlockingIOError, InterruptedError):
                        continue
                    except OSError:
                        data = b""
                    if not data:
                        break
                    log.write(data)
                break
    for c in clients:
        c.close()
    listen.close()
    log.close()
    try:
        _killpg(os.tcgetpgrp(master), signal.SIGHUP)
    except OSError:
        pass
    _killpg(child, signal.SIGHUP)
    os.close(master)
    if not reaped:
        deadline = time.time() + CLOSE_SECONDS
        while time.time() < deadline:
            try:
                if os.waitpid(child, os.WNOHANG)[0] == child:
                    break
            except ChildProcessError:
                break
            time.sleep(0.05)
        else:
            _killpg(child, signal.SIGKILL)
    _sweep(handle)


def cmd_open(args):
    values = {"--cwd": None, "--title": "", "--command": None}
    i = 0
    while i < len(args):
        if args[i] not in values or i + 1 >= len(args):
            sys.stderr.write("ptyhost open: 모르는 인자 %r\n" % args[i])
            return 2
        values[args[i]] = args[i + 1]
        i += 2
    if not values["--command"] or not values["--cwd"] or not os.path.isdir(values["--cwd"]):
        sys.stderr.write("ptyhost open: --cwd(있는 폴더)와 --command 가 있어야 한다\n")
        return 2
    base = root()
    os.makedirs(base, mode=0o700, exist_ok=True)
    prune(PRUNE_AGE)
    handle = os.path.join(base, uuid.uuid4().hex[:12])
    os.mkdir(handle, 0o700)
    _write(os.path.join(handle, "title"), values["--title"])
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        try:
            os.close(r)
            os.setsid()
            if os.fork() == 0:
                try:
                    _serve(handle, values["--cwd"], values["--command"], w)
                except BaseException:
                    import traceback
                    _write(os.path.join(handle, "error"), traceback.format_exc())
        finally:
            os._exit(0)
    os.close(w)
    os.waitpid(pid, 0)
    got = b""
    if select.select([r], [], [], READY_SECONDS)[0]:
        got = os.read(r, 16)
    os.close(r)
    if got != b"ok":
        why = _read(os.path.join(handle, "error"))
        host = _host(handle)
        if host:
            os.kill(host, signal.SIGTERM)
        else:
            _sweep(handle)
        sys.stderr.write("ptyhost open: 호스트가 %g초 안에 준비되지 않았다%s\n" % (READY_SECONDS, (": " + why[-500:]) if why else ""))
        return 1
    sys.stdout.write(handle + "\n")
    return 0


def cmd_close(handle):
    handle = _checked(handle)
    host = _host(handle)
    if host is None:
        child = _child(handle)  # 적은 것과 같은 프로세스일 때만(재부팅 뒤 남은 자리의 pid 는 남의 것일 수 있다)
        if child:
            _killpg(child, signal.SIGHUP)
        _sweep(handle)
        sys.stdout.write("pty_gone %s\n" % handle)
        return 1
    os.kill(host, signal.SIGTERM)
    deadline = time.time() + CLOSE_SECONDS * 2
    while _alive(host) and time.time() < deadline:
        time.sleep(0.05)
    if _alive(host):
        child = _child(handle)
        if child:
            _killpg(child, signal.SIGKILL)
        os.kill(host, signal.SIGKILL)
        _sweep(handle)
    sys.stdout.write("closed %s\n" % handle)
    return 0


def cmd_tty(handle):
    handle = _checked(handle)
    sys.stdout.write((_read(os.path.join(handle, "tty")) if _host(handle) else "") + "\n")
    return 0


CSI_RIGHT = re.compile(r"\x1b\[(\d*)C")
CONTROL = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[@-Z\\-_]|[\x00-\x08\x0b-\x1f\x7f]")


def plain(text):
    """제어 글자를 뺀 글. 커서를 오른쪽으로 옮기는 것은 그만큼의 빈칸으로."""
    text = CSI_RIGHT.sub(lambda m: " " * int(m.group(1) or 1), text)
    return CONTROL.sub("", text.replace("\r\n", "\n").replace("\r", "\n"))


def cmd_read(handle):
    handle = _checked(handle)
    path = os.path.join(handle, "log")
    if _host(handle) is None or not os.path.isfile(path):
        sys.stdout.write("pty_gone %s\n" % handle)
        return 1
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        f.seek(max(0, f.tell() - TAIL))
        sys.stdout.write(plain(f.read().decode("utf-8", "replace")))
    return 0


def cmd_attach(handle):
    handle = _checked(handle)
    if _host(handle) is None:
        sys.stderr.write("ptyhost attach: 그 pty 가 없다: %s\n" % handle)
        return 1
    import tty as ttymod
    conn = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    here = os.getcwd()
    os.chdir(handle)
    try:
        conn.connect("sock")  # 상대 이름(소켓 경로 길이 한계)
    finally:
        os.chdir(here)
    try:
        rows, cols = struct.unpack("HHHH", fcntl.ioctl(0, termios.TIOCGWINSZ, b"\0" * 8))[:2]
    except OSError:
        rows, cols = ROWS, COLS
    conn.sendall(("%d %d\n" % (rows, cols)).encode())
    saved = termios.tcgetattr(0) if os.isatty(0) else None
    if saved is not None:
        ttymod.setraw(0)
    try:
        while True:
            readable, _, _ = select.select([0, conn], [], [])
            if 0 in readable:
                data = os.read(0, 4096)
                if not data or DETACH in data:
                    break
                conn.sendall(data)
            if conn in readable:
                data = conn.recv(65536)
                if not data:
                    break
                os.write(1, data)
    finally:
        if saved is not None:
            termios.tcsetattr(0, termios.TCSADRAIN, saved)
        conn.close()
    sys.stdout.write("\r\n[ptyhost] 뗐다 — 명령은 계속 돈다: %s\r\n" % handle)
    return 0


def prune(age=0.0):
    """죽은 자리(호스트가 없다)를 걷는다 — 나이(자리 폴더의 바뀐 때)가 age 초 넘은 것만. 걷은 손잡이 목록."""
    base = root()
    gone = []
    for name in sorted(os.listdir(base)) if os.path.isdir(base) else []:
        handle = os.path.join(base, name)
        if not NAME.match(name) or not os.path.isdir(handle):
            continue
        try:
            old = time.time() - os.path.getmtime(handle) >= age
        except OSError:
            continue
        if old and _host(handle) is None:
            child = _child(handle)
            if child:
                _killpg(child, signal.SIGHUP)
            _sweep(handle)
            gone.append(handle)
    return gone


def cmd_prune():
    for handle in prune():
        sys.stdout.write("pruned %s\n" % handle)
    return 0


def cmd_list():
    base = root()
    names = sorted(os.listdir(base)) if os.path.isdir(base) else []
    for name in names:
        handle = os.path.join(base, name)
        if NAME.match(name) and os.path.isdir(handle):
            sys.stdout.write("%s\t%s\t%s\n" % (handle, "alive" if _host(handle) else "dead",
                                               _read(os.path.join(handle, "title"))))
    return 0


def main(argv):
    if not argv:
        sys.stderr.write(__doc__)
        return 2
    command, rest = argv[0], argv[1:]
    if command == "open":
        return cmd_open(rest)
    if command == "list" and not rest:
        return cmd_list()
    if command == "prune" and not rest:
        return cmd_prune()
    one = {"close": cmd_close, "tty": cmd_tty, "read": cmd_read, "attach": cmd_attach}
    if command in one and len(rest) == 1:
        return one[command](rest[0])
    sys.stderr.write(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
