"""보낸 기록 — 그 기기에 하나: `~/.claude/studio/notify/`(폴더 0700) 아래 `sent.jsonl`(0600, 보낸 알림 한 줄씩)과 `send.lock`.

자리는 Claude 홈(`CLAUDE_CONFIG_DIR`)이 아니라 그 기기 사용자의 기본 Claude 자리(`~/.claude`)다 — 에이전트마다 홈이 따로라
홈을 따르면 같은 key 가 에이전트마다 다시 나간다. 저장소 안에는 두지 않는다. 시험용: 환경 변수 AGENTS_NOTIFY_STATE_DIR.

- 줄 꼴: {"key", "from", "title", "sent_at", "messageId"} — 본문·주소는 적지 않는다. 덧붙이기는 한 번의 write(O_APPEND).
- 보내기는 `send.lock`의 flock(기다리지 않음)을 잡은 동안만 — 다른 전송이 잡고 있으면 거절한다(같은 key 를 동시에 두 번 불러도
  하나만 나간다). 프로세스가 죽으면 잠금은 저절로 풀린다(남은 파일은 막지 않는다).
- 기록·잠금 자리를 읽고 쓰지 못하면(OSError — 권한·폴더 자리의 파일 등) Stop 으로 멈춘다(종료 2·`notify: <까닭>`, traceback 없이).
"""
import fcntl
import json
import os

from libs.errors import Stop

ENV = "AGENTS_NOTIFY_STATE_DIR"
LEDGER = "sent.jsonl"
LOCK = "send.lock"
BUSY = "다른 알림을 보내는 중이다 — 기다리지 않는다, 잠시 뒤 다시 부른다"


def folder():
    given = os.environ.get(ENV)
    return os.path.abspath(given) if given else os.path.join(os.path.expanduser("~"), ".claude", "studio", "notify")


def _make(where):
    try:
        os.makedirs(where, mode=0o700, exist_ok=True)
    except OSError as error:
        raise Stop("보낸 기록 자리를 만들지 못했다: %s (%s)" % (where, _why(error)))


def _why(error):
    return getattr(error, "strerror", None) or type(error).__name__


def find(key, where=None):
    """그 key 의 보낸 기록 한 줄 또는 None. 깨진 줄은 건너뛴다."""
    path = os.path.join(where or folder(), LEDGER)
    if not os.path.isfile(path):
        return None
    found = None
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict) and row.get("key") == key:
                    found = row
    except (OSError, UnicodeDecodeError) as error:
        raise Stop("보낸 기록을 읽지 못했다: %s (%s)" % (path, _why(error)))
    return found


def _open(path):
    return os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)


def writable(where=None):
    """보내기 전에 기록에 덧붙일 수 있는지 — 덧붙이기로 열어 보고 닫는다(없으면 빈 기록이 생긴다). 못 열면 Stop(읽기 전용·폴더 등 —
    보낸 뒤에야 알면 부를 때마다 보내고 기록을 못 남겨 같은 key 가 다시 나간다)."""
    path = os.path.join(where or folder(), LEDGER)
    try:
        os.close(_open(path))
    except OSError as error:
        raise Stop("보낸 기록에 덧붙일 수 없어 보내지 않았다: %s (%s)" % (path, _why(error)))


def add(row, where=None):
    where = where or folder()
    path = os.path.join(where, LEDGER)
    data = (json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8")
    try:
        fd = _open(path)
        try:
            os.write(fd, data)
        finally:
            os.close(fd)
    except OSError as error:
        raise Stop("보낸 기록을 적지 못했다: %s (%s)" % (path, _why(error)))


class Lock(object):
    """with Lock() as where: — 그 기기의 전송 잠금(기다리지 않음). 잡혀 있으면 BUSY 로 멈춘다."""

    def __init__(self):
        self.where = folder()
        self.fd = None

    def __enter__(self):
        _make(self.where)
        path = os.path.join(self.where, LOCK)
        try:
            self.fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
        except OSError as error:
            raise Stop("전송 잠금을 열지 못했다: %s (%s)" % (path, _why(error)))
        try:
            fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(self.fd)
            self.fd = None
            raise Stop(BUSY)
        return self.where

    def __exit__(self, *exc):
        if self.fd is not None:
            fcntl.flock(self.fd, fcntl.LOCK_UN)
            os.close(self.fd)
            self.fd = None
        return False
