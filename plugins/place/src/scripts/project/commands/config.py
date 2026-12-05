"""config example | config skeleton | config check — 세팅 파일의 이 패키지 칸(place.project) 안내.

- example: 이 칸의 예시 JSON(값은 자리 표시). 세팅 파일의 꼭대기부터 이 칸까지의 꼴로 낸다.
- skeleton: 이 칸의 빈 뼈대 — 칸 넷의 자리만(값은 null). 세팅 파일을 읽지 않는다. 손으로 채운다.
- check: 찾은 세팅 파일에서 이 칸만 검사해 JSON 으로. 문제가 없으면 종료 0, 있으면 1. 세팅 파일을 못 찾으면 멈춘다(2).
"""
import json
import sys

from project.libs import config, settings
from libs.errors import Stop

EXAMPLE = {"repo": "<저장소 폴더 이름>", "origin": "<원본 저장소 주소>", "hub": "<가운데 기기 이름>",
           "base": "<바탕 브랜치>"}


def main(args):
    if args in (["example"], ["skeleton"]):
        value = EXAMPLE if args == ["example"] else dict((key, None) for key in config.KEYS)
        for key in reversed(settings.KEYS):
            value = {key: value}
        sys.stdout.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
        return 0
    if args == ["check"]:
        path, project = settings.load()
        found = config.problems(project)
        report = {"file": path, "section": settings.WHERE, "ok": not found, "problems": found}
        sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        return 0 if not found else 1
    raise Stop("쓰는 법: config {example,skeleton,check}")
