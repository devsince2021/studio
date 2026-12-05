"""최신판 불러 보기 — 이 파이썬으로 plugins/ 아래 파이썬 파일을 모두 컴파일하고, 운영 모듈(src/scripts 아래)을 모두 불러 본다.

  python3 .agents/tools/import_check.py [<저장소 꼭대기>]

전체 시험은 맥 기본 /usr/bin/python3(3.9) 한 판으로만 돈다(.agents/tools/test.sh). 이 도구는 최신 python3 에서
몇 초 안에 끝나는 가벼운 확인이다 — 최신판에서 빠진 표준 모듈·이름(imp·distutils·asynchat, 옮겨진 collections.Mapping 같은)을
불러오는 자리에서 쓰다 깨지는 것과 최신판에서 문법 오류가 되는 것을 잡는다. 함수 안에서만 부르는 빠진 함수는 잡지 못한다.

플러그인마다 같은 이름 모듈(libs·commands)이 있으니 꼭대기 conftest.py 처럼 플러그인마다 따로 담는다 — 플러그인 하나를
불러 보기 전에 앞 플러그인에서 불러온 저장소 모듈을 sys.modules 에서 빼고, 모듈마다 import 길을 그 플러그인의 src/scripts 로 맞춘다.
모듈 이름은 src/scripts 에서의 점 경로(agent_auth.libs.config, 패키지는 __init__.py 로). 불러오는 것은 모듈 본문뿐이라
'if __name__ == "__main__"' 아래는 돌지 않는다. 바이트 코드는 남기지 않는다.
출력: 'import-check <판> <불러 본 모듈 수> OK|FAIL' 한 줄, 실패면 그 아래 파일마다 까닭. 종료 0|1.
"""
import os
import sys
import traceback

sys.dont_write_bytecode = True

ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), os.pardir, os.pardir))
PLUGINS = os.path.join(ROOT, "plugins")
SKIP_DIRS = {"__pycache__", ".pytest_cache", ".venv", ".git"}
HERE = os.path.dirname(os.path.abspath(__file__))
BASE_PATH = [p for p in sys.path if os.path.realpath(p or os.curdir) != os.path.realpath(HERE)]


def python_files(top):
    found = []
    for folder, dirs, files in os.walk(top):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        found.extend(os.path.join(folder, name) for name in sorted(files) if name.endswith(".py"))
    return found


def module_name(scripts, path):
    parts = os.path.relpath(path, scripts)[:-3].split(os.sep)
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def ours(module):
    path = getattr(module, "__file__", None)
    return bool(path) and os.path.abspath(path).startswith(PLUGINS + os.sep)


def forget_ours():
    for name in [n for n, m in list(sys.modules.items()) if m is not None and ours(m)]:
        del sys.modules[name]


def tail(text, lines=8):
    return "\n".join(text.rstrip().splitlines()[-lines:])


def main():
    failures = []
    for path in python_files(PLUGINS):
        try:
            with open(path, "rb") as f:
                compile(f.read(), path, "exec", dont_inherit=True)
        except (SyntaxError, ValueError) as error:
            failures.append((path, "컴파일: %s" % tail(traceback.format_exception_only(type(error), error)[-1])))
    imported = 0
    plugins = sorted(d for d in os.listdir(PLUGINS) if os.path.isdir(os.path.join(PLUGINS, d))) if os.path.isdir(PLUGINS) else []
    for plugin in plugins:
        scripts = os.path.join(PLUGINS, plugin, "src", "scripts")
        if not os.path.isdir(scripts):
            continue
        forget_ours()
        for path in python_files(scripts):
            name = module_name(scripts, path)
            if any(p == path for p, _ in failures):
                imported += 1
                continue
            sys.path[:] = [scripts] + BASE_PATH
            imported += 1
            try:
                __import__(name)
            except BaseException:  # noqa: BLE001  SystemExit 도 — 불러오다 멈추는 모듈은 실패다
                failures.append((path, "불러오기 %s: %s" % (name, tail(traceback.format_exc()))))
    forget_ours()
    ver = "%d.%d.%d" % sys.version_info[:3]
    print("import-check %s %d %s" % (ver, imported, "FAIL" if failures else "OK"))
    for path, why in failures:
        print("== %s" % os.path.relpath(path, ROOT))
        print(why)
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
