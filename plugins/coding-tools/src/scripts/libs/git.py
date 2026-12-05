"""git 부르기 — 이 플러그인의 패키지들이 같이 쓴다(패키지를 모른다). 결과는 subprocess.CompletedProcess(글), 판정은 부르는 쪽.
at(libs/at.py 의 At)을 주면 그 기기에서 돈다(같은 칸 — returncode·stdout·stderr)."""
import subprocess


def git(where, *args, **kw):
    at = kw.get("at")
    argv = ["git", "-c", "core.quotepath=off", "-C", where] + list(args)
    if at is not None and not at.local:
        return at.run(argv)
    return subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
