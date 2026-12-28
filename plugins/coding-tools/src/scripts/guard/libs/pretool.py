"""PreToolUse 판정. 막을 까닭(한 줄) 또는 None.

긱(작업 긱 work · 리뷰 긱 review) — judge:
  작업 긱: 자기 작업 경로(와 시스템 임시 폴더) 밖 쓰기(Edit류와 셸 쓰기 대상을 같은 자리에서) / 막힌 git 명령 /
           다른 작업 경로를 바꾸는 git / 꼴 틀린 커밋 제목·앞 단계 없는 단계 커밋·관문 / AskUserQuestion.
  리뷰 긱: plan-review.md·asks.md 밖 쓰기 / plan-review·ask 밖 커밋 / 막힌 git 명령 / AskUserQuestion.
  묻는 글(두 긱 모두): 흐름 기록 폴더의 asks.md 에 덧붙여 곁 단계 커밋 '<흐름> ask: …' — 관문 ask-recorded 가 그 파일이 실렸는지 본다.
  셸 쓰기 대상을 풀 수 없으면(변수·명령 치환·모르는 기준 자리) 막는다.
  믿는 스크립트(작업 긱만, 훅 인자 --trusted <저장소 꼭대기 기준 상대 경로>, 지문은 --trusted <상대 경로>#sha256=<hex>):
  그 스크립트를 실행하면 내용의 쓰기 판정을 건너뛰고
  감싼 명령(뒤 인자)은 그대로 본다. 스크립트 자체를 고치는 쓰기는 막는다(trusted_scripts).
  기기 자리의 믿는 스크립트(세팅 coding-tools.guard.trusted_scripts, 절대 경로나 ~/… — cli 가 읽어 machine 으로 준다)도 같게 다룬다(machine_trusted).
  두 긱 모두: 하위 에이전트(Agent·Task 도구)는 역할 표(규칙 subagents.roles)의 subagent_type 과 그 model 로만 — 아니면 막는다.
  흐름이 건 리베이스(작업 긱만): 긱 작업 경로에 흐름이 건 리베이스가 진행 중이면(flowrules.flow_rebase — 표지의 onto 가 진행 중인
  리베이스와 같음) git rebase --continue·--abort 와 git checkout --ours|--theirs -- <파일> 만 더 연다(rebase_exception).
  --skip·새 리베이스·브랜치 옮기기는 그대로 막는다. 끝난 뒤 '<흐름> rebase:' 기록 커밋은 관문 rebase-done 이 본다.
리드 — judge_lead: 흐름이 열린 저장소를 향한 강제 삭제(danger)와, 열린 흐름의 앞 통과 재사용을 깨는 리드 가지 커밋(reusebreak —
  verify.reuse_never 에 걸리는 경로를 싣고 검증 중·pass 인 흐름이 있음, 우회는 명령 앞 CODING_JOB_ALLOW_REUSE_BREAK=1)을 막는다. 믿는 스크립트(lead_trusted — 기기 자리 세팅과 훅 인자
  --trusted 의 리드 작업 경로 파일)는 긱과 같게 안을 읽지 않고 감싼 명령(뒤 인자)은 그대로 본다.
  세팅 coding-tools.guard.deletable_remote_branches 에 적은 임시 원격 가지는 'git push --delete' 로 지우게 둔다(lead_deletes).
"""
import hashlib
import json
import os
import re
import tempfile

from guard.libs import danger, flowrules, reusebreak, settings, shell
from libs import codetree, flowlog, sizes
from libs.errors import Stop

EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
SUBAGENT_TOOLS = {"Agent", "Task"}
READ_ONLY_GIT = {"log", "show", "diff", "status", "rev-parse", "ls-files", "ls-tree", "grep", "blame", "cat-file",
                 "merge-base", "describe", "shortlog", "rev-list", "symbolic-ref", "for-each-ref", "show-ref",
                 "help", "version", "var", "check-ignore", "count-objects", "name-rev", "whatchanged", "reflog"}
REVIEW_WRITE_COMMANDS = {"rm", "rmdir", "mv", "cp", "touch", "mkdir", "ln", "chmod", "chown", "truncate", "dd",
                         "install", "patch", "unlink", "rsync", "shred"}


TEMP_ENV = "CODING_TOOLS_GUARD_TEMP_ROOTS"  # 시험용: 시스템 임시 폴더 목록을 이 경로들(':' 로 나눔)로 바꾼다 — 쓰기 허락과 믿기 거절이 함께 바뀐다


def temp_roots():
    given = os.environ.get(TEMP_ENV)
    if given:
        return [os.path.realpath(r) for r in given.split(":") if r]
    roots = ["/tmp", "/private/tmp", "/var/folders", "/private/var/folders", tempfile.gettempdir()]
    if os.environ.get("TMPDIR"):
        roots.append(os.environ["TMPDIR"])
    return [os.path.realpath(r) for r in roots]


def inside(path, root):
    path, root = os.path.realpath(path), os.path.realpath(root)
    return path == root or path.startswith(root.rstrip("/") + "/")


def in_temp(path):
    return any(inside(path, root) for root in temp_roots())


def _target(cwd, raw):
    path = raw if os.path.isabs(raw) else os.path.join(cwd, raw)
    return os.path.realpath(path)


def _special(word):
    return any(word == s or (s.endswith("/") and word.startswith(s)) for s in shell.SPECIAL_TARGETS)


def good_rel(rel):
    """믿는 스크립트 목록의 낱말 — 저장소 꼭대기 기준 상대 경로만(절대 경로·'..'·빈 것은 아니다)."""
    if not isinstance(rel, str) or not rel.strip() or os.path.isabs(rel):
        return False
    parts = rel.replace("\\", "/").split("/")
    return ".." not in parts and os.path.normpath(rel) != "."


def _content(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError:
        return None


DIGEST = re.compile(r"^(?P<rel>.+)#sha256=(?P<hex>[0-9a-f]{64})$")
RELAUNCH = ("리드가 `coding-job pause %s` 뒤 `coding-job resume %s` 로 긱을 다시 띄우면 리드 작업 경로의 지금 지문이 "
            "긱 설정에 실린다")


def split_trusted(words):
    """훅 인자 --trusted 낱말들 → (상대 경로들, {상대 경로: sha256}). '<상대 경로>#sha256=<hex>' 꼴은 지문 낱말이다 — 흐름이 리드
    작업 경로의 그 파일 지문을 맨 경로 낱말과 함께 싣는다(맨 경로를 같이 두는 까닭: 이 꼴을 모르는 옛 판 guard 는 지문 낱말을 없는
    파일로 보고 지나가 옛 판정 그대로 돈다). 믿을 목록은 맨 경로 낱말이다 — 지문 낱말만 있으면 믿지 않는다."""
    rels, digests = [], {}
    for word in words or ():
        found = DIGEST.match(word) if isinstance(word, str) else None
        if found and good_rel(found.group("rel")):
            digests[os.path.normpath(found.group("rel"))] = found.group("hex")
        else:
            rels.append(word)
    return rels, digests


def _sha256(path):
    data = _content(path)
    return hashlib.sha256(data).hexdigest() if data is not None else None


def trusted_scripts(rules, gig, rels, notes=None):
    """(믿는 실제 경로들, 지키는 실제 경로들). 지키는 것 = 긱 작업 경로와 리드 작업 경로의 그 자리(긱이 고치지 못한다).
    지문이 실려 왔으면(split_trusted — 흐름이 열 때·다시 띄울 때 리드 작업 경로의 그 파일 지문을 긱 설정에 싣는다) 그 지문 하나로
    본다: 긱 작업 경로의 그 파일이 링크로 다른 데를 가리키지 않고 지문이 같을 때, 리드 작업 경로의 그 파일(이 기기에 있으면)도
    지문이 같을 때 믿는다 — 다른 기기의 긱(그 기기에 리드 작업 경로가 없다)과 같은 기기의 긱이 같은 길이다.
    지문이 없으면(지문 전에 연 흐름) 옛 판정: 리드 작업 경로의 그 파일, 그리고 긱 작업 경로의 그 파일이 링크가 아니고 리드 것과
    내용이 같을 때 그 파일. 이름만 같은 다른 자리의 사본·바뀐 사본은 믿지 않는다.
    notes(목록)를 주면 믿지 못한 까닭을 (상대 경로, 까닭) 으로 덧붙인다 — 막힌 명령의 까닭 글에 붙인다."""
    rels, digests = split_trusted(rels)
    trusted, protected = set(), set()
    suffix = flowrules.fill(rules["worktree"], lead_worktree="", flow=gig["flow"])
    lead = gig["worktree"][:-len(suffix)] if suffix and gig["worktree"].endswith(suffix) else None
    flow = gig["flow"]
    for rel in rels:
        if not good_rel(rel):
            continue
        rel = os.path.normpath(rel)
        mine = os.path.join(os.path.realpath(gig["worktree"]), rel)
        plain = os.path.realpath(mine) == mine
        protected.add(os.path.realpath(mine))
        theirs = os.path.realpath(os.path.join(lead, rel)) if lead is not None else None
        if theirs is not None:
            protected.add(theirs)
        want = digests.get(rel)
        if want is not None:
            if theirs is not None and _sha256(theirs) == want:
                trusted.add(theirs)
            if plain and _sha256(mine) == want:
                trusted.add(mine)
            elif notes is not None:
                notes.append((rel, "긱 작업 경로의 사본 지문이 긱 설정에 실린 리드 쪽 지문과 다르다(리드 쪽이 흐름 도중 바뀌었으면 "
                                   + RELAUNCH % (flow, flow) + ")"))
            continue
        reference = _content(theirs) if theirs is not None else None
        if reference is None:
            if notes is not None:
                notes.append((rel, "긱 설정에 지문이 없고(지문 전에 연 흐름) 이 기기에 리드 작업 경로의 그 파일이 없어 맞대 볼 수 "
                                   "없다(다른 기기의 긱) — " + RELAUNCH % (flow, flow)))
            continue
        trusted.add(theirs)
        if plain and _content(mine) == reference:
            trusted.add(mine)
    return trusted, protected


def machine_path(entry):
    """세팅 낱말의 경로 — '~/…' 는 이 기기의 홈(HOME)으로 푼다(여러 기기에 물려주는 세팅이 기기마다 맞게). 그 밖은 그대로."""
    if isinstance(entry, str) and entry.startswith("~/"):
        return os.path.join(os.path.expanduser("~"), entry[2:])
    return entry


def machine_problem(entry, worktree):
    """기기 자리 믿는 스크립트 낱말 하나의 문제(없으면 None). 절대 경로나 '~/…'(이 기기의 홈으로 푼다)만. 풀린 실제 경로(링크를
    푼 것)가 같은 저장소의 작업 경로(긱·리드)나 시스템 임시 폴더 안이면 거절 — 긱이 쓸 수 있는 자리의 파일을 믿으면 바꿔치기가
    된다. 저장소 안 스크립트는 프로젝트 설정 몫이다."""
    if not isinstance(entry, str) or not entry.strip():
        return "비지 않은 글이어야 한다"
    path = machine_path(entry)
    if not os.path.isabs(path):
        return "절대 경로나 ~/… 만 받는다(저장소 안 스크립트는 프로젝트 설정 gig.trusted_scripts 에 상대 경로로)"
    real = os.path.realpath(path)
    roots = [worktree] + other_worktrees(worktree)
    if any(inside(real, root) for root in roots):
        return "작업 경로(긱·리드) 안이다 — 저장소 안 스크립트는 프로젝트 설정 gig.trusted_scripts 에"
    if in_temp(real):
        return "시스템 임시 폴더 안이다 — 긱이 쓸 수 있는 자리라 믿지 않는다"
    return None


def machine_trusted(entries, worktree):
    """(믿는 실제 경로들, [{"path","why"}] 거절한 것). 낱말 하나가 틀려도 나머지는 그대로 본다. '~/…' 는 이 기기의 홈으로 푼다."""
    trusted, rejected = [], []
    for entry in entries or ():
        why = machine_problem(entry, worktree)
        if why:
            rejected.append({"path": entry, "why": why})
        elif os.path.realpath(machine_path(entry)) not in trusted:
            trusted.append(os.path.realpath(machine_path(entry)))
    return trusted, rejected


ASKS = "asks.md"  # 규칙 파일 asks.file 의 기본(규칙을 받지 않는 자리에서 쓴다)


def review_files(gig):
    """리뷰 긱이 쓸 수 있는 파일 — 설계 검토 보고와 묻는 글."""
    folder = os.path.join(gig["worktree"], gig["folder"])
    return [os.path.realpath(os.path.join(folder, "plan-review.md")), os.path.realpath(os.path.join(folder, ASKS))]


def path_problem(role, gig, path):
    """긱이 path 에 쓰면 안 되는 까닭(Edit류·셸 쓰기 대상 공통)."""
    folder = os.path.join(gig["worktree"], gig["folder"])
    report = os.path.realpath(os.path.join(folder, "plan-review.md"))
    if role == "review":
        if path not in review_files(gig):
            return "리뷰 긱은 %s 하나만 쓴다(묻는 글은 %s)(지금: %s)" % (report, review_files(gig)[1], path)
        return None
    if path in gig.get("protected", ()):
        return "믿는 스크립트는 고치지 않는다(울타리가 그 안을 보지 않고 실행을 허락하는 파일이다): %s" % path
    if inside(path, os.path.join(gig["worktree"], ".git")):
        return "git 내부 파일은 고치지 않는다: %s" % path
    if inside(path, gig["worktree"]):
        if path == os.path.realpath(os.path.join(folder, "requirements.md")):
            return "requirements.md 는 리드 것이다 — 고치지 않는다(요구가 뒤집히면 리드에게 알린다)"
        if path == report:
            return "plan-review.md 는 리뷰 긱 것이다 — 처리는 plan.md '## 설계 검토 처리'에 적는다"
        return None
    if foreign(gig, path):
        return "작업 긱은 자기 작업 경로(%s) 밖에 쓰지 않는다(리드 자리·다른 긱·홈): %s" % (gig["worktree"], path)
    if in_temp(path):
        return None
    return "작업 긱은 자기 작업 경로(%s) 밖에 쓰지 않는다: %s" % (gig["worktree"], path)


def foreign(gig, path):
    """같은 저장소의 다른 작업 경로(리드·다른 긱)나 Claude 홈 안인가 — 임시 폴더 안이어도 막는다."""
    return any(inside(path, other) for other in other_worktrees(gig["worktree"]) + [home_dir()])


def edit_problem(role, gig, cwd, tool_input):
    raw = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not raw:
        return None
    return path_problem(role, gig, _target(cwd, raw))


def other_worktrees(worktree):
    """같은 저장소의 다른 작업 경로(리드·다른 긱)."""
    done = flowrules.git(worktree, "worktree", "list", "--porcelain")
    paths = [l[len("worktree "):] for l in done.stdout.splitlines() if l.startswith("worktree ")]
    return [p for p in paths if os.path.realpath(p) != os.path.realpath(worktree)]


def home_dir():
    found = os.environ.get("CLAUDE_CONFIG_DIR")
    return found or os.path.join(os.environ.get("HOME", "/"), ".claude")


def _blocked_git(rules, call):
    for item in rules["git_blocked"]:
        if call["sub"] != item["command"]:
            continue
        if call["args"][:1] and call["args"][0] in (item.get("except") or ()):
            continue  # 막는 하위 명령 가운데 읽기만 하는 것(stash list·show)
        args = item.get("args")
        if not args:
            return "git %s 막힘 — %s" % (call["sub"], item["why"])
        for word in call["args"]:
            if word.split("=", 1)[0] in args:
                return "git %s %s 막힘 — %s" % (call["sub"], word, item["why"])
            if word.startswith("-") and not word.startswith("--") and len(word) > 2:
                for ch in word[1:]:
                    if "-" + ch in args:
                        return "git %s %s 막힘 — %s" % (call["sub"], word, item["why"])
    return None


def sets_symbolic_ref(args):
    """git symbolic-ref 의 쓰는 꼴인가 — '<이름> <ref>'(가지 옮기기)·-d|--delete. 읽는 꼴('[-q] [--short] <이름>')은 아니다."""
    pos, i = [], 0
    while i < len(args):
        word = args[i]
        if word in ("-d", "--delete"):
            return True
        if word == "-m":
            i += 2
            continue
        if word == "--":
            pos.extend(args[i + 1:])
            break
        if not word.startswith("-"):
            pos.append(word)
        i += 1
    return len(pos) >= 2


def read_only_git(sub, args):
    if sub == "symbolic-ref":
        return not sets_symbolic_ref(args)
    if sub in READ_ONLY_GIT:
        return True
    if sub == "config":
        return bool({"--get", "--get-all", "--get-regexp", "--list", "-l"} & set(args))
    if sub == "remote":
        return not args or args[0] in ("-v", "show", "get-url")
    if sub == "branch":
        return all(a in ("--show-current", "-a", "-r", "-v", "-vv", "--list", "-l", "--all", "--remotes")
                   or a.startswith("--contains") or a.startswith("--merged") or a.startswith("--format")
                   for a in args)
    if sub == "worktree":
        return args[:1] == ["list"]
    if sub == "stash":
        return args[:1] in (["list"], ["show"])
    if sub == "tag":
        return not args or args[0] in ("-l", "--list")
    return False


def git_dirs(cmd, call):
    """git 이 바꿀 자리들(풀 수 없으면 None 이 든다). -C 는 앞 자리에 이어 푼다."""
    here, extra, redefined = cmd["base"], [], cmd.get("redefined", ())
    for key, value in call["dirs"]:
        if key == "-C":
            here = shell.resolve(value, here, redefined) if here is not None or os.path.isabs(value) else None
        else:
            extra.append(shell.resolve(value, here, redefined) if here is not None or os.path.isabs(value) else None)
    return [here] + extra


def commit_problem(rules, role, gig, args):
    title, why = shell.commit_message(args)
    if why:
        return why
    m = re.match(rules["title"], title)
    if not m or m.group("flow") != gig["flow"]:
        return "커밋 제목은 '%s <단계>: <한 줄>' 꼴이다(지금: %s)" % (gig["flow"], title)
    step = m.group("step")
    found = flowrules.commits(rules, gig["worktree"], gig["flow"], gig["folder"])
    if found is None:
        return "이 브랜치에서 '%s req:' 커밋을 찾지 못했다" % gig["flow"]
    rules = sizes.sized(rules, found)  # 흐름 크기(small·upsized)로 고친 규칙 — 마지막 크기
    steps = flowrules.table(rules)
    if step not in steps:
        return "모르는 단계다: %s (있는 것: %s)%s" % (step, ", ".join(steps), SMALL_SKIPS if rules.get("_size") == "small" else "")
    if steps[step]["by"] not in (role, "gig"):
        return "'%s' 는 %s 의 단계다 — %s 긱은 남기지 않는다" % (step, steps[step]["by"], role)
    seen = [c["step"] for c in found if c["step"]]
    problems = flowrules.chain_problems(rules, seen, step)
    if problems:
        return problems[0]
    todos = flowlog.todo_numbers(rules, m.group("rest"))
    if steps[step].get("todo") and not todos:
        return "'%s' 커밋 제목의 콜론 바로 뒤에 할 일 번호 #N 이 있어야 한다(예: %s %s: #1 #2 …) — 맨 앞에 이어진 #N 만 할 일로 읽는다" % (step, gig["flow"], step)
    for gate in steps[step].get("gates", []):
        why = gate_problem(rules, gig, gate, found, todos)
        if why:
            return why
    if role == "review":
        report = os.path.join(gig["folder"], asks_file(rules) if step == "ask" else "plan-review.md")
        if step == "ask" and only_staged(gig, args, report):
            # 묻는 글만 올린 ask 커밋은 작업 경로에 남은 다른 파일(남이 남긴 추적 안 된 파일 등)로 막지 않는다 — 막히면 리드에게 닿을
            # 길이 없어 멈춤 훅과 서로 막았다. 그 파일은 이 커밋에 실리지 않는다. plan-review 커밋의 깨끗함 판정은 그대로.
            return None
        others = dirty(gig["worktree"], exclude=report)
        if others:
            return ("리뷰 긱의 커밋에는 %s 만 싣는다 — 다른 변경: %s. 네가 만들지 않은 파일이면 지우거나 고치지 말고 %s 에 묻는 글을 "
                    "덧붙여 그 파일만 git add 한 뒤 '%s ask: <한 줄>' 로 커밋하고 멈춘다(리드가 치우게 한다)"
                    % (report, ", ".join(others), os.path.join(gig["folder"], asks_file(rules)), gig["flow"]))
    return None


def dirty(worktree, exclude=None):
    """작업 경로에 남은 변경(추적 안 된 파일 포함, git status --porcelain 의 경로) — exclude 하나는 뺀다."""
    changed = flowrules.git(worktree, "status", "--porcelain", "--untracked-files=all").stdout
    return [l[3:] for l in changed.splitlines() if l.strip() and l[3:].strip('"') != exclude]


COMMIT_MORE = {"-a", "--all", "-i", "--include", "-o", "--only", "--interactive", "-p", "--patch"}


def only_staged(gig, args, rel):
    """이 커밋이 인덱스에 올린 rel 하나만 싣는가 — 인덱스의 바뀜이 rel 뿐이고, 커밋 인자가 더 싣지 않는다(-a·--include·경로 없음)."""
    staged = flowrules.git(gig["worktree"], "diff", "--cached", "--name-only").stdout.split("\n")
    if [x for x in staged if x.strip()] != [rel]:
        return False
    i = 0
    while i < len(args):
        word = args[i]
        if word in ("-m", "--message"):
            i += 2
            continue
        if word == "--" or not word.startswith("-"):
            return False  # 경로를 주면 그 경로의 작업 경로 내용을 싣는다
        if word.startswith("--message=") or (word.startswith("-m") and len(word) > 2):
            i += 1  # 붙여 쓴 글(-m<글>·--message=<글>)
            continue
        key = word.split("=", 1)[0]
        if key in COMMIT_MORE:
            return False
        if re.match(r"^-[a-zA-Z]{2,}$", word):
            flags = word[1:]
            if any(f in flags for f in "aiop"):
                return False
            if flags.endswith("m"):
                i += 2
                continue
        i += 1
    return True


def asks_file(rules):
    return (rules.get("asks") or {}).get("file") or ASKS


def ask_problem(rules, gig):
    """관문 ask-recorded — 묻는 글 파일(흐름 기록 폴더의 asks.md)이 이 커밋에 실렸는가(인덱스에 그 파일의 바뀜이 있다)."""
    rel = os.path.join(gig["folder"], asks_file(rules))
    staged = flowrules.git(gig["worktree"], "diff", "--cached", "--name-only", "--", rel).stdout.strip()
    if not staged:
        return ("관문 ask-recorded: 묻는 글은 %s 에 덧붙여 이 커밋에 싣는다(git add %s) — '%s ask: <한 줄>' 커밋만으로는 남기지 않는다"
                % (rel, rel, gig["flow"]))
    return None


def rebase_exception(rules, role, gig, call):
    """흐름이 건 리베이스가 진행 중일 때 작업 긱에게만 여는 git — 열면 True."""
    if role != "work" or call["sub"] not in ("rebase", "checkout"):
        return False
    args = call["args"]
    if call["sub"] == "rebase":
        ok = args in (["--continue"], ["--abort"])
    else:
        ok = (len(args) >= 3 and args[0] in ("--ours", "--theirs") and args[1] == "--"
              and all(not a.startswith("-") for a in args[2:]))
    return ok and flowrules.flow_rebase(rules, gig) is not None


def rebase_record_problem(rules, gig, found):
    """'<흐름> rebase:' 기록 커밋을 긱이 남길 수 있는가 — 흐름이 건 리베이스의 표지가 있고, 리베이스가 끝났고(진행 중 아님),
    표지의 onto 가 HEAD 의 조상이고, 이 리베이스가 끝난 뒤에 rebase 기록이 아직 없을 때 한 번. '끝난 뒤'는 리베이스가 끝난
    머리(flowrules.rebase_finished — 브랜치 reflog) 뒤 — 앞 리베이스의 기록이 이번에 onto 위로 다시 얹힌 것은 세지 않는다.
    끝난 머리를 모르면(reflog 없음) 옛 기준대로 onto 뒤 전부를 본다."""
    mark = flowrules.marker(rules, gig["worktree"])
    if mark is None:
        return "흐름이 건 리베이스가 없다 — rebase 기록은 리드가 coding-job rebase 로 올렸을 때(부딪혀 네가 풀었을 때)만 남긴다"
    if flowrules.rebase_state(gig["worktree"]) is not None:
        return "리베이스가 아직 진행 중이다 — 충돌을 풀고 git rebase --continue 로 끝까지 간 뒤 rebase 기록을 남긴다"
    if flowrules.git(gig["worktree"], "merge-base", "--is-ancestor", mark["onto"], "HEAD").returncode != 0:
        return "리베이스가 끝나지 않았다(되돌렸다면 기록하지 않고 리드에게 까닭을 알린다)"
    since = flowrules.rebase_finished(gig["worktree"], gig["branch"], mark["onto"])
    if since is None or flowrules.git(gig["worktree"], "merge-base", "--is-ancestor", since, "HEAD").returncode != 0:
        since = mark["onto"]
    after = set(flowrules.git(gig["worktree"], "rev-list", "%s..HEAD" % since).stdout.split())
    if any(c["step"] == "rebase" and c["sha"] in after for c in found):
        return "이 리베이스의 rebase 기록은 이미 있다"
    return None


def gate_problem(rules, gig, gate, found, todos):
    if gate == "ask-recorded":
        return ask_problem(rules, gig)
    if gate == "rebase-done":
        return rebase_record_problem(rules, gig, found)
    if gate == "narrow-checked":
        return narrow_problem(rules, gig)
    if gate == "small-allowed":
        return small_problem(rules, gig, found)
    if gate == "upsized":
        return upsized_problem(rules, gig, found)
    if gate == "plan-outside":
        # 구현이 시작된 흐름(skip_after 단계가 사슬에 있음)은 이 절이 생기기 전에 설계를 냈을 수 있어 보지 않는다
        skip = set((rules.get("plan_outside") or {}).get("skip_after") or [])
        if any(c["step"] in skip for c in found):
            return None
        why = flowrules.outside_problem(rules, gig["worktree"], gig["folder"])
        return "관문 plan-outside: %s" % why if why else None
    if gate in rules["gates"]:
        left, problems = flowrules.unhandled(rules, gig["worktree"], gig["folder"], gate)
        if problems:
            return "관문 %s: %s" % (gate, problems[0])
        if left:
            conf = rules["gates"][gate]
            return "관문 %s: 처리가 없는 지적이 있다 — %s (%s '## %s' 에 '- <번호> · 고침|안 고침 · <근거>')" % (
                gate, ", ".join(left), conf["handling"][0], conf["handling"][1])
        return None
    if gate == "test-first":
        plan = flowrules.todos(rules, gig["worktree"], gig["folder"])
        tested = set(n for c in found if c["step"] == "test" for n in c["todos"])
        for n in todos:
            if n not in plan:
                return "plan.md '## 할 일' 에 %d 번이 없다" % n
            if not plan[n] and n not in tested:
                return "할 일 %d 의 시험 커밋(test: #%d)이 먼저다 — 시험이 필요 없으면 할 일 줄에 'TDD 예외 — <까닭>'" % (n, n)
        return None
    return "모르는 관문이다: %s" % gate


SMALL_SKIPS = " — 작은 흐름(size small)은 설계 검토를 건너뛴다: plan 뒤 바로 test·run"


def small_problem(rules, gig, found):
    """관문 small-allowed(작은 흐름의 done): 흐름이 바꾼 파일(req 앞 바탕과 지금 작업 경로의 차이, 기록 폴더 밖)이 small_forbid 글롭
    (훅 인자 --small-forbid — 설정 size.small_forbid, 없으면 규칙 sizes.small_forbid 기본값)에 걸리면 막는다 — 계약·인터페이스·
    proto·마이그레이션·빌드 설정을 바꾼 흐름은 설계 검토·리뷰어 둘을 거쳐야 한다."""
    globs = (rules.get("sizes") or {}).get("small_forbid") or []
    req = [c["sha"] for c in found if c["step"] == "req"]
    if not globs or not req:
        return None
    base = flowrules.git(gig["worktree"], "rev-parse", "-q", "--verify", req[0] + "^")
    if base.returncode != 0:
        return None
    changed = flowrules.git(gig["worktree"], "diff", "--name-only", base.stdout.strip()).stdout.splitlines()
    folder = gig["folder"].rstrip("/") + "/"
    hit = sizes.forbidden([p for p in changed if p.strip() and not p.startswith(folder)], globs)
    if not hit:
        return None
    return ("관문 small-allowed: 작은 흐름(size small)이 계약·인터페이스·proto·마이그레이션·빌드 설정을 바꿨다(%s) — small 로 마치지 "
            "않는다. %s 에 묻는 글을 덧붙여 '%s ask: …' 로 커밋하고 멈춘다 — 리드에게: coding-job size %s normal 로 올리고 빠진 "
            "설계 검토·둘째 리뷰어를 돌려라"
            % (", ".join(hit[:5]) + (" 외 %d개" % (len(hit) - 5) if len(hit) > 5 else ""),
               os.path.join(gig["folder"], asks_file(rules)), gig["flow"], gig["flow"]))


def upsized_problem(rules, gig, found):
    """관문 upsized(small 을 거쳐 normal 로 올린 흐름의 done): normal 규칙을 다 거쳤나 — 설계 검토(plan-review)가 있고, 그 뒤
    코드 검토(review) 커밋이 있고, 리뷰어 둘의 파일(규칙 records 의 reviewers/…)이 있다. 이미 지난 단계는 돌아가 받는다."""
    steps = [c["step"] for c in found]
    if "plan-review" not in steps:
        return ("관문 upsized: 크기를 normal 로 올린 흐름은 설계 검토(plan-review)를 받아야 done 이다 — 리드가 coding-job review "
                "%s 로 연다(긱은 '%s ask: …' 로 알리고 멈춘다)" % (gig["flow"], gig["flow"]))
    if "review" not in steps[steps.index("plan-review"):]:
        return ("관문 upsized: 크기를 normal 로 올린 흐름은 설계 검토 뒤 코드 검토를 리뷰어 둘로 다시 한다 — "
                "coding-job step review 부터 다시 done")
    missing = [r for r in rules.get("records") or [] if r.startswith("reviewers/")
               and not os.path.isfile(os.path.join(gig["worktree"], gig["folder"], r))]
    if missing:
        return "관문 upsized: 리뷰어 둘의 보고가 없다(%s) — coding-job step review 대로 리뷰어 둘을 돌린다" % ", ".join(missing)
    return None


def narrow_problem(rules, gig):
    """관문 narrow-checked(done): 좁은 검사 증거(coding-job narrow 가 흐름 기록 폴더에 쓴 파일, 규칙 narrow.file)가 있고, 그
    코드 트리가 지금 머리의 코드 트리와 같고, 돌린 검사가 모두 종료 0 이고, 기록 폴더 밖에 커밋 안 된 변경(올린 것·안 올린 것·
    추적 안 된 파일)이 없어야 한다 — 검사 뒤 코드가 이 커밋에 실리는 틈을 막는다(훅은 'git add … && git commit' 의 add 전에 본다).
    고를 검사는 coding-job 이 설정으로 정한다 — 여기는 증거만 본다. 코드 트리는 기록 폴더만 뺀 정의(긱 훅에는 verify.exclude 가
    넘어가지 않는다 — narrow 도 같은 정의로 잰다)."""
    name = (rules.get("narrow") or {}).get("file") or "narrow-check.json"
    rel = os.path.join(gig["folder"], name)
    how = "긱 작업 경로에서 coding-job narrow 를 돌리고 %s 를 함께 커밋한다" % rel
    try:
        with open(os.path.join(gig["worktree"], rel), encoding="utf-8") as f:
            data = json.load(f)
        checks, seen = data["checks"], data["tree"]
        if not isinstance(checks, list):
            raise TypeError(checks)
    except FileNotFoundError:
        return "관문 narrow-checked: 좁은 검사 증거 %s 가 없다 — %s" % (rel, how)
    except (OSError, ValueError, KeyError, TypeError):
        return "관문 narrow-checked: 증거 %s 를 읽지 못했다 — %s" % (rel, how)
    for one in checks:
        if not isinstance(one, dict) or one.get("exit_code") != 0:
            one = one if isinstance(one, dict) else {}
            return ("관문 narrow-checked: 좁은 검사가 실패했다(종료 %s: %s) — 고쳐 커밋한 뒤 다시 %s"
                    % (one.get("exit_code"), " ".join(one.get("run") or []), how))
    rules = dict(rules, exclude=[])
    left = codetree.left_out(rules)
    others = [p for p in dirty(gig["worktree"])
              if not any(p == x or p.startswith(x.rstrip("/") + "/") for x in left)]
    if others:
        return ("관문 narrow-checked: 기록 폴더 밖에 커밋 안 된 변경이 있다(%s) — 코드는 fix 로 먼저 커밋하고 다시 %s"
                % (", ".join(others[:5]), how))
    try:
        now = codetree.tree(gig["worktree"], "HEAD", rules)
    except Stop as stop:
        return "관문 narrow-checked: %s" % stop
    if now != seen:
        return "관문 narrow-checked: 증거의 코드 트리가 지금 머리의 코드 트리와 다르다(검사 뒤 코드가 바뀜) — 다시 %s" % how
    return None


LAUNCHERS = re.compile(r"subprocess|Popen|os\.(system|popen|exec|spawn)|child_process|execSync|spawnSync|execFile"
                       r"|\bsystem\s*\(|\bqx\b|IO\.popen|Open3|\bspawn\s*\(|\bexec\s*\(")


def _code_problem(rules, code):
    """인터프리터 코드가 프로세스를 띄우는 길(subprocess·os.system·child_process…)과 git 을 함께 쓰면 막힌 하위 명령·commit 을 본다.
    파일에 글로 'git commit' 을 적는 코드(띄우는 길 없음)는 지나간다."""
    if code is None or not re.search(r"\bgit\b", code) or not LAUNCHERS.search(code):
        return None
    for item in rules["git_blocked"]:
        if re.search(r"\b%s\b" % re.escape(item["command"]), code):
            return "인터프리터 안에서 git %s 를 부르지 않는다 — %s" % (item["command"], item["why"])
    if re.search(r"\bcommit\b", code):
        return "커밋은 인터프리터가 아니라 git commit -m 으로 한다"
    return None


def _hidden_git(rules, argv):
    """명령 이름을 풀 수 없고(변수·명령 치환) 뒤에 막힌 git 하위 명령이나 commit 이 있으면 막는다."""
    if not argv or not ("$" in argv[0] or "`" in argv[0]):
        return None
    words = set(argv[1:])
    hit = [i["command"] for i in rules["git_blocked"] if i["command"] in words] + (["commit"] if "commit" in words else [])
    if hit:
        return "명령 이름을 풀 수 없다(%s) — git 을 그대로 쓴다(%s)" % (argv[0], hit[0])
    return None


def _unresolvable(word):
    return ("쓰기 대상을 풀 수 없다(%s) — 변수·명령 치환·xargs 없이 경로를 그대로 쓰고, 기준 자리는 cd <경로> 로 분명히 한다"
            % word.replace(shell.XARGS + "remote", "원격 자리").replace(shell.XARGS, "xargs 로 넘긴 인자"))


def _write_problem(role, gig, cmd):
    head = os.path.basename(cmd["argv"][0]) if cmd["argv"] else ""
    if role == "review":
        if head in REVIEW_WRITE_COMMANDS:
            return "리뷰 긱은 파일을 만들거나 지우지 않는다(%s) — plan-review.md 하나만 쓴다" % head
        if head in ("sed", "perl") and any(re.match(r"^-[a-zA-Z]*i", a) for a in cmd["argv"][1:]):
            return "리뷰 긱은 파일을 고치지 않는다(%s -i)" % head
    for word in shell.write_targets(cmd):
        if _special(word):
            continue
        path = shell.resolve(word, cmd["base"], cmd.get("redefined", ()))
        if path is None:
            if role == "review":
                return "리뷰 긱은 plan-review.md 밖에 쓰지 않는다(%s)" % word
            return _unresolvable(word)
        if role == "review" and cmd["redirects"] and word in [t for _, t in cmd["redirects"]]:
            if path not in review_files(gig):
                return "리뷰 긱은 plan-review.md(묻는 글은 asks.md) 밖에 쓰지 않는다(> %s)" % word
            continue
        why = path_problem(role, gig, path)
        if why:
            return why
    return None


def _review_add(gig, cmd, call):
    allowed = review_files(gig)
    for word in call["args"]:
        if word.startswith("-"):
            if word in ("-A", "--all", "-u", "--update"):
                return "리뷰 긱은 plan-review.md 만 싣는다(git add %s)" % word
            continue
        path = shell.resolve(word, cmd["base"], cmd.get("redefined", ()))
        if path not in allowed:
            return "리뷰 긱은 plan-review.md(묻는 글은 asks.md)만 싣는다(git add %s)" % word
    return None


def _git_problem(rules, role, gig, cmd, call):
    if call["alias"]:
        return "git -c alias.* 는 쓰지 않는다 — 하위 명령을 그대로 쓴다"
    sub = call["sub"]
    if sub is None:
        return None
    if "$" in sub or "`" in sub:
        return "git 하위 명령을 풀 수 없다(%s) — 하위 명령을 그대로 쓴다" % sub
    forced = danger.forced_git(call)
    if forced:
        return "%s 막힘 — %s" % (forced, danger.MESSAGE)
    why = _blocked_git(rules, call)
    if why and rebase_exception(rules, role, gig, call):
        why = None  # 기준 자리 판정(아래)은 그대로 — 다른 작업 경로의 리베이스는 막힌다
    if why and not (sub == "worktree" and call["args"][:1] == ["list"]):
        return why
    dirs = git_dirs(cmd, call)
    if not read_only_git(sub, call["args"]):
        for d in dirs:
            if d is None:
                return "git %s 의 기준 자리를 풀 수 없다(셸 변수 cd·-C 등) — 경로를 그대로 쓴다" % sub
            if not inside(d, gig["worktree"]) and (foreign(gig, d) or not in_temp(d)):
                return "다른 작업 경로의 git 을 바꾸지 않는다(git %s @ %s)" % (sub, d)
    ours = any(d is not None and inside(d, gig["worktree"]) for d in dirs)
    if sub == "symbolic-ref" and ours and sets_symbolic_ref(call["args"]):
        # checkout·switch·update-ref 는 git_blocked 로 막힌다 — HEAD 를 직접 다른 가지로 돌리는 이 꼴도 긱 가지를 벗어난다
        return "git symbolic-ref 로 HEAD 를 바꾸지 않는다 — 긱은 제 가지(%s)에서만 일한다" % gig["branch"]
    if sub in ("clone", "init"):
        here = dirs[0]
        pos = shell._positionals(call["args"], {"-b", "--branch", "-o", "--origin", "--depth", "--template",
                                                 "--separate-git-dir", "-c", "--config", "--reference"})
        targets = pos[1:2] if sub == "clone" else pos[:1]
        for word in targets:
            path = shell.resolve(word, here, cmd.get("redefined", ()))
            if path is None:
                return _unresolvable(word)
            why = path_problem(role, gig, path)
            if why:
                return why
    if role == "review" and sub == "add":
        why = _review_add(gig, cmd, call)
        if why:
            return why
    if sub == "commit" and ours:
        return commit_problem(rules, role, gig, call["args"])
    return None


def bash_problem(rules, role, gig, cwd, command):
    try:
        commands = shell.parse(command, cwd, trusted=gig.get("trusted") or None)
    except shell.Unreadable as error:
        return "명령을 읽지 못했다(%s) — 따옴표를 맞추거나 나눠 다시 쓴다" % error
    for cmd in commands:
        if cmd["unknown"]:
            return "%s — 명령을 그대로 쓴다" % cmd["unknown"][0]
        why = _code_problem(rules, cmd["code"])
        if why:
            return why
        why = _hidden_git(rules, cmd["argv"])
        if why:
            return why
        rm = danger.forced_rm(cmd, skip=gig["worktree"], rules=rules)
        if rm:
            return "%s 막힘 — %s" % (rm, danger.MESSAGE)
        why = _write_problem(role, gig, cmd)
        if why:
            return why
        call = shell.git_call(cmd["argv"], cmd["env"])
        if call is not None:
            why = _git_problem(rules, role, gig, cmd, call)
            if why:
                return why
    return None


def subagent_table(rules):
    """역할 표 한 줄 — 'reviewer=opus, runner=sonnet, finder=sonnet'(규칙 subagents.roles 의 차례)."""
    return ", ".join("%s=%s" % (name, role["model"]) for name, role in rules["subagents"]["roles"].items())


def subagent_problem(rules, tool_input):
    """긱의 하위 에이전트 부름 — subagent_type 이 역할 표(규칙 subagents.roles)에 없거나 model 이 표의 값과 다르면(앞뒤 빈칸·대소문자
    무시, 빈 값·fable 포함) 막을 까닭. 모든 세션의 공통 판정(빈 model·fable)은 agents command-rules 의 내장 판정 subagent-model 이
    정본이다 — 여기서는 긱 역할만 본다(표의 모델이 opus·sonnet 이라 빈 값·fable 은 여기서도 지나가지 못한다)."""
    roles = rules["subagents"]["roles"]
    kind = tool_input.get("subagent_type")
    kind = kind.strip() if isinstance(kind, str) else ""
    model = tool_input.get("model")
    model = model.strip() if isinstance(model, str) else ""
    table = subagent_table(rules)
    if kind not in roles:
        return ("긱의 하위 에이전트는 역할 표의 subagent_type 과 그 model 로 부른다 — 표: %s(지금: subagent_type %s)"
                % (table, kind or "없음"))
    want = roles[kind]["model"]
    if model.lower() != want.lower():
        fable = " — fable 은 긱에서 쓰지 않는다(역할 표는 플러그인이 정한다)" if re.search("fable", model, re.I) else ""
        return ("긱의 하위 에이전트 %s 는 model %s 로 부른다 — 표: %s(지금: model %s)%s"
                % (kind, want, table, model or "없음", fable))
    return None


def judge(rules, role, payload, trusted=None, machine=None, anchor=None):
    """trusted: 믿는 스크립트 목록(저장소 꼭대기 기준 상대 경로), machine: 기기 자리의 믿는 스크립트(세팅의 절대 경로 낱말 그대로)
    — 둘 다 작업 긱에만 쓴다(리뷰 긱은 지금 규칙 그대로). anchor: 띄울 때의 표지(긱 작업 경로) — 긱은 이것으로 정하고(cwd 와
    무관), cwd 는 상대 경로·기준 자리를 푸는 데만 쓴다(flowrules.session_gig)."""
    cwd = payload.get("cwd") or os.getcwd()
    gig, why = flowrules.session_gig(rules, cwd, anchor)
    if why:
        return why
    if gig is None:
        return None
    notes = []
    if role == "work" and (trusted or machine):
        mine, protected = trusted_scripts(rules, gig, trusted, notes)
        extra, _ = machine_trusted(machine, gig["worktree"])
        gig["trusted"], gig["protected"] = mine | set(extra), protected | set(extra)
    tool = payload.get("tool_name") or ""
    data = payload.get("tool_input") or {}
    if tool == "AskUserQuestion":
        me = flowrules.fill(rules["names"][role], lead=gig["lead"], flow=gig["flow"])
        return ("긱(%s)은 사용자에게 묻지 않는다 — 막히면 흐름 기록 폴더의 %s 에 묻는 글을 덧붙여 '%s ask: <한 줄>' 로 커밋하고 "
                "멈춘다(리드 쪽 지켜보기가 리드 %s 에게 알린다)" % (me, os.path.join(gig["folder"], asks_file(rules)),
                                                          gig["flow"], gig["lead"]))
    if tool in SUBAGENT_TOOLS:
        return subagent_problem(rules, data)
    if tool in EDIT_TOOLS:
        return edit_problem(role, gig, cwd, data)
    if tool == "Bash":
        command = data.get("command") or ""
        return _with_notes(bash_problem(rules, role, gig, cwd, command), notes, command)
    return None


def _with_notes(reason, notes, command):
    """막힌 Bash 의 까닭에 믿는 스크립트를 믿지 못한 까닭을 붙인다 — 그 스크립트(파일 이름)가 명령에 든 것만."""
    if not reason:
        return reason
    said = ["믿는 스크립트 %s 를 믿지 못했다: %s" % (rel, why) for rel, why in notes if os.path.basename(rel) in command]
    return " — ".join([reason] + said)


# ── 리드 ─────────────────────────────────────────────────────────────

def lead_trusted(cwd, rels=None, machine=None):
    """리드 훅이 안을 보지 않는 스크립트의 실제 경로 모음 — 긱과 같은 믿기 판정 한 벌.
    machine: 세팅 coding-tools.guard.trusted_scripts 낱말(machine_trusted 로 거름 — '~/…' 풀기·작업 경로·임시 폴더 거절이 같다).
    rels: 훅 인자 --trusted(저장소 꼭대기 기준 상대 경로, 프로젝트 설정 gig.trusted_scripts 와 같은 목록) — 리드에게는 자기
    작업 경로의 파일이라 그 파일 자체를 믿는다(지문 견주기는 리드 쪽 원본에 긱 사본을 대는 긱 몫)."""
    root = flowrules.top(cwd) if os.path.isdir(cwd) else None
    found, _ = machine_trusted(machine, root or cwd)
    trusted = set(found)
    plain, _ = split_trusted(rels)
    for rel in plain:
        if root is not None and good_rel(rel):
            trusted.add(os.path.realpath(os.path.join(root, os.path.normpath(rel))))
    return trusted


def lead_deletes(cmd, commands, call, dirs, cwd, deletable):
    """세팅이 허락한 임시 원격 가지만 지우는 push 인가. deletable: 허락 목록을 주는 함수(막힐 명령일 때만 부른다) 또는 None.
    허락은 세션이 선 저장소(cwd 의 본 저장소)의 것이라 다른 저장소를 향하면 아니다. xargs 가 낀 명령 글도 아니다 — 'xargs -I <낱말>
    sh -c …' 는 읽은 글과 도는 글이 다르다."""
    if deletable is None or call["sub"] != "push" or not danger.plain_git(cmd) or any(c.get("xargs") for c in commands):
        return False
    home = settings.main_repo(cwd)
    if home is None or any(d is None or settings.main_repo(d) != home for d in dirs):
        return False
    return danger.forced_git(call, deletable()) is None


def judge_lead(rules, payload, rels=None, machine=None, deletable=None):
    """리드(긱이 아닌 세션)의 Bash — 흐름이 열린 저장소를 향한 강제 삭제와 열린 흐름의 앞 통과 재사용을 깨는 커밋(reusebreak)을
    막는다. 읽지 못한 명령은 지나간다.
    믿는 스크립트(lead_trusted)는 안을 읽지 않고, 감싼 명령(뒤 인자)은 그대로 본다 — 긱 울타리와 같은 원칙.
    디스크에 있던 스크립트 파일 본문의 명령('in_file')은 보지 않는다 — 리드가 쓴 명령 글이 아니다(agents rm-bare-var 와 같은
    기준, 같은 명령에 쓴 -c·heredoc·만든 파일·감싼 인자는 계속 본다).
    deletable: 지워도 되는 원격 가지 목록을 주는 함수(lead_deletes — cli 가 세팅을 읽는다)."""
    cwd = payload.get("cwd") or os.getcwd()
    if (payload.get("tool_name") or "") != "Bash" or flowrules.session_gig(rules, cwd)[0] is not None:
        return None  # 긱 세션(시작한 자리나 cwd 가 긱 작업 경로) — 긱 훅이 판정한다
    trusted = lead_trusted(cwd, rels, machine) if (rels or machine) else None
    try:
        commands = shell.parse((payload.get("tool_input") or {}).get("command") or "", cwd, trusted=trusted or None)
    except shell.Unreadable:
        return None
    for cmd in commands:
        if cmd.get("in_file"):
            continue
        call = shell.git_call(cmd["argv"], cmd["env"])
        forced = danger.forced_git(call) if call else None
        if forced:
            dirs = git_dirs(cmd, call)
            if (any(d is None for d in dirs) or any(danger.flow_repo(d, rules) for d in dirs)) \
                    and not lead_deletes(cmd, commands, call, dirs, cwd, deletable):
                return "%s 막힘 — %s" % (forced, danger.MESSAGE)
        broke = reusebreak.problem(rules, cmd, call, git_dirs(cmd, call)[0]) if call else None
        if broke:
            return broke
        rm = danger.forced_rm(cmd, rules=rules)
        if rm:
            return "%s 막힘 — %s" % (rm, danger.MESSAGE)
        if shell.recursive_rm(cmd) and danger.flow_repo(cmd["base"] or cwd, rules):
            for word in shell.write_targets(cmd):
                if shell.resolve(word, cmd["base"], cmd.get("redefined", ())) is None:
                    return "rm -r %s — 대상을 풀 수 없다 막힘 — %s" % (word, danger.MESSAGE)
    return None
