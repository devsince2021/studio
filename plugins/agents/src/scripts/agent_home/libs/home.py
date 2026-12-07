"""에이전트 홈 만들기·보기(치우기는 libs/close.py).

홈은 작업 경로마다 하나, 자리는 <작업 경로 폴더>/.agents/home/claude — 입구에 --home 을 주면 그 자리(손으로 둔 홈, pin).
폴더와 실행 앞머리는 건네받는다(다른 패키지를 부르지 않는다).
"""
import io
import json
import os
import subprocess
import time

from agent_home.libs import config
from libs.errors import Stop

# studio 모음 꼭대기(모음 목록 .claude-plugin/marketplace.json 이 있는 폴더). 자리는 설정에 적지 않고 지금 기기의 이 파일
# 자리에서 찾는다 — 차례는 marketplace_root(). 시험은 AGENTS_AGENT_HOME_MARKETPLACE_DIR 로 바꾼다.
PACKAGE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARKETPLACE_ENV = "AGENTS_AGENT_HOME_MARKETPLACE_DIR"
MARKETPLACE_LIST = os.path.join(".claude-plugin", "marketplace.json")
RECORDS = "records"  # 홈 아래 기록 자리 — 세션 기록(records.py)·살핌 기록(watch.py)·환경(env.py), 그리고 빌려준 기록
KNOWN_MARKETPLACES = "known_marketplaces.json"  # <Claude 홈>의 plugins 폴더 안, 그 홈에 더한 모음들의 자리

HOME_IN_WORKSPACE = os.path.join(".agents", "home", "claude")
IGNORE_LINE = "/.agents/home/"  # 작업 경로 뿌리의 홈만(하위 경로의 .agents/home/ 은 무시하지 않는다)

# 다른 자리(부르는 쪽이 준 --marketplace-dir)에 모음이 없을 때 지금 기기의 모음 내용을 보낸다 — 이력(.git) 없이 지금 내용만.
# 저장소면 git 이 아는 파일(추적하는 것 + 무시하지 않는 새 파일), 아니면 폴더 전체에서 아래 이름을 뺀 것.
# 보낸 사본의 꼭대기에는 표시 파일(SENT_MARK — 보낸 쪽 판·시각)을 남긴다: 우리가 보낸 사본인지(그래서 리드 쪽 판으로 바꿔도 되는지)를
# 가리는 표지. 보낼 내용에서는 늘 뺀다(보낸 사본에서 다시 보낼 때 옛 표시가 섞이지 않게).
SENT_MARK = ".studio-sent.json"
SKIP_NAMES = (".git", "__pycache__", ".venv", SENT_MARK)
# 받는 쪽: 그 자리가 이미 있으면 받지 않는다. 같은 부모 폴더의 임시 폴더(0700)에 풀고 다 풀리면 그 자리로 옮긴다.
RECEIVE = ('d=$1; p=$(dirname "$d"); '
           'if [ -e "$d" ]; then echo "이미 있다: $d" >&2; cat > /dev/null; exit 3; fi; '
           'if [ ! -d "$p" ]; then echo "폴더가 없다: $p" >&2; cat > /dev/null; exit 3; fi; '
           't=$(mktemp -d "$p/.studio-send.XXXXXX") || exit 1; '
           'if tar -xf - -C "$t" && mv "$t" "$d"; then exit 0; fi; rm -r "$t"; exit 1')
# 보낸 사본 바꿔 끼우기 — 우리가 보낸 사본(표시 파일 있음, .git 없음)만. 같은 부모 폴더의 임시 폴더에 다 푼 뒤 옛 폴더를 옆 이름으로
# 비키고 새 폴더를 그 자리로 옮긴 다음 옛 폴더를 지운다(도는 쪽이 반쯤 바뀐 폴더를 보지 않게). 옮기다 실패하면 옛 폴더를 되돌린다.
REPLACE = ('d=$1; p=$(dirname "$d"); '
           'if [ ! -f "$d/' + SENT_MARK + '" ] || [ -e "$d/.git" ]; then echo "보낸 사본이 아니다: $d" >&2; cat > /dev/null; exit 3; fi; '
           't=$(mktemp -d "$p/.studio-send.XXXXXX") || exit 1; '
           'if ! tar -xf - -C "$t"; then rm -r "$t"; exit 1; fi; '
           'o=$(mktemp -d "$p/.studio-old.XXXXXX") || { rm -r "$t"; exit 1; }; rmdir "$o"; '
           'mv "$d" "$o" || { rm -r "$t"; exit 1; }; '
           'if ! mv "$t" "$d"; then mv "$o" "$d"; rm -r "$t"; exit 1; fi; '
           'rm -r "$o"')
# 그 자리의 표시 파일: .git 이 있으면 GIT, 표시가 있으면 그 내용, 없으면 NONE.
SENT_OF = ('d=$1; if [ -e "$d/.git" ]; then echo GIT; elif [ -f "$d/' + SENT_MARK + '" ]; then cat "$d/' + SENT_MARK + '"; '
           'else echo NONE; fi')
NOT_OURS = "그 기기의 모음(%s)은 우리가 보낸 사본이 아니라 그대로 쓴다 — 판이 다를 수 있다"
# 보낸 모음 폴더 치우기 — 모음 목록이 있고 git 저장소가 아닌(보낸 사본인) 폴더만.
DROP_SENT = ('d=$1; [ -f "$d/.claude-plugin/marketplace.json" ] || { echo "모음 폴더가 아니다: $d" >&2; exit 3; }; '
             'if [ -e "$d/.git" ]; then echo "git 저장소라 지우지 않는다: $d" >&2; exit 3; fi; rm -r "$d"')

# 있는 파일은 덮지 않는다(set -C).
WRITE_NEW = 'set -C; printf "%s\\n" "$2" > "$1"'
# 끝에 줄바꿈이 없으면 하나 넣고 한 줄 붙인다.
APPEND_LINE = 'if [ -s "$1" ] && [ -n "$(tail -c 1 "$1")" ]; then echo >> "$1"; fi; printf "%s\\n" "$2" >> "$1"'


def check_folder(folder):
    if not folder or not folder.startswith("/"):
        raise Stop("--folder 는 절대 경로여야 한다: %r" % folder)
    return folder.rstrip("/") or "/"


# 그 작업 경로의 홈을 기본 자리 대신 다른 자리로(입구의 --home — 손으로 둔 홈을 그대로 쓰는 에이전트). {작업 경로: 홈}.
PINNED = {}
PIN_REFUSED = ("open", "close", "backup", "copy")  # 손으로 둔 홈을 만들거나 치우거나 옮기는 명령에는 받지 않는다


def pin(command, args):
    """입구가 명령으로 넘기기 전에 --home <홈> 을 빼내 그 명령의 --folder 에 묶는다(PINNED). 남은 인자를 돌려준다.
    --folder 와 함께만, 절대 경로만, PIN_REFUSED 명령에는 받지 않는다."""
    if "--home" not in args:
        return args
    at = args.index("--home")
    value = args[at + 1] if at + 1 < len(args) else ""
    if command in PIN_REFUSED:
        raise Stop("--home 은 %s 에 주지 않는다(손으로 둔 홈을 만들거나 치우거나 옮기지 않는다)" % command)
    if not value.startswith("/"):
        raise Stop("--home 은 절대 경로여야 한다: %r" % value)
    if "--folder" not in args or args.index("--folder") + 1 >= len(args):
        raise Stop("--home 은 --folder 와 함께 준다")
    PINNED[check_folder(args[args.index("--folder") + 1])] = value.rstrip("/") or "/"
    return args[:at] + args[at + 2:]


def home_of(folder):
    folder = check_folder(folder)
    return PINNED.get(folder) or os.path.join(folder, HOME_IN_WORKSPACE)


class Place(object):
    def __init__(self, folder, runner):
        self.folder = check_folder(folder)
        self.home = home_of(self.folder)
        self.runner = runner

    def write_new(self, path, value):
        self.runner.ok(["sh", "-c", WRITE_NEW, "sh", path, json.dumps(value, ensure_ascii=False, indent=2)])

    def claude(self, command, args):
        return self.runner.run(["env", "CLAUDE_CONFIG_DIR=" + self.home, command, "plugin"] + list(args))


def show(folder, runner):
    """홈의 자리와 있는지, 그리고 홈 아래 기록 자리(records — 다른 패키지에 빌려주는 자리: 부르는 쪽이 받아 건넨다. 이 패키지의 세션
    기록·살핌 기록·환경과 같은 폴더)."""
    place = Place(folder, runner)
    return {"folder": place.folder, "home": place.home, "records": os.path.join(place.home, RECORDS),
            "exists": runner.exists(place.home)}


def _ignore(place):
    """저장소의 공용 무시 목록(<git 공용 자리>/info/exclude)에 /.agents/home/ 한 줄. 있으면 그대로(다른 줄은 건드리지 않는다)."""
    run = place.runner
    common = run.ok(["git", "-C", place.folder, "rev-parse", "--path-format=absolute",
                     "--git-common-dir"]).strip()
    exclude = os.path.join(common, "info", "exclude")
    code, _, err = run.run(["grep", "-qxF", IGNORE_LINE, exclude])
    if code == 0:
        return exclude
    if code == 2 and run.exists(exclude):
        raise Stop("%s 를 읽지 못했다: %s" % (exclude, err.strip()))
    run.ok(["mkdir", "-p", os.path.dirname(exclude)])
    run.ok(["sh", "-c", APPEND_LINE, "sh", exclude, IGNORE_LINE])
    return exclude


def _up(path, count):
    for _ in range(count):
        path = os.path.dirname(path)
    return path


def _from_installed_copy(package_dir):
    """설치 사본에서 돌 때의 모음 꼭대기: (꼭대기, None) 또는 (None, 못 찾은 까닭).
    사본 자리는 <Claude 홈> 아래 plugins → cache → <모음> → <플러그인> → <판> → src → scripts → <패키지>(로컬 폴더 모음도
    cache 로 복사된다). 그 Claude 홈의 plugins 폴더의 known_marketplaces.json 에서 <모음>의 directory 자리를 읽는다."""
    market = _up(package_dir, 5)  # …/cache/<모음>
    cache = os.path.dirname(market)
    plugins = os.path.dirname(cache)
    if os.path.basename(cache) != "cache" or os.path.basename(plugins) != "plugins":
        return None, "설치 사본 꼴(<Claude 홈>의 plugins → cache → <모음> → <플러그인> → <판>)이 아니다"
    name = os.path.basename(market)
    known = os.path.join(plugins, KNOWN_MARKETPLACES)
    try:
        with open(known, encoding="utf-8") as f:
            entry = json.load(f)[name]
        source = entry["source"]
        kind, path = source.get("source"), source.get("path")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        return None, "%s 에서 모음 %s 를 읽지 못했다(%s: %s)" % (known, name, type(error).__name__, error)
    if kind != "directory" or not isinstance(path, str) or not path:
        return None, "%s 의 모음 %s 가 로컬 폴더(directory) 모음이 아니다(source %r)" % (known, name, kind)
    return path, None


def marketplace_root(package_dir=PACKAGE_DIR, environ=None):
    """studio 모음 꼭대기: (꼭대기, None) 또는 (None, 본 자리와 까닭). 차례:
    ① 환경 변수 AGENTS_AGENT_HOME_MARKETPLACE_DIR(있으면 그것만)
    ② 저장소에서 도는 경우 — 이 패키지가 든 플러그인 꼭대기의 두 단계 위(패키지 자리 src/scripts/<패키지>에서 다섯 단계 위)
    ③ 설치 사본에서 도는 경우 — 그 Claude 홈의 known_marketplaces.json 에 적힌 그 모음의 directory 자리."""
    environ = os.environ if environ is None else environ
    given = environ.get(MARKETPLACE_ENV)
    if given:
        return given, None
    repo = _up(package_dir, 5)
    if os.path.isfile(os.path.join(repo, MARKETPLACE_LIST)):
        return repo, None
    tried = ["저장소 꼴 %s 에 %s 없음" % (repo, MARKETPLACE_LIST)]
    root, why = _from_installed_copy(package_dir)
    if root:
        return root, None
    tried.append(why)
    return None, "; ".join(tried)


def _listing(text, where):
    """모음 목록 글 → (모음 이름, [플러그인 이름…]) 또는 Stop(까닭)."""
    try:
        data = json.loads(text)
        name = data["name"]
        plugins = [entry["name"] for entry in data["plugins"]]
    except (ValueError, KeyError, TypeError) as error:
        raise Stop("모음 목록을 읽지 못했다(%s: %s)" % (where, error))
    if not isinstance(name, str) or not name or not plugins or not all(isinstance(p, str) and p for p in plugins):
        raise Stop("모음 목록의 이름·플러그인이 비었다(%s)" % where)
    return name, plugins


def _kit(name, plugins, source):
    return {"marketplace": name, "source": source, "plugins": ["%s@%s" % (p, name) for p in plugins]}


def studio(local):
    """홈에 깔 studio 모음: ({"marketplace": 이름, "source": 꼭대기, "plugins": [<플러그인>@<모음>…]}, None)
    또는 (None, 건너뛴 까닭). 모음 이름·플러그인 이름은 목록 파일에서 읽는다(코드에 박지 않는다)."""
    if not local:
        return None, "건너뜀 — 다른 기기에는 모음 자리가 없다(같은 기기라는 표시 --studio-local 이 없다)"
    root, why = marketplace_root()
    if not root:
        return None, "건너뜀 — 모음 꼭대기를 찾지 못했다(%s)" % why
    listing = os.path.join(root, MARKETPLACE_LIST)
    try:
        with open(listing, encoding="utf-8") as f:
            name, plugins = _listing(f.read(), listing)
    except OSError as error:
        return None, "건너뜀 — 모음 목록을 찾거나 읽지 못했다(%s: %s)" % (listing, error)
    except Stop as stop:
        return None, "건너뜀 — %s" % stop
    return _kit(name, plugins, root), None


def studio_at(runner, target):
    """다른 자리(target — 그 기기의 모음 폴더, 부르는 쪽이 정한다)에서 깔 studio 모음. (kit, None) 또는 (None, 까닭).
    그 자리에 모음 목록이 있으면 그것으로(kit["sent"] false), 없으면 지금 기기의 모음 꼭대기를 보낼 것으로
    (kit["sent"] true, kit["send_from"]). 그 자리에 모음 목록이 아닌 것이 있으면 덮지 않고 건너뛴다."""
    if not target or not target.startswith("/"):
        raise Stop("--marketplace-dir 는 절대 경로여야 한다: %r" % target)
    target = target.rstrip("/") or "/"
    listing = os.path.join(target, MARKETPLACE_LIST)
    if runner.exists(listing):
        code, out, err = runner.run(["cat", listing])
        if code != 0:
            return None, "건너뜀 — 그 자리의 모음 목록을 읽지 못했다(%s: %s)" % (listing, err.strip())
        try:
            name, plugins = _listing(out, listing)
        except Stop as stop:
            return None, "건너뜀 — %s" % stop
        return dict(_kit(name, plugins, target), sent=False), None
    if runner.exists(target):
        return None, "건너뜀 — 그 자리에 모음 목록이 없는 것이 이미 있다(덮지 않는다): %s" % target
    root, why = marketplace_root()
    if not root:
        return None, "건너뜀 — 보낼 모음 꼭대기를 찾지 못했다(%s)" % why
    local = os.path.join(root, MARKETPLACE_LIST)
    try:
        with open(local, encoding="utf-8") as f:
            name, plugins = _listing(f.read(), local)
    except OSError as error:
        return None, "건너뜀 — 보낼 모음 목록을 찾거나 읽지 못했다(%s: %s)" % (local, error)
    except Stop as stop:
        return None, "건너뜀 — %s" % stop
    return dict(_kit(name, plugins, target), sent=True, send_from=root), None


def contents(root):
    """보낼 모음의 지금 내용 — root 아래 상대 경로 목록(이력 없이). git 저장소의 꼭대기면 git 이 아는 파일(추적하는 것 +
    무시하지 않는 새 파일, 지워진 것은 뺀다), 아니면 폴더 전체에서 SKIP_NAMES 를 뺀 것."""
    done = subprocess.run(["git", "-C", root, "rev-parse", "--show-toplevel"], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, universal_newlines=True)
    if done.returncode == 0 and os.path.realpath(done.stdout.strip()) == os.path.realpath(root):
        listed = subprocess.run(["git", "-C", root, "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if listed.returncode != 0:
            raise Stop("보낼 모음의 파일 목록을 읽지 못했다(%s): %s" % (root, listed.stderr.decode("utf-8", "replace").strip()))
        names = sorted(set(n.decode("utf-8") for n in listed.stdout.split(b"\0") if n))
        return [n for n in names if os.path.lexists(os.path.join(root, n))
                and not set(n.split("/")) & set(SKIP_NAMES)]
    found = []
    for base, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_NAMES)
        for name in sorted(files):
            if name not in SKIP_NAMES:
                found.append(os.path.relpath(os.path.join(base, name), root))
    return found


def kit_version(root):
    """그 모음 꼭대기의 판 — {"plugins": {<플러그인>: plugin.json 의 version 또는 None}, "commit": git 머리 커밋 또는 None}.
    꼭대기가 git 저장소가 아니고 표시 파일이 있으면(보낸 사본에서 다시 보낼 때) 그 표시의 판을 그대로 쓴다."""
    if not _git_top(root):
        try:
            with open(os.path.join(root, SENT_MARK), encoding="utf-8") as f:
                mark = json.load(f)
            if isinstance(mark, dict) and isinstance(mark.get("version"), dict):
                return mark["version"]
        except (OSError, ValueError):
            pass
    plugins = {}
    try:
        with open(os.path.join(root, MARKETPLACE_LIST), encoding="utf-8") as f:
            entries = json.load(f).get("plugins") or []
    except (OSError, ValueError, AttributeError):
        entries = []
    for entry in entries:
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
            continue
        version = None
        source = entry.get("source")
        if isinstance(source, str):
            try:
                with open(os.path.join(root, source, ".claude-plugin", "plugin.json"), encoding="utf-8") as f:
                    version = json.load(f).get("version")
            except (OSError, ValueError, AttributeError):
                version = None
        plugins[entry["name"]] = version if isinstance(version, str) else None
    commit = None
    if _git_top(root):
        done = subprocess.run(["git", "-C", root, "rev-parse", "-q", "--verify", "HEAD"], stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True)
        commit = done.stdout.strip() if done.returncode == 0 and done.stdout.strip() else None
    return {"plugins": plugins, "commit": commit}


def _git_top(root):
    done = subprocess.run(["git", "-C", root, "rev-parse", "--show-toplevel"], stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, universal_newlines=True)
    return done.returncode == 0 and os.path.realpath(done.stdout.strip()) == os.path.realpath(root)


def send(runner, source, target, replace=False):
    """지금 기기의 모음 꼭대기 source 의 지금 내용을 그 기기의 target 폴더로 보낸다 — 꼭대기에 표시 파일(보낸 쪽 판·시각)을 더한다.
    replace 가 아니면 target 이 이미 있을 때 멈춘다. replace 면 우리가 보낸 사본(REPLACE)만 바꿔 끼운다."""
    names = contents(source)
    mark = json.dumps({"version": kit_version(source), "sent_at": time.strftime("%Y-%m-%dT%H:%M:%S%z")},
                      ensure_ascii=False, indent=2).encode("utf-8") + b"\n"

    import tarfile  # 보내는 길에서만 — 홈을 보는 명령마다 불러오지 않게

    def write(pipe):
        with tarfile.open(fileobj=pipe, mode="w|") as tar:
            for name in names:
                tar.add(os.path.join(source, name), arcname=name, recursive=False)
            info = tarfile.TarInfo(SENT_MARK)
            info.size, info.mtime, info.mode = len(mark), int(time.time()), 0o644
            tar.addfile(info, io.BytesIO(mark))

    code, _, err = runner.pour(["sh", "-c", REPLACE if replace else RECEIVE, "sh", target], write)
    if code != 0:
        raise Stop("모음을 %s지 못했다: %s → %s (종료 코드 %d): %s"
                   % ("바꿔 끼우" if replace else "보내", source, target, code, err.strip()))


def sent_mark(runner, target):
    """그 자리의 모음이 우리가 보낸 사본이면 표시 파일의 내용(dict), 아니면 None(.git 이 있음·표시 없음·읽지 못함)."""
    code, out, _ = runner.run(["sh", "-c", SENT_OF, "sh", target])
    text = out.strip()
    if code != 0 or text in ("GIT", "NONE", ""):
        return None
    try:
        mark = json.loads(text)
    except ValueError:
        return None
    return mark if isinstance(mark, dict) else None


def put_kit(runner, target):
    """그 기기의 target 폴더에 studio 모음을 둔다 — open --marketplace-dir 과 같은 코드(studio_at·send): 없으면 지금 기기의 모음 내용을
    보낸다. 있으면 — 우리가 보낸 사본(표시 파일 있음, .git 없음)일 때만 표시의 판을 지금 기기의 모음 판(kit_version)과 견줘 다르면
    다시 보내 바꿔 끼운다(refreshed). 우리가 보낸 사본이 아니면(사람이 둔 것·git 저장소) 손대지 않고 notices 에 알린다.
    홈은 만들지 않는다. 둘 수 없으면(모음 목록이 아닌 것이 있음·보낼 모음을 못 찾음) 멈춘다.
    {"dir", "marketplace", "plugins", "sent", "refreshed", "notices"}."""
    kit, why = studio_at(runner, target)
    if not kit:
        raise Stop("모음을 두지 못했다 — %s" % why)
    refreshed, notices = False, []
    if kit["sent"]:
        send(runner, kit["send_from"], kit["source"])
    else:
        mark = sent_mark(runner, kit["source"])
        root, _ = marketplace_root()
        if mark is None:
            notices.append(NOT_OURS % kit["source"])
        elif root and os.path.realpath(root) != os.path.realpath(kit["source"]) and mark.get("version") != kit_version(root):
            send(runner, root, kit["source"], replace=True)
            refreshed = True
    return {"dir": kit["source"], "marketplace": kit["marketplace"], "plugins": kit["plugins"], "sent": kit["sent"],
            "refreshed": refreshed, "notices": notices}


def drop_sent(runner, target):
    """send 로 보낸 모음 폴더를 치운다(모음 목록이 있고 git 저장소가 아닌 것만)."""
    if not target or not target.startswith("/"):
        raise Stop("--dir 는 절대 경로여야 한다: %r" % target)
    runner.ok(["sh", "-c", DROP_SENT, "sh", target.rstrip("/")])
    return {"dir": target.rstrip("/"), "removed": True}


def bundle(conf, kit=None):
    """홈에 켤 플러그인 묶음 — open(새 홈)과 fill(있는 홈)이 같이 쓰는 한 벌. 차례대로 무리 [{"markets": [(이름표, 모음 자리)…],
    "plugins": [<플러그인>@<모음>…], "name": 모음 이름 또는 None}…]: 프리셋의 모음들·플러그인(모음 이름은 더해 봐야 안다 — None),
    그다음 kit 이 있으면 studio 모음과 그 목록의 플러그인 전부."""
    groups = [{"markets": [("모음 " + s, s) for s in conf["marketplaces"]], "plugins": list(conf["plugins"]), "name": None}]
    if kit:
        groups.append({"markets": [("모음 " + kit["marketplace"], kit["source"])], "plugins": list(kit["plugins"]),
                       "name": kit["marketplace"]})
    return groups


def known_source(known, source):
    """그 홈의 known_marketplaces(이름: 기록)에 이 모음 자리가 이미 있는가(github repo·directory path·url 가 같으면)."""
    for entry in known.values():
        got = entry.get("source") if isinstance(entry, dict) else None
        if isinstance(got, dict) and source in (got.get("repo"), got.get("path"), got.get("url")):
            return True
    return False


def elsewhere(enabled, plugin):
    """그 홈에 같은 플러그인(@ 앞 이름)이 다른 모음 이름으로 켜져(true) 있으면 그 이름, 없으면 None."""
    name, _, market = plugin.rpartition("@")
    for key, on in enabled.items():
        other, _, there = key.rpartition("@")
        if on is True and other == name and there != market:
            return key
    return None


GONE = ("studio 모음(%s)에서 사라진 플러그인이 이 홈에 켜져 있어 껐다(enabledPlugins 값 false — 이름을 바꾼 옛 이름이 새 이름과 "
        "함께 뜨지 않게, 다른 모음의 것은 건드리지 않는다): %s")


def turn_off_gone(settings, kit):
    """홈 설정에서 studio 모음(kit)의 이름(@<모음>)으로 켜져(true) 있는데 지금 모음 목록(kit["plugins"])에 없는 플러그인을 끈
    (새 값, 끈 이름들, 알림 글 또는 None). 이름을 바꾸거나 걷어 목록에서 사라진 것(예: tools@studio → coding-tools@studio)이
    남아 켜져 있으면 옛 것이 계속 뜨거나 찾지 못한다는 오류가 난다. 끄기만 한다(지우지 않는다 — 되돌리기 쉽게). 다른 모음의 것·
    꺼 둔 것은 그대로. kit 이 없으면(모음을 모르면) 아무것도 하지 않는다."""
    on = (settings or {}).get("enabledPlugins")
    if not kit or not isinstance(on, dict):
        return settings, [], None
    gone = sorted(key for key, value in on.items()
                  if value is True and key.rpartition("@")[2] == kit["marketplace"] and key not in kit["plugins"])
    if not gone:
        return settings, [], None
    value = dict(settings, enabledPlugins=dict(on, **dict.fromkeys(gone, False)))
    return value, gone, GONE % (kit["marketplace"], ", ".join(gone))


def plugin_steps(place, command, group, have=None):
    """묶음 한 무리를 깔 (이름표, 할 일) 차례. have 가 없으면(open — 새 홈) 전부. have=(enabledPlugins, known_marketplaces)를
    주면(fill — 있는 홈) 빠진 것만: enabledPlugins 에 이름이 없는 플러그인만 깔고(꺼 둔 것 — 값 false — 도 있는 것으로 본다),
    모음은 빠진 플러그인의 모음(@ 뒤 이름)이 그 홈에 없고 그 자리도 아직 안 더했을 때만 더한다. 프리셋 무리(모음 이름 None)의
    플러그인은 같은 이름이 다른 모음으로 켜져 있어도 있는 것으로 본다(elsewhere) — studio 모음의 것은 모음 이름까지 견준다."""
    plugins = group["plugins"]
    markets = group["markets"]
    if have is not None:
        enabled, known = have
        plugins = [p for p in plugins if p not in enabled and not (group["name"] is None and elsewhere(enabled, p))]
        if not plugins:
            return []
        if all(p.rpartition("@")[2] in known for p in plugins):
            markets = []
        markets = [(label, source) for label, source in markets
                   if not known_source(known, source) and not (group["name"] and group["name"] in known)]
    steps = [(label, _installer(place, command, ["marketplace", "add", source])) for label, source in markets]
    steps += [("플러그인 " + p, _installer(place, command, ["install", p])) for p in plugins]
    return steps


def _steps(place, conf, kit=None):
    """(이름, 할 일) 차례. 앞에서 멈추면 뒤는 하지 않는다."""
    state = dict(conf[".claude.json"])
    state["projects"] = {place.folder: {"hasTrustDialogAccepted": True}}
    steps = [
        ("폴더", lambda: place.runner.ok(["mkdir", "-p", place.home])),
        ("무시 목록", lambda: _ignore(place)),
        (".claude.json", lambda: place.write_new(os.path.join(place.home, ".claude.json"), state)),
        ("settings.json", lambda: place.write_new(os.path.join(place.home, "settings.json"),
                                                  conf["settings.json"])),
    ]
    groups = bundle(conf, kit)
    steps += plugin_steps(place, conf["claude"], groups[0])
    if kit and kit.get("sent"):
        steps.append(("모음 보내기 " + kit["source"], lambda: send(place.runner, kit["send_from"], kit["source"])))
    if kit:
        steps += plugin_steps(place, conf["claude"], groups[1])
    return steps


def _installer(place, command, args):
    def install():
        code, out, err = place.claude(command, args)
        if code != 0:
            raise Stop("플러그인 설치 실패: %s %s (종료 코드 %d): %s"
                       % (command, " ".join(["plugin"] + args), code, (err.strip() or out.strip())))
    return install


def open_(folder, runner, local=False, marketplace_dir=None):
    """local: 홈이 이 플러그인과 같은 기기에 열린다(부르는 쪽이 건넨다) — 그때 지금 기기의 studio 모음·플러그인을 깐다.
    marketplace_dir: 그 기기에서 studio 모음을 둘 폴더(부르는 쪽이 정한다) — 거기 모음이 있으면 그것으로, 없으면 지금 기기의
    모음 내용을 보낸 뒤 그것으로 깐다. 보낸 뒤 뒤 단계가 실패하면 보낸 폴더는 치운다(홈은 남긴다)."""
    if local and marketplace_dir:
        raise Stop("--studio-local 과 --marketplace-dir 는 함께 줄 수 없다")
    place = Place(folder, runner)
    if not runner.exists(place.folder):
        raise Stop("작업 경로 폴더가 없다: %s" % place.folder)
    if runner.exists(place.home):
        raise Stop("홈이 이미 있다(덮어쓰지 않는다): %s" % place.home)
    conf = config.load()
    conf["settings.json"] = dict(conf["settings.json"])
    conf["settings.json"]["env"] = dict(conf["settings.json"].get("env") or {}, **config.home_env())

    kit, skipped = studio_at(runner, marketplace_dir) if marketplace_dir else studio(local)
    steps = _steps(place, conf, kit)
    done = []
    for index, (label, step) in enumerate(steps):
        try:
            step()
        except Stop as stop:
            if not done:
                raise
            left = [later for later, _ in steps[index:]]
            undone = ""
            if kit and kit.get("sent") and any(d.startswith("모음 보내기") for d in done):
                try:
                    drop_sent(runner, kit["source"])
                    undone = "\n보낸 모음 폴더는 치웠다: %s" % kit["source"]
                except Stop as failed:
                    undone = "\n보낸 모음 폴더를 치우지 못했다: %s (%s)" % (kit["source"], failed)
            raise Stop("%s\n홈은 지우지 않고 남겨 둔다: %s\n된 것: %s\n안 된 것: %s%s"
                       % (stop, place.home, ", ".join(done), ", ".join(left), undone))
        done.append(label)
    if not kit:
        shown = skipped
    elif marketplace_dir:
        shown = {"marketplace": kit["marketplace"], "plugins": kit["plugins"], "dir": kit["source"],
                 "sent": kit["sent"]}
    else:
        shown = {"marketplace": kit["marketplace"], "plugins": kit["plugins"]}
    return {"folder": place.folder, "home": place.home, "done": done, "studio": shown}
