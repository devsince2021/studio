"""세션 id 아래로 묶어 두는 기록(terminal·token·state·result). 값이 어디서 왔는지는 모른다 — 맡아 두기만 한다.

자리: <홈>/records/<세션 id>.json, 세션 id 하나에 파일 하나. 꼴:
    {"id": <세션 id>,
     "terminal": {"terminal": <프리셋 이름>, "handle": <손잡이>, "written_at": <로컬 ISO 8601>},
     "token": {"name": <토큰 이름>, "written_at": …},
     "state": {"state": <starting|stopping>, "pid": <지켜보는 프로세스 번호 또는 null>,
               "pid_exec": <그 프로세스가 도는 기기의 실행 앞머리 또는 null(홈의 기기)>,
               "started": <적을 때 그 기기에서 읽은 그 프로세스의 시작 시각 또는 null(pid 없음·못 읽음) — pid 재사용 거름>,
               "what": <그 표시를 남긴 쪽이 하려는 일 한 낱말 또는 null>, "note": <붙여 둔 한 줄 또는 null>, "written_at": …},
     "result": {"what": <한 일>, "outcome": <done|failed|cancelled>, "detail": <한 줄 또는 null>, "written_at": …,
                "handoff": <JSON 객체(준 때만 — 교대 직전 인계 걸음의 결과, 맡아 두기만)>,
                "told": true(알렸다고 적었을 때만 — 다음 put 이 지운다)},
     "alert": {"since": <알린 일이 시작된 때 — 같은 일인지 가르는 글>, "count": <그 일을 알린 횟수>, "written_at": <마지막 알린 때>},
     "alert:<종류>": {alert 와 같은 꼴 — 부르는 쪽이 이름 붙인 알림 종류마다 따로, count 0(켜졌으나 아직 알리지 못함)도 받는다}}
alert 는 무엇을 누구에게 알렸는지 모른다 — 같은 일(since)을 몇 번 알렸고 마지막이 언제인지만 맡아 둔다. 종류 이름의 뜻도 모른다.
없는 칸은 열쇠째 없다. 남은 칸이 없으면 파일을 지운다.
쓰기는 그 파일을 읽어(없으면 새로) 해당 칸만 바꾸고, 같은 폴더의 임시 파일에 쓴 뒤 이름 바꾸기로 갈아 끼운다.
홈이 없으면 put 은 멈춘다(기록하려고 홈을 만들지 않는다).
"""
import datetime
import json
import os
import re

from libs.errors import Stop
from agent_home.libs import runner as runner_
from agent_home.libs.home import home_of
from agent_home.libs.watch import started_at

FOLDER = "records"
KINDS = ("terminal", "token", "state", "result", "alert")
OUTCOMES = ("done", "failed", "cancelled")
ALERT_KIND = re.compile(r"^[a-z][a-z0-9-]{0,31}$")  # alert --kind 의 이름(칸 이름 alert:<종류>)
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
TOKEN_LIKE = re.compile(r"sk-ant-", re.I)
NAME_MAX = 64

# 있으면 Y 와 내용, 없으면 N.
READ_ONE = 'if [ -f "$1" ]; then printf "Y\\n"; cat "$1"; else printf "N\\n"; fi'
# 같은 폴더의 임시 파일에 쓰고 이름 바꾸기로 갈아 끼운다.
WRITE = ('t=$(mktemp "$1/.$2.XXXXXX") || exit 1; '
         'printf "%s\\n" "$3" > "$t" && mv -f "$t" "$1/$2.json" || { rm -f "$t"; exit 1; }')
# 기록 파일마다: @@FILE <이름>, 내용, @@END
READ_ALL = r'''d="$1"
[ -d "$d" ] || exit 0
for f in "$d"/*.json; do
  [ -f "$f" ] || continue
  printf '@@FILE %s\n' "${f##*/}"
  cat "$f"
  printf '\n@@END\n'
done'''


def check_id(session_id):
    """세션 id 는 UUID 꼴만(파일 이름이 되므로). 대문자는 소문자로 맞춘다."""
    value = (session_id or "").lower()
    if not UUID.match(value):
        raise Stop("--id 는 UUID 꼴이어야 한다: %r" % session_id)
    return value


def _now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def _value(label, text):
    if not text or text != text.strip() or any(c in text for c in "\r\n\t"):
        raise Stop("%s 가 비었거나 앞뒤 빈칸·줄바꿈이 있다: %r" % (label, text))
    return text


def _token_name(text):
    _value("--name", text)
    if TOKEN_LIKE.search(text) or len(text) > NAME_MAX:
        raise Stop("--name 은 토큰의 이름이다 — 토큰 값처럼 생긴 것은 받지 않는다(sk-ant- 를 담거나 %d자를 넘음)"
                   % NAME_MAX)
    return text


class Records(object):
    def __init__(self, folder, runner):
        self.home = home_of(folder)
        self.folder = os.path.join(self.home, FOLDER)
        self.runner = runner

    def _file(self, session_id):
        return os.path.join(self.folder, session_id + ".json")

    def read(self, session_id):
        out = self.runner.ok(["sh", "-c", READ_ONE, "sh", self._file(session_id)])
        mark, _, body = out.partition("\n")
        if mark != "Y":
            return None
        return _parse(session_id + ".json", body)

    def _write(self, session_id, record):
        self.runner.ok(["mkdir", "-p", self.folder])
        self.runner.ok(["sh", "-c", WRITE, "sh", self.folder, session_id,
                        json.dumps(record, ensure_ascii=False, indent=2)])

    def put(self, session_id, kind, part):
        session_id = check_id(session_id)
        if not self.runner.exists(self.home):
            raise Stop("홈이 없다(기록하려고 홈을 만들지 않는다): %s" % self.home)
        record = self.read(session_id) or {"id": session_id}
        part = dict(part, written_at=_now())
        record[kind] = part
        self._write(session_id, record)
        return self.answer(session_id, kind, part)

    def get(self, session_id, kind):
        session_id = check_id(session_id)
        record = self.read(session_id) or {}
        return self.answer(session_id, kind, record.get(kind))

    def remove(self, session_id, kind):
        session_id = check_id(session_id)
        record = self.read(session_id)
        if record is None or kind not in record:
            return {"home": self.home, "id": session_id, "removed": False}
        del record[kind]
        if any(k in record for k in KINDS) or any(k.startswith("alert:") for k in record):
            self._write(session_id, record)
        else:
            self.runner.ok(["rm", "-f", self._file(session_id)])
        return {"home": self.home, "id": session_id, "removed": True}

    def mark_told(self, session_id):
        """그 세션의 결과에 알렸다고 적는다(told: true — 쓴 때 written_at 은 그대로). 결과가 없으면 found false."""
        session_id = check_id(session_id)
        record = self.read(session_id)
        part = (record or {}).get("result")
        if not isinstance(part, dict):
            return self.answer(session_id, "result", None)
        part["told"] = True
        self._write(session_id, record)
        return self.answer(session_id, "result", part)

    def answer(self, session_id, kind, part):
        result = {"home": self.home, "id": session_id, "found": part is not None}
        if part is not None:
            result.update(part)
        return result

    def every(self):
        """[(세션 id, 기록)] — 세션 id 꼴의 파일만, id 차례."""
        out = self.runner.ok(["sh", "-c", READ_ALL, "sh", self.folder])
        found = []
        for block in out.split("@@FILE ")[1:]:
            name, _, rest = block.partition("\n")
            body, _, _ = rest.partition("\n@@END")
            name = name.strip()
            if UUID.match(name[:-len(".json")]):
                found.append((name[:-len(".json")], _parse(name, body)))
        return sorted(found, key=lambda pair: pair[0])

    def all(self):
        found = []
        for session_id, record in self.every():
            times = [record[k].get("written_at") for k in KINDS if isinstance(record.get(k), dict)]
            entry = {"id": session_id}
            entry.update((k, k in record) for k in KINDS)
            entry["written_at"] = max([t for t in times if t] or [None])
            found.append(entry)
        return {"home": self.home, "records": found}


def _parse(name, body):
    try:
        record = json.loads(body)
    except ValueError:
        raise Stop("기록 파일을 읽지 못했다(JSON 이 아니다): %s" % name)
    if not isinstance(record, dict):
        raise Stop("기록 파일이 JSON 객체가 아니다: %s" % name)
    return record


def put_terminal(folder, runner, session_id, terminal, handle, tab_id=None):
    part = {"terminal": _value("--terminal", terminal), "handle": _value("--handle", handle)}
    if tab_id is not None:
        part["tab_id"] = _value("--tab-id", tab_id)
    return Records(folder, runner).put(session_id, "terminal", part)


def put_token(folder, runner, session_id, name):
    return Records(folder, runner).put(session_id, "token", {"name": _token_name(name)})


def put_state(folder, runner, session_id, state, pid, ours, pid_exec=None, what=None, note=None):
    """우리의 상태만 적는다. 받는 값은 ours(규칙 파일 combine 의 열쇠)뿐 — Claude 가 적는 사실은 거절한다.
    pid_exec: pid 의 프로세스가 홈과 다른 기기에서 돌 때 그 기기의 실행 앞머리(살았는지 거기서 본다).
    note: 그 표시에 붙여 둘 한 줄(맡아 두기만 — 뜻은 모른다)."""
    if state not in ours:
        raise Stop("--state 는 우리의 상태(%s)만 받는다 — %r 는 Claude 가 적는 사실이거나 모르는 값이다"
                   % ("·".join(sorted(ours)), state))
    if pid is not None and pid <= 1:
        raise Stop("--pid 가 맞지 않다: %r" % pid)
    if note is not None:
        _value("--note", note)
        if TOKEN_LIKE.search(note):
            raise Stop("--note 에 토큰 꼴은 받지 않는다")
    started = None
    if pid is not None:  # 그 프로세스의 시작 시각 — pid 가 다른 프로세스에 다시 쓰였는지 가린다(status._ours). 못 읽으면 null
        started = started_at(runner_.Runner(pid_exec) if pid_exec else runner, pid) or None
    return Records(folder, runner).put(session_id, "state", {"state": state, "pid": pid, "pid_exec": pid_exec,
                                                              "started": started, "what": what, "note": note})


def put_result(folder, runner, session_id, what, outcome, detail, handoff=None):
    """handoff: 교대 직전 인계 걸음의 결과(JSON 객체 글) — 뜻은 모르고 맡아 두기만 한다(주면 결과에 "handoff" 칸)."""
    if outcome not in OUTCOMES:
        raise Stop("--outcome 은 %s 가운데 하나여야 한다: %r" % ("·".join(OUTCOMES), outcome))
    if detail is not None:
        _value("--detail", detail)
    part = {"what": _value("--what", what), "outcome": outcome, "detail": detail}
    if handoff is not None:
        try:
            value = json.loads(handoff)
        except ValueError:
            value = None
        if not isinstance(value, dict) or TOKEN_LIKE.search(handoff):
            raise Stop("--handoff 는 JSON 객체여야 한다(토큰 꼴 없이)")
        part["handoff"] = value
    return Records(folder, runner).put(session_id, "result", part)


def alert_slot(kind=None):
    """알림 기록의 칸 — 종류가 없으면 alert(확인 창 알림이 쓰던 칸 그대로), 있으면 alert:<종류>."""
    if kind is None:
        return "alert"
    if not ALERT_KIND.match(kind):
        raise Stop("--kind 는 소문자로 시작하는 소문자·숫자·- 꼴(32자까지)이어야 한다: %r" % kind)
    return "alert:" + kind


def put_alert(folder, runner, session_id, since, count, kind=None):
    """kind 가 없으면 count 는 1 이상(알린 기록), 있으면 0 도 받는다(켜졌으나 아직 알리지 못함 — 보는 쪽이 켜짐을 알게)."""
    slot = alert_slot(kind)
    if count < (1 if kind is None else 0):
        raise Stop("--count 는 %d 이상이어야 한다: %r" % (1 if kind is None else 0, count))
    return Records(folder, runner).put(session_id, slot, {"since": _value("--since", since), "count": count})


def told(folder, runner, session_id):
    return Records(folder, runner).mark_told(session_id)


def get(folder, runner, session_id, kind):
    return Records(folder, runner).get(session_id, kind)


def remove(folder, runner, session_id, kind):
    return Records(folder, runner).remove(session_id, kind)


def all_(folder, runner):
    return Records(folder, runner).all()
