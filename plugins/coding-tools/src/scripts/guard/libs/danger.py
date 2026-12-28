"""강제 삭제 판정 — 긱(pre-tool)과 리드(lead-pre-tool)가 함께 쓰는 한 자리.

막는 것: git branch 강제 지우기·옮기기(대문자 D·f·M·C 옵션), git worktree remove 의 강제 옵션, git update-ref -d,
git push 로 원격 브랜치 지우기(--delete·-d·':<브랜치>'·--prune·--mirror), 그리고 긱 작업 경로 폴더·흐름 기록·그것들을 품은
폴더를 'rm -r' 로 지우는 것. 원격 가지 지우기는 부르는 쪽이 허락 목록(세팅 deletable_remote_branches — 리드만)을 주면 그 가지만의
또렷한 'git push --delete' 하나를 둔다(plain_delete). 보통 삭제(branch -d, worktree remove)는 git 이 합쳐지지 않은 것을 스스로 거절하므로 둔다.

흐름 기록은 뿌리(기본 '.agents/coding-jobs', 세팅 coding-tools.coding-job.records 의 뿌리들 — libs/records.py) 안의 이것들이다:
뿌리 자신, <뿌리>/.local(커밋 안 돼 되살릴 수 없다 — record.json·_verify·_home·_seen), <뿌리>/<리드>(흐름 폴더가 아직 없어도),
흐름 폴더 <뿌리>/<리드>/<흐름>(requirements.md 가 있거나 <뿌리>/.local/<리드>/<흐름>/record.json 이 있는 것) — 그 안이거나
그것을 품는 경로. 리드가 <뿌리>/<리드>/ 아래 둔 다른 것(검증 스크립트 폴더·그 캐시 등)은 지운다(tools 0.8.1).
"""
import os
import re

from guard.libs import flowrules, settings, shell
from libs import records

MESSAGE = "합쳐지지 않은 브랜치·작업 경로는 사용자 명령이 있을 때 사람이 지운다 — 흐름을 버리는 것은 `coding-job abandon`(긱 가지는 남김)"


DELETE_FLAGS = {"--delete", "-d"}
HARMLESS_PUSH_FLAGS = {"--atomic", "-q", "--quiet", "-v", "--verbose", "--porcelain"}  # 지우기와 함께 와도 되는 것 전부 — 모르는 옵션은 막는다
REMOTE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")  # 원격 이름만 — 주소·경로는 아니다
CONFIG_ENV = set(shell.START_ENV) | {"XDG_CONFIG_HOME"}  # 바꾸면 다른 git 이나 다른 git 설정이 도는 환경(GIT_* 는 앞머리로 본다)


def plain_delete(args, deletable):
    """push 인자가 '원격 하나 + 허락된 가지들'을 --delete·-d 로 지우는 것뿐인가. 낱말 그대로만 본다 — 묶은 짧은 옵션·'='·'--' 도 아니다."""
    flags = [a for a in args if a.startswith("-")]
    names = [a for a in args if not a.startswith("-")]
    return bool(DELETE_FLAGS & set(flags)) and all(f in DELETE_FLAGS | HARMLESS_PUSH_FLAGS for f in flags) \
        and len(names) >= 2 and bool(REMOTE.fullmatch(names[0])) \
        and all(settings.safe_branch(n) and settings.branch_allowed(n, deletable) for n in names[1:])


def plain_git(cmd):
    """설정·환경을 끼우지 않은 git 인가 — 'git [-C <경로>]… <하위 명령>' 이고 GIT_*·CONFIG_ENV 를 다시 정하지 않았다."""
    argv, i = cmd["argv"], 1
    while argv[i:i + 1] == ["-C"]:
        i += 2
    changed = set(cmd["env"] or {}) | set(cmd.get("redefined", ()))
    return argv[0] == "git" and not argv[i:i + 1][0].startswith("-") \
        and not any(name.startswith("GIT_") or name in CONFIG_ENV for name in changed)


def forced_git(call, deletable=()):
    """강제 삭제인 git 호출이면 까닭, 아니면 None. deletable: 지워도 되는 원격 가지 목록(기본 없음 — 원격 가지 지우기를 모두 막는다)."""
    if not call or not call["sub"]:
        return None
    sub, args = call["sub"], call["args"]
    flags = shell.short_flags(args)
    if sub == "branch":
        if flags & {"-D", "-M", "-C", "-f", "--force"}:  # 금지 목록 데이터
            return "git branch %s" % " ".join(a for a in args if a.startswith("-"))
    elif sub == "worktree" and args[:1] == ["remove"]:
        if flags & {"-f", "--force"}:  # 금지 목록 데이터
            return "git worktree remove --force"  # 금지 목록 데이터(막을 때 문구)
    elif sub == "update-ref":
        if flags & {"-d", "--delete"}:
            return "git update-ref -d"
    elif sub == "push":
        if deletable and plain_delete(args, deletable):
            return None
        if flags & {"-d", "--delete", "--prune", "--mirror"}:
            return "git push 로 원격 브랜치를 지움"
        if any(re.match(r"^\+?:\S", a) for a in shell._positionals(args)):
            return "git push :<브랜치>(원격 브랜치 지움)"
    return None


def gig_worktrees(where):
    """where 가 든 저장소의 긱 작업 경로들(브랜치 gig/… 인 git 작업 경로)."""
    if not where or not os.path.isdir(where):
        return []
    done = flowrules.git(where, "worktree", "list", "--porcelain")
    if done.returncode != 0:
        return []
    out, path = [], None
    for line in done.stdout.splitlines():
        if line.startswith("worktree "):
            path = os.path.realpath(line[len("worktree "):])
        elif line.startswith("branch refs/heads/gig/") and path:
            out.append(path)
    return out


def roots(rules, where):
    """흐름 기록 뿌리 후보(저장소 꼭대기 기준) — 기본과 세팅의 뿌리들. rules 가 없으면 기본 하나."""
    if not rules:
        return [DEFAULT]
    found = records.candidates(rules, where if where and os.path.isdir(where) else None)
    mine = records.root_of(rules)  # 흐름이 박은 뿌리(긱 훅의 --records)
    return [mine] + [one for one in found if one != mine]


DEFAULT = os.path.join(".agents", "coding-jobs")


def flow_repo(where, rules=None):
    """흐름이 한 번이라도 열린 저장소인가 — 꼭대기에 흐름 기록 뿌리(기본 .agents/coding-jobs 또는 세팅의 뿌리)가 있거나
    gig/ 브랜치가 있다."""
    root = flowrules.top(where) if where and os.path.isdir(where) else None
    if root is None:
        return False
    if any(os.path.isdir(os.path.join(root, one)) for one in roots(rules, root)):
        return True
    done = flowrules.git(root, "for-each-ref", "--count=1", "--format=%(refname)", "refs/heads/gig/")
    return bool(done.stdout.strip())


def _inside(path, root):
    return path == root or path.startswith(root.rstrip("/") + "/")


LOCAL = ".local"  # 규칙 local_root 의 뿌리 아래 자리 — 커밋 안 되는 흐름 기록(record.json·_verify·_home·_seen)
REQ_FILE = "requirements.md"  # 흐름 폴더의 표지(req 커밋이 놓는다 — libs/flowlog.REQ_FILE 과 같은 이름)


def _flow_folder(top, lead, flow):
    """<뿌리>/<리드>/<흐름> 이 흐름 폴더인가 — 요구사항이 있거나(커밋된 기록, 다른 기기 긱의 흐름도) 이 작업 경로에 열린 기록이
    있다(요구사항이 아직 긱 가지에만 있는 흐름)."""
    return os.path.isfile(os.path.join(top, lead, flow, REQ_FILE)) \
        or os.path.isfile(os.path.join(top, LOCAL, lead, flow, "record.json"))


def _record(path, one):
    """path 가 뿌리 one 안의 흐름 기록이거나 그것을 품는가. 뿌리 이름이 path 에 여러 번 나오면 하나라도 지키면 지킨다.
    <뿌리>/<리드> 는 흐름 폴더가 하나도 없어도 지킨다 — 리드 폴더째 지우는 것은 손질이 아니고, 다른 가지·다른 기기에만 있는
    흐름 폴더를 이 작업 경로에서 다 알 수 없으며, 글롭 '<뿌리>/<리드>/*' 가 <리드> 로 풀리므로 이것을 막아야 글롭도 막힌다."""
    mark = "/%s/" % one.strip("/")
    probe = path.rstrip("/") + "/"
    at = probe.find(mark)
    while at >= 0:
        top = probe[:at + len(mark) - 1]
        rest = [part for part in probe[at + len(mark):].split("/") if part]
        if len(rest) < 2 or rest[0] == LOCAL or _flow_folder(top, rest[0], rest[1]):
            return True
        at = probe.find(mark, at + 1)
    return False


def protected(path, cwd, rules=None):
    """rm -r 로 지우면 안 되는 자리면 까닭."""
    top = flowrules.top(cwd) if cwd and os.path.isdir(cwd) else None
    for one in roots(rules, cwd):
        # 뿌리 안의 흐름 기록이거나, 뿌리를 품은 폴더(그 저장소의 뿌리·path 를 꼭대기로 본 뿌리)
        target = os.path.realpath(os.path.join(top, one)) if top is not None else None
        held = (target is not None and os.path.isdir(target) and _inside(target, path)) \
            or os.path.isdir(os.path.join(path, one))  # 있는 뿌리만 — 흐름을 연 적 없는 저장소는 그대로
        if _record(path, one) or held:
            return "흐름 기록(%s)" % one
    near = path if os.path.isdir(path) else os.path.dirname(path)
    gigs = set(gig_worktrees(cwd)) | set(gig_worktrees(near))
    for gig in gigs:
        if _inside(gig, path):
            return "긱 작업 경로(%s)" % gig
    if "-gig-" in os.path.basename(path) and os.path.isfile(os.path.join(path, ".git")):
        return "긱 작업 경로(%s)" % path
    return None


def forced_rm(cmd, skip=None, rules=None):
    """'rm -r' 가 흐름 자리를 지우면 까닭. skip(경로) 안의 대상은 보지 않는다(긱의 제 작업 경로)."""
    if not shell.recursive_rm(cmd):
        return None
    for word in shell.write_targets(cmd):
        path = shell.resolve(word, cmd["base"], cmd.get("redefined", ()))
        if path is None:
            continue
        if skip and _inside(path, skip) and path != skip:
            continue
        why = protected(path, cmd["base"], rules)
        if why:
            return "rm -r %s — %s" % (word, why)
    return None
