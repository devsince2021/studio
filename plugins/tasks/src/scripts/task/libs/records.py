"""작업 기록의 뿌리 — <작업 경로>/<뿌리>/<에이전트>/<번호>-<이름>/ 의 <뿌리>.

기본 뿌리는 `.agents/tasks`. 쓰는 프로젝트가 스튜디오 세팅 파일의 이 패키지 칸 `tasks.task.records` 로 바꾼다(에이전트마다 —
자기 모듈 밖을 읽지 못하는 에이전트):
    {"tasks": {"task": {"records": {"default": ".agents/tasks", "by_agent": {"<에이전트>": "<하위 폴더>/.agents/tasks"}}}}}
뿌리는 저장소 꼭대기 기준 상대 경로만(절대 경로·'~'·'..'·'.'·빈 글은 거절). 칸이 없으면 기본 뿌리.
뿌리를 세팅에서 풀어 정하는 것은 작업을 열 때(open — task.json 의 records 칸에 박는다)뿐이다. 그 뒤로는 세팅이 바뀌어도 박힌 자리다.
작업을 찾을 때는 세팅의 뿌리들과 기본 뿌리를 훑는다 — 에이전트의 명령은 그 에이전트의 by_agent 뿌리·default·기본, 경로로 찾는
which 는 세팅의 뿌리 모두·default·기본. 세팅에서 그 에이전트의 뿌리를 바꾸거나 걷으면 옛 뿌리 아래의 작업은 찾지 못한다(coding-job 과
같다). records 칸이 없는 옛 작업은 기본 뿌리.
본보기는 coding-tools 의 흐름 기록 뿌리(coding-tools 공용 src/scripts/libs/records.py) — 같은 꼴을 따르되 코드는 나눠 쓰지 않는다. 열쇠는 주인 이름을 따라
by_agent(task 의 주인은 에이전트, coding-job 은 by_lead).

세팅 파일 찾는 차례(스튜디오 패키지마다 같은 약속):
  1. 환경 변수 STUDIO_SETTINGS — 준 경로에 파일이 없으면 다음으로 넘어가지 않는다(칸 없음과 같다).
  2. 지금 자리가 든 git 저장소의 본 저장소 자리 아래 `.claude/studio.local.json`.
이 패키지는 세팅에서 자기 칸 tasks.task.records 만 읽는다.
"""
import json
import os
import subprocess

from libs.errors import Stop

DEFAULT = ".agents/tasks"
ENV = "STUDIO_SETTINGS"
RELATIVE = os.path.join(".claude", "studio.local.json")
KEYS = ("tasks", "task", "records")
WHERE = ".".join(KEYS)


def problem(root):
    """뿌리 글 하나의 문제(없으면 None) — 저장소 꼭대기 기준 상대 경로만."""
    if not isinstance(root, str) or not root.strip():
        return "비지 않은 글이어야 한다"
    if os.path.isabs(root) or root.startswith("~"):
        return "저장소 꼭대기 기준 상대 경로만 받는다(절대 경로 안 됨)"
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
    """세팅의 records 칸 → {"default": 뿌리 또는 None, "by_agent": {에이전트: 뿌리}}. 없으면 빈 것. 꼴이 틀리면 멈춘다."""
    path = _find(cwd)
    out = {"default": None, "by_agent": {}}
    if path is None:
        return out
    try:
        with open(path, encoding="utf-8") as f:
            value = json.load(f)
    except (OSError, ValueError) as error:
        raise Stop("세팅 파일을 읽지 못했다: %s (%s)" % (path, error))
    for key in KEYS:
        if not isinstance(value, dict):
            raise Stop("세팅 파일 %s 의 %s 까지가 JSON 객체가 아니다" % (path, WHERE))
        if key not in value:
            return out
        value = value[key]
    if not isinstance(value, dict):
        raise Stop("세팅 파일 %s 의 %s 는 {\"default\": …, \"by_agent\": {…}} 객체다" % (path, WHERE))
    unknown = sorted(set(value) - {"default", "by_agent"})
    if unknown:
        raise Stop("세팅 파일 %s 의 %s 에 모르는 열쇠: %s" % (path, WHERE, ", ".join(unknown)))
    if value.get("default") is not None:
        why = problem(value["default"])
        if why:
            raise Stop("세팅 %s.default — %s: %r" % (WHERE, why, value["default"]))
        out["default"] = clean(value["default"])
    by_agent = value.get("by_agent") or {}
    if not isinstance(by_agent, dict):
        raise Stop("세팅 %s.by_agent 는 {에이전트: 뿌리} 객체다" % WHERE)
    for agent, root in by_agent.items():
        why = problem(root)
        if why:
            raise Stop("세팅 %s.by_agent.%s — %s: %r" % (WHERE, agent, why, root))
        out["by_agent"][agent] = clean(root)
    return out


def root_for(cwd, agent):
    """그 에이전트가 새 작업을 열 뿌리 — 세팅의 by_agent → default → 기본."""
    got = section(cwd)
    return got["by_agent"].get(agent) or got["default"] or DEFAULT


def pinned(data):
    """task.json 에 박힌 뿌리(없는 옛 작업은 기본)."""
    root = (data or {}).get("records")
    return clean(root) if isinstance(root, str) and not problem(root) else DEFAULT


def candidates(cwd, agent=None):
    """작업을 찾을 때 훑는 뿌리들(겹침 없이) — agent 를 주면 그 에이전트의 세팅 뿌리와 기본들, 안 주면 세팅의 뿌리 모두와 기본들
    (기본들 = 세팅의 default·기본 뿌리). 세팅을 읽지 못하면 기본 뿌리만(찾기는 이어 간다) — coding-job 의 candidates 와 같은 꼴."""
    try:
        got = section(cwd)
    except Stop:
        got = {"default": None, "by_agent": {}}
    roots = [got["by_agent"][agent]] if agent and agent in got["by_agent"] else []
    if not agent:
        roots += sorted(got["by_agent"].values())
    roots += [got["default"], DEFAULT]
    out = []
    for root in roots:
        if root and root not in out:
            out.append(root)
    return out
