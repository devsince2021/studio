"""떼어 띄우기 — run 을 새 세션으로(부른 쪽이 끝나도, ssh 너머로 불렸으면 ssh 가 끝나도 산다). 표준 출력·오류는 로그 파일에
덧붙게(파이썬이 멈추며 남기는 글도 거기), 로그 파일이 LOG_MAX 보다 크면 띄우기 전에 뒤 절반만 남긴다."""
import os
import subprocess
import sys

ENTRY = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main.py")
LOG_MAX = 64 * 1024  # 띄울 때 이보다 크면 뒤 절반만 남긴다 — 환경과 무관한 숫자라 코드에 둔다


def trim(path):
    """로그가 LOG_MAX 보다 크면 뒤 절반(줄 경계부터)만 남긴다 — 띄울 때만."""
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


def spawn(job):
    """run 을 떼어 띄운 pid."""
    trim(job.log)
    with open(job.log, "a", encoding="utf-8") as out:
        proc = subprocess.Popen([sys.executable, ENTRY, "run"] + job.argv(), cwd=job.cwd, stdin=subprocess.DEVNULL,
                                stdout=out, stderr=out, start_new_session=True, close_fds=True)
    return proc.pid
