#!/usr/bin/env python3
"""흐름이 직접 돌리는 검증(설정 verify.run)의 감싸는 러너 — coding-job check 가 새 세션으로 떼어 띄운다.

    python3 verify_runner.py <기록 자리>/state.json
    python3 verify_runner.py --spawn <기록 자리>/state.json   (자기를 새 세션으로 떼어 띄우고 러너가 pid 를 적으면 그 pid 를 내고 끝)

--spawn: check 가 검증을 **긱이 있는 기기에서** 띄우는 길(같은 기기도 같은 길). state.json 의 log 에 출력을 잇고, cwd 에서, 지금 환경에
state.json 의 env 를 더해 러너를 띄운다. 러너가 pid 를 적거나 끝나면 {"pid", "ended"} 한 줄을 내고 종료 0, 30초 안에 안 뜨면 그
러너 묶음을 SIGTERM 으로 내리고 종료 3, 러너가 pid 를 적기 전에 끝나면 종료 4.

check 가 미리 써 둔 state.json(명령·작업 자리·로그 자리)을 읽어 자기 pid 를 적고, 명령을 돌려 출력을 로그에 이어 쓰고,
끝나면 끝 시각과 종료 코드를 적는다. 받은 SIGTERM·SIGINT 는 검증 명령에 넘기고 그 종료 코드(음수 = 신호)를 적는다.
명령을 띄우지 못하면 종료 코드 127. 판정은 하지 않는다 — 꼴의 정본은 coding-job.json 의 verify.
다른 모듈을 불러오지 않는다(이 파일 하나로 돈다). 기록은 임시 파일에 쓰고 갈아 끼운다.
"""
import json
import os
import signal
import subprocess
import sys
import tempfile
import time


def read(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save(path, data):
    fd, tmp = tempfile.mkstemp(prefix=".state.", dir=os.path.dirname(path))
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    os.replace(tmp, path)


SPAWN_SECONDS = 30
SPAWN_POLL = 0.05


def spawn(path):
    data = read(path)
    env = dict(os.environ, **dict((k, str(v)) for k, v in (data.get("env") or {}).items()))
    with open(data["log"], "ab") as out:
        runner = subprocess.Popen([sys.executable, os.path.abspath(__file__), path], cwd=data["cwd"], env=env,
                                  stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, close_fds=True,
                                  start_new_session=True)
    deadline = time.time() + SPAWN_SECONDS
    while True:
        try:
            seen = read(path)
        except (OSError, ValueError):
            seen = {}
        if seen.get("pid") or seen.get("ended") is not None:
            sys.stdout.write(json.dumps({"pid": seen.get("pid"), "ended": seen.get("ended")}) + "\n")
            return 0
        if runner.poll() is not None:
            sys.stderr.write("검증 러너가 pid 를 적기 전에 끝났다(종료 코드 %s) — 로그 %s\n" % (runner.returncode, data["log"]))
            return 4
        if time.time() >= deadline:
            try:
                os.killpg(runner.pid, signal.SIGTERM)  # 이번에 띄운 러너 묶음만(새 세션 — 묶음 번호 = 러너 pid)
            except OSError:
                pass
            sys.stderr.write("검증 러너가 %d초 안에 뜨지 않아 내렸다(러너 pid %s) — 로그 %s\n" % (SPAWN_SECONDS, runner.pid, data["log"]))
            return 3
        time.sleep(SPAWN_POLL)


def main(argv):
    if argv[:1] == ["--spawn"]:
        return spawn(os.path.abspath(argv[1]))
    path = os.path.abspath(argv[0])
    data = read(path)
    data["pid"] = os.getpid()
    save(path, data)
    with open(data["log"], "ab") as log:
        try:
            child = subprocess.Popen(data["command"], cwd=data["cwd"], stdin=subprocess.DEVNULL, stdout=log,
                                     stderr=subprocess.STDOUT)
        except OSError as error:
            log.write(("검증 명령을 띄우지 못했다: %s\n" % error).encode("utf-8"))
            code = 127
        else:
            def forward(number, _frame):
                try:
                    child.send_signal(number)
                except OSError:
                    pass
            signal.signal(signal.SIGTERM, forward)
            signal.signal(signal.SIGINT, forward)
            code = child.wait()
    data = read(path)
    data.update({"ended": time.time(), "ended_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "exit_code": code})
    save(path, data)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
