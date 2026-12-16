"""리드 가지 커밋이 열린 흐름의 앞 통과 재사용을 깨는가 — 리드 PreToolUse(pretool.judge_lead)가 부른다.

커밋에 실릴 경로(인덱스, `-a`·경로 인자면 그 몫까지) 가운데 흐름 설정 verify.reuse_never 글롭에 걸리는 것이 있고, 같은 리드 작업
경로가 연 흐름 가운데 검증 중(check 뒤 통과 확인 전 — 기록 없음·도는 중·통과)이거나 pass 인 흐름이 있으면 막을 까닭을 준다. 그
흐름들은 리베이스 뒤 앞 통과를 다시 쓰지 못하고 검증을 다시 돈다(coding-job libs/reuse.py — 같은 글롭 맞춤 libs/reusenever.py).
흐름 상태는 리드 턴 끝 훅과 같은 한 벌(stop.turn_of). 우회는 커밋 명령 앞 환경 변수 ALLOW_ENV=1.
지나간다: git commit 이 아님·우회 표시·긱 작업 경로(흐름 가지)의 커밋·흐름 없음·흐름의 리드 브랜치가 아닌 가지·걸린 경로 없음·
그런 흐름 없음. 판정 중 오류(설정·git 읽기 등)는 막지 않고 지나간다.
"""
import os

from guard.libs import flowrules, stop
from libs import reusenever

ALLOW_ENV = "CODING_JOB_ALLOW_REUSE_BREAK"
SHOWN = 3  # 막는 글에 보이는 걸린 경로 수
VALUE_LONG = {"--message", "--file", "--reuse-message", "--reedit-message", "--author", "--date", "--cleanup",
              "--fixup", "--squash", "--template", "--trailer", "--pathspec-from-file", "--gpg-sign"}
VALUE_SHORT = "mFcCt"  # 값을 받는 짧은 옵션(붙여 쓰면 그 뒤 글자가 값)
VERIFYING = ("none", "running", "passed")  # check 뒤 검증 기록 상태 가운데 앞 통과로 이어질 수 있는 것(failed·dead 는 아님)


def _lines(worktree, *args):
    done = flowrules.git(worktree, *args)
    if done.returncode != 0:
        raise RuntimeError(done.stderr.strip())
    return set(x for x in done.stdout.split("\n") if x.strip())


def _parse(args):
    """커밋 인자 → (모두 싣기 -a, 인덱스도 싣기 -i, 경로 인자)."""
    every, include, specs, i = False, False, [], 0
    while i < len(args):
        word = args[i]
        if word == "--":
            specs += args[i + 1:]
            break
        if word.startswith("--"):
            key = word.split("=", 1)[0]
            if key == "--all":
                every = True
            elif key == "--include":
                include = True
            elif key in VALUE_LONG and "=" not in word:
                i += 1
        elif word.startswith("-") and len(word) > 1:
            for at, letter in enumerate(word[1:]):
                if letter == "a":
                    every = True
                elif letter == "i":
                    include = True
                elif letter in VALUE_SHORT:
                    if at == len(word) - 2:
                        i += 1  # 값은 다음 낱말
                    break
        else:
            specs.append(word)
        i += 1
    return every, include, specs


def commit_paths(worktree, args):
    """이 커밋에 실릴 경로(저장소 꼭대기 기준). 경로 인자면 그 경로의 바뀜(-i 면 인덱스도), -a 면 인덱스와 추적된 파일의 바뀜."""
    every, include, specs = _parse(args)
    if specs:
        found = _lines(worktree, "diff", "--name-only", "HEAD", "--", *specs)
        found |= _lines(worktree, "diff", "--cached", "--name-only", "--", *specs)
        return found | (_lines(worktree, "diff", "--cached", "--name-only") if include else set())
    found = _lines(worktree, "diff", "--cached", "--name-only")
    return found | (_lines(worktree, "diff", "--name-only") if every else set())


def _verifying(turn):
    last = turn.get("last")
    if last == "pass":
        return True
    if last != "check":
        return False
    verify = turn.get("verify")
    return verify is None or verify.get("state") in VERIFYING  # 기록 없음 = 밖에 맡긴 검증을 기다림


def problem(rules, cmd, call, here):
    """막을 까닭(한 줄) 또는 None. here: 커밋하는 자리(-C 를 푼 것). 오류는 None."""
    if call.get("sub") != "commit" or (cmd.get("env") or {}).get(ALLOW_ENV) == "1":
        return None
    try:
        return _problem(rules, call, here)
    except Exception:  # 판정 중 오류는 막지 않는다
        return None


def _problem(rules, call, here):
    if here is None or not os.path.isdir(here) or flowrules.gig_of(rules, here) is not None:
        return None  # 풀 수 없는 자리·흐름 가지(긱 작업 경로)
    root = flowrules.top(here)
    gigs = stop.gigs_of(rules, root) if root else []
    if not gigs:
        return None
    branch = flowrules.branch(root)
    paths = sorted(commit_paths(root, call["args"]))
    if not paths:
        return None
    home_dir = stop.home()
    hit, flows = set(), []
    for gig in gigs:
        if stop._record(rules, root, gig).get("lead_branch") not in (None, branch):
            continue  # 그 흐름의 바탕이 아닌 가지
        globs = reusenever.of_flow(rules, root, gig["lead"], gig.get("records"))
        mine = [p for p in paths if reusenever.matches(p, globs)]
        if not mine:
            continue
        turn = stop.turn_of(stop.flow_rules(rules, root, gig), gig, home_dir, root)
        if _verifying(turn):
            flows.append(gig["flow"])
            hit.update(mine)
    if not flows:
        return None
    shown = sorted(hit)
    more = " 외 %d개" % (len(shown) - SHOWN) if len(shown) > SHOWN else ""
    return ("리드 가지 커밋 막힘 — 흐름 %d개(%s)의 검증 통과를 다시 쓸 수 없게 된다(verify.reuse_never: %s%s) — 그 흐름들을 먼저 "
            "합치거나, 그래도 넣으려면 %s=1 git commit …" % (len(flows), ", ".join(flows), ", ".join(shown[:SHOWN]), more,
                                                      ALLOW_ENV))
