"""coding-job 명령이 하는 일. 아래 다섯(gig·review·inspect·merge·guard)은 packages.call 로만 부른다."""
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time

from coding_job.libs import changes, design, narrow as narrowing, packages, place, requirements, reuse, rewrites, watch
from libs import batchrec, bundle, codetree, flowlog, records, sock, tuning, verifyrec
from libs.at import LOCAL, Unreached
from libs.errors import Stop

PACKAGE_DIR = place.PACKAGE_DIR
REST = ("idle", "waiting", "absent")
SUBAGENT_LINE = ("하위 에이전트는 역할 표의 subagent_type 과 그 model 로만 띄운다 — 리뷰어는 subagent_type: reviewer·model: opus, "
                 "시험 돌리기·결과 정리는 runner·sonnet, 찾기는 finder·sonnet. 표 밖 역할·다른 model 은 훅이 막는다.\n")
REBASE_LINE = ("리드가 바탕을 올리다(coding-job rebase·merge) 부딪히면 충돌 풀기를 맡긴다 — 그때만 git rebase --continue·--abort 를 쓴다. "
               "스스로 리베이스를 시작하지 않는다.\n")


def _now():
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def _render(path, **values):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    for key, value in values.items():
        text = text.replace("{%s}" % key, value)
    return text


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def code_dir(fl):
    """긱이 있는 기기의 coding-job 패키지 자리(같은 기기면 이 자리, 다른 기기면 그 기기의 모음 폴더 안)."""
    return PACKAGE_DIR if fl.at.local else os.path.join(fl.at.plugin, "src", "scripts", "coding_job")


def rules_at(fl):
    """긱이 있는 기기의 규칙 파일 자리(그 기기에서 부르는 guard·inspect 에 넘긴다)."""
    return place.RULES if fl.at.local else os.path.join(fl.at.plugin, "src", "rules", "coding-job.json")


def _values(fl):
    code = code_dir(fl)
    return {"flow": fl.name, "lead": fl.lead, "worktree": fl.worktree, "branch": fl.branch, "folder": fl.folder,
            "flow_main": os.path.join(code, "main.py"), "templates": os.path.join(code, "templates")}


def _home():
    found = os.environ.get("CLAUDE_CONFIG_DIR")
    return os.path.realpath(found or os.path.join(os.environ.get("HOME", "/"), ".claude"))


def gig_settings(fl, role, home, model, trusted=(), small_forbid=None):
    """긱에 --settings 로 얹는 설정 — 모델(실행 줄의 --model 과 겹쳐 건다)·금지 목록·긱용 훅(플러그인 설치 없이 걸린다).
    trusted(설정 gig.trusted_scripts)는 작업 긱에만 — 훅 인자 --trusted 로 넘기고(리드 작업 경로의 그 파일 지문도 — trusted_words),
    그 파일을 고치는 Edit 를 금지 목록에 더한다. small_forbid(설정 size.small_forbid, 칸이 없으면 None)는 작업 긱의 pre-tool 훅
    인자 --small-forbid(JSON 배열)로 — None 이면 싣지 않아 guard 가 규칙 기본값을 쓴다. 흐름을 열 때·긱을 다시 띄울 때(resume·
    reauth·lead-start·move) 이것으로 다시 만든다."""
    trusted = list(trusted) if role == "work" else []
    guard = packages.entry("guard") if fl.at.local else fl.at.entry("guard")
    deny = ["Edit(/%s/**)" % fl.root, "Edit(/%s/**)" % home]
    if role == "work":
        deny += ["Edit(/%s)" % os.path.join(fl.worktree, fl.folder, "requirements.md"),
                 "Edit(/%s)" % os.path.join(fl.worktree, fl.folder, "plan-review.md")]
        deny += ["Edit(/%s)" % os.path.join(fl.worktree, rel) for rel in trusted]
    deny += ["Bash(git %s:*)" % c for c in ("push", "merge", "pull", "reset --hard", "switch",  # 금지 목록 데이터
                                            "branch -D", "branch -d", "worktree add", "worktree remove")]  # 금지 목록 데이터
    if role == "work":
        # 흐름이 건 리베이스의 충돌은 작업 긱이 푼다(--continue·--abort·checkout --ours|--theirs) — 접두어 금지 목록으로는 가를 수
        # 없어 시작하는 꼴만 여기서 막고 나머지는 훅(guard)이 표지를 보고 판정한다.
        deny += ["Bash(git %s:*)" % c for c in ("rebase --skip", "rebase -i", "rebase --interactive", "rebase --onto",  # 금지 목록 데이터
                                                "checkout -b", "checkout -B", "checkout --orphan", "checkout --detach")]  # 금지 목록 데이터
    else:
        deny += ["Bash(git %s:*)" % c for c in ("rebase", "checkout")]  # 금지 목록 데이터

    words = trusted_words(fl, trusted)

    # 기록 뿌리(libs/records.py)가 기본이 아니면 긱 훅 인자 --records 와 긱 세션 환경(긱 쪽 coding-job 명령)에 박는다 — 긱은
    # 세팅을 읽지 않는다(다른 기기의 긱은 그 기기 세팅이 다를 수 있다). 기본이면 지금 그대로(옛 판 guard 와도 맞는다)
    moved = moved_root(fl)
    rooted_arg = " --records %s" % _q(moved) if moved else ""

    # 띄울 때의 표지 — 이 세션이 맡은 긱 작업 경로(긱이 있는 기기의 자리). guard 는 긱을 cwd 가 아니라 이것으로 정한다(세션이
    # 못 바꾼다: 훅 줄은 띄울 때 --settings 로 얹은 것). 다른 기기의 guard 가 이 인자를 모르는 옛 판이면 싣지 않는다(실으면 인자
    # 오류로 턴 끝 훅까지 늘 막혀 긱이 멈추지 못한다) — 그 긱은 옛 판정(시작한 자리·cwd)으로 돈다
    anchor_arg = " --gig-worktree %s" % _q(fl.worktree) if knows_anchor(fl, guard) else ""

    def hook(command):
        extra = "".join(" --trusted %s" % _q(word) for word in words) if command == "pre-tool" else ""
        if command == "pre-tool" and role == "work" and small_forbid is not None:
            extra += " --small-forbid %s" % _q(json.dumps(small_forbid, ensure_ascii=False))
        return {"type": "command", "command": "%s %s %s --role %s --rules %s%s%s%s" % (
            _q(fl.at.python()), _q(guard), command, role, _q(rules_at(fl)), anchor_arg, rooted_arg, extra)}

    out = {"model": model, "crossSessionInbound": "accept", "permissions": {"defaultMode": "bypassPermissions", "deny": deny},
           "hooks": {"PreToolUse": [{"matcher": "Bash|Edit|Write|MultiEdit|NotebookEdit|AskUserQuestion|Agent|Task",
                                     "hooks": [hook("pre-tool")]}],
                     "Stop": [{"hooks": [hook("stop")]}]}}
    if moved:
        out["env"] = records.gig_env(moved)
    return out


ANCHOR_FLAG = "--gig-worktree"


def knows_anchor(fl, guard):
    """긱이 있는 기기의 guard 가 띄울 때의 표지(--gig-worktree)를 받는가. 같은 기기면 이 모음의 guard(받는다). 다른 기기면 그
    기기의 guard stop --help 에 그 인자가 있는지 본다 — 없거나 못 물으면 싣지 않고 notices 에 한 줄."""
    if fl.at.local:
        return True
    done = fl.at.run([fl.at.python(), guard, "stop", "--help"])
    if done.returncode == 0 and ANCHOR_FLAG in (done.stdout or ""):
        return True
    notice("%s 의 guard 가 긱 표지(%s)를 모르는 옛 판이라 싣지 않았다 — 그 긱은 cwd 로 긱을 가린다(작업 경로 밖·안쪽 저장소로 "
           "옮기면 울타리가 꺼진다). 그 기기의 모음을 올린 뒤 `coding-job pause`·`resume` 으로 다시 띄운다"
           % (fl.machine or "그 기기", ANCHOR_FLAG))
    return False


def moved_root(fl):
    """흐름의 기록 뿌리가 기본이 아니면 그 뿌리(guard 명령·긱 훅의 --records, 긱 환경), 기본이면 None — 지금 그대로."""
    return fl.records_root if fl.records_root != records.default(fl.rules) else None


def trusted_words(fl, trusted):
    """작업 긱 훅의 --trusted 낱말들 — 상대 경로마다 맨 경로와, 리드 작업 경로(이 기기)의 그 파일 지문 낱말 '<경로>#sha256=<hex>'.
    긱 울타리는 긱 작업 경로 사본의 지문이 이것과 같을 때만 믿는다(다른 기기의 긱에는 리드 작업 경로가 없다 — 같은 기기도 같은 길).
    맨 경로를 같이 두는 까닭: 지문 낱말을 모르는 옛 판 guard(다른 기기의 모음은 판이 다를 수 있다)는 그것을 없는 파일로 보고 옛
    판정으로 돈다. 리드 쪽 파일을 못 읽으면 지문 없이 두고 notices 에 한 줄(긱은 그 스크립트를 믿지 못한다)."""
    words = []
    for rel in trusted:
        words.append(rel)
        try:
            with open(os.path.join(fl.lead_worktree, rel), "rb") as f:
                digest = hashlib.sha256(f.read()).hexdigest()
        except OSError as error:
            notice("믿는 스크립트 %s 를 리드 작업 경로에서 읽지 못해 지문을 싣지 못했다(%s) — 긱 울타리는 그것을 믿지 않는다"
                   % (rel, error.strerror or error))
            continue
        words.append("%s#sha256=%s" % (rel, digest))
    return words


def _q(text):
    import shlex
    return shlex.quote(text)


NOTICES = []  # 이 명령이 알릴 안내 — 결과 JSON 의 notices 칸으로 나간다(stderr 에는 멈춤 오류만)


def notice(text):
    """안내 한 줄을 결과의 notices 칸에 담는다(같은 글은 한 번). 기계가 읽는 출력을 깨지 않게 stderr 에 쓰지 않는다."""
    if text not in NOTICES:
        NOTICES.append(text)


LEAD = []  # 이 명령을 부른 리드 [(리드 작업 경로, 리드 이름)] — 리드 명령만 정한다(긱이 부르는 명령은 비워 둔다)


def lead_seen(root, lead):
    """이 명령이 리드 명령임을 적는다 — 결과를 낼 때 그 리드에게 판이 바뀐 것을 알릴지 본다(version_notice)."""
    LEAD[:] = [(root, lead)]


REACHED = {}  # 이 명령 안에서 물은 닿는 법(기기 → 결과) — 명령이 끝나면 버린다(어디에도 적지 않는다)


def attach(fl, record, branch=None, timeout=None):
    """긱 기록에 기기 칸이 있으면(다른 기기의 긱) 세션 환경의 닿는 법 명령에 물어 그 기기의 자리·실행 앞머리를 fl 에 건다.
    branch 를 주면 그 가지(리드 브랜치)를 그 기기로 다시 보내게 한다. 기기 칸이 없으면(이 기능 전에 연 흐름도) 같은 기기.
    timeout(초): 닿는 법 명령의 한계(넘으면 Unreached — place.reach)."""
    machine = (record or {}).get("machine")
    if not machine:
        return fl
    if branch or machine not in REACHED:
        REACHED[machine] = reached(place.reach(machine, branch, cwd=fl.lead_worktree, timeout=timeout))
    return fl.far(machine, REACHED[machine])


def reached(got):
    """닿는 법 명령의 결과 — 그 알림(notices, 예: 그 기기의 모음이 우리가 보낸 사본이 아님)을 이 명령의 notices 로 옮긴다."""
    for text in got.get("notices") or []:
        notice(text)
    return got


def not_member(fl):
    """묶음(coding-job batch)에 든 흐름은 혼자 check·pass·rebase·merge 하지 않는다 — 묶음 가지가 없으면 git 한 번."""
    batch = batchrec.member_of(fl.lead_worktree, fl.lead, fl.name)
    if batch is not None:
        raise Stop("흐름 '%s' 은 묶음 '%s' 의 구성원이다 — 묶음으로 가거나(coding-job batch status %s) 먼저 "
                   "`coding-job batch drop %s %s` 로 뺀다" % (fl.name, batch, batch, batch, fl.name))


def _lead_flow(name, lead):
    fl = place.find_flow(name, lead)
    lead_seen(fl.lead_worktree, fl.lead)
    attach(fl, fl.record())
    return fl


UNREACHED_LINE = ("긱 기기(%s)에 닿지 못해 `coding-job %s %s` 가 밀렸다 — 리드 턴 끝을 막지 않고 흐름 기록(unreached)에 남겼다. "
                  "기기가 돌아오면(지켜보기·status 가 다시 닿으면 턴 끝 훅이 다시 요구한다) `coding-job %s %s`")


def _reaching(name, lead, command, body):
    """긱 기기에 닿아야 하는 리드 명령(reauth·pause)의 감싸개 — 흐름을 찾아 다른 기기면 짧은 한계
    (CODING_TOOLS_CODING_JOB_REACH_SECONDS)로 닿는 법을 묻고 그 기기에 닿는지 본 뒤 body(fl)를 부른다. 그 기기에 닿지 못하면
    (Unreached — 한계 넘음·연결 시간 초과·거부 등, 몸통 도중도) 흐름 기록에 밀린 명령(unreached)을 남기고 알림 한 줄과 함께
    멈춘다(결과 unreached: true) — guard 가 그 표시를 보고 계정 어긋남으로 리드 턴 끝을 막지 않는다(그 기기의 사실이 그 뒤에
    새로 쓰이면 다시 막는다). 닿지 못함이 아닌 실패와 성공은 앞서 남은 표시를 걷는다(그 실패는 리드가 봐야 한다)."""
    fl = place.find_flow(name, lead)
    lead_seen(fl.lead_worktree, fl.lead)
    record = fl.record()
    machine = (record or {}).get("machine")
    limit = tuning.seconds("CODING_TOOLS_CODING_JOB_REACH_SECONDS")
    try:
        attach(fl, record, timeout=limit)
        fl.at.need_reach(limit)
        got = body(fl)
    except Unreached as error:
        if not machine:
            raise
        raise _unreached(fl, machine, command, error)
    except Stop:
        _reached_again(fl)
        raise
    _reached_again(fl)
    return got


def _unreached(fl, machine, command, error):
    """닿지 못한 명령을 흐름 기록에 남기고(unreached — at·time·machine·command·error) 알린 뒤 던질 Stop."""
    record = fl.record()
    if record is not None:
        record["unreached"] = {"at": _now(), "time": time.time(), "machine": machine, "command": command,
                               "error": str(error)[:300]}
        fl.save(record)
    text = UNREACHED_LINE % (machine, command, fl.name, command, fl.name)
    notice(text)
    return Stop("%s — %s" % (error, text), result={"flow": fl.name, "unreached": True, "machine": machine,
                                                   "command": command})


def _reached_again(fl):
    """앞서 남은 밀린 명령 표시(unreached)를 걷는다 — 이번에는 그 기기에 닿았거나 닿지 못함이 아닌 까닭으로 끝났다."""
    record = fl.record()
    if record is not None and record.pop("unreached", None) is not None:
        fl.save(record)


def keep_watch(fl, waiting=False):
    """지켜보기 프로세스가 없으면 붙인다(이 기능 전에 연 흐름에도 — 그 흐름을 대상으로 한 리드 명령이 불릴 때). 못 붙여도 명령은
    그대로 가고 notices 에 한 줄. waiting: 리드가 기다릴 일(검증·리뷰 긱)을 건 명령 — pause 인 흐름에도 붙인다(watch.ensure).
    그 앞에 흐름 기록의 리드 에이전트 칸을 지금 세션의 것으로 맞춘다(claim_lead — 바꿨으면 살아 있던 지켜보기를 다시 띄운다)."""
    try:
        if claim_lead(fl) and watch.watching(fl):
            watch.stop(fl)  # 옛 지켜보기(옛 판의 코드일 수 있다)를 내리고 새로 — 살아 있었으니 기다릴 일이 있었다
            waiting = True
        watch.ensure(fl, waiting)
    except (Stop, OSError, ValueError) as error:
        notice("흐름 '%s' 의 지켜보기 프로세스를 붙이지 못했다(%s) — `coding-job status` 로 차례를 본다" % (fl.name, error))


CLAIMED = ("흐름 '%s' 의 리드를 에이전트 %s 로 찾는다(흐름의 리드 이름 %s%s) — 지켜보기 알림이 %s")


def claim_lead(fl):
    """리드 자리에서 부른 리드 명령·리드 시작 훅이 흐름 기록의 lead_agent(리드 에이전트 이름)·lead_send(보내는 법 명령 줄)를 지금
    세션 환경의 것(STUDIO_AGENT·STUDIO_SEND)으로 맞춘다. 리드 자리 = 흐름 기록의 리드 홈과 같은 홈(outside_seat 와 같은 판정)에서
    리드 작업 경로로 부름 — 같은 홈·같은 작업 경로에는 그 리드 하나만 돈다. 흐름의 리드 이름(기록 자리·가지 이름의 열쇠)은 바꾸지
    않는다 — 손 세션으로 연 흐름을 그 세션을 에이전트로 다시 띄운 뒤에도 따라가게 하는 칸이다. 환경에 에이전트 이름이 없으면(손
    세션) 아무것도 안 한다. 돌려주는 것: 안 바꿨으면 None, 바꿨으면 "same"(흐름의 리드 이름 그대로인 에이전트 — 조용히) 또는
    "moved"(다른 이름의 에이전트로 — notices 에 한 줄)."""
    me = place.session_agent()
    if not me:
        return None
    record = fl.record()
    if not record or outside_seat(record):
        return None
    line = place.send_line()
    if record.get("lead_agent") == me and record.get("lead_send") == line:
        return None
    was = record.get("lead_agent")
    record["lead_agent"], record["lead_send"] = me, line
    fl.save(record)
    if me == (was or fl.lead):
        return "same"
    notice(CLAIMED % (fl.name, me, fl.lead, ", 전에는 에이전트 %s" % was if was else "",
                      "보내는 법 명령으로 그 이름에 간다" if line else "그 이름의 세션 등록으로 간다(보내는 법 명령 줄이 "
                      "없는 세션 — 다시 띄우면 생긴다)"))
    return "moved"


INBOUND = ("이 세션은 다른 프로세스의 글을 보류한다 — 알림이 승인 창으로 뜬다(홈 settings의 crossSessionInbound, %s) — "
           "지켜보기 알림이 바로 들어오게 하려면 그 칸을 \"accept\" 로")


def inbound_notice(home):
    """지켜보기가 알릴 리드 세션의 홈 settings.json 에 crossSessionInbound: "accept" 가 없으면 notices 에 한 줄(읽기만 — 고치지
    않는다). 그 칸이 없으면 다른 프로세스가 소켓에 쓴 글을 받는 세션이 보류한다(실측)."""
    path = os.path.join(home, "settings.json")
    try:
        with open(path, encoding="utf-8") as f:
            value = json.load(f).get("crossSessionInbound")
    except (OSError, ValueError, AttributeError):
        value = None
    if value != "accept":
        notice(INBOUND % path)


def version_notice():
    """리드 명령의 결과에 실을 '판이 바뀌었다' 알림 — 그 리드가 마지막에 본 coding-tools 판(.local/_seen/<리드>.json)과 지금 판이
    다르면 그 사이 바뀐 것(libs/changes.py). 실을 것이 없으면 None, 있으면 {text, root, path, version} — 부르는 쪽이
    결과를 낸 뒤 version_seen 으로 지금 판을 적는다(멈춤 결과에는 부르지 않는다)."""
    if not LEAD:
        return None
    root, lead = LEAD[0]
    new = changes.current()
    if new is None:
        return None
    r = lead_rules(root, lead)
    path = changes.seen_path(root, lead, r["local_root"])
    text = changes.notice_text(changes.read_seen(path), new, changes.load())
    if text is None:
        return None
    return {"text": text, "root": root, "path": path, "version": new, "rules": r}


def lead_rules(root, lead):
    """그 리드의 기록 뿌리를 따른 규칙(세팅 coding-tools.coding-job.records — 못 읽으면 기본 뿌리)."""
    r = place.rules()
    try:
        return records.rooted(r, records.root_for(r, root, lead))
    except Stop:
        return r


def version_seen(got):
    """알림을 실은 결과를 낸 뒤 지금 판을 본 것으로 적는다. 무시 목록에 못 올리거나 못 쓰면 그냥 지나간다 — 다음 명령에도
    알림이 나간다(명령은 멈추지 않는다)."""
    try:
        place.exclude_local(got["root"], got.get("rules") or place.rules())
    except (Stop, OSError, ValueError):
        return False
    return changes.write_seen(got["path"], got["version"])


def machine_scripts(root):
    """기기 자리의 믿는 스크립트(세팅 coding-tools.guard.trusted_scripts — guard 가 자기 칸을 읽어 거른 것). 긱 훅은 실행 때 같은 칸을
    스스로 읽으므로 이것은 첫 지시에 알릴 목록일 뿐이다. 못 읽거나 거른 낱말이 있으면 notices 에 한 줄."""
    try:
        got = packages.call("guard", "trusted-scripts", worktree=root)
    except (Stop, ValueError) as error:
        notice("기기 자리의 믿는 스크립트를 보지 못했다(%s)" % error)
        return []
    if got.get("error"):
        notice("세팅의 %s 를 읽지 못했다(%s) — 긱 훅은 기기 자리 스크립트를 믿지 않는다" % (got.get("section"), got["error"]))
    for bad in got.get("rejected") or ():
        notice("세팅의 %s 낱말 %r 은 믿지 않는다: %s" % (got.get("section"), bad.get("path"), bad.get("why")))
    return list(got.get("trusted_scripts") or [])


def trusted_line(project, machine):
    """첫 지시의 '감싸 돌려도 되는 스크립트' 줄(둘 다 없으면 빈 글)."""
    if not project and not machine:
        return ""
    where = []
    if project:
        where.append("저장소 안(설정 gig.trusted_scripts): %s" % ", ".join("`%s`" % r for r in project))
    if machine:
        where.append("기기 자리(세팅 coding-tools.guard.trusted_scripts): %s" % ", ".join("`%s`" % r for r in machine))
    return ("\n- 믿는 스크립트(실행하면 울타리가 안의 쓰기를 보지 않는다) — %s. "
            "프로젝트가 감싸 돌리라는 명령은 이것으로 돌리고 사본을 만들지 않는다. 감싼 명령(뒤 인자)은 그대로 판정하고, "
            "이 파일은 고치지 않는다(훅이 막는다)." % "; ".join(where))


def lead_hooks_notice(root):
    """리드 훅 둘(guard lead-stop·lead-pre-tool)은 기본 꺼짐이다. 하나라도 꺼져 있으면 notices 에 한 줄 — 누락을 막는 장치가
    꺼진 것이니 조용히 지나가지 않는다. 알리지 못해도 명령은 멈추지 않는다."""
    try:
        got = packages.call("guard", "lead-hooks", worktree=root)
    except (Stop, ValueError) as error:
        notice("리드 훅 스위치를 보지 못했다(%s) — 꺼진 것으로 보고 `coding-job status` 를 본다" % error)
        return
    off = [name for name in ("lead_stop", "lead_pre_tool") if not got.get(name)]
    if off:
        notice("리드 훅이 꺼져 있다(%s) — 리드 차례를 놓치지 않게 `coding-job status` 를 본다, "
               "켜려면 세팅의 %s.%s 를 true 로(guard config example, coding-job 스킬 '리드 훅 켜기')"
               % ("·".join(off), got.get("section") or "coding-tools.guard", "·".join(off)))


def stale_notice(t):
    """떠 있는 긱이 옛 토큰으로 돌면(guard turns 의 stale_token) notices 에 한 줄. 자동으로 갈아 끼우지는 않는다."""
    if t.get("stale_token"):
        notice("흐름 '%s' 의 긱(%s)이 옛 토큰으로 돌고 있다(마더 세션의 토큰이 바뀌었다) — "
               "`coding-job reauth %s`" % (t["flow"], "·".join(t["stale_token"]), t["flow"]))


def no_rebase(t, name):
    """긱 작업 경로에 리베이스가 진행 중이면 리드 명령은 멈춘다(긱이 푸는 중이거나, 못 풀고 멈춘 것)."""
    if t.get("rebase"):
        raise Stop("리베이스가 진행 중이다 — 긱이 푸는 중(%s). 긱이 --continue 로 끝내거나 --abort 한 뒤 다시 부른다 — "
                   "coding-job status %s" % ("흐름이 건 리베이스" if t["rebase"] == "flow" else "흐름이 걸지 않은 리베이스", name))


def probe(fl, record=None):
    """긱 쪽 사실(guard probe — 긱이 있는 기기에서). 다른 기기의 긱이면 리드 쪽 긱 기록 자리의 facts.json 에 둔다(guard turns 와
    리드 턴 끝 훅이 그것을 읽는다). 돌려주는 것: probe 결과."""
    record = record if record is not None else (fl.record() or {})
    sessions = ["%s=%s" % (role, entry["session_id"]) for role, entry in sorted((record.get("gigs") or {}).items())
                if entry and entry.get("session_id")]
    # 검증에서 뺄 경로(record 의 exclude — 비면 싣지 않는다: 그 기기의 옛 판 guard 도 받는다)는 그 기기의 pass_stale 판정에
    got = packages.call("guard", "probe", rules=rules_at(fl), records=moved_root(fl), worktree=fl.worktree,
                        exclude=list(fl.rules.get("exclude") or []),
                        home=record.get("home") or _home(),
                        verify_root=fl.root, session=sessions, at=fl.at)
    if fl.machine:
        got["batch_verify"] = _batch_verify(fl)
        got["at"] = time.time()
        os.makedirs(fl.local, exist_ok=True)
        _save_json(os.path.join(fl.local, "facts.json"), got)
    return got


def _batch_verify(fl):
    """다른 기기 흐름이 마지막 단계 check 인 묶음의 검증 자리면 그 자리 트리들의 검증 기록 상태 {트리: 상태} — 그 기록은 그 기기에
    있어(흐름이 직접 돌린 묶음 검증) 리드 턴 끝 훅(guard batch_lines — 그 기기에 닿지 않는다)이 facts.json 의 이 칸으로 읽는다.
    batch status 와 같은 길(verify_state). 묶음 자리가 아니면 빈 것. 읽지 못한 트리는 싣지 않는다(훅은 모름으로 본다)."""
    out = {}
    batch = batchrec.members(fl.lead_worktree, fl.lead).get(fl.name)
    found = batchrec.read(fl.lead_worktree, fl.lead, batch) if batch else None
    if found is None or found["last"] != "check":
        return out
    for s in batchrec.slots(batchrec.latest(found, "check")):
        if s["flow"] == fl.name and s["tree"] not in out:
            try:
                out[s["tree"]] = verify_state(fl, s["tree"])["state"]
            except Unreached:
                raise
            except Stop:
                continue
    return out


def turn(fl, notice=True):
    if fl.machine:
        probe(fl)
    found = packages.call("guard", "turns", rules=place.RULES, worktree=fl.lead_worktree, flow=fl.name)["coding_jobs"]
    if not found:
        raise Stop("긱 작업 경로를 찾지 못했다(흐름 '%s', 기대한 자리 %s)" % (fl.name, fl.worktree))
    if notice:
        stale_notice(found[0])
    return found[0]


def gig_wait():
    """--wait 에 초를 주지 않을 때 긱이 쉬기를 기다리는 한계(초) — 조절 값 CODING_TOOLS_CODING_JOB_GIG_WAIT_SECONDS."""
    return int(tuning.seconds("CODING_TOOLS_CODING_JOB_GIG_WAIT_SECONDS"))


def rested(fl, t, ready, busy, wait):
    """긱이 쉬어야 하는 명령의 공통 기다림. ready(t) 가 참이면 그대로 t. 아니면 wait 가 None 이면 바로 멈추고(--wait 안내),
    초면 그만큼 조절 값 CODING_TOOLS_CODING_JOB_WAIT_POLL_SECONDS 간격으로 살피다 쉬면 새 t 를 돌려준다. 한계를 넘으면 멈춘다. busy(t) 는 거절 까닭 한 줄."""
    if ready(t):
        return t
    if wait is None:
        raise Stop("%s — `--wait [초]` 를 주면 쉴 때까지 기다렸다 이어 간다(초를 안 주면 %d초까지)" % (busy(t), gig_wait()))
    deadline = time.time() + wait
    while not ready(t):
        if time.time() >= deadline:
            raise Stop("긱이 %d초 안에 쉬지 않았다 — %s" % (wait, busy(t)))
        time.sleep(tuning.seconds("CODING_TOOLS_CODING_JOB_WAIT_POLL_SECONDS"))
        t = turn(fl)
    return t


def need_account(home, far=False):
    """긱에 줄 계정이 있는지 — 마더 세션(이 명령을 부른 세션)의 토큰, 없으면 홈의 로그인. 둘 다 없다고 확실하면 멈춘다
    (만들기 전에 부른다). 가릴 수 없으면(unknown) 띄운 뒤 gig launch 가 화면으로 잡는다. far(다른 기기의 긱)면 토큰이 꼭 있어야
    한다 — 이 기기 홈의 로그인은 그 기기로 건넬 수 없다. home 은 리드(마더)의 홈."""
    got = packages.call("gig", "account", home=home)
    if far and got["source"] == "none":
        raise Stop("다른 기기의 긱에는 리드의 토큰이 있어야 한다 — 마더 세션에 토큰이 없다(마더 세션 %s) — 아무것도 만들지 않았다"
                   % got["mother"]["state"])
    if got["source"] == "none" and got["home_login"] == "no":
        raise Stop("긱에 줄 계정이 없다 — 마더 세션에 토큰이 없고(마더 세션 %s) 홈(%s)에 로그인도 없다 — 아무것도 만들지 않았다"
                   % (got["mother"]["state"], home))
    return got


def lead_home(fl, record):
    """마더(리드)의 홈 — 같은 기기면 긱도 같이 쓰는 홈(record home), 다른 기기면 record lead_home."""
    return (record or {}).get("lead_home") or (record or {}).get("home") or _home()


OUTSIDE_SEAT = "이 흐름의 리드 세션이 아닌 자리에서 불렀다(읽기는 됨)"


def outside_seat(record):
    """부른 세션이 그 흐름의 리드 자리가 아닌가 — 환경의 홈(CLAUDE_CONFIG_DIR 또는 ~/.claude)이 기록의 리드 홈(lead_home, 없으면
    home)과 다르면 True. 기록에 홈이 없으면 가릴 수 없어 False(지금처럼 리드로 본다). guard turns 의 lead_seat 와 같은 판정."""
    want = lead_home(None, record) if (record or {}).get("lead_home") or (record or {}).get("home") else None
    return bool(want) and os.path.realpath(os.path.expanduser(want)) != _home()


def need_lead_seat(fl, record, what):
    """긱을 띄우는 명령(resume·reauth·review·move)은 리드 자리에서만 — 다른 자리에서 띄우면 긱은 기록의 홈으로 뜨되 계정(토큰)은
    부른 쪽 세션의 것을 쓰고, 그 세션은 지켜보기 알림·리드 훅을 받지 않는다. 아무것도 바꾸기 전에 멈춘다."""
    if outside_seat(record):
        raise Stop("%s 은 이 흐름의 리드 세션이 아닌 자리에서 부를 수 없다 — 부른 세션의 홈 %s 가 흐름 기록의 리드 홈 %s 와 "
                   "다르다(다른 자리에서 긱을 띄우면 그 세션의 계정으로 뜨고 도는 긱 위에 겹칠 수 있다). 리드 세션(%s)에서 부른다 "
                   "— 아무것도 바꾸지 않았다" % (what, _home(), lead_home(fl, record), fl.lead))


AGENTS_FLAG = "--agents"


def subagents_json(rules):
    """규칙의 역할 표(subagents.roles)를 claude --agents JSON 글로 — 이름 → {description, prompt, model}."""
    roles = rules["subagents"]["roles"]
    return json.dumps(dict((name, {"description": r["description"], "prompt": r["prompt"], "model": r["model"]})
                           for name, r in roles.items()), ensure_ascii=False, sort_keys=True)


def knows_agents(fl):
    """긱이 있는 기기의 gig launch 가 --agents 를 받는가. 같은 기기면 이 모음(받는다). 다른 기기면 그 기기의 gig launch --help 에
    그 인자가 있는지 본다 — 없거나 못 물으면 싣지 않고 notices 에 한 줄(knows_anchor 와 같은 꼴)."""
    if fl.at.local:
        return True
    done = fl.at.run([fl.at.python(), fl.at.entry("gig"), "launch", "--help"])
    if done.returncode == 0 and AGENTS_FLAG in (done.stdout or ""):
        return True
    notice("%s 의 gig 가 하위 에이전트 역할(%s)을 모르는 옛 판이라 싣지 않았다 — 그 긱은 역할 표의 하위 에이전트(reviewer·runner·"
           "finder)를 부르지 못한다. 그 기기의 모음을 올린 뒤 `coding-job pause`·`resume` 으로 다시 띄운다"
           % (fl.machine or "그 기기", AGENTS_FLAG))
    return False


def launch_gig(fl, record, **kw):
    """긱 띄우기(gig launch) — 긱이 있는 기기에서. 같은 기기면 지금처럼 gig 이 마더 세션의 계정을 스스로 찾는다. 다른 기기면 그
    기기에 마더 세션이 없으므로 이 기기의 gig account --reveal 로 토큰을 받아 그 기기의 gig launch 표준 입력으로만 건넨다(명령
    글자·결과·기록에 값이 남지 않는다 — 그 기기에서는 같은 기기와 같은 0600 임시 파일을 띄운 쪽이 읽자마자 지운다).
    긱 하위 에이전트 역할(규칙 subagents.roles)은 --agents 로 싣는다(그 기기의 gig 가 알 때만 — knows_agents)."""
    if knows_agents(fl):
        kw["agents"] = subagents_json(fl.rules)
    if fl.at.local:
        got = packages.call("gig", "launch", **kw)
    else:
        acct = packages.call("gig", "account", "--reveal", home=lead_home(fl, record))
        token = acct.pop("token", None)
        if not token:
            raise Stop("다른 기기의 긱에는 리드의 토큰이 있어야 한다 — 마더 세션에 토큰이 없다")
        try:
            got = packages.call("gig", "launch", "--token-stdin", account_source=acct["source"], at=fl.at,
                                stdin=token + "\n", **kw)
        finally:
            del token
    for text in got.get("notices") or []:  # 탭을 열 수 있게 준비한 것(orca 저장소 등록 등)
        notice(text)
    return got


def tab_ready(fl, terminal):
    """긱이 있는 기기의 그 저장소에서 탭을 열 수 있나 — 터미널 프리셋의 준비 단계(gig ready, orca 면 저장소 등록)를 먼저 돈다.
    open 이 긱 브랜치·req 커밋을 만들기 전에 부른다(못 열면 아무것도 만들지 않고 멈춘다). 이번에 준비했으면 notices 에."""
    got = packages.call("gig", "ready", root=fl.root, terminal=terminal, at=fl.at)
    for text in got.get("notices") or []:
        notice(text)
    return got


def put_text(fl, path, text):
    """긱이 있는 기기에 글 파일 하나(같은 기기면 지금처럼 바로 쓴다)."""
    if fl.at.local:
        _write(path, text)
    else:
        fl.at.write(path, text)


def tell(fl, record, gig_name, text):
    """리드 → 긱 글 — coding-job 이 긱이 있는 기기에서 그 긱의 받은 편지함 소켓에 직접 쓴다(리드 세션의 메시지 도구는 다른 기기의
    소켓에 못 닿는다 — 같은 기기도 같은 길). text 는 머리('[리드 → 긱]')까지 다 된 글. 돌려주는 것: {to, sent, msg_id}."""
    shown = packages.call("gig", "show", home=record["home"], worktree=fl.worktree, name=gig_name, at=fl.at)
    if shown["state"] == "absent":
        raise Stop("받는 긱(%s)이 돌고 있지 않다 — 내려갔으면 `coding-job resume %s` 로 다시 띄운 뒤 보낸다" % (gig_name, fl.name))
    got = sock.send(fl.at, shown.get("socket"), text, fl.lead)
    record["told_at"] = _now()
    fl.save(record)
    return {"to": gig_name, "sent": True, "msg_id": got["msg_id"]}


def send(name, lead, text, to="work"):
    """coding-job send <이름> <글> [--to work|review] — 리드가 긱에게 글 한 줄(긱이 물은 글에 답하기·깨우기)."""
    if not (text or "").strip():
        raise Stop("보낼 글이 비었다")
    fl = _lead_flow(name, lead)
    record = fl.need_record()
    gig_name = fl.review_name if to == "review" else fl.work_name
    t = turn(fl, notice=False)
    asked = t.get("asked")
    if asked:  # 긱이 물은 마지막 ask 에 답했다 — 차례 판정(guard turns)이 그 ask 를 더 리드 차례로 보지 않는다(보내기가 되면 tell 이 적는다)
        record["answered_ask"] = asked["sha"]
    checks = [s for s in t.get("steps") or [] if s["step"] == "check"]
    if to == "work" and t.get("last") == "check" and (t.get("verify") or {}).get("state") == "failed" and checks:
        # 검증 실패 뒤 작업 긱에게 보냈다(고치라고) — 차례 판정이 그 check 의 실패를 긱이 고칠 차례로 본다(긱의 다음 커밋까지)
        record["fix_sent"] = checks[-1]["sha"]
    got = tell(fl, record, gig_name, "[%s → %s] %s" % (fl.lead, gig_name, text.strip()))
    keep_watch(fl)
    return dict(got, flow=name)


def _steps(t, name=None):
    return [s for s in t["steps"] if name in (None, s["step"])]


# ── open ─────────────────────────────────────────────────────────────

def _pick_machine(fl, root, lead_branch, terminal):
    """--machine 없이 연 흐름의 기기 고르기 — 세션 환경에 닿는 법 명령이 있으면 그 명령에 고르게 하고(`--pick --need claude`,
    터미널이 tmux 면 tmux 도) 고른 기기를 fl 에 건다. 고른 까닭은 그 명령의 알림 한 줄(reached). 고르지 않는 때: 닿는 법 명령이 없음
    (조용히 — 이 기기), 같은 이름의 흐름 기록·긱 작업 경로·긱 브랜치가 이미 있음(앞선 open 의 자리에서 잇는다 — 조용히), 마더 세션에
    토큰이 없음(다른 기기의 긱은 토큰이 있어야 한다 — 알림 한 줄). 그 명령이 실패하면(옛 판이라 --pick 을 모름 등) 이 기기에 두고
    까닭을 알림 한 줄로. 고른 기기가 이 기기면 안 고른 것과 같은 길."""
    if not os.environ.get(place.REACH_ENV):
        return
    if (fl.record() is not None or os.path.lexists(fl.worktree)
            or place.git(root, "rev-parse", "--verify", "-q", "refs/heads/" + fl.branch).returncode == 0):
        return
    if packages.call("gig", "account", home=_home())["source"] == "none":
        notice("리드 토큰이 없어 다른 기기를 고르지 않고 이 기기에 둔다(다른 기기의 긱에는 리드의 토큰이 있어야 한다)")
        return
    need = ["claude"] + (["tmux"] if terminal == "tmux" else [])
    try:
        got = place.pick(lead_branch, need, cwd=root)
    except Stop as stop:
        notice("기기를 고르지 못해 이 기기에 둔다 — %s" % stop)
        return
    fl.far(got["machine"], reached(got))


def open_(name, requirements_file, lead, terminal, machine=None, size="normal"):
    """새 흐름만 연다. machine 을 주면 세션 환경의 닿는 법 명령을 불러(리드 브랜치를 그 기기로 보내며) 그 기기의 본 저장소 옆에
    긱 작업 경로를 둔다 — 같은 기기를 가리키면 안 준 것과 같은 길. 주지 않으면 그 명령에 기기를 고르게 한다(_pick_machine — 못
    고르면 이 기기). size(small·normal)는 흐름 크기 — small 이면 작업 긱을 설정 model.work_small 로 띄운다(칸이 없으면
    model.work), 흐름 기록에 크기와 고른 모델을 박아 다시 띄울 때도 그 모델로. 막는 것: 꼭대기가 아닌 자리에서 부름, 리드 작업 경로의 커밋 안 된 추적 변경, 리드 이름의 세션이
    다른 자리에서 돎, 같은 이름의 흐름 기록·브랜치·작업 경로가 이미 있음. 예외 하나 — 앞선 open 이 탭을 못 열고 멈춰
    긱 브랜치에 'req' 커밋 하나만 남았고(기록 없음, 긱 없음, 요구사항 같음) 그 작업 경로가 그대로면 이어 간다."""
    r, root, lead_branch = place.lead_context()
    here = os.path.realpath(os.getcwd())
    if here != root:
        raise Stop("coding-job open 은 리드 작업 경로의 꼭대기(%s)에서 부른다 — 지금 자리: %s" % (root, here))
    lead, lead_check = _lead_name(lead, _home(), root)
    fl = place.Flow(r, root, lead, name)
    lead_seen(root, lead)
    if machine:
        fl.far(machine, reached(place.reach(machine, lead_branch, cwd=root)))
    try:
        with open(requirements_file, encoding="utf-8") as f:
            text = f.read()
    except OSError as error:
        raise Stop("요구사항 파일을 읽지 못했다: %s" % error)
    found = requirements.problems(text)
    if found:
        raise Stop("요구사항 꼴이 맞지 않아 긱을 열지 않는다:\n- " + "\n- ".join(found))
    conf = place.settings(root, lead, fl.records_root)
    model = place.work_model(conf, size)
    place.impl_model(conf, size)  # model.work_impl 칸이 있으면 지금 본다(fable·빈 값은 열기 전에 멈춘다)
    changed = [l for l in place.ok(root, "status", "--porcelain", "--untracked-files=no").splitlines() if l.strip()]
    if changed:
        raise Stop("리드 작업 경로에 커밋 안 된 변경이 있다 — 긱이 갈라질 기준이 흐려지니 커밋하거나 치운 뒤 연다:\n"
                   + "\n".join(changed[:10]))
    if not machine:
        _pick_machine(fl, root, lead_branch, terminal or conf.get("terminal"))
    mother = _home()  # 리드(마더)의 홈 — 계정 찾기·리드 이름 확인
    home = fl.gig_home or mother  # 긱이 쓰는 홈(같은 기기면 리드 홈을 같이, 다른 기기면 그 기기의 긱 홈)
    need_account(mother, far=bool(fl.machine))
    since = place.ok(root, "rev-parse", "HEAD")  # 리드 머리 — 긱 브랜치에만 있는 커밋(since..HEAD)에서만 제 req 를 찾는다
    record = fl.record()
    if record is not None and (record.get("machine") or None) != fl.machine:
        raise Stop("흐름 '%s' 은 이미 %s 에서 연 흐름이다 — 같은 기기로 다시 부른다" % (name, record.get("machine") or "이 기기"))
    made = None
    reopened = None
    if fl.machine:
        packages.call("gig", "home", home=home, at=fl.at)
    tab_ready(fl, terminal or conf.get("terminal"))  # 탭을 못 열 자리면 긱 작업 경로·req 커밋을 만들기 전에 멈춘다
    if record is not None:
        reopened = _reopen(fl, record, home, since)
    elif not fl.at.isdir(fl.worktree):
        if place.git(fl.root, "rev-parse", "--verify", "-q", "refs/heads/" + fl.branch, at=fl.at).returncode == 0:
            gone = place.git(root, "log", "-1", "--format=%h", "--fixed-strings", "--grep=%s abandon: " % name).stdout.strip()
            raise Stop("긱 브랜치가 이미 있다: %s — 같은 이름으로 다시 열지 않는다%s" % (fl.branch, (
                " (버린 흐름이다 — 리드 가지의 '%s abandon:' 기록 %s. 버린 가지는 지우지 않는다: 다른 이름으로 열거나, 가지가 "
                "필요 없으면 사람이 지운 뒤 연다)" % (name, gone)) if gone else ""))
        if place.git(root, "cat-file", "-e", "HEAD:%s" % fl.folder).returncode == 0:
            raise Stop("리드 '%s' 가 예전에 쓴 흐름 이름이다 — 리드 브랜치에 기록 폴더 %s 가 이미 있어 열면 기록이 덮인다. "
                       "다른 이름으로 연다(흐름 이름은 리드 안에서만 유일하면 된다 — 다른 리드의 같은 이름은 상관없다). "
                       "아무것도 만들지 않았다" % (lead, fl.folder))
        made = packages.call("gig", "make", lead_worktree=fl.root, worktree=fl.worktree, branch=fl.branch,
                             start=lead_branch if fl.machine else None, at=fl.at)
    else:
        if fl.at.exists(os.path.join(fl.worktree, ".git")) and place.branch(fl.worktree, fl.at) == fl.branch:
            log = _flow_log(fl, since)
            if not log:
                # 앞선 open 이 req 커밋 전에 멈춘 반쪽(옛 판) — 긱 브랜치에만 있는 커밋이 없고 깨끗하면 이어 간다
                extra = place.ok(fl.worktree, "rev-list", "%s..HEAD" % since, at=fl.at)
                dirty = [l for l in place.ok(fl.worktree, "status", "--porcelain", at=fl.at).splitlines() if l.strip()]
                if extra or dirty:
                    raise Stop("흐름 '%s' 의 긱 브랜치에 제 'req' 가 없는데 %s — 이어 열지 않는다: %s"
                               % (name, "커밋이 있다" if extra else "커밋 안 된 변경이 있다", fl.worktree))
            elif len(log) != 1:
                raise Stop("흐름 '%s' 은 이미 연 흐름이다 — 긱 브랜치에 'req' 말고도 커밋이 있다: %s" % (name, fl.worktree))
            if packages.call("gig", "show", home=home, worktree=fl.worktree, name=fl.work_name,
                             at=fl.at)["state"] != "absent":
                raise Stop("흐름 '%s' 의 작업 긱이 이미 돈다(%s)" % (name, fl.worktree))
        else:
            raise Stop("작업 경로가 이미 있다(긱 브랜치 %s 의 작업 경로가 아니다): %s" % (fl.branch, fl.worktree))
    state = {"req": False}
    try:
        return _open_rest(fl, r, root, lead_branch, name, text, conf, model, home, terminal, record, made, reopened,
                          lead_check, since, state, mother, size)
    except Exception as error:  # noqa: BLE001 — open 은 무엇으로 멈추든 트레이스백 대신 보통 멈춤 꼴로, 만든 것은 치운다
        raise _open_failed(fl, root, made, state, error)


def _open_failed(fl, root, made, state, error):
    """open 이 중간에 멈췄을 때 낼 Stop. 이번에 만든 긱 작업 경로·브랜치(made)는 제 req 커밋 전이면 치운다 — 브랜치가 리드 머리
    그대로라 보통 삭제로 된다(강제하지 않는다, 못 지우면 남은 것을 알린다). req 커밋 뒤면 남긴다 — 같은 open 이 그 자리에서 이어
    연다(긱이 한 일 없음). 이번에 만들지 않은 것(앞선 open 이 남긴 자리)은 건드리지 않는다."""
    why = str(error) if isinstance(error, Stop) else "%s: %s" % (type(error).__name__, error)
    if made is None:
        tail = "이번 open 은 긱 작업 경로·브랜치를 새로 만들지 않았다(있던 것은 그대로)"
    elif state["req"]:
        tail = ("긱 브랜치 %s 에 req 커밋이 남았다(작업 경로 %s) — 고친 뒤 같은 open 으로 이어 연다" % (fl.branch, fl.worktree))
    else:
        tail = _undo_make(fl, root)
    stop = Stop("%s\n— open 을 멈췄다: %s" % (why, tail))
    stop.result = getattr(error, "result", None)
    return stop


def _undo_make(fl, root):
    """이번 open 이 만든 긱 작업 경로·브랜치를 치운다(제 req 커밋 전). 써 둔 requirements.md(추적 표시 포함)를 먼저 걷어 작업
    경로를 깨끗이 한 뒤 gig remove(보통 삭제). 돌려주는 것: 알릴 한 줄."""
    rel = os.path.join(fl.folder, "requirements.md")
    try:
        if fl.at.isdir(fl.worktree):
            place.git(fl.worktree, "rm", "-q", "--cached", "--ignore-unmatch", "--", rel, at=fl.at)
            path = os.path.join(fl.worktree, rel)
            fl.at.remove(path)
            folder = os.path.dirname(path)
            while folder.startswith(fl.worktree + "/") and fl.at.run(["rmdir", folder]).returncode == 0:
                folder = os.path.dirname(folder)
        packages.call("gig", "remove", lead_worktree=fl.root, worktree=fl.worktree, branch=fl.branch,
                      merged_into=None, at=fl.at)
    except (Stop, OSError, ValueError) as error:
        left = [x for x, there in (("작업 경로 %s" % fl.worktree, fl.at.exists(fl.worktree)),
                                   ("브랜치 %s" % fl.branch, place.git(fl.root, "rev-parse", "--verify", "-q",
                                                                     "refs/heads/" + fl.branch, at=fl.at).returncode == 0))
                if there]
        return "이번에 만든 것을 다 치우지 못했다(%s) — 남은 것: %s" % (error, ", ".join(left) or "없음")
    return "이번에 만든 긱 작업 경로(%s)·브랜치(%s)를 치웠다" % (fl.worktree, fl.branch)


def _open_rest(fl, r, root, lead_branch, name, text, conf, model, home, terminal, record, made, reopened, lead_check,
               since, state, mother=None, size="normal"):
    """open 의 뒷부분 — 제 req 커밋부터 긱 띄우기·기록까지. state["req"] 는 긱 브랜치에 제 req 가 있으면 참."""
    req_path = os.path.join(fl.worktree, fl.folder, "requirements.md")
    req = [c for c in _flow_log(fl, since) if c[1].startswith("%s req:" % name)]
    if not req:
        put_text(fl, req_path, text)
        rel = os.path.join(fl.folder, "requirements.md")
        place.ok(fl.worktree, "add", "--", rel, at=fl.at)
        body = ["-m", SIZE_LINE % size] if size != "normal" else []  # 크기는 커밋으로 남는다(guard·inspect 가 git 만 보고 안다)
        place.ok(fl.worktree, "commit", "-q", "--only", "-m",
                 "%s req: %s" % (name, requirements.title(text)), *body, "--", rel, at=fl.at)
    else:
        found = fl.at.read(req_path)
        if found is None:
            raise Stop("긱 브랜치의 requirements.md 를 읽지 못했다 — 이미 연 흐름이다: %s" % req_path)
        same = found == text
        if not same:
            raise Stop("긱 브랜치의 requirements.md 가 준 파일과 다르다 — 이미 연 흐름이다: %s" % req_path)
    state["req"] = True
    place.exclude_local(root, fl.rules)
    if fl.machine:
        place.exclude_far(fl.at, fl.root, fl.rules)
    settings_text = json.dumps(gig_settings(fl, "work", home, model, conf["_trusted"], conf.get("_small_forbid")),
                               ensure_ascii=False, indent=2) + "\n"
    values = _values(fl)
    values["gig"] = fl.work_name
    values["trusted_line"] = trusted_line(conf["_trusted"], machine_scripts(root))
    if fl.machine:  # 그 기기에는 리드 작업 경로가 없어 step plan 이 설계 안내를 못 읽는다 — 첫 지시에 붙인다
        values["trusted_line"] += _plan_notes(fl, notice)
    brief_text = _render(os.path.join(PACKAGE_DIR, "templates", "work-brief.md"), **values)
    if size == "small":
        brief_text = brief_text.rstrip("\n") + "\n\n" + _render_text(SMALL_BRIEF, **values)
    settings_path, brief = _gig_files(fl, "work", settings_text, brief_text)
    record = record or {}
    record.update({"flow": name, "lead": fl.lead, "lead_worktree": root, "lead_branch": lead_branch,
                   "worktree": fl.worktree, "branch": fl.branch, "folder": fl.folder, "home": home,
                   "records": fl.records_root, "exclude": conf["verify"]["exclude"], "size": size, "model": model,
                   "phase": "plan", "models": {"plan": model}})
    if size == "small":
        record["models"]["impl"] = model  # 작은 흐름은 처음부터 work_small — 구현에서 갈아 띄우지 않는다
    if fl.machine:
        record.update({"machine": fl.machine, "root": fl.root, "lead_home": mother})
    launched = launch_gig(fl, record, worktree=fl.worktree, home=home, name=fl.work_name, model=model,
                          settings=settings_path, prompt="%s 를 읽고 따른다." % brief,
                          terminal=terminal or conf.get("terminal"), token_dir=fl.gig_local)
    record.update({"opened_at": record.get("opened_at") or _now(),
                   "trust_added": bool(record.get("trust_added")) or launched["trust_added"],
                   "base": (made or {}).get("base") or record.get("base") or _base_of(fl)})
    record.setdefault("gigs", {})["work"] = _gig_entry(launched)
    record["gigs"].setdefault("review", None)
    fl.save(record)
    keep_watch(fl)
    inbound_notice(mother or home)
    lead_hooks_notice(root)
    for text in design.notes(root, conf)["problems"]:  # 설계 안내는 긱이 step plan 에서 받는다 — 여기서는 문제만 리드에게
        notice(text)
    if not conf["verify"]["confirm"] and not conf["verify"]["run"]:
        notice("검증 명령(verify.run)도 확인 명령(verify.confirm)도 설정에 없다(%s) — 이대로면 끝에 `coding-job pass` 가 멈춘다. "
               "프로젝트 설정 파일(리드 파일 .agents/coding-jobs/<리드>/settings.json 또는 공용 .agents/coding-jobs/settings.json)의 verify.run 에 검증 명령을(흐름이 직접 돌림), 또는 verify.confirm 에 "
               "통과 기록을 확인하는 명령을 적는다" % conf["_file"])
    no_status_notice(conf)
    return {"flow": name, "machine": fl.machine, "worktree": fl.worktree, "branch": fl.branch, "gig": fl.work_name,
            "terminal": launched["terminal"], "handle": launched["handle"], "state": launched["state"],
            "account": launched["account"], "fingerprint": launched.get("fingerprint"),
            "session_id": launched.get("session_id"), "record": fl.record_file, "lead_check": lead_check,
            "reopened": reopened}


def _gig_files(fl, role, settings_text, brief_text):
    """긱에 얹는 설정 파일과 첫 지시를 리드 쪽 긱 기록 자리(.local)에 두고, 다른 기기의 긱이면 그 기기의 같은 자리에도 둔다.
    돌려주는 것: 긱이 읽을 (설정 파일, 첫 지시) — 그 기기의 자리."""
    settings_path = os.path.join(fl.local, "%s-settings.json" % role)
    brief = os.path.join(fl.local, "%s-brief.md" % role)
    _write(settings_path, settings_text)
    _write(brief, brief_text)
    if not fl.machine:
        return settings_path, brief
    far_settings = os.path.join(fl.gig_local, "%s-settings.json" % role)
    far_brief = os.path.join(fl.gig_local, "%s-brief.md" % role)
    fl.at.write(far_settings, settings_text)
    fl.at.write(far_brief, brief_text)
    return far_settings, far_brief


def _base_of(fl):
    """긱 브랜치가 갈라진 자리(제 req 의 부모) — 앞선 open 이 남긴 반쪽을 이어 열 때 기록의 base 를 채운다. 모르면 None."""
    log = _flow_log(fl)
    done = place.git(fl.worktree, "rev-parse", "-q", "--verify", log[-1][0] + "^", at=fl.at) if log else None
    return done.stdout.strip() if done is not None and done.returncode == 0 else None


def _reopen(fl, record, home, since=None):
    """이미 연 흐름을 같은 open 으로 이어 연다 — 긱이 'req' 뒤에 아무것도 남기지 않았을 때만(로그인 없이 떴거나 내려간 긱).
    긱 브랜치에 req 뒤 커밋이 있거나 작업 경로에 커밋 안 된 변경(추적 안 되는 파일 포함)이 있거나 긱이 일하는 중이면 멈춘다.
    떠 있는 옛 긱은 내리고(SIGTERM) 탭을 닫는다. 돌려주는 것: 무엇을 치웠나."""
    if not (fl.at.exists(os.path.join(fl.worktree, ".git")) and place.branch(fl.worktree, fl.at) == fl.branch):
        raise Stop("흐름 '%s' 은 이미 연 흐름이다(긱 기록 %s) — 긱 작업 경로가 없어 이어 열지 않는다" % (fl.name, fl.record_file))
    if len(_flow_log(fl, since)) != 1:
        raise Stop("흐름 '%s' 은 이미 연 흐름이다 — 긱이 'req' 뒤에 남긴 커밋이 있다(긱이 한 일이 있어 이어 열지 않는다): %s"
                   % (fl.name, fl.worktree))
    dirty = [l for l in place.ok(fl.worktree, "status", "--porcelain", at=fl.at).splitlines() if l.strip()]
    if dirty:
        raise Stop("흐름 '%s' 의 긱 작업 경로에 커밋 안 된 변경이 있다(긱이 한 일이 있어 이어 열지 않는다):\n%s"
                   % (fl.name, "\n".join(dirty[:10])))
    out = {"work_gig": "absent", "tab_closed": False}
    for role, gig_name in (("work", fl.work_name), ("review", fl.review_name)):
        state = packages.call("gig", "show", home=home, worktree=fl.worktree, name=gig_name, at=fl.at)["state"]
        if state not in REST:
            raise Stop("흐름 '%s' 의 긱(%s)이 일하는 중이다(%s) — 쉴 때 다시 부른다" % (fl.name, gig_name, state))
        stopped = None
        if state != "absent":
            stopped = packages.call("gig", "stop", home=home, worktree=fl.worktree, name=gig_name, at=fl.at)
            out["%s_gig" % role] = stopped["process"]
        entry = (record.get("gigs") or {}).get(role) or {}
        if entry.get("handle"):
            out["tab_closed"] = close_gig_tab(fl, entry, stopped)["closed"] or out["tab_closed"]
    record.setdefault("gigs", {})["review"] = None
    return out


NOT_THIS_AGENT = ("리드 이름 '%s' 이 이 세션의 리드가 아니다 — 지금 세션의 에이전트 이름은 %s 다(세션 환경 %s). `--lead %s` 로 "
                  "연다(--lead 를 안 줘도 그 이름이다). 리드 이름은 흐름의 기록 자리·가지 이름·지켜보기가 리드를 찾는 열쇠다 — "
                  "아무것도 만들지 않았다")
NOT_THIS_SESSION = ("리드 이름 '%s' 이 이 작업 경로에서 도는 리드 세션의 이름이 아니다 — 지금 세션의 이름은 %s 다(홈 %s 의 세션 등록). "
                    "`--lead %s` 로 연다 — 아무것도 만들지 않았다")


def _lead_name(lead, home, root):
    """흐름을 열 리드 이름과 그 확인 글 (이름, lead_check) — 아무것도 만들기 전에 정한다. 리드 이름의 정본은 에이전트 이름이다.
    ① 세션 환경에 에이전트 이름(STUDIO_AGENT — 리드를 띄운 쪽이 넣는다)이 있으면 그것: --lead 를 안 주면 그 이름, 다르면 멈춘다.
    ② 없으면(손 세션) 홈 등록으로 — 이 작업 경로(하위 폴더 포함)에서 그 홈으로 도는 세션들의 이름. --lead 를 안 주면 그 이름이 하나일
    때만 그것. 주었는데 여기서 도는 세션들 가운데 없으면 멈춘다. 여기서 도는 세션이 없을 때: 그 이름의 세션이 다른 자리에서 돌면
    멈추고, 아니면 확인하지 못한 까닭을 남기고 연다(이름을 세션 이름으로 쓰지 않았거나 다른 홈)."""
    me = place.session_agent()
    if me:
        if lead not in (None, me):
            raise Stop(NOT_THIS_AGENT % (lead, me, place.AGENT_ENV, me))
        return me, "확인함 — 지금 세션의 에이전트 이름(세션 환경 %s)이 '%s' 다" % (place.AGENT_ENV, me)
    here = packages.call("gig", "under", home=home, root=root)["sessions"]
    names = sorted(set(s.get("name") for s in here if s.get("name")))
    if lead is None:
        if len(names) != 1:
            raise Stop("리드 이름을 정하지 못했다 — 세션 환경에 %s 가 없고, 이 작업 경로에서 홈 %s 로 도는 세션 이름이 %s. "
                       "--lead <리드 이름> 을 준다 — 아무것도 만들지 않았다"
                       % (place.AGENT_ENV, home, "없다" if not names else "여럿이다(%s)" % ", ".join(names)))
        lead = names[0]
    elif names and lead not in names:
        raise Stop(NOT_THIS_SESSION % (lead, ", ".join(names), home, names[0] if len(names) == 1 else "<그 이름>"))
    if not place.LEAD_NAME.match(lead or ""):
        raise Stop("리드 이름은 영문·숫자·'._-'(64자까지)다: %r" % lead)
    mine = [s for s in here if s.get("name") == lead]
    if mine:
        return lead, "확인함 — '%s' 세션(pid %s)이 이 작업 경로에서 돈다" % (lead, mine[0].get("pid"))
    found = packages.call("gig", "named", home=home, name=lead)["sessions"]
    if found:
        raise Stop("리드 이름 '%s' 의 세션이 다른 자리에서 돈다(%s) — 그 세션의 작업 경로에서 부르거나 --lead 를 바로 준다"
                   % (lead, ", ".join(sorted(set(str(s.get("cwd")) for s in found)))))
    return lead, "확인 못 함 — 홈(%s)에 '%s' 이름으로 살아 있는 Claude 세션 등록이 없다" % (home, lead)


def _gig_entry(launched):
    return dict((k, launched.get(k)) for k in ("name", "terminal", "handle", "tty", "pid", "session_id", "settings",
                                               "opened_at", "account", "fingerprint", "model"))


def close_gig_tab(fl, entry, stopped=None):
    """긱 기록(entry)에 있는 탭 하나를 닫는다 — 셸만 남았을 때만(gig close: 그 긱이 돌던 탭의 tty — 내릴 때 본 것(stopped)·띄울 때
    적은 것 — 를 건네고, 없으면 터미널 프리셋의 tty 동작). 도는 것이 있음·볼 수 없음·닫기 실패는 멈추지 않고 notice 로 알린다(명령은
    그대로 간다). 돌려주는 것: gig close 결과(closed·gone·kept·notices)."""
    tty = (stopped or {}).get("tty") or entry.get("tty")
    got = packages.call("gig", "close", terminal=entry.get("terminal"), handle=entry["handle"], tty=tty, at=fl.at)
    for text in got.get("notices") or []:
        notice(text)
    return got


def _flow_log(fl, since=None):
    """이 흐름의 커밋 [(sha, 제목)] 새것부터 — HEAD 에서 제 req 까지(포함). 판정은 공용 libs/flowlog.py 한 벌(guard·inspect 와
    같은 판정): 제 req 는 제목 '<흐름> req:' 이면서 제 기록 폴더(리드가 든 자리)의 requirements.md 를 건드린 커밋이다. since(리드
    머리)를 주면 긱 브랜치에만 있는 커밋(since..HEAD)에서만 찾는다 — open 은 아직 제 req 가 없을 수 있어, 같은 리드가 예전에 끝낸
    같은 이름 흐름의 req 까지 거슬러 가지 않게. 못 찾으면 []."""
    found, _ = flowlog.commits(fl.worktree, fl.name, fl.folder, since=since, at=fl.at)
    return [(c["sha"], c["title"]) for c in reversed(found)] if found else []


SMALL_BRIEF = ("## 작은 흐름(size small)\n\n이 흐름은 작은 흐름이다 — 위 사슬에서 plan-review-ask·plan-review 가 빠진다: plan 커밋 "
               "뒤 턴을 끝내지 말고 바로 test·run 으로 간다(턴을 끝낼 수 있는 때에서 'plan 뒤'가 빠진다). 코드 검토는 리뷰어 "
               "하나(`step review` 가 준다)가 설계 커밋도 함께 본다. 계약·인터페이스·proto·마이그레이션·빌드 설정을 바꾸면 done 이 "
               "막힌다 — 그때는 묻는 글('{flow} ask: …')로 리드에게 알리고 멈춘다(리드가 normal 로 올려 설계 검토·둘째 리뷰어를 돌린다).\n")
SIZE_LINE = "크기: %s"  # req 커밋 본문의 크기 줄 — 규칙 sizes.line 과 맞춘다


# ── step ─────────────────────────────────────────────────────────────

def step(name):
    fl = place.here_gig()
    if fl is None:
        raise Stop("coding-job step 은 긱 작업 경로(브랜치 gig/<리드>/<흐름>)에서 부른다")
    table = dict((s["name"], s) for s in fl.rules["steps"])
    if name not in table:
        raise Stop("모르는 단계다: %s" % name)
    if table[name]["by"] == "lead":
        raise Stop("'%s' 는 리드 몫이다 — 긱은 리드에게 알리고 기다린다" % name)
    seen = packages.call("guard", "can", rules=place.RULES, records=moved_root(fl), worktree=fl.worktree, step=name)
    if not seen["ok"]:
        raise Stop("'%s' 에 들어갈 수 없다:\n- %s" % (name, "\n- ".join(seen["problems"])))
    small = seen.get("size") == "small"
    values = _values(fl)
    values["gig"] = fl.review_name if name == "plan-review" else fl.work_name
    if name == "review":
        values.update(_reviewer_prompts(fl, ("single",) if small else ("behavior", "docs")))
    page = "review-small" if name == "review" and small else name
    text = (_render(os.path.join(PACKAGE_DIR, "steps", page + ".md"), **values).rstrip("\n") + "\n\n" + SUBAGENT_LINE
            + (REBASE_LINE if table[name]["by"] == "work" else ""))
    if name == "plan" and small:
        text += _render_text(SMALL_PLAN_LINE, **values)
    if name == "review" and seen.get("upsized"):
        text += UPSIZED_REVIEW_LINE
    if name == "plan":
        text += _plan_notes(fl, lambda line: "\n(알림) %s\n" % line)
    return {"flow": fl.name, "step": name, "seen": seen["seen"], "size": seen.get("size") or "normal", "text": text}


SMALL_PLAN_LINE = ("\n작은 흐름(size small)이다 — 설계 검토(리뷰 긱)를 건너뛴다: 위 '다음' 대신 plan 커밋 뒤 턴을 끝내지 말고 바로 "
                   "`python3 {flow_main} step test` 로 이어 간다. 코드 검토는 리뷰어 하나가 설계 커밋도 함께 본다. 설계하다 "
                   "계약·인터페이스·proto·마이그레이션·빌드 설정을 바꿔야 하면 asks.md 에 묻는 글을 덧붙여 '{flow} ask: …' 로 "
                   "커밋하고 멈춘다(리드가 coding-job size {flow} normal 로 올린다 — 작은 흐름은 그것들을 바꾸고 done 할 수 없다).\n")
UPSIZED_REVIEW_LINE = ("\n크기를 normal 로 올린 흐름이다 — 리뷰어 둘(동작·문서)을 이번에 꼭 돌린다(앞서 리뷰어 하나로 검토했어도). "
                       "done 관문(upsized)이 설계 검토 뒤의 review 커밋과 reviewers/behavior.md·docs.md 를 본다.\n")


def _plan_notes(fl, tell):
    """설계 안내(설정 plan.notes, 리드 작업 경로의 것)를 지시 뒤에 붙일 글로. 문제(설정을 못 읽음·파일 없음·저장소 밖·잘림)는
    tell(글) 로 알리고 흐름은 멈추지 않는다 — tell 이 돌려준 글은 붙일 글 앞에 놓인다(긱에게는 지시 안의 한 줄로, 리드에게는
    notices 로)."""
    try:
        conf = place.settings(fl.lead_worktree, fl.lead, fl.records_root)
    except Stop as stop:
        said = tell("흐름 설정을 읽지 못해 설계 안내(plan.notes) 없이 간다: %s" % stop)
        return said or ""
    got = design.notes(fl.lead_worktree, conf)
    said = "".join(tell(line) or "" for line in got["problems"])
    return said + design.notes_block(got)


def _reviewer_prompts(fl, kinds=("behavior", "docs")):
    log = _flow_log(fl)
    base = place.ok(fl.worktree, "rev-parse", log[-1][0] + "^") if log else "HEAD"
    rng = "%s..HEAD" % base[:12]
    folder = os.path.join(fl.worktree, fl.folder)
    out = {}
    for kind in kinds:
        got = packages.call("review", "prompt", kind=kind, worktree=fl.worktree,
                            requirements=os.path.join(folder, "requirements.md"),
                            plan=os.path.join(folder, "plan.md"), range=rng,
                            report=os.path.join(folder, "reviewers", kind + ".md"))
        out[kind + "_prompt"], out[kind + "_file"] = got["text"].rstrip("\n"), got["file"]
    return out


# ── review · resume ──────────────────────────────────────────────────

SHOWN_DIRTY = 10  # 깨끗하지 않을 때 까닭에 보이는 파일 수


def need_clean(fl):
    """긱 작업 경로가 깨끗한가(추적 안 된 파일·커밋 안 된 변경 없음) — check·merge·rebase·review 가 같이 쓰는 판정 한 벌.
    아니면 남은 파일을 까닭에 실어 멈춘다(리드가 작업 긱에게 커밋하거나 치우게 한다)."""
    left = [l[3:] for l in place.ok(fl.worktree, "status", "--porcelain", "--untracked-files=all", at=fl.at).splitlines()
            if l.strip()]
    if left:
        more = " 외 %d개" % (len(left) - SHOWN_DIRTY) if len(left) > SHOWN_DIRTY else ""
        raise Stop("긱 작업 경로가 깨끗하지 않다: %s — 작업 긱에게 커밋(또는 치움)을 시켜라(coding-job send %s …) — %s%s"
                   % (fl.worktree, fl.name, ", ".join(left[:SHOWN_DIRTY]), more))


def review(name, lead, wait=None):
    fl = _lead_flow(name, lead)
    record = fl.need_record()
    need_lead_seat(fl, record, "coding-job review")
    t = turn(fl)
    no_rebase(t, name)
    if t["review"] != "absent":
        raise Stop("리뷰 긱이 이미 돈다: %s" % fl.review_name)
    if "plan-review" in [s["step"] for s in t["steps"]]:
        raise Stop("설계 검토(plan-review)는 이미 끝났다 — coding-job resume %s" % name)
    if t.get("size") == "small":
        raise Stop("작은 흐름(size small)은 설계 검토를 건너뛴다 — 설계 검토가 필요하면 `coding-job size %s normal` 로 올린 뒤 "
                   "연다" % name)
    model = place.model(place.settings(fl.lead_worktree, fl.lead, fl.records_root), "review")
    need_account(lead_home(fl, record), far=bool(fl.machine))
    if "plan-review-ask" not in [s["step"] for s in t["steps"]]:
        # small 을 거쳐 normal 로 올린 흐름(upsized)은 이미 구현으로 갔어도 빠진 설계 검토를 연다 — 마지막 단계가 plan 이 아니어도
        upsized = bool(t.get("upsized")) and "plan" in [s["step"] for s in t["steps"]]
        if t["last"] != "plan" and not upsized:
            raise Stop("마지막 단계가 plan 이 아니다(%s) — 설계가 끝난 뒤에 연다" % t["last"])
        t = rested(fl, t, lambda x: x["work"] in REST,
                   lambda x: "작업 긱이 아직 일한다(%s) — 설계를 끝내고 쉴 때 연다" % x["work"], wait)
    # 작업 경로에 남은 것이 있으면 리뷰 긱의 커밋(plan-review)이 그것 때문에 막힌다 — 열기 전에 멈춘다(다시 여는 길도 같다)
    need_clean(fl)
    if "plan-review-ask" not in [s["step"] for s in t["steps"]]:
        packages.call("merge", "record", worktree=fl.worktree,
                      title="%s plan-review-ask: 설계 검토를 리뷰 긱에 맡김" % name, at=fl.at)
    home = record["home"]
    settings_text = json.dumps(gig_settings(fl, "review", home, model), ensure_ascii=False, indent=2) + "\n"
    folder = os.path.join(fl.worktree, fl.folder)
    prompt = packages.call("review", "prompt", kind="plan", worktree=fl.worktree,
                           requirements=os.path.join(folder, "requirements.md"),
                           plan=os.path.join(folder, "plan.md"), report=os.path.join(folder, "plan-review.md"), at=fl.at)
    values = _values(fl)
    values.update({"gig": fl.review_name, "prompt": prompt["text"], "prompt_file": prompt["file"]})
    values["plan_notes"] = _plan_notes(fl, notice)  # 맨 뒤에 바꾼다 — 안내 글 안의 {…} 를 다시 바꾸지 않게
    said = design.outside_notice(name, fl.rules, design.outside(fl.worktree, fl.folder, fl.rules, fl.at))
    if said:
        notice(said)
    settings_path, brief = _gig_files(fl, "review", settings_text,
                                      _render(os.path.join(PACKAGE_DIR, "templates", "review-brief.md"), **values))
    old = record["gigs"].get("review") or {}
    launched = launch_gig(fl, record, worktree=fl.worktree, home=home, name=fl.review_name, model=model,
                          settings=settings_path, prompt="%s 를 읽고 따른다." % brief,
                          terminal=record["gigs"]["work"].get("terminal"), token_dir=fl.gig_local)
    record["gigs"]["review"] = _gig_entry(launched)
    fl.save(record)
    if old.get("handle") and old["handle"] != launched["handle"]:
        close_gig_tab(fl, old)  # 앞서 끝난 리뷰 긱의 옛 탭(기록에서 빠지기 전에) — 새 탭이 뜬 뒤, 셸만 남았을 때만
    keep_watch(fl, waiting=True)  # pause 중에 연 리뷰 긱도 끝을 알린다
    return {"flow": name, "gig": fl.review_name, "handle": launched["handle"], "state": launched["state"]}


RESUME_LINE = ("[{lead} → {gig}] 내려갔던 긱이 같은 대화로 다시 떴다 — 하던 단계를 그대로 이어 간다(리드의 글을 "
               "기다리던 중이었으면 그 글을 기다린다). 지금 단계는 긱 브랜치의 커밋 제목으로 안다(`git log --format=%s`), "
               "다음 단계 안내가 다시 필요하면 `python3 {flow_main} step <단계>`.")
RESUME_ASK = ("[{lead} → {gig}] 내려갔던 긱이 같은 대화로 다시 떴다. 네 마지막 물음({asked})에 리드가 아직 답하지 않았다 — "
              "리드의 답(`coding-job send`)이 올 때까지 새 일을 시작하지 말고 멈춰 기다린다.")
RESUME_LEAD = ("[{lead} → {gig}] 내려갔던 긱이 같은 대화로 다시 떴다. 지금은 리드 차례다({reason}) — 리드의 글이 올 때까지 "
               "새 단계를 시작하지 말고 멈춰 기다린다.")
RESUME_REFUSE = "다시 띄우지 않는다 — 새 세션으로 시작할지는 리드가 정한다"


def resume_line(t, handoff):
    """다시 띄운 작업 긱의 첫 글 틀 — 차례 판정(guard turns 의 on_resume: 같은 judge 에 pause 표시를 걷고 작업 긱을 쉼으로 본 것)을
    따른다. 답 안 한 물음이면 그 물음을 가리켜 답을 기다리게, 설계 검토 글을 건넬 때·긱 차례(쉬는 긱을 깨울 차례 rest 포함)면
    하던 단계를 이어 가게, 그 밖(리드·리뷰 긱·검증 차례)이면 기다리게."""
    seen = t.get("on_resume") or {}
    if seen.get("reason") == "ask" and t.get("asked"):
        return RESUME_ASK.replace("{asked}", t["asked"].get("title") or t["asked"]["sha"][:12])
    if handoff or seen.get("turn") == "work" or (seen.get("turn") == "lead" and seen.get("reason") in ("rest", "down")):
        return RESUME_LINE
    if not seen:  # 옛 판 guard(on_resume 없음) — 옛 동작 그대로
        return RESUME_LINE
    return RESUME_LEAD.replace("{reason}", seen.get("reason") or seen.get("turn") or "?")


def resume(name, lead, wait=None):
    """작업 긱이 내려가 있으면(pause·자원 비움 시간 등) 기록의 세션 id 로 같은 대화를 이어 다시 띄우고, 그 뒤 하던 일 — plan-review
    커밋이 있으면 리뷰 긱을 치우고 작업 긱에 보낼 글을 돌려준다. 떠 있으면 다시 띄우지 않는다(지금 동작 그대로). 대화 기록이 없어
    이을 수 없으면 아무것도 하지 않고 멈춘다(흐름 도중의 긱은 맥락이 있어야 한다). 리뷰 긱은 다시 띄우지 않는다(review 가 새로)."""
    fl = _lead_flow(name, lead)
    record = fl.need_record()
    need_lead_seat(fl, record, "coding-job resume")
    t = turn(fl)
    down = t["work"] == "absent"
    reviews = _steps(t, "plan-review")
    if not reviews and not down:
        raise Stop("plan-review 커밋이 아직 없다 — 리뷰 긱이 끝나기를 기다린다(리뷰 긱: %s)" % t["review"])
    # 다시 띄운 긱에 이미 건넨 설계 검토 글을 또 돌려주지 않는다(떠 있을 때 다시 부르면 지금처럼 다시 돌려준다).
    # 설계 검토 글은 마지막 단계가 plan-review 이고 답 안 한 물음이 없을 때만 — 긱이 그 뒤 단계로 갔으면(리베이스로 건넨 표시의
    # sha 가 어긋나도) 건네지 않는다
    unanswered = bool(t.get("asked")) and not t.get("answered")
    handoff = (bool(reviews) and t.get("last") == "plan-review" and not unanswered
               and not (down and record.get("resumed") == reviews[-1]["sha"]))
    conf = place.settings(fl.lead_worktree, fl.lead, fl.records_root) if down or handoff else None
    swap = None
    if handoff:
        # 설계 검토를 통과했다 — 구현 단계의 모델(설정 model.work_impl, 없으면 설계 단계와 같음)로 이어 띄운다
        impl = place.impl_model(conf, t.get("size") or "normal")
        running = ((record.get("gigs") or {}).get("work") or {}).get("model")
        swap = impl if (not down and running and running != impl) else None
    if down or swap:
        need_account(lead_home(fl, record), far=bool(fl.machine))
        _, sid, settings_path = _resumable(fl, record, "work", fl.work_name, None, RESUME_REFUSE)
    if handoff:
        t = rested(fl, t, lambda x: x["review"] in REST and (x["work"] in REST or not swap),
                   lambda x: "리뷰 긱이 아직 일한다(%s)" % x["review"] if x["review"] not in REST
                   else "작업 긱이 아직 일한다(%s) — 구현 모델로 갈아 띄우려면 쉬어야 한다" % x["work"], wait)
        _impl_phase(record, impl)
        fl.save(record)
    out = {"flow": name, "relaunched": False}
    if down:
        launched = _relaunch(fl, record, conf, "work", fl.work_name, sid, settings_path, resume_line(t, handoff),
                             "resumed_at")
        record.pop("paused", None)
        fl.save(record)
        notice("작업 긱 %s 을 같은 대화(세션 %s)로 다시 띄웠다 — 새 탭 %s" % (fl.work_name, launched["session_id"],
                                                                launched["handle"]))
        out.update({"relaunched": True, "session_id": launched["session_id"], "pid": launched["pid"],
                    "handle": launched["handle"]})
    keep_watch(fl)
    if not handoff:
        out.update({"review_gig": None, "tab_closed": False, "send_to": None, "text": None, "sent": False,
                    "how": "다시 띄운 긱이 첫 글로 하던 단계를 이어 간다 — 보낼 글은 없다"})
        return out
    entry = record["gigs"].get("review") or {}
    stopped = packages.call("gig", "stop", home=record["home"], worktree=fl.worktree, name=fl.review_name, at=fl.at)
    closed = None
    if entry.get("handle"):
        closed = close_gig_tab(fl, entry, stopped)
    record["gigs"]["review"] = None
    record["resumed"] = reviews[-1]["sha"]
    fl.save(record)
    main_py = os.path.join(code_dir(fl), "main.py")
    text = ("[%s → %s] 설계 검토 끝: %s/plan-review.md — 지적마다 plan.md '## 설계 검토 처리'에 처리를 적고 "
            "`python3 %s step test` 로 이어 간다. plan 을 다시 커밋할 때는 plan.md 에 '## %s' 절이 있어야 한다"
            "(범위 밖 파일·설정에 필요한 변경을 '- <무엇을> · <왜> · <누가 넣어야 하나>' 로, 없으면 '- 없음')"
            % (fl.lead, fl.work_name, fl.folder, main_py, fl.rules["plan_outside"]["section"]))
    if t.get("upsized") and any(s["step"] in ("test", "run") for s in t["steps"]):
        text += (" — 크기를 normal 로 올린 흐름이라 이미 구현한 것도 돌아가 받는다: 지적 처리(고칠 것은 fix 커밋)를 마치면 "
                 "`python3 %s step review` 로 리뷰어 둘(동작·문서)의 코드 검토부터 다시 done 까지 간다" % main_py)
    if swap:
        # 작업 긱을 구현 모델로 갈아 띄운다 — 쉬는 작업 긱을 곱게 내리고 같은 대화(--resume)로, 첫 글이 설계 검토 글이다
        down_now = packages.call("gig", "stop", home=record["home"], worktree=fl.worktree, name=fl.work_name, at=fl.at)
        work_entry = (record.get("gigs") or {}).get("work") or {}
        if work_entry.get("handle"):
            got = close_gig_tab(fl, work_entry, down_now)
            if got["closed"] or got["gone"]:
                work_entry["handle"] = None
        launched = _relaunch(fl, record, conf, "work", fl.work_name, sid, settings_path, text, "resumed_at")
        notice("작업 긱 %s 을 구현 모델 %s 로 같은 대화(세션 %s)에서 갈아 띄웠다 — 설계 검토 글을 첫 글로 넘겼다"
               % (fl.work_name, swap, launched["session_id"]))
        out.update({"review_gig": stopped.get("process"), "tab_closed": bool(closed and closed["closed"]),
                    "send_to": fl.work_name, "text": text, "sent": True, "msg_id": None, "relaunched": True,
                    "session_id": launched["session_id"], "pid": launched["pid"], "handle": launched["handle"],
                    "model": swap, "how": SWAP_HOW})
        return out
    told = tell(fl, record, fl.work_name, text)
    out.update({"review_gig": stopped.get("process"), "tab_closed": bool(closed and closed["closed"]),
                "send_to": fl.work_name, "text": text, "sent": True, "msg_id": told["msg_id"], "how": SENT_HOW})
    return out


SWAP_HOW = ("설계 검토 뒤 구현 모델(model.work_impl)로 작업 긱을 갈아 띄우며 이 글을 첫 글로 넘겼다(sent) — 리드는 다시 보내지 "
            "않는다")


def _impl_phase(record, impl):
    """흐름 기록에 구현 단계를 적는다 — 그 단계의 모델(models.impl)과 지금 작업 긱 모델(model). 다시 띄워도(resume·reauth·move)
    gig_model 이 record model 을 따라 그 단계 모델을 지킨다."""
    record["model"] = impl
    record["phase"] = "impl"
    record.setdefault("models", {})["impl"] = impl


SENT_HOW = ("coding-job 이 이 글을 긱의 받은 편지함 소켓에 직접 보냈다(sent) — 리드는 다시 보내지 않는다. send_to·text 는 무엇을 "
            "보냈는지 알리려고 남긴다")


# ── pause ────────────────────────────────────────────────────────────

def pause(name, lead, wait=None):
    """긱(작업·리뷰)이 쉬면 곱게 내리고(gig stop — SIGTERM 하나) 탭을 닫는다. 작업 경로·브랜치·기록·세션은 그대로 두고, 긱 기록에
    pause 로 내렸다는 표시(paused)를 남긴다 — guard 가 그 흐름을 리드 차례로 되돌리지 않고 status 가 resume 을 가리킨다.
    일하는 중이면 기본은 멈춤, --wait [초] 면 쉴 때까지. 이미 내려가 있으면 그 사실만 돌려준다(오류 아님, 기록도 그대로).
    커밋 안 된 변경은 지우지 않고 notices 로 알린다. 프로젝트 쪽 정리(빌드 데몬·컨테이너)는 하지 않는다(경계 8).
    긱 기기에 닿지 못하면 밀린 명령으로 남기고 멈춘다(_reaching)."""
    return _reaching(name, lead, "pause", lambda fl: _pause(fl, name, wait))


def _pause(fl, name, wait):
    record = fl.need_record()
    t = turn(fl)
    entry = (record.get("gigs") or {}).get("work") or {}
    out = {"flow": name, "paused": False, "already_down": False, "pid": None, "session_id": entry.get("session_id"),
           "work_gig": None, "review_gig": None, "tab_closed": False}
    if t["work"] == "absent" and t["review"] == "absent":
        out["already_down"] = True
        notice("흐름 '%s' 의 긱은 이미 내려가 있다 — 다시 띄우려면 `coding-job resume %s`" % (name, name))
        return out
    if t.get("stale_token") and not (t["work"] in REST and t["review"] in REST):
        # 계정이 어긋난 긱(리드가 토큰을 옮겼다)은 옛 토큰의 한도 대기 화면에서 일하는 중으로 보여 쉬지 않는다 — 기다리지 않는다
        text = ("긱(%s)의 계정이 리드와 어긋났다(stale_token) — 한도에 막혀 멈춘 긱도 일하는 중으로 보여 쉬지 않는다. "
                "`coding-job reauth %s --now` 로 리드 계정으로 같은 대화를 다시 띄운다" % ("·".join(t["stale_token"]), name))
        notice(text)
        raise Stop("긱이 일하는 중이다(작업 긱 %s, 리뷰 긱 %s) — %s" % (t["work"], t["review"], text),
                   result=dict(out, stale_token=t["stale_token"]))
    rested(fl, t, lambda x: x["work"] in REST and x["review"] in REST,
           lambda x: "긱이 일하는 중이다(작업 긱 %s, 리뷰 긱 %s) — 쉴 때 다시" % (x["work"], x["review"]), wait)
    home = record["home"]
    for role, gig_name in (("review", fl.review_name), ("work", fl.work_name)):
        stopped = packages.call("gig", "stop", home=home, worktree=fl.worktree, name=gig_name, at=fl.at)
        out["%s_gig" % role] = stopped.get("process")
        if role == "work":
            out["pid"] = stopped.get("pid")
        gig = (record.get("gigs") or {}).get(role) or {}
        if gig.get("handle"):
            got = close_gig_tab(fl, gig, stopped)
            out["tab_closed"] = got["closed"] or out["tab_closed"]
            if got["closed"] or got["gone"]:
                gig["handle"] = None  # 닫지 않은 탭은 기록에 둔다 — 다음에 다시 띄우거나 치울 때 다시 본다
    # 건 때를 남긴다(at 은 사람이 읽는 꼴, time 은 유닉스 초) — guard 가 검증 기록의 시작·끝과 견주어 pause 뒤에도 리드가
    # 기다리는 검증인지 가린다(pause 전에 끝난 검증은 pause 가 덮는다)
    record["paused"] = {"at": _now(), "time": time.time(), "pid": out["pid"], "session_id": out["session_id"]}
    fl.save(record)
    if fl.machine:
        # 다른 기기의 긱 — 리드 쪽 사실 기록(facts.json)을 내린 뒤의 것으로 다시 쓴다. 내리기 전에 모은 것(긱 쉼)이 남으면 리드
        # 턴 끝 훅이 내려 둔 흐름을 긱이 떠 있는 것으로 본다(status 는 기다릴 것이 없는 pause 흐름에 다시 닿지 않는다)
        probe(fl, record)
    watch.stop(fl)  # pause 된 흐름은 지켜보지 않는다(되풀이도 안 함) — resume 이 다시 붙인다
    if verify_running(t):
        keep_watch(fl, waiting=True)  # 단 도는 검증은 그대로 기다린다 — 끝을 알리고 지켜보기가 스스로 끝난다
    out["paused"] = True
    dirty = [l for l in place.ok(fl.worktree, "status", "--porcelain", at=fl.at).splitlines() if l.strip()]
    if dirty:
        notice("커밋 안 된 변경 %d개가 작업 경로에 남아 있다(%s) — 지우지 않았다" % (len(dirty), fl.worktree))
    notice("흐름 '%s' 의 긱을 내렸다 — `coding-job resume %s` 로 같은 대화로 다시 띄운다" % (name, name))
    return out


# ── narrow(긱 — done 전 좁은 검사, libs/narrow.py) ───────────────────

def narrow():
    """긱 작업 경로에서 설정 verify.narrow 의 좁은 검사를 흐름이 바꾼 곳에 맞춰 돌리고 증거(규칙 narrow.file)를 흐름 기록 폴더에 쓴다 —
    done 관문 narrow-checked 가 그 증거를 본다. 설정은 리드 작업 경로의 것(그 기기에 리드 작업 경로가 없으면 긱 작업 경로의 커밋된
    설정 — 같은 저장소의 같은 자리)."""
    fl = place.here_gig()
    if fl is None:
        raise Stop("coding-job narrow 는 긱 작업 경로(브랜치 gig/<리드>/<흐름>)에서 부른다")
    base = fl.lead_worktree if os.path.isdir(fl.lead_worktree) else fl.worktree
    conf = place.settings(base, fl.lead, fl.records_root)
    got = narrowing.run(fl.worktree, fl.name, fl.rules, fl.folder, _req_parent(fl), conf["verify"]["narrow"],
                        fl.rules["narrow"]["file"])
    return dict(got, flow=fl.name, settings=conf["_file"])


# ── inspect ──────────────────────────────────────────────────────────

def inspect(name, lead):
    fl = place.here_gig() if name is None else _lead_flow(name, lead)
    if fl is None:
        raise Stop("긱 작업 경로 밖에서는 흐름 이름을 준다: coding-job inspect <이름>")
    if not fl.at.isdir(fl.worktree):
        raise Stop("긱 작업 경로가 없다(%s) — 이미 합쳐 치운 흐름이면 끝 확인은 merge 때 했다(리드 브랜치의 '%s merge:' 커밋)"
                   % (fl.worktree, fl.name))
    record = fl.record()
    got = packages.call("inspect", "run", worktree=fl.worktree, lead=fl.lead, flow=fl.name, rules=rules_at(fl),
                        base=(record or {}).get("lead_branch"), records=moved_root(fl), at=fl.at)
    for text in got.get("warnings") or []:
        notice(text)
    root = os.path.join(fl.worktree, fl.folder)
    code = packages.call("review", "check", root=root, findings="review.md#지적", handling="review.md#처리", at=fl.at)
    seen_checks = [("코드 검토", code)]
    if got.get("size") != "small":  # 작은 흐름은 설계 검토가 없다(plan-review.md 없음) — 크기는 커밋으로 안다, 모르면 normal
        plan = packages.call("review", "check", root=root, findings="plan-review.md#지적",
                             handling="plan.md#설계 검토 처리", at=fl.at)
        seen_checks.insert(0, ("설계 검토", plan))
    problems = []
    for label, seen in seen_checks:
        problems += ["%s: %s" % (label, p) for p in seen["problems"]]
        problems += ["%s: 처리가 없는 지적 %s" % (label, i) for i in seen["unhandled"]]
    warnings = list(got.get("warnings") or [])
    seen_fixed = FixedCommits(fl)
    for item in code["handled"]:
        if item["how"] != "고침":
            continue
        sha = re.match(r"^([0-9a-f]{7,40})\b", item["why"])
        ok, said = seen_fixed.find(sha.group(1)) if sha else (False, None)
        if ok:
            if said:
                warnings.append("코드 검토: %s 의 '고침' 근거 %s" % (item["id"], said))
                notice(warnings[-1])
            continue
        problems.append("코드 검토: %s 의 '고침' 근거는 이 브랜치의 커밋 해시로 시작해야 한다: %s%s"
                        % (item["id"], item["why"], " — " + said if said else ""))
    checks = got["checks"] + [{"n": 4, "name": "검토 지적 처리", "ok": not problems, "problems": problems}]
    checks.sort(key=lambda c: c["n"])
    return {"flow": fl.name, "worktree": fl.worktree, "ok": all(c["ok"] for c in checks), "checks": checks,
            "warnings": warnings}


UNREACHED = 255  # ssh 가 그 기기에 닿지 못했을 때의 종료 코드(git 은 이 값으로 끝나지 않는다 — git 의 멈춤은 128)


class _Reach(object):
    """다른 기기의 At 을 감싸 그 기기에 닿지 못한 명령(종료 코드 UNREACHED)을 기억한다 — 끝 확인의 '못 찾음'이 판정인지 닿지 못한
    것인지 가린다."""

    def __init__(self, at):
        self._at = at
        self.lost = None

    def __getattr__(self, name):
        return getattr(self._at, name)

    def run(self, argv, *args, **kw):
        done = self._at.run(argv, *args, **kw)
        if done.returncode == UNREACHED and not self._at.local and self.lost is None:
            self.lost = done
        return done


class FixedCommits(object):
    """'고침' 근거 해시가 이 브랜치의 커밋인가 — 차례: ① 그 해시가 HEAD 의 조상 ② rebase 기록 본문의 짝 표를 사슬로 따라간 새 해시가
    조상 ③ (짝 표가 없다 — 짝 표 전의 옛 흐름이나 흐름 밖 도구의 리베이스) 옛 객체가 긱 저장소에, 다른 기기의 긱이면 리드 저장소
    (check 가 가져온 긱 커밋)에라도 남아 있으면 그 patch-id 와 같은 흐름 커밋. 못 찾으면 고칠 길(후보)을 돌려준다 — 단 못 찾은 까닭이
    긱 기기에 닿지 못한 것이면 판정하지 않고 멈춘다(review.md 를 고칠 일이 아니다). 옛 객체로 보니 같은 변경이 가지에 없으면(리베이스가
    잃었다) 막는다. 흐름 기록 파일 속 해시는 고쳐 쓰지 않는다 — 긱이 쓴 기록은 그대로, 읽는 쪽이 짝 표로 푼다."""

    def __init__(self, fl):
        self.fl = fl
        self.at = _Reach(fl.at)
        self._table = self._ids = self._rows = None
        try:
            self.cut = _req_parent(fl)
        except Stop:
            self.cut = None  # 닿지 못해 못 읽었으면 거절 전에 need_reach 가 멈춘다

    def _git(self, *args):
        return place.git(self.fl.worktree, *args, at=self.at)

    def _mine(self, sha):
        return self._git("merge-base", "--is-ancestor", sha, "HEAD").returncode == 0

    def _full(self, sha):
        done = self._git("rev-parse", "--verify", "--quiet", sha + "^{commit}")
        return done.stdout.strip() if done.returncode == 0 else None

    def rows(self):
        if self._rows is None:
            self._rows = rewrites.commits(self.at, self.fl.worktree, "%s..HEAD" % self.cut) if self.cut else []
        return self._rows

    def need_reach(self):
        """거절하기 전에 — 이 판정의 git 이 긱 기기에 닿았나. 닿지 못했으면(도중에 기기가 잠듦 등) 멈춘다."""
        lost = self.at.lost
        if lost is None:
            probe = self._git("rev-parse", "--verify", "HEAD")
            lost = probe if probe.returncode != 0 else None
        if lost is not None:
            raise Stop("'고침' 근거 해시를 가리지 못했다 — %s 기기의 긱 작업 경로에서 git 이 돌지 않았다(종료 코드 %d: %s). "
                       "판정이 아니라 닿지 못한 것이다 — 기기에 닿으면 다시 부른다(review.md 는 고치지 않는다)"
                       % (self.fl.machine or "이", lost.returncode,
                          (lost.stderr or lost.stdout or "").strip()[:300]))

    def _old(self, sha, full):
        """옛 객체를 읽을 자리 (at, 저장소, 40자, 알림 꼬리) — 긱 저장소, 없으면 다른 기기의 긱일 때 리드 저장소. 없으면 None."""
        if full:
            return self.at, self.fl.worktree, full, ""
        if self.fl.at.local:
            return None
        done = place.git(self.fl.lead_worktree, "rev-parse", "--verify", "--quiet", sha + "^{commit}")
        if done.returncode != 0:
            return None
        return LOCAL, self.fl.lead_worktree, done.stdout.strip(), ", 리드 저장소의 옛 객체로"

    def find(self, sha):
        """(이 브랜치의 커밋인가, 알림 또는 고칠 길)."""
        full = self._full(sha)
        if full and self._mine(full):
            return True, None
        if self._table is None:
            self._table = rewrites.table(self.at, self.fl.worktree, self.fl.name)
        for new in rewrites.follow(self._table, full or sha):
            if self._mine(new):
                return True, "%s 는 rebase 로 %s 가 됐다(rebase 기록의 짝 표) — 같은 커밋으로 본다" % (sha, new[:11])
        title = None
        old = self._old(sha, full) if self.cut else None
        if old:
            at, where, old_full, tail = old
            if self._ids is None:
                self._ids = dict((pid, s) for s, pid in reversed(list(
                    rewrites.patch_ids(self.at, self.fl.worktree, "%s..HEAD" % self.cut).items())))
            pid = rewrites.patch_ids(at, where, "%s^!" % old_full).get(old_full)
            if pid and pid in self._ids:
                return True, ("%s 는 rebase 로 %s 가 됐다(patch-id 가 같다%s) — 같은 커밋으로 본다"
                              % (sha, self._ids[pid][:11], tail))
            title = place.git(where, "log", "-1", "--format=%s", old_full, at=at).stdout.strip()
        found = self._candidates(title)
        self.need_reach()
        if not found and old:
            return False, None
        return False, ("rebase 로 해시가 바뀌었으면 %s/review.md 의 그 해시를 새 해시(%s)로 고쳐 커밋한 뒤 done 을 다시 남긴다"
                       " — 코드 트리가 같으면 앞 pass 가 유효라 merge 를 바로 다시 부른다"
                       % (self.fl.folder, ", ".join("%s %s" % (s[:11], t) for s, t in found) if found
                          else "후보를 못 찾았다 — git log 로 같은 고침 커밋을 찾는다"))

    def _candidates(self, title):
        """같은 제목의 흐름 커밋. 제목을 모르면(옛 객체가 없다) 마지막 코드 검토(review 단계) 뒤 코드를 바꾼 흐름 커밋."""
        rows = self.rows()
        if title is not None:
            return [(s, t) for s, t in rows if t == title]
        reviews = [i for i, (_, t) in enumerate(rows) if t.startswith("%s review: " % self.fl.name)]
        out = []
        for s, t in rows[reviews[-1] + 1:] if reviews else []:
            files = self._git("diff-tree", "--no-commit-id", "--name-only", "-r", s).stdout.split()
            if any(not f.startswith(self.fl.folder.rstrip("/") + "/") for f in files):
                out.append((s, t))
        return out


# ── check · pass ─────────────────────────────────────────────────────

VERIFY_ENV = ("CODING_TOOLS_CODING_JOB_TREE", "CODING_TOOLS_CODING_JOB_COMMIT", "CODING_TOOLS_CODING_JOB_NAME",
              "CODING_TOOLS_CODING_JOB_WORKTREE", "CODING_TOOLS_CODING_JOB_REPO", "CODING_TOOLS_CODING_JOB_LOG")
# 검증 명령에 넘기는 자리 표시 값 — 기록(state.json env)·다른 기기의 env 낱말에는 이것만


def _filled(command, fl, tree, commit, log=None, repo=None):
    """검증 명령의 자리 표시를 바꾼 argv 와 환경(같은 값을 VERIFY_ENV 이름으로). repo: 명령이 도는 기기에서 그 커밋을 가진 저장소의
    절대 경로({repo}) — 주지 않으면 긱이 있는 기기의 본 저장소(같은 기기면 리드 작업 경로)."""
    repo = repo or fl.root
    values = {"tree": tree, "commit": commit, "flow": fl.name, "worktree": fl.worktree, "repo": repo}
    env = dict(os.environ, CODING_TOOLS_CODING_JOB_TREE=tree, CODING_TOOLS_CODING_JOB_COMMIT=commit, CODING_TOOLS_CODING_JOB_NAME=fl.name,
               CODING_TOOLS_CODING_JOB_WORKTREE=fl.worktree, CODING_TOOLS_CODING_JOB_REPO=repo)
    if log is not None:
        values["log"] = log
        env["CODING_TOOLS_CODING_JOB_LOG"] = log
    return [place.fill(a, **values) for a in command], env


def bring_gig_commit(fl, commit):
    """긱 커밋을 리드 저장소의 고정 ref(place.gig_ref — refs/coding-job/gig/<리드>/<흐름>)로 가져온다. 다른 기기의 긱이면 묶음(libs/bundle.py
    carry — 리드 저장소에 이미 있는 HEAD 는 뺀다), 같은 기기면 같은 저장소라 ref 만 맞춘다(같은 길). 가져온 긱 브랜치 끝이 맡길
    커밋이 아니면 멈춘다."""
    source = "refs/heads/" + fl.branch
    tips = bundle.carry(fl.at, fl.worktree, LOCAL, fl.lead_worktree, [(source, place.gig_ref(fl))], have=("HEAD",))
    if tips[source] != commit:
        raise Stop("긱 브랜치 끝(%s)이 맡길 커밋(%s)이 아니다 — 긱 작업 경로가 브랜치 위에 있지 않다" % (tips[source][:12], commit[:12]))


LEAD_FAILED = {"submit": "리드 쪽 검사를 맡기지 못했다", "confirm": "리드 쪽 확인 명령을 돌리지 못했다",
               "status": "리드 쪽 상태 명령을 돌리지 못했다"}
NOT_RUN = (126, 127)  # 셸이 명령을 못 찾음(127)·실행할 수 없음(126) — 명령이 돌지 않은 것
NO_STATUS = ("밖에 맡긴 검증의 끝을 알릴 길이 없다(verify.status) — 지켜보기는 맡긴 검증이 끝났는지 모른다. 설정 %s 의 verify.status 에 "
             "상태 명령(종료 코드 0 통과·10 실패·11 도는 중·12 죽음)을 적으면 끝을 리드에게 알린다")
STATUS_LINE_MAX = 200  # 알림 글에 덧붙이는 상태 명령 표준 출력 첫 줄의 길이 한계


def no_status_notice(conf):
    """밖에 맡기는 길인데 상태 명령(verify.status)이 비었으면 notices 에 한 줄 — open·check."""
    if place.verify_way(conf) == "outside" and not conf["verify"]["status"]:
        notice(NO_STATUS % conf["_file"])


def check_body(fl, sha):
    """check 커밋 본문의 코드 트리·맡긴 커밋(40자) — 상태 명령의 {tree}·{commit}. 못 읽으면 (None, None)."""
    try:
        body = place.ok(fl.worktree, "log", "-1", "--format=%B", sha, at=fl.at)
    except Stop:
        return None, None
    tree = re.search(fl.rules["verify"]["tree_line"], body, re.M)
    commit = re.search(r"^커밋: ([0-9a-f]{40,64})$", body, re.M)
    return (tree.group("tree") if tree else None), (commit.group(1) if commit else None)


def outside_status(fl, conf, tree, commit, timeout=None):
    """밖에 맡긴 검증의 상태 명령(verify.status)을 한 번 부른다 — verify.at 의 자리에서(lead 면 긱 커밋을 다시 가져오지 않는다:
    check 가 이미 ref 로 가져왔다). 돌려주는 것 {state, exit_code, line, why}: state 는 place.STATUS_CODES 의 값, 또는 unrun
    (명령을 돌리지 못함 — 실행 실패·126/127·정의 밖 종료 코드·시간 한계 timeout 초 넘음, 끝으로 치지 않는다). line 은 표준 출력의
    첫 줄(없으면 None). timeout 은 이 기기에서 띄운 명령(같은 기기면 그 명령, 다른 기기면 닿는 법 앞머리 — ssh 와 그 자식)에 건다."""
    try:
        done = _verify_done(conf["verify"]["status"], fl, tree, commit, conf["verify"]["at"], "status", bring=False,
                            timeout=timeout)
    except Stop as error:
        return {"state": "unrun", "exit_code": None, "line": None, "why": str(error).splitlines()[0][:STATUS_LINE_MAX]}
    lines = [l.strip() for l in (done.stdout or "").splitlines() if l.strip()]
    line = lines[0][:STATUS_LINE_MAX] if lines else None
    state = place.STATUS_CODES.get(done.returncode)
    if state is None:
        why = ("명령을 찾지 못했거나 실행할 수 없다" if done.returncode in NOT_RUN else "약속 밖 종료 코드")
        return {"state": "unrun", "exit_code": done.returncode, "line": line,
                "why": "%s(종료 코드 %d)" % (why, done.returncode)}
    return {"state": state, "exit_code": done.returncode, "line": line, "why": None}


def _verify(command, fl, tree, commit, where="gig", what="submit"):
    done = _verify_done(command, fl, tree, commit, where, what)
    return done.returncode, (done.stdout.strip() + "\n" + done.stderr.strip()).strip()[-800:]


def _verify_done(command, fl, tree, commit, where="gig", what="submit", bring=True, timeout=None):
    """밖에 맡기는 길(verify.submit·confirm). where(설정 verify.at) "gig" — 긱이 있는 기기의 긱 작업 경로에서(다른 기기면 자리 표시
    값을 env 낱말로 앞에 붙인다), "lead" — 긱 커밋을 리드 저장소의 고정 ref 로 가져온 뒤 **이 프로세스가 도는 리드 기기**의 리드
    작업 경로에서({repo} 는 리드 작업 경로). lead 길은 명령을 돌리지 못하면(긱 커밋을 못 가져옴·이 기기에 없는 명령·셸이 못 찾음
    126/127·다른 기기 긱인데 {worktree} — 리드 기기에는 긱 작업 경로가 없다) 종료 코드로 돌려주지 않고 LEAD_FAILED[what] 로
    멈춘다 — 돌았는지 모르는 것을 맡겼다고 적지 않게. 다른 기기 긱이면 CODING_TOOLS_CODING_JOB_WORKTREE 도 넘기지 않는다.
    돌려주는 것: 끝난 프로세스(returncode·stdout·stderr). bring=False 면 lead 길에서 긱 커밋을 다시 가져오지 않는다(상태 명령).
    timeout(초): 두 길 모두 명령 한 번에 거는 시간 한계(libs/at.py — 넘으면 끊고 멈춘다, 상태 명령만 쓴다)."""
    if where == "lead":
        failed = LEAD_FAILED[what]
        if fl.machine and any("{worktree}" in a for a in command):
            raise Stop("%s: 긱이 다른 기기(%s)에 있어 리드 기기에는 긱 작업 경로가 없다 — 명령의 {worktree} 를 {repo}·{commit} 으로 "
                       "바꾼다(명령: %s)" % (failed, fl.machine, " ".join(command)))
        try:
            if bring:
                bring_gig_commit(fl, commit)
        except Stop as error:
            raise Stop("%s: 긱 커밋을 리드 저장소로 가져오지 못했다: %s" % (failed, error))
        argv, env = _filled(command, fl, tree, commit, repo=fl.lead_worktree)
        if fl.machine:
            env.pop("CODING_TOOLS_CODING_JOB_WORKTREE", None)
        try:
            done = LOCAL.run(argv, cwd=fl.lead_worktree, env=env, timeout=timeout)
        except Stop as error:
            raise Stop("%s: 리드 기기(이 기기)에서 명령을 실행하지 못했다 — %s" % (failed, error))
        out = (done.stdout.strip() + "\n" + done.stderr.strip()).strip()[-800:]
        if done.returncode in NOT_RUN:
            raise Stop("%s: 리드 기기(이 기기)에서 명령을 찾지 못했거나 실행할 수 없다(종료 코드 %d) — 명령이 돌지 않았다:\n%s"
                       % (failed, done.returncode, out))
        return done
    argv, env = _filled(command, fl, tree, commit)
    if not fl.at.local:
        argv = ["env"] + ["%s=%s" % (k, v) for k, v in sorted(env.items()) if k in VERIFY_ENV] + argv
    try:
        done = fl.at.run(argv, cwd=fl.worktree, env=env if fl.at.local else None, timeout=timeout)
    except Stop as error:
        raise Stop("검증 명령을 부르지 못했다: %s" % error)
    return done


def check(name, lead, wait=None, again=False):
    fl = _lead_flow(name, lead)
    fl.need_record()
    not_member(fl)
    can = packages.call("guard", "can", rules=rules_at(fl), records=moved_root(fl), worktree=fl.worktree, step="check",
                         at=fl.at)
    if not can["ok"]:
        raise Stop("check 를 할 수 없다: %s" % "; ".join(can["problems"]))
    keep_watch(fl)
    t = turn(fl)
    no_rebase(t, name)
    rested(fl, t, lambda x: x["work"] in REST, lambda x: "작업 긱이 아직 일한다(%s)" % x["work"], wait)
    need_clean(fl)
    head = place.ok(fl.worktree, "rev-parse", "HEAD", at=fl.at)
    tree = place.code_tree(fl.worktree, head, fl.rules, fl.at)
    conf = place.settings(fl.lead_worktree, fl.lead, fl.records_root)
    if not again:
        found, _ = _reusable(fl, t, conf, head)
        if found is not None:
            return _record_reuse(fl, found, tree, head)
    if place.verify_way(conf) == "run":
        return _check_run(fl, t, conf, tree, head, again)
    if not again:
        same = _same_tree_pass(fl, t)
        if same is not None:
            return _record_same(fl, same, tree, head)
    if again:
        raise Stop("--again 은 흐름이 직접 돌리는 검증(verify.run)에만 쓴다 — 설정 %s 에 verify.run 이 없다" % conf["_file"])
    submit = conf["verify"]["submit"]
    note = "맡기는 명령 없음(건너뜀)"
    if submit:
        code, out = _verify(submit, fl, tree, head, conf["verify"]["at"], "submit")
        if code != 0:
            raise Stop("맡기는 명령이 실패했다(종료 코드 %d) — check 를 남기지 않는다:\n%s" % (code, out))
        note = "맡김: %s" % " ".join(submit)
    else:
        notice("맡기는 명령 없음(verify.submit 이 비었다, 설정 %s) — 검증은 리드가 손으로 맡긴 것으로 보고 check 만 남겼다"
               % conf["_file"])
    no_status_notice(conf)
    made = packages.call("merge", "record", worktree=fl.worktree, title="%s check: 검증을 맡김" % name,
                         body="코드 트리: %s\n커밋: %s\n%s" % (tree, head, note), at=fl.at)
    # submitted: 맡기는 명령이 실제로 돌아 종료 0 을 냈을 때만 참(돌지 못했거나 0 이 아니면 위에서 멈춘다). at: 그 명령이 돈 자리
    return {"flow": name, "tree": tree, "commit": made["commit"], "submitted": bool(submit), "at": conf["verify"]["at"],
            "note": note}


# ── 흐름이 직접 돌리는 검증(verify.run) ─────────────────────────────
# 기록 꼴의 정본은 src/rules/coding-job.json 의 verify. 쓰는 것은 떼어 띄운 러너(libs/verify_runner.py), 상태 가림은
# 공용 libs/verifyrec.py(리드 턴 끝 훅 guard 와 같은 판정 한 벌).

RUNNER = os.path.join(PACKAGE_DIR, "libs", "verify_runner.py")
RUNNER_START_SECONDS = 30  # 러너가 떠서 pid 를 적기를 기다리는 한계 — 환경과 무관한 안전 한계
RUNNER_START_POLL = 0.05
TAIL_LINES = 20  # 실패 때 사람에게 보여 줄 로그 끝 줄 수(해석하지 않는다)


def verify_running(t):
    """차례(turns 한 줄)의 마지막 단계가 check 이고 흐름이 직접 돌린 그 검증이 도는 중인가 — pause 가 지켜보기를 남길 까닭."""
    return t.get("last") == "check" and (t.get("verify") or {}).get("state") == "running"


def verify_state(fl, tree):
    """그 코드 트리의 검증 기록 상태 — 검증이 도는 기기(긱이 있는 기기)의 본 저장소 자리에서 판정한다(pid 가 살았는지도 그 기기에서).
    다른 기기면 그 기기의 coding-job verify-state 를 부른다(같은 판정 libs/verifyrec.py)."""
    if fl.at.local:
        return verifyrec.state_at(fl.rules, fl.root, tree)
    moved = ["--records", moved_root(fl)] if moved_root(fl) else []
    done = fl.at.run([fl.at.python(), os.path.join(code_dir(fl), "main.py"), "verify-state", "--root", fl.root,
                      "--tree", tree] + moved)
    if done.returncode != 0:
        raise Stop("그 기기(%s)의 검증 기록을 읽지 못했다: %s" % (fl.machine, done.stderr.strip()))
    return json.loads(done.stdout)


def _save_json(path, data):
    import tempfile
    fd, tmp = tempfile.mkstemp(prefix=".state.", dir=os.path.dirname(path))
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    os.replace(tmp, path)


def _forget(path):
    try:
        os.remove(path)
    except OSError:
        pass


def _launch(fl, conf, tree, head):
    """검증 명령을 러너로 감싸 **긱이 있는 기기에서** 새 세션으로 떼어 띄우고(러너의 --spawn — 같은 기기도 같은 길), 러너가 pid 를
    적으면 돌아온다(검증이 끝나길 기다리지 않는다). 기록 자리는 그 기기의 본 저장소 아래(리드 작업 경로와 같은 꼴).
    돌려주는 것: 러너 pid 와 기록 자리 {pid, folder, state_file, log}. 띄우지 못하면(기록 자리를 못 씀·러너가 pid 를 적기 전에
    끝남·한계 안에 안 뜸) 이번 기록을 남기지 않고(상태 none — check 를 다시 부르면 다시 띄운다) Stop(result 에 기록 자리)."""
    seen = verify_state(fl, tree)
    folder = seen["folder"]
    rule = fl.rules["verify"]
    state_path, log = os.path.join(folder, rule["state"]), os.path.join(folder, rule["log"])
    where = {"pid": None, "folder": folder, "state_file": state_path, "log": log}
    argv, env = _filled(conf["verify"]["run"], fl, tree, head, log)
    data = {"tree": tree, "flow": fl.name, "commit": head, "command": argv, "cwd": fl.worktree, "log": log,
            "started": time.time(), "started_at": _now(), "pid": None, "ended": None, "ended_at": None, "exit_code": None,
            "env": dict((k, v) for k, v in env.items() if k in VERIFY_ENV)}  # 리드 쪽 조절 값(지켜보기 등)은 싣지 않는다
    try:
        if fl.at.local:
            os.makedirs(folder, exist_ok=True)
            with open(log, "w", encoding="utf-8"):
                pass  # 다시 돌리면 옛 로그를 비운다
            _save_json(state_path, data)
        else:
            fl.at.write(log, "")
            fl.at.write(state_path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    except (OSError, Stop) as error:
        _forget_at(fl, state_path)
        raise Stop("검증 기록 자리를 쓰지 못했다(%s): %s" % (folder, error), result={"runner": where})
    runner = os.path.join(code_dir(fl), "libs", "verify_runner.py")
    done = fl.at.run([fl.at.python(), runner, "--spawn", state_path])
    if done.returncode == 0:
        try:
            where["pid"] = json.loads(done.stdout.strip().splitlines()[-1]).get("pid")
        except (ValueError, IndexError):
            where["pid"] = None
        return where
    _forget_at(fl, state_path)
    raise Stop((done.stderr.strip() or "검증 러너를 띄우지 못했다(종료 코드 %d)" % done.returncode)
               + ("" if fl.at.local else " (%s 기기)" % fl.machine), result={"runner": where})


def _forget_at(fl, path):
    if fl.at.local:
        _forget(path)
    else:
        fl.at.remove(path)


def _check_run(fl, t, conf, tree, head, again):
    """verify.run 길의 check. 같은 코드 트리의 기록이 도는 중이면 새로 띄우지 않고, 끝난 기록이 있으면 --again 일 때만 다시
    띄운다. check 빈 커밋은 마지막 check 가 다른 코드 트리를 맡겼을 때(또는 처음)만 남긴다.
    차례는 커밋 → 띄우기: 막 뜬 검증 명령이 같은 작업 경로의 index 를 잠가 check 커밋이 index.lock 으로 깨지지 않게, 그리고
    커밋이 실패하면 검증을 띄우지 않게. 커밋은 됐는데 띄우기가 실패하면 기록을 남기지 않고(상태 none) 멈춘다 — 결과 JSON 에
    남은 커밋과 기록 자리, check 를 다시 부르면(--again 도 같다) 같은 코드 트리라 커밋은 겹치지 않고 띄우기만 한다."""
    seen = verify_state(fl, tree)
    launch = False
    if seen["state"] == "running":
        notice("같은 코드 트리의 검증이 이미 도는 중이다(%s분째, pid %s, 로그 %s) — 새로 띄우지 않았다. 끝나면 "
               "`coding-job pass %s`(기다리려면 --wait)" % (seen["minutes"], seen["pid"], seen["log"], fl.name))
    elif seen["state"] in ("passed", "failed", "dead") and not again:
        if seen["state"] == "passed":
            notice("이미 통과 — `coding-job pass %s`. 이 코드 트리의 검증은 종료 코드 0으로 끝났다(로그 %s) — 새로 띄우지 않았다"
                   % (fl.name, seen["log"]))
        else:
            what = ("실패했다(종료 코드 %s)" % seen["exit_code"]) if seen["state"] == "failed" else "끝나기 전에 죽었다"
            notice("이 코드 트리의 검증은 이미 %s(로그 %s) — 새로 띄우지 않았다. 같은 코드를 다시 돌리려면 "
                   "`coding-job check %s --again`" % (what, seen["log"], fl.name))
    else:
        launch = True
    last = _latest(t, "check")
    if last is not None and place.body_tree(fl.worktree, last["sha"], fl.at) == tree:
        commit = last["sha"]
    else:
        commit = packages.call("merge", "record", worktree=fl.worktree, title="%s check: 검증을 띄움" % fl.name,
                               body="코드 트리: %s\n커밋: %s\n돌림: %s" % (tree, head, " ".join(conf["verify"]["run"])),
                               at=fl.at)["commit"]
    out = {"flow": fl.name, "tree": tree, "commit": commit, "submitted": True, "launched": False,
           "note": "돌림: %s" % " ".join(conf["verify"]["run"]), "verify": None, "runner": None}
    if launch:
        try:
            out["runner"] = _launch(fl, conf, tree, head)
        except Stop as error:
            out["runner"] = (getattr(error, "result", None) or {}).get("runner")
            out["submitted"] = False  # 띄우지 못했다 — 맡겼다고 하지 않는다(같은 트리의 기록도 없다)
            raise Stop("check 커밋은 남겼다(%s) — 검증은 띄우지 못했다: %s. 기록은 남기지 않았다(상태 none). 까닭을 고친 뒤 "
                       "`coding-job check %s` 를 다시 부르면 띄운다(같은 코드 트리라 check 커밋은 겹치지 않는다)"
                       % (commit, error, fl.name), result=out)
        out["launched"] = True
        try:
            out["verify"] = verify_state(fl, tree)
        except Stop as error:  # 검증은 이미 떴다 — 멈추지 않고 띄운 것을 알린다
            notice("검증은 띄웠다(러너 pid %s, 기록 %s, 로그 %s) — 상태를 다시 읽지 못했다: %s"
                   % (out["runner"]["pid"], out["runner"]["state_file"], out["runner"]["log"], error))
    else:
        out["verify"] = verify_state(fl, tree)
    if (out["verify"] or {}).get("state") == "running":
        keep_watch(fl, waiting=True)  # pause 인 흐름이라도 검증 끝은 알린다(앞의 keep_watch 는 pause 면 붙이지 않는다)
    return out


def verify_wait():
    """pass --wait 에 초를 주지 않을 때 검증이 끝나길 기다리는 한계(초) — 조절 값 CODING_TOOLS_CODING_JOB_VERIFY_WAIT_SECONDS."""
    return int(tuning.seconds("CODING_TOOLS_CODING_JOB_VERIFY_WAIT_SECONDS"))


def _tail(path, lines=TAIL_LINES, at=None):
    if at is not None and not at.local:
        done = at.run(["tail", "-n", str(lines), path])
        return done.stdout.rstrip("\n") if done.returncode == 0 else "(로그를 읽지 못했다: %s)" % done.stderr.strip()
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - 16384))
            text = f.read().decode("utf-8", "replace")
    except OSError as error:
        return "(로그를 읽지 못했다: %s)" % error
    return "\n".join(text.splitlines()[-lines:])


def _pass_run(fl, tree, note, wait):
    """verify.run 길의 pass 판정 — 지금 코드 트리의 기록이 통과(종료 0)일 때만 (근거, 본문). 아니면 멈춘다."""
    name = fl.name
    seen = verify_state(fl, tree)
    if seen["state"] == "running" and wait is not None:
        deadline = time.time() + wait
        while seen["state"] == "running":
            if time.time() >= deadline:
                raise Stop("검증이 %d초 안에 끝나지 않았다(%s분째, 로그 %s) — pass 를 남기지 않았다" % (wait, seen["minutes"], seen["log"]))
            time.sleep(tuning.seconds("CODING_TOOLS_CODING_JOB_VERIFY_POLL_SECONDS"))
            seen = verify_state(fl, tree)
    if seen["state"] == "none":
        raise Stop("이 코드 트리의 검증 기록이 없다 — `coding-job check %s` 부터" % name)
    if seen["state"] == "running":
        raise Stop("검증이 도는 중 — %s분째(pid %s, 로그 %s). 끝난 뒤 다시 부르거나 `--wait [초]` 로 끝날 때까지 기다린다(초를 안 주면 %d초까지)"
                   % (seen["minutes"], seen["pid"], seen["log"], verify_wait()))
    if seen["state"] == "dead":
        raise Stop("검증이 끝나기 전에 죽었다(재부팅·강제 종료, 로그 %s) — `coding-job check %s --again`" % (seen["log"], name))
    if seen["state"] == "failed":
        raise Stop("검증이 실패했다(종료 코드 %s) — pass 를 남기지 않았다. 로그 %s 끝:\n%s"
                   % (seen["exit_code"], seen["log"], _tail(seen["log"], at=fl.at)))
    why = (note or "").strip() or "검증 통과(종료 코드 0, %s초)" % seen["seconds"]
    if "\n" in why:
        raise Stop("--note 는 한 줄이다")
    body = "코드 트리: %s\n근거: %s\n종료 코드: %s\n로그: %s\n걸린 시간: %s초" % (
        tree, why, seen["exit_code"], seen["log"], seen["seconds"])
    return why, body


def _latest(t, name):
    found = _steps(t, name)
    return found[-1] if found else None


UNVERIFIED = "검증 없이 넘김"  # pass 커밋 제목·본문의 표시 — status·merge 가 이것으로 가린다


def pass_(name, lead, note, unverified=None, wait=None):
    """통과 기록을 확인하고 pass 빈 커밋. 확인 명령(verify.confirm)이 비면 멈춘다 — 정말 검증 없이 넘길 때만
    unverified(까닭 한 줄)를 주고, 그 표시가 커밋 제목·본문·결과에 남는다(status·merge 결과에도 보인다)."""
    fl = _lead_flow(name, lead)
    fl.need_record()
    not_member(fl)
    can = packages.call("guard", "can", rules=rules_at(fl), records=moved_root(fl), worktree=fl.worktree, step="pass",
                         at=fl.at)
    if not can["ok"]:
        raise Stop("pass 를 할 수 없다: %s" % "; ".join(can["problems"]))
    keep_watch(fl)
    t = turn(fl)
    no_rebase(t, name)
    last_check = _latest(t, "check")
    head = place.ok(fl.worktree, "rev-parse", "HEAD", at=fl.at)
    tree = place.code_tree(fl.worktree, head, fl.rules, fl.at)
    if place.body_tree(fl.worktree, last_check["sha"], fl.at) != tree:
        raise Stop("check 뒤 코드 트리가 바뀌었다 — coding-job check %s 부터 다시" % name)
    conf = place.settings(fl.lead_worktree, fl.lead, fl.records_root)
    confirm = conf["verify"]["confirm"]
    if place.verify_way(conf) == "run":
        if unverified is not None:
            raise Stop("검증 명령(verify.run)이 설정에 있다(%s) — --unverified 는 검증 명령이 하나도 없을 때만 쓴다" % conf["_file"])
        why, body = _pass_run(fl, tree, note, wait)
        made = packages.call("merge", "record", worktree=fl.worktree, title="%s pass: %s" % (name, why), body=body,
                             at=fl.at)
        return {"flow": name, "tree": tree, "commit": made["commit"], "why": why, "unverified": False, "reason": None}
    if unverified is not None:
        reason = unverified.strip()
        if confirm:
            raise Stop("확인 명령이 있다(%s) — --unverified 는 확인 명령이 없을 때만 쓴다. 통과 기록을 남긴 뒤 pass 를 다시 부른다"
                       % conf["_file"])
        if not reason or "\n" in reason:
            raise Stop("--unverified 에는 검증 없이 넘기는 까닭을 한 줄로 준다")
        why = "%s — %s" % (UNVERIFIED, reason)
        body = "코드 트리: %s\n%s: %s" % (tree, UNVERIFIED, reason)
        notice("흐름 '%s' 을 %s(%s) — 흐름이 통과 기록을 보지 않았다" % (name, UNVERIFIED, reason))
    elif not confirm:
        raise Stop("확인 명령이 설정에 없다 — 프로젝트 설정 파일(리드 파일 .agents/coding-jobs/<리드>/settings.json 또는 공용 .agents/coding-jobs/settings.json)의 verify.confirm 에 통과 기록을 "
                   "확인하는 명령을(또는 verify.run 에 흐름이 직접 돌릴 검증 명령을) 적는다(지금 읽은 설정: %s). "
                   "정말 검증 없이 넘겨야 할 때만 --unverified \"<까닭>\" — pass 를 남기지 않았다"
                   % conf["_file"])
    else:
        code, out = _verify(confirm, fl, tree, head, conf["verify"]["at"], "confirm")
        if code != 0:
            raise Stop("통과 기록이 아직 없다(확인 명령 종료 코드 %d) — pass 를 남기지 않는다:\n%s" % (code, out))
        why = (note or "").strip() or "확인 명령 통과: %s" % " ".join(confirm)
        if "\n" in why:
            raise Stop("--note 는 한 줄이다")
        body = "코드 트리: %s\n근거: %s" % (tree, why)
        reason = None
    made = packages.call("merge", "record", worktree=fl.worktree, title="%s pass: %s" % (name, why), body=body, at=fl.at)
    return {"flow": name, "tree": tree, "commit": made["commit"], "why": why, "unverified": reason is not None,
            "reason": reason}


def unverified_reason(worktree, t, at=None):
    """마지막 pass 커밋이 검증 없이 넘긴 것이면 그 까닭, 아니면 None."""
    passed = _latest(t, "pass")
    if passed is None:
        return None
    m = re.search(r"^%s: (.+)$" % UNVERIFIED, place.ok(worktree, "log", "-1", "--format=%B", passed["sha"], at=at), re.M)
    return m.group(1).strip() if m else None


def pass_valid(fl, t):
    """(유효한가, 까닭). 마지막 pass 가 마지막 check 뒤이고, 그 코드 트리가 지금과 같아야 한다(기록 파일만 바뀐 것은 인정)."""
    passed, checked = _latest(t, "pass"), _latest(t, "check")
    if passed is None:
        return False, "pass 커밋이 없다 — coding-job check·pass 부터"
    order = [s["sha"] for s in t["steps"]]
    if checked and order.index(checked["sha"]) > order.index(passed["sha"]):
        return False, "마지막 check 뒤에 pass 가 없다 — coding-job pass 부터"
    if codetree.moved(fl.worktree, passed["sha"], fl.rules, fl.at) is not False:  # guard turns 의 차례 판정과 같은 한 벌
        return False, "pass 뒤 코드 트리가 바뀌어 pass 가 무효다 — coding-job check 부터 다시"
    return True, None


# ── 리베이스 뒤 앞 통과 재사용(libs/reuse.py) ─────────────────────────

def _reusable(fl, t, conf, head):
    """앞 통과를 다시 쓸 수 있으면 (근거(reuse.decide), None), 아니면 (None, 못 든 까닭 한 줄 또는 None) — 마지막 pass 가
    마지막 check 뒤이고 그 코드 트리가 지금과 다를 때만 본다(같으면 pass 가 그대로 유효하다). 까닭은 알림에도 남긴다(다시 도는
    까닭이 보이게 — 멈추는 merge 는 멈춤 글에 붙인다)."""
    passed, checked = _latest(t, "pass"), _latest(t, "check")
    if passed is None or checked is None:
        return None, None
    order = [s["sha"] for s in t["steps"]]
    if order.index(checked["sha"]) > order.index(passed["sha"]):
        return None, None
    if codetree.moved(fl.worktree, passed["sha"], fl.rules, fl.at) is not True:
        return None, None
    found, why = reuse.decide(fl.worktree, fl.rules, fl.name, fl.folder, passed["sha"], checked["sha"], head,
                              _req_parent(fl), conf["verify"]["reuse_never"], UNVERIFIED, fl.at,
                              overlap_ok=conf["verify"]["reuse_overlap_ok"])
    if found is not None and found["overlap_ok"]:
        found["overlap_checks"], why = _overlap_checks(fl, conf, head, found["overlap_ok"])
        if why:
            found = None
    if found is not None:
        return found, None
    why = "앞 통과를 다시 쓰지 않는다 — %s" % why
    notice(why)
    return None, why


def _same_tree_pass(fl, t):
    """맡기는 길(verify.submit)의 check 에서 앞 통과를 그대로 다시 쓸 수 있으면 그 pass 커밋, 아니면 None — 마지막 pass 가 마지막
    check 뒤이고, 검증 없이 넘긴 것이 아니며, 그 코드 트리가 지금과 같을 때(pass 뒤 흐름 기록만 고쳐 fix·done 을 다시 남겨 check
    차례가 다시 온 꼴). 흐름이 직접 돌리는 길(verify.run)은 같은 코드 트리의 검증 기록으로 이미 다시 띄우지 않는다(_check_run)."""
    passed, checked = _latest(t, "pass"), _latest(t, "check")
    if passed is None or checked is None:
        return None
    order = [s["sha"] for s in t["steps"]]
    if order.index(checked["sha"]) > order.index(passed["sha"]):
        return None
    if unverified_reason(fl.worktree, t, fl.at) is not None:
        return None
    if codetree.moved(fl.worktree, passed["sha"], fl.rules, fl.at) is not False:  # pass_valid 와 같은 한 벌
        return None
    return passed["sha"]


def _record_same(fl, passed, tree, head):
    """코드 트리가 같은 앞 통과를 다시 쓰는 check·pass 빈 커밋(맡기지 않는다). 본문의 '커밋:' 은 지금 머리 — 코드 트리가 같으니
    다음 리베이스 재사용(reuse.decide)의 근원으로 그대로 쓴다."""
    why = "%s: 앞 통과 %s, 코드 트리 같음(그 뒤 흐름 기록만 바뀜)" % (reuse.REUSE_LINE, passed[:12])
    text = "코드 트리: %s\n커밋: %s\n%s" % (tree, head, why)
    check = packages.call("merge", "record", worktree=fl.worktree, title="%s check: 앞 통과 재사용" % fl.name, body=text,
                          at=fl.at)["commit"]
    made = packages.call("merge", "record", worktree=fl.worktree, title="%s pass: %s" % (fl.name, why), body=text,
                         at=fl.at)["commit"]
    notice("검증을 다시 돌지 않았다 — %s" % why)
    return {"flow": fl.name, "tree": tree, "commit": check, "pass": made, "submitted": False, "launched": False,
            "reused": {"pass": passed, "tree": tree}, "note": why}


OVERLAP_LIMIT = "CODING_TOOLS_CODING_JOB_REUSE_OVERLAP_CHECK_SECONDS"  # 합친 트리 가벼운 검사 한 명령의 기본 시간 한계


def _overlap_checks(fl, conf, head, allowed):
    """겹침 허용 글롭(verify.reuse_overlap_ok)으로 넘길 겹침이 있을 때, 합친 트리(지금 머리가 펼쳐진 긱 작업 경로)에서 가벼운 검사
    (verify.reuse_overlap_check)를 차례로 돌린다 — (돌린 검사 [{run, exit_code, seconds}], 못 든 까닭 또는 None). 검사가 없거나,
    하나라도 종료 0 이 아니거나, 한계(설정 verify.reuse_overlap_seconds, 없으면 조절 값 OVERLAP_LIMIT — 잠금 줄을 기다리는 VM 검사도
    들어갈 수 있어 기본은 넉넉히)를 넘거나, 돌리지 못하면 까닭을 돌려준다(안전 쪽 — 지금처럼 재검증). 자리
    표시·환경 변수는 검증 명령과 같다({tree}·{commit}·{flow}·{worktree}·{repo})."""
    commands = conf["verify"]["reuse_overlap_check"]
    shown = ", ".join(allowed)
    if not commands:
        return [], ("겹침 %s 이 verify.reuse_overlap_ok 안이지만 합친 트리에서 돌릴 가벼운 검사(verify.reuse_overlap_check)가 "
                    "없다 — 검사 없이 겹침을 넘기지 않는다" % shown)
    tree = place.code_tree(fl.worktree, head, fl.rules, fl.at)
    limit = conf["verify"].get("reuse_overlap_seconds") or tuning.seconds(OVERLAP_LIMIT)
    checks = []
    for command in commands:
        argv, env = _filled(command, fl, tree, head)
        if not fl.at.local:
            argv = ["env"] + ["%s=%s" % (k, v) for k, v in sorted(env.items()) if k in VERIFY_ENV] + argv
        started = time.time()
        try:
            done = fl.at.run(argv, cwd=fl.worktree, env=env if fl.at.local else None, timeout=limit)
        except Stop as error:
            return checks, "겹침 %s 을 넘기기 전 가벼운 검사(verify.reuse_overlap_check) %s 를 끝내지 못했다: %s" % (
                shown, " ".join(command), error)
        checks.append({"run": list(command), "exit_code": done.returncode, "seconds": int(round(time.time() - started))})
        if done.returncode != 0:
            tail = (done.stdout.strip() + "\n" + done.stderr.strip()).strip()[-300:]
            return checks, "겹침 %s 을 넘기기 전 가벼운 검사(verify.reuse_overlap_check) %s 가 종료 %d%s" % (
                shown, " ".join(command), done.returncode, (":\n" + tail) if tail else "")
    return checks, None


def _record_reuse(fl, found, tree, head):
    """재사용 check·pass 빈 커밋을 차례로 남긴다(검증은 띄우지도 맡기지도 않는다). 본문에 근거와 다음 재사용의 근원(커밋)."""
    text = reuse.body(found, tree, head)
    check = packages.call("merge", "record", worktree=fl.worktree, title="%s check: 앞 통과 재사용" % fl.name, body=text,
                          at=fl.at)["commit"]
    why = reuse.line(found)
    made = packages.call("merge", "record", worktree=fl.worktree, title="%s pass: %s" % (fl.name, why), body=text,
                         at=fl.at)["commit"]
    notice("검증을 다시 돌지 않았다 — %s(바탕 %s → %s)" % (why, _short(found["base_old"]), _short(found["base_new"])))
    return {"flow": fl.name, "tree": tree, "commit": check, "pass": made, "submitted": False, "launched": False,
            "reused": found, "note": why}


# ── rebase ───────────────────────────────────────────────────────────

def _marker_path(fl):
    return os.path.join(place.ok(fl.worktree, "rev-parse", "--absolute-git-dir", at=fl.at).strip(), fl.rules["rebase_marker"])


def _short(sha):
    return (sha or "")[:7]


def rebase_title(fl, base, onto, tail=""):
    return "%s rebase: %s → %s%s" % (fl.name, _short(base), _short(onto), tail)


def settle_marker(fl, record=None):
    """흐름이 건 리베이스의 표지가 남아 있고 리베이스가 끝났으면(진행 중 아님) 치운다. 긱이 끝까지 풀었는데 rebase 기록을 남기지
    않았으면 리드가 남긴다('…(기록은 리드가)' — 본문에 짝 표). 긱이 남겼으면 짝 표만 리드가 빈 rebase 기록으로 더한다(긱 기록은
    본문 없이 긱이 쓴 그대로). 옛 바탕의 산출물도 알린다. 긱이 되돌렸으면(--abort) 표지만 지운다. 한 일 목록."""
    path = _marker_path(fl)
    text = fl.at.read(path)
    if text is None:
        return []
    try:
        mark = json.loads(text)
    except ValueError:
        mark = {}
    out = []
    onto = mark.get("onto") or ""
    if onto and place.git(fl.worktree, "merge-base", "--is-ancestor", onto, "HEAD", at=fl.at).returncode == 0:
        rows = rewrites.commits(fl.at, fl.worktree, "%s..HEAD" % onto)
        gig_record = [sha for sha, t in rows if t.startswith("%s rebase: " % fl.name)]
        end = gig_record[0] + "^" if gig_record else "HEAD"  # 긱이 남긴 기록까지가 그 리베이스가 옮긴 커밋
        found = (rewrites.pairs(fl.at, fl.worktree, "%s..%s" % (mark["base"], mark["before"]), "%s..%s" % (onto, end))
                 if mark.get("base") and mark.get("before") else [])
        if not gig_record:
            packages.call("merge", "record", worktree=fl.worktree,
                          title=rebase_title(fl, mark.get("base"), onto, ", 충돌을 긱이 풂(기록은 리드가)"),
                          body=rewrites.body(found), at=fl.at)
            out.append("rebase 기록 커밋(긱이 푼 리베이스, 기록은 리드가)")
        elif found:
            packages.call("merge", "record", worktree=fl.worktree,
                          title=rebase_title(fl, mark.get("base"), onto, ", 커밋 짝 표(긱이 푼 리베이스, 기록은 리드가)"),
                          body=rewrites.body(found), at=fl.at)
            out.append("rebase 짝 표 기록 커밋(긱이 푼 리베이스)")
        _remap_record(fl, record if record is not None else fl.record(), found)
        if mark.get("before"):
            left = packages.call("merge", "leftovers", worktree=fl.worktree, before=mark["before"], after="HEAD", at=fl.at)
            leftovers_notice(fl, left)
    fl.at.remove(path)
    return out


GIG_REBASE_TEXT = ("[{lead} → {gig}] {where} 위로 올리다 부딪혔다 — 부딪힌 파일: {files}. "
                   "충돌 풀기를 맡긴다: 파일을 고쳐(또는 `git checkout --ours|--theirs -- <파일>` — ours 는 리드 쪽, theirs 는 네 커밋) "
                   "`git add <파일>` 뒤 `GIT_EDITOR=true git rebase --continue`, 다시 부딪히면 되풀이. 끝까지 가면 빈 커밋 "
                   "`git commit --allow-empty -m \"{title}\"`(N 은 푼 파일 수)을 남긴다(리드 쪽 지켜보기가 알린다). 풀 수 없으면 "
                   "`git rebase --abort` 하고 까닭을 흐름 기록 폴더의 asks.md 에 적어 '{flow} ask: …' 로 커밋한다. --skip 과 새 "
                   "리베이스는 막혀 있다.")


def _handoff(fl, record, got, done=None, where=None):
    """부딪힌 리베이스를 되돌리지 않고 긱에게 넘긴다 — 표지를 남기고(긱 울타리가 --continue·--abort 를 연다) 보낼 글을 돌려준다.
    where: 올린 자리의 이름(기본 '리드 브랜치(<이름>)' — 묶음 add 는 '묶음 <묶음> 머리(<sha>)')."""
    mark = {"flow": fl.name, "onto": got["onto"], "before": got["before"], "base": got["base"],
            "lead_branch": record["lead_branch"], "files": got["files"], "started": _now()}
    put_text(fl, _marker_path(fl), json.dumps(mark, ensure_ascii=False, indent=2))
    text = GIG_REBASE_TEXT.format(lead=fl.lead, gig=fl.work_name, flow=fl.name,
                                  where=where or "리드 브랜치(%s)" % record["lead_branch"],
                                  files=", ".join(got["files"]) or "(git 이 알리지 않음 — git status)",
                                  title=rebase_title(fl, got["base"], got["onto"], ", 충돌 N파일을 긱이 풂"))
    out = dict(done or {})
    out.update({"flow": fl.name, "rebased": False, "conflict": True, "files": got["files"], "gig_head": got["before"],
                "lead_head": got["onto"], "send_to": fl.work_name, "text": text, "sent": False, "how": SENT_HOW})
    try:
        out.update(sent=True, msg_id=tell(fl, record, fl.work_name, text)["msg_id"])
    except Stop as error:
        out["how"] = ("긱에게 보내지 못했다(%s) — 긱을 띄운 뒤(`coding-job resume %s`) `coding-job send %s` 로 text 를 보낸다"
                      % (error, fl.name, fl.name))
        notice(out["how"])
    return out


def _req_parent(fl):
    """제 req 의 부모 — 흐름의 리베이스가 옮길 커밋의 아래 끝(이 커밋 뒤만 옮긴다). 제 req 를 못 찾으면 멈춘다(open 이 늘 남기므로
    있을 수 없는 꼴 — 리드 브랜치 통째 꼴로 넘어가면 다시 쓴 리드 브랜치의 옛 커밋이 따라온다)."""
    log = _flow_log(fl)
    if not log:
        raise Stop("긱 브랜치에서 제 'req' 커밋(제목 '%s req:' 이면서 %s/requirements.md 를 건드린 커밋)을 찾지 못해 리베이스하지 "
                   "않는다 — 긱 브랜치 그대로다: %s" % (fl.name, fl.folder, fl.worktree))
    return place.ok(fl.worktree, "rev-parse", "--verify", log[-1][0] + "^", at=fl.at).strip()


def _rebase_onto_lead(fl, record):
    """긱 브랜치의 흐름 커밋(제 req 부터 긱 머리까지)만 리드 브랜치 위로 — 리드가 리드 브랜치를 다시 써도 그 옛 커밋이 따라오지
    않는다(git rebase --onto <리드 브랜치> <제 req 의 부모>, 제 req 의 부모가 리드 머리면 건너뜀). 부딪히지 않으면 rebase 기록 커밋과 옛 산출물 알림(돌려준 글).
    부딪히면 merge 결과 그대로."""
    if fl.machine:  # 리드 브랜치를 그 기기로 다시 보낸다(닿는 법 명령을 --branch 와 함께) — 그 기기의 리드 브랜치 위로 올린다
        attach(fl, record, record["lead_branch"])
    # --exact: 제 req 의 부모가 리드 머리일 때만 건너뛴다 — 리드 머리가 긱 머리의 조상이어도 그 사이 남의 커밋(묶음에서 쌓였던
    # 다른 구성원 커밋 등)은 옮기지 않는다
    got = packages.call("merge", "rebase", "--keep-conflict", "--exact", worktree=fl.worktree, onto=record["lead_branch"],
                        upstream=_req_parent(fl), at=fl.at)
    left = None
    if got["rebased"]:
        found = rewrites.pairs(fl.at, fl.worktree, "%s..%s" % (got["base"], got["before"]),
                               "%s..%s" % (got["onto"], got["after"]))
        packages.call("merge", "record", worktree=fl.worktree, title=rebase_title(fl, got["base"], got["onto"]),
                      body=rewrites.body(found), at=fl.at)
        _remap_record(fl, record, found)
        left = leftovers_notice(fl, got)
    return got, left


REMAPPED = ("answered_ask", "fix_sent", "resumed")  # 리드 쪽 긱 기록에서 긱 커밋 해시를 든 칸 — 리베이스 뒤 짝 표로 새 해시로 옮긴다


def _remap_record(fl, record, found):
    """리드 쪽 긱 기록(record.json — 리드가 쓰는 자기 기록)의 커밋 해시 칸을 짝 표로 옮긴다. 옮기지 않으면 답한 ask 가 새 해시의
    ask 로 '답 안 한 물음'이 되살아난다(guard turns 의 answered 는 해시가 같아야 참)."""
    if record is None or not found:
        return
    moved = False
    for key in REMAPPED:
        new = rewrites.remap(found, record.get(key))
        if new != record.get(key):
            record[key] = new
            moved = True
    if moved:
        fl.save(record)


def rebase(name, lead, wait=None):
    """리드가 긱 브랜치를 리드의 지금 브랜치 위로 미리 올린다. 작업 긱이 쉬고(리뷰 긱도 일하지 않고) 작업 경로가 깨끗할 때만."""
    fl = _lead_flow(name, lead)
    record = fl.need_record()
    not_member(fl)
    t = turn(fl)
    no_rebase(t, name)
    t = rested(fl, t, lambda x: x["work"] in REST and x["review"] in REST,
               lambda x: "긱이 아직 일한다(작업 긱 %s, 리뷰 긱 %s) — 쉴 때 올린다" % (x["work"], x["review"]), wait)
    need_clean(fl)
    keep_watch(fl)
    done = {"flow": name, "steps": settle_marker(fl, record)}
    had_pass = pass_valid(fl, t)[0]
    got, left = _rebase_onto_lead(fl, record)
    if got["conflict"]:
        return _handoff(fl, record, got, done)
    done.update({"rebased": got["rebased"], "conflict": False,
                 "gig_head": place.ok(fl.worktree, "rev-parse", "HEAD", at=fl.at).strip(),
                 "lead_head": got["onto"], "leftovers": got["leftovers"]})
    if not got["rebased"]:
        done["note"] = "이미 리드 머리(%s) 위에 있다 — 할 것 없음" % _short(got["onto"])
        return done
    done["steps"].append("리베이스·rebase 기록 커밋")
    if had_pass and not pass_valid(fl, turn(fl))[0]:
        head = place.ok(fl.worktree, "rev-parse", "HEAD", at=fl.at)
        found, _ = _reusable(fl, turn(fl), place.settings(fl.lead_worktree, fl.lead, fl.records_root), head)
        if found is not None:
            done["reused"] = _record_reuse(fl, found, place.code_tree(fl.worktree, head, fl.rules, fl.at), head)
            done["steps"].append("앞 통과 재사용·check·pass 기록 커밋")
        else:
            notice("바탕이 바뀌어 코드 트리가 달라졌다 — pass 가 무효가 됐다, 합치기 전에 coding-job check·pass %s 를 다시" % name)
    return done


# ── merge ────────────────────────────────────────────────────────────

def merge(name, lead, wait=None):
    fl = _lead_flow(name, lead)
    record = fl.need_record()
    not_member(fl)
    done = {"flow": name, "steps": []}
    try:
        state = far_merged(fl) if fl.machine else packages.call("merge", "merged", lead_worktree=fl.lead_worktree,
                                                                  branch=fl.branch)
        if not state["exists"]:
            raise Stop("긱 브랜치가 없다: %s — 이미 치웠으면 기록만 남은 것이다(%s)" % (fl.branch, fl.record_file))
        if not state["merged"]:
            t = turn(fl)
            no_rebase(t, name)
            seen = [s["step"] for s in t["steps"]]
            if "merge" not in seen:
                t = rested(fl, t, lambda x: x["work"] in REST and x["review"] == "absent",
                           lambda x: "긱이 아직 돈다(작업 긱 %s, 리뷰 긱 %s) — 쉬거나 치운 뒤 합친다" % (x["work"], x["review"]),
                           wait)
                need_clean(fl)
                if "done" not in seen:
                    raise Stop("done 커밋이 없다")
                valid, why = pass_valid(fl, t)  # 합칠 조건을 리베이스 전에 다 본다 — 빠지면 긱 브랜치를 건드리지 않는다
                if not valid:
                    raise Stop(why)
                watch.stop(fl)  # 닫는 차례에 들어가기 전에 내린다 — 리베이스·기록 커밋·합치기 사이 지켜보기가 옛 사실로 판정하지 않게
                done["steps"] += settle_marker(fl, record)
                rebased, left = _rebase_onto_lead(fl, record)
                if rebased["conflict"]:
                    done["steps"].append("리베이스 부딪힘 — 긱에게 넘김")
                    keep_watch(fl)  # 닫지 않는다 — 긱에게 넘기니 다시 지켜본다
                    return _handoff(fl, record, rebased, done)
                done["steps"].append("리베이스(%s)" % ("함·rebase 기록 커밋" if rebased["rebased"] else "할 것 없음"))
                t = turn(fl)
                valid, why = pass_valid(fl, t)
                kept = None  # 재사용하지 못한 까닭 — 멈춤 글에 붙인다
                if not valid and rebased["rebased"]:
                    head = place.ok(fl.worktree, "rev-parse", "HEAD", at=fl.at)
                    found, kept = _reusable(fl, t, place.settings(fl.lead_worktree, fl.lead, fl.records_root), head)
                    if found is not None:
                        done["reused"] = _record_reuse(fl, found, place.code_tree(fl.worktree, head, fl.rules, fl.at), head)
                        done["steps"].append("앞 통과 재사용·check·pass 기록 커밋")
                        t = turn(fl)
                        valid, why = pass_valid(fl, t)
                if not valid:
                    if rebased["rebased"] and "코드 트리" in why:
                        why = "리베이스로 코드 트리가 바뀌어 pass 가 무효다 — coding-job check %s 부터 다시(check·pass 를 다시 남긴다)" % name
                        why += "\n" + kept if kept else ""
                    raise Stop(why + ("\n" + left if left else ""))
                seen_inspect = inspect(name, fl.lead)
                if not seen_inspect["ok"]:
                    bad = ["%d %s: %s" % (c["n"], c["name"], p) for c in seen_inspect["checks"] for p in c["problems"]]
                    raise Stop("끝 확인이 통과하지 않았다:\n- " + "\n- ".join(bad))
                done["steps"].append("끝 확인 통과")
                done["steps"].append("pass 유효")
                reason = unverified_reason(fl.worktree, t, fl.at)
                done["unverified"] = reason
                if reason is not None:
                    notice("흐름 '%s' 은 %s 합쳤다(%s)" % (name, UNVERIFIED, reason))
                packages.call("merge", "record", worktree=fl.worktree,
                              title="%s merge: %s 에 합침" % (name, record["lead_branch"]),
                              body=None if reason is None else "%s: %s" % (UNVERIFIED, reason), at=fl.at)
                done["steps"].append("merge 기록 커밋")
            watch.stop(fl)  # 이미 합쳐진 긱이어도 닫기 전에 내린다(위에서 내렸으면 할 것 없음)
            if fl.machine:  # 긱 브랜치를 그 기기에서 이 저장소로 받아 온다(묶음 — 같은 판정·같은 도우미는 libs/bundle.py)
                got = bundle.take(fl.at, fl.worktree, fl.branch, fl.lead_worktree)
                done["steps"].append("긱 브랜치를 %s 기기에서 받아 옴(%s)" % (fl.machine, "묶음" if got["fetched"] else "이미 있음"))
            packages.call("merge", "ff", lead_worktree=fl.lead_worktree, branch=fl.branch)
            done["steps"].append("fast-forward 합침")
    except Stop:
        keep_watch(fl)  # 닫지 못했다 — 다시 지켜본다(내리기 전에 멈췄으면 붙어 있는 그대로)
        raise
    done["steps"] += cleanup(fl, record)
    return done


LEFTOVER_SHOWN = 5


def leftovers_notice(fl, rebased):
    """바탕이 바뀌며 사라진 추적 폴더에 무시된 산출물만 남았으면(merge rebase 의 leftovers) notices 에 한 줄 담고 그 글을 돌려준다.
    지우지 않는다 — 무엇이 필요한지 흐름은 모른다."""
    found = rebased.get("leftovers") or []
    if not found:
        return None
    shown = ", ".join(os.path.join(fl.worktree, rel) for rel in found[:LEFTOVER_SHOWN])
    more = " 외 %d개(모두 %d개)" % (len(found) - LEFTOVER_SHOWN, len(found)) if len(found) > LEFTOVER_SHOWN else ""
    text = "옛 바탕의 산출물이 남았다: %s%s — 검증 전에 치운다" % (shown, more)
    notice(text)
    return text


def far_merged(fl):
    """다른 기기의 긱 브랜치 — 있나(그 기기에), 이 저장소의 리드 머리에 다 들었나(끝 커밋이 이 저장소에 있고 리드 머리의 조상)."""
    tip = place.git(fl.root, "rev-parse", "--verify", "-q", "refs/heads/" + fl.branch, at=fl.at)
    if tip.returncode != 0:
        return {"exists": False, "merged": False}
    sha = tip.stdout.strip()
    merged = place.git(fl.lead_worktree, "merge-base", "--is-ancestor", sha, "HEAD").returncode == 0
    return {"exists": True, "merged": merged}


def cleanup(fl, record):
    out = []
    watch.stop(fl)
    for role, gig_name in (("review", fl.review_name), ("work", fl.work_name)):
        stopped = packages.call("gig", "stop", home=record["home"], worktree=fl.worktree, name=gig_name, at=fl.at)
        if stopped.get("process") == "ended":
            out.append("%s 긱 내림" % role)
        entry = (record.get("gigs") or {}).get(role) or {}
        if entry.get("handle"):
            got = close_gig_tab(fl, entry, stopped)
            entry["handle"] = None
            fl.save(record)
            out.append("%s 탭 닫음" % role if got["closed"] else "%s 탭은 이미 없었다" % role if got["gone"]
                       else "%s 탭은 남김(알림)" % role)
    flags = ["--untrust"] if record.get("trust_added") else []
    if fl.machine:
        # 그 기기의 리드 브랜치에 합친 끝을 보낸다(그 기기에서도 '합쳐졌다'로 보이게) — 그 뒤 그 가지에 합쳐졌는지로 지운다
        attach(fl, record, record["lead_branch"])
    removed = packages.call("gig", "remove", *flags, lead_worktree=fl.root, worktree=fl.worktree,
                            branch=fl.branch, home=record["home"],
                            merged_into=record["lead_branch"] if fl.machine else None, at=fl.at)
    out += [x for x, y in (("작업 경로 지움", removed["worktree_removed"]), ("브랜치 지움", removed["branch_removed"]),
                           ("신뢰 칸 지움", removed["untrusted"])) if y]
    if fl.machine:  # 받아 온 긱 브랜치(이 저장소의 사본) — 리드 머리에 합쳐졌으니 보통 삭제
        if place.git(fl.lead_worktree, "rev-parse", "--verify", "-q", "refs/heads/" + fl.branch).returncode == 0:
            gone = place.git(fl.lead_worktree, "branch", "-d", fl.branch)
            out.append("받아 온 긱 브랜치 지움" if gone.returncode == 0 else
                       "받아 온 긱 브랜치를 지우지 못했다(%s)" % gone.stderr.strip())
        out.append(_far_local_cleanup(fl))
    ref = place.gig_ref(fl)  # verify.at lead 가 긱 커밋을 붙들어 둔 고정 ref — 합쳤으니 치운다(가지가 아니라 보통 지움)
    if place.git(fl.lead_worktree, "rev-parse", "-q", "--verify", ref).returncode == 0:
        gone = place.git(fl.lead_worktree, "update-ref", "-d", ref)
        out.append("검증용 ref 지움(%s)" % ref if gone.returncode == 0 else
                   "검증용 ref 를 지우지 못했다(%s: %s)" % (ref, gone.stderr.strip()))
    out.append(forget_local(fl))
    return out


# 리드 쪽 흐름 기록 자리(.local/<리드>/<흐름>/)에서 흐름이 쓰는 파일 — merge·abandon 이 이것만 지우고 빈 폴더만 걷는다
LOCAL_FILES = ("record.json", "work-settings.json", "review-settings.json", "work-brief.md", "review-brief.md",
               "events.log", "events.seen", "watch.log", "watch.json", "facts.json", watch.STATUS_FILE)


# ── abandon ──────────────────────────────────────────────────────────

ABANDON_DIRTY = ("작업 경로 %s 에 커밋 안 된 변경 %d개가 있다(%s) — 버리지 않는다. 긱 가지에 커밋하거나 손으로 옮긴 뒤 다시 부르거나, "
                 "`coding-job abandon %s \"<까닭>\" --keep-worktree` 로 작업 경로는 변경 그대로 두고(가지에서만 뗀다) 흐름을 버린다 "
                 "— 아무것도 바꾸지 않았다")


def abandon(name, lead, reason, keep_worktree=False, wait=None, local_only=False):
    """리드가 흐름을 버린다 — 떠 있는 긱(작업·리뷰)과 지켜보기를 내리고, 긱 작업 경로를 치우고(커밋 안 된 변경이 있으면 멈춘다 —
    keep_worktree 면 작업 경로는 변경 그대로 두고 가지에서만 떼어 흐름에서 뺀다), 리드 쪽 흐름 기록(.local — 긱 기록·긱 설정·첫
    지시·사건)을 치운다. 다른 기기의 긱이면 그 기기의 작업 경로·흐름 기록 자리도. **긱 가지는 지우지 않는다**(합쳐지지 않은 가지
    보존 — 결과의 branch), 검증 기록(_verify)·긱 홈은 merge 처럼 둔다(다른 흐름이 같이 쓴다). 커밋되는 기록 폴더는 그대로 두고
    리드 가지에 흐름을 닫는 빈 커밋 '<흐름> abandon: <까닭>'(곁 단계, 본문에 가지·끝 커밋·기기)을 남긴다. 강제 삭제는 쓰지 않는다
    (merge·move 가 치우는 길 그대로). 리드 자리에서만. 긱이 일하는 중이면 기본은 멈춤(--wait), 검증이 도는 중·옮기는 중이면 멈춘다.
    이미 없는 것(긱 작업 경로 — 사람이 git worktree remove 로 치움, 긱·탭·지켜보기, 그 기기의 흐름 기록 자리, 긱 가지)은 건너뛰고
    steps 에 '이미 없었다'로 적는다 — 작업 경로가 없으면 차례(guard probe — 작업 경로를 요구한다)·긱 쉼·검증·커밋 안 된 변경을 보지
    않는다(버릴 변경이 없다). local_only: 다른 기기에 닿지 못할 때 그 기기는 건드리지 않고 리드 쪽만 치운다(남았을 수 있는 것은 notices)."""
    reason = (reason or "").strip()
    if not reason or "\n" in reason:
        raise Stop("까닭은 비지 않은 한 줄이다 — coding-job abandon %s \"<까닭>\"(무엇이 왜 버려졌는지 리드 가지의 기록으로 남는다)"
                   % name)
    fl = place.find_flow(name, lead)
    lead_seen(fl.lead_worktree, fl.lead)
    record = fl.need_record()
    need_lead_seat(fl, record, "coding-job abandon")
    if record.get("moving"):
        raise Stop("흐름 '%s' 은 다른 기기로 옮기다 멈춘 채다(긱 기록의 moving) — `coding-job move` 를 끝내거나 사람이 본 뒤 버린다"
                   % name)
    if local_only:
        if not record.get("machine"):
            raise Stop("--local-only 는 다른 기기의 긱 흐름에만 — 이 기기의 흐름은 그냥 abandon 한다")
        return _abandon_local_only(fl, record, name, reason)
    try:
        attach(fl, record)
    except Stop as error:
        raise Stop("%s — 그 기기에 닿지 못하면 `coding-job abandon %s \"<까닭>\" --local-only` 로 리드 쪽만 치운다(그 기기의 것은 "
                   "남는다)" % (error, name))
    there = fl.at.isdir(fl.worktree)
    t = turn(fl) if there else None  # 차례(guard probe)는 작업 경로를 요구한다 — 없으면 볼 긱도 검증도 변경도 없다
    if t is not None:
        if verify_running(t):
            raise Stop("흐름이 직접 돌린 검증이 도는 중이다(긱 작업 경로에서 돈다) — 끝난 뒤 버린다(coding-job status %s)" % name)
        t = rested(fl, t, lambda x: x["work"] in REST and x["review"] in REST,
                   lambda x: "긱이 일하는 중이다(작업 긱 %s, 리뷰 긱 %s) — 쉴 때 다시" % (x["work"], x["review"]), wait)
    dirty = [l for l in place.ok(fl.worktree, "status", "--porcelain", at=fl.at).splitlines() if l.strip()] if there else []
    if dirty and not keep_worktree:
        raise Stop(ABANDON_DIRTY % (fl.worktree, len(dirty), ", ".join(l[3:] for l in dirty[:5]), name))
    tip = place.git(fl.root, "rev-parse", "--verify", "-q", "refs/heads/" + fl.branch, at=fl.at)
    tip = tip.stdout.strip() if tip.returncode == 0 else None
    out = {"flow": name, "lead": fl.lead, "reason": reason, "steps": [], "kept": [], "commit": None,
           "branch": {"name": fl.branch, "tip": tip, "machine": fl.machine, "exists": bool(tip)}}
    steps, kept = out["steps"], out["kept"]
    steps.append("지켜보기 내림" if watch.watching(fl) else "지켜보기는 이미 없었다")
    watch.stop(fl)
    for role, gig_name in (("review", fl.review_name), ("work", fl.work_name)):
        stopped = packages.call("gig", "stop", home=record["home"], worktree=fl.worktree, name=gig_name, at=fl.at)
        steps.append("%s 긱 내림" % role if stopped.get("process") == "ended" else "%s 긱은 이미 내려가 있었다" % role)
        entry = (record.get("gigs") or {}).get(role) or {}
        if entry.get("handle"):
            got = close_gig_tab(fl, entry, stopped)
            entry["handle"] = None
            fl.save(record)
            steps.append("%s 탭 닫음" % role if got["closed"] else "%s 탭은 이미 없었다" % role if got["gone"]
                         else "%s 탭은 남김(알림)" % role)
    if not there:
        steps.append("작업 경로는 이미 없었다")
    elif keep_worktree:
        # 가지에서만 뗀다(같은 커밋, 변경 그대로) — 긱 가지의 작업 경로로 남으면 guard 가 흐름으로 보고 리드 차례로 붙잡는다
        place.ok(fl.worktree, "checkout", "-q", "--detach", at=fl.at)
        kept.append("작업 경로 %s%s — 커밋 안 된 변경 %d개 그대로, 가지에서 뗐다(detached, 같은 커밋)"
                    % (fl.worktree, " (%s 기기)" % fl.machine if fl.machine else "", len(dirty)))
    else:
        flags = ["--keep-branch"] + (["--untrust"] if record.get("trust_added") else [])
        removed = packages.call("gig", "remove", *flags, lead_worktree=fl.root, worktree=fl.worktree, branch=fl.branch,
                                home=record["home"], at=fl.at)
        steps += [x for x, y in (("작업 경로 지움", removed["worktree_removed"]),
                                 ("신뢰 칸 지움", removed.get("untrusted"))) if y]
    if tip:
        kept.append("긱 가지 %s(끝 %s)는 %s 저장소에 남겼다 — 합쳐지지 않은 커밋 보존"
                    % (fl.branch, tip[:12], "%s 기기의" % fl.machine if fl.machine else "리드"))
    else:
        steps.append("긱 가지는 이미 없었다")
    _abandon_kept_refs(fl, kept)
    if fl.machine:
        steps.append(_far_local_cleanup(fl))
    where = ", %s 기기" % fl.machine if fl.machine else ""
    body = ["버린 흐름: %s/%s" % (fl.lead, name),
            "긱 가지: %s (끝 %s%s) — 지우지 않았다" % (fl.branch, tip, where) if tip else
            "긱 가지: %s%s — 이미 없었다" % (fl.branch, " (%s 기기)" % fl.machine if fl.machine else ""),
            "마지막 단계: %s" % ((t or {}).get("last") or "모름")]
    if not there:
        body.append("긱 작업 경로는 이미 없었다(%s)" % fl.worktree)
    if keep_worktree and there:
        body.append("작업 경로: %s 에 커밋 안 된 변경 %d개 그대로 남김" % (fl.worktree, len(dirty)))
    return _abandon_close(fl, out, name, reason, body)


def _abandon_kept_refs(fl, kept):
    """리드 저장소에 남는 긱 커밋 붙듦 — 받아 온 가지 사본(다른 기기의 긱)·검증용 ref. 지우지 않고 kept 에 적는다."""
    if fl.machine and place.git(fl.lead_worktree, "rev-parse", "--verify", "-q", "refs/heads/" + fl.branch).returncode == 0:
        kept.append("리드 저장소에 받아 온 긱 가지 %s 도 남겼다" % fl.branch)
    ref = place.gig_ref(fl)
    if place.git(fl.lead_worktree, "rev-parse", "-q", "--verify", ref).returncode == 0:
        kept.append("검증용 ref %s 도 남겼다(긱 커밋을 붙든다)" % ref)


def _abandon_close(fl, out, name, reason, body):
    """리드 가지에 '<흐름> abandon: <까닭>' 빈 커밋을 남기고 리드 쪽 흐름 기록을 치운다 — abandon 의 끝."""
    made = packages.call("merge", "record", worktree=fl.lead_worktree, title="%s abandon: %s" % (name, reason),
                         body="\n".join(body))
    out["commit"] = made["commit"]
    out["steps"].append("abandon 기록 커밋(리드 가지)")
    out["steps"].append(forget_local(fl))
    return out


def _abandon_local_only(fl, record, name, reason):
    """abandon --local-only — 그 기기에 닿지 않고 리드 쪽(지켜보기·흐름 기록·abandon 커밋)만. 그 기기의 것은 하나도 건드리지
    않고 남았을 수 있는 것을 notices 에 적는다(가지 끝은 모른다 — branch.tip·exists 는 null)."""
    machine = record["machine"]
    out = {"flow": name, "lead": fl.lead, "reason": reason, "steps": [], "kept": [], "commit": None,
           "branch": {"name": fl.branch, "tip": None, "machine": machine, "exists": None}}
    out["steps"].append("지켜보기 내림" if watch.watching(fl) else "지켜보기는 이미 없었다")
    watch.stop(fl)
    worktree = record.get("worktree") or "(긱 작업 경로)"
    left = ("그 기기(%s)에는 긱 세션·탭, 긱 작업 경로 %s, 흐름 기록 자리(.local/%s/%s), 긱 가지 %s 가 남았을 수 있다 — 닿을 때 "
            "사람이 본다(--local-only 로 리드 쪽만 치웠다)" % (machine, worktree, fl.lead, name, fl.branch))
    notice(left)
    out["kept"].append(left)
    _abandon_kept_refs(fl, out["kept"])
    body = ["버린 흐름: %s/%s" % (fl.lead, name),
            "긱 가지: %s (%s 기기, 끝 모름) — 지우지 않았다" % (fl.branch, machine),
            "--local-only: %s 기기에 닿지 않고 리드 쪽만 치웠다 — 긱 작업 경로 %s 등이 그 기기에 남았을 수 있다" % (machine, worktree)]
    return _abandon_close(fl, out, name, reason, body)


def forget_local(fl):
    """리드 쪽 흐름 기록 자리(.local/<리드>/<흐름>/)의 아는 파일을 지우고 빈 폴더만 걷는다 — merge·abandon. 모르는 것이 남으면
    폴더를 둔다. 돌려주는 것: 한 줄."""
    for file in LOCAL_FILES:
        path = os.path.join(fl.local, file)
        if os.path.exists(path):
            os.remove(path)
    for folder in (fl.local, os.path.dirname(fl.local), os.path.dirname(os.path.dirname(fl.local))):
        if os.path.isdir(folder) and not os.listdir(folder):
            os.rmdir(folder)
    return "긱 기록 지움"


GIG_FILES = ("work-settings.json", "review-settings.json", "work-brief.md", "review-brief.md")
# 옛 꼴의 경로 → 지금 자리: 판 0.2.0 전 packages/ 와, 플러그인 이름이 tools 이던 때의 꼭대기 plugins/tools/(0.9.1 에 링크를 걷었다).
# 다리를 지운 뒤에도 그 전에 연 흐름의 긱 설정(훅 줄)·첫 지시에 박힌 옛 경로가 없는 파일을 부르지 않게 고쳐 쓴다(앞의 것부터 — 규칙 파일이
# coding-job 입구보다 먼저, 꼭대기는 맨 뒤).
OLD_PATHS = (("/packages/coding-job/rules/coding-job.json", "/src/rules/coding-job.json"),
             ("/packages/coding-job/main.py", "/src/scripts/coding_job/main.py"),
             ("/packages/coding-job/templates/", "/src/scripts/coding_job/templates/"),
             ("/packages/guard/main.py", "/src/scripts/guard/main.py"),
             ("/packages/review/reviewers/", "/src/scripts/review/reviewers/"),
             ("/plugins/tools/", "/plugins/coding-tools/"))
OLD_PATHS_NOTICE = "긱 %s 의 설정·첫 지시에 박힌 옛 경로(packages/·plugins/tools/)를 새 자리로 고쳤다: %s"


def _moved_paths(text):
    for old, new in OLD_PATHS:
        text = text.replace(old, new)
    return text


def heal_old_paths(fl, far=True):
    """긱 기록 자리의 긱 설정·첫 지시(GIG_FILES)에 박힌 옛 경로를 새 자리로 고쳐 쓴다 — 리드 쪽(.local)과, far 이고 다른 기기의
    긱이면 그 기기의 같은 자리도. 꼭대기 앞머리는 이름(plugins/tools/ → plugins/coding-tools/)만 바꾸고 그 위 자리는 그대로 둔다. 돌려주는 것: 고친 파일들."""
    healed = []
    for file in GIG_FILES:
        path = os.path.join(fl.local, file)
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8") as f:
            text = f.read()
        moved = _moved_paths(text)
        if moved != text:
            _write(path, moved)
            healed.append(path)
    if far and fl.machine:
        for file in GIG_FILES:
            path = os.path.join(fl.gig_local, file)
            text = fl.at.read(path)
            if text and _moved_paths(text) != text:
                fl.at.write(path, _moved_paths(text))
                healed.append("%s:%s" % (fl.machine, path))
    return healed
# 그 기기의 이번 흐름 기록 자리 치우기 — 아는 파일과 남은 토큰 임시 파일을 지우고(rm -f, 파일만) 빈 폴더만 걷는다(rmdir).
# 다른 것이 남았으면 폴더를 두고 'left' 를 낸다. $1 자리, 나머지는 파일 이름.
FAR_LOCAL_CLEANUP = r"""d=$1; shift
[ -d "$d" ] || { echo gone; exit 0; }
for f in "$@"; do rm -f "$d/$f"; done
for f in "$d"/.gig-token.*; do [ -f "$f" ] && rm -f "$f"; done
rmdir "$d" 2>/dev/null || echo left
exit 0
"""


def _far_local_cleanup(fl):
    """다른 기기의 이번 흐름 기록 자리(<그 기기 본 저장소>/.agents/coding-jobs/.local/<리드>/<흐름>/ — 설정·첫 지시 사본, 토큰 임시
    자리)를 그 기기에서 치운다. 긱 홈(_home)·검증 기록(_verify)은 다른 흐름이 같이 쓰므로 두고, 위 폴더(리드 폴더)도 걷지 않는다.
    돌려주는 것: 알릴 한 줄."""
    done = fl.at.run(["sh", "-c", FAR_LOCAL_CLEANUP, "sh", fl.gig_local] + list(GIG_FILES))
    if done.returncode != 0:
        return "그 기기의 긱 기록을 치우지 못했다(%s): %s" % (fl.gig_local, done.stderr.strip()[:300])
    if "gone" in done.stdout:
        return "그 기기의 긱 기록은 이미 없었다"
    if "left" in done.stdout:
        return "그 기기의 긱 기록 폴더에 모르는 것이 남아 폴더는 두었다(%s)" % fl.gig_local
    return "그 기기의 긱 기록 지움"


# ── status ───────────────────────────────────────────────────────────

def status(name, lead):
    fl = place.here_gig()
    flows = {}
    if fl is not None:
        root, wanted = fl.lead_worktree, fl.name
    else:
        _, root, _ = place.lead_context()
        wanted = name
        lead_hooks_notice(root)
        flows = _lead_flows(root, wanted)
        # 받은 글 설정은 알림을 받을 리드 세션의 홈 것 — 흐름 기록의 리드 홈(없으면 부른 쪽 홈)
        for home in sorted(set(lead_home(f, f.record()) for f in flows.values())) or [_home()]:
            inbound_notice(home)
    got = packages.call("guard", "turns", rules=place.RULES, worktree=root, flow=wanted)["coding_jobs"]
    if fl is None and any(t.get("lead_seat") is False for t in got):
        notice(OUTSIDE_SEAT + " — 긱 사실은 흐름 기록의 홈으로 읽었다. 긱을 띄우는 명령(resume·reauth·review·move)은 리드 "
               "세션에서 부른다")
    if fl is None:
        leads = sorted(set(t["lead"] for t in got))
        who = lead if lead is not None else (leads[0] if len(leads) == 1 else None)
        if who is not None and place.LEAD_NAME.match(who):  # 리드를 가릴 수 없으면(흐름 없음·리드 여럿, --lead 없음) 알리지 않는다
            lead_seen(root, who)
    if fl is None:
        seen = set(t["flow"] for t in got)
        for flow, one in sorted(flows.items()):
            if flow not in seen and not (one.record() or {}).get("machine") and not os.path.isdir(one.worktree):
                notice(GONE_WORKTREE % (flow, one.worktree, flow))
    now = time.time()
    out = []
    for t in got:
        minutes = int((now - t["last_time"]) // 60) if t["last_time"] else None
        mine = flows.get(t["flow"])
        if fl is None:
            stale_notice(t)
            if mine is not None and (mine.record() or {}).get("moving"):
                notice("흐름 '%s' 은 다른 기기로 옮기다 멈춘 채다(긱 기록의 moving) — `coding-job move %s --machine <기기>` 를 "
                       "다시 부르거나 사람이 본다" % (t["flow"], t["flow"]))
            if mine is not None and not t.get("paused") and t.get("lead_seat") is not False:
                keep_watch(mine)  # 리드가 아닌 자리에서는 지켜보기를 붙이지 않는다(그 자리의 환경으로 뜬다)
            if t["work"] == "absent":
                notice("흐름 '%s' 의 작업 긱이 내려가 있다%s — `coding-job resume %s` 로 같은 대화로 다시 띄운다"
                       % (t["flow"], "(pause)" if t.get("paused") else "", t["flow"]))
        out.append({"flow": t["flow"], "lead": t["lead"], "last": t["last"], "turn": t["turn"],
                    "action": t["action"], "reason": t.get("reason"), "prompt": t.get("prompt"),
                    "minutes_since_last": minutes, "work": t["work"],
                    "review": t["review"], "paused": bool(t.get("paused")),
                    "stale_token": t.get("stale_token") or [], "rebase": t.get("rebase"),
                    "unverified": _unverified_row(t, mine), "verify": watch.status_shown(mine, t) or _shown(t.get("verify")),
                    "settings": _settings_file(root, t["lead"]),
                    "outside": _outside_row(t, mine), "machine": t.get("machine"), "asked": t.get("asked"),
                    "answered": bool(t.get("answered")), "fix_sent": bool(t.get("fix_sent")),
                    "waiting_for": t.get("waiting_for"),
                    "facts_at": t.get("facts_at"), "size": t.get("size") or "normal", "upsized": bool(t.get("upsized")),
                    "steps": ["%s%s" % (s["step"], "".join(" #%d" % n for n in s["todos"])) for s in t["steps"]]})
    return {"lead_worktree": root, "coding_jobs": out}


FLOW_STATES = ("open", "paused", "merged", "abandoned", "none")


def flow_states(names, lead):
    """흐름들의 지금 상태 — 묻는 쪽이 누구든 쓰는 읽기 입구(state). 흐름의 신원은 (리드, 이름).
    열린 흐름: 리드 쪽 긱 기록(.local/<리드>/<흐름>/record.json)이 있으면 open, 그 기록에 pause 표시가 있으면 paused.
    닫힌 흐름(merge·abandon 은 긱 기록을 치운다): 리드 가지(HEAD)에 남는 기록 커밋으로 안다 — 둘 다 있으면 나중 것.
      merged    — '<흐름> merge:' 커밋이 HEAD 에 있고, 그 조상에 이 리드의 기록 폴더 requirements.md 를 건드린 커밋(제 req)이 있다
                  (req 는 합칠 때만 리드 가지에 들어온다 — 다른 리드의 같은 이름 흐름과 가른다)
      abandoned — '<흐름> abandon:' 커밋이 HEAD 에 있고 본문에 '버린 흐름: <리드>/<흐름>'
    어느 것도 아니면 none. 아무것도 쓰지 않는다(판이 바뀐 것 알림의 본 기록도 — 리드 명령이 아니다)."""
    r, root, _ = place.lead_context()
    lead = lead or place.session_agent()
    if not lead:
        raise Stop("리드 이름을 모른다 — --lead <리드> 를 준다(세션 환경 %s 도 없다)" % place.AGENT_ENV)
    for name in names:
        place.check_names(name, lead)
    out = {}
    for name in names:
        if name in out:
            continue
        record = place.Flow(r, root, lead, name).record()
        if record is not None:
            out[name] = "paused" if record.get("paused") else "open"
    closed = [name for name in names if name not in out]
    if closed:
        out.update(_closed_states(r, root, lead, closed))
    return {"lead": lead, "flows": [{"flow": name, "state": out[name]} for name in names]}


def _closed_states(r, root, lead, names):
    """긱 기록이 없는 흐름들 — 리드 가지의 merge·abandon 기록 커밋으로(git log 두 번 + 합친 흐름마다 조상 확인 한 번)."""
    pattern = "^(%s) (merge|abandon):" % "|".join(names)  # 흐름 이름은 영문·숫자·'-' 뿐(check_names)
    log = place.git(root, "log", "--topo-order", "-E", "--grep", pattern, "--format=%x1e%H%x1f%s%x1f%b", "HEAD")
    if log.returncode != 0:
        raise Stop("리드 가지의 기록을 읽지 못했다: %s" % log.stderr.strip())
    reqs = _req_commits(r, root, lead, names)
    out = {}
    for entry in log.stdout.split("\x1e"):
        parts = entry.strip("\n").split("\x1f")
        if len(parts) < 3:
            continue
        sha, subject, body = parts[0], parts[1], parts[2]
        name, _, rest = subject.partition(" ")
        if name not in names or name in out:
            continue
        if rest.startswith("abandon:") and ("버린 흐름: %s/%s" % (lead, name)) in body.splitlines():
            out[name] = "abandoned"
        elif rest.startswith("merge:") and reqs.get(name) and place.git(
                root, "merge-base", "--is-ancestor", reqs[name], sha).returncode == 0:
            out[name] = "merged"
    return dict((name, out.get(name, "none")) for name in names)


def _req_commits(r, root, lead, names):
    """흐름마다 HEAD 에서 이 리드의 기록 폴더 requirements.md 를 마지막으로 건드린 커밋 {이름: 해시} — 기록 뿌리 후보마다."""
    paths = {}
    for base in records.candidates(r, root, lead):
        rooted = records.rooted(r, base)
        for name in names:
            paths[os.path.join(place.fill(rooted["folder"], lead=lead, flow=name), "requirements.md")] = name
    log = place.git(root, "log", "--format=%x1e%H", "--name-only", "HEAD", "--", *sorted(paths))
    out = {}
    for entry in log.stdout.split("\x1e") if log.returncode == 0 else []:
        lines = [line for line in entry.splitlines() if line.strip()]
        for path in lines[1:]:
            name = paths.get(path)
            if name is not None and name not in out:
                out[name] = lines[0]
    return out


GONE_WORKTREE = ("흐름 '%s' 은 긱 기록은 있는데 긱 작업 경로가 없다(%s) — 버린 흐름이면 `coding-job abandon %s \"<까닭>\"` 로 "
                 "걷는다(이미 없는 것은 건너뛴다)")


def _lead_flows(root, wanted=None):
    """이 리드 작업 경로의 흐름들(긱 기록이 있는 것) {이름: Flow}. 다른 기기의 흐름은 닿는 법 명령이 있으면 그 기기의 사실을 새로
    읽어 둔다(facts.json — guard turns 가 읽는다). 닿는 법 명령이 없거나 닿지 못하면 마지막에 본 것으로(멈추지 않는다) notices."""
    r = place.rules()
    out = {}
    for lead, flow, _ in records.opened(r, root):  # 뿌리 후보마다(세팅의 뿌리들과 기본)
        if not place.LEAD_NAME.match(lead) or wanted not in (None, flow) or flow in out:
            continue
        try:
            one = place.Flow(r, root, lead, flow)
            record = one.record() or {}
            # pause 인 흐름은 지켜보기가 살아 있을 때만(리드가 기다리는 검증·리뷰 긱이 있다 — 지켜보기가 사실을 새로 쓴다) 그
            # 기기에 닿는다. 기다릴 것이 없는 pause 흐름(버려 둔 흐름)의 사실 기록은 건드리지 않는다(0.4.14 되돌림)
            if record.get("machine") and not (record.get("paused") and not watch.watching(one)):
                attach(one, record)
                probe(one, record)
            out[flow] = one
        except Stop as error:
            if "긱 작업 경로가 아니다" in str(error):
                notice(GONE_WORKTREE % (flow, "%s 기기" % (record or {}).get("machine"), flow))
                out[flow] = one
                continue
            notice("흐름 '%s' 의 긱(%s 기기)을 지금 보지 못했다 — 마지막에 본 것으로 알린다: %s"
                   % (flow, (record or {}).get("machine"), error))
    return out


def _unverified_row(t, fl):
    if t.get("machine") and (fl is None or not fl.machine):
        return None  # 그 기기에 닿지 못했다
    try:
        return unverified_reason(t["worktree"], t, fl.at if fl is not None else None)
    except Stop:
        return None


def _outside_row(t, fl=None):
    """status 의 outside — 설계의 범위 밖 절 요약 {state: 있음|없음|절 없음|설계 없음, lines: 줄 수}."""
    r = fl.rules if fl is not None else place.rules()
    folder = t.get("folder") or place.fill(r["folder"], lead=t["lead"], flow=t["flow"])
    if t.get("machine") and (fl is None or not fl.machine):
        return {"state": "모름", "lines": 0}
    return design.outside_status(design.outside(t["worktree"], folder, r, fl.at if fl is not None else None))


def _settings_file(root, lead):
    """status 에 싣는 그 흐름의 설정 파일 자리(리드 파일·공용 파일·기본 가운데 읽힌 것). 읽지 못하면 그 까닭."""
    try:
        return place.settings(root, lead)["_file"]
    except Stop as stop:
        return "읽지 못함: %s" % stop


def _shown(seen):
    """status 에 싣는 검증 상태 — 마지막 check 가 맡긴 코드 트리의 기록(흐름이 직접 돌린 것만, 없으면 state none)."""
    if not seen:
        return None
    return dict((k, seen.get(k)) for k in ("state", "minutes", "exit_code", "log", "tree", "pid"))


# ── reauth ───────────────────────────────────────────────────────────

REAUTH_LINE = ("[{lead} → {gig}] 토큰을 갈아 끼워 같은 대화로 다시 떴다 — 하던 단계를 그대로 이어 간다. 지금 단계는 긱 브랜치의 "
               "커밋 제목으로 안다(`git log --format=%s`), 다음 단계 안내가 다시 필요하면 `python3 {flow_main} step <단계>`.")


def reauth(name, lead, wait=False, now=False):
    """떠 있는 긱(작업·리뷰)을 내리고 마더 세션의 지금 토큰으로 **같은 세션 id** 의 대화를 이어 띄운다(claude --resume).
    작업 경로는 건드리지 않는다. 일하는 중이면 기본은 멈춤, wait 면 쉴 때까지 기다림, now 면 바로 내림(토큰이 막혀 턴이 안
    끝날 때). 세션 id 는 긱 기록 → 홈의 세션 등록 차례로 찾고, 그 대화 기록이 없으면 내리기 전에 멈춘다(새 대화로 바꾸지 않는다).
    긱 기기에 닿지 못하면 밀린 명령으로 남기고 멈춘다(_reaching)."""
    return {"flow": name, "gigs": _reaching(name, lead, "reauth", lambda fl: _reauth(fl, ("work", "review"), wait, now))}


def reauth_all(lead):
    """reauth --all: 이 리드의 흐름 전부에서 계정이 어긋난(guard turns 의 stale_token) **작업 긱만** 기다리지 않고(--now 와 같은
    길) 같은 대화로 다시 띄운다. 어긋났으면 기다리지 않는 까닭: 리드의 계정이 바뀌었다는 것은 리드가 옛 토큰을 떠났다는 것이고
    (토큰 정책이 옮겼다 — 대개 한도·문턱), 같은 옛 토큰의 긱은 한도 대기 화면에서 쉼으로 잡히지 않아 기다림이 끝나지 않거나 곧
    못 한다. 이어 띄움은 같은 세션 id 의 대화라 잃는 것은 길어야 도는 중이던 한 턴이다. 리뷰 긱은 대상이 아니다(그때마다 새로 뜬다).
    지문이 없는 옛 긱은 guard 가 어긋났다고 하지 않는다(모름). 하나가 실패해도 이어 간다. 긱 기기에 닿지 못한 흐름은 result
    unreached(밀림 — 실패로 세지 않는다)."""
    _, root, _ = place.lead_context()
    lead_hooks_notice(root)
    found = packages.call("guard", "turns", rules=place.RULES, worktree=root)["coding_jobs"]
    leads = sorted(set(t["lead"] for t in found))
    if lead is None and len(leads) > 1:
        raise Stop("흐름의 리드가 여럿이다(%s) — --lead 를 준다" % ", ".join(leads))
    rows = []
    for t in sorted(found, key=lambda x: x["flow"]):
        if lead not in (None, t["lead"]):
            continue
        stale = t.get("stale_token") or []
        if "review" in stale:
            notice("흐름 '%s' 의 리뷰 긱도 계정이 어긋났다 — 리뷰 긱은 reauth --all 의 대상이 아니다(그때마다 새로 뜬다, "
                   "한 흐름만 갈려면 `coding-job reauth %s`)" % (t["flow"], t["flow"]))
        if "work" not in stale:
            continue
        try:
            for got in _reaching(t["flow"], t["lead"], "reauth", lambda fl: _reauth(fl, ("work",), False, True)):
                rows.append(dict(got, flow=t["flow"], result="relaunched", reason=None))
        except Stop as stop:
            # 긱 기기에 닿지 못함은 실패가 아니라 밀림(unreached — 흐름 기록에 남았다, 기기가 돌아오면 다시 요구된다)
            result = "unreached" if (stop.result or {}).get("unreached") else "failed"
            rows.append({"flow": t["flow"], "role": "work", "result": result, "reason": str(stop)})
    return {"lead_worktree": root, "gigs": rows}


def _reauth(fl, roles, wait, now):
    """reauth 의 몸통 — fl 의 roles 가운데 떠 있는 긱을 내리고 마더 세션의 지금 토큰으로 같은 대화를 이어 띄운다. 긱마다 결과 줄."""
    name = fl.name
    record = fl.need_record()
    need_lead_seat(fl, record, "coding-job reauth")
    home = record["home"]
    need_account(lead_home(fl, record), far=bool(fl.machine))
    conf = place.settings(fl.lead_worktree, fl.lead, fl.records_root)
    plan = []
    for role, gig_name in (("work", fl.work_name), ("review", fl.review_name)):
        if role not in roles:
            continue
        shown = packages.call("gig", "show", home=home, worktree=fl.worktree, name=gig_name, at=fl.at)
        if shown["state"] == "absent":
            continue
        entry, sid, settings_path = _resumable(fl, record, role, gig_name, shown.get("session_id"), "갈아 끼우지 않는다")
        plan.append((role, gig_name, entry, shown, sid, settings_path))
    if not plan:
        raise Stop("흐름 '%s' 에 떠 있는 긱이 없다 — 갈아 끼울 것이 없다. 내려간 긱은 `coding-job resume %s` 로 같은 대화로 다시 띄운다"
                   % (name, name))
    for role, gig_name, entry, shown, sid, settings_path in plan:
        state = shown["state"]
        if state not in REST and not now:
            if not wait:
                raise Stop("긱 %s 이 일하는 중이다(%s) — 쉴 때 다시 부르거나 --wait(쉴 때까지 기다림), 토큰이 막혀 턴이 안 끝나면 --now"
                           % (gig_name, state))
            limit = tuning.seconds("CODING_TOOLS_CODING_JOB_REAUTH_WAIT_SECONDS")
            deadline = time.time() + limit
            while state not in REST:
                if time.time() >= deadline:
                    raise Stop("긱 %s 이 %d초 안에 쉬지 않았다(%s)" % (gig_name, limit, state))
                time.sleep(tuning.seconds("CODING_TOOLS_CODING_JOB_REAUTH_POLL_SECONDS"))
                state = packages.call("gig", "show", home=home, worktree=fl.worktree, name=gig_name, at=fl.at)["state"]
    out = []
    for role, gig_name, entry, shown, sid, settings_path in plan:
        stopped = packages.call("gig", "stop", home=home, worktree=fl.worktree, name=gig_name, at=fl.at)
        old_tab = (dict(entry), stopped) if entry.get("handle") else None
        entry["handle"] = None  # 옛 탭은 새 탭이 뜬 뒤에 닫는다(아래) — _relaunch 가 다시 닫지 않게
        try:
            launched = _relaunch(fl, record, conf, role, gig_name, sid, settings_path, REAUTH_LINE, "reauth_at")
        except Stop:
            if old_tab:  # 새 탭이 못 떴다 — 옛 탭은 그대로 두고 기록도 되돌린다
                entry["handle"] = old_tab[0]["handle"]
                fl.save(record)
            raise
        out.append({"role": role, "gig": gig_name, "session_id": launched["session_id"], "resumed": launched["resumed"],
                    "old_process": stopped.get("process"), "handle": launched["handle"], "pid": launched["pid"],
                    "account": launched["account"], "fingerprint": launched["fingerprint"],
                    "old_fingerprint": entry.get("fingerprint")})
        if old_tab and old_tab[0]["handle"] != launched["handle"]:
            close_gig_tab(fl, *old_tab)  # 새 탭이 뜬 뒤 — 셸만 남았을 때만
    keep_watch(fl)
    return out


def _resumable(fl, record, role, gig_name, found_sid, refuse):
    """같은 대화를 이어 띄울 수 있는지 — 세션 id(긱 기록 → found_sid, 홈의 세션 등록에서 찾은 것), 그 대화 기록, 얹은 설정 파일.
    하나라도 없으면 아무것도 하지 않고 멈춘다(새 대화로 바꿔 띄우지 않는다 — refuse 는 멈춤 글의 끝). 돌려주는 것: (기록의 긱 칸,
    세션 id, 설정 파일). reauth 와 resume 이 같이 쓴다."""
    entry = (record.get("gigs") or {}).get(role) or {}
    sid = entry.get("session_id") or found_sid
    if not sid:
        raise Stop("긱 %s 의 세션 id 를 찾지 못했다(긱 기록·홈의 세션 등록) — 새 대화로 바꿔 띄우면 맥락을 잃어 %s"
                   % (gig_name, refuse))
    if not packages.call("gig", "transcript", home=record["home"], session_id=sid, at=fl.at)["exists"]:
        raise Stop("긱 %s 의 대화 기록(%s/projects/*/%s.jsonl)이 없다 — 이을 수 없어 %s" % (gig_name, record["home"], sid, refuse))
    settings_path = entry.get("settings") or os.path.join(fl.gig_local, "%s-settings.json" % role)
    if not fl.at.exists(settings_path):
        raise Stop("긱 %s 에 얹은 설정 파일이 없다: %s" % (gig_name, settings_path))
    healed = heal_old_paths(fl)
    if healed:
        notice(OLD_PATHS_NOTICE % (gig_name, ", ".join(healed)))
    return entry, sid, settings_path


def _relaunch(fl, record, conf, role, gig_name, sid, settings_path, line, stamp):
    """내려간(또는 막 내린) 긱을 같은 이름·모델·얹은 설정·터미널로 claude --resume <세션 id> 로 다시 띄우고 기록을 고친다 —
    작업 긱이면 얹은 설정을 gig_settings 로 다시 써서(믿는 스크립트의 지금 지문) 띄운다 —
    reauth 와 resume 이 같이 쓰는 띄움 길(띄우기는 gig launch, 계정은 지금처럼 마더 세션을 따라간다). line 은 첫 글 틀,
    stamp 는 기록에 남길 때 칸 이름(reauth_at·resumed_at). 돌려주는 것: gig launch 결과."""
    entry = (record.get("gigs") or {}).get(role) or {}
    values = _values(fl)
    values["gig"] = gig_name
    model = gig_model(record, conf, role)
    if role == "work":  # 얹을 설정을 지금 것으로 다시 만든다 — 믿는 스크립트 지문을 리드 작업 경로의 지금 내용으로
        fresh = json.dumps(gig_settings(fl, "work", record["home"], model, conf["_trusted"], conf.get("_small_forbid")),
                           ensure_ascii=False, indent=2) + "\n"
        put_text(fl, settings_path, fresh)
        if fl.machine:  # 리드 쪽 사본도(리드가 볼 자리)
            _write(os.path.join(fl.local, "work-settings.json"), fresh)
    launched = launch_gig(fl, record, worktree=fl.worktree, home=record["home"], name=gig_name,
                          model=model, settings=settings_path,
                          prompt=_render_text(line, **values), terminal=entry.get("terminal") or conf.get("terminal"),
                          token_dir=fl.gig_local, resume=sid)
    new = _gig_entry(launched)
    new["opened_at"] = entry.get("opened_at") or new["opened_at"]
    new[stamp] = launched["opened_at"]
    record.setdefault("gigs", {})[role] = new
    fl.save(record)
    if entry.get("handle") and entry["handle"] != launched["handle"]:
        # 스스로 끝난 긱의 옛 탭이 기록에 남아 있었다(pause 를 거치지 않음) — 새 탭이 뜬 뒤, 셸만 남았을 때만 닫는다
        close_gig_tab(fl, entry)
    return launched


def gig_model(record, conf, role):
    """다시 띄울 긱의 모델 — 작업 긱은 흐름 기록의 model(open --size·coding-job size 가 박은 것), 그다음 긱 기록의 model,
    둘 다 없으면 지금 설정. 리뷰 긱은 긱 기록의 model, 없으면 지금 설정."""
    entry = (record.get("gigs") or {}).get(role) or {}
    return ((record.get("model") if role == "work" else None) or entry.get("model")
            or (place.model(conf, "work") if role == "work" else place.model(conf, role)))


def set_size(name, lead, value, wait=None):
    """흐름 크기를 바꾼다 — 긱 브랜치에 곁 단계 빈 커밋 '<흐름> size: <크기> …' 를 남기고(크기는 커밋으로 안다 — guard·inspect 가
    그때부터 그 크기의 규칙으로 본다) 흐름 기록의 size·model·models 를 고친다. 작업 긱이 쉬고 작업 경로가 깨끗해야 한다(--wait).
    small → normal(올림): 빠진 설계 검토·둘째 리뷰어를 돌려야 done 이다 — plan 이 있으면 다음은 coding-job review(리드 차례
    upsize). normal → small 은 설계 검토를 열기 전(plan-review-ask 없음)에만. 새 모델은 다음에 작업 긱을 다시 띄울 때부터(pause 뒤
    resume·reauth·move). 돌려주는 것: 앞뒤 크기·모델, 다시 띄워야 하는지, 다음 할 일."""
    fl = _lead_flow(name, lead)
    record = fl.need_record()
    need_lead_seat(fl, record, "coding-job size")
    conf = place.settings(fl.lead_worktree, fl.lead, fl.records_root)
    t = turn(fl)
    no_rebase(t, name)
    seen = [s["step"] for s in t["steps"]]
    now = t.get("size") or record.get("size") or "normal"
    if value == now:
        raise Stop("흐름 '%s' 은 이미 %s 다" % (name, value))
    if "merge" in seen:
        raise Stop("흐름 '%s' 은 이미 합쳤다 — 크기를 바꾸지 않는다" % name)
    if value == "small" and "plan-review-ask" in seen:
        raise Stop("설계 검토를 이미 연 흐름(plan-review-ask)은 small 로 내리지 않는다")
    phase = record.get("phase") or "plan"
    model = place.impl_model(conf, value) if phase == "impl" else place.work_model(conf, value)
    t = rested(fl, t, lambda x: x["work"] in REST and x["review"] in REST,
               lambda x: "긱이 일하는 중이다(작업 긱 %s, 리뷰 긱 %s) — 쉴 때 크기를 바꾼다" % (x["work"], x["review"]), wait)
    need_clean(fl)
    before = {"size": now, "model": gig_model(record, conf, "work")}
    why = "빠진 설계 검토·둘째 리뷰어를 돌린다" if value == "normal" else "설계 검토를 건너뛰고 리뷰어 하나"
    packages.call("merge", "record", worktree=fl.worktree, title="%s size: %s — %s" % (name, value, why), at=fl.at)
    record["size"], record["model"] = value, model
    record.setdefault("models", {})[phase] = model
    if value == "small":
        record["models"]["impl"] = model
    fl.save(record)
    running = ((record.get("gigs") or {}).get("work") or {}).get("model")
    relaunch = bool(running) and running != model
    if relaunch:
        notice("작업 긱은 아직 %s 로 돈다 — 새 모델 %s 는 다시 띄울 때부터: `coding-job pause %s` 뒤 `coding-job resume %s`"
               % (running, model, name, name))
    upsized = value == "normal" and "plan" in seen and "plan-review-ask" not in seen
    nxt = ("coding-job review %s — 빠진 설계 검토를 연다(그 뒤 resume: 작업 긱이 지적을 처리하고 리뷰어 둘로 review 부터 "
           "다시 done)" % name) if upsized else None
    if nxt:
        notice("크기를 normal 로 올렸다 — 다음: " + nxt)
    return {"flow": name, "size": value, "model": model, "before": before, "relaunch_needed": relaunch, "next": nxt}


def _render_text(text, **values):
    for key, value in values.items():
        text = text.replace("{%s}" % key, value)
    return text


# ── lead-start (SessionStart 훅) ─────────────────────────────────────

START_SOURCES = ("startup", "resume")  # 세션 프로세스가 새로 뜨는 시작 사건 — src/hooks/hooks.json 의 SessionStart matcher 와 같다
LEAD_START_LINE = "리드 계정이 바뀌어 긱 %d개를 다시 띄웠다: %s — `coding-job status`로 차례를 본다"
LEAD_START_CLAIMED = "흐름 기록의 리드를 지금 세션의 에이전트 %s 로 맞췄다: %s — 이 흐름들의 지켜보기 알림이 이 세션으로 온다"
LEAD_START_HEALED = ("긱 설정에 박힌 옛 경로(판 0.2.0 전 packages/)를 새 자리로 고쳤다: %s — 떠 있는 긱은 옛 훅 줄을 "
                     "쥐고 있어 도구 호출이 막힐 수 있으니 다시 띄운다: %s")


def lead_start(payload):
    """리드 시작 훅(SessionStart)의 몸통 — 만든 주체(리드)가 자기 긱을 관리한다. 훅 입력의 cwd 가 리드 작업
    경로이고(긱 작업 경로·git 밖·detached HEAD 면 아무것도 안 함 — guard 리드 훅이 가리는 것과 같은 규칙) 이 자리에서 연 흐름
    가운데 작업 긱의 계정이 지금 세션(마더 — 훅 프로세스의 조상인 리드 Claude)과 어긋난 것(guard turns 의 stale_token)이 있으면,
    리드마다 reauth --all 과 같은 길로 다시 띄운다(일하는 중이어도, 리뷰 긱은 대상 아님). 그 앞에 이 자리에서 연 흐름의 리드 쪽
    긱 설정·첫 지시에 박힌 옛 경로(판 0.2.0 전 packages/)를 고쳐 쓰고, 고친 흐름 가운데 다시 띄우지 않은 것은 pause·resume 을
    가리키는 줄을 더한다(떠 있는 긱은 옛 훅 줄을 쥐고 있다). (세션에 넣을 글 또는 None, 실패 줄들). 세팅 스위치는 보지 않는다 — 늘 돈다."""
    source = payload.get("source")
    if source is not None and source not in START_SOURCES:
        return None, []
    cwd = payload.get("cwd") if isinstance(payload.get("cwd"), str) else os.getcwd()
    try:
        _, root, _ = place.lead_context(cwd)
    except Stop:
        return None, []  # git 밖·긱 작업 경로·detached HEAD
    healed, failed = _heal_lead_flows(root)
    claimed, missed = _claim_lead_flows(root)
    failed += missed
    found = packages.call("guard", "turns", rules=place.RULES, worktree=root)["coding_jobs"]
    leads = sorted(set(t["lead"] for t in found if "work" in (t.get("stale_token") or [])))
    rows = []
    if leads:
        os.chdir(root)  # reauth --all 은 지금 자리(cwd)로 리드 작업 경로를 찾는다
        for lead in leads:
            rows += reauth_all(lead)["gigs"]
    flows = [row["flow"] for row in rows if row["result"] == "relaunched"]
    failed += ["%s: %s" % (row["flow"], row["reason"]) for row in rows if row["result"] == "failed"]
    lines = [LEAD_START_LINE % (len(flows), ", ".join(flows))] if flows else []
    if claimed:
        lines.append(LEAD_START_CLAIMED % (place.session_agent(), ", ".join(claimed)))
    left = [flow for flow in healed if flow not in flows]  # 다시 띄운 긱은 이미 고친 설정으로 떴다
    if left:
        lines.append(LEAD_START_HEALED % (", ".join(left), " · ".join(
            "`coding-job pause %s` 뒤 `coding-job resume %s`" % (flow, flow) for flow in left)))
    return ("\n".join(lines) or None), failed


def _claim_lead_flows(root):
    """이 리드 작업 경로에서 연 흐름마다 흐름 기록의 리드 에이전트 칸을 지금 세션의 것으로(claim_lead — 다시 띄워 등록 이름이 바뀐
    리드도 열린 흐름의 알림을 받게). 바꾼 흐름의 지켜보기가 살아 있으면 다시 띄운다(keep_watch). 돌려주는 것: (다른 이름의
    에이전트로 맞춘 흐름 이름들, 실패 줄들)."""
    if not place.session_agent():
        return [], []
    r = place.rules()
    moved, failed = [], []
    for lead, flow, _ in records.opened(r, root):  # 뿌리 후보마다
        if not place.LEAD_NAME.match(lead):
            continue
        try:
            one = place.Flow(r, root, lead, flow)
            alive = watch.watching(one)
            got = claim_lead(one)
            if got and alive:
                watch.stop(one)
                watch.ensure(one, waiting=True)
            if got == "moved":
                moved.append(flow)
        except (OSError, ValueError, Stop) as error:
            failed.append("%s: 리드 에이전트 칸을 맞추지 못했다(%s)" % (flow, error))
    return moved, failed


def _heal_lead_flows(root):
    """이 리드 작업 경로에서 연 흐름마다 리드 쪽 긱 설정·첫 지시의 옛 경로를 고친다(다른 기기의 사본은 resume·reauth 가 다시
    띄울 때 고친다 — 세션 시작에서 다른 기기에 닿지 않는다). 돌려주는 것: (고친 흐름 이름들, 실패 줄들)."""
    r = place.rules()
    healed, failed = [], []
    for lead, flow, _ in records.opened(r, root):  # 뿌리 후보마다
        if not place.LEAD_NAME.match(lead):
            continue
        try:
            if heal_old_paths(place.Flow(r, root, lead, flow), far=False):
                healed.append(flow)
        except (OSError, Stop) as error:
            failed.append("%s: 옛 경로를 고치지 못했다(%s)" % (flow, error))
    return healed, failed


# ── verify-state (다른 기기에서 부르는 안쪽 명령) ────────────────────────────

def verify_state_here(root, tree, records_root=None):
    """그 기기의 본 저장소 자리(root)의 검증 기록 상태 — 리드가 다른 기기의 긱 검증을 볼 때 접두 너머로 부른다(같은 판정
    libs/verifyrec.py, pid 가 살았는지도 이 기기에서)."""
    rules = records.rooted(place.rules(), records_root)
    return verifyrec.state_at(rules, root, tree)


# ── watch (앞에서 도는 명령 — 지켜보기의 사건을 한 줄로) ─────────────────────

def watch_events(name, lead, every_flow=False):
    """사건 파일(지켜보기가 흐름마다 .local/<리드>/<흐름>/events.log 에 남긴다)에서 아직 안 본 사건 하나를 낸다. 없으면 생길 때까지
    기다렸다 낸다 — 리드 세션이 자기 배경 작업으로 걸어 두면 끝날 때 깨어난다(지켜보기의 전달을 사건 파일 길로 고른 때의 길).
    돌려주는 것: 낼 한 줄."""
    if every_flow:
        _, root, _ = place.lead_context()
        flows = list(_lead_flows(root).values())
        if not flows:
            raise Stop("이 리드 작업 경로에 열린 흐름이 없다")
    else:
        flows = [place.find_flow(name, lead)]
    for one in flows:
        keep_watch(one)
    marks = dict((one.name, watch.seen_mark(one)) for one in flows)
    while True:
        for one in flows:
            line, mark = watch.next_event(one, marks[one.name])
            marks[one.name] = mark
            if line:
                watch.save_mark(one, mark)
                return line
        time.sleep(watch.poll_seconds())
