"""코드 트리 — 흐름 기록(규칙 folder 의 앞부분 .agents/coding-jobs/ 아래)과 흐름 설정 verify.exclude 의 경로(규칙의 exclude 칸 —
열 때 record 에 박힌 것, libs/records.py)를 뺀 git 트리 id 와, check·pass 커밋 본문의 '코드 트리: <id>'.
패키지를 모르는 공용 자리 한 벌 — coding-job(check·pass·merge 의 pass 유효 판정)과 guard(turns 의 차례 판정: pass 가 본 코드 트리와 지금
긱 머리의 코드 트리가 다르면 merge 가 아니라 check 차례)가 같이 쓴다. at(libs/at.py)을 주면 그 기기에서 잰다."""
import re

from libs.at import LOCAL
from libs.errors import Stop
from libs.git import git

# 따로 둔 인덱스(임시 파일)로 읽고 빼고 써서 트리 id 하나. $1 작업 경로, $2 커밋, 그 뒤 뺄 경로들.
# 뺄 경로는 파일 이름 그대로만(GIT_LITERAL_PATHSPECS=1) — 글롭·':(…)' 꼴이 pathspec 으로 먹어 트리를 비우지 않게(꼴 검사
# libs/records.py problem 과 이중 방어 — 검사 전에 박힌 옛 record 도). 스크립트 안에서 걸어 다른 기기에서 돌 때도 같다.
# git rm 은 -f 로 — 지움 전 안전 검사(인덱스 항목을 작업 경로의 HEAD·작업 파일과 견줌)는 임시 인덱스에 뜻이 없고, 잰 커밋이
# 그 작업 경로의 HEAD 가 아니며 뺄 경로의 작업 파일도 다르면 'staged content different from both' 로 거절해 재지 못했다.
SCRIPT = r"""t=$(mktemp "${TMPDIR:-/tmp}/tools-index.XXXXXX") || exit 1; rm -f "$t"
export GIT_INDEX_FILE="$t" GIT_LITERAL_PATHSPECS=1
w=$1; r=$2; shift 2
git -C "$w" read-tree "$r" && git -C "$w" rm -r -q -f --cached --ignore-unmatch -- "$@" && git -C "$w" write-tree; c=$?
rm -f "$t"; exit $c
"""
BODY = re.compile(r"^코드 트리: ([0-9a-f]{40,64})$", re.M)


def records(rules):
    """뺄 기록 폴더(규칙 folder 의 자리 표시 앞부분)."""
    return rules["folder"].split("{")[0].rstrip("/")


def left_out(rules):
    """코드 트리에서 뺄 경로들 — 기록 폴더와 규칙의 exclude 칸(없으면 기록 폴더만 — 옛 정의)."""
    out = [records(rules)]
    for one in rules.get("exclude") or []:
        if one not in out:
            out.append(one)
    return out


def tree(worktree, rev, rules, at=None):
    """뺄 경로들을 뺀 코드 트리의 git 트리 id(그 기기의 작업 경로에서). 재지 못하면 멈춘다."""
    done = (at or LOCAL).run(["sh", "-c", SCRIPT, "sh", worktree, rev] + left_out(rules))
    if done.returncode != 0:
        raise Stop("코드 트리를 재지 못했다: %s" % done.stderr.strip())
    return done.stdout.strip()


def body(worktree, sha, at=None):
    """check·pass 커밋 본문의 '코드 트리: <id>', 없으면 None. 커밋을 읽지 못하면 멈춘다."""
    done = git(worktree, "log", "-1", "--format=%B", sha, at=at)
    if done.returncode != 0:
        raise Stop("git log 실패: %s" % (done.stderr.strip() or done.stdout.strip())[:600])
    m = BODY.search(done.stdout)
    return m.group(1) if m else None


def moved(worktree, sha, rules, at=None):
    """그 커밋(pass)이 본 코드 트리와 지금 머리(HEAD)의 코드 트리가 다른가. 본문에 코드 트리가 없으면 None."""
    seen = body(worktree, sha, at)
    if seen is None:
        return None
    return seen != tree(worktree, "HEAD", rules, at)
