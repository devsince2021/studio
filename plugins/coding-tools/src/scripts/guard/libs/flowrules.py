"""규칙 파일(--rules — 흐름의 coding-job.json)을 읽고, 브랜치·작업 경로·커밋 제목으로 흐름을 가린다.

guard 는 흐름(flow)을 부르지도 import 하지도 않는다. 넘겨받은 규칙 파일만 읽는다.
"""
import json
import os
import re

from libs.errors import Stop
from libs import flowlog, plan
from libs.plan import section
from libs.git import git

BY = {"lead": "리드", "review": "리뷰 긱(리드가 연다)"}
KEYS = ("folder", "branch", "worktree", "names", "title", "todo", "steps", "pause", "gates", "findings",
        "plan_todos", "git_blocked", "lead_actions", "local_root", "verify", "subagents")


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            rules = json.load(f)
    except (OSError, ValueError) as error:
        raise Stop("규칙 파일을 읽지 못했다: %s (%s)" % (path, error))
    missing = [k for k in KEYS if k not in rules]
    if missing:
        raise Stop("규칙 파일에 빠진 열쇠: %s" % ", ".join(missing))
    return rules


def table(rules):
    return dict((s["name"], s) for s in rules["steps"])


def fill(template, **values):
    for key, value in values.items():
        template = template.replace("{%s}" % key, value)
    return template


def _pattern(template):
    parts = re.split(r"(\{lead\}|\{flow\})", template)
    out = ""
    for part in parts:
        if part == "{lead}":
            out += r"(?P<lead>[A-Za-z0-9][A-Za-z0-9._-]*)"
        elif part == "{flow}":
            out += r"(?P<flow>[A-Za-z0-9][A-Za-z0-9-]*)"
        else:
            out += re.escape(part)
    return re.compile("^" + out + "$")


def top(where):
    done = git(where, "rev-parse", "--show-toplevel")
    return os.path.realpath(done.stdout.strip()) if done.returncode == 0 else None


def branch(where):
    """지금 브랜치. 리베이스 중(detached)이면 리베이스하는 브랜치(rebase-merge|rebase-apply/head-name)."""
    done = git(where, "symbolic-ref", "-q", "--short", "HEAD")
    if done.returncode == 0:
        return done.stdout.strip()
    state = rebase_state(where)
    if state and state.get("head_name", "").startswith("refs/heads/"):
        return state["head_name"][len("refs/heads/"):]
    return None


def git_dir(where):
    done = git(where, "rev-parse", "--absolute-git-dir")
    return done.stdout.strip() if done.returncode == 0 else None


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return None


def rebase_state(where):
    """진행 중인 리베이스 {"dir","head_name","onto","orig_head"} 또는 None."""
    base = git_dir(where)
    if base is None:
        return None
    for name in ("rebase-merge", "rebase-apply"):
        folder = os.path.join(base, name)
        if os.path.isdir(folder):
            return {"dir": folder, "head_name": _read(os.path.join(folder, "head-name")) or "",
                    "onto": _read(os.path.join(folder, "onto")) or "",
                    "orig_head": _read(os.path.join(folder, "orig-head")) or ""}
    return None


def marker(rules, worktree):
    """흐름이 건 리베이스의 표지(<긱 git 자리>/<rebase_marker>) 또는 None. 긱은 그 자리(리드 작업 경로의 .git 안)에 쓰지 못한다."""
    base = git_dir(worktree)
    name = rules.get("rebase_marker")
    if base is None or not name:
        return None
    try:
        with open(os.path.join(base, name), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and isinstance(data.get("onto"), str) else None


def rebase_finished(where, branch_name, onto):
    """그 브랜치를 onto 위로 올린 리베이스가 끝난 머리(브랜치 reflog 의 가장 새 'rebase (finish): refs/heads/<브랜치> onto
    <onto>' 줄의 커밋) 또는 None — 그 뒤 커밋만 리베이스가 끝난 뒤에 만든 것이다(앞에 있는 것은 리베이스가 다시 얹은 것)."""
    tail = "(finish): refs/heads/%s onto %s" % (branch_name, onto)
    done = git(where, "reflog", "show", "--format=%H %gs", "refs/heads/" + branch_name, "--")
    for line in done.stdout.splitlines() if done.returncode == 0 else []:
        sha, _, subject = line.partition(" ")
        if subject.endswith(tail):
            return sha
    return None


def flow_rebase(rules, gig):
    """흐름이 건 리베이스가 지금 이 긱 작업 경로에서 진행 중인가 — 진행 중이고, 리베이스하는 브랜치가 긱 브랜치이고, 표지의
    onto 가 진행 중인 리베이스의 onto 와 같을 때만 표지를 돌려준다."""
    state = rebase_state(gig["worktree"])
    found = marker(rules, gig["worktree"])
    if not state or not found or not found["onto"]:
        return None
    if state["head_name"] != "refs/heads/" + gig["branch"] or state["onto"] != found["onto"]:
        return None
    return found


def gig_of(rules, where):
    """긱 작업 경로면 {"lead","flow","worktree","branch","folder"}, 아니면 None.
    브랜치가 'gig/<리드>/<흐름>' 이고 작업 경로 이름이 '<…>-gig-<흐름>' 일 때만."""
    root = top(where)
    name = branch(where) if root else None
    m = _pattern(rules["branch"]).match(name or "")
    if not m:
        return None
    lead, flow = m.group("lead"), m.group("flow")
    if not root.endswith(fill(rules["worktree"], lead_worktree="", flow=flow)):
        return None
    return {"lead": lead, "flow": flow, "worktree": root, "branch": name,
            "folder": fill(rules["folder"], lead=lead, flow=flow)}


START_ENV = "CLAUDE_PROJECT_DIR"  # Claude Code 가 훅 프로세스에 주는 '세션이 시작한 자리' — 세션의 셸이 바꾸지 못한다


def session_gig(rules, cwd, anchor=None):
    """이 세션이 긱인가 — (긱 또는 None, 막을 까닭 또는 None). '이 경로가 긱 작업 경로인가'(gig_of)와 다르다: 훅 입력의 cwd 는
    세션을 따라간다(cd 뒤 새 자리 — 작업 경로 안에 git init 한 폴더·하위 작업 트리로 가면 꼭대기·가지가 바뀐다).
    anchor: 흐름이 긱을 띄울 때 훅 줄에 박은 긱 작업 경로(--gig-worktree). 있으면 그것만 본다 — 그 자리가 지금도 긱 작업 경로
    꼭대기(가지 gig/<리드>/<흐름>, 이름 …-gig-<흐름>)일 때 그 긱, 아니면(작업 경로가 사라짐·가지가 바뀜·꼭대기가 아님) 막을
    까닭(모르면 막는다). 없으면(표지 전에 띄운 긱·리드 훅) 세션이 시작한 자리(START_ENV), 그다음 cwd 로 본다."""
    if anchor is not None:
        want = os.path.realpath(anchor)
        found = gig_of(rules, want) if os.path.isdir(want) else None
        if found is None or found["worktree"] != want:
            return None, ("긱 표지(띄울 때 박은 작업 경로 %s)를 확인하지 못했다 — 작업 경로가 없거나 가지가 %s 가 아니거나 작업 경로 "
                          "꼭대기가 아니다. 모르면 막는다: 가지를 되돌리지 말고 리드에게 알린다(흐름이 닫혔으면 이 긱은 내려간다)"
                          % (anchor, fill(rules["branch"], lead="<리드>", flow="<흐름>")))
        return found, None
    start = os.environ.get(START_ENV)
    found = gig_of(rules, start) if start and os.path.isdir(start) else None
    return (found or (gig_of(rules, cwd) if os.path.isdir(cwd) else None)), None


def own_req(worktree, sha, folder):
    """sha 가 이 흐름의 req 커밋인가 — 판정은 공용 libs/flowlog.py 한 벌."""
    return flowlog.own_req(worktree, sha, folder)


def commits(rules, worktree, flow, folder, rev="HEAD"):
    """흐름 커밋 [{sha,title,step,todos,time}] 오래된 것부터 — rev(기본 HEAD)에서 제 req 커밋까지(공용 libs/flowlog.py).
    못 찾거나 git 이 실패하면 None."""
    found, error = flowlog.commits(worktree, flow, folder, rules, rev)
    return None if error else found


def side(rules):
    """곁 단계 이름들(어느 단계 사이에나 오고 사슬·지금 단계에 들지 않는다 — rebase)."""
    return set(s["name"] for s in rules["steps"] if s.get("side"))


def records(rules):
    """곁 단계 가운데 기록만 남기는 빈 커밋(rebase) — 단계가 아니라 차례·물음 셈('가장 새 단계')에서 건너뛴다. ask 는 곁 단계지만
    글(asks.md)을 싣는 커밋이라 물음 셈에 든다."""
    return set(s["name"] for s in rules["steps"] if s.get("side") and s.get("empty"))


def main_steps(rules, seen):
    """곁 단계를 뺀 단계 이름들."""
    skip = side(rules)
    return [s for s in seen if s not in skip]


def chain_problems(rules, seen, step):
    steps = table(rules)
    if step not in steps:
        return ["모르는 단계다: %s (있는 것: %s)" % (step, ", ".join(steps))]
    rule, found = steps[step], []
    if rule.get("side"):
        return ["앞 단계 'req' 커밋이 없어 '%s' 를 할 수 없다" % step] if "req" not in seen else []
    for need in rule.get("needs", []):
        if need not in seen:
            by = (steps.get(need) or {}).get("by")
            # 긱의 단계가 리드·리뷰 긱이 남길 단계를 기다린다 — 막힌 것이 아니다(물음으로 올리면 리드가 같은 답을 되풀이한다)
            wait = (" — '%s' 는 %s 몫이다: 묻지 말고 턴을 끝내 기다린다" % (need, BY.get(by, by))
                    if rule["by"] == "work" and by != "work" and _work_done_before(steps, need, seen) else "")
            found.append("앞 단계 '%s' 커밋이 없어 '%s' 를 할 수 없다%s" % (need, step, wait))
    if rule.get("once") and step in seen:
        found.append("'%s' 는 한 번만 한다" % step)
    pause = rules["pause"]
    if pause["from"] in seen and pause["until"] not in seen and step not in pause["allowed"]:
        found.append("'%s' 뒤 '%s' 전에는 '%s' 만 된다(작업 긱은 멈춘 상태)"
                     % (pause["from"], pause["until"], ", ".join(pause["allowed"])))
    return found


def _work_done_before(steps, name, seen):
    """name 앞 사슬(needs 를 거슬러)에서 작업 긱이 남길 단계가 다 있나 — 없으면 긱이 할 일이 아직 남았다."""
    todo, done = list(steps[name].get("needs", [])), set()
    while todo:
        need = todo.pop()
        if need in done:
            continue
        done.add(need)
        if steps[need]["by"] == "work" and need not in seen:
            return False
        todo.extend(steps[need].get("needs", []))
    return True


def unhandled(rules, worktree, folder, gate):
    """관문(gates 의 이름) — 처리가 없는 지적 번호와 꼴 문제."""
    conf = rules["gates"][gate]
    finding = re.compile(rules["findings"]["finding"])
    handling = re.compile(rules["findings"]["handling"])
    none = re.compile(rules["findings"]["none"])
    problems, ids = [], []
    for file, name in conf["findings"]:
        exists, lines = section(os.path.join(worktree, folder, file), name)
        if not exists or lines is None:
            problems.append("%s '## %s' 가 없다" % (file, name))
            continue
        items = [l.strip() for l in lines if l.strip().startswith("- ")]
        if not items:
            problems.append("%s '## %s' 가 비었다(없으면 '- 없음')" % (file, name))
        for item in items:
            m = finding.match(item)
            if m:
                ids.append(m.group("id"))
            elif not none.match(item):
                problems.append("%s '## %s' 의 지적 줄 꼴이 틀렸다: %s" % (file, name, item))
    file, name = conf["handling"]
    done = set()
    if ids:
        exists, lines = section(os.path.join(worktree, folder, file), name)
        if not exists or lines is None:
            problems.append("%s '## %s' 가 없다(지적마다 '- <번호> · 고침|안 고침 · <근거>')" % (file, name))
        else:
            for item in [l.strip() for l in lines if l.strip().startswith("- ")]:
                m = handling.match(item)
                if m:
                    done.add(m.group("id"))
                elif not none.match(item):
                    problems.append("%s '## %s' 의 처리 줄 꼴이 틀렸다: %s" % (file, name, item))
    return [i for i in ids if i not in done], problems


def outside_problem(rules, worktree, folder):
    """관문 plan-outside — plan.md 에 범위 밖 절(rules plan_outside.section)이 있고 목록 줄이 있는가. 문제 글 또는 None.
    '- 없음' 한 줄이면 된다. '- 없음' 과 다른 줄을 섞으면 문제. 줄의 꼴(무엇을·왜·누가)은 보지 않는다 — 리뷰 긱이 본다."""
    conf = rules.get("plan_outside")
    if not conf:
        return "규칙 파일에 plan_outside 가 없다"
    name = conf["section"]
    how = ("이 흐름이 맡은 범위(requirements.md) 밖 파일·설정에 필요한 변경을 한 줄씩 — '- <무엇을> · <왜> · <누가 넣어야 하나>'"
           "(긱은 그것을 직접 고치지 않는다), 없으면 '- 없음' 한 줄")
    exists, lines = plan.outside(worktree, folder, rules)
    if not exists:
        return "plan.md 가 없다 — '## %s' 절을 포함해 쓴다: %s" % (name, how)
    if lines is None:
        return "plan.md 에 '## %s' 절이 없다(tools 0.1.11부터 설계에 꼭 있는 절) — %s" % (name, how)
    items = plan.items(lines)
    if not items:
        return "plan.md '## %s' 가 비었다 — %s" % (name, how)
    none = re.compile(conf["none"])
    if len(items) > 1 and any(none.match(i) for i in items):
        return "plan.md '## %s' 에 '- 없음' 과 다른 줄이 함께 있다 — 변경이 있으면 '- 없음' 을 지운다" % name
    return None


def todos(rules, worktree, folder):
    """plan.md 할 일 {번호: 예외인가}."""
    conf = rules["plan_todos"]
    _, lines = section(os.path.join(worktree, folder, "plan.md"), conf["section"])
    line = re.compile(conf["line"])
    out = {}
    for l in lines or []:
        m = line.match(l.strip())
        if m:
            out[int(m.group("n"))] = conf["exempt"] in m.group("text")
    return out
