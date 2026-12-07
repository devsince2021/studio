"""세팅 — 이 패키지 칸 codex.codex 만 읽고 쓴다: {"codex": {"codex": {"children": {이름: 등록}}}}.

등록 하나: {"parent", "tab", "session", "folder", "accepted_at"} — 부모 에이전트 이름·Orca 탭 손잡이·Codex 세션 id·자리·받은 시각.
값(토큰 등)은 없다. 탭 손잡이·자리는 기기마다 다른 것이라 커밋하지 않는 세팅 파일에 둔다(.agents/decisions.md "기록 자리").

찾는 차례(스튜디오 패키지마다 같은 약속, 코드는 이 패키지에 한 벌 — 플러그인 사이에 나눠 쓰지 않는다):
  1. 환경 변수 STUDIO_SETTINGS — 준 경로에 파일이 없으면 다음으로 넘어가지 않는다.
  2. 지금 자리가 든 git 저장소의 본 저장소 자리(--git-common-dir 의 부모) 아래 `.claude/studio.local.json`.
세팅 파일을 새로 만들지 않는다(경계 12 — 뼈대는 다른 쪽이 만든다). 쓰기는 파일 전체를 다시 읽어 자기 칸만 바꾸고,
같은 폴더의 임시 파일(0600)에 쓴 뒤 갈아 끼운다.
"""
import json
import os
import subprocess
import tempfile

from codex.libs.errors import Stop

ENV = "STUDIO_SETTINGS"
RELATIVE = os.path.join(".claude", "studio.local.json")
KEYS = ("codex", "codex")
CHILDREN = "children"


def _main_repo(cwd):
    try:
        done = subprocess.run(["git", "-C", cwd, "rev-parse", "--path-format=absolute", "--git-common-dir"],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0 or not done.stdout.strip():
        return None
    return os.path.dirname(done.stdout.strip().rstrip("/"))


def find():
    """세팅 파일 경로. 못 찾으면 본 자리를 알리고 멈춘다."""
    given = os.environ.get(ENV)
    if given:
        path = os.path.abspath(os.path.expanduser(given))
        if not os.path.isfile(path):
            raise Stop("%s 가 가리키는 세팅 파일이 없다: %s (다른 자리는 보지 않는다)" % (ENV, path))
        return path
    cwd = os.getcwd()
    root = _main_repo(cwd)
    if root is None:
        raise Stop("세팅 파일을 찾지 못했다 — %s 가 없고, 지금 자리 %s 가 git 저장소 안이 아니다" % (ENV, cwd))
    path = os.path.join(root, RELATIVE)
    if not os.path.isfile(path):
        raise Stop("세팅 파일이 없다: %s (%s 없음, 지금 자리 %s) — 이 플러그인은 세팅 파일을 만들지 않는다" % (path, ENV, cwd))
    return path


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except OSError as error:
        raise Stop("세팅 파일을 읽지 못했다: %s (%s)" % (path, error.strerror or type(error).__name__))
    except ValueError as error:
        raise Stop("세팅 파일이 JSON 이 아니다: %s (%s번째 줄)" % (path, getattr(error, "lineno", "?")))
    if not isinstance(data, dict):
        raise Stop("세팅 파일이 JSON 객체가 아니다: %s" % path)
    return data


def children(path):
    """자기 칸의 등록 표 {이름: 등록}. 칸이 없으면 빈 표."""
    node = _read(path)
    for key in KEYS + (CHILDREN,):
        node = node.get(key) if isinstance(node, dict) else None
        if node is None:
            return {}
    if not isinstance(node, dict):
        raise Stop("세팅 칸 %s 가 JSON 객체가 아니다: %s" % (".".join(KEYS + (CHILDREN,)), path))
    return node


def put(path, child, record):
    """자기 칸의 등록 하나만 record 로 바꿔 쓴다(쓰기 직전에 파일 전체를 다시 읽는다 — 나머지 칸·다른 등록은 그대로)."""
    data = _read(path)
    node = data
    for key in KEYS + (CHILDREN,):
        node = node.setdefault(key, {})
        if not isinstance(node, dict):
            raise Stop("세팅 파일 %s 의 %s 칸이 JSON 객체가 아니다" % (path, key))
    node[child] = record
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    real = os.path.realpath(path)
    tmp = None
    try:
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(real), prefix=".studio-settings-", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, real)
    except OSError as error:
        if tmp and os.path.exists(tmp):
            os.unlink(tmp)
        raise Stop("세팅 파일을 쓰지 못했다(바꾸지 않음): %s (%s)" % (real, error.strerror or type(error).__name__))
    return real
