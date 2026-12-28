"""guard 의 명령.

훅 셋(표준 입력으로 훅 JSON 을 받는다 — 막으면 종료 2와 이유 한 줄, 자기 오류면 종료 0과 stderr 한 줄 — 열림 실패. 모르는 옵션은
stderr 한 줄과 함께 버리고 판정하고, 그래도 인자를 읽지 못하면 종료 0 — 판을 되돌려 훅 줄이 코드보다 새 옵션을 실어도 막지 않게):
    긱 훅 둘의 --gig-worktree <긱 작업 경로>: 띄울 때의 표지 — 흐름이 긱 훅 줄에 박는다. 있으면 긱을 이것으로 정하고(cwd 와 무관)
        확인하지 못하면 pre-tool 은 막고 stop 은 받는다. 없으면 세션이 시작한 자리(CLAUDE_PROJECT_DIR)·cwd 로(flowrules.session_gig).
    pre-tool --role work|review --rules <coding-job.json> [--gig-worktree <경로>] [--trusted <상대 경로>[#sha256=<hex>]]…   (믿는 스크립트 — 작업 긱만,
        지문 낱말 '<상대 경로>#sha256=<hex>' 은 흐름이 맨 경로 낱말과 함께 싣는다 — pretool.split_trusted)
        작업 긱이면 세팅 coding-tools.guard.trusted_scripts(기기 자리의 믿는 스크립트, 절대 경로나 ~/…)도 실행 때 읽는다 — 읽지 못하면 아무것도 믿지 않는다.
    stop --role work|review --rules <coding-job.json> [--gig-worktree <경로>]
    lead-stop --rules <coding-job.json>
    lead-pre-tool --rules <coding-job.json> [--trusted <상대 경로>]…   (리드 PreToolUse — 흐름이 열린 저장소를 향한 강제 삭제.
        믿는 스크립트는 긱과 한 벌: 세팅 coding-tools.guard.trusted_scripts 와 --trusted(리드 작업 경로의 그 파일) — 안은 안 보고 인자는 본다)
    (모든 세션의 명령 규칙 훅은 agents 플러그인 command_rules 에 있다)
리드 훅 둘(lead-stop·lead-pre-tool)은 기본 꺼짐 — 세팅 파일 coding-tools.guard 의 lead_stop·lead_pre_tool 이 true 일 때만 판정한다
(libs/settings.py). 꺼져 있거나 세팅을 읽지 못하면 아무것도 하지 않고 종료 0. 긱 훅 둘(pre-tool·stop)은 세팅과 무관하게 늘 판정한다.
읽기 넷(JSON 출력 — 흐름이 돌린 검증 기록의 상태는 명령이 아니라 공용 libs/verifyrec.py, coding-job 이 직접 쓴다):
    turns --rules <coding-job.json> --worktree <리드 작업 경로> [--flow <흐름>]
        (다른 기기의 긱은 리드 쪽 긱 기록의 machine 칸으로 찾고, 차례는 coding-job 이 둔 facts.json 으로 가린다)
    probe --rules <coding-job.json> --worktree <긱 작업 경로> --home <긱 홈> [--verify-root <자리>] [--session <역할>=<세션 id>]…
          [--exclude <상대 경로>]…   (코드 트리에서 더 뺄 경로 — 흐름이 record 에 박은 verify.exclude)
        (긱이 있는 기기에서 긱 쪽 사실만 — 커밋·리베이스·긱 세션 상태·하위 명령이 도는 중인가·검증 기록·대화 기록 크기. 리드 쪽 기록은 보지 않는다)
    can --rules <coding-job.json> --worktree <긱 작업 경로> --step <단계>
    lead-hooks --worktree <자리>                  (리드 훅 둘의 켜짐 여부 — 읽기 오류는 꺼짐과 error 로)
    whoami --rules <coding-job.json> --cwd <자리>  (이 세션이 긱인가 — 시작한 자리·cwd 로, 긱 훅과 같은 판정)
    trusted-scripts --worktree <자리>             (세팅의 기기 자리 믿는 스크립트 — 믿는 것·거절한 것, 읽기 오류는 빈 목록과 error 로)
세팅 안내:
    config example | config check
"""
import argparse
import json
import os
import sys

from guard.commands import config as config_command
from guard.libs import settings
from libs.errors import Stop

# 판정 모듈(flowrules·pretool·stop)은 쓰는 명령 안에서 불러온다 — 꺼진 리드 훅이 세팅만 보고 바로 끝나게(가져오기 시간을 줄인다).

TAG = "[coding-tools guard]"


class HookArgsError(Exception):
    """훅 입구의 인자를 읽지 못함 — 종료 2 대신 지나간다(_parse_hook)."""


class _HookParser(argparse.ArgumentParser):
    def error(self, message):
        raise HookArgsError(message)


def _parse_hook(p, args):
    """훅 입구의 인자 읽기. 판을 되돌려 훅 줄(hooks.json·흐름이 긱에 얹은 줄)이 이 코드보다 새 옵션을 실으면 argparse 는 종료 2 —
    PreToolUse 면 모든 도구가, Stop 이면 턴 끝이 막힌다. 모르는 옵션은 stderr 한 줄과 함께 버리고 판정을 이어 가고(긱 울타리를
    끄지 않는다), 그래도 읽지 못하면(꼭 있을 옵션이 없음·모르는 값) None — 부르는 쪽이 종료 0 으로 지나간다."""
    try:
        opts, extra = p.parse_known_args(args)
    except HookArgsError as error:
        sys.stderr.write("%s %s 의 인자를 읽지 못해 판정 없이 지나간다(플러그인 판과 훅 줄을 맞춘다): %s\n" % (TAG, p.prog, error))
        return None
    if extra:
        sys.stderr.write("%s %s 가 모르는 인자 %s 는 버리고 판정한다(플러그인 판과 훅 줄을 맞춘다)\n" % (TAG, p.prog, " ".join(extra)))
    return opts


def _hook_args(name, role):
    p = _HookParser(prog="main.py " + name)
    if role:
        p.add_argument("--role", required=True, choices=("work", "review"))
        p.add_argument("--gig-worktree", help="띄울 때의 표지 — 이 세션이 맡은 긱 작업 경로(흐름이 긱 훅 줄에 박는다). 있으면 긱을 "
                                               "이것으로 정하고 cwd 로 가리지 않는다. 확인하지 못하면 막는다")
    p.add_argument("--rules", required=True)
    p.add_argument("--records", help="흐름의 기록 뿌리(저장소 꼭대기 기준 — 흐름이 열 때 박아 긱 훅 줄에 넣는다, 기본이면 없다)")
    return p


def _rules(opts):
    """규칙 파일 + 흐름이 박은 기록 뿌리·검증에서 뺄 경로(libs/records.py — --exclude 는 probe 만). 세팅은 읽지 않는다."""
    from guard.libs import flowrules
    from libs import records
    return records.rooted(flowrules.load(opts.rules), getattr(opts, "records", None), getattr(opts, "exclude", None) or None)


def _payload():
    data = json.loads(sys.stdin.read() or "{}")
    if not isinstance(data, dict):
        raise ValueError("훅 입력이 JSON 객체가 아니다")
    return data


def _lead_payload(hook):
    """리드 훅의 첫 걸음: 훅 입력을 읽고 세팅의 스위치를 본다. 꺼져 있으면 None(아무것도 하지 않고 지나간다).
    켜져 있으면 (훅 입력, 입력 오류). 입력 오류는 켜진 뒤에 열림 실패로 다룬다. 세팅을 읽지 못하면 꺼짐으로 보고 한 줄 알린다."""
    raw = sys.stdin.read()
    try:
        data = json.loads(raw or "{}")
        if not isinstance(data, dict):
            raise ValueError("훅 입력이 JSON 객체가 아니다")
        error = None
    except ValueError as bad:
        data, error = {}, bad
    cwd = data.get("cwd") if isinstance(data.get("cwd"), str) else None
    try:
        on = settings.switches(cwd or os.getcwd())[hook]
    except Exception as broken:  # noqa: BLE001 — 세팅을 못 읽으면 막지 않는다(열림 실패)
        sys.stderr.write("%s 세팅을 읽지 못해 리드 훅을 꺼짐으로 지나간다: %s\n" % (TAG, broken))
        return None
    if not on:
        return None
    return data, error


def _block(reason):
    sys.stderr.write("%s %s\n" % (TAG, reason))
    return 2


def _open_fail(error):
    sys.stderr.write("%s 판정하지 못해 지나간다: %s: %s\n" % (TAG, type(error).__name__, error))
    return 0


def pre_tool(args):
    from guard.libs import flowrules, pretool, stop  # noqa: F401
    p = _hook_args("pre-tool", True)
    p.add_argument("--trusted", action="append", default=[],
                   help="믿는 스크립트(저장소 꼭대기 기준 상대 경로, 여럿이면 되풀이 — '<경로>#sha256=<hex>' 는 그 지문) — 작업 긱만")
    p.add_argument("--small-forbid", help="작은 흐름의 done 을 막는 경로 글롭 JSON 배열(설정 size.small_forbid — 흐름이 박는다, "
                                          "없으면 규칙 sizes.small_forbid 기본값) — 작업 긱만")
    opts = _parse_hook(p, args)
    if opts is None:
        return 0
    try:
        rules = _rules(opts)
        if opts.small_forbid is not None and isinstance(rules.get("sizes"), dict):
            globs = json.loads(opts.small_forbid)
            if not isinstance(globs, list) or not all(isinstance(g, str) for g in globs):
                raise ValueError("--small-forbid 는 글의 JSON 배열이다")
            rules["sizes"] = dict(rules["sizes"], small_forbid=globs)
        payload = _payload()
        machine = _machine_entries(payload) if opts.role == "work" else []
        reason = pretool.judge(rules, opts.role, payload, opts.trusted, machine, opts.gig_worktree)
    except Exception as error:  # noqa: BLE001 — 자기 오류로는 막지 않는다
        return _open_fail(error)
    return _block(reason) if reason else 0


def _machine_entries(payload):
    """세팅 coding-tools.guard.trusted_scripts 의 낱말들. 읽지 못하면(세팅 없음·깨짐·꼴 틀림) 아무것도 믿지 않는다 — 판정은 이어 간다."""
    cwd = payload.get("cwd") if isinstance(payload.get("cwd"), str) else None
    try:
        return settings.trusted_entries(cwd or os.getcwd())
    except Exception as broken:  # noqa: BLE001 — 모르면 안 믿는다(막는 쪽)
        sys.stderr.write("%s 세팅의 %s.%s 를 읽지 못해 기기 자리 스크립트를 믿지 않는다: %s\n"
                         % (TAG, settings.WHERE, settings.TRUSTED, broken))
        return []


def _deletable_branches(payload):
    """세팅 coding-tools.guard.deletable_remote_branches 의 허락 목록. 읽지 못하거나 하나라도 틀리면 허락 없음(막는 쪽)."""
    cwd = payload.get("cwd") if isinstance(payload.get("cwd"), str) else None
    try:
        return settings.deletable_branches(cwd or os.getcwd())
    except Exception as broken:  # noqa: BLE001 — 모르면 허락하지 않는다
        sys.stderr.write("%s 세팅의 %s.%s 가 틀려 원격 가지 지우기를 하나도 허락하지 않는다: %s\n"
                         % (TAG, settings.WHERE, settings.DELETABLE, broken))
        return []


def lead_pre_tool(args):
    p = _hook_args("lead-pre-tool", False)
    p.add_argument("--trusted", action="append", default=[],
                   help="믿는 스크립트(저장소 꼭대기 기준 상대 경로, 여럿이면 되풀이 — 리드 작업 경로의 그 파일 자체를 믿는다)")
    opts = _parse_hook(p, args)
    if opts is None:
        return 0
    got = _lead_payload("lead_pre_tool")
    if got is None:
        return 0
    from guard.libs import flowrules, pretool, stop  # noqa: F401
    try:
        payload, error = got
        if error is not None:
            raise error
        rules = flowrules.load(opts.rules)
        reason = pretool.judge_lead(rules, payload, opts.trusted, _machine_entries(payload),
                                    lambda: _deletable_branches(payload))
    except Exception as error:  # noqa: BLE001 — 자기 오류로는 막지 않는다
        return _open_fail(error)
    return _block(reason) if reason else 0


def gig_stop(args):
    from guard.libs import flowrules, pretool, stop  # noqa: F401
    opts = _parse_hook(_hook_args("stop", True), args)
    if opts is None:
        return 0
    try:
        rules = _rules(opts)
        payload = _payload()
        cwd = payload.get("cwd") or os.getcwd()
        gig, why = flowrules.session_gig(rules, cwd, opts.gig_worktree)
        if why:
            # 울타리(pre-tool)는 막는다. 턴 끝까지 붙잡으면 도구가 다 막힌 긱이 턴을 끝내지 못하고 되풀이한다 — 받고 한 줄 남긴다
            sys.stderr.write("%s %s\n" % (TAG, why))
            return 0
        if gig is None:
            return 0
        reason = stop.gig_reason(rules, opts.role, gig, payload)
        if stop.released(gig["worktree"], opts.role, reason, bool(payload.get("stop_hook_active"))):
            return 0
    except Exception as error:  # noqa: BLE001
        return _open_fail(error)
    return _block(reason) if reason else 0


def lead_stop(args):
    opts = _parse_hook(_hook_args("lead-stop", False), args)
    if opts is None:
        return 0
    got = _lead_payload("lead_stop")
    if got is None:
        return 0
    from guard.libs import flowrules, pretool, stop  # noqa: F401
    try:
        payload, error = got
        if error is not None:
            raise error
        rules = flowrules.load(opts.rules)
        cwd = payload.get("cwd") or os.getcwd()
        if flowrules.top(cwd) is None or flowrules.session_gig(rules, cwd)[0] is not None:
            return 0  # git 밖, 또는 긱 세션(시작한 자리나 cwd 가 긱 작업 경로 — 긱도 리드 홈이라 이 훅이 돈다)
        reason, note = stop.lead_check(rules, cwd)
        if stop.released(cwd, "lead", reason, bool(payload.get("stop_hook_active"))):
            return 0
    except Exception as error:  # noqa: BLE001
        return _open_fail(error)
    if reason:
        return _block(reason)
    if note:
        # 막지 않는 알림(긱 기기에 닿지 못해 밀린 명령) — 턴은 끝나고 사람에게 한 줄 보인다
        sys.stdout.write(json.dumps({"systemMessage": "%s %s" % (TAG, note)}, ensure_ascii=False) + "\n")
    return 0


def turns(args):
    from guard.libs import flowrules, pretool, stop  # noqa: F401
    p = argparse.ArgumentParser(prog="main.py turns")
    p.add_argument("--rules", required=True)
    p.add_argument("--worktree", required=True)
    p.add_argument("--flow")
    opts = p.parse_args(args)
    root = flowrules.top(opts.worktree)
    if root is None:
        raise Stop("git 작업 경로가 아니다: %s" % opts.worktree)
    out = stop.turns(flowrules.load(opts.rules), root, opts.flow)
    sys.stdout.write(json.dumps({"worktree": root, "coding_jobs": out}, ensure_ascii=False, indent=2) + "\n")
    return 0


def probe(args):
    from guard.libs import flowrules, pretool, stop  # noqa: F401
    p = argparse.ArgumentParser(prog="main.py probe")
    p.add_argument("--rules", required=True)
    p.add_argument("--records", help="흐름의 기록 뿌리(기본이 아닐 때만)")
    p.add_argument("--exclude", action="append", default=[],
                   help="코드 트리에서 더 뺄 경로(흐름이 record 에 박은 verify.exclude — 여럿이면 거듭, pass_stale 판정)")
    p.add_argument("--worktree", required=True)
    p.add_argument("--home", required=True, help="긱이 쓰는 Claude 홈(세션 등록·대화 기록)")
    p.add_argument("--verify-root", help="흐름이 직접 돌린 검증 기록이 놓인 자리(그 기기의 본 저장소)")
    p.add_argument("--session", action="append", default=[], help="<역할>=<세션 id> — 대화 기록 크기를 잴 세션")
    opts = p.parse_args(args)
    rules = _rules(opts)
    gig = flowrules.gig_of(rules, opts.worktree)
    if gig is None:
        raise Stop("긱 작업 경로가 아니다(브랜치 gig/<리드>/<흐름>): %s" % opts.worktree)
    sessions = dict(pair.split("=", 1) for pair in opts.session if "=" in pair)
    out = stop.facts(rules, gig, opts.home, opts.verify_root, sessions)
    sys.stdout.write(json.dumps(out, ensure_ascii=False, indent=2) + "\n")
    return 0


def can(args):
    from guard.libs import flowrules, pretool, stop  # noqa: F401
    from libs import sizes
    p = argparse.ArgumentParser(prog="main.py can")
    p.add_argument("--rules", required=True)
    p.add_argument("--records", help="흐름의 기록 뿌리(기본이 아닐 때만)")
    p.add_argument("--worktree", required=True)
    p.add_argument("--step", required=True)
    opts = p.parse_args(args)
    rules = _rules(opts)
    gig = flowrules.gig_of(rules, opts.worktree)
    if gig is None:
        raise Stop("긱 작업 경로가 아니다(브랜치 gig/<리드>/<흐름>): %s" % opts.worktree)
    found = flowrules.commits(rules, gig["worktree"], gig["flow"], gig["folder"])
    if found is None:
        raise Stop("'%s req:' 커밋을 찾지 못했다" % gig["flow"])
    seen = [c["step"] for c in found if c["step"]]
    problems = flowrules.chain_problems(sizes.sized(rules, found), seen, opts.step)
    out = {"flow": gig["flow"], "lead": gig["lead"], "step": opts.step, "ok": not problems,
           "problems": problems, "seen": seen, "size": sizes.final(found), "upsized": sizes.kind(found) == "upsized"}
    sys.stdout.write(json.dumps(out, ensure_ascii=False, indent=2) + "\n")
    return 0


def whoami(args):
    """이 세션이 긱인가 — 긱 훅과 같은 판정(flowrules.session_gig: 세션이 시작한 자리 CLAUDE_PROJECT_DIR, 그다음 --cwd).
    표지(--gig-worktree)는 긱 훅 줄에만 있어 여기서는 쓰지 않는다. 늘 종료 0 — {"gig", "lead", "flow"}."""
    from guard.libs import flowrules
    p = argparse.ArgumentParser(prog="main.py whoami")
    p.add_argument("--rules", required=True)
    p.add_argument("--cwd", required=True)
    opts = p.parse_args(args)
    found, _ = flowrules.session_gig(flowrules.load(opts.rules), opts.cwd)
    out = {"gig": found is not None, "lead": found["lead"] if found else None, "flow": found["flow"] if found else None}
    sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
    return 0


def lead_hooks(args):
    p = argparse.ArgumentParser(prog="main.py lead-hooks")
    p.add_argument("--worktree", required=True)
    opts = p.parse_args(args)
    out = {"section": settings.WHERE}
    try:
        path, _, why = settings.section(opts.worktree)
        out.update(settings.switches(opts.worktree))
        out.update({"file": path, "error": None, "missing": why})
    except Exception as broken:  # noqa: BLE001 — 읽지 못하면 꺼짐(훅과 같게)
        out.update(dict((name, False) for name in settings.HOOKS))
        out.update({"file": None, "error": str(broken), "missing": None})
    sys.stdout.write(json.dumps(out, ensure_ascii=False, indent=2) + "\n")
    return 0


def trusted_scripts(args):
    from guard.libs import pretool
    p = argparse.ArgumentParser(prog="main.py trusted-scripts")
    p.add_argument("--worktree", required=True)
    opts = p.parse_args(args)
    out = {"section": "%s.%s" % (settings.WHERE, settings.TRUSTED), "trusted_scripts": [], "rejected": [], "error": None}
    try:
        entries = settings.trusted_entries(opts.worktree)
    except Exception as broken:  # noqa: BLE001 — 모르면 안 믿는다
        out["error"] = str(broken)
        entries = []
    out["trusted_scripts"], out["rejected"] = pretool.machine_trusted(entries, opts.worktree)
    sys.stdout.write(json.dumps(out, ensure_ascii=False, indent=2) + "\n")
    return 0


def config(args):
    return config_command.main(args)
