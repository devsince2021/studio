"""ask-gate — 질문 창(AskUserQuestion)을 가르는 PreToolUse 훅(이 플러그인의 src/hooks/hooks.json 이 matcher AskUserQuestion 으로 건다).

물을 곳은 부모다(send --upward 와 같은 답). 지금 Claude 홈(CLAUDE_CONFIG_DIR, 없으면 ~/.claude — 훅은 Claude 의 환경을 물려받는다)에
부모 기록이 있으면 막고(종료 2, stderr 의 까닭이 Claude 에게 돌아간다) 부모에게 묻는 길을 알린다. 부모 기록이 없으면(나무의 꼭대기 —
플러그인이 켜져 있지만 부모가 없는 손 세션) 지나간다(종료 0) — 사용자에게 물을 수 있는 것은 부모 없는 세션뿐이다. 기록을 못 읽으면
(깨짐 등) 막는다. 홈의 기록 자리는 agent-home 에게, 부모 기록은 hierarchy 에게 묻는다(libs/parent.py of_home). 다른 도구에는 걸리지
않는다. 긱은 리드 홈으로 뜨니 리드에 부모가 있으면 같이 막힌다(긱의 묻는 길은 coding-tools 긱 울타리가 따로 알린다).
"""
import json
import os
import sys

from agent.libs import parent

REASON = ("질문 창은 쓰지 않는다 — 부모 %s에게 `agent send %s '<글>' --upward%s` 로 묻는다(영역 안 판단은 스스로 정해 결정 기록에 "
          "남긴다). 답은 세션 사이 글로 온다.")
BROKEN = "질문 창을 막는다 — 부모 기록을 읽지 못했다(%s). 기록을 고치거나 agent parent 로 본다."


def main(args):
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    if payload.get("tool_name") != "AskUserQuestion":
        return 0
    home = os.environ.get(parent.HOME_ENV) or os.path.join(os.path.expanduser("~"), ".claude")
    cwd = payload.get("cwd")
    cwd = cwd if isinstance(cwd, str) and cwd.startswith("/") and os.path.isdir(cwd) else os.getcwd()
    try:
        row = parent.of_home(home, cwd)
    except Exception as error:  # noqa: BLE001 — 못 읽으면 막는 쪽으로
        sys.stderr.write("agents: %s\n" % (BROKEN % " ".join(str(error).split())[:300]))
        return 2
    if row is None:
        return 0
    me = os.environ.get(parent.ENV)
    sys.stderr.write("agents: %s\n" % (REASON % (row["name"], row["name"], "" if me else " --from <제 에이전트 이름>")))
    return 2
