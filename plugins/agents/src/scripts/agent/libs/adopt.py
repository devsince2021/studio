"""이미 있는 손 세션 들이기(adopt) — 플러그인으로 띄우지 않은 Claude 세션(사람이 `claude --name <이름>` 으로 띄운 것)의 자리를 그대로
에이전트로 등록한다. 작업 경로·홈·브랜치는 플러그인이 만든 것이 아니므로 만들지도 치우지도 옮기지도 않는다.

등록 기록: 세팅 파일 agents.agent.adopted.<이름> = {"machine", "folder", "home", "session", "cwd", "adopted_at"}
(cwd: Claude 를 띄우는 자리 — 작업 경로 안 하위 폴더일 수 있다. 대화 기록 폴더 이름이 cwd 로 정해져 다른 자리에서 띄우면 대화를 못
잇는다. 없으면 작업 경로) — 기기마다 자리가 다른
경로라 커밋하지 않는 세팅 파일에 둔다(이 패키지 칸 agents.agent 안 — 세션 가리킴 표 sessions 와 같은 자리). 이 칸에 있는 것이 곧
"들인 에이전트"라는 표시다(따로 adopted: true 를 두지 않는다). Orca 관리 워크트리로 옮긴 에이전트(move --worktree —
libs/worktree.py)도 같은 칸에 적는다 — 새 자리가 계산식 자리가 아니라서. 그 기록에는 옛 작업 경로 moved_from·바탕 가지 base 가 더 붙고,
그 뒤로는 들인 에이전트와 같은 길이다(remove 는 등록만 푼다, 다른 기기로 옮기기·fetch·restore 는 거절 — 숨은 작업 경로로
되돌리기는 move --hidden 이 이 기록을 지운다).

판정은 한 벌이다: Agent.refresh 가 workspace show 로 계산식 자리(<기기 path>/<repo>-<이름>)를 받은 뒤 apply 가 이 기록을 보고,
그 이름·그 기기의 기록이 있으면 작업 경로·본 저장소 자리·있음·브랜치를 기록의 것으로 갈아 끼우고 홈을 agent-home 에 --home 으로
건넨다(pin). 모든 명령이 Agent 를 지나므로 "기록이 있으면 기록, 없으면 계산식" 한 길로 간다.

이 기기에서만 들인다(손으로 띄운 세션의 자리를 이 기기 파일로 확인한다). 들일 때 떠 있는 세션은 건드리지 않는다 — 상태·정보·살핌은
곧바로 붙고, 토큰 교체·띄움 스크립트·홈 설정에 더한 칸은 플러그인으로 다시 띄운 뒤부터다(--restart 는 쉬는 중·내려가 있을 때만).

플러그인: 들일 때 홈 설정과 함께 새 홈과 같은 플러그인 묶음(studio 모음의 플러그인 전부 — 질문 창 훅 등) 중 빠진 것을 켠다
(agent-home fill --studio-local — open 과 같은 코드). 이미 들인 것은 `agent fill <이름>`(멱등 — 등록 기록의 홈에 fill 만 다시).
플러그인이 만든 에이전트의 홈도 같다 — open 이 그때의 모음을 깔았어도 모음이 뒤에 자라면 빠진 것이 생긴다(이 기기의 홈만).
start·restart·state 는 빠진 것을 저절로 채우지 않고 알리기만 한다(MISSING) — 손으로 둔 홈의 설정을 고치는 것은 사람이 부른
명령으로만(부모는 처음 한 번만 세팅).

루트(--root): 인자로 밝힐 때만 부모 없이 들인다 — 부모 기록을 만들지 않는다("부모 기록이 없다 = 나무의 꼭대기" 한 판정, 등록 기록에도
따로 적지 않는다). 질문 창 훅은 지나가고 확인 창 알림은 보낼 곳이 없다. 부모를 밝히지 않았는데 부른 쪽을 모르면 지금처럼 멈추고
--parent 와 --root 를 함께 알린다. 그 홈에 이미 부모 기록이 있으면 --root 는 걷지 않고 멈춘다. start 에는 이 길이 없다(늘 부모).

세팅 파일이 없으면(찾는 차례가 가리키는 자리에) 빈 뼈대를 만든다 — 플러그인 가운데 세팅 파일을 만드는 곳은 여기 하나다. 칸 자리만이고
값(기기·저장소·커밋 이름·토큰)은 넣지 않는다. 칸의 꼴은 그 칸의 패키지가 낸다(workspace skeleton — place 의 칸, agent-auth·agent-home
config skeleton, 이 패키지 칸 SKELETON). 들이려면 place 로 이 기기를 알아야 하고(workspace show — place.machines·place.project) 홈
설정 채우기에 커밋 이름·메일(agents.agent-home.git)이 있어야 해서, 뼈대만으로는 끝까지 가지 못하고 채울 것을 알리며 멈춘다(뼈대는 남는다
— 다시 부르면 같은 안내, 채운 뒤 부르면 들인다). 토큰은 없어도 들인다(알리기만).
"""
import datetime
import os
import subprocess

from agent.libs import area, down, packages, parent, settings, tabs, up
from libs import settings as studio
from libs.errors import Stop

KEY = "adopted"
WHERE = "%s.%s" % (settings.WHERE, KEY)
REST = ("idle", "absent")  # --restart 가 받는 상태 — 일하는 중(busy)·확인 창(waiting)·우리 일이 걸린 중이면 거절
LATER = ("떠 있는 세션은 건드리지 않았다 — 상태·정보·살핌 프로세스는 지금부터 붙고, 토큰 교체·띄움 스크립트 관리·홈 설정에 더한 칸은 "
         "플러그인으로 다시 띄운 뒤부터 붙는다(쉴 때 agent restart %s)")
MISSING = "질문 창 훅 등 플러그인이 이 홈에 안 켜져 있다(%s) — agent fill %s"
RELEASED = "등록만 풀었다(작업 경로·홈·브랜치는 그대로)"
ROOT = ("루트로 들였다 — 부모 기록이 없다: 질문 창은 사용자에게 그대로 뜨고, 확인 창 알림은 보낼 곳이 없다(state·info 에는 보인다)")
BOTH = "--root 와 --parent 는 함께 주지 않는다(루트는 부모가 없다)"
OR_ROOT = "%s — 부모 없이 루트로 들이려면 --root"
HAS_PARENT = ("그 홈에 이미 부모 기록이 있다(%s, %s) — --root 는 그 기록을 걷지 않는다(부모가 있는 세션을 루트로 바꾸는 것은 들이기와 "
              "다른 일이다). 부모를 두고 들이려면 --root 없이(부른 쪽 또는 --parent 로 적는다)")
MADE = ("세팅 파일이 없어 빈 뼈대를 만들었다(%s — 칸 자리만, 값 없음, 0600, git 무시). 채울 것: place.machines(이 기기 — place 의 "
        "machines add)·place.project(손으로)·agents.agent-home.git(커밋 이름·메일, 손으로), 토큰(agents.agent-auth.tokens)은 골라서 "
        "agent-auth add — 안내는 place·agents 의 settings 스킬. 채운 뒤 같은 명령을 다시 부른다")
FILL_PLACE = ("place 로 이 기기와 자리를 알지 못해 들이지 않았다 — place.machines(이 기기)·place.project 를 채운 뒤 다시 부른다(place 의 "
              "settings 스킬): %s")
FILL_GIT = ("홈 설정을 채울 값이 모자라 들이지 않았다 — agents.agent-home.git(커밋 이름·메일)을 채운 뒤 다시 부른다(agents 의 settings "
            "스킬): %s")
DEFAULT_HOME = ("홈 %s 는 사용자 기본 홈(%s)이라 들이지 않는다 — 들이면 홈 설정 채우기가 그 홈의 settings.json 에 권한 건너뛰기"
                "(permissions.defaultMode bypassPermissions·skipDangerousModePermissionPrompt)와 다른 세션 글 받기(crossSessionInbound "
                "accept)를 더해, 그 홈으로 뜨는 모든 세션에 걸린다. 에이전트 전용 홈(CLAUDE_CONFIG_DIR=<다른 폴더>)으로 띄운 세션만 들인다")
NO_TOKENS = ("토큰 풀이 비어 토큰 교체를 못 한다 — agent-auth add 로 넣으면 그때부터 교체한다(손으로 띄운 세션은 플러그인으로 다시 띄운 "
             "뒤부터 — 쉴 때 agent restart %s)")  # 들인 에이전트의 remove 한 줄
NO_TOKEN = ("손으로 띄운 세션이라 토큰 이름 기록이 없다(%s) — 토큰 교체는 플러그인으로 다시 띄운 뒤부터 붙는다(agent restart)")
REFUSED = ("들인 에이전트(%s)는 %s 하지 않는다 — %s")
WHY = {"move": "본 체크아웃을 통째로 다른 기기로 옮기는 것은 범위 밖이다(작업 경로·홈은 플러그인이 만든 것이 아니다)",
       "fetch": "그 가지는 그 저장소(%s)에 바로 있다 — fetch 는 세팅 project 의 저장소로 받는 것이라 다른 저장소의 가지는 받지 않는다",
       "restore": "백업이 없다(move 를 하지 않으므로 백업도 만들지 않는다)",
       "move --worktree": "작업 경로가 이미 등록 기록의 자리다(플러그인이 계산한 작업 경로가 아니다) — 옮기지 않는다"}


# 등록 기록 ---------------------------------------------------------------------

def registry():
    """(세팅 파일 경로 또는 None, {이름: 기록}). 세팅 파일을 못 찾거나 칸이 없으면 빈 것 — 들인 에이전트가 없다는 뜻이다."""
    try:
        path = studio.find()
    except Stop:
        return None, {}
    try:
        _, section = studio.load(settings.KEYS)
    except Stop:
        return path, {}
    value = section.get(KEY) if isinstance(section, dict) else None
    return path, (dict(value) if isinstance(value, dict) else {})


def _save(path, value):
    studio.save(path, settings.KEYS + (KEY,), value)


def _merge(into, value):
    for key, item in value.items():
        if isinstance(item, dict) and isinstance(into.get(key), dict):
            _merge(into[key], item)
        else:
            into[key] = item
    return into


def skeleton():
    """빈 뼈대 — 칸마다 그 칸의 패키지가 낸 것을 모은다(이 패키지는 다른 칸의 꼴을 모른다)."""
    whole = {}
    for package, args in (("workspace", ["skeleton"]), ("agent-auth", ["config", "skeleton"]),
                          ("agent-home", ["config", "skeleton"])):
        _merge(whole, packages.ok(package, args))
    return _merge(whole, settings.skeleton())


def _tokens(name, notices):
    """토큰 풀이 비었으면 한 줄(들이기는 막지 않는다). 볼 수 없으면 그 까닭을 한 줄."""
    try:
        pool = packages.ok("agent-auth", ["show"])
    except Stop as stop:
        notices.append("토큰 풀을 보지 못했다 — %s" % " ".join(str(stop).split())[:200])
        return
    if not pool:
        notices.append(NO_TOKENS % name)


def problems(value):
    """config check — (이름마다 "있음"·"꼴 틀림", 문제 글 목록)."""
    if not isinstance(value, dict):
        return {}, ["%s 는 {이름: 기록} JSON 객체여야 한다" % KEY]
    shown, found = {}, []
    for name, entry in value.items():
        bad = (not isinstance(entry, dict) or not isinstance(entry.get("machine"), str)
               or not all(isinstance(entry.get(k), str) and entry[k].startswith("/") for k in ("folder", "home"))
               or not (entry.get("cwd") is None or (isinstance(entry["cwd"], str) and entry["cwd"].startswith("/"))))
        shown[name] = "꼴 틀림" if bad else "있음"
        if bad:
            found.append("%s %r: machine(글)·folder·home(절대 경로)이 있어야 한다" % (KEY, name))
    return shown, found


def names(machine):
    """그 기기에 들인 에이전트 이름들 — rotate --all 이 workspace list 의 이름에 더한다."""
    return sorted(name for name, entry in registry()[1].items()
                  if isinstance(entry, dict) and entry.get("machine") == machine)


# 한 벌 판정: Agent 에 기록 입히기 -------------------------------------------------

def apply(agent):
    """Agent.refresh 끝에서 부른다. 그 이름·그 기기의 등록 기록이 있으면 기록의 자리로 갈아 끼운다(없으면 계산식 그대로)."""
    agent.adopted = None
    agent.launch_folder = None  # 들인 에이전트의 띄울 자리(기록의 cwd) — 없으면 작업 경로
    agent.settings_cwd = agent.folder  # 살핌 프로세스의 cwd — 세팅 파일을 그 저장소에서 찾게
    entry = registry()[1].get(agent.name)
    if isinstance(entry, dict) and entry.get("machine") == agent.machine:
        _wear(agent, entry)


def _wear(agent, entry):
    agent.adopted = entry
    agent.settings_cwd = agent.root or agent.folder  # 이 기록이 든 세팅 파일의 본 저장소(작업 경로는 다른 저장소다)
    agent.folder = entry["folder"]
    agent.launch_folder = entry.get("cwd") or None
    agent.root = entry["folder"]  # 탭 자리 준비(Orca 등록)·닻은 그 저장소 기준
    agent.exists = os.path.isdir(entry["folder"])
    agent.branch = _branch(entry["folder"]) if agent.exists else None
    agent.base = None


def pin(agent, args):
    """agent-home 에 더 건넬 인자 — 들인 에이전트면 그 홈(--home). 백업 보기만은 기본 자리로 본다(agent-home 이 백업에는 --home 을
    받지 않는다 — 보기는 해가 없고, 바꾸는 백업 명령은 거절되게 둔다)."""
    if not agent.adopted or list(args[:2]) == ["backup", "show"]:
        return []
    return ["--home", agent.adopted["home"]]


def session(agent):
    """가장 최근 기록된 세션이 없을 때(플러그인으로 한 번도 안 띄움) 이을 세션 — 들일 때 적은 세션 id, 아니면 None."""
    return agent.adopted.get("session") if agent.adopted else None


def refuse(agent, verb):
    """move·fetch·restore 가 무엇을 하기 전에 부른다 — 들인 에이전트면 까닭과 함께 멈춘다."""
    if agent.adopted:
        why = WHY[verb] % agent.folder if "%s" in WHY[verb] else WHY[verb]
        raise Stop(REFUSED % (agent.name, verb, why))


def _git(folder, *args):
    return subprocess.run(["git", "-C", folder] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True)


def _branch(folder):
    done = _git(folder, "symbolic-ref", "--short", "-q", "HEAD")
    return done.stdout.strip() or None if done.returncode == 0 else None


# 들이기 ------------------------------------------------------------------------

def _inside(path, folder):
    path, folder = os.path.realpath(path), os.path.realpath(folder)
    return path == folder or path.startswith(folder.rstrip("/") + "/")


def _cwd(given, folder):
    """--cwd 확인 — 작업 경로 안 폴더(절대 경로). 다듬은 경로 또는 None."""
    if given is None:
        return None
    if not given.startswith("/") or not os.path.isdir(given) or not _inside(given, folder):
        raise Stop("--cwd 는 작업 경로(%s) 안의 있는 폴더(절대 경로)여야 한다: %s" % (folder, given))
    return os.path.normpath(given)


def _default_home(home, root=False):
    """홈이 사용자 기본 홈이면 멈춘다(실제 경로로 견준다): 늘 ~/.claude, 그리고 부른 세션의 CLAUDE_CONFIG_DIR — 단 --root 는
    부른 세션 자신을 루트로 들이는 길이라 CLAUDE_CONFIG_DIR 는 견주지 않는다(~/.claude 는 그래도 막는다)."""
    real = os.path.realpath(home)
    plain = os.path.join(os.path.expanduser("~"), ".claude")
    if real == os.path.realpath(plain):
        raise Stop(DEFAULT_HOME % (home, "~/.claude"))
    chosen = os.environ.get("CLAUDE_CONFIG_DIR")
    if chosen and not root and real == os.path.realpath(chosen):
        raise Stop(DEFAULT_HOME % (home, "CLAUDE_CONFIG_DIR — 부른 세션의 홈") + "(부른 세션 자신을 루트로 들이려면 --root)")


def _place(folder, home):
    """작업 경로·홈 확인(이 기기 파일로) — 다듬은 (작업 경로, 홈). 아니면 멈춘다."""
    for label, path in (("--folder", folder), ("--home", home)):
        if not isinstance(path, str) or not path.startswith("/"):
            raise Stop("%s 는 절대 경로여야 한다: %r" % (label, path))
    folder, home = os.path.normpath(folder), os.path.normpath(home)
    if not os.path.isdir(folder):
        raise Stop("작업 경로가 없다: %s" % folder)
    done = _git(folder, "rev-parse", "--show-toplevel")
    if done.returncode != 0 or os.path.realpath(done.stdout.strip()) != os.path.realpath(folder):
        raise Stop("작업 경로가 git 저장소의 꼭대기가 아니다: %s" % folder)
    if not os.path.isdir(home):
        raise Stop("홈이 없다: %s" % home)
    return folder, home


def _session(agent, given, notices, cwd=None):
    """이을 세션 id 와 떠 있는 것의 상태. 떠 있는 것(이 작업 경로에서 이 홈으로)이 하나면 그것(--session 은 같아야 한다), 둘 이상이면
    agent-home 이 멈춘다. 떠 있는 것이 없으면 --session(대화 기록이 있어야 한다), 그것도 없으면 이 작업 경로의 대화 기록이 하나일 때만
    그것 — 여럿이면 고르지 않고 멈춘다. 떠 있는 것은 cwd 가 작업 경로의 하위 폴더여도 이 작업 경로의 것이다 — 그 cwd(없으면 --cwd)를
    기록의 cwd 로 둔다(다시 띄울 자리). 대화 기록 찾기도 --cwd 가 있으면 그 자리의 열쇠로."""
    meta = agent.home("meta")
    if meta["others"]:
        notices.append("이 홈을 다른 폴더에서 쓰는 Claude 가 있다(%s) — 그것은 이 에이전트가 아니다"
                       % ", ".join("%s(pid %s)" % (row["cwd"], row["pid"]) for row in meta["others"]))
    if meta["running"]:
        sid = meta.get("session_id")
        if given and given.lower() != (sid or "").lower():
            raise Stop("떠 있는 세션은 %s 인데 --session 은 %s 다 — 들이지 않았다" % (sid, given))
        if not sid:
            raise Stop("떠 있는 세션의 세션 id 를 읽지 못했다(pid %s)" % meta.get("pid"))
        if meta.get("name") != agent.name:
            notices.append("떠 있는 세션의 등록 이름은 %r 이다 — 플러그인으로 다시 띄우면 %r 로 뜬다" % (meta.get("name"), agent.name))
        if not agent.has_conversation(sid):
            notices.append("떠 있는 세션(%s)의 대화 기록이 아직 없다 — 다시 띄우면 새 대화로 뜬다" % sid)
        where = meta.get("cwd")
        if where and not _inside(where, agent.folder):
            raise Stop("떠 있는 세션의 자리(%s)가 작업 경로 %s 밖이다" % (where, agent.folder))
        if cwd and where and os.path.realpath(where) != os.path.realpath(cwd):
            raise Stop("떠 있는 세션은 %s 에서 떠 있는데 --cwd 는 %s 다 — 들이지 않았다" % (where, cwd))
        agent.adopted["cwd"] = where or cwd
        return sid
    agent.adopted["cwd"] = cwd
    if given:
        if not agent.has_conversation(given):
            raise Stop("이을 대화가 없다(세션 %s 의 대화 기록이 홈 %s 에 없다)" % (given, agent.adopted["home"]))
        return given.lower()
    talks = agent.home("talks", *(["--cwd", cwd] if cwd else []))["talks"]
    if not talks:
        raise Stop("이을 대화가 없다 — 떠 있는 세션도, 이 작업 경로의 대화 기록도 없다(홈 %s)" % agent.adopted["home"])
    if len(talks) > 1:
        raise Stop("이 작업 경로의 대화 기록이 %d개라 고르지 않는다 — --session 으로 준다(새것부터: %s)" % (
            len(talks), ", ".join("%s(%s)" % (row["id"], row["modified"]) for row in talks[:5])))
    return talks[0]["id"]


def adopt(name, folder, home, session_id=None, model=None, env=None, restart=False, cwd=None, parent_name=None,
          root=False):
    """이미 있는 자리(작업 경로·홈·대화)를 이 기기의 에이전트로 등록한다. 무엇을 바꾸기 전에 다 본다: 자리, 부모(--parent, 아니면
    부른 쪽 — libs/parent.py, --root 면 없음), 이름이 비었는지(계산식 작업 경로·등록 기록), 같은 작업 경로가 이미 들어와 있는지, 이을
    세션, --restart 면 쉬는 중인지, 홈 설정을 채울 값. 하나라도 아니면 아무것도 바꾸지 않고 멈춘다 — 세팅 파일이 없을 때 만든 빈 뼈대만
    남는다(머리말). 그 뒤 ① 홈 설정의 빠진 칸 채우기(agent-home fill — 백업 하나) ② --env 를 에이전트 기록에 ③ 부모를 그 홈의 기록
    자리에(루트면 없음) ④ 등록 기록 쓰기 ⑤ 떠 있으면 살핌 프로세스 붙이기, --restart 면 같은 대화로 플러그인이 다시 띄우기."""
    from agent.libs import flow  # flow 가 이 모듈을 쓰므로 여기서
    if root and parent_name:
        raise Stop(BOTH)
    if model is not None and not restart:
        raise Stop("--model 은 --restart 와 함께 준다(띄울 때만 쓴다)")
    model = flow.launch_model(model) if restart else None
    env = flow.check_env(env)
    folder, home = _place(folder, home)
    _default_home(home, root)
    cwd = _cwd(cwd, folder)
    spot = studio.where()
    made = None if spot and os.path.exists(spot) else studio.create(skeleton())  # 자리를 못 정하면 find 의 까닭으로 멈춘다
    try:
        return _adopt(flow, name, folder, home, session_id, model, env, restart, cwd, parent_name, root)
    except Stop as stop:
        if made:
            raise Stop("%s\n%s" % (MADE % made["file"], stop))
        raise


def _adopt(flow, name, folder, home, session_id, model, env, restart, cwd, parent_name, root):
    fence = area.of(name) or {}  # 무엇을 바꾸기 전에 — 영역 칸의 꼴이 틀리면 여기서 멈춘다
    row = None
    if not root:
        try:
            row = parent.decide(parent_name)  # 무엇을 바꾸기 전에 — 부른 쪽을 모르면 여기서 멈춘다
        except Stop as stop:
            raise Stop(OR_ROOT % stop if not parent_name else stop)
    path, book = registry()
    if path is None:
        studio.find()  # 세팅 파일을 못 찾은 까닭으로 멈춘다
    if name in book:
        raise Stop("이름 %s 는 이미 들인 에이전트다(%s) — 다시 들이려면 먼저 remove" % (name, book[name].get("folder")))
    taken = [other for other, entry in book.items() if isinstance(entry, dict) and entry.get("folder") == folder]
    if taken:
        raise Stop("작업 경로 %s 는 이미 %s 로 들어와 있다" % (folder, taken[0]))
    try:
        agent = flow.Agent(name)
    except Stop as stop:
        raise Stop(FILL_PLACE % stop)
    if not agent.local:
        raise Stop("이 기기의 자리만 들인다(%s)" % agent.machine)
    if agent.exists:
        # 계산식 자리(<path>/<repo>-<이름>)에 무언가 있다 — --folder 가 바로 그 자리면 같은 자리를 가리키니 부딪힘이 아니다.
        # 그래도 그 이름으로 플러그인이 만든 홈(계산식 홈)이 있으면 플러그인 에이전트라 들이지 않는다.
        if os.path.realpath(agent.folder) != os.path.realpath(folder):
            raise Stop("이름 %s 의 작업 경로가 이미 있다(%s) — 다른 이름으로 들인다" % (name, agent.folder))
        if agent.home("show")["exists"]:
            raise Stop("이름 %s 는 플러그인이 만든 에이전트다(홈 %s 가 있다) — 들이지 않는다" % (name, agent.home_path()))
    entry = {"machine": agent.machine, "folder": folder, "home": home, "session": None, "cwd": None,
             "adopted_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds")}
    _wear(agent, entry)
    if root:
        kept = parent.get(agent)  # 깨졌으면 hierarchy 의 까닭으로 멈춘다
        if kept:
            raise Stop(HAS_PARENT % (kept["name"], kept["kind"]))
    notices = []
    entry["session"] = sid = _session(agent, session_id, notices, cwd)
    if entry["cwd"] and os.path.realpath(entry["cwd"]) == os.path.realpath(folder):
        entry["cwd"] = None  # 작업 경로 그 자리면 따로 적지 않는다
    agent.launch_folder = entry["cwd"]
    seen = agent.state()
    if restart and seen["state"] not in REST:
        raise Stop("--restart 는 쉬는 중·내려가 있을 때만 — 지금 %s 다(아무것도 하지 않았다)" % seen["state"])
    try:
        fill(agent, "--check")  # 홈 설정에 넣을 값(커밋 이름·메일)이 있는지 — 쓰기 전에
    except Stop as stop:
        raise Stop(FILL_GIT % stop)
    filled = fill(agent)
    notices.extend(filled.get("notices") or [])
    fenced = area.fence(agent, notices, fence)
    if env:
        agent.home("env", "put", *[x for pair in env for x in ("--pair", pair)])
    written = parent.put(agent, row, parent.BY_ADOPT) if row else {"parent": None, "replaced": None}
    if written["replaced"]:
        notices.append("그 홈에 있던 부모 기록(%s)을 바꿨다" % written["replaced"]["name"])
    if root:
        notices.append(ROOT)
    book[name] = entry
    _save(path, book)
    _tokens(name, notices)
    out = {"name": name, "machine": agent.machine, "folder": folder, "cwd": entry["cwd"] or folder, "home": home,
           "branch": agent.branch,
           "session_id": sid, "state": seen["state"], "registered": {"file": path, "at": "%s.%s" % (WHERE, name)},
           "settings": filled, "fence": fenced, "parent": written["parent"], "watch": dict(flow.NO_WATCH), "restarted": None,
           "notices": notices}
    if restart:
        try:
            if seen["state"] != "absent":
                down.stop_now(agent, sid)
            # 손 세션이 돌던 탭의 tty 를 건넨다 — 그 탭에 기록된 손잡이가 없으면(손 탭) 닫지 않고 tty 로 알리기만 한다
            out["restarted"] = flow.start(name, model=model, tell=False, old_tty=agent.stopped_tty.get(sid))
            out["watch"] = out["restarted"].get("watch") or out["watch"]
            out["state"] = out["restarted"]["state"]
            notices.extend(out["restarted"].get("notices") or [])
        except Stop as stop:
            notices.append("등록은 됐다 — 다시 띄우지 못했다: %s" % " ".join(str(stop).split())[:300])
            out["state"] = agent.state()["state"]
        return out
    if seen["state"] != "absent":
        notices.append(LATER % name)
    out["watch"] = up.attach(agent, notices, seen)
    return out


def fill(agent, *extra):
    """agent-home fill --studio-local — 켜짐은 실제로 Claude 를 띄우는 자리(들인 에이전트는 등록 기록의 cwd, 없으면 작업 경로)의
    프로젝트 설정(.claude/)도 본다(--cwd). 작업 경로와 띄우는 자리가 다를 수 있다(하위 폴더에서 띄운 들인 세션)."""
    return agent.home("fill", "--studio-local", "--cwd", agent.launch_folder or agent.folder, *extra)


def refill(name):
    """에이전트의 홈에 fill 만 다시(설정의 빠진 칸과 플러그인 묶음의 빠진 것). 두 번 불러도 같다. 들인 에이전트는 등록 기록의 홈,
    플러그인이 만든 에이전트는 open 이 연 홈 — open 이 그때의 모음을 깔았어도 모음이 뒤에 자라면 빠진 것이 생긴다.
    이 기기의 홈만(--studio-local 은 이 기기의 모음으로 견준다 — 들인 에이전트도 이 기기에서만 들인다)."""
    from agent.libs import flow
    agent = flow.Agent(name)
    if not agent.adopted and not (agent.exists and agent.home("show")["exists"]):
        raise Stop("%s 의 홈이 없다 — fill 은 있는 에이전트의 홈에만(새 홈은 agent start)" % name)
    if not agent.local:
        raise Stop("%s 는 다른 기기(%s)의 에이전트다 — fill 은 이 기기의 홈에만(이 기기의 모음으로 견준다)" % (name, agent.machine))
    fence = area.of(name) or {}  # 쓰기 전에 — 영역 칸의 꼴이 틀리면 여기서 멈춘다
    filled = fill(agent)
    notices = list(filled.get("notices") or [])
    fenced = area.fence(agent, notices, fence)
    return {"name": name, "machine": agent.machine, "home": filled["home"], "settings": filled, "fence": fenced,
            "notices": notices}


def tell_missing(agent, notices):
    """이 기기의 에이전트 홈(들인 홈·플러그인이 만든 홈)에 플러그인 묶음이 빠져 있으면 notices 에 한 줄(MISSING) — 채우지 않는다.
    볼 수 없으면 그 까닭을 한 줄. 홈이 아직 없는 플러그인 에이전트는 말하지 않는다."""
    if not agent.local:
        return
    if not agent.adopted and not (agent.exists and agent.home("show")["exists"]):
        return
    try:
        seen = fill(agent, "--check")
    except Stop as stop:
        notices.append("이 홈의 플러그인을 보지 못했다 — %s" % " ".join(str(stop).split())[:200])
        return
    if seen.get("plugins"):
        notices.append(MISSING % (", ".join(seen["plugins"]), agent.name))


def release(agent):
    """들인 에이전트의 discard(remove 의 끝) — 등록만 푼다. absent 일 때만. 살핌 프로세스를 내리고, 플러그인이 띄운 것(기록된 세션마다
    띄움 스크립트·탭)을 닫고, 들일 때 적은 부모 기록을 걷고(그 세션은 다시 플러그인 밖 — 나무의 꼭대기), 등록 기록을 지운다.
    작업 경로·홈·브랜치·홈 안 다른 기록은 그대로 둔다(플러그인이 만든 것이 아니다)."""
    seen = agent.state()
    if seen["state"] != "absent":
        raise Stop("absent 일 때만 등록을 푼다(상태 %s)" % seen["state"])
    down.end_watch(agent)
    closings = []
    agent.notes.extend(tabs.sweep(agent))  # 전에 못 닫은 탭
    home = agent.home_path()
    for row in agent.home("records")["records"]:
        args = ["close", "--home", home, "--session-id", row["id"]]
        if row["terminal"]:
            args += tabs.args_of(agent.home("terminal", "get", "--id", row["id"]))
        closed = agent.thread(*args)
        closings.append({"session_id": row["id"], "closed": closed["closed"], "gone": closed["gone"],
                     "launcher": closed["launcher"], "kept": closed.get("kept")})
        agent.notes.extend(t for t in closed.get("notices") or [] if t not in agent.notes)  # 닫지 않은 탭의 까닭
    dropped = parent.drop(agent)
    path, book = registry()
    book.pop(agent.name, None)
    _save(path, book)
    return {"name": agent.name, "machine": agent.machine, "tabs": closings, "home": False, "ignore_line": None,
            "folder": None, "branch": None, "backup": None, "released": True, "parent": dropped["parent"],
            "kept": {"folder": agent.folder, "home": home, "branch": agent.branch}}
