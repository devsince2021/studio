"""Discord 웹훅 — 주소 파일 읽기·주소 꼴 검사·보내기. **주소와 토큰은 어떤 오류·결과·로그에도 싣지 않는다.**

- 주소 꼴은 `https://discord.com/api/webhooks/<숫자>/<토큰>`만(포트·사용자 정보 없이, 다른 호스트 — discordapp.com·ptb.discord.com —
  거절). 파일의 물음표 뒤·# 뒤는 버리고 `?wait=true`를 붙여 Discord 가 만든 메시지를 돌려받는다(messageId).
- 보내기는 리다이렉트를 따르지 않는다. 멘션은 `allowed_mentions: {"parse": []}`로 막는다. 2xx 이고 돌아온 JSON 의 `id`·`channel_id`가
  숫자 글일 때만 받았다고 본다 — 그 밖은 모두 "전송 실패 또는 접수 불명" 한 글로.

시험용: 환경 변수 AGENTS_NOTIFY_FAKE_BASE(예: http://127.0.0.1:<포트>)가 있으면 검사를 지난 주소의 앞머리(https://discord.com)만
그것으로 바꿔 보낸다 — 경로·?wait=true·본문·리다이렉트 거부는 그대로. 실제 Discord 로 보내지 않는 시험이 쓴다. 바꾸는 곳은
127.0.0.1·localhost 만 받는다(아니면 보내기 전에 멈춘다 — 경로에 웹훅 id·토큰이 든다). agent start --env 도 이 이름을 받지 않는다.
"""
import json
import os
import re
import stat
import urllib.error
import urllib.parse
import urllib.request

from libs.errors import Stop

FAKE_ENV = "AGENTS_NOTIFY_FAKE_BASE"
FAKE_HOSTS = ("127.0.0.1", "localhost")  # 시험용 바꾸기가 받는 호스트 — 이 기기의 루프백만
FAKE_REFUSED = ("시험용 바꾸기 %s 는 http(s)://127.0.0.1·localhost[:포트] 만 받는다 — 보내지 않았다(운영에서는 이 환경 변수를 "
                "두지 않는다)" % FAKE_ENV)
HOST = "discord.com"
PATH = re.compile(r"^/api/webhooks/[0-9]+/[A-Za-z0-9_-]+$")
TIMEOUT = 10  # 초 — 환경과 무관한 상한(ask-user 와 같다)
AGENT = "studio-agents-notify/1"
BAD = "웹훅 파일을 확인하세요(주소는 출력하지 않습니다): %s"
FAILED = "Discord 전송 실패 또는 접수 불명 — 기록하지 않았다(채널을 확인한 뒤 같은 key 로 다시 부르면 보낸다, 저절로 다시 보내지 않는다)"


def read(path):
    """웹훅 파일에서 검사를 지난 주소(?wait=true 붙임)와 알림 목록. 못 읽거나 꼴이 틀리면 멈춘다 — 주소는 싣지 않는다."""
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read().strip()
    except (OSError, UnicodeDecodeError) as error:
        raise Stop(BAD % ("%s 를 읽지 못했다(%s)" % (path, getattr(error, "strerror", None) or type(error).__name__)))
    url = checked(text)
    if url is None:
        raise Stop(BAD % ("%s 의 주소가 https://discord.com/api/webhooks/<숫자>/<토큰> 꼴이 아니다" % path))
    return url, notices(path)


def checked(text):
    """주소 꼴이 맞으면 ?wait=true 를 붙인 주소, 아니면 None."""
    try:
        parts = urllib.parse.urlsplit(text)
        port = parts.port
    except ValueError:
        return None
    if (parts.scheme != "https" or parts.hostname != HOST or port is not None or parts.username is not None
            or parts.password is not None or parts.netloc.lower() != HOST or not PATH.match(parts.path)):
        return None
    return urllib.parse.urlunsplit(("https", HOST, parts.path, "wait=true", ""))


def notices(path):
    """웹훅 파일이 다른 사람에게 읽히게 열려 있으면 알림 한 줄(거절하지 않는다 — ask-user 도 권한을 막지 않는다)."""
    try:
        mode = stat.S_IMODE(os.stat(path).st_mode)
    except OSError:
        return []
    if mode & 0o077:
        return ["웹훅 파일 권한이 열려 있다(%04o) — chmod 600 %s" % (mode, path)]
    return []


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, "리다이렉트를 따르지 않는다", headers, fp)


def _target(url):
    """보낼 곳 — 시험용 바꾸기(FAKE_ENV)가 있으면 그 앞머리로. 바꾸는 곳은 이 기기의 루프백(FAKE_HOSTS)만 받는다 — 경로에 웹훅 id·
    토큰이 들어 있어 다른 호스트로(평문 http 로도) 내보내지 않게. 아니면 보내기 전에 멈춘다(값은 싣지 않는다)."""
    base = os.environ.get(FAKE_ENV)
    if not base:
        return url
    try:
        fake = urllib.parse.urlsplit(base)
        good = (fake.scheme in ("http", "https") and fake.hostname in FAKE_HOSTS and fake.username is None
                and fake.password is None and (fake.port is None or fake.port > 0))  # 꼴이 틀린 포트는 ValueError
    except ValueError:
        good = False
    if not good:
        raise Stop(FAKE_REFUSED)
    parts = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((fake.scheme, fake.netloc, parts.path, parts.query, ""))


def post(url, content):
    """보내고 Discord 가 만든 메시지 id. 무엇이 틀려도 FAILED 한 글로 멈춘다(주소·응답을 싣지 않는다)."""
    body = json.dumps({"content": content, "allowed_mentions": {"parse": []}}, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(_target(url), data=body, method="POST",
                                     headers={"Content-Type": "application/json", "User-Agent": AGENT})
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(request, timeout=TIMEOUT) as response:
            if not 200 <= response.status < 300:
                raise ValueError()
            got = json.loads(response.read().decode("utf-8"))
        message, channel = got.get("id"), got.get("channel_id")
        if not (isinstance(message, str) and message.isdigit() and isinstance(channel, str) and channel.isdigit()):
            raise ValueError()
    except Exception:  # noqa: BLE001 — 까닭(주소가 섞일 수 있다)을 싣지 않고 한 글로
        raise Stop(FAILED)
    return message
