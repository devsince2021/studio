"""gate — coding-job open 을 부르는 Bash 명령을 본다(PreToolUse). '누가 불렀나'가 아니라 '조건이 맞나'를 본다.

coding-job 입구(<…>/coding_job/main.py) 뒤 하위 명령 open 인 조각만 본다 — 그 밖의 명령은 곧바로 지나간다. 맞으면 넷:
  1. --requirements 가 task 폴더의 requirements.md 인가(실제 경로로 풀어 tasks 의 task which 에 묻는다), 그 task 가 이 작업 경로의 것인가
  2. 흐름 이름(첫 위치 인자)이 그 task 폴더 이름 <번호>-<이름> 과 같은가
  3. 그 task 의 에이전트가 이 리드인가(--lead, 없으면 세션 환경 STUDIO_AGENT)
  4. 요구사항 꼴 검사를 통과하는가(task show 의 requirements.ok)
하나라도 아니면 막고 무엇을 하면 되는지 알린다. 명령 글을 풀 수 없으면(변수·치환·못 읽는 글) 막는다 — 모르면 막는 쪽.
tasks·coding-tools 가 없으면 이 검사는 뜻이 없다 — 지나가고 stderr 에 한 줄.
"""
import os
import re
import subprocess

from libs import binding, shell
from libs.axes import Missing
from libs.errors import Stop
from open_flow_from_task.libs import names, packages

AGENT_ENV = "STUDIO_AGENT"
VALUES = ("--requirements", "--lead", "--terminal", "--machine")  # coding-job open 의 값 받는 칸


class Blocked(Exception):
    """막는다 — 까닭과 (알면) 맞는 task."""

    def __init__(self, reason, task=None):
        Exception.__init__(self, reason)
        self.task = task


def opens(text, cwd):
    """명령 글 안의 coding-job open 호출들 — [(open 뒤 낱말들, 그 조각의 자리)]. 못 읽으면 shell.Unclear."""
    tail = packages.coding_job_tail()
    found = []
    for words, here in shell.walk(text, cwd, tail.lstrip("/")):
        for i, word in enumerate(words):
            if (word.endswith(tail) or word == tail.lstrip("/")) and words[i + 1:i + 2] == ["open"]:
                found.append((words[i + 2:], here))
    return found


def args_of(words):
    got = {"name": None}
    i = 0
    while i < len(words):
        word = words[i]
        key, eq, value = word.partition("=")
        if key in VALUES:
            if not eq:
                value = words[i + 1] if i + 1 < len(words) else None
                i += 1
            got[key[2:]] = value
        elif not word.startswith("-") and got["name"] is None:
            got["name"] = word
        i += 1
    return got


def judge(words, here, environ):
    """한 호출을 본다 — 맞으면 None, 아니면 Blocked."""
    got = args_of(words)
    req, name = got.get("requirements"), got["name"]
    lead = got.get("lead") or environ.get(AGENT_ENV) or None
    if req is None or name is None:
        raise Blocked("흐름 이름이나 --requirements 를 명령 글에서 풀 수 없다")
    if shell.unclear(req) or shell.unclear(name) or (got.get("lead") and shell.unclear(got["lead"])):
        raise Blocked("명령 글에 변수·치환이 있어 흐름 이름·--requirements 를 풀 수 없다")
    path = os.path.expanduser(req)
    if not os.path.isabs(path):
        if here is None:
            raise Blocked("cd 뒤 자리를 풀 수 없어 상대 경로 --requirements 를 풀 수 없다")
        path = os.path.join(here, path)
    seen = packages.ok("task", ["which", "--path", path], cwd=here if here and os.path.isdir(here) else None)
    if seen["task"] is None or seen["file"] != "requirements.md":
        raise Blocked("--requirements 가 task 의 요구사항이 아니다(%s) — 흐름의 요구사항은 task 폴더의 requirements.md 다"
                      % (seen.get("why") or path))
    right = "%d-%s" % (seen["number"], seen["name"])
    if name != right:
        raise Blocked("흐름 이름 %s 가 task 폴더 이름과 다르다 — 이 task 의 흐름 이름은 %s 다" % (name, right), seen)
    top = _top(here)
    if top is not None and top != seen["root"]:
        raise Blocked("task %s 는 다른 작업 경로(%s)의 것이다 — 흐름을 여는 작업 경로(%s)의 task 로 연다"
                      % (seen["task"], seen["root"], top), seen)
    if lead is None:
        raise Blocked("리드 이름을 모른다(--lead 도 세션 환경 %s 도 없다) — --lead %s 를 준다" % (AGENT_ENV, seen["agent"]), seen)
    if lead != seen["agent"]:
        raise Blocked("task %s 는 에이전트 %s 의 것이다 — 리드 %s 는 자기 task 로만 흐름을 연다" % (seen["task"], seen["agent"], lead),
                      seen)
    show = packages.ok("task", ["show", str(seen["number"]), "--agent", seen["agent"]], cwd=seen["root"])
    bound = binding.bound(show["history"])
    if bound:
        raise Blocked("task %s 는 이미 흐름 %s 에 묶여 있다(task 하나에 흐름 하나) — 잘못 묶었으면 먼저 푼다: `%s %d`"
                      % (seen["task"], bound, names.UNBIND, seen["number"]), seen)
    if not show["requirements"]["ok"]:
        raise Blocked("task %s 의 요구사항 꼴이 맞지 않는다:\n- %s" % (seen["task"], "\n- ".join(show["requirements"]["problems"])),
                      seen)
    return None


def _top(here):
    if here is None or not os.path.isdir(here):
        return None
    done = subprocess.run(["git", "-C", here, "rev-parse", "--show-toplevel"], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, universal_newlines=True)
    return os.path.realpath(done.stdout.strip()) if done.returncode == 0 else None


def message(reason, task=None):
    if task:
        number, folder = task["number"], "%d-%s" % (task["number"], task["name"])
        wrap = "%s %d" % (names.OPEN, number)
        direct = "coding-job open %s --requirements %s" % (folder, os.path.join(task["folder"], "requirements.md"))
    else:
        wrap = "%s <번호> 또는 %s --new <영문 이름> --requirements <파일>" % (names.OPEN, names.OPEN)
        direct = ("coding-job open <번호>-<이름> --requirements <작업 경로>/.agents/tasks/<에이전트>/<번호>-<이름>/requirements.md")
    return ("runbook: coding-job open 을 막았다 — %s.\n"
            "코딩 흐름은 task 에서 연다: `%s` 한 명령이 task 를 찾거나 열고, 요구사항을 들여놓고, 같은 이름의 흐름을 연다.\n"
            "직접 부르려면: `%s` — 흐름 이름은 task 폴더 이름과 같고 요구사항은 그 task 의 것(꼴 검사를 통과한 것). 자세한 것은 %s 스킬."
            % (reason.rstrip("."), wrap, direct, names.SKILL))


def check(payload, environ):
    """(막을 글 또는 None, stderr 에 남길 한 줄 또는 None)."""
    if payload.get("tool_name") != "Bash":
        return None, None
    command = (payload.get("tool_input") or {}).get("command")
    tail = packages.coding_job_tail().lstrip("/")
    if not isinstance(command, str) or tail not in command or "open" not in command:
        return None, None  # 다른 명령 — 곧바로 지나간다
    cwd = payload.get("cwd") if isinstance(payload.get("cwd"), str) and os.path.isabs(payload.get("cwd")) else os.getcwd()
    try:
        packages.entry("task")
        packages.entry("coding-job")
    except Missing as missing:
        return None, "runbook: 흐름 열기 검사를 건너뛴다 — %s" % " ".join(str(missing).split())
    try:
        found = opens(command, cwd)
    except shell.Unclear:
        if re.search(r"%s['\"]?\s+open\b" % re.escape(tail), command):
            return message("명령 글을 읽지 못해(닫히지 않은 따옴표 등) 흐름 이름·--requirements 를 풀 수 없다"), None
        return None, None
    for words, here in found:
        try:
            judge(words, here, environ)
        except Blocked as blocked:
            return message(str(blocked), blocked.task), None
        except Stop as stop:
            return message("tasks 에 물어보지 못했다(%s)" % " ".join(str(stop).split())[:300]), None
    return None, None
