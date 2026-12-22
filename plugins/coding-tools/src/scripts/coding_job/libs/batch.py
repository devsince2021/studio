"""묶음 검증(쌓기) — coding-job batch open·check·pass·merge·split·drop·status. 리드가 직접 부른다.

done 뒤 합치기 전(마지막 단계 done·check·pass) 흐름 여럿을 리드 가지 머리 위에 차례로 리베이스해 쌓고(흐름 k 는 흐름 k-1 의
머리 위), 맨 위 트리를 지금 검증 길(verify.run 또는 submit·confirm) 그대로 한 번 검증한 뒤 리드 가지를 묶음 머리로 한 번
fast-forward 한다. 다른 기기 긱의 흐름은 바탕을 그 기기로 보내 그 기기 작업 경로에서 쌓고 쌓은 머리를 리드 저장소로 받아 온다. 위험 흐름(설정 verify.batch.first —
흐름이 바꾼 파일이 걸림, 기본은 verify.reuse_never)은 맨 아래에 두고 그 자리도 검증한다(한 묶음에 하나).
상태는 묶음 가지 batch/<리드>/<묶음> 위의 빈 커밋 제목으로만 남는다(읽기는 공용 libs/batchrec.py). 묶음 기록 커밋은 체크아웃 없이
git commit-tree·update-ref 로 쓴다. 판정은 종료 코드뿐이다 — 로그를 해석하지 않는다.
설정 verify.batch 칸이 없으면 batch 명령은 멈추고 다른 명령은 그대로 돈다.
"""
import time

from coding_job.libs import packages, place, rewrites, work
from libs import batchrec, bundle, codetree, records, reusenever, tuning
from libs.at import LOCAL, Unreached, unreached
from libs.git import git
from libs.errors import Stop

FAILED_HINT = ("로그를 읽고 원인 흐름을 짚을 수 있으면 `coding-job batch drop %s <흐름>` 으로 빼고 남은 쌓기를 `coding-job batch check %s`"
               " 로 다시 검증한다(빼면 새 트리라 다시 검증해야 pass 가 된다). 로그로 못 짚을 때만 `coding-job batch split %s`(앞 절반을"
               " 새 묶음으로 가른다)")


# ── 자리·읽기 ────────────────────────────────────────────────────────

def _lead(lead):
    """(리드 작업 경로, 리드 이름). 리드를 안 주면 이 작업 경로의 흐름 기록에서 — 하나일 때만."""
    r, root, _ = place.lead_context()
    if lead is None:
        leads = sorted(set(one for one, _, _ in records.opened(r, root) if place.LEAD_NAME.match(one)))
        if len(leads) != 1:
            raise Stop("리드를 %s 찾았다 — --lead 를 준다" % ("못" if not leads else "여럿"))
        lead = leads[0]
    work.lead_seen(root, lead)
    return root, lead


def _conf(root, lead):
    conf = place.settings(root, lead)
    if conf.get("_batch") is None:
        raise Stop("묶음 검증 설정이 없다 — 설정 %s 의 verify 에 batch 칸({\"size\": 3})을 적어야 coding-job batch 를 쓴다"
                   % conf["_file"])
    return conf


def _need(root, lead, batch):
    found = batchrec.read(root, lead, batch)
    if found is None:
        raise Stop("묶음 '%s' 이 없다(가지 %s) — coding-job batch status" % (batch, batchrec.branch(lead, batch)))
    return found


def _head(fl):
    return place.ok(fl.worktree, "rev-parse", "HEAD", at=fl.at)


def _lead_head(root, branch):
    return place.ok(root, "rev-parse", "--verify", "refs/heads/" + branch)


READY = ("done", "check", "pass")  # 구성원이 될 수 있는 마지막 단계 — done 뒤 합치기 전 차례 전부(묶음 통과가 그 흐름의 통과)


def _ready(fl, name):
    """구성원이 될 수 있나 — 마지막 단계 done·check·pass, 작업 긱 쉼·리뷰 긱 없음, 리베이스 없음, 작업 경로 깨끗. 아니면 멈춘다."""
    record = fl.need_record()
    t = work.turn(fl)
    work.no_rebase(t, name)
    if t.get("last") not in READY:
        raise Stop("흐름 '%s' 의 마지막 단계가 %s 가 아니다(%s)" % (name, "·".join(READY), t.get("last")))
    if t["work"] not in work.REST or t["review"] != "absent":
        raise Stop("흐름 '%s' 의 긱이 아직 돈다(작업 긱 %s, 리뷰 긱 %s)" % (name, t["work"], t["review"]))
    work.need_clean(fl)
    return record, t


STATUS_LIMIT = "CODING_TOOLS_CODING_JOB_WATCH_VERIFY_STATUS_LIMIT_SECONDS"  # 상태 명령 한 번의 한계 — 지켜보기(watch.py)와 같은 값
REACH_LIMIT = "CODING_TOOLS_CODING_JOB_REACH_SECONDS"  # 다른 기기에 닿는지 볼 때의 한계(work._reaching 과 같은 값)


def _joinable(fl, name, t, conf):
    """새로 들일 때만 더 보는 것 — 들이면 그 흐름 혼자의 차례를 해치는 경우 멈춘다.
    - check: 흐름이 혼자 돌린 검증(verify.run)이 아직 돌면 멈춘다 — 쌓으면 도는 검증 밑의 파일이 바뀌어 그 코드 트리의 기록이
      다른 파일로 통과할 수 있다(묶음의 _busy 와 같은 선). 밖에 맡긴 길(submit·confirm)은 상태 명령(verify.status)이 끝났다고
      (통과·실패·죽음) 답할 때만 들인다 — 도는 중이거나, 상태 명령이 없거나 못 돌아 알 수 없으면 멈춘다(밖 검증이 긱 작업 경로를
      읽는 동안 쌓으면 섞인 파일로 그 트리의 통과가 남고, 빠진 뒤 혼자 pass 가 그 통과를 받을 수 있다).
    - pass: 통과가 유효하고 리드 가지가 제 req 의 부모 그대로면 멈춘다 — 혼자 merge 가 리베이스 없이 그 통과로 합친다. 리드 가지가
      움직였으면 혼자 merge 도 리베이스 뒤 다시 검증해야 하니 구성원이 된다."""
    last = t.get("last")
    if last == "check":
        checked = [s for s in t["steps"] if s["step"] == "check"][-1]
        tree = place.body_tree(fl.worktree, checked["sha"], fl.at)
        if tree and work.verify_state(fl, tree)["state"] == "running":
            raise Stop("흐름 '%s' 이 혼자 돌린 검증이 아직 도는 중이다 — 쌓으면 도는 검증 밑의 파일이 바뀐다. 끝난 뒤 넣거나 "
                       "통과했으면 혼자 `coding-job pass %s`" % (name, name))
        if place.verify_way(conf) == "outside":
            _outside_done(fl, name, checked["sha"], conf)
    elif last == "pass":
        valid, _ = work.pass_valid(fl, t)
        record = fl.record()
        if valid and _lead_head(fl.lead_worktree, record["lead_branch"]) == work._req_parent(fl):
            raise Stop("흐름 '%s' 은 pass 가 유효하고 리드 가지가 그 바탕 그대로다 — 묶음 없이 혼자 `coding-job merge %s`"
                       % (name, name))


def _outside_done(fl, name, sha, conf):
    """밖에 맡긴 혼자 검증이 끝났나 — 상태 명령(verify.status)이 끝(통과·실패·죽음)이라 답해야 지나간다."""
    if not conf["verify"].get("status"):
        raise Stop("흐름 '%s' 이 밖에 맡긴 혼자 검증이 도는지 알 수 없다(상태 명령 verify.status 가 없다) — 쌓으면 도는 검증 밑의 "
                   "파일이 바뀔 수 있어 넣지 않는다. 통과했으면 혼자 `coding-job pass %s`, 실패면 고친 뒤 다시 check. 묶음에 넣으려면 "
                   "설정에 verify.status 를 둔다" % (name, name))
    tree, commit = work.check_body(fl, sha)
    got = work.outside_status(fl, conf, tree, commit, timeout=tuning.seconds(STATUS_LIMIT))
    if got["state"] == "running":
        raise Stop("흐름 '%s' 이 밖에 맡긴 혼자 검증이 아직 도는 중이다(verify.status) — 쌓으면 도는 검증 밑의 파일이 바뀐다. "
                   "끝난 뒤 넣거나 통과했으면 혼자 `coding-job pass %s`" % (name, name))
    if got["state"] == "unrun":
        raise Stop("흐름 '%s' 이 밖에 맡긴 혼자 검증이 도는지 알 수 없다(상태 명령을 돌리지 못함: %s) — 넣지 않는다"
                   % (name, got["why"]))


def _member(lead, batch, m):
    """구성원 하나 (구성원, Flow, 기록) — 머리가 적힌 것과 같고 쉬고 깨끗해야 한다. 아니면 빼는 길을 붙여 멈춘다."""
    try:
        fl = work._lead_flow(m["flow"], lead)
        record, _ = _ready(fl, m["flow"])
    except Stop as error:
        raise Stop("%s\n흐름 '%s' 은 묶음 '%s' 의 구성원이다 — 버렸거나 더 묶음에 둘 수 없으면 `coding-job batch drop %s %s`"
                   % (error, m["flow"], batch, batch, m["flow"]))
    if _head(fl) != m["head"]:
        raise Stop("구성원 '%s' 의 긱 머리(%s)가 묶음에 적힌 머리(%s)가 아니다 — `coding-job batch drop %s %s` 로 빼고 다시 넣는다"
                   % (m["flow"], _head(fl)[:12], m["head"][:12], batch, m["flow"]))
    return m, fl, record


def _members(root, lead, found):
    """구성원 흐름들 [(구성원, Flow, 기록)] — 머리가 적힌 것과 같고 쉬고 깨끗해야 한다."""
    return [_member(lead, found["batch"], m) for m in found["members"]]


def _busy(lead, found):
    """묶음의 마지막 단계가 check 이고 흐름이 직접 돌린 검증이 아직 돌면 멈춘다 — 그 작업 경로를 다시 쌓으면 도는 검증 밑의
    파일이 바뀐다(밖에 맡긴 길은 알 수 없어 보지 않는다)."""
    last = batchrec.latest(found, "check")
    if last is None or found["last"] != "check":
        return
    for slot in batchrec.slots(last):
        try:
            seen = work.verify_state(work._lead_flow(slot["flow"], lead), slot["tree"])["state"]
        except Stop:
            continue
        if seen == "running":
            raise Stop("묶음 '%s' 의 검증이 자리 %s 의 작업 경로에서 도는 중이다 — 다시 쌓지 않는다. 끝난 뒤 다시 부른다"
                       "(coding-job batch status %s)" % (found["batch"], slot["flow"], found["batch"]))


def changed(fl):
    """흐름이 바꾼 파일(제 req 의 부모부터 머리까지, 기록 뿌리 밖)."""
    cut = codetree.records(fl.rules) + "/"
    text = place.ok(fl.worktree, "diff", "--name-only", work._req_parent(fl), "HEAD", at=fl.at)
    return [p for p in text.splitlines() if p.strip() and not p.startswith(cut)]


def risky(fl, globs):
    """흐름이 바꾼 파일 가운데 위험 글롭(verify.batch.first)에 걸린 첫 것과 그 글롭, 없으면 None."""
    for path in changed(fl):
        hit = reusenever.matches(path, globs)
        if hit:
            return "%s(%s)" % (path, hit)
    return None


# ── 묶음 가지 쓰기 ───────────────────────────────────────────────────

def _put(root, ref, parent, records, old):
    """parent 위에 빈 기록 커밋들 [(제목, 본문)] 을 차례로 지어 묶음 가지를 한 번에 옮긴다(old: 지금 가지 끝, 없으면 None — 새로).
    돌려주는 것: 새 끝."""
    tip = parent
    for title, body in records:
        tree = place.ok(root, "rev-parse", tip + "^{tree}")
        args = ["commit-tree", tree, "-p", tip, "-m", title]
        if body:
            args += ["-m", body]
        tip = place.ok(root, *args)
    place.ok(root, "update-ref", "refs/heads/" + ref, tip, old or "0" * 40)
    return tip


def shape_body(base, members, first, note=None):
    lines = ([note] if note else []) + ["바탕: %s" % base]
    lines += ["구성원: %s %s %s%s" % (m["flow"], m["head"], m["tree"], " 본래 %s" % m["orig"] if m.get("orig") else "")
              for m in members]
    if first:
        lines.append("위험 자리: %s" % first)
    return "\n".join(lines)


def _drop_ref(root, ref, old):
    place.ok(root, "update-ref", "-d", "refs/heads/" + ref, old)


# ── 쌓기 ─────────────────────────────────────────────────────────────

def _back(fl, orig):
    """긱 가지를 묶음에 들기 전 머리(orig)로 되돌린다 — 다른 구성원 커밋이 섞이지 않은 자리. 쌓을 때 얹은 rebase 기록도 함께
    빠지고 리드 쪽 긱 기록의 해시 칸은 짝 표로 되옮긴다. 이미 그 머리면 아무것도 안 한다. 돌려주는 것: 옮겼나."""
    now = _head(fl)
    if not orig or now == orig:
        return False
    cut = work._req_parent(fl)
    place.ok(fl.worktree, "reset", "-q", "--keep", orig, at=fl.at)
    found = rewrites.pairs(fl.at, fl.worktree, "%s..%s" % (cut, now), "%s..%s" % (work._req_parent(fl), orig))
    work._remap_record(fl, fl.record(), found)
    return True


NOT_BACK = " — 묶음에 들기 전 머리로 되돌리지 못해 다른 구성원 커밋 위에 남음"


def _leave(fl, orig, why):
    """묶음에서 빠지는 흐름을 본래 머리로 되돌리고 빠진 까닭 한 줄을 돌려준다. 되돌리지 못하면 알리고 까닭에 그 사실(NOT_BACK)을
    덧붙인다 — 되돌렸다고 말하지 않게."""
    try:
        _back(fl, orig)
    except Stop as error:
        work.notice("흐름 '%s' 을 묶음에 들기 전 머리(%s)로 되돌리지 못했다 — 다른 구성원 커밋 위에 남았다(혼자 merge·rebase 는 제 "
                    "커밋만 리드 가지 위로 옮긴다): %s" % (fl.name, (orig or "")[:12], str(error).splitlines()[0]))
        return why + NOT_BACK
    return why


def _onto_ref(fl, batch):
    """다른 기기 흐름을 쌓을 바탕을 그 기기 저장소에 잠시 두는 이름 — 리베이스 동안만."""
    return "refs/coding-job/%s/onto" % batchrec.branch(fl.lead, batch)


def _send_onto(fl, batch, onto):
    """다른 기기 흐름이면 쌓을 바탕(리드 저장소에 있는 커밋)을 그 기기 저장소로 옮긴다 — 혼자 rebase·move 가 쓰는 묶음 길
    (libs/bundle.py carry: 받는 쪽이 이미 가진 커밋은 뺀다). 리드 저장소 쪽 임시 이름은 옮기자마자, 그 기기 쪽은 리베이스 뒤
    (_drop_onto) 지운다. 같은 기기면 아무것도 안 한다."""
    if fl.at.local:
        return
    ref = _onto_ref(fl, batch)
    place.ok(fl.lead_worktree, "update-ref", ref, onto)
    try:
        bundle.carry(LOCAL, fl.lead_worktree, fl.at, fl.root, [(ref, ref)],
                     have=("HEAD", "refs/heads/" + fl.need_record()["lead_branch"]))
    finally:
        place.ok(fl.lead_worktree, "update-ref", "-d", ref)


def _drop_onto(fl, batch):
    if not fl.at.local:
        git(fl.root, "update-ref", "-d", _onto_ref(fl, batch), at=fl.at)


def _bring(fl, head):
    """다른 기기 흐름의 쌓은 머리를 리드 저장소로 받아 온다(묶음 가지·fast-forward 는 리드 저장소에서) — 혼자 검증을 리드 쪽에서
    맡길 때와 같은 길(work.bring_gig_commit — 고정 이름 refs/coding-job/gig/<리드>/<흐름>, 긱 치울 때 지운다). 같은 기기면 할 것 없음."""
    if not fl.at.local:
        work.bring_gig_commit(fl, head)


def stack(batch, fls, onto, origs=None, addable=False, hand=None):
    """흐름들을 onto 위에 차례로 쌓는다 — 흐름마다 제 req 의 부모 뒤 커밋만 앞 머리 위로(merge rebase). 부딪히거나 쌓다 멈추면 그
    흐름은 묶음에 들기 전 머리(origs[흐름], 없으면 쌓기 전 머리)로 되돌리고 빠진다 — 리드 쪽 긱 기록에 빠짐 표시(batch_left)를
    남기고(guard 가 리드 차례 글을 고른다), 알림에 다음 길(left_next — addable: 쌓은 뒤 이 묶음이 아직 더함을 받나)을 싣는다.
    hand(dict)를 주면 부딪힌 리베이스를 되돌리지 않고 긱에게 넘긴다(혼자 rebase 의 넘기기 — work._handoff, 묶음 머리 위로 푸는
    글) — hand[흐름] 에 넘긴 결과, 빠짐 표시는 handed. 다른 기기 흐름은 바탕을 그 기기로 보내 그 기기
    작업 경로에서 쌓고, 쌓은 머리를 리드 저장소로 받아 온다(_send_onto·_bring) — 다음 흐름의 바탕과 묶음 가지가 리드 저장소에 있다.
    쌓다 어느 흐름의 기기에 닿지 못하면(Unreached) 이 부름에서 이미 옮긴 흐름들을 부름 전 머리로 되돌리고 멈춘다 — 묶음 기록을
    쓰지 않으니 기록과 작업 경로가 어긋나지 않게(그 기기 흐름은 닿지 못해 손대지 못했을 수 있다 — 알림에 싣는다).
    돌려주는 것: (구성원 [{flow, head, tree, orig}], 빠진 것 [(흐름, 까닭)])."""
    members, left, moved = [], [], []  # moved: 이 부름에서 머리를 옮겼을 수 있는 흐름 [(Flow, 부름 전 머리)]
    try:
        for fl in fls:
            fl.at.need_reach(tuning.seconds(REACH_LIMIT))  # 다른 기기면 먼저 닿는지 — 닿지 못한 것을 부딪힘으로 읽지 않게
            before = _head(fl)
            orig = (origs or {}).get(fl.name) or before
            moved.append((fl, before))
            try:
                _send_onto(fl, batch, onto)
                flags = ("--keep-conflict", "--exact") if hand is not None else ("--exact",)
                got = packages.call("merge", "rebase", *flags, worktree=fl.worktree, onto=onto,
                                    upstream=work._req_parent(fl), at=fl.at)
            except Stop as error:
                _lost(fl, error)
                left.append((fl.name, _leave(fl, orig, str(error).splitlines()[0])))
                continue
            finally:
                _drop_onto(fl, batch)
            if got.get("conflict"):
                hand[fl.name] = _hand(fl, batch, got, orig)
                continue
            try:
                if got["rebased"]:
                    found = rewrites.pairs(fl.at, fl.worktree, "%s..%s" % (got["base"], got["before"]),
                                           "%s..%s" % (got["onto"], got["after"]))
                    packages.call("merge", "record", worktree=fl.worktree,
                                  title=work.rebase_title(fl, got["base"], got["onto"], " (묶음 %s)" % batch),
                                  body=rewrites.body(found), at=fl.at)
                    work._remap_record(fl, fl.record(), found)
                    work.leftovers_notice(fl, got)
                head = _head(fl)
                tree = place.code_tree(fl.worktree, head, fl.rules, fl.at)
                _bring(fl, head)
            except Stop as error:
                _lost(fl, error)
                left.append((fl.name, _leave(fl, orig, "쌓은 뒤 멈춤: %s" % str(error).splitlines()[0])))
                continue
            members.append({"flow": fl.name, "head": head, "tree": tree, "orig": orig})
            onto = head
    except Unreached as error:
        raise Unreached(_unwind(moved, error))
    by = dict((fl.name, fl) for fl in fls)
    for name, why in left:
        said = ("빼긴 했으나 묶음에 들기 전 머리로 되돌리지 못했다" if why.endswith(NOT_BACK) else
                "묶음에 들기 전 머리로 되돌리고 묶음에서 뺐다")
        _mark_left(by[name], batch, why)
        work.notice("흐름 '%s' 은 쌓다 부딪혀(또는 멈춰) %s: %s — %s" % (name, said, why, left_next(batch, name, addable)))
    for m in members:
        _mark_left(by[m["flow"]], None, None)
    return members, left


def left_next(batch, flow, addable):
    """쌓다 빠진 흐름의 다음 길 한 줄 — 긱에게 넘기기 / 혼자 합치기. addable: 그 묶음이 아직 검증을 띄우기 전(구성 단계)이라 batch add
    를 받나. guard 의 lead_actions batch-left 와 같은 뜻."""
    alone = "혼자 합치려면 `coding-job merge %s`(pass 가 없거나 무효면 `coding-job check %s` 부터)" % (flow, flow)
    if addable:
        return ("긱에게 넘기려면 `coding-job batch add %s %s`(묶음 머리 위로 다시 쌓고, 부딪히면 긱이 푼다) / %s"
                % (batch, flow, alone))
    return ("긱에게 넘기려면 `coding-job rebase %s`(리드 브랜치 위로, 부딪히면 긱이 푼다) 뒤 다음 묶음 `coding-job batch open "
            "<새 묶음> %s` / %s" % (flow, flow, alone))


def _mark_left(fl, batch, why, handed=False, head=None):
    """리드 쪽 긱 기록의 빠짐 표시(batch_left — {batch, head, why, time, handed}). batch 가 None 이면 걷는다(구성원이 됨).
    head: 표시할 때의 긱 머리(넘겼으면 넘기기 전 머리) — guard 는 긱 머리가 그대로면 '빠진 채', 넘긴 뒤 달라졌으면 '긱이 풂'으로
    읽는다. 기록을 못 읽거나 머리를 못 읽으면(닿지 못함) 건너뛴다 — 표시는 리드 차례 글을 고르는 데만 쓴다."""
    try:
        record = fl.record()
        if record is None:
            return
        if batch is None:
            if record.pop("batch_left", None) is not None:
                fl.save(record)
            return
        record["batch_left"] = {"batch": batch, "head": head or _head(fl), "why": why, "time": int(time.time()),
                                "handed": handed}
        fl.save(record)
    except Stop:
        return


def _hand(fl, batch, got, orig):
    """batch add 로 쌓다 부딪힌 리베이스를 긱에게 넘긴다 — 혼자 rebase 의 넘기기 그대로(표지·글·지켜보기), 글의 자리는 묶음 머리."""
    record = fl.need_record()
    out = work._handoff(fl, record, got, where="묶음 %s 머리(%s)" % (batch, work._short(got["onto"])))
    work.keep_watch(fl)
    _mark_left(fl, batch, "쌓다 부딪혀 긱에게 넘김: %s" % ", ".join(got["files"]), handed=True, head=orig)
    return out


def _lost(fl, error):
    """쌓다 멈춘 까닭이 그 기기에 닿지 못함이면(Unreached, 또는 다른 기기 git 의 도달 실패 글) Unreached 로 올린다 — 부딪힘처럼
    그 흐름만 빼지 않고 쌓기 전체를 되돌린다."""
    if isinstance(error, Unreached):
        raise error
    if not fl.at.local and unreached(str(error)):
        raise Unreached(str(error))


def _unwind(moved, error):
    """쌓다 기기에 닿지 못했을 때 — 이 부름에서 옮긴 흐름들을 부름 전 머리로 되돌리고 멈출 글을 만든다."""
    back, stuck = [], []
    for fl, before in moved:
        try:
            if _back(fl, before):
                back.append(fl.name)
        except Stop as failed:  # Unreached 도 — 닿지 못한 그 기기 흐름은 손대지 못했을 수 있다
            stuck.append("%s(%s)" % (fl.name, str(failed).splitlines()[0]))
    text = "쌓다 기기에 닿지 못했다 — 묶음을 바꾸지 않고 멈춘다: %s" % str(error).splitlines()[0]
    if back:
        text += ". 이 부름에서 옮긴 흐름은 부름 전 머리로 되돌림: %s" % ", ".join(back)
    if stuck:
        text += ". 되돌리지 못함(기기가 돌아오면 그 흐름 작업 경로를 본다): %s" % ", ".join(stuck)
    return text + ". 기기가 돌아오면 다시 부른다"


def _origs(found):
    return dict((m["flow"], m.get("orig")) for m in found["members"])


def _restack(root, lead, found, fls, why):
    """리드 가지 머리 위로 다시 쌓고 restack 구성 커밋(흐름이 돌린 검증이 도는 중이면 멈춤). 돌려주는 것: 새로 읽은 묶음."""
    _busy(lead, found)
    branch = fls[0][2]["lead_branch"]
    onto = _lead_head(root, branch)
    members, left = stack(found["batch"], [fl for _, fl, _ in fls], onto, _origs(found))  # 뒤에 check·pass 가 온다 — 더함 없음
    gone = set(n for n, _ in left)
    first = found["first"] if found["first"] not in gone else None
    if not members:
        _drop_ref(root, found["branch"], found["tip"])
        raise Stop("다시 쌓을 구성원이 남지 않아 묶음 '%s' 을 지웠다" % found["batch"])
    _put(root, found["branch"], members[-1]["head"],
         [("%s restack: %s" % (found["batch"], why), shape_body(onto, members, first))], found["tip"])
    return batchrec.read(root, lead, found["batch"])


def open_(batch, flows, lead):
    root, lead = _lead(lead)
    conf = _conf(root, lead)
    size, globs = conf["_batch"]["size"], conf["_batch"]["first"]
    if not batchrec.NAME.match(batch):
        raise Stop("묶음 이름은 영문·숫자·'-' 다(첫 글자는 영문·숫자): %r" % batch)
    if batch in batchrec.names(root, lead):
        raise Stop("묶음 '%s' 이 이미 있다 — coding-job batch status %s" % (batch, batch))
    opened = sorted(work._lead_flows(root))
    if batch in opened:
        raise Stop("묶음 이름 '%s' 이 흐름 이름과 같다 — 다른 이름을 준다" % batch)
    taken = batchrec.members(root, lead)
    picked = []  # [(Flow, 기록, done 시각, 위험 까닭)]
    for name in flows or opened:
        try:
            if name in taken:
                raise Stop("흐름 '%s' 은 이미 묶음 '%s' 에 들었다" % (name, taken[name]))
            fl = work._lead_flow(name, lead)
            record, t = _ready(fl, name)
            _joinable(fl, name, t, conf)
            seen = work.inspect(name, lead)
            if not seen["ok"]:
                raise Stop("흐름 '%s' 의 끝 확인이 통과하지 않았다(coding-job inspect %s):\n%s" % (name, name, "\n".join(
                    "- %s %s: %s" % (c["n"], c["name"], "; ".join(c["problems"])) for c in seen["checks"] if not c["ok"])))
        except Stop:
            if flows:
                raise
            continue  # 고르지 않고 모았으면 넣을 수 없는 흐름은 건너뛴다
        done_at = [s["time"] for s in t["steps"] if s["step"] == "done"][-1]
        picked.append((fl, record, done_at, risky(fl, globs)))
    if not picked:
        raise Stop("묶음에 넣을 흐름이 없다(마지막 단계 done·check·pass, 긱 쉼·작업 경로 깨끗·다른 묶음에 없음)")
    if len(set(p[1]["lead_branch"] for p in picked)) != 1:
        raise Stop("흐름들의 리드 브랜치가 다르다 — 한 묶음에는 같은 리드 브랜치의 흐름만")
    picked.sort(key=lambda p: p[2])
    first = [p for p in picked if p[3]]
    if len(first) > 1:
        if flows:
            raise Stop("위험 흐름(verify.batch.first)이 둘 이상이다(%s) — 한 묶음에 하나만"
                       % ", ".join("%s: %s" % (p[0].name, p[3]) for p in first))
        for p in first[1:]:
            work.notice("위험 흐름 '%s'(%s)은 이 묶음에 넣지 않았다 — 한 묶음에 위험 흐름은 하나" % (p[0].name, p[3]))
        picked = [p for p in picked if p not in first[1:]]
    picked = first[:1] + [p for p in picked if p not in first[:1]]
    if len(picked) > size:
        if flows:
            raise Stop("흐름이 %d개다 — 한 묶음은 %d개까지(verify.batch.size)" % (len(picked), size))
        picked = picked[:size]
    branch = picked[0][1]["lead_branch"]
    base = _lead_head(root, branch)
    overlap = overlaps([p[0] for p in picked])
    members, left = stack(batch, [p[0] for p in picked], base, addable=True)
    if not members:
        raise Stop("쌓은 흐름이 없다 — 모두 부딪혀 뺐다")
    lead_first = first[0][0].name if first and members[0]["flow"] == first[0][0].name else None
    tip = _put(root, batchrec.branch(lead, batch), members[-1]["head"],
               [("%s open: 흐름 %d개 쌓음" % (batch, len(members)), shape_body(base, members, lead_first))], None)
    return {"batch": batch, "branch": batchrec.branch(lead, batch), "tip": tip, "base": base, "members": members,
            "first": lead_first, "overlap": overlap, "left": _left_rows(batch, left, True),
            "next": "coding-job batch check %s" % batch}


def add(batch, flow, lead):
    """검증을 띄우기 전(마지막 단계가 구성 — open·add·split·drop·restack) 묶음의 맨 위 구성원 머리 위에 흐름 하나를 더 쌓는다 —
    open 과 같은 자격(다른 묶음에 없음·마지막 단계 done·check·pass·긱 쉼·깨끗·끝 확인·같은 리드 브랜치·크기 상한·위험 흐름 아님)을
    보고, stack 을 한 흐름으로 부른다. 부딪히면 되돌리지 않고 긱에게 넘긴다(혼자 rebase 의 넘기기 — 글은 '묶음 <묶음> 머리 위로') —
    긱이 풀면 같은 batch add 를 다시 부른다(이미 묶음 머리 위라 리베이스 없이 구성원이 된다). 검증을 띄운 뒤(check·pass·merge)면
    더하면 띄운 검증이 헛것이 되니 멈추고 다음 묶음 길을 말한다. 구성원의 본래 머리는 쌓다 빠질 때 남긴 깨끗한 머리(batch_left)."""
    root, lead = _lead(lead)
    conf = _conf(root, lead)
    size, globs = conf["_batch"]["size"], conf["_batch"]["first"]
    found = _need(root, lead, batch)
    if found["last"] not in batchrec.SHAPE:
        raise Stop("묶음 '%s' 은 검증을 띄운 뒤다(마지막 단계 %s) — 더하면 띄운 검증이 헛것이 된다. 이 묶음을 합친 뒤 다음 묶음 "
                   "`coding-job batch open <새 묶음> %s`, 또는 혼자 `coding-job check %s`" % (batch, found["last"], flow, flow))
    taken = batchrec.members(root, lead)
    if flow in taken:
        raise Stop("흐름 '%s' 은 이미 묶음 '%s' 에 들었다" % (flow, taken[flow]))
    if len(found["members"]) + 1 > size:
        raise Stop("묶음 '%s' 은 이미 %d개다 — 한 묶음은 %d개까지(verify.batch.size). 다음 묶음 `coding-job batch open <새 묶음> %s`"
                   % (batch, len(found["members"]), size, flow))
    fl = work._lead_flow(flow, lead)
    record, t = _ready(fl, flow)
    _joinable(fl, flow, t, conf)
    top = found["members"][-1]
    branch = work._lead_flow(top["flow"], lead).need_record()["lead_branch"]
    if record["lead_branch"] != branch:
        raise Stop("흐름 '%s' 의 리드 브랜치(%s)가 묶음 '%s' 의 것(%s)이 아니다" % (flow, record["lead_branch"], batch, branch))
    hit = risky(fl, globs)
    if hit:
        raise Stop("흐름 '%s' 은 위험 흐름(verify.batch.first: %s)이다 — 위험 흐름은 맨 아래에만 둔다. 새 묶음 "
                   "`coding-job batch open <새 묶음> %s`" % (flow, hit, flow))
    steps = work.settle_marker(fl, record)  # 긱이 푼 넘기기(표지)를 치우고 짝 표를 남긴다 — 리베이스가 끝났을 때만(_ready 가 봄)
    seen = work.inspect(flow, lead)
    if not seen["ok"]:
        raise Stop("흐름 '%s' 의 끝 확인이 통과하지 않았다(coding-job inspect %s):\n%s" % (flow, flow, "\n".join(
            "- %s %s: %s" % (c["n"], c["name"], "; ".join(c["problems"])) for c in seen["checks"] if not c["ok"])))
    # 긱에게 넘겨 푼 흐름의 본래 머리는 넘기기 전 깨끗한 머리 — 지금 머리는 다른 구성원 커밋 위다(빠질 때 그리로 되돌린다)
    mark = (fl.record() or {}).get("batch_left") or {}
    orig = mark.get("head") if mark.get("handed") else None
    hand = {}
    members, left = stack(batch, [fl], top["head"], {flow: orig} if orig else None, addable=True, hand=hand)
    if flow in hand:
        out = hand[flow]
        out.update({"batch": batch, "steps": steps + ["묶음 %s 머리 위로 쌓다 부딪힘 — 긱에게 넘김" % batch],
                    "members": [m["flow"] for m in found["members"]],
                    "next": "긱이 풀고 알리면 `coding-job batch add %s %s` 를 다시 부른다(묶음 머리 위라 리베이스 없이 든다). "
                            "긱이 못 풀면(--abort) 혼자 `coding-job merge %s`(pass 가 없거나 무효면 check 부터)"
                            % (batch, flow, flow)})
        return out
    if not members:
        raise Stop("흐름 '%s' 을 묶음 '%s' 머리 위로 쌓지 못해 뺐다: %s" % (flow, batch, left[0][1] if left else "까닭 모름"))
    now = found["members"] + members
    tip = _put(root, found["branch"], members[-1]["head"],
               [("%s add: %s 더함" % (batch, flow), shape_body(found["base"], now, found["first"]))], found["tip"])
    return {"batch": batch, "branch": found["branch"], "tip": tip, "base": found["base"], "members": now,
            "steps": steps, "next": "coding-job batch check %s" % batch}


def _left_rows(batch, left, addable):
    return [{"flow": n, "why": w, "next": left_next(batch, n, addable)} for n, w in left]


def overlaps(fls):
    """쌓기 전에 본 구성원끼리 바뀐 파일(changed — 제 req 의 부모..머리)의 겹침 [{flows: [앞, 뒤], files}] — 쌓는 차례의 짝마다.
    겹치면 쌓다 부딪힐 수 있다는 알림 한 줄(쌓기는 그대로 시도한다 — 겹쳐도 git 이 풀 수 있다)."""
    seen = [(fl.name, set(changed(fl))) for fl in fls]
    out = []
    for i, (a, mine) in enumerate(seen):
        for b, theirs in seen[i + 1:]:
            both = sorted(mine & theirs)
            if both:
                out.append({"flows": [a, b], "files": both})
    if out:
        work.notice("구성원끼리 바뀐 파일이 겹친다 — 쌓다 부딪힐 수 있다(쌓기는 그대로 시도한다): %s"
                    % "; ".join("%s·%s: %s" % (o["flows"][0], o["flows"][1], ", ".join(o["files"])) for o in out))
    return out


# ── 검증 ─────────────────────────────────────────────────────────────

def _slots(found, fls):
    """검증 자리 [(구성원, Flow)] — 맨 위, 그리고 위험 자리가 맨 위가 아니면 그 자리."""
    out = [fls[-1][:2]]
    if found["first"] and fls[0][0]["flow"] == found["first"] and len(fls) > 1:
        out.append(fls[0][:2])
    return out


def _fresh(root, lead, found, fls):
    """리드 가지가 바탕에서 움직였으면 다시 쌓는다. 돌려주는 것: (묶음, 구성원들)."""
    if _lead_head(root, fls[0][2]["lead_branch"]) == found["base"]:
        return found, fls
    found = _restack(root, lead, found, fls, "리드 가지가 움직여 다시 쌓음")
    return found, _members(root, lead, found)


def check(batch, lead, again=False):
    root, lead = _lead(lead)
    conf = _conf(root, lead)
    found = _need(root, lead, batch)
    found, fls = _fresh(root, lead, found, _members(root, lead, found))
    slots = _slots(found, fls)
    way = place.verify_way(conf)
    lines = ["코드 트리: %s" % slots[0][0]["tree"], "커밋: %s" % slots[0][0]["head"]]
    lines += ["자리: %s %s %s" % (m["flow"], m["head"], m["tree"]) for m, _ in slots]
    out = {"batch": batch, "slots": [], "way": way}
    for m, fl in slots:
        one = {"flow": m["flow"], "tree": m["tree"], "commit": m["head"], "launched": False}
        if way == "run":
            seen = work.verify_state(fl, m["tree"])
            if seen["state"] == "none" or (again and seen["state"] in ("failed", "dead")):
                one["runner"] = work._launch(fl, conf, m["tree"], m["head"])
                one["launched"] = True
                seen = work.verify_state(fl, m["tree"])
            one["verify"] = seen
        else:
            submit = conf["verify"]["submit"]
            if submit:
                code, text = work._verify(submit, fl, m["tree"], m["head"], conf["verify"]["at"], "submit")
                if code != 0:
                    raise Stop("맡기는 명령이 실패했다(종료 코드 %d, 자리 %s) — batch check 를 남기지 않는다:\n%s"
                               % (code, m["flow"], text))
                one["launched"] = True
        out["slots"].append(one)
    how = ("돌림: %s" % " ".join(conf["verify"]["run"])) if way == "run" else (
        "맡김: %s" % " ".join(conf["verify"]["submit"]) if conf["verify"]["submit"] else "맡기는 명령 없음(건너뜀)")
    last = batchrec.latest(found, "check")
    if last is not None and batchrec.slots(last) == [{"flow": m["flow"], "commit": m["head"], "tree": m["tree"]}
                                                     for m, _ in slots]:
        out["commit"] = last["sha"]  # 같은 자리를 이미 맡겼다 — 기록을 겹치지 않는다
    else:
        out["commit"] = _put(root, found["branch"], found["tip"],
                             [("%s check: 검증을 %s" % (batch, "띄움" if way == "run" else "맡김"),
                               "\n".join(lines + [how]))], found["tip"])
    out["next"] = "coding-job batch pass %s" % batch
    return out


def _pass_slot(fl, conf, m, note, wait, batch):
    """자리 하나의 통과 근거 한 줄 — run 은 검증 기록이 통과(종료 0), 밖 길은 확인 명령이 종료 0. 아니면 멈춘다."""
    if place.verify_way(conf) == "run":
        try:
            why, _ = work._pass_run(fl, m["tree"], note, wait)
        except Stop as error:
            raise Stop("묶음 '%s' 의 자리 %s: %s\n%s" % (batch, m["flow"], error, FAILED_HINT % (batch, batch, batch)))
        return why
    confirm = conf["verify"]["confirm"]
    if not confirm:
        raise Stop("확인 명령(verify.confirm)이 설정에 없다(%s) — 묶음은 검증 없이 넘기지 않는다" % conf["_file"])
    code, text = work._verify(confirm, fl, m["tree"], m["head"], conf["verify"]["at"], "confirm")
    if code != 0:
        raise Stop("묶음 '%s' 의 자리 %s 에 통과 기록이 아직 없다(확인 명령 종료 코드 %d):\n%s\n실패로 끝났으면 %s"
                   % (batch, m["flow"], code, text, FAILED_HINT % (batch, batch, batch)))
    return (note or "").strip() or "확인 명령 통과: %s" % " ".join(confirm)


def pass_(batch, lead, note=None, wait=None):
    root, lead = _lead(lead)
    conf = _conf(root, lead)
    if note and "\n" in note:
        raise Stop("--note 는 한 줄이다")
    found = _need(root, lead, batch)
    last = batchrec.latest(found, "check")
    if last is None:
        raise Stop("묶음 '%s' 에 지금 구성의 check 가 없다 — coding-job batch check %s 부터" % (batch, batch))
    fls = _members(root, lead, found)
    by = dict((m["flow"], fl) for m, fl, _ in fls)
    reasons = []
    for slot in batchrec.slots(last):
        reasons.append("%s %s" % (slot["flow"], _pass_slot(by[slot["flow"]], conf, {"flow": slot["flow"],
                                                                                   "tree": slot["tree"],
                                                                                   "head": slot["commit"]},
                                                         note, wait, batch)))
    body = "\n".join(["자리: %s %s %s" % (s["flow"], s["commit"], s["tree"]) for s in batchrec.slots(last)]
                     + ["근거: %s" % r for r in reasons])
    tip = _put(root, found["branch"], found["tip"], [("%s pass: 검증 통과" % batch, body)], found["tip"])
    return {"batch": batch, "commit": tip, "why": reasons, "next": "coding-job batch merge %s" % batch}


# ── 합치기 ───────────────────────────────────────────────────────────

def _carry_pass(root, lead, found, old_check, old_pass):
    """다시 쌓은 뒤 검증 자리의 코드 트리가 앞 통과와 같으면 check·pass 를 새 머리 위에 다시 남긴다. 다르면 멈춘다."""
    fls = _members(root, lead, found)
    slots = _slots(found, fls)
    before = [(s["flow"], s["tree"]) for s in batchrec.slots(old_check)]
    now = [(m["flow"], m["tree"]) for m, _ in slots]
    if before != now:
        raise Stop("리드 가지가 움직여 다시 쌓았더니 검증 자리의 코드 트리가 바뀌었다 — coding-job batch check %s 부터"
                   % found["batch"])
    lines = ["자리: %s %s %s" % (m["flow"], m["head"], m["tree"]) for m, _ in slots]
    head = ["코드 트리: %s" % slots[0][0]["tree"], "커밋: %s" % slots[0][0]["head"]]
    why = "다시 쌓음 — 검증 자리의 코드 트리가 앞 통과(%s)와 같음" % old_pass["sha"][:12]
    old_reasons = [l for l in old_pass["body"].splitlines() if l.startswith("근거: ")]
    _put(root, found["branch"], found["tip"],
         [("%s check: %s" % (found["batch"], why), "\n".join(head + lines)),
          ("%s pass: %s" % (found["batch"], why), "\n".join(lines + old_reasons))], found["tip"])
    return batchrec.read(root, lead, found["batch"])


def merge(batch, lead):
    root, lead = _lead(lead)
    _conf(root, lead)
    found = _need(root, lead, batch)
    out = {"batch": batch, "steps": []}
    if found["last"] != "merge":
        passed, checked = batchrec.latest(found, "pass"), batchrec.latest(found, "check")
        if found["last"] != "pass":
            raise Stop("묶음 '%s' 의 마지막 단계가 pass 가 아니다(%s) — coding-job batch %s %s 부터"
                       % (batch, found["last"], "pass" if found["last"] == "check" else "check", batch))
        fls = _members(root, lead, found)
        moved = _lead_head(root, fls[0][2]["lead_branch"]) != found["base"]
        if moved:
            found = _restack(root, lead, found, fls, "리드 가지가 움직여 다시 쌓음")
            found = _carry_pass(root, lead, found, checked, passed)
            passed = batchrec.latest(found, "pass")
            out["steps"].append("리드 가지 위로 다시 쌓음(코드 트리 같음 — 앞 통과 그대로)")
        fls = _members(root, lead, found)
        top = found["members"][-1]
        names = [m["flow"] for m in found["members"]]
        lead_branch = fls[0][2]["lead_branch"]
        why = "; ".join(l[len("근거: "):] for l in passed["body"].splitlines() if l.startswith("근거: "))
        records = []
        for k, (m, fl, _) in enumerate(fls, 1):
            records.append(("%s check: 묶음 %s 검증" % (m["flow"], batch),
                            "코드 트리: %s\n커밋: %s\n묶음: %s" % (m["tree"], m["head"], batch)))
            records.append(("%s pass: 묶음 %s 통과 — %d개 가운데 %d번째" % (m["flow"], batch, len(fls), k),
                            "코드 트리: %s\n묶음 트리: %s\n묶음 커밋: %s\n같이 간 흐름: %s\n근거: %s"
                            % (m["tree"], top["tree"], passed["sha"], ", ".join(n for n in names if n != m["flow"])
                               or "없음", why)))
        records += [("%s merge: %s 에 합침" % (m["flow"], lead_branch), "묶음: %s" % batch) for m, _, _ in fls]
        records.append(("%s merge: %s 에 합침" % (batch, lead_branch), "흐름: %s" % ", ".join(names)))
        _put(root, found["branch"], found["tip"], records, found["tip"])
        out["steps"].append("구성원 check·pass·merge 기록·묶음 merge 기록 커밋")
        found = batchrec.read(root, lead, batch)
    fls = [(m, work._lead_flow(m["flow"], lead)) for m in found["members"]]
    lead_branch = fls[0][1].need_record()["lead_branch"]
    if git(root, "merge-base", "--is-ancestor", _lead_head(root, lead_branch), found["tip"]).returncode != 0:
        raise Stop("리드 가지(%s)가 움직여 묶음 '%s' 을 fast-forward 할 수 없다 — `coding-job batch check %s` 로 리드 가지 위에 "
                   "다시 쌓아 검증한 뒤 pass·merge" % (lead_branch, batch, batch))
    for _, fl in fls:
        work.watch.stop(fl)
    packages.call("merge", "ff", lead_worktree=root, branch=found["branch"])
    out["steps"].append("fast-forward 합침")
    for m, fl in fls:
        record = fl.record()
        if record is not None:
            out["steps"] += ["%s: %s" % (m["flow"], s) for s in work.cleanup(fl, record)]
    gone = git(root, "branch", "-d", found["branch"])
    out["steps"].append("묶음 가지 지움" if gone.returncode == 0 else "묶음 가지를 지우지 못했다(%s)" % gone.stderr.strip())
    out["flows"] = [m["flow"] for m, _ in fls]
    return out


# ── 가르기·빼기·상태 ─────────────────────────────────────────────────

def split(batch, lead, name=None):
    """쌓은 순서의 앞 절반을 새 묶음으로 가른다(다시 쌓지 않는다) — 뒤 절반은 이 묶음에 남고 바탕은 앞 절반의 머리. 둘 다 다시 검증한다."""
    root, lead = _lead(lead)
    _conf(root, lead)
    found = _need(root, lead, batch)
    members = found["members"]
    if len(members) < 2:
        raise Stop("묶음 '%s' 의 구성원이 하나다 — 가를 수 없다(원인 흐름이면 coding-job batch drop)" % batch)
    names = batchrec.names(root, lead)
    if name is None:
        n = 1
        while "%s-%d" % (batch, n) in names:
            n += 1
        name = "%s-%d" % (batch, n)
    if not batchrec.NAME.match(name) or name in names:
        raise Stop("새 묶음 이름 '%s' 을 쓸 수 없다(꼴이 틀리거나 이미 있다)" % name)
    cut = len(members) // 2
    front, back = members[:cut], members[cut:]
    first = found["first"] if found["first"] in [m["flow"] for m in front] else None
    _put(root, batchrec.branch(lead, name), front[-1]["head"],
         [("%s split: %s 의 앞 절반" % (name, batch), shape_body(found["base"], front, first))], None)
    _put(root, found["branch"], back[-1]["head"],
         [("%s split: 앞 절반을 %s 로 가름" % (batch, name), shape_body(front[-1]["head"], back, None))], found["tip"])
    return {"batch": batch, "front": {"batch": name, "members": [m["flow"] for m in front]},
            "back": {"batch": batch, "members": [m["flow"] for m in back]},
            "next": "coding-job batch check %s · coding-job batch check %s(먼저 합칠 것은 앞 %s)" % (name, batch, name)}


def drop(batch, flow, lead):
    """흐름 하나를 묶음에서 뺀다 — 그 흐름은 묶음에 들기 전 머리로 되돌리고(머리가 움직였으면 리드 가지 위로 다시 놓고, 부딪히면
    알림), 그 위 구성원은 다시 쌓는다. 빼는 흐름은 준비를 보지 않는다(머리가 움직였거나 버렸어도 뺄 수 있다 — 버린 흐름은 묶음에서만
    뺀다). 남은 쌓기는 새 트리라 다시 검증해야 pass 가 된다. 구성원이 남지 않으면 묶음 가지를 지운다. 흐름이 돌린 검증이 도는
    중이면 멈춘다."""
    root, lead = _lead(lead)
    _conf(root, lead)
    found = _need(root, lead, batch)
    at = [i for i, m in enumerate(found["members"]) if m["flow"] == flow]
    if not at:
        raise Stop("흐름 '%s' 은 묶음 '%s' 의 구성원이 아니다(%s)" % (flow, batch, ", ".join(m["flow"] for m in found["members"])))
    _busy(lead, found)
    i = at[0]
    m = found["members"][i]
    above = [_member(lead, batch, x) for x in found["members"][i + 1:]]
    out = {"batch": batch, "flow": flow, "steps": []}
    try:
        fl = work._lead_flow(flow, lead)
        record = fl.record()
    except Unreached as error:
        raise Stop("흐름 '%s' 의 기기에 닿지 못했다 — 묶음에서 빼지 않고 멈춘다(그 기기 작업 경로는 쌓인 채다). 기기가 돌아오면 "
                   "다시 `coding-job batch drop %s %s`: %s" % (flow, batch, flow, str(error).splitlines()[0]))
    except Stop:
        fl, record = None, None
    if record is not None and not fl.at.local:
        try:  # 닿지 않음을 '작업 경로 없음'(버렸거나 치움)으로 읽지 않게 — isdir 은 닿지 못해도 False 다
            fl.at.need_reach(tuning.seconds(REACH_LIMIT))
        except Unreached as error:
            raise Stop("흐름 '%s' 의 기기에 닿지 못했다 — 묶음에서 빼지 않고 멈춘다(그 기기 작업 경로는 쌓인 채다). 기기가 "
                       "돌아오면 다시 `coding-job batch drop %s %s`: %s" % (flow, batch, flow, str(error).splitlines()[0]))
    if record is None or not fl.at.isdir(fl.worktree):
        out["steps"].append("%s 는 흐름 기록·작업 경로가 없다(버렸거나 치움) — 묶음에서만 뺌" % flow)
    elif _head(fl) == m["head"] and m.get("orig"):
        try:
            _back(fl, m["orig"])
            out["steps"].append("%s 를 묶음에 들기 전 머리(%s)로 되돌림" % (flow, m["orig"][:12]))
        except Stop as error:
            work.notice("흐름 '%s' 을 묶음에 들기 전 머리로 되돌리지 못했다 — 혼자 merge·rebase 는 제 커밋만 리드 가지 위로 "
                        "옮긴다: %s" % (flow, str(error).splitlines()[0]))
            out["steps"].append("%s 는 되돌리지 못해 그대로 둠" % flow)
    else:
        back, _ = stack(batch, [fl], _lead_head(root, record["lead_branch"]), {flow: _head(fl)})
        out["steps"].append("%s 는 머리가 움직여 리드 가지 위로 다시 놓음" % flow if back else
                            "%s 는 머리가 움직였고 리드 가지 위로 놓다 부딪혀 그대로 둠(혼자 merge 는 제 커밋만 옮긴다)" % flow)
    keep = found["members"][:i]
    onto = keep[-1]["head"] if keep else found["base"]
    stacked, left = stack(batch, [f for _, f, _ in above], onto, _origs(found), addable=True)
    members = keep + stacked
    first = found["first"] if found["first"] in [x["flow"] for x in members] else None
    if not members:
        _drop_ref(root, found["branch"], found["tip"])
        out["steps"].append("구성원이 남지 않아 묶음 가지 지움")
        return out
    _put(root, found["branch"], members[-1]["head"],
         [("%s drop: %s 뺌" % (batch, flow), shape_body(found["base"], members, first))], found["tip"])
    out["members"] = [x["flow"] for x in members]
    out["left"] = _left_rows(batch, left, True)
    out["next"] = "coding-job batch check %s — 남은 쌓기는 새 트리라 다시 검증해야 pass 가 된다" % batch
    return out


def status(batch, lead):
    root, lead = _lead(lead)
    out = []
    for name in [batch] if batch else batchrec.names(root, lead):
        found = _need(root, lead, name)
        one = {"batch": name, "branch": found["branch"], "base": found["base"], "first": found["first"],
               "members": [m["flow"] for m in found["members"]], "last": found["last"], "slots": []}
        last = batchrec.latest(found, "check")
        if last is not None and found["last"] == "check":
            for s in batchrec.slots(last):
                try:
                    seen = work.verify_state(work._lead_flow(s["flow"], lead), s["tree"])["state"]
                except Stop:
                    seen = "unknown"
                one["slots"].append({"flow": s["flow"], "tree": s["tree"], "verify": seen})
        one["next"] = next_action(name, found["last"], [s["verify"] for s in one["slots"]])
        out.append(one)
    return {"batches": out, "at": time.strftime("%Y-%m-%dT%H:%M:%S%z")}


def next_action(batch, last, states):
    if last in batchrec.SHAPE:
        return "coding-job batch check %s" % batch
    if last == "check":
        if states and all(s == "passed" for s in states):
            return "coding-job batch pass %s" % batch
        if any(s in ("failed", "dead") for s in states):
            return "검증 실패 — " + FAILED_HINT % (batch, batch, batch)
        return "검증 기다림(밖에 맡긴 길이면 끝난 뒤 coding-job batch pass %s)" % batch
    if last == "pass":
        return "coding-job batch merge %s" % batch
    return "coding-job batch merge %s(합치다 멈춤 — 다시 부른다)" % batch
