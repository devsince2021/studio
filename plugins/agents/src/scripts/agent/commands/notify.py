"""notify --key <열쇠> [--from <보내는 쪽>] --title <제목> --body <본문> [--dry-run] — 사람에게 알림 한 건(Discord 웹훅).

알림 전용이다 — 질문은 세션 대화에 쓰고, 여기서는 "알림 한 건"만 보낸다. 답·읽음은 추정하지 않는다. 보내는 쪽은 --from, 없으면 세션
환경 STUDIO_AGENT(agents 가 띄운 세션), 둘 다 없으면 멈춘다. 꼴은 notify 패키지가 맡는다 — 여기는 이름을 정해 `notify send`로 넘기고
결과를 그대로 낸다. 부른 기기에서 보낸다(웹훅 파일도 부른 기기의 세팅·파일 — 다른 기기로 넘기지 않는다).
"""
import argparse
import json
import os
import sys

from agent.libs import packages
from libs.errors import Stop

AGENT_ENV = "STUDIO_AGENT"


def main(args):
    parser = argparse.ArgumentParser(prog="main.py notify")
    parser.add_argument("--key", required=True, help="같은 알림을 가르는 열쇠 — 같은 key 는 한 번만")
    parser.add_argument("--from", dest="sender", help="보내는 쪽 이름(없으면 STUDIO_AGENT)")
    parser.add_argument("--title", required=True)
    parser.add_argument("--body", required=True)
    parser.add_argument("--dry-run", action="store_true")
    opts = parser.parse_args(args)
    sender = opts.sender if opts.sender is not None else (os.environ.get(AGENT_ENV) or "").strip()
    if not sender:
        raise Stop("보내는 쪽을 모른다 — --from 이 없고 세션 환경 %s 도 없다(--from <이름>으로 준다)" % AGENT_ENV)
    argv = ["send", "--key", opts.key, "--from", sender, "--title", opts.title, "--body", opts.body]
    if opts.dry_run:
        argv.append("--dry-run")
    got = packages.ok("notify", argv)
    sys.stdout.write(json.dumps(got, ensure_ascii=False, indent=2) + "\n")
    return 0
