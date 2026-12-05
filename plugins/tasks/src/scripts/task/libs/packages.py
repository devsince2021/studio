"""같은 플러그인의 아래 패키지(requirements, progress, history, carry)를 입구 명령으로 부른다.

파이썬 import 나 그 패키지의 파일 꼴을 직접 다루지 않고 옆 폴더의 main.py 를 프로세스로 실행한다.
값은 '--이름=값' 꼴로 넘긴다('-' 로 시작하는 글도 옵션으로 읽히지 않게).
"""
import json
import os
import subprocess
import sys

from libs.errors import Stop

PACKAGES_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def call(package, command, **options):
    argv = [sys.executable, os.path.join(PACKAGES_DIR, package, "main.py"), command]
    for key, value in options.items():
        values = value if isinstance(value, list) else [value]
        for one in values:
            if one is not None:
                argv.append("--%s=%s" % (key, one))
    done = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
    if done.returncode != 0:
        raise Stop(done.stderr.strip() or "%s %s 실패(종료 코드 %d)" % (package, command, done.returncode))
    return json.loads(done.stdout)
