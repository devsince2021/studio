"""못 닫은 탭들 — 맡아 두기만 한다(뜻은 모른다 — 부르는 쪽이 꺼내 다시 닫아 본다).

자리: <홈>/records/tabs-left.json(세션 id 꼴이 아닌 이름이라 records 목록에 섞이지 않는다 — 새 대화로 바뀌어도 남는다), 주인만(0600). 꼴:
    {"tabs": [{"terminal": <프리셋 이름>, "handle": <손잡이>, "tab_id": <탭 id 또는 null>}, …]}
같은 탭은 하나만 둔다(탭 id 가 같거나 프리셋·손잡이가 같으면 새 값으로). 빈 목록이 되면 파일을 걷는다. 읽히지 않는 파일은 빈
목록으로 본다. 다른 기기·자리로 옮길 때는 옮기지 않는다(carry) — 손잡이는 그 기기의 터미널 것이다. 홈이 없으면 add 는 멈춘다.
"""
import json
import os

from libs.errors import Stop
from agent_home.libs.anchor import READ, REMOVE
from agent_home.libs.home import home_of

FILE = "tabs-left.json"
WRITE = ('umask 077; [ -d "$1" ] || mkdir -p "$1" || exit 1; t=$(mktemp "$1/.tabs-left.XXXXXX") || exit 1; '
         'cat > "$t" && chmod 600 "$t" && mv -f "$t" "$1/tabs-left.json" || { rm -f "$t"; exit 1; }')
KEYS = ("terminal", "handle", "tab_id")


def _same(one, other):
    return ((one["terminal"], one["handle"]) == (other["terminal"], other["handle"])
            or bool(one["tab_id"]) and one["terminal"] == other["terminal"] and one["tab_id"] == other["tab_id"])


class TabsLeft(object):
    def __init__(self, folder, runner):
        self.home = home_of(folder)
        self.runner = runner
        self.dir = os.path.join(self.home, "records")
        self.path = os.path.join(self.dir, FILE)

    def get(self):
        code, out, err = self.runner.run(["sh", "-c", READ, "sh", self.path])
        if code != 0:
            raise Stop("못 닫은 탭 기록을 읽지 못했다: %s" % err.strip())
        try:
            rows = json.loads(out.partition("\n")[2])["tabs"]
        except (ValueError, KeyError, TypeError):
            rows = None
        return [dict((key, row.get(key)) for key in KEYS) for row in (rows if isinstance(rows, list) else [])
                if isinstance(row, dict) and row.get("terminal") and row.get("handle")]

    def add(self, terminal, handle, tab_id=None):
        for label, value in (("--terminal", terminal), ("--handle", handle), ("--tab-id", tab_id or "-")):
            if not value or "\n" in value:
                raise Stop("%s 는 빈 값이 아닌 한 줄이어야 한다: %r" % (label, value))
        if not self.runner.exists(self.home):
            raise Stop("홈이 없다(기록하려고 홈을 만들지 않는다): %s" % self.home)
        one = {"terminal": terminal, "handle": handle, "tab_id": tab_id or None}
        return self._write([row for row in self.get() if not _same(row, one)] + [one])

    def remove(self, terminal, handle):
        kept = self.get()
        rest = [row for row in kept if (row["terminal"], row["handle"]) != (terminal, handle)]
        return kept if rest == kept else self._write(rest)

    def _write(self, rows):
        if rows:
            text = json.dumps({"tabs": rows}, ensure_ascii=False, indent=2) + "\n"
            code, _, err = self.runner.pour(["sh", "-c", WRITE, "sh", self.dir],
                                            lambda pipe: pipe.write(text.encode("utf-8")))
        else:
            code, _, err = self.runner.run(["sh", "-c", REMOVE, "sh", self.path])
        if code != 0:
            raise Stop("못 닫은 탭 기록을 쓰지 못했다: %s" % err.strip())
        return rows
