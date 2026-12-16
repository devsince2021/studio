"""스튜디오 세팅 파일(커밋하지 않는 값을 모은 JSON 하나)에서 이 패키지의 칸 `agents.command-rules` 만 읽는다 — 명령 규칙의 기기 몫.

훅(모든 세션의 모든 Bash 앞)에서 읽으므로 플러그인 공용 `libs/settings.py`(못 찾으면 멈춘다, git 을 부른다)를 쓰지 않고 같은 찾는 차례를
여기 따로 둔다 — 세팅을 못 찾으면 멈추지 않고 '기기 몫 없음'이다(경계 7의 훅 예외, coding-tools guard·duties duty 와 같다):
  1. 환경 변수 STUDIO_SETTINGS — 준 경로에 파일이 없으면 다음으로 넘어가지 않는다(기기 몫 없음).
  2. 지금 자리가 든 git 저장소의 본 저장소 자리 아래 `.claude/studio.local.json` — quick 이면 git 을 부르지 않고 파일만 읽어 찾는다
     (작업 경로의 '.git' 파일 → gitdir → commondir). 꼴이 낯설면 git 으로 넘긴다.

칸의 꼴: {"agents": {"command-rules": {"rules": [규칙, …], "paths": {"<이름>": "<경로>"}, "allow_fable": false}}} — rules 는
프로젝트 규칙에 더하는 기기 규칙, paths 는 규칙이 '@이름' 으로 가리키는 기기 값(꼴 검사는 cmdrules), allow_fable 은 하위 에이전트
부름에 fable 을 허락하는 스위치(사용자가 허락했을 때만 true, 기본 꺼짐 — cmdrules.fable_allowed). 이 밖의 칸은 모르는 칸이다. 이 패키지는 세팅 파일을 읽기만 한다.

옛 칸: 명령 규칙은 tools 플러그인 guard 에 있다가 옮겨 왔다. 0.9.0 한 판만 옛 칸 coding-tools.guard·tools.guard 의
rules·paths 를 읽었고 0.9.1 에 걷었다 — 훅은 새 칸만 읽는다. config check 만 옛 칸에 그 둘이 남았는지 보고(leftovers — 값은 쓰지 않는다)
문제로 짚는다. 남의 칸을 들여다보는 단 하나의 예외다(경계 7 — agents .agents/decisions.md "명령 규칙").
"""
import json
import os
import subprocess

from libs.errors import Stop

ENV = "STUDIO_SETTINGS"
RELATIVE = os.path.join(".claude", "studio.local.json")
KEYS = ("agents", "command-rules")
WHERE = ".".join(KEYS)
RULES = "rules"
PATHS = "paths"
ALLOW_FABLE = "allow_fable"
KNOWN = (RULES, PATHS, ALLOW_FABLE)
# 옛 칸들 — 0.9.0 한 판만 읽었다. 이제 config check 가 rules·paths 가 남았는지만 본다(leftovers)
OLD_KEYS = (("coding-tools", "guard"), ("tools", "guard"))
SKELETON = {}  # 빈 뼈대의 이 칸 — rules·paths 는 골라서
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
    """main_repo 와 같은 답을 git 을 부르지 않고 파일만 읽어 낸다(모든 Bash 앞에서 도는 훅이 빠르게) — 위로 올라가며 '.git' 을 찾고,
    파일(작업 경로)이면 그 gitdir 의 commondir 로 본 저장소를 찾는다. 꼴이 낯설면 main_repo 로 넘긴다. 저장소 밖이면 None."""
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


def _dig(data, keys, path):
    """keys 칸의 값(없으면 None). 가는 길이 JSON 객체가 아니면 멈춘다."""
    value = data
    for key in keys:
        if not isinstance(value, dict):
            raise Stop("세팅 파일 %s 의 %s 까지가 JSON 객체가 아니다" % (path, ".".join(keys)))
        if key not in value:
            return None
        value = value[key]
    return value


def _load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except OSError as error:
        raise Stop("세팅 파일을 읽지 못했다: %s (%s)" % (path, error.strerror or type(error).__name__))
    except ValueError as error:
        raise Stop("세팅 파일이 JSON 이 아니다: %s (%s번째 줄)" % (path, getattr(error, "lineno", "?")))


def section(cwd, quick=False):
    """(경로 또는 None, 이 칸의 값 또는 None). 파일을 못 찾으면 (None, None), 칸이 없으면 (경로, None).
    파일을 읽지 못하거나 JSON 이 아니거나 칸이 객체가 아니면 멈춘다(부르는 쪽이 알린다)."""
    path, _ = find(cwd, quick)
    if path is None:
        return None, None
    new = _dig(_load(path), KEYS, path)
    if new is not None and not isinstance(new, dict):
        raise Stop("세팅 파일 %s 의 %s 칸이 JSON 객체가 아니다 — config example 로 꼴을 보라" % (path, WHERE))
    return path, new


def leftovers(path):
    """세팅 파일 path 의 옛 칸(OLD_KEYS)에 남은 rules·paths — 칸마다 옮기라는 문제 글(config check 만 부른다, 값은 쓰지 않는다).
    옛 칸의 꼴이 깨졌으면 이 패키지 몫이 아니니 없는 것으로 본다."""
    out = []
    data = _load(path)
    for keys in OLD_KEYS:
        try:
            old = _dig(data, keys, path)
        except Stop:
            continue
        if isinstance(old, dict):
            out += [LEFT % (".".join(keys), k, WHERE, k) for k in KNOWN if k in old]
    return out


def problems(value):
    """쓸 칸의 모르는 칸(rules·paths·allow_fable 밖) — 문제 글 목록. rules·paths·allow_fable 의 꼴은 cmdrules 가 본다."""
    return ["%s.%s 은 모르는 칸이다(아는 칸: %s) — 무시" % (WHERE, key, ", ".join(KNOWN))
            for key in sorted(value or {}) if key not in KNOWN]


def wrap(value):
    """세팅 꼭대기부터 이 칸까지의 꼴로 감싼다(example·skeleton)."""
    for key in reversed(KEYS):
        value = {key: value}
    return value
