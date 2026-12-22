"""리드 쪽 지켜보기 프로세스 — 흐름마다 하나. 파이썬 스크립트라 토큰을 쓰지 않는다.

닿는 법(다른 기기면 세션 환경의 닿는 법 명령, 같은 기기면 빈 실행 앞머리)으로 긱 쪽 사실(guard probe — 긱 브랜치 끝 커밋·긱 세션
쉼/일함·대화 기록 크기·검증 기록·물은 글)을 조절 값 간격(CODING_TOOLS_CODING_JOB_WATCH_SECONDS)마다 보고, 리드가 **움직여야 할 때만**
알린다 — 차례 판정은 guard turns(사실이 바뀌었을 때만 다시 부른다). 긱이 자기 차례 안에서 단계를 넘어가는 것은 알리지 않는다.

알리는 것: 리드 차례(guard turns 의 리드 차례 그대로 — 검증 끝·긱 물음·계정 어긋남 포함, 리드가 send 로 답한 ask 는 guard 가
리드 차례로 보지 않는다 — 답하지 않은 물음은 긱이 일을 이어 가는 중이어도 guard 가 리드 차례로 보아 곧바로 알리고, 그동안
'커밋 없음'은 세지 않는다), 긱이 뜻밖에 내려감, 긱(또는 그 하위 에이전트)이 확인 창에서 기다림(guard 의 waiting — 쉼과 같은 IDLE
문턱, 무슨 창인지 waitingFor 를 싣는다. 답 안 한 물음도 있으면 창 알림에 싣고 곧바로), 그리고 멈춤 —
긱 차례인데 쉼(IDLE)·일하는 중인데 대화 기록이 안 늘어남(TALK — 토큰 한도 대기 화면의 모양, 화면 글자는 읽지 않는다)·일하는데
커밋이 없음(COMMIT) — 긱이 하위 명령을 돌리는 중이면(guard probe 의 command) TALK·COMMIT 은 COMMAND 까지 미룬다. 같은 일이 풀리지 않으면 REPEAT 마다 '(N분째)'를 달아 되풀이하고, 상태가 바뀌면 새로 센다.

전달: 사건은 늘 리드 쪽 긱 기록 자리의 events.log 에 한 줄(JSON)씩 남긴다. 조절 값 CODING_TOOLS_CODING_JOB_WATCH_DELIVERY_SECONDS 가 1 이면
(기본) 리드에게도 보낸다 — 흐름 기록에 리드 에이전트 이름·보내는 법 명령 줄(lead_agent·lead_send, 리드를 띄운 쪽이 세션 환경
STUDIO_AGENT·STUDIO_SEND 로 건넨 것 — 축 사이 약속)이 있으면 그 명령에 에이전트 이름을 넘기고(받는 쪽 찾기는 그 명령의 일 — 등록
이름을 견주지 않는다), 없으면(손 세션 리드) 리드 세션의 받은 편지함 소켓에 한 줄(libs/sock.py — 그 홈의 세션 등록에서 리드
이름·리드 작업 경로로 찾는다). 2 면 사건 파일만 — 리드가 `coding-job watch` 를 배경으로 걸어 둔다.
리드 세션이 없으면 조용히 기다렸다가 다시 생기면 보낸다.

생애: open 이 띄우고(이미 있으면 겹치지 않게 — pid 재사용 거름), 그 흐름을 대상으로 한 리드 명령이 없으면 붙이고, pause·merge 가
내린다. move 는 옮기기 전에 내리고(긱 기록의 moving — 그동안은 붙지 않는다) 끝에 새 자리로 다시 붙인다. 스스로 끝나는 때: 긱 기록이
없어짐(합쳐 치움)·moving 표시·기록(watch.json)이 제 것이 아님·SIGTERM, 그리고 pause 표시 + 기다릴 것 없음.
pause 인 흐름: 리드가 기다릴 일이 걸려 있으면(pause 중 check 가 띄운 검증·도는 검증 위에 건 pause·pause 중 연 리뷰 긱) 그것을
건 명령이 붙이고(ensure waiting) 지켜보기가 산다. 한 번 볼 때마다 차례가 none(내려 둠)이면 끝, 리드 차례를 알렸으면(되풀이
없음 — pause 는 되풀이하지 않는다, 리드 턴 끝 훅이 리드 차례를 붙잡는다) 끝, 검증·긱 차례면 산다. 그동안 '긱이 내려갔다'는
알리지 않는다(리드가 일부러 내렸다).
"""
import json
import os
import signal
import subprocess
import sys
import time

from coding_job.libs import packages, place
from libs import batchrec, sock, tuning
from libs.at import LOCAL
from libs.errors import Stop

WATCHER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "watcher.py")
EVERY = "CODING_TOOLS_CODING_JOB_WATCH_SECONDS"
IDLE = "CODING_TOOLS_CODING_JOB_WATCH_IDLE_SECONDS"
TALK = "CODING_TOOLS_CODING_JOB_WATCH_TALK_SECONDS"
COMMIT = "CODING_TOOLS_CODING_JOB_WATCH_COMMIT_SECONDS"
COMMAND = "CODING_TOOLS_CODING_JOB_WATCH_COMMAND_SECONDS"  # 긱이 하위 명령을 돌리는 중이면 TALK·COMMIT 알림을 이만큼까지 미룬다
REPEAT = "CODING_TOOLS_CODING_JOB_WATCH_REPEAT_SECONDS"
DELIVERY = "CODING_TOOLS_CODING_JOB_WATCH_DELIVERY_SECONDS"  # 값은 길 번호(1 소켓·2 사건 파일만) — 조절 값 열쇠 꼴(_SECONDS)에 맞춘 이름
STATUS_EVERY = "CODING_TOOLS_CODING_JOB_WATCH_VERIFY_STATUS_SECONDS"  # 밖에 맡긴 검증의 상태 명령(verify.status)을 묻는 간격 — ssh 를 탈 수 있어 틱보다 길게
STATUS_LIMIT = "CODING_TOOLS_CODING_JOB_WATCH_VERIFY_STATUS_LIMIT_SECONDS"  # 상태 명령 한 번의 시간 한계 — 넘으면 끊고 '돌리지 못했다'
STATUS_FILE = "verify-status.json"  # 리드 쪽 흐름 기록 자리 — 마지막 check 에 대해 상태 명령이 마지막으로 답한 것과 알렸나
UNRUN_TELL = 2  # 상태 명령을 돌리지 못함을 이만큼 잇따라 보면 알린다(한 번의 ssh 끊김으로 알리지 않게 — 검증 dead 와 같은 꼴)
SOCKET, EVENTS = 1, 2
LOG_MAX = 64 * 1024
SENDER = "coding-job"


# ── 기록 자리 ──────────────────────────────────────────────────────────────

def _path(fl, name):
    return os.path.join(fl.local, name)


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def _save_json(path, data, make=True):
    """make=False 면 폴더를 만들지 않는다(없으면 OSError) — 치운 흐름 기록 자리를 되살리지 않게."""
    import tempfile
    if make:
        os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".watch.", dir=os.path.dirname(path))
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps(data, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


def alive(fl, info):
    """기록(watch.json)의 pid 가 살아 있고 그 실행 줄이 이 흐름의 지켜보기(watcher.py <기록 자리>)인가 — pid 재사용 거름."""
    pid = (info or {}).get("pid")
    try:
        os.kill(int(pid), 0)
    except (TypeError, ValueError, OSError):
        return False
    done = subprocess.run(["ps", "-ww", "-p", str(pid), "-o", "command="], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, universal_newlines=True)
    return done.returncode == 0 and "watcher.py" in done.stdout and fl.local in done.stdout


def watching(fl):
    """그 흐름의 지켜보기가 살아 있는가."""
    return alive(fl, _read_json(_path(fl, "watch.json")))


def ensure(fl, waiting=False):
    """살아 있는 지켜보기가 없으면 떼어 띄운다(기록 없는 흐름은 띄우지 않는다). pause 된 흐름은 waiting(리드가 기다릴 일을 건
    명령 — 검증·리뷰 긱)일 때만 — 지켜보기가 기다릴 것이 없으면 스스로 끝난다. 기록 {pid, started} 또는 None."""
    record = fl.record()
    if not record or (record.get("paused") and not waiting) or record.get("moving"):  # 옮기는 중이면 move 가 끝에 붙인다
        return None
    info = _read_json(_path(fl, "watch.json"))
    if alive(fl, info):
        return info
    log = _path(fl, "watch.log")
    _trim(log)
    with open(log, "a", encoding="utf-8") as out:
        proc = subprocess.Popen([sys.executable, WATCHER, fl.local], stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                                start_new_session=True, close_fds=True)
    info = {"pid": proc.pid, "started": time.time()}
    _save_json(_path(fl, "watch.json"), info)
    return info


STOP_GRACE = 5  # SIGTERM 뒤 기다림에 상태 명령 한계(STATUS_LIMIT)에 더하는 몫


class Halt(BaseException):
    """상태 명령이 도는 사이 SIGTERM 이 왔다 — 그 명령을 끊고(libs/at.py 가 묶음째) 곧바로 끝난다. BaseException 이라 사이의
    except Stop·ValueError 가 삼키지 않는다."""


_CUTTABLE = []  # 상태 명령이 도는 동안만 찬다 — 그때 온 SIGTERM 은 Halt 로 그 기다림을 깬다


def stop(fl):
    """지켜보기를 곱게 내리고(SIGTERM) 기록을 지운다 — pause·merge·move·리드 바뀜(keep_watch). 곧 이어 ensure 가 새 것을 띄워도
    둘이 돌지 않게 옛 것이 끝나길 기다린다: 바퀴 사이면 곧, 상태 명령 중이면 그 명령을 묶음째 끊고(Halt) 곧 끝난다. 끊을 수
    없는 기다림(옛 판의 지켜보기 — 상태 명령도 한계에서 끝난다)도 STATUS_LIMIT + STOP_GRACE 초까지 기다린다. 그래도 살아
    있으면 기록(watch.json)을 지우지 않고 둔다 — ensure 가 그것을 살아 있는 지켜보기로 보아 새로 띄우지 않고, 옛 것은 다음
    바퀴 앞에서 SIGTERM 을 보고 끝나며 제 기록을 지운다(강제 종료는 쓰지 않는다)."""
    info = _read_json(_path(fl, "watch.json"))
    if alive(fl, info):
        try:
            os.kill(int(info["pid"]), signal.SIGTERM)
        except OSError:
            pass
        end = time.time() + tuning.seconds(STATUS_LIMIT) + STOP_GRACE
        while alive(fl, info) and time.time() < end:
            time.sleep(0.05)
        if alive(fl, info):
            return info.get("pid")
    try:
        os.remove(_path(fl, "watch.json"))
    except OSError:
        pass
    return (info or {}).get("pid")


def _trim(path):
    try:
        if os.path.getsize(path) <= LOG_MAX:
            return
        with open(path, "rb") as f:
            f.seek(-(LOG_MAX // 2), os.SEEK_END)
            tail = f.read()
        with open(path, "wb") as f:
            f.write(tail[tail.find(b"\n") + 1:])
    except OSError:
        pass


# ── 사건 파일과 앞에서 도는 watch 명령 ─────────────────────────────────────

def seen_mark(fl):
    """watch 명령이 마지막에 본 자리(events.seen), 없으면 지금 끝(앞으로 생길 사건만)."""
    try:
        with open(_path(fl, "events.seen"), encoding="utf-8") as f:
            return int(f.read().strip() or 0)
    except (OSError, ValueError):
        try:
            return os.path.getsize(_path(fl, "events.log"))
        except OSError:
            return 0


def next_event(fl, mark):
    """mark 뒤에 생긴 사건 가운데 가장 새것의 글과 새 자리. 없으면 (None, mark)."""
    path = _path(fl, "events.log")
    try:
        size = os.path.getsize(path)
    except OSError:
        return None, mark
    if size < mark:
        mark = 0  # 파일이 새로 생겼다
    if size == mark:
        return None, mark
    with open(path, encoding="utf-8") as f:
        f.seek(mark)
        lines = [l for l in f.read().splitlines() if l.strip()]
    texts = []
    for line in lines:
        try:
            texts.append(json.loads(line)["text"])
        except (ValueError, KeyError, TypeError):
            continue
    return (texts[-1] if texts else None), size


def save_mark(fl, mark):
    try:
        with open(_path(fl, "events.seen"), "w", encoding="utf-8") as f:
            f.write("%d\n" % mark)
    except OSError:
        pass


def poll_seconds():
    return min(1.0, tuning.seconds(EVERY))


# ── 몸통 ───────────────────────────────────────────────────────────────────

class Memo(object):
    def __init__(self):
        self.key = None  # 마지막 사실의 열쇠(끝 커밋·긱 상태·검증·리베이스·물은 글)
        self.turn = None
        self.turn_at = 0.0
        self.tip, self.tip_since = None, time.time()
        self.answered = (None, None)  # 마지막으로 본 (답한 ask, 검증 실패 뒤 보낸 check) — 바뀌면(리드가 보냄) 커밋 없음 시계를 다시 센다
        self.talk = {}  # 역할 → (대화 기록 크기, 그 크기가 된 때)
        self.cond, self.cond_since, self.sent_at = None, None, None
        self.pending = None  # 리드 세션이 없어 아직 못 보낸 글
        self.down = 0
        self.dead = 0  # 검증 dead 를 잇따라 본 횟수(두 번째에 알린다)
        self.stuck = 0  # 리베이스를 긱이 못 풀었다(rebase-stuck)를 잇따라 본 횟수(두 번째에 알린다 — 리드 명령의 리베이스 한 순간을 거른다)
        self.closed = False  # 보내기 직전에 흐름이 닫힌 것을 봤다 — 보내지 않고 끝난다
        self.status_at = None  # 상태 명령(verify.status)을 마지막으로 부른 때
        self.status_pending = None  # 리드 세션이 없어 못 보낸 상태 명령 알림(종류, 글) — 판정 알림의 pending 과 따로


def _log(text):
    sys.stdout.write("%s %s\n" % (time.strftime("%Y-%m-%dT%H:%M:%S%z"), " ".join(str(text).split())[:400]))
    sys.stdout.flush()


def lead_name(fl, record):
    """알림을 받을 리드의 이름 — 흐름 기록의 리드 에이전트 이름(lead_agent — 리드 자리의 명령이 맞춘다), 없으면 흐름의 리드 이름."""
    return (record or {}).get("lead_agent") or fl.lead


def _lead_socket(fl, record):
    """보내는 법 명령 줄이 없는 리드(손 세션, 또는 그 약속 전에 띄운 세션)의 받은 편지함 소켓 — 리드(마더) 홈의 세션 등록에서 이름이
    리드(에이전트 이름이 적혀 있으면 그것 — 플러그인이 띄운 세션의 등록 이름이다)이고 리드 작업 경로 안에서 도는 살아 있는 것."""
    home = record.get("lead_home") or record.get("home")
    found = packages.call("gig", "named", home=home, name=lead_name(fl, record))["sessions"]
    root = os.path.realpath(fl.lead_worktree)
    for row in found:
        cwd = os.path.realpath(row.get("cwd") or "/")
        if (cwd == root or cwd.startswith(root + os.sep)) and row.get("socket"):
            return row["socket"]
    return None


def _event(fl, kind, text, delivered, via):
    line = {"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "time": time.time(), "flow": fl.name, "kind": kind,
            "text": text, "delivered": delivered, "via": via}
    with open(_path(fl, "events.log"), "a", encoding="utf-8") as f:
        f.write(json.dumps(line, ensure_ascii=False) + "\n")


def _closed(fl, memo):
    """보내기 직전에 흐름이 아직 열려 있는지(리드 쪽 흐름 기록이 있는지) 다시 본다 — merge·abandon 이 닫는 사이 앞서 읽은
    기록·차례로 낡은 알림을 보내지 않게. 닫혔으면 memo.closed 를 세우고 True."""
    if fl.record() is None:
        memo.closed = True
        _log("흐름이 닫혔다 — 보내지 않는다")
        return True
    return False


def _deliver(fl, record, kind, text, memo, slot="pending"):
    """사건 파일에 늘 남기고, 길이 소켓이면 리드 세션 소켓에도. 보냈으면 True. 못 보낸 글은 memo 의 slot 칸에 — 판정 알림은
    pending, 상태 명령 알림은 status_pending(칸이 따로라 서로 덮거나 지우지 않는다). 같은 칸의 같은 글은 미전달 사건을 한 줄만."""
    way = int(tuning.seconds(DELIVERY))
    if way != SOCKET:
        _event(fl, kind, text, False, "events")
        return True
    try:
        if record.get("lead_agent") and record.get("lead_send"):
            # 리드를 띄운 쪽의 보내는 법 명령에 에이전트 이름을 넘긴다 — 받는 쪽 찾기는 그 명령의 일(등록 이름을 견주지 않는다).
            # 머리 '[보내는 쪽 → 받는 쪽] ' 은 그 명령이 붙이므로 뗀 몸만
            body = text.split("] ", 1)[1] if text.startswith("[") and "] " in text else text
            place.send_to(record["lead_send"], record["lead_agent"], body, SENDER, cwd=fl.lead_worktree)
            _event(fl, kind, text, True, "agent")
            setattr(memo, slot, None)
            return True
        where = _lead_socket(fl, record)
        if where:
            sock.send(LOCAL, where, text, SENDER)
            _event(fl, kind, text, True, "socket")
            setattr(memo, slot, None)
            return True
    except Stop as error:
        _log("리드 세션에 보내지 못했다 — %s" % error)
    if getattr(memo, slot) != (kind, text):
        _event(fl, kind, text, False, "socket")  # 리드 세션이 없다 — 다시 생기면 보낸다
    setattr(memo, slot, (kind, text))
    return False


def _judge(fl, record, facts, t, memo, now):
    """알릴 일(종류, 무엇, 부를 명령, 기준 시간, 센 때부터) 또는 None. 차례·할 일은 guard turns(t)의 답 그대로 옮긴다 — 여기서
    따로 판정하지 않는다(차례 판정 한 벌, guard stop.judge). 여기 몫은 알릴 꼴(문턱·되풀이·글)과 긱 차례 동안의 멈춤 시계뿐."""
    if not t:
        memo.down = memo.dead = memo.stuck = 0
        return None
    reason = t.get("reason")
    if reason != "down":
        memo.down = 0
    if reason != "verify-dead":
        memo.dead = 0
    if reason != "rebase-stuck":
        memo.stuck = 0
    if reason == "reauth":
        return ("stale", "긱(%s)의 계정이 리드와 어긋났다" % "·".join(t.get("stale_token") or []),
                "coding-job reauth %s --now" % fl.name, 0, ("stale", tuple(t.get("stale_token") or [])))
    # 답하지 않은 물음 — 긱이 쉬든 일을 이어 가든 곧바로 알리고 답(send → answered)할 때까지 REPEAT 마다
    # pause 인 흐름(리드가 긱을 일부러 내림 — 검증 끝을 기다리는 동안만 지켜본다)에서는 물음을 싣지 않는다: 받을 긱이 없다
    open_ask = t["asked"] if t.get("asked") and not t.get("answered") and not record.get("paused") else None
    role = t.get("prompt")
    if role:
        # 긱(또는 그 하위 에이전트)이 확인 창에서 기다린다(guard 의 prompt — 쉼이 아니다, 창이 먼저). 문턱은 쉼과 같은 IDLE, 풀릴
        # 때까지 REPEAT. 답 안 한 물음도 있으면 창 알림에 싣고(둘 다 잃지 않는다) 물음처럼 문턱 없이 곧바로
        shown = (t.get("waiting_for") or {}).get(role) or ((facts.get("waiting_for") or {}).get(role)) or "unknown"
        what = "%s 긱이 확인 창에서 기다린다(waitingFor: %s)" % ("작업" if role == "work" else "리뷰", shown)
        command = "긱 화면을 보고 푼다(coding-job status %s)" % fl.name
        if open_ask:
            what += ", 답 안 한 물음도 있다(%s — 흐름 기록 폴더의 asks.md)" % (open_ask.get("title") or "ask 커밋")
            command += ", 물음은 coding-job send %s%s \"<답>\" 으로 답한다" % (fl.name, " --to review" if role == "review" else "")
            return ("prompt", what, command, 0, ("prompt", role, shown, open_ask["sha"]))
        return ("prompt", what, command, tuning.seconds(IDLE), ("prompt", role, shown))
    if t.get("turn") == "lead":
        action = t.get("action") or ""
        if reason == "down":
            if record.get("paused"):  # pause 로 리드가 일부러 내렸다 — 내려감이 아니다(지켜보기가 pause 중 살아 있을 때)
                memo.down = 0
                return None
            memo.down += 1
            if memo.down < 2:  # 다시 띄우는 사이(resume·reauth)를 내려감으로 보지 않게 두 번 잇따라
                return None
            what = "작업 긱이 뜻밖에 내려갔다"
            if open_ask:
                what += ", 답 안 한 물음도 있다(%s — 흐름 기록 폴더의 asks.md)" % (open_ask.get("title") or "ask 커밋")
            return ("down", what, action, 0, "down")
        if reason == "rebase-stuck":
            # 진행 중인 리베이스를 긱이 못 풀었다 — 리드 명령(batch 쌓기·rebase·merge)이 긱 작업 경로에서 돌리는 리베이스도 끝나기
            # 전 그 잠깐은 같은 꼴(표지 없는 진행 중 리베이스)이라 한 번 본 것으로 알리지 않는다: 두 번 잇따라(내려감과 같은 꼴)
            memo.stuck += 1
            if memo.stuck < 2:
                return None
        if open_ask:
            # 할 일(lead_actions.ask)도 '긱이 물었다(…) — ' 로 시작한다 — 알림 글에 두 번 나오지 않게 그 머리는 떼고 잇는다
            ask = action.split(" — ", 1)[1] if action.startswith("긱이 물었다") and " — " in action else action
            going = "busy" in (facts.get("work"), facts.get("review"))
            return ("ask", "긱이 물었다(%s — 흐름 기록 폴더의 asks.md)%s" % (open_ask.get("title") or "ask 커밋",
                                                                    "(긱은 일을 이어 가는 중)" if going else ""), ask, 0,
                    ("ask", open_ask["sha"]))
        if reason in ("rest", "review-rest"):
            return ("idle", "긱 차례인데 긱이 쉰다", action, tuning.seconds(IDLE), ("idle", t.get("last")))
        verify = t.get("verify") or {}
        if reason == "verify-dead":
            memo.dead += 1
            if memo.dead < 2:  # 막 띄운 러너가 pid 를 적기 전 등 한 번의 헛 dead 로 알리지 않게 두 번 잇따라(내려감과 같은 꼴)
                return None
        if (reason or "").startswith("verify-"):
            return ("verify", "검증이 끝났다(%s)" % verify.get("state"), action, 0, ("verify", verify.get("tree")))
        return ("lead", "리드 차례", action, 0, ("lead", t.get("last"), action))
    if t.get("turn") in ("work", "review"):
        role = t["turn"]
        if facts.get(role) != "busy":
            return None
        # 하위 명령이 도는 중(guard probe 의 command — status shell 이거나 제 묶음에서 도는 자식)이면 멈춤 알림을 COMMAND 까지
        # 미룬다: 긴 검증 명령 동안 대화 기록도 커밋도 그대로라 헛알림이 났다. 넘으면 도는 중이어도 알린다.
        running = bool((facts.get("command") or {}).get(role))
        note = "(하위 명령이 도는 중)" if running else ""
        size, since = memo.talk.get(role, (None, now))
        if size is not None and now - since >= tuning.seconds(TALK):
            return ("talk", "긱이 일하는 중인데 대화 기록이 그대로다%s(토큰 한도 대기 화면일 수 있다)" % note,
                    "긱 화면을 보거나 coding-job reauth %s --now" % fl.name, _wait(TALK, running), ("talk", role, size))
        if now - memo.tip_since >= tuning.seconds(COMMIT):
            return ("commit", "긱이 일하는데 커밋이 없다%s" % note, "긱 화면을 본다(coding-job status %s)" % fl.name,
                    _wait(COMMIT, running), ("commit", role, memo.tip))
    return None


def _wait(key, running):
    """멈춤 알림의 기준 시간 — 하위 명령이 도는 중이면 COMMAND 까지 미룬다(더 짧아지지는 않는다)."""
    base = tuning.seconds(key)
    return max(base, tuning.seconds(COMMAND)) if running else base


def tick(fl, record, memo, now):
    """한 번 본다 — 알렸으면 그 글, 아니면 None."""
    facts = _probe(fl, record)
    if facts is None:
        return None
    tip = facts.get("tip")
    if tip != memo.tip:
        memo.tip, memo.tip_since = tip, now
    sent = (record.get("answered_ask"), record.get("fix_sent"))
    if sent != memo.answered:  # 답한(고치라고 보낸) 뒤 긱이 다시 일한다 — 리드 차례 동안 흐른 시간을 긱 탓으로 세지 않는다
        memo.answered, memo.tip_since = sent, now
    for role in ("work", "review"):
        size = (facts.get("transcript") or {}).get(role)
        if size is None:
            memo.talk.pop(role, None)
        elif memo.talk.get(role, (None,))[0] != size:
            memo.talk[role] = (size, now)
    verify = (facts.get("verify") or {}).get("state")
    steps = facts.get("steps") or []
    # 묶음 구성(리드 쪽 묶음 가지 — guard in_batch 가 읽는 batchrec.members 그대로)도 차례를 바꾼다: 맨 아래 구성원은 묶음에
    # 들어도 긱 사실이 그대로라, 이것 없이는 묶음에 들기 전 리드 차례(check·batch open 권함)를 되풀이 알린다
    members = tuple(sorted(batchrec.members(fl.lead_worktree, fl.lead).items()))
    key = (tip, facts.get("work"), facts.get("review"), verify, facts.get("rebase"),
           steps[-1]["sha"] if steps else None, record.get("answered_ask"),
           record.get("fix_sent"), members)  # 답한 ask·검증 실패 뒤 보낸 글(send)도 차례를 바꾼다
    if key != memo.key or memo.turn is None:
        found = packages.call("guard", "turns", rules=place.RULES, worktree=fl.lead_worktree, flow=fl.name)["coding_jobs"]
        memo.turn = found[0] if found else None
        memo.key = key
    text = _tell(fl, record, facts, memo, now)
    # 밖에 맡긴 검증의 상태 명령은 판정·알림 뒤에 — ssh 를 탈 수 있어 시간 한계(STATUS_LIMIT)까지 걸릴 수 있다. 그동안 다른
    # 알림(확인 창·물음·내려감)이 밀리지 않게. 흐름이 닫혔으면 부르지 않는다
    if not memo.closed:
        outside_status(fl, record, memo, now)
    return text


def _tell(fl, record, facts, memo, now):
    """판정(_judge)한 일을 문턱·되풀이에 맞춰 알린다 — 알렸으면 그 글. 못 보낸 글은 memo.pending(상태 명령 알림과 칸이 다르다)."""
    cond = _judge(fl, record, facts, memo.turn, memo, now)
    if cond is None:
        memo.cond = memo.cond_since = memo.sent_at = None
        if memo.pending:
            memo.pending = None
        return None
    kind, what, command, threshold, ckey = cond
    if ckey != memo.cond:
        memo.cond, memo.sent_at = ckey, None
        if kind == "talk":
            memo.cond_since = memo.talk.get(memo.turn["turn"], (None, now))[1]
        elif kind == "commit":
            memo.cond_since = memo.tip_since
        else:
            memo.cond_since = now
    elapsed = now - memo.cond_since
    repeat = tuning.seconds(REPEAT)
    if memo.sent_at is None:
        if elapsed < threshold:
            return None
    elif now - memo.sent_at < repeat:
        if memo.pending:  # 아직 못 보냈다 — 리드 세션이 생겼으면 보낸다
            if _closed(fl, memo):
                return None
            held = memo.pending
            if _deliver(fl, record, held[0], held[1], memo):
                return held[1]
        return None
    minutes = " (%d분째)" % int(elapsed // 60) if (memo.sent_at is not None or threshold) else ""
    text = "[%s → %s] %s: %s%s — %s" % (SENDER, lead_name(fl, record), fl.name, what, minutes, command)
    if _closed(fl, memo):
        return None
    memo.sent_at = now
    _deliver(fl, record, kind, text, memo)
    _log(text)
    return text


# ── 밖에 맡긴 검증의 상태 명령(verify.status) ───────────────────────────────
# 밖에 맡기는 길은 흐름이 검증을 돌리지 않아 끝을 모른다(검사가 밖에서 끝나도 리드에 알림이 가지 않는다).
# 프로젝트가 상태 명령을 주면 check 뒤 STATUS_EVERY 마다 부르고, '도는 중' 아닌 답이 처음 오면 verify 사건을 한 번 보낸다.
# 알림만 — 판정(pass 의 verify.confirm)·차례(guard turns)는 바꾸지 않는다. 같은 check 에는 되풀이하지 않고, check 를 다시 남기면
# (새 check 커밋) 새로 본다. 기록은 STATUS_FILE(지켜보기를 다시 띄워도 두 번 알리지 않게, status 의 verify 칸).

STATUS_TEXT = {
    "passed": ("밖에 맡긴 검증이 끝났다(통과 — 상태 명령 종료 0)", "coding-job pass {flow} 로 확인한다(판정은 확인 명령 verify.confirm)"),
    "failed": ("밖에 맡긴 검증이 끝났다(실패 — 상태 명령 종료 10)",
               "결과를 보고 긱에게 고치게 할지 정한다(다시 맡기려면 coding-job check {flow})"),
    "dead": ("밖에 맡긴 검증이 끝났다(죽음 — 결과 없이 끝남, 상태 명령 종료 12)", "다시 맡기려면 coding-job check {flow}"),
}


def outside_check(t):
    """차례(guard turns 한 줄)가 밖에 맡긴 검증을 기다리는 꼴(마지막 단계 check, 흐름이 직접 돌린 검증 기록 없음)이면 그 마지막
    check 커밋 sha, 아니면 None."""
    if not t or t.get("turn") != "verify" or t.get("last") != "check":
        return None
    if (t.get("verify") or {}).get("state") not in (None, "none"):
        return None
    checks = [s for s in t.get("steps") or [] if s.get("step") == "check"]
    return checks[-1]["sha"] if checks else None


def status_seen(fl):
    return _read_json(_path(fl, STATUS_FILE))


def outside_status(fl, record, memo, now):
    """한 번 볼 때 — 때가 됐으면 상태 명령을 부르고 알릴 일이면 알린다. 알린 글 또는 None."""
    sha = outside_check(memo.turn)
    if not sha:
        memo.status_pending = None
        return None
    due = memo.status_at is None or now - memo.status_at >= tuning.seconds(STATUS_EVERY)
    if not due and memo.status_pending is None:
        return None
    seen = status_seen(fl) or {}
    if seen.get("check") != sha:
        seen = {"check": sha, "told": False, "unrun": 0, "unrun_told": False}
    if seen.get("told"):
        memo.status_pending = None
        return None  # 이 check 의 끝은 이미 알렸다 — 더 묻지 않는다
    held = seen.get("pending")
    if held:
        # 리드 세션이 없어 못 보낸 알림 — 상태 명령을 다시 부르지 않고 그 글만 틱마다 다시 보낸다(지켜보기를 다시 띄워도 기록에서)
        if _closed(fl, memo):
            return None
        if _deliver(fl, record, held["kind"], held["text"], memo, "status_pending"):
            seen[held["flag"]] = True
            seen.pop("pending", None)
            if _save_status(fl, memo, seen):
                _log(held["text"])
            return held["text"]
        if held["flag"] == "told" or not due:
            return None  # 끝은 이미 안다 — 더 묻지 않는다. '돌리지 못했다' 알림만 걸렸으면 간격마다 계속 묻는다
    elif not due:
        return None
    try:
        conf = place.settings(fl.lead_worktree, fl.lead, fl.records_root)
    except (Stop, ValueError) as error:
        _log("설정을 읽지 못해 상태 명령을 부르지 않았다 — %s" % error)
        return None
    if place.verify_way(conf) != "outside" or not conf["verify"]["status"]:
        return None
    from coding_job.libs import work  # 순환 import 를 피해 쓸 때 부른다(work 가 watch 를 부른다)
    memo.status_at = now
    if not seen.get("tree") or not seen.get("commit"):
        seen["tree"], seen["commit"] = work.check_body(fl, sha)
    if seen["tree"] and seen["commit"]:
        _CUTTABLE.append(True)  # 이 기다림만 SIGTERM 으로 깬다(stop) — 본 것을 쓰는 중에는 깨지 않는다
        try:
            got = work.outside_status(fl, conf, seen["tree"], seen["commit"], timeout=tuning.seconds(STATUS_LIMIT))
        finally:
            _CUTTABLE.pop()
    else:
        got = {"state": "unrun", "exit_code": None, "line": None, "why": "check 커밋 본문에서 코드 트리·커밋을 읽지 못했다"}
    seen.update({"at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "time": time.time(), "exit_code": got["exit_code"],
                 "line": got["line"], "error": got["why"]})
    text = kind = flag = None
    if got["state"] == "unrun":
        seen["unrun"] = seen.get("unrun", 0) + 1
        _log("상태 명령을 돌리지 못했다(%d번째) — %s" % (seen["unrun"], got["why"]))
        if seen["unrun"] >= UNRUN_TELL and not seen.get("unrun_told") and not seen.get("pending"):
            what = "밖에 맡긴 검증의 상태 명령(verify.status)을 돌리지 못했다(%s) — 끝을 모른다, 계속 묻는다" % got["why"]
            text = "[%s → %s] %s: %s — 상태 명령과 설정 %s 를 본다(끝은 coding-job pass %s 의 확인 명령으로 안다)" % (
                SENDER, lead_name(fl, record), fl.name, what, conf["_file"], fl.name)
            kind, flag = "verify-status", "unrun_told"
    else:
        seen["unrun"] = 0
        seen["state"] = got["state"]
        if seen.get("pending"):  # 못 보낸 '돌리지 못했다' 알림은 낡았다 — 상태 명령이 다시 답한다
            seen.pop("pending")
            memo.status_pending = None
        if got["state"] != "running":
            what, command = STATUS_TEXT[got["state"]]
            if got["line"]:
                what += " — 상태: %s" % got["line"]
            text = "[%s → %s] %s: %s — %s" % (SENDER, lead_name(fl, record), fl.name, what, command.format(flow=fl.name))
            kind, flag = "verify", "told"
    if text:
        if _closed(fl, memo):
            return None
        if _deliver(fl, record, kind, text, memo, "status_pending"):
            seen[flag] = True
        else:  # 리드 세션이 없다 — 기록에 걸어 두고 틱마다 그 글만 다시 보낸다(끝이면 상태 명령은 더 부르지 않는다)
            seen["pending"] = {"kind": kind, "text": text, "flag": flag}
    if not _save_status(fl, memo, seen):
        return None
    if text:
        _log(text)
    return text


def _save_status(fl, memo, seen):
    """본 것을 저장한다 — 상태 명령이 도는 사이 merge·abandon 이 흐름을 닫았으면(기록 없음·자리 치움) 저장하지 않고 False
    (치운 .local/<리드>/<흐름>/ 을 되살리지 않는다, memo.closed 로 지켜보기도 끝난다)."""
    if _closed(fl, memo) or not os.path.isdir(fl.local):
        memo.closed = True
        return False
    _save_json(_path(fl, STATUS_FILE), seen, make=False)
    return True


def status_shown(fl, t):
    """status 의 verify 칸 — 밖에 맡기는 길이고 마지막 check 에 대해 상태 명령이 답한 기록이 있으면 그것(흐름이 직접 돌린 검증과
    같은 칸에 source·line·seen_at·error 를 더한 꼴). 아니면 None(지금 칸 그대로)."""
    if fl is None:
        return None
    sha = outside_check(t) or (outside_check(dict(t, turn="verify")) if t.get("last") == "check" else None)
    seen = status_seen(fl) if sha else None
    if not seen or seen.get("check") != sha:
        return None
    checks = [s for s in t.get("steps") or [] if s.get("step") == "check"]
    since = checks[-1].get("time") if checks else None
    minutes = int((time.time() - since) // 60) if isinstance(since, (int, float)) else None
    return {"state": seen.get("state") or "none", "minutes": minutes, "exit_code": seen.get("exit_code"), "log": None,
            "tree": seen.get("tree"), "pid": None, "source": "verify.status", "line": seen.get("line"),
            "seen_at": seen.get("at"), "error": seen.get("error")}


def _probe(fl, record):
    from coding_job.libs import work  # 순환 import 를 피해 쓸 때 부른다(work 가 watch 를 부른다)
    try:
        if record.get("machine") and not fl.machine:
            work.attach(fl, record)
        return work.probe(fl, record)
    except (Stop, ValueError) as error:
        _log("긱을 보지 못했다 — 다음 간격에 다시 본다: %s" % error)
        work.REACHED.pop(record.get("machine"), None)  # 닿는 법을 다음에 다시 묻는다(설정이 바뀌었을 수 있다)
        if fl.machine:
            fl.machine = None  # 다음에 다시 건다
        return None


def paused_end(memo):
    """pause 인 흐름에서 지켜보기가 끝날 까닭 또는 None(더 산다). 차례를 아직 못 봤으면 산다(다음 간격에 다시)."""
    t = memo.turn
    if not t:
        return None
    if t.get("turn") == "none" or t.get("reason") == "down":
        return "pause 된 흐름 — 기다릴 것이 없다"
    if t.get("turn") == "lead" and memo.sent_at is not None and not memo.pending:
        return "pause 된 흐름 — 리드 차례를 알렸다"
    return None


def loop(local):
    """지켜보기 프로세스의 몸통(libs/watcher.py)."""
    ended = []

    def term(*_):
        ended.append(True)
        if _CUTTABLE:
            raise Halt()

    signal.signal(signal.SIGTERM, term)
    me = os.getpid()
    record = _read_json(os.path.join(local, "record.json"))
    if not record:
        _log("긱 기록이 없어 끝")
        return 0
    fl = place.Flow(place.rules(), record["lead_worktree"], record["lead"], record["flow"])
    end = time.time() + 5
    while time.time() < end and not ended:  # 띄운 쪽이 기록(watch.json)을 적을 때까지
        info = _read_json(_path(fl, "watch.json"))
        if info and info.get("pid"):
            break
        time.sleep(0.05)
    if (_read_json(_path(fl, "watch.json")) or {}).get("pid") != me:
        _log("다른 지켜보기가 있어 끝")
        return 0
    every = tuning.seconds(EVERY)
    _log("지켜보기 시작(pid %d, %g초마다, 흐름 %s)" % (me, every, fl.name))
    memo = Memo()
    why = None
    while why is None:
        deadline = time.time() + every
        while not ended and time.time() < deadline:
            time.sleep(min(0.1, max(0.0, deadline - time.time())))
        if ended:
            why = "SIGTERM"
            break
        record = fl.record()
        if record is None:
            why = "긱 기록이 없어졌다(합쳐 치움)"
            break
        if record.get("moving"):
            why = "다른 기기로 옮기는 중(move 가 끝에 새로 붙인다)"
            break
        if (_read_json(_path(fl, "watch.json")) or {}).get("pid") != me:
            why = "기록이 이 프로세스의 것이 아니다"
            break
        try:
            tick(fl, record, memo, time.time())
        except Halt:
            why = "SIGTERM(도는 상태 명령을 끊었다)"
            break
        except (Stop, ValueError, OSError) as error:
            _log("살피다 실패 — 다음 간격에 다시 본다: %s" % error)
        if memo.closed:
            why = "흐름이 닫혔다(보내기 직전에 봄 — 보내지 않았다)"
            break
        if record.get("paused"):
            why = paused_end(memo)
    _log("끝 — %s" % why)
    info = _read_json(_path(fl, "watch.json"))
    if info and info.get("pid") == me:
        try:
            os.remove(_path(fl, "watch.json"))
        except OSError:
            pass
    return 0
