"""묶음 검증(쌓기)의 기록 읽기 — 묶음 가지 하나와 그 위의 빈 커밋 제목이 정본이다(상태 파일 없음).

묶음 가지 refs/heads/batch/<리드>/<묶음> 은 구성원 흐름을 리드 가지 머리 위에 차례로 쌓은 맨 위 구성원 머리에서 시작해 그 위에
묶음 기록 빈 커밋을 얹는다. 제목 '<묶음> <단계>: …' — 단계는 구성(open·split·drop·restack: 본문에 바탕·구성원·검증 자리)과
check·pass·merge. 가장 새 구성 커밋 뒤의 check·pass 만 산다(구성이 바뀌면 다시 검증한다).
패키지를 모르는 공용 자리 한 벌 — coding-job(batch 명령·구성원 단독 명령 멈춤)과 guard(리드 턴 끝: 구성원은 리드 차례가 아니고
묶음의 할 일을 묻는다)가 같이 쓴다.
"""
import re

from libs.git import git

PREFIX = "refs/heads/batch/"
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]*$")
TITLE = re.compile(r"^(?P<batch>[A-Za-z0-9][A-Za-z0-9-]*) (?P<step>open|split|drop|restack|check|pass|merge): (?P<rest>.*)$")
OWN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]* (check|pass|merge): 묶음 |^[A-Za-z0-9][A-Za-z0-9-]* merge: .* 에 합침$")
SHAPE = ("open", "split", "drop", "restack")  # 구성을 적는 단계
# 구성원 줄의 끝 칸(본래)은 묶음에 들기 전 긱 머리 — 묶음에서 빠지는 흐름을 다른 구성원 커밋 없는 자리로 되돌릴 때 쓴다
MEMBER = re.compile(r"^구성원: (?P<flow>\S+) (?P<head>[0-9a-f]{40,64}) (?P<tree>[0-9a-f]{40,64})"
                    r"(?: 본래 (?P<orig>[0-9a-f]{40,64}))?$", re.M)
SLOT = re.compile(r"^자리: (?P<flow>\S+) (?P<commit>[0-9a-f]{40,64}) (?P<tree>[0-9a-f]{40,64})$", re.M)
BASE = re.compile(r"^바탕: (?P<sha>[0-9a-f]{40,64})$", re.M)
FIRST = re.compile(r"^위험 자리: (?P<flow>\S+)$", re.M)
WALK = 400  # 묶음 가지 머리에서 구성 커밋까지 거슬러 보는 커밋 수 한계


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
