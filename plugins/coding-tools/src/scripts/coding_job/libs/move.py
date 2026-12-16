"""coding-job move — 흐름의 긱(작업 긱)을 다른 기기로 옮긴다.

    move <흐름> --machine <기기> [--lead <리드>] [--wait [초]]
    move --all --machine <기기> [--lead <리드>] [--wait [초]]     (이 리드의 열린 흐름 전부 — 이미 그 기기면 건너뜀)

그 기기에 닿는 길은 긱을 열 때와 같이 세션 환경의 닿는 법 명령(STUDIO_REACH)뿐이다 — 누구 것인지 모른다(경계 2). 리드와 같은 기기를
가리키면 같은 기기의 긱이 된다(리드 홈을 같이 쓴다).

차례(가장 중요한 조건 — 옮기다 깨져 대화를 못 잇는 일이 없어야 하고, 새 기기에서 이어지는 것을 확인하기 전에는 옛 것을 지우지 않는다):
  먼저 볼 것  긱이 일하는 중·검증이 도는 중이면 거절(--wait 면 쉴 때까지), 리베이스 중·리뷰 긱이 떠 있음·이을 대화 없음·옮길 기기에
              같은 작업 경로가 있음이면 멈춤 — 아무것도 바꾸지 않는다(종료 2)
  stop        긱 기록에 '옮기는 중'(moving)을 적고 지켜보기를 내린 뒤 긱을 곱게 내리고(SIGTERM) 탭을 닫는다
  branch      긱 브랜치 끝과 커밋 안 된 변경(임시 커밋 하나 — 추적 안 된 새 파일 포함, 무시된 파일 제외)을 묶음으로 새 기기에
              (libs/bundle.py carry — 임시 이름 refs/coding-job/move/…, 끝나면 양쪽에서 지운다). 새 기기의 같은 이름 가지는 없으면
              만들고 뒤면 앞으로, 갈라졌으면 멈춘다
  worktree    새 기기에 그 가지 그대로 작업 경로를 연다(gig make --existing)
  changes     커밋 안 된 변경을 들인다(read-tree 로 작업 경로에, index 는 HEAD 그대로 — 올려 둔 것과 안 올린 것의 구분은 옮기지 않는다)
  conversation 긱 대화 기록(<홈>/projects/<작업 경로 이름>/<세션>.jsonl)을 새 홈의 새 작업 경로 이름 폴더로 복사
  verify      요약값 대조 — 가지 끝·작업 경로 상태의 트리·대화 기록의 크기와 sha256
  resume      새 기기에서 같은 세션으로 이어 띄우고(claude --resume) 그 세션이 떴고 대화 기록 앞부분이 옮긴 것과 같은지 확인
  record      긱 기록을 새 자리(기기·작업 경로·홈·세션 손잡이)로 고친다 — 여기까지 실패하면 되돌린다
  retire      옛 작업 경로를 치운다(커밋 안 된 변경은 그 저장소 stash 에 남기고 gig remove --keep-branch, 강제 없음). 가지·대화
              기록은 옛 기기에도 남긴다 — 여기부터는 되돌리지 않는다(새 기기가 정본)
  되돌림      새 기기의 긱을 내리고 새 작업 경로를 같은 방식으로 치우고(가지·대화 기록 사본은 남김) 기록을 되돌린 뒤, 떠 있던 긱이면
              옛 기기에서 같은 대화로 다시 띄운다(결과 moved false·failed_at·reason·undone·kept, 종료 1)
내려가 있던 긱(pause 등)도 옮긴다 — 이어지는 것을 확인한 뒤 다시 내려 둔다. 지켜보기는 끝에 새 자리로 다시 붙는다(옮기는 동안은
내려 두어 멈춤 헛알림이 나지 않는다 — 기록의 moving 이 있으면 붙지도 않는다).
"""
import hashlib
import json
import os
import re

from coding_job.libs import packages, place, watch, work
from libs import bundle, records
from libs.errors import Stop

TEMP = "refs/coding-job/move/%s/%s/"  # 옮김용 임시 이름(리드, 흐름) — 끝나면 양쪽에서 지운다
ZERO = "0" * 40

MOVE_LINE = ("[{lead} → {gig}] 리드가 이 긱을 다른 기기로 옮겨 같은 대화로 다시 띄웠다 — 작업 경로가 {worktree} 로 바뀌었다(커밋과 "
             "커밋 안 된 변경을 그대로 옮겼다 — 옛 작업 경로는 쓰지 않는다). 하던 단계를 그대로 이어 간다. 지금 단계는 긱 브랜치의 "
             "커밋 제목으로 안다(`git log --format=%s`), 다음 단계 안내가 다시 필요하면 `python3 {flow_main} step <단계>`.")

# 작업 경로의 지금 상태 — 'HEAD 트리 지문' 한 줄. 지문은 임시 index 에 추적 안 된 새 파일까지(무시된 것 빼고) 올린 트리 —
# 두 기기의 작업 경로 상태를 견주는 값이다(진짜 index 는 건드리지 않는다).
STATE = r"""cd "$1" || exit 1
h=$(git rev-parse --verify -q HEAD) || exit 1
b=$(git rev-parse "HEAD^{tree}") || exit 1
i=$(mktemp "${TMPDIR:-/tmp}/tools-move-index.XXXXXX") || exit 1
rm -f "$i"
t=$(GIT_INDEX_FILE="$i" git read-tree HEAD && GIT_INDEX_FILE="$i" git add -A && GIT_INDEX_FILE="$i" git write-tree); c=$?
rm -f "$i"
[ $c -eq 0 ] || exit 1
printf '%s %s %s\n' "$h" "$t" "$b"
"""
# 보내는 쪽: 지문 트리($2)를 HEAD($3) 위 임시 커밋으로 묶어 임시 이름($4)에 건다(작업 경로·index·가지는 그대로).
SNAP = r"""cd "$1" || exit 1
export GIT_AUTHOR_NAME=coding-job GIT_AUTHOR_EMAIL=coding-job@localhost
export GIT_COMMITTER_NAME=coding-job GIT_COMMITTER_EMAIL=coding-job@localhost
c=$(git commit-tree "$2" -p "$3" -m "coding-job move: 커밋 안 된 변경") || exit 1
git update-ref "$4" "$c" || exit 1
printf '%s\n' "$c"
"""
# 받는 쪽: 같은 커밋에 깨끗할 때만 임시 커밋($3)의 트리를 작업 경로에 들이고 index 는 HEAD 로 둔다(git reset 은 index 만).
APPLY = r"""cd "$1" || exit 1
[ "$(git rev-parse HEAD)" = "$2" ] || { echo "받는 작업 경로가 같은 커밋이 아니다: $1" >&2; exit 4; }
[ -z "$(git status --porcelain)" ] || { echo "받는 작업 경로가 깨끗하지 않다: $1" >&2; exit 4; }
git read-tree -m -u HEAD "$3" && git reset -q
"""
# 대화 기록 사본 두기 — $1 자리. 이미 있으면(예전에 그 자리에 있던 긱) 지우지 않고 옆 이름($1.before-move-$2)으로 비켜 둔다.
PUT = r"""umask 077
mkdir -p "$(dirname "$1")" || exit 1
if [ -e "$1" ]; then mv "$1" "$1.before-move-$2" || exit 1; echo aside; fi
t=$(mktemp "$1.XXXXXX") || exit 1
cat > "$t" || { rm -f "$t"; exit 1; }
mv "$t" "$1"
"""
# 파일의 크기와 앞 n 바이트(음수면 전부)의 sha256 — 그 기기에서(대화 기록을 통째로 건네받지 않고 견준다).
PRINT = r"""import hashlib, json, os, sys
path, size = sys.argv[1], int(sys.argv[2])
if not os.path.isfile(path):
    sys.stdout.write(json.dumps({"exists": False}) + "\n")
    sys.exit(0)
h = hashlib.sha256()
left = size
with open(path, "rb") as f:
    while left != 0:
        part = f.read(1 << 20 if left < 0 else min(1 << 20, left))
        if not part:
            break
        h.update(part)
        if left > 0:
            left -= len(part)
sys.stdout.write(json.dumps({"exists": True, "size": os.path.getsize(path), "sha256": h.hexdigest()}) + "\n")
"""


class Here(Stop):
    """긱이 이미 그 기기에 있다 — --all 에서는 건너뜀(실패가 아니다)."""


def talk_folder(path):
    """Claude 가 대화 기록을 두는 폴더 이름 — 작업 폴더 실제 경로의 영문·숫자 밖 글자를 '-' 로(agents 의 옮기기와 같은 판정 —
    실제 홈의 폴더 이름들로 확인한 꼴. 코드는 나눠 쓰지 않는다)."""
    return re.sub(r"[^A-Za-z0-9]", "-", path)


def _one_line(error):
    return " ".join(str(error).split())[:600]


class _Moving(object):
    def __init__(self):
        self.step = None
        self.steps, self.undone, self.kept, self.notes = [], [], [], []
        self.stopped = False  # 옛 긱을 이번에 내렸나
        self.branch = None  # 새 기기의 가지를 어떻게 했나(new·forward·same)
        self.worktree = False  # 새 기기에 작업 경로를 만들었나
        self.talk = None  # 새 기기에 둔 대화 기록 사본 자리
        self.launched = None  # 새 기기에서 띄운 결과
        self.old_refs, self.new_refs = [], []  # 양쪽의 임시 이름

    def did(self, step, detail):
        self.steps.append({"step": step, "detail": detail})


def _state(at, worktree):
    done = at.run(["sh", "-c", STATE, "sh", worktree])
    parts = done.stdout.split()
    if done.returncode != 0 or len(parts) != 3:
        raise Stop("작업 경로 상태를 읽지 못했다(%s): %s" % (worktree, done.stderr.strip()[:300]))
    return {"head": parts[0], "tree": parts[1], "base": parts[2]}


def _print(at, path, size=-1):
    done = at.run([at.python(), "-c", PRINT, path, str(size)])
    if done.returncode != 0:
        raise Stop("파일을 견주지 못했다(%s): %s" % (path, done.stderr.strip()[:300]))
    return json.loads(done.stdout)


def _target(fl, record, machine):
    """옮길 기기의 자리 — 닿는 법 명령에 물어(리드 브랜치를 그 기기로 보내며) 새 Flow. 같은 기기면 리드와 같은 자리."""
    got = work.reached(place.reach(machine, record.get("lead_branch"), cwd=fl.lead_worktree))
    work.REACHED[machine] = got
    return place.Flow(fl.rules, fl.lead_worktree, fl.lead, fl.name).far(machine, got)


def _where(fl):
    return "%s 기기" % fl.machine if fl.machine else "리드와 같은 기기"


def _verifying(t):
    return (t.get("verify") or {}).get("state") == "running"


def move(name, lead, machine, wait=None):
    """coding-job move <흐름> --machine <기기>. 결과는 위 머리말 — moved 참이면 끝까지, 거짓이면 되돌린 것."""
    return _move(work._lead_flow(name, lead), machine, wait)


def move_all(lead, machine, wait=None):
    """coding-job move --all --machine <기기> — 이 리드(기록이 하나뿐이면 --lead 없이)의 열린 흐름 전부를 차례로. 하나가 멈춰도 잇는다.
    이미 그 기기에 있는 흐름은 skipped."""
    r, root, _ = place.lead_context()
    found = {}
    for one, flow, _ in records.opened(r, root):  # 뿌리 후보마다(세팅의 뿌리들과 기본)
        if place.LEAD_NAME.match(one):
            found.setdefault(one, []).append(flow)
    if lead is None:
        if len(found) > 1:
            raise Stop("흐름의 리드가 여럿이다(%s) — --lead 를 준다" % ", ".join(sorted(found)))
        lead = next(iter(found), None)
    if not found.get(lead):
        raise Stop("이 리드 작업 경로에 리드 '%s' 의 열린 흐름이 없다" % lead)
    work.lead_seen(root, lead)
    rows = []
    for flow in found[lead]:
        try:
            fl = place.Flow(r, root, lead, flow)
            work.attach(fl, fl.record())
            rows.append(_move(fl, machine, wait))
        except Here as here:
            rows.append({"flow": flow, "moved": False, "skipped": str(here)})
        except Stop as stop:
            rows.append({"flow": flow, "moved": False, "failed_at": "check", "reason": _one_line(stop)})
    return {"lead_worktree": root, "lead": lead, "machine": machine, "flows": rows}


def _move(fl, machine, wait):
    record = fl.need_record()
    work.need_lead_seat(fl, record, "coding-job move")
    new = _target(fl, record, machine)
    if (new.machine or None) == (fl.machine or None):
        raise Here("흐름 '%s' 의 긱은 이미 %s 에 있다 — 옮길 곳은 다른 기기다" % (fl.name, _where(fl)))
    # ── 먼저 볼 것(아무것도 바꾸지 않는다) ──
    t = work.turn(fl)
    work.no_rebase(t, fl.name)
    if t["review"] != "absent":
        raise Stop("흐름 '%s' 의 리뷰 긱이 떠 있다(%s) — 리뷰 긱은 옮기지 않는다. 리뷰가 끝나 치운 뒤(resume) 옮긴다"
                   % (fl.name, t["review"]))
    t = work.rested(fl, t, lambda x: x["work"] in work.REST and not _verifying(x) and x["review"] == "absent",
                    lambda x: "긱이 하위 명령을 돌리는 중이라 옮기지 않는다(작업 긱 %s%s, 리뷰 긱 %s)"
                    % (x["work"], ", 검증이 도는 중" if _verifying(x) else "", x["review"]), wait)
    shown = packages.call("gig", "show", home=record["home"], worktree=fl.worktree, name=fl.work_name, at=fl.at)
    entry, sid, old_settings = work._resumable(fl, record, "work", fl.work_name, shown.get("session_id"), "옮기지 않는다")
    if new.at.exists(new.worktree):
        raise Stop("옮길 기기(%s)에 작업 경로가 이미 있다: %s — 옮기지 않았다" % (_where(new), new.worktree))
    mother = work.lead_home(fl, record)
    work.need_account(mother, far=bool(new.machine))
    conf = place.settings(fl.lead_worktree, fl.lead, fl.records_root)
    model = work.gig_model(record, conf, "work")
    terminal = entry.get("terminal") or conf.get("terminal")
    home = new.gig_home or mother  # 새 기기의 긱 홈(리드와 같은 기기면 리드 홈을 같이)
    if new.machine:
        packages.call("gig", "home", home=home, at=new.at)
    work.tab_ready(new, terminal)
    running = t["work"] != "absent"
    plain = dict(record)
    m = _Moving()
    out = {"flow": fl.name, "from": fl.machine, "to": new.machine, "session_id": sid, "was": t["work"], "moved": False,
           "worktree": new.worktree, "steps": m.steps, "undone": m.undone, "kept": m.kept}
    record["moving"] = {"to": new.machine, "at": work._now()}
    fl.save(record)
    watch.stop(fl)  # 옮기는 동안 지켜보기는 내려 둔다 — '뜻밖에 내려감' 헛알림이 나지 않게(moving 이면 다시 붙지도 않는다)
    temp = TEMP % (fl.lead, fl.name)
    try:
        m.step = "stop"
        if running:
            stopped = packages.call("gig", "stop", home=record["home"], worktree=fl.worktree, name=fl.work_name, at=fl.at)
            m.stopped = True
            if entry.get("handle"):
                work.close_gig_tab(fl, entry, stopped)  # 셸만 남았을 때만 — 아니면 알림
            m.did("stop", "옛 긱 내림(%s)·탭 닫음" % stopped.get("process"))
        else:
            if entry.get("handle"):  # 스스로 끝난 긱의 옛 탭이 기록에 남아 있다 — 셸만 남았을 때만 닫는다
                work.close_gig_tab(fl, entry)
            m.did("stop", "이미 내려가 있었다%s" % ("(pause)" if record.get("paused") else ""))

        m.step = "branch"
        before = _state(fl.at, fl.worktree)
        pairs = [("refs/heads/" + fl.branch, temp + "tip")]
        changed = before["tree"] != before["base"]
        if changed:
            done = fl.at.run(["sh", "-c", SNAP, "sh", fl.worktree, before["tree"], before["head"], temp + "changes"])
            if done.returncode != 0:
                raise Stop("커밋 안 된 변경을 묶지 못했다: %s" % done.stderr.strip()[:300])
            m.old_refs.append(temp + "changes")
            pairs.append((temp + "changes", temp + "changes"))
        m.new_refs = [dst for _, dst in pairs]
        tips = bundle.carry(fl.at, fl.root, new.at, new.root, pairs,
                            have=("HEAD", "refs/heads/" + plain.get("lead_branch", "HEAD"), "refs/heads/" + fl.branch))
        tip = tips["refs/heads/" + fl.branch]
        if tip != before["head"]:
            raise Stop("묶는 사이 긱 브랜치가 바뀌었다(%s → %s)" % (before["head"][:12], tip[:12]))
        m.branch = _settle_branch(new, fl.branch, tip)
        m.did("branch", "가지 %s %s(%s)%s" % (fl.branch, m.branch, tip[:12], " · 커밋 안 된 변경 묶음" if changed else ""))

        m.step = "worktree"
        packages.call("gig", "make", "--existing", lead_worktree=new.root, worktree=new.worktree, branch=fl.branch,
                      at=new.at)
        m.worktree = True
        if new.machine:
            place.exclude_far(new.at, new.root, fl.rules)
        m.did("worktree", new.worktree)

        m.step = "changes"
        if changed:
            done = new.at.run(["sh", "-c", APPLY, "sh", new.worktree, tip, temp + "changes"])
            if done.returncode != 0:
                raise Stop("커밋 안 된 변경을 들이지 못했다: %s" % done.stderr.strip()[:300])
        after = _state(new.at, new.worktree)
        if after["tree"] != before["tree"]:
            raise Stop("옮긴 작업 경로 상태가 다르다(지문 %s ≠ %s)" % (after["tree"][:12], before["tree"][:12]))
        m.did("changes", "커밋 안 된 변경 %s(지문 %s)" % ("옮김" if changed else "없음", after["tree"][:12]))

        m.step = "conversation"
        old_top = place.ok(fl.worktree, "rev-parse", "--show-toplevel", at=fl.at)
        src = os.path.join(record["home"], "projects", talk_folder(old_top), sid + ".jsonl")
        if not _print(fl.at, src, 0)["exists"]:
            src = packages.call("gig", "transcript", home=record["home"], session_id=sid, at=fl.at)["file"]
        got = fl.at.run(["cat", src], binary=True)
        if got.returncode != 0:
            raise Stop("대화 기록을 읽지 못했다: %s" % src)
        talk = got.stdout
        talk_sha = hashlib.sha256(talk).hexdigest()
        new_top = place.ok(new.worktree, "rev-parse", "--show-toplevel", at=new.at)
        dst = os.path.join(home, "projects", talk_folder(new_top), sid + ".jsonl")
        done = new.at.run(["sh", "-c", PUT, "sh", dst, work._now().replace(":", "")], data=talk, binary=True)
        if done.returncode != 0:
            raise Stop("대화 기록을 두지 못했다(%s): %s" % (dst, done.stderr.decode("utf-8", "replace").strip()[:300]))
        m.talk = dst
        if b"aside" in done.stdout:
            m.kept.append("새 자리에 있던 같은 세션의 옛 대화 기록은 %s.before-move-… 로 비켜 두었다" % dst)
        m.did("conversation", "%s → %s (%d바이트)" % (src, dst, len(talk)))

        m.step = "verify"
        seen_tip = place.ok(new.root, "rev-parse", "refs/heads/" + fl.branch, at=new.at)
        seen = _print(new.at, dst)
        if seen_tip != tip or after["head"] != tip:
            raise Stop("새 기기의 가지·작업 경로 끝이 옮긴 것과 다르다(%s)" % seen_tip[:12])
        if not seen.get("exists") or seen["size"] != len(talk) or seen["sha256"] != talk_sha:
            raise Stop("새 기기의 대화 기록이 옮긴 것과 다르다(%s)" % dst)
        m.did("verify", "끝 커밋 %s·작업 경로 지문 %s·대화 기록 sha256 %s 같음" % (tip[:12], after["tree"][:12], talk_sha[:12]))

        m.step = "resume"
        settings_text = json.dumps(work.gig_settings(new, "work", home, model, conf["_trusted"], conf.get("_small_forbid")), ensure_ascii=False,
                                   indent=2) + "\n"
        settings_path = os.path.join(new.gig_local, "work-settings.json")
        work.put_text(new, settings_path, settings_text)  # 리드와 같은 기기면 리드 쪽 사본 자리(옛 긱은 다른 기기 것을 쓴다)
        brief = os.path.join(fl.local, "work-brief.md")
        if new.machine and os.path.isfile(brief):
            with open(brief, encoding="utf-8") as f:
                new.at.write(os.path.join(new.gig_local, "work-brief.md"), f.read())
        values = work._values(new)
        values["gig"] = fl.work_name
        m.launched = work.launch_gig(new, dict(plain, lead_home=mother), worktree=new.worktree, home=home,
                                     name=fl.work_name, model=model, settings=settings_path,
                                     prompt=work._render_text(MOVE_LINE, **values), terminal=terminal,
                                     token_dir=new.gig_local, resume=sid)
        if m.launched.get("session_id") != sid or m.launched.get("state") == "absent":
            raise Stop("새 기기의 긱이 같은 세션(%s)으로 떠 있지 않다(세션 %s, %s)"
                       % (sid, m.launched.get("session_id"), m.launched.get("state")))
        head = _print(new.at, dst, len(talk))
        if not head.get("exists") or head["sha256"] != talk_sha:
            raise Stop("새 기기의 대화 기록 앞부분이 옮긴 것과 다르다(%s)" % dst)
        m.did("resume", "같은 세션 %s 로 이어 떴다(%s, 대화 기록 %d바이트 → %d바이트, 앞부분 같음)"
              % (sid, m.launched.get("handle"), len(talk), head["size"]))

        m.step = "record"
        done_record = dict(plain)
        done_record.update({"worktree": new.worktree, "home": home, "trust_added": bool(m.launched["trust_added"])})
        if new.machine:
            done_record.update({"machine": new.machine, "root": new.root, "lead_home": mother})
        else:
            for key in ("machine", "root", "lead_home"):
                done_record.pop(key, None)
        gig = work._gig_entry(m.launched)
        gig["opened_at"] = entry.get("opened_at") or gig["opened_at"]
        gig["moved_at"] = m.launched["opened_at"]
        done_record.setdefault("gigs", {})
        done_record["gigs"] = dict(done_record["gigs"], work=gig, review=None)
        done_record["moves"] = list(plain.get("moves") or []) + [
            {"from": fl.machine, "to": new.machine, "at": work._now(), "session_id": sid}]
        if new.machine:  # 리드 쪽 사본도 새 것으로(첫 지시·설정을 리드가 볼 자리)
            work._write(os.path.join(fl.local, "work-settings.json"), settings_text)
        fl.save(done_record)
        facts = os.path.join(fl.local, "facts.json")
        if os.path.exists(facts):
            os.remove(facts)  # 옛 기기의 사실 — 새 기기면 아래에서 새로 본다
        m.did("record", "긱 기록을 %s·%s 로" % (_where(new), new.worktree))
    except Stop as stop:
        out.update(failed_at=m.step, reason=_one_line(stop))
        _undo(m, fl, new, plain, running, conf, sid, old_settings)
        return _done(m, fl, new, out)
    out["moved"] = True
    _retire(m, fl, new, plain)
    if not running:  # 내려가 있던 긱 — 이어지는 것을 확인했으니 다시 내려 둔다
        try:
            stopped = packages.call("gig", "stop", home=home, worktree=new.worktree, name=fl.work_name, at=new.at)
            if m.launched.get("handle"):
                work.close_gig_tab(new, m.launched, stopped)
            done_record["gigs"]["work"]["handle"] = None
            fl.save(done_record)
            m.did("down", "내려가 있던 긱이라 확인 뒤 다시 내려 두었다")
        except Stop as stop:
            m.notes.append("새 기기에서 다시 내리지 못했다 — %s" % _one_line(stop))
    return _done(m, fl, new, out)


def _done(m, fl, new, out):
    """임시 이름을 양쪽에서 치우고, 지켜보기를 지금 자리(옮겼으면 새 자리)로 다시 붙이고, 알림을 싣는다."""
    for at, repo, refs in ((fl.at, fl.root, m.old_refs), (new.at, new.root, m.new_refs)):
        for ref in refs:
            if place.git(repo, "rev-parse", "--verify", "-q", ref, at=at).returncode == 0:
                place.git(repo, "update-ref", "-d", ref, at=at)
    one = new if out["moved"] else fl
    if out["moved"] and new.machine:
        try:
            work.probe(new, new.record())
        except (Stop, ValueError) as error:
            m.notes.append("새 기기의 긱을 아직 보지 못했다 — %s" % _one_line(error))
    work.keep_watch(one)
    for text in m.notes:
        work.notice(text)
    return out


def _settle_branch(new, branch, tip):
    """새 기기의 같은 이름 가지를 받아 온 끝(tip)으로 — 없으면 만들고(new), 뒤면 앞으로(forward), 같으면 그대로(same). 갈라졌거나
    그 가지가 그 기기의 다른 작업 경로에 열려 있으면 바꾸지 않고 멈춘다."""
    found = place.git(new.root, "rev-parse", "--verify", "-q", "refs/heads/" + branch, at=new.at)
    old = found.stdout.strip() if found.returncode == 0 else None
    if old == tip:
        return "same"
    if old:
        if place.git(new.root, "merge-base", "--is-ancestor", old, tip, at=new.at).returncode != 0:
            raise Stop("옮길 기기의 가지 %s(%s)가 옮길 끝(%s)의 뒤가 아니다(갈라졌다) — 바꾸지 않았다" % (branch, old[:12], tip[:12]))
        listed = place.ok(new.root, "worktree", "list", "--porcelain", at=new.at)
        if "branch refs/heads/%s" % branch in listed.splitlines():
            raise Stop("옮길 기기에서 가지 %s 가 다른 작업 경로에 열려 있다 — 바꾸지 않았다" % branch)
    place.ok(new.root, "update-ref", "refs/heads/" + branch, tip, old or ZERO, at=new.at)
    return "forward" if old else "new"


def _retire_worktree(at, repo, worktree, branch, label, home=None, untrust=False):
    """작업 경로를 치운다(가지는 둔다) — 커밋 안 된 변경이 있으면 지우지 않고 그 저장소의 stash 에 남긴 뒤 gig remove --keep-branch
    (강제 없음). 돌려주는 것: 남긴 것 한 줄 또는 None."""
    left = None
    if not at.isdir(worktree):
        return left
    if place.ok(worktree, "status", "--porcelain", at=at).strip():
        # stash 는 커밋을 만든다 — 새로 준비한 기기의 본 저장소에는 사용자 신원이 없을 수 있어 이 커밋에만 흐름의 이름을 준다
        place.ok(worktree, "-c", "user.name=coding-job", "-c", "user.email=coding-job@localhost", "stash", "push", "-u", "-q",
                 "-m", label, at=at)
        left = "작업 경로 %s 의 커밋 안 된 변경은 그 저장소의 stash 에 남겼다(%s)" % (worktree, label)
    flags = ["--keep-branch"] + (["--untrust"] if untrust and home else [])
    packages.call("gig", "remove", *flags, lead_worktree=repo, worktree=worktree, branch=branch, home=home, at=at)
    return left


def _label(fl, new, why):
    return "coding-job move %s/%s %s: %s → %s" % (fl.lead, fl.name, why, fl.machine or "리드 기기", new.machine or "리드 기기")


def _undo(m, fl, new, plain, running, conf, sid, old_settings):
    """실패한 옮기기를 되돌린다 — 새 기기에 만든 것을 걷고(가지·대화 기록 사본은 남김) 기록을 되돌린 뒤, 떠 있던 긱이면 옛 기기에서
    같은 대화로 다시 띄운다. 옛 기기의 것은 하나도 지우지 않았다."""
    if m.launched:
        try:
            stopped = packages.call("gig", "stop", home=m.launched["home"], worktree=new.worktree, name=fl.work_name,
                                    at=new.at)
            if m.launched.get("handle"):
                work.close_gig_tab(new, m.launched, stopped)
            m.undone.append("새 기기의 긱 내림")
        except Stop as stop:
            m.notes.append("새 기기의 긱을 내리지 못했다 — 사람이 본다: %s" % _one_line(stop))
    if m.worktree:
        try:
            left = _retire_worktree(new.at, new.root, new.worktree, fl.branch, _label(fl, new, "되돌림"),
                                    home=(m.launched or {}).get("home"),
                                    untrust=bool((m.launched or {}).get("trust_added")))
            m.undone.append("새 기기의 작업 경로 치움(%s)" % new.worktree)
            if left:
                m.kept.append(left)
        except Stop as stop:
            m.kept.append("새 기기의 작업 경로 %s 를 치우지 못해 남겼다 — %s" % (new.worktree, _one_line(stop)))
    if m.branch in ("new", "forward"):
        m.kept.append("가지 %s 는 새 기기(%s)의 저장소에 남겼다" % (fl.branch, _where(new)))
    if m.talk:
        m.kept.append("새 기기에 둔 대화 기록 사본(%s)은 남겼다" % m.talk)
    fl.save(plain)
    m.undone.append("긱 기록 되돌림")
    if running and m.stopped:
        try:
            work._relaunch(fl, plain, conf, "work", fl.work_name, sid, old_settings, work.RESUME_LINE, "resumed_at")
            m.undone.append("옛 기기에서 다시 띄움(같은 세션 %s)" % sid)
        except Stop as stop:
            m.notes.append("옛 기기에서 긱을 다시 띄우지 못했다 — `coding-job resume %s`: %s" % (fl.name, _one_line(stop)))


def _retire(m, fl, new, plain):
    """옮긴 뒤 옛 자리 치우기 — 되돌리지 않는다(새 기기가 정본). 못 치운 것은 notices 로."""
    m.step = "retire"
    try:
        left = _retire_worktree(fl.at, fl.root, fl.worktree, fl.branch, _label(fl, new, "옛 자리"), home=plain["home"],
                                untrust=bool(plain.get("trust_added")))
        if left:
            m.kept.append(left)
        detail = "옛 작업 경로 치움(%s)" % fl.worktree
    except Stop as stop:
        detail = "옛 작업 경로를 치우지 못했다 — %s" % _one_line(stop)
        m.notes.append("옛 작업 경로(%s, %s)를 치우지 못했다 — 사람이 본다: %s" % (fl.worktree, _where(fl), _one_line(stop)))
    if fl.machine:
        detail += " · " + work._far_local_cleanup(fl)
    m.kept.append("가지 %s 는 옛 자리(%s)의 저장소에도 남는다 — 옮긴 쪽이 정본" % (fl.branch, _where(fl)))
    m.kept.append("옛 대화 기록은 옛 홈(%s)에 그대로 남는다" % plain["home"])
    m.did("retire", detail)
