"""config example | config skeleton | config check — 세팅 파일의 이 패키지 칸(agents.command-rules — 명령 규칙의 기기 몫 rules·paths) 안내.

- example: 이 칸의 예시 JSON(값은 자리 표시). 세팅 파일의 꼭대기부터 이 칸까지의 꼴로 낸다.
- skeleton: 이 칸의 빈 뼈대({} — rules·paths 는 골라서). 세팅 파일을 읽지 않는다.
- check: 지금 자리(cwd)에서 프로젝트 규칙 파일(<저장소 꼭대기>/.agents/guard/rules.json)과 세팅의 기기 몫을 합친 결과를 JSON 으로 —
  걸린 규칙(이름·종류·어디서)과 문제(꼴이 틀려 뺀 규칙·무시한 칸·값이 없는 @이름·옛 칸 coding-tools.guard·tools.guard 에 남은
  rules·paths — 읽지 않는다, 옮기라고 짚기만), 기기 몫을 읽은 칸(source — agents.command-rules·null). 문제가 없으면 종료 0, 있으면 1. 세팅 파일이나 칸이 없어도 멈추지 않는다
  (기기 몫 없음 — 프로젝트 규칙만 본다).
"""
import json
import os
import sys

from command_rules.libs import settings
from libs.errors import Stop

EXAMPLE = {"paths": {"lock_script": "~/<홈 기준 경로>/run-lock.sh"},
           "rules": [{"name": "<기기에서 더 막을 규칙>", "deny": {"names": ["<명령 이름>"], "args": "<인자 정규식>"},
                      "remote": False, "message": "<막을 때 보일 글>"}]}


def _dump(value):
    sys.stdout.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def check():
    from command_rules.libs import cmdrules
    cwd = os.getcwd()
    rules, problems = cmdrules.active(cwd)
    _, project_file, _ = cmdrules.load_project(cwd)
    _, _, path, _, where = cmdrules.load_machine(cwd)
    if path is not None:
        try:
            problems = problems + settings.leftovers(path)
        except Stop:
            pass  # 파일이 깨졌으면 load_machine 의 문제로 이미 짚었다
    return {"file": path, "section": settings.WHERE, "source": where, "project_file": project_file, "ok": not problems,
            "active": [{"name": r["name"], "kind": r["kind"], "source": r["source"]} for r in rules],
            "problems": problems}


def main(args):
    if args == ["example"]:
        _dump(settings.wrap(EXAMPLE))
        return 0
    if args == ["skeleton"]:
        _dump(settings.wrap(dict(settings.SKELETON)))
        return 0
    if args == ["check"]:
        report = check()
        _dump(report)
        return 0 if report["ok"] else 1
    raise Stop("쓰는 법: config {example,skeleton,check}")
