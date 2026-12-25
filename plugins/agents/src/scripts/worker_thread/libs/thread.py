"""작업 쓰레드 띄우기·이어 띄우기·말 보내기·내리기·탭 닫기. 건네받은 재료만으로 돈다.

다른 패키지를 부르지 않고, 홈의 등록 파일도 읽지 않는다. 정말 떴는지·끝났는지 보는 것은 부르는 쪽이다.

탭에는 claude 를 바로 넣지 않고 **띄움 스크립트**(launch.sh)를 넣는다. 띄움 스크립트는 토큰이 오면 Claude 를 띄우고,
Claude 가 끝나도 스스로 끝나지 않고 다음 토큰을 기다렸다가 같은 탭에서 `claude --resume <세션 id>` 로 이어 띄운다.
자리(띄움 자리)는 세션마다 하나: <홈>/worker-thread/<세션 id>/
    launch.sh  띄움 스크립트(폴더·홈·이름·세션 id 를 안다)
    version    그 띄움 스크립트의 판(놓을 때 적는다 — 띄움 스크립트 틀 글의 해시). 기다리던 띄움 스크립트의 판이 지금 코드의
               판과 다르거나 표시가 없으면(옛 판) resume 은 그 탭을 다시 쓰지 않고 닫은 뒤 새 탭에서 잇는다 — 돌고 있는
               스크립트는 파일을 다시 써도 바뀌지 않고, 탭에 글을 쳐 넣어 갈아타지 않으므로 탭을 바꾼다.
    pid       띄움 스크립트의 pid(스스로 적는다)
    phase      waiting(토큰을 기다림) · running(Claude 가 돎)
    ended      탭이 살아 있는 채 끝난 Claude 의 종료 코드(다음에 띄울 때 지운다). 탭을 잃고 끝났거나 tty 없이 시작했으면 없다
    token      건넨 토큰(0600, 같은 자리의 임시 파일에 쓴 뒤 이름 바꾸기로 놓는다 — 띄움 스크립트가 읽자마자 지운다)
    prompt     이번에 띄울 때 넣을 첫 지시(있을 때만, 읽자마자 지운다)
    env        이번에 띄울 때 Claude 에 더할 환경(--env 이름=값, 한 줄에 하나 — 있을 때만, 읽자마자 지운다). 뜻은 모른다 —
               부르는 쪽이 건넨 것을 그대로 넘긴다(값은 비밀이 아닌 것만 — 토큰은 따로 token 으로)
    model      이번에 띄울 모델(띄울 때마다 건넨다, 읽자마자 지운다) — claude 실행 줄에 늘 --model 로 박는다.
               없으면 띄우지 않고 토큰을 버린 뒤 다음 토큰을 기다린다. fable 을 담은 값은 놓기 전에 거절한다.
띄움 스크립트가 살아 있는지는 pid 의 프로세스가 있고 그 명령 줄에 <자리>/launch.sh 가 들어 있는지로 본다(pid 재사용 거름).

탭은 **닻**(--anchor) 아래에 연다 — 프리셋의 open 이 {anchor} 를 쓸 때(orca: Orca 사이드바에 보이는 워크트리 꼭대기).
탭의 셸은 닻에서 시작하고, 띄움 스크립트가 폴더(--folder)로 들어가 Claude 를 띄운다. 닻 고르기는 부르는 쪽이
`anchor` 명령으로 묻는다(후보를 차례로, 보이는 첫 것). 연 뒤에는 프리셋의 attached 로 그 탭이 보이는 자리에
걸렸는지 보고(orphaned 가 아니고 걸린 자리가 보이는 목록에 있음), 아니면 이번에 연 탭을 닫고 멈춘다 —
토큰은 걸린 것을 확인한 뒤에 놓는다.
"""
import hashlib
import json
import os
import re
import time
import uuid

from libs import tuning
from worker_thread.libs import presets
from libs.errors import Stop
from worker_thread.libs.runner import line

LAUNCH_DIR = "worker-thread"  # <홈>/worker-thread/<세션 id>/
# 기다림 한계·살핌 간격은 조절 값(플러그인 src/.env.production, 환경 변수가 이긴다 — 공용 libs/tuning.py):
#   AGENTS_WORKER_THREAD_POLL_SECONDS            띄움 스크립트가 토큰 파일을 살피는 간격
#   AGENTS_WORKER_THREAD_ATTACH_[STEP_]SECONDS   연 탭이 터미널 목록에 나타나길 기다림
#   AGENTS_WORKER_THREAD_TAKE_[STEP_]SECONDS     기다리는 띄움 스크립트가 건넨 토큰을 집어 가길 기다림
#   AGENTS_WORKER_THREAD_END_[STEP_]SECONDS      탭 닫기 전 띄움 스크립트가 끝나길 기다림
#   AGENTS_WORKER_THREAD_TERMINATE_[STEP_]SECONDS stop 이 SIGTERM 뒤 Claude 가 끝나길 기다림

# 띄움 스크립트. 값은 설치할 때 shlex.quote 로 박아 넣는다.
# - INT 는 ':' 로 받아 넘긴다(무시가 아니라 처리라서 claude 에게는 기본 동작으로 넘어간다). 탭이 닫히면 HUP 으로 끝난다.
# - claude 를 띄울 때만 셸의 작업 제어(set -m)를 켠다: claude 가 제 프로세스 묶음의 우두머리가 되어 탭의 앞단
#   묶음(TPGID)을 받고, 끝나면 셸이 앞단을 되찾는다(Orca 는 탭 앞단 프로세스로 에이전트를 알아보는 것으로 보인다 —
#   추정). Ctrl-C·창 크기 바뀜은 앞단인 claude 에 간다. 기다리는 동안은 끈다 — 켜 두면 기다림의 sleep 도
#   하나씩 앞단을 받아, 탭이 닫힐 때 띄움 스크립트가 HUP 을 못 받고 남을 수 있다.
# - 기다리는 동안 자기 자리의 launch.sh 가 없어지면(자리 폴더가 통째로 지워짐 — 시험 임시 폴더 등) 스스로 끝난다.
#   토큰 파일은 영영 오지 않으므로 그대로 두면 끝없이 돈다. Claude 가 도는 동안 지워졌으면 Claude 가 끝난 뒤
#   기다림으로 돌아와 같은 길로 끝난다.
# - 한 자리에 띄움 스크립트는 하나 — 주인은 이번 놓기의 표(nonce): 놓을 때 owner 파일에 적고 탭의 한 줄에 인자로 준다
#   (sh launch.sh <표>). 시작할 때·기다리는 고리마다·토큰을 본 뒤 owner 가 제 표가 아니면 끝난다 — 멎은 터미널(Orca)에 연 탭이
#   늦게 깨어나 옛 표로 돌면, 그사이 다시 놓고 다른 터미널(detached)로 연 띄움 스크립트가 이긴다(늦게 뜬 쪽이 pid 를 빼앗지
#   못한다 — 같은 세션 id 로 Claude 둘이 되지 않게). 같은 표로 둘이 돌면(같은 한 줄을 두 번) pid 파일의 산 것이 이기고 늦은 쪽이
#   끝난다. 기다리는 동안 pid 파일이 제 것이 아니게 되어도 끝난다.
LAUNCHER = r'''# worker-thread 띄움 스크립트 — 토큰이 오면 Claude 를 띄우고, 끝나면 다음 토큰을 기다린다.
dir=%(dir)s
folder=%(folder)s
home=%(home)s
name=%(name)s
sid=%(sid)s
mode=%(mode)s
own=$1
trap ':' INT
# 화면 글은 서브셸에서 — 탭을 잃어 쓰기에 실패한 글이 이 셸의 출력 버퍼에 남으면 다음 파일 쓰기(phase)에 섞여 들어간다
say() { ( printf '%%s\n' "$1" ) 2>/dev/null; }
# 시작할 때 있던 탭(tty)을 잃었나 — 탭 없는 자리에서 다음 Claude 를 띄우지 않게 끝낸다(다음 이어 띄우기는 새 탭)
lost() { [ -n "$t" ] && [ ! -t 0 ]; }
leave() { rm -f "$dir/pid" "$dir/phase" "$dir/tty"; exit 0; }
mine() { [ -n "$own" ] && [ "$(cat "$dir/owner" 2>/dev/null)" = "$own" ]; }
mine || { say "[worker-thread] 이 띄움 스크립트는 이번 주인이 아니다(다시 놓였다) — 끝낸다"; exit 0; }
old=$(cat "$dir/pid" 2>/dev/null)
case "$old" in
  ""|*[!0123456789]*) ;;
  *) if [ "$old" != "$$" ] && ps -ww -o command= -p "$old" 2>/dev/null | grep -qF "$dir/launch.sh $own"; then
       say "[worker-thread] 같은 자리의 띄움 스크립트(pid $old)가 이미 돈다 — 끝낸다"; exit 0
     fi;;
esac
echo $$ > "$dir/pid"
t=$(tty 2>/dev/null) || t=
if [ -n "$t" ]; then echo "$t" > "$dir/tty"; else rm -f "$dir/tty"; fi
cd "$folder" || { rm -f "$dir/token" "$dir/prompt" "$dir/model" "$dir/env" "$dir/pid" "$dir/phase"; say "[worker-thread] 폴더로 갈 수 없다: $folder"; exit 1; }
while :; do
  echo waiting > "$dir/phase"
  while [ ! -f "$dir/token" ]; do
    [ -f "$dir/launch.sh" ] || { say "[worker-thread] 띄움 자리가 없어졌다 — 끝낸다: $dir"; exit 0; }
    mine && [ "$(cat "$dir/pid" 2>/dev/null)" = "$$" ] || { say "[worker-thread] 다른 띄움 스크립트가 이 자리를 맡았다 — 끝낸다"; exit 0; }
    lost && leave
    sleep %(poll)s
  done
  mine && [ "$(cat "$dir/pid" 2>/dev/null)" = "$$" ] || { say "[worker-thread] 다른 띄움 스크립트가 이 자리를 맡았다 — 끝낸다"; exit 0; }
  rm -f "$dir/ended"
  echo running > "$dir/phase"
  model=$(cat "$dir/model" 2>/dev/null); rm -f "$dir/model"
  if [ -z "$model" ]; then
    rm -f "$dir/token" "$dir/prompt" "$dir/env"
    say "[worker-thread] 모델 값이 없어 띄우지 않는다 — 다음 토큰을 기다린다"
    continue
  fi
  set -- --dangerously-skip-permissions --permission-mode bypassPermissions --name "$name" --model "$model"
  if [ "$mode" = new ]; then set -- "$@" --session-id "$sid"; else set -- "$@" --resume "$sid"; fi
  if [ -f "$dir/prompt" ]; then p=$(cat "$dir/prompt"); rm -f "$dir/prompt"; set -- "$@" "$p"; fi
  set -- claude "$@"
  if [ -f "$dir/env" ]; then while IFS= read -r kv; do set -- "$kv" "$@"; done < "$dir/env"; rm -f "$dir/env"; fi
  set -m
  CLAUDE_CONFIG_DIR="$home" CLAUDE_CODE_OAUTH_TOKEN="$(cat "$dir/token"; rm -f "$dir/token")" env "$@"
  code=$?
  set +m
  [ -z "$t" ] || lost || echo "$code" > "$dir/ended"
  mode=resume
  say "" && say "[worker-thread] Claude 끝남(종료 코드 $code) — 이어 띄울 토큰을 기다린다" || { [ -z "$t" ] || leave; }
done
'''

# 띄움 스크립트의 판: 틀 글(값을 박기 전)의 해시 — 틀을 고치면 바뀐다(살핌 간격처럼 박아 넣는 값은 들지 않는다).
LAUNCHER_VERSION = hashlib.sha256(LAUNCHER.encode("utf-8")).hexdigest()[:12]

# 띄움 자리를 만들고(0700) 이번 주인 표($3)를 적고 표준 입력의 띄움 스크립트를 놓고 그 판($2)을 적는다. 죽은 띄움 스크립트가
# 남긴 pid·phase 는 지운다. 주인 표를 먼저 — 옛 표로 늦게 뜬 띄움 스크립트가 새 스크립트를 보는 때엔 이미 주인이 아니게.
INSTALL = ('umask 077; mkdir -p "$1" && chmod 700 "$1" && rm -f "$1/pid" "$1/phase" "$1/ended" && '
           'printf "%s\\n" "$3" > "$1/owner" && cat > "$1/launch.sh" && printf "%s\\n" "$2" > "$1/version"')
# 놓여 있는 띄움 스크립트의 판(없으면 빈 줄).
VERSION = 'cat "$1/version" 2>/dev/null; exit 0'
# 표준 입력의 값을 같은 자리의 임시 파일(0600)에 쓰고 이름 바꾸기로 놓는다. $2 는 놓을 이름.
PLACE = ('umask 077; t=$(mktemp "$1/.$2.XXXXXX") || exit 1; '
         'cat > "$t" || { rm -f "$t"; exit 1; }; mv "$t" "$1/$2" || { rm -f "$t"; exit 1; }')
# 띄움 스크립트 살피기: absent, 또는 "<waiting|running> <pid>". phase 는 마지막 줄만 본다(옛 판이 화면 글 뒤에 상태를 남긴다).
# 비었으면 쓰는 중으로 보고 running. 모르는 값이면 띄움 스크립트의 자식으로 가른다 — 쉬는 sleep 말고 도는 것이 있으면 running.
PROBE = r'''d=$1
[ -f "$d/pid" ] || { echo absent; exit 0; }
pid=$(cat "$d/pid")
case "$pid" in ""|*[!0123456789]*) echo absent; exit 0;; esac
cmd=$(ps -ww -o command= -p "$pid" 2>/dev/null) || { echo absent; exit 0; }
case "$cmd" in *"$d/launch.sh"*) ;; *) echo absent; exit 0;; esac
phase=$(tail -n 1 "$d/phase" 2>/dev/null)
case "$phase" in
  waiting|running) ;;
  "") phase=running;;
  *) phase=waiting
     for kid in $(ps -ax -o ppid=,pid= | awk -v p="$pid" '$1 == p { print $2 }'); do
       name=$(ps -o comm= -p "$kid" 2>/dev/null)
       case "$name" in ""|sleep|*/sleep) ;; *) phase=running;; esac
     done;;
esac
echo "$phase $pid"'''
# 건넨 토큰 파일이 집혀 가길 기다린다: taken 또는 left.
TAKEN = r'''i=0
while [ -f "$1/token" ]; do
  i=$((i+1)); [ "$i" -ge "$2" ] && { echo left; exit 0; }
  sleep "$3"
done
echo taken'''
# 띄움 스크립트를 끝낸다(SIGTERM) — 끝날 때까지 기다린다: ended 또는 alive. 좀비(Z)는 끝난 것으로 본다.
END_LAUNCHER = r'''pid=$1; tries=$2; step=$3
alive() { s=$(ps -o stat= -p "$1" 2>/dev/null) || return 1; case "$s" in Z*) return 1;; esac; return 0; }
kill -TERM "$pid" 2>/dev/null || { echo ended; exit 0; }
i=0
while alive "$pid"; do
  i=$((i+1)); [ "$i" -ge "$tries" ] && { echo alive; exit 0; }
  sleep "$step"
done
echo ended'''
# 띄움 자리 걷기(우리가 둔 파일만 지우고 빈 폴더만 걷는다).
CLEAR = ('cd "$1" 2>/dev/null || exit 0; rm -f launch.sh version owner pid phase ended tty token prompt model env .token.* .prompt.* .model.* .env.*; '
         'cd / && rmdir "$1" 2>/dev/null; rmdir "$(dirname "$1")" 2>/dev/null; exit 0')
WITHDRAW = 'rm -f "$1/token" "$1/prompt" "$1/model" "$1/env" "$1"/.token.* "$1"/.prompt.* "$1"/.model.* "$1"/.env.*'

# 받은 편지함 소켓에 줄 단위 JSON 한 줄(표준 입력)을 쓰고, 받는 쪽이 돌려준 것을 그대로 낸다.
SOCKET_SEND = r'''import socket, sys
data = sys.stdin.buffer.read()
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.settimeout(5)
s.connect(sys.argv[1])
s.sendall(data)
s.shutdown(socket.SHUT_WR)
got = b""
try:
    while True:
        part = s.recv(4096)
        if not part:
            break
        got += part
except socket.timeout:
    pass
s.close()
sys.stdout.write(got.decode("utf-8", "replace"))
'''

# 프로세스를 곱게 끝낸다(SIGTERM). 끝날 때까지 기다리되, 기다림이 다하면 멈춘다 — 넷째 인자가 kill 일 때만(부르는 쪽이 청한 때 —
# 내렸다 다시 띄우는 길) 그 뒤 직계 자식(백그라운드 셸 등 — Claude 가 끝나며 거두던 것)에 SIGTERM, Claude 에 SIGKILL 을 보내고 같은 만큼
# 더 기다린다(killed). 까닭: SIGTERM 을 받고도 30초 안에 끝나지 않은 Claude 가 내려간 채 남아 새 세션이 뜨지 않았다(2026-12-07).
TERMINATE = r'''pid=$1; tries=$2; step=$3; hard=$4
kill -0 "$pid" 2>/dev/null || { echo gone; exit 0; }
kill -TERM "$pid" || exit 1
i=0
while kill -0 "$pid" 2>/dev/null; do
  i=$((i+1))
  if [ "$i" -ge "$tries" ]; then
    [ "$hard" = kill ] || { echo alive; exit 0; }
    pkill -TERM -P "$pid" 2>/dev/null
    kill -KILL "$pid" 2>/dev/null
    j=0
    while kill -0 "$pid" 2>/dev/null; do
      j=$((j+1)); [ "$j" -ge "$tries" ] && { echo alive; exit 0; }
      sleep "$step"
    done
    echo killed; exit 0
  fi
  sleep "$step"
done
echo ended'''
# 탭에 셸만 남았나 — 터미널과 무관하게 OS 로 본다: 그 tty 에 붙은 프로세스(좀비 빼고)가 모두 맨 셸이면 셸만 남은 것.
# 첫 줄: gone(그 tty 장치가 없다 — 탭이 없어졌다) 또는 tty, 그 뒤 줄마다 "<stat> <pid> <ppid> <명령 줄>".
TTY_PS = r'''t=$1
[ -c "$t" ] || { echo gone; exit 0; }
echo tty
ps -ww -o stat=,pid=,ppid=,args= -t "${t#/dev/}" 2>/dev/null
exit 0'''
TTY_OF_PID = 'ps -o tty= -p "$1" 2>/dev/null; exit 0'  # 그 프로세스의 제어 터미널(없으면 ? 꼴)
READ_ENDED = 'cat "$1/ended" 2>/dev/null; exit 0'  # 탭이 살아 있는 채 끝난 Claude 의 종료 코드
READ_TTY = 'cat "$1/tty" 2>/dev/null; exit 0'  # 띄움 스크립트가 적은 제 탭의 tty
# 맨 셸로 치는 명령 이름(앞의 '-' 는 로그인 셸 표시). 뒤 낱말이 모두 '-' 로 시작해야 맨 셸이다(스크립트를 돌리는 sh 는 아니다).
# login 은 셸을 감싸 띄우는 것이라 뒤 낱말을 보지 않는다.
SHELLS = ("sh", "bash", "zsh", "dash", "fish", "ksh", "mksh", "tcsh", "csh")
WRAPPERS = ("login",)
KEPT_BUSY = "탭 %s 에 아직 도는 것이 있어 닫지 않았다(%s) — 끝난 뒤 손으로 닫는다"
KEPT_UNKNOWN = "탭 %s 은 셸만 남았는지 확인할 수 없어 닫지 않았다(%s) — 셸만 남았으면 닫아도 된다"
MANY_PANES = "판이 여럿이다"
NOT_LISTED = "터미널이 아직 탭 목록을 내지 않는다"
NO_WAY = "이 터미널은 셸만 남았는지 물을 길이 없다"
UNRECORDED = "옛 탭(tty %s)은 탭 기록이 없어(손으로 연 탭) 닫지 않았다 — 셸만 남았으면 닫아도 된다"
UNCONFIRMED = ("탭 %s 닫기 명령은 성공했지만 탭까지 닫았다는 답이 없다(%s) — 프로세스만 끝났을 수 있다, 탭이 남았으면 "
               "손으로 닫는다")
ENV_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def _abs(label, path):
    if not path or not path.startswith("/"):
        raise Stop("%s 는 절대 경로여야 한다: %r" % (label, path))
    return path.rstrip("/") or "/"


def check_model(model):
    """띄울 모델 값. 비었거나 fable 을 담으면(대소문자 무시) 멈춘다 — 그 밖(opus·sonnet·haiku·전체 모델 id)은 통과."""
    value = (model or "").strip()
    if not value or "\n" in value:
        raise Stop("--model 이 비었거나 한 줄이 아니다 — 작업 쓰레드는 늘 모델을 박아 띄운다")
    if re.search("fable", value, re.I):
        raise Stop("모델 %r 거절 — fable은 띄우지 않는다 — 설정의 model을 고쳐라" % value)
    return value


def check_env(pairs):
    """--env 이름=값 들 → 띄움 자리 env 파일 글(한 줄에 하나). 이름은 셸 변수 꼴, 값은 한 줄 — 아니면 멈춘다(무엇도 하기 전에)."""
    lines = []
    for pair in pairs or ():
        name, sep, value = pair.partition("=")
        if not sep or not ENV_NAME.match(name) or "\n" in value or "\r" in value:
            raise Stop("--env 는 '이름=한 줄 값' 꼴이다(이름은 영문·숫자·_ , 숫자로 시작하지 않음): %r" % pair)
        lines.append("%s=%s" % (name, value))
    return "".join(line + "\n" for line in lines)


def _session_id(session_id):
    value = (session_id or "").lower()
    if not UUID.match(value):
        raise Stop("--session-id 는 UUID 꼴이어야 한다: %r" % session_id)
    return value


def launch_dir(home, session_id):
    return os.path.join(home, LAUNCH_DIR, session_id)


def launcher_script(launch, folder, home, name, session_id, mode):
    values = {"dir": launch, "folder": folder, "home": home, "name": name, "sid": session_id, "mode": mode}
    quoted = dict((key, line([value])) for key, value in values.items())
    quoted["poll"] = "%g" % tuning.seconds("AGENTS_WORKER_THREAD_POLL_SECONDS")
    return LAUNCHER % quoted


def tab_command(launch, nonce):
    """터미널 안에서 돌 한 줄 — 띄움 스크립트를 이번 주인 표(nonce)와 함께 sh 로 돌린다(토큰은 글자로 담지 않는다)."""
    return line(["sh", os.path.join(launch, "launch.sh"), nonce])


def probe(runner, launch):
    """띄움 스크립트: ("absent", None) 또는 (waiting·running, pid)."""
    code, out, err = runner.run(["sh", "-c", PROBE, "sh", launch])
    if code != 0:
        raise Stop("띄움 스크립트를 살피지 못했다: %s" % err.strip())
    words = out.split()
    if not words or words[0] == "absent":
        return "absent", None
    if len(words) != 2 or not words[1].isdigit():
        raise Stop("띄움 스크립트 살피기 출력이 이상하다: %r" % out.strip())
    return words[0], int(words[1])


class Launch(object):
    """한 세션의 띄움 자리와 재료."""

    def __init__(self, runner, folder, home, name, session_id, model, env=None):
        self.runner = runner
        self.model = check_model(model)
        self.env = check_env(env)
        self.folder, self.home = _abs("--folder", folder), _abs("--home", home)
        if not name:
            raise Stop("--name 이 비었다")
        self.name = name
        self.session_id = _session_id(session_id)
        self.dir = launch_dir(self.home, self.session_id)
        self.nonce = None

    def install(self, mode):
        """띄움 스크립트를 놓는다 — 놓을 때마다 새 주인 표(nonce). 그 뒤 open_tab 의 한 줄이 그 표를 준다."""
        self.nonce = uuid.uuid4().hex
        code, _, err = self.runner.run(["sh", "-c", INSTALL, "sh", self.dir, LAUNCHER_VERSION, self.nonce],
                                       stdin=launcher_script(self.dir, self.folder, self.home, self.name,
                                                             self.session_id, mode))
        if code != 0:
            raise Stop("띄움 스크립트를 놓지 못했다: %s" % err.strip())

    def deliver(self, token, prompt):
        """모델과 첫 지시(있으면)를 먼저, 토큰을 나중에 놓는다 — 띄움 스크립트는 토큰을 보고 움직인다."""
        code, _, err = self.runner.run(["sh", "-c", PLACE, "sh", self.dir, "model"], stdin=self.model)
        if code != 0:
            self.withdraw()
            raise Stop("모델 값을 놓지 못했다: %s" % err.strip())
        if prompt:
            code, _, err = self.runner.run(["sh", "-c", PLACE, "sh", self.dir, "prompt"], stdin=prompt)
            if code != 0:
                raise Stop("첫 지시를 놓지 못했다: %s" % err.strip())
        else:
            self.runner.run(["rm", "-f", os.path.join(self.dir, "prompt")])
        if self.env:
            code, _, err = self.runner.run(["sh", "-c", PLACE, "sh", self.dir, "env"], stdin=self.env)
            if code != 0:
                self.withdraw()
                raise Stop("환경(--env)을 놓지 못했다: %s" % err.strip())
        else:
            self.runner.run(["rm", "-f", os.path.join(self.dir, "env")])
        code, _, err = self.runner.run(["sh", "-c", PLACE, "sh", self.dir, "token"], stdin=token + "\n")
        if code != 0:
            self.withdraw()
            raise Stop("토큰을 띄움 자리에 두지 못했다: %s" % err.strip())

    def withdraw(self):
        self.runner.run(["sh", "-c", WITHDRAW, "sh", self.dir])

    def clear(self):
        self.runner.run(["sh", "-c", CLEAR, "sh", self.dir])

    def open_tab(self, terminal, preset, anchor):
        argv = presets.fill(preset["open"], folder=self.folder, anchor=anchor or "", title=self.name,
                            command=tab_command(self.dir, self.nonce))
        code, out, err = presets.run(self.runner, argv)
        if code != 0:
            kind = presets.Down if presets.is_down(preset, code, out, err) else Stop
            raise kind("%s 로 띄우지 못했다(종료 코드 %d): %s" % (terminal, code, (err.strip() or out.strip())[:500]))
        return presets.handle_of(preset, out)

    def installed_version(self):
        """놓여 있는 띄움 스크립트의 판(없으면 빈 글 — 판 표시 전의 옛 띄움 자리)."""
        _, out, _ = self.runner.run(["sh", "-c", VERSION, "sh", self.dir])
        return out.strip()

    def answer(self, tab, terminal, handle, anchor=None, worktree=None, replaced=None, reason=None, old_tab=None,
               notices=None, tab_id=None):
        return {"launched": True, "tab": tab, "terminal": terminal, "handle": handle, "folder": self.folder,
                "home": self.home, "name": self.name, "session_id": self.session_id, "model": self.model,
                "launcher": self.dir, "anchor": anchor, "worktree": worktree, "replaced": replaced,
                "replaced_reason": reason, "old_tab": old_tab, "tab_id": tab_id, "notices": list(notices or [])}


def _check_token(token):
    if not token:
        raise Stop("토큰이 표준 입력으로 오지 않았다")


def _preset_ready(runner, terminal, anchor):
    """(이름, 프리셋, 닻, 알림) — 탭을 열 프리셋(presets.pick: 죽은 터미널이면 그 fallback, back 이 살았으면 그쪽).
    도구가 없거나, 프리셋이 닻을 쓰는데 닻이 없으면 아무것도 하기 전에 멈춘다."""
    terminal, preset, notes = presets.pick(runner, terminal)
    if not presets.has_tool(runner, preset):
        raise Stop("이 기기에는 %s 가 없다(터미널 프리셋 %s 로 띄울 수 없다)" % (preset["tool"], terminal))
    if presets.needs_anchor(preset):
        if not anchor:
            raise Stop("터미널 프리셋 %s 는 탭을 걸 자리(--anchor)가 있어야 연다 — 부르는 쪽이 anchor 로 고른다"
                       % terminal)
        anchor = _abs("--anchor", anchor)
    else:
        anchor = None  # 닻을 쓰지 않는 프리셋(넘어간 detached 등)은 닻을 기록하지 않는다
    return terminal, preset, anchor, notes


def _shown(runner, preset, handle):
    """탭이 보이는 자리에 걸렸는가: None(터미널 목록에 그 손잡이가 없다) 또는 (보이는가, 걸린 자리, 탭 id 또는 None).
    보인다 = orphaned 가 아니고, 프리셋에 anchor 가 있으면 걸린 자리가 그 보이는 자리 목록에도 있을 것.
    (Orca 는 바깥 작업 경로 보이기가 hide 인 저장소의 git 작업 경로에 건 탭을 orphaned 가 아닌 채로 그 경로에
    걸어 두지만 사이드바에는 올리지 않는다 — 실제 확인.)"""
    seen = presets.attachment(runner, preset, handle)
    if seen is None:
        return None
    if seen["orphaned"]:
        return False, seen["worktree"], seen["tab"]
    if preset.get("anchor"):
        where = seen["worktree"]
        return where is not None and os.path.normpath(where) in presets.visible(runner, preset), where, seen["tab"]
    return True, seen["worktree"], seen["tab"]


def _attached(runner, preset, handle):
    """연 탭의 (걸린 자리, 탭 id). 프리셋에 attached 가 없으면 (None, None). 보이는 자리에 걸리지 않았거나 목록에 없으면 멈춘다."""
    if not preset.get("attached"):
        return None, None
    tries = tuning.tries("AGENTS_WORKER_THREAD_ATTACH_SECONDS", "AGENTS_WORKER_THREAD_ATTACH_STEP_SECONDS")
    for i in range(tries):
        seen = _shown(runner, preset, handle)
        if seen is not None:
            break
        if i + 1 < tries:
            time.sleep(tuning.seconds("AGENTS_WORKER_THREAD_ATTACH_STEP_SECONDS"))
    if seen is None:
        raise Stop("연 탭(%s)을 터미널 목록에서 %g초 안에 찾지 못했다 — 걸렸는지 모른다"
                   % (handle, tuning.seconds("AGENTS_WORKER_THREAD_ATTACH_SECONDS")))
    shown, where, tab_id = seen
    if not shown:
        raise Stop("연 탭(%s)이 사이드바에 보이는 워크트리에 걸리지 않았다(%s)"
                   % (handle, "orphaned" if where is None else "걸린 자리 %s 가 보이는 목록에 없다" % where))
    return where, tab_id


def _new_tab(launch, terminal, preset, anchor, mode, token, prompt):
    """띄움 스크립트를 놓고 → 탭을 열고 → 걸렸는지 보고 → 그때 모델·첫 지시·토큰을 놓는다. (이름, 손잡이, 걸린 자리, 닻, 알림, 탭 id) —
    넘어갔으면 이름은 fallback, 닻은 None.
    탭을 연 뒤에 실패하면 이번에 연 탭을 닫고(띄움 스크립트·자리도) 멈춘다.
    열기나 걸림 보기에서 터미널이 멎었으면(presets.Down — 시간 한계·멎음 글) 프리셋의 fallback 으로 다시 연다: 자리를 걷고 다시 놓은
    뒤 연다. 멎은 터미널의 탭이 늦게 떠도 그 띄움 스크립트는 자리를 맡은 다른 것을 보고 스스로 끝난다(LAUNCHER)."""
    launch.install(mode)
    notes, handle, worktree, tab_id, down = [], None, None, None, None
    try:
        handle = launch.open_tab(terminal, preset, anchor)
    except presets.Down as error:
        down = error
    except Stop:
        launch.clear()  # 탭이 읽지 못했으면 남은 띄움 스크립트를 치운다
        raise
    try:
        if down is None:
            try:
                worktree, tab_id = _attached(launch.runner, preset, handle)
            except presets.Down as error:
                down = error  # 연 탭이 걸렸는지 볼 수 없다 — 그 탭은 버린다(늦게 깨어나도 띄움 스크립트가 스스로 끝난다)
        if down is not None:
            launch.clear()
            if not presets.can_fall(preset):
                raise down
            terminal, preset, notes = presets.fall(launch.runner, terminal, preset, "멎었다(%s)" % str(down)[:200])
            if handle:
                notes.append("멎은 터미널에 연 탭(%s)은 닫지 못했을 수 있다 — 남았으면 손으로 닫는다" % handle)
            anchor, handle = None, None
            launch.install(mode)
            try:
                handle = launch.open_tab(terminal, preset, anchor)
            except Stop:
                launch.clear()
                raise
            worktree, tab_id = _attached(launch.runner, preset, handle)
        launch.deliver(token, prompt)
    except Stop as stop_:
        if handle is None or (down is not None and stop_ is down):
            raise
        try:
            closed = close(launch.runner, launch.home, launch.session_id, terminal, handle, check=False)  # 이번에 연 탭
            note = ("이번에 연 탭(%s)을 닫았다" % handle if not closed["notices"]
                    else "이번에 연 탭(%s)을 닫지 못했다: %s" % (handle, " / ".join(closed["notices"])))
        except Stop as failed:
            note = "이번에 연 탭(%s)을 닫지 못했다: %s" % (handle, failed)
        raise Stop("%s — %s" % (stop_, note))
    return terminal, handle, worktree, anchor, notes + presets.notice(preset, handle), tab_id


def start(runner, folder, home, name, prompt, token, terminal, session_id, model, anchor=None, handle=None, env=None):
    """새 탭에 띄움 스크립트를 넣고 새 대화(--session-id)로 띄운다. handle 은 쓰지 않는다(resume 몫)."""
    launch = Launch(runner, folder, home, name, session_id, model, env)
    _check_token(token)
    terminal, preset, anchor, notices = _preset_ready(runner, terminal, anchor)
    phase, pid = probe(runner, launch.dir)
    if phase != "absent":
        raise Stop("이 세션의 띄움 스크립트가 이미 있다(pid %d, %s) — 이어 띄우려면 resume" % (pid, phase))
    terminal, handle, worktree, anchor, more, tab_id = _new_tab(launch, terminal, preset, anchor, "new", token, prompt)
    return launch.answer("new", terminal, handle, anchor, worktree, notices=notices + more, tab_id=tab_id)


def resume(runner, folder, home, name, prompt, token, terminal, session_id, model, anchor=None, handle=None, env=None,
           old_tty=None, old_tab_id=None):
    """같은 대화(--resume)로 이어 띄운다. 기다리는 띄움 스크립트가 있으면 그 탭에 토큰을 넘기고, 없으면 새 탭.
    handle(기록에 있는 옛 탭의 손잡이)을 주면 그 탭이 보이는 자리에 걸렸는지 보고, 아니면(orphaned 이거나 걸린 자리가
    보이는 목록에 없으면) 바꿔 끼운다. 목록에 그 손잡이가 없으면 판정하지 않고 다시 쓴다.
    기다리던 띄움 스크립트의 판(version)이 지금 코드의 판과 다르거나 없으면 같은 길로 바꿔 끼운다(손잡이가 없으면
    띄움 스크립트만 끝내고 새 탭). 결과의 replaced_reason: hidden(안 보임)·anchor(옛 탭이 준 닻이 아닌 워크트리에 걸림)·launcher(띄움 스크립트 판 다름).
    바꿔 끼울 때와 띄움 스크립트가 없어 새 탭을 열 때, 옛 탭(handle)은 **새 탭이 뜬 것을 확인한 뒤에** 셸만 남았을 때만 닫는다
    (_close_checked — 결과 old_tab·notices). 새 탭이 못 뜨면 옛 탭은 그대로다. old_tty: 부르는 쪽이 방금 내린 Claude 의 tty —
    띄움 스크립트가 적은 tty 가 없을 때 옛 탭을 볼 길로 쓰고, 기록된 손잡이가 없으면 그 tty 로 옛 탭을 알리기만 한다.
    old_tab_id: 옛 탭의 탭 id — 손잡이가 바뀌어 있으면 이것으로 다시 찾는다(_close_checked).
    터미널이 멎었으면(presets.alive 거짓 — fallback 이 있는 프리셋) 기다리던 탭도 다시 쓰지 않고 바꿔 끼운다(replaced_reason down) —
    멎은 터미널이 pty 를 비워 주지 않으면 그 안에서 이어 띄운 Claude 가 출력에 막혀 멈춘다. 옛 탭이 걸렸는지 볼 목록을 읽지 못하면
    (터미널이 멎음) 판정하지 않는다. 옛 탭은 기록된 프리셋(terminal)으로 닫고, 새 탭은 고른 프리셋(pick)으로 연다."""
    launch = Launch(runner, folder, home, name, session_id, model, env)
    _check_token(token)
    phase, pid = probe(runner, launch.dir)
    replaced = reason = old = None
    notices = []
    recorded = terminal  # 옛 탭을 닫을 프리셋
    if phase == "waiting":
        kept, preset = presets.get(terminal, runner)
        seen = None
        if presets.can_fall(preset) and not presets.alive(runner, kept, preset):
            reason = "down"  # 기다리던 탭의 터미널이 멎었다 — 그 탭에서 잇지 않는다
        elif handle and preset.get("attached"):
            try:
                seen = _shown(runner, preset, handle)
            except Stop:
                seen = None  # 터미널 목록을 읽지 못했다 — 판정하지 않고 다시 쓴다
        if reason:
            pass
        elif seen is not None and not seen[0]:
            reason = "hidden"  # 옛 탭이 보이는 자리에 걸리지 않았다
        elif seen is not None and anchor and os.path.normpath(seen[1]) != _abs("--anchor", anchor):
            reason = "anchor"  # 옛 탭이 이번 닻이 아닌 (보이는) 워크트리에 걸렸다 — 닻 아래 새 탭으로 옮긴다
        elif launch.installed_version() != LAUNCHER_VERSION:
            reason = "launcher"  # 기다리던 띄움 스크립트가 옛 판(또는 판 표시 없음)
        if reason:
            terminal, preset, anchor, more = _preset_ready(runner, terminal, anchor)  # 닻이 없으면 닫기 전에 멈춘다
            notices += more
            # 같은 세션의 띄움 자리를 새 탭이 다시 쓰므로 옛 띄움 스크립트는 먼저 끝내고 자리를 걷는다 — 탭은 새 탭이 뜬 뒤에
            tty = _launcher_tty(runner, launch.dir)
            ended, why = _end_launcher(runner, launch.dir)
            if ended == "alive":
                raise Stop("%s — 탭은 닫지 않았다" % why)
            launch.clear()
            replaced, phase = handle, "absent"
            old = (handle, tty, True) if handle else None
    if phase == "waiting":
        launch.deliver(token, prompt)
        tries = tuning.tries("AGENTS_WORKER_THREAD_TAKE_SECONDS", "AGENTS_WORKER_THREAD_TAKE_STEP_SECONDS")
        code, out, err = runner.run(["sh", "-c", TAKEN, "sh", launch.dir, str(tries),
                                     "%g" % tuning.seconds("AGENTS_WORKER_THREAD_TAKE_STEP_SECONDS")])
        if code != 0 or out.strip() != "taken":
            launch.withdraw()
            raise Stop("기다리는 띄움 스크립트(pid %d)가 %g초 안에 토큰을 집어 가지 않았다 — 토큰은 거둬들였다"
                       % (pid, tuning.seconds("AGENTS_WORKER_THREAD_TAKE_SECONDS")))
        return launch.answer("reused", None, None)
    if phase != "absent":
        raise Stop("띄움 스크립트(pid %d)가 아직 Claude 를 돌리는 중이다(%s) — 내린 뒤 이어 띄운다" % (pid, phase))
    if not reason:
        terminal, preset, anchor, more = _preset_ready(runner, terminal, anchor)
        notices += more
    if not reason and handle:  # 띄움 스크립트가 없는데 기록된 옛 탭이 있다 — 그 tty 는 새 띄움 스크립트가 덮기 전에 읽는다
        old = (handle, _launcher_tty(runner, launch.dir) or old_tty, False)
    terminal, new, worktree, anchor, more, tab_id = _new_tab(launch, terminal, preset, anchor, "resume", token, prompt)
    notices += more
    old_tab = None
    if old and old[0] != new:
        old_tab, more = _close_checked(runner, recorded, old[0], old[1], old[2], tab_id=old_tab_id)
        notices += more
    elif not handle and old_tty:
        notices.append(UNRECORDED % old_tty)
    return launch.answer("new", terminal, new, anchor, worktree, replaced, reason, old_tab, notices, tab_id)


def _launcher_tty(runner, launch):
    """띄움 스크립트가 적어 둔 제 탭의 tty(없으면 None)."""
    _, out, _ = runner.run(["sh", "-c", READ_TTY, "sh", launch])
    value = out.strip()
    return value if value.startswith("/") else None


def ended(runner, home, session_id):
    """그 세션의 Claude 가 탭이 살아 있는 채 끝났으면 {"code": 종료 코드}, 모르면(탭을 잃음·tty 없음·아직 돎·옛 판의 띄움 스크립트)
    {"code": None}. 사람이 세션 안에서 끝내면 0 — 탭이 끊겨도 Claude 는 0 으로 끝날 수 있어, 탭이 살아 있을 때만 적는다."""
    _, out, _ = runner.run(["sh", "-c", READ_ENDED, "sh", launch_dir(_abs("--home", home), _session_id(session_id))])
    value = out.strip()
    return {"code": int(value) if value.isdigit() else None}


def tty_of_pid(runner, pid):
    """그 프로세스의 제어 터미널 경로(/dev/…), 없으면 None — 터미널과 무관하게 OS(ps)로."""
    _, out, _ = runner.run(["sh", "-c", TTY_OF_PID, "sh", str(pid)])
    value = out.strip()
    if not value or value.startswith("?") or not re.match(r"^[\w/.-]+$", value):
        return None
    return value if value.startswith("/dev/") else "/dev/" + value


def _bare(args):
    words = args.split()
    if not words:
        return True
    first = os.path.basename(words[0].lstrip("-"))
    if first in WRAPPERS:
        return True
    return first in SHELLS and all(word.startswith("-") for word in words[1:])


def _on_tty(runner, tty, ours=None):
    """(판정, 자세히): shell(맨 셸만 — 아무것도 없거나 tty 장치가 없어도) · busy(맨 셸이 아닌 명령 줄 목록) ·
    unknown(볼 수 없었다). ours: 셈에서 뺄 pid(기다리는 띄움 스크립트) — 그것과 그 자식(기다림의 sleep)은 우리 것."""
    code, out, err = runner.run(["sh", "-c", TTY_PS, "sh", tty])
    rows = out.splitlines()
    if code != 0 or not rows:
        return "unknown", "tty %s 를 보지 못했다%s" % (tty, (": " + err.strip()[:200]) if err.strip() else "")
    if rows[0].strip() == "gone":
        return "shell", None  # tty 장치가 없다 — 그 tty 에 도는 것도 없다(탭을 닫을지는 손잡이로 — 이미 없으면 닫기가 gone)
    others = []
    for row in rows[1:]:
        parts = row.strip().split(None, 3)
        if not parts or parts[0].startswith("Z"):
            continue
        if ours is not None and str(ours) in parts[1:3]:
            continue
        args = parts[3] if len(parts) > 3 else ""
        if not _bare(args):
            others.append(args.strip())
    return ("busy", others) if others else ("shell", None)


def _quiet(runner, preset, handle, tty, waited):
    """그 탭에 셸만 남았나: (판정, 자세히) — shell·busy·gone·unknown. 터미널과 무관한 길부터:
    ① tty(띄움 스크립트가 적은 것·부르는 쪽이 건넨 것)를 OS 로 — 방금 띄움 스크립트를 끝냈으면(waited) 그 자식(기다림의 sleep)이
       사라질 때까지 END 초 안에서 다시 본다 ② tty 를 모르지만 띄움 스크립트가 기다리던 탭(waited)이면 셸만 남은 것 — 그 탭의
       셸은 띄움 스크립트를 돌리고 있었으니 사람이 다른 것을 칠 수 없었다(phase 기록) ③ 프리셋의 tty 동작으로 tty 를 얻어 OS 로
       (빈 출력 = 탭이 이미 없다) ④ 프리셋의 탭 목록(attached)에 그 손잡이가 없으면 이미 없다 ⑤ 목록에 있으면 그 탭 id 의 판에서 도는
       셸의 tty 를 OS 로(프리셋 panes — 판이 여럿이면 모른다) ⑥ 그 밖은 모른다."""
    if tty:
        verdict, detail = _on_tty(runner, tty)
        if verdict == "busy" and waited:
            tries = tuning.tries("AGENTS_WORKER_THREAD_END_SECONDS", "AGENTS_WORKER_THREAD_END_STEP_SECONDS")
            for _ in range(tries):
                time.sleep(tuning.seconds("AGENTS_WORKER_THREAD_END_STEP_SECONDS"))
                verdict, detail = _on_tty(runner, tty)
                if verdict != "busy":
                    break
        return verdict, detail
    if waited:
        return "shell", None
    asked, why = presets.tty_of(runner, preset, handle)
    if asked:
        return _on_tty(runner, asked)
    if asked == "":
        return "gone", None
    if preset.get("attached"):
        try:
            seen = presets.attachment(runner, preset, handle)
            if seen is None:
                return "gone", None
            pids = presets.pids_of(runner, preset, seen["tab"])
        except Stop:
            pids = None
        if pids and len(pids) > 1:
            return "unknown", MANY_PANES
        found = tty_of_pid(runner, pids[0]) if pids and isinstance(pids[0], int) else None
        if found:
            return _on_tty(runner, found)
    return "unknown", why


def _close_checked(runner, terminal, handle, tty=None, waited=False, check=True, tab_id=None):
    """기록에 있는 탭 하나를 닫는다(_close_one). 그 손잡이의 탭이 없다는데 기록에 탭 id 가 있으면, 터미널이 끊겼다 되살아나며
    손잡이만 바뀌었을 수 있어 탭 id 로 지금 손잡이를 다시 찾아 그 탭을 닫는다 — 결과의 handle 은 다시 찾은 손잡이. 되살아난 탭의
    셸은 새것이라 옛 tty·waited 는 쓰지 않고 처음부터 셸만 남았는지 본다. 제목·이름으로는 찾지 않는다(사람이 연 탭일 수 있다).
    찾을 목록을 읽지 못했거나 비었거나 판이 여럿이면 닫지 않고 kept unknown."""
    tab, notices = _close_one(runner, terminal, handle, tty, waited, check)
    name, preset = presets.get(terminal, runner)
    if not (tab["gone"] and tab_id and presets.knows_tabs(preset)):
        return tab, notices
    why = NOT_LISTED
    try:
        found = presets.handles_of(runner, preset, tab_id)
    except Stop as stop_:
        found, why = None, str(stop_)[:200]
    if found is not None:
        found = [other for other in found if other != handle]
        if not found:
            return tab, notices  # 탭 id 로도 없다 — 정말 닫힌 탭
        if len(found) == 1:
            return _close_one(runner, terminal, found[0])
        why = MANY_PANES
    tab.update(gone=False, kept="unknown")
    return tab, notices + [KEPT_UNKNOWN % (handle, why)]


def _close_one(runner, terminal, handle, tty=None, waited=False, check=True):
    """손잡이로 탭 하나를 닫는다 — 닫기 전에 셸만 남았는지 본다(_quiet, check=False 면 보지 않음: 이번에 연 탭).
    도는 것이 있거나 볼 수 없으면 닫지 않고, 닫기 명령이 실패하거나 탭까지 닫았다는 답(프리셋 closed)이 없어도 멈추지 않는다 —
    까닭은 알림으로. (탭 결과 {terminal, handle, closed, gone, kept: None|busy|unknown|unconfirmed}, 알림 목록)."""
    terminal, preset = presets.get(terminal, runner)
    tab = {"terminal": terminal, "handle": handle, "closed": False, "gone": False, "kept": None}
    if check:
        verdict, detail = _quiet(runner, preset, handle, tty, waited)
        if verdict == "busy":
            tab["kept"] = "busy"
            return tab, [KEPT_BUSY % (handle, ", ".join(detail[:3]))]
        if verdict == "gone":
            tab["gone"] = True  # 터미널이 그 탭은 이미 없다고 했다 — 조용히 건너뛴다
            return tab, []
        if verdict == "unknown":
            tab["kept"] = "unknown"
            return tab, [KEPT_UNKNOWN % (handle, detail or NO_WAY)]
    terminal, closed, gone, failed, unanswered = _close_tab(runner, terminal, handle)
    tab.update(closed=closed, gone=gone)
    if failed is not None:
        return tab, ["탭을 닫지 못했다(%s %s): %s" % (terminal, handle, failed)]
    if unanswered is not None:
        tab["kept"] = "unconfirmed"
        return tab, [UNCONFIRMED % (handle, unanswered)]
    return tab, []


def _end_launcher(runner, launch):
    """그 띄움 자리의 띄움 스크립트를 끝낸다(SIGTERM): absent(없음)·ended(끝남)·alive(END 초 안에 안 끝남).
    ended 는 그 탭의 셸이 이때까지 띄움 스크립트를 돌리고 있었다는 뜻이기도 하다(_quiet 의 waited — 부르는 쪽은 Claude 가
    내려간 뒤에만 부른다)."""
    phase, pid = probe(runner, launch)
    if phase == "absent":
        return "absent", None
    tries = tuning.tries("AGENTS_WORKER_THREAD_END_SECONDS", "AGENTS_WORKER_THREAD_END_STEP_SECONDS")
    code, out, err = runner.run(["sh", "-c", END_LAUNCHER, "sh", str(pid), str(tries),
                                 "%g" % tuning.seconds("AGENTS_WORKER_THREAD_END_STEP_SECONDS")])
    if code != 0 or out.strip() != "ended":
        return "alive", "띄움 스크립트(pid %d)가 %g초 안에 끝나지 않았다%s" % (
            pid, tuning.seconds("AGENTS_WORKER_THREAD_END_SECONDS"), (": " + err.strip()) if err.strip() else "")
    return "ended", None


def _close_tab(runner, terminal, handle):
    """프리셋의 close 로 탭을 닫는다: (이름, 닫음, 이미 없음, 실패 까닭 또는 None, 답 없음 — 종료 0 이지만 프리셋의 closed 답이
    없으면 그 출력, 아니면 None)."""
    terminal, preset = presets.get(terminal, runner)
    if presets.can_fall(preset) and not presets.alive(runner, terminal, preset):
        return terminal, False, False, "터미널 %s 가 멎어 닫기를 묻지 않았다 — 탭이 남았으면 터미널이 돌아온 뒤 손으로 닫는다" % terminal, None
    code, out, err = presets.run(runner, presets.fill(preset["close"], handle=handle))
    if code == 0:
        if not presets.tab_closed(preset, out):
            return terminal, False, False, None, (out.strip() or err.strip())[:300]
        return terminal, True, False, None, None
    if preset.get("gone") and preset["gone"] in out + err:
        return terminal, False, True, None, None  # 탭이 이미 없다(사람이 닫았거나 터미널 앱이 다시 떴다)
    return terminal, False, False, (err.strip() or out.strip())[:500], None


def _waiting_launcher(runner, launch):
    """그 띄움 자리의 띄움 스크립트가 토큰을 기다리면 그 pid, 아니면 None. Claude 가 막 내려가 아직 running 이면 END 초 안에서
    waiting 이 되길 기다린다."""
    phase, pid = probe(runner, launch)
    if phase == "running":
        for _ in range(tuning.tries("AGENTS_WORKER_THREAD_END_SECONDS", "AGENTS_WORKER_THREAD_END_STEP_SECONDS")):
            time.sleep(tuning.seconds("AGENTS_WORKER_THREAD_END_STEP_SECONDS"))
            phase, pid = probe(runner, launch)
            if phase != "running":
                break
    return pid if phase == "waiting" else None


def tab_id_of(runner, terminal, handle):
    """그 손잡이의 탭 id: {"terminal", "handle", "known": 이 터미널이 탭 id 를 주는가, "tab_id": 값 또는 None(목록에 없음·아직 임시 값)}."""
    terminal, preset = presets.get(terminal, runner)
    known = presets.knows_tabs(preset)
    seen = presets.attachment(runner, preset, handle) if known else None
    return {"terminal": terminal, "handle": handle, "known": known, "tab_id": seen["tab"] if seen else None}


def close_left(runner, terminal, handle, tab_id=None):
    """전에 못 닫은 탭 하나를 다시 닫아 본다 — 띄움 스크립트·띄움 자리는 건드리지 않는다. 탭 결과와 notices."""
    tab, notices = _close_checked(runner, terminal, handle, tab_id=tab_id)
    return dict(tab, notices=notices)


def _close_while_held(runner, launch, terminal, handle, tty, tab_id=None):
    """띄움 스크립트가 기다리는 탭이면 **띄움 스크립트를 끝내기 전에**(손잡이가 살아 있을 때) 탭부터 닫는다. 셸만 남았나는
    띄움 스크립트와 그 자식을 빼고 본다 — tty 를 알면 OS 로(_on_tty), 모르면 띄움 스크립트가 셸을 차지하고 있었으니 셸만 남은
    것(_quiet ②와 같은 판정). (탭 결과, 알림) 또는 None(손잡이가 없다·기다리는 띄움 스크립트가 없다·다른 것이 돈다·볼 수 없다·손잡이는 죽었지만 탭 id 로 다시 찾을 수 있다 —
    옛 차례: 띄움 스크립트를 끝낸 뒤 _close_checked 가 다시 보고 알린다).
    까닭: 탭의 프로세스가 띄움 스크립트와 함께 끝나는 터미널에서는 끝낸 뒤의 손잡이가 죽어, 닫기가 프로세스 쪽만 치우고 성공을
    돌려주며 탭이 남을 수 있다."""
    if not handle:
        return None
    pid = _waiting_launcher(runner, launch)
    if pid is None:
        return None
    if tty and _on_tty(runner, tty, ours=pid)[0] != "shell":
        return None
    tab, notices = _close_one(runner, terminal, handle, check=False)
    return None if tab["gone"] and tab_id else (tab, notices)


def close(runner, home, session_id, terminal, handle, check=True, tab_id=None):
    """띄움 스크립트를 끝내고(SIGTERM) 띄움 자리를 걷은 뒤, 손잡이가 있으면 셸만 남았을 때 프리셋의 close 로 탭을 닫는다
    (_close_checked — check=False 는 이번에 연 탭). 띄움 스크립트가 기다리고 있었으면 탭은 그보다 먼저 닫는다(_close_while_held).
    탭을 닫지 못한 것(도는 것이 있음·볼 수 없음·닫기 실패·닫았다는 답 없음)은 멈추지 않고 notices 로. 띄움 스크립트가 끝나지
    않으면 멈춘다."""
    home = _abs("--home", home)
    launch = launch_dir(home, _session_id(session_id))
    result = {"launcher": "absent", "terminal": None, "handle": None, "closed": False, "gone": False, "kept": None,
              "notices": []}
    tty = _launcher_tty(runner, launch)
    first = _close_while_held(runner, launch, terminal, handle, tty, tab_id)
    ended, why = _end_launcher(runner, launch)
    if ended == "alive":
        raise Stop("%s — %s" % (why, "탭은 먼저 닫았다" if first and first[0]["closed"] else "탭은 닫지 않았다"))
    result["launcher"] = ended
    runner.run(["sh", "-c", CLEAR, "sh", launch])
    if handle:
        tab, notices = first or _close_checked(runner, terminal, handle, tty, ended == "ended", check, tab_id)
        result.update(tab, notices=notices)
    return result


def close_softly(runner, home, session_id, terminal, handle, tab_id=None):
    """stop --close-tab 의 탭 닫기: close 와 같은 차례이되 닫지 못한 것은 멈추지 않고 알림으로 돌려준다.
    (탭 결과, 알림 목록). 알림이 되는 것: 탭의 기록(손잡이)이 없다(띄움 스크립트만 끝낸다) · 띄움 스크립트가 끝나지
    않았다 · 탭 닫기 명령이 실패했다 · 탭까지 닫았다는 답이 없다. 탭이 이미 없음(gone)은 알림이 아니다.
    띄움 스크립트가 기다리고 있었으면(Claude 가 내려간 뒤) 탭은 띄움 스크립트를 끝내기 전에 닫는다(_close_while_held)."""
    home = _abs("--home", home)
    launch = launch_dir(home, _session_id(session_id))
    terminal, _ = presets.get(terminal)  # 모르는 프리셋이면 아무것도 하기 전에 멈춘다
    tab = {"launcher": "absent", "terminal": terminal if handle else None, "handle": handle or None,
           "closed": False, "gone": False, "kept": None}
    notices = []
    tty = _launcher_tty(runner, launch)
    first = _close_while_held(runner, launch, terminal, handle, tty, tab_id)
    if first:
        tab.update(closed=first[0]["closed"], gone=first[0]["gone"], kept=first[0]["kept"])
        notices += first[1]
    ended, why = _end_launcher(runner, launch)
    tab["launcher"] = ended
    if ended == "alive":
        notices.append("%s — %s" % (why, "탭은 먼저 닫았다" if tab["closed"] else "끝나지 않아 탭은 닫지 않았다"))
        return tab, notices
    runner.run(["sh", "-c", CLEAR, "sh", launch])
    if not handle:
        notices.append("닫을 탭의 기록(손잡이)이 없어 탭은 닫지 않았다 — 띄움 스크립트만 끝냈다")
        return tab, notices
    if first:
        return tab, notices
    got, notices = _close_checked(runner, terminal, handle, tty, ended == "ended", tab_id=tab_id)
    tab.update(handle=got["handle"], closed=got["closed"], gone=got["gone"], kept=got["kept"])
    return tab, notices


def send(runner, socket_path, text, sender):
    socket_path = _abs("--socket", socket_path)
    if not text:
        raise Stop("--text 가 비었다")
    if not sender:
        raise Stop("--from 이 비었다")
    msg_id = str(uuid.uuid4())
    message = {"type": "user", "message": {"role": "user", "content": text}, "from": sender, "msg_id": msg_id}
    code, out, err = runner.run(["python3", "-c", SOCKET_SEND, socket_path],
                                stdin=json.dumps(message, ensure_ascii=False) + "\n")
    if code != 0:
        raise Stop("소켓에 쓰지 못했다(%s): %s" % (socket_path, " ".join(err.strip().splitlines()[-1:])))
    return {"sent": True, "socket": socket_path, "msg_id": msg_id, "reply": out.strip() or None}


def stop(runner, pid, close_tab=None, kill=False):
    """Claude 에 SIGTERM(pid 가 있으면) — 기본은 탭과 띄움 스크립트를 남긴다(띄움 스크립트는 다음 토큰을 기다린다).
    kill 이면 기다림이 다해도 멈추지 않고 직계 자식에 SIGTERM·Claude 에 SIGKILL 뒤 다시 기다린다(process "killed" — TERMINATE).
    close_tab = {"home", "session_id", "terminal", "handle", "tab_id"} 이면 Claude 가 끝난 뒤 띄움 스크립트도 끝내고 탭까지 닫는다 —
    닫지 못한 것은 멈추지 않고 notices 로 알린다(close_softly). pid 는 close_tab 일 때만 빼도 된다(Claude 가 이미 없음)."""
    if pid is None and close_tab is None:
        raise Stop("--pid 도 --close-tab 도 없다 — 할 일이 없다")
    result = {"pid": pid, "process": None, "tty": None}
    if pid is not None:
        if isinstance(pid, int) and pid > 1:
            result["tty"] = tty_of_pid(runner, pid)  # 내리기 전에 — 그 Claude 가 돌던 탭의 tty(부르는 쪽이 옛 탭을 볼 때 건넨다)
        result["process"] = _terminate(runner, pid, kill)
    if close_tab is None:
        return result
    tab, notices = close_softly(runner, close_tab["home"], close_tab["session_id"], close_tab.get("terminal"),
                                close_tab.get("handle"), close_tab.get("tab_id"))
    result.update(tab=tab, notices=notices)
    return result


def _terminate(runner, pid, kill=False):
    if not isinstance(pid, int) or pid <= 1:
        raise Stop("--pid 가 맞지 않다: %r" % pid)
    tries = tuning.tries("AGENTS_WORKER_THREAD_TERMINATE_SECONDS", "AGENTS_WORKER_THREAD_TERMINATE_STEP_SECONDS")
    code, out, err = runner.run(["sh", "-c", TERMINATE, "sh", str(pid), str(tries),
                                 "%g" % tuning.seconds("AGENTS_WORKER_THREAD_TERMINATE_STEP_SECONDS"),
                                 "kill" if kill else "soft"])
    process = out.strip()
    if code != 0 or process not in ("ended", "gone", "killed"):
        if process == "alive":
            seconds = tuning.seconds("AGENTS_WORKER_THREAD_TERMINATE_SECONDS")
            if kill:
                raise Stop("SIGTERM 뒤 %g초, SIGKILL 뒤 %g초 안에도 끝나지 않았다(pid %d)" % (seconds, seconds, pid))
            raise Stop("SIGTERM 을 보냈지만 %g초 안에 끝나지 않았다(pid %d)" % (seconds, pid))
        raise Stop("프로세스를 끝내지 못했다(pid %d): %s" % (pid, err.strip()))
    return {"ended": "ended", "killed": "killed"}.get(process, "already-gone")


def _top(runner, path):
    """그 기기에서 path 가 든 git 작업 경로의 꼭대기, 아니면 None."""
    code, out, _ = runner.run(["git", "-C", path, "rev-parse", "--show-toplevel"])
    top = out.strip()
    return os.path.normpath(top) if code == 0 and top.startswith("/") else None


def _main_root(runner, path):
    """그 기기에서 path 가 든 git 저장소의 본 작업 경로(공용 git 자리의 부모), 아니면 None."""
    code, out, _ = runner.run(["git", "-C", path, "rev-parse", "--path-format=absolute", "--git-common-dir"])
    common = out.strip()
    if code != 0 or not common.startswith("/"):
        return None
    common = os.path.normpath(common)
    return os.path.dirname(common) if os.path.basename(common) == ".git" else common


def prepare(runner, path, terminal):
    """그 저장소에서 탭을 열 수 있게 준비한다(프리셋의 prepare — orca 면 저장소 등록). {terminal, root, prepared, notices} —
    prepared 는 none(준비 단계 없는 프리셋)·present(이미 됨)·registered(이번에 함). 못 하면 멈춘다(탭을 열기 전에).
    프리셋은 탭을 열 차례처럼 고른다(presets.pick). 준비 명령에서 터미널이 멎으면(Down) fallback 으로 넘어가 준비 없이 돌려준다."""
    path = _abs("--path", path)
    terminal, preset, notes = presets.pick(runner, terminal)
    try:
        return _prepare(runner, path, terminal, preset, notes)
    except presets.Down as down:
        if not presets.can_fall(preset):
            raise
        terminal, preset, more = presets.fall(runner, terminal, preset, "멎었다(%s)" % str(down)[:200])
        return _prepare(runner, path, terminal, preset, notes + more)


def _prepare(runner, path, terminal, preset, notes):
    steps = preset.get("prepare")
    if not steps:
        return {"terminal": terminal, "root": None, "prepared": "none", "notices": notes}
    if not presets.has_tool(runner, preset):
        raise Stop("이 기기에는 %s 가 없다(터미널 프리셋 %s 로 띄울 수 없다)" % (preset["tool"], terminal))
    root = _main_root(runner, path)
    if root is None:
        raise Stop("탭을 열 수 있게 준비하지 못했다 — git 작업 경로가 아니다: %s" % path)
    code, out, err = presets.run(runner, presets.fill(steps["check"], root=root))
    if presets.is_down(preset, code, out, err):
        raise presets.Down((err.strip() or out.strip())[:300])
    if code == 0:
        return {"terminal": terminal, "root": root, "prepared": "present", "notices": notes}
    for argv in steps.get("register") or []:
        code, out, err = presets.run(runner, presets.fill(argv, root=root))
        if presets.is_down(preset, code, out, err):
            raise presets.Down((err.strip() or out.strip())[:300])
        if code != 0:
            raise Stop("탭을 열 수 있게 준비하지 못했다(%s, %s, 종료 코드 %d): %s"
                       % (terminal, root, code, (err.strip() or out.strip())[:500]))
    text = steps.get("notice")
    return {"terminal": terminal, "root": root, "prepared": "registered",
            "notices": notes + ([presets.fill([text], root=root)[0]] if text else [])}


def anchor(runner, paths, terminal, handle=None):
    """탭을 걸 자리 고르기. 후보(paths)를 차례로 보고, 그 git 꼭대기가 터미널에 보이는 자리인 첫 것.
    handle(이어 띄울 때 옛 탭의 손잡이)을 주면 그 탭이 걸린 자리를 맨 앞 후보로 — 교대·다시 띄움이 새 탭을 열어도 옛 탭이
    있던 워크트리를 잇는다(부르는 자리가 살핌 프로세스면 cwd 가 Orca 에 안 보이는 작업 경로라 본 저장소로 갔다).
    그 탭이 목록에 없거나 orphaned 거나 보이지 않는 자리면 후보 차례 그대로.
    프리셋이 닻을 쓰지 않으면(tmux) 고를 것이 없다 — 첫 후보를 그대로 돌려준다.
    프리셋은 탭을 열 차례처럼 고른다(presets.pick). 목록을 읽다 터미널이 멎으면(Down) fallback 으로 넘어간다 — 결과 fallback 참·
    notices(넘어간 까닭)."""
    paths = [_abs("--path", p) for p in paths]
    asked = terminal
    terminal, preset, notes = presets.pick(runner, terminal)
    try:
        return _anchor(runner, paths, terminal, preset, handle, notes, terminal != presets.get(asked)[0])
    except presets.Down as down:
        if not presets.can_fall(preset):
            raise
        terminal, preset, more = presets.fall(runner, terminal, preset, "멎었다(%s)" % str(down)[:200])
        return _anchor(runner, paths, terminal, preset, handle, notes + more, True)


def _anchor(runner, paths, terminal, preset, handle, notes, fell):
    if not presets.needs_anchor(preset):
        return {"terminal": terminal, "needed": False, "anchor": paths[0] if paths else None, "checked": [],
                "fallback": fell, "notices": notes}
    if not presets.has_tool(runner, preset):
        raise Stop("이 기기에는 %s 가 없다(터미널 프리셋 %s 로 띄울 수 없다)" % (preset["tool"], terminal))
    if handle:
        seen = presets.attachment(runner, preset, handle)
        if seen and not seen["orphaned"] and seen["worktree"] and os.path.isabs(seen["worktree"]):
            paths = [os.path.normpath(seen["worktree"])] + paths
    shown = presets.visible(runner, preset)
    checked, found = [], None
    for path in paths:
        top = _top(runner, path)
        seen = top is not None and top in shown
        checked.append({"path": path, "top": top, "visible": seen})
        if seen and found is None:
            found = top
    return {"terminal": terminal, "needed": True, "anchor": found, "checked": checked, "fallback": fell, "notices": notes}


WORKTREE_NAME = re.compile(r"^[A-Za-z\d][\w.\-]*$", re.ASCII)


def _worktree_steps(runner, terminal):
    """프리셋의 worktree(Orca 가 관리하는 워크트리를 만들고 치우는 argv) — 없으면 멈춘다."""
    terminal, preset = presets.get(terminal)
    steps = preset.get("worktree")
    if not steps:
        raise Stop("터미널 프리셋 %s 는 워크트리를 만들지 않는다" % terminal)
    if not presets.has_tool(runner, preset):
        raise Stop("이 기기에는 %s 가 없다(터미널 프리셋 %s 로 워크트리를 만들 수 없다)" % (preset["tool"], terminal))
    return terminal, steps


def worktree_check(runner, terminal):
    """이 프리셋이 이 기기에서 워크트리를 만들 수 있는지. {terminal, can}."""
    terminal, preset = presets.get(terminal)
    return {"terminal": terminal, "can": bool(preset.get("worktree")) and presets.has_tool(runner, preset)}


def worktree_find(runner, path, name, terminal):
    """path 가 든 저장소에 그 이름(자리의 끝 이름)의 관리 워크트리가 이미 있는지 — 있으면 터미널은 만들 때 다른 이름('<이름>-2')을
    말없이 붙인다. {terminal, root, checked, found} — found 는 None 또는 {path, branch, tabs: [{handle, title}]}(걸린 탭).
    본 작업 경로 자신은 셈하지 않는다. 프리셋에 worktree.find 가 없으면 볼 길이 없다(checked 거짓, found None)."""
    path = _abs("--path", path)
    if not name or not WORKTREE_NAME.match(name):
        raise Stop("--name 은 영문·숫자·.-_ 로 된 한 낱말이어야 한다: %r" % name)
    terminal, preset = presets.get(terminal)
    root = _main_root(runner, path)
    if root is None:
        raise Stop("관리 워크트리를 찾지 못했다 — git 작업 경로가 아니다: %s" % path)
    how = (preset.get("worktree") or {}).get("find")
    if not how:
        return {"terminal": terminal, "root": root, "checked": False, "found": None}
    if not presets.has_tool(runner, preset):
        raise Stop("이 기기에는 %s 가 없다(터미널 프리셋 %s 로 워크트리를 볼 수 없다)" % (preset["tool"], terminal))
    for row in presets.managed(runner, how, root):
        if row["path"] != root and os.path.basename(row["path"]) == name:
            found = dict(row, tabs=presets.tabs_at(runner, preset, row["path"]))
            return {"terminal": terminal, "root": root, "checked": True, "found": found}
    return {"terminal": terminal, "root": root, "checked": True, "found": None}


def worktree_create(runner, path, name, base, terminal):
    """path 가 든 저장소(본 작업 경로)에 터미널이 관리하는 워크트리를 base 에서 만든다 — 가지 이름은 터미널이 정한다.
    {terminal, root, path}. 만든 자리는 터미널의 답에서 읽는다(프리셋 worktree.path — JSON 열쇠 길). 못 하면 멈춘다."""
    path = _abs("--path", path)
    if not name or not WORKTREE_NAME.match(name):
        raise Stop("--name 은 영문·숫자·.-_ 로 된 한 낱말이어야 한다: %r" % name)
    if not base:
        raise Stop("--base 가 없다")
    terminal, steps = _worktree_steps(runner, terminal)
    root = _main_root(runner, path)
    if root is None:
        raise Stop("워크트리를 만들지 못했다 — git 작업 경로가 아니다: %s" % path)
    code, out, err = runner.run(presets.fill(steps["create"], root=root, name=name, base=base))
    if code != 0:
        raise Stop("워크트리를 만들지 못했다(%s, %s, 종료 코드 %d): %s"
                   % (terminal, root, code, (err.strip() or out.strip())[:500]))
    try:
        made = json.loads(out)
        for key in steps["path"]:
            made = made[key]
    except (ValueError, KeyError, TypeError):
        made = None
    if not isinstance(made, str) or not made.startswith("/"):
        raise Stop("워크트리를 만들었는데 자리를 답에서 읽지 못했다(%s): %s" % (terminal, out.strip()[:500]))
    return {"terminal": terminal, "root": root, "path": os.path.normpath(made)}


def worktree_remove(runner, worktree, terminal):
    """터미널이 관리하는 워크트리를 치운다(터미널 목록과 git 에서). {terminal, removed}. 못 하면 멈춘다."""
    worktree = _abs("--worktree", worktree)
    terminal, steps = _worktree_steps(runner, terminal)
    code, out, err = runner.run(presets.fill(steps["remove"], worktree=worktree))
    if code != 0:
        raise Stop("워크트리를 치우지 못했다(%s, %s, 종료 코드 %d): %s"
                   % (terminal, worktree, code, (err.strip() or out.strip())[:500]))
    return {"terminal": terminal, "removed": True}
