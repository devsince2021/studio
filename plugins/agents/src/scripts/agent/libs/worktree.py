"""같은 기기에서 작업 자리 옮기기 — 숨은 작업 경로 ↔ 터미널이 관리하는 워크트리. 같은 기능의 두 방향이다.

- 들이기(move --worktree, move_in): place 가 만든 작업 경로(git worktree — 터미널이 모르는 자리라 사이드바에 실제 가지가 보이지
  않는다)에서 터미널이 관리하는 워크트리로. 새 자리는 계산식 자리가 아니라서 들인 에이전트와 같은 등록 기록(moved_from)에 적는다.
- 내보내기(move --hidden, move_out): 들이기로 옮긴 에이전트, 또는 관리 워크트리(그 기기 본 저장소의 연결 워크트리)에 손으로
  들인 에이전트를 place 가 계산한 숨은 작업 경로로 옮긴다(사이드바 줄이 없어진다).
  등록 기록을 지워 다시 플러그인 에이전트가 되고, 관리 워크트리는 터미널의 제거 명령(worker-thread worktree remove)으로 치운다.

차례(다른 기기 move 와 같은 원칙 — 새 자리에서 대화가 이어지는 것을 확인하기 전에는 옛 홈·가지를 잃게 하지 않는다):
쉴 때 내림 → 커밋 안 된 변경이 없는지 다시 봄 → 새 자리 열기와 가지 넘기기(옛 자리를 가지에서 떼어 두고 새 자리에서 그 가지로 —
가지 없는(떼어 둔) 작업 자리는 같은 커밋에 떼어 둔 채로) → 함께 옮길 자리 복사 → 등록 기록 → 새 홈 → 홈의 대화 복사(agent-home
copy) → 지문 견주기 → 같은 대화로 이어 띄워 보기 → 옛 홈을 백업 자리로 → 옛 자리를 치움.
어느 단계든 실패하면 이번에 한 것을 거꾸로 걷고(가지를 옛 자리로 되돌린 뒤에야 관리 워크트리를 치운다 — 터미널의 제거 명령은 꺼내 있던
가지를 지우려 한다) 옛 자리에서 다시 띄운다(내려가 있던 것은 그대로). 탭은 기록된 닻을 그대로 따른다(옮기며 닻을 바꾸지 않는다).

가지 넘기기·떼어 둔 자리 열고 치우기는 그 기기의 git 을 바로 부른다 — 등록 기록의 자리는 place 를 거치지 않는 자리이고(adopt 와
같다), place 의 open·close 는 열린 가지가 있는 작업 경로만 다룬다. 가지가 있는 숨은 자리는 place(workspace open --as-is)로 연다.
"""
import datetime
import json
import os
import shutil
import subprocess

from agent.libs import adopt, carry, down, flow, look, packages, up
from libs import settings as studio
from libs.errors import Stop

VERB = "move --worktree"
NO_TOOL = "터미널 프리셋 %s 로는 터미널이 관리하는 워크트리를 만들거나 치울 수 없다(프리셋에 worktree 가 없거나 이 기기에 도구가 없다)"
DIRTY = "커밋 안 된 변경이 있다(%s) — 커밋하거나 치운 뒤 옮긴다(옮길 때 작업 가지만 넘긴다)"
TAKEN = ("같은 이름(%s)의 터미널이 관리하는 워크트리가 이미 있다 — 아무것도 옮기지 않았다: %s (%s). "
         "푸는 법: 그 워크트리가 필요 없으면 터미널에서 지운 뒤 다시 옮기고, 아니면 다른 이름의 에이전트로 옮긴다")
NOT_MOVED = ("숨은 작업 경로로는 터미널이 관리하는 워크트리로 옮긴 에이전트(move --worktree)나 관리 워크트리에 들인 에이전트만 "
             "옮긴다 — %s 는 %s")


def _git(folder, *args):
    return subprocess.run(["git", "-C", folder] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True)


def _ok(folder, *args):
    done = _git(folder, *args)
    if done.returncode != 0:
        raise Stop("git %s 실패(%s): %s" % (" ".join(args), folder, (done.stderr.strip() or done.stdout.strip())[:300]))
    return done.stdout.strip()


def _dirty(folder):
    """커밋 안 된 변경(추적 안 된 새 파일 포함 — 무시된 것은 빼고)의 첫 몇 줄, 없으면 None."""
    rows = _ok(folder, "status", "--porcelain").splitlines()
    return ", ".join(row[3:] for row in rows[:5]) + (" 외 %d개" % (len(rows) - 5) if len(rows) > 5 else "") if rows else None


def _branch(folder):
    done = _git(folder, "symbolic-ref", "--short", "-q", "HEAD")
    return (done.stdout.strip() or None) if done.returncode == 0 else None


def _linked(folder, root):
    """folder 가 본 저장소 root 의 연결 워크트리(본 체크아웃이 아닌)인가 — 들인 에이전트를 숨은 자리로 옮겨도 되는 자리."""
    common = _git(folder, "rev-parse", "--path-format=absolute", "--git-common-dir")
    own = _git(folder, "rev-parse", "--path-format=absolute", "--git-dir")
    if common.returncode or own.returncode:
        return False
    common = os.path.realpath(common.stdout.strip())
    return os.path.dirname(common) == os.path.realpath(root) and os.path.realpath(own.stdout.strip()) != common


def _hand_ready(src, root):
    """손으로 들인 에이전트(move --worktree 로 옮긴 것이 아닌)를 숨은 자리로 옮기기 전에 볼 것 — 아니면 아무것도 하지 않고 멈춘다.
    그 기기 본 저장소의 연결 워크트리여야 하고(본 체크아웃·다른 저장소는 숨은 자리가 없다), 작업 경로 꼭대기에서 띄우고, 홈이 그
    작업 경로의 기본 홈 자리여야 한다(홈 복사·백업 명령은 기본 자리만 받는다)."""
    entry = src.adopted
    if not _linked(src.folder, root):
        raise Stop(NOT_MOVED % (src.name, "세팅 저장소(%s)의 연결 워크트리가 아닌 자리에 들인 에이전트다(%s)" % (root, src.folder)))
    cwd = entry.get("cwd")
    if cwd and os.path.realpath(os.path.join(src.folder, cwd)) != os.path.realpath(src.folder):
        raise Stop("작업 경로 안 하위 폴더(%s)에서 띄우는 들인 에이전트는 옮기지 않는다 — 대화 기록 폴더가 그 자리로 정해진다" % cwd)
    default = packages.ok("agent-home", ["show", "--folder", src.folder, "--exec-prefix", src.prefix])["home"]
    if os.path.realpath(default) != os.path.realpath(entry["home"]):
        raise Stop("홈(%s)이 작업 경로의 기본 홈 자리(%s)가 아니다 — 옮기지 않는다" % (entry["home"], default))


def _base_of(root, branch, entry):
    """숨은 자리를 열 때 적을 바탕 가지 — 등록 기록의 base, 없으면 그 가지에 이미 적힌 바탕, 둘 다 없으면 None(place 의 기본)."""
    if entry.get("base"):
        return entry["base"]
    got = _git(root, "config", "--get", "branch.%s.workspaceBase" % branch)
    return got.stdout.strip() or None if got.returncode == 0 else None


def _terminal_args(terminal):
    return ["--terminal", terminal] if terminal else []


def _copy_carried(result, carried, old, new):
    """세팅 carry 의 자리들을 옛 작업 경로에서 새 자리로 복사한다(같은 기기 — 무시된 자리도). 단계 글."""
    if not carried:
        return flow.CARRY_NONE
    files = 0
    for rel in carried:
        source, target = os.path.join(old, rel), os.path.join(new, rel)
        if not os.path.lexists(source):
            result["missing"].append(rel)
            continue
        if os.path.isdir(source) and not os.path.islink(source):
            shutil.copytree(source, target, symlinks=True, dirs_exist_ok=True)
            files += sum(len(names) for _, _, names in os.walk(source))
        else:
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copy2(source, target, follow_symlinks=False)
            files += 1
        result["copied"].append(rel)
    result["files"] = files
    line = "자리 %d개 복사(파일 %d개)" % (len(result["copied"]), files)
    if result["missing"]:
        line += " · 없어 건너뜀: %s" % ", ".join(result["missing"])
    return line


class _Shift(flow._Moving):
    """옮기기 한 번의 기록 — 결과 JSON 의 재료와 되돌릴 것."""

    def __init__(self, src, sid):
        flow._Moving.__init__(self, src, None, sid)
        self.new = None  # 새 자리(들이기: 만든 관리 워크트리, 내보내기: 연 숨은 작업 경로)
        self.plain = None  # 새 홈을 연 Agent(홈 치우기는 이것으로 — agent-home close 는 기본 홈 자리를 본다)
        self.detached = False  # 옛 자리를 가지에서 떼어 두었는가
        self.switched = False  # 새 자리를 작업 가지로 바꿨는가(들이기)
        self.registered = False  # 등록 기록을 썼는가(들이기)
        self.entry = None  # 지운 등록 기록(내보내기 — 되돌릴 때 다시 쓴다)


class Taken(Stop):
    """같은 이름의 관리 워크트리가 이미 있어 멈춤 — data 는 결과 JSON 의 conflict(그 워크트리의 자리·가지·걸린 탭·고치다 만 파일)."""

    def __init__(self, name, data):
        tabs = ", ".join("%s(%s)" % (tab["handle"], tab["title"]) if tab["title"] else tab["handle"]
                         for tab in data["tabs"]) or "없음"
        dirty = data["dirty"]
        if dirty is None:
            files = "볼 수 없음"
        elif dirty["count"]:
            files = "%d개: %s%s" % (dirty["count"], ", ".join(dirty["head"]), " …" if dirty["count"] > len(dirty["head"]) else "")
        else:
            files = "없음"
        Stop.__init__(self, TAKEN % (name, data["path"], "가지 %s · 걸린 탭 %s · 고치다 만 파일 %s"
                                     % (data["branch"] or "없음", tabs, files)))
        self.data = data


def _taken(src, root, name, terminal):
    """그 저장소에 같은 이름의 관리 워크트리가 이미 있으면 멈춘다(Taken) — 터미널은 이름이 겹치면 다른 이름('<이름>-2')을 말없이
    붙여 새로 만든다. 고치다 만 파일은 그 자리의 git status --short(개수와 앞 세 줄, 못 보면 None)."""
    found = src.thread("worktree", "find", "--path", root, "--name", name, *_terminal_args(terminal))["found"]
    if not found:
        return
    seen = _git(found["path"], "status", "--short")
    rows = seen.stdout.splitlines() if seen.returncode == 0 else None
    dirty = {"count": len(rows), "head": rows[:3]} if rows is not None else None
    raise Taken(name, {"path": found["path"], "branch": found["branch"], "tabs": found["tabs"], "dirty": dirty})


def _ready(src, verb):
    """두 방향이 같이 보는 것 — 하나라도 아니면 아무것도 하지 않고 멈춘다. (seen, sid, carried, news)."""
    if not src.local:
        raise Stop("이 기기의 에이전트만 옮긴다(%s 기기)" % src.machine)
    news = src.news()[1]
    shown = src.home("show") if src.exists else None
    if not shown or not shown["exists"]:
        raise Stop("옮길 에이전트가 없다(작업 경로 %s)" % src.folder)
    carried = carry.wanted(os.path.relpath(shown["home"], src.folder))
    seen = src.state()
    if look.pending(seen):
        raise Stop("이미 내리는 중이다(기다림 pid %d) — 끝나거나 취소한 뒤 옮긴다" % look.pending(seen)["pid"])
    if seen["state"] == "starting":
        raise Stop("띄우는 중이다 — 끝난 뒤 옮긴다")
    shared = src.home("meta")["others"]
    if shared:
        raise Stop("이 홈을 쓰는 다른 Claude 가 살아 있다: %s — 옮기지 않았다(그 세션이 끝난 뒤에)"
                   % ", ".join("%s(pid %s)" % (row["cwd"], row["pid"]) for row in shared))
    sid = seen["id"] or src.latest()
    if not sid or not src.has_conversation(sid):
        raise Stop("이을 대화가 없다 — 옮기지 않았다")
    dirty = _dirty(src.folder)
    if dirty:
        raise Stop(DIRTY % dirty)
    if adopt.registry()[0] is None:
        studio.find()  # 등록 기록을 쓸 세팅 파일을 못 찾은 까닭으로 멈춘다
    return seen, sid, carried, news


def _tool(src, root, terminal):
    """그 기기의 터미널 프리셋이 관리 워크트리를 다루는지 — 터미널에 저장소 등록(이미 있으면 그대로)도 한다. 준비 알림 목록."""
    ready = src.thread("prepare", "--path", root, *_terminal_args(terminal))
    if not src.thread("worktree", "check", *_terminal_args(terminal))["can"]:
        raise Stop(NO_TOOL % (terminal or ready["terminal"]))
    return ready["notices"]


def _token(src, sid):
    token = src.home("token", "get", "--id", sid)
    return token["name"] if token["found"] else None


def _undo(m, running, to_managed):
    """이번에 한 것을 거꾸로 걷고 옛 자리에서 다시 띄운다. 가지를 옛 자리로 되돌린 뒤에야 새 자리를 치운다(관리 워크트리면 터미널의
    제거 명령이 꺼내 있던 가지를 지우려 하므로)."""
    src, branch = m.src, m.src.branch

    def attempt(label, action):
        try:
            action()
            m.undone.append(label)
        except (Stop, OSError) as stop:
            m.undone.append("%s 실패 — %s" % (label, flow._one_line(stop)))

    def write_entry(value):
        path, book = adopt.registry()
        if value is None:
            book.pop(src.name, None)
        else:
            book[src.name] = value
        adopt._save(path, book)

    if m.launched:
        attempt("새 자리의 Claude 내림", lambda: down.stop_now(m.dst, m.sid, close_tab=True))
    if m.made and m.plain is not None:
        m.undone.extend("새 홈 치움 — %s" % note for note in flow._undo_made(m.plain, m.made))
    if m.registered:
        attempt("등록 기록 걷음", lambda: write_entry(None))
    if m.entry is not None:
        attempt("등록 기록 되돌림(%s)" % src.folder, lambda: write_entry(m.entry))
    if m.switched:
        attempt("새 자리를 가지에서 뗌", lambda: _ok(m.new, "checkout", "-q", "--detach"))
    if not to_managed and m.new:  # 숨은 작업 경로는 가지를 놓아야 옛 자리가 다시 그 가지를 꺼낼 수 있다
        attempt("숨은 작업 경로 치움(%s)" % m.new, lambda: _ok(src.root, "worktree", "remove", m.new))
    if m.detached:
        attempt("옛 자리를 가지 %s 로 되돌림" % branch, lambda: _ok(src.folder, "checkout", "-q", branch))
    if to_managed and m.new:
        attempt("관리 워크트리 치움(%s)" % m.new, lambda: src.thread("worktree", "remove", "--worktree", m.new,
                                                                  *_terminal_args(m.terminal)))
    if running and m.stopped:
        def again():
            got = flow.start(src.name, tell=False)
            m.notices.extend(got.get("notices") or [])
        attempt("옛 자리에서 다시 띄움", again)


def _carry_home_and_talk(m, src, dst, carried, out):
    """새 홈을 열고(이미 dst 가 새 자리를 가리킨다) 대화를 복사해 지문을 견준다. 이을 대화 기록의 지문(크기·sha256) 줄."""
    m.step = "home"
    dst.open_home(m.made, m.notices)
    m.plain = dst
    m.did("home", dst.home_path())
    m.step = "conversation"
    before = src.home("prints")
    copied = packages.ok("agent-home", ["copy", "--folder", src.folder, "--exec-prefix", src.prefix,
                                        "--to-folder", m.new, "--to-exec-prefix", dst.prefix])
    m.did("conversation", "%s — 파일 %s개, 대화 기록 폴더 %s → %s" % (
        "·".join(copied["entries"]), copied["files"], copied["key_from"], copied["key_to"]))
    m.step = "verify"
    after = dst.home("prints")
    want = flow._same_prints(m, before, after)
    talk = want.get("projects/%s/%s.jsonl" % (after["key"], m.sid))
    if not talk:
        raise Stop("새 홈의 대화 기록 폴더(projects/%s)에 세션 %s 의 대화 기록이 없다" % (after["key"], m.sid))
    return dict(talk, key=after["key"])


def _resume(m, dst, model, terminal, talk):
    m.step = "resume"
    m.launched = True
    got = up.launch(dst, m.sid, True, model, None, terminal, resume_only=True)
    home = dst.home_path()
    meta = dst.home("meta", "--id", m.sid)
    head = dst.home("prints", "--id", m.sid, "--bytes", str(talk["size"]))
    if not meta["running"] or meta.get("session_id") != m.sid:
        raise Stop("새 자리의 Claude 가 같은 세션(%s)으로 떠 있지 않다" % m.sid)
    if head["path"] != os.path.join(home, "projects", talk["key"], m.sid + ".jsonl") \
            or head["head_sha256"] != talk["sha256"]:
        raise Stop("새 자리의 대화 기록 앞부분이 옮긴 것과 다르다(%s)" % head["path"])
    m.did("resume", "같은 세션 %s 로 이어 떴다(토큰 %s, 대화 기록 %d바이트 → %d바이트, 앞부분 같음)" % (
        m.sid, got["token"], talk["size"], head["size"]))


def _backup(m, src, note, out):
    """옛 홈 전체를 그 작업 자리의 백업 자리로 이름만 옮긴다(agent-home backup — 기본 홈 자리로 본다: 들이기로 연 홈도 그 자리다)."""
    m.step = "backup"
    kept = packages.ok("agent-home", ["backup", "put", "--folder", src.folder, "--exec-prefix", src.prefix,
                                      "--note", json.dumps(note, ensure_ascii=False)])
    out["backup"] = kept["path"]
    m.did("backup", "옛 홈을 %s 로 이름만 옮김%s" % (kept["path"], "(옛 백업은 바꿈)" if kept["replaced"] else ""))


def _finish(m, dst, running, news, out):
    if running:
        out["watch"] = up.attach(dst, m.notices)
    else:
        try:
            down.stop_now(dst, m.sid, close_tab=True)
        except Stop as stop:
            m.notices.append("새 자리에서 다시 내리지 못했다 — %s" % flow._one_line(stop))
        out["watch"] = dict(flow.NO_WATCH)
    if news:
        out["notices"].insert(0, news[1])
    return out


def _result(m, src, seen):
    return {"name": src.name, "machine": src.machine, "from": src.folder, "to": None, "session_id": m.sid,
            "was": seen["state"], "moved": False, "steps": m.steps, "undone": m.undone, "kept": m.kept,
            "notices": m.notices, "backup": None, "carried": {"copied": [], "missing": [], "files": 0}}


def _check_changes(m, src):
    m.step = "changes"
    dirty = _dirty(src.folder)
    if dirty:
        raise Stop(DIRTY % dirty)
    m.did("changes", "커밋 안 된 변경 없음")


def move_in(name):
    """이 기기의 에이전트를 터미널이 관리하는 워크트리로 옮긴다(차례는 위 머리말). 결과 JSON — moved 참이면 끝까지, 거짓이면 failed_at·reason 과
    걷은 것(undone). 옮기기 전에 멈출 까닭(이을 대화 없음·커밋 안 된 변경 등)이면 아무것도 하지 않고 Stop."""
    model = flow.launch_model()
    src = flow.Agent(name)
    adopt.refuse(src, VERB)
    seen, sid, carried, news = _ready(src, VERB)
    token_name = _token(src, sid)
    terminal = src.kept_terminal()
    m = _Shift(src, sid)
    m.terminal = terminal
    m.notices.extend(_tool(src, src.root, terminal))
    _taken(src, src.root, name, terminal)  # 무엇을 하기 전에 — 같은 이름의 관리 워크트리가 있으면 멈춘다
    running = seen["claude"]["state"] != "absent"
    out = _result(m, src, seen)
    branch = src.branch
    sha = _ok(src.folder, "rev-parse", "HEAD")
    try:
        m.step = "wait"
        flow._rest_and_stop(m, src, token_name)
        _check_changes(m, src)
        m.step = "worktree"
        base = branch or _branch(src.root) or sha  # 가지 없는 자리면 본 저장소의 가지로 만들고 같은 커밋으로 뗀다
        made = src.thread("worktree", "create", "--path", src.root, "--name", name, "--base", base,
                          *_terminal_args(terminal))
        m.new = out["to"] = made["path"]
        temp = _branch(m.new)
        m.did("worktree", "%s (터미널이 붙인 가지 %s)" % (m.new, temp or "없음"))
        m.step = "branch"
        if branch:
            _ok(src.folder, "checkout", "-q", "--detach")
            m.detached = True
            _ok(m.new, "switch", "-q", branch)
            m.switched = True
            line = "가지 %s 를 새 자리로(%s)" % (branch, sha[:12])
        else:
            _ok(m.new, "switch", "-q", "--detach", sha)
            line = "가지 없이 같은 커밋 %s 에 떼어 둠" % sha[:12]
        if temp and temp != branch:
            gone = _git(m.new, "branch", "-q", "-d", temp)
            if gone.returncode == 0:
                line += " · 임시 가지 %s 지움" % temp
            else:
                m.notices.append("터미널이 붙인 가지 %s 를 지우지 못했다 — %s" % (temp, gone.stderr.strip()[:200]))
        m.did("branch", line)
        m.step = "carry"
        m.did("carry", _copy_carried(out["carried"], carried, src.folder, m.new))
        # 새 홈은 등록 전 Agent 로 연다 — 들인 에이전트의 홈은 --home 으로 건네지만 여는 명령(open)은 기본 자리만 받는다
        dst = m.dst = flow.Agent(name)
        dst.folder, dst.exists, dst.branch = m.new, True, branch
        talk = _carry_home_and_talk(m, src, dst, carried, out)
        m.step = "register"
        path, book = adopt.registry()
        book[name] = {"machine": src.machine, "folder": m.new, "home": dst.home_path(), "session": sid, "cwd": None,
                      "adopted_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
                      "moved_from": src.folder, "base": src.base}
        adopt._save(path, book)
        m.registered = True
        dst = m.dst = flow.Agent(name)
        if not dst.adopted or dst.folder != m.new:
            raise Stop("등록 기록으로 새 자리를 찾지 못했다(%s)" % path)
        m.did("register", "%s.%s — 작업 경로 %s" % (adopt.WHERE, name, m.new))
        _resume(m, dst, model, terminal, talk)
        _backup(m, src, {"branch": branch, "base": src.base, "session_id": sid, "terminal": terminal,
                         "moved_to": m.new}, out)
    except Stop as stop:
        out.update(failed_at=m.step, reason=flow._one_line(stop))
        _undo(m, running, True)
        return src.told(news, out)
    out["moved"] = True
    m.step = "retire"  # 여기부터는 되돌리지 않는다 — 새 자리가 정본이고 옛 홈은 백업에 있다
    gone = _git(src.root, "worktree", "remove", src.folder)
    if gone.returncode == 0:
        m.did("retire", "옛 작업 경로 %s 치움(%s)" % (src.folder, "가지 %s 는 새 자리에" % branch if branch else "가지 없음"))
    else:
        why = (gone.stderr.strip() or gone.stdout.strip())[:300]
        m.did("retire", "옛 작업 경로를 치우지 못했다 — %s" % why)
        m.notices.append("옛 작업 경로(%s, 가지에서 떼어 둔 꼴)를 치우지 못했다 — 사람이 본다: %s" % (src.folder, why))
    return _finish(m, dst, running, news, out)


def move_out(name):
    """터미널이 관리하는 워크트리의 에이전트(move --worktree 로 옮겼거나 그 자리에 손으로 들인 것)를 place 가 계산한 숨은 작업 경로로
    옮긴다(차례는 위 머리말 — 들이기의 거꾸로). 결과 JSON 은 move_in 과 같은 꼴."""
    model = flow.launch_model()
    src = flow.Agent(name)
    if not src.adopted:
        raise Stop(NOT_MOVED % (name, "이미 숨은 작업 경로다(%s)" % src.folder))
    if not src.local:
        raise Stop("이 기기의 에이전트만 옮긴다(%s 기기)" % src.machine)
    place = packages.ok("workspace", ["show", name, "--machine", src.machine])
    if not src.adopted.get("moved_from"):
        _hand_ready(src, place["root"])
    seen, sid, carried, news = _ready(src, "move --hidden")
    if place["exists"]:
        raise Stop("숨은 작업 경로 자리에 이미 무언가 있다: %s — 옮기지 않았다" % place["folder"])
    token_name = _token(src, sid)
    terminal = src.kept_terminal()
    m = _Shift(src, sid)
    m.terminal = terminal
    m.notices.extend(_tool(src, place["root"], terminal))
    running = seen["claude"]["state"] != "absent"
    out = _result(m, src, seen)
    branch, entry = src.branch, dict(src.adopted)
    sha = _ok(src.folder, "rev-parse", "HEAD")
    target = place["folder"]
    src.root = place["root"]  # 숨은 자리를 열고 치우는 본 저장소(되돌릴 때도)
    try:
        m.step = "wait"
        flow._rest_and_stop(m, src, token_name)
        _check_changes(m, src)
        m.step = "branch"
        if branch:
            _ok(src.folder, "checkout", "-q", "--detach")  # 관리 워크트리가 가지를 놓아야 숨은 자리가 그 가지를 꺼낸다
            m.detached = True
            m.did("branch", "관리 워크트리를 가지 %s 에서 뗌(%s)" % (branch, sha[:12]))
        else:
            m.did("branch", "가지 없음 — 같은 커밋 %s 로 연다" % sha[:12])
        m.step = "worktree"
        if branch:
            base = _base_of(src.root, branch, entry)
            packages.ok("workspace", ["open", name, "--branch", branch, "--machine", src.machine, "--as-is"]
                        + (["--base", base] if base else []))
        else:
            _ok(src.root, "worktree", "add", "-q", "--detach", target, sha)
        m.new = out["to"] = target
        m.did("worktree", "%s (%s)" % (target, "가지 %s" % branch if branch else "가지 없음"))
        m.step = "carry"
        m.did("carry", _copy_carried(out["carried"], carried, src.folder, m.new))
        m.step = "register"
        path, book = adopt.registry()
        book.pop(name, None)
        adopt._save(path, book)
        m.entry = entry
        dst = m.dst = flow.Agent(name)
        if dst.adopted or dst.folder != target:
            raise Stop("등록 기록을 지운 뒤 숨은 작업 경로를 찾지 못했다(%s)" % dst.folder)
        m.did("register", "%s.%s 지움 — 계산식 작업 경로 %s" % (adopt.WHERE, name, target))
        talk = _carry_home_and_talk(m, src, dst, carried, out)
        _resume(m, dst, model, terminal, talk)
        _backup(m, src, {"branch": branch, "base": entry.get("base"), "session_id": sid, "terminal": terminal,
                         "moved_to": target}, out)
    except Stop as stop:
        out.update(failed_at=m.step, reason=flow._one_line(stop))
        _undo(m, running, False)
        return src.told(news, out)
    out["moved"] = True
    m.step = "retire"  # 여기부터는 되돌리지 않는다 — 새 자리가 정본이고 옛 홈은 백업에 있다
    try:
        src.thread("worktree", "remove", "--worktree", src.folder, *_terminal_args(terminal))
        m.did("retire", "관리 워크트리 %s 치움(%s)" % (src.folder, "가지 %s 는 숨은 자리에" % branch if branch else "가지 없음"))
    except Stop as stop:
        why = flow._one_line(stop)
        m.did("retire", "관리 워크트리를 치우지 못했다 — %s" % why)
        m.notices.append("관리 워크트리(%s, 가지에서 떼어 둔 꼴)를 치우지 못했다 — 터미널에서 지운다: %s" % (src.folder, why))
    return _finish(m, dst, running, news, out)
