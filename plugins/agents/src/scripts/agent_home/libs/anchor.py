"""에이전트의 탭을 걸 자리(닻) 하나 — 맡아 두기만 한다(뜻은 모른다 — 부르는 쪽이 이어 띄울 때마다 꺼내 쓴다).

자리: <홈>/records/anchor.json(세션 기록과 같은 폴더, 세션 id 꼴이 아닌 이름이라 records 목록에 섞이지 않는다), 주인만(0600). 꼴:
    {"anchor": <절대 경로>, "written_at": <로컬 ISO 8601>}
쓰기(put)는 통째로 바꾼다(임시 파일에 쓴 뒤 이름 바꾸기, 글은 표준 입력으로 그 기기에). 지우기(remove)는 파일을 걷는다.
경로가 보이는 자리인지는 보지 않는다(부르는 쪽 몫). 홈이 없으면 put 은 멈춘다.
"""
import datetime
import json
import os

from libs.errors import Stop
from agent_home.libs.home import home_of

FOLDER = "records"
FILE = "anchor.json"
READ = 'if [ -f "$1" ]; then printf "Y\\n"; cat "$1"; else printf "N\\n"; fi'
WRITE = ('umask 077; [ -d "$1" ] || mkdir -p "$1" || exit 1; t=$(mktemp "$1/.anchor.XXXXXX") || exit 1; '
         'cat > "$t" && chmod 600 "$t" && mv -f "$t" "$1/anchor.json" || { rm -f "$t"; exit 1; }')
REMOVE = 'if [ -f "$1" ]; then rm -f "$1" && printf "Y\\n"; else printf "N\\n"; fi'


class Anchor(object):
    def __init__(self, folder, runner):
        self.home = home_of(folder)
        self.runner = runner
        self.dir = os.path.join(self.home, FOLDER)
        self.path = os.path.join(self.dir, FILE)

    def get(self):
        code, out, err = self.runner.run(["sh", "-c", READ, "sh", self.path])
        if code != 0:
            raise Stop("닻 기록을 읽지 못했다: %s" % err.strip())
        head, _, body = out.partition("\n")
        if head.strip() != "Y":
            return None
        try:
            data = json.loads(body)
            found = data.get("anchor") if isinstance(data, dict) else None
        except ValueError:
            found = None
        if not isinstance(found, str) or not found.startswith("/"):
            raise Stop("닻 기록의 꼴이 이상하다: %s" % self.path)
        return found

    def put(self, path):
        if not path or not path.startswith("/") or "\n" in path:
            raise Stop("--path 는 절대 경로여야 한다: %r" % path)
        if not self.runner.exists(self.home):
            raise Stop("홈이 없다(기록하려고 홈을 만들지 않는다): %s" % self.home)
        path = os.path.normpath(path)
        text = json.dumps({"anchor": path, "written_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds")},
                          ensure_ascii=False, indent=2) + "\n"
        code, _, err = self.runner.pour(["sh", "-c", WRITE, "sh", self.dir], lambda pipe: pipe.write(text.encode("utf-8")))
        if code != 0:
            raise Stop("닻 기록을 쓰지 못했다: %s" % err.strip())
        return path

    def remove(self):
        code, out, err = self.runner.run(["sh", "-c", REMOVE, "sh", self.path])
        if code != 0:
            raise Stop("닻 기록을 지우지 못했다: %s" % err.strip())
        return out.strip() == "Y"
