#!/usr/bin/env python3
"""리드 쪽 지켜보기 프로세스의 입구 — coding-job 이 흐름마다 하나를 새 세션으로 떼어 띄운다(libs/watch.py ensure).

    python3 watcher.py <리드 쪽 긱 기록 자리 .agents/coding-jobs/.local/<리드>/<흐름>>

실행 줄에 그 기록 자리가 든다(살았는지 볼 때 pid 재사용을 거르는 표지). 몸통은 coding_job.libs.watch.loop.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(os.path.dirname(HERE))  # src/scripts
# 이 폴더는 import 길에서 뺀다 — 이 폴더 안 모듈이 공용 libs 를 가리지 않게
sys.path[:] = [p for p in sys.path if os.path.realpath(p or os.curdir) != os.path.realpath(HERE)]
sys.path.insert(0, SCRIPTS)

from coding_job.libs import watch  # noqa: E402

if __name__ == "__main__":
    sys.exit(watch.loop(sys.argv[1]))
