"""기다림 꼴 명령 — 살핌이 에이전트마다 "무엇을 언제까지 기다리나"를 읽는 길(세팅 칸 `agents.agent.due`).

이 패키지는 기다림을 적지 않는다. 기다림을 적는 쪽은 세팅으로 준 명령 줄 하나이고, 살핌은 그 명령의 입출력 꼴만 안다(누가 그 명령을
주는지는 모른다 — 축 사이에 공유하는 약속 "기다림 꼴", .agents/rules/plugin-structure.md):

- 부름: `<command 를 shlex 로 나눈 것> --agent <에이전트 이름> --home <그 에이전트의 Claude 홈>` — 종료 0, 표준 출력 JSON 하나.
- 답: {"waits": [{"id", "name", "who", "why", "check_by", "late_seconds", "counterpart"}…], "open": <끝나지 않은 일 수>,
  "idle_ok": <쉬어도 되나 — 남은 일이 모두 확인 시각 있는 대기>}. late_seconds 는 확인 시각부터 지난 초(아직이면 음수, 확인 시각
  없으면 null), counterpart 는 기다리는 상대의 이름(에이전트 이름일 수 있다 — 모르면 null). 다른 열쇠는 본다 하지 않는다.

칸: `due` — {"command": "<명령 줄>", "only": ["<에이전트 이름>"…](골라서 — 주면 그 에이전트만 본다)}. 칸이 없으면 살핌은 이 검사를
조용히 건너뛴다(로그에 한 줄 한 번 — 칸의 꼴이 틀리면 그 문제를 담은 다른 한 줄). 명령이 실패하거나 답의 꼴이 틀리면 그 간격은
건너뛴다(로그에 한 줄). 상한을 넘겨 끝내라(TERM) 한 명령 묶음이 아직 살아 있으면 새로 띄우지 않고 그 간격을 건너뛴다(겹쳐 쌓지
않는다 — 죽이기(KILL)는 하지 않는다).
"""
import json
import os
import shlex
import signal
import subprocess

from agent.libs import packages, settings
from libs import tuning
from libs.errors import Stop

KEY = "due"
EXAMPLE = {KEY: {"command": "<골라서: 기다림 꼴 명령 줄 — 끝에 --agent <이름> --home <Claude 홈> 을 붙여 부른다>",
                 "only": ["<골라서: 이 에이전트들만 본다 — 없으면 모두>"]}}
TIMEOUT = "AGENTS_AGENT_DUE_TIMEOUT_SECONDS"  # 명령 한 번의 상한
OFF = "기다림 꼴 명령이 세팅(agents.agent.due.command)에 없어 기다림 기한 검사를 건너뛴다"
NOT_HERE = "이 에이전트는 기다림 기한 검사 대상(agents.agent.due.only)이 아니다 — 건너뛴다"
BROKEN = "기다림 꼴 명령 세팅(agents.agent.due)의 꼴이 틀려 기다림 기한 검사를 건너뛴다: %s"
LEFT = "due_left"  # 살핌 메모의 열쇠 — 상한을 넘겨 TERM 한 명령 묶음(프로세스 묶음 번호)


def problems(section):
    """칸의 꼴 검사 — 문제 글 목록(config check)."""
    if KEY not in section:
        return []
    value = section[KEY]
    if not isinstance(value, dict):
        return ["%s 는 {\"command\": 명령 줄, \"only\": [이름…]} 이어야 한다" % KEY]
    found = []
    command = value.get("command")
    if not isinstance(command, str) or not command.strip():
        found.append("%s.command 는 빈 글이 아닌 명령 줄이어야 한다" % KEY)
    else:
        try:
            shlex.split(command)
        except ValueError as error:
            found.append("%s.command 를 나누지 못했다: %s" % (KEY, error))
    only = value.get("only")
    if only is not None and not (isinstance(only, list) and all(isinstance(n, str) and n for n in only)):
        found.append("%s.only 는 에이전트 이름 목록이어야 한다" % KEY)
    return found


def configured(name):
    """(명령 줄 목록 또는 None, 건너뛸 까닭 또는 None). 칸이 없으면 (None, OFF), 꼴이 틀리면 (None, BROKEN 한 줄), only 밖이면
    (None, NOT_HERE)."""
    try:
        _, section = settings.load()
    except Stop:
        return None, OFF
    if not isinstance(section, dict) or KEY not in section:
        return None, OFF
    found = problems(section)
    if found:
        return None, BROKEN % "; ".join(found)
    only = section[KEY].get("only")
    if only is not None and name not in only:
        return None, NOT_HERE
    return shlex.split(section[KEY]["command"]), None


def _alive(group):
    """그 프로세스 묶음에 아직 프로세스가 있나."""
    try:
        os.killpg(group, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True  # 있지만 신호 권한이 없다 — 살아 있는 것으로 본다
    return True


def _call(argv, limit, memo):
    """(종료 코드, 표준 출력, 표준 오류) — 상한 limit 초. 제 세션(프로세스 묶음)으로 띄워, 넘기면 묶음째 끝내라(TERM) 하고 멈춘다.
    subprocess.run(timeout=) 은 자식만 죽이고 파이프가 닫히길 끝없이 기다린다 — 명령이 띄운 손주가 출력을 쥐고 있으면 살핌이 멈춘다.
    TERM 한 묶음은 memo[LEFT] 에 적어 두고, 다음 부름에 그 묶음이 아직 살아 있으면 새로 띄우지 않고 멈춘다(겹쳐 쌓지 않는다).
    출력은 UTF-8 이 아닌 바이트도 바꿔 읽는다(errors replace — 꼴 검사가 가른다)."""
    left = memo.get(LEFT)
    if isinstance(left, int) and not isinstance(left, bool) and left > 1:
        if _alive(left):
            raise Stop("앞서 상한을 넘긴 기다림 꼴 명령(프로세스 묶음 %d)이 아직 돈다 — 새로 띄우지 않고 이번 간격은 건너뛴다" % left)
    memo.pop(LEFT, None)
    try:
        proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                universal_newlines=True, errors="replace", start_new_session=True)
    except OSError as error:
        raise Stop("기다림 꼴 명령을 부르지 못했다: %s" % packages.one_line(error))
    try:
        out, err = proc.communicate(timeout=limit)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except OSError:
            pass
        try:
            proc.communicate(timeout=2)
        except subprocess.TimeoutExpired:
            pass  # TERM 을 받지 않았거나 묶음 밖으로 빠져나간 손주가 파이프를 쥐었다 — 더 기다리지 않는다
        memo[LEFT] = proc.pid  # 묶음 번호 = 묶음을 연 자식의 pid
        raise Stop("기다림 꼴 명령이 %g초 안에 끝나지 않았다 — 이번 간격은 건너뛴다" % limit)
    return proc.returncode, out, err


def _count(value):
    """참거짓이 아닌 0 이상의 정수인가(bool 은 int 의 하위라 따로 막는다)."""
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def read(argv, name, home, memo):
    """명령을 불러 답을 꼴 검사한다 — {"waits", "open", "idle_ok"}. 실패·꼴 틀림이면 멈춘다(까닭 한 줄).
    memo: 살핌 메모(dict — 한 번 보기마다 새 프로세스라 앞 명령 묶음을 여기에 적어 이어 본다, _call)."""
    code, out, err = _call(argv + ["--agent", name, "--home", home], tuning.seconds(TIMEOUT), memo)
    if code != 0:
        raise Stop("기다림 꼴 명령 실패(종료 코드 %d): %s" % (code, packages.one_line(err)))
    try:
        got = json.loads(out)
    except ValueError:
        raise Stop("기다림 꼴 명령의 출력이 JSON 이 아니다")
    if not (isinstance(got, dict) and isinstance(got.get("waits"), list) and _count(got.get("open"))
            and isinstance(got.get("idle_ok"), bool) and all(isinstance(w, dict) for w in got["waits"])):
        raise Stop("기다림 꼴 명령의 답 꼴이 틀렸다(waits 목록·open 수·idle_ok 참거짓)")
    return {"waits": got["waits"], "open": got["open"], "idle_ok": got["idle_ok"]}
