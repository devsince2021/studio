"""끝 확인의 다섯 검사(1·2·3·5·6)와 판정 밖 경고. 4(검토 지적 처리)는 흐름이 review 패키지로 본다."""
import os
import re

from inspect_.libs import chain
from libs import plan, sizes


def folder_of(rules, lead, flow):
    return rules["folder"].replace("{lead}", lead).replace("{flow}", flow)


def section(text, name):
    out, inside = [], False
    for line in text.splitlines():
        m = re.match(r"^(#{1,6})\s+(.*?)\s*$", line)
        if m and len(m.group(1)) <= 2:
            inside = len(m.group(1)) == 2 and m.group(2) == name
            continue
        if inside:
            out.append(line)
    return out


def read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def records(worktree, folder, rules):
    """1 기록 파일이 다 있음."""
    return ["기록 파일이 없다: %s" % os.path.join(folder, name)
            for name in rules["records"] if not os.path.isfile(os.path.join(worktree, folder, name))]


def merged_in(worktree, c):
    """흐름 안의 병합 커밋(첫째 부모 줄에 든 다른 가지 받기) — 다른 부모 쪽에서 들어온 커밋(첫째 부모에 없는 것)이 이 브랜치 밖의
    가지(로컬 가지·원격 가지)에 모두 있어야 한다. 어느 다른 가지에도 없는 커밋은 흐름 사슬을 거치지 않고 들어온 것이라 막는다."""
    branch = chain.git(worktree, "symbolic-ref", "-q", "--short", "HEAD").stdout.strip()
    argv = ["rev-list"] + c["parents"][1:] + ["--not", c["parents"][0]]
    argv += (["--exclude=%s" % branch] if branch else []) + ["--branches", "--remotes"]
    done = chain.git(worktree, *argv)
    if done.returncode != 0:
        return ["병합 %s 의 다른 부모 쪽 커밋을 보지 못했다: %s" % (c["sha"][:10], done.stderr.strip()[:200])]
    alone = done.stdout.split()
    if not alone:
        return []
    return ["병합 %s %s 의 다른 부모 쪽에 다른 가지에 없는 커밋 %d개(%s)가 있다 — 흐름 사슬을 거치지 않고 들어온 커밋이다"
            % (c["sha"][:10], c["title"], len(alone), ", ".join(s[:10] for s in alone[:SHOWN]) + (" …" if len(alone) > SHOWN else ""))]


def order(worktree, rules, flow, found):
    """2 단계 커밋이 순서대로 다 있음. 사슬은 커밋마다 그때 크기의 규칙(libs/sizes.py)으로, 꼭 있을 단계는 마지막 크기로 본다
    — 작은 흐름은 설계 검토가 없고, 작게 시작해 normal 로 올린 흐름은 올린 뒤의 설계 검토가 꼭 있다."""
    problems, seen = [], []
    table = chain.steps_by_name(rules)
    for i, c in enumerate(found):
        if c["step"] is None and len(c.get("parents") or []) > 1:
            problems += merged_in(worktree, c)  # 병합 커밋 — 사슬에 들지 않고, 다른 부모 쪽만 본다
            continue
        if c["step"] is None:
            problems.append("사슬 밖 커밋이 있다: %s %s" % (c["sha"][:10], c["title"]))
            continue
        for why in chain.chain_problems(sizes.sized(rules, found[:i + 1]), seen, c["step"]):
            problems.append("%s %s — %s" % (c["sha"][:10], c["title"], why))
        rule = table.get(c["step"])
        if rule and rule.get("empty"):
            files = chain.git(worktree, "diff-tree", "--no-commit-id", "--name-only", "-r", c["sha"]).stdout.strip()
            if files:
                problems.append("%s 는 빈 커밋이어야 한다: %s" % (c["step"], c["sha"][:10]))
        if rule and rule.get("todo") and not c["todos"]:
            problems.append("%s 커밋에 할 일 번호(#N)가 없다: %s" % (c["step"], c["title"]))
        seen.append(c["step"])
    for name, rule in [(s["name"], s) for s in sizes.sized(rules, found)["steps"]]:
        if rule.get("required") and name not in seen:
            problems.append("'%s' 커밋이 없다" % name)
    work_steps = [s["name"] for s in rules["steps"] if s.get("by") == "work" and not s.get("side")]
    last_work = [c["step"] for c in found if c["step"] in work_steps]
    if last_work and last_work[-1] != "done":
        problems.append("마지막 작업 긱 커밋이 'done' 이 아니다(%s) — 고친 뒤 'done' 을 다시 남긴다" % last_work[-1])
    return problems


def todos(worktree, folder, rules):
    """plan.md '## 할 일' → ({번호: {"done", "exempt"}}, 꼴 문제)."""
    conf = rules["plan_todos"]
    text = read(os.path.join(worktree, folder, "plan.md"))
    if text is None:
        return {}, ["plan.md 가 없다"]
    line_re = re.compile(conf["line"])
    out, problems = {}, []
    for line in section(text, conf["section"]):
        s = line.strip()
        if not s.startswith("- "):
            continue
        m = line_re.match(s)
        if not m:
            problems.append("'## %s' 의 줄 꼴이 틀렸다(- [ ] N. …): %s" % (conf["section"], s))
            continue
        out[int(m.group("n"))] = {"done": m.group("mark") in "xX", "exempt": conf["exempt"] in m.group("text")}
    if not out and not problems:
        problems.append("plan.md '## %s' 에 할 일이 없다" % conf["section"])
    return out, problems


def tdd(worktree, folder, rules, found):
    """3 할 일마다 시험이 구현보다 먼저."""
    items, problems = todos(worktree, folder, rules)
    first = {}
    for index, c in enumerate(found):
        for n in c["todos"]:
            first.setdefault((c["step"], n), index)
    for n, item in sorted(items.items()):
        if not item["done"]:
            problems.append("할 일 %d 이 끝나지 않았다([ ])" % n)
        run = first.get(("run", n))
        if run is None:
            problems.append("할 일 %d 의 'run: #%d' 커밋이 없다" % (n, n))
        if item["exempt"]:
            continue
        test = first.get(("test", n))
        if test is None:
            problems.append("할 일 %d 의 'test: #%d' 커밋이 없다(시험이 필요 없으면 할 일 줄에 'TDD 예외 — <까닭>')" % (n, n))
        elif run is not None and test > run:
            problems.append("할 일 %d 의 시험 커밋이 구현 커밋보다 뒤다" % n)
    for (step, n), _ in first.items():
        if n not in items:
            problems.append("할 일에 없는 번호의 커밋이 있다: %s #%d" % (step, n))
    return problems


def refs(worktree, folder, rules):
    """5 요구 번호(R1…)가 설계나 회고에서 모두 가리켜짐."""
    conf = rules["requirements_refs"]
    text = read(os.path.join(worktree, folder, "requirements.md"))
    if text is None:
        return ["requirements.md 가 없다"]
    ref = re.compile(conf["ref"])
    wanted = sorted(set(int(n) for line in section(text, conf["section"]) for n in ref.findall(line)))
    if not wanted:
        return ["requirements.md '## %s' 에 요구 번호(R1…)가 없다" % conf["section"]]
    seen = set()
    for name in conf["seen_in"]:
        body = read(os.path.join(worktree, folder, name)) or ""
        seen.update(int(n) for n in ref.findall(body))
    return ["요구 R%d 을 설계·회고 어디서도 가리키지 않는다" % n for n in wanted if n not in seen]


def clean(worktree):
    """6 작업 경로가 깨끗함."""
    out = chain.git(worktree, "status", "--porcelain", "--untracked-files=all")
    if out.returncode != 0:
        return ["git status 실패: %s" % out.stderr.strip()]
    return ["작업 경로가 깨끗하지 않다: %s" % line for line in out.stdout.splitlines() if line.strip()]


SHOWN = 3  # 경고에 보일 커밋 수


def under_req(worktree, rules, base, req):
    """경고(판정 아님): 제 req 아래에 base(리드 브랜치)에 없는 커밋 — 보통은 없다(긱은 리드 머리에서 갈라지고 흐름의 리베이스는
    제 req 부터만 옮긴다). 있으면 리드 브랜치를 다시 쓴 뒤 옛 꼴 리베이스로 따라온 옛 리드 커밋일 수 있다. 경고 글 목록."""
    done = chain.git(worktree, "log", "--format=%h %s", "%s..%s^" % (base, req))
    if done.returncode != 0:
        return ["제 req 아래 커밋을 보지 못했다(%s): %s" % (base, done.stderr.strip()[:200])]
    lines = [l for l in done.stdout.splitlines() if l.strip()]
    if not lines:
        return []
    title = re.compile(rules["title"])
    records = [l for l in lines if title.match(l.split(" ", 1)[1] if " " in l else "")]
    shown = "; ".join((records or lines)[:SHOWN]) + (" …" if len(records or lines) > SHOWN else "")
    return ["제 req 아래에 리드 브랜치(%s)에 없는 커밋 %d개(흐름 기록 커밋 %d개 — %s)가 있다 — 리드 브랜치를 다시 쓴 뒤 옛 꼴 "
            "리베이스로 따라온 옛 리드 커밋일 수 있다. 이대로 합치면 리드 브랜치에 두 벌로 들어간다 — 사람이 본다"
            % (base, len(lines), len(records), shown)]


def outside_warning(worktree, folder, rules):
    """경고(판정 아님): plan.md 에 범위 밖 절(rules plan_outside.section)이 없음 — 이 절이 설계에 꼭 있게 되기 전에 설계를 낸
    흐름일 수 있다. 끝 확인은 멈추지 않는다(도는 흐름을 깨지 않게). 규칙에 plan_outside 가 없거나 plan.md 가 없으면 보지 않는다
    (plan.md 없음은 검사 1·3 의 몫)."""
    conf = rules.get("plan_outside")
    if not conf:
        return []
    exists, lines = plan.outside(worktree, folder, rules)
    if not exists or lines is not None:
        return []
    return ["plan.md 에 '## %s' 절이 없다 — 이 절이 설계에 꼭 있게 되기 전(tools 0.1.11 전)에 낸 설계일 수 있다(판정 아님). "
            "이 흐름 때문에 범위 밖 파일·설정에 필요한 변경이 있는지 리드가 본다" % conf["section"]]


def run(worktree, rules, lead, flow, base=None):
    folder = folder_of(rules, lead, flow)
    found = chain.commits(worktree, rules, flow, folder)
    results = [
        (1, "기록 파일", records(worktree, folder, sizes.sized(rules, found))),
        (2, "단계 커밋 차례", order(worktree, rules, flow, found)),
        (3, "시험이 구현보다 먼저", tdd(worktree, folder, rules, found)),
        (5, "요구 번호 대조", refs(worktree, folder, rules)),
        (6, "깨끗한 작업 경로", clean(worktree)),
    ]
    checks = [{"n": n, "name": name, "ok": not problems, "problems": problems} for n, name, problems in results]
    warnings = under_req(worktree, rules, base, found[0]["sha"]) if base else []
    warnings += outside_warning(worktree, folder, rules)
    # size: 커밋으로 안 마지막 크기(libs/sizes.py — 크기 줄이 없는 옛 흐름은 normal). 끝 확인 4 가 작은 흐름의 설계 검토를 건너뛴다
    return {"ok": all(c["ok"] for c in checks), "folder": folder, "checks": checks, "warnings": warnings,
            "size": sizes.final(found)}
