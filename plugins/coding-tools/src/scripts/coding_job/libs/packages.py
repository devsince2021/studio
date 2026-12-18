"""같은 플러그인의 아래 패키지(gig·review·inspect·merge·guard)를 입구 명령으로 부른다.
파이썬 import 없이 옆 폴더의 main.py 를 프로세스로 실행하고, 값은 '--이름=값' 꼴로 넘긴다.
at(libs/at.py)을 주면 그 기기의 이 플러그인(모음 폴더 안)의 같은 입구를 그 기기에서 부른다 — 긱이 있는 기기의 일(긱 작업 경로·
긱 세션·긱 홈)은 그 기기에서 돈다. 같은 기기면 지금처럼 옆 폴더의 입구. stdin: 표준 입력(토큰 — 프로세스 목록에 보이지 않게)."""
import json
import os
import subprocess
import sys

from libs.at import UNREACHED, Unreached, unreached
from libs.errors import Stop

PACKAGES_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


FOLDER = {"inspect": "inspect_"}  # 폴더 이름이 부르는 이름과 다른 것 — inspect 는 표준 라이브러리 inspect 를 가리지 않게


def entry(package):
    """부르는 이름(gig·inspect·…) → 그 패키지 입구. 폴더 이름은 하이픈을 밑줄로, inspect 는 inspect_."""
    return os.path.join(PACKAGES_DIR, FOLDER.get(package, package.replace("-", "_")), "main.py")


def call(package, command, *flags, **options):
    at = options.pop("at", None)
    stdin = options.pop("stdin", None)
    far = at is not None and not at.local
    head = [at.python(), at.entry(FOLDER.get(package, package.replace("-", "_")))] if far else [sys.executable, entry(package)]
    argv = head + [command] + list(flags)
    for key, value in options.items():
        for one in (value if isinstance(value, list) else [value]):
            if one is not None:
                argv.append("--%s=%s" % (key.replace("_", "-"), one))
    if far:
        done = at.run(argv, data=stdin)
    else:
        done = subprocess.run(argv, input=stdin if stdin is not None else "", stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True)
    if done.returncode != 0:
        where = " (%s 기기)" % at.machine if far else ""
        text = (done.stderr.strip() or "%s %s 실패(종료 코드 %d)" % (package, command, done.returncode)) + where
        if far and done.returncode == UNREACHED and unreached(done.stderr):
            raise Unreached(text)  # 앞머리(ssh)가 그 기기에 닿지 못했다 — 명령 오류와 가른다
        raise Stop(text)
    try:
        return json.loads(done.stdout)
    except ValueError:
        raise Stop("%s %s 의 출력이 JSON 이 아니다%s: %s" % (package, command, " (%s 기기)" % at.machine if far else "",
                                                       done.stdout.strip()[:300]))
