"""엮는 패키지들(workspace, agent-home, agent-auth, worker-thread, hierarchy, scheduler, notify)의 입구를 명령으로 부른다.

파이썬 import 나 설정 파일 직접 읽기 없이 각 패키지의 main.py 를 프로세스로 실행하고 JSON 출력을 받는다.
agent-auth pick 의 출력에는 토큰 값이 들어 있다 — 받은 값은 화면·기록에 내지 않고 worker-thread 의 표준 입력으로만 넘긴다.

같은 플러그인(agents)의 패키지는 <플러그인>/src/scripts/<패키지 폴더>/main.py(폴더 이름은 하이픈을 밑줄로 — agent_home). 다른 플러그인 place 의 workspace 는 find_place()
한 자리에서 찾는다(차례: 환경 변수 PLACE_ROOT → 저장소 안 형제 <플러그인 꼭대기>/../place →
설치된 캐시 꼴 <마켓 캐시>/place/<판>/ — 이 플러그인과 같은 판, 판이 하나뿐이면 그것). 못 찾으면 본 자리를 알리고 멈춘다.
"""
import json
import os
import subprocess
import sys

from libs.errors import Stop

PACKAGES_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PLUGIN_ROOT = os.path.dirname(os.path.dirname(PACKAGES_DIR))
PLACE_ENV = "PLACE_ROOT"
OWN = ("agent-home", "agent-auth", "worker-thread", "hierarchy", "scheduler", "notify")
PLACE = ("workspace",)
PLACE_ENTRY = os.path.join("src", "scripts", "workspace", "main.py")  # place 플러그인 꼭대기에서 workspace 입구


def _has_place(root):
    return os.path.isfile(os.path.join(root, PLACE_ENTRY))


def find_place(plugin_root=PLUGIN_ROOT, environ=None):
    """place 플러그인의 꼭대기(그 아래 src/scripts/workspace/main.py 가 있는 폴더)."""
    environ = os.environ if environ is None else environ
    given = environ.get(PLACE_ENV)
    if given:
        if _has_place(given):
            return os.path.realpath(given)
        raise Stop("환경 변수 %s=%s 아래에 %s 가 없다" % (PLACE_ENV, given, PLACE_ENTRY))
    tried = ["환경 변수 %s(없음)" % PLACE_ENV]
    sibling = os.path.normpath(os.path.join(plugin_root, os.pardir, "place"))
    if _has_place(sibling):
        return os.path.realpath(sibling)
    tried.append("저장소 안 형제 %s" % sibling)
    cache = os.path.normpath(os.path.join(plugin_root, os.pardir, os.pardir, "place"))
    versions = sorted(d for d in (os.listdir(cache) if os.path.isdir(cache) else [])
                      if _has_place(os.path.join(cache, d)))
    mine = os.path.basename(os.path.normpath(plugin_root))
    if mine in versions:
        return os.path.realpath(os.path.join(cache, mine))
    if len(versions) == 1:
        return os.path.realpath(os.path.join(cache, versions[0]))
    if versions:
        raise Stop("설치된 place 의 판이 여럿이라 고르지 못했다(%s, 이 플러그인의 판 %s) — %s 로 알려 준다"
                   % (", ".join(versions), mine, PLACE_ENV))
    tried.append("설치된 캐시 꼴 %s/<판>" % cache)
    raise Stop("place 플러그인(workspace)을 찾지 못했다 — 본 자리: %s. %s 로 알려 준다" % ("; ".join(tried), PLACE_ENV))


def entry(package):
    if package in OWN:
        return os.path.join(PACKAGES_DIR, package.replace("-", "_"), "main.py")
    if package in PLACE:
        return os.path.join(find_place(), "src", "scripts", package, "main.py")
    raise Stop("모르는 패키지다: %s" % package)


# 홈의 자리·있음(agent-home show)을 바꿀 수 있는 부르기(패키지, 명령[, 하위 명령]) — 홈을 만들거나 치우거나 옮겨 담는 것과
# 작업 경로를 열고 닫는 것. 이것을 부르지 않은 동안에는 앞서 읽은 홈 보기를 다시 써도 된다(나머지 부르기는 홈 안의 기록만 바꾼다).
HOME_CHANGES = {("agent-home", "open"), ("agent-home", "close"), ("agent-home", "copy"),
                ("agent-home", "backup", "put"), ("agent-home", "backup", "take"), ("agent-home", "backup", "drop")}
WORKSPACE_READS = {"show", "check", "list", "root", "machines"}
_changes = [0]  # 홈을 바꿀 수 있는 부르기를 센 수(뒤에서 따로 도는 것을 띄웠으면 -1 — 그 뒤로는 다시 쓰지 않는다)


def _changes_home(package, args):
    if package == "workspace":
        return not args or args[0] not in WORKSPACE_READS
    return tuple([package] + list(args[:1])) in HOME_CHANGES or tuple([package] + list(args[:2])) in HOME_CHANGES


def changes():
    """같은 값이 다시 나오면 그 사이 아래 패키지에 바꾸는 부르기가 없었다. None 이면 다시 쓰지 않는다."""
    return None if _changes[0] < 0 else _changes[0]


def unsettled():
    """뒤에서 따로 도는 프로세스(기다림 스크립트)를 띄웠다 — 이 프로세스가 끝날 때까지 읽은 것을 다시 쓰지 않는다."""
    _changes[0] = -1


def call(package, args, stdin=None):
    """(종료 코드, 표준 출력, 표준 오류)."""
    if _changes[0] >= 0 and _changes_home(package, args):
        _changes[0] += 1
    argv = [sys.executable, entry(package)] + list(args)
    done = subprocess.run(argv, input=stdin if stdin is not None else "", stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, universal_newlines=True)
    return done.returncode, done.stdout, done.stderr


def one_line(text):
    """멈춤 글(아래 패키지가 낸 까닭 등)을 결과·로그에 실을 한 줄로 — 빈칸을 펴고 300자까지, 비면 '-'."""
    return " ".join(str(text).split())[:300] or "-"


def ok(package, args, stdin=None):
    """JSON 결과. 실패하면 그 패키지가 낸 까닭으로 멈춘다(출력은 싣지 않는다 — 토큰이 섞일 수 있다)."""
    code, out, err = call(package, args, stdin)
    if code != 0:
        raise Stop(err.strip() or "%s %s 실패(종료 코드 %d)" % (package, args[0], code))
    try:
        return json.loads(out)
    except ValueError:
        raise Stop("%s %s 의 출력이 JSON 이 아니다" % (package, args[0]))
