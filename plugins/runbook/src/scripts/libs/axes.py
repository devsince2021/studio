"""이웃 플러그인(축) 찾기 — 케이스 패키지들이 같이 쓴다. 패키지를 모른다(부를 패키지 폴더는 부르는 쪽이 준다).

찾는 차례(agents 가 place 를 찾는 꼴과 같다): 환경 변수 <플러그인 대문자>_ROOT(예: TASKS_ROOT·CODING_TOOLS_ROOT — 주었는데 그 아래 입구가
없으면 다음으로 넘어가지 않고 멈춘다) → 모음 안 형제 <runbook 꼭대기>/../<플러그인> → 설치된 캐시 꼴 <마켓 캐시>/<플러그인>/<판>/
(이 플러그인과 같은 판, 판이 하나뿐이면 그것). 못 찾으면 Missing(본 자리를 알린다).
부르는 것은 입구 명령뿐이다 — import 하지 않는다(경계 4).
"""
import os
import subprocess
import sys

from libs.errors import Stop

PLUGIN_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


class Missing(Stop):
    """이웃 플러그인이 없다(안 깔림·못 찾음)."""


def env_name(plugin):
    return "%s_ROOT" % plugin.upper().replace("-", "_")  # coding-tools → CODING_TOOLS_ROOT


def _entry_of(root, folder):
    return os.path.join(root, "src", "scripts", folder, "main.py")


def find(plugin, folder, plugin_root=PLUGIN_ROOT, environ=None):
    """플러그인 꼭대기(그 아래 src/scripts/<folder>/main.py 가 있는 폴더)."""
    environ = os.environ if environ is None else environ
    name = env_name(plugin)
    given = environ.get(name)
    if given:
        if os.path.isfile(_entry_of(given, folder)):
            return os.path.realpath(given)
        raise Missing("환경 변수 %s=%s 아래에 src/scripts/%s/main.py 가 없다" % (name, given, folder))
    tried = ["환경 변수 %s(없음)" % name]
    sibling = os.path.normpath(os.path.join(plugin_root, os.pardir, plugin))
    if os.path.isfile(_entry_of(sibling, folder)):
        return os.path.realpath(sibling)
    tried.append("모음 안 형제 %s" % sibling)
    cache = os.path.normpath(os.path.join(plugin_root, os.pardir, os.pardir, plugin))
    versions = sorted(d for d in (os.listdir(cache) if os.path.isdir(cache) else [])
                      if os.path.isfile(_entry_of(os.path.join(cache, d), folder)))
    mine = os.path.basename(os.path.normpath(plugin_root))
    if mine in versions:
        return os.path.realpath(os.path.join(cache, mine))
    if len(versions) == 1:
        return os.path.realpath(os.path.join(cache, versions[0]))
    if versions:
        raise Missing("설치된 %s 의 판이 여럿이라 고르지 못했다(%s) — %s 로 알려 준다" % (plugin, ", ".join(versions), name))
    tried.append("설치된 캐시 꼴 %s/<판>" % cache)
    raise Missing("%s 플러그인을 찾지 못했다(안 깔렸거나 꺼짐) — 본 자리: %s. %s 로 알려 준다" % (plugin, "; ".join(tried), name))


def entry(plugin, folder):
    return _entry_of(find(plugin, folder), folder)


def run(path, args, cwd=None):
    """입구 하나를 프로세스로 — (종료 코드, 표준 출력, 표준 오류)."""
    done = subprocess.run([sys.executable, path] + list(args), cwd=cwd, input="", stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, universal_newlines=True)
    return done.returncode, done.stdout, done.stderr
