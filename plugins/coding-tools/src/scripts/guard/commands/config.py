"""config example | config check — 세팅 파일의 이 패키지 칸(coding-tools.guard — 리드 훅 둘의 스위치, 기기 자리의 믿는 스크립트,
리드가 지워도 되는 임시 원격 가지) 안내.
명령 규칙의 기기 몫은 agents 플러그인 command_rules 의 칸 agents.command-rules 로 옮겼다 — 이 칸에 rules·paths 가 남았으면 문제로 짚는다.
옛 칸 tools.guard(읽지 않는다)에 무엇이든 남았으면 갈 곳(coding-tools.guard 나 agents.command-rules)과 함께 문제로 짚는다.

- example: 이 칸의 예시 JSON. 세팅 파일의 꼭대기부터 이 칸까지의 꼴로 낸다.
- check: 지금 자리(cwd)에서 찾은 세팅 파일의 이 칸만 검사해 JSON 으로 — 훅마다 켜짐 여부, 믿는 스크립트(절대 경로나 ~/… 인지 — ~/… 는 이 기기의 홈으로 풀어 본다·파일이
  있는지·작업 경로나 임시 폴더 안이 아닌지), 지워도 되는 원격 가지(하나라도 틀리면 빈 목록)와 문제. 문제가 없으면 종료 0,
  있으면 1. 세팅 파일이나 칸이 없으면 '꺼짐(기본)'이라고 알리고 종료 0. 다른 칸은 읽지도 내지도 않는다(옛 칸은 있음만 본다).
"""
import json
import os
import sys

from guard.libs import settings
from libs.errors import Stop

EXAMPLE = {"lead_stop": True, "lead_pre_tool": True, "trusted_scripts": ["~/<홈 기준 경로>/run-lock.sh"],
           "deletable_remote_branches": ["check/*", "!check/keep"]}
OFF = "꺼짐(기본) — 리드 훅을 쓰려면 이 칸의 값을 true 로(config example)"


def main(args):
    if args == ["example"]:
        value = EXAMPLE
        for key in reversed(settings.KEYS):
            value = {key: value}
        sys.stdout.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
        return 0
    if args == ["check"]:
        from guard.libs import pretool
        cwd = os.getcwd()
        path, value, why = settings.section(cwd)

        def entry_problem(entry):
            why_not = pretool.machine_problem(entry, cwd)
            if why_not is None and not os.path.isfile(pretool.machine_path(entry)):
                why_not = "파일이 없다"
            return why_not

        found = settings.problems(value, entry_problem) if value is not None else []
        if path is not None:
            found += settings.leftovers(path)  # 옛 칸 tools.guard 에 남은 것(읽지 않는다)
        report = {"file": path, "section": settings.WHERE, "ok": True, "problems": found}
        entries = (value or {}).get(settings.TRUSTED, [])
        report[settings.TRUSTED] = [e for e in entries if not entry_problem(e)] if isinstance(entries, list) else []
        branches = (value or {}).get(settings.DELETABLE, [])
        report[settings.DELETABLE] = [] if settings.branch_problems(branches) else branches
        for name in settings.HOOKS:
            report[name] = (value or {}).get(name) is True
        if not any(report[name] for name in settings.HOOKS):
            report["note"] = "%s%s" % ((why + " — ") if why else "", OFF)
        report["ok"] = not found
        sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        return 0 if not found else 1
    raise Stop("쓰는 법: config {example,check}")
