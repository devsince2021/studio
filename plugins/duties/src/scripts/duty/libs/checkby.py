"""자기 일 대기의 확인 시각(check-by)과 깨우기.

자기 일(시험·검사·셸 같은 이 세션이 건 백그라운드 일)을 기다리며 턴을 끝내면, 그 일이 걸려 끝 알림이 오지 않을 때 세션이 소리 없이
멈춘다. 그래서 자기 일 대기에는 확인 시각을 꼭 받고(wait --check-by), 그 시각에 세션을 깨운다.

- 확인 시각 꼴: `<N>`·`<N>m`(분)·`<N>h`(시간)·`<N>s`(초)·`HH:MM`(이 기기 시각 — 이미 지났으면 다음 날). 지금부터 MAX_MINUTES 안.
  저장은 UTC ISO(wait.check_by).
- 확인 시각은 모든 대기에 꼭(duties.wait). 자기 일인지(--who 에 SELF_WORDS 의 낱말)는 거절 글을 가르는 데만 쓴다 — 그 일을 직접 보라고.
- 자기 자신 가리킴(names_self): 글머리가 SELF_NAMES 의 낱말이나 이 세션의 에이전트 이름(STUDIO_AGENT·저장 열쇠 이름)이고 바로 뒤가
  끝·빈칸·괄호·문장 부호(한글·이름 꼴 글자 영문·숫자·`.`·`_`·`-`가 아님 — `저장소`도, 이름이 `billing` 일 때 `billing-lead`도 아니다). --who 가 자기 자신을 가리키는데 자기 일 낱말이 없으면(`저`,
  `저(4차 이어 돌리기)`) 거절한다 — 기다릴 것은 그 일(시험·검사 …)이고 --check-by 와 함께, 아니면 남(명령 입력 검사 — 턴 끝 훅은 보지
  않는다). 기다림 꼴 due 의 counterpart 도 자기 자신을 이 경계로 뺀다.
- 깨우기: 세션 환경에 축 사이 약속 STUDIO_SEND·STUDIO_AGENT 가 있으면 떼어 띄운 깨움 프로세스(main.py wake)가 확인 시각까지 자다가,
  그 duty 가 아직 같은 확인 시각으로 대기면 `<STUDIO_SEND> <STUDIO_AGENT> <글> --from <STUDIO_AGENT>` 로 그 세션 자신에게 한 줄 보낸다
  (세션이 쉬는 중이어도 새 턴이 열린다 — 교대 뒤면 같은 이름의 새 세션에). 자는 동안 DUTIES_DUTY_WAKE_POLL_MS 마다 저장을 다시 보고,
  그 duty 가 끝났거나 다른 확인 시각으로 바뀌었거나 저장이 없어졌으면 보내지 않고 끝난다. 결과는 <기록 뿌리>/wake.log 에 한 줄.
  깨울 길이 없으면(이름 없는 세션 등) wait.wake 가 null — 명령 출력의 notice 가 하네스 타이머(Bash run_in_background 의 sleep)를
  권한다(턴 끝 훅은 막지 않는다).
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
# 자기 자신을 가리키는 낱말(글머리에서, 뒤가 한글·영문·숫자가 아닐 때만)
SELF_NAMES = ("저", "나", "제가", "내가", "저는", "나는", "자기", "본인", "self", "me", "myself")
_SPAN = re.compile(r"^\s*(\d+)\s*([smh]?)\s*$")
_CLOCK = re.compile(r"^\s*(\d{1,2}):(\d{2})\s*$")
POLL_KEY = "DUTIES_DUTY_WAKE_POLL_MS"


def is_self(who):
    text = (who or "").lower()
    return any(word in text for word in SELF_WORDS)


def own_names(key, environ):
    """이 세션의 에이전트 이름들 — 저장 열쇠 이름(에이전트 열쇠일 때)과 STUDIO_AGENT."""
    names = [key[1]] if key and key[0] == "agents" else []
    agent = (environ.get(store.AGENT_ENV) or "").strip()
    return names + [agent] if agent and agent not in names else names


def names_self(text, own=()):
    """글머리가 자기 자신(SELF_NAMES·에이전트 이름)을 가리키나 — `저(…)`·`나 — …`는 예, `저장소`는 아니오."""
    words = "|".join(re.escape(w) for w in sorted(set(SELF_NAMES) | {n for n in own if n}, key=len, reverse=True))
    return bool(re.match(r"^(?:%s)(?![가-힣%s])" % (words, store.NAME_CHARS), (text or "").strip(), re.IGNORECASE))


def bare_self(who, own=()):
    """--who 가 자기 자신만 가리키고 자기 일 낱말이 없나(거절할 꼴)."""
    return names_self(who, own) and not is_self(who)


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
