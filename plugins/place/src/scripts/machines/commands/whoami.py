"""whoami — 지금 기기의 이름을 한 줄로."""
import sys

from machines.libs.config import load
from libs.errors import Stop
from machines.libs.identity import current


def main(args):
    if args:
        raise Stop("쓰는 법: whoami")
    sys.stdout.write(current(load()) + "\n")
    return 0
