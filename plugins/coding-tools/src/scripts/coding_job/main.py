#!/usr/bin/env python3
"""coding-job 입구(C축 coding-tools 플러그인): 명령 이름을 받아 commands/ 의 해당 명령으로 넘긴다. 아래 다섯 패키지(gig·review·inspect·merge·guard)는
그 main.py 명령으로만 부른다.

    main.py open <이름> --requirements <파일> [--lead <리드 이름>] [--terminal orca|tmux] [--machine <기기>] [--size small|normal]
                                                  (리드는 안 주면 세션 환경 STUDIO_AGENT, small 이면 작업 긱을 model.work_small 로)
    main.py size <이름> small|normal [--lead] [--wait [초]]   (흐름 크기 — 긱 브랜치에 'size' 커밋, 작업 긱 모델은 다음에 다시 띄울 때부터)
    main.py step <단계>                         (긱)
    main.py review <이름> [--lead] [--wait [초]]
    main.py resume <이름> [--lead] [--wait [초]]   (작업 긱이 내려가 있으면 같은 대화로 다시 띄운 뒤)
    main.py pause <이름> [--lead] [--wait [초]]    (쉬는 긱을 내리고 탭을 닫는다 — 작업 경로·기록·세션은 그대로)
    main.py abandon <이름> "<까닭>" [--lead] [--wait [초]] [--keep-worktree] [--local-only]   (흐름을 버림 — 긱·지켜보기·작업 경로·.local 을
                                                  치우고 가지는 남김, 리드 가지에 '<이름> abandon: <까닭>' 빈 커밋)
    main.py narrow                              (긱 — done 전 좁은 검사(설정 verify.narrow)를 돌리고 증거를 흐름 기록 폴더에, 실패면 종료 1)
    main.py inspect [<이름>] [--lead]           (긱·리드, 통과 못 하면 종료 1)
    main.py check <이름> [--lead] [--wait [초]] [--again]  (verify.run 이면 검증을 뒤에서 띄우고 바로 돌아옴)
    main.py pass <이름> [--lead] [--note <근거>] [--unverified <까닭>] [--wait [초]]  (검증 명령이 없으면 멈춤 — --unverified 로만 넘김)
    main.py rebase <이름> [--lead] [--wait [초]]  (긱 브랜치를 리드 브랜치 위로 미리 올림 — 부딪히면 긱에게 넘김)
    main.py merge <이름> [--lead] [--wait [초]]   (부딪히면 긱에게 넘기고 종료 2, 결과에 보낼 글)
    main.py batch open <묶음> [<흐름> …] [--lead]    (묶음 검증 — done 흐름을 리드 머리 위에 차례로 쌓는다, 설정 verify.batch 가
                                                  있을 때만. 흐름을 안 주면 done 흐름을 verify.batch.size 까지)
    main.py batch check|pass|merge|split|drop|status <묶음> … [--lead]   (맨 위 트리를 한 번 검증·통과·한 번에 합침,
                                                  실패면 원인 흐름 drop <묶음> <흐름> 또는 split [--as <새 묶음>])
    main.py status [<이름>] [--lead]
    main.py reauth <이름> [--lead] [--wait | --now]  (긱을 마더 세션의 지금 토큰으로 같은 대화를 이어 띄움)
    main.py reauth --all [--lead]                (계정이 어긋난 작업 긱만 전부, 기다리지 않음 — 하나라도 실패면 종료 1)
    main.py send <이름> <글> [--lead] [--to work|review]   (긱의 받은 편지함 소켓에 직접 — 긱이 있는 기기에서)
    main.py watch <이름> | --all [--lead]        (지켜보기의 사건 하나를 한 줄로 내고 끝 — 없으면 생길 때까지 기다림)
    main.py move <이름> | --all --machine <기기> [--lead] [--wait [초]]   (긱을 다른 기기로 — 복사·대조·이어 띄움 확인 뒤 옛 것 정리,
                                                  실패하면 되돌림. 되돌렸으면 종료 1)
    main.py verify-state --root <자리> --tree <트리> [--records <뿌리>]   (안쪽 — 다른 기기의 검증 기록을 접두 너머로 볼 때)
    main.py whoami [--cwd <자리>]                 (이 세션이 긱인가 — {"gig": true|false}, 판정은 guard whoami. 늘 종료 0)
    main.py state <흐름> [<흐름> …] [--lead <리드>]  (흐름들의 지금 상태 open|paused|merged|abandoned|none — 닫힌 흐름까지, 읽기만)
    main.py lead-start                           (SessionStart 훅 — 표준 입력에 훅 JSON. 리드가 뜨면 계정이 어긋난 작업 긱을
                                                  다시 띄우고 한 줄을 추가 맥락으로. 늘 종료 0)
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)  # src/scripts — 플러그인 공용 libs 와 이 패키지를 이름으로 찾는다
# 이 폴더는 import 길에서 뺀다 — 이 폴더 안 libs·commands 가 공용 libs 를 가리지 않게
sys.path[:] = [p for p in sys.path if os.path.realpath(p or os.curdir) != os.path.realpath(HERE)]
sys.path.insert(0, SCRIPTS)

from coding_job.commands import cli  # noqa: E402
from libs.errors import Stop  # noqa: E402

COMMANDS = {"open": cli.open_, "size": cli.size, "step": cli.step, "review": cli.review, "resume": cli.resume, "pause": cli.pause,
            "abandon": cli.abandon, "narrow": cli.narrow,
            "inspect": cli.inspect, "check": cli.check, "pass": cli.pass_, "rebase": cli.rebase, "merge": cli.merge, "batch": cli.batch,
            "status": cli.status, "reauth": cli.reauth, "lead-start": cli.lead_start, "send": cli.send,
            "watch": cli.watch, "move": cli.move, "verify-state": cli.verify_state, "whoami": cli.whoami,
            "state": cli.state}


def main(argv):
    if not argv or argv[0] not in COMMANDS:
        sys.stderr.write("쓰는 법: main.py {%s} …\n" % ",".join(COMMANDS))
        return 2
    try:
        return COMMANDS[argv[0]](argv[1:])
    except Stop as stop:
        sys.stderr.write("coding-job: %s\n" % stop)
        if getattr(stop, "result", None) is not None:
            return cli._out(dict(stop.result, error=str(stop)), 2)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
