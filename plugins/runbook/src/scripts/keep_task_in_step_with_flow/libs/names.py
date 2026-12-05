"""이 케이스의 이름과 짝 — 한 자리에서. 패키지 이름 글자는 폴더에서 읽는다."""
import os
import re

PACKAGE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = "runbook:%s" % os.path.basename(PACKAGE_DIR).replace("_", "-")
TAG = "[runbook · task 를 흐름에 맞춘다]"

# 흐름 상태(coding-tools coding-job state) → 같은 이름 task 가 있어야 할 상태. none(연 적 없음)은 보지 않는다.
PAIRS = {"open": "active", "paused": "hold", "merged": "done", "abandoned": "done"}
# 흐름 상태를 바꾸는 coding-job 명령 — 이것이 든 Bash 명령 뒤에만 알린다
FLOW_COMMANDS = ("open", "pause", "resume", "merge", "abandon")
UNFINISHED = ("open", "active", "hold")
# 거꾸로 어긋남 — done 인 task 의 같은 이름 흐름이 아직 이 상태면 흐름을 닫으라고 한다(tasks 에는 done 에서 나가는 길이 없다)
DONE = "done"
STILL_OPEN = {"open": "열림", "paused": "멈춤"}
# 턴 끝 막기가 보는 done task 는 done 이 된 지 이만큼 안의 것만(날) — done 은 계속 쌓이니 오래된 것은 묻지 않는다
DONE_DAYS = 7

# 흐름 이름 규칙 — coding-tools coding-job 의 흐름 이름(영문·숫자·'-', 64자까지)과 같다. 흐름 이름 = task 폴더 이름 <번호>-<이름>.
# 이 규칙 밖 이름의 task 는 흐름이 있을 수 없어 묻지 않는다(케이스는 서로 부르지 않으니 open_flow_from_task 와 한 벌씩)
FLOW_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,63}$")
