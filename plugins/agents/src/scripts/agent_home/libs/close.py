"""에이전트 홈 치우기(close).

1. 그 홈으로 살아 있는 Claude 가 있으면 멈춘다(떠 있는 것의 살림을 지우지 않는다) — 이 폴더의 것이든, 같은 홈을 다른
   폴더에서 쓰는 것이든.
2. 홈(<폴더>/.agents/home/claude)을 지우고, 비게 된 .agents/home·.agents 폴더를 rmdir 로 걷는다(비지 않았으면 둔다).
3. 무시 목록의 /.agents/home/ 줄은 그 저장소의 다른 작업 경로(git worktree list)에 홈(.agents/home)이 하나도
   남지 않았을 때만 지운다. 다른 줄은 건드리지 않는다.
홈이 없으면 지운 것 없이(removed false) 3만 한다 — 다시 불러도 된다. 폴더가 없으면 아무것도 하지 않는다.
"""
import os

from agent_home.libs import sessions
from libs.errors import Stop
from agent_home.libs.home import IGNORE_LINE, Place

# 그 줄과 같은 줄만 빼고 다시 쓴다(권한·자리는 그대로 — 내용만 갈아 쓴다).
DROP_LINE = ('t=$(mktemp "$1.XXXXXX") || exit 1; '
             'awk -v l="$2" \'$0 != l\' "$1" > "$t" && cat "$t" > "$1"; c=$?; rm -f "$t"; exit $c')
# 비었을 때만 걷는다(rmdir 은 빈 폴더만 지운다).
PRUNE = 'rmdir "$1" 2>/dev/null; rmdir "$2" 2>/dev/null; exit 0'


def _worktrees(run, folder):
    out = run.ok(["git", "-C", folder, "worktree", "list", "--porcelain"])
    return [line[len("worktree "):] for line in out.splitlines() if line.startswith("worktree ")]


def _ignore_line(place):
    """무시 목록 줄을 어떻게 했는지: removed·kept·absent, 그리고 홈이 남은 다른 작업 경로들."""
    run = place.runner
    others = [path for path in _worktrees(run, place.folder)
              if path.rstrip("/") != place.folder and run.exists(os.path.join(path, ".agents", "home"))]
    common = run.ok(["git", "-C", place.folder, "rev-parse", "--path-format=absolute",
                     "--git-common-dir"]).strip()
    exclude = os.path.join(common, "info", "exclude")
    code, _, err = run.run(["grep", "-qxF", IGNORE_LINE, exclude])
    if code not in (0, 1):
        if not run.exists(exclude):
            return "absent", others
        raise Stop("%s 를 읽지 못했다: %s" % (exclude, err.strip()))
    if code == 1:
        return "absent", others
    if others:
        return "kept", others
    run.ok(["sh", "-c", DROP_LINE, "sh", exclude, IGNORE_LINE])
    return "removed", others


def close(folder, runner):
    place = Place(folder, runner)
    if not runner.exists(place.folder):
        return {"folder": place.folder, "home": place.home, "removed": False, "ignore_line": None,
                "other_homes": []}
    seen = sessions.every(place.folder, runner)
    _, entry = sessions.live(place.folder, runner, found=seen)
    if entry is not None:
        raise Stop("이 홈으로 살아 있는 Claude 가 있다(pid %s) — 내린 뒤에 치운다" % entry.get("pid"))
    shared = sessions.others(seen[1])
    if shared:  # 이 에이전트의 것은 아니어도 이 홈을 쓴다 — 치우면 그 세션의 홈이 사라진다
        raise Stop("이 홈을 쓰는 다른 Claude 가 살아 있다: %s — 내린 뒤에 치운다"
                   % ", ".join("%s(pid %s)" % (row["cwd"], row["pid"]) for row in shared))
    removed = runner.exists(place.home)
    if removed:
        runner.ok(["rm", "-r", place.home])
        parent = os.path.dirname(place.home)
        runner.ok(["sh", "-c", PRUNE, "sh", parent, os.path.dirname(parent)])
    line, others = _ignore_line(place)
    return {"folder": place.folder, "home": place.home, "removed": removed, "ignore_line": line,
            "other_homes": others}
