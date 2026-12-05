"""ssh 명령 짜기. 사용자의 ~/.ssh/config 에 기대지 않고 설정 파일의 값으로 짠다.

- 키: 대상 기기의 from[지금 기기].key
- 주소·포트: from[지금 기기].host/port 가 null 이 아니면 그 값, 아니면 기본 host/port
- via: 거쳐 가는 기기로 가는 ssh 를 ProxyCommand 로 붙인다(지금 기기에서 바로 거는
  ssh 라서 거쳐 가는 기기의 known_hosts 는 건드리지 않는다).
- 대상 user·host 는 꼴을 다시 본다(schema.ssh_word — 영문·숫자·`._-` 이고 `-`로 시작하지 않음, 또는 IP 주소).
  손으로 고친 설정이 ssh 옵션(`-oProxyCommand=…`)으로 읽히지 않게, 대상 앞에는 `--` 를 둔다.
"""
import os
import shlex

from machines.libs.config import machine
from machines.libs.schema import ssh_word
from libs.errors import Stop

CONNECT_TIMEOUT = 10


def _hop(machines, here, name):
    target = machine(machines, name)
    route = (target.get("from") or {}).get(here)
    if route is None:
        raise Stop("길이 없다: %s 에서 %s 로 가는 길이 설정(from)에 없다" % (here, name))
    host = route.get("host") or target["host"]
    port = route.get("port") or target["port"]
    for field, value in (("user", target.get("user")), ("host", host)):
        if not ssh_word(value):
            raise Stop("%s.%s: ssh 대상 꼴이 아니다(영문·숫자·._- 이고 - 로 시작하지 않음, 또는 IP 주소): %r" % (name, field, value))
    key = os.path.expanduser(route["key"])
    return target, host, port, key


def base(machines, here, name, extra=()):
    """name 기기로 가는 ssh 앞부분(대상 user@host 까지). extra 는 `--` 앞에 더할 옵션."""
    target, host, port, key = _hop(machines, here, name)
    argv = [
        "ssh",
        "-F", "none",
        "-i", key,
        "-p", str(port),
        "-o", "BatchMode=yes",
        "-o", "IdentitiesOnly=yes",
        "-o", "ConnectTimeout=%d" % CONNECT_TIMEOUT,
    ]
    via = target.get("via")
    if via:
        proxy = base(machines, here, via, ["-W", "%h:%p"])
        argv += ["-o", "ProxyCommand=" + " ".join(shlex.quote(a) for a in proxy)]
    return argv + list(extra) + ["--", "%s@%s" % (target["user"], host)]


def command(machines, here, name, remote_argv):
    """here 기기에서 name 기기로 remote_argv 를 실행하는 ssh 명령."""
    if not remote_argv:
        raise Stop("실행할 명령이 없다")
    remote = " ".join(shlex.quote(a) for a in remote_argv)
    return base(machines, here, name) + [remote]
