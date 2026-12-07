"""스튜디오 세팅 파일(커밋하지 않는 값을 모은 JSON 하나)을 찾고, 부르는 패키지가 준 칸(keys) 하나만 읽고 고쳐 쓴다.

이 플러그인의 패키지들이 같이 쓰는 찾는 약속이다 — 칸은 각 패키지가 자기 `libs/settings.py`의 KEYS 로 정하고 자기 칸만 준다
(남의 칸은 읽지도 알지도 않는다). 다른 플러그인과는 나눠 쓰지 않는다(플러그인마다 자기 사본).

찾는 차례:
  1. 환경 변수 STUDIO_SETTINGS — 준 경로에 파일이 없으면 다음으로 넘어가지 않고 멈춘다.
  2. 지금 자리(cwd)가 든 git 저장소의 본 저장소 자리(`git rev-parse --path-format=absolute --git-common-dir`의 부모)
     아래 `.claude/studio.local.json` — 작업 경로(워크트리)에서 불러도 본 저장소의 파일 하나를 읽는다.
못 찾으면 어디를 봤는지와 안내 스킬을 알리고 멈춘다.

고쳐 쓸 때만 파일 전체를 다시 읽어 그 칸만 바꾸고 나머지는 읽은 그대로 둔다 —
같은 폴더의 임시 파일에 권한 0600 으로 쓴 뒤 갈아 끼운다(os.replace). git 커밋은 하지 않는다.

빈 뼈대 만들기(create)는 agent adopt 만 쓴다 — 찾는 차례가 가리키는 자리(where)에 파일이 없을 때만, 부르는 쪽이 준 값(칸 자리만 —
값 없는 뼈대)을 0600 으로 새로 쓰고(있으면 손대지 않는다), 그 파일이 git 저장소 안이고 무시되지 않으면 그 저장소의 공용
info/exclude 에 그 파일 한 줄(/<저장소 꼭대기 기준 경로>)을 더한다. 칸의 꼴은 모른다(부르는 쪽이 각 패키지에서 받아 건넨다).
"""
import json
import os
import subprocess

from libs.errors import Stop

ENV = "STUDIO_SETTINGS"
RELATIVE = os.path.join(".claude", "studio.local.json")
GUIDE = "안내: agents 플러그인의 settings 스킬"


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


def find():
    """세팅 파일 경로. 못 찾으면 본 자리를 알리고 멈춘다."""
    given = os.environ.get(ENV)
    if given:
        path = os.path.abspath(os.path.expanduser(given))
        if not os.path.isfile(path):
            raise Stop("%s 가 가리키는 세팅 파일이 없다: %s (다른 자리는 보지 않는다) — %s" % (ENV, path, GUIDE))
        return path
    cwd = os.getcwd()
    root = main_repo(cwd)
    if root is None:
        raise Stop("세팅 파일을 찾지 못했다 — %s 가 없고, 지금 자리 %s 가 git 저장소 안이 아니다 — %s"
                   % (ENV, cwd, GUIDE))
    path = os.path.join(root, RELATIVE)
    if not os.path.isfile(path):
        raise Stop("세팅 파일이 없다: %s (%s 없음, 지금 자리 %s 의 본 저장소 %s) — %s" % (path, ENV, cwd, root, GUIDE))
    return path


def where():
    """찾는 차례가 가리키는 세팅 파일 자리(파일이 없어도) — STUDIO_SETTINGS, 아니면 cwd 의 본 저장소 아래. 둘 다 아니면 None."""
    given = os.environ.get(ENV)
    if given:
        return os.path.abspath(os.path.expanduser(given))
    root = main_repo(os.getcwd())
    return os.path.join(root, RELATIVE) if root else None


def _git(cwd, *args):
    return subprocess.run(["git", "-C", cwd] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True)


def _ignore(path):
    """그 파일이 git 저장소 안이고 무시되지 않으면 공용 info/exclude 에 한 줄. 더한(또는 이미 무시된) exclude 자리, 저장소 밖이면 None."""
    folder = os.path.dirname(path)
    top = _git(folder, "rev-parse", "--show-toplevel")
    if top.returncode != 0 or not top.stdout.strip():
        return None
    if _git(folder, "check-ignore", "-q", path).returncode == 0:
        return "ignored"
    common = _git(folder, "rev-parse", "--path-format=absolute", "--git-common-dir").stdout.strip()
    exclude = os.path.join(common, "info", "exclude")
    line = "/" + os.path.relpath(os.path.realpath(path), os.path.realpath(top.stdout.strip()))
    try:
        os.makedirs(os.path.dirname(exclude), exist_ok=True)
        tail = ""
        if os.path.isfile(exclude):
            with open(exclude, encoding="utf-8") as f:
                text = f.read()
            if line in text.splitlines():
                return exclude
            tail = "" if not text or text.endswith("\n") else "\n"
        with open(exclude, "a", encoding="utf-8") as f:
            f.write(tail + line + "\n")
    except OSError as error:
        raise Stop("세팅 파일을 git 무시 목록에 올리지 못했다: %s (%s)" % (exclude, error.strerror or type(error).__name__))
    return exclude


def create(value):
    """세팅 파일이 없으면 value(빈 뼈대)로 새로 만든다 — {"file", "ignore"}. 이미 있으면 None(손대지 않는다).
    자리를 못 정하면(STUDIO_SETTINGS 없고 git 저장소 밖) find 와 같은 까닭으로 멈춘다."""
    path = where()
    if path is None:
        find()  # 못 찾은 까닭으로 멈춘다
    if os.path.exists(path):
        return None
    text = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.chmod(path, 0o600)
    except OSError as error:
        raise Stop("세팅 파일 뼈대를 만들지 못했다: %s (%s)" % (path, error.strerror or type(error).__name__))
    return {"file": path, "ignore": _ignore(path)}


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except OSError as error:
        raise Stop("세팅 파일을 읽지 못했다: %s (%s)" % (path, error.strerror or type(error).__name__))
    except ValueError as error:
        raise Stop("세팅 파일이 JSON 이 아니다: %s (%s번째 줄) — %s" % (path, getattr(error, "lineno", "?"), GUIDE))
    if not isinstance(data, dict):
        raise Stop("세팅 파일이 JSON 객체가 아니다: %s — %s" % (path, GUIDE))
    return data


def load(keys):
    """(경로, keys 칸의 값). 칸이 없으면 멈춘다."""
    path = find()
    value = _read(path)
    for key in keys:
        if not isinstance(value, dict) or key not in value:
            raise Stop("세팅 파일 %s 에 %s 칸이 없다 — config example 로 꼴을 보라(%s)" % (path, ".".join(keys), GUIDE))
        value = value[key]
    return path, value


def save(path, keys, value):
    """keys 칸만 value 로 바꿔 쓴다. 나머지 칸은 지금 파일에서 읽은 그대로."""
    data = _read(path)
    node = data
    for key in keys[:-1]:
        node = node.setdefault(key, {})
        if not isinstance(node, dict):
            raise Stop("세팅 파일 %s 의 %s 칸이 JSON 객체가 아니다" % (path, key))
    node[keys[-1]] = value
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    real = os.path.realpath(path)
    tmp = None
    import tempfile  # 쓰는 길에서만 — 읽기만 하는 명령마다 불러오지 않게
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
