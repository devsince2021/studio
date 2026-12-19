"""리베이스·기록 커밋·합치기. 받은 작업 경로와 브랜치만 다룬다(흐름·긱을 모른다).

강제 지우기·강제 되돌리기와 푸시는 없다(소스 검사 시험이 지킨다). 리베이스가 부딪히면 rebase --abort 로 되돌리고 멈춘다
(부딪힌 파일과 두 머리를 알린다). 옮길 커밋 가운데 병합 커밋은 병합 그대로 둔다(--rebase-merges — 펴서 다른 부모 쪽 커밋을
새 해시로 다시 놓지 않는다, 다른 부모 쪽이 옮길 바탕의 자손이 아니면 그 커밋들은 해시가 그대로다) — upstream 을 받으면 그 뒤 커밋만 옮긴다(--onto), keep_conflict 면 되돌리지 않고 진행 중인 채로 두고 부딪힌 파일을 돌려준다(긱이 푼다). 리베이스로 바탕이 바뀌면 사라진 추적 폴더에 무시된 파일만 남은 것을 leftovers 로 알린다(지우지 않는다).
"""
import os
import time

from libs.errors import Stop
from libs.git import git


def ok(where, *args):
    done = git(where, *args)
    if done.returncode != 0:
        raise Stop("git %s 실패: %s" % (" ".join(args), (done.stderr.strip() or done.stdout.strip())[:800]))
    return done.stdout.strip()


def folder(path, label):
    if not path or not os.path.isabs(path) or not os.path.isdir(path):
        raise Stop("%s 는 있는 폴더의 절대 경로다: %s" % (label, path))
    return path


def rebasing(worktree):
    git_dir = ok(worktree, "rev-parse", "--git-dir")
    git_dir = git_dir if os.path.isabs(git_dir) else os.path.join(worktree, git_dir)
    return any(os.path.exists(os.path.join(git_dir, d)) for d in ("rebase-merge", "rebase-apply"))


def tracked_changes(worktree):
    return [line for line in ok(worktree, "status", "--porcelain", "--untracked-files=no").splitlines() if line.strip()]


def _dirs(worktree, rev):
    return set(ok(worktree, "ls-tree", "-r", "-d", "--name-only", rev).splitlines())


def leftovers(worktree, before, after):
    """before → after 로 바탕이 바뀌며 사라진 추적 폴더 가운데, 지금 폴더가 남아 있고 그 안이 전부 무시된 파일인 것(맨 위 폴더만)."""
    found = []
    for rel in sorted(_dirs(worktree, before) - _dirs(worktree, after)):
        if any(rel.startswith(top + "/") for top in found):
            continue
        if not os.path.isdir(os.path.join(worktree, rel)):
            continue
        if ok(worktree, "ls-files", "--", rel) or ok(worktree, "ls-files", "-o", "--exclude-standard", "--", rel):
            continue
        if ok(worktree, "ls-files", "-o", "-i", "--exclude-standard", "--directory", "--", rel):
            found.append(rel)
    return found


def rebase(worktree, onto, keep_conflict=False, upstream=None, exact=False):
    """upstream 을 주면 그 뒤의 커밋(upstream..HEAD)만 옮긴다(git rebase --onto <onto> <upstream>) — onto 브랜치가 다시
    쓰여도 그 옛 커밋들이 따라오지 않는다. upstream 은 HEAD 의 조상이어야 하고, 결과의 base 가 된다. 없으면 git rebase <onto>
    (base 는 merge-base). 이미 onto 위에 있으면(merge-base 가 onto) 둘 다 하지 않는다. exact 면 upstream 이 onto 일 때만
    하지 않는다 — onto 가 HEAD 의 조상이어도 upstream 과 onto 사이 커밋을 뺀다(묶음에서 쌓은 흐름을 앞 자리로 다시 쌓을 때)."""
    folder(worktree, "--worktree")
    if rebasing(worktree):
        raise Stop("이 작업 경로에서 리베이스가 진행 중이다 — 사람이 풀고 다시 부른다: %s" % worktree)
    if tracked_changes(worktree):
        raise Stop("작업 경로에 커밋 안 된 변경이 있어 리베이스하지 않는다: %s" % worktree)
    before = ok(worktree, "rev-parse", "HEAD")
    target = ok(worktree, "rev-parse", "--verify", onto + "^{commit}")
    base = ok(worktree, "merge-base", "HEAD", target)
    if upstream is not None:
        cut = ok(worktree, "rev-parse", "--verify", upstream + "^{commit}")
        if git(worktree, "merge-base", "--is-ancestor", cut, "HEAD").returncode != 0:
            raise Stop("--upstream(%s)이 작업 경로 HEAD 의 조상이 아니다 — 리베이스하지 않는다: %s" % (upstream, worktree))
    if (cut == target) if exact and upstream is not None else base == target:
        return {"rebased": False, "conflict": False, "before": before, "after": before, "base": base, "onto": target,
                "leftovers": []}
    if upstream is not None:
        base = cut
        done = git(worktree, "rebase", "--rebase-merges", "--onto", target, cut)
    else:
        done = git(worktree, "rebase", "--rebase-merges", onto)
    if done.returncode != 0:
        clashed = git(worktree, "diff", "--name-only", "--diff-filter=U").stdout.split()
        if keep_conflict and rebasing(worktree):
            return {"rebased": False, "conflict": True, "files": clashed, "before": before, "base": base,
                    "onto": target, "leftovers": []}
        aborted = git(worktree, "rebase", "--abort")
        raise Stop("리베이스가 부딪혀 rebase --abort 로 되돌렸다(%s) — 부딪힌 파일: %s, 긱 브랜치 머리 %s, 리드 브랜치(%s) 머리 %s: %s"
                   % ("되돌림 됨" if aborted.returncode == 0 else "되돌림 실패 — 사람이 본다",
                      ", ".join(clashed) or "(git 이 알리지 않음)", before, onto, target,
                      (done.stdout.strip() + " " + done.stderr.strip()).strip()[:800]))
    after = ok(worktree, "rev-parse", "HEAD")
    return {"rebased": True, "conflict": False, "before": before, "after": after, "base": base, "onto": target,
            "leftovers": leftovers(worktree, before, after)}


LOCK_TRIES = 20  # index.lock 으로 커밋이 실패할 때 다시 시도하는 수 — 환경과 무관한 안전 한계(합쳐 약 5초)
LOCK_STEP = 0.25  # 그 간격(초)


def record(worktree, title, body):
    """빈 기록 커밋. 스테이징된 다른 변경은 싣지 않는다(--only, 경로 없음). 같은 작업 경로에서 다른 git(흐름 밖에서 도는
    검증의 git status 등)이 index 를 잠가 index.lock 으로 실패하면 짧게 다시 시도한다 — 다른 실패는 다시 시도하지 않는다."""
    folder(worktree, "--worktree")
    if not title.strip() or "\n" in title:
        raise Stop("제목은 비지 않은 한 줄이다")
    argv = ["commit", "-q", "--allow-empty", "--only", "-m", title]
    if body:
        argv += ["-m", body]
    tries = 0
    while True:
        done = git(worktree, *argv)
        if done.returncode == 0:
            break
        said = (done.stderr.strip() or done.stdout.strip())[:800]
        if "index.lock" not in said or tries >= LOCK_TRIES:
            raise Stop("git %s 실패%s: %s" % (" ".join(argv), "(index.lock 으로 %d번 다시 시도)" % tries if tries else "", said))
        tries += 1
        time.sleep(LOCK_STEP)
    return {"commit": ok(worktree, "rev-parse", "HEAD"), "title": title}


def merged(lead_worktree, branch):
    folder(lead_worktree, "--lead-worktree")
    tip = git(lead_worktree, "rev-parse", "--verify", "refs/heads/" + branch)
    if tip.returncode != 0:
        return {"branch": branch, "exists": False, "merged": None}
    done = git(lead_worktree, "merge-base", "--is-ancestor", tip.stdout.strip(), "HEAD")
    return {"branch": branch, "exists": True, "merged": done.returncode == 0, "tip": tip.stdout.strip()}


def ff(lead_worktree, branch):
    folder(lead_worktree, "--lead-worktree")
    if rebasing(lead_worktree):
        raise Stop("리드 작업 경로에서 리베이스가 진행 중이다: %s" % lead_worktree)
    changed = tracked_changes(lead_worktree)
    if changed:
        raise Stop("리드 작업 경로에 커밋 안 된 변경이 있어 합치지 않는다:\n%s" % "\n".join(changed))
    before = ok(lead_worktree, "rev-parse", "HEAD")
    done = git(lead_worktree, "merge", "--ff-only", "-q", branch)
    if done.returncode != 0:
        raise Stop("fast-forward 로 합치지 못했다(리드 브랜치가 앞서 갔으면 다시 리베이스): %s"
                   % (done.stderr.strip() or done.stdout.strip())[:800])
    return {"before": before, "after": ok(lead_worktree, "rev-parse", "HEAD"), "branch": branch}
