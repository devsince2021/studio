"""이 케이스의 이름과 자리 — 한 자리에서. 패키지 이름 글자는 폴더에서 읽는다."""
import os
import re

PACKAGE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENTRY = os.path.join(PACKAGE_DIR, "main.py")
SKILL = "runbook:%s" % os.path.basename(PACKAGE_DIR).replace("_", "-")
OPEN = 'python3 "%s" open' % ENTRY  # 감싸는 명령의 앞머리 — 안내 글에 그대로
UNBIND = 'python3 "%s" unbind' % ENTRY  # 묶음을 푸는 명령의 앞머리 — 거절 글에 그대로

# 흐름 이름 규칙 — coding-tools coding-job 의 흐름 이름(영문·숫자·'-', 64자까지)과 같다. 흐름 이름 = task 폴더 이름 <번호>-<이름>
FLOW_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,63}$")
FLOW_RULE = "흐름으로 갈 task 는 이름을 영문·숫자·'-' 로 짓는다(흐름 이름 <번호>-<이름> 이 64자까지)"
