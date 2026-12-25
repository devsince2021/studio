#!/usr/bin/env python3
"""command-rules 입구: 명령 이름을 받아 commands/ 의 해당 명령으로 넘긴다.

    main.py pre-tool                              (명령 규칙 PreToolUse 훅 — 모든 세션의 Bash 앞, 표준 입력으로 훅 JSON)
    main.py permission-request                    (확인 창 PermissionRequest 훅 — bypassPermissions 세션의 Bash, 표준 입력으로 훅 JSON)
    main.py config {example,skeleton,check}       (세팅 파일의 이 패키지 칸 agents.command-rules 안내·검사)
    main.py secret-view <파일|->                  (비밀 파일·Vault 비밀을 키 이름과 꼴만 — 값은 모두 ***. 내장 판정 secret-read 가 알리는 길)

규칙은 프로젝트 <저장소 꼭대기>/.agents/guard/rules.json 과 세팅 agents.command-rules 의 rules·paths 를 합친 것(libs/cmdrules.py).
다른 패키지를 부르지 않고 엮는 agent 도 이 패키지를 부르지 않는다 — 훅 하나로 혼자 돈다.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)  # src/scripts — 플러그인 공용 libs 와 이 패키지를 이름으로 찾는다
# 이 폴더는 import 길에서 뺀다 — 이 폴더 안 libs·commands 가 공용 libs 를 가리지 않게
sys.path[:] = [p for p in sys.path if os.path.realpath(p or os.curdir) != os.path.realpath(HERE)]
sys.path.insert(0, SCRIPTS)

from command_rules.commands import config, permission_request, pre_tool, secret_view  # noqa: E402
from libs.errors import Stop  # noqa: E402

COMMANDS = {
    "pre-tool": pre_tool.main,
    "permission-request": permission_request.main,
    "config": config.main,
    "secret-view": secret_view.main,
}
HOOK_SHAPED = re.compile(r"(^|-)(pre-tool|post-tool|permission-request|stop|start)$")


def main(argv):
    if argv and argv[0] not in COMMANDS and HOOK_SHAPED.search(argv[0]):
        # 훅 꼴 이름인데 모르는 하위 명령 — 훅 줄(hooks.json)이 이 코드보다 새 판이다(판을 되돌린 뒤 등). 종료 2 면 PreToolUse 가
        # 모든 Bash 를 막아 그 세션이 멈추므로 지나간다(자기 오류는 열림 실패와 같은 원칙). 그 밖은 쓰는 법(종료 2)
        sys.stderr.write("[agents command-rules] 모르는 훅 입구 %s — 이 판에 없어 판정 없이 지나간다(플러그인 판과 훅 줄을 맞춘다)\n"
                         % argv[0])
        return 0
    if not argv or argv[0] not in COMMANDS:
        sys.stderr.write("쓰는 법: main.py {%s} …\n" % ",".join(COMMANDS))
        return 2
    try:
        return COMMANDS[argv[0]](argv[1:])
    except Stop as stop:
        sys.stderr.write("command-rules: %s\n" % stop)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
