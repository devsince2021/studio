#!/usr/bin/env python3
"""영향 검사의 범위 — 기준 가지 대비 바뀐 파일에서 돌릴 시험 대상을 낸다(test.sh impact 가 부른다).

  python3 .agents/tools/impact.py <저장소 꼭대기> [--base <기준>]     기준 기본 main

바뀐 파일 = 기준과 HEAD 의 갈림점(merge-base) 대비 작업본 전부(커밋·스테이지·고침·지움, 무시되지 않은 새 파일, 옮김은 옛 이름과
새 이름 둘 다). 표준 출력에는 test.sh 대상 이름을 한 줄에 하나(<플러그인>/<패키지 폴더>·<플러그인>/<패키지 폴더>:<묶음>·
<플러그인>/libs·hooks·install·kit/<이름>), 전체를 돌아야 하면 'full' 한 줄. 표준 오류에는 바뀐 파일 수·대상 요약과 까닭 줄. 기준을 못 찾으면 종료 2.

범위 규칙(근거는 루트 AGENTS.md "시험" — 영향 검사):
- 패키지 코드 plugins/<P>/src/scripts/<pkg>/ → 그 패키지 시험 + 그 패키지를 진짜로 부르는 쪽(WEAVERS 를 거꾸로, 건너건너까지).
  부르는 쪽의 시험은 아래 패키지를 가짜로 바꾸지 않고 진짜 입구를 부른다(agents agent 시험은 진짜 place workspace 를, runbook 케이스
  시험은 진짜 tasks task 를). 표의 정본은 구조 검사 structure.py 의 WEAVERS(경계 3) — 시험이 둘을 맞춰 본다.
- 플러그인 공용 자리 src/scripts/libs/ 와 플러그인 한 자리 파일(src/ 의 rules·presets·hooks·skills·.env.*, .claude-plugin/) →
  그 플러그인 시험 전부 + 그 플러그인 패키지를 부르는 밖의 쪽.
- 시험만 plugins/<P>/test/scripts/<폴더>/ → 그 폴더만(시험 자료 fake-claude 등도). test/ 아래 다른 자리 → 그 플러그인 시험 전부.
- 플러그인 꼭대기 문서·개발 기록(README.md·AGENTS.md·CLAUDE.md·.agents/) → 시험 없음. 패키지 README·스킬 문서는 시험이 읽으니
  위 패키지·플러그인 규칙을 따른다.
- 저장소 도구(.agents/tools) → 그 도구의 시험(kit/<이름>), install.sh → install, .claude/ → hooks.
- 시험 틀(conftest.py·requirements-test.txt)과 어디에도 맞지 않는 자리 → full(놓치는 것보다 더 도는 편).
- 문서(루트 README·AGENTS·CLAUDE·LICENSE·.gitignore·.agents 의 rules·guides·decisions·todo)·in_test.sh → 시험 없음.
- 묶음 표: 시험 폴더에 groups.json 이 있으면 그 폴더는 시험 파일 test_<묶음>.py 하나가 묶음 하나다. 위 규칙이 그 폴더를 고를 때
  묶음만 고를 수 있으면 '<플러그인>/<폴더>:<묶음>' 으로 낸다 — 패키지 코드는 표 sources(패키지 안 경로 → 묶음, always 의 묶음은
  표에 있는 소스마다 함께), 시험 파일 test_<묶음>.py 는 그 묶음(과 그 파일을 import 하는 묶음), 부르는 쪽으로 닫힐 때는 표
  callees(불린 이름 → 묶음). 표에 없는 소스·불린 이름, 공용 도우미·표 자체, 플러그인 전체 규칙은 그 폴더 전부.
시험 폴더가 없는 대상(시험 없는 패키지, 공개판의 install·kit·훅 시험)은 고르지 않는다.
가벼운 공통 검사(불러 보기·스킬 수·구조 검사·validate)는 test.sh 가 영향 검사마다 늘 돈다 — 여기서 정하지 않는다.
"""
import fnmatch
import json
import os
import re
import subprocess
import sys

FULL = "full"

# 축 안·축 사이에서 엮는 패키지가 입구로 부르는 상대(부르는 이름) — 구조 검사 structure.py 의 WEAVERS 와 같아야 한다(시험이 본다).
WEAVERS = {
    ("place", "workspace"): {"machines", "project"},
    ("agents", "agent"): {"agent-home", "agent-auth", "worker-thread", "hierarchy", "scheduler", "notify", "workspace"},
    ("tasks", "task"): {"requirements", "progress", "history", "carry"},
    ("coding-tools", "coding-job"): {"gig", "review", "inspect", "merge", "guard"},
    ("runbook", "open-flow-from-task"): {"task", "coding-job"},
    ("runbook", "keep-task-in-step-with-flow"): {"task", "coding-job"},
}
# WEAVERS 밖에서 플러그인 코드를 불러 쓰는 시험 — (플러그인, 패키지 폴더 또는 libs): 대상 이름들.
# 이 저장소 훅(.claude/hooks/common.py)이 coding-tools 의 src/scripts 를 import 길에 두고 guard 의 libs(와 그것이 쓰는 공용 libs)를 불러 쓴다.
USERS = {
    ("coding-tools", "guard"): {"hooks"},
    ("coding-tools", "libs"): {"hooks"},
}
# 자리(fnmatch 꼴, * 는 / 도 넘는다) → 더 돌 대상. 플러그인 규칙과 따로 더한다(데이터 파일을 읽는 시험).
READERS = [
    (".claude-plugin/marketplace.json", {"install", "agents/agent", "agents/agent_home"}),  # 모음 목록 — install·agent·agent-home 시험이 읽는다
    ("plugins/*/.claude-plugin/plugin.json", {"install"}),  # 플러그인 판 — install 시험이 읽는다
    ("plugins/agents/src/presets/agent-home.json", {"install"}),  # 의존 플러그인 목록의 정본 — install 시험이 읽는다
    ("plugins/runbook/src/hooks/*", {"kit/bundle_hooks"}),  # 묶은 훅 — bundle_hooks 시험이 실제 묶음을 --check 한다
    ("plugins/runbook/src/scripts/*/hooks.json", {"kit/bundle_hooks"}),
]
# 저장소 도구 — 자리(fnmatch) → 대상. 위에서부터 첫 맞음.
TOOLS = [
    (".agents/tools/structure.py", {"kit/structure"}),
    (".agents/tools/bundle_hooks.py", {"kit/bundle_hooks", "kit/structure"}),  # 구조 검사가 bundle_hooks 를 불러 쓴다
    (".agents/tools/import_check.py", {"kit/import_check"}),
    (".agents/tools/test.sh", {"kit/test_sh"}),
    (".agents/tools/impact.py", {"kit/test_sh"}),
    (".agents/tools/publish/*", {"kit/publish"}),
    (".agents/tools/tests/install/*", {"install"}),
    ("install.sh", {"install"}),
    (".claude/*", {"hooks"}),
]
EVERYTHING = ["conftest.py", ".agents/tools/requirements-test.txt"]  # 시험 틀 — 모든 시험이 걸린다
NO_TESTS = ["README.md", "AGENTS.md", "CLAUDE.md", "LICENSE", ".gitignore", ".agents/decisions.md",
            ".agents/rules/*", ".agents/guides/*", ".agents/todo/*", ".agents/tools/in_test.sh"]
PLUGIN_DOCS = ["README.md", "AGENTS.md", "CLAUDE.md"]  # 플러그인 꼭대기의 문서 — 시험이 읽지 않는다
GROUPS = "groups.json"  # 시험 폴더의 묶음 표 — 시험 파일 test_<묶음>.py 마다 묶음 하나


class BaseError(Exception):
    pass


def git(root, *args):
    done = subprocess.run(["git", "-C", root] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True)
    if done.returncode != 0:
        raise BaseError((done.stderr or done.stdout).strip())
    return done.stdout


def changed(root, base):
    """기준과 HEAD 의 갈림점 대비 바뀐 파일(저장소 꼭대기 기준 경로, 정렬)."""
    try:
        git(root, "rev-parse", "--verify", "--quiet", base + "^{commit}")
        fork = git(root, "merge-base", base, "HEAD").strip()
    except BaseError as error:
        raise BaseError("기준을 찾지 못했다: %s (%s)" % (base, error))
    files = set(git(root, "diff", "--name-only", "--no-renames", fork).split("\n"))
    files |= set(git(root, "ls-files", "--others", "--exclude-standard").split("\n"))
    return sorted(f for f in files if f)


def folder_of(name):
    return name.replace("-", "_")


def test_dirs(root, plugin):
    """플러그인의 시험 폴더 이름들(test/scripts/<폴더>)."""
    base = os.path.join(root, "plugins", plugin, "test", "scripts")
    if not os.path.isdir(base):
        return []
    return sorted(d for d in os.listdir(base) if os.path.isdir(os.path.join(base, d)) and not d.startswith((".", "__")))


def owner(root, called):
    """부르는 이름 → (플러그인, 패키지 폴더). 패키지 폴더는 하이픈을 밑줄로, 표준 라이브러리를 가리면 끝 밑줄(inspect_)."""
    plugins = sorted(os.listdir(os.path.join(root, "plugins"))) if os.path.isdir(os.path.join(root, "plugins")) else []
    for plugin in plugins:
        for folder in (folder_of(called), folder_of(called) + "_"):
            if os.path.isdir(os.path.join(root, "plugins", plugin, "src", "scripts", folder)):
                return plugin, folder
    return None


def callers(root):
    """(플러그인, 불린 패키지 폴더) → (부르는 쪽 대상 이름, 부르는 이름)들(한 겹). USERS 는 부르는 이름 없이(None)."""
    found = {}
    for (plugin, weaver), called in WEAVERS.items():
        here = owner(root, weaver)
        caller = "%s/%s" % here if here else "%s/%s" % (plugin, folder_of(weaver))
        for name in called:
            target = owner(root, name)
            if target:
                found.setdefault(target, set()).add((caller, name))
    for key, users in USERS.items():
        found.setdefault(key, set()).update((user, None) for user in users)
    return found


def groups_of(root, plugin, folder):
    """시험 폴더의 묶음 표(groups.json) — 없거나 읽지 못하면 None(그 폴더는 통째로 돈다)."""
    path = os.path.join(root, "plugins", plugin, "test", "scripts", folder, GROUPS)
    try:
        with open(path, encoding="utf-8") as f:
            table = json.load(f)
    except (OSError, ValueError):
        return None
    return table if isinstance(table, dict) and isinstance(table.get("groups"), dict) else None


def importers(root, plugin, folder, group):
    """묶음 파일 test_<group>.py 를 import 하는 다른 묶음들(그 파일의 시험 클래스를 물려받거나 가져다 쓴다) — 거슬러 끝까지
    (test_watch 를 test_far 가, test_far 를 test_reach 가 가져다 쓰면 셋 다)."""
    base = os.path.join(root, "plugins", plugin, "test", "scripts", folder)
    texts = {}
    for name in sorted(os.listdir(base)):
        if name.startswith("test_") and name.endswith(".py"):
            with open(os.path.join(base, name), encoding="utf-8") as f:
                texts[name[len("test_"):-len(".py")]] = f.read()
    found, todo = set(), [group]
    while todo:
        pattern = re.compile(r"^\s*(?:from|import)\s+test_%s\b" % re.escape(todo.pop()), re.M)
        for other, text in texts.items():
            if other != group and other not in found and pattern.search(text):
                found.add(other)
                todo.append(other)
    return found


def narrowed(root, target, key, value):
    """폴더 대상 하나를 묶음 표의 key(sources·callees) 칸으로 좁힌다. 표나 그 칸에 없으면 폴더 통째(그대로)."""
    if "/" not in target or value is None:
        return {target}
    plugin, _, folder = target.partition("/")
    table = groups_of(root, plugin, folder)
    picked = (table or {}).get(key, {}).get(value)
    if not isinstance(picked, list):
        return {target}
    if key == "sources":
        picked = picked + list(table.get("always", []))
    return set("%s:%s" % (target, group) for group in picked)


def folder_target(target):
    """묶음 대상 <플러그인>/<폴더>:<묶음> → 그 폴더 대상."""
    return target.partition(":")[0]


def close(root, start):
    """대상들에서 부르는 쪽을 건너건너 모은다. 부르는 쪽 폴더에 묶음 표가 있으면 그 표의 callees 로 좁힌다."""
    table = callers(root)
    seen = set(start)
    todo = [folder_target(t) for t in start]
    climbed = set()
    while todo:
        target = todo.pop()
        if target in climbed or "/" not in target:
            continue
        climbed.add(target)
        plugin, _, folder = target.partition("/")
        for up, called in table.get((plugin, folder), ()):
            seen |= narrowed(root, up, "callees", called)
            todo.append(up)
    return seen


def whole_plugin(root, plugin):
    """플러그인 시험 전부 + 그 플러그인 패키지(와 공용 libs)를 부르는 쪽."""
    keys = set("%s/%s" % (plugin, d) for d in test_dirs(root, plugin))
    scripts = os.path.join(root, "plugins", plugin, "src", "scripts")
    if os.path.isdir(scripts):
        keys |= set("%s/%s" % (plugin, d) for d in os.listdir(scripts) if os.path.isdir(os.path.join(scripts, d)))
    return keys


def matches(rel, patterns):
    return any(fnmatch.fnmatchcase(rel, p) for p in patterns)


def plugin_file(root, rel, notes):
    """plugins/<P>/… 하나 → (대상 이름 모음, 부르는 쪽까지 닫을지). None 이면 full. 시험만 바뀌면 닫지 않는다."""
    parts = rel.split("/")
    plugin = parts[1] if len(parts) > 1 else ""
    if len(parts) < 3 or not os.path.isdir(os.path.join(root, "plugins", plugin)):
        notes.append("%s — 없는 플러그인 자리라 전체" % rel)
        return None
    rest = parts[2:]
    if rest[0] in PLUGIN_DOCS and len(rest) == 1 or rest[0] == ".agents":
        return set(), False
    if rest[0] == "test":
        if len(rest) >= 4 and rest[1] == "scripts" and os.path.isdir(os.path.join(root, "plugins", plugin, "test", "scripts", rest[2])):
            folder = "%s/%s" % (plugin, rest[2])
            group = rest[3][len("test_"):-len(".py")] if len(rest) == 4 and rest[3].startswith("test_") and rest[3].endswith(".py") else None
            if group and group in ((groups_of(root, plugin, rest[2]) or {}).get("groups") or {}):
                return set("%s:%s" % (folder, g) for g in {group} | importers(root, plugin, rest[2], group)), False
            return {folder}, False
        return set("%s/%s" % (plugin, d) for d in test_dirs(root, plugin)), False
    if rest[0] == "src" and len(rest) >= 4 and rest[1] == "scripts" and rest[2] != "libs":
        if os.path.isdir(os.path.join(root, "plugins", plugin, "test", "scripts", rest[2])):
            return narrowed(root, "%s/%s" % (plugin, rest[2]), "sources", "/".join(rest[3:])), True
        notes.append("%s — 시험 폴더가 없는 패키지라 플러그인 %s 전부" % (rel, plugin))
    return whole_plugin(root, plugin), True


def test_folder(target):
    """대상 이름 → 그 시험 폴더(꼭대기 기준). test.sh dirs_for 와 같은 자리."""
    if target == "hooks":
        return os.path.join(".claude", "hooks", "tests")
    if target == "install":
        return os.path.join(".agents", "tools", "tests", "install")
    if target.startswith("kit/"):
        return os.path.join(".agents", "tools", "tests", target[len("kit/"):])
    plugin, _, folder = target.partition("/")
    folder, _, group = folder.partition(":")
    if group:
        return os.path.join("plugins", plugin, "test", "scripts", folder, "test_%s.py" % group)
    return os.path.join("plugins", plugin, "test", "scripts", folder)


def targets(root, files):
    """바뀐 파일들 → (대상 이름 목록, 까닭 줄들). 전체면 ([FULL], 까닭)."""
    notes = []
    picked = set()  # 부르는 쪽까지 닫을 것(코드·데이터)
    plain = set()  # 그대로 돌 것(시험만 바뀐 폴더·도구 시험)
    for rel in files:
        extra = set()
        for pattern, more in READERS:
            if fnmatch.fnmatchcase(rel, pattern):
                extra |= more
        if rel in EVERYTHING:
            notes.append("%s — 시험 틀이라 전체" % rel)
            return [FULL], notes
        closes = False
        if rel.startswith("plugins/"):
            got = plugin_file(root, rel, notes)
            if got is None:
                return [FULL], notes
            got, closes = got
        elif rel.startswith(".agents/tools/tests/"):
            name = rel.split("/")[3] if len(rel.split("/")) > 4 else ""
            got = {"install"} if name == "install" else ({"kit/" + name} if name else set())
            if not name or not os.path.isdir(os.path.join(root, ".agents", "tools", "tests", name)):
                notes.append("%s — 모르는 도구 시험 자리라 전체" % rel)
                return [FULL], notes
        else:
            got = next((set(t) for p, t in TOOLS if fnmatch.fnmatchcase(rel, p)), None)
            if got is None:
                if matches(rel, NO_TESTS) or extra:
                    got = set()
                else:
                    notes.append("%s — 규칙에 없는 자리라 전체" % rel)
                    return [FULL], notes
        (picked if closes else plain).update(got)
        picked |= extra
    closed = close(root, picked) | plain
    whole = set(t for t in closed if ":" not in t)
    real = set()
    for target in closed:
        if ":" in target and folder_target(target) in whole:
            continue  # 그 폴더를 통째로 돈다 — 묶음은 그 안에 든다
        if not os.path.exists(os.path.join(root, test_folder(target))):
            continue  # 시험 폴더가 없다 — 시험 없는 패키지(부르는 쪽만 돈다), 공개판의 install·kit·훅 시험
        real.add(target)
    return sorted(real), notes


def main(argv):
    args = list(argv)
    base = "main"
    if "--base" in args:
        i = args.index("--base")
        if i + 1 >= len(args):
            print("impact.py: --base 에 기준이 없다", file=sys.stderr)
            return 2
        base = args[i + 1]
        del args[i:i + 2]
    if len(args) != 1:
        print("쓰는 법: impact.py <저장소 꼭대기> [--base <기준>]", file=sys.stderr)
        return 2
    root = args[0]
    try:
        files = changed(root, base)
    except BaseError as error:
        print("impact.py: %s" % error, file=sys.stderr)
        return 2
    found, notes = targets(root, files)
    for line in notes:
        print("impact: " + line, file=sys.stderr)
    shown = "전체" if found == [FULL] else (" ".join(found) if found else "없음(공통 검사만)")
    print("impact: 기준 %s 대비 바뀐 파일 %d개 → 시험 대상 %s" % (base, len(files), shown), file=sys.stderr)
    for target in found:
        print(target)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
