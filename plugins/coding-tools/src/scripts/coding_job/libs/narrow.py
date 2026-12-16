"""좁은 검사(coding-job narrow, 긱) — done 전에 흐름이 바꾼 곳에 맞는 저장소의 좁은 검사(설정 verify.narrow)를 돌리고, 그 증거를
흐름 기록 폴더의 파일 하나(규칙 narrow.file)로 남긴다. guard 의 done 관문 narrow-checked 가 그 증거만 본다(guard 는 설정을 모른다 —
고를 검사는 여기서 정한다).

설정 verify.narrow: [{"paths": [글롭…], "run": [argv…]}, …] — 흐름이 바꾼 코드 파일(제 req 의 부모..HEAD, 코드 트리와 같은 정의)
가운데 하나라도 paths 글롭(libs/reuse.matches 와 같은 맞춤)에 걸리는 항목의 run 을 긱 작업 경로에서 차례로 돈다. 자리 표시
{worktree}·{flow}. 판정은 종료 코드만. 설정이 비었거나 맞는 항목이 없으면 그 까닭(none)을 증거에 적는다 — 관문은 증거가 있고 실패가
없는지만 본다.

증거(JSON): tree(코드 트리 — 기록 폴더만 뺀 정의, guard 도 같은 정의로 잰다: 긱 훅에는 verify.exclude 가 넘어가지 않는다), head,
files(흐름이 바꾼 코드 파일 수), checks[{paths, run, exit_code, seconds, tail}], none(검사를 고르지 않은 까닭 또는 null).
"""
import json
import os
import subprocess
import time

from coding_job.libs import reuse
from libs import codetree
from libs.errors import Stop
from libs.git import git

TAIL = 20  # 증거에 남기는 출력 끝 줄 수
SHOWN = 5  # 까닭에 보이는 경로 수


def guard_rules(rules):
    """guard 가 아는 정의(기록 폴더만 뺌)로 잴 규칙."""
    return dict(rules, exclude=[])


def _outside(path, left):
    return not any(path == x or path.startswith(x.rstrip("/") + "/") for x in left)


def changed(worktree, rules, base):
    """제 req 의 부모(base)..HEAD 에서 흐름이 바꾼 코드 파일(기록 폴더·verify.exclude 밖)."""
    done = git(worktree, "diff", "--name-only", "--no-renames", "-z", base, "HEAD")
    if done.returncode != 0:
        raise Stop("흐름이 바꾼 파일을 읽지 못했다: %s" % done.stderr.strip())
    left = codetree.left_out(rules)
    return sorted(p for p in done.stdout.split("\0") if p and _outside(p, left))


def dirty_code(worktree, rules):
    """커밋 안 된 변경(올린 것·안 올린 것·추적 안 된 파일) 가운데 기록 폴더 밖의 경로."""
    done = git(worktree, "status", "--porcelain", "-z", "--untracked-files=all")
    if done.returncode != 0:
        raise Stop("git status 실패: %s" % done.stderr.strip())
    left = codetree.left_out(guard_rules(rules))
    out, items, i = [], done.stdout.split("\0"), 0
    while i < len(items):
        item = items[i]
        i += 1
        if not item:
            continue
        if item[0] in "RC":
            i += 1  # 옮김의 옛 경로
        if _outside(item[3:], left):
            out.append(item[3:])
    return out


def pick(conf, files):
    """설정 항목 가운데 흐름이 바꾼 파일 하나라도 paths 에 걸리는 것."""
    return [one for one in conf if any(reuse.matches(f, one["paths"]) for f in files)]


def run(worktree, flow, rules, folder, base, conf, evidence):
    """좁은 검사를 돌리고 증거를 쓴다 — 결과(증거 + path·ok). 커밋 안 된 코드 변경이 있으면 멈춘다(증거는 커밋된 코드 트리에 묶인다)."""
    left = dirty_code(worktree, rules)
    if left:
        raise Stop("커밋 안 된 코드 변경이 있다 — 커밋한 뒤 narrow 를 부른다(증거는 커밋된 코드 트리에 묶인다): %s"
                   % ", ".join(left[:SHOWN]))
    files = changed(worktree, rules, base)
    chosen = pick(conf, files)
    checks = []
    for one in chosen:
        argv = [a.replace("{worktree}", worktree).replace("{flow}", flow) for a in one["run"]]
        started = time.time()
        try:
            done = subprocess.run(argv, cwd=worktree, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  universal_newlines=True, errors="replace")
            code, out = done.returncode, done.stdout
        except OSError as e:
            code, out = 127, "돌리지 못했다: %s" % e
        checks.append({"paths": one["paths"], "run": argv, "exit_code": code,
                       "seconds": int(round(time.time() - started)), "tail": out.splitlines()[-TAIL:]})
    none = None
    if not conf:
        none = "설정 verify.narrow 없음"
    elif not chosen:
        none = "흐름이 바꾼 코드 파일 %d개에 맞는 검사 없음" % len(files)
    data = {"tree": codetree.tree(worktree, "HEAD", guard_rules(rules)),
            "head": git(worktree, "rev-parse", "HEAD").stdout.strip(), "files": len(files), "checks": checks, "none": none}
    path = os.path.join(worktree, folder, evidence)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")
    return dict(data, path=os.path.join(folder, evidence), ok=all(c["exit_code"] == 0 for c in checks))
