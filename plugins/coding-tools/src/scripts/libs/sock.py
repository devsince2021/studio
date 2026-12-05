"""세션의 받은 편지함 소켓에 글 한 줄 쓰기 — 패키지를 모르는 공용 자리(coding-job 이 긱에게·지켜보기가 리드에게 쓴다).

글 꼴은 Claude 세션 간 메시지 꼴(줄 단위 JSON 한 줄: type user·message·from·msg_id). 쓰는 것은 받는 세션이 있는 기기에서 —
작은 파이썬 스크립트(아래 SCRIPT, 이 파일 한 벌)를 실행 앞머리(libs/at.py) 너머로 **표준 입력으로 흘려** `python3 -` 로 돌린다
(글·소켓 자리는 스크립트 안에 박혀 건너가 프로세스 목록에 보이지 않는다). 같은 기기면 같은 스크립트를 이 기기에서 돌린다.
스크립트 소스는 ASCII 만이다 — 글(줄 단위 JSON 의 UTF-8 바이트)·소켓 자리는 base64 로 짧은 줄에 나눠 싣고 그 기기에서 푼다.
그 기기의 python3 이 시스템 3.9 같은 판이면 긴 비 ASCII 소스 줄을 읽다 'Non-UTF-8 code' SyntaxError 로 멈추기 때문이다
(로캘과 무관 — 비대화 ssh 의 PATH 는 /usr/bin 이라 그 판이 잡힌다). 받는 쪽이 돌려준 것도 바이트 그대로 낸다.
보낸 쪽의 권한 모드를 꾸며 밝히는 장치는 넣지 않는다 — 받는 세션 홈 settings 의 crossSessionInbound 가 accept 가 아니면 받는
쪽이 보류할 수 있다(부르는 쪽이 알린다).
"""
import base64
import json
import uuid

from libs.errors import Stop

SCRIPT = r'''import base64, socket, sys
path = base64.b64decode(%(path)s).decode("utf-8")
data = base64.b64decode(%(data)s)
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.settimeout(5)
s.connect(path)
s.sendall(data)
s.shutdown(socket.SHUT_WR)
got = b""
try:
    while True:
        part = s.recv(4096)
        if not part:
            break
        got += part
except socket.timeout:
    pass
s.close()
out = getattr(sys.stdout, "buffer", None)
if out is not None:
    out.write(got)
else:
    sys.stdout.write(got.decode("utf-8", "replace"))
'''


def _ascii(raw):
    """바이트 → 소스에 둘 ASCII 식(base64 를 76자 줄로 나눈 괄호 안 이어 붙이기)."""
    text = base64.b64encode(raw).decode("ascii")
    parts = [text[i:i + 76] for i in range(0, len(text), 76)] or [""]
    return "(\n" + "\n".join("    %r" % p for p in parts) + "\n)"


def send(at, socket_path, text, sender):
    """at 기기의 socket_path 에 글 하나. {"sent": True, "msg_id", "reply"}. 못 쓰면 멈춘다."""
    if not socket_path:
        raise Stop("받는 세션의 받은 편지함 소켓을 모른다")
    msg_id = str(uuid.uuid4())
    message = {"type": "user", "message": {"role": "user", "content": text}, "from": sender, "msg_id": msg_id}
    line = (json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8")
    script = SCRIPT % {"path": _ascii(socket_path.encode("utf-8")), "data": _ascii(line)}
    done = at.run([at.python(), "-"], data=script)
    if done.returncode != 0:
        raise Stop("소켓에 쓰지 못했다(%s%s): %s" % (socket_path, "" if at.local else ", %s 기기" % at.machine,
                                                " ".join(done.stderr.strip().splitlines()[-1:])))
    return {"sent": True, "msg_id": msg_id, "reply": done.stdout.strip() or None}
