"""start --folder <폴더> --home <홈> --name <이름> --session-id <UUID> --model <모델> [--prompt <첫 지시>]
[--terminal <프리셋>] [--anchor <닻>] [--env <이름=값>]… --exec-prefix <JSON 배열>
— 새 탭(프리셋, 기본 orca)을 닻 아래에 열고 띄움 스크립트를 넣어 새 대화(--session-id)로 Claude 를 띄운다.
Claude 는 폴더에서 뜬다. 토큰은 표준 입력으로만 받는다."""
import argparse
import json
import sys

from worker_thread.libs import runner, thread
from libs.errors import Stop


def parser_for(prog, resume=False):
    parser = argparse.ArgumentParser(prog=prog)
    parser.add_argument("--folder", required=True, help="Claude 를 띄울 폴더(절대 경로)")
    parser.add_argument("--home", required=True, help="Claude 홈(CLAUDE_CONFIG_DIR 로 쓸 절대 경로)")
    parser.add_argument("--name", required=True, help="세션 이름(--name), 터미널 제목")
    parser.add_argument("--session-id", required=True, help="세션 id(UUID) — 띄움 자리도 이 값으로 가린다")
    parser.add_argument("--model", required=True, help="띄울 모델(claude 실행 줄에 --model 로 박는다, fable 은 거절)")
    parser.add_argument("--prompt", help="첫 지시(이번에 띄울 때 claude 실행 인자로 넘긴다)")
    parser.add_argument("--terminal", help="터미널 프리셋 이름(terminals.json, 안 주면 그 파일의 기본값)")
    parser.add_argument("--anchor", help="탭을 걸 자리(절대 경로) — 프리셋의 open 이 {anchor} 를 쓰면 꼭"
                                         "(orca: Orca 에 보이는 워크트리 꼭대기, anchor 명령으로 고른다)")
    parser.add_argument("--env", action="append", default=[], metavar="이름=값",
                        help="이번 띄움에서 Claude 에 더할 환경 하나(되풀이 가능, 값은 한 줄 — 뜻은 모르고 넘기기만 한다, 토큰은 넣지 않는다)")
    if resume:
        parser.add_argument("--handle", help="기록에 있는 옛 탭의 손잡이 — 걸리지 않았거나(orphaned) 새 탭을 열게 되면, 새 탭이 뜬 뒤 "
                                             "셸만 남았을 때 닫는다")
        parser.add_argument("--tab-id", help="그 탭의 탭 id(start·resume 결과의 tab_id) — 손잡이가 바뀌었으면 이것으로 다시 찾는다")
        parser.add_argument("--old-tty", help="방금 내린 Claude 가 돌던 tty(/dev/…, stop 결과의 tty) — 옛 탭을 볼 길, "
                                              "--handle 이 없으면 그 탭을 알리기만 한다")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    return parser


def run(prog, action, args, resume=False):
    opts = parser_for(prog, resume).parse_args(args)
    token = sys.stdin.read().strip()
    extra = {"old_tty": opts.old_tty, "old_tab_id": opts.tab_id} if resume else {}
    if extra.get("old_tty") and not opts.old_tty.startswith("/dev/"):
        raise Stop("--old-tty 는 /dev/… 경로다: %r" % opts.old_tty)
    result = action(runner.Runner(runner.parse(opts.exec_prefix)), opts.folder, opts.home, opts.name,
                    opts.prompt, token, opts.terminal, opts.session_id, opts.model, opts.anchor,
                    getattr(opts, "handle", None), opts.env, **extra)
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0


def main(args):
    return run("main.py start", thread.start, args)
