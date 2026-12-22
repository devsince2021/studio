"""묶음 검증(쌓기)의 기록 읽기 — 묶음 가지 하나와 그 위의 빈 커밋 제목이 정본이다(상태 파일 없음).

묶음 가지 refs/heads/batch/<리드>/<묶음> 은 구성원 흐름을 리드 가지 머리 위에 차례로 쌓은 맨 위 구성원 머리에서 시작해 그 위에
묶음 기록 빈 커밋을 얹는다. 제목 '<묶음> <단계>: …' — 단계는 구성(open·add·split·drop·restack: 본문에 바탕·구성원·검증 자리)과
check·pass·merge. 가장 새 구성 커밋 뒤의 check·pass 만 산다(구성이 바뀌면 다시 검증한다).
패키지를 모르는 공용 자리 한 벌 — coding-job(batch 명령·구성원 단독 명령 멈춤)과 guard(리드 턴 끝: 구성원은 리드 차례가 아니고
묶음의 할 일을 묻는다)가 같이 쓴다. 설정 verify.batch 의 묶음 크기(size_of)도 여기 한 벌 — coding-job 설정 읽기의 기본값과
guard 의 묶음 권하기(혼자 check 대신 batch open)가 같이 쓴다.
"""
import json
import os
import re

from libs import records
from libs.git import git

PREFIX = "refs/heads/batch/"
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]*$")
TITLE = re.compile(r"^(?P<batch>[A-Za-z0-9][A-Za-z0-9-]*) (?P<step>open|add|split|drop|restack|check|pass|merge): (?P<rest>.*)$")
OWN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]* (check|pass|merge): 묶음 |^[A-Za-z0-9][A-Za-z0-9-]* merge: .* 에 합침$")
SHAPE = ("open", "add", "split", "drop", "restack")  # 구성을 적는 단계(add: 검증을 띄우기 전 묶음에 흐름 하나를 더함)
# 구성원 줄의 끝 칸(본래)은 묶음에 들기 전 긱 머리 — 묶음에서 빠지는 흐름을 다른 구성원 커밋 없는 자리로 되돌릴 때 쓴다
MEMBER = re.compile(r"^구성원: (?P<flow>\S+) (?P<head>[0-9a-f]{40,64}) (?P<tree>[0-9a-f]{40,64})"
                    r"(?: 본래 (?P<orig>[0-9a-f]{40,64}))?$", re.M)
SLOT = re.compile(r"^자리: (?P<flow>\S+) (?P<commit>[0-9a-f]{40,64}) (?P<tree>[0-9a-f]{40,64})$", re.M)
BASE = re.compile(r"^바탕: (?P<sha>[0-9a-f]{40,64})$", re.M)
FIRST = re.compile(r"^위험 자리: (?P<flow>\S+)$", re.M)
WALK = 400  # 묶음 가지 머리에서 구성 커밋까지 거슬러 보는 커밋 수 한계
SIZE = 3  # 설정 verify.batch.size 가 없을 때 한 묶음의 흐름 수


def branch(lead, batch):
    return "batch/%s/%s" % (lead, batch)


def names(worktree, lead):
    """그 리드의 묶음 이름들(가지가 있는 것)."""
    done = git(worktree, "for-each-ref", "--format=%(refname)", PREFIX + lead + "/")
    if done.returncode != 0:
        return []
    cut = len(PREFIX + lead + "/")
    return sorted(r[cut:] for r in done.stdout.split() if NAME.match(r[cut:]))


def read(worktree, lead, batch):
    """묶음 하나의 지금 상태. 가지가 없거나 구성 커밋을 못 찾으면 None.
    돌려주는 것: {batch, branch, tip, shape(구성 커밋 sha), base, members[{flow, head, tree, orig}](쌓은 순서, orig 는 묶음에 들기 전 머리), first(위험 자리 흐름 또는
    None), steps[{sha, step, body}](구성 커밋부터 오래된 것부터), last(마지막 단계)}."""
    ref = branch(lead, batch)
    done = git(worktree, "log", "--first-parent", "-n", str(WALK), "--format=%H%x00%s%x00%b%x1e", "refs/heads/" + ref)
    if done.returncode != 0:
        return None
    steps = []
    for chunk in done.stdout.split("\x1e"):
        parts = chunk.strip("\n").split("\x00")
        if len(parts) < 3:
            continue
        m = TITLE.match(parts[1])
        if not m or m.group("batch") != batch:
            if OWN.match(parts[1]):
                continue  # merge 가 얹은 구성원의 check·pass·merge 기록
            break  # 묶음 기록이 아닌 커밋(맨 위 구성원 머리) — 그 아래는 보지 않는다
        steps.append({"sha": parts[0], "step": m.group("step"), "title": parts[1], "body": parts[2]})
        if m.group("step") in SHAPE:
            break
    if not steps or steps[-1]["step"] not in SHAPE:
        return None
    steps.reverse()
    shape = steps[0]
    base = BASE.search(shape["body"])
    first = FIRST.search(shape["body"])
    return {"batch": batch, "branch": ref, "tip": steps[-1]["sha"], "shape": shape["sha"],
            "base": base.group("sha") if base else None,
            "members": [m.groupdict() for m in MEMBER.finditer(shape["body"])],
            "first": first.group("flow") if first else None, "steps": steps, "last": steps[-1]["step"]}


def slots(step):
    """check 커밋 본문의 검증 자리들 [{flow, commit, tree}]."""
    return [m.groupdict() for m in SLOT.finditer(step["body"])]


def latest(found, step):
    seen = [s for s in found["steps"] if s["step"] == step]
    return seen[-1] if seen else None


def member_of(worktree, lead, flow):
    """그 흐름이 든 열린 묶음 이름, 없으면 None — 묶음 가지가 없으면 git 한 번으로 끝난다."""
    for batch in names(worktree, lead):
        found = read(worktree, lead, batch)
        if found and any(m["flow"] == flow for m in found["members"]):
            return batch
    return None


def members(worktree, lead):
    """{흐름: 묶음} — 그 리드의 열린 묶음 모두."""
    out = {}
    for batch in names(worktree, lead):
        found = read(worktree, lead, batch)
        for m in (found or {}).get("members") or []:
            out[m["flow"]] = batch
    return out


def _batch_conf(rules, lead_worktree, lead, root):
    """그 리드(기록 뿌리)의 설정 verify.batch 칸 — coding-job 의 설정 읽기와 같은 차례(libs/records.py settings_paths)로 처음 있는
    파일 하나. 칸이 없거나 읽지 못하거나 객체가 아니면 None."""
    for path in records.settings_paths(rules, lead_worktree, lead, root):
        if not path or not os.path.isfile(path):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return None
        verify = data.get("verify") if isinstance(data, dict) else None
        found = verify.get("batch") if isinstance(verify, dict) else None
        return found if isinstance(found, dict) else None
    return None


def wait_of(rules, lead_worktree, lead, root):
    """설정 verify.batch.wait_seconds — done 흐름 하나가 끝 가까운 같은 리드의 흐름을 기다렸다 묶을 초. 칸이 없거나 꼴이 틀리면
    0(기다리지 않는다 — 꼴 검사·멈춤은 coding-job 의 몫)."""
    found = _batch_conf(rules, lead_worktree, lead, root)
    wait = found.get("wait_seconds", 0) if found is not None else 0
    return wait if isinstance(wait, int) and not isinstance(wait, bool) and wait > 0 else 0


def size_of(rules, lead_worktree, lead, root):
    """그 리드(기록 뿌리)의 설정 verify.batch 의 묶음 크기 — coding-job 의 설정 읽기와 같은 차례(libs/records.py settings_paths)로
    처음 있는 파일 하나. batch 칸이 없거나, 읽지 못하거나, 꼴이 틀리면 None(묶음을 권하지 않는다 — 꼴 검사·멈춤은 coding-job
    batch 명령의 몫). size 가 없으면 SIZE."""
    found = _batch_conf(rules, lead_worktree, lead, root)
    if found is None:
        return None
    size = found.get("size", SIZE)
    return size if isinstance(size, int) and not isinstance(size, bool) and size >= 1 else None
