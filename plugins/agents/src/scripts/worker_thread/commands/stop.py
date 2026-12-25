"""stop [--pid <pid> [--kill]] [--close-tab --home <홈> --session-id <UUID> [--terminal <프리셋>] [--handle <손잡이> [--tab-id <탭 id>]]] --exec-prefix <JSON 배열>
— Claude 에 SIGTERM 을 보내 곱게 끝낸다. 기본은 탭과 띄움 스크립트를 남긴다(띄움 스크립트는 다음 토큰을 기다린다).
--close-tab 이면 그 뒤 띄움 스크립트도 끝내고 탭까지 닫는다 — 닫지 못한 것은 멈추지 않고 notices 로 알린다
(그때는 --pid 를 빼도 된다 — Claude 가 이미 없을 때).
--kill 이면 SIGTERM 기다림이 다해도 멈추지 않고 직계 자식에 SIGTERM·Claude 에 SIGKILL 을 보내고 다시 기다린다(process "killed")."""
import argparse
import json
import sys

from worker_thread.libs import runner, thread
from libs.errors import Stop


def main(args):
    parser = argparse.ArgumentParser(prog="main.py stop")
    parser.add_argument("--pid", type=int, help="끝낼 Claude 의 pid(--close-tab 이면 빼도 된다)")
    parser.add_argument("--kill", action="store_true",
                        help="SIGTERM 기다림이 다하면 직계 자식에 SIGTERM·Claude 에 SIGKILL 뒤 다시 기다린다(내렸다 다시 띄우는 길)")
    parser.add_argument("--close-tab", action="store_true",
                        help="Claude 가 끝난 뒤 띄움 스크립트도 끝내고 탭까지 닫는다(못 닫으면 notices 로 알림)")
    parser.add_argument("--home", help="Claude 홈(--close-tab 일 때 꼭, 띄울 때 준 값)")
    parser.add_argument("--session-id", help="세션 id(--close-tab 일 때 꼭, 띄울 때 준 값)")
    parser.add_argument("--terminal", help="띄울 때 쓴 터미널 프리셋 이름(--close-tab 일 때만)")
    parser.add_argument("--handle", help="띄울 때 받은 터미널 손잡이(--close-tab 일 때만, 없으면 탭은 닫지 않고 알린다)")
    parser.add_argument("--tab-id", help="그 탭의 탭 id(start·resume 결과의 tab_id) — 손잡이가 바뀌었으면 이것으로 다시 찾는다(--close-tab 일 때만)")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    opts = parser.parse_args(args)
    tab = None
    if opts.close_tab:
        if not opts.home or not opts.session_id:
            raise Stop("--close-tab 에는 --home 과 --session-id 가 꼭 있어야 한다")
        tab = {"home": opts.home, "session_id": opts.session_id, "terminal": opts.terminal, "handle": opts.handle,
               "tab_id": opts.tab_id}
    elif opts.home or opts.session_id or opts.terminal or opts.handle or opts.tab_id:
        raise Stop("--home·--session-id·--terminal·--handle·--tab-id 는 --close-tab 과 함께만 쓴다")
    if opts.kill and opts.pid is None:
        raise Stop("--kill 은 --pid 와 함께만 쓴다")
    result = thread.stop(runner.Runner(runner.parse(opts.exec_prefix)), opts.pid, tab, opts.kill)
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
