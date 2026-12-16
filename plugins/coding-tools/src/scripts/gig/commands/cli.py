"""gig 의 명령 — make·launch·ready·show·named·under·stop·close·remove·account·transcript·home."""
import argparse
import json
import os
import sys

from gig.libs import launch as launching
from gig.libs import account, place, sessions, tabs, trust
from libs import paths
from libs.errors import Stop


def _out(data):
    sys.stdout.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    return 0


def _parser(name, *required, **optional):
    p = argparse.ArgumentParser(prog="main.py " + name)
    for key in required:
        p.add_argument("--" + key, required=True)
    for key, default in optional.items():
        p.add_argument("--" + key.replace("_", "-"), default=default)
    return p


def make(args):
    p = _parser("make", "lead-worktree", "worktree", "branch", start="HEAD")
    p.add_argument("--existing", action="store_true", help="이미 있는 가지를 그대로 연다(--start 는 보지 않는다)")
    o = p.parse_args(args)
    return _out(place.make(o.lead_worktree, o.worktree, o.branch, o.start, o.existing))


def launch(args):
    p = _parser("launch", "worktree", "home", "name", "model", "settings", "prompt", terminal=None, token_dir=None,
                session_id=None, resume=None, agents=None)
    p.add_argument("--wait", type=float, default=30.0)
    p.add_argument("--token-stdin", action="store_true",
                   help="계정 토큰을 표준 입력으로 받는다(마더 세션을 찾지 않는다 — 다른 기기에서 띄울 때)")
    p.add_argument("--account-source", default="mother", choices=("env", "mother"),
                   help="--token-stdin 의 토큰을 부르는 쪽이 어디서 읽었나(결과 account 칸)")
    o = p.parse_args(args)
    given = None
    if o.token_stdin:
        token = sys.stdin.read().strip()
        if not token:
            raise Stop("--token-stdin 인데 토큰이 표준 입력으로 오지 않았다")
        given = (token, o.account_source)
        del token
    return _out(launching.launch(o.worktree, o.home, o.name, o.model, o.settings, o.prompt, o.terminal, o.token_dir,
                                 o.wait, o.session_id, o.resume, given, o.agents))


def ready(args):
    """ready --root <자리> [--terminal <프리셋>] — 그 저장소에서 탭을 열 수 있게 준비(프리셋의 prepare). launch 도 탭을 열기 전에 같은
    준비를 돈다 — 이 명령은 부르는 쪽이 무엇을 만들기 전에 '탭을 열 수 있나'를 먼저 볼 때."""
    o = _parser("ready", "root", terminal=None).parse_args(args)
    if not os.path.isabs(o.root) or not os.path.isdir(o.root):
        raise Stop("--root 는 있는 폴더의 절대 경로다: %r" % o.root)
    return _out(tabs.prepare(o.terminal, o.root))


def account_(args):
    p = _parser("account", "home")
    p.add_argument("--reveal", action="store_true",
                   help="토큰 값도 낸다(token 칸) — 부르는 쪽이 받아 다른 프로세스의 표준 입력으로만 넘길 때. 화면·기록에 내지 않는다")
    o = p.parse_args(args)
    token, report = account.resolve(o.home)
    if o.reveal:
        report = dict(report, token=token)
    del token
    return _out(report)


def transcript(args):
    o = _parser("transcript", "home", "session-id").parse_args(args)
    path = launching.transcript(o.home, o.session_id)
    return _out({"session_id": o.session_id, "exists": path is not None, "file": path})


def show(args):
    o = _parser("show", "home", "worktree", "name").parse_args(args)
    return _out(sessions.show(o.home, o.worktree, o.name))


def named(args):
    o = _parser("named", "home", "name").parse_args(args)
    return _out({"name": o.name, "sessions": sessions.named(o.home, o.name)})


def under(args):
    o = _parser("under", "home", "root").parse_args(args)
    return _out({"root": o.root, "sessions": sessions.under(o.home, o.root)})


def stop(args):
    p = _parser("stop", "home", "worktree", "name")
    p.add_argument("--wait", type=float, default=30.0)
    o = p.parse_args(args)
    found = sessions.find(o.home, o.worktree, o.name)
    if found is None:
        return _out({"name": o.name, "pid": None, "process": "already-gone", "tty": None})
    tty = tabs.tty_of_pid(found.get("pid"))  # 내리기 전에 — 그 긱이 돌던 탭의 tty(부르는 쪽이 탭을 닫을 때 건넨다)
    out = sessions.stop(found.get("pid"), o.wait)
    out["name"] = o.name
    out["tty"] = tty
    if out["process"] == "alive":
        raise Stop("긱이 %d초 안에 끝나지 않았다(강제로 죽이지 않는다): pid %s" % (o.wait, out["pid"]))
    return _out(out)


def close(args):
    """close --handle <손잡이> [--terminal] [--tty <tty>] [--settle <초>] — 셸만 남았을 때만 닫는다(tabs.close_checked).
    --tty: 그 긱이 돌던 탭의 tty(launch·stop 결과의 tty), 없으면 프리셋의 tty 동작으로 묻는다. 닫지 못한 것은 notices 로."""
    p = _parser("close", "handle", terminal=None, tty=None)
    p.add_argument("--settle", type=float, default=5.0, help="방금 내린 긱의 자식이 사라지길 기다리는 한계(초)")
    o = p.parse_args(args)
    if o.tty and not o.tty.startswith("/dev/"):
        raise Stop("--tty 는 /dev/… 경로다: %r" % o.tty)
    return _out(tabs.close_checked(o.terminal, o.handle, o.tty, o.settle))


def remove(args):
    p = _parser("remove", "lead-worktree", "worktree", "branch", home=None, merged_into=None)
    p.add_argument("--untrust", action="store_true")
    p.add_argument("--keep-branch", action="store_true", help="가지는 두고 작업 경로만 지운다(합쳐졌는지 보지 않는다)")
    o = p.parse_args(args)
    if o.home:
        live = sessions.live_in(o.home, o.worktree)
        if live:
            raise Stop("그 작업 경로에서 Claude 가 아직 돈다(먼저 stop): %s" % ", ".join(
                "%s(pid %s)" % (e.get("name"), e.get("pid")) for e in live))
    out = place.remove(o.lead_worktree, o.worktree, o.branch, o.merged_into, o.keep_branch)
    out["untrusted"] = trust.remove(o.home, o.worktree) if (o.untrust and o.home) else False
    return _out(out)


HOME_PRESET = os.path.join(paths.PRESETS_DIR, "gig-home.json")


def home(args):
    """home --home <자리> — 다른 기기에서 긱이 쓸 Claude 홈을 마련한다: 폴더(0700)와 프리셋(src/presets/gig-home.json)의 파일을
    없는 것만(0600). 있는 파일은 손대지 않는다. 같은 기기의 긱은 리드의 홈을 같이 쓰므로 부르지 않는다."""
    import json as _json
    import tempfile
    o = _parser("home", "home").parse_args(args)
    if not os.path.isabs(o.home):
        raise Stop("--home 은 절대 경로다: %r" % o.home)
    with open(HOME_PRESET, encoding="utf-8") as f:
        preset = _json.load(f)
    old = os.umask(0o077)
    try:
        os.makedirs(o.home, exist_ok=True)
        made = []
        for name in (".claude.json", "settings.json"):
            path = os.path.join(o.home, name)
            if os.path.exists(path):
                continue
            fd, tmp = tempfile.mkstemp(prefix="." + name + ".", dir=o.home)
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(_json.dumps(preset[name], ensure_ascii=False, indent=2) + "\n")
            try:
                os.link(tmp, path)  # 그 사이 생겼으면 덮지 않는다
                made.append(name)
            except OSError:
                pass
            os.remove(tmp)
    finally:
        os.umask(old)
    return _out({"home": o.home, "made": made})
