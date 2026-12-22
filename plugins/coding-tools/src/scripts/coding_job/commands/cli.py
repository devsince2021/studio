"""coding-job 의 명령 — open·size·step·review·resume·pause·abandon·inspect·check·pass·rebase·merge·batch·status·reauth·send·watch·move, 훅 lead-start,
다른 기기에서 접두 너머로 부르는 안쪽 명령 verify-state."""
import argparse
import json
import os
import sys

from coding_job.libs import move as moving
from coding_job.libs import packages, place
from coding_job.libs import work
from libs import records


def _out(data, code=0):
    """결과 JSON 하나. 안내(리드 훅 꺼짐·옛 토큰 등)는 notices 칸에 — stderr 에는 멈춤 오류만 나간다.
    리드 명령이면 판이 바뀐 것(work.version_notice)을 notices 맨 앞에 싣고, 낸 뒤 지금 판을 본 것으로 적는다.
    멈춤 결과(error 칸)에는 싣지도 적지도 않는다."""
    data = dict(data)
    seen = None if "error" in data else work.version_notice()
    first = [seen["text"]] if seen else []
    later = [n for n in work.NOTICES + records.NOTICES if n not in (data.get("notices") or [])]  # records: 옛 세팅 칸
    data["notices"] = first + list(data.get("notices") or []) + [n for i, n in enumerate(later) if n not in later[:i]]
    sys.stdout.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    sys.stdout.flush()
    if seen:
        work.version_seen(seen)
    return code


def _named(prog, name_required=True):
    p = argparse.ArgumentParser(prog="main.py " + prog)
    p.add_argument("name", nargs=None if name_required else "?")
    p.add_argument("--lead", help="리드 세션 이름(기록이 하나면 안 줘도 된다)")
    return p


def _waiting(p):
    limit = work.gig_wait()
    p.add_argument("--wait", nargs="?", type=int, const=limit, metavar="초",
                   help="긱이 일하는 중이면 쉴 때까지(초, 안 주면 %d) 기다렸다 이어 간다" % limit)
    return p


def open_(args):
    p = argparse.ArgumentParser(prog="main.py open")
    p.add_argument("name")
    p.add_argument("--requirements", required=True)
    p.add_argument("--lead", help="리드 이름 — 안 주면 지금 세션의 에이전트 이름(세션 환경 STUDIO_AGENT), 그것도 없으면 이 작업 "
                                   "경로에서 도는 리드 세션의 이름. 주었는데 그것과 다르면 멈춘다")
    p.add_argument("--terminal")
    p.add_argument("--machine", help="긱을 둘 기기(세션 환경의 닿는 법 명령 STUDIO_REACH 로 닿는다 — agent 로 띄운 리드에서만)")
    p.add_argument("--size", choices=place.SIZES, default="normal",
                   help="흐름 크기 — small 이면 작업 긱을 설정 model.work_small 로 띄운다(칸이 없으면 model.work, 기본 normal)")
    o = p.parse_args(args)
    return _out(work.open_(o.name, o.requirements, o.lead, o.terminal, o.machine, o.size))


def size(args):
    p = _waiting(_named("size"))
    p.add_argument("size", choices=place.SIZES)
    o = p.parse_args(args)
    return _out(work.set_size(o.name, o.lead, o.size, o.wait))


def step(args):
    p = argparse.ArgumentParser(prog="main.py step")
    p.add_argument("step")
    o = p.parse_args(args)
    got = work.step(o.step)
    sys.stdout.write(got["text"].rstrip("\n") + "\n\n(앞 단계: %s)\n" % " → ".join(got["seen"]))
    return 0


def review(args):
    o = _waiting(_named("review")).parse_args(args)
    return _out(work.review(o.name, o.lead, o.wait))


def resume(args):
    o = _waiting(_named("resume")).parse_args(args)
    return _out(work.resume(o.name, o.lead, o.wait))


def pause(args):
    o = _waiting(_named("pause")).parse_args(args)
    return _out(work.pause(o.name, o.lead, o.wait))


def abandon(args):
    p = _waiting(_named("abandon"))
    p.add_argument("reason", help="버리는 까닭(한 줄) — 리드 가지의 '<흐름> abandon: <까닭>' 기록 커밋에 남는다")
    p.add_argument("--keep-worktree", action="store_true",
                   help="커밋 안 된 변경이 있어도 작업 경로는 그대로 두고(가지에서만 뗀다) 흐름을 버린다")
    p.add_argument("--local-only", action="store_true",
                   help="다른 기기에 닿지 못할 때 그 기기는 건드리지 않고 리드 쪽만 치운다(남았을 수 있는 것은 notices)")
    o = p.parse_args(args)
    return _out(work.abandon(o.name, o.lead, o.reason, o.keep_worktree, o.wait, o.local_only))


def narrow(args):
    p = argparse.ArgumentParser(prog="main.py narrow")
    p.parse_args(args)
    got = work.narrow()
    return _out(got, 0 if got["ok"] else 1)


def inspect(args):
    o = _named("inspect", False).parse_args(args)
    got = work.inspect(o.name, o.lead)
    return _out(got, 0 if got["ok"] else 1)


def check(args):
    p = _waiting(_named("check"))
    p.add_argument("--again", action="store_true",
                   help="verify.run 길에서 같은 코드 트리의 끝난 검증(실패·죽음)을 다시 돌린다(환경 탓 실패 등)")
    o = p.parse_args(args)
    return _out(work.check(o.name, o.lead, o.wait, o.again))


def pass_(args):
    p = _named("pass")
    p.add_argument("--note", help="확인 명령이 통과했을 때 근거 한 줄(없으면 '확인 명령 통과: …')")
    p.add_argument("--unverified", metavar="까닭",
                   help="검증 명령(verify.run·verify.confirm)이 하나도 없을 때만 — 검증 없이 넘긴다(표시가 커밋·결과에 남음)")
    limit = work.verify_wait()
    p.add_argument("--wait", nargs="?", type=int, const=limit, metavar="초",
                   help="verify.run 길에서 검증이 도는 중이면 끝날 때까지(초, 안 주면 %d) 기다렸다 이어 간다" % limit)
    o = p.parse_args(args)
    return _out(work.pass_(o.name, o.lead, o.note, o.unverified, o.wait))


def merge(args):
    o = _waiting(_named("merge")).parse_args(args)
    got = work.merge(o.name, o.lead, o.wait)
    return _out(got, 2 if got.get("conflict") else 0)  # 리베이스가 부딪혀 긱에게 넘겼으면 합치지 않고 멈춤(결과에 보낼 글)


def rebase(args):
    o = _waiting(_named("rebase")).parse_args(args)
    return _out(work.rebase(o.name, o.lead, o.wait))


def batch(args):
    """묶음 검증(쌓기) — batch open·add·check·pass·merge·split·drop·status(coding_job/libs/batch.py)."""
    from coding_job.libs import batch as batching
    p = argparse.ArgumentParser(prog="main.py batch")
    p.add_argument("what", choices=("open", "add", "check", "pass", "merge", "split", "drop", "status"))
    p.add_argument("batch", nargs="?")
    p.add_argument("flows", nargs="*", help="open: 넣을 흐름(안 주면 done 흐름을 verify.batch.size 까지), add: 더할 흐름 하나, drop: 뺄 흐름 하나")
    p.add_argument("--lead", help="리드 세션 이름(기록이 하나면 안 줘도 된다)")
    p.add_argument("--again", action="store_true", help="check: verify.run 길에서 끝난 검증(실패·죽음)을 다시 돌린다")
    p.add_argument("--note", help="pass: 근거 한 줄")
    p.add_argument("--wait", nargs="?", type=int, const=work.verify_wait(), metavar="초",
                   help="pass: verify.run 길에서 검증이 도는 중이면 끝날 때까지 기다린다")
    p.add_argument("--as", dest="as_name", metavar="묶음", help="split: 앞 절반의 새 묶음 이름(없으면 <묶음>-<번호>)")
    o = p.parse_args(args)
    if o.what != "status" and not o.batch:
        p.error("묶음 이름을 준다")
    if o.what == "drop" and len(o.flows) != 1:
        p.error("drop 은 뺄 흐름 하나를 준다")
    if o.what == "add" and len(o.flows) != 1:
        p.error("add 는 더할 흐름 하나를 준다")
    if o.what not in ("open", "add", "drop") and o.flows:
        p.error("%s 에는 흐름을 주지 않는다" % o.what)
    if o.what == "open":
        return _out(batching.open_(o.batch, o.flows, o.lead))
    if o.what == "add":  # 부딪혀 긱에게 넘겼어도 종료 0 — 넘기기가 이 명령의 한 끝(혼자 rebase 와 같다, 결과에 보낸 글)
        return _out(batching.add(o.batch, o.flows[0], o.lead))
    if o.what == "check":
        return _out(batching.check(o.batch, o.lead, o.again))
    if o.what == "pass":
        return _out(batching.pass_(o.batch, o.lead, o.note, o.wait))
    if o.what == "merge":
        return _out(batching.merge(o.batch, o.lead))
    if o.what == "split":
        return _out(batching.split(o.batch, o.lead, o.as_name))
    if o.what == "drop":
        return _out(batching.drop(o.batch, o.flows[0], o.lead))
    return _out(batching.status(o.batch, o.lead))


def status(args):
    o = _named("status", False).parse_args(args)
    return _out(work.status(o.name, o.lead))


def reauth(args):
    p = _named("reauth", False)
    p.add_argument("--wait", action="store_true", help="긱이 일하는 중이면 쉴 때까지 기다린다")
    p.add_argument("--now", action="store_true", help="일하는 중이어도 바로 내리고 이어 띄운다(토큰이 막혀 턴이 안 끝날 때)")
    p.add_argument("--all", action="store_true",
                   help="이 리드의 흐름 전부에서 계정이 어긋난(stale_token) 작업 긱만 기다리지 않고 다시 띄운다")
    o = p.parse_args(args)
    if o.all:
        if o.name or o.wait or o.now:
            p.error("--all 에는 흐름 이름·--wait·--now 를 주지 않는다(어긋난 긱은 기다리지 않는다)")
        got = work.reauth_all(o.lead)
        return _out(got, 1 if any(row["result"] == "failed" for row in got["gigs"]) else 0)
    if not o.name:
        p.error("흐름 이름이나 --all 가운데 하나를 준다")
    return _out(work.reauth(o.name, o.lead, o.wait, o.now))


def send(args):
    p = _named("send")
    p.add_argument("text", help="보낼 글(머리 '[리드 → 긱]' 은 흐름이 붙인다)")
    p.add_argument("--to", choices=("work", "review"), default="work", help="받는 긱(기본 작업 긱)")
    o = p.parse_args(args)
    return _out(work.send(o.name, o.lead, o.text, o.to))


def move(args):
    """긱을 다른 기기로 옮긴다(coding_job/libs/move.py). 옮겼으면 종료 0, 되돌렸으면 1(결과에 failed_at·undone·kept),
    옮기기 전에 멈추면 2. --all 은 하나라도 되돌렸거나 멈췄으면 1(이미 그 기기라 건너뛴 것은 실패가 아니다)."""
    p = _waiting(_named("move", False))
    p.add_argument("--machine", required=True, help="옮길 기기(세션 환경의 닿는 법 명령 STUDIO_REACH 로 닿는다)")
    p.add_argument("--all", action="store_true", help="이 리드의 열린 흐름 전부")
    o = p.parse_args(args)
    if o.all:
        if o.name:
            p.error("--all 에는 흐름 이름을 주지 않는다")
        got = moving.move_all(o.lead, o.machine, o.wait)
        return _out(got, 1 if any(not row["moved"] and not row.get("skipped") for row in got["flows"]) else 0)
    if not o.name:
        p.error("흐름 이름이나 --all 가운데 하나를 준다")
    got = moving.move(o.name, o.lead, o.machine, o.wait)
    return _out(got, 0 if got["moved"] else 1)


def watch(args):
    """앞에서 도는 명령 — 지켜보기의 사건 파일에서 아직 안 본 사건 하나를 표준 출력 한 줄로 내고 종료 0(없으면 생길 때까지 기다린다).
    리드 세션이 배경 작업으로 걸어 두면 끝날 때 깨어난다. 결과는 JSON 이 아니라 그 한 줄이다."""
    p = _named("watch", False)
    p.add_argument("--all", action="store_true", help="이 리드 작업 경로의 흐름 전부")
    o = p.parse_args(args)
    if not o.all and not o.name:
        p.error("흐름 이름이나 --all 가운데 하나를 준다")
    line = work.watch_events(o.name, o.lead, o.all)
    sys.stdout.write(line.rstrip("\n") + "\n")
    return 0


def verify_state(args):
    """안쪽 명령 — 다른 기기의 긱 검증 기록을 리드가 접두 너머로 볼 때 그 기기에서 부른다(쓰는 사람이 부르지 않는다)."""
    p = argparse.ArgumentParser(prog="main.py verify-state")
    p.add_argument("--root", required=True, help="이 기기의 본 저장소 자리(검증 기록이 놓인 곳)")
    p.add_argument("--tree", required=True)
    p.add_argument("--records", help="흐름의 기록 뿌리(저장소 꼭대기 기준 — 기본이 아닐 때만 준다)")
    o = p.parse_args(args)
    sys.stdout.write(json.dumps(work.verify_state_here(o.root, o.tree, o.records), ensure_ascii=False) + "\n")
    return 0


HOOK_TAG = "[coding-tools coding-job]"


def whoami(args):
    """이 세션이 긱인가 — 묻는 쪽이 누구든 쓰는 입구. 판정은 guard whoami(긱 훅과 같은 한 벌 — 세션이 시작한 자리, 그다음 cwd).
    늘 종료 0, {"gig": true|false}."""
    p = argparse.ArgumentParser(prog="main.py whoami")
    p.add_argument("--cwd", help="볼 자리(없으면 지금 자리)")
    o = p.parse_args(args)
    seen = packages.call("guard", "whoami", rules=place.RULES, cwd=os.path.abspath(o.cwd or os.getcwd()))
    sys.stdout.write(json.dumps({"gig": bool(seen.get("gig"))}, ensure_ascii=False) + "\n")
    return 0


def state(args):
    """흐름들의 지금 상태 — 묻는 쪽이 누구든 쓰는 읽기 입구(닫힌 흐름까지). 리드 명령이 아니다: 판이 바뀐 것 알림을 싣지도 본 것으로
    적지도 않는다(_out 을 거치지 않는다). {"lead", "flows": [{"flow", "state": open|paused|merged|abandoned|none}]}."""
    p = argparse.ArgumentParser(prog="main.py state")
    p.add_argument("names", nargs="+", metavar="흐름")
    p.add_argument("--lead", help="리드 이름 — 안 주면 세션 환경 STUDIO_AGENT")
    o = p.parse_args(args)
    sys.stdout.write(json.dumps(work.flow_states(o.names, o.lead), ensure_ascii=False) + "\n")
    return 0


def lead_start(args):
    """SessionStart 훅(src/hooks/hooks.json, 플러그인으로 깐 리드 세션마다 늘) — 표준 입력의 훅 JSON 을 받아 work.lead_start.
    다시 띄웠거나 긱 설정의 옛 경로를 고쳤으면 세션에 넣을 글을 SessionStart 의 추가 맥락(hookSpecificOutput.additionalContext)으로 낸다.
    할 일이 없으면 아무것도 내지 않는다. 어떤 오류도 세션 시작을 막지 않는다 — 늘 종료 0, 까닭은 stderr 에만."""
    argparse.ArgumentParser(prog="main.py lead-start").parse_args(args)
    try:
        payload = json.loads(sys.stdin.read() or "{}")
        if not isinstance(payload, dict):
            raise ValueError("훅 입력이 JSON 객체가 아니다")
        line, failed = work.lead_start(payload)
    except Exception as error:  # noqa: BLE001 — 세션 시작을 막지 않는다
        sys.stderr.write("%s 리드 시작 훅이 판정하지 못해 지나간다: %s: %s\n" % (HOOK_TAG, type(error).__name__, error))
        return 0
    for row in failed:
        sys.stderr.write("%s 긱 하나를 다루지 못했다(계정이 어긋난 긱 다시 띄우기·옛 경로 고치기) — %s\n" % (HOOK_TAG, row))
    if line:
        out = {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": line}}
        sys.stdout.write(json.dumps(out, ensure_ascii=False) + "\n")
    return 0
