"""리베이스 뒤 앞 통과 재사용 — 바탕만 바뀌어 코드 트리가 달라졌을 때 앞서 통과한 검증을 다시 돌지 않고 그 기록을 다시 쓸지 가린다.

판정(decide)은 git 만 본다(검증 기록·설정 파일은 모른다 — 제외 글롭은 부르는 쪽이 설정 verify.reuse_never 에서 넘긴다).
들 조건(모두):
  - 앞 pass 가 검증 없이 넘긴 것이 아니고, 그 앞 check 본문의 '커밋: <sha>'(검증한 커밋 O)를 읽을 수 있고, O 의 코드 트리가 pass 가 본
    코드 트리와 같다.
  - O 쪽 바탕 Bo(O 이력의 제 req 의 부모)에서 지금 바탕 Bn(지금 제 req 의 부모)까지 바뀐 코드 파일(N)이, 흐름이 바꾼 코드 파일
    (Bo..O 와 Bn..HEAD)과 하나도 겹치지 않는다. 단 겹친 파일이 모두 겹침 허용 글롭(overlap_ok — 설정 verify.reuse_overlap_ok,
    검증이 그 파일 내용에 기대지 않는다고 저장소가 보증하는 경로)에 걸리면 겹침으로 치지 않고 근거의 overlap_ok 에 적는다 — 그
    겹침을 넘길지는 부르는 쪽이 합친 트리에서 가벼운 검사(verify.reuse_overlap_check)를 돌려 정한다(여기서는 git 만 본다).
  - O 에서 지금 머리까지 바뀐 코드 파일이 모두 N 안이다 — 곧 지금 코드 트리 = 검증한 트리 + 겹치지 않는 바탕 변경(흐름 쪽 내용은 같다).
  - 바탕 변경(기록 폴더까지 모든 경로)에 제외 글롭에 걸리는 경로가 없다(공용 빌드 설정·잠금 파일·공용 libs·계약·검사 스크립트처럼
    겹치지 않아도 영향을 주는 것).
  - 흐름 변경 가운데 제외 글롭에 걸리는 경로(흐름 쪽 계약)가 있으면, 그 파일이 내놓는 이름을 읽을 수 있는 꼴이고(java·ts/js·py —
    contract_names) 바탕이 바꾼 코드 파일 어디에도 그 이름이 낱말로 없다(바탕 변경이 그 계약을 쓰는 자리를 건드리지 않았다).
    읽지 못하는 꼴(빌드 설정·잠금 파일·proto·kt 등)은 지금처럼 재사용하지 않는다.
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


def decide(worktree, rules, flow, folder, passed, checked, head, new_base, never, unverified, at=None, overlap_ok=()):
    """(근거 dict 또는 None, 못 든 까닭 또는 None). passed·checked: 앞 pass 와 그 앞 check 커밋(지금 가지의 것), head: 지금 머리,
    new_base: 지금 제 req 의 부모, never: 제외 글롭, unverified: 검증 없이 넘긴 pass 의 표시 글, overlap_ok: 겹침 허용 글롭
    (비면 겹치면 늘 못 든다). 근거의 overlap_ok 는 허용 글롭으로 넘긴 겹침 '경로(글롭)' 목록(없으면 [])."""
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
    allowed = set(p for p in overlap if matches(p, overlap_ok))
    if overlap - allowed:
        return None, "바탕 변경과 흐름 변경이 겹친다: %s" % _shown(overlap - allowed)
    outside = _code(rules, since) - base_code
    if outside:
        return None, "검증한 뒤 흐름 쪽 코드가 바뀌었다: %s" % _shown(outside)
    hit = sorted("%s(%s)" % (p, matches(p, never)) for p in base_all if matches(p, never))
    if hit:
        return None, "재사용 제외 경로(verify.reuse_never)에 걸린다: %s" % _shown(hit)
    contracts = sorted(p for p in flow_code if matches(p, never))
    why = _contracts_unused(worktree, contracts, never, base_code, new_base, head, at)
    if why:
        return None, why
    return {"pass": passed, "tree": old_tree, "commit": verified, "base_old": old_base, "base_new": new_base,
            "files": len(base_code), "contracts": contracts,
            "overlap_ok": sorted("%s(%s)" % (p, matches(p, overlap_ok)) for p in allowed)}, None


# ── 흐름 쪽 계약을 바탕 변경이 쓰는가 ─────────────────────────
# 흐름이 바꾼 제외 글롭 경로(계약)는, 그 파일이 밖에 내놓는 이름을 글에서 확실히 읽을 수 있는 꼴일 때만 좁혀 본다 — 바탕이
# 바꾼 코드 파일(지금 머리의 내용) 가운데 그 이름을 낱말로 담은 것이 하나라도 있으면 쓰는 자리로 보고 재검증, 없으면 재사용.
# 언어마다 import 문을 풀지 않는다: 계약을 쓰려면 그 이름(타입·내보낸 이름·모듈 이름)을 글에 적어야 하니 낱말 맞춤이 import·
# 같은 패키지 사용·완전한 이름을 다 덮고, 더 잡는 쪽(재검증)으로만 틀린다. 이름을 확실히 못 읽는 꼴은 지금처럼 재검증.
JS = (".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs")
WORD = r"[A-Za-z_$][\w$]*"
JAVA_TYPE = re.compile(r"\b(?:class|interface|enum|record)\s+(%s)" % WORD)
JS_DECL = re.compile(r"\bexport\s+(?:default\s+)?(?:declare\s+)?(?:abstract\s+)?(?:async\s+)?"
                     r"(?:const|let|var|function\s*\*?|class|interface|type|enum|namespace|module)\s+(%s)" % WORD)
JS_LIST = re.compile(r"\bexport\s+(?:type\s+)?\{([^}]*)\}")
JS_STAR_AS = re.compile(r"\bexport\s+\*\s+as\s+(%s)" % WORD)
JS_UNKNOWN = re.compile(r"\bexport\s+\*\s+from\b|\bexport\s*=|\bmodule\.exports\b|\bexports\.|\bdeclare\s+global\b")
PY_DECL = re.compile(r"^(?:async\s+def|def|class)\s+(\w+)|^([A-Za-z_]\w*)\s*(?::[^=\n]*)?=(?!=)", re.M)
PY_STAR = re.compile(r"^\s*from\s+\S+\s+import\s+\*", re.M)


def _stem(path):
    """파일 이름에서 확장자를 뗀 것. index·__init__ 은 폴더로 불러 쓰니 그 폴더 이름."""
    parts = path.split("/")
    name = parts[-1].split(".", 1)[0]
    if name in ("index", "__init__") and len(parts) > 1:
        return parts[-2]
    return name


def contract_names(path, texts, never):
    """계약 파일 하나가 밖에 내놓는 이름들(set) — texts 는 그 파일의 판들(바탕 쪽·지금 머리 쪽, 없는 판은 빼고).
    파일 이름·글롭에 걸린 폴더 마디·꼴마다 선언한 이름. 이름을 확실히 못 읽는 꼴이면 None(재검증)."""
    dirs = path.split("/")[:-1]
    names = {_stem(path)} | {d for d in dirs if matches(d, never)}
    if path.endswith(".java"):
        if _stem(path) in ("package-info", "module-info"):
            return None  # 패키지·모듈 전체에 걸린다
        for text in texts:
            names |= set(JAVA_TYPE.findall(text))
    elif path.endswith(JS):
        for text in texts:
            if JS_UNKNOWN.search(text) or "export" not in text:
                return None  # 남의 이름을 다시 내놓음·CommonJS·전역 선언
            names |= set(JS_DECL.findall(text)) | set(JS_STAR_AS.findall(text))
            for group in JS_LIST.findall(text):
                for item in group.split(","):
                    names |= set(re.findall(WORD, re.sub(r"^\s*type\s+", "", item)))
            names.discard("as")
    elif path.endswith(".py"):
        for text in texts:
            if PY_STAR.search(text):
                return None
            for decl, assign in PY_DECL.findall(text):
                names.add(decl or assign)
    else:
        return None
    return set(n for n in names if n)


def _show(worktree, rev, path, at):
    done = git(worktree, "show", "%s:%s" % (rev, path), at=at)
    return done.stdout if done.returncode == 0 else None


def _contracts_unused(worktree, contracts, never, base_code, new_base, head, at):
    """흐름 쪽 계약을 바탕 변경이 쓰지 않으면 None, 쓰거나 가릴 수 없으면 못 든 까닭 한 줄."""
    if not contracts:
        return None
    names = set()
    unknown = []
    for path in contracts:
        texts = [t for t in (_show(worktree, rev, path, at) for rev in (new_base, head)) if t is not None]
        found = contract_names(path, texts, never) if texts else None
        if found is None:
            unknown.append("%s(%s)" % (path, matches(path, never)))
        else:
            names |= found
    if unknown:
        return "재사용 제외 경로(verify.reuse_never)에 걸린다: %s" % _shown(unknown)
    if not base_code:
        return None
    argv = ["grep", "-z", "-l", "-w", "-F"]
    for name in sorted(names):
        argv += ["-e", name]
    done = git(worktree, *(argv + [head, "--"]), at=at)
    if done.returncode not in (0, 1):
        return "흐름 쪽 계약을 바탕 변경이 쓰는지 보지 못했다(git grep 실패) — 재사용 제외 경로(verify.reuse_never)"
    prefix = head + ":"
    users = set(p[len(prefix):] for p in done.stdout.split("\0") if p.startswith(prefix)) & base_code
    if users:
        return ("흐름이 바꾼 계약(verify.reuse_never) %s 을 바탕 변경이 쓴다: %s"
                % (_shown(contracts), _shown(users)))
    return None


def line(found):
    """check·pass 본문·알림에 남길 근거 한 줄."""
    return "%s: 앞 통과 %s, 바탕 변경 %d파일 겹침 없음" % (REUSE_LINE, found["pass"][:12], found["files"])


def body(found, tree, head):
    """재사용 check·pass 본문 — 코드 트리·커밋(다음 재사용의 근원)과 근거."""
    text = ("코드 트리: %s\n커밋: %s\n%s\n앞 코드 트리: %s\n검증한 커밋: %s\n바탕: %s → %s"
            % (tree, head, line(found), found["tree"], found["commit"], found["base_old"], found["base_new"]))
    if found.get("contracts"):
        text += "\n흐름 쪽 계약: %s — 바탕 변경이 쓰지 않음" % _shown(found["contracts"])
    if found.get("overlap_ok"):
        text += "\n" + overlap_line(found)
    return text


def overlap_line(found):
    """허용 글롭으로 넘긴 겹침과 합친 트리에서 돌린 가벼운 검사의 결과 한 줄."""
    checks = found.get("overlap_checks") or []
    ran = "; ".join("%s 종료 %d(%d초)" % (" ".join(c["run"]), c["exit_code"], c["seconds"]) for c in checks)
    return ("겹침 넘김(verify.reuse_overlap_ok): %s — 검증이 그 파일 내용에 기대지 않는다고 저장소가 보증한 경로, "
            "합친 트리 가벼운 검사(verify.reuse_overlap_check) %d개 통과: %s"
            % (", ".join(found["overlap_ok"]), len(checks), ran))
