#!/usr/bin/env python3
"""guard 입구: 명령 이름을 받아 commands/ 의 해당 명령으로 넘긴다.

    main.py pre-tool --role work|review --rules <coding-job.json>     (긱 PreToolUse 훅)
    main.py stop --role work|review --rules <coding-job.json>         (긱 Stop 훅)
    main.py lead-stop --rules <coding-job.json>                       (리드 Stop 훅)
    main.py lead-pre-tool --rules <coding-job.json>                   (리드 PreToolUse 훅 — 강제 삭제)
    main.py turns --rules <coding-job.json> --worktree <리드 작업 경로> [--flow <흐름>]
    main.py probe --rules <coding-job.json> --worktree <긱 작업 경로> --home <긱 홈> [--records <뿌리>] [--exclude <경로>]…
                  [--verify-root <자리>] [--session <역할>=<세션 id>]…   (긱이 있는 기기에서 긱 쪽 사실 — 지켜보기가 읽는다, JSON)
    main.py can --rules <coding-job.json> --worktree <긱 작업 경로> --step <단계>
    main.py lead-hooks --worktree <자리>                                 (리드 훅 둘의 켜짐 여부, JSON)
    main.py trusted-scripts --worktree <자리>                            (세팅의 기기 자리 믿는 스크립트, JSON)
    main.py whoami --rules <coding-job.json> --cwd <자리>                 (이 세션이 긱인가, JSON {gig, lead, flow})
    main.py config example|check                                         (세팅 파일 coding-tools.guard 칸 안내)
리드 훅 둘은 기본 꺼짐 — 세팅 파일 coding-tools.guard 의 lead_stop·lead_pre_tool 이 true 일 때만 판정한다.
모르는 하위 명령이 훅 꼴 이름이면(판을 되돌려 훅 줄이 코드보다 새 판일 때) 아래 HOOK_SHAPED 로 종료 0 으로 지나간다.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)  # src/scripts — 플러그인 공용 libs 와 이 패키지를 이름으로 찾는다
# 이 폴더는 import 길에서 뺀다 — 이 폴더 안 libs·commands 가 공용 libs 를 가리지 않게
sys.path[:] = [p for p in sys.path if os.path.realpath(p or os.curdir) != os.path.realpath(HERE)]
sys.path.insert(0, SCRIPTS)

from guard.commands import cli  # noqa: E402
from libs.errors import Stop  # noqa: E402

COMMANDS = {"pre-tool": cli.pre_tool, "stop": cli.gig_stop, "lead-stop": cli.lead_stop, "lead-pre-tool": cli.lead_pre_tool,
            "turns": cli.turns, "probe": cli.probe, "can": cli.can, "lead-hooks": cli.lead_hooks,
            "trusted-scripts": cli.trusted_scripts, "whoami": cli.whoami, "config": cli.config}


HOOK_SHAPED = re.compile(r"(^|-)(pre-tool|post-tool|stop|start)$")


def main(argv):
    if argv and argv[0] not in COMMANDS and HOOK_SHAPED.search(argv[0]):
        # 훅 꼴 이름인데 모르는 하위 명령 — 훅 줄(세팅·hooks.json)이 이 코드보다 새 판이다(판을 되돌린 뒤 등). 종료 2 면
        # PreToolUse 가 모든 도구를 막아 그 세션이 멈추므로 지나간다(자기 오류는 열림 실패와 같은 원칙). 그 밖은 쓰는 법(종료 2)
        sys.stderr.write("[coding-tools guard] 모르는 훅 입구 %s — 이 판에 없어 판정 없이 지나간다(플러그인 판과 훅 줄을 맞춘다)\n" % argv[0])
        return 0
    if not argv or argv[0] not in COMMANDS:
        sys.stderr.write("쓰는 법: main.py {pre-tool,stop,lead-stop,lead-pre-tool,turns,probe,can,lead-hooks,trusted-scripts,whoami,config} …\n")
        return 2
    try:
        return COMMANDS[argv[0]](argv[1:])
    except Stop as stop:
        sys.stderr.write("guard: %s\n" % stop)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
