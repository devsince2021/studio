"""돌리는 틀 — 처음 한 번(begin), 간격마다(look), 끝낼 때 한 번(end) 건네받은 명령 줄을 실행하고 답으로 계속·끝만 가린다.

답의 꼴(이 패키지의 말): 종료 코드 0, 표준 출력 JSON 하나 {"end": null | "<까닭>", "lines": ["<로그에 적을 줄>", …]}.
end 가 null 이면 계속, 글이면 끝(그 글이 끝낸 까닭). lines 는 뜻을 모른 채 차례대로 로그에 덧붙인다(줄마다 앞에 적은 때).
명령 줄의 낱말 안 {pid} 는 이 프로세스의 pid, end 명령의 {why} 는 끝낸 까닭으로 바꿔 넣는다.

- begin 의 답이 끝이면 end 를 돌리지 않고 끝난다(시작하지 않았으니 거둘 것이 없다). begin 이 실패하면(답이 꼴에 안 맞음) 한 줄 적고
  그렇게 끝난다.
- look 이 실패하면 한 줄 적고 다음 간격에 다시 — 한 번의 실패로는 끝나지 않는다.
- SIGTERM 을 받으면 자던 것은 곧 깨고, 돌던 명령은 마치게 둔 뒤 --on-term 의 까닭으로 끝낸다(명령에는 신호를 보내지 않는다).
- 끝날 때(begin 이 끝을 답한 때 말고) end 를 한 번 돌린다.
이 프로세스는 아무것도 들고 있지 않는다 — 이어 갈 것은 명령 쪽이 제 기록에 둔다.
"""
import json
import os
import signal
import subprocess
import time

FAILED_BEGIN = "시작 명령이 실패해 끝 — %s"
FAILED_LOOK = "명령이 실패했다 — 다음 간격에 다시 부른다: %s"
FAILED_END = "끝 명령이 실패했다 — %s"


def _one_line(text):
    return " ".join(str(text).split()) or "-"


def write(log, lines):
    """줄마다 '<적은 때> <줄>' 로 덧붙인다(한 줄로 펴서)."""
    if not lines:
        return
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    with open(log, "a", encoding="utf-8") as f:
        for line in lines:
            f.write("%s %s\n" % (stamp, _one_line(line)))


def fill(argv, pid, why=None):
    out = []
    for word in argv:
        word = word.replace("{pid}", str(pid))
        if why is not None:
            word = word.replace("{why}", why)
        out.append(word)
    return out


def call(argv, pid, why=None):
    """(답 또는 None, 실패한 까닭 한 줄). 답은 {"end", "lines"}."""
    try:
        done = subprocess.run(fill(argv, pid, why), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True)
    except OSError as error:
        return None, "실행하지 못했다: %s" % error
    err = [l for l in done.stderr.splitlines() if l.strip()]
    if done.returncode != 0:
        return None, "종료 코드 %d%s" % (done.returncode, (" — " + err[-1]) if err else "")
    try:
        answer = json.loads(done.stdout)
    except ValueError:
        return None, "답이 JSON 이 아니다"
    if not isinstance(answer, dict) or "end" not in answer or not isinstance(answer.get("lines", []), list):
        return None, "답의 꼴이 틀렸다(end·lines)"
    end = answer["end"]
    if end is not None and not (isinstance(end, str) and end):
        return None, "답의 end 는 null 이나 비지 않은 글이다"
    return {"end": end, "lines": [str(l) for l in answer.get("lines", [])]}, None


def nap(seconds, ended):
    """seconds 동안 쉰다(SIGTERM 을 받으면 곧 깬다). 끝까지 쉬었으면 True."""
    end = time.time() + seconds
    while not ended and time.time() < end:
        time.sleep(min(0.2, max(0.0, end - time.time())))
    return not ended


def run(job):
    """끝날 때까지 돈다. 종료 코드."""
    ended = []
    signal.signal(signal.SIGTERM, lambda *_: ended.append(True))
    me = os.getpid()
    if job.cwd:
        os.chdir(job.cwd)
    if job.begin:
        answer, why = call(job.begin, me)
        if answer is None:
            write(job.log, [FAILED_BEGIN % why])
            return 1
        write(job.log, answer["lines"])
        if answer["end"] is not None:
            return 0
    why = None
    while why is None:
        if not nap(job.every, ended):
            why = job.on_term
            break
        answer, failed = call(job.look, me)
        if answer is None:
            write(job.log, [FAILED_LOOK % failed])
        else:
            write(job.log, answer["lines"])
            why = answer["end"]
        if ended and why is None:
            why = job.on_term
    if job.end:
        answer, failed = call(job.end, me, why)
        write(job.log, [FAILED_END % failed] if answer is None else answer["lines"])
    return 0
