"""지금 기기 알아내기.

설정의 기기마다 host 주소로 소켓을 잠깐 bind 해 본다(통신 없이 바로 닫음).
열리는 주소의 기기가 지금 기기다. 하나도 안 맞거나 둘 이상 맞으면 멈춘다.
"""
import socket

from libs.errors import Stop


def _bindable(host):
    try:
        family = socket.AF_INET6 if ":" in host else socket.AF_INET
        sock = socket.socket(family, socket.SOCK_STREAM)
    except OSError:
        return False
    try:
        sock.bind((host, 0))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def current(machines):
    matched = [name for name, m in machines.items() if m.get("host") and _bindable(m["host"])]
    if len(matched) != 1:
        raise Stop("내가 어느 기기인지 알 수 없다 (맞는 기기: %s)" % (", ".join(matched) or "없음"))
    return matched[0]
