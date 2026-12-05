"""위아래 기록 — 건네받은 기록 자리의 hierarchy.json 한 파일. 꼴:

    {"parent": {"name": <부모 이름>, "machine": <부모가 있는 기기>, "kind": "agent"|"session",
                "created_by": <적은 쪽 한 줄>, "created_at": <로컬 ISO 8601>}}

부모만 둔다(자식·형제는 적지 않는다). 이 판이 모르는 꼭대기 칸(나중에 트리로 넓힐 칸)은 읽은 그대로 두고, 남은 칸이 없으면 파일째
지운다. 쓰기는 같은 폴더의 임시 파일에 쓴 뒤 이름 바꾸기로 갈아 끼운다. 기록 자리가 없으면 만들되 그 위 폴더는 만들지 않는다
(자리를 빌려준 쪽이 없앤 자리를 되살리지 않는다). 깨진 기록(JSON 아님·꼴 틀림)은 읽을 때 멈춘다 — 추측하지 않는다.
"""
import datetime
import json
import os

from libs.errors import Stop

FILE = "hierarchy.json"
KINDS = ("agent", "session")
KEYS = ("name", "machine", "kind", "created_by", "created_at")

READ = 'if [ -f "$1" ]; then printf "Y\\n"; cat "$1"; else printf "N\\n"; fi'
# $1 기록 자리, $2 파일 이름, $3 내용. 위 폴더가 없으면 4.
WRITE = ('[ -d "$(dirname "$1")" ] || exit 4; mkdir -p "$1" || exit 1; t=$(mktemp "$1/.$2.XXXXXX") || exit 1; '
         'printf "%s\\n" "$3" > "$t" && mv -f "$t" "$1/$2" || { rm -f "$t"; exit 1; }')


def _now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def _word(label, value):
    if not isinstance(value, str) or not value or value != value.strip() or any(c in value for c in "\r\n\t"):
        raise Stop("%s 가 비었거나 앞뒤 빈칸·줄바꿈이 있다: %r" % (label, value))
    return value


def _parent_ok(value):
    return (isinstance(value, dict) and set(value) == set(KEYS) and value.get("kind") in KINDS
            and all(isinstance(value.get(k), str) and value[k] for k in KEYS))


class Book(object):
    def __init__(self, records, runner):
        if not isinstance(records, str) or not records.startswith("/"):
            raise Stop("--records 는 절대 경로여야 한다: %r" % records)
        self.records = records.rstrip("/") or "/"
        self.file = os.path.join(self.records, FILE)
        self.runner = runner

    def _read(self):
        """파일 전체(없으면 None). 깨졌으면 멈춘다."""
        out = self.runner.ok(["sh", "-c", READ, "sh", self.file])
        mark, _, body = out.partition("\n")
        if mark != "Y":
            return None
        try:
            data = json.loads(body)
        except ValueError:
            raise Stop("부모 기록이 깨졌다(JSON 이 아니다): %s" % self.file)
        if not isinstance(data, dict) or ("parent" in data and not _parent_ok(data["parent"])):
            raise Stop("부모 기록이 깨졌다(꼴이 틀렸다 — {\"parent\": {%s}}): %s" % (", ".join(KEYS), self.file))
        return data

    def _write(self, data):
        code, _, err = self.runner.run(["sh", "-c", WRITE, "sh", self.records, FILE,
                                        json.dumps(data, ensure_ascii=False, indent=2)])
        if code == 4:
            raise Stop("기록 자리의 위 폴더가 없다(만들지 않는다): %s" % os.path.dirname(self.records))
        if code != 0:
            raise Stop("부모 기록을 쓰지 못했다: %s (%s)" % (self.file, err.strip()))

    def get(self):
        data = self._read() or {}
        parent = data.get("parent")
        return {"file": self.file, "found": parent is not None, "parent": parent}

    def set(self, name, machine, kind, by):
        if kind not in KINDS:
            raise Stop("--kind 는 %s 가운데 하나다: %r" % ("·".join(KINDS), kind))
        parent = {"name": _word("--name", name), "machine": _word("--machine", machine), "kind": kind,
                  "created_by": _word("--by", by), "created_at": _now()}
        data = self._read() or {}
        old = data.get("parent")
        data["parent"] = parent
        self._write(data)
        return {"file": self.file, "parent": parent, "replaced": old}

    def remove(self):
        data = self._read()
        if not data or "parent" not in data:
            return {"file": self.file, "removed": False, "parent": None}
        old = data.pop("parent")
        if data:
            self._write(data)
        else:
            self.runner.ok(["rm", "-f", self.file])
        return {"file": self.file, "removed": True, "parent": old}
