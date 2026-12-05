"""규칙 파일(--rules, 흐름의 coding-job.json)과 긱 브랜치의 커밋 제목으로 단계 사슬을 읽는다.

흐름 한 번의 커밋 = HEAD 에서 거슬러 제 req 커밋까지(그 커밋 포함). 제 req 는 제목 '<흐름> req:' 이면서 제 기록 폴더
(.agents/coding-jobs/<리드>/<흐름>/)의 requirements.md 를 건드린 커밋이다 — 리드들이 같은 바탕을 받아 다른 리드의 같은 이름
흐름 커밋이 이력에 들기 때문에 제목만으로는 가리지 못한다(공용 libs/flowlog.py — guard·coding-job 과 같은 한 벌). 그 사이의 커밋은 모두 그
흐름의 것이다(긱 브랜치는 리베이스·앞으로만 합침으로 한 줄).
"""
import json
import re

from libs.errors import Stop
from libs import flowlog
from libs.git import git


def load_rules(path):
    try:
        with open(path, encoding="utf-8") as f:
            rules = json.load(f)
    except (OSError, ValueError) as error:
        raise Stop("규칙 파일을 읽지 못했다: %s (%s)" % (path, error))
    for key in ("folder", "title", "todo", "steps", "records", "plan_todos", "requirements_refs"):
        if key not in rules:
            raise Stop("규칙 파일에 '%s' 가 없다: %s" % (key, path))
    return rules


def steps_by_name(rules):
    return dict((step["name"], step) for step in rules["steps"])


def own_req(worktree, sha, folder):
    """sha 가 제 기록 폴더의 requirements.md 를 건드렸나 — 판정은 공용 libs/flowlog.py 한 벌."""
    return flowlog.own_req(worktree, sha, folder)


def commits(worktree, rules, flow, folder):
    """[{sha, title, step, todos, time}] 오래된 것부터 — HEAD 에서 제 req 까지(공용 libs/flowlog.py). 제 req 를 못 찾거나 git 이
    실패하면 멈춘다."""
    found, error = flowlog.commits(worktree, flow, folder, rules)
    if error is not None:
        raise Stop("git log 실패: %s" % error)
    if found is None:
        raise Stop("이 브랜치에서 '%s req:' 커밋(기록 폴더 %s 의 requirements.md)을 찾지 못했다" % (flow, folder))
    return found


def chain_problems(rules, steps_seen, step):
    """steps_seen(앞 커밋들의 단계 이름 목록) 뒤에 step 커밋이 올 수 있는가 — 막을 까닭 목록."""
    table = steps_by_name(rules)
    if step not in table:
        return ["모르는 단계다: %s" % step]
    rule = table[step]
    if rule.get("side"):  # 곁 단계(rebase 기록) — 어느 단계 사이에나 온다
        return [] if "req" in steps_seen else ["'req' 커밋이 없어 '%s' 를 할 수 없다" % step]
    found = []
    for need in rule.get("needs", []):
        if need not in steps_seen:
            found.append("'%s' 커밋이 없어 '%s' 를 할 수 없다" % (need, step))
    if rule.get("once") and step in steps_seen:
        found.append("'%s' 는 한 번만 한다" % step)
    pause = rules.get("pause")
    if pause and pause["from"] in steps_seen and pause["until"] not in steps_seen and step not in pause["allowed"]:
        found.append("'%s' 뒤 '%s' 전에는 '%s' 만 된다(작업 긱은 멈춘 상태)"
                     % (pause["from"], pause["until"], ", ".join(pause["allowed"])))
    return found
