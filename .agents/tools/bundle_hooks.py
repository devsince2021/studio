"""runbook 의 케이스 훅을 한 파일로 묶는다 — 저장소 도구(플러그인이 아니다, 표준 라이브러리만).

  python3 .agents/tools/bundle_hooks.py [--check] [<저장소 꼭대기>]

정본은 케이스 폴더의 훅 선언 plugins/runbook/src/scripts/<케이스>/hooks.json(Claude 의 hooks.json 과 같은 꼴, 그 케이스 것만).
케이스를 폴더 이름 차례로 읽어 사건별로 항목을 이어 붙인다 — 같은 사건·같은 matcher 라도 합치지 않고 나란히(케이스는 독립).
사건의 차례는 처음 나온 차례. 정해진 꼴(들여쓰기 2·끝 줄바꿈)로 plugins/runbook/src/hooks/hooks.json 을 쓴다 — 같은 입력이면 늘 같은
바이트. 묶은 파일은 커밋한다(Claude 가 읽는 것은 그것 하나 — plugin.json 의 hooks). 손으로 고치지 않는다.
--check: 쓰지 않고 지금 파일이 묶은 결과와 같은지만 — 같으면 종료 0, 다르면 1 과 한 줄. 구조 검사(structure.py)가 같은 판정을 한다.
runbook 만의 꼴이다 — 다른 플러그인의 hooks.json 은 손으로 쓰는 한 파일이다.
"""
import json
import os
import sys

PLUGIN = os.path.join("plugins", "runbook")
CASES = os.path.join(PLUGIN, "src", "scripts")
BUNDLE = os.path.join(PLUGIN, "src", "hooks", "hooks.json")
CASE_FILE = "hooks.json"
COMMAND = "python3 .agents/tools/bundle_hooks.py"


class Broken(Exception):
    """케이스 선언을 읽지 못했다."""


def cases(root):
    base = os.path.join(root, CASES)
    if not os.path.isdir(base):
        return []
    return sorted(d for d in os.listdir(base) if os.path.isfile(os.path.join(base, d, CASE_FILE)))


def bundle(root):
    """묶은 파일의 바이트(글)."""
    names = cases(root)
    events, notes = {}, []
    for name in names:
        path = os.path.join(root, CASES, name, CASE_FILE)
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError) as error:
            raise Broken("%s 를 읽지 못했다: %s" % (path, error))
        hooks = data.get("hooks") if isinstance(data, dict) else None
        if not isinstance(hooks, dict):
            raise Broken("%s 에 hooks 칸(사건 → 항목 목록)이 없다" % path)
        for event, entries in hooks.items():
            if not isinstance(entries, list):
                raise Broken("%s 의 %s 는 항목 목록이어야 한다" % (path, event))
            events.setdefault(event, []).extend(entries)
        if data.get("description"):
            notes.append("[%s] %s" % (name, data["description"]))
    head = ("묶은 것 — 손으로 고치지 않는다. 정본은 케이스 폴더의 훅 선언(src/scripts/<케이스>/hooks.json), 다시 묶기: %s "
            "(저장소 꼭대기에서). 든 케이스: %s." % (COMMAND, ", ".join(names) or "없음"))
    out = {"description": " ".join([head] + notes), "hooks": events}
    return json.dumps(out, ensure_ascii=False, indent=2) + "\n"


def current(root):
    path = os.path.join(root, BUNDLE)
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as f:
        return f.read()


def same(root):
    """(같은가, 까닭 또는 None)."""
    try:
        want = bundle(root)
    except Broken as error:
        return False, str(error)
    if current(root) != want:
        return False, "케이스 훅과 묶은 훅(%s)이 다르다 — 다시 묶어라: %s" % (BUNDLE, COMMAND)
    return True, None


def main(argv):
    check = "--check" in argv
    rest = [a for a in argv if a != "--check"]
    root = os.path.abspath(rest[0] if rest else os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, os.pardir))
    if check:
        ok, why = same(root)
        if not ok:
            print(why)
        return 0 if ok else 1
    try:
        text = bundle(root)
    except Broken as error:
        print(error)
        return 1
    path = os.path.join(root, BUNDLE)
    if current(root) != text:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    print("%s — %s" % (BUNDLE, ", ".join(cases(root)) or "케이스 없음"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
