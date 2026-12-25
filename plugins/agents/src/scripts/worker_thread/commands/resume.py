"""resume --folder <폴더> --home <홈> --name <이름> --session-id <UUID> --model <모델> [--prompt <첫 지시>] [--terminal <프리셋>]
[--anchor <닻>] [--handle <옛 탭의 손잡이> [--tab-id <탭 id>]] --exec-prefix <JSON 배열>
— 같은 대화(claude --resume)로 이어 띄운다. 그 세션의 띄움 스크립트가 토큰을 기다리고 있으면 그 탭에 토큰을 넘기고,
없으면 새 탭(닻 아래)에 띄움 스크립트를 넣어 띄운다. --handle 의 옛 탭이 걸리지 않았으면(orphaned) 그 탭을 닫고 새 탭으로.
토큰은 표준 입력으로만 받는다."""
from worker_thread.commands import start
from worker_thread.libs import thread


def main(args):
    return start.run("main.py resume", thread.resume, args, resume=True)
