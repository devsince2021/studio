"""adopt <이름> --folder <작업 경로> --home <홈> [--cwd <작업 경로 안 하위 폴더>] [--session <세션 id>] [--env <이름=값>]… [--restart [--model <모델>]]
[--parent <부모> | --root]
— 플러그인으로 띄우지 않은 세션의 자리(다른 저장소의 본 체크아웃이어도)를 그대로 이 기기의 에이전트로 등록한다(세팅 파일
agents.agent.adopted). 그 뒤 state·info·start·stop·restart·rotate·send·remove 와 살핌 프로세스가 다른 에이전트처럼 붙는다.
떠 있는 세션은 건드리지 않는다(--restart 면 쉬는 중일 때만 같은 대화로 플러그인이 다시 띄운다). 부른 쪽(또는 --parent)을 그 홈에
부모로 적는다 — 모르면 들이기 전에 멈춘다. --root 면 부모 없이 루트로(부모 기록을 만들지 않는다). 세팅 파일이 없으면 빈 뼈대를
만든다(칸 자리만, 값 없음 — 채울 것을 알리며 멈추고, 채운 뒤 다시 부르면 들인다)."""
import argparse
import json
import sys

from agent.libs import adopt


def main(args):
    parser = argparse.ArgumentParser(prog="main.py adopt")
    parser.add_argument("name")
    parser.add_argument("--folder", required=True, help="그 세션의 작업 경로(git 저장소의 꼭대기, 절대 경로)")
    parser.add_argument("--home", required=True, help="그 세션의 Claude 홈(CLAUDE_CONFIG_DIR, 절대 경로)")
    parser.add_argument("--cwd", help="Claude 를 띄우는 자리(작업 경로 안 하위 폴더, 절대 경로) — 떠 있는 세션이 없을 때. "
                                      "떠 있으면 그 세션의 cwd 를 쓴다")
    parser.add_argument("--session", help="이을 세션 id(안 주면 떠 있는 것, 없으면 이 작업 경로의 대화 기록이 하나일 때 그것)")
    parser.add_argument("--env", action="append", default=[], metavar="이름=값",
                        help="다시 띄울 때마다 더할 환경(start --env 와 같은 규칙)")
    parser.add_argument("--restart", action="store_true",
                        help="들인 뒤 곧바로 같은 대화로 플러그인이 다시 띄운다(쉬는 중·내려가 있을 때만)")
    parser.add_argument("--model", help="--restart 로 띄울 모델(안 주면 agent-home 설정의 model, fable 은 거절)")
    parser.add_argument("--parent", help="적을 부모(플러그인 에이전트 이름 또는 세팅 agents.agent.sessions 의 이름) — 안 주면 부른 쪽")
    parser.add_argument("--root", action="store_true",
                        help="부모 없이 루트(나무의 꼭대기)로 들인다 — 질문 창은 사용자에게, 확인 창 알림은 보낼 곳 없음. --parent 와 함께 못 준다")
    opts = parser.parse_args(args)
    got = adopt.adopt(opts.name, opts.folder, opts.home, opts.session, opts.model, opts.env, opts.restart, opts.cwd,
                      opts.parent, opts.root)
    sys.stdout.write(json.dumps(got, ensure_ascii=False, indent=2) + "\n")
    return 0
