"""흐름 기록의 뿌리 — 커밋되는 기록 폴더·커밋 안 되는 .local·검증 기록·프로젝트 설정 파일이 모두 그 아래에 놓이는 자리.

기본 뿌리는 규칙 파일(coding-job.json)의 folder 앞부분(`.agents/coding-jobs`). 쓰는 프로젝트가 스튜디오 세팅 파일의 이 패키지 칸
`coding-tools.coding-job.records` 로 바꾼다(플러그인은 프로젝트를 모른다 — 세팅으로 풀리는 것은 세팅으로):
    {"coding-tools": {"coding-job": {"records": {"default": ".agents/coding-jobs", "by_lead": {"<리드>": "<하위 폴더>/.agents/coding-jobs"}}}}}
뿌리는 저장소 꼭대기 기준 상대 경로만(절대 경로·'..'·빈 글은 거절). 칸이 없으면 지금과 같다.
옛 칸 `tools.coding-job.records`(플러그인 이름이 tools 이던 때)는 0.9.0 한 판만 읽었고 0.9.1 에
걷었다 — 읽지 않고, 남아 있으면 NOTICES 에 옮기라는 한 줄만 둔다(coding-job 은 결과의 notices 로 낸다). 긱 환경의 뿌리는 새 이름
GIG_ENV 하나다.
뿌리를 세팅에서 읽는 것은 흐름을 열 때(open — record 의 records 칸에 박는다)와 열린 흐름을 찾을 때(그 리드의 뿌리와 기본 뿌리를 둘 다
훑는다)뿐이다. 그 뒤 명령·훅·지켜보기는 record 에 박힌 뿌리(rooted)를 쓴다 — 다른 기기의 긱(그 기기 세팅과 어긋날 수 있다)과
세팅을 바꾼 뒤의 열린 흐름이 깨지지 않게. record 에 records 칸이 없는 옛 흐름은 규칙 파일의 자리.

세팅 파일 찾는 차례(스튜디오 패키지마다 같은 약속 — guard 의 libs/settings.py 와 같은 꼴, 코드를 나눠 쓰지는 않는다):
  1. 환경 변수 STUDIO_SETTINGS — 준 경로에 파일이 없으면 다음으로 넘어가지 않는다(칸 없음과 같다).
  2. 지금 자리가 든 git 저장소의 본 저장소 자리 아래 `.claude/studio.local.json`.
이 플러그인의 공용 자리 — coding-job 과 guard 가 같이 쓴다(패키지를 모른다).
"""
import json
import os
import subprocess

from libs import paths
from libs.errors import Stop

ENV = "STUDIO_SETTINGS"
RELATIVE = os.path.join(".claude", "studio.local.json")
KEYS = ("coding-tools", "coding-job", "records")
WHERE = ".".join(KEYS)
OLD_KEYS = ("tools", "coding-job", "records")  # 옛 칸 — 읽지 않는다, 남아 있으면 알리기만
OLD_WHERE = ".".join(OLD_KEYS)
LEFT = "세팅 %s 는 옛 칸이라 읽지 않는다 — %s 로 옮기고 옛 칸을 지운다" % (OLD_WHERE, WHERE)
NOTICES = []  # 이 명령이 낼 알림(같은 글은 한 번)
GIG_ENV = "CODING_TOOLS_CODING_JOB_RECORDS"  # 긱 세션 환경 — 흐름이 박은 뿌리(긱 쪽 coding-job 명령이 세팅 대신 읽는다)


def gig_env(root):
    """긱 설정의 env 칸에 박을 뿌리."""
    return {GIG_ENV: root}


def gig_root():
    """긱 환경의 뿌리 또는 None."""
    return os.environ.get(GIG_ENV)


def default(rules):
    """규칙 파일의 기본 뿌리(folder 의 자리 표시 앞부분 — 뿌리를 바꾼 규칙이면 바꾸기 전 규칙의 것)."""
    return base(rules)["folder"].split("{")[0].rstrip("/")


def base(rules):
    """뿌리를 바꾸기 전 규칙(rooted 가 _base 에 둔다)."""
    return rules.get("_base") or rules


def root_of(rules):
    """이 규칙의 뿌리(바꾸지 않았으면 기본)."""
    return rules["folder"].split("{")[0].rstrip("/")


def problem(root):
    """뿌리 글 하나의 문제(없으면 None) — 저장소 꼭대기 기준 상대 경로만. 글롭 글자(*?[)와 ':' 로 시작하는 글(git pathspec
    마법)도 거절한다 — 이 글들은 코드 트리를 잴 때 git 에 경로로 건네져(libs/codetree.py) 꼴로 먹으면 트리가 빈다."""
    if not isinstance(root, str) or not root.strip():
        return "비지 않은 글이어야 한다"
    if os.path.isabs(root) or root.startswith("~"):
        return "저장소 꼭대기 기준 상대 경로만 받는다(절대 경로 안 됨)"
    if any(c in root for c in "*?[") or root.startswith(":"):
        return "글롭 글자(*?[)·':' 로 시작하는 pathspec 꼴은 안 된다(경로 그대로만)"
    parts = root.replace("\\", "/").split("/")
    if ".." in parts or os.path.normpath(root) in (".", ""):
        return "'..'·'.' 은 안 된다"
    return None


def clean(root):
    return os.path.normpath(root).replace("\\", "/").strip("/")


def _main_repo(cwd):
    try:
        done = subprocess.run(["git", "-C", cwd, "rev-parse", "--path-format=absolute", "--git-common-dir"],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    except OSError:
        return None
    if done.returncode != 0 or not done.stdout.strip():
        return None
    return os.path.dirname(done.stdout.strip().rstrip("/"))


def _find(cwd):
    given = os.environ.get(ENV)
    if given:
        path = os.path.abspath(os.path.expanduser(given))
        return path if os.path.isfile(path) else None
    root = _main_repo(cwd) if cwd and os.path.isdir(cwd) else None
    path = os.path.join(root, RELATIVE) if root else None
    return path if path and os.path.isfile(path) else None


def section(cwd):
    """세팅의 records 칸 → {"default": 뿌리 또는 None, "by_lead": {리드: 뿌리}}. 없으면 빈 것. 꼴이 틀리면 멈춘다."""
    path = _find(cwd)
    out = {"default": None, "by_lead": {}}
    if path is None:
        return out
    try:
        with open(path, encoding="utf-8") as f:
            value = json.load(f)
    except (OSError, ValueError) as error:
        raise Stop("세팅 파일을 읽지 못했다: %s (%s)" % (path, error))
    data = value
    value = _dig(data, KEYS, path)
    try:
        left = _dig(data, OLD_KEYS, path) is not None
    except Stop:
        left = False  # 옛 칸의 꼴이 깨졌으면 없는 것으로(읽지 않는 칸이다)
    if left:
        _notice(LEFT)
    if value is None:
        return out
    if not isinstance(value, dict):
        raise Stop("세팅 파일 %s 의 %s 는 {\"default\": …, \"by_lead\": {…}} 객체다" % (path, WHERE))
    unknown = sorted(set(value) - {"default", "by_lead"})
    if unknown:
        raise Stop("세팅 파일 %s 의 %s 에 모르는 열쇠: %s" % (path, WHERE, ", ".join(unknown)))
    if value.get("default") is not None:
        why = problem(value["default"])
        if why:
            raise Stop("세팅 %s.default — %s: %r" % (WHERE, why, value["default"]))
        out["default"] = clean(value["default"])
    by_lead = value.get("by_lead") or {}
    if not isinstance(by_lead, dict):
        raise Stop("세팅 %s.by_lead 는 {리드: 뿌리} 객체다" % WHERE)
    for lead, root in by_lead.items():
        why = problem(root)
        if why:
            raise Stop("세팅 %s.by_lead.%s — %s: %r" % (WHERE, lead, why, root))
        out["by_lead"][lead] = clean(root)
    return out


def _dig(data, keys, path):
    """keys 를 따라 내려간 값(없으면 None). 가는 길이 JSON 객체가 아니면 멈춘다."""
    value = data
    for key in keys:
        if not isinstance(value, dict):
            raise Stop("세팅 파일 %s 의 %s 까지가 JSON 객체가 아니다" % (path, ".".join(keys)))
        if key not in value:
            return None
        value = value[key]
    return value


def _notice(text):
    if text not in NOTICES:
        NOTICES.append(text)


def root_for(rules, cwd, lead):
    """그 리드가 새 흐름을 열 뿌리 — 세팅의 by_lead → default → 규칙 파일의 기본."""
    got = section(cwd)
    return got["by_lead"].get(lead) or got["default"] or default(rules)


SETTINGS_ENV = "CODING_TOOLS_CODING_JOB_SETTINGS"  # 흐름 설정 파일을 통째로 가리키는 환경 변수(찾는 차례의 처음)


def settings_paths(rules, lead_worktree, lead, root=None):
    """흐름 설정 찾는 차례: 환경 변수 SETTINGS_ENV → 리드 파일 <리드 작업 경로>/<뿌리>/<리드>/settings.json → 공용 파일
    <리드 작업 경로>/<뿌리>/settings.json → 플러그인 기본(src/presets/settings.json). 뿌리를 주지 않으면 그 리드가 새 흐름을 열
    뿌리(root_for). 리드 이름 검사는 부르는 쪽 몫 — coding-job 의 place.settings_paths·guard 의 리드 가지 커밋 판정이 같이 쓴다."""
    base = os.path.join(lead_worktree, root or root_for(rules, lead_worktree, lead))
    return [os.environ.get(SETTINGS_ENV), os.path.join(base, lead, "settings.json"), os.path.join(base, "settings.json"),
            os.path.join(paths.PRESETS_DIR, "settings.json")]


def candidates(rules, cwd, lead=None):
    """열린 흐름을 찾을 때 훑는 뿌리들(겹침 없이) — lead 를 주면 그 리드의 뿌리와 기본들, 안 주면 세팅의 뿌리 모두와 기본들.
    세팅을 읽지 못하면 규칙 파일의 기본만(찾기는 이어 간다)."""
    try:
        got = section(cwd)
    except Stop:
        got = {"default": None, "by_lead": {}}
    roots = [got["by_lead"][lead]] if lead and lead in got["by_lead"] else []
    if not lead:
        roots += sorted(got["by_lead"].values())
    roots += [got["default"], default(rules)]
    out = []
    for root in roots:
        if root and root not in out:
            out.append(root)
    return out


def excludes(value, where):
    """흐름 설정 verify.exclude(코드 트리에서 기록 뿌리에 더해 뺄 경로)를 검사해 다듬은 목록으로. 글의 배열이고 글마다 뿌리와
    같은 꼴(problem — 저장소 꼭대기 기준 상대 경로만)이어야 한다. 틀리면 멈춘다(where: 알릴 자리)."""
    if not isinstance(value, list):
        raise Stop("%s 의 verify.exclude 는 글의 배열이다(저장소 꼭대기 기준 상대 경로): %r" % (where, value))
    out = []
    for one in value:
        why = problem(one)
        if why:
            raise Stop("%s 의 verify.exclude — %s: %r" % (where, why, one))
        if clean(one) not in out:
            out.append(clean(one))
    return out


def rooted(rules, root, exclude=None):
    """뿌리를 바꾼 규칙 — folder·local·local_root·verify.record 의 기본 뿌리 앞부분을 root 로. exclude(record 에 박힌 검증에서 뺄
    경로 — 비지 않은 목록)는 규칙의 exclude 칸으로(코드 트리 libs/codetree.py 가 읽는다). exclude 를 주지 않으면 받은 규칙에
    접혀 있던 것을 이어 간다. root 가 없거나 기본과 같고 exclude 도 없으면 그대로(같은 객체)."""
    if exclude is None:
        exclude = rules.get("exclude")
    rules = base(rules)
    first = default(rules)
    if not root or clean(root) == first:
        return dict(rules, _base=rules, exclude=list(exclude)) if exclude else rules
    root = clean(root)
    out = dict(rules, _base=rules)
    if exclude:
        out["exclude"] = list(exclude)
    for key in ("folder", "local", "local_root"):
        if isinstance(rules.get(key), str) and rules[key].startswith(first):
            out[key] = root + rules[key][len(first):]
    verify = rules.get("verify")
    if isinstance(verify, dict) and isinstance(verify.get("record"), str) and verify["record"].startswith(first):
        out["verify"] = dict(verify, record=root + verify["record"][len(first):])
    return out


def of_record(rules, record):
    """record 에 박힌 뿌리·검증에서 뺄 경로(exclude)로 바꾼 규칙(옛 흐름 — 칸 없음 — 은 그대로: 기록 뿌리만 뺀다)."""
    record = record or {}
    return rooted(rules, record.get("records"), record.get("exclude"))


def opened(rules, lead_worktree, lead=None):
    """리드 작업 경로에서 열린 흐름 기록(.local/<리드>/<흐름>/record.json)을 훑은 [(리드, 흐름, 뿌리)] — 뿌리 후보마다, 앞 후보가
    이긴다(같은 리드·흐름이 둘이면 하나만). '_' 로 시작하는 폴더(_seen·_verify·_home)는 리드가 아니다."""
    out, seen = [], set()
    for root, where in local_roots(rules, lead_worktree, lead):
        for one in sorted(os.listdir(where)) if os.path.isdir(where) else []:
            if one.startswith("_") or (lead and one != lead) or not os.path.isdir(os.path.join(where, one)):
                continue
            for flow in sorted(os.listdir(os.path.join(where, one))):
                if (one, flow) not in seen and os.path.isfile(os.path.join(where, one, flow, "record.json")):
                    seen.add((one, flow))
                    out.append((one, flow, root))
    return out


def local_roots(rules, lead_worktree, lead=None):
    """리드 작업 경로에서 열린 흐름 기록(.local)을 훑을 자리들 — (뿌리, <리드 작업 경로>/<뿌리의 .local>)."""
    return [(root, os.path.join(lead_worktree, rooted(rules, root)["local_root"]))
            for root in candidates(rules, lead_worktree, lead)]
