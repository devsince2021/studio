"""permission-request — 확인 창 훅(모든 세션의 PermissionRequest, matcher Bash — 이 플러그인의 src/hooks/hooks.json, 스위치 없음).

bypassPermissions 세션에서도 Claude Code 는 셸이 읽는 대로 읽었는지 자신 없는 명령에 확인 창을 띄운다("Claude Code can't be sure it
read this command the way the shell will…"). 하위 에이전트는 거기서 사용자 답을 기다리며 멈춘다. 창 대신 deny 와 다시 쓰라는 글을 준다.

결정을 내는 때는 다음을 모두 채울 때뿐이고, 그 밖에는 아무것도 내지 않는다(창이 그대로 뜬다). allow 는 내지 않는다.
  - permission_mode 가 bypassPermissions, 도구가 Bash
  - permission_suggestions 가 빈 목록 — 그 창의 꼴이다. 사용자가 적은 ask 규칙의 창은 이 칸이 없다(2.1.358 에서 봄, 문서에는 없는 차이)
  - 지우거나 비우는 것이 보이지 않고 가려지지도 않음(libs/erase.py)
PermissionRequest 는 종료 2를 결정으로 읽지 않는다 — 결정은 종료 0 과 표준 출력 JSON 으로만. 자기 오류는 stderr 한 줄과 종료 0.
"""
import json
import os
import sys

TAG = "[agents command-rules]"
MESSAGE = ("%s 셸이 다르게 읽을 수 있는 명령이라 확인 창 대신 막았다. 지우는 것이 없으면 bash·zsh 가 똑같이 읽는 단순한 문법으로 짧게 나눠 "
           "다시 보내라. 지우거나 비우는 것이 있으면 다시 보내지 말고 사용자에게 물어라." % TAG)


def main(args):
    try:
        data = json.loads(sys.stdin.read() or "{}")
        if not isinstance(data, dict) or data.get("permission_mode") != "bypassPermissions" or data.get("tool_name") != "Bash":
            return 0
        if data.get("permission_suggestions") != []:
            return 0
        tool_input = data.get("tool_input")
        command = tool_input.get("command") if isinstance(tool_input, dict) else None
        if not isinstance(command, str) or not command.strip():
            return 0
        from command_rules.libs import erase
        if erase.may_erase(command, data.get("cwd") if isinstance(data.get("cwd"), str) else os.getcwd()):
            return 0
    except Exception as error:  # noqa: BLE001 — 자기 오류로는 막지 않는다(창이 뜬다)
        sys.stderr.write("%s 판정하지 못해 창을 그대로 둔다: %s: %s\n" % (TAG, type(error).__name__, error))
        return 0
    sys.stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": "PermissionRequest",
                                                        "decision": {"behavior": "deny", "message": MESSAGE}}},
                                ensure_ascii=False) + "\n")
    return 0
