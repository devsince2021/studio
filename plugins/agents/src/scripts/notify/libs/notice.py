"""알림 한 건 — 글 짓기·검사, 같은 key 한 번만, 꺼짐, 보내고 기록하기(차례).

차례: key·칸 검사 → 글(2000자 넘으면 거절) → 이미 보낸 key 면 그 기록(repeated) → --dry-run 이면 길이만(웹훅 파일은 읽지 않는다)
→ 세팅이 꺼져 있으면 거절 → 웹훅 파일 검사 → 잠금 → 잠금 안에서 다시 보낸 key 인지 → 기록에 덧붙일 수 있는지(덧붙이기로 열어 봄 —
못 열면 보내지 않고 멈춘다) → 보내기 → 기록. 전송 실패·접수 불명은 기록하지 않는다(같은 key 로 다시 부르면 보낸다). 열어 본 뒤에도
기록을 못 적으면(그 사이 디스크가 참 등) 보낸 것은 성공이라 멈추지 않고(종료 0, sent true) notices 에 "보냈으나 기록 못 함"을
messageId 와 함께 싣는다. 기록·잠금 자리의 OSError 는 ledger 가 Stop 으로 바꾼다(종료 2).
"""
import datetime
import re

from libs.errors import Stop
from notify.libs import hook, ledger, settings

KEY = re.compile(r"^[a-z0-9][a-z0-9._-]{2,79}$")
LIMIT = 2000
UNRECORDED = "보냈으나 기록 못 함(messageId %s) — 같은 key 로 다시 부르면 한 번 더 나간다: %s"
OFF = "알림이 꺼져 있다 — %s. 켜려면 세팅 %s.%s 에 웹훅 주소 파일의 절대 경로를 넣는다(notify config example)"


def now():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat()


def message(sender, title, body):
    for name, value in (("from", sender), ("title", title), ("body", body)):
        if not isinstance(value, str) or not value.strip():
            raise Stop("%s 가 비었다" % name)
    sender = sender.strip()
    content = "[알림] %s\n%s\n%s\n자세한 내용과 답은 %s 세션에서." % (sender, title.strip(), body.strip(), sender)
    if len(content) > LIMIT:
        raise Stop("알림이 %d자를 넘는다(%d자) — 요약만 보내고 자세한 내용은 세션에 둔다" % (LIMIT, len(content)))
    return content


def _result(key, **kw):
    got = {"key": key, "sent": False, "repeated": False, "dry_run": False, "messageId": None, "sent_at": None,
           "notices": []}
    got.update(kw)
    return got


def send(key, sender, title, body, dry_run=False):
    if not KEY.match(key or ""):
        raise Stop("key 는 소문자·숫자·.-_ 로 3~80자다(같은 알림은 같은 key, 내용이 바뀌면 새 key)")
    content = message(sender, title, body)
    before = ledger.find(key)
    if before:
        return _result(key, repeated=True, messageId=before.get("messageId"), sent_at=before.get("sent_at"))
    if dry_run:
        path, why = settings.webhook_file()
        told = [] if path else [OFF % (why, settings.WHERE, settings.FIELD)]
        return _result(key, dry_run=True, length=len(content), enabled=bool(path), notices=told)
    path, why = settings.webhook_file()
    if not path:
        raise Stop(OFF % (why, settings.WHERE, settings.FIELD))
    url, told = hook.read(path)
    with ledger.Lock() as where:
        again = ledger.find(key, where)
        if again:
            return _result(key, repeated=True, messageId=again.get("messageId"), sent_at=again.get("sent_at"),
                           notices=told)
        ledger.writable(where)  # 기록을 못 남길 자리면 보내기 전에 멈춘다(종료 2)
        message_id = hook.post(url, content)
        row = {"key": key, "from": sender.strip(), "title": title.strip(), "sent_at": now(), "messageId": message_id}
        try:
            ledger.add(row, where)
        except Stop as stop:  # 보낸 것은 성공이다 — 멈추지 않고 알린다(같은 key 로 다시 부르면 한 번 더 나간다)
            told = told + [UNRECORDED % (message_id, stop)]
    return _result(key, sent=True, messageId=message_id, sent_at=row["sent_at"], notices=told)
