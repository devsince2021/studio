"""명령 규칙 — 설정으로 정하는 Bash 명령 막기(와 mcp 도구 막기). 모든 세션의 PreToolUse(Bash·mcp__.*) 훅 `pre-tool` 과
`config check` 가 쓴다.

판정 종류는 코드, 내용은 설정이다(쓰는 프로젝트의 낱말은 코드에 없다). 예외 둘 — 내장 판정 rm-bare-var(bare_rm: rm 대상의 맨
변수를 설정 없이 늘 막고 "${VAR:?}" 고친 꼴을 보인다)와 cd-file-op(cd_file_op: cd·pushd 뒤 같은 명령의 rm·mv·cp 같은 파일 바꾸기를
막고 cd 없이 전체 경로를 쓰게 한다). 둘 다 Claude Code 가 확인 창을 띄워 세션이 멈추는 꼴이라 내용이 프로젝트마다 다르지 않다.
셋째 내장 판정 subagent-model(subagent_model: Bash 가 아니라 하위 에이전트 부름 Agent·Task 의 model — 없거나 빈 글이면 막고, fable 은
세팅 agents.command-rules.allow_fable 이 true 일 때만 지나간다)도 설정 없이 늘 건다.
넷째 내장 판정 secret-read(secret_read·secret_tool: 비밀 파일 — studio.local.json·tokens.json·.env·.env.<무엇>, 본보기
.env.example 등은 뺀다 — 을 값 그대로 내는 셸 읽기·인터프리터 코드, secret-view 로 파이프되지 않은 vault kv get·vault read secret/…·
Vault HTTP GET, Read 도구와 Grep 도구의 내용 꼴 읽기를 막고, 값 없이 키 이름과 꼴만 보는 secret-view 줄을 준다)도 설정 없이 늘 건다.
- deny: 명령 자리의 이름(`names` — 바탕 이름)과 인자 꼴(`args` — 인자를 빈칸 하나로 이은 글에 찾는 정규식, 없으면 아무 인자나)이
  맞으면 막는다. `sub`(하위 명령 낱말 목록)를 두면 하위 명령이 그 하나일 때만 — git 은 값을 받는 전역 옵션(`-C <자리>`·`-c k=v`·
  `--git-dir` 등)과 다른 앞 옵션을 건너뛴 첫 낱말, 다른 이름은 `-`로 시작하지 않는 첫 낱말 — 이고 `args`는 그 뒤 낱말에 찾는다.
  git 에 `-c alias.*`를 준 호출은 별칭이 무엇을 부르는지 모르므로 하위 명령이 맞은 것으로 본다(막는 쪽). `from`(정규식)을 두면 인자가 실행 때
  정해지고(xargs·`$( )`·백틱, 그것을 담거나 도는 변수) 같은 명령 글의 앞 명령(`바탕 이름 인자…`)이 맞을 때만 — 찾은 결과를 그대로
  넘기는 `pgrep … | xargs kill`·`kill $(pgrep …)`. `unless`(["KEY=VAL", …], 프로젝트 규칙만)의 하나가 그 명령이 보는 셸 변수(앞머리 지정·같은 셸의 홀로 선 지정이나
  export·바깥 셸이 물려준 것)에 있으면 통과. `remote`(기본 false)가 true 면 ssh 너머 명령도 본다. `scripts`(기본 true)가 false 면
  디스크 스크립트 파일 본문에서 나온 명령(in_file)은 보지 않는다 — 안에서 그 명령을 부르는 믿는 스크립트를 돌릴 수 있게.
- wrap: 이 명령은 `with`(스크립트 경로)로 감쌌을 때만 통과. 두 꼴 가운데 하나 — `kind`(코드에 있는 종류: 지금 `pytest-wide`, 좁히지
  않은 pytest — 파일 전체·폴더·대상 없음·`-n` 2 이상 — 와 좁혔어도 감싸지 않은 병렬 — `&` 로 둘 이상·되풀이 안 `&`·`xargs -P`)나
  `names`(명령 자리의 바탕 이름 목록 — 그 이름의 명령은 모두, 인자 낱말 하나가 `except` 의 하나와 같으면 통과). ssh 너머는 보지 않는다
  (그 기기 몫). 프로젝트 규칙의 `with` 는 저장소 꼭대기 기준 상대 경로도 된다(작업 경로마다 제 사본).
- glob-dotdot: 글롭 글자(`*`·`?`·`[`, 따옴표·`\\` 밖) 뒤에 `..` 마디가 오는 낱말(`ls a/*/../b`)을 막는다 — 셸이 펼친 뒤에야 경로가
  정해진다. 켜고 끄기는 이 규칙을 두고 빼기. heredoc 본문·주석·`${…}`·`$((…))` 안은 보지 않는다.
- settings-deny: 세션 홈(CLAUDE_CONFIG_DIR, 없으면 ~/.claude)과 프로젝트(.claude)의 settings.json·settings.local.json(과 `files`)
  permissions.deny 의 `Read(…)`·`Edit(…)`·`Write(…)` 가 잡는 경로를 셸로 읽거나(Read — 읽는 명령의 파일 인자·복사 원본·돌리는
  스크립트·`<`) 쓰면(Edit·Write — protect 와 같은 쓰기 대상) 막고 걸린 deny 규칙과 그 파일을 적는다. ssh 너머·디스크 스크립트 본문은
  보지 않는다.
- protect: `paths` 아래를 바꾸는 명령(지우기·옮기기·만들기·권한·`>` 덮어쓰기·cp/ln 대상·find -delete/-exec — 시작 자리나 이름·경로
  거르개가 고른 것·xargs 로 받은 대상·인터프리터 코드의 지우기 — 경로 글이나 `$VAR` 이름)을 막는다. 읽기는 둔다. ssh 너머도 본다. 경로는 절대·`~/…`·`$VAR[/…]`(그 환경 값이 있으면 그 자리도,
  명령 글의 `$VAR`·`${VAR}` 참조는 늘)·`@이름`.
- tool-deny: Bash 가 아니라 도구 이름을 본다 — `names`(도구 이름 glob 목록, 모두 `mcp__`로 시작 — 훅 matcher 가 `mcp__.*`라 그 밖의
  도구에는 훅이 돌지 않는다)의 하나에 맞는 도구 부름을 PreToolUse deny(까닭 = message)로 막는다(judge_tool). Bash 판정(judge)은
  이 종류를 보지 않는다.

규칙 칸 `agents`(이름 목록)·`homes`(세션 홈 자리 목록)를 두면 그 세션에만 건다 — 훅 프로세스 환경의 STUDIO_AGENT(agents 가 띄운
세션의 에이전트 이름)가 `agents`의 하나이거나, 세션 홈(CLAUDE_CONFIG_DIR, 없으면 ~/.claude — 실제 경로)이 `homes`의 하나일 때. 둘 다
없으면 모든 세션. `homes`는 경로 글(protect 와 같은 꼴, 프로젝트 규칙은 저장소 꼭대기 기준 상대 경로도)이다.

설정은 두 곳 — 프로젝트 `<저장소 꼭대기>/.agents/guard/rules.json`(커밋 — 자리 이름의 guard 는 tools guard 에 있던 때의 역사적 이름)과
기기 세팅 `agents.command-rules.rules`·`agents.command-rules.paths`(libs/settings.py).
합치기: 프로젝트 규칙이 먼저, 기기 규칙은 더하기만(같은 이름은 무시하고 알림, `unless` 는 무시하고 알림). `@이름` 은 기기 세팅
`paths` 의 값으로만 푼다 — 값이 없으면 wrap 규칙은 걸지 않고 알림(감쌀 수단이 없는 기기에서 막으면 따를 길이 없다), protect 는 그
경로만 빼고 알림. 꼴이 틀린 규칙은 그 규칙만 빼고 알린다(파일이 JSON 이 아니면 그 파일 전체). 알림은 훅의 stderr 한 줄(막지 않음)과
`config check` 의 problems.
명령 풀기는 libs/shell.py(wide). 읽지 못한 명령(따옴표 짝 등)은 글 전체에서 deny 이름·protect 경로·wrap 의 pytest 낱말(감쌀
스크립트 이름이 글에 없을 때)이 보이면 막고, 아니면 둔다.
프로젝트 규칙 파일과 세팅은 세션이 시작한 자리(CLAUDE_PROJECT_DIR)에서 먼저, 거기 없으면 cwd 에서 찾는다(anchors).
"""
import fnmatch
import json
import os
import re
import shlex
import warnings

PROJECT_FILE = os.path.join(".agents", "guard", "rules.json")
KINDS = ("deny", "wrap", "protect", "glob-dotdot", "settings-deny", "tool-deny")
TOOL_KINDS = ("tool-deny",)  # 도구 이름을 보는 종류 — Bash 판정(judge)에서 뺀다
TOOL_PREFIX = "mcp__"  # 도구 막기가 받는 이름 꼴의 머리 — hooks.json 의 matcher mcp__.* 와 같다
WRAP_KINDS = ("pytest-wide",)
RULE_KEYS = {"name", "message", "remote", "scripts", "unless", "agents", "homes"} | set(KINDS)
SUB = re.compile(r"^[^\s\-][^\s]*$")
REF = re.compile(r"^@([A-Za-z_][A-Za-z0-9_-]*)$")
ENV_PATH = re.compile(r"^\$(?:\{([A-Za-z_][A-Za-z0-9_]*)\}|([A-Za-z_][A-Za-z0-9_]*))(/.*)?$")
MARK = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$")
SSH_VALUE_LETTERS = set("BbcDEeFIiJLlmOoPpQRSWw")
MAX_REMOTE = 3


class Rule(dict):
    """합친 규칙 하나 — name·kind·message·source(project|machine)·remote·scripts(deny 만 뜻 — 그 밖은 늘 True)·unless[(KEY, VAL)]·
    agents(집합 또는 None)·homes[실제 경로](또는 None) /
    deny: names(집합)·sub(집합 또는 None)·args·from(정규식 또는 None) / wrap: wrap_kind(이름 목록 꼴이면 None)·names·except(집합)·with(실제 경로) /
    protect: paths[실제 경로]·vars[이름] / settings-deny: tools(집합)·files[실제 경로] / tool-deny: patterns[도구 이름 glob]."""


# ── 읽기 ──────────────────────────────────────────────────────────────

def repo_top(cwd):
    """cwd 가 든 git 작업 경로의 꼭대기('.git' 이 있는 자리) — git 을 부르지 않는다. 저장소 밖이면 None."""
    here = os.path.abspath(cwd)
    while True:
        if os.path.exists(os.path.join(here, ".git")):
            return here
        parent = os.path.dirname(here)
        if parent == here:
            return None
        here = parent


def _read_json(path):
    """(값, 문제 또는 None)."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f), None
    except OSError as error:
        return None, "%s 를 읽지 못했다(%s)" % (path, error.strerror or type(error).__name__)
    except ValueError as error:
        return None, "%s 가 JSON 이 아니다(%s번째 줄)" % (path, getattr(error, "lineno", "?"))


def anchors(cwd):
    """규칙·세팅을 찾을 자리들 — 세션이 시작한 자리(Claude Code 가 훅 프로세스에 주는 CLAUDE_PROJECT_DIR)가 먼저, 그다음 cwd.
    훅 입력의 cwd 는 세션을 따라가(cd 뒤 새 자리) 저장소 밖으로 나가면 규칙이 조용히 꺼졌다 — 긱 표지가 cwd 를 버린 까닭과 같다."""
    out = []
    start = os.environ.get("CLAUDE_PROJECT_DIR")
    if start and os.path.isdir(start):
        out.append(os.path.abspath(start))
    if os.path.abspath(cwd) not in out:
        out.append(os.path.abspath(cwd))
    return out


def load_project(cwd):
    """(규칙 목록 또는 None, 파일 경로 또는 None, 문제들). 파일이 없으면 (None, None, []). 자리는 anchors 차례로 — 첫 규칙 파일."""
    path = None
    for here in anchors(cwd):
        top = repo_top(here)
        if top is not None and os.path.isfile(os.path.join(top, PROJECT_FILE)):
            path = os.path.join(top, PROJECT_FILE)
            break
    if path is None:
        return None, None, []
    data, why = _read_json(path)
    if why:
        return None, path, [why + " — 프로젝트 규칙을 걸지 않는다"]
    if not isinstance(data, dict) or not isinstance(data.get("rules"), list):
        return None, path, ['%s 는 {"rules": [규칙, …]} 꼴이다 — 프로젝트 규칙을 걸지 않는다' % path]
    problems = ["%s 의 %s 은 모르는 칸이다" % (path, k) for k in sorted(data) if k != "rules"]
    return data["rules"], path, problems


def load_machine(cwd):
    """(규칙 목록, paths, 세팅 파일 경로 또는 None, 문제들, 읽은 칸 이름 또는 None) — 세팅 agents.command-rules 의 rules·paths
    (libs/settings.py). 칸이 없으면 읽은 칸 None."""
    from command_rules.libs import settings
    path = value = None
    try:
        for here in anchors(cwd):  # 시작 자리에서 세팅 파일을 찾으면 그것, 아니면 cwd 쪽
            path, value = settings.section(here, quick=True)
            if path is not None:
                break
    except Exception as error:  # noqa: BLE001 — 세팅이 깨져도 프로젝트 규칙은 건다
        return [], {}, None, ["세팅을 읽지 못해 기기 규칙을 걸지 않는다: %s" % error], None
    where = settings.WHERE if value is not None else None
    problems = settings.problems(value)
    value = value or {}
    label = settings.WHERE
    rules = value.get(settings.RULES, [])
    if not isinstance(rules, list):
        problems.append("%s.%s 는 규칙의 배열이다 — 기기 규칙을 걸지 않는다" % (label, settings.RULES))
        rules = []
    paths = value.get(settings.PATHS, {})
    if not isinstance(paths, dict):
        problems.append("%s.%s 는 {이름: 경로} 객체다 — 값을 쓰지 않는다" % (label, settings.PATHS))
        paths = {}
    for key in sorted(paths):
        if not isinstance(paths[key], str) or not paths[key]:
            problems.append("%s.%s.%s 는 경로 글이어야 한다 — 쓰지 않는다" % (label, settings.PATHS, key))
    paths = dict((k, v) for k, v in paths.items() if isinstance(v, str) and v)
    return rules, paths, path, problems, where


# ── 꼴 검사와 합치기 ───────────────────────────────────────────────────

def _expand_path(text, paths, environ, where, problems):
    """경로 글 하나 → (실제 경로 또는 None, 환경 이름 또는 None). @이름은 paths, ~ 는 홈, $VAR 는 환경."""
    m = REF.match(text)
    if m:
        if m.group(1) not in paths:
            problems.append("%s: 기기 세팅 agents.command-rules.paths.%s 에 값이 없다" % (where, m.group(1)))
            return None, None
        text = paths[m.group(1)]
    m = ENV_PATH.match(text)
    if m:
        name = m.group(1) or m.group(2)
        value = environ.get(name)
        if not value:
            return None, name
        text = value.rstrip("/") + (m.group(3) or "")
        return _real(text), name
    if text.startswith("~"):
        text = os.path.expanduser(text)
    if not os.path.isabs(text):
        problems.append("%s: %r 는 절대 경로·~/…·$VAR·@이름 이 아니다" % (where, text))
        return None, None
    return _real(text), None


def _real(path):
    return os.path.realpath(os.path.normpath(path))


def _rule_path(text, paths, environ, where, problems, source, top):
    """_expand_path 에 더해 — 프로젝트 규칙의 상대 경로는 그 규칙 파일이 든 저장소 꼭대기(top) 기준(작업 경로마다 제 사본)."""
    if source == "project" and top and not text.startswith(("@", "~", "$", "/")):
        return _real(os.path.join(top, text)), None
    return _expand_path(text, paths, environ, where, problems)


def _names(value):
    return isinstance(value, list) and bool(value) and all(isinstance(n, str) and n and "/" not in n for n in value)


def check(raw, source, paths, environ, taken=(), top=None):
    """규칙 하나의 꼴 검사 → (Rule 또는 None, 문제들). 문제가 있어도 Rule 이 있으면 건다(알림만). taken: 이미 쓴 이름들.
    top: 프로젝트 규칙 파일이 든 저장소 꼭대기(상대 경로의 기준, 없으면 상대 경로는 문제)."""
    problems = []
    if not isinstance(raw, dict):
        return None, ["%s 규칙 %r 이 JSON 객체가 아니다 — 빼고 건다" % (source, raw)]
    name = raw.get("name")
    where = "%s 규칙 %s" % (source, name if isinstance(name, str) else "(이름 없음)")
    if not isinstance(name, str) or not name:
        return None, ["%s: name(글)이 없다 — 빼고 건다" % where]
    if name in taken:
        why = "프로젝트 규칙과 같은 이름이라 덮어쓰지 못한다" if source == "machine" else "같은 이름이 앞에 있다"
        return None, ["%s: %s — 빼고 건다" % (where, why)]
    message = raw.get("message")
    if not isinstance(message, str) or not message.strip():
        return None, ["%s: message(막을 때 보일 글)가 없다 — 빼고 건다" % where]
    kinds = [k for k in KINDS if k in raw]
    if len(kinds) != 1:
        return None, ["%s: %s 가운데 하나만 둔다(지금 %s) — 빼고 건다" % (where, "·".join(KINDS), ", ".join(kinds) or "없음")]
    kind = kinds[0]
    for key in sorted(set(raw) - RULE_KEYS):
        problems.append("%s: %s 은 모르는 칸이다(무시)" % (where, key))
    rule = Rule(name=name, kind=kind, message=message.strip(), source=source, remote=False, unless=[])
    remote = raw.get("remote", False)
    if not isinstance(remote, bool):
        problems.append("%s: remote 는 true 나 false 다 — false 로 본다" % where)
        remote = False
    if "remote" in raw and kind != "deny":
        problems.append("%s: remote 는 deny 만 쓴다(wrap 은 늘 안 봄, protect 는 늘 봄) — 무시" % where)
    rule["remote"] = remote if kind == "deny" else kind == "protect"
    scripts = raw.get("scripts", True)
    if not isinstance(scripts, bool):
        problems.append("%s: scripts 는 true 나 false 다 — true 로 본다(스크립트 파일 안도 본다)" % where)
        scripts = True
    if "scripts" in raw and kind != "deny":
        problems.append("%s: scripts 는 deny 만 쓴다 — 무시" % where)
    rule["scripts"] = scripts if kind == "deny" else True
    if "unless" in raw:
        if source != "project":
            problems.append("%s: unless(예외 표지)는 프로젝트 규칙에만 둘 수 있다 — 이 칸은 무시하고 예외 없이 건다" % where)
        elif kind != "deny":
            problems.append("%s: unless 는 deny 만 쓴다 — 무시" % where)
        elif not isinstance(raw["unless"], list) or not all(isinstance(x, str) and MARK.match(x) for x in raw["unless"]):
            problems.append('%s: unless 는 ["KEY=VAL", …] 이다 — 예외 없이 건다' % where)
        else:
            rule["unless"] = [MARK.match(x).groups() for x in raw["unless"]]
    for key, label in (("agents", "에이전트 이름"), ("homes", "세션 홈 자리")):
        rule[key] = None
        if key not in raw:
            continue
        value = raw[key]
        if not isinstance(value, list) or not value or not all(isinstance(x, str) and x.strip() for x in value):
            return None, problems + ["%s: %s 는 %s(글)의 배열이다 — 빼고 건다(걸 세션을 모른다)" % (where, key, label)]
        if key == "agents":
            rule[key] = set(value)
            continue
        rule[key] = []
        for entry in value:
            missing = []
            path, var = _rule_path(entry, paths, environ, where, missing, source, top)
            problems += [m + " — homes 의 이 자리는 빼고 건다" for m in missing]
            if path:
                rule[key].append(path)
        if not rule[key] and not rule["agents"]:
            return None, problems + ["%s: homes 에 쓸 자리가 하나도 남지 않았다 — 빼고 건다(걸 세션을 모른다)" % where]
    body = raw[kind]
    if not isinstance(body, dict):
        return None, problems + ["%s: %s 는 JSON 객체다 — 빼고 건다" % (where, kind)]
    if kind == "deny":
        names = body.get("names")
        if not _names(names):
            return None, problems + ["%s: deny.names 는 명령 이름(바탕 이름, '/' 없이)의 배열이다 — 빼고 건다" % where]
        rule["names"] = set(names)
        rule["sub"] = None
        if "sub" in body:
            sub = body["sub"]
            if not isinstance(sub, list) or not sub or not all(isinstance(w, str) and SUB.match(w) for w in sub):
                return None, problems + ["%s: deny.sub 는 하위 명령 낱말(빈칸 없이, '-'로 시작하지 않는)의 배열이다 — 빼고 건다"
                                         % where]
            rule["sub"] = set(sub)
        rule["args"] = None
        if body.get("args") is not None:
            try:
                rule["args"] = re.compile(body["args"])
            except (re.error, TypeError) as error:
                return None, problems + ["%s: deny.args 가 정규식이 아니다(%s) — 빼고 건다" % (where, error)]
        rule["from"] = None
        if "from" in body:
            try:
                rule["from"] = re.compile(body["from"] or None)  # 빈 글은 무엇에나 맞는다 — 틀린 값으로 본다
            except (re.error, TypeError) as error:
                return None, problems + ["%s: deny.from 이 정규식이 아니다(%s) — 빼고 건다" % (where, error)]
        for key in sorted(set(body) - {"names", "sub", "args", "from"}):
            problems.append("%s: deny.%s 은 모르는 칸이다(무시)" % (where, key))
    elif kind == "wrap":
        if ("kind" in body) == ("names" in body):
            return None, problems + ["%s: wrap 은 kind(코드의 종류 — %s)나 names(명령 이름 목록) 가운데 하나만 둔다 — 빼고 건다"
                                     % (where, ", ".join(WRAP_KINDS))]
        if "kind" in body and body["kind"] not in WRAP_KINDS:
            return None, problems + ["%s: wrap.kind 는 %s 가운데 하나다 — 빼고 건다" % (where, ", ".join(WRAP_KINDS))]
        if "names" in body and not _names(body["names"]):
            return None, problems + ["%s: wrap.names 는 명령 이름(바탕 이름, '/' 없이)의 배열이다 — 빼고 건다" % where]
        excepted = body.get("except", [])
        if "names" in body and (not isinstance(excepted, list) or not all(isinstance(a, str) and a for a in excepted)):
            return None, problems + ["%s: wrap.except 는 통과시킬 인자 낱말(글)의 배열이다 — 빼고 건다" % where]
        if not isinstance(body.get("with"), str) or not body["with"]:
            return None, problems + ["%s: wrap.with(감쌀 스크립트 경로나 @이름)가 없다 — 빼고 건다" % where]
        missing = []
        path, var = _rule_path(body["with"], paths, environ, where, missing, source, top)
        if path is None:
            why = missing[0] if missing else "%s: 감쌀 스크립트 자리 $%s 가 이 기기에 없다" % (where, var)
            return None, problems + [why + " — 이 규칙은 걸지 않는다(감쌀 수단이 없는 기기)"]
        rule["wrap_kind"], rule["with"] = body.get("kind"), path
        rule["names"], rule["except"] = set(body.get("names", ())), set(excepted)
        allowed = {"kind", "with"} if "kind" in body else {"names", "except", "with"}
        for key in sorted(set(body) - allowed):
            problems.append("%s: wrap.%s 은 모르는 칸이다(무시)" % (where, key))
    elif kind == "glob-dotdot":
        for key in sorted(body):
            problems.append("%s: glob-dotdot.%s 은 모르는 칸이다(무시 — 이 종류는 칸이 없다)" % (where, key))
    elif kind == "settings-deny":
        tools = body.get("kinds", list(DENY_TOOLS))
        if not isinstance(tools, list) or not tools or not all(t in DENY_TOOLS for t in tools):
            return None, problems + ["%s: settings-deny.kinds 는 %s 가운데 고른 배열이다 — 빼고 건다" % (where, "·".join(DENY_TOOLS))]
        files = body.get("files", [])
        if not isinstance(files, list) or not all(isinstance(f, str) and f for f in files):
            return None, problems + ["%s: settings-deny.files 는 설정 파일 경로 글의 배열이다 — 빼고 건다" % where]
        rule["tools"], rule["files"] = set(tools), []
        for entry in files:
            missing = []
            path, var = _rule_path(entry, paths, environ, where, missing, source, top)
            problems += [m + " — 이 파일은 빼고 건다" for m in missing]
            if path:
                rule["files"].append(path)
        for key in sorted(set(body) - {"kinds", "files"}):
            problems.append("%s: settings-deny.%s 은 모르는 칸이다(무시)" % (where, key))
    elif kind == "tool-deny":
        names = body.get("names")
        if not isinstance(names, list) or not names or not all(
                isinstance(n, str) and n.startswith(TOOL_PREFIX) and not re.search(r"\s", n) for n in names):
            return None, problems + ["%s: tool-deny.names 는 도구 이름 glob(빈칸 없이, %s 로 시작 — 훅은 mcp 도구에만 돈다)의 배열이다"
                                     " — 빼고 건다" % (where, TOOL_PREFIX)]
        rule["patterns"] = list(names)
        for key in sorted(set(body) - {"names"}):
            problems.append("%s: tool-deny.%s 은 모르는 칸이다(무시)" % (where, key))
    else:
        entries = body.get("paths")
        if not isinstance(entries, list) or not entries or not all(isinstance(p, str) and p for p in entries):
            return None, problems + ["%s: protect.paths 는 경로 글의 배열이다 — 빼고 건다" % where]
        rule["paths"], rule["vars"] = [], []
        for entry in entries:
            missing = []
            path, var = _expand_path(entry, paths, environ, where, missing)
            problems += [m + " — 이 경로는 빼고 건다" for m in missing]
            if path:
                rule["paths"].append(path)
            if var:
                rule["vars"].append(var)
        if not rule["paths"] and not rule["vars"]:
            return None, problems + ["%s: 지킬 경로가 하나도 남지 않았다 — 이 규칙은 걸지 않는다" % where]
        for key in sorted(set(body) - {"paths"}):
            problems.append("%s: protect.%s 은 모르는 칸이다(무시)" % (where, key))
    return rule, problems


def merge(project, machine, paths, environ=None, top=None):
    """(Rule 목록, 문제들). project·machine: 규칙 꼴 그대로의 목록(None 이면 없음). 기기 규칙은 더하기만 한다.
    top: 프로젝트 규칙 파일이 든 저장소 꼭대기 — 프로젝트 규칙의 상대 경로 기준."""
    environ = os.environ if environ is None else environ
    out, problems, taken = [], [], set()
    for source, raws in (("project", project or []), ("machine", machine or [])):
        for raw in raws:
            rule, found = check(raw, source, paths, environ, taken, top if source == "project" else None)
            problems += found
            if rule is not None:
                out.append(rule)
                taken.add(rule["name"])
    return out, problems


def session_home(environ=None):
    """세션 홈의 실제 경로 — CLAUDE_CONFIG_DIR, 없으면 ~/.claude."""
    environ = os.environ if environ is None else environ
    return _real(environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude"))


def applies(rule, environ=None):
    """이 세션에 걸리는 규칙인가 — agents·homes 가 없으면 늘, 있으면 하나라도 맞을 때."""
    if rule.get("agents") is None and rule.get("homes") is None:
        return True
    environ = os.environ if environ is None else environ
    if rule.get("agents") and environ.get("STUDIO_AGENT") in rule["agents"]:
        return True
    return bool(rule.get("homes")) and session_home(environ) in rule["homes"]


def active(cwd, environ=None, every=False):
    """(이 자리·이 세션에 걸린 Rule 목록, 문제들). every 면 세션 범위(agents·homes)로 거르지 않는다.
    규칙 파일도 기기 규칙도 없으면 파일 몇 개를 보기만 하고 ([], [])."""
    project, path, problems = load_project(cwd)
    machine, paths, _, found, _ = load_machine(cwd)
    problems += found
    if not project and not machine:
        return [], problems
    top = os.path.dirname(os.path.dirname(os.path.dirname(path))) if path else None  # <꼭대기>/.agents/guard/rules.json
    rules, found = merge(project, machine, paths, environ, top)
    if not every:
        rules = [r for r in rules if applies(r, environ)]
    return rules, problems + found


# ── 판정 ──────────────────────────────────────────────────────────────

def judge_tool(tool, rules):
    """도구 이름 tool 을 막을 까닭 한 줄 또는 None — tool-deny 규칙의 이름 glob(대소문자 그대로)에 맞으면."""
    if not isinstance(tool, str) or not tool:
        return None
    for rule in rules:
        if rule["kind"] == "tool-deny" and any(fnmatch.fnmatchcase(tool, n) for n in rule["patterns"]):
            return "명령 규칙 %s: 도구 %s 는 막혔다 — %s" % (rule["name"], tool, rule["message"])
    return None


def judge(command, cwd, rules):
    """막을 까닭 한 줄 또는 None. 도구 규칙(tool-deny)은 보지 않는다."""
    rules = [r for r in rules if r["kind"] not in TOOL_KINDS]
    if not rules:
        return None
    from command_rules.libs import shell
    trusted = set(r["with"] for r in rules if r["kind"] == "wrap") or None
    ctx = {"command": command, "cwd": cwd}
    try:
        cmds = _with_remote(shell, shell.parse(command, cwd, trusted=trusted, wide=True), trusted, 0)
    except shell.Unreadable as error:
        return _unreadable(shell, command, rules, error, ctx)
    for rule in rules:
        why = CHECKS[rule["kind"]](shell, rule, cmds, ctx)
        if why:
            return "명령 규칙 %s: %s" % (rule["name"], why)
    return None


# ── 내장 판정 rm-bare-var(설정 없이 늘 건다 — "판정 종류는 코드, 내용은 설정"의 예외) ──
# 규칙: 지우기는 "${VAR:?}" 꼴이나 실제 경로로만 한다. 빈 변수 경로로 rm 하지 않는다. 맨 변수(비면 그대로 빈 글이 되는 참조)가
# rm 대상에 있으면, 비었을 때 다른 자리를 지우고 Claude 도 확인 창을 띄워 세션이 멈춘다 — 쓰는 그 순간에 고칠 꼴을 알려 막는다.
BARE_RM = "rm-bare-var"
BARE_RM_RULE = '지우기는 "${VAR:?}" 꼴이나 실제 경로로만 한다. 빈 변수 경로로 rm 하지 않는다'
VAR_REF = re.compile(r"\$(?:\{([^}]*)\}|([A-Za-z_][A-Za-z0-9_]*)|([0-9@*#?!$-]))")
BRACE_NAME = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*|[0-9]+|[@*])(.*)$", re.S)
SAFE_SPECIAL = set("#?!$-")  # 수·pid·종료 코드 — 경로가 비지 않는다(`/tmp/a.$$`)


def _bare_refs(word):
    """낱말 안의 맨 변수 참조들 — [(참조 글, 이름 또는 None(@·* — 고칠 꼴 없음))]. `${NAME:?…}`·`$$`·`$?` 등은 뺀다.
    명령 풀기의 자리표(`$XARGS` — xargs 가 붙일 인자, `$__SUB` — `$( )` 자리)는 변수가 아니라 뺀다."""
    from command_rules.libs import shell
    out = []
    for m in VAR_REF.finditer(word):
        inner, plain, special = m.groups()
        if plain is not None:
            if m.group(0) not in (shell.XARGS, shell.SUB_MARK):
                out.append((m.group(0), plain))
        elif special is not None:
            if special in SAFE_SPECIAL:
                continue
            out.append((m.group(0), None if special in "@*" else special))
        else:
            head = BRACE_NAME.match(inner)
            if not head or head.group(2).startswith(":?"):
                continue  # ${#x}·${!x} 같은 꼴은 보지 않는다, ${x:?…} 는 지킨 꼴
            name = head.group(1)
            out.append((m.group(0), None if name in "@*" else name))
    return out


def _fixed(argv):
    """맨 변수를 "${NAME:?}" 로 바꾼 명령 꼴(보이기용). @·* 는 그대로 둔다."""
    words = []
    for word in argv:
        refs = _bare_refs(word)
        if not refs:
            words.append(shlex.quote(word))
            continue
        text = word
        for ref, name in refs:
            if name is not None:
                text = text.replace(ref, "${%s:?}" % name, 1)
        words.append('"%s"' % text)
    return " ".join(words)


def bare_rm(command, cwd):
    """rm 대상에 맨 변수가 있으면 막을 까닭 한 줄, 아니면 None. rm 과 $ 가 함께 든 글만 푼다(모든 Bash 앞이라 빠르게).
    읽지 못한 명령은 지나간다(셸도 돌리지 못한다). 디스크에 있던 스크립트 파일 본문의 rm('in_file')은 보지 않는다 — 에이전트가
    쓴 글이 아니고 그 안 변수를 그 자리에서 비게 만들 수 없다(같은 명령에 쓴 -c·heredoc·만든 파일은 계속 본다)."""
    if "rm" not in command or "$" not in command:
        return None
    from command_rules.libs import shell
    try:
        cmds = _with_remote(shell, shell.parse(command, cwd, wide=True), None, 0)
    except shell.Unreadable:
        return None
    for cmd in cmds:
        argv = cmd["argv"]
        if not argv or cmd.get("in_file") or os.path.basename(argv[0]) != "rm":
            continue
        options = True
        for word in argv[1:]:
            if options and word == "--":
                options = False
                continue
            if options and word.startswith("-"):
                continue
            refs = _bare_refs(word)
            if refs:
                return ("명령 규칙(내장) %s: rm 대상 `%s`가 맨 변수다 — 비면 다른 자리를 지우고, 확인 창에 멈춘다. %s — 고친 꼴: `%s`"
                        % (BARE_RM, refs[0][0], BARE_RM_RULE, _fixed(argv)))
    return None


# ── 내장 판정 cd-file-op(설정 없이 늘 건다 — rm-bare-var 와 같은 예외) ──
# 규칙: 자리를 옮긴(cd·pushd) 뒤 같은 명령에서 파일을 바꾸지 않는다 — cd 없이 전체 경로로 한 명령씩. Claude Code 의 자체 검사는
# 명령 안에서 자리를 옮긴 뒤의 쓰기(만들기·바꾸기·지우기·옮기기·복사)를 대상과 상관없이 확인 창으로 묻는다(옮긴 자리를 따라가지
# 못한다) — 세션이 멈춘다. 대상이 절대 경로여도 묻는 갈래라 대상 꼴로 가르지 않는다.
CD_OP = "cd-file-op"
CD_OP_NAMES = ("rm", "rmdir", "mv", "cp", "ln", "chmod", "chown", "touch", "mkdir")
CD_OP_START = "/.cd-file-op-start"  # 풀기의 시작 자리 표지 — 명령 안 cd·pushd 가 기준 자리를 바꿨는지 본다
_CD_WORD = re.compile(r"(?:^|[\s;&|(){}`])(?:cd|pushd)(?:$|[\s;&|()])")


def cd_file_op(command, cwd):
    """cd·pushd 로 자리를 옮긴 뒤 같은 명령에 파일 바꾸기(rm·rmdir·mv·cp·ln·chmod·chown·touch·mkdir)가 오면 막을 까닭 한 줄,
    아니면 None. 이음(&&·;·||·줄바꿈·( ) 서브셸)과 대상 꼴(상대·절대)에 상관없이 옮긴 뒤면 막는다. 글에 cd·pushd 낱말과 그 이름이
    함께 없으면 풀지 않는다. 읽지 못한 명령·디스크 스크립트 파일 본문은 지나간다. `cd` 앞의 명령, `$( )` 안의 cd(바깥 자리를
    바꾸지 않는다), `git -C <자리> rm` 같은 다른 이름은 둔다."""
    if not _CD_WORD.search(command) or not any(name in command for name in CD_OP_NAMES):
        return None
    from command_rules.libs import shell
    try:
        cmds = shell.parse(command, CD_OP_START, wide=True)
    except shell.Unreadable:
        return None
    for cmd in cmds:
        argv = cmd["argv"]
        if not argv or cmd.get("in_file") or os.path.basename(argv[0]) not in CD_OP_NAMES:
            continue
        if cmd.get("base") == CD_OP_START:
            continue  # 이 명령 앞에서 자리를 옮기지 않았다
        name = os.path.basename(argv[0])
        return ("명령 규칙(내장) %s: 자리를 옮긴(cd) 뒤 같은 명령에서 `%s` 로 파일을 바꾼다 — 옮긴 자리를 따라가지 못하는 확인 창에"
                " 멈춘다. cd 와 이어 쓰지 말고 전체 경로로 한 명령씩 돌린다(`%s /abs/dir/file`, git 은 `git -C <dir> …`)."
                % (CD_OP, name, name))
    return None



# ── 내장 판정 subagent-model(설정 없이 늘 건다 — 하위 에이전트 부름 Agent·Task) ──
# 규칙: 하위 에이전트는 model 을 적어 부른다(opus·sonnet). 빼면 부른 세션의 모델을 물려받아, 메인이 fable 인 세션의 하위가 말없이
# fable 로 돈다. fable 은 사용자 허락이 있을 때만 — 세팅 agents.command-rules.allow_fable 이 true 일 때만 지나간다(기본 꺼짐).
# 정본은 여기 한 자리다. coding-tools 긱 울타리(guard)는 이 판정을 다시 하지 않고 역할 표(subagent_type·model)만 본다 — 역할 표의
# 모델이 opus·sonnet 이라 빈 값·fable 은 거기서도 지나가지 못한다(플러그인끼리 import 하지 않는다, 경계 규칙).
SUBAGENT = "subagent-model"
SUBAGENT_TOOLS = ("Agent", "Task")
FABLE = re.compile("fable", re.I)


def subagent_model(tool_input, allow_fable=False):
    """하위 에이전트 부름(Agent·Task 의 tool_input)을 막을 까닭 한 줄 또는 None — model 이 없거나 빈 글이면, fable 을 담으면(대소문자
    무시) allow_fable 이 아닐 때 막는다."""
    from command_rules.libs import settings
    model = tool_input.get("model") if isinstance(tool_input, dict) else None
    model = model.strip() if isinstance(model, str) else ""
    if not model:
        return ("명령 규칙(내장) %s: 하위 에이전트는 model 을 opus 나 sonnet 으로 적어 부른다 — 빼면 부른 세션의 모델을 "
                "물려받는다(지금: 없음)" % SUBAGENT)
    if FABLE.search(model) and not allow_fable:
        return ("명령 규칙(내장) %s: fable 은 명시적 허락이 있을 때만 쓴다 — model 을 opus 나 sonnet 으로 적는다. 사용자가 허락하면 "
                "세팅 %s.%s 를 true 로 켠다(지금: %s)" % (SUBAGENT, settings.WHERE, settings.ALLOW_FABLE, model))
    return None


def fable_allowed(cwd):
    """(세팅 agents.command-rules.allow_fable 이 true 인가, 문제들). 세팅이 없거나 깨졌거나 칸이 true 가 아니면 False(막는 쪽).
    true·false 가 아닌 값은 문제 글과 함께 False."""
    from command_rules.libs import settings
    value = None
    try:
        for here in anchors(cwd):  # load_machine 과 같은 차례 — 시작 자리에서 찾으면 그것, 아니면 cwd 쪽
            path, value = settings.section(here, quick=True)
            if path is not None:
                break
    except Exception as error:  # noqa: BLE001 — 세팅이 깨졌으면 허락이 없는 것으로 본다
        return False, ["세팅을 읽지 못해 %s 을 꺼짐으로 본다: %s" % (settings.ALLOW_FABLE, error)]
    found = (value or {}).get(settings.ALLOW_FABLE, False)
    if not isinstance(found, bool):
        return False, ["%s.%s 는 true·false 다(지금 %r) — 꺼짐으로 본다" % (settings.WHERE, settings.ALLOW_FABLE, found)]
    return found, []


# ── 내장 판정 secret-read(설정 없이 늘 건다 — 비밀 파일·Vault 비밀을 셸·도구로 통째로 읽기) ──
# 규칙: 비밀을 담은 파일(스튜디오 세팅 파일·토큰 풀·.env)과 Vault 의 비밀은 원문을 찍지 않는다 — 찍은 값은 대화 기록에 남는다(가릴
# 칸을 손으로 고르다 샌 일). 대신 같은 패키지의 secret-view 로 키 이름과 꼴만 본다(막는 글이 그 줄을 그대로 준다). 파일 이름은 이
# 플러그인이 아는 비밀 파일과 어디에나 있는 .env 뿐이라 코드에 둔다 — 프로젝트마다 더 막을 파일은 settings-deny(permissions.deny 의
# Read(…))로 더한다. 쓰기(Edit·Write·`vault kv put`)·이름만 보기(ls·stat·grep -l)·불러 쓰기(source)는 막지 않는다.
SECRET_READ = "secret-read"
SECRET_FILES = ("studio.local.json", "tokens.json")
ENV_SAFE = ("example", "sample", "template")  # .env.<이것> 은 값 없는 본보기 — 둔다
SECRET_HINTS = ("studio.local.json", "tokens.json", ".env", "vault", "v1/secret")  # 빠른 거름 — 이 글이 없으면 풀지 않는다
DIGESTS = {"wc", "cmp", "md5", "md5sum", "shasum", "sha1sum", "sha256sum", "cksum"}  # 읽어도 값을 내지 않는다
SECRET_TAKES = {"cut": {"-d", "-f", "-c", "-b"}, "fold": {"-w"}, "column": {"-s", "-t", "-c"}, "pr": {"-l", "-w"}}
GREP_QUIET = {"-l", "-L", "-c", "-q", "--files-with-matches", "--files-without-match", "--count", "--quiet", "--silent",
              "--files"}
CODE_SECRET = re.compile(r"(?<![\w.\-/])(?:[\w.\-]*/)?(studio\.local\.json|tokens\.json|\.env(?:\.[\w.\-]+)?)(?![\w\-])")
VAULT_PATH = re.compile(r"^/?secret/")
CURL_SECRET = re.compile(r"/v1/secret/(?!metadata/)")
CURL_SEND = {"-d", "--data", "--data-raw", "--data-binary", "--data-urlencode", "--data-ascii", "-F", "--form",
             "--form-string", "--json", "-T", "--upload-file", "-I", "--head"}
WGET_SEND = {"--post-data", "--post-file", "--body-data", "--body-file", "--spider"}


def secret_name(path):
    """이 경로(낱말)의 마지막 이름이 비밀 파일인가 — studio.local.json·tokens.json·.env·.env.<무엇>(.env.example·.sample·.template 빼고)."""
    name = os.path.basename(str(path).rstrip("/"))
    if name in SECRET_FILES or name == ".env":
        return True
    return name.startswith(".env.") and name[len(".env."):].lower() not in ENV_SAFE


def viewer():
    """secret-view 를 부르는 줄의 앞머리(이 패키지 입구의 절대 경로)."""
    return "python3 %s secret-view" % shlex.quote(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                                                 "main.py"))


def secret_view_call(argv):
    """이 명령이 secret-view 부름인가 — command_rules 입구(main.py) 바로 뒤 낱말이 secret-view."""
    for at, word in enumerate(argv[:-1]):
        if word.endswith("main.py") and os.path.basename(os.path.dirname(word)) == "command_rules" \
                and argv[at + 1] == "secret-view":
            return True
    return False


def _piped_to_viewer(cmds, at):
    """cmds[at] 의 출력이 같은 파이프라인 뒤쪽에서 secret-view 로 들어가는가."""
    for cmd in cmds[at + 1:]:
        if not cmd.get("piped"):
            return False
        if secret_view_call(cmd["argv"]):
            return True
    return False


def _secret_words(shell, cmd):
    """값을 그대로 내는 읽기의 파일 낱말들 — 출력 명령의 파일 인자, 식이 먼저인 명령(grep·sed·awk·jq)의 식 뒤 인자(grep -l·-c·-q 와
    sed -i 는 빼고), dd if=, 그런 명령의 `<`."""
    argv = cmd["argv"]
    if not argv:
        return []
    head, args = os.path.basename(argv[0]), argv[1:]
    out = []
    if head in (READ_ALL - DIGESTS) or head in SECRET_TAKES or head in ("paste", "rev"):
        out += shell._positionals(args, READ_TAKES.get(head) or SECRET_TAKES.get(head, ()))
    elif head in PATTERN_FIRST:
        short = "".join(a[1:] for a in args if a.startswith("-") and not a.startswith("--") and len(a) > 1)
        if head in ("grep", "egrep", "fgrep", "rg", "ag") and (any(a in GREP_QUIET for a in args)
                                                              or any(c in short for c in "lLcq")):
            return []
        if head == "sed" and ("i" in short or any(a.startswith("--in-place") for a in args)):
            return []
        flags, takes = PATTERN_FIRST[head]
        pos = shell._positionals(args, takes)
        given = any(a.split("=", 1)[0] in flags or any(len(f) == 2 and a.startswith(f) and not a.startswith("--")
                                                       for f in flags) for a in args)
        out += pos if given else pos[1:]
    elif head == "dd":
        out += [a[3:] for a in args if a.startswith("if=")]
    else:
        return []
    return out + [t for op, t in cmd["redirects"] if op in ("<", "<>")]


def _secret_file(shell, cmd):
    """이 명령이 값을 그대로 내며 읽는 비밀 파일(보일 낱말) 또는 None. 글롭은 펼친 것도 본다."""
    for word in _secret_words(shell, cmd):
        if secret_name(word):
            return word
        for path in _target_paths(shell, cmd, word):
            if secret_name(path):
                return path
    return None


def _code_secret(code):
    """인터프리터 코드 글에 나온 비밀 파일 이름 또는 None."""
    for match in CODE_SECRET.finditer(code or ""):
        if secret_name(match.group(1)):
            return match.group(0)
    return None


def _vault_read(argv):
    """비밀 값을 그대로 찍는 vault 부름이면 (보일 명령, Vault 경로), 아니면 None — `vault kv get`(어느 mount 든)과
    `vault read secret/…`. put·patch·list·metadata 는 둔다."""
    words = [w for w in argv[1:] if not w.startswith("-")]
    if words[:2] == ["kv", "get"]:
        return "vault kv get", (words[2] if len(words) > 2 else "<경로>")
    if words[:1] == ["read"] and len(words) > 1 and VAULT_PATH.match(words[1]):
        return "vault read", words[1]
    return None


def _curl_read(shell, argv):
    """Vault HTTP API 로 비밀(/v1/secret/…, metadata 빼고)을 GET 으로 읽는 curl·wget 이면 그 주소, 아니면 None."""
    head, args = os.path.basename(argv[0]), argv[1:]
    url = next((a for a in args if CURL_SECRET.search(a)), None)
    if url is None:
        return None
    if head == "curl":
        method = shell._option(args, ("-X", "--request"))
        if method is not None and method.upper() != "GET":
            return None
        if any(a.split("=", 1)[0] in CURL_SEND for a in args) and not any(a in ("-G", "--get") for a in args):
            return None
        return url
    if head == "wget":
        method = shell._option(args, ("--method",))
        if (method is not None and method.upper() != "GET") or any(a.split("=", 1)[0] in WGET_SEND for a in args):
            return None
        return url
    return None


def secret_read(command, cwd):
    """비밀 파일·Vault 비밀을 값 그대로 읽는 명령이면 막을 까닭 한 줄(secret-view 로 볼 정확한 줄과 함께), 아니면 None.
    비밀 이름·vault·/v1/secret 글이 없으면 풀지 않는다. ssh 너머도 본다. 읽지 못한 명령·디스크 스크립트 파일 본문은 지나간다.
    secret-view 로 파이프한 vault·curl 과 secret-view 에 준 경로, echo·문서 안 글자로서의 경로는 둔다."""
    if not any(hint in command for hint in SECRET_HINTS):
        return None
    from command_rules.libs import shell
    try:
        cmds = _with_remote(shell, shell.parse(command, cwd, wide=True), None, 0)
    except shell.Unreadable:
        return None
    for at, cmd in enumerate(cmds):
        argv = cmd["argv"]
        if cmd.get("in_file") or secret_view_call(argv):
            continue
        found = _secret_file(shell, cmd)
        if found:
            return ("명령 규칙(내장) %s: `%s` 가 비밀 파일 `%s` 의 값을 그대로 낸다 — 찍은 값은 대화 기록에 남는다. 값 대신 키 이름과 "
                    "꼴만 본다: `%s %s`" % (SECRET_READ, _show(argv or [w for _, w in cmd["redirects"]]), found,
                                            viewer(), shlex.quote(found)))
        found = _code_secret(cmd.get("code"))
        if found:
            return ("명령 규칙(내장) %s: `%s` 의 코드가 비밀 파일 `%s` 를 연다 — 찍은 값은 대화 기록에 남는다. 값 대신 키 이름과 "
                    "꼴만 본다: `%s %s`" % (SECRET_READ, _show(argv), found, viewer(), shlex.quote(found)))
        if not argv or _piped_to_viewer(cmds, at):
            continue
        head = os.path.basename(argv[0])
        vault = _vault_read(argv) if head == "vault" else None
        if vault:
            return ("명령 규칙(내장) %s: `%s` 는 Vault 비밀 값을 그대로 찍는다 — 찍은 값은 대화 기록에 남는다. 값 대신 키 이름과 꼴만 "
                    "본다: `vault kv get -format=json %s | %s -`" % (SECRET_READ, vault[0], vault[1], viewer()))
        url = _curl_read(shell, argv) if head in ("curl", "wget") else None
        if url:
            return ("명령 규칙(내장) %s: `%s` 가 Vault 비밀(%s)을 그대로 읽는다 — 찍은 값은 대화 기록에 남는다. 값 대신 키 이름과 꼴만 "
                    "본다: `<그 명령> | %s -`" % (SECRET_READ, head, url, viewer()))
    return None


def secret_tool(tool, tool_input):
    """Read·Grep 도구가 비밀 파일의 값을 낼 때 막을 까닭 한 줄 또는 None — Read 는 file_path 가 비밀 파일이면, Grep 은 내용을 내는
    꼴(output_mode content)에서 path 가 비밀 파일이거나 glob 이 비밀 이름을 고를 때. 이름·수만 내는 Grep 은 둔다."""
    if not isinstance(tool_input, dict):
        return None
    if tool == "Read":
        path = tool_input.get("file_path")
        if isinstance(path, str) and secret_name(path):
            return ("명령 규칙(내장) %s: Read 가 비밀 파일 `%s` 의 값을 그대로 낸다 — 읽은 값은 대화 기록에 남는다. 값 대신 키 이름과 "
                    "꼴만 본다: `%s %s`" % (SECRET_READ, path, viewer(), shlex.quote(path)))
        return None
    if tool == "Grep" and tool_input.get("output_mode") == "content":
        path, pattern = tool_input.get("path"), tool_input.get("glob")
        hit = path if isinstance(path, str) and secret_name(path) else None
        if hit is None and isinstance(pattern, str) and any(w in pattern for w in ("env", "studio", "tokens")):
            hit = next((n for n in SECRET_FILES + (".env", ".env.local") if fnmatch.fnmatchcase(n, os.path.basename(pattern))),
                       None)
        if hit:
            return ("명령 규칙(내장) %s: Grep(output_mode content)이 비밀 파일 `%s` 의 줄을 그대로 낸다 — 값은 대화 기록에 남는다. "
                    "어느 파일에 있는지만 보려면 output_mode files_with_matches, 키 이름과 꼴은 `%s <파일>`"
                    % (SECRET_READ, hit, viewer()))
    return None


def ssh_remote(argv):
    """ssh 의 원격 명령 글(없으면 None)."""
    args, i = argv[1:], 0
    while i < len(args) and args[i].startswith("-"):
        word = args[i]
        i += 2 if len(word) == 2 and word[1] in SSH_VALUE_LETTERS else 1
    rest = args[i + 1:]
    return " ".join(rest) if rest else None


def _with_remote(shell, cmds, trusted, depth):
    """ssh 너머 명령을 풀어 그 ssh 뒤에 넣는다('remote' True)."""
    out = []
    for cmd in cmds:
        cmd.setdefault("remote", depth > 0)
        out.append(cmd)
        argv = cmd["argv"]
        if depth < MAX_REMOTE and argv and os.path.basename(argv[0]) == "ssh":
            text = ssh_remote(argv)
            if text:
                inner = shell.parse(text, None, trusted=trusted, wide=True)
                for one in inner:
                    one["remote"] = True
                    one["in_file"] = one.get("in_file") or cmd.get("in_file", False)  # 스크립트 파일 안 ssh 의 원격 글도 그 파일 몫
                out += _with_remote(shell, inner, trusted, depth + 1)
    return out


def _show(argv):
    return shlex.join(argv)[:120]


def subcommand(shell, argv):
    """(하위 명령 낱말 또는 None, 그 뒤 낱말들, 별칭을 준 git 호출인가). git 은 값을 받는 전역 옵션까지 건너뛴다(shell.git_call)."""
    call = shell.git_call(argv)
    if call is not None:
        return call["sub"], call["args"], call["alias"]
    for at, word in enumerate(argv[1:], 1):
        if word == "--":
            return (argv[at + 1], argv[at + 2:], False) if at + 1 < len(argv) else (None, [], False)
        if not word.startswith("-"):
            return word, argv[at + 1:], False
    return None, [], False


def _fed_by(shell, pattern, cmds, at):
    """cmds[at] 의 인자가 실행 때 정해지고(xargs·명령 대입, 그것을 담거나 도는 변수) 같은 글의 앞 명령이 pattern 에 맞나(deny.from).
    기기(ssh 안팎)는 맞대지 않는다 — `ssh h "kill $(pgrep x)"`는 이 기기가 찾고 저 기기가 끈다."""
    cmd, before = cmds[at], [c for c in cmds[:at] if c["argv"]]
    if not any(bool(c.get("in_file")) == bool(cmd.get("in_file"))
               and pattern.search(" ".join([os.path.basename(c["argv"][0])] + c["argv"][1:])) for c in before):
        return False
    if cmd.get("xargs") or any(shell.SUB_MARK in word for word in cmd["argv"][1:]):
        return True
    held = {name for name, value in cmd["vars"].items() if shell.SUB_MARK in (value or "")}  # `V=$(…)`
    # `for V in $(…)`·`… | while read V` 의 V 도
    for argv in (c["argv"] for c in before):
        if argv[0] == "for" and any(shell.SUB_MARK in word for word in argv[2:]):
            held.add(argv[1])
        elif argv[0] == "read":
            held.update(argv[1:])
    return any((m.group(1) or m.group(2)) in held for word in cmd["argv"][1:] for m in VAR_REF.finditer(word))


def _deny(shell, rule, cmds, ctx=None):
    for at, cmd in enumerate(cmds):
        argv = cmd["argv"]
        if not argv or (cmd["remote"] and not rule["remote"]):
            continue
        if cmd.get("in_file") and not rule.get("scripts", True):  # 디스크 스크립트 본문의 명령 — 이 규칙은 건넌다
            continue
        if os.path.basename(argv[0]) not in rule["names"]:
            continue
        args = [a for a in argv[1:] if a != shell.XARGS]
        if rule.get("sub") is not None:
            sub, rest, alias = subcommand(shell, [argv[0]] + args)
            if not alias and sub not in rule["sub"]:
                continue
            args = rest if not alias else args
        if rule["args"] is not None and not rule["args"].search(" ".join(args)):
            continue
        if rule.get("from") is not None and not _fed_by(shell, rule["from"], cmds, at):
            continue
        if any(cmd["vars"].get(key) == value for key, value in rule["unless"]):
            continue
        return "`%s` — %s" % (_show(argv), rule["message"])
    return None


# wrap pytest-wide — 좁힘 판정
PYTHON = re.compile(r"^python(\d+(\.\d+)?)?$")
PYTEST_NAMES = {"pytest", "py.test"}
RUNNERS = {"uv", "poetry", "pipenv", "pdm", "hatch", "rye"}  # '<이름> run <명령>' 으로 파이썬 도구를 돌리는 것
RUNNER_VALUE_OPTS = {"--with", "--python", "-p", "--project", "--directory", "--env-file", "--group", "--extra", "--package",
                     "-e", "--env"}
PYTEST_VALUE_OPTS = {"-p", "-c", "-o", "-m", "-W", "-r", "-n", "--rootdir", "--basetemp", "--junitxml", "--junit-xml",
                     "--deselect", "--ignore", "--ignore-glob", "--log-level", "--maxfail", "--durations", "--tb",
                     "--confcutdir", "--override-ini", "--cov", "--cov-report", "--timeout", "--import-mode", "--dist",
                     "--numprocesses", "--capture", "--log-file", "--log-cli-level", "--color"}
INFO_OPTS = {"--version", "-V", "-h", "--help", "--co", "--collect-only", "--fixtures", "--markers"}
PY_VALUE_OPTS = {"-X", "-W", "-Q"}
LOOPS = {"for", "while", "until", "select", "repeat"}


def pytest_args(argv):
    """명령이 pytest 면 그 인자, 아니면 None(pytest·py.test·python -m pytest·uv/poetry/… run 뒤)."""
    i = 0
    while i < len(argv):
        name = os.path.basename(argv[i])
        if name in PYTEST_NAMES:
            return argv[i + 1:]
        if PYTHON.match(name):
            j = i + 1
            while j < len(argv) and argv[j].startswith("-"):
                if argv[j] == "-m":
                    return argv[j + 2:] if argv[j + 1:j + 2] == ["pytest"] else None
                j += 2 if argv[j] in PY_VALUE_OPTS else 1
            return None
        if name in RUNNERS and argv[i + 1:i + 2] == ["run"]:
            i += 2
            while i < len(argv) and argv[i].startswith("-"):
                i += 2 if argv[i] in RUNNER_VALUE_OPTS else 1
            continue
        return None
    return None


def narrowed(args):
    """이름으로 좁힌 실행인가 — `-k <식>` 이 있거나 대상이 모두 `<파일>::<이름>`(조회 옵션도 좁힌 것). `-n` 2 이상이면 아니다."""
    targets, keyword, workers, i = [], False, None, 0
    while i < len(args):
        word = args[i]
        if word in INFO_OPTS:
            return True
        if word == "-k" or (word.startswith("-k") and len(word) > 2):
            keyword = True
            i += 2 if word == "-k" else 1
            continue
        if word in ("-n", "--numprocesses") and i + 1 < len(args):
            workers = args[i + 1]
        elif word.startswith("--numprocesses=") or (word.startswith("-n") and len(word) > 2 and not word.startswith("--")):
            workers = word.split("=", 1)[1] if "=" in word else word[2:]
        if word.startswith("-"):
            i += 2 if word in PYTEST_VALUE_OPTS else 1
            continue
        targets.append(word)
        i += 1
    if workers is not None and workers not in ("0", "1"):
        return False
    return keyword or (bool(targets) and all("::" in t for t in targets))


def _wrap(shell, rule, cmds, ctx=None):
    if rule["wrap_kind"] is None:
        return _wrap_names(rule, cmds)
    outside = [c for c in cmds if not c["remote"] and rule["with"] not in c["wrapped_by"]]
    hits, seen = [], set()
    for cmd in outside:
        args = pytest_args(cmd["argv"])
        if args is None:
            continue
        spot = cmd.get("spot")
        if spot is not None:  # 같은 pytest 낱말 자리는 하나로 센다(본 명령과 스크립트 뒤 인자 훑기 양쪽에서 나온다)
            where = (spot[0], spot[1] + len(cmd["argv"]) - len(args) - 1)
            if where in seen:
                continue
            seen.add(where)
        hits.append((cmd, narrowed([a for a in args if a != shell.XARGS])))
    loop = any(c["lead"] in LOOPS or (c["argv"] and c["argv"][0] in LOOPS) for c in outside)
    for cmd, ok in hits:
        if not ok:
            return "감싸지 않은 넓은 pytest(`%s`) — %s" % (_show(cmd["argv"]), rule["message"])
    for cmd, _ in hits:
        procs = cmd["xargs_procs"]
        if (procs is not None and procs != "1") or (cmd["bg"] and (len(hits) > 1 or loop)):
            return "감싸지 않은 병렬 pytest(`%s`) — 좁힌 실행도 여럿 함께 띄우면 무겁다. %s" % (_show(cmd["argv"]), rule["message"])
    return None


def _wrap_names(rule, cmds):
    """이름 목록 꼴 — 이름이 맞고 `with` 로 감싸지 않았고 `except` 인자가 없는 명령(ssh 너머는 안 봄)."""
    for cmd in cmds:
        argv = cmd["argv"]
        if not argv or cmd["remote"] or rule["with"] in cmd["wrapped_by"]:
            continue
        if os.path.basename(argv[0]) not in rule["names"] or any(a in rule["except"] for a in argv[1:]):
            continue
        return "감싸지 않은 `%s` — %s" % (_show(argv), rule["message"])
    return None


# protect — 바꾸는 명령의 대상
EXTRA_ALL = {"trash", "srm"}
EXTRA_SKIP_FIRST = {"chflags"}
EXTRA_LAST = {"ditto"}
INTERP_WORDS = ("remove", "unlink", "rmdir", "rmtree", "rename", "replace", "write", "chmod", "touch", "mkdir")  # 금지 목록 데이터


def _forms(rule):
    """경로가 글에 나올 꼴들 — 실제 경로와 (다르면) 그 앞 /private 를 뗀 꼴(macOS /tmp·/var)."""
    out = []
    for path in rule["paths"]:
        out.append(path)
        if path.startswith("/private/"):
            out.append(path[len("/private"):])
    return out


def _under(path, rule):
    return any(path == p or path.startswith(p.rstrip("/") + "/") for p in rule["paths"])


def _hits_word(shell, rule, word, cmd):
    """낱말이 지킬 자리를 가리키나 — $VAR 참조, 글에 든 경로, 풀어 본 경로, 글롭."""
    for name in rule["vars"]:
        if re.search(r"\$(\{%s[}:]|%s(?![A-Za-z0-9_]))" % (name, name), word):
            return True
    if any(form in word for form in _forms(rule)):
        return True
    expanded = _with_vars(cmd, word)
    path = shell.resolve(expanded, cmd["base"], cmd.get("redefined", ()))
    if path and _under(path, rule):
        return True
    full = shell.expand(expanded, cmd["base"], cmd.get("redefined", ()))
    if full and any(c in full for c in "*?["):
        if not os.path.isabs(full) and cmd["base"]:
            full = os.path.join(cmd["base"], full)
        return any(_glob(form, full) or _glob(form, full.rstrip("/") + "/*") for form in _forms(rule))
    return False


def _glob(name, pattern):
    """글롭 맞추기(대소문자 그대로). 명령 글의 낱말(sed 식의 '[^-[:alnum:]…' 같은)이 정규식으로 옮겨질 때 파이썬 3.9 가 내는
    FutureWarning(겹친 집합)을 누르고, 그래도 못 옮기면 맞는 것으로 본다(막는 쪽)."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return fnmatch.fnmatchcase(name, pattern)
    except re.error:
        return True


def _with_vars(cmd, word):
    """낱말의 '$이름'·'${이름}' 을 그 명령이 보는 이 셸의 변수 값으로(모르는 것은 그대로 — 뒤 풀기가 None 으로)."""
    return re.sub(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}|\$([A-Za-z_][A-Za-z0-9_]*)",
                  lambda m: _var(cmd, m.group(1) or m.group(2), m.group(0)), word)


def _var(cmd, name, whole):
    value = cmd["vars"].get(name)
    return value if value is not None and "$" not in value and "`" not in value else whole


def _targets(shell, cmd):
    out = shell.write_targets(cmd)
    argv = cmd["argv"]
    if argv:
        head, pos = os.path.basename(argv[0]), shell._positionals(argv[1:])
        if head in EXTRA_ALL:
            out += pos
        elif head in EXTRA_SKIP_FIRST:
            out += pos[1:]
        elif head in EXTRA_LAST and pos:
            out.append(pos[-1])
    return out


def _protect(shell, rule, cmds, ctx=None):
    prev = None
    for cmd in cmds:
        argv = cmd["argv"]
        fed = prev is not None and cmd["piped"] and any(_hits_word(shell, rule, w, prev) for w in prev["argv"][1:])
        prev = cmd
        for word in _targets(shell, cmd):
            if word == shell.XARGS:
                if fed:
                    return "`%s`(앞 명령이 넘긴 대상) — %s" % (_show(argv), rule["message"])
                continue
            if word.startswith(shell.XARGS):
                continue
            if _hits_word(shell, rule, word, cmd):
                return "`%s` — %s" % (_show(argv or [w for _, w in cmd["redirects"]]), rule["message"])
        if _find_hits(shell, rule, cmd):
            return "`%s` — %s" % (_show(argv), rule["message"])
        code = cmd["code"]
        if code and (any(form in code for form in _forms(rule)) or any(re.search(r"\b%s\b" % re.escape(v), code)
                                                                       for v in rule["vars"])) \
                and any(w in code for w in INTERP_WORDS):
            return "`%s` — %s" % (_show(argv), rule["message"])
    return None


FIND_NAME = {"-name": False, "-iname": True}
FIND_PATH = {"-path": False, "-ipath": True, "-wholename": False, "-iwholename": True}
FIND_REGEX = {"-regex": False, "-iregex": True}
FIND_RUNS = ("-exec", "-execdir", "-ok", "-okdir")
FIND_NOT_AND = ("!", "-not", "-o", "-or")  # 거르개를 뒤집거나 갈래를 여는 것 — 있으면 거르개 없음으로 본다


def _find_hits(shell, rule, cmd):
    """find 가 시작 자리 아래에서 지킬 자리를 이름·경로 거르개로 골라 지우거나(-delete) 바꾸는 명령에 넘기나(-exec …).
    시작 자리만 보던 판정은 'find /tmp -name <칸 이름>* -exec <지우기> {} +' 를 지나보냈다. 거르개(-name·-path·-regex 류)가
    하나도 없으면 그 아래 모두로 본다. 다른 거르개(-type·-mtime …)는 판정하지 않는다(막는 쪽). 부정('!'·-not)이나 갈래(-o·-or)가
    있으면 이름 거르개가 고르는 쪽을 셈할 수 없어 거르개 없음으로 본다(막는 쪽).
    시작 자리는 그 명령이 보는 변수('D=…; find "$D"')를 먼저 풀고, 그래도 모르는 자리('$d'·'$(…)')는 판정하지 않는다 — 이
    규칙의 다른 쓰기 대상('rm -r "$x"')과 같다. 이 훅은 모든 세션의 모든 Bash 앞이라, 모르는 자리를 '어디든'으로 보면 지킬
    자리 하나만 있어도 흔한 'find "$d" -type f -delete'·'-exec chmod' 가 모두 막힌다. 시작 낱말이 지킬 자리를 글로 가리키는
    것('$<지킬 변수>'·경로 글)은 쓰기 대상 판정(find -delete 의 시작 자리)과 -exec 풀이가 따로 잡는다."""
    argv = cmd["argv"]
    if not argv or os.path.basename(argv[0]) != "find":
        return False
    args = argv[1:]
    runs, i = [], 0
    while i < len(args):
        if args[i] in FIND_RUNS:
            j = i + 1
            while j < len(args) and args[j] not in (";", "+"):
                j += 1
            runs.append(args[i + 1:j])
            i = j + 1
            continue
        i += 1
    if "-delete" not in args and not runs:
        return False
    filters = [(args[k], args[k + 1]) for k in range(len(args) - 1) if args[k] in FIND_NAME or args[k] in FIND_PATH
               or args[k] in FIND_REGEX]
    if any(a in FIND_NOT_AND for a in args):
        filters = []
    starts = []
    for word in shell.find_starts(argv):
        path = shell.resolve(_with_vars(cmd, word), cmd["base"], cmd.get("redefined", ()))
        if path is not None:
            starts.append(path)
    for protected in rule["paths"]:
        under = [s for s in starts if protected == s or protected.startswith(s.rstrip("/") + "/")]
        if not under:
            continue
        candidates = _find_candidates(protected, under)
        if filters and not any(_find_match(opt, pat, c) for opt, pat in filters for c in candidates):
            continue
        if "-delete" in args:
            return True
        for inner in runs:
            fake = dict(cmd, argv=[protected if w == "{}" else w for w in inner], redirects=[], xargs=False, code=None)
            if inner and any(_hits_word(shell, rule, t, fake) for t in _targets(shell, fake)):
                return True
    return False


def _find_candidates(protected, starts):
    """find 가 만날 자리 가운데 지킬 자리를 지우는 것들 — 지킬 자리와 시작 자리 아래의 그 조상들(조상을 지우면 함께 지워진다)."""
    out, here = [protected], protected
    floors = starts
    while True:
        parent = os.path.dirname(here)
        if parent == here or not any(parent.startswith(f.rstrip("/") + "/") for f in floors):
            break
        out.append(parent)
        here = parent
    return out


def _find_match(opt, pattern, path):
    forms = [path] + ([path[len("/private"):]] if path.startswith("/private/") else [])
    if opt in FIND_NAME:
        name = os.path.basename(path)
        if FIND_NAME[opt]:
            return _glob(name.lower(), pattern.lower())
        return _glob(name, pattern)
    if opt in FIND_PATH:
        if FIND_PATH[opt]:
            return any(_glob(f.lower(), pattern.lower()) for f in forms)
        return any(_glob(f, pattern) for f in forms)
    try:
        flags = re.IGNORECASE if FIND_REGEX[opt] else 0
        return any(re.fullmatch(pattern, f, flags) for f in forms)
    except re.error:
        return True  # 못 읽는 정규식 — 막는 쪽


# glob-dotdot — 글롭 뒤 '..' 마디
GLOB_CHARS = set("*?[")
WORD_BREAKS = set(";&|()<>`")
DOTDOT = re.compile(r"(?:^|(?<=/))\.\.(?=/|$)")


def _span_end(text, i):
    """`${…}`·`$((…))` 가 끝나는 자리(짝 괄호 다음). 짝이 없으면 글 끝."""
    opener, closer = ("{", "}") if text.startswith("${", i) else ("(", ")")
    depth, j = 0, i + 1
    while j < len(text):
        if text[j] == opener:
            depth += 1
        elif text[j] == closer:
            depth -= 1
            if depth == 0:
                return j + 1
        j += 1
    return len(text)


def _glob_words(text):
    """따옴표·이스케이프를 따라 가른 낱말들 — [(입력 그대로의 낱말, [(글자, 셸이 펼칠 글롭 글자인가)])]. 따옴표 안·`\\` 뒤·
    `${…}`·`$((…))` 안 글자는 펼치지 않는다. 빈칸과 `;&|()<>`·백틱에서 끊고(`$(` 안쪽도 낱말이 된다), 낱말 첫 자리 `#` 부터 줄 끝은 주석."""
    words, raw, chars, quote, i, n = [], [], [], None, 0, len(text)

    def flush():
        if raw:
            words.append(("".join(raw), list(chars)))
        del raw[:]
        del chars[:]

    while i < n:
        c = text[i]
        if quote:
            if c == "\\" and quote == '"' and i + 1 < n:
                raw.append(text[i:i + 2])
                chars.append((text[i + 1], False))
                i += 2
                continue
            raw.append(c)
            if c == quote:
                quote = None
            else:
                chars.append((c, False))
        elif c == "\\" and i + 1 < n:
            raw.append(text[i:i + 2])
            chars.append((text[i + 1], False))
            i += 2
            continue
        elif text.startswith("${", i) or text.startswith("$((", i):
            end = _span_end(text, i)
            raw.append(text[i:end])
            chars.extend((ch, False) for ch in text[i:end])
            i = end
            continue
        elif c in "'\"":
            quote = c
            raw.append(c)
        elif c == "#" and not raw:
            end = text.find("\n", i)
            i = n if end < 0 else end
            continue
        elif c.isspace() or c in WORD_BREAKS:
            flush()
        else:
            raw.append(c)
            chars.append((c, c in GLOB_CHARS))
        i += 1
    flush()
    return words


def glob_dotdot_words(shell, command):
    """글롭 글자 뒤에 `..` 마디가 오는 낱말들(처음 나온 차례). `..` 이 글롭 앞(`../*`)·마디가 아닌 것(`a*..b`·`{1..3}`)·따옴표 안
    글롭·heredoc 본문·주석은 보지 않는다."""
    try:
        text = shell.cut_heredocs(command)[0]
    except shell.Unreadable:
        text = command
    found = []
    for raw, chars in _glob_words(text):
        first = next((k for k, (_, glob) in enumerate(chars) if glob), None)
        if first is None:
            continue
        plain = "".join(c for c, _ in chars)
        if any(m.start() > first for m in DOTDOT.finditer(plain)) and raw not in found:
            found.append(raw)
    return found


def _glob_dotdot(shell, rule, cmds, ctx):
    found = glob_dotdot_words(shell, ctx["command"])
    if found:
        return "글롭 뒤 `..` 마디 %s — %s" % (", ".join("`%s`" % w for w in found[:5]), rule["message"])
    return None


# settings-deny — 세션 권한 permissions.deny 의 Read·Edit·Write 경로
DENY_TOOLS = ("Read", "Edit", "Write")
DENY_ENTRY = re.compile(r"^(Read|Edit|Write)\((.+)\)$", re.S)
FOLD = re.IGNORECASE if os.uname().sysname == "Darwin" else 0  # macOS(APFS)는 이름 대소문자를 가리지 않는다
MAX_GLOB = 200
READ_ALL = {"cat", "tac", "nl", "head", "tail", "less", "more", "wc", "sort", "uniq", "diff", "cmp", "comm", "base64",
            "xxd", "hexdump", "od", "strings", "md5", "md5sum", "shasum", "sha1sum", "sha256sum", "cksum", "bat"}
READ_TAKES = {"head": {"-n", "-c"}, "tail": {"-n", "-c"}, "sort": {"-o", "-k", "-t", "-S", "-T"},
              "nl": {"-b", "-s", "-w", "-v", "-i"}, "od": {"-j", "-N", "-t", "-A"}, "xxd": {"-s", "-l", "-c", "-g"},
              "diff": {"-U", "-C", "--label"}, "shasum": {"-a"}}
# 첫 위치 인자가 식인 명령 — (식을 따로 주는 옵션, 값을 받는 옵션)
PATTERN_FIRST = {
    "grep": ({"-e", "-f", "--regexp", "--file"},
             {"-e", "-f", "-A", "-B", "-C", "-m", "-d", "-D", "--regexp", "--file", "--include", "--exclude",
              "--exclude-dir", "--label", "--context", "--after-context", "--before-context", "--max-count"}),
    "rg": ({"-e", "-f", "--regexp", "--file"},
           {"-e", "-f", "-g", "--glob", "-t", "--type", "-T", "--type-not", "-A", "-B", "-C", "-m", "-M", "-j", "-r",
            "--regexp", "--file", "--replace", "--max-columns", "--threads"}),
    "awk": ({"-f"}, {"-F", "-v", "-f"}),
    "sed": ({"-e", "-f", "--expression", "--file"}, {"-e", "-f", "-l", "--expression", "--file"}),
    "jq": ({"-f", "--from-file"}, {"-f", "--from-file", "--arg", "--argjson", "--slurpfile", "--rawfile", "--indent"}),
}
for _name in ("egrep", "fgrep", "ag", "gawk"):
    PATTERN_FIRST[_name] = PATTERN_FIRST["rg" if _name == "ag" else "awk" if _name == "gawk" else "grep"]
COPY_FROM = {"cp", "rsync", "scp", "install", "ditto"}
CODE_OPTS = {"-c", "-e", "-m", "-E"}  # 스크립트 파일 대신 글이나 모듈을 돌리는 옵션


def _deny_files(cwd, rule):
    """읽을 설정 파일들 — [(경로, 프로젝트 뿌리 또는 None)]: 세션 홈, 프로젝트(.claude), 규칙의 files."""
    home = os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")
    out = [(os.path.join(home, name), None) for name in ("settings.json", "settings.local.json")]
    for root in _roots(cwd):
        out += [(os.path.join(root, ".claude", name), root) for name in ("settings.json", "settings.local.json")]
    return out + [(path, None) for path in rule["files"]]


def _roots(cwd):
    out = []
    for here in anchors(cwd):
        root = repo_top(here) or here
        if root not in out:
            out.append(root)
    return out


def deny_entries(cwd, rule):
    """[(도구, deny 규칙 원문, 설정 파일, [맞출 정규식])] — 읽지 못한 파일·모르는 꼴은 건너뛴다(막지 않는 쪽)."""
    out, seen = [], set()
    for path, root in _deny_files(cwd, rule):
        real = os.path.realpath(path)
        if real in seen or not os.path.isfile(real):
            continue
        seen.add(real)
        data, why = _read_json(real)
        deny = data.get("permissions", {}).get("deny") if not why and isinstance(data, dict) and \
            isinstance(data.get("permissions"), dict) else None
        if not isinstance(deny, list):
            continue
        for entry in deny:
            m = DENY_ENTRY.match(entry) if isinstance(entry, str) else None
            if not m or m.group(1) not in rule["tools"]:
                continue
            regexes = []
            for base in _pattern_bases(m.group(2).strip(), cwd):
                regexes += _pattern_regexes(base)
            if regexes:
                out.append((m.group(1), entry, path, regexes))
    return out


def _pattern_bases(pattern, cwd):
    """deny 패턴 → 절대 글롭들. `//p` 절대, `~/p` 홈, `/p` 절대와 프로젝트 뿌리 기준 둘 다, 그 밖은 시작 자리·cwd 기준."""
    home = os.path.expanduser("~")
    if pattern.startswith("//"):
        return [pattern[1:]]
    if pattern == "~" or pattern.startswith("~/"):
        return [home + pattern[1:]]
    if pattern.startswith("/"):
        return [pattern] + [root.rstrip("/") + pattern for root in _roots(cwd)]
    rel = pattern[2:] if pattern.startswith("./") else pattern
    return [os.path.join(here, rel) for here in anchors(cwd)] if rel else []


def _glob_head(pattern):
    """(글롭 앞 폴더까지, 나머지) — '/a/b/*.txt' → ('/a/b', '/*.txt')."""
    parts = pattern.split("/")
    for k, part in enumerate(parts):
        if any(c in part for c in GLOB_CHARS):
            return "/".join(parts[:k]) or "/", "/" + "/".join(parts[k:])
    return pattern, ""


def _pattern_regexes(pattern):
    head, rest = _glob_head(os.path.normpath(pattern) if not any(c in pattern for c in GLOB_CHARS) else pattern)
    forms = [os.path.normpath(head)]
    real = os.path.realpath(forms[0])
    if real != forms[0]:
        forms.append(real)
    out = []
    for form in forms:
        try:
            out.append(re.compile(_glob_regex(form.rstrip("/") + rest if form != "/" else rest or "/"), FOLD))
        except re.error:
            continue
    return out


def _glob_regex(pattern):
    """deny 글롭 → 정규식 글. `**` 는 폴더를 넘고(`/**/` 는 0 단계도, 끝의 `/**` 는 그 폴더 자신도), `*`·`?` 는 '/' 를 넘지 않는다."""
    out, i, n = [], 0, len(pattern)
    while i < n:
        if pattern.startswith("/**/", i):
            out.append("(?:/.*)?/")
            i += 4
        elif pattern.startswith("/**", i) and i + 3 == n:
            out.append("(?:/.*)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        elif pattern[i] == "[":
            j = i + 1
            if j < n and pattern[j] in "!^":
                j += 1
            if j < n and pattern[j] == "]":
                j += 1
            j = pattern.find("]", j)
            if j < 0:
                out.append(re.escape("["))
                i += 1
                continue
            inner = pattern[i + 1:j].replace("\\", "\\\\")
            out.append("[%s]" % ("^" + inner[1:] if inner.startswith("!") else inner))
            i = j + 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return "".join(out) + r"\Z"


def _path_hits(path, regexes):
    """경로나 그 조상 하나가 맞으면(폴더를 막은 규칙은 그 아래도) True."""
    forms = {os.path.normpath(path), os.path.realpath(path)}
    for form in forms:
        here = form
        while True:
            if any(r.match(here) for r in regexes):
                return True
            parent = os.path.dirname(here)
            if parent == here:
                break
            here = parent
    return False


def _read_targets(shell, cmd):
    """명령이 읽는 파일 낱말들 — 읽는 명령의 파일 인자, 식이 먼저인 명령의 식 뒤 인자, 복사 원본, 돌리는 스크립트, `<`."""
    out = [t for op, t in cmd["redirects"] if op in ("<", "<>")]
    argv = cmd["argv"]
    if not argv:
        return out
    head, args = os.path.basename(argv[0]), argv[1:]
    if head in READ_ALL:
        out += shell._positionals(args, READ_TAKES.get(head, ()))
    elif head in PATTERN_FIRST:
        flags, takes = PATTERN_FIRST[head]
        pos = shell._positionals(args, takes)
        given = any(a.split("=", 1)[0] in flags or any(len(f) == 2 and a.startswith(f) and not a.startswith("--")
                                                       for f in flags) for a in args)
        out += pos if given else pos[1:]
    elif head in COPY_FROM:
        pos = shell._positionals(args, shell.VALUE_OPTS.get(head, ()))
        out += pos if shell._option(args, ("-t", "--target-directory")) is not None else pos[:-1]
    elif head == "dd":
        out += [a[3:] for a in args if a.startswith("if=")]
    elif head in shell.SHELLS or head in ("source", ".") or head in shell.INTERPRETERS or PYTHON.match(head):
        if not any(a in CODE_OPTS for a in args):
            pos = shell._positionals(args)
            out += pos[:1]
    return out


def _target_paths(shell, cmd, word):
    """낱말 → 실제 자리들(풀 수 없으면 없음). 글롭은 펼친 것(없으면 글 그대로)."""
    if word in ("-", "") or word.startswith(shell.XARGS) or word.startswith(shell.SPECIAL_TARGETS):
        return []
    full = shell.expand(_with_vars(cmd, word), cmd["base"], cmd.get("redefined", ()))
    if full is None:
        return []
    if not os.path.isabs(full):
        if not cmd["base"]:
            return []
        full = os.path.join(cmd["base"], full)
    if any(c in full for c in GLOB_CHARS):
        import glob
        found = glob.glob(full)[:MAX_GLOB]
        if found:
            return found
    return [full]


def _settings_deny(shell, rule, cmds, ctx):
    if "deny" not in ctx:
        ctx["deny"] = {}
    if rule["name"] not in ctx["deny"]:
        ctx["deny"][rule["name"]] = deny_entries(ctx["cwd"], rule)
    entries = ctx["deny"][rule["name"]]
    if not entries:
        return None
    reads = [e for e in entries if e[0] == "Read"]
    writes = [e for e in entries if e[0] in ("Edit", "Write")]
    for cmd in cmds:
        if cmd["remote"] or cmd.get("in_file"):
            continue
        for group, words, verb in ((reads, _read_targets(shell, cmd) if reads else [], "읽는다"),
                                   (writes, _targets(shell, cmd) if writes else [], "바꾼다")):
            for word in words:
                for path in _target_paths(shell, cmd, word):
                    for _, entry, source, regexes in group:
                        if _path_hits(path, regexes):
                            shown = _show(cmd["argv"] or [w for _, w in cmd["redirects"]])
                            return "`%s` 가 `%s` 를 %s — %s 의 deny 규칙 %s 에 걸린다. %s" % (
                                shown, path, verb, source, entry, rule["message"])
    return None


def _deny_needles(entries, cwd):
    """읽지 못한 명령에서 찾을 글 — 패턴의 글롭 앞 자리(절대 꼴과 /private 를 뗀 꼴, 상대 패턴은 그 글 그대로)."""
    home = os.path.expanduser("~").rstrip("/")
    out = set()
    for _, entry, _, _ in entries:
        pattern = DENY_ENTRY.match(entry).group(2).strip()
        for base in _pattern_bases(pattern, cwd):
            head = _glob_head(base)[0].rstrip("/")
            for form in (head, os.path.realpath(head) if head else head):
                if form and form not in ("/", home):
                    out.add(form)
                    if form.startswith("/private/"):
                        out.add(form[len("/private"):])
        if not pattern.startswith(("/", "~")):
            rel = _glob_head(pattern[2:] if pattern.startswith("./") else pattern)[0].rstrip("/")
            if rel and rel != ".":
                out.add(rel)
    return out


CHECKS = {"deny": _deny, "wrap": _wrap, "protect": _protect, "glob-dotdot": _glob_dotdot, "settings-deny": _settings_deny}


UNREADABLE_PYTEST = re.compile(r"(^|[\s;&|(`/])(pytest|py\.test)(\s|$)|\s-m\s+pytest(\s|$)")


def _command_word(names, command):
    return any(re.search(r"(^|[\s;&|(`/])%s(\s|$)" % re.escape(n), command) for n in names)


def _unreadable(shell, command, rules, error, ctx):
    """읽지 못한 명령 — 셸도 이 글을 돌리지 못하지만, 글에 deny 이름이나 지킬 경로가 보이면 막는다(고쳐 다시 쓰게)."""
    for rule in rules:
        hit = False
        if rule["kind"] == "deny":
            hit = _command_word(rule["names"], command) and (rule["args"] is None or bool(rule["args"].search(command)))
            if rule.get("sub") is not None:
                hit = hit and bool(set(command.split()) & rule["sub"])
            if rule.get("from") is not None:
                hit = hit and any(rule["from"].search(part.strip()) for part in re.split(r"[;|&(`\n]", command))
        elif rule["kind"] == "protect":
            hit = any(form in command for form in _forms(rule)) or any("$" + v in command or "${" + v in command
                                                                       for v in rule["vars"])
        elif rule["kind"] == "wrap":  # 글에 그 명령 낱말이 있고 감쌀 스크립트 이름이 없으면(이름 목록 꼴은 except 낱말도 없으면)
            if rule["wrap_kind"] is None:
                words = set(command.split())
                hit = _command_word(rule["names"], command) and not (words & rule["except"])
            else:
                hit = bool(UNREADABLE_PYTEST.search(command))
            hit = hit and os.path.basename(rule["with"]) not in command
        elif rule["kind"] == "glob-dotdot":
            hit = bool(glob_dotdot_words(shell, command))
        elif rule["kind"] == "settings-deny":
            hit = any(needle in command for needle in _deny_needles(deny_entries(ctx["cwd"], rule), ctx["cwd"]))
        if hit:
            return "명령 규칙 %s: 명령을 나눌 수 없어(%s) 글 전체로 봤다 — 따옴표를 맞춰 다시 쓴다. %s" % (
                rule["name"], error, rule["message"])
    return None
