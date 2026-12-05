"""send <받는 쪽> <글> --from <보내는 쪽> [--machine <기기>] — 글 앞에 "[보내는 쪽 → 받는 쪽] " 을 붙여 받는 쪽의
받은 편지함 소켓에 한 덩어리로 보낸다. 받는 쪽이 돌고 있지 않으면 띄우지 않는다 — 그때 세팅 파일 agents.agent.sessions 에 그 이름의
세션 가리킴이 있으면(플러그인으로 띄우지 않은 세션) 그 길로 보내고(route upward-session, notices 에 한 줄), 없으면 실패 글에
그 길을 한 줄 알리고 실패한다(--machine 을 주면 다른 길을 보지 않는다). 보내기만 한다. 결과의 route 가 간 길(agent·upward-session).
send <부모> <글> --upward [--from <보내는 쪽>] — 보내는 쪽(--from, 없으면 그 세션 환경의 STUDIO_AGENT)의 부모에게(hierarchy 의 부모
기록 — 받는 쪽은 그 부모여야 한다): 부모가 플러그인 에이전트면 위와 같은 send, 손 세션이면 세팅 sessions 의 세션 가리킴으로.
결과에 upward true·parent(부모 기록). 부모 기록이 없으면 까닭과 함께 멈춘다."""
import argparse
import json
import sys

from agent.libs import flow, parent, upward
from libs.errors import Stop


def main(args):
    parser = argparse.ArgumentParser(prog="main.py send")
    parser.add_argument("to")
    parser.add_argument("text")
    parser.add_argument("--from", dest="sender", help="보내는 쪽 이름(--upward 이고 플러그인이 띄운 세션이면 골라서)")
    parser.add_argument("--machine", help="받는 쪽의 기기(안 주면 지금 기기)")
    parser.add_argument("--upward", action="store_true",
                        help="보내는 쪽의 부모에게(hierarchy 의 부모 기록 — 받는 쪽은 그 부모)")
    opts = parser.parse_args(args)
    if opts.upward:
        if opts.machine:
            parser.error("--upward 에는 --machine 을 주지 않는다(부모 기록의 기기로 보낸다)")
        got = parent.up(opts.to, opts.text, opts.sender)
    else:
        if not opts.sender:
            parser.error("--from 이 꼭 있어야 한다")
        try:
            got = flow.send(opts.to, opts.text, opts.sender, opts.machine)
        except flow.NotRunning as stop:
            point = None if opts.machine else upward.point_for(opts.to)
            if point is None:
                raise Stop("%s\n%s" % (stop, upward.HINT))
            got = upward.to_session(opts.to, point, opts.text, opts.sender)
            got["notices"].append(upward.FELL_BACK % (opts.to, got["socket"]))
    sys.stdout.write(json.dumps(got, ensure_ascii=False, indent=2) + "\n")
    return 0
