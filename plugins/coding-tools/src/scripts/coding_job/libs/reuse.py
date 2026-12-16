"""리베이스 뒤 앞 통과 재사용 — 바탕만 바뀌어 코드 트리가 달라졌을 때 앞서 통과한 검증을 다시 돌지 않고 그 기록을 다시 쓸지 가린다.

판정(decide)은 git 만 본다(검증 기록·설정 파일은 모른다 — 제외 글롭은 부르는 쪽이 설정 verify.reuse_never 에서 넘긴다).
들 조건(모두):
  - 앞 pass 가 검증 없이 넘긴 것이 아니고, 그 앞 check 본문의 '커밋: <sha>'(검증한 커밋 O)를 읽을 수 있고, O 의 코드 트리가 pass 가 본
    코드 트리와 같다.
  - O 쪽 바탕 Bo(O 이력의 제 req 의 부모)에서 지금 바탕 Bn(지금 제 req 의 부모)까지 바뀐 코드 파일(N)이, 흐름이 바꾼 코드 파일
    (Bo..O 와 Bn..HEAD)과 하나도 겹치지 않는다.
  - O 에서 지금 머리까지 바뀐 코드 파일이 모두 N 안이다 — 곧 지금 코드 트리 = 검증한 트리 + 겹치지 않는 바탕 변경(흐름 쪽 내용은 같다).
  - 바탕 변경(기록 폴더까지 모든 경로)과 흐름 변경 어디에도 제외 글롭에 걸리는 경로가 없다(공용 빌드 설정·잠금 파일·공용 libs·계약·
    검사 스크립트처럼 겹치지 않아도 영향을 주는 것).
하나라도 못 미치면(커밋을 못 읽음 포함) 재사용하지 않는다 — 지금처럼 다시 돈다. 코드 경로는 코드 트리와 같은 정의(기록 폴더·
verify.exclude 를 뺀 것, libs/codetree.left_out).
"""
import re

from libs import codetree, flowlog
from libs.errors import Stop
from libs.git import git
from libs.reusenever import matches  # 글롭 맞춤 한 벌(공용 — guard 의 리드 가지 커밋 판정도 쓴다)

COMMIT_LINE = re.compile(r"^커밋: ([0-9a-f]{40,64})$", re.M)
REUSE_LINE = "재사용"  # 재사용으로 남긴 check·pass 본문의 머리 — '재사용: 앞 통과 <sha>, 바탕 변경 <n>파일 겹침 없음'
SHOWN = 5  # 까닭에 보이는 경로 수


def _code(rules, paths):
    """코드 경로만(기록 폴더·verify.exclude 아래를 뺀다 — 코드 트리와 같은 정의)."""
    out = set()
    for path in paths:
        if not any(path == left or path.startswith(left.rstrip("/") + "/") for left in codetree.left_out(rules)):
            out.add(path)
    return out


def _changed(worktree, a, b, at):
    done = git(worktree, "diff", "--name-only", "--no-renames", "-z", a, b, at=at)
    if done.returncode != 0:
        return None
    return set(p for p in done.stdout.split("\0") if p)


def _body(worktree, sha, at):
    done = git(worktree, "log", "-1", "--format=%B", sha, at=at)
    return done.stdout if done.returncode == 0 else None


def _shown(paths):
    paths = sorted(paths)
    more = " 외 %d개" % (len(paths) - SHOWN) if len(paths) > SHOWN else ""
    return ", ".join(paths[:SHOWN]) + more


def decide(worktree, rules, flow, folder, passed, checked, head, new_base, never, unverified, at=None):
    """(근거 dict 또는 None, 못 든 까닭 또는 None). passed·checked: 앞 pass 와 그 앞 check 커밋(지금 가지의 것), head: 지금 머리,
    new_base: 지금 제 req 의 부모, never: 제외 글롭, unverified: 검증 없이 넘긴 pass 의 표시 글."""
    text = _body(worktree, passed, at)
    if text is None:
        return None, "앞 pass 커밋을 읽지 못했다"
    if re.search(r"^%s: " % re.escape(unverified), text, re.M):
        return None, "앞 pass 는 검증 없이 넘긴 것이다"
    old_tree = codetree.BODY.search(text)
    if not old_tree:
        return None, "앞 pass 본문에 코드 트리가 없다"
    old_tree = old_tree.group(1)
    found = COMMIT_LINE.search(_body(worktree, checked, at) or "")
    if not found:
        return None, "앞 check 본문에 검증한 커밋이 없다"
    verified = found.group(1)
    if git(worktree, "cat-file", "-e", verified + "^{commit}", at=at).returncode != 0:
        return None, "검증한 커밋 %s 을 이 저장소에서 읽지 못했다" % verified[:12]
    try:
        if codetree.tree(worktree, verified, rules, at) != old_tree:
            return None, "검증한 커밋의 코드 트리가 앞 pass 가 본 것과 다르다"
    except Stop as error:  # 재지 못하면 재사용하지 않는다(다시 돈다)
        return None, "검증한 커밋의 코드 트리를 재지 못했다: %s" % error
    log, _ = flowlog.commits(worktree, flow, folder, rev=verified, at=at)
    if not log:
        return None, "검증한 커밋의 이력에서 제 req 를 찾지 못했다"
    done = git(worktree, "rev-parse", "--verify", log[0]["sha"] + "^", at=at)
    if done.returncode != 0:
        return None, "검증한 커밋 쪽 바탕을 읽지 못했다"
    old_base = done.stdout.strip()
    base_all = _changed(worktree, old_base, new_base, at)
    flow_old = _changed(worktree, old_base, verified, at)
    flow_new = _changed(worktree, new_base, head, at)
    since = _changed(worktree, verified, head, at)
    if None in (base_all, flow_old, flow_new, since):
        return None, "바뀐 파일을 견주지 못했다(git diff 실패)"
    base_code = _code(rules, base_all)
    flow_code = _code(rules, flow_old) | _code(rules, flow_new)
    overlap = base_code & flow_code
    if overlap:
        return None, "바탕 변경과 흐름 변경이 겹친다: %s" % _shown(overlap)
    outside = _code(rules, since) - base_code
    if outside:
        return None, "검증한 뒤 흐름 쪽 코드가 바뀌었다: %s" % _shown(outside)
    hit = sorted("%s(%s)" % (p, matches(p, never)) for p in base_all | flow_code if matches(p, never))
    if hit:
        return None, "재사용 제외 경로(verify.reuse_never)에 걸린다: %s" % _shown(hit)
    return {"pass": passed, "tree": old_tree, "commit": verified, "base_old": old_base, "base_new": new_base,
            "files": len(base_code)}, None


def line(found):
    """check·pass 본문·알림에 남길 근거 한 줄."""
    return "%s: 앞 통과 %s, 바탕 변경 %d파일 겹침 없음" % (REUSE_LINE, found["pass"][:12], found["files"])


def body(found, tree, head):
    """재사용 check·pass 본문 — 코드 트리·커밋(다음 재사용의 근원)과 근거."""
    return ("코드 트리: %s\n커밋: %s\n%s\n앞 코드 트리: %s\n검증한 커밋: %s\n바탕: %s → %s"
            % (tree, head, line(found), found["tree"], found["commit"], found["base_old"], found["base_new"]))
