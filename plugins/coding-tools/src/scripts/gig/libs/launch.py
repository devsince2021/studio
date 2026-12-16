"""긱 띄우기. 탭을 만들 때의 --command 한 줄로만 띄운다(탭에 글을 쳐 넣지 않는다).

한 줄: mkdir <홈>/.gig-once/<띄움 id> 2>/dev/null || exit 0; cd <작업 경로> && CLAUDE_CONFIG_DIR=<홈> [CLAUDE_CODE_OAUTH_TOKEN="$(cat <임시 파일>; rm -f <임시 파일>)"]
       claude --dangerously-skip-permissions --permission-mode bypassPermissions --name <이름> --model <모델>
              --settings <설정 파일> (--session-id <새 id> | --resume <이을 id>) <첫 지시>

- 한 번 잠금: 한 줄 앞의 mkdir 은 같은 띄움이 두 번 돌지 않게 한다 — 멎은 터미널(orca)에 연 탭이 늦게 떠도, 이미 fallback
  (detached)으로 뜬 긱 다음에 두 번째 claude 가 같은 대화로 뜨지 않는다. 하루 지난 잠금 칸은 띄울 때 치운다.
- 권한 모드: 한 줄에 늘 bypass 를 박는다 — 홈의 defaultMode 와 상관없이 모든 긱(open·relaunch·move)이 같은 모드로 뜬다
  (모드가 갈리면 세션끼리 글 받기에 허락 창이 뜬다). 긱 설정 파일에도 같은 defaultMode 를 둔다(work.settings_for).

- 모델: 한 줄에 늘 --model 을 박는다(홈 settings 의 model 은 /model 한 번에 바뀌어 믿지 않는다). fable 은 띄우기 전에 거절한다.
- 세션 id: 새로 띄울 때는 id 를 정해(--session-id, 주지 않으면 새 uuid) 넘기고 돌려준다 — 같은 대화를 이어 띄울 수 있게.
  --resume 이면 그 id 의 대화 기록(<홈>/projects/*/<id>.jsonl)이 있어야 띄운다(없으면 멈춤 — 새 대화로 바꿔 띄우지 않는다).
- 계정: account.resolve — 이 프로세스의 환경 → 마더 세션 Claude 프로세스의 환경 → 없음. 토큰이 있으면 --token-dir 안의
  0600 임시 파일에 써서 넘긴다(값은 한 줄·출력·기록 어디에도 글자로 남지 않는다, 띄운 쪽이 읽자마자 지운다).
  토큰이 없고 홈에 로그인이 없으면(home_login no) 아무것도 만들기 전에 멈춘다. 밖에 내는 것은 지문뿐.
- 띄운 뒤 확인: 프리셋에 read 가 있으면 조절 값 CODING_TOOLS_GIG_LOGIN_CHECK_SECONDS 초 동안 탭 화면에 로그인 없음 표지(NOT_LOGGED_IN)가 뜨는지 본다.
  뜨면 그 긱을 내리고(SIGTERM) 탭을 닫고 이번에 켠 신뢰 칸을 거둔 뒤 멈춘다.
- 새 작업 경로는 홈 .claude.json 에 신뢰 등록한다(새로 켰는지 trust_added 로 알린다).
- 탭을 열기 전에 터미널 프리셋의 준비 단계(tabs.prepare — orca 면 저장소 등록)를 돈다. 준비가 안 되면 아무것도 만들기 전에 멈추고,
  이번에 준비했으면 결과 notices 에 한 줄. 터미널이 멎었으면 준비·열기가 fallback(detached — Orca 없이 분리된 pty)으로 넘어가고
  결과 terminal 이 그 이름이 된다(그 알림과 붙어 보는 법도 notices 에).
- 시험용: claude 명령 CODING_TOOLS_GIG_CLAUDE. 조절 값은 libs/tuning.py(플러그인 src/.env.production, 같은 이름의 환경 변수가 이김).
"""
import glob
import json
import os
import re
import shlex
import tempfile
import time
import uuid

from gig.libs import account, sessions, tabs, trust
from libs import tuning
from libs.errors import Stop

TOKEN_ENV = account.TOKEN_ENV
NOT_LOGGED_IN = ("Not logged in", "Please run /login", "Invalid API key")
ONCE = ".gig-once"
ONCE_KEEP_SECONDS = 86400


def once_mark(home):
    """이번 띄움의 한 번 잠금 칸(<홈>/.gig-once/<새 id>) — 그 폴더를 만들고 하루 지난 칸은 치운다. 칸 자체는 한 줄의 mkdir 이 만든다."""
    folder = os.path.join(home, ONCE)
    os.makedirs(folder, exist_ok=True)
    for old in glob.glob(os.path.join(folder, "*")):
        try:
            if time.time() - os.path.getmtime(old) > ONCE_KEEP_SECONDS:
                os.rmdir(old)
        except OSError:
            pass
    return os.path.join(folder, uuid.uuid4().hex)


def check_model(model):
    """띄울 모델 값. 비었거나 fable 을 담으면(대소문자 무시) 멈춘다 — 그 밖(opus·sonnet·haiku·전체 모델 id)은 통과."""
    value = (model or "").strip()
    if not value:
        raise Stop("--model 이 비었다 — 긱은 늘 모델을 박아 띄운다")
    if re.search("fable", value, re.I):
        raise Stop("모델 %r 거절 — fable은 띄우지 않는다 — 설정의 model을 고쳐라" % value)
    return value


def transcript(home, session_id):
    """그 세션 id 의 대화 기록 파일(<홈>/projects/*/<id>.jsonl) 또는 None."""
    if not session_id or not re.match(r"^[0-9A-Za-z-]+$", session_id):
        return None
    found = sorted(glob.glob(os.path.join(home, "projects", "*", session_id + ".jsonl")))
    return found[0] if found else None


def _token_file(token_dir, token):
    if not token_dir or not os.path.isabs(token_dir) or not os.path.isdir(token_dir):
        raise Stop("계정 토큰을 넘길 --token-dir(있는 폴더의 절대 경로)가 필요하다")
    old = os.umask(0o077)
    try:
        fd, path = tempfile.mkstemp(prefix=".gig-token.", dir=token_dir)
    finally:
        os.umask(old)
    with os.fdopen(fd, "w") as f:
        f.write(token)
    os.chmod(path, 0o600)
    return path


def check_agents(agents):
    """--agents 글 — 비지 않은 JSON 객체(하위 에이전트 이름 → 정의)여야 한다. 그대로(글) 돌려준다, 없으면 None."""
    if agents is None:
        return None
    try:
        value = json.loads(agents)
    except ValueError as error:
        raise Stop("--agents 가 JSON 이 아니다: %s" % error)
    if not isinstance(value, dict) or not value:
        raise Stop("--agents 는 비지 않은 JSON 객체(하위 에이전트 이름 → 정의)다: %r" % agents[:200])
    return agents


def command_line(worktree, home, name, model, settings, prompt, token_path, session_id=None, resume=None, once=None,
                 agents=None):
    claude = os.environ.get("CODING_TOOLS_GIG_CLAUDE") or "claude"
    parts = ["mkdir", shlex.quote(once), "2>/dev/null", "||", "exit", "0;"] if once else []
    parts += ["cd", shlex.quote(worktree), "&&", "CLAUDE_CONFIG_DIR=" + shlex.quote(home)]
    if token_path:
        q = shlex.quote(token_path)
        parts.append('%s="$(cat %s; rm -f %s)"' % (TOKEN_ENV, q, q))
    parts += [claude, "--dangerously-skip-permissions", "--permission-mode", "bypassPermissions", "--name", shlex.quote(name),
              "--model", shlex.quote(check_model(model)), "--settings", shlex.quote(settings)]
    if agents:
        parts += ["--agents", shlex.quote(check_agents(agents))]  # 긱 하위 에이전트 역할(이름·description·prompt·model)
    if resume:
        parts += ["--resume", shlex.quote(resume)]
    elif session_id:
        parts += ["--session-id", shlex.quote(session_id)]
    parts.append(shlex.quote(prompt))
    return " ".join(parts)


def _login_missing(terminal, handle, seconds):
    """띄운 뒤 seconds 동안 탭 화면에 로그인 없음 표지가 뜨면 그 표지, 아니면 None(읽을 길이 없어도 None)."""
    deadline = time.time() + seconds
    while True:
        screen = tabs.read_tab(terminal, handle)
        if screen is None:
            return None
        for mark in NOT_LOGGED_IN:
            if mark in screen:
                return mark
        if time.time() >= deadline:
            return None
        time.sleep(tuning.seconds("CODING_TOOLS_GIG_POLL_SECONDS"))


def launch(worktree, home, name, model, settings, prompt, terminal, token_dir, wait, session_id=None, resume=None,
           given=None, agents=None):
    """given: (토큰, 그 출처) — 부르는 쪽이 표준 입력으로 건넨 토큰(--token-stdin). 없으면 마더 세션을 찾는다(account.resolve).
    agents: claude --agents 로 실을 하위 에이전트 정의 JSON 글(없으면 싣지 않는다)."""
    model = check_model(model)
    agents = check_agents(agents)
    for label, path in (("--worktree", worktree), ("--home", home)):
        if not path or not os.path.isabs(path) or not os.path.isdir(path):
            raise Stop("%s 는 있는 폴더의 절대 경로다: %r" % (label, path))
    if not os.path.isabs(settings) or not os.path.isfile(settings):
        raise Stop("--settings 는 있는 파일의 절대 경로다: %r" % settings)
    try:
        with open(settings, encoding="utf-8") as f:
            json.load(f)
    except ValueError as error:
        raise Stop("--settings 가 JSON 이 아니다: %s" % error)
    if not name.strip() or not prompt.strip():
        raise Stop("--name·--prompt 가 비었다")
    if resume and session_id:
        raise Stop("--session-id 와 --resume 은 함께 주지 않는다")
    if resume and transcript(home, resume) is None:
        raise Stop("이을 대화 기록이 없다(%s/projects/*/%s.jsonl) — 새 대화로 바꿔 띄우지 않는다(맥락을 잃는다)"
                   % (home, resume))
    if sessions.find(home, worktree, name) is not None:
        raise Stop("같은 이름의 긱이 이미 돈다: %s" % name)
    token, report = account.given(*given) if given else account.resolve(home)
    if token is None and report["home_login"] == "no":
        raise Stop("긱에 줄 계정이 없다 — 마더 세션에 토큰이 없고(%s) 홈(%s)에 로그인도 없다"
                   % (report["mother"]["state"], home))
    if not resume:
        session_id = session_id or str(uuid.uuid4())
    ready = tabs.prepare(terminal, worktree)  # 탭을 열 수 있게(같은 기기든 다른 기기든 이 기기에서 — 긱이 있는 기기)
    token_path = _token_file(token_dir, token) if token else None
    trust_added = False
    try:
        trust_added = trust.add(home, worktree)
        once = once_mark(home)
        line = command_line(worktree, home, name, model, settings, prompt, token_path, session_id, resume, once, agents)
        del token
        terminal, handle, opened = tabs.open_tab(ready["terminal"], worktree, name, line, once)
    except BaseException:
        if token_path and os.path.exists(token_path):
            os.remove(token_path)
        if trust_added:
            trust.remove(home, worktree)
        raise
    seen = sessions.wait_for(home, worktree, name, wait)
    token_left = False
    if token_path:
        deadline = time.time() + max(wait, 1)
        while os.path.exists(token_path) and time.time() < deadline:
            time.sleep(tuning.seconds("CODING_TOOLS_GIG_TOKEN_STEP_SECONDS"))
        if os.path.exists(token_path):
            os.remove(token_path)
            token_left = True
    mark = _login_missing(terminal, handle, tuning.seconds("CODING_TOOLS_GIG_LOGIN_CHECK_SECONDS"))
    if mark:
        found = sessions.find(home, worktree, name)
        if found is not None:
            sessions.stop(found.get("pid"), max(wait, 1))
        try:
            tabs.close_tab(terminal, handle)
        except Stop:
            pass
        if trust_added:
            trust.remove(home, worktree)
        raise Stop("긱이 로그인 없이 떴다(화면에 '%s') — 내리고 탭을 닫았다. 계정: %s, 마더 세션 %s, 홈 로그인 %s"
                   % (mark, report["source"], report["mother"]["state"], report["home_login"]))
    accounts = {"env": "token", "mother": "mother-token", "none": "home-login"}
    return {"name": name, "worktree": worktree, "home": home, "terminal": terminal, "handle": handle,
            "model": model, "settings": settings, "trust_added": trust_added, "account": accounts[report["source"]],
            "fingerprint": report["fingerprint"], "mother": report["mother"]["state"],
            "home_login": report["home_login"], "token_file_left": token_left, "pid": seen["pid"],
            "tty": tabs.tty_of_pid(seen["pid"]),  # 그 긱이 도는 탭의 tty — 나중에 탭을 닫기 전에 셸만 남았는지 볼 길
            "session_id": seen["session_id"] or (resume or session_id), "asked_session_id": resume or session_id,
            "resumed": bool(resume), "state": seen["state"], "login_checked": tabs.can_read(terminal),
            "opened_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "notices": ready["notices"] + opened}
