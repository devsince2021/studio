"""설계에 얹는 범용 장치 둘 — 설계의 범위 밖 절과, 프로젝트가 주는 설계 안내(설정 plan.notes).

범위 밖 절(규칙 plan_outside): 긱이 plan.md 에 '## 범위 밖에 필요한 변경' 을 쓴다(없으면 '- 없음'). 커밋 판정은 guard 관문
plan-outside 가 하고, 여기서는 리드에게 올릴 내용을 읽는다(review 의 notices, status 의 outside). 절 읽기는 공용
libs/plan.py 한 벌(guard 관문·inspect 경고와 같다).

설계 안내(plan.notes): 저장소 꼭대기 기준 상대 경로의 글 파일 하나를 **리드 작업 경로에서** 읽는다 — 설정을 읽는 자리와 같고,
긱은 리드 작업 경로를 고치지 못해 긱이 제 리뷰 긱이 받을 안내를 바꿀 수 없다(믿는 스크립트를 리드 작업 경로의 것으로만 믿는 것과
같은 원칙). 흐름은 글의 뜻을 모르고 그대로 붙인다. 문제(없음·저장소 밖·글이 아님)는 흐름을 멈추지 않고 알리기만 한다.
"""
import os
import re

from libs import plan

NOTES_LIMIT = 8192  # 설계 안내로 붙이는 바이트 수 한계 — 넘으면 앞부분만 넣고 알린다
NOTES_TITLE = "프로젝트가 준 설계 안내"


def outside(worktree, folder, rules, at=None):
    """plan.md 의 범위 밖 절 — {"state": 있음|없음|절 없음|설계 없음, "lines": [목록 줄]}. 절은 있는데 목록 줄이 없으면 '절 없음'
    으로 보지 않고 lines 빈 '없음'(커밋 관문이 막으므로 드물다). 읽기는 공용 libs/plan.py 한 벌(guard 관문·inspect 경고와 같다).
    at(다른 기기의 긱)을 주면 그 기기의 plan.md 를 읽어 같은 판정."""
    if at is not None and not at.local:
        text = at.read(os.path.join(worktree, folder, plan.PLAN))
        exists, lines = (text is not None), (plan.section_of(text, rules["plan_outside"]["section"]) if text else None)
    else:
        exists, lines = plan.outside(worktree, folder, rules)
    if not exists:
        return {"state": "설계 없음", "lines": []}
    if lines is None:
        return {"state": "절 없음", "lines": []}
    none = re.compile(rules["plan_outside"]["none"])
    items = [l for l in plan.items(lines) if not none.match(l)]
    return {"state": "있음" if items else "없음", "lines": items}


def outside_notice(name, rules, got):
    """review 결과 notices 에 실을 한 줄(실을 것이 없으면 None)."""
    section = rules["plan_outside"]["section"]
    if got["state"] == "있음":
        return ("범위 밖에 필요한 변경이 있다(plan.md '## %s' %d줄) — 구현 전에 넣을 사람에게 넘기고, 들어오면 "
                "`coding-job rebase %s` 로 받는다:\n%s" % (section, len(got["lines"]), name, "\n".join(got["lines"])))
    if got["state"] == "없음":
        return "범위 밖 변경: 없음(plan.md '## %s')" % section
    if got["state"] == "절 없음":
        return ("plan.md 에 '## %s' 절이 없다 — 이 절이 설계에 꼭 있게 되기 전(tools 0.1.11 전)에 낸 설계다. 리뷰 긱이 이 절을 "
                "따로 보고(없으면 지적), 작업 긱이 설계를 다시 낼 때(plan 커밋)는 절이 있어야 한다" % section)
    return None


def outside_status(got):
    """status 의 outside 칸."""
    return {"state": got["state"], "lines": len(got["lines"])}


def notes(lead_worktree, conf):
    """설정 plan.notes 의 안내 — {"path": 설정의 값, "text": 붙일 글 또는 None, "problems": [알릴 글]}. 값이 없거나 비면 꺼짐
    (text None, problems 없음). 저장소 밖(절대 경로·'..'·링크로 밖)·없음·폴더·글이 아님은 text None 과 알림 하나. 한계를 넘으면
    앞 NOTES_LIMIT 바이트만(글자 중간이면 그 글자를 뺀다) 넣고 알림 하나."""
    plan = conf.get("plan")
    value = plan.get("notes") if isinstance(plan, dict) else None
    out = {"path": value, "text": None, "problems": []}
    if plan is not None and not isinstance(plan, dict):
        out["problems"].append("설정 %s 의 plan 은 {\"notes\": \"<경로>\"} 객체다 — 설계 안내(plan.notes) 없이 간다" % conf.get("_file"))
        return out
    if value is None or value == "":
        return out
    where = "설정 %s 의 plan.notes" % conf.get("_file")
    if not isinstance(value, str) or not value.strip():
        out["problems"].append("%s 는 저장소 꼭대기 기준 상대 경로의 글이다(%r) — 설계 안내 없이 간다" % (where, value))
        return out
    root = os.path.realpath(lead_worktree)
    parts = value.replace("\\", "/").split("/")
    path = os.path.realpath(os.path.join(root, value))
    if os.path.isabs(value) or ".." in parts or not path.startswith(root + os.sep):
        out["problems"].append("%s 가 저장소 밖을 가리킨다(%s) — 저장소 꼭대기 기준 상대 경로만 받는다. 설계 안내 없이 간다"
                               % (where, value))
        return out
    if not os.path.exists(path):
        out["problems"].append("%s 의 파일이 리드 작업 경로에 없다(%s) — 설계 안내 없이 간다" % (where, value))
        return out
    if not os.path.isfile(path):
        out["problems"].append("%s 가 파일이 아니다(%s) — 설계 안내 없이 간다" % (where, value))
        return out
    try:
        with open(path, "rb") as f:
            data = f.read(NOTES_LIMIT + 1)
    except OSError as error:
        out["problems"].append("%s 를 읽지 못했다(%s: %s) — 설계 안내 없이 간다" % (where, value, error))
        return out
    if len(data) > NOTES_LIMIT:
        data = data[:NOTES_LIMIT]
        out["problems"].append("%s 의 파일(%s)이 %d바이트를 넘어 앞 %d바이트만 잘라 넣었다" % (where, value, NOTES_LIMIT, NOTES_LIMIT))
    out["text"] = data.decode("utf-8", "ignore") if len(data) == NOTES_LIMIT else data.decode("utf-8", "replace")
    return out


def notes_block(got):
    """지시 뒤에 붙일 절(앞에 빈 줄 둘). 붙일 글이 없으면 ''."""
    if got["text"] is None:
        return ""
    cut = " — 앞 %d바이트만(잘림)" % NOTES_LIMIT if any("잘라" in p for p in got["problems"]) else ""
    return ("\n\n## %s (`%s`%s)\n\n이 프로젝트가 흐름 설정 plan.notes 로 준 글이다(흐름은 뜻을 모르고 그대로 붙인다).\n\n%s\n"
            % (NOTES_TITLE, got["path"], cut, got["text"].rstrip("\n")))
