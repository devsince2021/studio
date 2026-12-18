"""pre-tool — 명령 규칙 훅(모든 세션의 PreToolUse Bash·mcp 도구·하위 에이전트·Read·Grep — 이 플러그인의 src/hooks/hooks.json 이
matcher Bash, mcp__.*, Agent|Task, Read|Grep 으로 건다, 스위치 없음).

도구 이름이 Read·Grep 이면 내장 판정 secret-read(cmdrules.secret_tool)만 본다 — 비밀 파일(스튜디오 세팅 파일·토큰 풀·.env)의 값을
그대로 내는 부름이면 PreToolUse deny JSON(종료 0)과 secret-view 줄. 설정은 읽지 않는다. 자기 오류로는 막지 않는다.

도구 이름이 Agent·Task 면 내장 판정 subagent-model(cmdrules.subagent_model)만 본다 — model 이 없거나 빈 글이면, fable 을 담으면
세팅 agents.command-rules.allow_fable 이 true 가 아닐 때 PreToolUse deny JSON(종료 0)으로 막는다. 세팅은 fable 일 때만 읽는다
(cmdrules.fable_allowed — 못 읽으면 꺼짐). 자기 오류로는 막지 않는다.

도구 이름(tool_name)이 Bash 가 아니면 도구 막기(tool-deny 규칙, cmdrules.judge_tool)만 본다 — 막으면 종료 0과 PreToolUse JSON
(hookSpecificOutput.permissionDecision "deny" + permissionDecisionReason — Claude 에게 까닭이 보인다). 규칙 없음·설정 깨짐·자기 오류는
Bash 와 같이 지나간다(설정 문제는 stderr 한 줄과 세션마다 한 번의 추가 맥락).

Bash 의 내장 판정 셋(rm-bare-var — rm 대상의 맨 변수, cmdrules.bare_rm. cd-file-op — cd 뒤 파일 바꾸기, cmdrules.cd_file_op.
secret-read — 비밀 파일·Vault 비밀을 값 그대로 읽기, cmdrules.secret_read)은 설정 없이 늘 건다. 표준 입력으로 훅 JSON 을 받는다. 막으면 종료 2와 이유 한 줄(stderr — Claude 에게 돌아간다). 규칙이 하나도 없으면 파일 몇 개를 보기만
하고 바로 지나간다. 설정이 깨졌으면 막지 않고 한 줄 알린다(그 규칙·파일만 빼고 나머지는 건다) — stderr 한 줄(매번)과 세션마다 한 번의
추가 맥락(_notice_once). 자기 오류는 열림 실패(종료 0과 stderr 한 줄). 인자는 받지
않는다 — 모르는 인자는 stderr 한 줄과 함께 버리고 판정한다(판을 되돌려 훅 줄이 코드보다 새 옵션을 실어도 모든 Bash 를 막지 않게).
"""
import json
import os
import sys

TAG = "[agents command-rules]"
NOTICE_DIR = "studio-agents-command-rules-notices"


def main(args):
    if args:
        sys.stderr.write("%s pre-tool 은 인자를 받지 않는다 — 모르는 인자 %s 는 버리고 판정한다(플러그인 판과 훅 줄을 맞춘다)\n"
                         % (TAG, " ".join(args)))
    try:
        data = json.loads(sys.stdin.read() or "{}")
        tool = data.get("tool_name") if isinstance(data, dict) else None
        if tool in ("Agent", "Task"):
            return _subagent(data)
        if tool in ("Read", "Grep"):
            return _secret_tool(data, tool)
        if isinstance(tool, str) and tool and tool != "Bash":
            return _tool(data, tool)
        tool_input = data.get("tool_input") if isinstance(data, dict) else None
        command = tool_input.get("command") if isinstance(tool_input, dict) else None
        if not isinstance(command, str) or not command.strip():
            return 0
        cwd = data.get("cwd") if isinstance(data.get("cwd"), str) else os.getcwd()
        from command_rules.libs import cmdrules
        rules, problems = cmdrules.active(cwd)
        if problems:
            sys.stderr.write("%s 명령 규칙 설정에 문제가 있어 그 부분은 걸지 않는다(config check): %s\n" % (TAG, "; ".join(problems)))
        # 내장 판정(설정 없이 늘 — rm 대상의 맨 변수, cd 뒤 파일 바꾸기, 비밀 읽기)이 먼저, 그다음 설정의 규칙
        reason = (cmdrules.bare_rm(command, cwd) or cmdrules.cd_file_op(command, cwd) or cmdrules.secret_read(command, cwd)
                  or (cmdrules.judge(command, cwd, rules) if rules else None))
    except Exception as error:  # noqa: BLE001 — 자기 오류로는 막지 않는다
        sys.stderr.write("%s 판정하지 못해 지나간다: %s: %s\n" % (TAG, type(error).__name__, error))
        return 0
    if reason:
        sys.stderr.write("%s %s\n" % (TAG, reason))
        return 2
    if problems:
        _notice_once(data.get("session_id"), problems)
    return 0


def _subagent(data):
    """하위 에이전트 부름(Agent·Task) — model 이 없거나 fable 이면(허락 없을 때) PreToolUse deny JSON(종료 0). 자기 오류로는 막지 않는다."""
    try:
        from command_rules.libs import cmdrules
        tool_input = data.get("tool_input")
        reason = cmdrules.subagent_model(tool_input)
        if reason and isinstance(tool_input, dict) and tool_input.get("model"):  # fable — 허락 칸을 본다(빈 model 은 칸과 무관)
            cwd = data.get("cwd") if isinstance(data.get("cwd"), str) else os.getcwd()
            allowed, _ = cmdrules.fable_allowed(cwd)
            reason = cmdrules.subagent_model(tool_input, allow_fable=allowed)
    except Exception as error:  # noqa: BLE001 — 자기 오류로는 막지 않는다
        sys.stderr.write("%s 판정하지 못해 지나간다: %s: %s\n" % (TAG, type(error).__name__, error))
        return 0
    if reason:
        sys.stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                            "permissionDecisionReason": "%s %s" % (TAG, reason)}},
                                    ensure_ascii=False) + "\n")
    return 0


def _secret_tool(data, tool):
    """Read·Grep — 비밀 파일의 값을 그대로 내면 PreToolUse deny JSON(종료 0). 설정은 읽지 않는다. 자기 오류로는 막지 않는다."""
    try:
        from command_rules.libs import cmdrules
        reason = cmdrules.secret_tool(tool, data.get("tool_input"))
    except Exception as error:  # noqa: BLE001 — 자기 오류로는 막지 않는다
        sys.stderr.write("%s 판정하지 못해 지나간다: %s: %s\n" % (TAG, type(error).__name__, error))
        return 0
    if reason:
        sys.stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                            "permissionDecisionReason": "%s %s" % (TAG, reason)}},
                                    ensure_ascii=False) + "\n")
    return 0


def _tool(data, tool):
    """Bash 가 아닌 도구 부름 — tool-deny 규칙에 맞으면 PreToolUse deny JSON(종료 0). 자기 오류로는 막지 않는다."""
    try:
        cwd = data.get("cwd") if isinstance(data.get("cwd"), str) else os.getcwd()
        from command_rules.libs import cmdrules
        rules, problems = cmdrules.active(cwd)
        if problems:
            sys.stderr.write("%s 명령 규칙 설정에 문제가 있어 그 부분은 걸지 않는다(config check): %s\n" % (TAG, "; ".join(problems)))
        reason = cmdrules.judge_tool(tool, rules) if rules else None
    except Exception as error:  # noqa: BLE001 — 자기 오류로는 막지 않는다
        sys.stderr.write("%s 판정하지 못해 지나간다: %s: %s\n" % (TAG, type(error).__name__, error))
        return 0
    if reason:
        sys.stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                            "permissionDecisionReason": "%s %s" % (TAG, reason)}},
                                    ensure_ascii=False) + "\n")
        return 0
    if problems:
        _notice_once(data.get("session_id"), problems)
    return 0


def _notice_once(session, problems):
    """설정 문제(예: paths.lock_script 이 없어 wrap 규칙이 꺼짐)를 에이전트에게 세션마다 한 번 — PreToolUse JSON 의 추가 맥락
    (hookSpecificOutput.additionalContext: 종료 0 이면 Claude 가 다음 요청에서 읽는다. stderr 는 종료 0 이면 Claude 에게 닿지 않는다).
    같은 세션에서 같은 문제 묶음은 다시 내지 않는다(모든 Bash 앞이라 매번 내면 맥락을 채운다) — 표지는 임시 폴더의
    <세션 id>.json(문제 글들의 지문). 표지를 쓰지 못하면 그냥 낸다(알림이 막는 것보다 낫다). 막는 판정과는 무관하다.
    임시 폴더는 이름이 정해져 있어 남이 먼저 만들 수 있다 — 0700 으로 만들고, 내 것(심볼릭 링크 아님·소유자가 나·그룹·남 권한 없음)이
    아니면 표지를 읽지도 쓰지도 않고 그냥 낸다."""
    import hashlib
    import tempfile
    digest = hashlib.sha256("\n".join(sorted(problems)).encode("utf-8")).hexdigest()[:16]
    name = "".join(c for c in str(session or "none") if c.isalnum() or c in "-_")[:80] or "none"
    folder = os.path.join(tempfile.gettempdir(), NOTICE_DIR)
    path = os.path.join(folder, name + ".json")
    mine = _own_dir(folder)
    shown = []
    if mine:
        try:
            with open(path, encoding="utf-8") as f:
                shown = json.load(f)
        except (OSError, ValueError):
            shown = []
    if not isinstance(shown, list):
        shown = []
    if digest in shown:
        return
    if mine:
        try:
            tmp = "%s.%d.tmp" % (path, os.getpid())
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(shown + [digest], f)
            os.replace(tmp, path)
        except OSError:
            pass
    text = ("%s 명령 규칙 설정에 문제가 있어 그 부분은 걸지 않고 있다(이 세션에 한 번만 알림 — 고치려면 `config check`): %s"
            % (TAG, "; ".join(problems)))
    sys.stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": text}},
                                ensure_ascii=False) + "\n")


def _own_dir(folder):
    """표지 폴더를 0700 으로 만들고(있으면 그대로) 내 것인지 — 심볼릭 링크가 아닌 폴더, 소유자가 지금 사용자, 그룹·남 권한 없음."""
    import stat
    try:
        os.mkdir(folder, 0o700)
    except FileExistsError:
        pass
    except OSError:
        return False
    try:
        info = os.lstat(folder)
    except OSError:
        return False
    return (stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid()
            and stat.S_IMODE(info.st_mode) & 0o077 == 0)
