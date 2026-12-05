"""차례 판정의 경우 표 — 칸 하나 = 한 줄. guard 시험(TurnTableTest — 차례·할 일·리드 턴 끝 훅·긱 멈춤 훅)과 coding-job 시험
(지켜보기가 차례의 답을 그대로 옮기는지)이 같이 읽는다. 구멍이 드러나면 줄을 더한다.

줄: (마지막 단계, 물음, 작업 긱, 리뷰 긱, 차례, 까닭, 그 뒤 리드 몫, 작업 긱 멈춤, 리뷰 긱 멈춤, 지켜보기)
- 마지막 단계(곁 커밋 뺀 것): req · plan(검토 전) · pra(plan-review-ask) · pr(plan-review) · plan2(검토 뒤 다시 낸 plan) ·
  test(test~fix 넷이 같은 줄 — TESTFIX) · done · check-none|running|passed|failed|dead(검증 기록) · pass · pass-stale · merge.
  'rb-flow'·'rb-other' 를 붙이면(예 'test+rb-flow') 리베이스가 진행 중, '+stale' 이면 계정 어긋남.
- 물음: '-' 없음 · 'open' 마지막 단계 뒤 답 안 한 ask. 답한 ask('answered')·마지막 단계 앞의 ask('old')·ask 뒤 바탕 올리기 기록
  ('+rb')은 따로 줄을 두지 않는다 — 원칙 (다)대로 '-'·'open' 줄과 같은 답이어야 한다(ANSWERED 의 줄만 다르다).
- 작업 긱: idle 쉼 · busy 일함(busy·shell) · waiting 확인 창 · absent 내려감 · paused pause 로 내려 둠(리뷰 긱도 없음, pause
  시각이 없는 옛 기록). check 줄의 paused-pre·paused-mid·paused-post 는 pause 를 검증 앞·동안·끝 뒤에 건 것(PAUSED_AT).
- 리뷰 긱: absent · idle · busy · waiting (pra·pr 에서만 뜻이 있다).
- 차례: lead · work · review · verify(검증 기다림) · none. 까닭: lead_actions 열쇠, 'prompt'(확인 창 — 그 긱 차례), None.
- 그 뒤 리드 몫(then): 답 안 한 물음 뒤 남은 리드 단계(할 일 글에 '답한 뒤 리드 몫:'으로 붙는다).
- 멈춤: 그 긱이 지금 턴을 끝내려 할 때 긱 멈춤 훅이 받는가 — 'yes'·'no', 긱이 없으면 '-'. plan 의 plan.md 에는 할 일이 있다.
- 지켜보기(_judge 의 종류): lead·idle·ask·prompt·verify·down·stale, 알리지 않음 None(긱 차례 멈춤 시계는 따로).
- 리드 턴 끝 훅은 차례가 lead 일 때만 붙잡는다(turns 의 lead 줄 그대로 — 따로 칸을 두지 않는다).
"""

TESTFIX = ("test", "run", "review", "fix")

ROWS = [
    # ── req ── 긱이 설계할 차례
    ("req", "-", "idle", "absent", "lead", "rest", None, "no", "-", "idle"),
    ("req", "-", "busy", "absent", "work", None, None, "no", "-", None),
    ("req", "-", "waiting", "absent", "work", "prompt", None, "no", "-", "prompt"),
    ("req", "-", "absent", "absent", "lead", "down", None, "-", "-", "down"),
    ("req", "-", "paused", "absent", "none", "paused", None, "-", "-", None),
    ("req", "open", "idle", "absent", "lead", "ask", None, "yes", "-", "ask"),
    ("req", "open", "busy", "absent", "lead", "ask", None, "yes", "-", "ask"),
    ("req", "open", "waiting", "absent", "work", "prompt", None, "yes", "-", "prompt"),
    ("req", "open", "absent", "absent", "lead", "down", None, "-", "-", "down"),
    ("req", "open", "paused", "absent", "none", "paused", None, "-", "-", None),
    # ── plan(검토 전) ── 긱이 쉬면 리드가 설계 검토를 연다
    ("plan", "-", "idle", "absent", "lead", "plan", None, "yes", "-", "lead"),
    ("plan", "-", "busy", "absent", "work", None, None, "yes", "-", None),
    ("plan", "-", "waiting", "absent", "work", "prompt", None, "yes", "-", "prompt"),
    ("plan", "-", "absent", "absent", "lead", "plan", None, "-", "-", "lead"),
    ("plan", "-", "paused", "absent", "none", "paused", None, "-", "-", None),
    ("plan", "open", "idle", "absent", "lead", "ask", "plan", "yes", "-", "ask"),
    ("plan", "open", "busy", "absent", "lead", "ask", "plan", "yes", "-", "ask"),
    ("plan", "open", "waiting", "absent", "work", "prompt", None, "yes", "-", "prompt"),
    ("plan", "open", "absent", "absent", "lead", "down", "plan", "-", "-", "down"),
    ("plan", "open", "paused", "absent", "none", "paused", None, "-", "-", None),
    # ── plan-review-ask ── 리뷰 긱 차례(작업 긱은 멈춘 상태), 설계 검토 중 물음은 리뷰 긱에게 답한다
    ("pra", "-", "idle", "absent", "lead", "review-gone", None, "yes", "-", "lead"),
    ("pra", "-", "idle", "idle", "lead", "review-rest", None, "yes", "no", "idle"),
    ("pra", "-", "idle", "busy", "review", None, None, "yes", "no", None),
    ("pra", "-", "idle", "waiting", "review", "prompt", None, "yes", "no", "prompt"),
    ("pra", "-", "busy", "busy", "review", None, None, "yes", "no", None),
    ("pra", "-", "waiting", "busy", "work", "prompt", None, "yes", "no", "prompt"),
    ("pra", "-", "absent", "busy", "review", None, None, "-", "no", None),
    ("pra", "-", "absent", "absent", "lead", "review-gone", None, "-", "-", "lead"),
    ("pra", "-", "paused", "absent", "none", "paused", None, "-", "-", None),
    ("pra", "open", "idle", "absent", "lead", "review-gone", None, "yes", "-", "ask"),
    ("pra", "open", "idle", "idle", "lead", "ask-review", None, "yes", "yes", "ask"),
    ("pra", "open", "idle", "busy", "lead", "ask-review", None, "yes", "yes", "ask"),
    ("pra", "open", "idle", "waiting", "review", "prompt", None, "yes", "yes", "prompt"),
    ("pra", "open", "busy", "busy", "lead", "ask-review", None, "yes", "yes", "ask"),
    ("pra", "open", "waiting", "busy", "work", "prompt", None, "yes", "yes", "prompt"),
    ("pra", "open", "absent", "busy", "lead", "ask-review", None, "-", "yes", "ask"),
    ("pra", "open", "absent", "absent", "lead", "review-gone", None, "-", "-", "ask"),
    # ── plan-review ── 리뷰 긱이 쉬면(또는 없고 작업 긱이 쉬면) 리드가 resume. resume 은 리뷰 긱이 쉬어야 돈다
    ("pr", "-", "idle", "absent", "lead", "plan-review", None, "no", "-", "lead"),
    ("pr", "-", "busy", "absent", "work", None, None, "no", "-", None),
    ("pr", "-", "waiting", "absent", "work", "prompt", None, "no", "-", "prompt"),
    ("pr", "-", "absent", "absent", "lead", "plan-review", None, "-", "-", "lead"),
    ("pr", "-", "paused", "absent", "none", "paused", None, "-", "-", None),
    ("pr", "-", "idle", "idle", "lead", "plan-review", None, "yes", "yes", "lead"),
    ("pr", "-", "idle", "busy", "review", None, None, "yes", "yes", None),
    ("pr", "-", "idle", "waiting", "review", "prompt", None, "yes", "yes", "prompt"),
    ("pr", "-", "busy", "idle", "lead", "plan-review", None, "yes", "yes", "lead"),
    ("pr", "open", "idle", "absent", "lead", "ask", "plan-review", "yes", "-", "ask"),
    ("pr", "open", "busy", "absent", "lead", "ask", "plan-review", "yes", "-", "ask"),
    ("pr", "open", "waiting", "absent", "work", "prompt", None, "yes", "-", "prompt"),
    ("pr", "open", "absent", "absent", "lead", "down", "plan-review", "-", "-", "down"),
    ("pr", "open", "idle", "idle", "lead", "ask", "plan-review", "yes", "yes", "ask"),
    ("pr", "open", "idle", "busy", "lead", "ask", "plan-review", "yes", "yes", "ask"),
    ("pr", "open", "idle", "waiting", "review", "prompt", None, "yes", "yes", "prompt"),
    # ── plan(검토 뒤 다시) ── 지적 처리 — 그냥 일하는 단계(설계 검토를 다시 열라고 하지 않는다)
    ("plan2", "-", "idle", "absent", "lead", "rest", None, "no", "-", "idle"),
    ("plan2", "-", "busy", "absent", "work", None, None, "no", "-", None),
    ("plan2", "-", "waiting", "absent", "work", "prompt", None, "no", "-", "prompt"),
    ("plan2", "-", "absent", "absent", "lead", "down", None, "-", "-", "down"),
    ("plan2", "open", "idle", "absent", "lead", "ask", None, "yes", "-", "ask"),
    ("plan2", "open", "busy", "absent", "lead", "ask", None, "yes", "-", "ask"),
    # ── test~fix ── 긱이 일하는 단계
    ("test", "-", "idle", "absent", "lead", "rest", None, "no", "-", "idle"),
    ("test", "-", "busy", "absent", "work", None, None, "no", "-", None),
    ("test", "-", "waiting", "absent", "work", "prompt", None, "no", "-", "prompt"),
    ("test", "-", "absent", "absent", "lead", "down", None, "-", "-", "down"),
    ("test", "-", "paused", "absent", "none", "paused", None, "-", "-", None),
    ("test", "open", "idle", "absent", "lead", "ask", None, "yes", "-", "ask"),
    ("test", "open", "busy", "absent", "lead", "ask", None, "yes", "-", "ask"),
    ("test", "open", "waiting", "absent", "work", "prompt", None, "yes", "-", "prompt"),
    ("test", "open", "absent", "absent", "lead", "down", None, "-", "-", "down"),
    # ── done ── 리드가 check(작업 긱이 쉬어야 돈다)
    ("done", "-", "idle", "absent", "lead", "done", None, "yes", "-", "lead"),
    ("done", "-", "busy", "absent", "work", None, None, "yes", "-", None),
    ("done", "-", "waiting", "absent", "work", "prompt", None, "yes", "-", "prompt"),
    ("done", "-", "absent", "absent", "lead", "done", None, "-", "-", "lead"),
    ("done", "-", "paused", "absent", "none", "paused", None, "-", "-", None),
    ("done", "open", "idle", "absent", "lead", "ask", "done", "yes", "-", "ask"),
    ("done", "open", "busy", "absent", "lead", "ask", "done", "yes", "-", "ask"),
    ("done", "open", "absent", "absent", "lead", "down", "done", "-", "-", "down"),
    # ── check ── 검증 기록으로(pass 는 긱 쉼을 요구하지 않는다 — 긱 상태와 상관없이)
    ("check-none", "-", "idle", "absent", "verify", None, None, "yes", "-", None),
    ("check-none", "-", "busy", "absent", "verify", None, None, "yes", "-", None),
    ("check-none", "-", "waiting", "absent", "work", "prompt", None, "yes", "-", "prompt"),
    ("check-none", "-", "absent", "absent", "verify", None, None, "-", "-", None),
    ("check-running", "-", "idle", "absent", "verify", None, None, "yes", "-", None),
    ("check-passed", "-", "idle", "absent", "lead", "verify-passed", None, "yes", "-", "verify"),
    ("check-passed", "-", "busy", "absent", "lead", "verify-passed", None, "yes", "-", "verify"),
    ("check-passed", "-", "waiting", "absent", "work", "prompt", None, "yes", "-", "prompt"),
    ("check-passed", "-", "absent", "absent", "lead", "verify-passed", None, "-", "-", "verify"),
    ("check-failed", "-", "idle", "absent", "lead", "verify-failed", None, "yes", "-", "verify"),
    ("check-dead", "-", "busy", "absent", "lead", "verify-dead", None, "yes", "-", "verify"),
    ("check-none", "open", "idle", "absent", "lead", "ask", None, "yes", "-", "ask"),
    ("check-passed", "open", "busy", "absent", "lead", "ask", "verify-passed", "yes", "-", "ask"),
    # pause 중 check(검증은 긱이 필요 없다) — 흐름이 직접 돌린 검증 기록이 pause 뒤에도 리드가 기다리는 것이면 내려 둠이
    # 가리지 않는다: pause 뒤에 띄웠거나(paused-pre) pause 를 걸 때 돌고 있던(paused-mid) 검증 — 도는 중은 검증 기다림, 끝은 리드
    # 차례(지켜보기가 알린다). pause 전에 이미 끝난 검증(paused-post)·pause 시각이 없는 옛 기록(paused)은 내려 둠 그대로(0.4.14
    # 되돌림 — 버린 흐름이 옛 검증 통과로 되살아났다). dead 는 끝 시각이 없어 pause 뒤에 띄운 것만. 기록 없음(밖에 맡긴 길)은
    # 지켜볼 것이 없어 내려 둠 그대로. 긱이 없으니 답 안 한 물음·내려감은 보지 않는다(리드가 일부러 내렸다)
    ("check-none", "-", "paused", "absent", "none", "paused", None, "-", "-", None),
    ("check-none", "-", "paused-pre", "absent", "none", "paused", None, "-", "-", None),
    ("check-running", "-", "paused", "absent", "none", "paused", None, "-", "-", None),
    ("check-running", "-", "paused-pre", "absent", "verify", None, None, "-", "-", None),
    ("check-running", "-", "paused-mid", "absent", "verify", None, None, "-", "-", None),
    ("check-passed", "-", "paused", "absent", "none", "paused", None, "-", "-", None),
    ("check-passed", "-", "paused-pre", "absent", "lead", "verify-passed", None, "-", "-", "verify"),
    ("check-passed", "-", "paused-mid", "absent", "lead", "verify-passed", None, "-", "-", "verify"),
    ("check-passed", "-", "paused-post", "absent", "none", "paused", None, "-", "-", None),
    ("check-failed", "-", "paused", "absent", "none", "paused", None, "-", "-", None),
    ("check-failed", "-", "paused-pre", "absent", "lead", "verify-failed", None, "-", "-", "verify"),
    ("check-failed", "-", "paused-mid", "absent", "lead", "verify-failed", None, "-", "-", "verify"),
    ("check-failed", "-", "paused-post", "absent", "none", "paused", None, "-", "-", None),
    ("check-dead", "-", "paused", "absent", "none", "paused", None, "-", "-", None),
    ("check-dead", "-", "paused-pre", "absent", "lead", "verify-dead", None, "-", "-", "verify"),
    ("check-dead", "-", "paused-mid", "absent", "none", "paused", None, "-", "-", None),
    ("check-running", "open", "paused-mid", "absent", "verify", None, None, "-", "-", None),
    ("check-passed", "open", "paused-pre", "absent", "lead", "verify-passed", None, "-", "-", "verify"),
    ("check-passed", "open", "paused-post", "absent", "none", "paused", None, "-", "-", None),
    # ── pass ── 리드가 merge(작업 긱이 쉬어야 돈다), pass 가 무효면 check 부터
    ("pass", "-", "idle", "absent", "lead", "pass", None, "yes", "-", "lead"),
    ("pass", "-", "busy", "absent", "work", None, None, "yes", "-", None),
    ("pass", "-", "waiting", "absent", "work", "prompt", None, "yes", "-", "prompt"),
    ("pass", "-", "absent", "absent", "lead", "pass", None, "-", "-", "lead"),
    ("pass", "-", "paused", "absent", "none", "paused", None, "-", "-", None),
    ("pass-stale", "-", "idle", "absent", "lead", "pass-stale", None, "yes", "-", "lead"),
    ("pass-stale", "-", "busy", "absent", "work", None, None, "yes", "-", None),
    ("pass", "open", "idle", "absent", "lead", "ask", "pass", "yes", "-", "ask"),
    # ── merge ── 끝
    ("merge", "-", "idle", "absent", "none", None, None, "yes", "-", None),
    ("merge", "-", "absent", "absent", "none", None, None, "-", "-", None),
    # ── 리베이스 중(단계는 리베이스 앞 머리로) ──
    ("test+rb-flow", "-", "busy", "absent", "work", "rebase-work", None, "no", "-", None),
    ("test+rb-flow", "-", "idle", "absent", "lead", "rebase-stuck", None, "no", "-", "lead"),
    ("test+rb-flow", "-", "waiting", "absent", "work", "prompt", None, "no", "-", "prompt"),
    ("test+rb-other", "-", "busy", "absent", "lead", "rebase-stuck", None, "yes", "-", "lead"),
    ("test+rb-flow", "open", "idle", "absent", "lead", "rebase-stuck", None, "yes", "-", "ask"),
    # ── 계정 어긋남 ──
    ("test+stale", "-", "busy", "absent", "lead", "reauth", None, "no", "-", "stale"),
    ("plan+stale", "open", "idle", "absent", "lead", "reauth", None, "yes", "-", "stale"),
    ("pr+stale", "-", "idle", "waiting", "lead", "reauth", None, "yes", "yes", "stale"),
]

# 답한 ask 가 '-' 줄과 다른 칸 — (라)의 빈칸: 리드의 다음 단계 없이는 긱이 더 낼 단계가 없는데(plan 뒤 test 는 plan-review 가
# 있어야 한다) 답을 받은 긱이 일하는 것으로 보이면 리드 차례 — 쉼을 기다리는 꼴(--wait)의 review(0.4.9)
ANSWERED = {
    ("plan", "busy", "absent"): ("lead", "plan-busy", None, "yes", "-", "lead"),
}

STEPS = {
    "req": ["req"],
    "plan": ["req", "plan"],
    "pra": ["req", "plan", "plan-review-ask"],
    "pr": ["req", "plan", "plan-review-ask", "plan-review"],
    "plan2": ["req", "plan", "plan-review-ask", "plan-review", "plan"],
    "test": ["req", "plan", "plan-review-ask", "plan-review", "plan", "test"],
    "run": ["req", "plan", "plan-review-ask", "plan-review", "plan", "test", "run"],
    "review": ["req", "plan", "plan-review-ask", "plan-review", "plan", "test", "run", "review"],
    "fix": ["req", "plan", "plan-review-ask", "plan-review", "plan", "test", "run", "review", "fix"],
    "done": ["req", "plan", "plan-review-ask", "plan-review", "plan", "test", "run", "review", "done"],
    "check": ["req", "plan", "plan-review-ask", "plan-review", "plan", "test", "run", "review", "done", "check"],
    "pass": ["req", "plan", "plan-review-ask", "plan-review", "plan", "test", "run", "review", "done", "check", "pass"],
    "merge": ["req", "plan", "plan-review-ask", "plan-review", "plan", "test", "run", "review", "done", "check", "pass",
              "merge"],
}


def cases():
    """표의 칸을 모두 편다: (이름, view, 기대) — view 는 guard stop.judge 의 것, 기대는 {turn, reason, then, work_stop,
    review_stop, watch}. '-'·'open' 줄에서 답한 ask·앞선 ask·ask 뒤 바탕 올리기 기록 줄을 만들고, test 줄은 test~fix 넷으로."""
    out = []
    for row in ROWS:
        label, ask, work, review = row[:4]
        base, _, extra = label.partition("+")
        lasts = TESTFIX if base == "test" else (base,)
        for last in lasts:
            for variant in _variants(ask):
                if variant == "old" and len(STEPS[_key(last)]) < 2:
                    continue  # req 앞에는 흐름의 커밋이 없다
                expect = row[4:]
                if variant.startswith("answered"):
                    if (base, work, review) in ANSWERED and not extra:
                        expect = ANSWERED[(base, work, review)]
                    # 긱 쪽은 리드가 답했는지 모른다 — 가장 새로 들은 것이 ask 면 멈춤을 받는다(답을 받고 할 일이 없으면 쉰다)
                    expect = expect[:3] + tuple("yes" if s != "-" else s for s in expect[3:5]) + expect[5:]
                name = "%s%s/%s/%s/%s" % (last, "+" + extra if extra else "", variant, work, review)
                out.append((name, view(last, variant, work, review, extra), dict(zip(
                    ("turn", "reason", "then", "work_stop", "review_stop", "watch"), expect))))
    return out


def _variants(ask):
    # 원칙 (다): 답한 ask 는 없는 것처럼 — '-' 줄의 답 / 바탕 올리기 기록은 물음을 가리지 않는다 — 'open' 줄의 답
    return ("-", "answered", "old", "answered+rb") if ask == "-" else ("open", "open+rb")


def _key(last):
    return "check" if last.startswith("check") else ("pass" if last.startswith("pass") else last)


def view(last, variant, work, review, extra=""):
    key = _key(last)
    names = list(STEPS[key])
    if variant == "old":
        names.insert(len(names) - 1, "ask")  # 마지막 단계 앞의 ask — 그 뒤 긱이 커밋했으니 물음은 풀렸다
    elif variant != "-":
        names.append("ask")
        if variant.endswith("+rb"):
            names.append("rebase")
    steps = [{"sha": "%040x" % (i + 1), "step": name} for i, name in enumerate(names)]
    verify = {"state": last.split("-", 1)[1], "exit_code": 0 if last == "check-passed" else 3, "log": "/x/verify.log",
              "tree": "ab" * 20} if last.startswith("check-") else None
    if verify is not None:  # 검증은 1000 에 시작해 2000 에 끝났다(도는 중·죽음은 끝 시각 없음)
        verify["started"] = 1000.0
        verify["ended"] = 2000.0 if verify["state"] in ("passed", "failed") else None
    paused = work.startswith("paused")
    return {"steps": steps, "work": "absent" if paused else work, "review": review,
            "rebase": {"rb-flow": "flow", "rb-other": "other"}.get(extra), "verify": verify,
            "pass_stale": True if last == "pass-stale" else (False if key == "pass" else None),
            "answered": variant.startswith("answered"), "paused": paused, "paused_at": PAUSED_AT.get(work),
            "stale": extra == "stale"}


# pause 를 건 때(검증 1000~2000 기준) — paused: 시각 없는 옛 기록, -pre: 검증 앞, -mid: 검증 동안, -post: 검증 끝 뒤
PAUSED_AT = {"paused": None, "paused-pre": 500.0, "paused-mid": 1500.0, "paused-post": 3000.0}
