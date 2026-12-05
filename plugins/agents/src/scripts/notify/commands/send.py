"""send --key <열쇠> --from <보내는 쪽> --title <제목> --body <본문> [--dry-run] — 사람에게 알림 한 건(Discord 웹훅).

결과(표준 출력 JSON 하나, 종료 0): {"key", "sent", "repeated", "dry_run", "messageId", "sent_at", "notices"}
(--dry-run 이면 "length"·"enabled"도). 거절은 종료 2·표준 오류 `notify: <까닭>` — 꺼짐·칸 꼴·2000자 넘음·웹훅 파일·다른 전송 중·
전송 실패 또는 접수 불명. 웹훅 주소와 토큰은 어디에도 싣지 않는다.
"""
import argparse
import json
import sys

from libs.errors import Stop
from notify.libs import notice

USAGE = "쓰는 법: send --key <열쇠> --from <보내는 쪽> --title <제목> --body <본문> [--dry-run]"


def main(args):
    parser = argparse.ArgumentParser(prog="main.py send")
    parser.add_argument("--key", required=True, help="같은 알림을 가르는 열쇠(소문자·숫자·.-_ 3~80자) — 같은 key 는 한 번만")
    parser.add_argument("--from", dest="sender", required=True, help="보내는 쪽 이름")
    parser.add_argument("--title", required=True)
    parser.add_argument("--body", required=True)
    parser.add_argument("--dry-run", action="store_true", help="보내지도 적지도 않고 길이·중복·켜짐만 본다")
    try:
        opts = parser.parse_args(args)
    except SystemExit as error:
        if error.code:
            raise Stop(USAGE)
        raise
    got = notice.send(opts.key, opts.sender, opts.title, opts.body, opts.dry_run)
    sys.stdout.write(json.dumps(got, ensure_ascii=False, indent=2) + "\n")
    return 0
