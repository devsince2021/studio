"""리드 홈 .claude.json 의 폴더 신뢰 칸(projects.<경로>.hasTrustDialogAccepted). 임시 파일에 쓴 뒤 갈아 끼운다.
다른 칸은 그대로 둔다. 지우기는 그 경로 칸 하나만."""
import json
import os
import tempfile

from libs.errors import Stop


def _file(home):
    return os.path.join(home, ".claude.json")


def _load(home):
    path = _file(home)
    if not os.path.exists(path):
        return path, {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as error:
        raise Stop("%s 를 읽지 못했다: %s" % (path, error))
    if not isinstance(data, dict):
        raise Stop("%s 가 JSON 객체가 아니다" % path)
    return path, data


def _save(path, data):
    folder = os.path.dirname(path)
    mode = os.stat(path).st_mode & 0o777 if os.path.exists(path) else 0o600
    fd, tmp = tempfile.mkstemp(prefix=".claude.json.", dir=folder)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def add(home, folder):
    """신뢰 칸을 켠다. 새로 켰으면 True, 이미 켜져 있었으면 False."""
    path, data = _load(home)
    projects = data.setdefault("projects", {})
    if not isinstance(projects, dict):
        raise Stop("%s 의 projects 가 객체가 아니다" % path)
    entry = projects.get(folder)
    if isinstance(entry, dict) and entry.get("hasTrustDialogAccepted") is True:
        return False
    if not isinstance(entry, dict):
        entry = {}
    entry["hasTrustDialogAccepted"] = True
    projects[folder] = entry
    _save(path, data)
    return True


def remove(home, folder):
    path, data = _load(home)
    projects = data.get("projects")
    if not isinstance(projects, dict) or folder not in projects:
        return False
    del projects[folder]
    _save(path, data)
    return True
