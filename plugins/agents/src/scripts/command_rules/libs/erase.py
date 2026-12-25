"""erase — 명령 글에 지우거나 비우는 것이 있을 수 있는지(permission-request 훅의 판정).

확인 창을 거부로 바꿔도 되는지를 고르는 자리라 한쪽으로만 틀린다: 조금이라도 의심되면 참(창이 그대로 뜬다). 셸이 헷갈리는 글을
받으므로 셸 풀이(shell.parse)를 믿지 않고 글을 그대로 훑는다 — heredoc 본문·따옴표 안·주석까지. 보는 것 넷:
  1. 지우기·덮어쓰기 낱말(WORDS·PHRASES·PAIRS) — 따옴표·역슬래시를 뗀 글에서도(r''m, r\\m)
  2. 무엇을 돌리는지 가리는 것(HIDES) — eval·source·셸에 넘기기·base64 풀기·글자 번호
  3. 명령 자리의 변수·치환·글롭($cmd, `…`, r{m,})
  4. '>' 가 이미 있는 파일이나 알 수 없는 자리를 비우는 것
보지 못하는 것: 부른 프로그램·스크립트 파일(python3 x.py, ./x.sh)이 안에서 하는 일.
"""
import os
import re

_B, _E = r"(?<![A-Za-z0-9])", r"(?![A-Za-z0-9])"
WORDS = re.compile(_B + r"(?:g?rm|del|g?rmdir|g?unlink|g?shred|g?truncate|srm|rmtree|removedirs|rimraf|trash|wipe|erase|delete|deleted|"
                   r"remove|purge|prune|destroy|drop|clean|empty|clear|uninstall|flushall|flushdb|mkfs|diskutil|g?mv|move|g?cp|g?dd|tee|"
                   r"rsync|rclone|install|ln|restore|checkout|switch|rebase|write_text|write_bytes|down|zmv|gc|reflog|gunzip|gzip|bunzip2|bzip2|unxz|xz|unzip|tar)" + _E, re.I)
PHRASES = re.compile(r"rmSync|rmdirSync|unlinkSync|removeSync|writeFile|deleteFile|createWriteStream|os\.(?:rename|replace)|shutil|"
                     r"\bstash\b|--in-place", re.I)
# 둘 다 있으면(차례·사이는 보지 않는다 — 사이를 훑는 식은 긴 글에서 끝없이 되돌아본다)
PAIRS = [(re.compile(a, re.I), re.compile(b, re.I)) for a, b in (
    (r"\breset\b", r"--(?:hard|merge|keep)"),
    (r"\bpush\b", r"\s-[a-zA-Z]*f|--force|--mirror|\s[+:]\S"),
    (r"\b(?:branch|tag|worktree)\b", r"\s-[a-zA-Z]*[dDfM]"),
    (r"\b(?:sed|perl|ruby|gsed)\b", r"\s-[a-zA-Z]*i"),
    (r"\b(?:curl|wget|sort)\b", r"\s-[a-zA-Z]*[oO]|--output"),
    (r"open\s*\(", r"[\"'][rbt]*[wx+]"))]
MAX = 20000  # 이보다 긴 글은 훑지 않고 가리지 못한 것으로 본다
HIDES = re.compile(r"(?<![\w.-])(?:eval|source|alias|exec\s*\(|(?:sh|bash|zsh|dash|ksh|csh|tcsh|fish|pwsh|osascript)(?![\w.-]))|(?:^|[\s;&|({])\.\s|"
                   r"\$\{\([^)]{0,200}e|-(?:exec|execdir|ok|okdir)\s+\S*[$`]|\btrap\b|__import__|getattr|\bb64decode\b|\bbase64\b|\bxxd\b|\bopenssl\b|\\(?:x[0-9a-f]|u[0-9a-f]|[0-7]{2,3})", re.I)
RUNNERS = (r"(?:then|do|else|elif|if|while|until|time|!|sudo|doas|env|command|builtin|exec|nohup|nice|noglob|nocorrect|xargs|timeout|"
           r"caffeinate|coproc|setsid|stdbuf|parallel|repeat|watch|entr|flock|script|su|ssh)")
# 명령 자리: 글머리·가름표 뒤, 앞에 서는 낱말(그 옵션·수·이름=값)을 건너뛴 첫 낱말
HEAD = re.compile(r"(?:^|[;&|\n(`]|(?<!\$)\{)[ \t]*(?:(?:" + RUNNERS + r"|-\S+|\d+\w?|[A-Za-z_]\w*\+?=[^\s;&|()]*)[ \t]+)*([^\s;&|()]+)")
REDIRECT = re.compile(r"(?<![<>=-])(?:\d|&)?>(?!>)([&|!]*)[ \t]*([^\s;&|()<>]*)")
SAFE_TARGETS = ("/dev/null", "/dev/stdout", "/dev/stderr", "/dev/tty")


def may_erase(command, cwd):
    """지우거나 비울 수 있으면(가리지 못해도) 까닭 글, 아니면 None."""
    from command_rules.libs import shell
    if len(command) > MAX:
        return "너무 길다"
    joined = command.replace("\\\n", "")
    for text in (joined, re.sub(r"[\\'\"]", "", joined)):
        if WORDS.search(text) or PHRASES.search(text) or any(a.search(text) and b.search(text) for a, b in PAIRS):
            return "지우기·덮어쓰기 낱말"
    if HIDES.search(joined):
        return "무엇을 돌리는지 가려진 꼴"
    body, _ = shell.cut_heredocs(joined)
    flat, inner = _flatten(body)
    if flat is None:
        return "닫히지 않은 따옴표"
    texts = [flat] + (inner if re.search(r"(?<![\w.-])ssh(?![\w.-])", body) else [])  # ssh 너머 명령은 따옴표 안에 있다
    for text in texts:
        text = re.sub(r"(?<=[\w\]])\+?=\(", "=x x ", text)  # 배열 대입의 '(' 는 명령 자리가 아니다
        text = re.sub(r"(?<!\$)\{(?=\s)", ";", text)  # 묶음 '{ …' 의 안은 명령 자리다
        if re.search(r"(?<![\w.-])case\s", text):
            text = text.replace(")", ";")  # case 가지의 ')' 뒤도 명령 자리다
        if re.search(r"\w=\$\([^()]*\)[ \t]+[$`]", text):
            return "명령 자리의 변수·글롭"
        if re.search(r"(?<![\w.-])(?:ssh|flock)\s[^;|&\n]*[$`]", text):
            return "명령 자리의 변수·글롭"
        heads = re.sub(r"\(\s*\)", ";", text)  # 'f() $cmd' — 함수 몸도 명령 자리다
        heads = re.sub(r"(?:\d|&)?[<>]{1,3}[&|!]*[ \t]*[^\s;&|()<>]+", " ", heads)  # 앞에 선 돌림('>/dev/null $cmd')은 건너뛴다
        for m in HEAD.finditer(heads):
            word = m.group(1)
            if word not in ("[", "[[") and not re.match(r"[A-Za-z_]\w*\+?=", word) and re.search(r"[$`*?\[{~]", word):
                return "명령 자리의 변수·글롭"
        if _empties(text, cwd):
            return "파일을 비우는 '>'"
    return None


def _flatten(text):
    """(따옴표 안의 가름표를 지운 글, 따옴표 안 글들) — 치환이 든 큰따옴표는 그대로 둔다(안이 명령이다). 안 닫혔으면 (None, [])."""
    out, inner, i, n = [], [], 0, len(text)
    while i < n:
        ch = text[i]
        if ch == "\\":
            out.append("_")
            i += 2
            continue
        if ch == "$" and text[i + 1:i + 2] == "'":
            i += 1  # $'…' 의 '$' 는 변수가 아니다
            continue
        if ch not in "'\"":
            out.append(ch)
            i += 1
            continue
        end = i + 1
        while end < n and text[end] != ch:
            end += 2 if text[end] == "\\" and (ch == '"' or text[i - 1:i] == "$") else 1
        if end >= n:
            return None, []
        seg = text[i + 1:end]
        inner.append(seg)
        if ch == '"' and ("$(" in seg or "`" in seg):
            out.append(seg)
        else:
            out.append(re.sub(r"[\s;&|(){}<>`*?\[~]" if ch == '"' else r"[\s;&|(){}<>`*?\[~$]", "_", seg) or "_")
        i = end + 1
    return "".join(out), inner


def _empties(text, cwd):
    """'>' 가 새 파일이 아닌 것을 덮는지 — 글자 그대로의 새 파일 자리와 /dev/null 들만 지나간다."""
    moved = re.search(r"(?<![\w.-])(?:cd|pushd|popd|chdir)(?![\w.-])", text)
    for m in REDIRECT.finditer(text):
        mark, target = m.group(1), m.group(2)
        if text[m.end(1):m.end(1) + 1] == "(" or (mark == "&" and re.match(r"^(?:\d+-?|-)$", target)) or target in SAFE_TARGETS:
            continue  # '>( … )', '>&2'
        before = re.split(r"[;&|\n(){}]", text[:m.start()])[-1].strip()
        if not target or mark[-1:] in ("|", "!") or before in ("", ":", "true", "cat /dev/null"):
            return True
        if re.search(r"[$`*?\[{~=]", target) or (moved and not target.startswith("/")):
            return True
        if os.path.lexists(os.path.join(cwd, target)):
            return True
    return False
