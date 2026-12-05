"""config example | config skeleton | config check — 세팅 파일의 이 패키지 칸(agents.notify) 안내.

- example: 이 칸의 예시 JSON(값은 자리 표시). 세팅 파일의 꼭대기부터 이 칸까지의 꼴로 낸다.
- skeleton: 이 칸의 빈 뼈대({} — webhook_file 은 골라서, 없으면 꺼짐). 세팅 파일을 읽지 않는다.
- check: 찾은 세팅 파일에서 이 칸만 검사해 JSON 으로 — webhook_file 은 `있음`·`꺼짐`·`없음`(파일이 없다)·`꼴 틀림`만(경로·주소 글자는
  내지 않는다), 모르는 칸·웹훅 파일 권한이 열림도 문제로. 문제가 없으면 종료 0, 있으면 1. 세팅 파일을 못 찾거나 칸이 없으면 멈춘다(2).
"""
import json
import os
import sys

from libs.errors import Stop
from notify.libs import hook, settings


def _dump(value):
    sys.stdout.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def check():
    path, section = settings.load()
    found = []
    state = "꺼짐"
    if not isinstance(section, dict):
        found.append("%s 는 JSON 객체여야 한다" % settings.WHERE)
        section = {}
    found += ["모르는 칸: %s" % key for key in section if key != settings.FIELD]
    value = section.get(settings.FIELD)
    if not (value is None or (isinstance(value, str) and not value.strip())):
        try:
            hook_file = settings.path_of(value)
        except Stop as why:
            found.append(str(why))
            state = "꼴 틀림"
        else:
            if not os.path.isfile(hook_file):
                found.append("%s 가 가리키는 웹훅 파일이 없다" % settings.FIELD)
                state = "없음"
            else:
                try:
                    hook.read(hook_file)
                    state = "있음"
                except Stop:
                    found.append("웹훅 파일의 주소가 https://discord.com/api/webhooks/<숫자>/<토큰> 꼴이 아니다(주소는 내지 않는다)")
                    state = "꼴 틀림"
                if hook.notices(hook_file):
                    found.append("웹훅 파일 권한이 다른 사람에게 열려 있다 — chmod 600 으로 닫는다")
    return {"file": path, "section": settings.WHERE, "ok": not found, "problems": found, settings.FIELD: state}


def main(args):
    if args == ["example"]:
        _dump(settings.example())
        return 0
    if args == ["skeleton"]:
        _dump(settings.skeleton())
        return 0
    if args == ["check"]:
        report = check()
        _dump(report)
        return 0 if report["ok"] else 1
    raise Stop("쓰는 법: config {example,skeleton,check}")
