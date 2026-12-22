"""흐름의 자리 — 규칙·설정 읽기, 리드·긱 작업 경로, 리드 쪽 긱 기록(커밋 안 함), 코드 트리.

리드 쪽 긱 기록: <리드 작업 경로>/<기록 뿌리>/.local/<리드>/<흐름>/ — 기록 뿌리는 기본 .agents/coding-jobs, 세팅
  coding-tools.coding-job.records 로 바꾼다(libs/records.py — 열 때 record 의 records 칸에 박고 그 뒤는 그 자리)
    record.json      열린 긱의 탭(프리셋·손잡이)·세션 id·pid·연 시각·신뢰 칸을 새로 켰나, 리드 브랜치 등
    work-settings.json / review-settings.json   긱에 --settings 로 얹은 설정(금지 목록·긱용 훅)
    work-brief.md / review-brief.md             긱의 첫 지시(작업 지시 파일)
리드가 마지막에 본 coding-tools 판: <리드 작업 경로>/<그 리드의 기록 뿌리>/.local/_seen/<리드>.json(libs/changes.py)
  git 이 잡지 않게 공용 무시 목록(<git 공용 자리>/info/exclude)에 '/<기록 뿌리>/.local/' 한 줄을 둔다(뿌리마다).
"""
import json
import os
import re
import shlex
import subprocess
import tempfile

from libs import batchrec, codetree, records, reusenever
from libs.at import LOCAL, At, Unreached, cut, unreached
from libs.errors import Stop
from libs import paths
from libs.git import git

PACKAGE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RULES = os.path.join(paths.RULES_DIR, "coding-job.json")
FLOW_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,63}$")
LEAD_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
SETTINGS_ENV = records.SETTINGS_ENV
MODEL_DEFAULT = "opus"  # 설정에 model.<역할> 이 없을 때 긱을 띄우는 모델
SIZES = ("small", "normal")  # 흐름 크기(open --size) — small 이면 작업 긱을 model.work_small 로(칸이 없으면 model.work)
VERIFY_KEYS = ("run", "submit", "confirm", "status")  # run 은 흐름이 직접 돌리는 길, submit·confirm(·status)은 밖에 맡기는 길 — 함께 적으면 멈춘다
# verify.status(밖에 맡기는 길만, 선택) — 지켜보기가 check 뒤 간격마다 부르는 상태 명령의 종료 코드 약속. 알림만 낸다(판정은 pass 의 confirm)
STATUS_CODES = {0: "passed", 10: "failed", 11: "running", 12: "dead"}
VERIFY_AT = ("gig", "lead")  # verify.at — 밖에 맡기는 길(submit·confirm)이 도는 자리: 긱이 있는 기기의 긱 작업 경로(기본)·리드 기기의 리드 작업 경로
GIG_REF = "refs/coding-job/gig/{lead}/{flow}"  # verify.at lead 일 때 긱 커밋을 리드 저장소에 붙들어 두는 고정 ref(가지가 아니다) — merge 가 치운다


def gig_ref(fl):
    return fill(GIG_REF, lead=fl.lead, flow=fl.name)


def verify_way(conf):
    """검증 길: "run"(흐름이 직접 돌림)·"outside"(밖에 맡기고 통과 기록만 확인)·"none"(셋 다 빔)."""
    verify = conf["verify"]
    if verify["run"]:
        return "run"
    return "outside" if verify["submit"] or verify["confirm"] else "none"


REACH_ENV = "STUDIO_REACH"  # 축 사이 약속(루트 .agents/rules/plugin-structure.md) — 세션 환경으로 건네받은 '닿는 법' 명령 줄
NO_REACH = ("이 세션은 다른 기기에 닿는 길을 받지 못했다 — agent 로 띄운 리드에서만(세션 환경 %s). 다른 기기의 긱은 이 세션에서 "
            "다룰 수 없다" % REACH_ENV)
KIT_LIST = os.path.join(".claude-plugin", "marketplace.json")
KIT_TOOLS = os.path.join("plugins", "coding-tools")  # 모음 안 이 플러그인 자리를 지금 기기에서 못 가릴 때


def reach(machine, branch=None, cwd=None, timeout=None):
    """세션 환경의 닿는 법 명령을 부른다: `<명령 줄> <기기> [--branch <가지>]` → JSON(machine·local·exec_prefix·root·
    marketplace·prepared). 이 플러그인은 그 명령이 누구 것인지·안에서 무엇을 하는지 모른다(입출력 꼴만 안다). 환경 변수가
    없으면 멈춘다(NO_REACH). 실패하면 그 명령이 낸 글로 멈춘다 — 그 글이 도달 실패(연결 시간 초과·거부 등, libs.at.unreached)면
    Unreached. timeout(초): 넘으면 그 명령(과 자식)을 끊고 Unreached(그 기기에 닿지 못한 것으로 본다)."""
    return _reach([machine] + (["--branch", branch] if branch else []), "%s 기기에 닿지" % machine, cwd, timeout)


def pick(branch=None, need=(), cwd=None):
    """닿는 법 명령에 기기를 고르게 한다: `<명령 줄> --pick [--need <명령>…] [--branch <가지>]` → reach 와 같은 꼴(고른 기기의 것,
    고른 까닭은 그 notices 에 한 줄). 고르는 법(무엇을 재나·끄는 세팅)은 그 명령의 몫이다. 실패하면 멈춘다(부르는 쪽이 이 기기로 돌아간다)."""
    tail = ["--pick"]
    for name in need:
        tail += ["--need", name]
    return _reach(tail + (["--branch", branch] if branch else []), "기기를 고르지", cwd)


def _reach(tail, what, cwd, timeout=None):
    line = os.environ.get(REACH_ENV)
    if not line:
        raise Stop(NO_REACH)
    argv = shlex.split(line) + tail
    try:
        # 새 세션 — 한계를 넘으면 그 명령이 띄운 것(ssh 등)까지 묶음째 끊는다
        proc = subprocess.Popen(argv, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True,
                                start_new_session=True)
    except OSError as error:
        raise Stop("닿는 법 명령(%s)을 부르지 못했다: %s" % (REACH_ENV, error))
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        cut(proc)  # 묶음째 끊고 거둔다(libs.at — 다른 기기 명령의 시간 한계와 같은 길)
        raise Unreached("닿는 법 명령이 %s 못했다(%g초 안에 끝나지 않았다)" % (what, timeout))
    except BaseException:
        cut(proc)
        raise
    if proc.returncode != 0:
        said = (err.strip() or out.strip())[:600]
        text = "닿는 법 명령이 %s 못했다(종료 코드 %d): %s" % (what, proc.returncode, said)
        raise Unreached(text) if unreached(said) else Stop(text)
    done = subprocess.CompletedProcess(argv, proc.returncode, out, err)
    try:
        got = json.loads(done.stdout)
        if not isinstance(got.get("exec_prefix"), list) or not got.get("root") or not got.get("machine"):
            raise ValueError("machine·exec_prefix·root 칸")
    except (ValueError, AttributeError) as error:
        raise Stop("닿는 법 명령의 결과가 약속한 꼴이 아니다(%s)" % error)
    return got


# 축 사이 약속 둘 더 — 리드를 띄운 쪽이 세션 환경에 넣는다(누구 것인지 모르고 꼴만 안다). STUDIO_AGENT: 이 세션의 에이전트 이름
# (리드 이름의 정본 — 다시 띄워 등록 이름이 바뀌어도 그대로). STUDIO_SEND: 이름으로 그 세션에 글 한 줄을 보내는 명령 줄 —
# `<명령 줄> <받는 쪽 이름> <글> --from <보내는 쪽>` → 종료 0·표준 출력 JSON(sent). 받는 쪽 찾기는 그 명령의 일이다(등록 이름을 견주지 않는다).
AGENT_ENV = "STUDIO_AGENT"
SEND_ENV = "STUDIO_SEND"


def session_agent():
    """이 세션의 에이전트 이름(환경 STUDIO_AGENT) 또는 None. 리드 이름 꼴이 아니면 멈춘다(환경이 틀렸다)."""
    name = os.environ.get(AGENT_ENV) or None
    if name is not None and not LEAD_NAME.match(name):
        raise Stop("세션 환경 %s=%r 가 리드 이름 꼴(영문·숫자·'._-', 64자까지)이 아니다" % (AGENT_ENV, name))
    return name


def send_line():
    """이 세션이 받은 '보내는 법' 명령 줄(환경 STUDIO_SEND) 또는 None."""
    return os.environ.get(SEND_ENV) or None


def send_to(line, to, text, sender, cwd=None):
    """보내는 법 명령으로 이름 to 에게 글 한 줄. 결과 JSON. 못 보내면 그 명령이 낸 글로 멈춘다."""
    argv = shlex.split(line) + [to, text, "--from", sender]
    try:
        done = subprocess.run(argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True)
    except OSError as error:
        raise Stop("보내는 법 명령(%s)을 부르지 못했다: %s" % (SEND_ENV, error))
    if done.returncode != 0:
        raise Stop("보내는 법 명령이 %s 에게 보내지 못했다(종료 코드 %d): %s"
                   % (to, done.returncode, " ".join((done.stderr.strip() or done.stdout.strip()).splitlines()[:1])[:300]))
    try:
        got = json.loads(done.stdout)
        if not isinstance(got, dict) or got.get("sent") is not True:
            raise ValueError("sent 칸")
    except ValueError as error:
        raise Stop("보내는 법 명령의 결과가 약속한 꼴이 아니다(%s)" % error)
    return got


def kit_rel():
    """이 플러그인 꼭대기가 지금 기기의 모음 폴더 안에서 어디인가(그 기기의 모음 폴더에서 같은 자리를 찾으려고)."""
    here = os.path.realpath(paths.PLUGIN)
    up = os.path.dirname(here)
    while up and up != os.path.dirname(up):
        if os.path.isfile(os.path.join(up, KIT_LIST)):
            return os.path.relpath(here, up)
        up = os.path.dirname(up)
    return KIT_TOOLS


def at_of(got):
    """닿는 법 결과 → At(그 기기, 실행 앞머리, 본 저장소, 그 기기의 이 플러그인 꼭대기). 같은 기기면 LOCAL."""
    if got.get("local") or not got["exec_prefix"]:
        return LOCAL
    if not got.get("marketplace"):
        raise Stop("닿는 법 결과에 그 기기의 모음 폴더(marketplace)가 없다 — 그 기기의 플러그인 코드 자리를 모른다")
    return At(got["machine"], got["exec_prefix"], got["root"], os.path.join(got["marketplace"], kit_rel()))


def ok(where, *args, **kw):
    done = git(where, *args, at=kw.get("at"))
    if done.returncode != 0:
        raise Stop("git %s 실패: %s" % (" ".join(args), (done.stderr.strip() or done.stdout.strip())[:600]))
    return done.stdout.strip()


def rules():
    with open(RULES, encoding="utf-8") as f:
        return json.load(f)


def fill(template, **values):
    for key, value in values.items():
        template = template.replace("{%s}" % key, value)
    return template


def top(where=None):
    done = git(where or os.getcwd(), "rev-parse", "--show-toplevel")
    if done.returncode != 0:
        raise Stop("git 작업 경로 밖이다: %s" % (where or os.getcwd()))
    return os.path.realpath(done.stdout.strip())


def branch(where, at=None):
    done = git(where, "symbolic-ref", "-q", "--short", "HEAD", at=at)
    return done.stdout.strip() if done.returncode == 0 else None


def rebasing_branch(where):
    """리베이스 중(detached)이면 리베이스하는 브랜치 이름(rebase-merge|rebase-apply/head-name), 아니면 None."""
    done = git(where, "rev-parse", "--absolute-git-dir")
    if done.returncode != 0:
        return None
    for name in ("rebase-merge", "rebase-apply"):
        try:
            with open(os.path.join(done.stdout.strip(), name, "head-name"), encoding="utf-8") as f:
                head = f.read().strip()
        except OSError:
            continue
        if head.startswith("refs/heads/"):
            return head[len("refs/heads/"):]
    return None


def check_names(flow, lead):
    if not FLOW_NAME.match(flow or ""):
        raise Stop("흐름 이름은 영문·숫자·'-'(64자까지)다: %r" % flow)
    if not LEAD_NAME.match(lead or ""):
        raise Stop("리드 이름은 영문·숫자·'._-'(64자까지)다: %r" % lead)


def gig_from_branch(r, where):
    """긱 작업 경로면 (리드, 흐름), 아니면 None."""
    name = branch(where) or rebasing_branch(where) or ""
    pattern = "^" + re.escape(r["branch"]).replace(re.escape("{lead}"), "(?P<lead>[^/]+)").replace(
        re.escape("{flow}"), "(?P<flow>[^/]+)") + "$"
    m = re.match(pattern, name)
    return (m.group("lead"), m.group("flow")) if m else None


class Flow(object):
    """흐름 하나의 자리들."""

    def __init__(self, r, lead_worktree, lead, flow):
        check_names(flow, lead)
        # 기록 뿌리(libs/records.py) — 열린 흐름은 그 record 가 놓인 뿌리, 아니면(새로 열 때) 긱 환경의 뿌리 또는 세팅의 뿌리
        self.records_root = record_root(r, lead_worktree, lead, flow)
        r = records.rooted(r, self.records_root)
        # 열 때 record 에 박은 검증에서 뺄 경로(exclude) — 코드 트리(check·pass·merge)가 쓴다. 칸이 없는 옛 record 는 옛 정의
        r = records.rooted(r, self.records_root, _exclude_of(os.path.join(
            lead_worktree, fill(r["local"], lead=lead, flow=flow), "record.json")))
        self.rules, self.lead, self.name = r, lead, flow
        self.lead_worktree = lead_worktree
        self.worktree = fill(r["worktree"], lead_worktree=lead_worktree, flow=flow)
        self.branch = fill(r["branch"], lead=lead, flow=flow)
        self.folder = fill(r["folder"], lead=lead, flow=flow)
        self.local = os.path.join(lead_worktree, fill(r["local"], lead=lead, flow=flow))
        self.record_file = os.path.join(self.local, "record.json")
        self.work_name = fill(r["names"]["work"], lead=lead, flow=flow)
        self.review_name = fill(r["names"]["review"], lead=lead, flow=flow)
        # 긱이 있는 기기 — 같은 기기면 LOCAL(빈 실행 앞머리, 같은 코드 길). 다른 기기면 far() 가 바꾼다.
        self.machine = None
        self.at = LOCAL
        self.root = lead_worktree  # 긱 작업 경로를 거는 본 저장소·검증 기록 자리(같은 기기면 리드 작업 경로)
        self.gig_local = self.local  # 긱에 얹는 설정·첫 지시·토큰 임시 자리(그 기기의 것)
        self.gig_home = None  # 다른 기기의 긱 홈(같은 기기면 리드 홈을 같이 쓴다)

    def far(self, machine, got):
        """다른 기기의 긱 — 닿는 법 결과(got)로 자리를 그 기기의 것으로 바꾼다. 긱 작업 경로는 그 기기의 본 저장소 옆에 같은 꼴로
        (<그 기기 본 저장소의 부모>/<리드 작업 경로 이름>-gig-<흐름>)."""
        self.at = at_of(got)
        if self.at.local:
            return self
        self.machine = machine
        self.root = got["root"]
        twin = os.path.join(os.path.dirname(got["root"]), os.path.basename(self.lead_worktree))
        self.worktree = fill(self.rules["worktree"], lead_worktree=twin, flow=self.name)
        self.gig_local = os.path.join(got["root"], fill(self.rules["local"], lead=self.lead, flow=self.name))
        self.gig_home = os.path.join(got["root"], self.rules["local_root"], self.lead, "_home")
        return self

    def record(self):
        try:
            with open(self.record_file, encoding="utf-8") as f:
                return json.load(f)
        except OSError:
            return None
        except ValueError as error:
            raise Stop("긱 기록을 읽지 못했다: %s (%s)" % (self.record_file, error))

    def save(self, data):
        os.makedirs(self.local, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".record.", dir=self.local)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        os.replace(tmp, self.record_file)

    def need_record(self):
        found = self.record()
        if found is None:
            raise Stop("이 리드 작업 경로에 흐름 '%s' 의 긱 기록이 없다: %s" % (self.name, self.record_file))
        return found


def _exclude_of(path):
    """record 의 exclude 칸(없거나 읽지 못하면 None — 읽기 오류는 need_record 가 알린다)."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    found = data.get("exclude") if isinstance(data, dict) else None
    return found if isinstance(found, list) else None


def record_root(r, lead_worktree, lead, flow):
    """흐름의 기록 뿌리. 긱 환경의 뿌리(records.GIG_ENV — 흐름이 긱 설정에 박는다)가 있으면 그것을 먼저 본다. 뿌리 후보마다
    <리드 작업 경로>/<뿌리>/.local/<리드>/<흐름>/record.json 이 있으면 그 뿌리(열린 흐름은 세팅이 바뀌어도 제 자리 그대로).
    없으면 긱 환경의 뿌리, 그도 없으면 세팅의 그 리드 뿌리(새로 열 때 — 그 뒤는 record 의 root 칸)."""
    given = records.gig_root()
    roots = ([records.clean(given)] if given and not records.problem(given) else [])
    roots += [x for x in records.candidates(r, lead_worktree, lead) if x not in roots]
    for root in roots:
        local = fill(records.rooted(r, root)["local"], lead=lead, flow=flow)
        if os.path.isfile(os.path.join(lead_worktree, local, "record.json")):
            return root
    return roots[0] if given and roots else records.root_for(r, lead_worktree, lead)


def lead_context(where=None):
    """리드 작업 경로와 브랜치. 긱 작업 경로·detached HEAD 면 멈춘다."""
    r = rules()
    root = top(where)
    if gig_from_branch(r, root):
        raise Stop("긱 작업 경로에서는 리드 명령을 부르지 않는다: %s" % root)
    name = branch(root)
    if not name:
        raise Stop("리드 작업 경로가 브랜치 위에 있지 않다(detached HEAD)")
    return r, root, name


def find_flow(name, lead=None, where=None):
    """리드 작업 경로에서 흐름 이름으로 Flow. 리드 이름은 --lead 또는 기록 폴더에서 찾는다."""
    r, root, _ = lead_context(where)
    if lead is None:
        leads = sorted(set(one for one, flow, _ in records.opened(r, root) if flow == name))
        if len(leads) != 1:
            raise Stop("흐름 '%s' 의 긱 기록을 %s 찾았다 — --lead 를 준다" % (name, "못" if not leads else "여럿"))
        lead = leads[0]
    return Flow(r, root, lead, name)


def here_gig(where=None):
    """긱 작업 경로에서 Flow(리드 작업 경로는 작업 경로 이름에서 거꾸로)."""
    r = rules()
    root = top(where)
    found = gig_from_branch(r, root)
    if not found:
        return None
    lead, name = found
    suffix = fill(r["worktree"], lead_worktree="", flow=name)
    if not root.endswith(suffix):
        raise Stop("긱 작업 경로 이름이 '<리드 작업 경로>%s' 꼴이 아니다: %s" % (suffix, root))
    return Flow(r, root[:-len(suffix)], lead, name)


EXCLUDE = r"""c=$(git -C "$1" rev-parse --path-format=absolute --git-common-dir) || exit 1
f="$c/info/exclude"; mkdir -p "$c/info"
grep -qxF "$2" "$f" 2>/dev/null && exit 0
if [ -s "$f" ] && [ -n "$(tail -c 1 "$f")" ]; then echo >> "$f"; fi
printf '%s
' "$2" >> "$f"
"""


def exclude_far(at, root, r):
    """그 기기의 본 저장소에도 같은 한 줄(.local 무시)을 둔다."""
    done = at.run(["sh", "-c", EXCLUDE, "sh", root, "/" + r["local_root"].strip("/") + "/"])
    if done.returncode != 0:
        raise Stop("그 기기의 무시 목록에 .local 줄을 두지 못했다: %s" % done.stderr.strip())


def exclude_local(lead_worktree, r):
    common = ok(lead_worktree, "rev-parse", "--path-format=absolute", "--git-common-dir")
    path = os.path.join(common, "info", "exclude")
    line = "/" + r["local_root"].strip("/") + "/"
    text = ""
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            text = f.read()
    if line not in text.splitlines():
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(("\n" if text and not text.endswith("\n") else "") + line + "\n")
    return path


def settings_paths(lead_worktree, lead, root=None):
    """설정 찾는 차례: 환경 변수 CODING_TOOLS_CODING_JOB_SETTINGS → 리드 파일 <리드 작업 경로>/.agents/coding-jobs/<리드>/settings.json
    → 공용 파일 <리드 작업 경로>/.agents/coding-jobs/settings.json → 플러그인 기본(src/presets/settings.json).
    리드 파일은 리드(모듈)가 여럿일 때 저마다 다른 verify.run 등을 커밋해도 합칠 때 서로 덮지 않게 둔다.
    리드 폴더는 흐름 기록 자리(<리드>/<흐름>/)이기도 하지만 흐름 이름에는 '.' 이 없어(FLOW_NAME) settings.json 과 부딪히지 않는다."""
    if not LEAD_NAME.match(lead or ""):
        raise Stop("리드 이름은 영문·숫자·'._-'(64자까지)다: %r" % lead)
    return records.settings_paths(rules(), lead_worktree, lead, root)  # 차례 한 벌(libs/records.py — guard 도 같이 쓴다)


def settings(lead_worktree, lead, root=None):
    """흐름 설정 — 차례(settings_paths)에서 **처음 있는 파일 하나를 통째로** 쓴다(키 단위로 겹치지 않는다: 리드 파일이 있으면
    공용 파일·기본의 칸은 하나도 섞이지 않는다). 검사(verify 꼴, run 과 submit·confirm 을 함께 적었나)는 그 파일에 댄다.
    설정을 읽는 자리(open·review·resume·check·pass·reauth·status, 긱에 넘기는 model·terminal·gig.trusted_scripts)는 모두 이것으로 읽는다."""
    for path in settings_paths(lead_worktree, lead, root):
        if path and os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            verify = data.get("verify") or {}
            if not isinstance(verify, dict):
                raise Stop("설정 %s 의 verify 는 {\"run\"|\"submit\"·\"confirm\": [...]} 객체다" % path)
            for key in VERIFY_KEYS:
                value = verify.get(key, [])
                if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                    raise Stop("설정 %s 의 verify.%s 는 글의 배열이다" % (path, key))
            data["verify"] = dict((key, verify.get(key, [])) for key in VERIFY_KEYS)
            if data["verify"]["run"] and (data["verify"]["submit"] or data["verify"]["confirm"]):
                raise Stop("설정 %s 에 verify.run 과 verify.submit·confirm 이 함께 있다 — 흐름이 직접 돌리는 길(run)과 밖에 맡기는 길"
                           "(submit·confirm) 가운데 하나만 적는다" % path)
            if data["verify"]["run"] and data["verify"]["status"]:
                # run 길은 흐름이 띄운 러너의 기록으로 끝을 안다 — 상태 명령은 밖에 맡기는 길의 것이라 함께 적으면 모호하다(멈춤)
                raise Stop("설정 %s 에 verify.run 과 verify.status 가 함께 있다 — 상태 명령(status)은 밖에 맡기는 길(submit·confirm)"
                           "에만 쓴다(run 길의 끝은 흐름이 띄운 검증의 기록으로 안다)" % path)
            at = verify.get("at", "gig")
            if at not in VERIFY_AT:
                raise Stop("설정 %s 의 verify.at 은 \"gig\"(긱이 있는 기기의 긱 작업 경로 — 기본)·\"lead\"(리드 기기의 리드 작업 경로) "
                           "가운데 하나다: %r" % (path, at))
            if at == "lead" and data["verify"]["run"]:
                raise Stop("설정 %s 의 verify.at \"lead\" 는 밖에 맡기는 길(submit·confirm)에만 쓴다 — 흐름이 직접 돌리는 길(run)은 "
                           "검증할 코드가 펼쳐진 긱 작업 경로(긱이 있는 기기)에서 돈다" % path)
            data["verify"]["at"] = at
            # 코드 트리에서 기록 뿌리에 더해 뺄 경로(libs/records.py excludes — 꼴이 틀리면 멈춘다). open 이 record 에 박는다
            data["verify"]["exclude"] = records.excludes(verify.get("exclude", []), "설정 %s" % path)
            data["verify"]["reuse_never"] = reuse_never(verify, path)
            (data["verify"]["reuse_overlap_ok"], data["verify"]["reuse_overlap_check"],
             data["verify"]["reuse_overlap_seconds"]) = reuse_overlap(verify, path)
            data["verify"]["narrow"] = narrow(verify, path)
            data["_batch"] = batch(verify, path, data["verify"]["reuse_never"])
            data["_file"] = path
            data["_trusted"] = trusted_scripts(data, path)
            data["_small_forbid"] = small_forbid(data, path)
            return data
    raise Stop("흐름 설정 파일을 찾지 못했다")


def reuse_never(verify, path):
    """설정 verify.reuse_never — 리베이스 뒤 앞 통과 재사용(libs/reuse.py)을 막는 경로 글롭. 읽기는 공용 libs/reusenever.py 한 벌
    (guard 의 리드 가지 커밋 판정이 같이 쓴다)."""
    return reusenever.of_verify(verify, path)


def reuse_overlap(verify, path):
    """설정 verify.reuse_overlap_ok(겹침 허용 글롭 — 빈 글이 아닌 글의 배열, 없으면 [])와 verify.reuse_overlap_check(그 겹침을 넘기기
    전 합친 트리에서 돌릴 가벼운 검사 — 빈 글이 아닌 글의 비지 않은 argv 의 배열, 없으면 [])와 verify.reuse_overlap_seconds(그 검사
    한 명령의 시간 한계 — 0 보다 큰 수, 없으면 None 이고 조절 값 CODING_TOOLS_CODING_JOB_REUSE_OVERLAP_CHECK_SECONDS). (ok, check,
    seconds). 둘 다 있어야 겹침을 넘긴다(libs/reuse.py decide·work._reusable — 하나만 있으면 지금처럼 재검증)."""
    ok = verify.get("reuse_overlap_ok", [])
    if not isinstance(ok, list) or not all(isinstance(v, str) and v.strip() for v in ok):
        raise Stop("설정 %s 의 verify.reuse_overlap_ok 는 빈 글이 아닌 글롭의 배열이다" % path)
    check = verify.get("reuse_overlap_check", [])
    if not isinstance(check, list) or not all(
            isinstance(one, list) and one and all(isinstance(a, str) and a.strip() for a in one) for one in check):
        raise Stop("설정 %s 의 verify.reuse_overlap_check 는 명령(빈 글이 아닌 글의 비지 않은 배열)의 배열이다" % path)
    seconds = verify.get("reuse_overlap_seconds")
    if seconds is not None and (isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or seconds <= 0):
        raise Stop("설정 %s 의 verify.reuse_overlap_seconds 는 0 보다 큰 수(초)다" % path)
    return list(ok), [list(one) for one in check], seconds


BATCH_SIZE = batchrec.SIZE  # 설정 verify.batch.size 가 없을 때 한 묶음의 흐름 수(공용 libs/batchrec.py 한 값)


def batch(verify, path, never):
    """설정 verify.batch — 묶음 검증(쌓기, coding-job batch). 칸이 없으면 None(batch 명령이 멈추고 다른 명령은 그대로). 칸:
    size(한 묶음의 흐름 수, 1 이상 정수, 없으면 BATCH_SIZE), first(위험 흐름 글롭 — 흐름이 바꾼 파일이 걸리면 맨 아래에 두고 그
    자리도 검증한다, 한 묶음에 하나. 없으면 verify.reuse_never 와 같은 값 never), wait_seconds(0 이상 정수, 없으면 0 — done 흐름이
    하나뿐이고 같은 리드의 다른 흐름이 끝 가까이면 그 흐름의 done 뒤 이만큼 혼자 check 대신 기다렸다 묶기를 권한다, 0 이면 권하지
    않는다 — 읽기는 guard 의 공용 libs/batchrec.py wait_of)."""
    if "batch" not in verify:
        return None
    found = verify["batch"]
    bad = "설정 %s 의 verify.batch 는 {\"size\": <1 이상 정수>, \"first\": [글롭…], \"wait_seconds\": <0 이상 정수>} 객체다" % path
    if not isinstance(found, dict) or set(found) - {"size", "first", "wait_seconds", "about"}:
        raise Stop(bad)
    size = found.get("size", BATCH_SIZE)
    if isinstance(size, bool) or not isinstance(size, int) or size < 1:
        raise Stop(bad)
    first = found.get("first", never)
    if not isinstance(first, list) or not all(isinstance(v, str) and v.strip() for v in first):
        raise Stop(bad)
    wait = found.get("wait_seconds", 0)
    if isinstance(wait, bool) or not isinstance(wait, int) or wait < 0:
        raise Stop(bad)
    return {"size": size, "first": list(first), "wait": wait}


def narrow(verify, path):
    """설정 verify.narrow(없으면 []) — done 전 좁은 검사(libs/narrow.py). 항목마다 {"paths": [글롭…], "run": [argv…]}, 둘 다 빈 글이
    아닌 글의 비지 않은 배열."""
    found = verify.get("narrow", [])
    bad = "설정 %s 의 verify.narrow 는 {\"paths\": [글롭…], \"run\": [명령…]} 항목의 배열이다(둘 다 빈 글이 아닌 글의 비지 않은 배열)" % path
    if not isinstance(found, list):
        raise Stop(bad)
    out = []
    for one in found:
        if not isinstance(one, dict) or set(one) - {"paths", "run"}:
            raise Stop(bad)
        for key in ("paths", "run"):
            value = one.get(key)
            if not isinstance(value, list) or not value or not all(isinstance(v, str) and v.strip() for v in value):
                raise Stop(bad)
        out.append({"paths": list(one["paths"]), "run": list(one["run"])})
    return out


def small_forbid(data, path):
    """설정 size.small_forbid — 작은 흐름(size small)의 done 을 막는 경로 글롭(빈 글이 아닌 글의 배열, [] 이면 막지 않음). 칸이
    없으면 None — 긱 울타리가 규칙 sizes.small_forbid 기본값을 쓴다(긱 훅 인자 --small-forbid 를 싣지 않는다)."""
    size = data.get("size")
    if size is None:
        return None
    if not isinstance(size, dict) or set(size) - {"small_forbid", "about"}:
        raise Stop("설정 %s 의 size 는 {\"small_forbid\": [글롭…]} 객체다" % path)
    if "small_forbid" not in size:
        return None
    found = size["small_forbid"]
    if not isinstance(found, list) or not all(isinstance(v, str) and v.strip() for v in found):
        raise Stop("설정 %s 의 size.small_forbid 는 빈 글이 아닌 글롭의 배열이다" % path)
    return list(found)


def trusted_scripts(data, path):
    """설정 gig.trusted_scripts — 긱 울타리가 안을 보지 않고 실행을 허락하는 스크립트(저장소 꼭대기 기준 상대 경로). 없으면 [].
    절대 경로·'..'·빈 글·글이 아닌 것은 설정을 읽을 때 거절한다."""
    gig = data.get("gig") or {}
    if not isinstance(gig, dict):
        raise Stop("설정 %s 의 gig 는 {\"trusted_scripts\": [...]} 객체다" % path)
    found = gig.get("trusted_scripts", [])
    if not isinstance(found, list) or not all(isinstance(v, str) for v in found):
        raise Stop("설정 %s 의 gig.trusted_scripts 는 글의 배열이다" % path)
    out = []
    for rel in found:
        parts = rel.replace("\\", "/").split("/")
        if not rel.strip() or os.path.isabs(rel) or ".." in parts or os.path.normpath(rel) == ".":
            raise Stop("설정 %s 의 gig.trusted_scripts 는 저장소 꼭대기 기준 상대 경로만 받는다(절대 경로·'..' 안 됨): %r"
                       % (path, rel))
        out.append(os.path.normpath(rel))
    return out


def model(conf, role):
    """긱(role: work·review)을 띄울 모델. 설정 model.<역할>, 없으면 opus. 비었거나 fable 을 담으면(대소문자 무시) 멈춘다."""
    table = conf.get("model")
    if table is None:
        table = {}
    if not isinstance(table, dict):
        raise Stop("설정 %s 의 model 은 {\"work\": …, \"review\": …} 객체다" % conf.get("_file"))
    value = table.get(role, MODEL_DEFAULT)
    value = value.strip() if isinstance(value, str) else ""
    if not value:
        raise Stop("설정 %s 의 model.%s 가 비었다 — 긱은 늘 모델을 박아 띄운다" % (conf.get("_file"), role))
    if re.search("fable", value, re.I):
        raise Stop("설정 %s 의 model.%s 가 %r — fable은 띄우지 않는다 — 설정의 model을 고쳐라"
                   % (conf.get("_file"), role, value))
    return value


def work_model(conf, size):
    """작업 긱을 띄울 모델 — 흐름 크기(size: small·normal)에 따라. small 이고 설정에 model.work_small 이 있으면 그 값, 아니면
    model.work(없으면 opus). model.work_small 은 크기와 상관없이 늘 같은 잣대로 본다(비었거나 fable 이면 멈춘다)."""
    if size not in SIZES:
        raise Stop("흐름 크기는 %s 가운데 하나다: %r" % ("·".join(SIZES), size))
    table = conf.get("model")
    small = model(conf, "work_small") if isinstance(table, dict) and "work_small" in table else None
    normal = model(conf, "work")
    return small if size == "small" and small else normal


def impl_model(conf, size):
    """설계 검토를 통과한 뒤 구현 단계의 작업 긱 모델 — normal 이고 설정에 model.work_impl 이 있으면 그 값(비었거나 fable 이면
    멈춘다 — 칸이 있으면 크기와 상관없이 늘 본다), 없으면(꺼짐) 설계 단계와 같은 work_model. small 은 처음부터 work_small 이라
    work_impl 과 상관없다."""
    table = conf.get("model")
    impl = model(conf, "work_impl") if isinstance(table, dict) and "work_impl" in table else None
    return impl if size == "normal" and impl else work_model(conf, size)


def code_tree(worktree, rev, r, at=LOCAL):
    """기록 파일(.agents/coding-jobs/ 아래)을 뺀 코드 트리의 git 트리 id(그 기기의 작업 경로에서) — 공용 libs/codetree.py 한 벌."""
    return codetree.tree(worktree, rev, r, at)


def body_tree(worktree, sha, at=None):
    """check·pass 커밋 본문의 '코드 트리: <id>' — 공용 libs/codetree.py 한 벌."""
    return codetree.body(worktree, sha, at)
