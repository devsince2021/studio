"""홈에 딸려 뒤에서 도는 프로세스 하나의 기록 — pid·그 프로세스의 시작 시각·간격. 그 프로세스가 무슨 일을 하는지는 모른다
(맡아 두기만 한다 — agent 는 에이전트마다 하나 띄우는 살핌 프로세스를 여기 적는다).

자리: <홈>/records/watch.json(세션 기록과 같은 폴더, 세션 id 꼴이 아닌 이름이라 records 목록에 섞이지 않는다). 꼴:
    {"pid": <프로세스 번호>, "started": <그 프로세스의 시작 시각>, "every": <간격(초)>, "written_at": <로컬 ISO 8601>}
살았는지(alive)는 그 기기에서 그 pid 의 지금 시작 시각이 적은 시작 시각과 같은지로 본다 — pid 가 다른 프로세스에 다시
쓰였으면(재사용) 살아 있지 않은 것으로 본다. 시작 시각은 등록 파일을 거를 때와 같은 방법으로 잰다(sessions.py 의 READ:
리눅스 /proc/<pid>/stat 의 starttime, 그 밖 LC_ALL=C TZ=UTC ps -o lstart=).
쓰기는 세션 기록과 같이 같은 폴더의 임시 파일에 쓴 뒤 이름 바꾸기로 갈아 끼운다. 홈이 없으면 put 은 멈춘다.
그 프로세스가 다음 번으로 이어 갈 메모(note — 뜻은 모른다)도 따로 한 파일(<홈>/records/watch-note.json)에 맡아 둔다 — 아래.
"""
import datetime
import json
import os

from libs.errors import Stop
from agent_home.libs.home import home_of

FOLDER = "records"
NAME = "watch"
NOTE = "watch-note"  # 그 프로세스의 메모(note_get·note_put) — 홈 옮겨 담기에서 빼는 이름(carry.py)과 같다
START = r'''pid=$1
if [ -r "/proc/$pid/stat" ]; then
  sed 's/.*) //' "/proc/$pid/stat" | awk '{print $20}'
else
  LC_ALL=C TZ=UTC ps -o lstart= -p "$pid" 2>/dev/null
fi
exit 0'''
READ_ONE = 'if [ -f "$1" ]; then printf "Y\\n"; cat "$1"; else printf "N\\n"; fi'
WRITE = ('t=$(mktemp "$1/.$2.XXXXXX") || exit 1; '
         'printf "%s\\n" "$3" > "$t" && mv -f "$t" "$1/$2.json" || { rm -f "$t"; exit 1; }')


def _norm(text):
    return " ".join((text or "").split())


def _now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def started_at(runner, pid):
    """그 기기(runner)에서 그 pid 의 지금 시작 시각 — 죽었거나 못 읽으면 빈 글(멈추지 않는다). 세션 기록의 표지(records.put_state)가
    pid 재사용을 거르려고 같이 쓴다."""
    code, out, _ = runner.run(["sh", "-c", START, "sh", str(pid)])
    return _norm(out) if code == 0 else ""


class Watch(object):
    def __init__(self, folder, runner):
        self.home = home_of(folder)
        self.folder = os.path.join(self.home, FOLDER)
        self.file = os.path.join(self.folder, NAME + ".json")
        self.note_file = os.path.join(self.folder, NOTE + ".json")
        self.runner = runner

    def started(self, pid):
        """그 기기에서 그 pid 의 지금 시작 시각(죽었으면 빈 글)."""
        return _norm(self.runner.ok(["sh", "-c", START, "sh", str(pid)]))

    def read(self):
        out = self.runner.ok(["sh", "-c", READ_ONE, "sh", self.file])
        mark, _, body = out.partition("\n")
        if mark != "Y":
            return None
        try:
            record = json.loads(body)
        except ValueError:
            raise Stop("살핌 기록을 읽지 못했다(JSON 이 아니다): %s" % self.file)
        if not isinstance(record, dict) or not isinstance(record.get("pid"), int):
            raise Stop("살핌 기록의 꼴이 틀렸다: %s" % self.file)
        return record

    def answer(self, record):
        if record is None:
            return {"home": self.home, "found": False, "alive": False}
        out = {"home": self.home, "found": True}
        out.update(record)
        out["alive"] = bool(record.get("started")) and self.started(record["pid"]) == record["started"]
        return out

    def put(self, pid, every):
        if pid <= 1:
            raise Stop("--pid 가 맞지 않다: %r" % pid)
        if not every > 0:
            raise Stop("--every 는 양의 숫자(초)다: %r" % every)
        if not self.runner.exists(self.home):
            raise Stop("홈이 없다(기록하려고 홈을 만들지 않는다): %s" % self.home)
        started = self.started(pid)
        if not started:
            raise Stop("pid %d 의 프로세스가 살아 있지 않다 — 적지 않는다" % pid)
        record = {"pid": pid, "started": started, "every": float(every), "written_at": _now()}
        self.runner.ok(["mkdir", "-p", self.folder])
        self.runner.ok(["sh", "-c", WRITE, "sh", self.folder, NAME, json.dumps(record, ensure_ascii=False, indent=2)])
        return self.answer(record)

    def get(self):
        return self.answer(self.read())

    def end(self):
        """적힌 프로세스가 아직 그때 그 프로세스면(시작 시각이 같음) 그 기기에서 SIGTERM 을 보낸다. 기록은 지우지 않는다(remove 몫).
        {"home", "found", "pid", "signalled"}."""
        record = self.read()
        if record is None:
            return {"home": self.home, "found": False, "pid": None, "signalled": False}
        alive = bool(record.get("started")) and self.started(record["pid"]) == record["started"]
        if alive:
            self.runner.ok(["kill", "-TERM", str(record["pid"])])
        return {"home": self.home, "found": True, "pid": record["pid"], "signalled": alive}

    def remove(self, pid=None):
        """지운다. pid 를 주면 기록이 그 pid 의 것일 때만(다른 프로세스가 갈아 적은 기록은 두고 removed false)."""
        record = self.read()
        if record is None or (pid is not None and record["pid"] != pid):
            return {"home": self.home, "removed": False}
        self.runner.ok(["rm", "-f", self.file])
        return {"home": self.home, "removed": True}

    # 메모 — 그 프로세스가 다음 번으로 이어 갈 것(뜻은 모른다, JSON 객체 하나). 기록(watch.json)과 따로 두어 put·remove 가
    # 서로를 덮지 않고, 적은 pid 로만 읽힌다(다른 pid — 새로 뜬 프로세스 — 에게는 없음). 자리: <홈>/records/watch-note.json
    #     {"pid": <적은 프로세스>, "note": {…}, "written_at": <로컬 ISO 8601>}

    def note_get(self, pid):
        out = self.runner.ok(["sh", "-c", READ_ONE, "sh", self.note_file])
        mark, _, body = out.partition("\n")
        none = {"home": self.home, "found": False, "note": None}
        if mark != "Y":
            return none
        try:
            record = json.loads(body)
        except ValueError:
            raise Stop("살핌 메모를 읽지 못했다(JSON 이 아니다): %s" % self.note_file)
        if not isinstance(record, dict) or not isinstance(record.get("note"), dict):
            raise Stop("살핌 메모의 꼴이 틀렸다: %s" % self.note_file)
        if record.get("pid") != pid:
            return none
        return {"home": self.home, "found": True, "pid": pid, "note": record["note"], "written_at": record.get("written_at")}

    def note_put(self, pid, note):
        if pid <= 1:
            raise Stop("--pid 가 맞지 않다: %r" % pid)
        if not isinstance(note, dict):
            raise Stop("--note 는 JSON 객체다")
        if not self.runner.exists(self.home):
            raise Stop("홈이 없다(기록하려고 홈을 만들지 않는다): %s" % self.home)
        record = {"pid": pid, "note": note, "written_at": _now()}
        self.runner.ok(["mkdir", "-p", self.folder])
        self.runner.ok(["sh", "-c", WRITE, "sh", self.folder, NOTE, json.dumps(record, ensure_ascii=False, indent=2)])
        return {"home": self.home, "found": True, "pid": pid, "note": note, "written_at": record["written_at"]}
