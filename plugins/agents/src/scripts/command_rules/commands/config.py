"""config example | config skeleton | config check — 세팅 파일의 이 패키지 칸(agents.command-rules — 명령 규칙의 기기 몫 rules·paths,
하위 에이전트 fable 허락 allow_fable) 안내.

- example: 이 칸의 예시 JSON(값은 자리 표시). 세팅 파일의 꼭대기부터 이 칸까지의 꼴로 낸다.
- skeleton: 이 칸의 빈 뼈대({} — rules·paths 는 골라서). 세팅 파일을 읽지 않는다.
- check: 지금 자리(cwd)에서 프로젝트 규칙 파일(<저장소 꼭대기>/.agents/guard/rules.json)과 세팅의 기기 몫을 합친 결과를 JSON 으로 —
  이 세션에 걸린 규칙(이름·종류·어디서, 세션 범위가 있으면 agents·homes, deny 의 scripts 가 false 면 그 칸), 범위(agents·homes)가 이 세션과 맞지 않아 걸리지 않은
  규칙(elsewhere — 같은 꼴)과 문제(꼴이 틀려 뺀 규칙·무시한 칸·값이 없는 @이름·옛 칸 coding-tools.guard·tools.guard 에 남은
  rules·paths — 읽지 않는다, 옮기라고 짚기만, true·false 가 아닌 allow_fable), 기기 몫을 읽은 칸(source — agents.command-rules·null),
  하위 에이전트에 fable 을 허락하는가(allow_fable — 내장 판정 subagent-model 이 보는 칸, 꺼짐이 기본). 문제가 없으면 종료 0, 있으면 1. 세팅 파일이나 칸이 없어도 멈추지 않는다
  (기기 몫 없음 — 프로젝트 규칙만 본다).
"""
import json
import os
import sys

from command_rules.libs import settings
from libs.errors import Stop

EXAMPLE = {"allow_fable": False,
           "paths": {"lock_script": "~/<홈 기준 경로>/run-lock.sh"},
           "rules": [{"name": "<기기에서 더 막을 규칙>", "deny": {"names": ["<명령 이름>"], "args": "<인자 정규식>"},
                      "remote": False, "message": "<막을 때 보일 글>"},
                     {"name": "<감싸서만 돌릴 명령>", "wrap": {"names": ["<명령 이름>"], "except": ["--version"],
                                                          "with": "@lock_script"},
                      "message": "<막을 때 보일 글>"},
                     {"name": "<그 세션에서만 막을 하위 명령>", "deny": {"names": ["git"], "sub": ["push"]},
                      "scripts": False, "agents": ["<에이전트 이름>"], "homes": ["<세션 홈 — 절대 경로·~/…·$VAR·@이름>"],
                      "message": "<막을 때 보일 글>"},
                     {"name": "glob-dotdot", "glob-dotdot": {}, "message": "<막을 때 보일 글>"},
                     {"name": "settings-deny", "settings-deny": {"kinds": ["Read", "Edit", "Write"]},
                      "message": "<막을 때 보일 글>"},
                     {"name": "<막을 mcp 도구>", "tool-deny": {"names": ["mcp__<서버 이름>__*"]},
                      "message": "<막을 때 보일 글 — 까닭과 대신 쓸 길>"}]}


def _dump(value):
    sys.stdout.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def check():
    from command_rules.libs import cmdrules
    cwd = os.getcwd()
    rules, problems = cmdrules.active(cwd, every=True)
    _, project_file, _ = cmdrules.load_project(cwd)
    _, _, path, _, where = cmdrules.load_machine(cwd)
    if path is not None:
        try:
            problems = problems + settings.leftovers(path)
        except Stop:
            pass  # 파일이 깨졌으면 load_machine 의 문제로 이미 짚었다
    allow_fable, found = cmdrules.fable_allowed(cwd)
    problems = problems + found
    return {"file": path, "section": settings.WHERE, "source": where, "project_file": project_file, "ok": not problems,
            "allow_fable": allow_fable,
            "active": [_shown(r) for r in rules if cmdrules.applies(r)],
            "elsewhere": [_shown(r) for r in rules if not cmdrules.applies(r)], "problems": problems}


def _shown(rule):
    out = {"name": rule["name"], "kind": rule["kind"], "source": rule["source"]}
    if rule.get("agents") is not None:
        out["agents"] = sorted(rule["agents"])
    if rule.get("homes") is not None:
        out["homes"] = list(rule["homes"])
    if rule.get("scripts") is False:
        out["scripts"] = False
    return out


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
