"""기록 자리 — <Claude 홈>/studio/duties/ (Claude 홈 = CLAUDE_CONFIG_DIR, 없으면 ~/.claude).

같은 홈을 여러 세션이 쓴다(같은 기기의 긱은 리드 홈을 같이 쓴다). 그래서 세션마다 따로 둔다:
- 에이전트 이름이 있는 세션(세션 환경 STUDIO_AGENT — 축 사이에 공유하는 약속): agents/<이름>.json. 이름은 교대·/clear 뒤에도
  그대로라 새 세션이 같은 duty 를 이어받는다.
- 이름이 없는 세션(손 세션·긱): sessions/<세션 id>.json. 훅은 입력의 session_id, 명령은 Claude Code 가 Bash 환경에 넣는
  CLAUDE_CODE_SESSION_ID 로 같은 열쇠를 푼다.

파일 꼴(파일 하나가 원본 — 명령만 고친다, 훅은 turn·session 만 적는다):
  {"next_number": 4,
   "duties": [{"n", "name", "text", "from", "at", "state": open|active|waiting|done,
               "wait": {"who", "why", "at", "check_by", "wake"}|null, "done": {"evidence", "at"}|null, "notes": [{"at", "text"}],
               "source": <가져온 장부 줄의 해시>|null}],
   "turn": {"at", "human": true|false, "writes": [{"cmd", "n", "at"}]},   ← UserPromptSubmit 이 턴마다 새로
   "session": {"id", "transcript"},                                        ← 훅이 마지막으로 본 세션
   "last_write_at": <마지막 쓰기 명령 시각>}
쓰기는 같은 폴더의 임시 파일에 다 쓴 뒤 바꿔치기(os.replace).
"""
import datetime
import json
import os
import re
import tempfile

AGENT_ENV = "STUDIO_AGENT"
SESSION_ENV = "CLAUDE_CODE_SESSION_ID"
NAME_CHARS = "A-Za-z0-9._-"  # 에이전트 이름 꼴의 글자(정규식 글자 묶음 안 — 이름 뒤 경계도 이것으로 가른다)
_NAME = re.compile(r"^[A-Za-z0-9][%s]{0,127}$" % NAME_CHARS)
_SESSION = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")


def now():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()


def parse_time(text):
    """ISO 시각(날짜만이면 그날 0시 UTC) → aware datetime, 못 읽으면 None."""
    if not isinstance(text, str) or not text:
        return None
    try:
        got = datetime.datetime.fromisoformat(text)
    except ValueError:
        return None
    return got if got.tzinfo else got.replace(tzinfo=datetime.timezone.utc)


def home(given=None, environ=None):
    env = os.environ if environ is None else environ
    found = given or env.get("CLAUDE_CONFIG_DIR") or os.path.join(env.get("HOME") or os.path.expanduser("~"), ".claude")
    return os.path.realpath(found)


def root(home_dir):
    return os.path.join(home_dir, "studio", "duties")


def key_of(session, environ):
    """("agents"|"sessions", 이름) 또는 None(가를 길이 없음). session: 훅 입력의 session_id(명령이면 None — 환경에서)."""
    name = (environ.get(AGENT_ENV) or "").strip()
    if name and _NAME.match(name):
        return "agents", name
    session = session if session is not None else environ.get(SESSION_ENV)
    if isinstance(session, str) and _SESSION.match(session):
        return "sessions", session
    return None


def valid_name(name):
    return bool(isinstance(name, str) and _NAME.match(name))


def label(key):
    return "%s/%s" % key


def path_of(home_dir, key):
    return os.path.join(root(home_dir), key[0], key[1] + ".json")


def load(home_dir, key):
    """저장 또는 None(없거나 못 읽음)."""
    try:
        with open(path_of(home_dir, key), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def fresh():
    return {"next_number": 1, "duties": [], "turn": None, "session": None, "last_write_at": None}


def save(home_dir, key, data):
    path = path_of(home_dir, key)
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".duties.", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
            f.write("\n")
        os.replace(temp, path)
    except BaseException:
        if os.path.exists(temp):
            os.unlink(temp)
        raise


def every(home_dir):
    """{"agents": {이름: 저장}, "sessions": {id: 저장}}."""
    out = {"agents": {}, "sessions": {}}
    for kind in out:
        folder = os.path.join(root(home_dir), kind)
        if not os.path.isdir(folder):
            continue
        for name in sorted(os.listdir(folder)):
            if name.endswith(".json") and not name.startswith("."):
                data = load(home_dir, (kind, name[:-len(".json")]))
                if data is not None:
                    out[kind][name[:-len(".json")]] = data
    return out


def mark_session(data, payload):
    """훅(UserPromptSubmit·Stop)이 지금 세션(id·대화 기록 자리)을 적는다. 새 세션의 SessionStart 는 이것을 '직전 세션'으로 읽는다
    (SessionStart 는 쓰지 않으므로 그때 적힌 것은 앞 세션의 것)."""
    sid = payload.get("session_id")
    if not isinstance(sid, str) or not sid:
        return
    transcript = payload.get("transcript_path") if isinstance(payload.get("transcript_path"), str) else None
    data["session"] = {"id": sid, "transcript": transcript}
