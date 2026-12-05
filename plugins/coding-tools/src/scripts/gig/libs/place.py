"""긱의 작업 경로와 브랜치 — 만들기와 지우기. 지우기는 합쳐진 것만, 강제(--force·-D) 없음."""
import os
import subprocess

from libs.errors import Stop


def git(where, *args):
    return subprocess.run(["git", "-c", "core.quotepath=off", "-C", where] + list(args),
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)


def absolute(path, label):
    if not path or not os.path.isabs(path):
        raise Stop("%s 는 절대 경로다: %r" % (label, path))
    return path.rstrip("/")


def make(lead_worktree, worktree, branch, start="HEAD", existing=False):
    """start: 갈라 낼 자리(기본 그 저장소의 HEAD — 다른 기기의 본 저장소는 HEAD 가 리드 브랜치가 아니라 리드 브랜치 이름을 준다).
    existing: 이미 있는 가지를 그대로 연다(start 는 보지 않는다 — 긱을 다른 기기로 옮길 때 받아 온 가지). 가지가 없으면 멈춘다.
    작업 경로는 어느 쪽이든 새로 만든다(있으면 멈춘다)."""
    lead_worktree, worktree = absolute(lead_worktree, "--lead-worktree"), absolute(worktree, "--worktree")
    if os.path.exists(worktree):
        raise Stop("작업 경로가 이미 있다: %s" % worktree)
    if existing:
        found = git(lead_worktree, "rev-parse", "--verify", "-q", "refs/heads/%s^{commit}" % branch)
        if found.returncode != 0:
            raise Stop("열 가지가 없다: %s (%s)" % (branch, lead_worktree))
        done = git(lead_worktree, "worktree", "add", "-q", worktree, branch)
        if done.returncode != 0:
            raise Stop("작업 경로를 만들지 못했다: %s" % done.stderr.strip())
        return {"worktree": worktree, "branch": branch, "base": found.stdout.strip()}
    if git(lead_worktree, "rev-parse", "--verify", "-q", "refs/heads/" + branch).returncode == 0:
        raise Stop("브랜치가 이미 있다: %s" % branch)
    found = git(lead_worktree, "rev-parse", "--verify", "-q", (start or "HEAD") + "^{commit}")
    if found.returncode != 0:
        raise Stop("갈라 낼 자리가 없다: %s (%s)" % (start, lead_worktree))
    base = found.stdout.strip()
    done = git(lead_worktree, "worktree", "add", "-q", "-b", branch, worktree, base)
    if done.returncode != 0:
        raise Stop("작업 경로를 만들지 못했다: %s" % done.stderr.strip())
    return {"worktree": worktree, "branch": branch, "base": base}


def remove(lead_worktree, worktree, branch, merged_into=None, keep_branch=False):
    """합쳐진 것만 지운다(강제 없음). merged_into: 합쳐졌는지 볼 가지(기본 그 저장소의 HEAD — 다른 기기의 본 저장소는 HEAD 가
    리드 브랜치가 아니라 이름을 준다). 그때는 git branch -d 가 HEAD 로 보므로 확인한 커밋일 때만 지우는 update-ref 로 지운다.
    keep_branch: 가지는 그대로 두고 작업 경로만(합쳐졌는지 보지 않는다 — 가지가 남으니 잃는 커밋이 없다. 커밋 안 된 변경이
    있으면 git 이 멈춘다 — 강제 없음)."""
    lead_worktree, worktree = absolute(lead_worktree, "--lead-worktree"), absolute(worktree, "--worktree")
    tip = git(lead_worktree, "rev-parse", "--verify", "-q", "refs/heads/" + branch)
    out = {"worktree": worktree, "branch": branch, "worktree_removed": False, "branch_removed": False}
    if keep_branch:
        if os.path.exists(worktree):
            done = git(lead_worktree, "worktree", "remove", worktree)
            if done.returncode != 0:
                raise Stop("작업 경로를 지우지 못했다(강제하지 않는다): %s" % done.stderr.strip())
            out["worktree_removed"] = True
        return out
    into = merged_into or "HEAD"
    if tip.returncode == 0:
        merged = git(lead_worktree, "merge-base", "--is-ancestor", tip.stdout.strip(), into).returncode == 0
        if not merged:
            raise Stop("브랜치 %s 가 %s 에 합쳐지지 않아 지우지 않는다" % (branch, "리드 HEAD" if into == "HEAD" else into))
    if os.path.exists(worktree):
        done = git(lead_worktree, "worktree", "remove", worktree)
        if done.returncode != 0:
            raise Stop("작업 경로를 지우지 못했다(강제하지 않는다): %s" % done.stderr.strip())
        out["worktree_removed"] = True
    if tip.returncode == 0 and merged_into:
        done = git(lead_worktree, "update-ref", "-d", "refs/heads/" + branch, tip.stdout.strip())
        if done.returncode != 0:
            raise Stop("브랜치를 지우지 못했다(강제하지 않는다): %s" % done.stderr.strip())
        git(lead_worktree, "config", "--remove-section", "branch." + branch)
        out["branch_removed"] = True
    elif tip.returncode == 0:
        done = git(lead_worktree, "branch", "-d", branch)
        if done.returncode != 0:
            raise Stop("브랜치를 지우지 못했다(강제하지 않는다): %s" % done.stderr.strip())
        out["branch_removed"] = True
    return out
