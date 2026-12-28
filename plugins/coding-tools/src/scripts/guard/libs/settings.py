"""스튜디오 세팅 파일(커밋하지 않는 값을 모은 JSON 하나)에서 이 패키지의 칸 `coding-tools.guard` 만 읽는다 — 리드 훅 둘을 켜는 스위치.

찾는 차례(스튜디오의 패키지마다 같은 약속을 각자 구현한다 — 다른 패키지의 코드를 불러 쓰지 않는다):
  1. 환경 변수 STUDIO_SETTINGS — 준 경로에 파일이 없으면 다음으로 넘어가지 않는다(이 패키지에서는 '꺼짐').
  2. 지금 자리(cwd)가 든 git 저장소의 본 저장소 자리(`git rev-parse --path-format=absolute --git-common-dir`의 부모)
     아래 `.claude/studio.local.json` — 작업 경로(워크트리)에서 불러도 본 저장소의 파일 하나를 읽는다.
다른 패키지와 달리 못 찾아도 멈추지 않는다 — 세팅이 없으면 리드 훅은 꺼짐(기본)이다.

칸의 꼴: {"coding-tools": {"guard": {"lead_stop": true, "lead_pre_tool": true, "trusted_scripts": ["/절대/경로" 또는 "~/홈 기준 경로", …],
"deletable_remote_branches": ["check/*", "!check/keep"]}}}.
lead_stop·lead_pre_tool 은 값이 true 인 훅만 켜진다(없음·false·다른 값은 꺼짐). trusted_scripts 는 기기 자리의 믿는 스크립트
(절대 경로나 ~/… — ~/… 는 긱 훅이 도는 기기의 홈으로 푼다. 긱 훅이 실행 때 읽는다. 자리 검사는 pretool.machine_trusted).
deletable_remote_branches 는 리드가 'git push --delete' 로 지워도 되는 임시 원격 가지다 — "<앞>/*" 는 그 앞으로 시작하는 가지, "!<이름>" 은
그 가운데 계속 막을 이름 하나. 없으면 하나도 허락하지 않고, 낱말 하나라도 틀리면 목록 전체를 쓰지 않는다(branch_problems, 판정은 danger).
rules·paths 는 옛 명령 규칙의 기기 몫이다 — 명령 규칙은 agents 플러그인 command_rules 로 옮겼고(칸 agents.command-rules),
이 패키지는 그 둘을 읽지 않고 남아 있으면 옮기라는 문제로 짚는다(MOVED). 다른 칸은 읽지도 내지도 않는다. 이 패키지는 세팅 파일을 읽기만 한다.
옛 칸 `tools.guard`(플러그인 이름이 tools 이던 때)는 0.9.0 한 판만 읽었고 0.9.1 에 걷었다 — 훅도
명령도 읽지 않는다. config check 만 옛 칸에 남은 값을 갈 곳과 함께 짚는다(leftovers — 값은 쓰지 않는다).
"""
import json
import os
import re
import subprocess

from libs.errors import Stop

ENV = "STUDIO_SETTINGS"
RELATIVE = os.path.join(".claude", "studio.local.json")
KEYS = ("coding-tools", "guard")
WHERE = ".".join(KEYS)
OLD_KEYS = ("tools", "guard")  # 옛 칸 — 읽지 않는다, config check 가 남은 것을 짚는다
OLD_WHERE = ".".join(OLD_KEYS)
HOOKS = ("lead_stop", "lead_pre_tool")
TRUSTED = "trusted_scripts"
DELETABLE = "deletable_remote_branches"
KNOWN = HOOKS + (TRUSTED, DELETABLE)
SAFE_BRANCH = re.compile(r"[A-Za-z0-9._/-]+")
REF_ROOTS = ("refs", "heads", "tags", "remotes")  # git 이 줄인 ref 이름으로 푸는 첫 조각 — 'heads/x' 는 가지 x 를 가리킨다
MOVED = ("rules", "paths")  # 옛 명령 규칙 칸 — agents.command-rules 로 옮겼다
MOVED_TO = "agents.command-rules"
GUIDE = "안내: coding-tools 플러그인의 coding-job 스킬 '리드 훅 켜기'"
LEFT = "%s.%s 는 옛 칸이라 읽지 않는다 — %s.%s 로 옮기고 여기서 지운다"


def main_repo(cwd):
    """cwd 가 든 git 저장소의 본 저장소 자리(공용 git 자리의 부모). 저장소 밖이면 None."""
    try:
        done = subprocess.run(["git", "-C", cwd, "rev-parse", "--path-format=absolute", "--git-common-dir"],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    except OSError:
        return None
    if done.returncode != 0 or not done.stdout.strip():
        return None
    return os.path.dirname(done.stdout.strip().rstrip("/"))


def quick_main_repo(cwd):
    """main_repo 와 같은 답을 git 을 부르지 않고 파일만 읽어 낸다(모든 Bash 앞에서 도는 명령 규칙 훅이 빠르게) — 위로 올라가며
    '.git' 을 찾고, 파일(작업 경로)이면 그 gitdir 의 commondir 로 본 저장소를 찾는다. 꼴이 낯설면 main_repo 로 넘긴다.
    저장소 밖이면 None."""
    here = os.path.abspath(cwd)
    while True:
        dot = os.path.join(here, ".git")
        if os.path.isdir(dot):
            return here
        if os.path.isfile(dot):
            try:
                with open(dot, encoding="utf-8") as f:
                    line = f.read().strip()
                gitdir = line[len("gitdir:"):].strip() if line.startswith("gitdir:") else None
                if gitdir:
                    gitdir = os.path.normpath(os.path.join(here, gitdir))
                    with open(os.path.join(gitdir, "commondir"), encoding="utf-8") as f:
                        common = os.path.normpath(os.path.join(gitdir, f.read().strip()))
                    return os.path.dirname(common.rstrip("/"))
            except OSError:
                pass
            return main_repo(here)
        parent = os.path.dirname(here)
        if parent == here:
            return None
        here = parent


def find(cwd, quick=False):
    """(세팅 파일 경로 또는 None, 못 찾은 까닭 또는 None). quick: 본 저장소를 git 없이 찾는다(quick_main_repo)."""
    given = os.environ.get(ENV)
    if given:
        path = os.path.abspath(os.path.expanduser(given))
        if not os.path.isfile(path):
            return None, "%s 가 가리키는 세팅 파일이 없다: %s (다른 자리는 보지 않는다)" % (ENV, path)
        return path, None
    root = quick_main_repo(cwd) if quick else main_repo(cwd)
    if root is None:
        return None, "%s 가 없고, 자리 %s 가 git 저장소 안이 아니다" % (ENV, cwd)
    path = os.path.join(root, RELATIVE)
    if not os.path.isfile(path):
        return None, "세팅 파일이 없다: %s (%s 없음, 본 저장소 %s)" % (path, ENV, root)
    return path, None


def _load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except OSError as error:
        raise Stop("세팅 파일을 읽지 못했다: %s (%s)" % (path, error.strerror or type(error).__name__))
    except ValueError as error:
        raise Stop("세팅 파일이 JSON 이 아니다: %s (%s번째 줄)" % (path, getattr(error, "lineno", "?")))


def section(cwd, quick=False):
    """(경로, 자기 칸의 값 또는 None, 못 찾은 까닭). 칸이 없으면 값 None. 파일을 읽지 못하거나 꼴이 틀리면 멈춘다."""
    path, why = find(cwd, quick)
    if path is None:
        return None, None, why
    value = _dig(_load(path), KEYS, path)
    if value is None:
        return path, None, "%s 칸이 없다" % WHERE
    if not isinstance(value, dict):
        raise Stop("세팅 파일 %s 의 %s 칸이 JSON 객체가 아니다 — config example 로 꼴을 보라" % (path, WHERE))
    return path, value, None


def leftovers(path):
    """세팅 파일 path 의 옛 칸(OLD_KEYS)에 남은 값마다 갈 곳을 말하는 문제 글(config check 만 부른다, 값은 쓰지 않는다) — 이 패키지의
    칸(KNOWN)은 coding-tools.guard 로, 옛 명령 규칙 칸(MOVED)은 agents.command-rules 로. 옛 칸의 꼴이 깨졌으면 없는 것으로 본다."""
    try:
        old = _dig(_load(path), OLD_KEYS, path)
    except Stop:
        return []
    if not isinstance(old, dict):
        return []
    return [LEFT % (OLD_WHERE, key, MOVED_TO if key in MOVED else WHERE, key) for key in sorted(old)]


def _dig(data, keys, path):
    """keys 를 따라 내려간 값(없으면 None). 가는 길이 JSON 객체가 아니면 멈춘다."""
    value = data
    for key in keys:
        if not isinstance(value, dict):
            raise Stop("세팅 파일 %s 의 %s 까지가 JSON 객체가 아니다 — config example 로 꼴을 보라" % (path, ".".join(keys)))
        if key not in value:
            return None
        value = value[key]
    return value


def switches(cwd):
    """{훅 이름: 켜짐 여부}. 값이 true 인 것만 켜짐. 읽기 오류는 Stop 으로 올린다(부르는 쪽이 꺼짐으로 다룬다)."""
    _, value, _ = section(cwd)
    value = value or {}
    return dict((name, value.get(name) is True) for name in HOOKS)


def trusted_entries(cwd):
    """세팅의 trusted_scripts 낱말들(검사 전 그대로, 없으면 []). 배열이 아니면 Stop — 부르는 쪽은 '아무것도 믿지 않음'으로 다룬다
    (리드 훅의 열림 실패와 달리 모르면 안 믿는다)."""
    _, value, _ = section(cwd)
    found = (value or {}).get(TRUSTED, [])
    if not isinstance(found, list):
        raise Stop("%s.%s 는 절대 경로(또는 ~/…)의 배열이다" % (WHERE, TRUSTED))
    return found


def safe_branch(name):
    """그대로 가지 이름 하나로만 읽히는 글인가 — 안전한 글자뿐이고, 빈 조각('//'·앞뒤 '/')·'..'·'.' 으로 시작하는 조각·'-' 시작·
    ref 뿌리(REF_ROOTS)로 시작하는 이름이 아니다. 변수·치환·글롭·중괄호·':'·공백은 글자에서 걸린다."""
    if not isinstance(name, str) or not SAFE_BRANCH.fullmatch(name) or name.startswith("-") or ".." in name:
        return False
    parts = name.split("/")
    return parts[0] not in REF_ROOTS and all(part and not part.startswith(".") for part in parts)


def branch_allowed(name, entries):
    """이름이 허락 목록에 드는가("<앞>/*" 에 맞고 "!<이름>" 에 없음). entries 는 branch_problems 를 지난 목록이다."""
    return "!" + name not in entries and any(e.endswith("/*") and name.startswith(e[:-1]) for e in entries if e[0] != "!")


def branch_problems(entries):
    """deletable_remote_branches 값의 문제 글들(없으면 빈 목록)."""
    if not isinstance(entries, list):
        return ["글의 배열이다(지금은 %s)" % type(entries).__name__]
    out, keep = [], []
    good = [e for e in entries if isinstance(e, str) and e.endswith("/*") and safe_branch(e[:-2])]
    for entry in entries:
        if entry in good:
            continue
        if isinstance(entry, str) and entry.startswith("!") and safe_branch(entry[1:]):
            keep.append(entry)
        else:
            out.append("%r: '<앞>/*' 나 '!<정확한 가지 이름>' 꼴이 아니다" % (entry,))
    out += ["%r: 목록의 어느 '<앞>/*' 에도 들지 않는 이름이다" % e for e in keep if not branch_allowed(e[1:], good)]
    return out


def deletable_branches(cwd):
    """리드가 지워도 되는 원격 가지 목록(칸이 없으면 []). 하나라도 틀리면 Stop — 부르는 쪽은 '허락 없음'으로 다룬다."""
    _, value, _ = section(cwd)
    found = (value or {}).get(DELETABLE, [])
    wrong = branch_problems(found)
    if wrong:
        raise Stop("; ".join(wrong))
    return found


def moved_problem(where, key):
    return ("%s.%s 은 옮긴 칸이다 — %s.%s 로 옮기고 여기서 지운다(명령 규칙은 agents 플러그인 몫 — 읽지 않는다)"
            % (where, key, MOVED_TO, key))


def problems(value, entry_problem=None):
    """자기 칸의 문제 목록(빈 목록이면 문제 없음). entry_problem(낱말) — trusted_scripts 낱말마다의 문제(부르는 쪽이 준다)."""
    out = []
    for key in sorted(value):
        if key in MOVED:
            out.append(moved_problem(WHERE, key))
        elif key not in KNOWN:
            out.append("%s.%s 은 모르는 칸이다(아는 칸: %s)" % (WHERE, key, ", ".join(KNOWN)))
        elif key == TRUSTED:
            if not isinstance(value[key], list):
                out.append("%s.%s 는 절대 경로(또는 ~/…)의 배열이다(지금은 %s) — 그동안 아무것도 믿지 않는다"
                           % (WHERE, key, type(value[key]).__name__))
                continue
            for entry in value[key]:
                why = entry_problem(entry) if entry_problem else None
                if why:
                    out.append("%s.%s 의 %r: %s — 이 낱말은 믿지 않는다" % (WHERE, key, entry, why))
        elif key == DELETABLE:
            out += ["%s.%s 의 %s — 고칠 때까지 하나도 허락하지 않는다" % (WHERE, key, why) for why in branch_problems(value[key])]
        elif not isinstance(value[key], bool):
            out.append("%s.%s 은 true 나 false 여야 한다(지금은 %s) — true 가 아니면 꺼짐으로 본다"
                       % (WHERE, key, type(value[key]).__name__))
    return out
