"""홈 백업 — 홈 전체를 치워지는 홈 바깥 자리로 이름만 옮겨 두고(put, 복사 아님), 보고(show), 대화와 설정만 꺼내고(take — carry 의
LASTING), 지운다(drop). 자리는 작업 경로 폴더마다 하나: <작업 경로의 부모>/.agent-home-backups/<작업 경로 폴더 이름>/(claude/ 와
backup.json) — 그 기기에 그 폴더의 최신 하나만(put 이 옛것을 새것으로 바꾼다). 폴더는 주인만(0700). 작업 경로가 없어도 자리는 폴더
경로만으로 정해진다(show·drop·take 는 작업 경로가 없어진 뒤에도 쓴다).
backup.json: {"folder": <그때의 작업 경로>, "key": <그때의 대화 기록 폴더 열쇠>, "written_at": …, "note": <부르는 쪽이 맡긴 것 — 뜻은 모른다>}.
"""
import datetime
import json
import os

from agent_home.libs import carry, sessions
from agent_home.libs.close import PRUNE, _ignore_line
from agent_home.libs.home import Place, check_folder
from libs.errors import Stop

SLOTS = ".agent-home-backups"
META = "backup.json"
HOME = "claude"
# $1 홈, $2 자리, $3 backup.json 내용. 같은 부모 폴더의 새 자리에 홈을 이름만 옮기고 표를 쓴 뒤, 옛 자리가 있으면 비키고 새 자리로
# 바꾼 다음 옛 자리를 지운다. 홈을 옮긴 뒤 실패하면 홈을 되돌린다. 출력: new|replaced.
PUT = r'''h=$1; s=$2; p=$(dirname "$s")
umask 077
mkdir -p "$p" && chmod 700 "$p" || exit 1
n=$(mktemp -d "$s.new.XXXXXX") || exit 1
if ! mv "$h" "$n/claude"; then rmdir "$n"; exit 1; fi
back() { mv "$n/claude" "$h"; rm -r "$n"; exit 1; }
printf '%s\n' "$3" > "$n/backup.json" || back
if [ -e "$s" ]; then
  o=$(mktemp -d "$s.old.XXXXXX") && rmdir "$o" && mv "$s" "$o" || back
  if ! mv "$n" "$s"; then mv "$o" "$s"; back; fi
  rm -r "$o"; echo replaced
else
  mv "$n" "$s" || back
  echo new
fi
'''
READ = 'if [ -f "$1" ]; then printf "Y\\n"; cat "$1"; else printf "N\\n"; fi'
DROP = 'if [ -e "$1" ]; then rm -r "$1" || exit 1; rmdir "$(dirname "$1")" 2>/dev/null; echo removed; else echo absent; fi'


def slot_of(folder):
    folder = check_folder(folder)
    return os.path.join(os.path.dirname(folder), SLOTS, os.path.basename(folder))


def _now():
    return datetime.datetime.now().astimezone().isoformat(timespec="seconds")


def show(folder, runner):
    slot = slot_of(folder)
    out = runner.ok(["sh", "-c", READ, "sh", os.path.join(slot, META)])
    mark, _, body = out.partition("\n")
    if mark != "Y" or not runner.exists(os.path.join(slot, HOME)):
        return {"found": False, "path": slot}
    try:
        meta = json.loads(body)
    except ValueError:
        raise Stop("백업 표를 읽지 못했다(JSON 이 아니다): %s" % os.path.join(slot, META))
    return {"found": True, "path": slot, "folder": meta.get("folder"), "key": meta.get("key"),
            "written_at": meta.get("written_at"), "note": meta.get("note")}


def put(folder, runner, note=None):
    """홈을 이 자리로 이름만 옮긴다. 그 홈으로 살아 있는 Claude 가 있으면(이 폴더의 것이든 다른 폴더의 것이든) 멈춘다."""
    place = Place(folder, runner)
    if not runner.exists(place.home):
        raise Stop("홈이 없다: %s" % place.home)
    _, found = sessions.every(place.folder, runner)
    if found:
        raise Stop("이 홈을 쓰는 Claude 가 살아 있다: %s — 내린 뒤에 둔다"
                   % ", ".join("%s(pid %s)" % (entry.get("cwd"), entry.get("pid")) for _, entry, _ in found))
    key = carry.key_of(runner, place.home, place.folder)["key"]
    meta = {"folder": place.folder, "key": key, "written_at": _now(), "note": note}
    slot = slot_of(place.folder)
    out = runner.ok(["sh", "-c", PUT, "sh", place.home, slot, json.dumps(meta, ensure_ascii=False, indent=2)])
    parent = os.path.dirname(place.home)
    runner.ok(["sh", "-c", PRUNE, "sh", parent, os.path.dirname(parent)])
    line = None
    if runner.run(["git", "-C", place.folder, "rev-parse", "--git-dir"])[0] == 0:  # 무시 목록 줄 — 남은 홈이 없으면 지운다
        line, _ = _ignore_line(place)
    return {"path": slot, "replaced": out.strip() == "replaced", "written_at": meta["written_at"], "ignore_line": line}


def take(folder, runner, from_folder=None):
    """이 기기의 from_folder(안 주면 folder) 백업에서 대화와 설정(LASTING)만 folder 의 홈(이미 열린 새 홈)으로 꺼낸다 — 대화 기록
    폴더는 folder 의 열쇠 이름으로. 백업은 그대로 둔다."""
    shown = show(from_folder or folder, runner)
    if not shown["found"]:
        raise Stop("백업이 없다: %s" % shown["path"])
    place = Place(folder, runner)
    if not runner.exists(place.home):
        raise Stop("꺼내 넣을 홈이 없다(먼저 연다): %s" % place.home)
    key = carry.key_of(runner, place.home, place.folder)["key"]
    entries, count = carry.carry(runner, os.path.join(shown["path"], HOME), shown["key"], runner, place.home, key)
    return {"from": os.path.join(shown["path"], HOME), "to": place.home, "key_from": shown["key"], "key_to": key,
            "entries": entries, "files": count, "note": shown["note"]}


def drop(folder, runner):
    slot = slot_of(folder)
    out = runner.ok(["sh", "-c", DROP, "sh", slot])
    return {"path": slot, "removed": out.strip() == "removed"}
