"""config example | config skeleton | config check — 세팅 파일의 이 패키지 칸(agents.agent) 안내.

- example: 이 칸의 예시 JSON(값은 자리 표시). 세팅 파일의 꼭대기부터 이 칸까지의 꼴로 낸다.
- skeleton: 이 칸의 빈 뼈대({} — 칸 모두 골라서). 세팅 파일을 읽지 않는다(adopt 가 세팅 파일이 없을 때 쓰는 것과 같다).
- check: 찾은 세팅 파일에서 이 칸만 검사해 JSON 으로 — sessions 의 이름마다·carry 의 자리마다·areas 의 에이전트마다 있음·꼴 틀림만(세션 가리킴의 자리
  글자는 내지 않는다), 교대 직전 인계 칸 둘(handoff_prompt 글·handoff_wait_seconds 양의 숫자)과
  살아 있는 일을 기다리는 상한 work_wait_seconds(양의 숫자)의 꼴, 기다림 꼴 명령 due({command 명령 줄, only 이름 목록})의 꼴, 기기 고르기 pick({enabled, machines, lock_dir, units_file})의 꼴. 옛 칸 upward 가 남아 있으면 옮길 곳을 알린다(문제 하나).
  문제가 없으면 종료 0, 있으면 1. 세팅 파일을 못 찾거나 칸이 없으면 멈춘다(2).
"""
import json
import sys

from agent.libs import adopt, area, carry, due, handoff, pick, settings, upward, work
from libs.errors import Stop

EXAMPLE = {upward.KEY: {"<손 세션 이름(플러그인 밖 윗선)>": {
               "home": "<그 세션의 Claude 홈(절대 경로)>", "session": "<등록 이름(claude --name)>",
               "folder": "<골라서: 그 세션의 작업 경로>", "machine": "<골라서: 그 홈이 있는 기기>"}},
           "carry": ["<작업 경로 기준 상대 경로 — 함께 옮길 자리>"],
           area.KEY: {"<에이전트 이름>": {"paths": ["<작업 경로 기준 상대 경로 — 맡는 자리>"],
                                         "tools": ["Read", "Edit"], "root_guides": True},
                      "<도구별로 거는 에이전트 이름>": {
                          "paths": {"Read": ["<읽는 자리>"], "Edit": ["<읽는 자리>/<고치는 자리>"]},
                          "deny": {"Read": ["**/.env", "~/<홈 기준 자리>/**"], "Edit": ["<작업 경로 기준 — 홈>/settings.json"]}}}}
EXAMPLE.update(handoff.EXAMPLE)
EXAMPLE.update(work.EXAMPLE)
EXAMPLE.update(due.EXAMPLE)
EXAMPLE.update(pick.EXAMPLE)


def main(args):
    if args == ["example"]:
        value = EXAMPLE
        for key in reversed(settings.KEYS):
            value = {key: value}
        sys.stdout.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
        return 0
    if args == ["skeleton"]:
        sys.stdout.write(json.dumps(settings.skeleton(), ensure_ascii=False, indent=2) + "\n")
        return 0
    if args == ["check"]:
        path, section = settings.load()
        found = []
        if not isinstance(section, dict):
            found.append("%s 는 JSON 객체여야 한다" % settings.WHERE)
            section = {}
        if upward.OLD in section:
            found.append(upward.moved(section[upward.OLD]))
        found += ["모르는 칸: %s" % key for key in section
                  if key not in (upward.KEY, "carry", area.KEY, adopt.KEY, upward.OLD, handoff.PROMPT, handoff.WAIT, work.WAIT, due.KEY, pick.KEY)]
        shown, wrong = upward.problems(section.get(upward.KEY, {}))
        found += wrong
        carried, wrong = carry.problems(section.get("carry", []))
        found += wrong
        fenced, wrong = area.problems(section.get(area.KEY, {}))
        found += wrong
        adopted, wrong = adopt.problems(section.get(adopt.KEY, {}))
        found += wrong
        found += handoff.problems(section)
        found += work.problems(section)
        found += due.problems(section)
        found += pick.problems(section)
        report = {"file": path, "section": settings.WHERE, "ok": not found, "problems": found, upward.KEY: shown,
                  "carry": carried, area.KEY: fenced, "adopted": adopted}
        sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        return 0 if not found else 1
    raise Stop("쓰는 법: config {example,skeleton,check}")
