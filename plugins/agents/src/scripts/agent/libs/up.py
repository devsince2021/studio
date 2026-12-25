"""띄우기 — 같은 대화(이어)·새 대화로 띄우고, 살핌 프로세스를 붙인다. "내렸다 다시 띄우기" 길의 넷째 걸음(조합은 flow).

이어 띄우기(start 의 이어 띄움·restart·rotate, 기다림 스크립트가 이어 가는 길 모두 launch 를 지난다)는 띄우기 전에
agent-home `transcript` 로 그 세션의 대화 기록이 있는지 본다. 없으면(첫 지시 없이 띄워 대화가 한 번도 없었다)
`--resume` 이 "No conversation found" 로 끝나므로, 옛 세션을 거두고(retire — 띄움 스크립트·탭 닫기, 그 세션 기록 지우기)
새 세션 id 로 새 대화를 띄운다. 띄우기 직전(새 대화·이어 띄우기 모두)에는 홈 .claude.json 에 프리셋 칸의 빠진 꼭대기 열쇠만
채운다(agent-home claude-json — 실패해도 띄우고 notices 에 한 줄). 토큰 값은 agent-auth pick 의 출력에서 받아 worker-thread 표준 입력으로만 넘긴다.

살핌 프로세스(에이전트는 자기 자신을 스스로 살핀다): 에이전트마다 하나. 돌리는 틀은 scheduler 패키지이고, 여기는
그 명령 줄(agent look — 처음 한 번·간격마다·끝날 때)을 건넨다(watch_args). 붙이기(attach)는 살아 있는 것이 없을 때만, 갈아 태우기
(renew)는 살아 있는 것도 내리고 다시 — 손으로 부른 restart·rotate 만 쓴다. 다른 기기의 에이전트는 그 기기에서 띄운다.
하지 않는 것: 내리기(down)·쉼 기다리기(rest)·옮긴 뒤 글(flow — 뒤처리).
"""
import json
import os
import re
import sys
import time
import uuid

from agent.libs import down, packages, parent, rest, tabs
from libs import tuning
from libs.errors import Stop

START_WAIT = "AGENTS_AGENT_START_WAIT_SECONDS"  # 띄운 뒤 돌고 있음으로 확인돼야 하는 시간
WATCH_EVERY = "AGENTS_AGENT_WATCH_SECONDS"  # 살핌 프로세스가 자기 에이전트를 보는 간격
GONE = ("absent", "starting")  # Claude 가 떠 있지 않은 합친 상태
FRESH = "이을 대화가 없어 새 대화로 띄움"
# 축 사이 약속(.agents/rules/plugin-structure.md "축 사이에 공유하는 약속"): 띄우는 세션 환경에 이 이름으로 '그대로 실행할 수 있는 명령
# 줄'을 넣는다 — 그 세션이 기기 이름(과 --branch)을 덧붙여 부르면 그 기기를 준비하고 닿는 법을 JSON 으로 돌려준다(agent reach).
REACH_ENV = "STUDIO_REACH"
# 같은 약속 하나 더: 이름으로 글 한 줄을 보내는 명령 줄(agent send) — 그 세션이 `<받는 쪽 이름> <글> --from <보내는 쪽>`을 덧붙여 부른다.
# 받는 쪽 찾기는 send 의 일이라(들인 에이전트도 등록 기록의 홈·자리로) 다른 축이 Claude 등록 이름을 견주지 않고 에이전트 이름으로 닿는다.
SEND_ENV = "STUDIO_SEND"
# 같은 약속 하나 더: 그 세션의 부모 에이전트 이름(hierarchy 의 부모) — STUDIO_SEND 의 받는 쪽으로 쓴다. 부모가 없으면 넣지 않는다.
PARENT_ENV = "STUDIO_PARENT"
AGENT_ENTRY = os.path.join("src", "scripts", "agent", "main.py")  # agents 플러그인 꼭대기에서 이 입구
SCHEDULER_REL = os.path.relpath(packages.entry("scheduler"), packages.PLUGIN_ROOT)  # agents 꼭대기에서 scheduler 입구
WATCH_LOG = "watch.log"  # <홈>/watch.log — 살핌 프로세스의 출력(바뀐 일만 한 줄씩)
# 살핌이 SIGTERM 으로 끝날 때의 까닭(scheduler --on-term) — 갈아 태우기(renew)도 SIGTERM 으로 내린다
WATCH_TERM = "SIGTERM 을 받았다(stop·discard·remove, restart·rotate 의 갈아 태우기)"
NO_WATCH = {"pid": None, "alive": False, "every": None}
ATTACH_FAILED = "살핌 프로세스를 붙이지 못했다 — %s"
RENEW_FAILED = "살핌 프로세스를 지금 코드로 갈지 못했다(떠 있던 것 그대로) — %s"
STATE_FAILED = "띄우기 전 홈 .claude.json 의 빠진 열쇠를 채우지 못했다(그대로 띄움) — %s"
# 갈아 태우며 내린 옛 살핌이 CANCEL_WAIT 안에 끝나지 않았다 — 하던 한 번 보기가 그 뒤에 기다림을 걸 수 있어
# 부른 명령(restart·rotate)은 판정하지 않고 멈춘다(이미 내리는 중과 같은 꼴 — Stop, 종료 2). 새 살핌은 붙인 뒤에 멈춘다.
RENEW_LATE = ("옛 살핌 프로세스(pid %d)가 %g초 안에 끝나지 않았다 — 하던 한 번 보기가 기다림을 걸고 있을 수 있어 겹쳐 걸지 않고 "
              "멈춘다(새 살핌은 붙였다). 잠시 뒤 state 로 보고 다시 부른다")


_model = []  # agent-home model 을 한 번 읽은 값


def launch_model(override=None):
    """띄울 모델: override(agent start --model), 없으면 agent-home 설정의 model(`agent-home model`).
    fable 을 담으면(대소문자 무시) 띄우기 전에 멈춘다 — 그 밖(opus·sonnet·haiku·전체 모델 id)은 통과."""
    if override is None and not _model:
        _model.append(packages.ok("agent-home", ["model"])["model"])  # 설정 읽기 — 한 명령 안에서는 한 번만 묻는다
    value = override if override is not None else _model[0]
    value = (value or "").strip()
    if not value:
        raise Stop("띄울 모델이 비었다 — 작업 쓰레드는 늘 --model 을 박아 띄운다")
    if re.search("fable", value, re.I):
        raise Stop("모델 %r 거절 — fable은 띄우지 않는다 — 설정의 model을 고쳐라" % value)
    return value


# 띄우기 ----------------------------------------------------------------------

class NotUp(Stop):
    """띄우기는 했는데 돌고 있음으로 확인되지 않았다(탭을 열 자리가 없는 것 등 띄우기 전의 멈춤과 가른다)."""


def again(stop, text):
    """멈춤을 글만 바꿔 다시 — 갈래(NotUp)는 지킨다."""
    return (NotUp if isinstance(stop, NotUp) else Stop)(text)


def launch(agent, sid, resume, model, token_name=None, terminal=None, prompt=None, resume_only=False, old_tty=None):
    """그 세션 id 로 띄운다(resume 이면 같은 대화를 잇는다). 이을 대화가 없으면 옛 세션을 거두고 새 세션 id 로 새 대화 —
    resume_only 면(move·restore — 옮겨 온 대화를 잇는 것이 목적) 새 대화로 넘어가지 않고 멈춘다.
    실패하면 이번에 띄운 것만 내리고 멈춘다.
    옛 탭: 이어 띄울 때 기록에 있는 그 세션의 탭 손잡이를 worker-thread 에 건넨다 — 새 탭을 열게 되면 새 탭이 뜬 뒤 셸만 남았을
    때만 닫는다. old_tty(없으면 이번에 내린 그 세션 Claude 의 tty — stopped_tty)도 건넨다: 셸만 남았는지 볼 길이고, 기록된 손잡이가
    없으면(들인 손 세션의 손 탭) 그 탭을 알리기만 한다. 알림은 agent.notes 로."""
    model = launch_model(model)
    home = agent.home_path()
    tab = None
    old_sid = old_tab = None
    if resume and resume_only and not agent.has_conversation(sid):
        raise Stop("이을 대화가 없다(세션 %s) — 새 대화로 넘어가지 않는다" % sid)
    agent.notes.extend(tabs.sweep(agent, sid))  # 전에 못 닫은 탭
    if resume and not agent.has_conversation(sid):
        terminal, old_tab = retire(agent, sid, home, terminal)
        old_sid, sid, resume = sid, str(uuid.uuid4()), False
    agent.mark(sid, "starting", os.getpid())
    try:
        picked = packages.ok("agent-auth", ["pick"] + (["--token", token_name] if token_name else []))
        secret = picked.pop("token")
        old = agent.home("terminal", "get", "--id", sid) if resume else {"found": False}
        if resume and not terminal and old["found"]:
            terminal = old["terminal"]
        same = old["found"] and (not terminal or terminal == old["terminal"])
        anchor = agent.anchor(terminal, old["handle"] if same else None)  # 옛 탭이 걸린 워크트리를 잇는다(교대가 탭을 옮기지 않게)
        where = agent.launch_folder or agent.folder  # 들인 에이전트는 기록의 cwd(하위 폴더)에서 — 대화 기록 폴더가 cwd 로 정해진다
        args = ["resume" if resume else "start", "--folder", where, "--home", home, "--name", agent.name,
                "--session-id", sid, "--model", model]
        if prompt:
            args += ["--prompt", prompt]
        if terminal:
            args += ["--terminal", terminal]
        if anchor:
            args += ["--anchor", anchor]
        if same:
            args += ["--handle", old["handle"]] + tabs.tab_id_args(old.get("tab_id"))  # 기다리는 옛 탭이 걸리지 않았으면 worker-thread 가 닫고 새로
        tty = old_tty or agent.stopped_tty.get(sid)
        if resume and tty:
            args += ["--old-tty", tty]
        for name, value in sorted(agent.home("env", "get")["env"].items()):  # agent start --env 로 남긴 것 — 늘 넣는다
            args += ["--env", "%s=%s" % (name, value)]
        reach = agent.reach_line()
        if reach:
            args += ["--env", "%s=%s" % (REACH_ENV, reach)]  # worker-thread 는 뜻을 모르고 넘기기만 한다
        send = agent.send_line()
        if send:
            args += ["--env", "%s=%s" % (SEND_ENV, send)]
        args += ["--env", "%s=%s" % (parent.ENV, agent.name)]  # 그 세션이 부르는 agent 가 부른 쪽(부모)을 안다
        up = parent.peek(agent, agent.notes)  # 그 세션의 부모 이름 — 다른 축이 STUDIO_SEND 로 부모에게 보낼 받는 쪽
        if up and up.get("name"):
            args += ["--env", "%s=%s" % (PARENT_ENV, up["name"])]
        fill_state(agent)
        got = agent.thread(*args, stdin=secret + "\n")
        del secret
        agent.notes.extend(t for t in got.get("notices") or [] if t not in agent.notes)
        if got["tab"] == "new":
            tab = got
            # 다른 터미널로 바꿔 띄웠으면 옛 탭은 건네지 않았다 — 다음 살핌이 닫게 적어 둔다
            tabs.leave(agent, old, got.get("old_tab") if same or not old["found"] else {"handle": old["handle"]})
        up, seen = rest.until_state(agent, sid, lambda s: s["state"] not in GONE, tuning.seconds(START_WAIT))
        if not up:
            raise NotUp("%g초 안에 돌고 있음으로 확인되지 않았다(마지막 상태 %s)"
                        % (tuning.seconds(START_WAIT), seen["state"]))
        if tab:
            agent.home("terminal", "put", "--id", sid, "--terminal", tab["terminal"], "--handle", tab["handle"],
                       *tabs.tab_id_args(tab.get("tab_id")))
        agent.home("token", "put", "--id", sid, "--name", picked["name"])
        agent.unmark(sid)
    except Stop as stop:
        notes = undo_launch(agent, sid, home, tab)
        raise again(stop, "%s%s" % (stop, ("\n치움: " + "; ".join(notes)) if notes else ""))
    kept = agent.home("terminal", "get", "--id", sid)
    return {"name": agent.name, "machine": agent.machine, "folder": agent.folder, "home": home,
            "session_id": sid, "resumed": bool(resume), "tab": got["tab"], "model": model,
            "terminal": kept.get("terminal"), "handle": kept.get("handle"), "token": picked["name"],
            "state": seen["state"], "anchor": got.get("anchor"), "worktree": got.get("worktree"),
            "replaced": got.get("replaced"), "replaced_reason": got.get("replaced_reason"), "fresh": FRESH if old_sid else None, "old_session_id": old_sid,
            "old_tab": old_tab or got.get("old_tab")}


def fill_state(agent):
    """띄우기 직전 — 홈 .claude.json 에 프리셋 칸의 빠진 꼭대기 열쇠만(agent-home claude-json: 1회 안내 창에 세션이 멈추지 않게,
    있는 홈도). 실패는 띄우기를 막지 않고 agent.notes 에 한 줄."""
    try:
        agent.home("claude-json")
    except Stop as stop:
        agent.notes.append(STATE_FAILED % packages.one_line(stop))


def undo_launch(agent, sid, home, tab):
    """이번 띄우기가 만든 것만 되돌린다: 떠 버린 Claude, 새로 연 탭, 우리의 표시."""
    notes = []
    steps = [("Claude 내림", lambda: down.stop_if_live(agent, sid))]
    if tab:
        steps.append(("탭 닫음", lambda: tabs.leave(agent, tab, agent.thread(
            "close", "--home", home, "--session-id", sid, *tabs.args_of(tab)))))
    steps.append(("표시 지움", lambda: agent.unmark(sid)))
    for label, step in steps:
        try:
            step()
            notes.append(label)
        except Stop as stop:
            notes.append("%s 실패(%s)" % (label, packages.one_line(stop)))
    return notes


def retire(agent, sid, home, terminal=None):
    """이을 대화가 없는 옛 세션을 거둔다: 닻을 먼저 고르고(없으면 아무것도 닫기 전에 멈춘다) → 기다리던 띄움 스크립트와
    탭을 닫고 → 그 세션 기록의 terminal·token·result 를 지운다(latest 가 다시 고르지 않게 — 토큰 이름이 없으면 고르지 않는다).
    (새로 띄울 터미널 프리셋, 결과에 실을 옛 탭 정리)."""
    kept = agent.home("terminal", "get", "--id", sid)
    if not terminal and kept["found"]:
        terminal = kept["terminal"]
    agent.anchor(terminal)
    args = ["close", "--home", home, "--session-id", sid]
    closed = agent.thread(*(args + tabs.args_of(kept)))
    agent.notes.extend(t for t in closed.get("notices") or [] if t not in agent.notes)
    tabs.leave(agent, kept, closed)
    for kind in ("terminal", "token", "result"):
        agent.home(kind, "remove", "--id", sid)
    return terminal, {key: closed.get(key) for key in ("handle", "closed", "gone", "launcher", "kept")}


# 살핌 붙이기 -------------------------------------------------------------------

def watch_row(agent):
    """결과 칸 watch: {"pid", "alive", "every"} — 살아 있는 것이 없으면 셋 다 비움."""
    got = agent.home("watch", "get")
    if not got["found"] or not got["alive"]:
        return dict(NO_WATCH)
    return {"pid": got["pid"], "alive": True, "every": got["every"]}


def attach(agent, notices, seen=None):
    """떠 있는 에이전트에 살아 있는 살핌 프로세스가 없으면 떼어 띄운다(겹쳐 띄우지 않는다). 결과 칸 watch.
    다른 기기의 에이전트면 그 기기에서 띄운다(spawn_watch). 못 붙여도 멈추지 않고 notices 에 알린다(부른 명령은 그대로 성공)."""
    try:
        if not agent.exists or not agent.home("show")["exists"]:
            return dict(NO_WATCH)
        row = watch_row(agent)
        if row["alive"]:
            return row
        if (seen or agent.state())["claude"]["state"] == "absent":
            return row
        return spawn_watch(agent)
    except Stop as stop:
        notices.append(ATTACH_FAILED % packages.one_line(stop))
        return dict(NO_WATCH)


def renew(agent, notices, seen=None):
    """살핌을 지금 코드로 다시 붙인다 — 손으로 부른 restart·rotate(판을 반영한 뒤 restart 만으로 살핌도 새 판이 되게).
    살아 있는 살핌이 있으면 내리고(down.end_watch) attach 로 새로 띄운다(Claude 가 내려가 있으면 띄우지 않는다 — 뒤에 띄우는 쪽이
    붙인다). 판을 견주지 않고 늘 간다: 떠 있는 scheduler 가 읽어 둔 코드는 밖에서 알 길이 없다(배포 폴더를 그 자리에서 갈아 끼우면
    경로가 같고, 판 표시를 기록에 두려면 살핌 기록·명령 줄의 꼴이 늘어난다).
    자기를 내리지 않는다: 이 프로세스가 그 살핌이거나 그 살핌이 띄운 한 번 보기면(이 기기) 그대로 둔다 — 살핌 안에서 부르는 rotate 는
    애초에 이 길을 타지 않는다(attach=False). 못 내리면 notices 에 알리고 떠 있던 것을 그대로 둔다(부른 명령은 그대로 성공).
    내린 옛 살핌이 CANCEL_WAIT 안에 끝나지 않으면 새 살핌을 붙인 뒤 notices 에 알리고 멈춘다(RENEW_LATE — Stop)."""
    row = dict(NO_WATCH)
    late = None
    try:
        if not agent.exists or not agent.home("show")["exists"]:
            return row
        row = watch_row(agent)
        if row["alive"] and agent.local and row["pid"] in (os.getpid(), os.getppid()):
            return row
        if row["alive"]:
            pid, ended = down.end_watch(agent)
            if not ended:
                late = RENEW_LATE % (pid, tuning.seconds(rest.CANCEL_WAIT))
    except Stop as stop:
        notices.append(RENEW_FAILED % packages.one_line(stop))
        return row
    row = attach(agent, notices, seen)
    if late:
        notices.append(late)
        raise Stop("\n".join([late] + [t for t in notices if t != late]))
    return row


def spawn_watch(agent):
    """살핌 프로세스를 **그 에이전트가 있는 기기에서** 떼어 내(scheduler spawn — 새 세션, 출력은 <홈>/watch.log) 띄우고, 그것이
    기록을 남길 때까지 기다린다(MARK_WAIT). 이 기기면 바로(spawn_here), 다른 기기면 실행 앞머리 너머로 그 기기의 모음 폴더 안
    scheduler spawn 을 불러(ssh 가 끝나도 살게 그쪽에서 떼어 띄운다 — coding-tools 검증 러너의 --spawn 과 같은 꼴) 그 기기의 모음 코드·
    세팅 파일(작업 경로를 cwd 로)로 돈다. 그 기기의 모음에 scheduler 가 없으면(나누기 전 판) 띄우지 않고 멈춘다 — `agent reach`
    로 그 기기의 모음을 맞추라고(옛 경로 다리는 걷었다, decisions "옛 살핌 경로와 그 다리를 걷었다"). 그 사이 다른 것이 먼저 적었으면(겹쳐 띄움) 띄운 것은 스스로 끝나고 먼저 적은 것을 돌려준다."""
    home = agent.home_path()
    log = os.path.join(home, WATCH_LOG)
    job = {"name": agent.name, "machine": agent.machine, "home": home, "cwd": agent.settings_cwd, "folder": agent.folder}
    if agent.local:
        pid = spawn_here(job)
        ended = lambda: not rest.alive(pid)
    else:
        entry, entry_agent = agent.kit_entry(SCHEDULER_REL), agent.kit_entry(AGENT_ENTRY)
        if not entry:
            raise Stop("그 기기(%s)의 모음 폴더를 정하지 못해 살핌 프로세스를 띄울 자리를 모른다" % agent.machine)
        if agent.there(["test", "-f", entry])[0] != 0:  # 그 기기의 모음이 scheduler 를 나누기 전 판
            raise Stop("그 기기(%s)의 모음에 scheduler 가 없다(나누기 전 판) — `agent reach %s` 로 그 기기의 모음을 맞춘 뒤 다시"
                       % (agent.machine, agent.machine))
        argv = ["python3", entry, "spawn"] + watch_args(job, "python3", entry_agent)
        code, out, err = agent.there(argv)
        try:
            pid = int(json.loads(out.strip().splitlines()[-1])["pid"])
        except (ValueError, IndexError, KeyError, TypeError):
            raise Stop("그 기기(%s)에서 살핌 프로세스를 띄우지 못했다(종료 코드 %d): %s"
                       % (agent.machine, code, packages.one_line(err or out)))
        ended = lambda: agent.there(["kill", "-0", str(pid)])[0] != 0
    end = time.time() + tuning.seconds(rest.MARK_WAIT)
    while True:
        got = agent.home("watch", "get")
        done = ended()
        if got["found"] and got["alive"] and (got["pid"] == pid or done):
            return {"pid": got["pid"], "alive": True, "every": got["every"]}
        if done:
            raise Stop("살핌 프로세스(pid %d, %s 기기)가 기록을 남기지 않고 끝났다 — %s 를 본다" % (pid, agent.machine, log))
        if time.time() >= end:
            if not agent.local:
                agent.there(["kill", "-TERM", str(pid)])
            raise Stop("살핌 프로세스(pid %d, %s 기기)가 %g초 안에 기록을 남기지 않았다 — %s 를 본다"
                       % (pid, agent.machine, tuning.seconds(rest.MARK_WAIT), log))
        time.sleep(tuning.seconds(rest.CHECK))


def watch_args(job, python, agent_entry):
    """scheduler run·spawn 에 건넬 인자 — 간격(조절 값, 부르는 쪽이 읽어 건넨다)·로그 <홈>/watch.log·cwd(세팅 파일을 그 저장소에서
    찾게)·SIGTERM 의 까닭, 그리고 명령 줄 셋(agent look --begin·look·--end). python·agent_entry 는 그 기기에서 이 입구를 부르는 길.
    {pid} 는 scheduler 가 제 pid 로, {why} 는 끝낸 까닭으로 바꿔 넣는다."""
    every = tuning.seconds(WATCH_EVERY)
    look = [python, agent_entry, "look", job["name"], "--machine", job["machine"], "--folder", job["folder"],
            "--home", job["home"], "--pid={pid}"]
    out = ["--every", repr(every), "--log", os.path.join(job["home"], WATCH_LOG), "--on-term=" + WATCH_TERM,
           "--begin", json.dumps(look + ["--begin", "--every", repr(every)], ensure_ascii=False),
           "--look", json.dumps(look, ensure_ascii=False),
           "--end", json.dumps(look + ["--end={why}"], ensure_ascii=False)]
    if job.get("cwd"):
        out += ["--cwd", job["cwd"]]
    return out


def spawn_here(job):
    """살핌 프로세스를 이 기기에서 떼어 띄운다(scheduler spawn — 새 세션, 출력은 <홈>/watch.log). 띄운 pid."""
    got = packages.ok("scheduler", ["spawn"] + watch_args(job, sys.executable, os.path.join(packages.PLUGIN_ROOT, AGENT_ENTRY)))
    return int(got["pid"])
