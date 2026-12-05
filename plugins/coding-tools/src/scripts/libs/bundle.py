"""다른 기기의 작업 경로에서 가지 하나를 이 기기의 저장소로 받아 오기(git bundle, take) — 패키지를 모르는 공용 자리(coding-job 의 merge 가
쓴다). place 의 workspace fetch 와 같은 방식(묶음은 받을 쪽이 이미 가진 커밋을 빼고, 앞으로만 옮긴다)을 이 플러그인 안에 한 벌 —
coding-tools 는 다른 축을 부르지 않는다. 그 기기에 닿는 것은 실행 앞머리(libs/at.py)뿐이다.
두 기기 사이에 이름들을 옮기는 carry 도 여기 — coding-job 의 move 가 쓴다(긱 브랜치와 커밋 안 된 변경을 다른 기기로).
"""
import os
import tempfile

from libs.errors import Stop
from libs.git import git


def _ok(where, *args):
    done = git(where, *args)
    if done.returncode != 0:
        raise Stop("git %s 실패: %s" % (" ".join(args), done.stderr.strip()[:600]))
    return done.stdout.strip()


def _has(where, sha):
    return git(where, "cat-file", "-e", sha + "^{commit}").returncode == 0


def take(at, src, branch, here):
    """at 기기의 작업 경로 src 의 가지 branch 를 이 기기의 저장소 here 의 같은 이름 가지로(앞으로만). 이 기기에 그 끝 커밋이 없을
    때만 묶음을 받는다 — 묶음은 이 기기가 가진 커밋(here 의 HEAD·같은 이름 가지 끝 가운데 그 기기에도 있는 것)을 뺀다.
    갈라졌으면 바꾸지 않고 멈춘다. {"sha", "fetched", "moved"}."""
    found = git(src, "rev-parse", "--verify", "-q", "refs/heads/%s^{commit}" % branch, at=at)
    if found.returncode != 0:
        raise Stop("가지가 없다: %s (%s 기기의 %s)" % (branch, at.machine, src))
    tip = found.stdout.strip()
    fetched = False
    if not _has(here, tip):
        have = []
        for ref in ("HEAD", "refs/heads/" + branch):
            done = git(here, "rev-parse", "--verify", "-q", ref + "^{commit}")
            sha = done.stdout.strip() if done.returncode == 0 else None
            if sha and sha not in have and git(src, "cat-file", "-e", sha + "^{commit}", at=at).returncode == 0:
                have.append(sha)
        got = at.run(["git", "-C", src, "bundle", "create", "-", "refs/heads/" + branch] + ["^" + s for s in have],
                     binary=True)
        if got.returncode != 0:
            raise Stop("%s 기기의 %s 에서 가지 %s 를 묶지 못했다: %s"
                       % (at.machine, src, branch, got.stderr.decode("utf-8", "replace").strip()))
        with tempfile.TemporaryDirectory(prefix="tools-take-") as tmp:
            path = os.path.join(tmp, "take.bundle")
            with open(path, "wb") as f:
                f.write(got.stdout)
            _ok(here, "fetch", "-q", path, "refs/heads/" + branch)
        fetched = True
    old = git(here, "rev-parse", "--verify", "-q", "refs/heads/" + branch)
    old = old.stdout.strip() if old.returncode == 0 else None
    if old == tip:
        return {"sha": tip, "fetched": fetched, "moved": "same"}
    if old and git(here, "merge-base", "--is-ancestor", old, tip).returncode != 0:
        raise Stop("이 저장소의 가지 %s(%s)가 %s 기기의 끝(%s)의 뒤가 아니다(갈라졌다) — 바꾸지 않았다"
                   % (branch, old[:12], at.machine, tip[:12]))
    _ok(here, "fetch", "-q", ".", "%s:refs/heads/%s" % (tip, branch))
    return {"sha": tip, "fetched": fetched, "moved": "forward" if old else "new"}


# 받는 쪽: 표준 입력의 묶음을 임시 파일에 받아 그 저장소로 가져온다 — $1 저장소, 나머지는 refspec(<보낸 쪽 이름>:<받을 이름>).
# 임시 파일은 주인만(umask 077), 끝나면 지운다(rm -f, 파일 하나).
FETCH = r"""r=$1; shift
umask 077
t=$(mktemp "${TMPDIR:-/tmp}/tools-carry.XXXXXX") || exit 1
cat > "$t" || { rm -f "$t"; exit 1; }
git -C "$r" fetch -q "$t" "$@"; c=$?
rm -f "$t"
exit $c
"""


def carry(src_at, src_repo, dst_at, dst_repo, pairs, have=()):
    """src_at 기기의 저장소 src_repo 의 이름들을 dst_at 기기의 저장소 dst_repo 로 옮긴다(git bundle — 두 기기가 서로 닿을 필요 없이
    부르는 쪽이 둘 다에 닿는다. 같은 기기도 같은 길). pairs: [(보낸 쪽 이름, 받을 이름)] — 받을 이름은 부르는 쪽이 정한 **임시 이름**
    (refs/heads 아래가 아니다 — 가지를 어떻게 옮길지는 부르는 쪽이 판정한다). 받는 쪽에 그 끝 커밋이 이미 있으면 묶지 않고 이름만
    둔다. have: 받는 쪽에 있을 법한 이름(HEAD·리드 브랜치 등) — 보낸 쪽에도 있는 커밋은 묶음에서 뺀다.
    돌려주는 것: {보낸 쪽 이름: 끝 커밋}."""
    tips, missing = {}, []
    for src_ref, dst_ref in pairs:
        found = git(src_repo, "rev-parse", "--verify", "-q", src_ref + "^{commit}", at=src_at)
        if found.returncode != 0:
            raise Stop("옮길 것이 없다: %s (%s 기기의 %s)" % (src_ref, src_at.machine or "이", src_repo))
        tips[src_ref] = found.stdout.strip()
        if git(dst_repo, "cat-file", "-e", tips[src_ref] + "^{commit}", at=dst_at).returncode == 0:
            _ok_at(dst_at, dst_repo, "update-ref", dst_ref, tips[src_ref])
        else:
            missing.append((src_ref, dst_ref))
    if missing:
        skip = []
        for ref in have:
            done = git(dst_repo, "rev-parse", "--verify", "-q", ref + "^{commit}", at=dst_at)
            sha = done.stdout.strip() if done.returncode == 0 else None
            if sha and sha not in skip and git(src_repo, "cat-file", "-e", sha + "^{commit}", at=src_at).returncode == 0:
                skip.append(sha)
        got = src_at.run(["git", "-C", src_repo, "bundle", "create", "-"] + [s for s, _ in missing]
                         + ["^" + s for s in skip], binary=True)
        if got.returncode != 0:
            raise Stop("%s 기기의 %s 에서 묶지 못했다: %s" % (src_at.machine or "이", src_repo,
                                                       got.stderr.decode("utf-8", "replace").strip()[:600]))
        done = dst_at.run(["sh", "-c", FETCH, "sh", dst_repo] + ["+%s:%s" % pair for pair in missing], data=got.stdout,
                          binary=True)
        if done.returncode != 0:
            raise Stop("%s 기기의 %s 로 가져오지 못했다: %s" % (dst_at.machine or "이", dst_repo,
                                                        done.stderr.decode("utf-8", "replace").strip()[:600]))
    return tips


def _ok_at(at, where, *args):
    done = git(where, *args, at=at)
    if done.returncode != 0:
        raise Stop("git %s 실패(%s 기기): %s" % (" ".join(args[:2]), at.machine or "이", done.stderr.strip()[:600]))
    return done.stdout.strip()
