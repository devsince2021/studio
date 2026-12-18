"""리베이스가 다시 쓴 커밋의 옛 → 새 짝 — rebase 기록 커밋 본문에 남기고(쓰기), 흐름 기록 속 옛 해시를 새 해시로 읽는다(읽기).

짝은 patch-id(git patch-id --stable)로 맞추고, 남은 것(빈 커밋·충돌을 풀어 내용이 바뀐 커밋)은 같은 제목으로 차례대로 맞춘다.
흐름 안의 병합 커밋은 첫째 부모 줄만 본다(--first-parent) — 다른 부모 쪽 커밋(받은 가지의 것)은 리베이스가 옮기지 않아 짝이 없다.
본문 꼴: 머리 줄 HEAD_LINE 아래 `<옛 40자> → <새 40자> <제목>` 줄들. 여러 번 리베이스하면 사슬이 된다(옛 → 중간 → 새).
흐름 기록 파일 속 해시는 고쳐 쓰지 않는다 — 긱이 쓴 기록은 그대로 두고 읽는 쪽이 짝 표를 따라간다.
모든 git 은 at(긱이 있는 기기)에서 돈다. git 출력은 바이트로 받는다 — diff·커밋 글에 UTF-8 이 아닌 바이트(일부러 깨진 시험
자료 등)가 있어도 멈추지 않게. patch-id 에는 diff 바이트를 그대로 넘기고(글로 바꾸면 id 가 달라질 수 있다), 제목·본문은 바꿔 읽는다.
"""
import re

HEAD_LINE = "커밋 짝(옛 → 새):"
PAIR = re.compile(r"^([0-9a-f]{40}) → ([0-9a-f]{40})\b", re.M)
SHA = re.compile(r"^[0-9a-f]{7,40}$")


def _git(at, worktree, *args, data=None):
    """바이트로 주고받는다(Done.stdout 은 bytes)."""
    return at.run(["git", "-c", "core.quotepath=off", "-C", worktree] + list(args), data=data, binary=True)


def _text(at, worktree, *args):
    """git 출력을 글로 — 깨진 바이트는 바꿔 읽는다. 실패하면 빈 글."""
    done = _git(at, worktree, *args)
    return done.stdout.decode("utf-8", "replace") if done.returncode == 0 else ""


def _lines(at, worktree, *args):
    return _text(at, worktree, *args).splitlines()


def commits(at, worktree, rng):
    """[(sha, 제목)] 오래된 것부터."""
    return [tuple(l.split("\0", 1)) for l in _lines(at, worktree, "log", "--first-parent", "--reverse", "--format=%H%x00%s", rng) if "\0" in l]


def patch_ids(at, worktree, rng):
    """{sha: patch-id} — 빈 커밋은 빠진다."""
    diff = _git(at, worktree, "log", "--first-parent", "--no-color", "--format=commit %H", "-p", rng).stdout
    if not diff.strip():
        return {}
    out = {}
    for line in _git(at, worktree, "patch-id", "--stable", data=diff).stdout.decode("ascii", "replace").splitlines():
        parts = line.split()
        if len(parts) == 2:
            out[parts[1]] = parts[0]
    return out


def pairs(at, worktree, old_rng, new_rng):
    """[(옛, 새, 제목)] — old_rng 의 커밋마다 new_rng 에서 짝을 찾는다(patch-id 먼저, 그다음 같은 제목, 차례대로)."""
    old, new = commits(at, worktree, old_rng), commits(at, worktree, new_rng)
    old_ids, new_ids = patch_ids(at, worktree, old_rng), patch_ids(at, worktree, new_rng)
    free = [n for n, _ in new]
    found = {}
    for key in (lambda sha, title, ids: ids.get(sha), lambda sha, title, ids: title):
        titles = dict(new)
        for sha, title in old:
            if sha in found:
                continue
            want = key(sha, title, old_ids)
            if want is None:
                continue
            for cand in free:
                if key(cand, titles[cand], new_ids) == want:
                    found[sha] = cand
                    free.remove(cand)
                    break
    return [(sha, found[sha], title) for sha, title in old if sha in found and found[sha] != sha]


def body(found):
    """rebase 기록 커밋 본문(짝이 없으면 None)."""
    if not found:
        return None
    return "\n".join([HEAD_LINE] + ["%s → %s %s" % (o, n, t) for o, n, t in found])


def table(at, worktree, flow, rng="HEAD"):
    """이 흐름의 rebase 기록 본문들에서 모은 {옛: 새} — 오래된 기록부터 덮는다."""
    out = {}
    raw = _text(at, worktree, "log", "--reverse", "--format=%s%x00%b%x1e", rng)
    for text in raw.split("\x1e"):
        title, _, rest = text.lstrip("\n").partition("\0")
        if not title.startswith("%s rebase: " % flow):
            continue
        for old, new in PAIR.findall(rest):
            out[old] = new
    return out


def follow(found, sha):
    """짝 표에서 sha(앞자리만이어도)를 사슬로 따라간 마지막 새 해시들(옛 → 중간 → 새), 못 찾으면 []. 앞자리가 여럿에 맞으면 다."""
    out = []
    for old in [k for k in found if k.startswith(sha)]:
        cur, seen = old, set()
        while cur in found and cur not in seen:
            seen.add(cur)
            cur = found[cur]
        out.append(cur)
    return out


def remap(found, value):
    """기록 칸 하나(해시)를 짝 표로 옮긴 값 — 짝이 없으면 그대로."""
    if not isinstance(value, str) or not SHA.match(value):
        return value
    got = follow(dict((o, n) for o, n, _ in found), value)
    return got[0] if len(got) == 1 else value
