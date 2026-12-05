"""지금 기기에서 어느 기기로 명령을 돌리는 방법(실행 앞머리) 계산. run 과 show 가 함께 쓴다.

약속: 앞머리 argv 뒤에 셸 한 줄을 붙여 실행하면 그 기기에서 그 한 줄이 돈다.
- 지금 기기면 앞머리는 ["sh", "-c"].
- 다른 기기면 ssh argv(대상 user@host 까지, ssh.py 가 짠다). 한 줄은 그 기기 사용자의 셸이 읽는다.
그래서 한 줄은 sh·zsh·bash 에서 같게 읽히도록 shlex.quote 로 감싼 낱말만으로 짠다(line()).

다른 기기이고 그 기기의 init(명령 앞에 먼저 돌 셸 한 줄)이 있으면 ssh argv 끝에 init 문장 한 낱말을 먼저 둔다 —
비대화 ssh 셸은 로그인 셸 환경을 읽지 않아(zsh 면 ~/.zshenv 만) 버전 관리자가 PATH 에 넣는 도구가 없기 때문이다.
init 은 eval 로 돌고, 실패하면(종료 코드가 0 이 아니면) 뒤의 한 줄을 돌리지 않고 까닭을 표준 오류에 내며 125 로 끝난다.
내용은 세팅을 쓴 쪽의 책임이라 판정하지 않되 줄바꿈이 든 값은 거절한다. 지금 기기에는 붙이지 않는다(부르는 세션의 환경 그대로).
차례는 init → bin → 한 줄(세팅에 적은 bin 이 init 이 잡은 PATH 보다 앞선다).

그 기기의 bin(명령을 찾을 경로)이 비어 있지 않으면, 한 줄이 그 경로를 PATH 앞에 둔 채로 돌게 한다.
- 다른 기기: ssh argv 끝에 `PATH=<bin…>:"$PATH"; export PATH;` 한 낱말을 더 둔다. ssh 는 낱말을
  빈칸으로 이어 원격 셸에 넘기므로 원격 셸은 이 문장을 먼저 읽고 뒤에 붙은 한 줄을 돈다.
- 지금 기기: ["sh", "-c", '<같은 문장> eval "$1"', "sh"] — 붙인 한 줄이 $1 로 들어가 eval 된다.
"""
import shlex

from machines.libs import ssh
from machines.libs.config import machine
from libs.errors import Stop

LOCAL = ["sh", "-c"]
INIT_FAILED = 125
INIT_MESSAGE = "machines: %s 기기의 init 이 실패했다(종료 코드 %s) — 명령을 돌리지 않았다\\n"


def path_head(dirs):
    """bin 경로를 PATH 앞에 두는 셸 문장(sh·zsh·bash 에서 같게 읽힌다)."""
    return 'PATH=%s:"$PATH"; export PATH;' % ":".join(shlex.quote(d) for d in dirs)


def init_head(name, init):
    """init 을 먼저 돌리고, 실패하면 까닭을 내고 멈추는 셸 문장(sh·zsh·bash 에서 같게 읽힌다)."""
    if "\n" in init or "\r" in init:
        raise Stop("%s 기기의 init 에 줄바꿈이 있다 — 한 줄로 적는다" % name)
    return 'eval %s || { printf %s %s "$?" >&2; exit %d; };' % (
        shlex.quote(init), shlex.quote(INIT_MESSAGE), shlex.quote(name), INIT_FAILED)


def prefix(machines, here, name):
    conf = machine(machines, name)
    dirs = conf.get("bin") or []
    if name == here:
        if not dirs:
            return list(LOCAL)
        return LOCAL + [path_head(dirs) + ' eval "$1"', "sh"]
    argv = ssh.base(machines, here, name)
    if conf.get("init"):
        argv.append(init_head(name, conf["init"]))
    if dirs:
        argv.append(path_head(dirs))
    return argv


def line(argv):
    if not argv:
        raise Stop("실행할 명령이 없다")
    return " ".join(shlex.quote(a) for a in argv)


def command(machines, here, name, argv):
    """here 기기에서 name 기기로 argv 를 실행하는 명령(앞머리 + 한 줄)."""
    return prefix(machines, here, name) + [line(argv)]
