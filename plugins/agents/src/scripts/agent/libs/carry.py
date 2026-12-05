"""리드를 옮길 때 함께 옮길 자리 — 세팅 파일 agents.agent.carry(작업 경로 기준 상대 경로 목록, git 이 무시하는 자리도 된다).

agent move 가 커밋 안 된 변경 다음에 이 자리들을 place workspace copy-paths 로 새 기기의 작업 경로에 복사하고 양쪽 지문을 견준다 —
옛 작업 경로는 그 뒤 확인이 다 끝나야 치운다(move 의 retire). 이 패키지는 그 자리가 무엇인지 모른다(쓰는 프로젝트의 사정 — 경계 8).
작업 경로 밖(절대 경로·..)·.git·에이전트 홈과 겹치는 자리는 거절한다(홈은 move 가 따로 옮긴다).
"""
from agent.libs import settings
from libs.errors import Stop

WHERE = "%s.carry" % settings.WHERE


def problem(path):
    """한 자리의 꼴 문제(글) 또는 None."""
    if not isinstance(path, str) or not path.strip() or any(c in path for c in "\n\r\0"):
        return "빈 것·여러 줄·글 아닌 것은 받지 않는다"
    if path.startswith("/") or path.startswith("~"):
        return "절대 경로는 받지 않는다(작업 경로 기준 상대 경로만)"
    if path.startswith("-"):
        return "- 로 시작하는 자리는 받지 않는다"
    parts = [p for p in path.split("/") if p not in ("", ".")]
    if not parts:
        return "작업 경로 자신은 받지 않는다"
    if ".." in parts:
        return "작업 경로 밖(..)은 받지 않는다"
    if ".git" in parts:
        return ".git 은 받지 않는다"
    return None


def clean(path):
    return "/".join(p for p in path.split("/") if p not in ("", "."))


def problems(value):
    """carry 칸의 꼴 검사 — (자리마다 "있음"·"꼴 틀림", 문제 글 목록)."""
    if not isinstance(value, list):
        return {}, ["carry 는 작업 경로 기준 상대 경로(문자열)의 목록이어야 한다"]
    shown, found = {}, []
    for path in value:
        why = problem(path)
        shown[str(path)] = "있음" if why is None else "꼴 틀림"
        if why:
            found.append("carry %r: %s" % (path, why))
    return shown, found


def wanted(home_rel):
    """세팅의 함께 옮길 자리들(정리한 꼴, 겹침 없이) — 칸이 없으면 []. home_rel: 작업 경로 기준 에이전트 홈 자리(겹치면 거절).
    꼴이 틀리면 무엇을 하기 전에 멈춘다."""
    try:
        _, section = settings.load()
    except Stop:
        return []
    if not isinstance(section, dict) or "carry" not in section:
        return []
    _, found = problems(section["carry"])
    if found:
        raise Stop("세팅 %s 의 꼴이 틀렸다 — %s (config check 로 본다)" % (WHERE, "; ".join(found)))
    out = []
    home = clean(home_rel)
    for path in section["carry"]:
        path = clean(path)
        if path == home or path.startswith(home + "/") or home.startswith(path + "/"):
            raise Stop("세팅 %s 의 %r 이 에이전트 홈(%s)과 겹친다 — 홈은 move 가 따로 옮긴다" % (WHERE, path, home))
        if path not in out:
            out.append(path)
    return out
