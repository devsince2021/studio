"""Bash 명령 글을 단순 명령들로 푼다(최선을 다한 읽기 — OS 경계가 아니다).

- heredoc 본문은 명령에서 떼어 그 명령의 표준 입력으로 붙인다(따옴표 없는 본문의 '$( )'·'`…`'는 명령으로 다시 푼다).
- 따옴표 밖 줄바꿈은 ';', 따옴표 밖 낱말 첫 '#' 부터 줄 끝은 주석. ; && || | & ( ) 로 나눈다. 따옴표 안 글자는 구분자가 아니다.
- 'N>'·'N<' 의 파일 번호는 걷는다. '$( … )'·'`…`' 안은 다시 푼다(작은따옴표 안은 셸이 펴지 않으니 빼고).
- 기준 자리(cwd)를 따라간다: cd·pushd·popd, '( … )' 서브셸, 'env -C'. 못 풀면 None(모름).
- 앞머리 VAR=값·env·command·exec·nohup·time·builtin·sudo·nice·timeout·stdbuf·xargs 와 if·then·{ 같은 낱말은 건너뛴다.
  xargs 는 뒤 명령에 모르는 인자(XARGS 자리표)를 붙인다.
- 안을 다시 푸는 것: 'sh|bash|zsh -c <글>', 셸 스크립트 파일(sh <파일>·source·'.'·셸 shebang 실행 파일), 셸의 heredoc·here-string
  표준 입력, eval, 'find … -exec <명령> ;|+'. 셸이 파이프로 받은 표준 입력은 볼 수 없어 'unknown' 으로 알린다.
- 믿는 스크립트(parse 의 trusted — 실제 경로의 모음)는 내용을 읽지 않고 그 명령에 'trusted'(경로)를 단다. 대신 스크립트 뒤 인자들을
  감싼 명령으로 보고, 인자 자리마다 거기서 시작하는 명령으로 다시 푼다(첫 인자가 이름표인 꼴도 놓치지 않게 — 보수적으로).
- 'python|node|ruby|perl -c|-e <글>' 과 그 heredoc 표준 입력은 'code' 로 넘긴다(판정은 부르는 쪽).
- 환경을 다시 정함(VAR=값·VAR+=값 접두나 홀로, env VAR=값·-i·-u, export·declare·typeset·local·readonly·unset·read,
  printf -v)을 한 셸 안에서 모은다(eval·source 는 같은 셸, sh -c·스크립트·$( )·믿는 스크립트의 인자는 물려받기만). 모은 것은
  그 셸의 글 전체에 건다(차례·되풀이와 무관하게 — 다시 정한 것이 있으면 처음부터 다시 걷는다): HOME 이면 ~·$HOME·${HOME}·인자
  없는 cd 를 풀지 않고, TMPDIR·PWD 면 그 변수를, CDPATH 면 상대 cd 를 풀지 않는다. 무엇이든 다시 정했으면 믿는 스크립트로 보지
  않고(안을 보지 않는 스크립트의 동작을 환경이 바꾼다), 셸이 시작·찾기에 쓰는 것(START_ENV)이면 셸·스크립트 실행 안도 볼 수
  없다(unknown). 명령의 'redefined' 에 이름들 — 쓰기 대상을 푸는 쪽도 resolve(…, redefined) 로 같게 판다.
- '$( … )' 의 짝은 괄호 깊이·따옴표·이스케이프·주석·case 갈래·안쪽 heredoc 본문·맨 산술을 건너 찾는다(case 는 명령 자리 낱말만 —
  낱말 처음의 '{' 뒤도 명령 자리). 따옴표 없는 heredoc 본문의
  '$( )'·'`…`' 는 본문 글자 그대로 찾는다(본문의 작은따옴표는 따옴표가 아니다 — 'it's $(…)' 도 본다. 역슬래시를 앞에 붙인 '$(' 는 글).
- 명령마다 더 싣는 것(판정은 부르는 쪽): 'bg'(뒤 '&' 로 띄움), 'lead'(걷기 전 첫 낱말 — for·while 같은 되풀이), 'xargs_procs'
  (xargs -P 값), 'vars'(그 명령이 보는 이 셸의 변수 — 홀로 선 지정·export·앞머리 지정, 새 셸은 물려받는다), 'wrapped_by'(그 명령을
  인자로 감싼 믿는 스크립트들의 실제 경로), 'in_file'(디스크에 있던 스크립트 파일 본문에서 나온 명령 — 이 명령 글에 쓴 셸 글(-c·heredoc·
  같은 명령 안에서 만든 파일)이 아니다. 그 본문 안의 -c·$( ) 도 같다).
- wide=True(모든 세션의 명령 규칙이 쓴다, 긱 울타리는 쓰지 않는다)면 더 넓게 편다: 믿지 않는 스크립트의 뒤 인자도 자리마다 명령으로
  다시 풀고(믿는 스크립트처럼 — 'sh <감싸는 스크립트> <이름> <명령>' 꼴), 자리 훑기는 믿는 스크립트나 ssh 를 만나면 멈춘다(그 뒤는
  감싼 것·다른 기기). 같은 명령 안 heredoc 으로 만든 파일(cat·tee)을 뒤에서 스크립트로 돌리면 그 본문을 보고, 파이프로 셸에 넘긴
  heredoc 본문(셸 -s·'-'·/dev/stdin 포함)을 셸 본문으로 본다. 환경을 다시 정해도 믿는 스크립트는 믿고 셸 안도 본다(정직 신호 —
  OS 경계가 아니다). 훑기는 한 층만 — 훑어 나온 자리는 다시 훑지 않고(eval·source 로 같은 셸에서 다시 풀어도 — 표지가 ctx 에
  실린다), 그 자리의 경로 꼴 낱말은 그 훑기에서 처음 만난 실행 권한 있는 셸 shebang 파일 하나만 본문을 읽는다('<감싸개> n ./x.sh' — 인자로
  준 실행 권한 없는 파일은 읽지 않고, 바이너리·셸 아닌 shebang 은 몫을 쓰지 않는다. 옛 풀이는 '/' 든 인자 n 개에 2^n). 경로 꼴 ssh 는 스크립트가 아니다. '셸 <스크립트> <인자…>' 는 '[스크립트]+인자' 명령도 하나 더
  낸다. 스크립트 본문을 읽지 못하면 그 명령의 unknown 에 단다(명령 전체를 Unreadable 로 올리지 않는다). 명령마다 'spot'(뿌리,
  낱말 자리) — 같은 낱말을 본 명령과 훑기 양쪽에서 보면 부르는 쪽이 하나로 센다.
- 프로세스 치환 '<( … )'·'>( … )' 안은 명령으로 다시 풀고 자리는 '/dev/fd/63'. '$'…'' (ANSI-C 따옴표)는 글로 읽는다. '$(( … ))'
  와 명령 자리의 '(( … ))' 는 산술 — 안의 '<<' 는 heredoc 이 아니고(heredoc 떼기가 건넌 산술은 안의 '<'·'>' 를 가려 낱말
  나누기도 리다이렉트로 읽지 않는다 — 판정 한 자리), 안의 '$( )' 만 명령이다. '$( )'·'<( )' 안 heredoc 은 안쪽 풀이가 뗀다. 셸과 같게 둘째 '(' 의 짝이 끝 ')'
  바로 앞일 때만 산술이고(_arith_end), 아니면 '$(' 서브셸 치환·겹친 서브셸이다(': $((rm x); :)'). 셸 옵션 묶음 안 o·O 는 값 하나를 받는다('-euo pipefail').
  감싸는 명령에 zsh noglob·nocorrect·repeat N, script [옵션] <파일> <명령>(리눅스 -c <글>).
읽지 못한 글(따옴표 짝 안 맞음·너무 깊음)은 Unreadable.

이 파일은 다른 플러그인에 바이트까지 같은 사본이 있다(플러그인 사이에는 코드를 나눠 쓰지 않는다) — 고치면 두 자리를 함께 고친다.
어긋나면 구조 검사(.agents/tools/structure.py 의 COPIES)가 실패한다.
"""
import itertools
import os
import re
import shlex

SEPARATORS = {";", "&&", "||", "|", "&", "(", ")", "|&", ";;"}
REDIRECTS = {">", ">>", ">|", "&>", "&>>", "<", "<<", "<<<", ">&", "<&", "<>"}
OPERATORS = sorted(SEPARATORS | REDIRECTS, key=len, reverse=True)
KEYWORDS = {"{", "}", "!", "then", "do", "else", "elif", "if", "while", "until", "time"}
SHELLS = {"sh", "bash", "zsh", "dash", "ksh"}
INTERPRETERS = {"python", "python3", "node", "ruby", "perl"}
GIT_GLOBAL_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path", "--config-env"}
GIT_PATH_ENV = ("GIT_DIR", "GIT_WORK_TREE")
# 감싸는 명령과 값을 받는 옵션
WRAPPERS = {"env": {"-u", "--unset", "-C", "--chdir", "-S", "--split-string"}, "command": set(), "exec": {"-a"},
            "nohup": set(), "time": set(), "builtin": set(), "nice": {"-n", "--adjustment"},
            "caffeinate": {"-t", "-w"}, "noglob": set(), "nocorrect": set(), "repeat": set(),
            "sudo": {"-u", "-g", "-C", "-h", "-p", "-U", "-D", "-r", "-t"},  # 금지 목록 데이터(sudo 옵션)
            "timeout": {"-s", "--signal", "-k", "--kill-after"}, "stdbuf": {"-i", "-o", "-e"},
            "xargs": {"-I", "-i", "-n", "-P", "-L", "-l", "-s", "-E", "-e", "-d", "-a", "--delimiter", "--arg-file",
                      "--max-args", "--max-procs", "--max-lines", "--replace"}}
XARGS = "$XARGS"
# script(1) — 옵션 뒤 기록 파일 하나, 그 뒤가 돌릴 명령(macOS). 값을 받는 짧은 옵션 글자(macOS -F·-t, 리눅스 -c·-E·-o·-m·-I·-O·-B·-T)
SCRIPT_VALUE_LETTERS = "FtcEomIOBT"
SCRIPT_LONG = {"--command": "c", "--echo": "E", "--output-limit": "o", "--logging-format": "m", "--log-in": "I",
               "--log-out": "O", "--log-io": "B", "--log-timing": "T", "--timing": "T"}
PROCESS_SUB = "/dev/fd/63"  # '<( … )'·'>( … )' 자리에 셸이 넘기는 글(그 꼴의 하나)
HEREDOC = re.compile(r"<<(-?)[ \t]*(['\"]?)([A-Za-z_][A-Za-z0-9_.-]*)\2")
MASK = dict((c, chr(0xE000 + i)) for i, c in enumerate(";&|()<>"))
UNMASK = dict((ord(v), k) for k, v in MASK.items())
MAX_DEPTH = 6
_SPOTS = itertools.count(1)
MAX_SCRIPT = 256 * 1024
ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*\+?=")
NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
# 셸이 시작하며 읽는 파일(zsh $ZDOTDIR|$HOME/.zshenv, bash $BASH_ENV, sh $ENV)과 명령 찾기(PATH, zsh 의 path)를 바꾸는 환경
START_ENV = ("HOME", "PATH", "path", "ZDOTDIR", "BASH_ENV", "ENV")
DECLARERS = {"export", "declare", "typeset", "local", "readonly", "unset", "read", "integer", "float"}


def env_name(word):
    """'VAR=값'·'VAR+=값'·'VAR' → VAR(이름 꼴이 아니면 None)."""
    name = word.split("=", 1)[0].rstrip("+") if "=" in word else word
    return name if NAME.match(name) else None


def redefinition_problem(names):
    """다시 정한 환경 이름들 → 믿는 스크립트로 보지 않는 까닭 한 줄."""
    names = sorted(names)
    start = [n for n in names if n in START_ENV]
    shown = ", ".join(start or names)
    return ("환경(%s)을 다시 정한 명령은 믿는 스크립트(잠금)로 감싼 것으로 보지 않는다 — 셸은 ~·시작 파일·명령 찾기·스크립트 "
            "동작을 다시 정한 값으로 해 훅이 본 파일과 실제로 도는 파일이 다를 수 있다. 환경을 다시 정하지 말고 그대로 감싸고, 감쌀 "
            "명령에 필요한 환경은 스크립트 뒤에 'env VAR=값 <명령>' 으로 준다" % shown)


class Unreadable(Exception):
    pass


def unmask(text):
    return text.translate(UNMASK)


# ── 글 다듬기 ─────────────────────────────────────────────────────────

def cut_heredocs(text):
    """(heredoc 본문을 뗀 글, [(따옴표 끝말인가, 본문)]) — 본문은 나온 차례대로."""
    out, bodies, pending, quote, i, n = [], [], [], None, 0, len(text)
    while i < n:
        ch = text[i]
        if quote:
            if ch == "\\" and quote == '"' and i + 1 < n:
                out.append(text[i:i + 2])
                i += 2
                continue
            if ch == quote:
                quote = None
            out.append(ch)
            i += 1
            continue
        if ch == "\\" and i + 1 < n:
            out.append(text[i:i + 2])
            i += 2
            continue
        if ch == "$" and text.startswith("$'", i):
            end = _ansi_end(text, i)
            out.append(text[i:end])
            i = end
            continue
        if text.startswith("$((", i):  # 산술 — 안의 '<<' 는 heredoc 이 아니다(산술이 아니면 '$(' 서브셸 치환 — 아래로)
            end = _arith_end(text, i + 1)
            if end is not None:
                out.append(text[i:end + 1])
                i = end + 1
                continue
        if text.startswith("$(", i) or (text.startswith(("<(", ">("), i) and (i == 0 or text[i - 1] not in "<>")):
            end = _sub_end(text, i + 2)  # 치환 안 heredoc 은 안쪽 풀이가 뗀다 — 바깥이 떼면 안쪽 셸이 본문을 잃는다
            out.append(text[i:end + 1])
            i = end + 1
            continue
        if text.startswith("((", i) and (i == 0 or text[i - 1] in " \t\n;&|("):  # 명령 자리의 맨 산술·for (( … ))
            end = _arith_end(text, i)
            if end is not None:
                out.append(_mask_arith(text[i:end + 1]))
                i = end + 1
                continue
        if ch in "'\"":
            quote = ch
        elif text.startswith("<<", i) and not text.startswith("<<<", i) and (i == 0 or text[i - 1] != "<"):
            m = HEREDOC.match(text, i)
            if m:
                pending.append((m.group(1) == "-", m.group(3), bool(m.group(2))))
                out.append("<< %s" % m.group(3))
                i = m.end()
                continue
        elif ch == "\n" and pending:
            out.append("\n")
            i += 1
            for dash, word, quoted in pending:
                lines = []
                while i < n:
                    end = text.find("\n", i)
                    end = n if end < 0 else end
                    line, i = text[i:end], end + 1
                    if (line.lstrip("\t") if dash else line) == word:
                        break
                    lines.append(line)
                bodies.append((quoted, "\n".join(lines)))
            pending = []
            continue
        out.append(ch)
        i += 1
    bodies += [(quoted, "") for _, _, quoted in pending]
    return "".join(out), bodies


def _prepare(text):
    """따옴표 안 구분 글자를 가리고, 주석·파일 번호를 걷고, 줄바꿈을 ';' 로."""
    out, quote, i, n = [], None, 0, len(text)
    while i < n:
        ch = text[i]
        if quote:
            if ch == "\\" and quote == '"' and i + 1 < n:
                out.append(text[i] + MASK.get(text[i + 1], text[i + 1]))
                i += 2
                continue
            if ch == quote:
                quote = None
                out.append(ch)
            else:
                out.append(MASK.get(ch, ch))
            i += 1
            continue
        if ch == "\\" and i + 1 < n:
            nxt = text[i + 1]
            out.append(" " if nxt == "\n" else (MASK[nxt] if nxt in MASK else text[i:i + 2]))
            i += 2
            continue
        start = i == 0 or text[i - 1] in " \t\n;&|("
        if ch == "$" and text.startswith("$'", i):
            end, closed = _ansi_scan(text, i)
            if not closed:
                out.append(text[i + 1:])  # 짝 없는 따옴표 — 나누기가 읽지 못함으로 알린다
                break
            body = "".join(MASK.get(c, c) for c in _ansi_decode(text[i + 2:end - 1]))
            out.append("'" + body.replace("'", "'\\''") + "'")
            i = end
            continue
        if ch in "'\"":
            quote = ch
            out.append(ch)
        elif ch == "#" and start:
            end = text.find("\n", i)
            i = n if end < 0 else end
            continue
        elif ch.isdigit() and start:
            j = i
            while j < n and text[j].isdigit():
                j += 1
            if j < n and text[j] in "<>":
                i = j
                continue
            out.append(text[i:j])
            i = j
            continue
        elif ch == "\n":
            out.append(" ; ")
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def _split_punct(tok):
    if not tok or any(c not in ";&|()<>" for c in tok) or tok in SEPARATORS or tok in REDIRECTS:
        return [tok]
    out, i = [], 0
    while i < len(tok):
        for op in OPERATORS:
            if tok.startswith(op, i):
                out.append(op)
                i += len(op)
                break
        else:
            out.append(tok[i])
            i += 1
    return out


def tokens(text):
    lex = shlex.shlex(_prepare(text), posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    lex.commenters = ""
    try:
        raw = list(lex)
    except ValueError as error:
        raise Unreadable(str(error))
    out = []
    for tok in raw:
        out += _split_punct(tok)
    return out


SUB_MARK = "$__SUB"


WORD_END = " \t\n;&|()<>"


def _single_end(text, i):
    """i: 작은따옴표 자리 → 닫는 따옴표 다음 자리(없으면 글 끝)."""
    j = text.find("'", i + 1)
    return len(text) if j < 0 else j + 1


def _ansi_scan(text, i):
    """i: '$'(뒤가 작은따옴표 — ANSI-C 따옴표 $'…') 자리 → (닫는 따옴표 다음 자리, 닫혔나). 안의 역슬래시는 이스케이프."""
    j, n = i + 2, len(text)
    while j < n:
        if text[j] == "\\":
            j += 2
            continue
        if text[j] == "'":
            return j + 1, True
        j += 1
    return n, False


def _ansi_end(text, i):
    return _ansi_scan(text, i)[0]


ANSI_ESCAPES = {"n": "\n", "t": "\t", "\\": "\\", "'": "'", '"': '"', "?": "?", "e": "\x1b", "E": "\x1b", "a": "\a",
                "b": "\b", "f": "\f", "r": "\r", "v": "\v"}


def _ansi_decode(raw):
    """$'…' 의 안 글을 편다(흔한 이스케이프만 — 나머지는 글자 그대로)."""
    out, k = [], 0
    while k < len(raw):
        if raw[k] == "\\" and k + 1 < len(raw):
            out.append(ANSI_ESCAPES.get(raw[k + 1], raw[k:k + 2]))
            k += 2
            continue
        out.append(raw[k])
        k += 1
    return "".join(out)


def _tick_end(text, i):
    """i: 백틱 자리 → 닫는 백틱 자리(없으면 글 끝)."""
    j = i + 1
    while j < len(text):
        if text[j] == "\\":
            j += 2
            continue
        if text[j] == "`":
            return j
        j += 1
    return len(text)


def _double_end(text, i):
    """i: 큰따옴표 자리 → 닫는 따옴표 다음 자리(없으면 글 끝). 안의 '$( )'·'`…`' 는 건너뛴다."""
    j, n = i + 1, len(text)
    while j < n:
        ch = text[j]
        if ch == "\\":
            j += 2
            continue
        if ch == '"':
            return j + 1
        if ch == "`":
            j = _tick_end(text, j) + 1
            continue
        if text.startswith("$(", j):
            j = _sub_end(text, j + 2) + 1
            continue
        j += 1
    return n


CMD_KEYWORDS = {"then", "do", "else", "elif", "if", "while", "until", "time", "!", "{"}  # 뒤가 다시 명령 자리인 낱말


def _arith_end(text, i):
    """i: '((' 의 첫 '(' 자리 → 산술이면 짝인 끝 ')' 자리, 아니면 None. 셸과 같게 둘째 '(' 의 짝이 끝 ')' 바로 앞일 때만
    산술이다 — ': $((rm x); :)'·'((rm x); ls)' 처럼 둘째 '(' 의 짝 뒤에 다른 글이 오면 셸은 산술로 읽지 못하고 명령 치환·
    겹친 서브셸로 돌린다(그러면 안은 명령이다)."""
    k = _sub_end(text, i + 2)
    if k + 1 < len(text) and text[k + 1] == ")":
        return k + 1
    return None


def _mask_arith(seg):
    """맨 산술 '(( … ))' 글 → 안의 '<'·'>' 를 가린 글(안쪽 '$( )'·'`…`' 는 그대로). heredoc 등록(cut_heredocs)이 건넌
    산술을 낱말 나누기도 리다이렉트로 읽지 않게 — 읽으면 _finish 가 뒤에 오는 진짜 heredoc 본문을 가져간다."""
    keep = _spans(seg)
    out, k = [], 0
    for start, end, _ in keep:
        out.append("".join(MASK.get(c, c) if c in "<>" else c for c in seg[k:start]))
        out.append(seg[start:end])
        k = end
    out.append("".join(MASK.get(c, c) if c in "<>" else c for c in seg[k:]))
    return "".join(out)


def _sub_end(text, i, case_aware=True):
    """i: '$(' 바로 뒤 자리 → 짝 ')' 자리(없으면 글 끝). 따옴표·이스케이프·주석·case 갈래(짝 없는 ')')·안쪽 heredoc 본문을 건넌다.
    'case'·'esac' 는 명령 자리(글 처음, ';'·'&'·'|'·'('·줄바꿈·then 같은 낱말 뒤)의 낱말만 센다 — 'grep -c case f' 의 인자는 아니다.
    case 로 세고도 짝을 못 찾아 글 끝까지 삼켰으면 case 를 보지 않는 옛 방식(괄호 깊이)으로 한 번 더 찾는다 — 낱말 하나로 뒤 글
    전체가 치환 안으로 들어가 울타리가 느슨해지지 않게."""
    depth, cases, j, n, start, cmdpos, pending, seen = 1, 0, i, len(text), True, True, [], False
    while j < n:
        ch = text[j]
        if ch == "\\":
            j, start, cmdpos = j + 2, False, False
            continue
        if ch == "\n" and pending:
            j += 1
            for dash, word in pending:
                while j < n:
                    end = text.find("\n", j)
                    end = n if end < 0 else end
                    line, j = text[j:end], end + 1
                    if (line.lstrip("\t") if dash else line) == word:
                        break
            j, pending, start, cmdpos = min(j, n), [], True, True
            continue
        if text.startswith("$'", j):
            j, start, cmdpos = _ansi_end(text, j), False, False
            continue
        if ch == "'":
            j, start, cmdpos = _single_end(text, j), False, False
            continue
        if ch == '"':
            j, start, cmdpos = _double_end(text, j), False, False
            continue
        if ch == "`":
            j, start, cmdpos = _tick_end(text, j) + 1, False, False
            continue
        if text.startswith("$(", j):
            j, start, cmdpos = _sub_end(text, j + 2) + 1, False, False
            continue
        if cmdpos and text.startswith("((", j):  # 명령 자리의 맨 산술 — 안의 '<<' 는 heredoc 이 아니다
            end = _arith_end(text, j)
            if end is not None:
                j, start, cmdpos = end + 1, False, False
                continue
        if text.startswith("<<", j) and not text.startswith("<<<", j):
            m = HEREDOC.match(text, j)
            if m:
                pending.append((m.group(1) == "-", m.group(3)))
                j, start, cmdpos = m.end(), False, False
                continue
        if ch == "#" and start:
            end = text.find("\n", j)
            j = n if end < 0 else end
            continue
        if start and (ch.isalpha() or ch == "_"):
            m = re.match(r"[A-Za-z_][A-Za-z0-9_]*", text[j:])
            word, after = m.group(0), j + len(m.group(0))
            whole = after >= n or text[after] in WORD_END
            if whole and cmdpos and case_aware:
                if word == "case":
                    cases, seen = cases + 1, True
                elif word == "esac" and cases:
                    cases -= 1
            cmdpos = whole and cmdpos and word in CMD_KEYWORDS
            j, start = after, False
            continue
        if ch == "(":
            depth += 1
            cmdpos = True
        elif ch == ")":
            if not (cases and depth == 1):  # case 갈래 끝 'a)' 는 짝이 아니다
                depth -= 1
                if depth == 0:
                    return j
            cmdpos = bool(cases)  # 갈래 무늬 뒤는 명령 자리
        elif ch in ";&|\n":
            cmdpos = True
        elif ch == "{" and start and (j + 1 >= n or text[j + 1] in " \t\n"):
            cmdpos = True  # 낱말 처음의 '{' — 묶음·함수 본문('f() { case …') 뒤는 명령 자리
        elif ch not in " \t{!":
            cmdpos = False
        start = ch in WORD_END
        j += 1
    if seen:
        again = _sub_end(text, i, case_aware=False)
        if again < n:
            return again
    return n


def _spans(text, heredoc=False):
    """맨 바깥 '$( … )'·'`…`' 들 — [(시작, 끝 다음, 안 글)]. 작은따옴표 안은 셸이 펴지 않아 뺀다(큰따옴표 안의 작은따옴표는 글자).
    heredoc=True(따옴표 없는 heredoc 본문)면 따옴표는 모두 글자다. '\\' 뒤 글자는 이스케이프."""
    out, j, n, dq = [], 0, len(text), False
    while j < n:
        ch = text[j]
        if ch == "\\":
            j += 2
            continue
        if not heredoc and ch == '"':
            dq = not dq
        elif not heredoc and not dq and text.startswith("$'", j):
            j = _ansi_end(text, j)
            continue
        elif not heredoc and not dq and ch == "'":
            j = _single_end(text, j)
            continue
        elif ch == "`":
            k = _tick_end(text, j)
            out.append((j, min(k + 1, n), text[j + 1:k]))
            j = k + 1
            continue
        elif text.startswith("$((", j) and _arith_end(text, j + 1) is not None:  # 산술 — 안의 '$( )'·'`…`' 만 명령이다
            k = _arith_end(text, j + 1)
            out.append((j, min(k + 1, n), " ; ".join(substitutions(text[j + 3:k - 1], heredoc))))
            j = k + 1
            continue
        elif not heredoc and not dq and text.startswith(("<(", ">("), j) and (j == 0 or text[j - 1] not in "<>"):
            k = _sub_end(text, j + 2)  # 프로세스 치환
            out.append((j, min(k + 1, n), text[j + 2:k]))
            j = k + 1
            continue
        elif text.startswith("$(", j):
            k = _sub_end(text, j + 2)
            out.append((j, min(k + 1, n), text[j + 2:k]))
            j = k + 1
            continue
        j += 1
    return out


def hide_substitutions(text):
    """작은따옴표 밖 '$( … )'·'`…`' 를 자리표 '$__SUB'(풀 수 없는 낱말)로 — 낱말 나누기가 '(' 에서 끊어
    뒤 명령을 앞 조각과 떼지 않게. 프로세스 치환 '<( … )'·'>( … )' 는 셸이 넘기는 꼴 '/dev/fd/63' 으로(장치 — 쓰기 대상이 아니다).
    안쪽은 substitutions 로 따로 푼다."""
    for start, end, _ in reversed(_spans(text)):
        text = text[:start] + (PROCESS_SUB if text[start] in "<>" else SUB_MARK) + text[end:]
    return text


def substitutions(text, heredoc=False):
    """'$( … )' 와 '`…`' 안의 글들(작은따옴표 안은 빼고 — heredoc=True 면 본문 글자 그대로)."""
    return [inner for _, _, inner in _spans(text, heredoc)]


# ── 경로 ──────────────────────────────────────────────────────────────

def expand(word, base, redefined=()):
    """~·$HOME·$TMPDIR·$PWD 를 편 글. 그래도 '$'·'`' 가 남으면 None(풀 수 없음).
    redefined: 명령이 다시 정한 환경 이름들 — 그 변수(HOME 이면 '~' 도)는 프로세스 값으로 풀지 않는다(None)."""
    home = os.environ.get("HOME") or os.path.expanduser("~")
    if word == "~" or word.startswith("~/"):
        if "HOME" in redefined:
            return None
        word = home + word[1:]
    elif word.startswith("~"):
        word = os.path.expanduser(word)
    values = {"HOME": home, "TMPDIR": os.environ.get("TMPDIR"), "PWD": base}
    for name, value in values.items():
        if name in redefined:
            continue  # 남은 '$이름' 이 아래에서 None 으로
        if value is not None:
            word = word.replace("${%s}" % name, value)
            word = re.sub(r"\$%s(?![A-Za-z0-9_])" % name, lambda _m: value, word)
    if "$" in word or "`" in word or word.startswith("~"):
        return None
    return word


def resolve(word, base, redefined=()):
    """쓰기 대상 낱말 → 실제 경로 또는 None(풀 수 없음). 글롭은 첫 글롭 조각 앞 폴더까지. redefined 는 expand 와 같다."""
    word = expand(word, base, redefined)
    if word is None:
        return None
    if any(c in word for c in "*?["):
        parts = word.split("/")
        keep = []
        for part in parts:
            if any(c in part for c in "*?["):
                break
            keep.append(part)
        word = "/".join(keep) or ("/" if word.startswith("/") else ".")
    if not os.path.isabs(word):
        if base is None:
            return None
        word = os.path.join(base, word)
    return os.path.realpath(word)


def _read(word, base, redefined=()):
    path = resolve(word, base, redefined)
    if not path or not os.path.isfile(path):
        return None
    try:
        if os.path.getsize(path) > MAX_SCRIPT:
            return None
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return None


def _shell_shebang(text):
    first = (text or "").split("\n", 1)[0]
    if not first.startswith("#!"):
        return False
    return any(os.path.basename(w) in SHELLS for w in first[2:].split())


# ── 걷기 ──────────────────────────────────────────────────────────────

def parse(text, cwd, depth=0, trusted=None, inherited=(), ctx=None, wide=False, scope=None):
    """[명령] — 명령은 {"argv", "redirects", "base", "env", "stdin", "piped", "xargs", "unknown", "code", "trusted", "redefined",
    "bg", "lead", "xargs_procs", "vars", "wrapped_by"}.
    안쪽(-c·eval·$( )·스크립트·find -exec)까지 편 것. trusted: 내용을 읽지 않을 스크립트의 실제 경로 모음(없으면 모두 읽는다).
    inherited: 바깥 셸이 다시 정한 환경 이름(새 셸이 물려받는다). ctx: 같은 셸(eval·source)이면 바깥의 모음을 같이 쓴다.
    wide: 더 넓게 편다(머리 주석). scope: 바깥 셸에서 물려받은 변수 값(새 셸의 처음 'vars').
    새 셸은 한 번 걸어 다시 정한 것을 모으고, 있으면 그 모음을 처음부터 걸고 다시 걷는다(뒤에서 다시 정해도·되풀이여도 같게)."""
    if ctx is not None:
        return _walk(text, cwd, depth, trusted, ctx)
    first = _new_ctx(inherited, scope, wide)
    out = _walk(text, cwd, depth, trusted, first)
    if first["redefined"] == set(inherited):
        return out
    return _walk(text, cwd, depth, trusted, _new_ctx(first["redefined"], scope, wide))


def _new_ctx(redefined, scope, wide):
    return {"redefined": set(redefined), "vars": dict(scope or {}), "made": {}, "wide": bool(wide)}


def _child(state, text, base, depth, scope=None):
    """새 셸(sh -c·스크립트·$( )·표준 입력)로 다시 푼다 — 다시 정한 환경과 변수 값은 물려받기만 한다."""
    ctx = state["ctx"]
    return parse(text, base, depth, state.get("trusted"), inherited=ctx["redefined"], wide=ctx["wide"],
                 scope=ctx["vars"] if scope is None else scope)


def _walk(text, cwd, depth, trusted, ctx):
    if depth > MAX_DEPTH:
        raise Unreadable("너무 깊게 감싼 명령")
    body, heredocs = cut_heredocs(text)
    out = []
    for quoted, inner_body in heredocs:
        if not quoted:
            for inner in substitutions(inner_body, heredoc=True):
                out += parse(inner, cwd, depth + 1, trusted, inherited=ctx["redefined"], wide=ctx["wide"], scope=ctx["vars"])
    for inner in substitutions(body):
        out += parse(inner, cwd, depth + 1, trusted, inherited=ctx["redefined"], wide=ctx["wide"], scope=ctx["vars"])
    state = {"base": cwd, "prev": None, "dirs": [], "heredocs": list(heredocs), "trusted": trusted, "ctx": ctx, "fed": []}
    stack, argv, redirects, pending, piped = [], [], [], None, False
    for tok in tokens(hide_substitutions(body)) + [";"]:
        if pending is not None:
            redirects.append((pending, unmask(tok)))
            pending = None
            continue
        if tok in SEPARATORS:
            if argv or redirects:
                found = _finish(argv, redirects, state, piped, depth)
                if tok == "&":
                    for cmd in found:
                        cmd["bg"] = True
                out += found
            piped = tok in ("|", "|&")
            if tok == "(":
                stack.append((state["base"], state["prev"]))
            elif tok == ")" and stack:
                state["base"], state["prev"] = stack.pop()
            argv, redirects = [], []
        elif tok in REDIRECTS:
            pending = tok
        else:
            argv.append(unmask(tok))
    return out


def _cd(state, argv):
    name, args = os.path.basename(argv[0]), argv[1:]
    base = state["base"]
    redefined = state["ctx"]["redefined"]
    if name == "popd":
        new = state["dirs"].pop() if state["dirs"] else None
    else:
        while args and args[0] in ("-L", "-P", "-e", "-@", "--", "-n"):
            args = args[1:]
        if not args and "HOME" in redefined:
            new = None
        elif not args:
            new = os.environ.get("HOME") or os.path.expanduser("~") if name == "cd" else base
        elif args[0] == "-" and name == "cd":
            new = state["prev"]
        elif args[0][:1] in "+-":
            new = None
        elif redefined & {"CDPATH", "cdpath"} and not args[0].startswith(("/", ".", "~", "$")):
            new = None  # 다시 정한 CDPATH 로 찾는다
        else:
            new = resolve(args[0], base, redefined) if not any(c in args[0] for c in "*?[") else None
        if name == "pushd":
            state["dirs"].append(base)
    state["prev"], state["base"] = base, new


def _strip(argv, env, state):
    """앞머리 지정·감싸는 명령을 걷는다 → (남은 argv, 기준 자리, xargs 인가, 다시 풀 글 또는 None, xargs -P 값 또는 None)."""
    i, base, xargs, procs = 0, state["base"], False, None
    redefined = state["ctx"]["redefined"]
    while i < len(argv):
        word = argv[i]
        name = os.path.basename(word)
        if ASSIGN.match(word):
            key, value = env_name(word), word.split("=", 1)[1]
            env[key] = value
            redefined.add(key)
            i += 1
        elif word in KEYWORDS:
            i += 1
        elif name == "script":
            i, again = _skip_script(argv, i + 1)
            if again is not None:
                return [], base, xargs, again, procs
        elif name in WRAPPERS:
            takes = WRAPPERS[name]
            i += 1
            while i < len(argv) and argv[i].startswith("-") and argv[i] != "-":
                flag = argv[i]
                key = flag.split("=", 1)[0]
                value = None
                if key in takes and "=" not in flag and len(flag) == len(key):
                    value = argv[i + 1] if i + 1 < len(argv) else ""
                    i += 2
                elif "=" in flag and key in takes:
                    value = flag.split("=", 1)[1]
                    i += 1
                elif flag[:2] in takes and len(flag) > 2 and not flag.startswith("--"):
                    value = flag[2:]
                    i += 1
                else:
                    i += 1
                if name == "env" and key in ("-C", "--chdir") and value is not None:
                    base = resolve(value, base, redefined)
                if name == "env" and key in ("-i", "--ignore-environment"):
                    redefined.update(START_ENV)  # 환경을 비운다 — HOME·PATH 가 없어진다
                if name == "env" and (key == "--unset" or flag.startswith("-u")) and value and env_name(value):
                    redefined.add(env_name(value))
                if name == "env" and key in ("-S", "--split-string") and value is not None:
                    return [], base, xargs, " ".join([value] + argv[i:]), procs
                if name == "xargs" and key in ("-P", "--max-procs") and value is not None:
                    procs = value
                elif name == "xargs" and flag.startswith("-P") and len(flag) > 2 and not flag.startswith("--"):
                    procs = flag[2:]
            if name == "env":
                while i < len(argv) and (ASSIGN.match(argv[i]) or argv[i] == "-"):
                    if argv[i] == "-":
                        redefined.update(START_ENV)
                        i += 1
                        continue
                    key, value = env_name(argv[i]), argv[i].split("=", 1)[1]
                    env[key] = value
                    redefined.add(key)
                    i += 1
            if name in ("timeout", "repeat") and i < len(argv):
                i += 1
            if name == "xargs":
                xargs = True
        else:
            break
    return argv[i:], base, xargs, None, procs


def _skip_script(argv, i):
    """script(1) 의 옵션과 기록 파일을 건넌다 → (돌릴 명령의 자리, -c 로 준 명령 글 또는 None)."""
    while i < len(argv) and argv[i].startswith("-") and argv[i] != "-":
        word = argv[i]
        if word == "--":
            i += 1
            break
        if word.startswith("--"):
            key = word.split("=", 1)[0]
            letter = SCRIPT_LONG.get(key)
            value = word.split("=", 1)[1] if "=" in word else (argv[i + 1] if letter and i + 1 < len(argv) else None)
            i += 1 if "=" in word or not letter else 2
            if letter == "c" and value is not None:
                return i, value
            continue
        i += 1
        for at, letter in enumerate(word[1:], 1):
            if letter in SCRIPT_VALUE_LETTERS:
                value = word[at + 1:] or (argv[i] if i < len(argv) else None)
                if not word[at + 1:]:
                    i += 1
                if letter == "c" and value is not None:
                    return i, value
                break
    return min(i + 1, len(argv)), None  # 기록 파일 하나를 건넌다


def _interp(head):
    """인터프리터(python3.12 같은 판 붙은 이름도)인가 — 셸 스크립트로 읽지 않는다."""
    return head.rstrip("0123456789.") in INTERPRETERS


def _command(argv, redirects, base, env, piped, xargs, stdin, redefined=()):
    return {"argv": argv, "redirects": redirects, "base": base, "env": env, "stdin": stdin, "piped": piped,
            "xargs": xargs, "unknown": [], "code": None, "trusted": None, "redefined": frozenset(redefined),
            "bg": False, "lead": None, "xargs_procs": None, "vars": dict(env), "wrapped_by": frozenset(), "spot": None,
            "in_file": False}


def _keep_vars(ctx, head, args, env):
    """이 셸의 변수 값 — 홀로 선 지정(head 없음)·export·declare 류의 X=값, unset X."""
    if head is None:
        ctx["vars"].update(env)
    elif head == "unset":
        for word in args:
            ctx["vars"].pop(word, None)
    elif head in DECLARERS:
        for word in args:
            if "=" in word and not word.startswith(("-", "+")) and env_name(word):
                ctx["vars"][env_name(word)] = word.split("=", 1)[1]


STDIN_SCRIPTS = ("-", "/dev/stdin", "/dev/fd/0", "/proc/self/fd/0")


def _remember_made(state, cmd, head, body):
    """heredoc 을 받은 cat·tee 가 쓰는 파일 → 그 본문(wide 면 뒤에서 그 파일을 스크립트로 돌릴 때 본문을 본다, 아니어도
    디스크 파일 본문('in_file')으로 치지 않는다)."""
    targets = [t for op, t in cmd["redirects"] if op in (">", ">>", ">|")]
    if head == "tee":
        targets += _positionals(cmd["argv"][1:])
    for word in targets:
        path = resolve(word, cmd["base"], state["ctx"]["redefined"])
        if path:
            state["ctx"]["made"][path] = body


def _script_text(state, word, base, redefined):
    """스크립트 본문 — wide 면 같은 명령 안에서 만든 본문이 먼저."""
    if state["ctx"]["wide"]:
        path = resolve(word, base, redefined)
        if path and path in state["ctx"]["made"]:
            return state["ctx"]["made"][path]
    return _read(word, base, redefined)


def _on_disk(state, word, base, redefined):
    """스크립트 본문이 디스크의 파일에서 오는가(같은 명령 안 heredoc 으로 만든 파일이 아니다 — wide 가 아니면 디스크의 옛 본문을
    읽지만 그래도 만든 파일로 친다)."""
    path = resolve(word, base, redefined)
    return not (path and path in state["ctx"]["made"])


def _declared(head, args):
    """export·declare·typeset·local·readonly·unset·read(와 printf -v) 가 정하는 이름들."""
    if head == "printf":
        return [args[i + 1] for i, w in enumerate(args[:-1]) if w == "-v" and env_name(args[i + 1])]
    if head not in DECLARERS:
        return []
    return [env_name(w) for w in args if not w.startswith(("-", "+")) and env_name(w)]


def _runs_shell(head, argv, args):
    """셸이 새로 뜨거나(sh·bash·zsh…, 경로로 실행하는 파일 — 셸 shebang 인지 모를 수 있다) 같은 셸이 파일을 읽는가(source·.)."""
    return head in SHELLS or (head in ("source", ".") and bool(args)) or ("/" in argv[0] and not _interp(head))


def _body(state, cmd, text, base, depth, scope=None, same=False, file=False):
    """스크립트 본문을 다시 푼다. wide 면 본문을 읽지 못해도(따옴표 짝·너무 깊음) 바깥 명령 판정을 멈추지 않고 그 명령의
    unknown 에 단다 — 남의 큰 스크립트(빌드 래퍼 같은) 본문 하나로 명령 전체가 읽지 못함이 되지 않게. 긱 울타리는 그대로 올린다.
    file: 본문이 디스크의 파일에서 왔다 — 나온 명령마다 'in_file'."""
    try:
        if same:
            found = parse(text, base, depth + 1, state.get("trusted"), ctx=state["ctx"])  # 같은 셸
        else:
            found = _child(state, text, base, depth + 1, scope)
        if file:
            for one in found:
                one["in_file"] = True
        return found
    except Unreadable as error:
        if not state["ctx"]["wide"]:
            raise
        cmd["unknown"].append("스크립트 본문을 읽지 못했다: %s" % error)
        return []


def _shell_script(args):
    """셸 머리 뒤 인자 → ('c', -c 글 자리) · ('s', 자리) · ('script', 자리) · (None, None). 옵션 묶음 안 o·O 는 값 하나를 받는다
    ('-euo pipefail' 의 pipefail 은 값), '+' 옵션도 같다."""
    j = 0
    while j < len(args):
        word = args[j]
        if word.startswith("--"):
            j += 1
            continue
        if word[:1] in "-+" and len(word) > 1:
            letters = word[1:]
            values = sum(1 for c in letters if c in "oO")
            if word[0] == "-" and "c" in letters:
                return "c", j + 1 + values
            if word[0] == "-" and "s" in letters:
                return "s", j + 1 + values
            j += 1 + values
            continue
        return "script", j
    return None, None


def _finish(raw, redirects, state, piped, depth):
    env = {}
    stdin = None
    heredoc_in = False
    for op, target in redirects:
        if op == "<<":
            if state["heredocs"]:
                stdin = state["heredocs"].pop(0)[1]
                heredoc_in = True
                state["fed"].append(stdin)
        elif op == "<<<":
            stdin = target
    argv, base, xargs, again, procs = _strip(raw, env, state)
    ctx = state["ctx"]
    redefined, wide = ctx["redefined"], ctx["wide"]
    # 훑기(_scan)에서 나온 자리: wide 는 다시 훑지 않고, 경로 꼴 낱말의 파일은 그 훑기의 첫 실행 파일만 읽는다(한 층만 — 지수
    # 시간 막기). 같은 셸(eval·source)로 다시 풀어도 표지는 ctx 에 실려 이어진다(새 상태로 훑기가 되살아나지 않게)
    scanned = wide and (state.get("scanned", False) or ctx.get("scanned", False))
    if again is not None:
        return _child(state, again, base, depth + 1, dict(ctx["vars"], **env))
    if not argv:
        _keep_vars(ctx, None, [], env)
        if redirects:
            return [_command([], redirects, state["base"], env, piped, xargs, stdin, redefined)]
        return []
    spot = (state.get("root") or next(_SPOTS), state.get("offset", 0) + len(raw) - len(argv))
    if xargs:
        argv = argv + [XARGS]
    head = os.path.basename(argv[0])
    redefined.update(_declared(head, argv[1:]))
    _keep_vars(ctx, head, argv[1:], env)
    if head in ("cd", "pushd", "popd") and not xargs:
        _cd(state, argv)
        return []
    cmd = _command(argv, redirects, base, env, piped, xargs, stdin, redefined)
    scope = cmd["vars"] = dict(ctx["vars"], **env)
    cmd["lead"], cmd["xargs_procs"], cmd["spot"] = raw[0], procs, spot
    out = [cmd]
    args = argv[1:]
    if heredoc_in and head in ("cat", "tee"):
        _remember_made(state, cmd, head, stdin)
    if redefined & set(START_ENV) and _runs_shell(head, argv, args):
        cmd["unknown"].append(redefinition_problem(redefined) + "(셸·스크립트 실행 안도 볼 수 없다)")
        if not wide:
            return out
    if head in SHELLS:
        kind, j = _shell_script(args)
        script = args[j] if kind == "script" else None
        if kind == "c":
            if j < len(args):
                out += _child(state, args[j], base, depth + 1, scope)
            return out
        if wide and script in STDIN_SCRIPTS:
            script = None
        if script is not None and _is_trusted(state, script, base, cmd):
            return out + _wrapped(cmd, script, args[j + 1:], base, state, depth)
        if cmd["unknown"] and not wide:
            return out
        if script is not None:
            if wide:  # 셸에 넘긴 스크립트를 머리로 한 명령도 하나 더 — 이름 규칙(deny)이 머리를 본다
                extra = _command([script] + args[j + 1:], [], base, env, piped, xargs, stdin, redefined)
                extra.update(vars=scope, lead=raw[0], xargs_procs=procs, spot=(spot[0], spot[1] + j + 1))
                out.append(extra)
            text = _script_text(state, script, base, redefined)
            if text is None:
                cmd["unknown"].append("셸 스크립트 %s 를 읽지 못했다" % script)
            else:
                out += _body(state, cmd, text, base, depth, scope, file=_on_disk(state, script, base, redefined))
            if wide and not scanned:
                out += _scan(cmd, args[j + 1:], base, state, depth)
        elif stdin is not None:
            out += _child(state, stdin, base, depth + 1, scope)
        elif piped and wide and state["fed"]:
            for fed in state["fed"]:  # 파이프로 받은 heredoc 본문 — 앞 조각 어디서 받았든 셸 본문으로 본다
                out += _child(state, fed, base, depth + 1, scope)
        elif piped:
            cmd["unknown"].append("셸(%s)이 파이프로 받은 명령은 볼 수 없다" % head)
    elif head in ("source", ".") and args and _is_trusted(state, args[0], base, cmd):
        out += _wrapped(cmd, args[0], args[1:], base, state, depth)
    elif head in ("source", ".") and args:
        if cmd["unknown"] and not wide:
            return out
        text = _script_text(state, args[0], base, redefined)
        if text is None:
            cmd["unknown"].append("셸 스크립트 %s 를 읽지 못했다" % args[0])
        else:
            out += _body(state, cmd, text, base, depth, same=True, file=_on_disk(state, args[0], base, redefined))
        if wide and not scanned:
            out += _scan(cmd, args[1:], base, state, depth)
    elif head == "eval":
        out += parse(" ".join(args), base, depth + 1, state.get("trusted"), ctx=state["ctx"])  # 같은 셸
    elif "/" in argv[0] and not _interp(head) and _is_trusted(state, argv[0], base, cmd):
        out += _wrapped(cmd, argv[0], args, base, state, depth)
    elif "/" in argv[0] and not _interp(head) and not (wide and head == "ssh"):
        if cmd["unknown"] and not wide:
            return out
        text = _first_run(state, argv[0], base, redefined) if scanned else _script_text(state, argv[0], base, redefined)
        if text is not None and _shell_shebang(text):
            out += _body(state, cmd, text, base, depth, scope, file=_on_disk(state, argv[0], base, redefined))
        if wide and not scanned:
            out += _scan(cmd, args, base, state, depth)
    elif head == "find":
        out += _find_runs(argv, base, state, piped, depth)
    if _interp(head):
        cmd["code"] = interpreter_code(argv)
        if cmd["code"] is None and stdin is not None and all(a == "-" or a.startswith("-") for a in args):
            cmd["code"] = stdin
    return out


def _first_run(state, word, base, redefined):
    """훑기 자리의 경로 꼴 머리가 그 훑기에서 처음 만난 셸 스크립트 실행 파일이면 그 본문, 아니면 None('<감싸개> n ./x.sh' 가
    '<감싸개> n sh x.sh' 처럼 보이게). 실행 권한이 없는 파일(린터에 넘긴 스크립트 같은 인자)·바이너리·셸이 아닌 shebang 은
    몫을 쓰지 않고 다음 후보로 넘긴다(첫 줄만 보고 거른다). 한 훑기에 하나만 읽는다(다시 훑지 않으니 읽기는 낱말 수에 선형)."""
    left = state["ctx"].get("reads")
    if not left or left[0] <= 0:
        return None
    path = resolve(word, base, redefined)
    if not path or not os.path.isfile(path) or not os.access(path, os.X_OK):
        return None
    try:
        with open(path, "rb") as f:
            head = f.read(256).decode("utf-8", "replace")
    except OSError:
        return None
    if not _shell_shebang(head):
        return None
    text = _script_text(state, word, base, redefined)
    if text is None or not _shell_shebang(text):
        return None
    left[0] -= 1
    return text


def _is_trusted(state, word, base, cmd):
    """word 가 믿는 스크립트인가. 그 파일이라도 이 셸에서 환경을 다시 정했으면 믿지 않고 cmd 에 까닭(unknown)을 단다 — 안을
    보지 않는 스크립트의 동작(잠금 자리 같은)을 환경이 바꾼다."""
    trusted = state.get("trusted")
    if not trusted:
        return False
    redefined = state["ctx"]["redefined"]
    path = resolve(word, base, redefined)
    if path is None or path not in trusted:
        return False
    if redefined and not state["ctx"]["wide"]:
        cmd["unknown"].append(redefinition_problem(redefined))
        return False
    return True


def _wrapped(cmd, script, args, base, state, depth):
    """믿는 스크립트 — 내용은 읽지 않고, 뒤 인자들은 자리마다 거기서 시작하는 명령으로 다시 푼다
    ('이름표 git push' 의 'git push' 도, 'bash -c …' 도 잡히게). 스크립트 자신의 쓰기만 믿고 감싼 명령은 그대로 본다.
    인자는 스크립트가 띄우는 새 프로세스라 그 안에서 다시 정한 환경은 바깥으로 올라가지 않는다(물려받기만).
    거기서 나온 명령마다 'wrapped_by' 에 이 스크립트의 실제 경로를 더한다."""
    cmd["trusted"] = resolve(script, base)
    return _scan(cmd, args, base, state, depth, cmd["trusted"])


def _scan(cmd, args, base, state, depth, mark=None):
    """스크립트 뒤 인자들을 자리마다 거기서 시작하는 명령으로 다시 푼다(믿는 스크립트와 wide 의 믿지 않는 스크립트).
    mark: 나온 명령의 'wrapped_by' 에 더할 경로. wide 면 믿는 스크립트나 ssh 로 시작하는 자리에서 멈춘다 — 그 뒤는 그것이 감싼
    명령(그 스크립트의 'wrapped_by' 로 이미 나온다)이거나 다른 기기의 명령이다."""
    out, reads = [], [1]  # 이 훑기에서 본문을 읽을 경로 꼴 실행 파일 수(_first_run)
    root, first = cmd["spot"][0], cmd["spot"][1] + len(cmd["argv"]) - len(args)  # 같은 낱말 자리를 하나로 세게
    for k in range(len(args)):
        sub = dict(state, base=base, dirs=list(state["dirs"]), heredocs=[], scanned=True, root=root, offset=first + k,
                   ctx=dict(state["ctx"], redefined=set(state["ctx"]["redefined"]), vars=dict(cmd["vars"]), scanned=True,
                            reads=reads))
        found = _finish(list(args[k:]), [], sub, False, depth + 1)
        if mark:
            for one in found:
                one["wrapped_by"] = one["wrapped_by"] | {mark}
        out += found
        if state["ctx"]["wide"] and found and found[0]["argv"] and (
                found[0]["trusted"] or os.path.basename(found[0]["argv"][0]) == "ssh"):
            break
    return out


def find_starts(argv):
    out = []
    for word in argv[1:]:
        if word.startswith("-") or word in ("(", "!", ")"):
            break
        out.append(word)
    return out or ["."]


def _find_runs(argv, base, state, piped, depth):
    out, i = [], 1
    starts = find_starts(argv)
    while i < len(argv):
        if argv[i] in ("-exec", "-execdir", "-ok", "-okdir"):
            j = i + 1
            while j < len(argv) and argv[j] not in (";", "+"):
                j += 1
            inner = argv[i + 1:j]
            if inner:
                for start in starts:
                    sub = dict(state, base=base, root=None, offset=0)
                    out += _finish([start if w == "{}" else w for w in inner], [], sub, piped, depth + 1)
            i = j + 1
            continue
        i += 1
    return out


# ── git ───────────────────────────────────────────────────────────────

def git_call(argv, env=None):
    """git 호출이면 {"sub","args","dirs","alias"} — dirs: [(옵션, 값)] (-C·--git-dir·--work-tree·GIT_DIR·GIT_WORK_TREE)."""
    if not argv or os.path.basename(argv[0]) != "git":
        return None
    i, dirs, alias = 1, [], False
    for key in GIT_PATH_ENV:
        if env and key in env:
            dirs.append((key, env[key]))
    while i < len(argv):
        word = argv[i]
        key = word.split("=", 1)[0]
        if key in GIT_GLOBAL_WITH_VALUE:
            value = word.split("=", 1)[1] if "=" in word and word.startswith("--") else (
                argv[i + 1] if i + 1 < len(argv) else "")
            i += 1 if "=" in word and word.startswith("--") else 2
            if key in ("-C", "--git-dir", "--work-tree"):
                dirs.append((key, value))
            if key in ("-c", "--config-env") and "alias" in value.lower().split("=", 1)[0]:
                alias = True
            continue
        if word.startswith("-"):
            i += 1
            continue
        return {"sub": word, "args": argv[i + 1:], "dirs": dirs, "alias": alias}
    return {"sub": None, "args": [], "dirs": dirs, "alias": alias}


def short_flags(args):
    """짧은 옵션 묶음을 낱 글자로 편 집합과 긴 옵션 집합."""
    found = set()
    for word in args:
        if word == "--":
            break
        if word.startswith("--"):
            found.add(word.split("=", 1)[0])
        elif word.startswith("-") and len(word) > 1:
            for ch in word[1:]:
                found.add("-" + ch)
    return found


def interpreter_code(argv):
    """python -c·node -e 꼴이면 그 코드 글."""
    if not argv or os.path.basename(argv[0]).rstrip("0123456789.") not in INTERPRETERS:
        return None
    for at, word in enumerate(argv[1:], 1):
        if word in ("-c", "-e") or (word.startswith("-") and not word.startswith("--") and word[-1] in "ce"
                                    and len(word) > 2 and os.path.basename(argv[0]).startswith("perl")):
            return argv[at + 1] if at + 1 < len(argv) else None
    return None


def commit_message(args):
    """git commit 의 인자 → (제목, 막을 까닭 또는 None)."""
    messages, i = [], 0
    banned = {"--amend": "--amend(단계 커밋을 고쳐 쓰지 않는다)", "-F": "-F", "--file": "--file",
              "-C": "-C", "-c": "-c", "--reuse-message": "--reuse-message", "--reedit-message": "--reedit-message",
              "--fixup": "--fixup", "--squash": "--squash", "-t": "-t", "--template": "--template",
              "-e": "-e(편집기)", "--edit": "--edit(편집기)", "--no-verify": "--no-verify", "-n": "-n(--no-verify)"}
    while i < len(args):
        word = args[i]
        if word == "--":
            break
        key = word.split("=", 1)[0]
        if key in banned:
            return None, "git commit %s 는 쓰지 않는다 — 커밋은 git commit -m \"<흐름> <단계>: …\" 꼴로만" % banned[key]
        if word in ("-m", "--message"):
            if i + 1 < len(args):
                messages.append(args[i + 1])
            i += 2
            continue
        if word.startswith("--message="):
            messages.append(word.split("=", 1)[1])
        elif word.startswith("-m") and len(word) > 2:
            messages.append(word[2:])
        elif re.match(r"^-[a-zA-Z]{2,}$", word) and "m" in word:
            joined = word[1:]
            if joined.endswith("m") and i + 1 < len(args):
                if "n" in joined:
                    return None, "git commit -n(--no-verify) 는 쓰지 않는다"
                messages.append(args[i + 1])
                i += 2
                continue
            return None, "git commit 의 묶인 짧은 옵션 %s 는 읽지 않는다 — -m 을 따로 쓴다" % word
        i += 1
    if not messages:
        return None, "git commit 은 -m \"<흐름> <단계>: …\" 로만 한다(편집기·파일 메시지 없이)"
    title = messages[0].split("\n", 1)[0].strip()
    if "$(" in messages[0] or "`" in messages[0] or SUB_MARK in messages[0]:
        return None, "커밋 메시지는 글자 그대로 -m 에 쓴다($( )·` ` 없이)"
    return title, None


# ── 쓰기 대상 ─────────────────────────────────────────────────────────

WRITE_ALL = {"rm", "rmdir", "unlink", "touch", "mkdir", "truncate", "tee", "shred"}
WRITE_SKIP_FIRST = {"chmod", "chown", "chgrp"}
VALUE_OPTS = {"mkdir": {"-m", "--mode"}, "truncate": {"-s", "--size", "-r", "--reference"},
              "touch": {"-r", "--reference", "-t", "-d", "--date"}, "install": {"-m", "--mode", "-o", "--owner",
                                                                                  "-g", "--group", "-S", "--suffix"},
              "cp": {"-S", "--suffix"}, "mv": {"-S", "--suffix"}, "ln": {"-S", "--suffix"},
              "rsync": {"-e", "--rsh", "--exclude", "--include", "--filter", "-f", "--files-from", "--chmod"},
              "scp": {"-P", "-i", "-o", "-F", "-c", "-l", "-J"}}
WRITE_HEADS = WRITE_ALL | WRITE_SKIP_FIRST | {"cp", "mv", "ln", "install", "rsync", "scp", "dd", "sed", "perl",
                                              "curl", "wget", "tar", "unzip", "find"}
SPECIAL_TARGETS = ("/dev/null", "/dev/stdout", "/dev/stderr", "/dev/tty", "/dev/zero", "/dev/fd/")


def _positionals(args, takes=()):
    out, i, raw = [], 0, False
    while i < len(args):
        word = args[i]
        if raw or word == "-" or not word.startswith("-"):
            out.append(word)
        elif word == "--":
            raw = True
        elif word.split("=", 1)[0] in takes and "=" not in word:
            i += 1
        i += 1
    return out


def _option(args, names):
    for i, word in enumerate(args):
        key = word.split("=", 1)[0]
        if key in names:
            if "=" in word:
                return word.split("=", 1)[1]
            return args[i + 1] if i + 1 < len(args) else ""
        for name in names:
            if not name.startswith("--") and word.startswith(name) and len(word) > len(name) \
                    and not word.startswith("--"):
                return word[len(name):]
    return None


def write_targets(cmd):
    """명령이 쓰거나 지우는 대상 낱말들(풀기 전). 리다이렉트 포함."""
    out = []
    for op, target in cmd["redirects"]:
        if op in (">", ">>", ">|", "&>", "&>>", "<>"):
            out.append(target)
        elif op == ">&" and not re.match(r"^(\d+|-)$", target):
            out.append(target)
    argv = cmd["argv"]
    if not argv:
        return out
    head, args = os.path.basename(argv[0]), argv[1:]
    takes = VALUE_OPTS.get(head, set())
    pos = _positionals(args, takes)
    if head in WRITE_ALL:
        out += pos
    elif head in WRITE_SKIP_FIRST:
        out += pos[1:]
    elif head in ("cp", "ln", "install", "rsync", "scp", "mv"):
        target = _option(args, ("-t", "--target-directory"))
        if target is not None:
            out.append(target)
            if head == "mv":
                out += pos
        elif head == "install" and short_flags(args) & {"-d", "--directory"}:
            out += pos
        elif head == "mv":
            out += pos
        elif head == "ln" and len(pos) == 1:
            out.append(".")
        elif len(pos) >= 2:
            dest = pos[-1]
            out.append(XARGS + "remote" if re.match(r"^[^/]*:", dest) and head in ("rsync", "scp") else dest)
        elif cmd["xargs"]:
            out.append(XARGS)
    elif head == "dd":
        out += [a[3:] for a in args if a.startswith("of=")]
    elif head == "sed" and any(a.startswith("-i") or a.startswith("--in-place") for a in args):
        files, i, has_script = [], 0, any(a in ("-e", "-f", "--expression", "--file") or a.startswith("--expression=")
                                          for a in args)
        while i < len(args):
            word = args[i]
            if word == "-i" and i + 1 < len(args) and (args[i + 1] == "" or re.match(r"^\.[\w.~-]*$", args[i + 1])):
                i += 2
                continue
            if word in ("-e", "-f", "--expression", "--file"):
                i += 2
                continue
            if not word.startswith("-"):
                files.append(word)
            i += 1
        out += files if has_script else files[1:]
    elif head == "perl" and any(re.match(r"^-[a-zA-Z]*i", a) for a in args):
        files, i, has_code = [], 0, False
        while i < len(args):
            word = args[i]
            if re.match(r"^-[a-zA-Z]*[eE]$", word):
                has_code = True
                i += 2
                continue
            if not word.startswith("-"):
                files.append(word)
            i += 1
        out += files if has_code else files[1:]
    elif head == "curl":
        for name in (("-o", "--output"), ("--output-dir",)):
            value = _option(args, name)
            if value is not None:
                out.append(value)
    elif head == "wget":
        for name in (("-O", "--output-document"), ("-P", "--directory-prefix")):
            value = _option(args, name)
            if value is not None:
                out.append(value)
    elif head == "tar" and (any(a.startswith("-") and "x" in a and not a.startswith("--") for a in args[:1] + args)
                            or "--extract" in args or (args and not args[0].startswith("-") and "x" in args[0])):
        value = _option(args, ("-C", "--directory"))
        out.append(value if value is not None else ".")
    elif head == "unzip":
        value = _option(args, ("-d",))
        out.append(value if value is not None else ".")
    elif head == "find" and "-delete" in args:
        out += find_starts(argv)
    if cmd["xargs"] and head in WRITE_HEADS and XARGS not in out:
        out.append(XARGS)
    return out


def recursive_rm(cmd):
    argv = cmd["argv"]
    if not argv or os.path.basename(argv[0]) != "rm":
        return False
    flags = short_flags(argv[1:])
    return bool(flags & {"-r", "-R", "--recursive"})
