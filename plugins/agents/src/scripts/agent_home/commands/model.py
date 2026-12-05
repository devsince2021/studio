"""model — 홈에 넣을 settings 의 model 값(src/presets/agent-home.json). 띄우는 쪽이 실행 줄의 --model 로 박는 데 쓴다.

판정(fable 거절 등)은 하지 않는다 — 값이 없거나 빈 글이면 멈출 뿐이다."""
import argparse
import json
import sys

from agent_home.libs import config
from libs.errors import Stop


def main(args):
    argparse.ArgumentParser(prog="main.py model").parse_args(args)
    value = (config.load().get("settings.json") or {}).get("model")
    if not isinstance(value, str) or not value.strip():
        raise Stop("%s 의 settings.json.model 이 없거나 비었다" % config.path())
    sys.stdout.write(json.dumps({"model": value.strip(), "file": config.path()}, ensure_ascii=False, indent=2) + "\n")
    return 0
