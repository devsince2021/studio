"""작은 셸 읽기 — 명령 글을 조각(낱말 목록)으로 나눈다. 케이스 패키지들이 같이 쓴다(coding-tools 의 guard 를 불러 쓰지 않는다 — 경계 4).

과하게 풀지 않는다: ';'·'&&'·'||'·'|'·'&'·괄호·줄바꿈으로 조각을 나누고, 따옴표를 벗기고, 넘겨주기(> 파일 등)는 뺀다.
'cd <자리>' 조각은 뒤 조각의 자리로 따라가고(풀 수 없는 자리면 None), 빈칸이 든 낱말(sh -c '…'·eval '…')은 찾는 글이 들어
있을 때만 한 층 더 푼다(깊이 3). 못 읽는 글(닫히지 않은 따옴표 등)은 Unclear — 부르는 쪽이 '모르면 막는다'로 다룬다.
변수·치환($…·`…`)은 풀지 않는다 — 낱말에 그대로 남으니 부르는 쪽이 unclear() 로 가린다.
"""
import os
import shlex

OPERATORS = set(";&|()")
REDIRECT = set("<>")
UNCLEAR = ("$", "`", "*", "?", "[")
DEPTH = 3


class Unclear(Exception):
    """명령 글을 읽지 못했다."""


def pieces(text):
    """글 → 조각들 [[낱말…]]. 넘겨주기와 그 대상은 뺀다."""
    lex = shlex.shlex(text.replace("\n", " ; "), posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    lex.commenters = ""
    try:
        tokens = list(lex)
    except ValueError as error:
        raise Unclear(str(error))
    out, cur, skip = [], [], False
    for token in tokens:
        if skip:
            skip = False
            continue
        if token and set(token) <= (OPERATORS | REDIRECT):
            if set(token) & REDIRECT:
                if cur and cur[-1].isdigit():
                    cur.pop()  # 2>&1 의 2
                skip = True  # 넘겨주기의 대상(파일·>&1 의 1)
                continue
            if cur:
                out.append(cur)
                cur = []
            continue
        cur.append(token)
    if cur:
        out.append(cur)
    return out


def walk(text, cwd, needle, depth=0):
    """(낱말 목록, 그 조각이 도는 자리 또는 None) 을 차례로. needle 이 든 빈칸 있는 낱말은 한 층 더 푼다."""
    here = cwd
    for words in pieces(text):
        if words and words[0] == "cd":
            target = words[1] if len(words) > 1 else os.path.expanduser("~")
            if here is None or unclear(target):
                here = None
            else:
                here = os.path.normpath(os.path.join(here, os.path.expanduser(target)))
            continue
        yield words, here
        if depth < DEPTH:
            for word in words:
                if needle in word and any(c.isspace() for c in word):
                    for inner in walk(word, here, needle, depth + 1):
                        yield inner


def unclear(word):
    """변수·치환·글롭이 든 낱말 — 셸이 바꿀 수 있어 글 그대로 믿을 수 없다."""
    return word is None or any(mark in word for mark in UNCLEAR)
