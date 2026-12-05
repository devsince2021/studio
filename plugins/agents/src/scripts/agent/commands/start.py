"""start <이름> [--branch <브랜치>] [--base <바탕>] [--machine <기기>] [--token <토큰 이름>] [--terminal <프리셋>]
[--prompt <첫 지시>] [--new] [--model <모델>] [--env <이름=값>]… [--parent <부모>] [--anchor <워크트리 경로>] — 작업 경로·홈이 없으면 열고, 가장 최근 세션을
잇거나(없거나 --new 면 새 대화) 띄운다. 새로 만들 때(홈이 없을 때) 부른 쪽(또는 --parent)을 부모로 적는다 — 모르면 만들기 전에 멈춘다."""
import argparse
import json
import sys

from agent.libs import flow


def main(args):
    parser = argparse.ArgumentParser(prog="main.py start")
    parser.add_argument("name")
    parser.add_argument("--branch", help="작업 경로가 없을 때 열 브랜치(있으면 같은지 본다)")
    parser.add_argument("--base", help="작업 경로를 열 때의 바탕(안 주면 project 의 base)")
    parser.add_argument("--machine", help="기기(안 주면 지금 기기)")
    parser.add_argument("--token", help="이 토큰 이름으로(안 주면 agent-auth 가 고른다)")
    parser.add_argument("--terminal", help="터미널 프리셋(안 주면 기록된 것, 그것도 없으면 worker-thread 기본값)")
    parser.add_argument("--prompt", help="이번에 띄울 때 넣을 첫 지시")
    parser.add_argument("--new", action="store_true", help="앞 세션을 잇지 않고 새 대화로")
    parser.add_argument("--model", help="이번에 띄울 모델(안 주면 agent-home 설정의 model, fable 은 거절)")
    parser.add_argument("--env", action="append", default=[], metavar="이름=값",
                        help="리드 세션에 늘 더할 환경(되풀이) — STUDIO_·CODING_TOOLS_·AGENTS_·PLACE_ 로 시작하는 이름만, 토큰류는 거절. "
                             "에이전트 기록에 남아 다시 띄울 때도 들어간다")
    parser.add_argument("--parent", help="새로 만들 때 적을 부모(플러그인 에이전트 이름 또는 세팅 agents.agent.sessions 의 이름) — "
                                         "안 주면 부른 쪽")
    parser.add_argument("--anchor", help="탭을 걸 Orca 워크트리(이번 띄움의 닻 — 에이전트 기록에 남아 이후 이어 띄우기에서 옛 탭의 워크트리보다 먼저). "
                             "'' 면 기록을 지운다")
    opts = parser.parse_args(args)
    got = flow.start(opts.name, opts.branch, opts.base, opts.machine, opts.token, opts.terminal, opts.prompt,
                     opts.new, opts.model, opts.env, parent_name=opts.parent, anchor=opts.anchor)
    sys.stdout.write(json.dumps(got, ensure_ascii=False, indent=2) + "\n")
    return 0
