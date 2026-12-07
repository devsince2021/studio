"""자기 일 대기의 확인 시각(check-by)과 깨우기.

자기 일(시험·검사·셸 같은 이 세션이 건 백그라운드 일)을 기다리며 턴을 끝내면, 그 일이 걸려 끝 알림이 오지 않을 때 세션이 소리 없이
멈춘다. 그래서 자기 일 대기에는 확인 시각을 꼭 받고(wait --check-by), 그 시각에 세션을 깨운다.

- 확인 시각 꼴: `<N>`·`<N>m`(분)·`<N>h`(시간)·`<N>s`(초)·`HH:MM`(이 기기 시각 — 이미 지났으면 다음 날). 지금부터 MAX_MINUTES 안.
  저장은 UTC ISO(wait.check_by).
- 자기 일인지: --who 에 SELF_WORDS 의 낱말이 들면 자기 일로 보고 --check-by 가 없으면 거절한다. --check-by 를 주면 상대가 무엇이든
  확인 시각이 걸린다. (턴 끝 훅은 입력의 background_tasks 로도 본다 — libs/turnend.)
- 깨우기: 세션 환경에 축 사이 약속 STUDIO_SEND·STUDIO_AGENT 가 있으면 떼어 띄운 깨움 프로세스(main.py wake)가 확인 시각까지 자다가,
  그 duty 가 아직 같은 확인 시각으로 대기면 `<STUDIO_SEND> <STUDIO_AGENT> <글> --from <STUDIO_AGENT>` 로 그 세션 자신에게 한 줄 보낸다
  (세션이 쉬는 중이어도 새 턴이 열린다 — 교대 뒤면 같은 이름의 새 세션에). 자는 동안 DUTIES_DUTY_WAKE_POLL_MS 마다 저장을 다시 보고,
  그 duty 가 끝났거나 다른 확인 시각으로 바뀌었거나 저장이 없어졌으면 보내지 않고 끝난다. 결과는 <기록 뿌리>/wake.log 에 한 줄.
  깨울 길이 없으면(이름 없는 세션 등) wait.wake 가 null — 턴 끝 훅이 한 번 막아 하네스 타이머(Bash run_in_background 의 sleep)를
  걸게 한다.
"""
import datetime
import json
import os
import re
import shlex
import subprocess
import sys
import time

from duty.libs import store, tuning
from duty.libs.errors import Stop

SEND_ENV = "STUDIO_SEND"
MAX_MINUTES = 24 * 60
SEND_SECONDS = 30
# 자기 일로 보는 --who 낱말(소문자로 견준다)
SELF_WORDS = ("시험", "검사", "셸", "빌드", "실행", "백그라운드", "test", "check", "shell", "build", "job", "run")
_SPAN = re.compile(r"^\s*(\d+)\s*([smh]?)\s*$")
_CLOCK = re.compile(r"^\s*(\d{1,2}):(\d{2})\s*$")
POLL_KEY = "DUTIES_DUTY_WAKE_POLL_MS"


def is_self(who):
    text = (who or "").lower()
    return any(word in text for word in SELF_WORDS)


def parse(text, now=None):
    """--check-by 글 → aware UTC datetime. 틀리면 멈춘다."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    span = _SPAN.match(text or "")
    clock = _CLOCK.match(text or "")
    if span:
        unit = {"": 60, "m": 60, "h": 3600, "s": 1}[span.group(2)]
        at = now + datetime.timedelta(seconds=int(span.group(1)) * unit)
    elif clock and int(clock.group(1)) < 24 and int(clock.group(2)) < 60:
        local = now.astimezone()
        at = local.replace(hour=int(clock.group(1)), minute=int(clock.group(2)), second=0, microsecond=0)
        if at <= local:
            at += datetime.timedelta(days=1)
        at = at.astimezone(datetime.timezone.utc)
    else:
        raise Stop("--check-by 꼴이 틀렸다: %r — <분>·<N>m·<N>h·<N>s·HH:MM" % text)
    if at <= now or (at - now).total_seconds() > MAX_MINUTES * 60:
        raise Stop("--check-by 는 지금부터 %d분 안의 앞날이어야 한다: %r" % (MAX_MINUTES, text))
    return at.replace(microsecond=0)


def iso(at):
    return at.astimezone(datetime.timezone.utc).replace(microsecond=0).isoformat()


def local_hm(text):
    at = store.parse_time(text)
    return at.astimezone().strftime("%H:%M") if at else "?"


def overdue(duty, now=None):
    """대기 duty 의 확인 시각이 지났나."""
    if duty.get("state") != "waiting":
        return False
    at = store.parse_time((duty.get("wait") or {}).get("check_by"))
    now = now or datetime.datetime.now(datetime.timezone.utc)
    return bool(at and at <= now)


def entry():
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main.py")


def arm(home, key, n, check_by, environ):
    """깨움 프로세스를 떼어 띄운다 — {"how": "send", "pid"} 또는 깨울 길이 없으면 None."""
    send = (environ.get(SEND_ENV) or "").strip()
    if not send or key[0] != "agents":
        return None
    argv = [sys.executable, entry(), "wake", "--home", home, "--key", store.label(key), "--n", str(n), "--at", check_by]
    proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            start_new_session=True, close_fds=True, env=dict(environ))
    return {"how": "send", "pid": proc.pid}


def _log(home, text):
    path = os.path.join(store.root(home), "wake.log")
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write("%s %s\n" % (store.now(), text))
    except OSError:
        pass


def _still(home, key, n, at):
    """그 duty 가 아직 같은 확인 시각으로 대기인가 — (예/아니오, duty 또는 None)."""
    data = store.load(home, key)
    if data is None:
        return False, None
    for duty in data.get("duties") or []:
        if duty.get("n") == n:
            same = duty.get("state") == "waiting" and (duty.get("wait") or {}).get("check_by") == at
            return same, duty
    return False, None


def message(duty):
    wait_ = duty.get("wait") or {}
    return ("[duties] #%s %s — 확인 시각(%s)이 지났다. 기다리던 자기 일(%s)이 아직 도는지 직접 본다(경과·CPU·출력이 늘었는지 — 멈췄으면 "
            "그 pid 로 내리고 좁혀 다시). 그 뒤 duty start/done 으로 옮기거나, 더 기다리면 duty wait %s --who … --why … --check-by <분|HH:MM>." % (
                duty.get("n"), duty.get("name"), local_hm(wait_.get("check_by")), wait_.get("who") or "?", duty.get("n")))


def wake(home, label, n, at, environ):
    """main.py wake — 확인 시각까지 자다가 그 세션에 한 줄. 종료 코드."""
    kind, _, name = label.partition("/")
    key = (kind, name)
    due = store.parse_time(at)
    if due is None or kind != "agents" or not name:
        _log(home, "wake %s #%s: 틀린 인자 — 끝" % (label, n))
        return 2
    poll = tuning.count(POLL_KEY) / 1000.0
    while True:
        same, duty = _still(home, key, n, at)
        if not same:
            _log(home, "wake %s #%s: 바뀌었다(끝·다시 대기·저장 없음) — 보내지 않음" % (label, n))
            return 0
        left = (due - datetime.datetime.now(datetime.timezone.utc)).total_seconds()
        if left <= 0:
            break
        time.sleep(min(poll, left))
    send = (environ.get(SEND_ENV) or "").strip()
    try:
        done = subprocess.run(shlex.split(send) + [name, message(duty), "--from", name], stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=SEND_SECONDS)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        _log(home, "wake %s #%s: 보내지 못했다 — %s" % (label, n, error))
        return 1
    if done.returncode != 0:
        first = (done.stderr.strip().splitlines() or ["종료 %d" % done.returncode])[0]
        _log(home, "wake %s #%s: 보내지 못했다 — %s" % (label, n, first[:200]))
        return 1
    _log(home, "wake %s #%s: 보냄 %s" % (label, n, json.dumps(at)))
    return 0
