#!/bin/sh
# 시험을 한 번에 돈다 — 전체 시험은 /usr/bin/python3(맥 기본 3.9) 한 판, 최신 python3 은 불러 보기(import_check.py)만.
# 작업 중에는 영향 검사(impact), 합치기·판 올림 직전에 전체 검사(full) 한 번(루트 AGENTS.md "시험").
#   sh .agents/tools/test.sh impact [--base <기준>]  영향 검사 — 기준(기본 main)과의 갈림점 대비 바뀐 파일(커밋·고침·새 파일)의
#                                      패키지와 그것을 부르는 쪽 시험만(범위 규칙은 .agents/tools/impact.py 머리 주석). 가벼운 공통
#                                      검사(불러 보기·스킬 수·구조 검사·validate)는 늘 함께. 돌 시험이 없으면 공통 검사만
#   sh .agents/tools/test.sh full            전체 검사 — 인자 없는 실행과 같다
#   sh .agents/tools/test.sh                 전체 검사(기본) — 모든 패키지 + 이 저장소 훅 시험(.claude/hooks/tests)
#   sh .agents/tools/test.sh coding-tools    한 플러그인의 패키지들(place·agents·tasks·coding-tools·runbook·duties·codex·branding-tools·3d-modeling-tools)
#   sh .agents/tools/test.sh coding-tools/guard  한 패키지(부르는 이름 coding-tools/coding-job 도 폴더 이름 coding-tools/coding_job 도
#                                      받는다 — test/scripts/<폴더>, 하이픈은 밑줄로, inspect 는 inspect_), coding-tools/libs 는 그 플러그인 공용 자리
#   sh .agents/tools/test.sh agents/agent:move  묶음 하나 — 묶음 표(시험 폴더의 groups.json)가 있는 폴더의 시험 파일 test_<묶음>.py
#   sh .agents/tools/test.sh hooks           이 저장소 훅 시험만
#   sh .agents/tools/test.sh install         모음 꼭대기 install.sh 시험만(.agents/tools/tests/install — 가짜 claude)
#   sh .agents/tools/test.sh kit/<이름>      저장소 도구 시험 하나(structure·bundle_hooks·publish·import_check·test_sh)
#   sh .agents/tools/test.sh kit             저장소 도구 시험만(.agents/tools/tests/structure — 구조 검사, .agents/tools/tests/bundle_hooks — runbook 훅 묶기, …/publish — 공개판 내보내기, …/import_check·test_sh — 최신판 불러 보기·이 입구의 판 나눔)
#   --list                             돌 시험 폴더·파일만 한 줄에 하나 보이고 끝낸다(돌리지 않는다 — impact 가 고른 범위 보기)
#   --no-validate                      끝의 claude plugin validate(저장소와 플러그인 아홉)를 끈다
#   --serial                           동시 실행 없이 패키지마다 unittest discover 로 차례로(옛 방식)
#   --both                             전체 시험을 최신 python3 으로도 한 판 더(옛 두 판 실행 — 최소 판을 올리거나 최신판에서만
#                                      나는 실패를 좇을 때). 불러 보기는 그대로 돈다
#   --workers N                        pytest-xdist 일꾼 수(기본: 단위 수 RUN_UNITS(없으면 1)의 두 배 — 단위의 CPU 안. --both 면
#                                      파이썬 하나당 단위 수 — 두 파이썬 합쳐 같은 CPU. 두 단위로:
#                                      RUN_UNITS=2 <잠금 스크립트> <이름> sh .agents/tools/test.sh — 잠금도 같은 값으로 잡는다)
#                                      단위를 늘리는 표준은 이 환경 RUN_UNITS 하나(잠금의 --units 는 자식에게 넘기지 않는다).
#                                      N 은 기기 단위 수(잠금 스크립트가 읽는 값) 이하 — 넘으면 잠금이 거절한다
#   --durations N                      느린 시험 N 개를 보인다(--both 면 파이썬마다)
# 기본은 동시 실행: 저장소 안 venv(.agents/tools/.venv/py<판>, 커밋 제외)에 .agents/tools/requirements-test.txt 의 고정한
# pytest·pytest-xdist 를 깔고(없거나 요구 파일이 바뀌었을 때만), 대상 시험 폴더 전부를 한 pytest 로 일꾼에 나눠
# (--dist loadgroup) 돈다 — 파일 하나가 한 일꾼에(옛 loadfile 과 같다), conftest.py 의 SPLIT 폴더(agents·coding_job 시험)만 시험 하나씩
# 여러 일꾼에(가장 큰 파일이 꼬리가 되지 않게). 시험 코드는 unittest 꼴 그대로다(저장소 꼭대기 conftest.py 가 플러그인마다
# 같은 이름의 모듈 libs·<패키지> 를 시험 파일마다 따로 담는다). venv 를 못 만들거나 못 깔면(네트워크 없음 등) 그 파이썬은
# 옛 차례 실행으로 돌고 한 줄 알린다. 기기의 파이썬에는 아무것도 깔지 않는다.
# 최신 python3 은 전체 시험과 함께 plugins/ 아래 파이썬 파일을 모두 컴파일하고 운영 모듈(src/scripts)을 모두 불러 본다
# (.agents/tools/import_check.py — 최신판에서 빠진 표준 모듈·이름을 잡는다, 1초 안팎) — 줄 'import-check <판> <모듈 수> OK|FAIL'.
# 줄마다 '<플러그인>/<패키지> <파이썬 판> <시험 수> <초>s OK|FAIL' — 초는 그 폴더 시험들이 걸린 시간의 합(동시 실행은 junit 의
# 시험마다 시간(준비·정리 포함)을 더한 것 — 일꾼에 나눠 도니 벽시계가 아니다, 차례 실행은 unittest 의 'Ran … in X'), 끝 줄
# 'time <초>s' 는 이 실행 전체의 벽시계. --durations N 이면 느린 시험 N 개와 느린 시험 파일 N 개(파일마다 합 — 파일 하나가 일꾼
# 하나에 가니 가장 긴 파일이 벽시계의 바닥)도 보인다. 하나라도 실패하면 그 시험의 출력을 보이고 종료 1, 모르는 대상은 종료 2.
# 시험 중 바이트코드는 이 실행의 임시 자리(PYTHONPYCACHEPREFIX)에 — 저장소에 __pycache__ 를 만들지 않고, 끝에 남은 것도 치운다.
# 시험은 진짜 세팅 파일(.claude/studio.local.json)을 읽지 않는다 — STUDIO_SETTINGS 를 없는 경로로 깔아 둔다
# (시험마다 임시 세팅 파일이나 임시 저장소를 스스로 준다. 빠뜨린 시험은 진짜 파일 대신 멈춘다).
# 모든 대상을 돌 때는 스킬 문서 수(SKILL_COUNT)도 본다 — 줄 'skills <수> OK|FAIL'.
# 모든 대상을 돌 때는 구조 검사(.agents/tools/structure.py — .agents/rules/plugin-structure.md 의 꼴·경계 규칙·문서 링크)도 돈다 — 줄 'structure … OK|FAIL'.
# 공개판(구조 검사 .agents/tools/structure.py 가 없는 꼭대기)에서는 개발 저장소에만 있는
# 훅 시험·저장소 도구 시험 폴더와 구조 검사를 건너뛰고 한 줄씩 알린다. 개발 저장소에서 빠지면 그대로 실패다.

started=$(date +%s)
here=$(dirname "$0")
ROOT=$(git -C "$here" rev-parse --show-toplevel) || exit 2
FULL_PYTHON=/usr/bin/python3  # 전체 시험 — 맥 기본 3.9(지원하는 가장 낮은 판)
LATEST_PYTHON=python3         # 불러 보기만(import_check.py) — --both 면 전체 시험도
SKILL_COUNT=21  # place: machines·settings, agents: agent·agent-auth·settings, tasks: task, coding-tools: coding-job, runbook: open-flow-from-task·keep-task-in-step-with-flow, duties: duty, codex: codex, branding-tools: foundation-job·brand-design-brief, 3d-modeling-tools: design-3d·design-3d-{grammar,concept,turnaround,blockout,sculpt,lookdev,deliver}
HOOK_TESTS="$ROOT/.claude/hooks/tests"
INSTALL_TESTS="$ROOT/.agents/tools/tests/install"  # 모음 꼭대기 install.sh 의 시험(가짜 claude)
KIT_TESTS="$ROOT/.agents/tools/tests/structure $ROOT/.agents/tools/tests/bundle_hooks $ROOT/.agents/tools/tests/publish $ROOT/.agents/tools/tests/import_check $ROOT/.agents/tools/tests/test_sh"  # 저장소 도구 시험(구조 검사·runbook 훅 묶기·공개판 내보내기·불러 보기·test.sh 판 나눔)
public=0
[ -f "$ROOT/.agents/tools/structure.py" ] || public=1  # 공개판 — 개발 저장소에만 있는 시험·검사는 건너뛴다
REQ="$ROOT/.agents/tools/requirements-test.txt"
VENVS="$ROOT/.agents/tools/.venv"
validate=1
list=0
serial=0
both=0
workers=""
durations=""
targets=""
mode=""  # impact | full | 비면 대상 이름대로(대상도 없으면 full)
base=""
while [ $# -gt 0 ]; do
  case "$1" in
    impact|full)
      [ -z "$mode" ] || { echo "test.sh: impact·full 은 하나만" >&2; exit 2; }
      mode=$1 ;;
    --base)
      [ $# -ge 2 ] && [ -n "$2" ] || { echo "test.sh: --base 에 기준이 없다" >&2; exit 2; }
      base=$2
      shift ;;
    --no-validate) validate=0 ;;
    --serial) serial=1 ;;
    --both) both=1 ;;
    --workers|--durations)
      [ $# -ge 2 ] || { echo "test.sh: $1 에 수가 없다" >&2; exit 2; }
      case "$2" in ''|*[!0-9]*) echo "test.sh: $1 의 값은 수: $2" >&2; exit 2 ;; esac
      if [ "$1" = --workers ]; then workers=$2; else durations=$2; fi
      shift ;;
    --list) list=1 ;;
    -h|--help) sed -n '2,47p' "$0"; exit 0 ;;
    -*) echo "test.sh: 모르는 옵션: $1" >&2; exit 2 ;;
    *) targets="$targets $1" ;;
  esac
  shift
done
if [ -n "$mode" ] && [ -n "$targets" ]; then
  echo "test.sh: $mode 는 범위를 스스로 정한다 — 대상 이름($targets)과 함께 쓰지 않는다" >&2
  exit 2
fi
if [ -n "$base" ] && [ "$mode" != impact ]; then
  echo "test.sh: --base 는 impact 에만" >&2
  exit 2
fi
if [ -z "$workers" ]; then
  # 단위 상한 안으로: 1단위 = CPU 2·메모리 3.5GB(기기의 단위 잠금 스크립트). 일꾼 하나가 평균 0.8코어쯤 쓴다(가짜 claude·명령마다
  # 파이썬 여러 겹 — 실측: agents agent 시험 일꾼 4 에 3.1코어, 메모리 0.6GB) — 단위마다 일꾼 둘(약 1.6코어)이면
  # 그 단위의 CPU 안. --both 는 두 파이썬이 함께 도니 파이썬마다 단위 수만큼(합쳐 같은 수). 단위 수는 잠금이 읽는 RUN_UNITS(없으면 1 —
  # 잠금의 기본 가중치). 옛 기본(CPU 수의 절반)은 8코어 맥에서 파이썬마다 4, 함께 8 일꾼(약 6코어)으로 한 단위를 넘었다.
  units=${RUN_UNITS:-1}
  case "$units" in ''|*[!0-9]*|0) units=1 ;; esac
  if [ "$both" = 1 ]; then workers=$units; else workers=$((units * 2)); fi
fi
if [ "$both" = 1 ]; then PYTHONS="$LATEST_PYTHON $FULL_PYTHON"; else PYTHONS=$FULL_PYTHON; fi

# 대상 하나 → 시험 폴더들(한 줄에 하나). 없으면 1.
dirs_for() {
  case "$1" in
    hooks)
      if [ ! -d "$HOOK_TESTS" ]; then
        [ "$public" = 1 ] && { echo "test.sh: claude/hooks 건너뜀 — 공개판(개발 저장소에만 있다)" >&2; return 0; }
        return 1
      fi
      echo "$HOOK_TESTS" ;;
    install)
      [ -d "$INSTALL_TESTS" ] || return 1
      echo "$INSTALL_TESTS" ;;
    kit)
      for d in $KIT_TESTS; do
        if [ ! -d "$d" ]; then
          [ "$public" = 1 ] && { echo "test.sh: kit/${d##*/} 건너뜀 — 공개판(개발 저장소에만 있다)" >&2; continue; }
          return 1
        fi
        echo "$d"
      done ;;
    kit/*)
      d="$ROOT/.agents/tools/tests/${1#kit/}"
      [ "${1#kit/}" != install ] && [ -d "$d" ] || return 1
      echo "$d" ;;
    */*:*)
      # 묶음 하나 — <플러그인>/<패키지>:<묶음> → 그 시험 폴더의 test_<묶음>.py
      pkg=$(printf %s "${1#*/}" | tr - _)
      group=${pkg#*:}
      pkg=${pkg%%:*}
      for d in "$ROOT/plugins/${1%%/*}/test/scripts/$pkg" "$ROOT/plugins/${1%%/*}/test/scripts/${pkg}_"; do
        [ -f "$d/test_$group.py" ] && { echo "$d/test_$group.py"; return 0; }
      done
      return 1 ;;
    */*)
      # 패키지 이름은 쓰는 이름(coding-job)도 폴더 이름(coding_job)도 받는다 — 폴더는 하이픈을 밑줄로, inspect 는 inspect_
      pkg=$(printf %s "${1#*/}" | tr - _)
      for d in "$ROOT/plugins/${1%%/*}/test/scripts/$pkg" "$ROOT/plugins/${1%%/*}/test/scripts/${pkg}_"; do
        [ -d "$d" ] && { echo "$d"; return 0; }
      done
      return 1 ;;
    *)
      found=1
      for d in "$ROOT/plugins/$1"/test/scripts/*/; do
        [ -d "$d" ] && { echo "${d%/}"; found=0; }
      done
      return $found ;;
  esac
}

label() {
  case "$1" in
    "$HOOK_TESTS") echo "claude/hooks" ;;
    "$INSTALL_TESTS") echo "install" ;;
    "$ROOT"/.agents/tools/tests/*) echo "kit/${1##*/}" ;;
    *.py)
      p=${1#"$ROOT"/plugins/}
      p=${p#*/test/scripts/}
      f=${p##*/}
      f=${f#test_}
      q=${1#"$ROOT"/plugins/}
      echo "${q%%/*}/${p%/*}:${f%.py}" ;;
    *)
      p=${1#"$ROOT"/plugins/}
      echo "${p%%/*}/${p#*/test/scripts/}" ;;
  esac
}

LOGS=$(mktemp -d "${TMPDIR:-/tmp}/agent-kit-test.XXXXXX") || exit 2
trap 'rm -r "$LOGS"' EXIT
LIST="$LOGS/dirs"
STUDIO_SETTINGS="$LOGS/no-studio-settings.json"
# 시험이 띄우는 파이썬(패키지 main.py 가 아래 패키지를 또 파이썬으로 부른다 — 명령 하나에 열 겹 남짓)은 바이트코드를 이 실행의
# 임시 자리(PYTHONPYCACHEPREFIX)에 둔다 — 저장소에 __pycache__ 를 만들지 않으면서, 겹마다 플러그인 모듈을 소스에서 다시
# 컴파일하지 않는다(옛 PYTHONDONTWRITEBYTECODE=1 은 겹마다 다시 컴파일 — 시험 시간의 1할 남짓).
PYC="$LOGS/pycache"
export STUDIO_SETTINGS
: >"$LIST"
common=0  # 가벼운 공통 검사(스킬 수·구조 검사) — 전체 검사와 영향 검사에서
if [ "$mode" = impact ]; then
  # 범위는 impact.py 가 정한다(대상 이름 한 줄에 하나, 전체면 full). 까닭·요약 줄은 표준 오류로 그대로 보인다
  [ -f "$ROOT/.agents/tools/impact.py" ] || { echo "test.sh: .agents/tools/impact.py 가 없다" >&2; exit 2; }
  picked=$(PYTHONDONTWRITEBYTECODE=1 "$LATEST_PYTHON" "$ROOT/.agents/tools/impact.py" "$ROOT" --base "${base:-main}" 2>&1 >"$LOGS/impact") \
    || { printf '%s\n' "$picked" >&2; exit 2; }
  printf '%s\n' "$picked"
  if grep -qx full "$LOGS/impact"; then
    targets=""
  else
    targets=$(tr '\n' ' ' <"$LOGS/impact")
    [ -n "$(tr -d ' ' <"$LOGS/impact")" ] || targets=" "  # 돌 시험 없음 — 공통 검사만
  fi
  common=1
fi
if [ -z "$targets" ]; then
  common=1
  for p in place agents tasks coding-tools runbook duties codex branding-tools 3d-modeling-tools; do dirs_for "$p" >>"$LIST"; done
  dirs_for hooks >>"$LIST"
  dirs_for install >>"$LIST"
  dirs_for kit >>"$LIST"
elif [ -n "${targets# }" ]; then
  for t in $targets; do
    dirs_for "$t" >>"$LIST" || { echo "test.sh: 모르는 대상: $t (플러그인 이름, <플러그인>/<패키지>[:<묶음>], hooks, install, kit)" >&2; exit 2; }
  done
fi
if [ "$list" = 1 ]; then
  while IFS= read -r d; do label "$d"; done <"$LIST"
  exit 0
fi

# 파이썬 하나의 venv 를 갖춘다(없거나 요구 파일이 바뀌었을 때만 만들고 깐다). 그 venv 의 python 경로를 내고, 못 하면 1.
venv_for() {
  tag=$("$1" -c 'import sys; print("py%d%d" % sys.version_info[:2])' 2>/dev/null) || return 1
  v="$VENVS/$tag"
  if [ -x "$v/bin/python" ] && cmp -s "$REQ" "$v/requirements-test.txt" 2>/dev/null; then
    echo "$v/bin/python"
    return 0
  fi
  mkdir -p "$VENVS" || return 1
  [ -d "$v" ] && rm -r "$v"
  "$1" -m venv "$v" >"$LOGS/venv-$tag.log" 2>&1 || return 1
  PIP_DISABLE_PIP_VERSION_CHECK=1 "$v/bin/python" -m pip install -q --retries 1 --timeout 15 -r "$REQ" \
    >>"$LOGS/venv-$tag.log" 2>&1 || { rm -r "$v"; return 1; }
  cp "$REQ" "$v/requirements-test.txt"
  echo "$v/bin/python"
}

# 옛 차례 실행 — 파이썬 하나로 대상 폴더마다 unittest discover. 줄을 낸다.
run_serial() {
  py=$1 ver=$2 out=$3
  : >"$out"
  i=0
  while IFS= read -r d; do
    i=$((i + 1))
    name=$(label "$d")
    log="$LOGS/serial-$ver-$i.log"
    if [ -f "$d" ]; then
      set -- -s "${d%/*}" -t "${d%/*}" -p "${d##*/}"  # 묶음 파일 하나
    else
      set -- -s "$d" -t "$d"
    fi
    if PYTHONPYCACHEPREFIX="$PYC" "$py" -m unittest discover "$@" >"$log" 2>&1; then
      result=OK
    else
      result=FAIL
    fi
    count=$(sed -n 's/^Ran \([0-9][0-9]*\) tests* in .*/\1/p' "$log" | tail -n 1)
    secs=$(sed -n 's/^Ran [0-9][0-9]* tests* in \([0-9.]*\)s$/\1/p' "$log" | tail -n 1)
    secs=$(printf '%.1f' "${secs:-0}")
    echo "$name $ver ${count:-0} ${secs}s $result" >>"$out"
    if [ "$result" = FAIL ]; then
      { echo "---- $name ($ver) 로그 끝"; tail -n 40 "$log"; echo "----"; } >>"$out"
    fi
  done <"$LIST"
}

# 동시 실행 — 파이썬 하나(venv)의 pytest 한 번으로 대상 폴더 전부. 끝나면 junit 결과에서 폴더마다 줄을 낸다.
run_parallel() {
  vpy=$1 ver=$2 out=$3
  xml="$LOGS/junit-$ver.xml"
  log="$LOGS/pytest-$ver.log"
  set -- -m pytest -q -p no:cacheprovider --import-mode=importlib --rootdir="$ROOT" -n "$workers" --dist loadgroup \
    -o junit_family=xunit1 --junitxml="$xml" -rfE
  [ -n "$durations" ] && set -- "$@" --durations="$durations" --durations-min=0
  # shellcheck disable=SC2046
  PYTHONPYCACHEPREFIX="$PYC" "$vpy" "$@" $(cat "$LIST") >"$log" 2>&1
  code=$?
  PYTHONDONTWRITEBYTECODE=1 "$vpy" - "$xml" "$LIST" "$ROOT" "$ver" "$code" "$log" "$HOOK_TESTS" "$durations" "$INSTALL_TESTS" >"$out" <<'EOF'
import os, sys, xml.etree.ElementTree as ET
xml, listing, root, ver, code, log, hooks, durations, install = sys.argv[1:]
dirs = [l.strip() for l in open(listing, encoding="utf-8") if l.strip()]
def label(d):
    if d == hooks:
        return "claude/hooks"
    if d == install:
        return "install"
    if d.startswith(os.path.join(root, ".agents", "tools", "tests") + os.sep):
        return "kit/" + os.path.basename(d)
    p = os.path.relpath(d, os.path.join(root, "plugins"))
    plugin, _, rest = p.partition("/test/scripts/")
    if rest.endswith(".py"):  # 묶음 파일 하나 — <플러그인>/<폴더>:<묶음>
        folder, _, name = rest.rpartition("/")
        return "%s/%s:%s" % (plugin, folder, name[len("test_"):-len(".py")])
    return "%s/%s" % (plugin, rest)
count = dict((d, 0) for d in dirs)
seconds = dict((d, 0.0) for d in dirs)
files = {}  # 시험 파일 → 걸린 시간 합(--durations 의 느린 파일)
bad = dict((d, []) for d in dirs)
stray = []
try:
    cases = ET.parse(xml).getroot().iter("testcase")
except (OSError, ET.ParseError) as error:
    cases, stray = [], ["junit 결과를 읽지 못했다: %s" % error]
for case in cases:
    path = os.path.join(root, case.get("file") or "")
    home = next((d for d in dirs if path == d or path.startswith(d + os.sep)), None)
    problems = [c for c in case if c.tag in ("failure", "error")]
    if home is None:
        if problems:
            stray.append("%s: %s" % (case.get("classname"), (problems[0].get("message") or "")[:300]))
        continue
    count[home] += 1
    took = float(case.get("time") or 0)
    seconds[home] += took
    files[case.get("file")] = files.get(case.get("file"), 0.0) + took
    for c in problems:
        bad[home].append((case.get("classname", "") + "." + case.get("name", ""), (c.text or c.get("message") or "")))
for d in dirs:
    name = label(d)
    ok = count[d] > 0 and not bad[d]
    print("%s %s %d %.1fs %s" % (name, ver, count[d], seconds[d], "OK" if ok else "FAIL"))
    if not ok:
        print("---- %s (%s) 실패한 시험" % (name, ver))
        for test, text in bad[d] or [("(시험 없음)", "")]:
            print("== " + test)
            print("\n".join(text.splitlines()[-40:]))
        print("----")
if stray or (code not in ("0", "1") and not any(bad.values())):
    print("pytest %s FAIL(종료 %s) — 폴더에 붙지 않은 오류" % (ver, code))
    for line in stray:
        print("  " + line)
    print("\n".join(open(log, encoding="utf-8", errors="replace").read().splitlines()[-40:]))
if durations:
    text = open(log, encoding="utf-8", errors="replace").read().splitlines()
    start = next((i for i, l in enumerate(text) if "slowest" in l), None)
    if start is not None:
        print("---- 느린 시험 (%s)" % ver)
        for line in text[start + 1:]:
            if not line.strip() or line.startswith("="):
                break
            print(line.replace(root + "/", ""))
        print("----")
    print("---- 느린 시험 파일 (%s, 파일마다 합)" % ver)
    for name, took in sorted(files.items(), key=lambda kv: -kv[1])[:int(durations)]:
        print("%8.1fs %s" % (took, name))
    print("----")
EOF
}

failed=0
k=0
[ -s "$LIST" ] || PYTHONS=""  # 돌 시험 폴더가 없다(영향 검사에서 문서만 바뀜) — pytest 를 부르지 않는다(경로 없이 부르면 cwd 를 모은다)
for py in $PYTHONS; do
  k=$((k + 1))
  ver=$("$py" -c 'import sys; print("%d.%d.%d" % sys.version_info[:3])' 2>/dev/null)
  if [ -z "$ver" ]; then
    echo "$py - FAIL(파이썬 없음)"
    failed=1
    continue
  fi
  out="$LOGS/out-$k"
  if [ "$serial" = 1 ]; then
    run_serial "$py" "$ver" "$out" &
  elif vpy=$(venv_for "$py"); then
    run_parallel "$vpy" "$ver" "$out" &
  else
    echo "test.sh: $py ($ver) 의 시험 venv(pytest·pytest-xdist)를 갖추지 못해 unittest 차례 실행으로 돈다" \
      "(venv 만들기나 pip 설치 실패 — 네트워크·venv 모듈을 본다)"
    run_serial "$py" "$ver" "$out" &
  fi
done
# 최신판 불러 보기 — 전체 시험과 함께(1초 안팎). 표준 입력은 닫아 둔다(입력을 읽는 모듈이 기다리지 않게)
imports="$LOGS/import-check"
imports_pid=""
if command -v "$LATEST_PYTHON" >/dev/null 2>&1; then
  PYTHONDONTWRITEBYTECODE=1 "$LATEST_PYTHON" "$ROOT/.agents/tools/import_check.py" "$ROOT" </dev/null >"$imports" 2>&1 &
  imports_pid=$!
else
  echo "import-check - FAIL($LATEST_PYTHON 없음)" >"$imports"
fi
if [ -n "$imports_pid" ] && ! wait "$imports_pid"; then
  grep -q '^import-check .* FAIL$' "$imports" || echo "import-check - FAIL(도구가 멈췄다)" >>"$imports"
fi
wait
for out in "$LOGS"/out-* "$imports"; do
  [ -f "$out" ] || continue
  cat "$out"
  grep -q ' FAIL' "$out" && failed=1
done

find "$ROOT/plugins" "$ROOT/.claude" -type d -name __pycache__ -prune -exec rm -r {} + 2>/dev/null

if [ "$common" = 1 ]; then
  skills=$(find "$ROOT/plugins" -path '*/src/skills/*/SKILL.md' | wc -l | tr -d ' ')
  if [ "$skills" = "$SKILL_COUNT" ]; then
    echo "skills $skills OK"
  else
    echo "skills $skills FAIL(기대 $SKILL_COUNT)"
    failed=1
  fi
  if [ "$public" = 1 ]; then
    echo "structure 건너뜀 — 공개판(구조 검사는 개발 저장소에만 있다)"
  else
    PYTHONDONTWRITEBYTECODE=1 python3 "$ROOT/.agents/tools/structure.py" "$ROOT" || failed=1
  fi
fi

if [ "$validate" = 1 ]; then
  if command -v claude >/dev/null 2>&1; then
    for target in "$ROOT" "$ROOT/plugins/place" "$ROOT/plugins/agents" "$ROOT/plugins/tasks" "$ROOT/plugins/coding-tools" "$ROOT/plugins/runbook" "$ROOT/plugins/duties" "$ROOT/plugins/codex" "$ROOT/plugins/branding-tools" "$ROOT/plugins/3d-modeling-tools"; do
      shown=${target#"$ROOT"}
      shown=${shown#/}
      if claude plugin validate "$target" >"$LOGS/validate.log" 2>&1; then
        echo "validate ${shown:-.} OK"
      else
        echo "validate ${shown:-.} FAIL"
        tail -n 20 "$LOGS/validate.log"
        failed=1
      fi
    done
  else
    echo "validate 건너뜀 — claude 명령이 없다"
  fi
fi

echo "time $(( $(date +%s) - started ))s"
exit $failed
