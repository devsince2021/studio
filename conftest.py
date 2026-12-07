"""pytest 로 시험을 돌릴 때(.agents/tools/test.sh)만 쓰는 저장소 시험 도구 — 플러그인에 실리지 않는다.

플러그인마다 `libs`(공용 자리)와 패키지 이름의 모듈이 있고, 몇 시험은 자기 플러그인의 src/scripts 를 sys.path 앞에 넣고 그것을
프로세스 안으로 불러온다(플러그인이 다르면 같은 이름 libs 가 부딪힌다). pytest 는 여러 시험 파일을 한 프로세스에서
모으고 돌리므로, 시험 파일마다 이 저장소에서 불러온 모듈(plugins/·.claude/hooks 아래 파일, 시험 파일 자신 — plugins/<플러그인>/test/·.claude/hooks/tests/ — 은 빼고)과 sys.path 를
따로 담아 두고, 그 파일을 모을 때·그 파일의 시험을 돌릴 때만 갈아 끼운다. 시험 코드는 고치지 않는다.
시험 하나마다 시간 상한도 건다(아래 LIMIT_SECONDS — 걸린 시험이 스택을 남기고 실패로 끝나게).
"""
import faulthandler
import os
import signal
import sys
import threading

import pytest

ROOT = os.path.dirname(os.path.abspath(__file__))
OURS = tuple(os.path.join(ROOT, part) + os.sep for part in ("plugins", os.path.join(".claude", "hooks")))
_spaces = {}
_base_path = list(sys.path)


def _ours(module):
    path = getattr(module, "__file__", None)
    if not path:
        return False
    path = os.path.abspath(path)
    return path.startswith(OURS) and os.sep + "tests" + os.sep not in path and not _test_file(path)


def _test_file(path):
    """플러그인의 시험 자리(plugins/<플러그인>/test/ 아래) 파일인가 — 시험 파일 자신은 갈아 끼우지 않는다."""
    rel = os.path.relpath(path, os.path.join(ROOT, "plugins")).split(os.sep)
    return len(rel) > 2 and rel[1] == "test"


def _enter(key):
    for name in [n for n, m in list(sys.modules.items()) if m is not None and _ours(m)]:
        del sys.modules[name]
    modules, path = _spaces.get(key, ({}, _base_path))
    sys.modules.update(modules)
    sys.path[:] = path


def _leave(key):
    modules = dict((n, m) for n, m in list(sys.modules.items()) if m is not None and _ours(m))
    _spaces[key] = (modules, list(sys.path))
    for name in modules:
        del sys.modules[name]
    sys.path[:] = _base_path


# 일꾼에 나누는 단위(test.sh 의 --dist loadgroup). 기본은 파일 하나를 한 일꾼에(옛 --dist loadfile 과 같다 — 파일 안 시험이
# 고정 이름·전역 파일을 함께 써도 차례로 돈다). 아래 폴더의 시험 파일은 시험 하나씩 나눠 여러 일꾼에 — 시험끼리 나눠 쓰는 것이 없다고
# 확인한 자리(시험마다 새 임시 폴더·가짜 도구·세팅, 끝에 제가 띄운 것만 거둠). 가장 큰 파일 하나가 일꾼 하나에 몰려
# 전체 시험의 꼬리가 되던 것을 푼다. 새 폴더를 넣기 전에 그 시험들이 나눠 쓰는 것(고정 경로·이름·환경 변수·모듈 전역)이 없는지 본다.
# coding-tools coding_job: 시험마다 새 임시 자리(저장소·홈·세팅)·가짜 claude 소켓은 pid 이름(/tmp/cjfake-<pid>.sock)·
# 지켜보기 거둠은 제 임시 자리가 든 실행 줄만(pkill -f watcher.py.*<자리>)·setUpClass 없음 — 파일 하나(290개, 한 일꾼에 1450초)가
# 전체 시험 벽시계의 바닥이던 것을 푼다.
SPLIT = tuple(os.path.join(ROOT, part) + os.sep for part in (
    os.path.join("plugins", "agents", "test"),
    os.path.join("plugins", "coding-tools", "test", "scripts", "coding_job"),
))


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(config, items):
    """--dist loadgroup 일 때 나누지 않을 파일의 시험에 그 파일 이름의 묶음(xdist_group)을 단다 — xdist 가 묶음을 한 일꾼에 보낸다.
    xdist 가 묶음 이름을 nodeid 에 붙이기 전에 돌아야 해서 tryfirst."""
    if getattr(config.option, "dist", None) != "loadgroup":
        return
    for item in items:
        path = str(item.path)
        if not path.startswith(SPLIT):
            item.add_marker(pytest.mark.xdist_group(os.path.relpath(path, ROOT)))


@pytest.hookimpl(hookwrapper=True)
def pytest_make_collect_report(collector):
    if not isinstance(collector, pytest.Module):
        yield
        return
    key = str(collector.path)
    _enter(key)
    try:
        yield
    finally:
        _leave(key)


# 시험 하나(준비·본문·치움)의 상한(초) — 걸린 시험이 일꾼을 붙잡아 전체 실행이 소리 없이 멈추지 않게. 넘으면 모든 스레드의 스택을
# 표준 오류에 쏟고 그 시험의 본문 스레드에 Overtime 을 던진다(subprocess.run 은 그 예외에 제 자식을 죽이고, 치움·addCleanup 이 돈다 —
# 시험은 실패로 남고 다음 시험으로 간다). 그래도 못 빠져나오면 상한 + HARD_MARGIN 초에 스택을 쏟고 그 일꾼 프로세스를 끝낸다
# (xdist 가 일꾼을 갈고 그 시험을 실패로 적는다). 환경 변수 TEST_LIMIT_SECONDS 로 바꾼다(0 이면 끈다).
LIMIT_SECONDS = 300
HARD_MARGIN = 60


class Overtime(Exception):
    """시험 하나가 상한을 넘었다."""


def _limit():
    try:
        return max(0, int(os.environ.get("TEST_LIMIT_SECONDS", LIMIT_SECONDS)))
    except ValueError:
        return LIMIT_SECONDS


def _arm(nodeid, limit):
    """상한을 건다 — 풀 함수를 돌려준다."""
    faulthandler.dump_traceback_later(limit + HARD_MARGIN, exit=True)
    if threading.current_thread() is not threading.main_thread() or not hasattr(signal, "setitimer"):
        return faulthandler.cancel_dump_traceback_later

    def ring(signum, frame):
        sys.stderr.write("\n시험 상한 %d초를 넘었다: %s — 스택:\n" % (limit, nodeid))
        faulthandler.dump_traceback(all_threads=True)
        raise Overtime("시험 상한 %d초를 넘었다: %s" % (limit, nodeid))

    old = signal.signal(signal.SIGALRM, ring)
    signal.setitimer(signal.ITIMER_REAL, limit)

    def disarm():
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old)
        faulthandler.cancel_dump_traceback_later()
    return disarm


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_protocol(item, nextitem):
    key = str(item.path)
    limit = _limit()
    disarm = _arm(item.nodeid, limit) if limit else None
    _enter(key)
    try:
        yield
    finally:
        if disarm:
            disarm()
        _leave(key)
