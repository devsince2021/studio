"""흐름 설정 verify.reuse_never — 리베이스 뒤 앞 통과 재사용을 막는 경로 글롭. 칸 읽기·글롭 맞춤·흐름 하나의 값 한 벌.

coding-job(재사용 판정 libs/reuse.py·좁은 검사 libs/narrow.py·설정 읽기 libs/place.py)과 guard(리드 가지 커밋이 열린 흐름의 앞
통과 재사용을 깨는가 — libs/pretool.py)가 같이 쓴다(패키지를 모른다). 설정 파일 찾는 차례는 libs/records.py settings_paths.
"""
import fnmatch
import json
import os

from libs import paths, records
from libs.errors import Stop


def matches(path, patterns):
    """경로가 제외 글롭에 걸리면 그 글롭. '/' 없는 글롭은 경로의 어느 한 마디(폴더·파일 이름)에, '/' 있는 글롭은 저장소 꼭대기
    기준 경로 전체에 맞춘다(대소문자 그대로)."""
    parts = path.split("/")
    for pattern in patterns:
        if "/" in pattern:
            if fnmatch.fnmatchcase(path, pattern):
                return pattern
        elif any(fnmatch.fnmatchcase(part, pattern) for part in parts):
            return pattern
    return None


def of_verify(verify, path):
    """설정의 verify 칸에서 reuse_never. 칸이 없으면 플러그인 기본(src/presets/settings.json 의 같은 칸 — 설정 파일은 통째로
    쓰지만 이 칸만은 빠뜨려도 넓은 기본으로 안전한 쪽에 선다). 글의 배열이고 빈 글은 거절한다. ["*"] 이면 재사용하지 않는다."""
    if "reuse_never" in verify:
        found = verify["reuse_never"]
    else:
        with open(os.path.join(paths.PRESETS_DIR, "settings.json"), encoding="utf-8") as f:
            found = json.load(f)["verify"]["reuse_never"]
    if not isinstance(found, list) or not all(isinstance(v, str) and v.strip() for v in found):
        raise Stop("설정 %s 의 verify.reuse_never 는 빈 글이 아닌 글롭의 배열이다" % path)
    return list(found)


def of_flow(rules, lead_worktree, lead, root):
    """그 흐름(리드·기록 뿌리)의 설정에서 reuse_never — coding-job 의 설정 읽기(place.settings)와 같은 차례로 처음 있는 파일
    하나. 파일을 읽지 못하거나 꼴이 틀리면 멈춘다(Stop·ValueError)."""
    for path in records.settings_paths(rules, lead_worktree, lead, root):
        if path and os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            verify = data.get("verify") if isinstance(data, dict) else None
            if not isinstance(verify, dict):
                verify = {}
            return of_verify(verify, path)
    raise Stop("흐름 설정 파일을 찾지 못했다")
