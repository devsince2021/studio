"""있는 홈에 홈 설정 프리셋(src/presets/agent-home.json 의 settings.json, env 에 커밋 이름·메일 — open 과 같은 값)의 빠진 칸만 더한다.

있는 칸은 덮지 않는다 — 양쪽이 JSON 객체인 칸만 안으로 내려가 빠진 열쇠를 더하고, 그 밖(글·수·목록·꼴이 다른 값)은 있는 그대로 둔다.
env 에 이미 있는 열쇠의 값이 세팅(커밋 이름·메일과 세팅 칸 env)과 다르면 덮지 않고 그 이름만 notices 에 알린다(값은 내지 않는다).
더할 것이 있으면 고치기 전에 지금 파일을 옆에 백업 하나(<홈>/settings.json.bak-<시각>, 같은 이름이 있으면 멈춘다)로 두고, 같은 폴더의
임시 파일(지금 파일의 권한을 그대로 받는다)에 쓴 뒤 이름 바꾸기로 갈아 끼운다. settings.json 이 없으면 프리셋 그대로 새로 쓴다(백업 없음).
홈이 없으면 멈춘다(홈을 만들지 않는다 — 만드는 것은 open). 무시 목록은 건드리지 않는다.

.claude.json(fill_state — fill 과 agent start 의 띄우기 직전이 부른다): 프리셋 .claude.json 칸의 **빠진 꼭대기 열쇠만** 더한다
(1회 안내를 이미 본 표시 등 — 열쇠 목록의 정본은 프리셋 그 칸 하나, 여기에 이름을 박지 않는다). 있는 열쇠는 값이 달라도 덮지
않는다. 파일이 없으면 프리셋 그대로 새로 쓰고, 더할 것이 없으면 쓰지 않는다. 같은 폴더 임시 파일(지금 파일의 권한 그대로)에 쓴 뒤
이름 바꾸기, 내용은 표준 입력으로 건넨다(큰 파일이 명령 인자 길이를 넘지 않게). 읽은 뒤 크기가 바뀌었으면(떠 있는 Claude 가 그 사이
썼다) 덮지 않고 멈춘다. 백업은 두지 않는다 — 꼭대기 열쇠를 더하기만 해 있던 값은 그대로 남고, 대화 이력 등으로 큰 파일을 띄울 때마다
복사해 쌓지 않는다. JSON 객체가 아니면 고치지 않고 fill 은 notices 에 한 줄(설정·플러그인 채우기는 그대로 간다).

플러그인: 새 홈(open)과 같은 묶음(home.bundle — 프리셋의 모음·플러그인, --studio-local 이면 지금 기기의 studio 모음과 그 플러그인
전부)에서 그 홈에 빠진 것만 켠다(home.plugin_steps — open 과 같은 코드, 같은 claude plugin 명령). 빠졌다는 것은 settings.json 의
enabledPlugins 에 그 이름이 없다는 것(꺼 둔 것은 켜지 않고 알린다 — 프리셋의 플러그인은 같은 이름(@ 앞)이 다른 모음으로 켜져
있으면 있는 것으로 보고 결과 elsewhere 에 적는다, studio 모음의 것은 모음 이름까지 견준다), 모음은 그 홈의 모음 기록(홈 아래 plugins 폴더의 known_marketplaces.json)에 없을 때만 더한다.
켜짐은 Claude 가 실제로 읽는 차례로 본다 — 홈 settings.json 위에 띄우는 자리(cwd, 없으면 작업 경로)의 프로젝트 설정
(.claude/settings.json, 그 위에 .claude/settings.local.json)의 enabledPlugins 를 얹은 값. 단 프로젝트 설정의 켬(true)은 그 홈에
깔려 있을 때만(홈 아래 plugins 폴더의 installed_plugins.json 에 그 이름 — 프리셋 무리는 같은 플러그인의 다른 모음 것도) 켜짐으로 본다 — 프로젝트
설정은 켜기만 하고, 깔린 것은 홈마다 다르다. 안 깔렸으면 빠짐으로 보고 깔며 알린다. 프로젝트 설정에서 켜져 있어(다른 모음 이름
규칙도 같다) 홈에 켜지 않은 것은 결과 project 에 적고 알린다. 꺼 둔 것은 끈 자리(이 홈·프로젝트 설정)를 갈라 알린다. 프로젝트 설정이 JSON 객체가 아니면 그 파일은 보지 않고 알린다(고치지 않는다
— 그 파일은 이 홈의 것이 아니다). 파일 읽기는 홈과 같은 runner 길이라 다른 기기의 홈에서도 같다.
그 홈이 켜 둔 다른 플러그인·더해 둔 모음은 그대로. 고치기 전 백업은 설정 칸과 함께 하나. 켠 것은 그 세션을 다시 띄운 뒤부터 먹는다.
깐 뒤 다시 읽어 정말 켜졌는지 본다 — 깔기 명령이 끝났는데 켜지지 않은 것(같은 이름이 다른 범위로 이미 깔려 install 이 아무것도 안 한
때 등)은 plugins(켠 것)에 넣지 않고 not_enabled 와 notices 에 적는다. 명령은 실패시키지 않는다(다른 것은 됐을 수 있다 — 된 것·안 된
것을 결과로 가른다).
check 면 무엇을 더할지만 돌려준다(아무것도 쓰지 않는다).
"""
import json
import os
import time

from agent_home.libs import config, home
from agent_home.libs.home import Place
from libs.errors import Stop

NAME = "settings.json"
READ = 'if [ -f "$1" ]; then printf "Y\\n"; cat "$1"; else printf "N\\n"; fi'
# 지금 파일을 백업($2 — 있으면 멈춤)하고 임시 파일에 새 내용($3)을 써서 갈아 끼운다. 지금 파일이 없으면 새로(set -C).
WRITE = ('f=$1; b=$2; if [ -f "$f" ]; then '
         '  [ -e "$b" ] && { echo "백업 자리에 이미 있다: $b" >&2; exit 3; }; '
         '  cp -p "$f" "$b" || exit 1; t=$(mktemp "$f.XXXXXX") || exit 1; cp -p "$f" "$t" || { rm -f "$t"; exit 1; }; '
         '  printf "%s\\n" "$3" > "$t" && mv -f "$t" "$f" || { rm -f "$t"; exit 1; }; '
         'else set -C; printf "%s\\n" "$3" > "$f"; fi')
# 설정 칸은 그대로이고 플러그인만 켤 때 — 지금 파일을 백업($2 — 있으면 멈춤)만.
BACKUP = 'f=$1; b=$2; [ -e "$b" ] && { echo "백업 자리에 이미 있다: $b" >&2; exit 3; }; cp -p "$f" "$b"'
LATER = "켠 플러그인(질문 창 훅 등)은 이 홈의 세션을 다시 띄운 뒤부터 먹는다"
KEPT_OFF = "이 홈이 꺼 둔 플러그인은 켜지 않았다: %s"
PROJECT_OFF = "띄우는 자리의 프로젝트 설정(%s)이 꺼 둔 플러그인은 켜지 않았다: %s"
NOT_INSTALLED = ("띄우는 자리의 프로젝트 설정(%s)에서 켜져 있지만 이 홈(plugins 폴더의 %s)에 깔려 있지 않아 이 홈에 깐다(켜짐으로 보지 "
                 "않는다): %s")
# 홈이 꺼 둔(false) 플러그인을 프로젝트 설정이 켰지만 이 홈에 깔려 있지 않은 꼴 — 홈의 끔을 지켜 깔지 않으므로
# NOT_INSTALLED("이 홈에 깐다")에서 빼고 따로 알린다. 그 자리에서 Claude 는 이 플러그인을 켤 수 없다(깔린 것이 없다).
OFF_NOT_INSTALLED = ("띄우는 자리의 프로젝트 설정(%s)에서 켜져 있지만 이 홈이 꺼 두었고 깔려 있지도 않아 깔지 않았다(그 자리에서도 "
                     "켜지지 않는다 — 쓰려면 이 홈 설정의 끔을 지운 뒤 fill): %s")
BAD_INSTALLED = "이 홈의 플러그인 설치 기록이 JSON 객체가 아니라 깔린 것이 없다고 보았다(고치지 않는다): %s"
INSTALLED = "installed_plugins.json"  # <홈>/plugins 아래 — Claude 가 그 홈에 깐 플러그인(범위 가리지 않고)
OTHER_KIT = "이 홈의 모음 %s 는 %s 를 가리킨다 — 지금 기기의 모음은 %s(바꾸지 않았다)"
ELSEWHERE = "같은 플러그인이 다른 모음으로 이미 켜져 있어 켜지 않았다: %s"
IN_PROJECT = "띄우는 자리의 프로젝트 설정(%s)에서 이미 켜져 있어 홈에는 켜지 않았다: %s"
BAD_PROJECT = "프로젝트 설정이 JSON 객체가 아니라 보지 않았다(고치지 않는다): %s"
NOT_ENABLED = ("깔기 명령은 끝났는데 켜지지 않았다(홈·프로젝트 설정의 enabledPlugins 에 없다 — 같은 이름이 다른 범위로 이미 깔려 "
               "install 이 아무것도 안 했을 수 있다): %s")
# 홈 env 의 있는 값은 덮지 않는다(빠진 칸만 — 커밋 이름·메일도 같다). 세팅과 다르면 이름만 알린다.
DIFFERENT_ENV = ("이 홈 settings.json 의 env 가운데 세팅(agents.agent-home 의 git·env)과 값이 다르다 — 덮지 않았다(세팅 값으로 맞추려면 "
                 "그 열쇠를 홈 settings.json 에서 지운 뒤 fill): %s")
# 권한 모드: 띄우는 플래그(--dangerously-skip-permissions --permission-mode bypassPermissions)와 같은 값을 홈에도 둔다. 다른 모드나
# bypass 막기가 이미 있으면 덮지 않고 알린다(그 홈의 주인이 둔 값일 수 있다 — 세션끼리 글 받기 창이 뜨는 까닭이 된다).
BYPASS = "bypassPermissions"
MODE_OFF = ("이 홈 settings.json 의 권한 모드가 bypass 가 아니다 — 덮지 않았다(세션끼리 글 받기에 허락 창이 뜰 수 있다. 맞추려면 "
            "그 칸을 지운 뒤 fill): %s")
PROJECT_FILES = ("settings.json", "settings.local.json")  # 뒤의 것이 앞선다(Claude 의 차례)
STATE = ".claude.json"  # 홈 아래 Claude 상태 파일 — 프리셋의 같은 이름 칸에서 빠진 꼭대기 열쇠만
# 표준 입력의 새 내용을 같은 폴더 임시 파일(지금 파일의 권한 그대로)에 받아 갈아 끼운다. $2 는 읽을 때의 바이트 수(없었으면 -) —
# 그 사이 바뀌었거나 없어졌으면(생겼으면) 덮지 않고 멈춘다(종료 3).
WRITE_STATE = ('f=$1; n=$2; if [ -f "$f" ]; then '
               '  [ "$n" != - ] && [ "$(wc -c < "$f" | tr -d " ")" = "$n" ] || '
               '{ cat > /dev/null; echo "읽은 뒤 바뀌었다(덮지 않는다): $f" >&2; exit 3; }; '
               '  t=$(mktemp "$f.XXXXXX") || exit 1; cp -p "$f" "$t" && cat > "$t" && mv -f "$t" "$f" || { rm -f "$t"; exit 1; }; '
               'else [ "$n" = - ] || { cat > /dev/null; echo "읽은 뒤 없어졌다(쓰지 않는다): $f" >&2; exit 3; }; '
               '  set -C; cat > "$f"; fi')
STATE_FAILED = "홈 .claude.json 의 빠진 열쇠를 채우지 못했다 — %s"


def wanted():
    """홈 설정에 있어야 할 값 — open 이 새 홈에 쓰는 것과 같다(프리셋 settings.json, env 에 세팅 칸 env 와 커밋 이름·메일)."""
    conf = config.load()
    value = dict(conf["settings.json"])
    value["env"] = dict(value.get("env") or {}, **config.home_env())
    return value


def differ(have, want):
    """홈 env 에 이미 있고 세팅(want 의 env)과 값이 다른 열쇠 이름들 — 덮지 않고 이름만 알린다(값은 비밀일 수 있어 내지 않는다)."""
    mine = (have or {}).get("env")
    if not isinstance(mine, dict):
        return []
    return sorted(k for k, v in want["env"].items() if k in mine and mine[k] != v)


def mode_off(have):
    """홈 permissions 가운데 bypass 고정에서 벗어난 칸들 — defaultMode 가 다른 값, disableBypassPermissionsMode 가 있음."""
    perms = (have or {}).get("permissions")
    if not isinstance(perms, dict):
        return []
    off = []
    if "defaultMode" in perms and perms["defaultMode"] != BYPASS:
        off.append("defaultMode=%s" % perms["defaultMode"])
    if "disableBypassPermissionsMode" in perms:
        off.append("disableBypassPermissionsMode")
    return off


def merge(have, want, at=""):
    """want 의 빠진 칸만 have 에 더한 새 값과 더한 칸 이름들(점으로 이은 경로)."""
    out, added = dict(have), []
    for key, value in want.items():
        where = at + key
        if key not in out:
            out[key] = value
            added.append(where)
        elif isinstance(out[key], dict) and isinstance(value, dict):
            out[key], more = merge(out[key], value, where + ".")
            added += more
    return out, added


def fill_state(place, check=False):
    """홈 .claude.json 에 프리셋 같은 칸의 빠진 꼭대기 열쇠만 더한다(머리말). 결과 {"path", "created", "added"} — created 는 파일이
    없어 프리셋 그대로 새로 쓴(check 면 쓸) 것, added 는 더한(더할) 꼭대기 열쇠들. 홈이 없거나 JSON 객체가 아니거나 쓰기가 실패하면 멈춘다."""
    runner = place.runner
    if not runner.exists(place.home):
        raise Stop("홈이 없다(만들지 않는다 — 새 홈은 open): %s" % place.home)
    want = config.load().get(STATE) or {}
    if not isinstance(want, dict):
        raise Stop("프리셋의 %s 칸이 JSON 객체가 아니다: %s" % (STATE, config.path()))
    path = os.path.join(place.home, STATE)
    mark, _, body = runner.ok(["sh", "-c", READ, "sh", path]).partition("\n")
    have = None
    if mark == "Y":
        try:
            have = json.loads(body)
        except ValueError:
            have = None
        if not isinstance(have, dict):
            raise Stop("홈 %s 이 JSON 객체가 아니다(고치지 않는다): %s" % (STATE, path))
    added = [key for key in want if have is None or key not in have]
    result = {"path": path, "created": have is None and bool(added), "added": added}
    if check or not added:
        return result
    value = dict(want) if have is None else dict(have, **{key: want[key] for key in added})
    content = (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    size = "-" if have is None else str(len(body.encode("utf-8")))
    code, _, err = runner.pour(["sh", "-c", WRITE_STATE, "sh", path, size], lambda pipe: pipe.write(content))
    if code != 0:
        raise Stop("%s 쓰기 실패(종료 코드 %d): %s" % (path, code, err.strip()))
    return result


def _known(runner, place):
    """그 홈에 더해 둔 모음들 — 홈 아래 plugins 폴더의 known_marketplaces.json(없으면 빈 것, 못 읽으면 멈춘다)."""
    path = os.path.join(place.home, "plugins", home.KNOWN_MARKETPLACES)
    mark, _, body = runner.ok(["sh", "-c", READ, "sh", path]).partition("\n")
    if mark != "Y":
        return {}
    try:
        value = json.loads(body)
    except ValueError:
        raise Stop("그 홈의 모음 기록이 JSON 이 아니다(고치지 않는다): %s" % path)
    return value if isinstance(value, dict) else {}


def _home_settings(runner, path):
    """홈 settings.json 의 값(없으면 None). JSON 객체가 아니면 멈춘다(고치지 않는다)."""
    mark, _, body = runner.ok(["sh", "-c", READ, "sh", path]).partition("\n")
    if mark != "Y":
        return None
    try:
        have = json.loads(body)
    except ValueError:
        raise Stop("홈 설정이 JSON 이 아니다(고치지 않는다): %s" % path)
    if not isinstance(have, dict):
        raise Stop("홈 설정이 JSON 객체가 아니다(고치지 않는다): %s" % path)
    return have


def _plugins_of(value):
    got = (value or {}).get("enabledPlugins")
    return got if isinstance(got, dict) else {}


def _project(runner, cwd, notices):
    """띄우는 자리의 프로젝트 설정이 켠·끈 플러그인 — .claude/settings.json 위에 settings.local.json 을 얹은 enabledPlugins
    (없으면 빈 것). JSON 객체가 아닌 파일은 보지 않고 notices 에 한 줄."""
    out = {}
    for name in PROJECT_FILES:
        path = os.path.join(cwd, ".claude", name)
        mark, _, body = runner.ok(["sh", "-c", READ, "sh", path]).partition("\n")
        if mark != "Y":
            continue
        try:
            value = json.loads(body)
        except ValueError:
            value = None
        if not isinstance(value, dict):
            notices.append(BAD_PROJECT % path)
            continue
        out.update(_plugins_of(value))
    return out


def _installed(runner, place, notices):
    """그 홈에 깔린 플러그인 이름들 — 홈 아래 plugins 폴더의 installed_plugins.json 의 plugins 칸의 열쇠(범위·판은 보지 않는다). 없으면 빈 것,
    JSON 객체가 아니면 빈 것으로 보고 notices 에 한 줄(고치지 않는다)."""
    path = os.path.join(place.home, "plugins", INSTALLED)
    mark, _, body = runner.ok(["sh", "-c", READ, "sh", path]).partition("\n")
    if mark != "Y":
        return set()
    try:
        value = json.loads(body)
    except ValueError:
        value = None
    plugins = value.get("plugins") if isinstance(value, dict) else None
    if not isinstance(plugins, dict):
        notices.append(BAD_INSTALLED % path)
        return set()
    return set(plugins)


def _is_installed(installed, plugin, strict):
    """그 이름이 그 홈에 깔렸는가 — 같은 이름, 또는 strict 가 아니면(프리셋 무리의 elsewhere 규칙) 같은 플러그인(@ 앞)의 다른 모음 것."""
    return plugin in installed or (not strict and bool(home.elsewhere(dict.fromkeys(installed, True), plugin)))


def _live(project, installed, kit_market):
    """프로젝트 설정이 켠 것(true) 가운데 그 홈에 깔린 것만 켜짐으로 — 프로젝트 설정은 켜기만 하고 까는 것은 그 홈이다(켜짐 =
    "프로젝트에 켜짐 + 그 홈 installed_plugins.json 에 깔림"). 안 깔린 이름은 빼고(빠짐 — 깐다) 그 목록. 끈 것(false)은 그대로 둔다.
    studio 모음(kit_market)의 것은 모음 이름까지 견준다(elsewhere 규칙 없음)."""
    live, missing = {}, []
    for key, on in project.items():
        if on is True and not _is_installed(installed, key, key.rpartition("@")[2] == kit_market):
            missing.append(key)
            continue
        live[key] = on
    return live, missing


def _found(home_on, project, effective, group, plugin):
    """홈 설정에는 없는데 켜진 것으로 보는 그 플러그인의 켜진 이름(같은 이름 또는 프리셋 무리의 다른 모음 이름)과 그 자리
    ("project"·"home"). 없으면 (None, None). 홈에 그 이름이 있으면(켜든 끄든) 홈의 것이라 묻지 않는다."""
    if plugin in home_on:
        return None, None
    key = plugin if effective.get(plugin) is True else (home.elsewhere(effective, plugin) if group["name"] is None else None)
    if not key:
        return None, None
    return key, ("project" if key in project else "home")


def fill(folder, runner, local=False, check=False, cwd=None):
    """local: 홈이 이 플러그인과 같은 기기에 있다(부르는 쪽이 건넨다 — open --studio-local 과 같다). check: 쓰지 않고 볼 것만.
    cwd: Claude 를 띄우는 자리(절대 경로) — 그 자리의 프로젝트 설정도 켜짐으로 본다. 없으면 작업 경로."""
    if cwd is not None and not cwd.startswith("/"):
        raise Stop("--cwd 는 절대 경로여야 한다: %r" % cwd)
    place = Place(folder, runner)
    cwd = (cwd.rstrip("/") or "/") if cwd else place.folder
    if not runner.exists(place.home):
        raise Stop("홈이 없다(만들지 않는다 — 새 홈은 open): %s" % place.home)
    path = os.path.join(place.home, NAME)
    conf = config.load()
    want = wanted()
    have = _home_settings(runner, path)
    merged, added = merge(have or {}, want)
    notices = []
    try:
        state = fill_state(place, check)
    except Stop as stop:
        state = {"path": os.path.join(place.home, STATE), "created": False, "added": [], "failed": str(stop)}
        notices.append(STATE_FAILED % " ".join(str(stop).split()))
    different = differ(have, want)
    if different:
        notices.append(DIFFERENT_ENV % ", ".join(different))
    off = mode_off(have)
    if off:
        notices.append(MODE_OFF % ", ".join(off))
    home_on = _plugins_of(have)
    asked = _project(runner, cwd, notices)
    known = _known(runner, place)
    kit, skipped = home.studio(local)
    kit_market = kit["marketplace"] if kit else None
    project, missing = _live(asked, _installed(runner, place, notices), kit_market)
    merged, gone, told = home.turn_off_gone(merged, kit)  # 모음에서 사라진 studio 플러그인은 끈다
    notices += [told] if told else []
    enabled = dict(home_on, **project)  # Claude 의 차례: 프로젝트 설정이 홈 위에(그 홈에 깔린 것만)
    groups = home.bundle(conf, kit)
    steps = []
    for group in groups:
        steps += home.plugin_steps(place, conf["claude"], group, (enabled, known))
    bundled = [p for group in groups for p in group["plugins"]]
    shown = os.path.join(cwd, ".claude")
    asked_here, held_off, held = [], [], set()  # 프로젝트가 켰는데 안 깔림 — 깔 것 / 홈이 꺼 두어 깔지 않을 것(그 묶음 플러그인)
    for key in missing:
        mine = [p for p in bundled if p == key or home.elsewhere({key: True}, p)]
        off = [p for p in mine if home_on.get(p) is False]
        if off:
            held_off.append(key)
            held.update(off)
        elif mine:
            asked_here.append(key)
    off_home = [p for p in bundled if enabled.get(p) is False and p not in project and p not in held]
    off_project = [p for p in bundled if project.get(p) is False]
    if off_home:
        notices.append(KEPT_OFF % ", ".join(off_home))
    if off_project:
        notices.append(PROJECT_OFF % (shown, ", ".join(off_project)))
    if asked_here:
        notices.append(NOT_INSTALLED % (shown, INSTALLED, ", ".join(sorted(asked_here))))
    if held_off:
        notices.append(OFF_NOT_INSTALLED % (shown, ", ".join(sorted(held_off))))
    other, in_project = {}, {}
    for group in groups:
        for p in group["plugins"]:
            key, where = _found(home_on, project, enabled, group, p)
            if key:
                (in_project if where == "project" else other)[p] = key
    if other:
        notices.append(ELSEWHERE % ", ".join("%s(켜진 것 %s)" % (p, k) for p, k in sorted(other.items())))
    if in_project:
        notices.append(IN_PROJECT % (os.path.join(cwd, ".claude"),
                                     ", ".join(p if p == k else "%s(켜진 것 %s)" % (p, k)
                                               for p, k in sorted(in_project.items()))))
    if kit and isinstance(known.get(kit["marketplace"]), dict):
        source = known[kit["marketplace"]].get("source")
        there = source.get("path") if isinstance(source, dict) else None
        if there and os.path.realpath(there) != os.path.realpath(kit["source"]):
            notices.append(OTHER_KIT % (kit["marketplace"], there, kit["source"]))
    plugins = [label.split(" ", 1)[1] for label, _ in steps if label.startswith("플러그인 ")]
    markets = [args for label, args in _sources(groups, steps)]
    result = {"home": place.home, "settings": path, "created": have is None, "added": added, "backup": None,
              "plugins": plugins, "not_enabled": [], "marketplaces": markets, "elsewhere": other,
              "project": in_project, "cwd": cwd,
              "studio": {"marketplace": kit["marketplace"], "plugins": kit["plugins"]} if kit else skipped,
              "check": check, "notices": notices, "gone": gone, "claude_json": state}
    if check or not (added or gone or steps):
        return result
    backup = "%s.bak-%s" % (path, time.strftime("%Y%m%dT%H%M%S"))
    if added or gone:
        runner.ok(["sh", "-c", WRITE, "sh", path, backup, json.dumps(merged, ensure_ascii=False, indent=2)])
    else:
        runner.ok(["sh", "-c", BACKUP, "sh", path, backup])
    if have is not None:
        result["backup"] = backup
    done = []
    for index, (label, step) in enumerate(steps):
        try:
            step()
        except Stop as stop:
            raise Stop("%s\n된 것: %s\n안 된 것: %s\n고치기 전 백업: %s"
                       % (stop, ", ".join(done) or "없음", ", ".join(l for l, _ in steps[index:]),
                          result["backup"] or "없음(새 파일)"))
        done.append(label)
    if plugins:
        live, _ = _live(asked, _installed(runner, place, []), kit_market)  # 깐 뒤 다시 읽어 정말 켜졌는지(설치 기록도)
        now = dict(_plugins_of(_home_settings(runner, path)), **live)
        result["plugins"] = [p for p in plugins if now.get(p) is True]
        result["not_enabled"] = [p for p in plugins if now.get(p) is not True]
        if result["not_enabled"]:
            notices.append(NOT_ENABLED % ", ".join(result["not_enabled"]))
    if result["plugins"]:
        notices.append(LATER)
    return result


def _sources(groups, steps):
    """steps 중 모음 더하기의 (이름표, 모음 자리)."""
    labels = set(label for label, _ in steps)
    return [(label, source) for group in groups for label, source in group["markets"] if label in labels]
