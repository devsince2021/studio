"""작업 경로(워크트리) 열기·닫기·보기.

git 실행은 지금 기기든 다른 기기든 전부 machines run 을 거친다.
강제로 지우는 길은 두지 않는다. 브랜치를 지우는 것은 close 뿐이고, 바탕에 다 합쳐진 것만 지운다.

본 저장소 자리에 파일 하나 두기(put_file)·그것 치우기(drop_file)는 파일 내용을 모른다 — 받은 파일을 그대로 옮긴다.
가지 가져오기(fetch)는 그 기기의 작업 경로에서 이 기기의 본 저장소로 당기고, 가지 보내기(send)는 이 기기의 본 저장소에서
그 기기의 본 저장소로 민다(같은 묶음 방식, 앞으로만). 본 저장소 자리 보기·마련하기(root)는 빈 저장소를 만들고 원격 주소를 적어만 둔다.
"""
import hashlib
import os
import tempfile
import unicodedata

from workspace.libs import packages
from libs.errors import Stop

BASE_KEY = "workspaceBase"  # branch.<브랜치>.workspaceBase 에 바탕 브랜치를 적는다
# show 의 셸 한 줄 — $1 작업 경로, $2 본 저장소 자리, $3 바탕 열쇠. 없으면 SHOW_ABSENT 로 끝나고, 있으면 브랜치 한 줄(없으면 빈 줄)과
# 적어 둔 바탕 한 줄(없으면 빈 줄).
SHOW_ABSENT = 3
SHOW_LINE = ('test -e "$1" || exit 3; b=$(git -C "$1" symbolic-ref --quiet --short HEAD) || b=""; printf "%s\\n" "$b"; '
             '[ -n "$b" ] || exit 0; git -C "$2" config --get "branch.$b.$3" || :')
HUB_REMOTE = "origin"  # 가운데 기기가 아닌 기기의 저장소에서 가운데 기기를 가리키는 원격


class Root(object):
    """그 기기의 본 저장소 자리(<기기 path>/<repo>)와 그 기기에서 명령 돌리기."""

    def __init__(self, machine):
        self.machine = machine or packages.whoami()
        conf = packages.machine(self.machine)
        self.exec = conf.get("exec")  # machines show 가 낸 실행 앞머리(그대로 옮긴다)
        self.path = conf.get("path")
        if not self.path:
            raise Stop("이 기기에는 작업 경로를 둘 수 없다: %s" % self.machine)
        self.project = packages.project()
        self.repo = self.project["repo"]
        self.root = os.path.join(self.path, self.repo)

    def run(self, argv):
        return packages.run(self.machine, argv)

    def git(self, *args):
        """git -C <루트> … 를 돌려 표준 출력을 돌려준다. 실패하면 멈춘다."""
        return self.ok(["git", "-C", self.root] + list(args))

    def ok(self, argv):
        code, out, err = self.run(argv)
        if code != 0:
            raise Stop("%s 실패(종료 코드 %d): %s" % (" ".join(argv), code, err.strip()))
        return out

    def yes_no(self, argv):
        """종료 코드 0 이면 참, 1 이면 거짓. 그 밖은 멈춘다."""
        code, _, err = self.run(argv)
        if code in (0, 1):
            return code == 0
        raise Stop("%s 실패(종료 코드 %d): %s" % (" ".join(argv), code, err.strip()))

    def has_commit(self, sha):
        return self.run(["git", "-C", self.root, "cat-file", "-e", sha + "^{commit}"])[0] == 0

    def tip(self, branch):
        """그 가지의 끝 커밋, 가지가 없으면 None."""
        code, out, _ = self.run(["git", "-C", self.root, "rev-parse", "--verify", "--quiet",
                                 "refs/heads/%s^{commit}" % branch])
        return out.strip() if code == 0 and out.strip() else None

    def checked_out_at(self, branch):
        """그 브랜치가 열린 워크트리 자리(본 저장소 자리 포함), 없으면 None."""
        path = None
        for line in self.git("worktree", "list", "--porcelain").splitlines():
            if line.startswith("worktree "):
                path = line[len("worktree "):]
            elif line == "branch refs/heads/" + branch:
                return path
        return None


class Place(Root):
    def __init__(self, name, machine):
        if not name or "/" in name:
            raise Stop("이름에 / 를 넣을 수 없다: %r" % name)
        Root.__init__(self, machine)
        self.folder = os.path.join(self.path, "%s-%s" % (self.repo, name))

    def folder_exists(self):
        return self.yes_no(["test", "-e", self.folder])

    def branch_exists(self, branch):
        return self.yes_no(["git", "-C", self.root, "rev-parse", "--verify", "--quiet", "refs/heads/" + branch])


def _take_over(place, branch, base, start):
    """이미 있는 브랜치를 넘겨받을 수 있으면 바탕 끝(start)으로 앞으로 옮기고 {"from", "to"}, 아니면 Stop.
    넘겨받는 것: 어느 워크트리에도 열려 있지 않고, 끝이 바탕 끝의 조상인(바탕에 다 합쳐진) 브랜치. 지우지 않는다."""
    if branch == base:
        raise Stop("브랜치가 이미 있다: %s — 바탕 브랜치 자신이라 열지 않는다" % branch)
    where = place.checked_out_at(branch)
    if where:
        raise Stop("브랜치가 이미 있다: %s — 다른 작업 경로에 열려 있다(%s)" % (branch, where))
    old = place.git("rev-parse", "--verify", "refs/heads/%s^{commit}" % branch).strip()
    to = place.git("rev-parse", "--verify", "%s^{commit}" % start).strip()
    left = place.git("log", "--oneline", "%s..%s" % (to, old)).strip()
    if left:
        count = len(left.splitlines())
        raise Stop("브랜치가 이미 있다: %s — %s 에 없는 커밋 %d개가 있다:\n%s\n"
                   "그 브랜치로 그대로 여는 길은 없다 — 사용자가 정리한다(바탕에 합치거나 다른 브랜치 이름으로 연다)"
                   % (branch, base, count, left))
    # 확인한 커밋(old)일 때만 옮긴다 — 그 사이 브랜치가 움직였으면 git 이 거절한다.
    place.git("update-ref", "refs/heads/" + branch, to, old)
    return {"from": old, "to": to}


def open_(name, branch, base=None, machine=None, as_is=False):
    """as_is: 그 기기에 이미 있는 가지를 그대로(옮기지 않고, 바탕에 합쳐졌는지 보지 않고) 연다 — 다른 기기에서 보내 온 가지를 이어
    쓸 때. 가지가 없거나 다른 작업 경로에 열려 있으면 멈춘다. 바탕은 적기만 한다(받아 오지 않는다)."""
    place = Place(name, machine)
    base = base or place.project["base"]
    if place.folder_exists():
        raise Stop("폴더가 이미 있다: %s" % place.folder)
    exists = place.branch_exists(branch)
    if as_is:
        if not exists:
            raise Stop("가지가 없다: %s (%s 기기의 %s) — 그대로 열 가지가 있어야 한다" % (branch, place.machine, place.root))
        where = place.checked_out_at(branch)
        if where:
            raise Stop("가지 %s 가 다른 작업 경로에 열려 있다(%s)" % (branch, where))
        place.git("worktree", "add", place.folder, branch)
        place.git("config", "branch.%s.%s" % (branch, BASE_KEY), base)
        return {"machine": place.machine, "folder": place.folder, "branch": branch, "base": base, "adopted": None}
    if exists and (branch == base or place.checked_out_at(branch)):
        _take_over(place, branch, base, base)  # 받아 오기 전에 멈춘다(까닭을 알린다)

    start = base
    if place.machine != place.project["hub"]:
        code, _, err = place.run(["git", "-C", place.root, "fetch", HUB_REMOTE, base])
        if code != 0:
            raise Stop("가운데 기기에서 %s 를 받아 오지 못했다(갈라 내지 않음): %s" % (base, err.strip()))
        start = "FETCH_HEAD"

    adopted = None
    if exists:
        adopted = _take_over(place, branch, base, start)
        code, _, err = place.run(["git", "-C", place.root, "worktree", "add", place.folder, branch])
        if code != 0:
            # 옮긴 브랜치는 원래 커밋으로 되돌린다(지우지 않는다)
            place.run(["git", "-C", place.root, "update-ref", "refs/heads/" + branch, adopted["from"], adopted["to"]])
            raise Stop("git worktree add %s %s 실패(종료 코드 %d, 브랜치는 %s 로 되돌림): %s"
                       % (place.folder, branch, code, adopted["from"], err.strip()))
    else:
        place.git("worktree", "add", "-b", branch, place.folder, start)
    place.git("config", "branch.%s.%s" % (branch, BASE_KEY), base)
    return {"machine": place.machine, "folder": place.folder, "branch": branch, "base": base, "adopted": adopted}


def show(name, machine=None):
    """root 는 그 기기의 본 저장소 자리(<기기 path>/<repo>), local 은 부른 기기와 같은 기기인가."""
    place = Place(name, machine)
    # 있는지·열린 브랜치·적어 둔 바탕을 그 기기에서 한 번에 본다(셋을 따로 돌리면 기기에 세 번 닿는다)
    code, out, err = place.run(["sh", "-c", SHOW_LINE, "sh", place.folder, place.root, BASE_KEY])
    if code not in (0, SHOW_ABSENT):
        raise Stop("%s 를 보지 못했다(종료 코드 %d): %s" % (place.folder, code, err.strip()))
    exists = code == 0
    lines = [line.strip() for line in out.splitlines()] + ["", ""]
    branch = (lines[0] or None) if exists else None
    base = (lines[1] or None) if branch else None
    local = not machine or place.machine == packages.whoami()  # 기기를 안 주면 지금 기기
    return {"machine": place.machine, "folder": place.folder, "exists": exists, "branch": branch, "base": base,
            "exec": place.exec, "root": place.root, "local": local}


def list_(machine=None):
    """그 기기의 본 저장소에 걸린 워크트리 가운데 이 패키지가 여는 자리(<path>/<repo>-<이름>)인 것의 이름(정렬).
    본 저장소 자리 자신·다른 자리의 워크트리·워크트리가 아닌 같은 꼴 폴더는 넣지 않는다. 아무것도 만들거나 지우지 않는다."""
    root = Root(machine)
    head = root.repo + "-"
    names = set()
    for line in root.git("worktree", "list", "--porcelain").splitlines():
        if not line.startswith("worktree "):
            continue
        path = line[len("worktree "):].rstrip("/")
        parent, base = os.path.dirname(path), os.path.basename(path)
        if not base.startswith(head) or len(base) == len(head):
            continue
        if parent != root.path.rstrip("/") and os.path.realpath(parent) != os.path.realpath(root.path):
            continue
        names.add(base[len(head):])
    return {"machine": root.machine, "root": root.root, "names": sorted(names)}


def _judge(place):
    """닫아도 되는지 가린다(아무것도 지우지 않는다). 된다면 (브랜치, 바탕, 고정한 커밋), 안 되면 Stop."""
    if not place.folder_exists():
        raise Stop("작업 경로가 없다: %s" % place.folder)
    code, out, err = place.run(["git", "-C", place.folder, "symbolic-ref", "--quiet", "--short", "HEAD"])
    if code != 0:
        raise Stop("작업 경로에 열린 브랜치가 없다: %s" % place.folder)
    branch = out.strip()

    if place.ok(["git", "-C", place.folder, "status", "--porcelain"]).strip():
        raise Stop("커밋 안 된 변경이 있다: %s" % place.folder)

    code, out, _ = place.run(["git", "-C", place.root, "config", "--get", "branch.%s.%s" % (branch, BASE_KEY)])
    base = out.strip()
    if code != 0 or not base:
        raise Stop("적어 둔 바탕 브랜치가 없다(branch.%s.%s): 추측하지 않고 멈춘다" % (branch, BASE_KEY))

    if base == branch:
        raise Stop("바탕 브랜치가 그 브랜치 자신이다(%s): 합쳐졌는지 가릴 수 없어 멈춘다" % branch)
    if not place.branch_exists(base):
        raise Stop("바탕 브랜치가 이 저장소에 없다(%s): 합쳐졌는지 가릴 수 없어 멈춘다" % base)

    # 합쳐지지 않은 브랜치는 지우지 않는다. 먼저 브랜치가 가리키는 커밋을 고정해 읽고,
    # 바로 그 커밋이 바탕에 다 들어 있는지를 본 뒤, 브랜치가 여전히 그 커밋일 때만 지운다.
    # 그래서 확인과 삭제 사이에 더해진 커밋은 지워지지 않는다(git 이 거절한다).
    sha = place.git("rev-parse", "--verify", "refs/heads/%s^{commit}" % branch).strip()
    left = place.git("log", "--oneline", "refs/heads/%s..%s" % (base, sha)).strip()
    if left:
        raise Stop("%s 에 합쳐지지 않은 커밋이 있다:\n%s" % (base, left))
    return branch, base, sha


def check(name, machine=None):
    """close 와 같은 판정을 지우지 않고 돌려준다. 닫을 수 없으면 closable false 와 까닭."""
    place = Place(name, machine)
    try:
        branch, base, _ = _judge(place)
    except Stop as stop:
        return {"machine": place.machine, "folder": place.folder, "closable": False, "reason": str(stop),
                "branch": None, "base": None}
    return {"machine": place.machine, "folder": place.folder, "closable": True, "reason": None,
            "branch": branch, "base": base}


def close(name, machine=None, back_to=None, keep_branch=False, changes=None):
    """back_to: 브랜치를 지우지 않고 그 커밋으로 되돌린다(open 이 넘겨받아 앞으로 옮긴 브랜치를 치울 때 — 지금 끝의 조상만).
    적어 둔 바탕(branch.<브랜치>.workspaceBase)은 그대로 둔다.
    keep_branch: 가지는 그대로 두고(바탕에 합쳐졌는지 보지 않는다) 작업 경로만 치운다. 커밋 안 된 변경이 있으면 changes(지문 —
    copy_changes 가 낸 tree)가 지금 상태의 지문과 같을 때만 그 변경을 버리고 치운다(다른 자리에 같은 것을 옮겨 둔 것)."""
    if keep_branch:
        return _close_keeping(Place(name, machine), changes)
    place = Place(name, machine)
    branch, base, sha = _judge(place)
    if back_to:
        back = place.git("rev-parse", "--verify", "%s^{commit}" % back_to).strip()
        if not place.yes_no(["git", "-C", place.root, "merge-base", "--is-ancestor", back, sha]):
            raise Stop("되돌릴 커밋 %s 가 %s 끝(%s)의 뒤가 아니다 — 아무것도 바꾸지 않았다" % (back, branch, sha))
    place.git("worktree", "remove", place.folder)
    if back_to:
        place.git("update-ref", "refs/heads/" + branch, back, sha)
        return {"machine": place.machine, "folder": place.folder, "branch": branch, "base": base, "back_to": back}
    # git branch -d 는 바탕이 아니라 지금 HEAD(또는 upstream)에 합쳐졌는지를 보므로 쓰지 못한다.
    place.git("update-ref", "-d", "refs/heads/" + branch, sha)
    place.git("config", "--remove-section", "branch." + branch)
    return {"machine": place.machine, "folder": place.folder, "branch": branch, "base": base}


# 본 저장소 자리 아래 상대 경로에 파일 하나를 둔다 — $1 본 저장소 자리, $2 상대 경로, $3 보낸 내용의 sha256, $4 replace 면 덮어쓰기,
# $5 덮을 때 옛 것을 남길 백업 이름(같은 폴더), 표준 입력이 내용. 이미 있고 요약값이 같으면 손대지 않고(same), 다르면 덮어쓰기가
# 아닐 때 손대지 않는다(present). 덮어쓰기면 옛 것을 백업 하나(최신 1개, 0600)로 남기고 주인만 읽고 쓰는 임시 파일을 mv 로 갈아
# 끼운 뒤 요약값을 다시 본다(replaced). 없으면 임시 파일에 받아 ln 으로 걸어 둔다(그 사이 생겼으면 덮지 않는다 — put).
# 받은 임시 파일의 요약값이 보낸 것과 다르면 두지 않는다. 새로 만든 폴더는 주인만(umask 077 → 0700).
# 출력: 첫 줄 put|present|same|replaced, put 이면 둘째 줄에 새로 만든 맨 위 폴더(없으면 빈 줄), replaced 면 백업 자리.
PUT = r"""f="$1/$2"; want=$3
[ -d "$1" ] || { echo "본 저장소 자리가 없다: $1" >&2; exit 3; }
sum() { if command -v sha256sum >/dev/null 2>&1; then sha256sum < "$1"; else shasum -a 256 < "$1"; fi | cut -d' ' -f1; }
plain() { [ -f "$1" ] && [ ! -L "$1" ]; }
if [ -e "$f" ] || [ -L "$f" ]; then
  if plain "$f" && [ "$(sum "$f")" = "$want" ]; then cat > /dev/null; echo same; exit 0; fi
  if [ "$4" != replace ]; then cat > /dev/null; echo present; exit 0; fi
  d=$(dirname "$f"); k="$d/$5"
  if ! plain "$f"; then cat > /dev/null; echo "그 자리가 보통 파일이 아니라 덮지 않았다: $f" >&2; exit 5; fi
  if [ -L "$k" ] || { [ -e "$k" ] && ! plain "$k"; }; then
    cat > /dev/null; echo "백업 자리가 보통 파일이 아니라 덮지 않았다: $k" >&2; exit 5; fi
  umask 077
  t=$(mktemp "$d/.put-file.XXXXXX") || exit 1
  b=$(mktemp "$d/.put-file.XXXXXX") || { rm "$t"; exit 1; }
  gone() { rm "$t" "$b" 2>/dev/null; }
  { cat > "$t" && chmod 600 "$t"; } || { gone; exit 1; }
  [ "$(sum "$t")" = "$want" ] || { gone; echo "받은 파일의 요약값이 보낸 것과 달라 덮지 않았다: $f" >&2; exit 6; }
  { cp "$f" "$b" && chmod 600 "$b" && mv -f "$b" "$k"; } || { gone; exit 1; }
  mv -f "$t" "$f" || { gone; exit 1; }
  [ "$(sum "$f")" = "$want" ] || { echo "덮은 뒤 요약값이 보낸 것과 다르다: $f (옛 것은 $k)" >&2; exit 6; }
  echo replaced; printf '%s\n' "$k"; exit 0
fi
d=$(dirname "$f"); top=; p=$d
while [ ! -e "$p" ]; do top=$p; p=$(dirname "$p"); done
undo() { [ -n "$t" ] && rm "$t" 2>/dev/null; [ -n "$top" ] || return 0; q=$d
  while rmdir "$q" 2>/dev/null; do [ "$q" = "$top" ] && break; q=$(dirname "$q"); done; }
t=
umask 077
mkdir -p "$d" || { undo; exit 1; }
t=$(mktemp "$d/.put-file.XXXXXX") || { t=; undo; exit 1; }
cat > "$t" || { undo; exit 1; }
chmod 600 "$t" || { undo; exit 1; }
[ "$(sum "$t")" = "$want" ] || { undo; echo "받은 파일의 요약값이 보낸 것과 달라 두지 않았다: $f" >&2; exit 6; }
if ln "$t" "$f" 2>/dev/null; then rm "$t"; echo put; printf '%s\n' "$top"; else rm "$t"; echo present; fi
"""
# put_file 이 둔 파일을 치운다 — $1 본 저장소 자리, $2 상대 경로, $3 그때 새로 만든 맨 위 폴더(없으면 빈 글).
# 파일을 지우고, 새로 만든 폴더는 비었을 때만 rmdir 로 걷는다(맨 위 폴더까지).
DROP = r"""f="$1/$2"
[ -f "$f" ] || { echo "파일이 없다: $f" >&2; exit 3; }
rm "$f" || exit 1
if [ -n "$3" ]; then q=$(dirname "$f")
  while rmdir "$q" 2>/dev/null; do [ "$q" = "$3" ] && break; q=$(dirname "$q"); done; fi
echo dropped
"""


def _relative(rel):
    """본 저장소 자리 아래 상대 경로인지(절대 경로·.. 없음). 고른 꼴을 돌려준다."""
    norm = os.path.normpath(rel or "")
    if not rel or os.path.isabs(rel) or norm in (".", "") or norm.split(os.sep)[0] == os.pardir:
        raise Stop("본 저장소 자리 아래의 상대 경로여야 한다: %r" % rel)
    return norm


def backup_name(name):
    """덮을 때 옛 것을 남길 이름 — 첫 점(맨 앞 점은 빼고) 앞에 .bak 를 끼운다(x.local.json → x.bak.local.json). 끝 꼴을 그대로 두어
    그 파일에 걸린 무시 규칙(예 .claude/*.local.json)이 백업에도 걸리게. 점이 없으면 끝에 .bak."""
    cut = name.find(".", 1)
    return name + ".bak" if cut < 0 else name[:cut] + ".bak" + name[cut:]


def put_file(rel, source, machine=None, replace=False):
    """그 기기의 본 저장소 자리 아래 rel 에 이 기기의 파일 source 를 그대로 둔다. 이미 있으면 두지 않는다 — replace 면 내용이 다를
    때만 옛 것을 같은 폴더에 백업 하나(backup_name, 최신 1개, 0600)로 남기고 덮어 끼운 뒤 요약값(sha256)을 견줘 본다.
    {"machine", "root", "path", "put": 새로 두었는가, "made": 새로 만든 맨 위 폴더 또는 null, "same": 이미 있던 것이 내용이 같은가,
    "replaced": 덮었는가, "backup": 옛 것을 남긴 자리 또는 null}. 내용은 어디에도 내지 않는다. 그 자리가 source 자신이면 아무것도
    하지 않는다(same)."""
    rel = _relative(rel)
    try:
        with open(source, "rb") as f:
            data = f.read()
    except OSError as error:
        raise Stop("둘 파일을 읽지 못했다: %s (%s)" % (source, error.strerror or type(error).__name__))
    want = hashlib.sha256(data).hexdigest()
    where = Root(machine)
    path = os.path.join(where.root, rel)
    out = {"machine": where.machine, "root": where.root, "path": path, "put": False, "made": None, "same": False,
           "replaced": False, "backup": None}
    if where.machine == packages.whoami() and os.path.exists(path) and os.path.samefile(source, path):
        del data
        out["same"] = True
        return out
    code, got, err = packages.feed(where.machine, ["sh", "-c", PUT, "sh", where.root, rel, want,
                                                   "replace" if replace else "", backup_name(os.path.basename(rel))],
                                   data)
    del data
    lines = got.split("\n")
    if code != 0 or lines[0] not in ("put", "present", "same", "replaced"):
        raise Stop("파일을 두지 못했다: %s (%s 기기, 종료 코드 %d): %s" % (path, where.machine, code, err.strip()))
    second = (lines[1].strip() if len(lines) > 1 else "") or None
    out["put"] = lines[0] == "put"
    out["made"] = second if out["put"] else None
    out["same"] = lines[0] == "same"
    out["replaced"] = lines[0] == "replaced"
    out["backup"] = second if out["replaced"] else None
    return out


def drop_file(rel, machine=None, made=None):
    """put_file 이 둔 파일을 치운다(made: 그때 새로 만든 맨 위 폴더 — 비었으면 거기까지 걷는다)."""
    rel = _relative(rel)
    where = Root(machine)
    path = os.path.join(where.root, rel)
    if made is not None and not made.startswith(where.root + os.sep):
        raise Stop("걷을 폴더가 본 저장소 자리 아래가 아니다: %s" % made)
    where.ok(["sh", "-c", DROP, "sh", where.root, rel, made or ""])
    return {"machine": where.machine, "root": where.root, "path": path, "dropped": True}


def _bundle_into(src, here, branch, into):
    """here 에 없는 src 의 가지 끝을 묶음(git bundle)으로 받아 here 에 들인다(가지는 아직 옮기지 않는다).
    묶음은 here 가 이미 가진 커밋(받을 가지·바탕 가지의 끝 가운데 src 에도 있는 것)을 뺀다."""
    have = []
    for sha in (here.tip(into), here.tip(here.project["base"])):
        if sha and sha not in have and src.has_commit(sha):
            have.append(sha)
    with tempfile.TemporaryDirectory(prefix="workspace-fetch-") as tmp:
        bundle = os.path.join(tmp, "take.bundle")
        with open(bundle, "wb") as sink:
            code, err = packages.run_into(src.machine, ["git", "-C", src.folder, "bundle", "create", "-",
                                                        "refs/heads/" + branch] + ["^" + sha for sha in have], sink)
        if code != 0:
            raise Stop("%s 기기의 %s 에서 가지 %s 를 묶지 못했다(종료 코드 %d): %s"
                       % (src.machine, src.folder, branch, code, err.strip()))
        here.git("fetch", "-q", bundle, "refs/heads/" + branch)


def fetch(name, branch, into=None, machine=None):
    """그 기기의 그 작업 경로에서 가지 branch 를 이 기기의 본 저장소로 가져와 가지 into(안 주면 같은 이름)로 둔다.
    into 가 이미 있으면 앞으로만 옮긴다 — 갈라졌으면 아무것도 바꾸지 않고 taken false 와 까닭. 같은 기기면 옮겨 올 것 없이
    그 커밋으로 가지만 맞춘다. {"machine", "folder", "branch", "into", "root", "sha", "fetched", "moved", "taken", "reason"}."""
    into = into or branch
    src = Place(name, machine)
    if not src.folder_exists():
        raise Stop("작업 경로가 없다: %s (%s 기기)" % (src.folder, src.machine))
    tip = src.tip(branch)
    if not tip:
        raise Stop("가지가 없다: %s (%s 기기의 %s)" % (branch, src.machine, src.root))
    here = Root(None)
    fetched = False
    if not here.has_commit(tip):
        _bundle_into(src, here, branch, into)
        fetched = True
    out = {"machine": src.machine, "folder": src.folder, "branch": branch, "into": into, "root": here.root,
           "sha": tip, "fetched": fetched, "moved": None, "taken": True, "reason": None}
    old = here.tip(into)
    if old == tip:
        out["moved"] = "same"
        return out
    if old and not here.yes_no(["git", "-C", here.root, "merge-base", "--is-ancestor", old, tip]):
        out.update(taken=False, reason="이 저장소의 가지 %s(%s)가 %s 의 뒤가 아니다(갈라졌다) — 바꾸지 않았다"
                   % (into, old[:12], tip[:12]))
        return out
    # 앞으로만 옮긴다 — git fetch 는 앞으로 못 옮기거나 그 가지가 어느 작업 경로에 열려 있으면 거절한다.
    here.git("fetch", "-q", ".", "%s:refs/heads/%s" % (tip, into))
    out["moved"] = "forward" if old else "new"
    return out


# 받는 쪽 본 저장소에 묶음(표준 입력)을 들인다 — $1 본 저장소 자리, $2 들일 ref. 묶음은 그 저장소의 git 자리 안 임시 파일에 받아
# git fetch 로 개체만 들이고(가지는 아직 옮기지 않는다) 지운다.
RECEIVE = r"""g=$(git -C "$1" rev-parse --absolute-git-dir) || { cat > /dev/null; exit 3; }
t=$(mktemp "$g/.workspace-send.XXXXXX") || { cat > /dev/null; exit 1; }
cat > "$t" || { rm -f "$t"; exit 1; }
git -C "$1" fetch -q "$t" "$2"; c=$?
rm -f "$t"
exit $c
"""
# 빈 본 저장소 마련 — $1 본 저장소 자리, $2 원격 주소. 자리가 있고 비어 있지 않은데 git 저장소가 아니면 바꾸지 않는다(종료 4).
# 머리(HEAD)는 아무 가지도 아닌 빈 이름(UNBORN)에 둔다 — 보낼 가지(main 등)가 그 저장소의 열린 가지가 되어 git 이 받기를
# 거절하지 않게(git init 의 기본 가지 이름은 기기 설정마다 다르다).
UNBORN = "refs/heads/workspace-unborn"
MAKE_ROOT = r"""if [ -e "$1" ] && [ -n "$(ls -A "$1" 2>/dev/null)" ]; then exit 4; fi
mkdir -p "$1" && git init -q "$1" && git -C "$1" symbolic-ref HEAD "$3" && git -C "$1" config remote.origin.url "$2" &&
git -C "$1" config remote.origin.fetch "+refs/heads/*:refs/remotes/origin/*"
"""


def _is_repo(where):
    return where.run(["git", "-C", where.root, "rev-parse", "--git-dir"])[0] == 0


def root_(machine=None, create=False):
    """그 기기의 본 저장소 자리(root)와 그 기기에서 명령을 돌리는 실행 앞머리(exec — machines show 그대로), 있는지(exists),
    이번에 만들었는지(created), 지금 기기인지(local). create 면 없을 때 빈 저장소를 만들고 project 의 origin 을 원격 origin 으로
    적어만 둔다(받아 오지 않는다)."""
    where = Root(machine)
    exists = _is_repo(where)
    created = False
    if not exists and create:
        code, _, err = where.run(["sh", "-c", MAKE_ROOT, "sh", where.root, where.project["origin"], UNBORN])
        if code == 4:
            raise Stop("본 저장소 자리에 git 저장소가 아닌 것이 있다(바꾸지 않는다): %s (%s 기기)" % (where.root, where.machine))
        if code != 0:
            raise Stop("본 저장소를 만들지 못했다: %s (%s 기기, 종료 코드 %d): %s" % (where.root, where.machine, code, err.strip()))
        exists = created = True
    local = not machine or where.machine == packages.whoami()
    return {"machine": where.machine, "root": where.root, "exec": where.exec, "local": local, "exists": exists,
            "created": created}


def send(branch, into=None, machine=None, source=None):
    """이 기기(source 를 주면 그 기기)의 본 저장소의 가지 branch 를 그 기기의 본 저장소로 보내 가지 into(안 주면 같은 이름)로 둔다 —
    fetch 의 반대 방향. 받을 쪽에 into 가 있으면 앞으로만 옮기고, 앞으로 옮길 수 없으면 아무것도 바꾸지 않고 taken false 와 까닭 —
    받는 쪽 가지가 이미 보낸 끝을 담고 앞서 있으면 behind true(갈라진 것이 아니다), 갈라졌으면 false. 같은 기기면 옮길 것 없이 가지만
    맞춘다. 받을 가지를 그 기기의 작업 경로가 쥐고 있으면 그 작업 경로가 깨끗할 때만 그 자리에서 앞으로 맞춘다(held).
    {"machine", "root"(그 기기의 본 저장소), "branch", "into", "sha", "sent"(묶음을 보냈나), "moved", "taken", "reason",
    "behind", "held"({"worktree", "action"} 또는 None)}."""
    into = into or branch
    here = Root(source)
    tip = here.tip(branch)
    if not tip:
        raise Stop("가지가 없다: %s (%s 기기의 %s)" % (branch, here.machine, here.root))
    there = here if (machine or packages.whoami()) == here.machine else Root(machine)
    if not _is_repo(there):
        raise Stop("그 기기에 본 저장소가 없다: %s (%s 기기) — root --create 로 먼저 마련한다" % (there.root, there.machine))
    sent = False
    if not there.has_commit(tip):
        have = []
        for sha in (there.tip(into), there.tip(here.project["base"])):
            if sha and sha not in have and here.has_commit(sha):
                have.append(sha)
        with tempfile.TemporaryDirectory(prefix="workspace-send-") as tmp:
            bundle = os.path.join(tmp, "give.bundle")
            with open(bundle, "wb") as sink:
                code, err = packages.run_into(here.machine, ["git", "-C", here.root, "bundle", "create", "-",
                                                             "refs/heads/" + branch] + ["^" + sha for sha in have], sink)
            if code != 0:
                raise Stop("가지 %s 를 묶지 못했다(종료 코드 %d): %s" % (branch, code, err.strip()))
            with open(bundle, "rb") as f:
                data = f.read()
        code, _, err = packages.feed(there.machine, ["sh", "-c", RECEIVE, "sh", there.root, "refs/heads/" + branch], data)
        del data
        if code != 0:
            raise Stop("%s 기기의 %s 에 가지 %s 를 들이지 못했다(종료 코드 %d): %s"
                       % (there.machine, there.root, branch, code, err.strip()))
        sent = True
    out = {"machine": there.machine, "root": there.root, "branch": branch, "into": into, "sha": tip, "sent": sent,
           "moved": None, "taken": True, "reason": None, "behind": False, "held": None}
    old = there.tip(into)
    if old == tip:
        out["moved"] = "same"
        return out
    holder = there.checked_out_at(into)
    held = " — 그 가지를 쥔 작업 경로: %s" % holder if holder else ""
    if old and not there.yes_no(["git", "-C", there.root, "merge-base", "--is-ancestor", old, tip]):
        if there.yes_no(["git", "-C", there.root, "merge-base", "--is-ancestor", tip, old]):
            out.update(taken=False, behind=True, reason="그 기기의 가지 %s(%s)가 이미 %s 를 담고 앞서 있다 — 바꾸지 않았다%s"
                       % (into, old[:12], tip[:12], held))
            if holder:
                out["held"] = {"worktree": holder, "action": "behind"}
            return out
        out.update(taken=False, reason="그 기기의 가지 %s(%s)가 %s 의 뒤가 아니다(갈라졌다) — 바꾸지 않았다%s"
                   % (into, old[:12], tip[:12], held))
        if holder:
            out["held"] = {"worktree": holder, "action": "diverged"}
        return out
    if holder:
        # 그 가지를 쥔 작업 경로가 있으면 git fetch 가 거절한다 — 깨끗할 때만 그 자리에서 앞으로 맞춘다(그 작업 경로에 세션이
        # 떠 있을 수 있어 파일이 발밑에서 바뀐다 — 커밋 안 된 변경이 있으면 건드리지 않는다).
        _forward_holder(there, holder, into, tip)
        out.update(moved="forward" if old else "new", held={"worktree": holder, "action": "fast-forwarded"})
        return out
    there.git("fetch", "-q", ".", "%s:refs/heads/%s" % (tip, into))
    out["moved"] = "forward" if old else "new"
    return out


def _forward_holder(there, holder, into, tip):
    """그 기기에서 가지 into 를 쥔 작업 경로 holder 를 tip 으로 앞으로 맞춘다(git merge --ff-only — 강제·reset 없음).
    추적하는 것의 변경·올려 둔 것이 있거나, 맞추다 추적 안 된 파일과 부딪히면 바꾸지 않고 멈춘다."""
    code, out, err = there.run(["git", "-C", holder, "status", "--porcelain", "--untracked-files=no"])
    if code != 0:
        raise Stop("그 기기의 가지 %s 를 쥔 작업 경로 %s 의 상태를 못 읽었다(종료 코드 %d): %s"
                   % (into, holder, code, err.strip()))
    dirty = [line for line in out.splitlines() if line.strip()]
    if dirty:
        raise Stop("%s 기기의 가지 %s 를 작업 경로 %s 가 쥐고 있고 커밋 안 된 변경 %d개가 있어 앞으로 맞추지 못했다 — 바꾸지 않았다"
                   % (there.machine, into, holder, len(dirty)))
    code, _, err = there.run(["git", "-C", holder, "merge", "--ff-only", "-q", tip])
    if code != 0:
        raise Stop("%s 기기의 가지 %s 를 쥔 작업 경로 %s 를 %s 로 앞으로 맞추지 못했다(종료 코드 %d — 추적 안 된 파일과 부딪혔을 수 있다): %s"
                   % (there.machine, into, holder, tip[:12], code, err.strip()))


# 작업 경로 상태의 지문 — 지금 index 를 임시 index 로 베껴 무시하지 않는 파일을 다 올린 트리(추적하는 것의 고침·지움·실행 비트,
# 올려 둔 것, 추적 안 된 새 파일 — 무시된 파일은 빠진다). 진짜 index 와 작업 경로는 건드리지 않는다(개체 저장소에 떠돌이 개체만
# 생긴다). $1 작업 경로. 출력: 첫 줄 HEAD 커밋, 둘째 줄 HEAD 의 트리, 셋째 줄 지금 상태의 트리. 이 글을 다른 스크립트 앞에 붙여
# 쓴다($head·$base·$tree 를 남긴다).
STATE = r"""cd "$1" 2>/dev/null || { echo "작업 경로가 없다: $1" >&2; exit 3; }
head=$(git rev-parse --verify -q HEAD) || { echo "커밋이 없다: $1" >&2; exit 3; }
base=$(git rev-parse "$head^{tree}") || exit 1
w=$(mktemp -d "${TMPDIR:-/tmp}/workspace-state.XXXXXX") || exit 1
i=$(git rev-parse --git-path index) && { [ ! -f "$i" ] || cp "$i" "$w/index"; } &&
tree=$(GIT_INDEX_FILE="$w/index" git add -A . && GIT_INDEX_FILE="$w/index" git write-tree); c=$?
rm -r "$w"
[ $c -eq 0 ] || exit 1
"""
SHOW_STATE = STATE + 'printf "%s\\n%s\\n%s\\n" "$head" "$base" "$tree"\n'
# 지금 상태를 HEAD 에 견준 묶음(바이너리 그대로) — 표준 출력. 첫 줄은 지문, 그다음이 묶음이다.
PATCH = STATE + 'printf "%s\\n" "$tree"; git diff --binary --no-color --no-ext-diff "$base" "$tree"\n'
# 받는 쪽: 같은 커밋에 깨끗할 때만 묶음(표준 입력)을 작업 경로에 들이고 지문을 낸다. $2 보낸 쪽 HEAD.
APPLY = STATE + r"""if [ "$head" != "$2" ]; then cat > /dev/null; echo "같은 커밋이 아니다: $1 ($head, 보낸 쪽 $2)" >&2; exit 4; fi
if [ "$tree" != "$base" ]; then cat > /dev/null; echo "받는 쪽에 커밋 안 된 변경이 이미 있다: $1" >&2; exit 4; fi
p=$(mktemp "${TMPDIR:-/tmp}/workspace-patch.XXXXXX") || exit 1
cat > "$p" || { rm "$p"; exit 1; }
if [ -s "$p" ]; then git apply --binary --whitespace=nowarn "$p" || { rm "$p"; exit 1; }; fi
rm "$p"
""" + STATE.split("\n", 1)[1] + 'printf "%s\\n" "$tree"\n'
# 가지는 두고 작업 경로만 치운다 — $1 작업 경로, $2 준 지문(없으면 빈 글). 변경이 있으면 지문이 같을 때만 그 변경을 버린다
# (index 를 HEAD 로, 추적하는 파일을 HEAD 로, 무시하지 않는 새 파일을 지운다) — 그 뒤 깨끗한지 다시 본다.
DROP_CHANGES = STATE + r"""if [ "$tree" = "$base" ]; then echo clean; exit 0; fi
if [ -z "$2" ]; then echo "커밋 안 된 변경이 있다: $1 — 다른 자리에 옮겨 둔 것이면 그때 받은 지문(--changes)을 준다" >&2; exit 4; fi
if [ "$tree" != "$2" ]; then echo "커밋 안 된 변경의 지문이 준 지문과 다르다: $1 (지금 $tree) — 아무것도 버리지 않았다" >&2; exit 4; fi
git reset -q && git checkout -q -- . || exit 1
git ls-files -z --others --exclude-standard | xargs -0 rm -- 2>/dev/null
[ -z "$(git status --porcelain)" ] || { echo "변경을 다 걷지 못했다: $1" >&2; exit 1; }
echo dropped
"""


def _state(place):
    """그 작업 경로의 (HEAD 커밋, HEAD 트리, 지금 상태의 트리)."""
    out = place.ok(["sh", "-c", SHOW_STATE, "sh", place.folder]).split()
    if len(out) != 3:
        raise Stop("작업 경로의 상태를 읽지 못했다: %s" % place.folder)
    return out[0], out[1], out[2]


def copy_changes(name, to, machine=None):
    """그 기기(안 주면 지금 기기)의 작업 경로 name 의 커밋 안 된 변경(추적하는 것의 고침·지움·실행 비트, 올려 둔 것, 추적 안 된 새
    파일 — 무시된 파일은 빼고)을 기기 to 의 같은 이름 작업 경로에 옮겨 놓는다(복사 — 이쪽은 그대로, 올려 둔 것은 저쪽에서 올리지
    않은 변경이 된다). 저쪽은 같은 커밋에 깨끗해야 한다. 다 옮긴 뒤 양쪽 지문(지금 상태의 트리)이 같아야 한다.
    {"machine", "to", "folder", "to_folder", "head", "tree", "changed"}."""
    src = Place(name, machine)
    if not src.folder_exists():
        raise Stop("작업 경로가 없다: %s (%s 기기)" % (src.folder, src.machine))
    dst = Place(name, to)
    if dst.machine == src.machine:
        raise Stop("같은 기기다(%s) — 옮길 곳은 다른 기기여야 한다" % src.machine)
    if not dst.folder_exists():
        raise Stop("받을 작업 경로가 없다: %s (%s 기기)" % (dst.folder, dst.machine))
    head, base, tree = _state(src)
    out = {"machine": src.machine, "to": dst.machine, "folder": src.folder, "to_folder": dst.folder, "head": head,
           "tree": tree, "changed": tree != base}
    with tempfile.TemporaryDirectory(prefix="workspace-changes-") as tmp:
        patch = os.path.join(tmp, "changes.patch")
        with open(patch, "wb") as sink:
            code, err = packages.run_into(src.machine, ["sh", "-c", PATCH, "sh", src.folder], sink)
        if code != 0:
            raise Stop("%s 기기의 %s 에서 변경을 묶지 못했다(종료 코드 %d): %s" % (src.machine, src.folder, code, err.strip()))
        with open(patch, "rb") as f:
            seen, _, data = f.read().partition(b"\n")
    if seen.decode("ascii", "replace").strip() != tree:
        raise Stop("묶는 사이 %s 의 상태가 바뀌었다 — 아무것도 옮기지 않았다" % src.folder)
    code, got, err = packages.feed(dst.machine, ["sh", "-c", APPLY, "sh", dst.folder, head], data)
    del data
    if code != 0:
        raise Stop("%s 기기의 %s 에 변경을 들이지 못했다(종료 코드 %d): %s" % (dst.machine, dst.folder, code, err.strip()))
    if got.strip() != tree:
        raise Stop("옮긴 뒤 지문이 다르다: %s(%s) ≠ %s(%s) — %s 에 들인 것은 그대로 남아 있다"
                   % (src.folder, tree, dst.folder, got.strip() or "-", dst.machine))
    return out


# 작업 경로 안 자리들(상대 경로) — 무시된 자리도. $1 작업 경로, 그 뒤 자리들.
# 있는 자리만 한 줄씩(없는 것은 빼고) — 걸림(링크)도 있는 것으로 친다.
PATHS_THERE = r"""cd "$1" 2>/dev/null || { echo "작업 경로가 없다: $1" >&2; exit 3; }
shift
for p; do if [ -e "./$p" ] || [ -L "./$p" ]; then printf '%s\n' "$p"; fi; done
"""
# 자리들의 목록 — 파일(내용의 git 개체 이름·실행 비트)과 걸림(가리키는 글)을 한 줄씩. 빈 폴더·때·주인은 보지 않는다. git 개체 이름은
# --no-filters(저장소 설정의 거르개를 거치지 않는다). 지문은 부른 쪽이 이 목록으로 낸다(_paths_digest — 이름의 유니코드 꼴을 맞춘다:
# 맥의 tar 는 풀 때 한글 이름을 다른 꼴(NFD)로 둘 수 있다).
PATHS_DIGEST = r"""cd "$1" 2>/dev/null || { echo "작업 경로가 없다: $1" >&2; exit 3; }
shift
w=$(mktemp -d "${TMPDIR:-/tmp}/workspace-paths.XXXXXX") || exit 1
for p; do
  find "./$p" -type f -print >> "$w/f"
  find "./$p" -type f -perm -100 -print >> "$w/x"
  find "./$p" -type l -print >> "$w/l"
done
touch "$w/f" "$w/x" "$w/l"
LC_ALL=C sort "$w/f" > "$w/fs"
: > "$w/list"
if [ -s "$w/fs" ]; then
  git hash-object --no-filters --stdin-paths < "$w/fs" > "$w/h" || { rm -r "$w"; exit 1; }
  paste -d ' ' "$w/h" "$w/fs" | sed 's/^/f /' >> "$w/list"
fi
LC_ALL=C sort "$w/x" | sed 's/^/x /' >> "$w/list"
LC_ALL=C sort "$w/l" | while IFS= read -r l; do printf 'l %s -> %s\n' "$l" "$(readlink "$l")"; done >> "$w/list"
cat "$w/list"
rm -r "$w"
"""
# 자리들을 묶음(tar)으로 — 표준 출력. 맥의 tar 가 확장 속성 파일(._*)을 끼우지 않게 COPYFILE_DISABLE.
PATHS_PACK = r"""cd "$1" 2>/dev/null || { echo "작업 경로가 없다: $1" >&2; exit 3; }
shift
COPYFILE_DISABLE=1 tar -cf - "$@"
"""
# 받는 쪽: 묶음(표준 입력)을 작업 경로에 푼다 — 이미 있는 파일은 덮지 않는다(-k, 그런 파일은 지문을 견줄 때 드러난다).
PATHS_UNPACK = r"""cd "$1" 2>/dev/null || { cat > /dev/null; echo "작업 경로가 없다: $1" >&2; exit 3; }
tar -xkf - 2>&1 >/dev/null | tail -n 3 >&2
exit 0
"""


def check_carry_path(path):
    """작업 경로 안 상대 경로 하나 — 정리한 꼴. 작업 경로 밖(절대 경로·..)·.git·빈 것·한 줄 아닌 것·- 로 시작하는 것은 멈춘다."""
    why = None
    if not isinstance(path, str) or not path.strip() or "\n" in path or "\r" in path or "\0" in path:
        why = "빈 것·여러 줄은 받지 않는다"
    elif path.startswith("/") or path.startswith("~"):
        why = "절대 경로는 받지 않는다(작업 경로 기준 상대 경로만)"
    elif path.startswith("-"):
        why = "- 로 시작하는 자리는 받지 않는다"
    else:
        parts = [p for p in path.split("/") if p not in ("", ".")]
        if not parts:
            why = "작업 경로 자신은 받지 않는다"
        elif ".." in parts:
            why = "작업 경로 밖(..)은 받지 않는다"
        elif ".git" in parts:
            why = ".git 은 받지 않는다"
    if why:
        raise Stop("--path %r 거절 — %s" % (path, why))
    return "/".join(p for p in path.split("/") if p not in ("", "."))


def copy_paths(name, to, paths, machine=None):
    """그 기기(안 주면 지금 기기)의 작업 경로 name 안 자리들(상대 경로 — 무시된 자리도)을 기기 to 의 같은 이름 작업 경로의 같은 자리로
    복사한다(이쪽은 그대로). 없는 자리는 건너뛰고 알린다. 저쪽에 이미 있는 파일은 덮지 않는다. 다 옮긴 뒤 양쪽 지문(파일 내용·실행
    비트·걸림)이 같아야 한다 — 다르면 멈춘다(저쪽에 들인 것은 남는다 — 알린다).
    {"machine", "to", "folder", "to_folder", "copied", "missing", "files", "digest"}."""
    wanted = []
    for path in paths:
        clean = check_carry_path(path)
        if clean not in wanted:
            wanted.append(clean)
    src = Place(name, machine)
    if not src.folder_exists():
        raise Stop("작업 경로가 없다: %s (%s 기기)" % (src.folder, src.machine))
    dst = Place(name, to)
    if dst.machine == src.machine:
        raise Stop("같은 기기다(%s) — 옮길 곳은 다른 기기여야 한다" % src.machine)
    if not dst.folder_exists():
        raise Stop("받을 작업 경로가 없다: %s (%s 기기)" % (dst.folder, dst.machine))
    there = src.ok(["sh", "-c", PATHS_THERE, "sh", src.folder] + wanted).splitlines()
    copied = [p for p in wanted if p in there]
    out = {"machine": src.machine, "to": dst.machine, "folder": src.folder, "to_folder": dst.folder, "copied": copied,
           "missing": [p for p in wanted if p not in there], "files": 0, "digest": None}
    if not copied:
        return out
    digest, files = _paths_digest(src, copied)
    with tempfile.TemporaryDirectory(prefix="workspace-paths-") as tmp:
        pack = os.path.join(tmp, "paths.tar")
        with open(pack, "wb") as sink:
            code, err = packages.run_into(src.machine, ["sh", "-c", PATHS_PACK, "sh", src.folder]
                                       + ["./" + p for p in copied], sink)
        if code != 0:
            raise Stop("%s 기기의 %s 에서 자리를 묶지 못했다(종료 코드 %d): %s" % (src.machine, src.folder, code, err.strip()))
        with open(pack, "rb") as f:
            data = f.read()
    code, _, err = packages.feed(dst.machine, ["sh", "-c", PATHS_UNPACK, "sh", dst.folder], data)
    del data
    if code != 0:
        raise Stop("%s 기기의 %s 에 자리를 들이지 못했다(종료 코드 %d): %s" % (dst.machine, dst.folder, code, err.strip()))
    got, got_files = _paths_digest(dst, copied)
    if got != digest:
        raise Stop("옮긴 뒤 자리들의 지문이 다르다: %s(%s, 파일 %d) ≠ %s(%s, 파일 %d) — %s 에 들인 것은 그대로 남아 있다%s"
                   % (src.folder, digest[:12], files, dst.folder, got[:12], got_files, dst.machine,
                      (" (tar: %s)" % " ".join(err.split())[:200]) if err.strip() else ""))
    out.update(files=files, digest=digest)
    return out


def _paths_digest(place, paths):
    """(지문, 파일 수) — 목록 줄을 NFC 로 맞춰 정렬한 글의 sha1. 수는 파일과 걸림."""
    rows = sorted(unicodedata.normalize("NFC", line)
                  for line in place.ok(["sh", "-c", PATHS_DIGEST, "sh", place.folder] + list(paths)).splitlines() if line)
    text = "".join(row + "\n" for row in rows).encode("utf-8")
    return hashlib.sha1(text).hexdigest(), sum(1 for row in rows if row[:2] in ("f ", "l "))


def _close_keeping(place, changes):
    """close(keep_branch) 의 몸통 — 가지는 그대로, 작업 경로만. 지문이 맞지 않으면 아무것도 바꾸지 않는다."""
    if not place.folder_exists():
        raise Stop("작업 경로가 없다: %s" % place.folder)
    code, out, _ = place.run(["git", "-C", place.folder, "symbolic-ref", "--quiet", "--short", "HEAD"])
    if code != 0 or not out.strip():
        raise Stop("작업 경로에 열린 브랜치가 없다: %s" % place.folder)
    branch = out.strip()
    code, out, err = place.run(["sh", "-c", DROP_CHANGES, "sh", place.folder, changes or ""])
    if code != 0 or out.strip() not in ("clean", "dropped"):
        raise Stop(err.strip() or "작업 경로를 비우지 못했다: %s (종료 코드 %d)" % (place.folder, code))
    dropped = out.strip() == "dropped"
    sha = place.git("rev-parse", "--verify", "refs/heads/%s^{commit}" % branch).strip()
    place.git("worktree", "remove", place.folder)
    code, out, _ = place.run(["git", "-C", place.root, "config", "--get", "branch.%s.%s" % (branch, BASE_KEY)])
    return {"machine": place.machine, "folder": place.folder, "branch": branch,
            "base": out.strip() if code == 0 and out.strip() else None, "kept": sha, "dropped_changes": dropped}
