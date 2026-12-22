"""턴 끝(Stop) 판정 — 긱(work·review)과 리드.

긱: 차례 판정(turn_of — 리드 턴 끝 훅·turns 와 같은 한 벌)을 그 긱이 '지금 턴을 끝내는 중'(ending)으로 보아 제 차례가 아니면
    멈춘다(리드 차례·다른 긱 차례·검증 기다림·merge 뒤 — 할 단계가 없다). 제 차례면 작업 긱은 설계를 끝내 검토를 기다림(마지막
    단계 plan 이고 plan.md 에 할 일이 있음)·막혀서 물음 — 흐름 기록 폴더의 asks.md 에 덧붙여 '<흐름> ask:' 커밋이 이 흐름의
    마지막 커밋 가운데 하나 — 일 때만, 리뷰 긱은 물었을 때만 멈춘다. (옛 지시문을 쥔 긱의 길 — 마지막 줄 '대기: 리드 …' + 이번
    턴의 SendMessage — 도 그대로 받는다: 이 판 전에 뜬 긱이 막히지 않게.)
긱 쪽 사실(facts): 커밋·리베이스·긱 세션 상태·하위 명령이 도는 중인가(command)·검증 기록·대화 기록 크기 — 긱이 있는 기기에서 모은다(probe). 이 기기의 긱은 turns 가
    그 자리에서 모으고, 다른 기기의 긱(리드 쪽 긱 기록에 machine 칸)은 coding-job 이 그 기기에서 probe 로 모아 리드 쪽 긱 기록 자리의
    facts.json 에 둔 것을 읽는다(guard 는 다른 기기에 닿지 않는다 — 없으면 모름: work·review unknown, 차례 none).
리드: 이 작업 경로에서 연 긱 가운데 리드 차례인 흐름이 있으면 멈추지 못한다(turns). 떠 있는 긱의 토큰 지문(리드 쪽 긱 기록
    record.json 의 gigs.<역할>.fingerprint)이 마더 세션의 지금 토큰 지문과 다르면 그것도 리드 차례다(coding-job reauth).
pass 무효: 마지막 단계가 pass 인데 그 pass 커밋 본문의 코드 트리가 지금 긱 머리의 코드 트리와 다르면(merge 안의 리베이스로 바탕이
    바뀜 — coding-job 의 pass 유효 판정과 같은 공용 libs/codetree.py) 할 일은 merge 가 아니라 check(lead_actions.pass-stale).
    코드 트리는 기록 뿌리와 그 흐름의 record 가 박은 검증에서 뺄 경로(exclude — 흐름 설정 verify.exclude)를 뺀 것이다(flow_rules).
검증: 마지막 단계가 check 이고 그 check 가 맡긴 코드 트리에 흐름이 직접 돌린 검증 기록(규칙 verify)이 있으면 — 통과는
    리드 차례(pass), 실패·죽음도 리드 차례(로그를 보고 정한다), 도는 중·기록 없음(밖에 맡긴 길)은 검증 기다림.
내려 둠: 리드가 coding-job pause 로 긱을 내렸으면(리드 쪽 긱 기록 record.json 의 paused 칸, 작업·리뷰 긱 둘 다 없음) 리드 차례가
    아니다(turn none, paused 참, action 은 coding-job resume) — 자원 비움 시간처럼 일부러 쉬는 흐름을 리드 턴 끝 훅이 되돌리지 않게.
    단 pause 중 check 로 띄운 검증(흐름이 직접 돌린 기록이 있음)은 가리지 않는다 — 도는 중은 검증 기다림, 끝은 리드 차례.
리베이스: 긱 작업 경로에 리베이스가 진행 중이면 단계는 리베이스 앞 머리(orig-head)로 세고, 흐름이 건 것이면 작업 긱이 일할 때
    긱 차례('리베이스 충돌 — 긱 차례'), 쉬면 리드 차례(긱이 못 풀었다). 흐름이 걸지 않은 리베이스는 늘 리드 차례.
    곁 단계(rebase 기록)는 '마지막 단계'에 들지 않고, 기록만 남기는 빈 곁 커밋(rebase — flowrules.records)은 물음 셈(가장 새
    단계가 ask 인가)에도 들지 않는다 — 바탕 올리기가 ask 를 가리지 않는다. 설계 검토(plan-review-ask) 뒤 다시 낸 plan 은 검토를
    기다리는 설계가 아니라 일하는 단계다(step_kind).
확인 창: 긱 세션의 등록 status 가 waiting(긱이나 그 하위 에이전트가 질문·권한 창을 띄움)이면 쉼이 아니라 그 긱 차례이고(리드
    단계가 남았어도 창이 먼저 — 결과의 prompt 에 그 역할, 지켜보기는 이것만 보고 창을 알린다)
    waiting_for 에 등록의 waitingFor("input needed"·"permission prompt")를 싣는다 — 리드 쪽 지켜보기가 알린다.
물음: 가장 새 단계가 ask 이고 답하지 않았으면 긱이 쉬든 일하든(물음을 남기고 다른 할 일을 이어 가는 것은 정상 꼴) 리드 차례다 —
    확인 창이 떠 있을 때만 창이 먼저(긱 차례, 지켜보기가 창 알림에 답 안 한 물음을 싣는다). 설계 검토 중의 물음은 리뷰 긱에게
    (ask-review), 받을 긱이 없으면 다시 띄우기(down·review-gone)를 가리키고, 남은 리드 몫을 할 일 글에 붙인다(then).
답한 ask: 리드가 마지막 ask 뒤 coding-job send 로 답했으면(리드 쪽 긱 기록의 answered_ask 가 그 ask 커밋) answered 참 — 그 ask 는
    없는 것처럼 마지막 단계와 긱 상태로 본다(리드 턴 끝 훅·turns·지켜보기가 같은 답). 단 긱이 리드의 다음 단계 없이는 더 낼
    단계가 없는데(stuck — plan 뒤 설계 검토 전) 일하면 리드 차례(쉼을 기다리는 꼴의 명령, lead_actions.plan-busy).
검증 실패 뒤 고치라고 보냄: 마지막 단계가 check 이고 그 검증이 실패했는데 리드가 그 check 뒤 coding-job send 로 작업 긱에게 글을
    보냈으면(리드 쪽 긱 기록의 fix_sent 가 그 check 커밋) fix_sent 참 — 긱이 고칠 차례다: 일하면 긱 차례(리드 턴 끝을 막지 않는다
    — 리드는 기한 있는 기다림), 쉬면 쉬는 긱 깨우기(rest), 내려갔으면 down. 긱이 새 단계를 커밋하면 마지막 단계가 바뀌어 그
    커밋의 판정으로 돌아가고, 다시 check 하면 새 check 커밋이라 다시 리드 차례(verify-failed).
판정 한 벌: 위 모두의 순서는 judge(git·파일을 보지 않는 몸통)에 있다 — turn_of 는 사실을 모아 넘기고, 긱 멈춤 판정(gig_block)·
    지켜보기(coding-job)도 그 답(turn·reason·prompt)만 쓴다. 경우 표는 시험 test/scripts/guard/turn_table.py.
묶음: 묶음 검증(coding-job batch — 묶음 가지 batch/<리드>/<묶음>, 읽기는 공용 libs/batchrec.py)에 든 흐름은 리드 차례가 아니다
    (turn none·reason batch — 지켜보기도 조용하다). 리드 턴 끝은 묶음마다 할 일을 묻는다(batch_lines): 구성 뒤 check, 검증 자리가
    모두 통과면 pass, 실패면 batch-failed(로그로 원인 흐름을 짚어 drop, 못 짚으면 split)·죽음이면 다시 check, pass 뒤 merge.
같은 까닭으로 세 번 잇따라 막으면 네 번째는 풀어 준다(횟수 파일은 그 작업 경로의 git 자리 — 작업 트리를 더럽히지 않는다).
"""
import datetime
import glob
import json
import os
import re
import subprocess
import time

from guard.libs import flowrules, mother
from libs import batchrec, codetree, records, sizes, verifyrec
from libs.errors import Stop

LIMIT = 3
# 쉼 — 턴을 끝낸 긱(idle)·없는 긱. waiting(확인 창 — 질문 창 waitingFor "input needed", 권한·확인 창 "permission prompt",
# 긱의 하위 에이전트가 띄운 창도 긱 세션이 waiting)은 쉼이 아니다: 긱이 제 턴 안에서 창을 기다린다 — 차례는 긱 그대로,
# 무슨 창인지는 waiting_for 로 보인다(리드 쪽 지켜보기가 알린다).
REST = ("idle", "absent")
STATES = {"idle": "idle", "busy": "busy", "shell": "busy", "waiting": "waiting"}


def home():
    found = os.environ.get("CLAUDE_CONFIG_DIR")
    return found or os.path.join(os.environ.get("HOME", "/"), ".claude")


def same_home(a, b):
    return os.path.realpath(os.path.expanduser(a)) == os.path.realpath(os.path.expanduser(b))


def gig_home(record, fallback):
    """긱 사실(등록·대화 기록)을 읽을 홈 — 흐름 기록의 home(긱이 쓰는 홈, 같은 기기면 리드 홈). 기록에 없을 때만 fallback(부른 쪽
    환경의 홈). 부른 세션의 홈을 믿으면 리드가 아닌 세션이 부를 때 일하는 긱을 absent 로 본다(0.4.10 뒤 재현)."""
    return (record or {}).get("home") or fallback


def lead_seat(record, home_dir):
    """부른 쪽(환경의 홈)이 그 흐름의 리드 자리인가 — 기록의 lead_home(다른 기기의 긱) 또는 home 과 같은 홈이면 True, 다르면
    False, 기록에 홈이 없으면 None(가릴 수 없다 — 지금처럼 리드로 본다)."""
    want = (record or {}).get("lead_home") or (record or {}).get("home")
    return None if not want else same_home(want, home_dir)


def gig_state(home_dir, worktree, name):
    """홈 등록 파일로 본 긱 상태: absent·idle·busy·waiting·unknown."""
    return _state(gig_entry(home_dir, worktree, name))


def gig_entry(home_dir, worktree, name):
    """그 긱의 살아 있는 등록(<홈>/sessions/*.json 한 칸) 또는 None."""
    want = os.path.realpath(worktree)
    for path in glob.glob(os.path.join(home_dir, "sessions", "*.json")):
        try:
            with open(path, encoding="utf-8") as f:
                entry = json.load(f)
        except (OSError, ValueError):
            continue
        if not isinstance(entry, dict) or entry.get("name") != name:
            continue
        if os.path.realpath(entry.get("cwd") or "/") != want:
            continue
        try:
            os.kill(int(entry.get("pid")), 0)
        except (OSError, TypeError, ValueError):
            continue
        return entry
    return None


def running_command(entry):
    """긱이 하위 명령을 돌리는 중인가(지켜보기가 '커밋 없음'·'대화 기록 그대로' 알림을 미룬다). 둘 가운데 하나면 참:
    등록의 status 가 "shell", 또는 긱 claude 프로세스의 바로 아래 자식 가운데 **제 프로세스 묶음에서 도는 것**이 살아 있음.
    실측(Claude Code 2.1.330): Bash 도구의 명령은 '<셸> -c source <홈>/shell-snapshots/…' 꼴의 바로 아래 자식으로
    제 묶음(pgid = 제 pid, 제어 터미널 없음)에서 돈다 — 앞에서 돌 때(run_in_background 거짓) status 는 busy 그대로라 자식으로만
    보이고, 뒤에서 돌려 두고 턴을 끝내 기다리는 동안은 status 가 "shell" 이다(자식도 보인다). 늘 붙어 있는 자식(stdio MCP 서버·
    caffeinate)은 claude 의 묶음에 붙어 있어 거른다. 긱이 없으면 None."""
    if entry is None:
        return None
    if entry.get("status") == "shell":
        return True
    try:
        pid = int(entry.get("pid"))
    except (TypeError, ValueError):
        return False
    try:
        done = subprocess.run(["ps", "-A", "-o", "pid=,ppid=,pgid=,stat="], stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True)
    except OSError:
        return False
    if done.returncode != 0:
        return False
    for line in done.stdout.splitlines():
        parts = line.split()
        if len(parts) < 4 or not all(p.isdigit() for p in parts[:3]):
            continue
        child, parent, group = int(parts[0]), int(parts[1]), int(parts[2])
        if parent == pid and group == child and not parts[3].startswith("Z"):
            return True
    return False


def far_gigs(rules, lead_worktree):
    """다른 기기의 긱 — 리드 쪽 긱 기록(.local/<리드>/<흐름>/record.json)에 machine 칸이 있는 것."""
    out = []
    for root, base in records.local_roots(rules, lead_worktree):  # 기록 뿌리 후보마다(libs/records.py)
        out += _far_in(records.rooted(rules, root), root, base)
    return out


def _far_in(rules, root, base):
    out = []
    for path in sorted(glob.glob(os.path.join(base, "*", "*", "record.json"))):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        if not isinstance(data, dict) or not data.get("machine"):
            continue
        lead, flow = path.split(os.sep)[-3], path.split(os.sep)[-2]
        out.append({"lead": lead, "flow": flow, "worktree": data.get("worktree"), "machine": data["machine"],
                    "branch": flowrules.fill(rules["branch"], lead=lead, flow=flow),
                    "folder": flowrules.fill(rules["folder"], lead=lead, flow=flow), "records": root,
                    "facts_file": os.path.join(os.path.dirname(path), "facts.json")})
    return out


def record_root(rules, lead_worktree, gig):
    """그 긱의 흐름 기록이 놓인 뿌리 — 뿌리 후보마다 <뿌리>/.local/<리드>/<흐름>/record.json 이 있는 것(없으면 기본)."""
    for root, base in records.local_roots(rules, lead_worktree):
        if os.path.isfile(os.path.join(base, gig["lead"], gig["flow"], "record.json")):
            return root
    return records.default(rules)


def gigs_of(rules, lead_worktree):
    """이 리드 작업 경로가 연 긱: git worktree list 에서 '<리드 작업 경로>-gig-<흐름>' 이고 브랜치가 'gig/<리드>/<흐름>',
    그리고 다른 기기의 긱(리드 쪽 긱 기록의 machine 칸)."""
    done = flowrules.git(lead_worktree, "worktree", "list", "--porcelain")
    out = []
    for line in done.stdout.splitlines():
        if not line.startswith("worktree "):
            continue
        path = line[len("worktree "):]  # 리베이스 중(detached)이어도 gig_of 가 리베이스하는 브랜치로 가린다
        gig = flowrules.gig_of(rules, path) if os.path.isdir(path) else None
        if gig:
            want = flowrules.fill(rules["worktree"], lead_worktree=lead_worktree, flow=gig["flow"])
            if os.path.realpath(path) == os.path.realpath(want):
                gig["records"] = record_root(rules, lead_worktree, gig)
                gig["folder"] = flowrules.fill(records.rooted(rules, gig["records"])["folder"], lead=gig["lead"],
                                               flow=gig["flow"])
                out.append(gig)
    seen = set(g["flow"] for g in out)
    return out + [g for g in far_gigs(rules, lead_worktree) if g["flow"] not in seen]


def _record(rules, lead_worktree, gig):
    path = os.path.join(lead_worktree, flowrules.fill(rules["local"], lead=gig["lead"], flow=gig["flow"]), "record.json")
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def stale(rules, lead_worktree, gig, states, current):
    """떠 있는데 기록의 토큰 지문이 지금 마더 세션 토큰 지문과 다른 긱의 역할들. 지금 지문을 모르면 []."""
    if not current:
        return []
    gigs = _record(rules, lead_worktree, gig).get("gigs") or {}
    out = []
    for role in ("work", "review"):
        entry = gigs.get(role) or {}
        if states[role] not in ("absent", "unknown") and entry.get("fingerprint") and entry["fingerprint"] != current:
            out.append(role)
    return out


def rebasing(rules, gig):
    """진행 중인 리베이스: (None|"flow"|"other", 진행 상태)."""
    state = flowrules.rebase_state(gig["worktree"])
    if state is None:
        return None, None
    return ("flow" if flowrules.flow_rebase(rules, gig) else "other"), state


def transcript_bytes(home_dir, sid):
    """그 세션의 대화 기록(<홈>/projects/*/<세션 id>.jsonl)의 크기(바이트). 세션 id 가 없거나 기록이 없으면 None."""
    if not sid or not re.match(r"^[0-9A-Za-z-]+$", sid):
        return None
    found = glob.glob(os.path.join(home_dir, "projects", "*", sid + ".jsonl"))
    if not found:
        return None
    try:
        return sum(os.path.getsize(p) for p in found)
    except OSError:
        return None


def facts(rules, gig, home_dir, verify_root=None, sessions=None):
    """긱 쪽 사실 — 긱이 있는 기기에서 모은다(리드 쪽 기록·마더 지문은 보지 않는다). verify_root: 검증 기록이 놓인 자리(이 기기의
    긱이면 리드 작업 경로, 다른 기기의 긱이면 그 기기의 본 저장소), sessions: {역할: 세션 id} — 대화 기록 크기를 잴 세션."""
    kind_of_rebase, state = rebasing(rules, gig)
    rev = state["orig_head"] if state and state["orig_head"] else "HEAD"
    found = flowrules.commits(rules, gig["worktree"], gig["flow"], gig["folder"], rev) or []
    steps = [{"sha": c["sha"], "step": c["step"], "todos": c["todos"], "time": c["time"], "title": c["title"],
              "size": c.get("size")} for c in found if c["step"]]
    names = rules["names"]
    entries = dict((role, gig_entry(home_dir, gig["worktree"], flowrules.fill(names[role], lead=gig["lead"], flow=gig["flow"])))
                   for role in ("work", "review"))
    checks = [c for c in steps if c["step"] == "check"]
    tree = verifyrec.check_tree(rules, gig["worktree"], checks[-1]["sha"]) if checks and verify_root else None
    tip = flowrules.git(gig["worktree"], "rev-parse", "HEAD")
    sessions = sessions or {}
    main = flowrules.main_steps(rules, [c["step"] for c in steps])
    stale = None
    if main and main[-1] == "pass" and state is None:  # pass 가 본 코드 트리와 지금 머리 — coding-job merge 의 판정과 같은 한 벌
        try:
            stale = codetree.moved(gig["worktree"], [c for c in steps if c["step"] == "pass"][-1]["sha"], rules)
        except Stop:
            stale = None
    return {"flow": gig["flow"], "lead": gig["lead"], "worktree": gig["worktree"], "branch": gig["branch"],
            "tip": tip.stdout.strip() if tip.returncode == 0 else None, "steps": steps, "rebase": kind_of_rebase,
            "work": _state(entries["work"]), "review": _state(entries["review"]),
            "waiting_for": dict((role, waiting_for(entries[role])) for role in ("work", "review")),
            "command": dict((role, running_command(entries[role])) for role in ("work", "review")),
            "verify": verifyrec.state(rules, verify_root, tree) if tree else None,
            "transcript": dict((role, transcript_bytes(home_dir, sessions.get(role))) for role in ("work", "review")),
            "pass_stale": stale}


def _state(entry):
    return "absent" if entry is None else STATES.get(entry.get("status"), "unknown")


def waiting_for(entry):
    """긱이 확인 창에서 기다리면(status waiting) 무슨 창인지 — 등록의 waitingFor 칸("input needed"·"permission prompt", 없으면
    "unknown"). 기다리지 않으면 None."""
    if entry is None or entry.get("status") != "waiting":
        return None
    return entry.get("waitingFor") or "unknown"


UNKNOWN = {"tip": None, "steps": [], "rebase": None, "work": "unknown", "review": "unknown", "verify": None,
           "command": {"work": None, "review": None}, "waiting_for": {"work": None, "review": None},
           "transcript": {"work": None, "review": None}, "pass_stale": None}


def far_facts(gig):
    """다른 기기의 긱 — coding-job 이 둔 facts.json(없거나 못 읽으면 모름)."""
    try:
        with open(gig["facts_file"], encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
    except (OSError, ValueError):
        pass
    return dict(UNKNOWN, at=None)


def step_kind(rules, seen):
    """마지막 단계(seen: 곁 단계를 뺀 단계 이름들, 오래된 것부터)의 차례 꼴. 'work-then-lead'(일을 마치면 리드가 다음 단계를
    연다 — plan 뒤 coding-job review)는 리드가 그 다음 단계(once)를 이미 열었으면 다시 열 것이 없다 — 설계 검토 뒤 다시 낸 plan
    (지적 처리)은 그냥 일하는 단계(work)다."""
    table = flowrules.table(rules)
    kind = table[seen[-1]]["turn"]
    opened = [s for s in rules["steps"] if seen[-1] in s.get("needs", []) and s["by"] == "lead" and s.get("once")
              and s["name"] in seen]
    return "work" if kind == "work-then-lead" and opened else kind


def stuck(rules, seen):
    """작업 긱이 리드(또는 리뷰 긱)의 다음 단계 없이 낼 수 있는 단계가 마지막 단계의 되풀이뿐인가 — 규칙의 사슬(needs·once·
    pause)로 센다. plan 을 내고 설계 검토 전이면 참(test·run 은 plan-review 가 있어야 한다)."""
    can = [s["name"] for s in rules["steps"]
           if s["by"] == "work" and not s.get("side") and not flowrules.chain_problems(rules, seen, s["name"])]
    return set(can) <= {seen[-1]}


# 리드가 긱에게 글을 보내 깨우는 할 일 — 받을 긱이 없으면(내려감) 보낼 수 없어 다시 띄우기를 가리킨다
WAKE = {"work": ("rest", "down"), "review": ("review-rest", "review-gone")}


def judge(rules, view):
    """차례 판정의 몸통 한 벌 — 리드 턴 끝 훅·turns·status·지켜보기·긱 멈춤 훅이 모두 이것을 탄다(git·파일을 보지 않는다).
    view: steps([{sha, step}] 오래된 것부터, 곁 단계 포함)·work·review(absent|idle|busy|waiting|unknown)·rebase(None|flow|other)·
    verify({state…}|None)·pass_stale·answered(가장 새 ask 에 리드가 답함)·fix_sent(검증 실패 뒤 리드가 마지막 check 이후
    작업 긱에게 보냄)·paused(긱 기록의 pause 표시)·stale(계정 어긋남)·unreached(긱 기기에 닿지 못해 밀린 reauth·pause)·
    ending(턴을 끝내는 긱의 역할 — 그 긱은 아직 제 턴 안이라 일함으로 본다). 돌려주는 것: {turn, reason(lead_actions 열쇠 또는
    None), prompt(확인 창에 걸린 역할 또는 None), then(답 안 한 물음 뒤 리드 몫으로 남은 할 일의 열쇠 또는 None)}.

    판정 순서(앞이 이긴다) — coding-tools .agents/decisions.md '차례 판정의 순서':
      1 내려 둠(pause 표시 + 긱 둘 다 없음) → none. 단 마지막 단계가 check 이고 흐름이 직접 돌린 검증 기록(running·passed·
        failed·dead)이 있으면 6 의 검증 판정 그대로(검증 기다림·리드 차례) — 물음·내려감은 보지 않는다
      2 계정 어긋남 → 리드(reauth). 단 긱 기기에 닿지 못해 reauth·pause 가 밀렸으면(unreached — 흐름 기록의 표시가 그 기기의
        사실보다 새것) none 에 까닭 unreached(막지 않고 리드 턴 끝 훅이 알리기만)
      3 확인 창(waiting) → 그 긱 차례(창이 먼저 — 답 안 한 물음도 창 뒤에 쌓인다)
      4 리베이스 중 → 흐름이 건 것이고 작업 긱이 일하면 긱, 아니면 리드
      5 답 안 한 물음 → 리드(답하기, 받을 긱이 없으면 다시 띄우기). 답한 물음은 없는 것처럼 본다
      6 마지막 단계의 꼴과 긱 상태 — 리드만 할 수 있는 다음 단계가 남았으면 그 명령이 쉼을 요구하는 긱(review·check·merge 는
        작업 긱, resume 은 리뷰 긱)이 일하는 동안은 그 긱 차례(끝나길 기다림), 쉬면 리드 차례. 단 답한 물음 뒤 긱이 리드의 그
        단계 없이는 더 낼 단계가 없는데(stuck) 일하면 리드 차례 — 쉼을 기다리는 꼴(--wait)의 명령으로."""
    steps = view.get("steps") or []
    rules = sizes.sized(rules, steps)  # 흐름 크기(small·upsized)로 고친 규칙 — 마지막 크기
    actions = rules["lead_actions"]
    state = {"work": view.get("work") or "unknown", "review": view.get("review") or "unknown"}
    ending = view.get("ending")
    if ending in state:
        state[ending] = "busy"
    main = flowrules.main_steps(rules, [c["step"] for c in steps])
    heard = [c for c in steps if c["step"] not in flowrules.records(rules)]  # 바탕 올리기 기록은 물음을 가리지 않는다
    asked = bool(heard) and heard[-1]["step"] == "ask"
    out = {"turn": "none", "reason": None, "prompt": None, "then": None}

    def lead(reason, then=None):
        return dict(out, turn="lead", reason=reason if reason in actions else "rest", then=then)

    if view.get("paused") and state["work"] == "absent" and state["review"] == "absent":
        if main and step_kind(rules, main) == "verify" and held(view.get("verify"), view.get("paused_at")):
            # pause 뒤에도 리드가 기다리는 검증(pause 뒤에 띄움·pause 때 돌던 것)은 돈다(긱이 필요 없다) — 도는 중은 검증 기다림,
            # 끝은 리드 차례. 긱이 없으니 물음·내려감은 보지 않는다(리드가 일부러 내렸다)
            return _by_step(rules, main, state, ending, view, False)
        return dict(out, reason="paused" if "paused" in actions else None)
    if view.get("stale") and "reauth" in actions:
        if view.get("unreached") and "unreached" in actions:
            # 긱 기기에 닿지 못해 reauth·pause 가 밀렸다 — 리드가 지금 할 수 있는 것이 없어 막지 않고 알리기만(none)
            return dict(out, reason="unreached")
        return lead("reauth")
    for role in ("work", "review"):
        # 창이 먼저는 리드 쪽 판정이다 — 턴을 끝내는 긱(긱 멈춤 훅)은 다른 긱의 창 때문에 제 몫에서 풀려나지 않는다
        if state[role] == "waiting" and not ending:
            return dict(out, turn=role, prompt=role)
    if view.get("rebase"):
        if view["rebase"] == "flow" and state["work"] not in REST:
            return dict(out, turn="work", reason="rebase-work")
        return lead("rebase-stuck")
    kind = step_kind(rules, main) if main else None
    if rules.get("_size") == "upsized" and "plan" in main and "plan-review-ask" not in main and "upsize" in actions:
        # small 을 거쳐 normal 로 올렸다(coding-job size) — 빠진 설계 검토를 리드가 연다(물음보다 먼저: 올린 것이 그 답이다)
        if state["work"] == "absent":
            return lead("down")
        return lead("upsize") if state["work"] in REST else dict(out, turn="work")
    if asked and not view.get("answered") and "ask" in actions:
        # 긱이 물은 글(asks.md·'ask' 커밋) — 쉬든 다른 할 일을 이어 가든(VM 요청을 기다리며 — 정상 꼴) 리드가 답할 차례
        target = "review" if kind == "review" else "work"  # 설계 검토 중(plan-review-ask 뒤)에 물은 것은 리뷰 긱
        if state[target] == "absent":
            reason = WAKE[target][1]
        else:
            reason = "ask-review" if target == "review" and "ask-review" in actions else "ask"
        base = _by_step(rules, main, {"work": "idle", "review": "idle" if state["review"] != "absent" else "absent"},
                        None, view, False) if main else out
        then = base["reason"] if base["turn"] == "lead" and base["reason"] not in WAKE["work"] + WAKE["review"] else None
        return lead(reason, then)
    if not main or state["work"] == "unknown":
        return out
    return _by_step(rules, main, state, ending, view, asked and bool(view.get("answered")))


def held(verify, paused_at):
    """pause 인 흐름의 검증 기록이 pause 뒤에도 리드가 기다리는 것인가 — (가) pause 뒤에 띄운 검증(시작 > pause 시각), (나) pause
    를 걸 때 돌던 검증(시작 < pause 시각 < 끝, 또는 아직 도는 중). pause 전에 이미 끝난 검증(끝 < pause 시각)은 아니다 — pause 가
    덮었다(0.4.14 되돌림: 버린 흐름이 옛 검증 통과로 되살아났다). pause 시각이 없는 옛 기록은 '전에 끝난 것'으로 본다(되살아나지
    않는 쪽). dead 는 끝 시각이 없어 pause 뒤에 띄운 것만(pause 때 돌다 언제 죽었는지 모른다)."""
    seen = verify or {}
    kind = seen.get("state")
    if kind not in ("running", "passed", "failed", "dead") or not isinstance(paused_at, (int, float)):
        return False
    if kind == "running":
        return True
    started, ended = seen.get("started"), seen.get("ended")
    if kind == "dead":
        return isinstance(started, (int, float)) and started > paused_at
    return isinstance(ended, (int, float)) and ended > paused_at


def paused_at(record):
    """긱 기록의 pause 표시(paused 칸)가 건 때(유닉스 초) — time 칸, 없으면 at 칸('%Y-%m-%dT%H:%M:%S%z'), 둘 다 없으면 None."""
    mark = (record or {}).get("paused")
    if not isinstance(mark, dict):
        return None
    if isinstance(mark.get("time"), (int, float)):
        return float(mark["time"])
    try:
        return datetime.datetime.strptime(mark.get("at") or "", "%Y-%m-%dT%H:%M:%S%z").timestamp()
    except (TypeError, ValueError):
        return None


def _by_step(rules, main, state, ending, view, after_answer):
    """판정 6 — 마지막 단계의 꼴(step_kind)과 긱 상태. after_answer: 가장 새로 들은 것이 리드가 답한 물음."""
    actions = rules["lead_actions"]
    table = flowrules.table(rules)
    last = main[-1]
    kind = step_kind(rules, main)
    out = {"turn": "none", "reason": None, "prompt": None, "then": None}

    def lead(reason):
        return dict(out, turn="lead", reason=reason if reason in actions else "rest")

    def gig(role):
        return dict(out, turn=role)

    author = table[last]["by"]

    def working(role):
        # 리드 단계를 기다리는 꼴에서, 마지막 단계를 남긴 긱(또는 리드의 단계 뒤의 긱)이 턴을 끝내는 중이면 일함으로 세지 않는다
        # — 제 몫을 끝내고 멈추는 중이다. plan-review 뒤 작업 긱처럼 제 다음 단계(test)가 남은 긱은 그대로 일함이다
        return state[role] not in REST and not (ending == role and author in (role, "lead"))

    if kind == "work":
        if state["work"] == "absent":
            return lead("down")
        return lead("rest") if state["work"] in REST else gig("work")
    if kind == "work-then-lead":
        if state["work"] in REST:
            return lead(last)
        if after_answer and stuck(rules, main) and (last + "-busy") in actions:
            return lead(last + "-busy")  # 답을 받은 긱이 일하지만 리드 단계 없이는 더 낼 단계가 없다 — 쉬면 연다(--wait)
        return gig("work")
    if kind == "review":
        if state["review"] == "absent":
            return lead("review-gone")
        return lead("review-rest") if state["review"] in REST else gig("review")
    if kind == "lead-resume":
        if state["review"] != "absent":
            return gig("review") if working("review") else lead(last)
        return gig("work") if working("work") else lead(last)
    if kind == "verify":
        seen = view.get("verify") or {}
        if seen.get("state") == "failed" and view.get("fix_sent"):
            # 실패를 보고 리드가 작업 긱에게 고치라고 보냈다 — 긱이 고칠 차례(다음 커밋까지 리드 턴 끝을 막지 않는다)
            if state["work"] == "absent":
                return lead("down")
            return lead("rest") if state["work"] in REST else gig("work")
        if seen.get("state") in ("passed", "failed", "dead"):
            return lead("verify-" + seen["state"])
        return dict(out, turn="verify")
    if kind == "lead":
        if working("work"):
            return gig("work")  # check·merge 는 작업 긱이 쉬어야 돈다 — 일이 끝나길 기다린다
        if last == "pass" and view.get("pass_stale") and "pass-stale" in actions:
            return lead("pass-stale")  # 바탕이 바뀌어(merge 안의 리베이스 등) pass 가 본 코드 트리가 아니다
        return lead(last if last in actions else "rest")
    return out  # none(merge 뒤)


def turn_of(rules, gig, home_dir, lead_worktree=None, current=None, ending=None):
    """흐름 하나의 차례 — 사실을 모아 judge 한 벌에 넘긴다. ending: 지금 턴을 끝내는 긱의 역할(긱 멈춤 훅). 리드 쪽은 None."""
    far = bool(gig.get("machine"))
    record = _record(rules, lead_worktree, gig) if lead_worktree else {}
    seat = lead_seat(record, home_dir) if lead_worktree else None
    got = far_facts(gig) if far else facts(rules, gig, gig_home(record, home_dir), lead_worktree)
    steps = got.get("steps") or []
    main = [c for c in steps if c["step"] not in flowrules.side(rules)]
    work, review = got.get("work") or "unknown", got.get("review") or "unknown"
    if ending == "work":
        work = "busy"
    elif ending == "review":
        review = "busy"
    last = main[-1] if main else None
    heard = [c for c in steps if c["step"] not in flowrules.records(rules)]  # 바탕 올리기 기록은 물음을 가리지 않는다
    newest = heard[-1] if heard else None
    asked = ({"sha": newest["sha"], "title": newest.get("title"), "time": newest["time"]}
             if newest and newest["step"] == "ask" else None)
    out = {"flow": gig["flow"], "lead": gig["lead"], "worktree": gig["worktree"], "branch": gig["branch"],
           "machine": gig.get("machine"), "facts_at": got.get("at") if far else None, "tip": got.get("tip"),
           "last": last["step"] if last else None, "last_time": steps[-1]["time"] if steps else None,
           "steps": [{"sha": c["sha"], "step": c["step"], "todos": c["todos"], "time": c["time"], "size": c.get("size")}
                     for c in steps],
           "size": sizes.final(steps), "upsized": sizes.kind(steps) == "upsized",
           "work": work, "review": review, "turn": "none", "action": None, "reason": None, "prompt": None,
           "stale_token": [], "rebase": got.get("rebase"), "verify": got.get("verify"), "paused": False,
           "asked": asked, "answered": False, "fix_sent": False, "transcript": got.get("transcript"),
           "waiting_for": got.get("waiting_for") or {"work": None, "review": None}, "lead_seat": seat,
           "batch_verify": (got.get("batch_verify") or {}) if far else None}
    if lead_worktree:
        # 지문 견주기는 리드 자리에서만 — 리드가 아닌 세션의 토큰과 견주면 멀쩡한 긱을 '옛 토큰'으로 본다
        out["stale_token"] = stale(rules, lead_worktree, gig, {"work": work, "review": review},
                                   current if seat is not False else None)
        # 리드가 그 ask 뒤 coding-job send 로 긱에게 글을 보냈다(긱 기록의 answered_ask = 그때의 마지막 ask 커밋) — 답한 ask 는
        # 없는 것처럼 보고 그 뒤는 마지막 단계와 긱 상태로 본다
        out["answered"] = bool(asked) and record.get("answered_ask") == asked["sha"]
        # 검증 실패 뒤 리드가 coding-job send 로 작업 긱에게 보냈다(긱 기록의 fix_sent = 그때의 마지막 check 커밋)
        out["fix_sent"] = bool(last) and last["step"] == "check" and record.get("fix_sent") == last["sha"]
    out["unreached"] = held_back(record, got.get("at")) if far else None
    got_turn = judge(rules, {"steps": steps, "work": work, "review": review, "rebase": got.get("rebase"),
                             "verify": out["verify"], "pass_stale": got.get("pass_stale"), "answered": out["answered"],
                             "fix_sent": out["fix_sent"], "paused": bool(record.get("paused")), "paused_at": paused_at(record),
                             "stale": bool(out["stale_token"]), "unreached": bool(out["unreached"]), "ending": ending})
    out["turn"], out["reason"], out["prompt"] = got_turn["turn"], got_turn["reason"], got_turn["prompt"]
    # 내려간 작업 긱을 다시 띄우면(coding-job resume) 볼 차례 — 같은 judge 에 pause 표시를 걷고 작업 긱을 쉼으로 넘긴다.
    # resume 이 긱에게 보낼 첫 글을 이것으로 고른다(물음을 기다림·이어 감·리드 차례)
    again = judge(rules, {"steps": steps, "work": "idle" if work == "absent" else work, "review": review,
                          "rebase": got.get("rebase"), "verify": out["verify"], "pass_stale": got.get("pass_stale"),
                          "answered": out["answered"], "fix_sent": out["fix_sent"], "paused": False, "stale": False})
    out["on_resume"] = {"turn": again["turn"], "reason": again["reason"]}
    out["paused"] = got_turn["reason"] == "paused"
    out["action"] = action_text(rules, got_turn, gig["flow"], out["verify"], out["unreached"])
    return out


def held_back(record, facts_at):
    """긱 기기에 닿지 못해 밀린 리드 명령(coding-job 이 흐름 기록에 남긴 unreached — reauth·pause)이 아직 살아 있으면 그 표시,
    아니면 None. 그 뒤에 그 기기의 사실(facts.json 의 at)이 새로 쓰였으면 기기가 돌아온 것이라 죽은 표시다(다시 요구한다).
    guard 는 그 기기에 닿지 않는다 — 기록의 시각만 견준다."""
    mark = record.get("unreached") if isinstance(record, dict) else None
    if not isinstance(mark, dict) or not isinstance(mark.get("time"), (int, float)):
        return None
    if isinstance(facts_at, (int, float)) and facts_at > mark["time"]:
        return None
    return mark


def action_text(rules, got, flow, verify=None, unreached=None):
    """judge 의 답(reason·then)을 리드가 할 일 글로. 이유가 없으면 None. unreached: 밀린 명령 표시(held_back)."""
    actions = rules["lead_actions"]
    if not got.get("reason") or got["reason"] not in actions:
        return None
    seen = verify or {}
    mark = unreached or {}
    values = {"flow": flow, "code": str(seen.get("exit_code")), "log": seen.get("log") or "",
              "command": str(mark.get("command") or "reauth"), "machine": str(mark.get("machine") or "")}
    text = flowrules.fill(actions[got["reason"]], **values)
    if got.get("then") and got["then"] in actions:
        text += " — 답한 뒤 리드 몫: " + flowrules.fill(actions[got["then"]], **values)
    return text


def turns(rules, lead_worktree, flow=None):
    home_dir = home()
    every = gigs_of(rules, lead_worktree)
    found = [g for g in every if flow in (None, g["flow"])]
    current = mother.current_fingerprint(home_dir) if found else None

    def turn(g):
        # 흐름마다 그 기록이 놓인 뿌리로 바꾼 규칙(긱 기록·검증 기록·기록 폴더가 모두 그 뿌리 아래)에 그 record 가 박은 검증에서
        # 뺄 경로(exclude — 코드 트리, 칸이 없는 옛 record 는 옛 정의)를 접는다
        return turn_of(flow_rules(rules, lead_worktree, g), g, home_dir, lead_worktree, current)

    out = left_out(rules, lead_worktree, in_batch(rules, lead_worktree, [turn(g) for g in found]), every)
    if not any(batchable(t) for t in out):
        return out
    # 흐름 하나만 물었어도(status·지켜보기) 묶음을 권할지는 같은 리드의 다른 흐름까지 세어야 한다 — 그때만 나머지를 판정한다
    rest = (left_out(rules, lead_worktree, in_batch(rules, lead_worktree, [turn(g) for g in every if g not in found]), every)
            if flow is not None else [])
    return batch_open(rules, lead_worktree, out, out + rest, every)


CHECK_NEXT = ("done", "pass-stale", "verify-dead")  # 혼자 가면 리드의 다음 할 일이 새 검증(coding-job check)인 까닭


def batchable(t):
    """묶음(coding-job batch open)에 들일 흐름인가 — 차례 한 줄(turn_of·in_batch 뒤)로 가리는 구성원 조건 한 벌(리드 턴 끝·status·
    지켜보기가 모두 turns 로 이것을 탄다). SKILL '묶음 검증' 의 구성원 조건(마지막 단계 done·check·pass, 작업 긱 쉼·리뷰 긱 없음,
    혼자 돌린 검증이 돌지 않음, pass 면 다시 검증해야 함, 다른 묶음에 없음) 가운데 혼자 가면 다음 할 일이 새 검증인 것: done 뒤
    (done), 혼자 검증이 죽은 check(verify-dead), 바탕이 바뀌어 무효가 된 pass(pass-stale). 혼자 검증이 끝나 통과·실패를 아는
    check(혼자 pass·고치기가 먼저)·도는 중·밖에 맡겨 알 수 없는 check(검증 기다림)·유효한 pass(혼자 merge)는 권하지 않는다.
    작업 경로 깨끗·끝 확인(inspect)·위험 흐름 하나는 batch open 이 본다."""
    return (t.get("turn") == "lead" and not t.get("batch") and t.get("last") in ("done", "check", "pass")
            and t.get("reason") in CHECK_NEXT and t.get("work") in REST and t.get("review") == "absent")


def _done_time(t):
    done = [s["time"] for s in t.get("steps") or [] if s["step"] == "done"]
    return (done[-1] if done else t.get("last_time") or "", t["flow"])


def _chunks(items, size):
    """size 상한을 지켜 고르게 나눈다(5개·size 4 → 3·2) — 차례는 그대로."""
    count = -(-len(items) // size)
    base, extra = divmod(len(items), count)
    out, at = [], 0
    for i in range(count):
        n = base + (1 if i < extra else 0)
        out.append(items[at:at + n])
        at += n
    return out


NEAR_END = ("run", "review", "fix")  # 끝 가까운 흐름의 마지막 단계 — 이 뒤는 fix(또는 곧바로) done 하나만 남는다


def _wait(rules, lead_worktree, lead, root, t, near, taken):
    """묶음에 들일 흐름이 t 하나뿐일 때 기다렸다 묶을까 — 설정 verify.batch.wait_seconds(batchrec.wait_of)가 0 보다 크고, 같은 리드·
    뿌리·리드 브랜치의 묶음 밖 다른 흐름이 끝 가까이(마지막 단계 NEAR_END — 시험·구현이 끝나 검토·반영만 남음, 멈춰 둔 흐름은 빼고)
    있고, 지금이 t 의 done 시각 + wait 앞이면 {batch, others, until, deadline}. 예측 없이 단계와 시각만 본다 — 시간이 넘으면 None
    (혼자 check). 이름은 batch open 과 같은 b-<흐름>."""
    others = sorted(o["flow"] for o in near if o["flow"] != t["flow"])
    if not others:
        return None
    seconds = batchrec.wait_of(rules, lead_worktree, lead, root)
    done = _done_time(t)[0]
    if not seconds or not isinstance(done, int):
        return None
    deadline = done + seconds
    if time.time() >= deadline:
        return None
    name, n = "b-" + t["flow"], 1
    while name in taken:
        n += 1
        name = "b-%s-%d" % (t["flow"], n)
    return {"batch": name, "others": others, "deadline": deadline,
            "until": datetime.datetime.fromtimestamp(deadline).strftime("%m-%d %H:%M")}


def batch_open(rules, lead_worktree, out, everyone, gigs):
    """설정 verify.batch 가 있고 묶음에 들일 흐름(batchable)이 같은 리드·기록 뿌리·리드 브랜치에 둘 이상이면, 그 흐름들의 할 일을
    흐름마다의 check 대신 coding-job batch open 한 줄로 바꾼다(lead_actions.batch-open — 들일 흐름 이름을 done 시각 차례로, size
    상한을 지켜 고르게 나눈 묶음마다 한 줄, batch_open 칸에 {batch, flows}). 하나만 남는 묶음·verify.batch 없음은 그대로 check.
    묶음 이름은 b-<맨 앞 흐름>(이미 있는 묶음·흐름 이름이면 -2, -3 …). out: 돌려줄 차례들, everyone: 셀 차례들(out 포함)."""
    actions = rules["lead_actions"]
    if "batch-open" not in actions:
        return out
    where = dict(((g["lead"], g["flow"]), g) for g in gigs)
    groups, near = {}, {}
    for t in everyone:
        gig = where.get((t["lead"], t["flow"]))
        if gig is None or t.get("batch"):
            continue
        ready = batchable(t)
        if not ready and not (t.get("last") in NEAR_END and t.get("reason") != "paused"):
            continue
        root = gig.get("records")
        branch = _record(flow_rules(rules, lead_worktree, gig), lead_worktree, gig).get("lead_branch")
        (groups if ready else near).setdefault((t["lead"], root, branch), []).append(t)
    told, wait = {}, {}
    for (lead, root, branch), group in sorted(groups.items(), key=lambda kv: tuple(str(k) for k in kv[0])):
        size = batchrec.size_of(rules, lead_worktree, lead, root)
        if size is None:
            continue
        taken = set(batchrec.names(lead_worktree, lead)) | set(g["flow"] for g in gigs if g["lead"] == lead)
        if len(group) == 1:
            got = _wait(rules, lead_worktree, lead, root, group[0], near.get((lead, root, branch)) or [], taken)
            if got:
                wait[(lead, group[0]["flow"])] = got
            continue
        for chunk in _chunks(sorted(group, key=_done_time), size):
            if len(chunk) < 2:
                continue
            flows = [t["flow"] for t in chunk]
            name, n = "b-" + flows[0], 1
            while name in taken:
                n += 1
                name = "b-%s-%d" % (flows[0], n)
            taken.add(name)
            for f in flows:
                told[(lead, f)] = {"batch": name, "flows": flows}
    for t in out:
        got = wait.get((t["lead"], t["flow"]))
        if got and "batch-wait" in actions:
            t["turn"], t["reason"], t["batch_wait"] = "none", "batch-wait", got
            t["action"] = flowrules.fill(actions["batch-wait"], flow=t["flow"], batch=got["batch"],
                                         others=" ".join(got["others"]), until=got["until"])
            continue
        got = told.get((t["lead"], t["flow"]))
        if got:
            t["batch_open"] = got
            t["action"] = flowrules.fill(actions["batch-open"], batch=got["batch"], flows=" ".join(got["flows"]),
                                         count=str(len(got["flows"])))
    return out


def left_out(rules, lead_worktree, found, gigs):
    """묶음에 쌓다 부딪혀 빠진 흐름(리드 쪽 긱 기록의 빠짐 표시 batch_left — coding-job batch 가 남기고 구성원이 되면 걷는다)의
    리드 차례 글을 할 일이 분명한 두 길로 바꾼다 — 혼자 가면 다음 할 일이 새 검증인 흐름(리드 차례·묶음 밖·까닭 CHECK_NEXT)만.
    - 넘기지 않았거나(handed 거짓) 넘겼다 되돌렸으면(긱 머리가 표시의 머리 그대로 — --abort) batch-left: "긱에게 넘기려면 …
      / 혼자 합치려면 …". 넘기지 않았는데 긱 머리가 달라졌으면(빠진 뒤 긱이 더 일함) 표시는 낡았다 — 그대로 둔다.
    - 넘겼고 긱 머리가 달라졌으면(긱이 묶음 머리 위로 풂) batch-readd: 같은 묶음에 다시 넣기.
    그 묶음이 아직 검증을 띄우기 전(마지막 단계가 구성)이면 batch add 길(열쇠 그대로), 아니면 '-later' 열쇠(혼자 rebase 뒤 다음
    묶음·혼자 check). 넘긴 리베이스가 진행 중인 동안은 judge 의 rebase 판정(긱이 일하면 긱 차례)이 먼저라 여기 오지 않는다.
    이 까닭은 CHECK_NEXT 가 아니라 batch open 을 다시 권하지 않는다(같은 쌓기에 또 부딪힌다)."""
    actions = rules["lead_actions"]
    if "batch-left" not in actions:
        return found
    where = dict(((g["lead"], g["flow"]), g) for g in gigs)
    for t in found:
        if t.get("turn") != "lead" or t.get("batch") or t.get("reason") not in CHECK_NEXT:
            continue
        gig = where.get((t["lead"], t["flow"]))
        if gig is None:
            continue
        mark = _record(flow_rules(rules, lead_worktree, gig), lead_worktree, gig).get("batch_left")
        if not isinstance(mark, dict) or not mark.get("batch") or not mark.get("head"):
            continue
        moved = t.get("tip") != mark["head"]
        if moved and not mark.get("handed"):
            continue
        got = batchrec.read(lead_worktree, t["lead"], mark["batch"])
        open_ = got is not None and got["last"] in batchrec.SHAPE
        key = ("batch-readd" if moved else "batch-left") + ("" if open_ else "-later")
        t["reason"] = key
        t["batch_left"] = mark
        t["action"] = flowrules.fill(actions[key], flow=t["flow"], batch=mark["batch"])
    return found


def in_batch(rules, lead_worktree, found):
    """묶음(coding-job batch — 묶음 가지 batch/<리드>/<묶음>)에 든 흐름은 리드 차례(done 뒤 check, check 뒤 검증 기다림·pass,
    pass 뒤 merge)가 아니다 —
    할 일은 묶음 명령이고 리드 턴 끝은 묶음 줄(batch_lines)이 묻는다. 그런 흐름은 turn none·reason batch·batch 칸(묶음 이름).
    묶음 가지가 없으면 리드마다 git 한 번."""
    taken = {}
    for lead in sorted(set(t["lead"] for t in found)):
        taken.update(((lead, f), b) for f, b in batchrec.members(lead_worktree, lead).items())
    for t in found:
        batch = taken.get((t["lead"], t["flow"]))
        if batch is None:
            continue
        t["batch"] = batch
        if t["turn"] in ("lead", "verify") and t["last"] in ("done", "check", "pass"):  # check: 혼자 맡긴·돌린 검증 차례도
            t["turn"], t["reason"] = "none", "batch"
            t["action"] = flowrules.fill(rules["lead_actions"]["batch-member"], flow=t["flow"], batch=batch)
    return found


def batch_lines(rules, lead_worktree, found):
    """리드 차례인 묶음의 할 일 줄들 — 마지막 단계가 구성(open·add·split·drop·restack)이면 check, check 면 자리마다 흐름이 직접 돌린
    검증 기록(verify.run 길 — 밖에 맡긴 길은 기록이 없어 기다림)이 모두 통과면 pass·실패면 batch-failed·죽음이면 batch-dead, pass 면 merge,
    merge(합치다 멈춤)면 다시 merge. 검증 기록 자리는 자리 흐름의 뿌리(flow_rules) — 그 흐름이 다른 기기면 기록은 그 기기에 있어
    coding-job 이 그 기기에서 읽어 facts.json 에 둔 batch_verify 칸(batch status 와 같은 판정, 없으면 모름)."""
    actions = rules["lead_actions"]
    gigs = dict(((t["lead"], t["flow"]), t) for t in found)
    out = []
    for lead in sorted(set(t["lead"] for t in found)):
        for batch in batchrec.names(lead_worktree, lead):
            got = batchrec.read(lead_worktree, lead, batch)
            if got is None or not got["members"]:
                continue
            key = None
            if got["last"] in batchrec.SHAPE:
                key = "batch-check"
            elif got["last"] in ("pass", "merge"):
                key = "batch-merge"
            else:
                seen = [slot_state(rules, lead_worktree, gigs.get((lead, s["flow"])), s["tree"])
                        for s in batchrec.slots(batchrec.latest(got, "check"))]
                if seen and all(v == "passed" for v in seen):
                    key = "batch-pass"
                elif "failed" in seen:
                    key = "batch-failed"
                elif "dead" in seen:
                    key = "batch-dead"
            if key:
                out.append("묶음 %s: %s" % (batch, flowrules.fill(actions[key], batch=batch, flow=got["members"][-1]["flow"])))
    return out


def slot_state(rules, lead_worktree, gig, tree):
    """묶음 검증 자리 하나의 검증 기록 상태. 다른 기기 흐름이면 facts.json 의 batch_verify(그 기기에서 읽은 것), 아니면 리드
    작업 경로 아래 그 흐름 뿌리의 기록."""
    if gig and gig.get("machine"):
        return (gig.get("batch_verify") or {}).get(tree, "unknown")
    where = flow_rules(rules, lead_worktree, gig) if gig else rules
    return verifyrec.state(where, lead_worktree, tree)["state"]


def flow_rules(rules, lead_worktree, gig):
    """그 흐름의 규칙 — record 의 뿌리와 검증에서 뺄 경로(coding-job 의 Flow 와 같은 값)."""
    rooted = records.rooted(rules, gig.get("records"))
    found = _record(rooted, lead_worktree, gig).get("exclude")
    return records.rooted(rules, gig.get("records"), found if isinstance(found, list) else None)


def last_line(message):
    lines = [l.strip() for l in (message or "").splitlines() if l.strip()]
    return lines[-1] if lines else ""


def _content(entry):
    content = (entry.get("message") or {}).get("content")
    if isinstance(content, list):
        return content
    return [{"type": "text", "text": content}] if content else []


def sent_this_turn(transcript):
    """이번 턴(마지막 사람 글 뒤)에 SendMessage 를 썼나. 기록을 못 읽으면 None."""
    try:
        with open(transcript, encoding="utf-8") as f:
            entries = [json.loads(l) for l in f if l.strip()]
    except (OSError, ValueError, TypeError):
        return None
    sent = False
    for entry in entries:
        if entry.get("type") == "user":
            items = [i for i in _content(entry) if isinstance(i, dict)]
            if items and all(i.get("type") != "tool_result" for i in items):
                sent = False
        elif entry.get("type") == "assistant":
            for item in _content(entry):
                if isinstance(item, dict) and item.get("type") == "tool_use" and item.get("name") == "SendMessage":
                    sent = True
    return sent


def told_lead(payload):
    if not re.match(r"^대기:\s*리드", last_line(payload.get("last_assistant_message"))):
        return False
    sent = sent_this_turn(payload.get("transcript_path"))
    return sent is None or sent


def gig_block(rules, role, view, todos):
    """긱 멈춤 판정의 몸통 — None 이면 받는다, 아니면 막는 까닭의 종류("rebase"·"review"·"work"). view 는 judge 의 것(ending 은
    여기서 role 로 둔다), todos(): plan.md 에 할 일이 있나(설계를 끝냈나) — 필요할 때만 부른다."""
    steps = view.get("steps") or []
    rules = sizes.sized(rules, steps)
    heard = [c["step"] for c in steps if c["step"] not in flowrules.records(rules)]
    if heard and heard[-1] == "ask":
        return None  # 막혀서 물었다 — 리드 쪽 지켜보기가 알리고 리드가 coding-job send 로 답한다
    if judge(rules, dict(view, ending=role))["turn"] != role:
        return None  # 차례 판정 한 벌이 이 긱의 차례가 아니라고 한다(리드 차례·검증 기다림·끝) — 할 단계가 없다
    if role == "work" and view.get("rebase"):
        return "rebase"
    if role == "review":
        return "review"
    main = flowrules.main_steps(rules, [c["step"] for c in steps])
    if main and step_kind(rules, main) == "work-then-lead" and todos():
        return None  # 설계를 끝내 검토를 기다린다
    return "work"


def gig_reason(rules, role, gig, payload):
    if told_lead(payload):
        return None
    got = facts(rules, gig, home())  # 긱 멈춤 훅 — 긱 자신의 세션에서 돈다(환경의 홈 = 긱의 홈)
    found = got.get("steps") or []
    view = {"steps": found, "work": got.get("work"), "review": got.get("review"), "rebase": got.get("rebase"),
            "verify": got.get("verify"), "pass_stale": got.get("pass_stale")}
    kind = gig_block(rules, role, view, lambda: flowrules.todos(rules, gig["worktree"], gig["folder"]))
    if kind is None:
        return None
    ask = ("흐름 기록 폴더의 %s 에 묻는 글을 덧붙여 '%s ask: <한 줄>' 로 커밋하고 멈춘다(리드에게 직접 보내지 않는다)"
           % (os.path.join(gig["folder"], (rules.get("asks") or {}).get("file") or "asks.md"), gig["flow"]))
    if kind == "rebase":
        return ("리베이스가 진행 중이다 — 부딪힌 파일을 풀고 git add 뒤 GIT_EDITOR=true git rebase --continue 로 끝까지 가서 "
                "'%s rebase: …' 기록을 남기거나, 풀 수 없으면 git rebase --abort 한 뒤 %s" % (gig["flow"], ask))
    seen = flowrules.main_steps(rules, [c["step"] for c in found])
    last = seen[-1] if seen else None
    if role == "review":
        report = os.path.join(gig["folder"], "plan-review.md")
        left = [l[3:] for l in flowrules.git(gig["worktree"], "status", "--porcelain", "--untracked-files=all").stdout.splitlines()
                if l.strip() and l[3:].strip('"') not in (report, os.path.join(gig["folder"], (rules.get("asks") or {}).get("file") or "asks.md"))]
        if left:
            # 작업 경로에 남은 다른 파일이 plan-review 커밋을 막는다 — 리뷰 긱이 지우거나 옮기지 않고(stash 도 막힘) 묻는 길로 리드에게
            # 올린다. 묻는 글 파일만 올린 ask 커밋은 남은 파일로 막히지 않는다(커밋 훅) — 그래서 두 훅이 서로 막지 않는다.
            return ("리뷰 긱은 plan-review 커밋을 남기기 전에는 멈추지 않는다 — 작업 경로에 남은 변경(%s)이 plan-review 커밋을 "
                    "막으면 지우거나 옮기지 말고 그 파일들을 적어 %s" % (", ".join(left), ask.replace(
                        "에 묻는 글을 덧붙여", "에 묻는 글을 덧붙여 그 파일만 git add 하고")))
        return "리뷰 긱은 plan-review 커밋을 남기기 전에는 멈추지 않는다 — 막혔으면 " + ask
    return ("작업 긱은 설계를 끝내 검토를 기다리거나(plan 커밋·할 일 있음), done 이거나, 막혀서 물었을 때만 멈춘다"
            "(지금 마지막 단계: %s) — 이어 가거나, 막혔으면 %s" % (last or "없음", ask))


def lead_check(rules, cwd):
    """리드 턴 끝의 (막는 까닭 또는 None, 알릴 글 또는 None). 알릴 글: 막지 않는 흐름 가운데 긱 기기에 닿지 못해 리드 명령이
    밀린 것(까닭 unreached) — 무엇이 밀렸는지와 기기가 돌아오면 부를 명령."""
    root = flowrules.top(cwd)
    if root is None:
        return None, None
    found = turns(rules, root)
    lines = []
    for t in found:
        if t["turn"] != "lead":
            continue
        # 묶음을 권하는 흐름들은 같은 batch open 한 줄 — 한 번만
        line = ("%s: %s" % ("·".join(t["batch_open"]["flows"]), t["action"]) if t.get("batch_open")
                else "%s: %s" % (t["flow"], t["action"]))
        if line not in lines:
            lines.append(line)
    lines += batch_lines(rules, root, found)
    held = ["%s: %s" % (t["flow"], t["action"]) for t in found if t["reason"] == "unreached" and t["action"]]
    note = ("긱 기기에 닿지 못해 밀린 리드 명령이 있다 — " + " / ".join(held)) if held else None
    return ("리드 차례인 흐름이 있다 — " + " / ".join(lines)) if lines else None, note


def released(cwd, role, reason, active):
    """같은 까닭이 잇따라 몇 번째인지 적는다. 세 번 막은 뒤(네 번째)면 True — 풀어 준다."""
    done = flowrules.git(cwd, "rev-parse", "--absolute-git-dir")
    if done.returncode != 0:
        return False
    path = os.path.join(done.stdout.strip(), "tools-stop-%s.json" % role)
    try:
        with open(path, encoding="utf-8") as f:
            prev = json.load(f)
    except (OSError, ValueError):
        prev = {}
    if reason is None:
        if os.path.exists(path):
            os.remove(path)
        return False
    count = prev.get("count", 0) + 1 if (active and prev.get("key") == reason) else 1
    if count > LIMIT:
        os.remove(path)
        return True
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"key": reason, "count": count}, f, ensure_ascii=False)
    return False
