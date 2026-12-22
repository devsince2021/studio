"""이 흐름의 커밋 찾기 — coding-job(리드·긱 명령)·guard(긱·리드 훅)·inspect(끝 확인)가 같이 쓰는 한 벌(패키지를 모른다).

흐름 한 번의 커밋 = rev(기본 HEAD)에서 거슬러 제 req 커밋까지(그 커밋 포함). 제 req 는 제목이 '<흐름> req:' 이면서 제 기록
폴더(리드가 든 자리, `.agents/coding-jobs/<리드>/<흐름>/`)의 requirements.md 를 건드린 커밋이다 — 리드들이 같은 바탕을 받아
다른 리드의 같은 이름 흐름 커밋이 이력에 들기 때문에 제목만으로는 가리지 못한다. 그 사이의 커밋은 모두 그 흐름의 것이다(긱
브랜치는 리베이스·앞으로만 합침으로 한 줄). 흐름 안에 병합 커밋이 있으면(다른 가지를 받음) 첫째 부모 줄만 걷는다 — 다른 부모
쪽 커밋은 그 흐름의 것이 아니다(병합 커밋은 parents 가 둘 이상이고 단계는 없다, 끝 확인이 따로 본다). 결과 꼴(새것부터/오래된 것부터, 못 찾을 때 None/멈춤)은 부르는 쪽이 고른다. at(libs/at.py)을 주면 그 기기의 작업 경로에서 읽는다.
"""
import re

from libs import sizes
from libs.git import git

REQ_FILE = "requirements.md"


def own_req(worktree, sha, folder, at=None):
    """sha 가 이 흐름의 req 커밋인가 — 그 커밋이 제 기록 폴더(folder)의 requirements.md 를 건드렸는가. open 이 req 커밋을
    늘 그 파일 하나로 남기므로 고치기 전에 연 흐름도 같다."""
    done = git(worktree, "diff-tree", "--root", "--no-commit-id", "--name-only", "-r", sha, "--",
               folder.rstrip("/") + "/" + REQ_FILE, at=at)
    return done.returncode == 0 and bool(done.stdout.strip())


def todo_numbers(rules, rest):
    """제목 rest(콜론 뒤)의 할 일 번호 — 맨 앞에 이어진 '#N' 묶음만 읽는다(규칙 todo 는 그 낱말 하나의 꼴, 앞에서부터 차례로
    맞추고 처음 안 맞는 자리에서 멈춘다). '#5 결함 대조 — #239 원자료' 는 [5] — 설명 속 '#239'(보고서·다른 저장소 번호)는
    할 일이 아니다. 묶음은 '#' 로 시작하는 낱말이 이어진 동안이고, 그 가운데 번호 꼴(무리 1)만 할 일로 읽는다 — '#6 #7a #7' 은
    [6, 7]('#7a' 는 건너뛰되 묶음은 잇는다). guard 관문·flowlog(inspect·coding-job)가 이 한 벌을 쓴다."""
    token = re.compile(rules["todo"])
    found, at = [], 0
    while True:
        m = token.match(rest, at)
        if not m or m.end() == at:
            return found
        if m.group(1):
            found.append(int(m.group(1)))
        at = m.end()


def commits(worktree, flow, folder, rules=None, rev="HEAD", since=None, at=None):
    """(커밋 [{sha,title,step,todos,time,parents,size}] 오래된 것부터 — 첫째 부모 줄(--first-parent) — 제 req 를 못 찾으면 None, git 실패 글 또는 None).
    rules(규칙 파일의 title·todo·steps)를 주면 제목을 그 꼴로 읽어 단계·할 일 번호(todo 인 단계만)를 채우고, 안 주면 제목이 '<흐름> req:' 로
    시작하는 것만 req 로 본다(단계 칸은 req 만, todos 는 빈 목록). since 를 주면 since..rev 에서만 찾는다. size 는 그 커밋 뒤의
    흐름 크기(libs/sizes.py — req 본문의 크기 줄과 size 커밋, rules 를 줄 때만 size 커밋을 읽는다)."""
    done = git(worktree, "log", "--first-parent", "--format=%H%x1f%P%x1f%s%x1f%ct%x1f%b%x1e", ("%s..%s" % (since, rev)) if since else rev, at=at)
    if done.returncode != 0:
        return None, done.stderr.strip()
    title = re.compile(rules["title"]) if rules else None
    # 할 일 번호는 규칙에서 todo 인 단계(test·run — 제목 머리 '<흐름> <단계>: #N …')에서만 읽는다. 다른 단계 제목의 자유글에
    # 든 '#N'(req 요구사항 제목의 앞선 흐름 번호 등)은 할 일 번호가 아니다 — 읽으면 끝 확인이 '할 일에 없는 번호' 로 막는다.
    todo_steps = set(s["name"] for s in rules.get("steps", []) if s.get("todo")) if rules else set()
    out = []
    for record in done.stdout.split("\x1e"):
        record = record.strip("\n")
        if not record:
            continue
        sha, parents, subject, when, body = record.split("\x1f", 4)
        if title:
            m = title.match(subject)
            step = m.group("step") if m and m.group("flow") == flow else None
            todos = todo_numbers(rules, m.group("rest")) if m and step in todo_steps else []
            rest = m.group("rest") if m else ""
        else:
            step = "req" if subject.startswith("%s req:" % flow) else None
            todos, rest = [], ""
        out.append({"sha": sha, "title": subject, "step": step, "time": int(when), "todos": todos,
                    "parents": parents.split(), "body": body, "rest": rest})
        if step == "req":
            if own_req(worktree, sha, folder, at):
                found = sizes.mark(rules, list(reversed(out)))
                for c in found:
                    c.pop("body", None)
                    c.pop("rest", None)
                return found, None
            out[-1]["step"] = None  # 다른 리드(또는 옛) 같은 이름 흐름의 req — 제 것이 아니다
    return None, None
