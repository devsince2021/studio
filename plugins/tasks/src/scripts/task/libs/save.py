"""기록 파일을 바꾸고 그 파일들만 커밋한다.

- 커밋은 git add -- <파일들> 뒤 git commit --only -- <파일들>. 저장소에 다른 변경이
  스테이징돼 있어도 함께 실리지 않는다.
- 바꾸기 전에 기록 파일에 커밋 안 된 손 변경이 있으면 멈춘다(clean).
- 바꾸는 중이나 커밋에서 실패하면 파일을 바꾸기 전 바이트로 되돌리고(새로 만든 파일·빈 폴더는 지우고) 멈춘다.
"""
import os

from libs.errors import Stop
from task.libs.place import git

RECORDS = ("task.json", "history.md", "carry.md")


def clean(root, folder, names=RECORDS):
    files = [os.path.join(folder, name) for name in names]
    done = git(root, "status", "--porcelain", "--untracked-files=all", "--", *files)
    if done.returncode != 0:
        raise Stop("git status 실패: %s" % done.stderr.strip())
    if done.stdout.strip():
        raise Stop("기록 파일에 커밋 안 된 손 변경이 있다 — 먼저 정리한다:\n%s" % done.stdout.rstrip())


def _snapshot(files):
    taken = {}
    for file in files:
        if os.path.exists(file):
            with open(file, "rb") as f:
                taken[file] = f.read()
        else:
            taken[file] = None
    return taken


def _restore(taken, made_dirs):
    for file, before in taken.items():
        if before is None:
            if os.path.exists(file):
                os.remove(file)
        else:
            with open(file, "wb") as f:
                f.write(before)
    for folder in reversed(made_dirs):
        if os.path.isdir(folder) and not os.listdir(folder):
            os.rmdir(folder)


def commit(root, files, title, change, made_dirs=()):
    """change() 로 files 를 바꾸고 files 만 title 로 커밋. 커밋 해시를 돌려준다.

    title: 글, 또는 바꾼 뒤에 글을 돌려주는 함수(바꿔 봐야 정해지는 번호를 넣을 때).
    made_dirs: change 가 새로 만드는 폴더(실패하면 비었을 때 지운다), 바깥부터 안쪽 차례.
    """
    made_dirs = list(made_dirs)
    taken = _snapshot(files)
    try:
        change()
    except BaseException:
        _restore(taken, made_dirs)
        raise
    if callable(title):
        title = title()
    added = git(root, "add", "--", *files)
    done = added if added.returncode != 0 else git(root, "commit", "-q", "--only", "-m", title, "--", *files)
    if done.returncode != 0:
        git(root, "reset", "-q", "--", *files)
        _restore(taken, made_dirs)
        raise Stop("커밋하지 못해 되돌렸다: %s" % (done.stderr.strip() or done.stdout.strip()))
    return git(root, "rev-parse", "HEAD").stdout.strip()
