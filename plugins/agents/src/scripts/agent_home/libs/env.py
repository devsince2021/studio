"""에이전트에 늘 더할 환경 — 이름=값 몇 개를 맡아 두기만 한다(뜻은 모른다 — 부르는 쪽이 띄울 때마다 꺼내 넘긴다).

자리: <홈>/records/env.json(세션 기록과 같은 폴더, 세션 id 꼴이 아닌 이름이라 records 목록에 섞이지 않는다), 주인만(0600). 꼴:
    {"env": {<이름>: <값>, …}, "written_at": <로컬 ISO 8601>}
쓰기(put)는 준 이름만 바꾸고 나머지는 그대로 둔다. 값은 명령 줄에 두지 않고 표준 입력으로 그 기기에 건넨다(임시 파일에 쓴 뒤
이름 바꾸기). 이름은 셸 변수 꼴, 값은 한 줄 — 어느 이름을 받을지(앞머리·토큰류 거절)는 부르는 쪽(agent)이 정한다. 홈이 없으면 put 은 멈춘다.
"""
import datetime
import json
import os
import re

from libs.errors import Stop
from agent_home.libs.home import home_of

FOLDER = "records"
FILE = "env.json"
NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
READ = 'if [ -f "$1" ]; then printf "Y\\n"; cat "$1"; else printf "N\\n"; fi'
WRITE = ('umask 077; [ -d "$1" ] || mkdir -p "$1" || exit 1; t=$(mktemp "$1/.env.XXXXXX") || exit 1; '
         'cat > "$t" && chmod 600 "$t" && mv -f "$t" "$1/env.json" || { rm -f "$t"; exit 1; }')


def parse(pairs):
    """이름=값 들 → {이름: 값}. 꼴이 틀리면 멈춘다."""
    out = {}
    for pair in pairs or ():
        name, sep, value = pair.partition("=")
        if not sep or not NAME.match(name) or "\n" in value or "\r" in value:
            raise Stop("--pair 는 '이름=한 줄 값' 꼴이다: %r" % pair)
        out[name] = value
    return out


class Env(object):
    def __init__(self, folder, runner):
        self.home = home_of(folder)
        self.runner = runner
        self.dir = os.path.join(self.home, FOLDER)
        self.path = os.path.join(self.dir, FILE)

    def get(self):
        code, out, err = self.runner.run(["sh", "-c", READ, "sh", self.path])
        if code != 0:
            raise Stop("환경 기록을 읽지 못했다: %s" % err.strip())
        head, _, body = out.partition("\n")
        if head.strip() != "Y":
            return {}
        try:
            data = json.loads(body)
            found = data.get("env") if isinstance(data, dict) else None
        except ValueError:
            found = None
        if not isinstance(found, dict):
            raise Stop("환경 기록의 꼴이 이상하다: %s" % self.path)
        return dict((k, v) for k, v in found.items() if isinstance(k, str) and isinstance(v, str))

    def put(self, values):
        if not self.runner.exists(self.home):
            raise Stop("홈이 없다(기록하려고 홈을 만들지 않는다): %s" % self.home)
        merged = self.get()
        merged.update(values)
        text = json.dumps({"env": merged, "written_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds")},
                          ensure_ascii=False, indent=2) + "\n"
        code, _, err = self.runner.pour(["sh", "-c", WRITE, "sh", self.dir], lambda pipe: pipe.write(text.encode("utf-8")))
        if code != 0:
            raise Stop("환경 기록을 쓰지 못했다: %s" % err.strip())
        return merged
