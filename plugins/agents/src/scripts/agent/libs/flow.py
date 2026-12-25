"""에이전트(A7) — 아래 패키지들을 차례로 불러 값을 옮겨 맞추고, 명령마다 역할 모듈을 조합한다.

이름 = 작업 경로 이름(따로 저장하지 않는다). 기기 안에서만 유일하고, 다른 기기는 --machine.
판단은 agent-home `state get` 이 돌려주는 것만으로 한다(state, 그리고 그 안의 claude·ours).
토큰 규칙은 여기 두지 않는다(전부 agent-auth). 토큰 값은 pick 의 출력에서 받아 worker-thread 표준 입력으로만 넘긴다(up.launch).

"내렸다 다시 띄우기" 길은 역할 모듈의 조합이다(갈래마다 모듈 하나):
  보기 look(판정 — 교대할 때인가·막혔는가·낡은 표지인가, 살핌의 한 번 보기) · 기다리기 rest(쉴 때까지) · 인계 handoff(교대 직전 한 턴)
  · 내리기 down · 띄우기 up(같은 대화·새 대화로, 살핌 붙이기·갈아 태우기)
  stop    = (기다림 스크립트: rest → down(탭까지)) 또는 --force: down(탭까지) → 살핌 내림
  restart = 살핌 갈아 태우기(up.renew) → (기다림 스크립트: rest → down → up.launch) 또는 --force: [다시 띄우는 중 표지] down → up.launch
  rotate  = look.due → keep·none 이면 그대로 / 막히지 않은 switch: 기다림 스크립트(rest → handoff → work → 다시 판정(_recheck —
            keep·none 이면 거둠, to 가 바뀌면 새 to) → down → up.launch → 옮긴 뒤 글)
            / 막힌 switch(_move_blocked): 인계 없이 restart --force 와 같은 길 — 손으로 부르면 그 전에 살핌 갈아 태우기
  start   = (처음이면 작업 경로·홈·물려주기) → up.launch → up.attach
  살핌의 한 번 보기(look.once)는 판정한 뒤 rotate·start 조합을 부른다(attach=False — 자기 살핌을 갈아 태우지 않는다).

탭을 걸 자리(닻)는 여기서 고른다(Agent.anchor) — 후보를 차례로 worker-thread `anchor` 에 묻기만 한다(보이는지 판정은 터미널 프리셋 몫):
⓪ --anchor 로 준 자리, 없으면 에이전트 기록의 닻(agent-home `anchor` — start·restart --anchor 가 남긴다, '' 면 지운다). 준 자리가
보이지 않으면 아무것도 하기 전에 멈추고, 기록된 닻이 보이지 않으면 알리고 아래로. 이어 띄울 때는 다음이 옛 탭의 워크트리.
그다음 부모 닻 — 부모 기록이 같은 기기의 플러그인 에이전트(kind agent)면 그 부모의 기록된 닻, 그다음 부모 작업 경로(터미널이 관리하는
워크트리일 때 보인다). 부모의 기록된 닻이 보이지 않으면 알리고 아래로(자식 기록에는 남기지 않는다 — 매번 부모에게서 구한다).
① 부른 기기이면 이 프로세스의 cwd(가 든 git 작업 경로의 꼭대기) ② 그 기기의 본 저장소 자리(workspace show 의 root).
둘 다 아니면 아무것도 만들기 전에 멈춘다. 다른 기기(--machine)면 ① 은 건너뛴다(cwd 는 그 기기에 없다).

자식을 처음 만들 때(홈이 없어 새로 열 때) 부모의 것을 한 번 물려준다 — 기기를 가리지 않고 자식 자리에 없을 때만(같은 기기·같은
본 저장소에 이미 있으면 자연히 "있음"). ① 세팅 파일: 부모가 읽는 세팅 파일(libs/settings.find — 내용은 읽지 않는다)을 통째로 workspace
`put-file` 로 자식 자리의 본 저장소에(있으면 두지 않는다). ② 모음: agent-home `marketplace show` 의 폴더 이름 그대로 자식 자리의
본 저장소 옆(같은 부모 폴더)을 정해 agent-home `open --marketplace-dir` 로 — 거기 없으면 agent-home 이 지금 내용을 보낸다.
그 뒤 자식은 독립이다(다시 띄울 때는 물려주지 않는다). 실패하면 이번에 둔 것만 치운다.

rotate·restart 가 토큰을 갈아 같은 대화로 다시 띄웠으면 받을 준비가 된 뒤 글 한 줄(NUDGE)을 send 와 같은 길로 보낸다(뒤처리 — follow).

다른 기기에 작업 경로를 열 때(move·start --machine·restore) 바탕 가지도 그 기기의 본 저장소에 맞춘다(send_base — 앞으로만, 갈라졌으면
바꾸지 않고 알림) — 그 기기에서 remove·discard 가 작업 가지가 바탕에 합쳐졌는지 가릴 수 있게.

remove 는 무엇을 내리기 전에 닫을 수 있는지 먼저 본다(check_closable). 기다림이 끝난 뒤 닫지 못하면 내려간 채 남긴다(down.leave_down —
Claude·탭·살핌 모두 내림, 작업 경로·홈은 그대로). 기다림의 결과는 agent-home result 에 남고, state·info 가 마지막 결과(last)를 싣고,
실패했으면 그 에이전트를 대상으로 한 다음 명령이 notices 에 한 번 알린다(news·told — agent-home result told 로 알렸다고 적는다).
"""
import json
import os
import re
import shlex
import signal
import subprocess
import time
import uuid

from agent.libs import adopt, area, carry, down, handoff, look, packages, parent, rest, tabs, up, upward, work
from libs import settings, tuning
from libs.errors import Stop

HANDED_SETTINGS = "세팅 파일을 자식 자리에 물려주었다(처음 한 번 — 그 뒤는 그 자리에서 따로 관리한다)"
HAND_AGAIN = "--hand-settings"  # agent reach 가 부모의 세팅 파일을 다시 물려주는 옵션(뜻을 밝혀야만 — 저절로 갈지 않는다)
SETTINGS_DIFFER = "그 기기(%s)의 세팅 사본이 부모 것과 다르다 — 다시 물려주려면 `agent reach %s " + HAND_AGAIN + "`"
BLOCKED = ("토큰 %s 이 한도에 막혀 지금은 못 쓴다(agent-auth check 의 blocked) — 쉼을 기다리지 않고 바로 내려 %s 로 "
           "같은 대화를 이어 띄웠다")
TAKEN = "걸려 있던 %s 기다림(pid %d)을 걷었다 — 기다리는 사이 토큰이 한도에 막혀 쉬지 않는다"
# 쉴 때 옮기는 rotate 의 내리기 바로 전 다시 판정(_recheck) — 기다리는 사이 그 창이 풀렸으면 옮기지 않는다(2026-12-16)
RECHECK_KEPT = "내리기 직전 다시 판정 — 옮기지 않음(%s)"  # 결과 기록(cancelled)의 detail·watch.log 한 줄
RECHECK_MOVED = "내리기 직전 다시 판정 — 갈 토큰이 %s 에서 %s 로 바뀜(%s)"
RECHECK_FAILED = "내리기 직전 다시 판정 못 함(%s) — 처음 판정대로 옮김"
WITHDRAWN = "교대를 거뒀다 — 그대로 이어 가라."  # 인계 글을 이미 보낸 세션에(send 와 같은 길, --from agent)
WITHDRAWN_NOT_SENT = "거뒀다는 글을 보내지 못했다(%s)"
HAND_SESSION = "손 세션 — 살핌 밖(살피려면 adopt)"  # state: 들이지 않은 손 세션(세팅의 세션 가리킴으로 찾음)
NUDGE = "토큰이 %s에서 %s로 바뀌어 다시 떴다 — 하던 일을 이어 가라."  # 옮긴 뒤 그 에이전트에게 보내는 글(작업 흐름 낱말 없음)
NUDGE_FROM = handoff.FROM
NUDGE_FAILED = "옮긴 뒤 이어 가라는 글을 보내지 못했다(%s) — 옮기기는 됐다"
BASE_NOT_SENT = ("바탕 가지 %s 를 %s 기기에 맞추지 못했다(%s) — 그 기기에서 remove·discard 는 그 기기의 바탕으로 합쳐졌는지 "
                 "가린다")
LEFT_DOWN = "닫지 못해 내려간 채 남김(Claude·탭·살핌 내림, 작업 경로·홈은 그대로)"
# 내렸다 다시 띄우기(restart·rotate)의 실패 — 조용히 끝나지 않게(2026-12-07 교대에서 옛 Claude 가 내려간 채 40분 남은 것).
# 부모에게는 늘 바로, 사람(Discord — notify)에게는 다시 띄우기까지 실패했을 때만(내리기만 실패면 옛 세션이 아직 떠 있을 수 있다).
KILLED_OLD = "옛 Claude 가 SIGTERM 에 끝나지 않아 강제로 끝냈다(worker-thread stop --kill)"
STOP_FAILED = "%s: 다시 띄우려고(%s) 옛 세션을 내리지 못했다 — %s. 지금 상태 %s(agent state %s 로 보고 필요하면 agent restart %s)"
RELAUNCH_FAILED = "%s: 세션을 내렸지만 다시 띄우지 못했다(%s) — %s. 지금 상태 %s — agent restart %s 로 다시 띄워라"
RELAUNCH_TITLE = "%s 다시 띄우기 실패(%s)"
RELAUNCH_BODY = "세션을 내렸지만 다시 띄우지 못했다 — %s. 지금 상태 %s. 부모 %s 에도 알렸다."
LAST_FAILED = "마지막 기다림(%s)이 실패했다(%s) — %s"
NOTHING_TO_PREPARE = "준비할 것 없음(지금 기기)"
CARRY_NONE = "함께 옮길 자리 없음(세팅 %s 없음)" % carry.WHERE
KIT_AGENTS = os.path.join("plugins", "agents")
# agent start --env: 리드 세션에 늘 더할 환경. 값이 비밀일 수 있어 이름은 우리 앞머리로 시작하는 것만, 토큰류 이름은 거절한다.
ENV_PREFIXES = ("STUDIO_", "CODING_TOOLS_", "AGENTS_", "PLACE_")
ENV_NAME = re.compile(r"^[A-Z][A-Z0-9_]*$")
ENV_SECRETISH = re.compile(r"TOKEN|SECRET|PASSW|CREDENTIAL|API_?KEY|PRIVATE|OAUTH|COOKIE|SESSION_KEY", re.I)
ENV_TOKEN_VALUE = re.compile(r"sk-ant-", re.I)
# 시험에서만 쓰는 바꾸기 — 운영 세션 환경(홈 기록)에 남기지 않는다. notify 의 웹훅 앞머리 바꾸기(이름만 — notify 를 import 하지 않는다)
ENV_TEST_ONLY = ("AGENTS_NOTIFY_FAKE_BASE",)
# 여러 명령·다른 모듈(adopt)이 같이 쓰는 것 — 정본은 띄우기(up)
NO_WATCH = up.NO_WATCH
FRESH = up.FRESH
launch_model = up.launch_model
_one_line = packages.one_line

def check_env(pairs):
    """agent start --env 이름=값 들 → [이름=값 …](무엇을 만들기 전에 본다). 이름은 STUDIO_·CODING_TOOLS_·AGENTS_·PLACE_ 로 시작하는 대문자
    셸 변수 꼴만, 토큰류 이름(TOKEN·SECRET·PASSWORD·API_KEY 등)·STUDIO_REACH·STUDIO_SEND·STUDIO_AGENT·STUDIO_PARENT(이 패키지가 넣는다)·
    시험용 바꾸기(ENV_TEST_ONLY — AGENTS_NOTIFY_FAKE_BASE)는 거절, 값은 한 줄이고 토큰 꼴이
    아니어야 한다. 아니면 멈춘다."""
    out = []
    for pair in pairs or ():
        name, sep, value = pair.partition("=")
        why = None
        if not sep or not ENV_NAME.match(name):
            why = "'이름=값' 꼴이 아니다(이름은 대문자·숫자·_)"
        elif not name.startswith(ENV_PREFIXES):
            why = "이름은 %s 로 시작하는 것만 받는다" % "·".join(ENV_PREFIXES)
        elif name in (up.REACH_ENV, up.SEND_ENV, up.PARENT_ENV, parent.ENV):
            why = "%s 는 agent 가 넣는다" % name
        elif name in ENV_TEST_ONLY:
            why = "시험에서만 쓰는 바꾸기라 세션 환경에 넣지 않는다"
        elif ENV_SECRETISH.search(name):
            why = "토큰류 이름은 받지 않는다(기록에 남는다)"
        elif "\n" in value or "\r" in value or ENV_TOKEN_VALUE.search(value):
            why = "값은 한 줄이고 토큰이 아니어야 한다"
        if why:
            raise Stop("--env %r 거절 — %s" % (pair if not sep else name + "=…", why))
        out.append("%s=%s" % (name, value))
    return out  # 모음 안 agents 자리를 지금 기기에서 못 가릴 때(모음 밖에서 돈다)


def hand_settings_to(machine, again=False):
    """부모가 읽는 세팅 파일을 그 기기의 본 저장소에 통째로 둔다(있으면 두지 않음) — workspace put-file 결과. start 의 물려주기와
    reach 의 준비가 같이 쓴다. again(reach --hand-settings)이면 있어도 내용이 다를 때 옛 것을 백업 하나로 남기고 덮는다(--replace)."""
    return packages.ok("workspace", ["put-file", settings.RELATIVE, "--from", settings.find(), "--machine", machine]
                       + (["--replace"] if again else []))


def send_base(base, machine, source=None):
    """바탕 가지를 그 기기의 본 저장소에 맞춘다(workspace send — 앞으로만, source 를 주면 그 기기에서) — 그 기기에서 remove·discard 가
    작업 가지가 바탕에 합쳐졌는지 가릴 수 있게. 받는 쪽이 이미 앞서 있으면 그대로(알림 없음), 갈라졌거나 보내지 못했으면 바꾸지 않고
    알림 글. (단계 글, 알림 글 또는 None, workspace send 의 moved 또는 None)."""
    try:
        sent = packages.ok("workspace", ["send", "--branch", base, "--machine", machine]
                           + (["--from", source] if source else []))
    except Stop as stop:
        return "바탕 %s 못 보냄" % base, BASE_NOT_SENT % (base, machine, _one_line(stop)), None
    if sent["taken"]:
        return "바탕 %s %s(%s)" % (base, sent["moved"], sent["sha"][:12]), None, sent["moved"]
    if sent.get("behind"):
        return "바탕 %s 그대로(그 기기가 앞섬)" % base, None, None
    return "바탕 %s 그대로(갈라짐)" % base, BASE_NOT_SENT % (base, machine, sent["reason"]), None


def kit_dir(root, shown):
    """그 기기에서 모음을 둘 폴더 — 그 기기의 본 저장소 옆(같은 부모 폴더)에 지금 모음의 폴더 이름 그대로."""
    return os.path.join(os.path.dirname(root), shown["name"])


# --anchor 로 준 git 작업 경로가 Orca 에 안 보일 때 덧붙일 까닭과 길
UNKNOWN_TREE = (" — Orca 가 이 워크트리를 모른다(관리 목록 `orca worktree list` 에 없다: Orca 밖에서 git worktree 로 만든 작업 경로는 그 "
                "저장소의 바깥 워크트리 보이기가 hide 면 목록에 오르지 않는다). 길: Orca 관리 워크트리를 만들어(`orca worktree create`) "
                "그 경로를 --anchor 로 주거나, 이미 보이는 워크트리를 준다")


class Agent(object):
    """이름 하나(작업 경로 이름)와 그 기기. 작업 경로가 어디 있는지·그 기기의 실행 앞머리는 workspace show 에서 받는다."""

    def __init__(self, name, machine=None):
        if not name or "/" in name:
            raise Stop("이름이 비었거나 / 가 있다: %r" % name)
        self.name = name
        self.back_to = None  # 이번 start 가 넘겨받아 앞으로 옮긴 가지의 원래 커밋(치울 때 그리로 되돌린다)
        self.handed = {}  # 이번 start 가 자식 자리에 물려준 것(치울 때) — settings: put-file 결과, studio: 보낸 모음 폴더
        self.keep_branch = False  # 이번에 연 작업 경로가 이미 있던 가지를 그대로 연 것(치울 때 가지는 두고 작업 경로만 — move·restore)
        self.nudged = False  # 이번 follow 가 옮긴 뒤 글을 보냈는가
        self.notes = []  # 이번 follow 가 멈추지 않고 이어 간 것 중 알릴 것
        self.stopped_tty = {}  # 이번에 Claude 만 내린 세션 id → 그 Claude 가 돌던 tty(worker-thread stop 의 tty) — 이어 띄울 때 옛 탭을 볼 길
        self.stopped_how = {}  # 이번에 Claude 만 내린 세션 id → 끝낸 꼴(worker-thread stop 의 process — ended·killed·already-gone)
        self._kit = None  # agent-home marketplace show(한 번만 묻는다)
        self.wanted = None  # 이번에 --anchor 로 준 닻(want_anchor) — None 은 안 줌, "" 는 기록 지우기
        self.parent_row = False  # 부모 기록(False 는 아직 안 읽음 — 새로 만들 때는 start 가 적기 전의 값을 넣는다)
        self._ups = None  # 부모 닻 후보(_parent_anchors — 한 번만 구한다)
        self.refresh(machine)

    def refresh(self, machine=None):
        self._shown = None  # 홈 보기(home show)를 다시 쓸 때의 표지와 그 결과
        seen = packages.ok("workspace", ["show", self.name] + (["--machine", machine] if machine else []))
        if not seen.get("exec"):
            raise Stop("그 기기(%s)로 명령을 돌릴 길이 없다" % seen.get("machine"))
        self.machine = seen["machine"]
        self.folder = seen["folder"]
        self.root = seen.get("root")
        self.local = bool(seen.get("local"))
        self.anchors = {}
        self._recorded = False  # 에이전트 기록의 닻(recorded_anchor — 한 번만 읽는다, False 는 아직 안 읽음)
        self.pinned_top = None  # ⓪ 의 닻이 보여 고른 자리
        self.exists = seen["exists"]
        self.branch = seen.get("branch")
        self.base = seen.get("base")
        self.prefix = json.dumps(seen["exec"])
        adopt.apply(self)  # 들인 에이전트(세팅 agents.agent.adopted)면 자리를 그 기록의 것으로 — 판정은 이 한 길

    # 아래 패키지 부르기 ------------------------------------------------------

    def home(self, *args):
        argv = list(args) + ["--folder", self.folder, "--exec-prefix", self.prefix] + adopt.pin(self, args)
        if list(args) != ["show"]:
            return packages.ok("agent-home", argv)
        # 홈 보기는 한 명령 안에서 여러 번 묻는다 — 그 사이 바꾸는 부르기가 없었으면 앞서 읽은 것을 다시 쓴다
        mark = packages.changes()
        if mark is not None and self._shown and self._shown[0] == (mark, argv):
            return dict(self._shown[1])
        got = packages.ok("agent-home", argv)
        self._shown = (packages.changes(), argv), got
        return dict(got)

    def thread(self, *args, **kw):
        return packages.ok("worker-thread", list(args) + ["--exec-prefix", self.prefix], kw.get("stdin"))

    def workspace(self, command, *extra):
        return packages.ok("workspace", [command, self.name, "--machine", self.machine] + list(extra))

    def home_path(self):
        return self.home("show")["home"]

    # 처음 만들 때 물려주기 ---------------------------------------------------

    def hand_settings(self):
        """부모가 읽는 세팅 파일을 자식 자리의 본 저장소에 통째로 둔다(그 자리에 없을 때만). "handed"·"present".
        부모가 읽는 파일이 바로 그 자리의 파일이면 put-file 이 "있음"으로 끝난다(자기 자신을 덮거나 치우지 않는다)."""
        got = hand_settings_to(self.machine)
        if not got["put"]:
            return "present"
        self.handed["settings"] = got
        return "handed"

    def studio_args(self):
        """agent-home open 에 건넬 studio 모음 인자와, 못 정했으면 그 까닭 — 기기를 가리지 않고 부모의 모음 폴더 이름 그대로
        자식 자리의 본 저장소 옆(같은 부모 폴더)을 --marketplace-dir 로(있으면 그것으로 깔고, 없으면 agent-home 이 보낸다)."""
        shown = self.kit()
        if not shown["source"] or not self.root:
            return [], "건너뜀 — 물려줄 모음 꼭대기를 찾지 못했다(%s)" % (shown["reason"] or "본 저장소 자리 없음")
        return ["--marketplace-dir", kit_dir(self.root, shown)], None

    def kit(self):
        if self._kit is None:
            self._kit = packages.ok("agent-home", ["marketplace", "show"])
        return self._kit

    def kit_entry(self, rel):
        """그 기기에서 agents 플러그인 꼭대기 아래 rel 의 자리 — 이 기기면 지금 자리, 다른 기기면 그 기기의 모음 폴더(start·reach 가
        물려준 자리) 안. 모음 폴더를 못 정하면 None."""
        if self.local:
            return os.path.join(packages.PLUGIN_ROOT, rel)
        shown = self.kit()
        if not shown["source"] or not self.root:
            return None
        source = os.path.realpath(shown["source"])
        mine = os.path.realpath(packages.PLUGIN_ROOT)
        top = os.path.relpath(mine, source) if mine.startswith(source + os.sep) else KIT_AGENTS
        return os.path.join(kit_dir(self.root, shown), top, rel)

    def reach_line(self):
        """리드 세션 환경 STUDIO_REACH 의 값 — 그 기기에서 그대로 실행할 수 있는 agent reach 명령 줄. 이 기기면 이 agents 입구,
        다른 기기면 그 기기의 모음 폴더(start 가 물려준 자리)에 든 agents 입구. 모음 폴더를 못 정하면 None(넣지 않는다)."""
        entry = self.kit_entry(up.AGENT_ENTRY)
        return "python3 %s reach" % shlex.quote(entry) if entry else None

    def send_line(self):
        """리드 세션 환경 STUDIO_SEND 의 값 — 그 기기에서 그대로 실행할 수 있는 agent send 명령 줄(자리는 reach_line 과 같다)."""
        entry = self.kit_entry(up.AGENT_ENTRY)
        return "python3 %s send" % shlex.quote(entry) if entry else None

    def there(self, argv):
        """그 기기에서 argv 를 돌린다(실행 앞머리 + 셸 한 줄 — workspace show 의 exec 약속). (종료 코드, 표준 출력, 표준 오류).
        이 패키지의 프로세스(살핌 프로세스)를 그 기기에서 떼어 띄울 때만 쓴다."""
        line = " ".join(shlex.quote(a) for a in argv)
        try:
            done = subprocess.run(json.loads(self.prefix) + [line], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, universal_newlines=True)
        except OSError as error:
            raise Stop("그 기기(%s)에서 실행하지 못했다: %s" % (self.machine, error))
        return done.returncode, done.stdout, done.stderr

    def open_home(self, made, notices):
        """홈을 새로 열며 처음 한 번 물려준다. (settings 칸, studio 칸) — 결과 JSON 에 싣는 값."""
        handed = self.hand_settings()
        if handed == "handed":
            made.append("settings")
            notices.append(HANDED_SETTINGS)
        args, why = self.studio_args()
        opened = self.home("open", *args)
        made.append("home")
        kit = opened.get("studio")
        if not isinstance(kit, dict):  # 건너뛰었다 — 조용히 넘어가지 않는다
            notices.append("studio 플러그인을 못 깔았다 — %s" % (why or kit))
            return handed, "skipped"
        if kit.get("sent"):
            made.append("studio")
            self.handed["studio"] = kit["dir"]
            notices.append("모음을 자식 자리에 물려주었다(%s)" % kit["dir"])
            return handed, "handed"
        notices.append("있던 모음으로 깔았다(%s)" % kit["dir"])
        return handed, "present"

    def want_anchor(self, path):
        """--anchor 값을 이번 닻으로(None 은 안 줌). 부른 기기면 realpath, 다른 기기면 절대 경로만 받는다. "" 는 기록 지우기."""
        if path is None:
            return
        if path == "":
            self.wanted = ""
        elif self.local:
            self.wanted = os.path.realpath(path)
        elif path.startswith("/"):
            self.wanted = os.path.normpath(path)
        else:
            raise Stop("--anchor 는 다른 기기(%s)에서는 절대 경로여야 한다: %r" % (self.machine, path))
        self.anchors = {}

    def recorded_anchor(self):
        """에이전트 기록의 닻(agent-home anchor get). 작업 경로·홈이 없으면 None."""
        if self._recorded is False:
            self._recorded = None
            if self.exists and self.home("show")["exists"]:
                self._recorded = self.home("anchor", "get")["anchor"]
        return self._recorded

    def keep_anchor(self):
        """이번에 준 닻을 에이전트 기록에 남긴다("" 면 지운다). 안 줬으면 그대로."""
        if self.wanted is None:
            return
        if self.wanted:
            self.home("anchor", "put", "--path", self.pinned_top or self.wanted)
        else:
            self.home("anchor", "remove")
        self._recorded = self.pinned_top or self.wanted or None

    def _note_all(self, texts):
        for text in texts or []:
            if text not in self.notes:
                self.notes.append(text)

    def _pinned(self, terminal):
        """⓪ — 준 닻이나 기록된 닻이 보이면 그 자리, 아니면 None(준 닻이면 멈추고, 기록된 닻이면 알린다)."""
        given = self.wanted is not None
        pin = self.wanted if given else self.recorded_anchor()
        if not pin:
            return None
        got = self.thread("anchor", "--path", pin, *(["--terminal", terminal] if terminal else []))
        self._note_all(got.get("notices"))
        if not got["needed"]:
            if given and not got.get("fallback"):  # 터미널이 멎어 닻을 쓰지 않는 프리셋으로 넘어갔으면 준 닻은 이번엔 쓰지 않는다
                raise Stop("--anchor %s — 터미널 프리셋 %s 는 탭을 걸 자리를 쓰지 않는다" % (pin, got["terminal"]))
            return None
        if got["anchor"]:
            self.pinned_top = got["anchor"]
            return got["anchor"]
        why = "Orca 에 안 보임" if got["checked"][0]["top"] else "git 작업 경로가 아님"
        if given:
            raise Stop("--anchor %s 는 탭을 걸 워크트리가 아니다(%s, %s 기기)%s" % (pin, why, self.machine, UNKNOWN_TREE if got["checked"][0]["top"] else ""))
        note = "기록된 닻 %s 을 쓸 수 없어(%s) 기존 규칙으로 탭 자리를 골랐다" % (pin, why)
        if note not in self.notes:
            self.notes.append(note)
        return None

    def _parent_anchors(self):
        """부모 닻 후보 — 부모 기록이 같은 기기의 플러그인 에이전트(kind agent)면 [부모의 기록된 닻(있으면), 부모 작업 경로]
        (부모 작업 경로는 터미널이 관리하는 워크트리일 때만 보인다 — 숨은 작업 경로면 조용히 지나간다). (후보, 부모 이름, 부모의
        기록된 닻). 손 세션 부모·다른 기기의 부모·부모 없음은 빈 후보. 못 읽으면 notes 에 한 줄 남기고 빈 후보."""
        if self._ups is not None:
            return self._ups
        self._ups = ([], None, None)
        try:
            row = self.parent_row
            if row is False:
                row = parent.get(self) if self.exists and self.home("show")["exists"] else None
            if row and row.get("kind") == "agent" and row.get("machine") == self.machine:
                above = Agent(row["name"], row["machine"])
                pin = above.recorded_anchor()
                self._ups = (([pin] if pin else []) + [above.folder], row["name"], pin)
        except Stop as stop:
            note = "부모 닻을 읽지 못해 기존 규칙으로 탭 자리를 골랐다 — %s" % " ".join(str(stop).split())[:300]
            if note not in self.notes:
                self.notes.append(note)
        return self._ups

    def _tell_parent_pin(self, got, name, pin):
        """부모의 기록된 닻이 보이지 않아 그 뒤 차례로 골랐으면 notes 에 한 줄."""
        rows = got["checked"]
        at = next((i for i, row in enumerate(rows) if os.path.normpath(row["path"]) == os.path.normpath(pin)), None)
        chosen = next((i for i, row in enumerate(rows) if row["visible"]), None)
        if at is None or rows[at]["visible"] or (chosen is not None and chosen < at):
            return
        why = "터미널에 안 보임" if rows[at]["top"] else "git 작업 경로가 아님"
        note = "부모 %s 의 닻 %s 을 쓸 수 없어(%s) 다음 차례로 탭 자리를 골랐다" % (name, pin, why)
        if note not in self.notes:
            self.notes.append(note)

    def anchor(self, terminal=None, handle=None):
        """탭을 걸 자리. 프리셋이 닻을 쓰지 않으면(tmux) None. 고를 곳이 없으면 멈춘다(아무것도 만들기 전에 부른다).
        ⓪ 준 닻·기록된 닻이 보이면 그 자리(_pinned). 아니면 handle(이어 띄울 때 옛 탭의 손잡이)이면 그 탭이 걸린 워크트리가
        먼저(worker-thread anchor --handle). 그다음 부모 닻(_parent_anchors — 자식이 부모의 탭 자리 아래에 뜨게), 그다음 ① cwd ② 본
        저장소. 들인 에이전트(옮긴 에이전트 포함)는 제 저장소 자리(root — 들인 자리)가 부모 닻보다 먼저.
        고르기 전에 그 기기의 본 저장소에서 탭을 열 수 있게 준비한다(worker-thread prepare — 같은 기기든 다른 기기든 같은 길,
        이번에 준비했으면 notes 에 한 줄)."""
        key = (terminal or "", handle or "")
        if key in self.anchors:
            return self.anchors[key]
        if self.root:  # 그 기기의 본 저장소에서 탭을 열 수 있게(orca 면 등록 — 이미 있으면 그대로) — 닻을 고르기 전에
            ready = self.thread("prepare", "--path", self.root, *(["--terminal", terminal] if terminal else []))
            self._note_all(ready["notices"])
        pinned = self._pinned(terminal)
        if pinned:
            self.anchors[key] = pinned
            return pinned
        paths = []
        if self.local:
            try:
                paths.append(os.getcwd())
            except OSError:
                pass  # 부른 자리가 지워졌다 — 본 저장소 자리만 본다
        if self.root:
            paths.append(self.root)
        if self.adopted:
            paths.reverse()  # 들인 에이전트는 그 저장소 아래가 먼저
        ups, up_name, up_pin = self._parent_anchors()
        paths = paths[:1] + ups + paths[1:] if self.adopted else ups + paths
        args = ["anchor"]
        for path in paths:
            args += ["--path", path]
        if handle:
            args += ["--handle", handle]
        if terminal:
            args += ["--terminal", terminal]
        got = self.thread(*args)
        self._note_all(got.get("notices"))
        if not got["needed"]:
            self.anchors[key] = None
            return None
        if up_pin:
            self._tell_parent_pin(got, up_name, up_pin)
        if not got["anchor"]:
            seen = "; ".join("%s(%s)" % (row["path"], "Orca 에 안 보임" if row["top"] else "git 작업 경로가 아님")
                             for row in got["checked"]) or "후보 없음"
            raise Stop("탭을 걸 Orca 워크트리가 없다 — 이 저장소를 Orca에 등록하거나 Orca 워크트리 안에서 부른다"
                       "(%s 기기에서 본 자리: %s)" % (self.machine, seen))
        self.anchors[key] = got["anchor"]
        return got["anchor"]

    def kept_terminal(self):
        """가장 최근 기록된 세션의 터미널 프리셋(이어 띄울 때 쓸 것). 작업 경로·홈·기록이 없으면 None."""
        if not self.exists or not self.home("show")["exists"]:
            return None
        sid = self.latest()
        if not sid:
            return None
        kept = self.home("terminal", "get", "--id", sid)
        return kept["terminal"] if kept["found"] else None

    def state(self, sid=None):
        return self.home("state", "get", *(["--id", sid] if sid else []))

    def mark(self, sid, state, pid, what=None, note=None):
        """우리의 상태(starting·stopping)를 맡은 프로세스와 함께 적는다. 그 프로세스는 이 기기에서 돈다.
        what: 그 프로세스가 하려는 일(기다림 스크립트의 뒤 일 — stop·restart·remove·rotate). note: 붙여 둘 한 줄(대상 토큰 등)."""
        self.home("state", "put", "--id", sid, "--state", state, "--pid", str(pid),
                  "--pid-exec-prefix", json.dumps(rest.LOCAL), *(["--what", what] if what else []),
                  *(["--note", note] if note else []))

    def unmark(self, sid):
        self.home("state", "remove", "--id", sid)

    def news(self, sid=None):
        """마지막 기다림의 결과(결과 칸 last — rest.result_row 꼴 또는 None)와, 실패했거나 살핌이 낡은 표지를 이어받았는데(what takeover)
        아직 알리지 않았으면 (세션 id, 알림 글) 아니면 None. sid 를 안 주면 가장 최근 기록된 세션. 못 읽어도 멈추지 않는다((None, None))."""
        try:
            if not self.exists or not self.home("show")["exists"]:
                return None, None
            sid = sid or self.latest()
            if not sid:
                return None, None
            got = self.home("result", "get", "--id", sid)
        except Stop:
            return None, None
        last = rest.result_row(got)
        if last and not got.get("told"):
            if last["outcome"] == "failed":
                return last, (sid, LAST_FAILED % (last["what"], last["written_at"], last["detail"] or "-"))
            if last["outcome"] == "done" and handoff.unfinished(last.get("handoff")):
                return last, (sid, handoff.TOLD % (last["written_at"], last["detail"] or "-"))
            if last["what"] in (look.TAKEOVER, look.TAKEOVER_HELD) and last["detail"]:  # 살핌이 낡은 표지를 거둔 일 — 그 한 줄
                return last, (sid, last["detail"])
        return last, None

    def told(self, news, out):
        """알릴 것(news 의 둘째 값)이 있으면 결과 out 의 notices 앞에 싣고 알렸다고 적는다(다음에는 알리지 않는다 — 홈이 없어졌으면
        적지 않는다). out 을 돌려준다."""
        if news:
            out["notices"] = [news[1]] + list(out.get("notices") or [])
            try:
                self.home("result", "told", "--id", news[0])
            except Stop:
                pass
        return out

    def check_closable(self, verb):
        """작업 경로를 닫을 수 있는지(workspace check — 커밋 안 된 변경, 적어 둔 바탕이 그 저장소에 있는지, 바탕에 합쳐졌는지)와
        그 홈을 쓰는 다른 Claude 가 없는지 — 안 되면 아무것도 하기 전에 멈춘다. verb: 멈춘 글의 "아무것도 <verb> 않았다"."""
        if self.adopted:
            return  # 들인 에이전트는 등록만 푼다(작업 경로·홈을 닫지 않는다)
        if self.home("show")["exists"]:
            shared = self.home("meta")["others"]  # 이 에이전트의 것은 아니어도 이 홈을 쓰는 Claude — 홈을 치우면 안 된다
            if shared:
                raise Stop("이 홈을 쓰는 다른 Claude 가 살아 있다: %s — 그 세션을 내린 뒤에 치운다(아무것도 %s 않았다)"
                           % (", ".join("%s(pid %s)" % (row["cwd"], row["pid"]) for row in shared), verb))
        judged = self.workspace("check")
        if not judged["closable"]:
            raise Stop("작업 경로를 닫을 수 없어 아무것도 %s 않았다: %s" % (verb, judged["reason"]))

    def result(self, sid, what, outcome, detail=None, handed=None):
        """handed: 교대 직전 인계 걸음의 결과(handoff 꼴) — 결과 기록의 handoff 칸."""
        args = ["result", "put", "--id", sid, "--what", what, "--outcome", outcome]
        if detail:
            args += ["--detail", _one_line(detail)]
        if handed is not None:
            args += ["--handoff", json.dumps(handed, ensure_ascii=False)]
        self.home(*args)

    def latest(self):
        """가장 최근 기록된 세션 id(띄우기에 성공해 토큰 이름이 적힌 것 가운데 written_at 이 가장 늦은 것), 없으면 None."""
        rows = [row for row in self.home("records")["records"] if row["token"]]
        if not rows:
            return adopt.session(self)  # 들인 에이전트는 들일 때 적은 세션
        return max(rows, key=lambda row: row["written_at"] or "")["id"]

    def has_conversation(self, sid):
        return self.home("transcript", "--id", sid)["found"]

def _ignore(*_):
    """SIGTERM 을 받아 넘기는 손잡이. SIG_IGN 은 exec 를 지나 자식에게 물려져(그 뒤 띄운 띄움 스크립트·터미널 서버가
    SIGTERM 을 못 받는다) 쓰지 않는다 — 손잡이는 exec 때 기본으로 돌아간다."""


def _stopped(closed):
    """stop 의 한 줄: 내림 + 탭을 어떻게 했는지, 알림이 있으면 덧붙인다."""
    if not closed:
        return "내림"
    tab = closed["tab"]
    if tab["closed"]:
        done = "내림, 탭 닫음"
    elif tab["gone"]:
        done = "내림, 탭은 이미 없음"
    else:
        done = "내림, 탭은 남음"
    if closed["notices"]:
        done += " — 알림: " + " / ".join(closed["notices"])
    return done

# 뒤처리 — 내린 뒤 이어서 할 일 ----------------------------------------------------

def follow(agent, sid, then, token_name=None, closed=None):
    """내린 뒤 이어서 할 일. 한 일을 한 줄로(closed: stop 의 탭 정리 결과).
    restart·rotate: 같은 대화로 다시 띄우고(up.launch) 토큰을 갈아 같은 대화로 띄웠으면(새 대화가 아니고 토큰 이름이 바뀜) 글 한 줄
    (agent.nudged). remove: discard(못 닫으면 내려간 채 남김 — down.leave_down). stop: 살핌 프로세스도 내린다(down.end_watch)."""
    agent.nudged = False
    if then in ("restart", "rotate"):
        before = agent.home("token", "get", "--id", sid)
        got = up.launch(agent, sid, True, launch_model(), token_name if then == "rotate" else None)
        if then == "restart":
            line = ("%s(새 세션 %s, 토큰 %s)" % (FRESH, got["session_id"], got["token"]) if got["fresh"]
                    else "이어 띄움(%s, 토큰 %s)" % (got["tab"], got["token"]))
        else:
            line = ("토큰 %s 로 %s(새 세션 %s)" % (got["token"], FRESH, got["session_id"]) if got["fresh"]
                    else "토큰 %s 로 이어 띄움(%s)" % (got["token"], got["tab"]))
        old = before["name"] if before["found"] else None
        if old and old != got["token"] and not got["fresh"]:
            agent.nudged, why = _nudge(agent, old, got["token"])
            if agent.nudged:
                line += " — 이어 가라는 글 보냄"
            else:
                agent.notes.append(NUDGE_FAILED % why)
                line += " — " + NUDGE_FAILED % why
        return line
    if then == "remove":
        try:
            discard(agent)
        except Stop as stop:
            left = down.leave_down(agent, sid)
            raise Stop("%s — %s%s" % (LEFT_DOWN, stop, (" — 알림: " + " / ".join(left)) if left else ""))
        return adopt.RELEASED if agent.adopted else "치움"
    line = _stopped(closed)
    try:
        down.end_watch(agent)
    except Stop as stop:
        agent.notes.append("살핌 프로세스를 내리지 못했다 — %s" % _one_line(stop))
        line += " — " + agent.notes[-1]
    return line


def _nudge(agent, old, new):
    """옮긴 뒤 그 에이전트에게 글 한 줄(NUDGE). (보냈는가, 못 보낸 까닭)."""
    return _say(agent, NUDGE % (old, new))


def _say(agent, text):
    """다시 띄운 그 에이전트에게 글 한 줄 — 받을 준비(받은 편지함 소켓)가 될 때까지 START_WAIT 안에서 다시 해 본다.
    (보냈는가, 못 보낸 까닭)."""
    end = time.time() + tuning.seconds(up.START_WAIT)
    while True:
        try:
            send(agent.name, text, NUDGE_FROM, agent.machine, attach=False)
            return True, None
        except Stop as stop:
            if time.time() >= end:
                return False, _one_line(stop)
            time.sleep(tuning.seconds(rest.CHECK))


def _killed(agent, what, rows, again, relaunched, tell_parent=True):
    """세션을 내리며 살아 있던 일(rows)을 죽였을 때 — 부모에게 한 줄(parent.deliver, tell_parent), 다시 띄웠으면 그 세션에도
    다시 걸 재료(again — 셸마다 자르지 않은 명령·자리·출력 파일, work.running). 못 보내도 멈추지 않고 agent.notes 에 한 줄씩."""
    listed = work.shown(rows)
    if tell_parent:
        try:
            row = parent.get(agent)
            if row is not None:
                parent.deliver(row, work.TELL_PARENT % (agent.name, what, listed), NUDGE_FROM)
        except Stop as stop:
            agent.notes.append("부모에게 죽인 일을 알리지 못했다 — %s" % _one_line(stop))
    if relaunched:
        sent, why = _say(agent, work.TELL_SESSION % (what, "\n".join(again or rows)))
        if not sent:
            agent.notes.append("다시 뜬 세션에 죽인 일을 알리지 못했다 — %s" % why)


def _relaunch_failed(agent, sid, what, launching, stop):
    """내렸다 다시 띄우기(restart·rotate)가 실패했을 때 — 부모에게 바로 한 줄(parent.deliver), launching(내린 뒤 다시 띄우다 실패)이면
    사람에게도 Discord 알림 한 건(notify send — 열쇠는 그 세션·시각이라 실패마다 한 건). 못 보내도 멈추지 않는다 — 까닭은 돌려준다
    ([<못 보낸 까닭>…], 결과 기록 detail 에 붙인다)."""
    why = _one_line(stop)
    try:
        now = agent.state(sid)["state"]
    except Stop as error:
        now = "모름(%s)" % _one_line(error)
    missed = []
    to = None
    try:
        to = parent.get(agent)
        if to is not None:
            text = (RELAUNCH_FAILED % (agent.name, what, why, now, agent.name) if launching
                    else STOP_FAILED % (agent.name, what, why, now, agent.name, agent.name))
            parent.deliver(to, text, look.ALERT_FROM)
    except Stop as error:
        missed.append("부모에게 알리지 못했다 — %s" % _one_line(error))
    if launching:
        name = re.sub(r"[^a-z0-9._-]", "-", agent.name.lower())[:40]
        key = "agent-relaunch.%s.%s.%d" % (name, sid[:8], int(time.time()))
        try:
            packages.ok("notify", ["send", "--key", key, "--from", agent.name, "--title", RELAUNCH_TITLE % (agent.name, what),
                                   "--body", RELAUNCH_BODY % (why, now, to["name"] if to else "없음")])
        except Stop as error:
            missed.append("사람에게 알리지 못했다(notify) — %s" % _one_line(error))
    return missed


# 명령 ------------------------------------------------------------------------

def start(name, branch=None, base=None, machine=None, token=None, terminal=None, prompt=None, new=False,
          model=None, env=None, tell=True, parent_name=None, old_tty=None, anchor=None):
    """tell: 마지막 기다림이 실패했으면 결과 notices 에 한 번 알린다(안에서 부를 때는 끈다).
    새로 만들 때(홈이 없을 때) 부모를 적는다 — parent_name(--parent), 아니면 부른 쪽(libs/parent.py). 모르면 만들기 전에 멈춘다.
    anchor(--anchor): 이번 닻 — 보이지 않으면 만들기 전에 멈추고, 띄우기 전에 에이전트 기록에 남긴다("" 면 지운다)."""
    model = launch_model(model)  # 무엇을 만들기 전에 — fable 이면 여기서 멈춘다
    env = check_env(env)  # 무엇을 만들기 전에 — 받지 않는 이름이면 여기서 멈춘다
    fence = area.of(name) or {}  # 무엇을 만들기 전에 — 영역 칸의 꼴이 틀리면 여기서 멈춘다
    agent = Agent(name, machine)
    fresh = not agent.exists or not agent.home("show")["exists"]
    row = parent.decide(parent_name) if fresh else None  # 무엇을 만들기 전에 — 부른 쪽을 모르면 여기서 멈춘다
    if fresh:
        agent.parent_row = row  # 기록은 홈을 연 뒤에 쓴다 — 닻(부모 닻)은 적을 값으로 고른다
    news = agent.news()[1] if tell else None
    agent.want_anchor(anchor)
    agent.anchor(terminal or (None if new else agent.kept_terminal()))  # 탭을 걸 곳이 없으면 만들기 전에 멈춘다
    made = []
    notices = list(agent.notes)  # 멈추지 않고 이어 간 것 중 알릴 것(결과 notices) — 탭 자리 준비(저장소 등록)부터
    if parent_name and not fresh:
        notices.append(parent.ONLY_NEW % name)
    if not agent.exists:
        if not branch:
            raise Stop("작업 경로가 없다(%s) — 새로 열려면 --branch 를 준다" % agent.folder)
        opened = packages.ok("workspace", ["open", name, "--branch", branch, "--machine", agent.machine]
                             + (["--base", base] if base else []))
        made.append("workspace")
        adopted = opened.get("adopted")
        if adopted:  # 이미 있던 가지를 넘겨받았다 — 만든 것이 아니므로 치울 때 지우지 않고 원래 커밋으로 되돌린다
            agent.back_to = adopted["from"]
            notices.append("이미 있던 가지 %s(다 합쳐짐)를 %s 끝으로 옮겨 열었다(%s → %s)"
                           % (opened["branch"], opened["base"], adopted["from"][:12], adopted["to"][:12]))
        agent.refresh(agent.machine)
        if not agent.local:  # 다른 기기 — 그 기기에서 remove 가 합쳐졌는지 가릴 바탕을 맞춘다(만든 것이 아니라 치울 때 걷지 않는다)
            notice = send_base(opened["base"], agent.machine)[1]
            if notice:
                notices.append(notice)
    elif branch and agent.branch != branch:
        raise Stop("작업 경로가 이미 다른 브랜치로 열려 있다(%s) — 준 브랜치 %s" % (agent.branch, branch))
    handed = {"settings": None, "studio": None}  # 자식을 처음 만들 때만 채운다(다시 띄울 때는 물려주지 않는다)
    written = None
    try:
        if not agent.home("show")["exists"]:
            handed["settings"], handed["studio"] = agent.open_home(made, notices)
        if row:  # 새 홈의 기록 자리에 — 실패해서 홈을 치우면 같이 없어진다
            written = parent.put(agent, row, parent.BY_START)["parent"]
        seen = agent.state()
        if seen["state"] != "absent":
            raise Stop("이미 돌고 있다(상태 %s, 세션 %s)" % (seen["state"], seen["id"]))
        agent.keep_anchor()
        if env:  # 에이전트 기록(홈)에 남긴다 — 다시 띄울 때(restart·rotate·살핌)도 launch 가 읽어 넣는다
            agent.home("env", "put", *[x for pair in env for x in ("--pair", pair)])
        fenced = area.fence(agent, notices, fence)  # 영역 울타리 — 띄우기 전에 홈 settings 에(세팅에서 빠졌으면 우리 칸을 걷는다)
        previous = None if new else agent.latest()
        sid = previous or str(uuid.uuid4())
        got = up.launch(agent, sid, bool(previous), model, token, terminal, prompt, old_tty=old_tty)
    except Stop as stop:
        notes = _undo_made(agent, made)
        raise up.again(stop, "%s%s" % (stop, ("\n치움: " + "; ".join(notes)) if notes else ""))
    notices.extend(t for t in agent.notes if t not in notices)  # 띄우며 알릴 것(옛 탭을 닫지 않은 까닭 등)
    got["made"] = made
    got["fence"] = fenced
    got["parent"] = written or parent.peek(agent, notices)
    got["watch"] = up.attach(agent, notices)
    adopt.tell_missing(agent, notices)  # 들인 홈에 플러그인 묶음이 빠졌으면 알리기만(채우지 않는다)
    got["notices"] = notices
    got.update(handed)
    return agent.told(news, got)


def _undo_made(agent, made):
    notes = []
    for what in reversed(made):
        try:
            if what == "studio":
                packages.ok("agent-home", ["marketplace", "drop", "--dir", agent.handed["studio"],
                                           "--exec-prefix", agent.prefix])
                notes.append("물려준 모음(%s)" % agent.handed["studio"])
            elif what == "settings":
                put = agent.handed["settings"]
                packages.ok("workspace", ["drop-file", settings.RELATIVE, "--machine", agent.machine]
                            + (["--made", put["made"]] if put.get("made") else []))
                notes.append("물려준 세팅 파일")
            elif what == "home":
                agent.home("close")
                notes.append("홈")
            elif what == "workspace" and agent.keep_branch:
                agent.workspace("close", "--keep-branch")
                notes.append("작업 경로(가지 %s 는 그대로 둠)" % agent.branch)
            elif what == "workspace" and agent.back_to:
                agent.workspace("close", "--back-to", agent.back_to)
                notes.append("작업 경로(가지 %s 는 지우지 않고 %s 로 되돌림)" % (agent.branch, agent.back_to[:12]))
            elif what == "workspace":
                agent.workspace("close")
                notes.append("작업 경로")
        except Stop as stop:
            notes.append("%s 치우기 실패(%s)" % (what, _one_line(stop)))
    return notes


def stop(name, machine=None, force=False, cancel=False, then=None, token_name=None, tell=True, anchor=None):
    """then: None(내리기만)·restart·remove·rotate. 기본은 기다림 스크립트를 떼어 내고 바로 돌아온다.
    tell: 마지막 기다림이 실패했으면 결과 notices 에 한 번 알린다(안에서 부를 때는 끈다).
    anchor(restart --anchor): 내리기 전에 보이는 자리인지 보고 에이전트 기록에 남긴다("" 면 지운다) — 이어 띄우는 길(기다림 스크립트·
    --force·내려가 있던 길)은 모두 그 기록을 읽어 그 아래 새 탭으로 옮긴다(옛 탭은 worker-thread 가 닫는다)."""
    if then in ("restart", "rotate") and not cancel:
        launch_model()  # 이어 띄울 모델이 fable 이면 내리기 전에 멈춘다
    agent = Agent(name, machine)
    if then == "restart" and not cancel and anchor is not None:
        _refuse_busy(agent.state(), force)  # 거절될 restart 는 기록을 바꾸지 않는다
        if not agent.exists or not agent.home("show")["exists"]:
            raise Stop("닻을 기록할 홈이 없다(%s)" % agent.folder)
        agent.want_anchor(anchor)
        if anchor:
            agent.anchor(agent.kept_terminal())  # 보이지 않으면 내리기 전에 멈춘다
        agent.keep_anchor()
    news = agent.news()[1] if tell else None
    out = _stop(agent, force, cancel, then, token_name)
    if then == "restart":
        notices = out.setdefault("notices", [])
        # 갈아 태우기 실패 등 agent.notes(--force 의 _now 는 이미 실었다 — 기본 길·내려가 있던 길도 같게)
        notices.extend(t for t in agent.notes if t not in notices)
        adopt.tell_missing(agent, notices)
    return agent.told(news, out)


def _stop(agent, force, cancel, then, token_name):
    """stop·restart·remove(와 막혀 바로 옮기는 rotate)의 갈래: restart 면 살핌 갈아 태우기(up.renew)와 상태 다시 읽기
    → 걸린 기다림(취소·--force 면 걷기) → 내려가 있으면 바로 뒤 일 / 기본은 기다림 스크립트(wait_and_stop — rest → down → follow)
    / --force 면 바로(_now)."""
    name = agent.name
    seen = agent.state()
    if then == "restart" and not cancel:
        # 살핌도 지금 코드로(판을 반영한 뒤 restart 만으로 — 떠 있던 살핌은 내리고 새로). 다시 뜨는 동안에도 살핌은 붙어 있다.
        # 내려가 있으면 내리기만 하고 아래 start 가 새로 붙인다.
        # 거절될 restart 는 갈아 태우지 않는다: 걸린 기다림·띄우는 중이면 Claude 가 내려가 있을 수 있고, 그때
        # attach 는 새로 띄우지 않아 살핌 없이 남는다 — 갈아 태우기 앞에서 한 번 거절을 본다.
        _refuse_busy(seen, force)
        # 판정은 갈아 태운 뒤 다시 읽은 값으로 한 번 더 — 옛 살핌은 SIGTERM 을 받고도 하던 한 번 보기를 마친 뒤 끝나고(CANCEL_WAIT 안,
        # 넘기면 renew 가 멈춘다) 그 보기가 기다림 스크립트를 걸었을 수 있다. 앞서 읽은 값으로 판정하면 둘째 기다림을 겹쳐 건다(인계·
        # 내리기·띄우기 두 번). 그때 거절해도 살핌은 이미 새로 붙었다(앞서 읽은 상태는 Claude 가 떠 있음).
        up.renew(agent, agent.notes, seen)
        seen = agent.state()
    sid = seen["id"]
    waiting = look.pending(seen)
    if cancel:
        if not waiting:
            raise Stop("취소할 기다림이 없다(상태 %s)" % seen["state"])
        return rest.cancel(agent, sid, waiting)
    if then == "remove" and seen["state"] != "absent":
        agent.check_closable("내리지")  # 무엇을 내리기 전에 — 못 닫을 것을 알면 기다림·내림 없이 여기서 멈춘다
    _refuse_busy(seen, force)
    if waiting:
        rest.cancel(agent, sid, waiting)
        seen = agent.state(sid)
        _refuse_busy(seen, force)
    if seen["state"] == "absent":
        if then in ("restart", "remove"):
            done = start(name, machine=agent.machine, tell=False) if then == "restart" else discard(agent)
            return {"name": name, "was": "absent", "then": then, "done": done}
        return {"name": name, "was": "absent", "stopped": False}
    if not force:
        held = work.notice(agent, sid, work.FORCE_HINT)  # 살아 있는 일이 있으면 미룬다고 알린다(기다림 스크립트가 그 일이 끝날 때까지 기다린다)
        out = rest.spawn(agent, sid, then, token_name)
        if held:
            out["notices"] = [held] + list(out.get("notices") or [])
        return out
    return _now(agent, sid, then, token_name)


def _refuse_busy(seen, force):
    """걸린 기다림(--force 가 아니면 — --force 는 걷는다)·띄우는 중이면 멈춘다. restart 는 갈아 태우기 앞과 뒤에 두 번 본다."""
    waiting = look.pending(seen)
    if waiting and not force:
        raise Stop("이미 내리는 중이다(기다림 pid %d) — 취소는 --cancel, 바로 내리려면 --force" % waiting["pid"])
    if not waiting and seen["state"] == "starting":
        raise Stop("띄우는 중이다(세션 %s) — 끝난 뒤 내린다" % seen["id"])


def _now(agent, sid, then, token_name):
    """바로 내리기(--force)·막혀 바로 옮기기의 몸통 — 조합: [다시 띄우는 중 표지] → 내리기(down) → 뒤 일(follow) → 결과 기록."""
    relaunch = then in ("restart", "rotate")
    rows, _, again = work.running(agent, sid)  # 바로 내리면 함께 죽을 일 — 내린 뒤 알린다(다시 뜬 세션에는 다시 걸 재료)
    if relaunch:
        # 내리기 전에 '다시 띄우는 중'(starting) 표시 — 내린 뒤 launch 가 표시를 걸기까지 빈 틈이 있으면 살핌 프로세스가 그 사이
        # 두 번 잇따라 absent 를 보고 뜻밖에 내려간 것으로 여겨 겹쳐 띄우려 한다. 겹친 stop 도 "띄우는 중"으로 막힌다.
        agent.mark(sid, "starting", os.getpid())
    launching = watched = False
    try:
        if not relaunch:
            # 다시 띄우지 않을 것이면 살핌부터 내린다 — 내려간 것을 뜻밖의 일로 보고 다시 띄우지 않게
            try:
                watched = down.end_watch(agent)[0] is not None
            except Stop:
                pass  # 내리기는 그대로 — 못 내린 살핌은 follow 가 다시 내려 보고 알린다
        # stop 만 탭을 닫는다 — restart·rotate 는 같은 탭(SIGTERM 에 안 끝나면 강제로 — worker-thread stop --kill), remove 는 discard 가
        closed = down.stop_now(agent, sid, close_tab=then is None, kill=relaunch)
        launching = True
        detail = follow(agent, sid, then, token_name, closed)
    except Stop as stop:
        if relaunch:
            try:
                agent.unmark(sid)
            except Stop:
                pass
            if then == "rotate":  # 막혀 바로 옮긴 rotate 는 사람이 부르지 않았을 수 있다 — 손 restart --force 는 부른 쪽이 오류로 본다
                missed = _relaunch_failed(agent, sid, then, launching, stop)
                if missed:
                    raise Stop("%s — %s" % (stop, " / ".join(missed)))
        elif watched:
            up.attach(agent, [])  # 내리지 못해 아직 떠 있으면 살핌을 되돌린다(내려갔으면 붙이지 않는다)
        raise
    if agent.stopped_how.get(sid) == "killed":
        agent.notes.append(KILLED_OLD)
        detail = "%s — %s" % (detail, KILLED_OLD)
    if rows:
        agent.notes.insert(0, work.FORCED % work.shown(rows))
        # 막혀 바로 옮긴 rotate(사람이 부르지 않았을 수 있다)는 부모에게도 — 손 --force 는 부른 쪽이 notices 로 본다
        _killed(agent, then or "stop", rows, again, relaunch, tell_parent=then == "rotate")
        detail = "%s — %s" % (detail, agent.notes[0])
    if then != "remove":
        agent.unmark(sid)
        agent.result(sid, then or "stop", "done", detail)
    out = {"name": agent.name, "session_id": sid, "then": then, "forced": True, "done": detail}
    if relaunch:
        out["nudged"] = agent.nudged
    if closed:
        out.update(closed)
    if agent.notes:
        out["notices"] = list(out.get("notices") or []) + agent.notes
    return out


def wait_and_stop(job):
    """기다림 스크립트(waiter.py)의 몸통 — 조합: stopping 표시 → 쉴 때까지(rest) → 뒤 일이 rotate 면 교대 직전 인계 한 턴(handoff —
    그 턴이 끝나 쉴 때까지, 상한을 넘으면 그대로 내린다) → 살아 있는 일이 끝날 때까지(work) → 뒤 일이 rotate 면 내리기 바로 전 다시
    판정(_recheck — keep·none 이면 내리지 않고 거둔다, to 가 바뀌면 새 to 로) → 내리기(down) → 뒤 일(follow) → 결과 기록(handoff 칸에
    인계 결과).
    인계 턴까지는 SIGTERM 을 취소로 받고(기다리는 사이 토큰이 막혀 rotate 가 걷을 때 등), 내리기 시작한 뒤에는 받지 않는다."""
    cancelled = []
    signal.signal(signal.SIGTERM, lambda *_: cancelled.append(True))
    asked = lambda: bool(cancelled)  # noqa: E731
    agent = Agent(job["name"], job["machine"])
    sid, then = job["sid"], job.get("then")
    what = then or "stop"
    relaunch = then in ("restart", "rotate")
    handed, wait, worked, stopping, launching = None, 0, None, False, False
    token_name, rechecked = job.get("token"), None
    try:
        target = look.TARGET % job["token"] if job.get("token") else None
        agent.mark(sid, "stopping", os.getpid(), what, target)
        claude = rest.until_rest(agent, sid, asked)
        if claude and then == "rotate":
            handed, wait, claude = handoff.before_turn(agent, sid, claude, asked)
        if claude:  # 살아 있는 일(하위 에이전트·백그라운드 셸)이 끝날 때까지 — 상한을 넘기면 그대로 내리고 죽인 일을 알린다
            # 미루는 동안 표시의 note 를 그 단계 한 줄로 갈아 적는다(같은 pid — 원래 note 인 대상 토큰은 뒤에 붙여 둔다)
            relabel = lambda line: agent.mark(sid, "stopping", os.getpid(), what,  # noqa: E731
                                              "%s, %s" % (line, target) if target else line)
            worked, claude = work.until_done(agent, sid, claude, asked, relabel,
                                             work.CANCEL_HINT if then == "rotate" else work.FORCE_HINT)
        if claude is None:  # 취소(--cancel, 막혀 rotate 가 걷음)
            agent.unmark(sid)
            agent.result(sid, what, "cancelled", "취소됨(--cancel)", handed)
            return
        if then == "rotate" and claude != "absent":  # 내리기 바로 전 다시 판정 — 기다리는 사이 그 창이 풀렸으면 옮기지 않는다
            token_name, withdraw, rechecked = _recheck(agent, sid, token_name)
            if withdraw:
                _withdraw(agent, sid, withdraw, handed)
                return
            if asked():  # 다시 판정하는 사이(몇 초) 취소됐다 — 막혀 rotate 가 걷음 등
                agent.unmark(sid)
                agent.result(sid, what, "cancelled", "취소됨(--cancel)", handed)
                return
        signal.signal(signal.SIGTERM, _ignore)  # 내리기 시작한 뒤에는 취소하지 않는다
        stopping = True
        closed = None
        if claude != "absent" or then is None:  # 스스로 끝났어도 stop 이면 띄움 스크립트·탭은 닫는다
            # 다시 띄울 길이면 SIGTERM 에 안 끝나는 옛 Claude 를 강제로(worker-thread stop --kill) — 내려간 채 남기지 않는다
            closed = down.stop_now(agent, sid, close_tab=then is None, kill=relaunch)
        launching = True
        detail = follow(agent, sid, then, token_name, closed)
        if agent.stopped_how.get(sid) == "killed":
            detail = "%s — %s" % (detail, KILLED_OLD)
        if rechecked:
            detail = "%s — %s" % (detail, rechecked)
        if handed is not None:
            detail = "%s — %s" % (detail, handoff.line(handed, wait))
        if work.line(worked):
            detail = "%s — %s" % (detail, work.line(worked))
        if worked and worked["left"]:
            before = len(agent.notes)
            _killed(agent, what, worked["left"], worked.get("again"), relaunch)
            if agent.notes[before:]:
                detail = "%s — %s" % (detail, " / ".join(agent.notes[before:]))
        if then != "remove":
            agent.unmark(sid)
            agent.result(sid, what, "done", detail, handed)
    except Stop as stop:
        detail = stop if handed is None else "%s — %s" % (stop, handoff.line(handed, wait))
        try:
            agent.unmark(sid)
        except Stop:
            pass  # 홈이 없으면 적을 곳이 없다(remove 가 홈까지 치운 뒤 등)
        if relaunch and stopping:  # 내렸다 다시 띄우는 길의 실패 — 조용히 끝나지 않게 부모(와 사람)에게 바로
            missed = _relaunch_failed(agent, sid, what, launching, stop)
            if missed:
                detail = "%s — %s" % (detail, " / ".join(missed))
        try:
            agent.result(sid, what, "failed", detail, handed)
        except Stop:
            pass


def _recheck(agent, sid, first):
    """쉴 때를 기다려 옮기는 rotate 가 내리기 바로 전(쉼·인계 턴·살아 있는 일 기다림이 다 끝난 뒤) agent-auth check 를 다시 부른다 —
    기다리는 사이(수 분) 그 창이 리셋돼 풀렸으면 옮기지 않는다(2026-12-16 실측: 걸 때의 판정대로 옮겼다가 다음 살핌이 되돌리는 교대를
    다시 걸었다). (옮길 토큰 이름, 거둘 까닭 또는 None, 결과 detail 에 붙일 한 줄 또는 None).
    keep·none·switch 인데 to 가 지금 토큰이면 거둔다. switch 의 to 가 처음(first)과 다르면 새 to 로. 다시 판정을 못 하면(check 실패·
    못 잼 — measured false) 처음 판정대로."""
    try:
        token, judged = look.due(agent, sid)
    except Stop as stop:
        return first, None, RECHECK_FAILED % _one_line(stop)
    if judged.get("measured") is False:
        return first, None, RECHECK_FAILED % (judged.get("reason") or "못 잼")
    result, to = judged.get("result"), judged.get("to")
    if result in ("keep", "none") or (result == "switch" and to == token):
        why = "%s — %s" % (result, judged.get("reason") or "-")
        if result == "switch":
            why = "switch 인데 갈 토큰이 지금 토큰(%s)과 같다 — %s" % (token, judged.get("reason") or "-")
        return first, why, None
    if result == "switch" and to and to != first:
        return to, None, RECHECK_MOVED % (first, to, judged.get("reason") or "-")
    return first, None, None


def _withdraw(agent, sid, why, handed):
    """다시 판정이 옮기지 말라 했을 때 — 내리지 않고 기다림을 거둔다: 표시 정리, 결과 기록(what rotate, outcome cancelled),
    <홈>/watch.log 한 줄, 인계 글을 이미 보냈으면 그 세션에 거뒀다는 글 한 줄(send 와 같은 길, 못 보내도 실패 아님)."""
    detail = RECHECK_KEPT % why
    agent.unmark(sid)
    if handed and handed.get("sent"):
        try:
            send(agent.name, WITHDRAWN, handoff.FROM, agent.machine, attach=False)
        except Stop as stop:
            detail = "%s — %s" % (detail, WITHDRAWN_NOT_SENT % _one_line(stop))
    agent.result(sid, "rotate", "cancelled", detail, handed)
    _watch_line(agent, detail)


def _watch_line(agent, text):
    """그 에이전트의 <홈>/watch.log 에 한 줄 — 살핌의 줄과 같은 꼴('<적은 때> <줄>'), 그 기기에서 덧붙인다. 못 적어도 멈추지 않는다."""
    try:
        path = os.path.join(agent.home_path(), up.WATCH_LOG)
        line = "%s %s" % (time.strftime("%Y-%m-%dT%H:%M:%S%z"), _one_line(text))
        agent.there(["sh", "-c", 'printf "%s\\n" "$1" >> "$2"', "sh", line, path])
    except Stop:
        pass


def discard(agent):
    """absent 일 때만. 작업 경로를 닫을 수 있는지 먼저 보고(안 되면 아무것도 안 치운다) → 탭 → 홈 → 작업 경로 → 이 기기의 백업.
    작업 경로가 없어도(다른 기기로 옮겨 간 에이전트) 이 기기에 백업이 있으면 그것만 지운다. 들인 에이전트는 등록만 푼다."""
    if agent.adopted:
        return adopt.release(agent)
    if not agent.exists:
        if agent.home("backup", "show")["found"]:
            gone = agent.home("backup", "drop")
            return {"name": agent.name, "machine": agent.machine, "tabs": [], "home": False, "ignore_line": None,
                    "folder": None, "branch": None, "backup": gone["path"]}
        raise Stop("작업 경로가 없다: %s" % agent.folder)
    seen = agent.state()
    if seen["state"] != "absent":
        raise Stop("absent 일 때만 치운다(상태 %s)" % seen["state"])
    agent.check_closable("치우지")
    if agent.home("show")["exists"]:
        down.end_watch(agent)  # 홈을 치우기 전에 살핌 프로세스부터(남아 있으면 SIGTERM)
    shown = agent.home("show")
    closings = []
    if shown["exists"]:
        agent.notes.extend(tabs.sweep(agent))  # 전에 못 닫은 탭
        for row in agent.home("records")["records"]:
            args = ["close", "--home", shown["home"], "--session-id", row["id"]]
            if row["terminal"]:
                args += tabs.args_of(agent.home("terminal", "get", "--id", row["id"]))
            closed = agent.thread(*args)
            closings.append({"session_id": row["id"], "closed": closed["closed"], "gone": closed["gone"],
                         "launcher": closed["launcher"], "kept": closed.get("kept")})
            agent.notes.extend(t for t in closed.get("notices") or [] if t not in agent.notes)  # 닫지 않은 탭의 까닭
    home = agent.home("close")
    gone = agent.workspace("close")
    backup = agent.home("backup", "drop")  # 에이전트를 아예 지우면 이 기기의 백업도
    return {"name": agent.name, "machine": agent.machine, "tabs": closings, "home": home["removed"],
            "ignore_line": home["ignore_line"], "folder": gone["folder"], "branch": gone["branch"],
            "backup": backup["path"] if backup["removed"] else None}


def discard_named(name, machine=None):
    agent = Agent(name, machine)
    news = agent.news()[1]
    out = discard(agent)
    out.setdefault("notices", [])
    out["notices"].extend(t for t in agent.notes if t not in out["notices"])
    return agent.told(news, out)


def state(name, machine=None):
    agent = Agent(name, machine)
    seen = agent.state()
    notices = []
    watch = up.attach(agent, notices, seen)
    adopt.tell_missing(agent, notices)
    notices.extend(look.shown(agent, seen))  # 켜져 있는 살핌 알림(쓸 토큰 없음 등) — 부모가 없어도 보이게
    last, news = agent.news(seen["id"])
    hand = _hand_session(agent, machine, seen, notices)
    return agent.told(news, {"name": name, "machine": agent.machine, "state": seen["state"],
                             "waiting": look.waiting(agent, seen), "pending": look.pending_why(seen), "watch": watch,
                             "last": last, "parent": parent.peek(agent, notices), "hand_session": hand,
                             "notices": notices})


def _hand_session(agent, machine, seen, notices):
    """들이지 않은 손 세션인가 — 플러그인 에이전트(작업 경로·홈)도 들인 에이전트도 아니고 Claude 가 absent 로 보이는데, 세팅의 세션
    가리킴 표(agents.agent.sessions)에 그 이름이 있고 그 홈에 그 등록 이름으로 살아 있는 세션이 있으면 True(알림 한 줄). 이름으로
    프로세스를 찾을 근거는 그 표뿐이다 — 표에 없으면 가리지 않는다(False). 못 보면 멈추지 않고 False."""
    if machine or agent.adopted or seen["claude"]["state"] != "absent":
        return False
    try:
        if agent.exists and agent.home("show")["exists"]:
            return False
        point = upward.point_for(agent.name)
        if not point or upward.live(point)[0]["found"] < 1:
            return False
    except Stop:
        return False
    notices.append(HAND_SESSION)
    return True


def info(name, machine=None):
    agent = Agent(name, machine)
    out = {"name": name, "machine": agent.machine, "folder": agent.folder, "exists": agent.exists,
           "branch": agent.branch, "home": None, "state": None, "waiting": None, "pending": None, "session_id": None,
           "terminal": None,
           "handle": None,
           "token": None, "watch": dict(NO_WATCH), "backup": None, "last": None, "notices": [],
           "adopted": agent.adopted, "parent": None}
    kept = agent.home("backup", "show")
    if kept["found"]:
        out["backup"] = {"path": kept["path"], "written_at": kept["written_at"]}
    if not agent.exists:
        return out
    shown = agent.home("show")
    out["home"] = shown["home"] if shown["exists"] else None
    if not shown["exists"]:
        return out
    out["parent"] = parent.peek(agent, out["notices"])
    seen = agent.state()
    out["state"], out["waiting"], out["pending"] = seen["state"], look.waiting(agent, seen), look.pending_why(seen)
    out["watch"] = up.attach(agent, out["notices"], seen)
    sid = seen["id"] or agent.latest()
    out["session_id"] = sid
    out["notices"].extend(look.shown(agent, seen, sid))  # 켜져 있는 살핌 알림(쓸 토큰 없음 등)
    if sid:
        kept = agent.home("terminal", "get", "--id", sid)
        if kept["found"]:
            out["terminal"], out["handle"] = kept["terminal"], kept["handle"]
        token = agent.home("token", "get", "--id", sid)
        if token["found"]:
            out["token"] = token["name"]  # 이름만 — 값은 어디에도 없다
    out["last"], news = agent.news(sid)
    return agent.told(news, out)


def send(to, text, sender, machine=None, attach=True):
    """attach: 받는 쪽에 살핌 프로세스가 없으면 붙이고, 마지막 기다림이 실패했으면 결과 notices 에 한 번 알린다(옮긴 뒤 글처럼
    안에서 부를 때는 끈다)."""
    if not sender:
        raise Stop("--from 이 비었다")
    if not text:
        raise Stop("보낼 글이 비었다")
    agent = Agent(to, machine)
    news = agent.news()[1] if attach else None
    seen = agent.state()
    if seen["claude"]["state"] == "absent":
        raise NotRunning("받는 쪽(%s)이 돌고 있지 않다 — 띄우지 않는다" % to)
    meta = agent.home("meta", "--id", seen["id"])
    if not meta["running"] or not meta.get("socket"):
        raise Stop("받는 쪽(%s)의 받은 편지함 소켓을 찾지 못했다" % to)
    body = "[%s → %s] %s" % (sender, to, text)
    got = agent.thread("send", "--socket", meta["socket"], "--text", body, "--from", sender)
    if attach:
        up.attach(agent, [], seen)
    return agent.told(news, {"to": to, "from": sender, "route": "agent", "session_id": seen["id"],
                             "msg_id": got["msg_id"], "sent": got["sent"], "notices": []})


class NotRunning(Stop):
    """send 의 받는 쪽(플러그인 에이전트)이 돌고 있지 않다 — 부르는 쪽(send 명령)이 세팅의 세션 가리킴으로 다른 길을 본다."""


class Waiting(Stop):
    """이미 기다림이 걸려 있어 rotate 가 겹쳐 걸지 않았다 — rotate --all 은 실패가 아니라 waiting 으로 적는다.
    out: 그때까지의 rotate 결과(판정 칸)."""

    def __init__(self, message, out):
        Stop.__init__(self, message)
        self.out = out


def rotate(name, machine=None, attach=True, tell=None):
    """agent-auth check 에 묻고(look.due) 그 답대로만 움직인다(토큰을 고르거나 막는 판단은 여기 없다).
    switch 이고 지금 토큰이 막혔으면(blocked) 쉼을 기다리지 않고 바로 내려 이어 띄운다(_move_blocked) — 걸려 있던 rotate·restart
    기다림도 걷는다. 막히지 않은 switch 는 기다림 스크립트가 쉴 때를 기다려 인계 한 턴 뒤 옮긴다.
    attach: 손으로 부른 것 — 살핌 프로세스를 지금 코드로 다시 붙인다(up.renew). 살핌 프로세스가 스스로 부를 때는 끈다
    (자기를 내리게 된다). nudged: 옮긴 뒤 글을 보냈는가.
    tell: 마지막 기다림이 실패했으면 결과 notices 에 한 번 알린다(안 주면 attach 와 같다 — rotate --all 은 끈다)."""
    return rotate_agent(Agent(name, machine), attach, tell)


def rotate_agent(agent, attach=True, tell=None, seen=None):
    """rotate 와 같되 이미 읽은 자리(Agent)로 — 그 자리를 방금 본 쪽(rotate --all·살핌)이 다시 읽지 않게. seen: 방금 본 상태."""
    news = agent.news()[1] if (attach if tell is None else tell) else None
    return agent.told(news, _rotate(agent, attach, seen))


def _rotate(agent, attach, seen=None):
    seen = seen or agent.state()
    if seen["claude"]["state"] == "absent":
        raise Stop("돌고 있지 않다(상태 %s)" % seen["state"])
    notices = []
    if attach:
        up.renew(agent, notices, seen)
        # 갈아 태운 뒤 다시 읽는다 — 옛 살핌이 하던 한 번 보기(교대)를 마치는 사이 기다림을 걸었을 수 있다(_stop 의 restart 와 같다)
        seen = agent.state()
        if seen["claude"]["state"] == "absent":
            raise Stop("돌고 있지 않다(상태 %s)" % seen["state"])
    sid = seen["id"]
    token, judged = look.due(agent, sid)
    out = {"name": agent.name, "session_id": sid, "token": token, "result": judged["result"],
           "to": judged.get("to"), "reason": judged.get("reason"), "blocked": bool(judged.get("blocked")),
           "measured": judged.get("measured") is not False,
           "forced": False, "nudged": False, "handoff": None, "notices": notices}
    if judged["result"] == "keep":
        return out
    if judged["result"] == "none":
        out["note"] = "쓸 토큰 없음 — 돌던 것은 그대로 둔다"
        return out
    launch_model()  # 이어 띄울 모델이 fable 이면 내리기 전에 멈춘다
    # 걸린 기다림은 판정(look.due — agent-auth check, 토큰마다 요청이라 몇 초) 뒤에 다시 읽어 본다: 겹친
    # rotate 둘(살핌과 손, 손 둘)이 다 "기다림 없음"을 읽고 판정하는 사이 한쪽이 건 기다림을 다른 쪽이 못 봐 둘째를 겹쳐 걸었다.
    # 이 읽기에서 표시를 걸기(rest.spawn — 기다림 스크립트가 stopping 을 적는다)까지가 남는 틈이다(decisions "미룬 것").
    waiting = look.pending(agent.state(sid))
    if waiting and not (out["blocked"] and waiting.get("what") in look.TAKE_OVER):
        raise Waiting("이미 내리는 중이다(기다림 pid %d%s)" % (
            waiting["pid"], ", 뒤 일 %s — rotate 가 걷지 않는다" % waiting["what"] if waiting.get("what") else ""), out)
    if out["blocked"]:
        return _move_blocked(agent, out, waiting)
    held = work.notice(agent, sid, work.CANCEL_HINT)  # 살아 있는 일이 있으면 미룬다고 알린다(기다림 스크립트가 인계 턴 뒤 그 일이 끝날 때까지 기다린다)
    if held:
        notices.append(held)
    out["waiter"] = rest.spawn(agent, sid, "rotate", judged["to"])  # 쉴 때 옮기기 — 인계 한 턴은 기다림 스크립트가 쉴 때 한다
    out["handoff"] = (out["waiter"].get("result") or {}).get("handoff")  # 표시를 남기기 전에 끝났으면 그 결과
    return out


def _move_blocked(agent, out, waiting):
    """막혀 바로 옮기기 — 쉼을 기다리지 않고 restart --force 와 같은 stop 길(_stop → _now)로 내려 받은 토큰(to)으로 같은 대화를 이어
    띄운다(걸려 있던 rotate·restart 기다림은 그 길이 걷는다). 교대 직전 인계 턴은 넣지 않는다: 막힌 세션은 한도 대기에 서 있어 글을
    받아도 턴을 돌 수 없다(handoff.BLOCKED — 그 턴을 기다리면 상한까지 허비한다, decisions "교대 직전 인계 한 턴")."""
    if waiting:
        out["notices"].append(TAKEN % (waiting["what"], waiting["pid"]))
    out["handoff"] = handoff.skipped(handoff.BLOCKED)
    got = stop(agent.name, agent.machine, force=True, then="rotate", token_name=out["to"], tell=False)
    out["forced"] = True
    out["nudged"] = bool(got.get("nudged"))
    out["done"] = got.get("done") or "내려가 있었다 — 이어 띄우지 않았다"
    out["notices"].append(BLOCKED % (out["token"], out["to"]))
    out["notices"].extend(got.get("notices") or [])
    return out


def _row(name, result, got=None, reason=None):
    got = got or {}
    return {"name": name, "result": result, "from": got.get("token"), "to": got.get("to"),
            "forced": bool(got.get("forced")), "reason": reason or got.get("reason")}


def _rotated(name, got):
    """rotate 한 번의 결과 → --all 의 한 줄 결과 낱말."""
    if got["result"] in ("keep", "none"):
        return _row(name, "kept", got, got.get("note") and "%s — %s" % (got["reason"], got["note"]))
    if got["forced"]:
        return _row(name, "switched", got)
    waiter = got["waiter"]
    if waiter["waiting"]:
        return _row(name, "waiting", got)
    outcome = (waiter.get("result") or {}).get("outcome")  # 기다림이 표시를 남기기 전에 끝났다(쉬고 있었다)
    if outcome == "done":
        return _row(name, "switched", got)
    detail = (waiter.get("result") or {}).get("detail") or ""
    if outcome == "cancelled" and detail.startswith(RECHECK_KEPT.split("(")[0]):  # 내리기 직전 다시 판정이 거뒀다
        return _row(name, "kept", got, detail)
    return _row(name, "failed", got, (waiter.get("result") or {}).get("detail") or "기다림 스크립트가 바로 끝났다")


def rotate_all(machine=None, skip=None):
    """그 기기(안 주면 지금 기기)에서 이 플러그인으로 띄워 지금 떠 있는 에이전트를 모두 rotate 한다.
    찾는 법: workspace list 의 작업 경로 이름마다 agent-home 홈이 있고 Claude 가 떠 있는 것. 하나가 실패해도 이어 간다.
    skip: 부른 세션의 에이전트 이름 — 빼고 notices 에 한 줄(refuse_self 와 같은 까닭)."""
    listed = packages.ok("workspace", ["list"] + (["--machine", machine] if machine else []))
    rows, notices = [], []
    for name in listed["names"] + [n for n in adopt.names(listed["machine"]) if n not in listed["names"]]:
        if skip and name == skip:
            notices.append(look.SKIPPED_SELF % name)
            continue
        try:
            agent = Agent(name, listed["machine"])
            if not agent.exists or not agent.home("show")["exists"]:
                continue
            seen = agent.state()
            if seen["claude"]["state"] == "absent":
                continue
            # 방금 본 자리·상태를 그대로 넘긴다(rotate(name) 은 자리와 상태를 처음부터 다시 읽는다)
            rows.append(_rotated(name, rotate_agent(agent, tell=False, seen=seen)))
        except Waiting as busy:
            rows.append(_row(name, "waiting", busy.out, _one_line(busy)))
        except Stop as stop_:
            rows.append(_row(name, "failed", None, _one_line(stop_)))
    return {"machine": listed["machine"], "agents": rows, "notices": notices}


def fetch(name, branch=None, as_name=None, machine=None):
    """자식의 가지를 부모 자리(지금 기기의 본 저장소)로 받는다. 같은 자리면 그 가지의 지금 커밋만.
    받을 이름의 가지가 이미 있고 앞으로만 옮길 수 없으면(갈라짐) 덮어쓰지 않고 멈춘다."""
    agent = Agent(name, machine)
    adopt.refuse(agent, "fetch")
    if not agent.exists:
        raise Stop("작업 경로가 없다: %s (%s 기기)" % (agent.folder, agent.machine))
    branch = branch or agent.branch
    if not branch:
        raise Stop("작업 경로에 열린 가지가 없다(%s) — --branch 를 준다" % agent.folder)
    into = as_name or branch
    got = agent.workspace("fetch", "--branch", branch, "--into", into)
    if not got["taken"]:
        raise Stop("부모 자리에 가지 %s 가 이미 있고 앞으로만 옮길 수 없어 덮어쓰지 않았다(%s) — --as <다른 이름> 으로 받는다"
                   % (into, got["reason"]))
    return {"name": name, "machine": got["machine"], "folder": got["folder"], "branch": branch, "as": into,
            "sha": got["sha"], "fetched": got["fetched"], "moved": got["moved"], "root": got["root"]}


def reach(machine, branch=None, hand=False):
    """그 기기를 준비하고 닿는 법을 돌려준다(축 사이 약속 — STUDIO_REACH 가 부르는 명령). 늘 부를 때마다 place 에 물어 지금 설정을
    읽는다. 이 기기면 준비할 것 없이 빈 실행 앞머리와 이 본 저장소 자리. 다른 기기면 리드 쪽에서 닿는 방식으로만 ① 본 저장소가
    없으면 빈 저장소(workspace root --create — 원격 주소는 적어만 둠) ② 세팅 파일이 없으면 부모의 것을 통째로(start 의 물려주기와
    같은 hand_settings_to) ③ 모음이 없으면 지금 내용을, 우리가 보낸 사본이 옛 판이면 지금 판으로 바꿔(agent-home marketplace put —
    open --marketplace-dir 과 같은 코드, 홈은 안 만든다 — 긱은 리드가 관리하므로 리드의 판으로 돈다) ④ branch 를 주면 그 가지를 그 기기의 본 저장소로(workspace send, 앞으로만 — 갈라졌으면 멈춘다).
    hand(--hand-settings)면 ② 에서 있어도 부모의 것을 통째로 다시 둔다(옛 것은 백업 하나 — rehanded, 같으면 same). 아니면 있는 사본이
    부모 것과 다를 때(요약값만 견준다) 다시 물려주는 법을 notices 에 한 줄."""
    return _prepare(machine, branch, hand)[0]


def _prepare(machine, branch=None, hand=False):
    """reach 의 몸통 — (reach 결과, 이번에 둔 것 {"settings": put-file 결과 또는 None, "studio": 보낸 모음 폴더 또는 None}).
    move 가 같은 코드로 옮길 기기를 준비하고, 실패하면 이번에 둔 것만 치운다."""
    seen = packages.ok("workspace", ["root", "--machine", machine])
    shown = packages.ok("agent-home", ["marketplace", "show"])
    handed = {"settings": None, "studio": None}
    prepared = {"root": "present" if seen["exists"] else None, "settings": None, "settings_backup": None,
                "marketplace": None, "branch": None}
    out = {"machine": seen["machine"], "local": bool(seen["local"]), "exec_prefix": [], "root": seen["root"],
           "marketplace": shown["source"], "prepared": prepared, "notices": []}
    if seen["local"]:
        if not seen["exists"]:
            raise Stop("이 기기의 본 저장소가 없다: %s" % seen["root"])
        return out, handed
    if not seen.get("exec"):
        raise Stop("그 기기(%s)로 명령을 돌릴 길이 없다" % seen["machine"])
    if not seen["exists"]:
        seen = packages.ok("workspace", ["root", "--machine", machine, "--create"])
        prepared["root"] = "created"
    out["exec_prefix"] = seen["exec"]
    put_settings = hand_settings_to(seen["machine"], hand)
    prepared["settings"] = "handed" if put_settings["put"] else "present"
    if put_settings["put"]:
        handed["settings"] = put_settings  # 옮기다 실패하면 이번에 둔 것만 치운다(다시 물려준 것은 치우지 않는다)
    elif put_settings.get("replaced"):
        prepared["settings"], prepared["settings_backup"] = "rehanded", put_settings["backup"]
    elif hand and put_settings.get("same"):
        prepared["settings"] = "same"
    elif not put_settings.get("same"):
        out["notices"].append(SETTINGS_DIFFER % (seen["machine"], seen["machine"]))
    if not shown["source"]:
        raise Stop("그 기기에 둘 모음 꼭대기를 찾지 못했다(%s)" % shown["reason"])
    put = packages.ok("agent-home", ["marketplace", "put", "--dir", kit_dir(seen["root"], shown),
                                     "--exec-prefix", json.dumps(seen["exec"])])
    out["marketplace"] = put["dir"]
    prepared["marketplace"] = "sent" if put["sent"] else ("refreshed" if put.get("refreshed") else "present")
    if put["sent"]:
        handed["studio"] = put["dir"]
    out["notices"] += put.get("notices") or []  # 우리가 보낸 사본이 아니라 그대로 쓰는 모음 등
    if branch:
        sent = packages.ok("workspace", ["send", "--branch", branch, "--machine", seen["machine"]])
        if not sent["taken"]:
            raise Stop("가지 %s 를 그 기기(%s)에 보내지 못했다 — %s" % (branch, seen["machine"], sent["reason"]))
        prepared["branch"] = {"name": branch, "sha": sent["sha"], "moved": sent["moved"]}
    return out, handed


# 옮기기 ------------------------------------------------------------------------
# 옮기다 파일이 깨지거나 대화를 못 이어 가는 일이 없어야 한다 — 새 기기에서 대화가 이어지는 것을 확인하기 전에는 옛
# 기기의 것(작업 경로·홈·가지)을 하나도 건드리지 않는다. 차례: 쉴 때 내림 → 옮길 기기 준비(reach 와 같은 코드) → 복사(가지·작업 경로·
# 커밋 안 된 변경·새 홈·홈의 대화) → 지문 견주기 → 새 기기에서 같은 대화로 이어 띄워 보기 → 옛 홈을 백업 자리로 이름만 옮기고 옛 작업
# 경로를 치운다(가지는 남김). 어느 단계든 실패하면 새 기기에 이번에 만든 것을 걷고 옛 기기에서 다시 띄운다(내려가 있던 것은 그대로).

MOVE_BLOCKED = "토큰 %s 이 한도에 막혀 쉼을 기다리지 않고 바로 내렸다"


class _Moving(object):
    """move 한 번의 기록 — 결과 JSON 의 재료와 되돌릴 것."""

    def __init__(self, src, dst, sid):
        self.src, self.dst, self.sid = src, dst, sid
        self.steps, self.undone, self.kept, self.notices = [], [], [], []
        self.made = []  # 새 기기에 이번에 만든 것(차례대로): workspace·home
        self.handed = {"settings": None, "studio": None}
        self.launched = False
        self.stopped = False  # 옛 기기의 Claude 를 이번에 내렸는가
        self.tree = None  # 커밋 안 된 변경의 지문(copy-changes)
        self.step = None

    def did(self, step, detail):
        self.steps.append({"step": step, "detail": detail})




def _rest_and_stop(m, src, token_name):
    """① 쉴 때 내린다 — 하던 일이 끝나길(idle) 끝없이 기다렸다 내리고(rest — stop 의 기다림 길과 같은 판단, 이 명령이 기다린다), 토큰이
    한도에 막혀 있으면(look.blocked) 바로. 기다리는 동안 stopping 표시(뒤 일 move)를 남겨 rotate 가 겹치지 않게 한다. 살핌 프로세스도 내린다
    (down — 탭까지)."""
    seen = src.state(m.sid)
    if seen["claude"]["state"] == "absent":
        down.end_watch(src)
        m.did("wait", "내려가 있었다")
        return
    src.mark(m.sid, "stopping", os.getpid(), "move")
    try:
        if token_name and look.blocked(token_name):
            how = MOVE_BLOCKED % token_name
        else:
            rest.until_rest(src, m.sid)
            how = "쉬길 기다려 내림"
        down.end_watch(src)
        down.stop_now(src, m.sid, close_tab=True)
        m.stopped = True
    finally:
        src.unmark(m.sid)
    m.did("wait", how)


def _same_prints(m, before, after):
    """④ 옛 홈과 새 홈의 지문(파일 수·크기·sha256)을 대화 기록 폴더 이름을 맞춰 견준다. 하나라도 다르면 멈춘다."""
    old, new = "projects/%s/" % before["key"], "projects/%s/" % after["key"]
    want = {}
    for rel, row in before["files"].items():
        want[new + rel[len(old):] if rel.startswith(old) else rel] = row
    got = after["files"]
    differ = sorted(set(want) ^ set(got)) + sorted(k for k in set(want) & set(got) if want[k] != got[k])
    if differ:
        raise Stop("옮긴 홈의 지문이 다르다(%d개 — %s) — 옛 기기는 그대로다" % (len(differ), ", ".join(differ[:5])))
    m.did("verify", "파일 %d개의 크기·sha256 이 같다(대화 기록 폴더 %s → %s)" % (len(got), before["key"], after["key"]))
    return want


def _undo_move(m, src_was_running):
    """⑦ 새 기기에 이번에 만든 것을 걷고(Claude·홈·작업 경로·물려준 세팅 파일·보낸 모음), 옛 기기에서 원래대로 다시 띄운다."""
    dst, src = m.dst, m.src

    def attempt(label, action):
        try:
            action()
            m.undone.append(label)
        except Stop as stop:
            m.undone.append("%s 실패 — %s" % (label, _one_line(stop)))

    if m.launched:
        attempt("새 기기의 Claude 내림", lambda: down.stop_now(dst, m.sid, close_tab=True))
    for what in reversed(m.made):
        if what == "home":
            attempt("새 기기의 홈 치움", lambda: dst.home("close"))
        elif what == "workspace":
            extra = ["--changes", m.tree] if m.tree else []
            attempt("새 기기의 작업 경로 치움(가지는 둠)", lambda: dst.workspace("close", "--keep-branch", *extra))
    if m.handed["studio"]:
        attempt("새 기기에 보낸 모음 치움", lambda: packages.ok("agent-home", [
            "marketplace", "drop", "--dir", m.handed["studio"], "--exec-prefix", dst.prefix]))
    if m.handed["settings"]:
        put = m.handed["settings"]
        attempt("새 기기에 물려준 세팅 파일 치움", lambda: packages.ok("workspace", [
            "drop-file", settings.RELATIVE, "--machine", dst.machine] + (["--made", put["made"]] if put.get("made") else [])))
    if src_was_running and m.stopped:
        def again():
            got = start(src.name, machine=src.machine, tell=False)
            m.notices.extend(got.get("notices") or [])
        attempt("옛 기기에서 다시 띄움", again)


def _carry(result, carried, name, src, dst):
    """세팅 carry 의 자리들을 새 기기의 작업 경로로 복사하고(workspace copy-paths — 양쪽 지문을 견준다) result 를 채운다. 단계 글."""
    if not carried:
        return CARRY_NONE
    got = packages.ok("workspace", ["copy-paths", name, "--machine", src.machine, "--to", dst.machine]
                      + ["--path=" + path for path in carried])
    result.update(copied=got["copied"], missing=got["missing"], files=got["files"])
    line = "자리 %d개 복사(파일 %d개, 지문 같음%s)" % (len(got["copied"]), got["files"],
                                             ", 지문 %s" % got["digest"][:12] if got["digest"] else "")
    if got["missing"]:
        line += " · 없어 건너뜀: %s" % ", ".join(got["missing"])
    return line


def move(name, to, source=None):
    """에이전트를 다른 기기로 옮긴다(차례는 위 머리말). 결과 JSON — moved 참이면 끝까지, 거짓이면 failed_at·reason 과 걷은 것(undone)·
    남긴 것(kept). 옮기기 전에 멈출 까닭(이을 대화 없음 등)이면 아무것도 하지 않고 Stop."""
    model = launch_model()  # 무엇을 하기 전에 — 새 기기에서 띄울 모델이 fable 이면 멈춘다
    src = Agent(name, source)
    adopt.refuse(src, "move")
    dst = Agent(name, to)
    news = src.news()[1]
    if dst.machine == src.machine:
        raise Stop("같은 기기다(%s) — 옮길 곳은 다른 기기여야 한다" % src.machine)
    shown = src.home("show") if src.exists else None
    if not shown or not shown["exists"]:
        raise Stop("옮길 에이전트가 없다(작업 경로 %s, %s 기기)" % (src.folder, src.machine))
    carried = carry.wanted(os.path.relpath(shown["home"], src.folder))  # 꼴이 틀리면 무엇을 하기 전에 멈춘다
    if dst.exists:
        raise Stop("옮길 기기에 같은 이름의 작업 경로가 이미 있다: %s (%s 기기)" % (dst.folder, dst.machine))
    if not src.branch:
        raise Stop("작업 경로에 열린 가지가 없다(%s)" % src.folder)
    seen = src.state()
    if look.pending(seen):
        raise Stop("이미 내리는 중이다(기다림 pid %d) — 끝나거나 취소한 뒤 옮긴다" % look.pending(seen)["pid"])
    if seen["state"] == "starting":
        raise Stop("띄우는 중이다 — 끝난 뒤 옮긴다")
    shared = src.home("meta")["others"]
    if shared:  # 옛 홈을 백업 자리로 옮기면 그 Claude 의 홈이 사라진다
        raise Stop("이 홈을 쓰는 다른 Claude 가 살아 있다: %s — 옮기지 않았다(그 세션이 끝난 뒤에)"
                   % ", ".join("%s(pid %s)" % (row["cwd"], row["pid"]) for row in shared))
    sid = seen["id"] or src.latest()
    if not sid or not src.has_conversation(sid):
        raise Stop("이을 대화가 없다 — 옮기지 않았다(대화가 없으면 그 기기에서 새로 띄운다: agent start --machine)")
    token = src.home("token", "get", "--id", sid)
    token_name = token["name"] if token["found"] else None
    terminal = src.kept_terminal()
    running = seen["claude"]["state"] != "absent"
    m = _Moving(src, dst, sid)
    out = {"name": name, "from": src.machine, "to": dst.machine, "session_id": sid, "was": seen["state"],
           "moved": False, "steps": m.steps, "undone": m.undone, "kept": m.kept, "notices": m.notices, "backup": None,
           "carried": {"copied": [], "missing": [], "files": 0}}
    try:
        m.step = "wait"
        _rest_and_stop(m, src, token_name)
        m.step = "prepare"
        prepared, m.handed = _prepare(dst.machine)
        m.notices.extend(prepared.get("notices") or [])
        dst.refresh(dst.machine)
        dst.anchor(terminal)
        m.notices.extend(t for t in dst.notes if t not in m.notices)
        ready = prepared["prepared"]
        m.did("prepare", NOTHING_TO_PREPARE if prepared["local"] else "본 저장소 %s·세팅 파일 %s·모음 %s" % (
            ready["root"], ready["settings"], ready["marketplace"]))
        m.step = "branch"
        base_line = None
        if src.base:  # 바탕도 — 새 기기에서 remove 가 합쳐졌는지 가릴 수 있게(작업 가지보다 먼저 — 묶음이 바탕 커밋을 뺀다)
            base_line, notice, moved = send_base(src.base, dst.machine, src.machine)
            if notice:
                m.notices.append(notice)
            if moved in ("new", "forward"):
                m.kept.append("바탕 가지 %s 는 새 기기의 본 저장소에 둔다(그 기기에서 합쳐졌는지 가릴 자리)" % src.base)
        sent = packages.ok("workspace", ["send", "--branch", src.branch, "--from", src.machine, "--machine", dst.machine])
        if not sent["taken"]:
            raise Stop("가지 %s 를 보내지 못했다 — %s" % (src.branch, sent["reason"]))
        if sent["moved"] in ("new", "forward"):
            m.kept.append("가지 %s(%s)는 새 기기의 본 저장소에 둔다 — 옮긴 쪽이 정본" % (src.branch, sent["sha"][:12]))
        m.did("branch", ("%s · " % base_line if base_line else "") + "가지 %s %s(%s)" % (
            src.branch, sent["moved"], sent["sha"][:12]))
        m.step = "workspace"
        packages.ok("workspace", ["open", name, "--branch", src.branch, "--machine", dst.machine, "--as-is"]
                    + (["--base", src.base] if src.base else []))
        m.made.append("workspace")
        dst.keep_branch = True
        dst.refresh(dst.machine)
        m.did("workspace", dst.folder)
        m.step = "changes"
        changed = packages.ok("workspace", ["copy-changes", name, "--machine", src.machine, "--to", dst.machine])
        m.tree = changed["tree"]
        m.did("changes", "커밋 안 된 변경 %s(지문 %s)" % ("옮김" if changed["changed"] else "없음", changed["tree"][:12]))
        m.step = "carry"  # 함께 옮길 자리(무시된 자리도) — 옛 것은 retire 까지 그대로 둔다
        m.did("carry", _carry(out["carried"], carried, name, src, dst))
        m.step = "home"
        made = []
        dst.open_home(made, m.notices)
        if "home" in made:
            m.made.append("home")
        m.did("home", dst.home_path())
        m.step = "conversation"
        before = src.home("prints")
        copied = packages.ok("agent-home", ["copy", "--folder", src.folder, "--exec-prefix", src.prefix,
                                            "--to-folder", dst.folder, "--to-exec-prefix", dst.prefix])
        m.did("conversation", "%s — 파일 %s개, 대화 기록 폴더 %s → %s" % (
            "·".join(copied["entries"]), copied["files"], copied["key_from"], copied["key_to"]))
        m.step = "verify"
        after = dst.home("prints")
        want = _same_prints(m, before, after)
        talk = want.get("projects/%s/%s.jsonl" % (after["key"], sid))
        if not talk:
            raise Stop("새 홈의 대화 기록 폴더(projects/%s)에 세션 %s 의 대화 기록이 없다" % (after["key"], sid))
        m.step = "resume"
        m.launched = True
        got = up.launch(dst, sid, True, model, None, terminal, resume_only=True)
        meta = dst.home("meta", "--id", sid)
        head = dst.home("prints", "--id", sid, "--bytes", str(talk["size"]))
        if not meta["running"] or meta.get("session_id") != sid:
            raise Stop("새 기기의 Claude 가 같은 세션(%s)으로 떠 있지 않다" % sid)
        if head["path"] != os.path.join(dst.home_path(), "projects", after["key"], sid + ".jsonl") \
                or head["head_sha256"] != talk["sha256"]:
            raise Stop("새 기기의 대화 기록 앞부분이 옮긴 것과 다르다(%s)" % head["path"])
        m.did("resume", "같은 세션 %s 로 이어 떴다(토큰 %s, 대화 기록 %d바이트 → %d바이트, 앞부분 같음)" % (
            sid, got["token"], talk["size"], head["size"]))
        m.step = "backup"
        note = {"branch": src.branch, "base": src.base, "session_id": sid, "terminal": terminal, "moved_to": dst.machine}
        kept = src.home("backup", "put", "--note", json.dumps(note, ensure_ascii=False))
        out["backup"] = kept["path"]
        m.did("backup", "옛 홈을 %s 로 이름만 옮김%s" % (kept["path"], "(옛 백업은 바꿈)" if kept["replaced"] else ""))
    except Stop as stop:
        out.update(failed_at=m.step, reason=_one_line(stop))
        _undo_move(m, running)
        return src.told(news, out)
    out["moved"] = True
    m.step = "retire"  # 여기부터는 되돌리지 않는다 — 새 기기가 정본이고 옛 홈은 백업에 있다
    try:
        gone = packages.ok("workspace", ["close", name, "--machine", src.machine, "--keep-branch"]
                           + (["--changes", m.tree] if m.tree else []))
        m.did("retire", "옛 작업 경로 치움, 가지 %s(%s)는 옛 기기에 남김" % (gone["branch"], gone["kept"][:12]))
        m.kept.append("가지 %s 는 옛 기기의 본 저장소에도 남는다(같은 이름이 두 기기에 있어도 옮긴 쪽이 정본)" % gone["branch"])
    except Stop as stop:
        m.did("retire", "옛 작업 경로를 치우지 못했다 — %s" % _one_line(stop))
        m.notices.append("옛 작업 경로(%s)를 치우지 못했다 — 사람이 본다: %s" % (src.folder, _one_line(stop)))
    if running:
        out["watch"] = up.attach(dst, m.notices)
    else:  # 내려가 있던 에이전트 — 이어지는 것을 확인했으니 다시 내려 둔다
        try:
            down.stop_now(dst, sid, close_tab=True)
        except Stop as stop:
            m.notices.append("새 기기에서 다시 내리지 못했다 — %s" % _one_line(stop))
        out["watch"] = dict(NO_WATCH)
    if news:  # 옛 홈은 백업으로 갔다 — 알리기만 하고 알렸다고 적지 않는다(백업의 기록은 건드리지 않는다)
        out["notices"].insert(0, news[1])
    return out


def restore(name, machine=None):
    """이 기기의 백업에서 대화와 설정만 꺼내 새 홈으로 띄운다(백업한 홈을 그대로 다시 쓰지 않는다). 작업 경로가 없으면 백업에 적힌
    가지를 그대로 연다(open --as-is). 홈이 이미 있으면 멈춘다. 실패하면 이번에 만든 것만 치운다. 백업은 그대로 둔다."""
    model = launch_model()
    agent = Agent(name, machine)
    adopt.refuse(agent, "restore")
    shown = agent.home("backup", "show")
    if not shown["found"]:
        raise Stop("이 기기(%s)에 %s 의 백업이 없다(%s)" % (agent.machine, name, shown["path"]))
    note = shown.get("note") or {}
    branch, sid, terminal = note.get("branch"), note.get("session_id"), note.get("terminal")
    if not sid:
        raise Stop("백업에 이을 세션이 적혀 있지 않다(%s)" % shown["path"])
    if agent.exists and agent.home("show")["exists"]:
        raise Stop("홈이 이미 있다(%s) — 되살리지 않는다" % agent.home_path())
    if agent.exists and branch and agent.branch != branch:
        raise Stop("작업 경로가 다른 가지로 열려 있다(%s, 백업은 %s)" % (agent.branch, branch))
    agent.anchor(terminal)  # 탭을 걸 곳이 없으면 만들기 전에 멈춘다
    made, notices = [], list(agent.notes)
    try:
        if not agent.exists:
            if not branch:
                raise Stop("작업 경로가 없고 백업에 가지가 적혀 있지 않다")
            packages.ok("workspace", ["open", name, "--branch", branch, "--machine", agent.machine, "--as-is"]
                        + (["--base", note["base"]] if note.get("base") else []))
            made.append("workspace")
            agent.keep_branch = True
            agent.refresh(agent.machine)
            if not agent.local and note.get("base"):  # 다른 기기 — 그 기기에서 remove 가 합쳐졌는지 가릴 바탕을 맞춘다
                notice = send_base(note["base"], agent.machine)[1]
                if notice:
                    notices.append(notice)
        agent.open_home(made, notices)
        taken = agent.home("backup", "take")
        got = up.launch(agent, sid, True, model, None, terminal, resume_only=True)
    except Stop as stop:
        notes = _undo_made(agent, made)
        raise Stop("%s%s" % (stop, ("\n치움: " + "; ".join(notes)) if notes else ""))
    got.update(made=made, restored_from=shown["path"], taken=taken["entries"], watch=up.attach(agent, notices),
               notices=notices)
    return got
