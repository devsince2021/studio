"""secret-view — 비밀 파일·Vault 비밀을 키 이름과 꼴만 보이고 값은 모두 `***`로 가린다(libs/secretview.py).

    main.py secret-view <파일>     파일 하나(스튜디오 세팅 파일·토큰 풀·.env 등)
    main.py secret-view -          표준 입력 — `vault kv get -format=json secret/<경로> | main.py secret-view -`

Vault 는 부르지 않는다(플러그인은 쓰는 프로젝트의 비밀 저장소를 모른다) — 출력을 파이프로 받는다. 명령 규칙의 내장 판정 secret-read 가
비밀을 그대로 읽는 명령을 막을 때 이 명령의 정확한 줄을 알린다. 열지 못하면 값 없이 까닭만 알리고 종료 2.
"""
import sys

from command_rules.libs import secretview
from libs.errors import Stop

USAGE = "쓰는 법: main.py secret-view <파일|->  (Vault: vault kv get -format=json secret/<경로> | main.py secret-view -)"


def main(args):
    if len(args) != 1 or (args[0].startswith("-") and args[0] != "-"):
        raise Stop(USAGE)
    if args[0] == "-":
        data = sys.stdin.buffer.read()
    else:
        try:
            with open(args[0], "rb") as f:
                data = f.read()
        except OSError as error:
            raise Stop("열지 못했다: %s (%s)" % (args[0], error.strerror or type(error).__name__))
    sys.stdout.write(secretview.view(data))
    return 0
