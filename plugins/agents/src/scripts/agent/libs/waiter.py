#!/usr/bin/env python3
"""기다림 스크립트 — agent stop·restart·remove·rotate 가 떼어 내 띄운다(새 세션, 부른 기기에서 돈다).

    waiter.py '<JSON: {"name", "machine", "sid", "then", "token"}>'

stopping 을 자기 pid 로 표시해 두고, Claude 가 쉬는 상태(idle)가 되면 내리고, 뒤 일(then)을 이어서 한 뒤
결과를 agent-home result 에 적는다. SIGTERM 을 받으면(내리기 전까지만) 취소하고 cancelled 를 적는다.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(os.path.dirname(HERE))  # src/scripts — 공용 libs 와 agent 를 이름으로 찾는다
# 이 폴더(agent/libs)는 import 길에서 뺀다 — 입구 main.py 와 같은 import 길로 돈다
sys.path[:] = [p for p in sys.path if os.path.realpath(p or os.curdir) != os.path.realpath(HERE)]
sys.path.insert(0, SCRIPTS)

from agent.libs import flow  # noqa: E402


if __name__ == "__main__":
    flow.wait_and_stop(json.loads(sys.argv[1]))
