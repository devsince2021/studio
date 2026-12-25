"""홈의 오래 남는 것 — 대화 기록(projects)·이어 쓰는 기록(file-history·todos·plans)·기록 자리(records)의 오래 남는 기록(에이전트에
늘 더할 환경 env.json, 기록 자리를 빌려 쓴 쪽의 기록) — 을 다른 홈으로 옮겨 담고(copy·backup take),
지문을 낸다(prints). 그때의 상태(등록 sessions·세션 기록 records/<id>.json·살핌 기록 records/watch.json·띄움 스크립트·플러그인 설치·
설정·.claude.json·입력 이력)는 옮기지 않는다 — 새 홈은 open 이 그 자리에 맞게 만든다.

기록 자리의 오래 남는 기록 = records 바로 아래 파일 가운데 이 패키지가 그때의 상태로 쓰는 것(세션 id 꼴 이름의 세션 기록, 살핌 기록
watch.json 과 그 메모 watch-note.json)과 임시 파일(.으로 시작)을 뺀 나머지. 빌려 쓴 쪽의 기록은 열지 않고 파일째 옮긴다(그 꼴은 모른다).

대화 기록은 Claude 가 작업 폴더의 실제 경로를 바꾼 이름의 폴더(<홈>/projects/<열쇠>/)에 둔다. 열쇠 = 경로의 글자마다 영문·숫자는
그대로, 나머지는 '-'(Claude 가 UTF-16 단위로 세므로 BMP 밖 글자는 '--') — 실제 홈의 폴더 이름들(밑줄·점·한글·빈칸이 든 경로)에서
확인했다. 옮겨 담을 때 옛 경로의 열쇠 폴더를 새 경로의 열쇠 폴더 이름으로 바꾼다. 줄 안의 옛 cwd 값은 고치지 않는다.
projects 안 다른 경로 이름의 폴더(같은 홈을 다른 폴더에서 쓴 Claude·탭 닻 자리에서 뜬 흔적)는 대화 기록 파일(*.jsonl)이 들어 있을 때만
옮기고, 빈 것(memory 만 든 것 등)은 두고 간다 — 지문(prints)도 같은 고름으로 낸다.
열쇠가 KEY_MAX 자를 넘으면 멈춘다(Claude 가 긴 경로를 줄이는 규칙은 확인 못 함).
"""
import json
import shlex
import subprocess

from libs.errors import Stop

LASTING = ("projects", "file-history", "todos", "plans", "records")  # records 는 그 안의 오래 남는 기록 파일만(위)
KEY_MAX = 200

# 그 기기에서 도는 도우미(python3 -c): key <홈> <폴더> [<남길 열쇠>] | prints <홈> <폴더> | head <홈> <폴더> <세션 id> <바이트>.
# 인자 끝에 LASTING(JSON). 결과는 JSON 한 줄. key 의 present 는 옮겨 담을 것 — projects 는 폴더마다(남길 열쇠 — 안 주면 그 폴더의
# 열쇠 — 의 폴더와, 대화 기록 파일 *.jsonl 이 든 폴더만), records 는 오래 남는 기록 파일마다(세션 기록·watch.json·임시 파일 빼고 —
# 머리말). prints 도 같은 것만 센다.
HELPER = r'''import hashlib, json, os, re, sys
mode, home, folder = sys.argv[1:4]
lasting = json.loads(sys.argv[-1])
def key(path):
    return "".join(c if (c.isascii() and c.isalnum()) else ("--" if ord(c) > 0xFFFF else "-") for c in path)
SESSION = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.json$")
real = os.path.realpath(folder)
k = key(real)
def talks(path):
    return any(n.endswith(".jsonl") for _, _, ns in os.walk(path) for n in ns)
def chosen(keep):
    out = []
    for e in lasting:
        p = os.path.join(home, e)
        if e == "projects" and os.path.isdir(p) and not os.path.islink(p):
            out += ["projects/" + d for d in sorted(os.listdir(p))
                    if os.path.isdir(os.path.join(p, d)) and (d == keep or talks(os.path.join(p, d)))]
        elif e == "records" and os.path.isdir(p) and not os.path.islink(p):
            out += ["records/" + n for n in sorted(os.listdir(p))
                    if os.path.isfile(os.path.join(p, n)) and not os.path.islink(os.path.join(p, n))
                    and not n.startswith(".") and n not in ("watch.json", "watch-note.json", "tabs-left.json") and not SESSION.match(n)]
        elif os.path.lexists(p):
            out.append(e)
    return out
def sha(path, limit=None):
    h, left = hashlib.sha256(), limit
    with open(path, "rb") as f:
        while left is None or left > 0:
            part = f.read(1 << 20 if left is None else min(1 << 20, left))
            if not part:
                break
            h.update(part)
            if left is not None:
                left -= len(part)
    return h.hexdigest()
if mode == "key":
    keep = sys.argv[4] if len(sys.argv) > 5 else k
    print(json.dumps({"key": k, "real": real, "home": os.path.isdir(home), "present": chosen(keep)}))
elif mode == "prints":
    files = {}
    for top in chosen(k):
        base = os.path.join(home, top)
        paths = [base] if os.path.isfile(base) else [os.path.join(d, n) for d, _, ns in os.walk(base) for n in ns]
        for p in paths:
            if os.path.isfile(p):
                files[os.path.relpath(p, home)] = {"sha256": sha(p), "size": os.path.getsize(p)}
    print(json.dumps({"key": k, "files": files}))
else:
    sid, want = sys.argv[4], int(sys.argv[5])
    mine = os.path.join(home, "projects", k, sid + ".jsonl")
    found = [mine] if os.path.isfile(mine) else sorted(
        os.path.join(home, "projects", d, sid + ".jsonl") for d in (os.listdir(os.path.join(home, "projects"))
        if os.path.isdir(os.path.join(home, "projects")) else []) if os.path.isfile(os.path.join(home, "projects", d, sid + ".jsonl")))
    path = found[0] if found else None
    size = os.path.getsize(path) if path else None
    print(json.dumps({"key": k, "path": path, "size": size,
                      "head_sha256": sha(path, want) if path and size >= want else None}))
'''

# 보내는 쪽: 홈에서 있는 것만 묶는다($1 홈, 나머지 묶을 것). 맥 tar 가 확장 속성 파일(._*)을 끼우지 않게.
PACK = 'h=$1; shift; COPYFILE_DISABLE=1 tar -cf - -C "$h" "$@"'
# 받는 쪽: $1 홈, $2 옛 열쇠, $3 새 열쇠, 나머지 받을 것(projects/<옛 열쇠> 는 projects/<새 열쇠> 자리로). 홈이 있어야 하고 받을 것이
# 이미 있으면 덮지 않는다. 홈 안 임시 폴더(0700)에 풀고 열쇠 폴더 이름을 바꾼 뒤 제자리로 옮긴다. 출력: 받은 파일 수.
RECEIVE = r'''h=$1; a=$2; b=$3; shift 3
[ -d "$h" ] || { echo "받는 홈이 없다: $h" >&2; cat > /dev/null; exit 3; }
for e in "$@"; do [ "$e" = "projects/$a" ] && e="projects/$b"
  if [ -e "$h/$e" ] || [ -L "$h/$e" ]; then echo "받는 홈에 이미 있다(덮지 않는다): $h/$e" >&2; cat > /dev/null; exit 3; fi; done
umask 077
t=$(mktemp -d "$h/.carry.XXXXXX") || { cat > /dev/null; exit 1; }
if ! tar -xf - -C "$t"; then rm -r "$t"; exit 1; fi
if [ "$a" != "$b" ] && [ -d "$t/projects/$a" ]; then
  if [ -e "$t/projects/$b" ]; then echo "옮겨 담을 폴더가 이미 있다: projects/$b" >&2; rm -r "$t"; exit 3; fi
  mv "$t/projects/$a" "$t/projects/$b" || { rm -r "$t"; exit 1; }
fi
n=$(find "$t" -type f | wc -l | tr -d ' ')
for e in "$@"; do
  [ "$e" = "projects/$a" ] && e="projects/$b"
  [ -e "$t/$e" ] || continue
  mkdir -p "$(dirname "$h/$e")" && mv "$t/$e" "$h/$e" || { echo "제자리로 옮기지 못했다: $e" >&2; rm -r "$t"; exit 1; }
done
rm -r "$t"
echo "$n"
'''


def helper(runner, mode, home, folder, *extra):
    out = runner.ok(["python3", "-c", HELPER, mode, home, folder] + [str(x) for x in extra] + [json.dumps(LASTING)])
    try:
        return json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise Stop("홈 도우미의 출력이 JSON 이 아니다(%s)" % mode)


def key_of(runner, home, folder):
    """그 기기에서 그 폴더의 실제 경로로 낸 열쇠와 홈의 상태 {"key", "real", "home", "present"}."""
    got = helper(runner, "key", home, folder)
    if len(got["key"]) > KEY_MAX:
        raise Stop("작업 경로가 길어(%d자) 대화 기록 폴더 이름 규칙을 확인하지 못했다 — 옮기지 않는다: %s" % (len(got["key"]), got["real"]))
    return got


def prints(runner, home, folder):
    return helper(runner, "prints", home, folder)


def head(runner, home, folder, session_id, size):
    return helper(runner, "head", home, folder, session_id, size)


def carry(src, src_home, src_key, dst, dst_home, dst_key):
    """src 의 홈에서 LASTING 가운데 있는 것을 dst 의 홈으로 옮겨 담는다(projects/<src_key> → projects/<dst_key>, projects 의 다른
    폴더는 대화 기록 파일이 들어 있을 때만). 받는 홈에 이미 있으면 아무것도 받지 않고 멈춘다. (옮긴 것 — LASTING 의 이름 차례, 받은
    파일 수)."""
    seen = helper(src, "key", src_home, src_home, src_key)
    if not seen["home"]:
        raise Stop("옮길 홈이 없다: %s" % src_home)
    present = seen["present"]
    if not present:
        return [], 0
    tops = []
    for entry in present:
        top = "projects" if entry.startswith("projects/") else entry
        if top not in tops:
            tops.append(top)
    line = lambda argv: " ".join(shlex.quote(a) for a in argv)
    pack = src.prefix + [line(["sh", "-c", PACK, "sh", src_home] + present)]
    receive = dst.prefix + [line(["sh", "-c", RECEIVE, "sh", dst_home, src_key, dst_key] + present)]
    try:
        sender = subprocess.Popen(pack, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        taker = subprocess.Popen(receive, stdin=sender.stdout, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except OSError as error:
        raise Stop("옮겨 담기를 띄우지 못했다: %s" % error)
    sender.stdout.close()
    out, err = taker.communicate()
    sent_err = sender.stderr.read()
    sender.stderr.close()
    sender.wait()
    if sender.returncode != 0 or taker.returncode != 0:
        raise Stop("홈을 옮겨 담지 못했다(보냄 %d, 받음 %d): %s" % (
            sender.returncode, taker.returncode, (err or sent_err).decode("utf-8", "replace").strip()))
    try:
        count = int(out.decode("ascii", "replace").strip().splitlines()[-1])
    except (ValueError, IndexError):
        count = None
    return tops, count
