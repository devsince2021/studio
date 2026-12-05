"""run·spawn 이 같이 받는 인자 — 간격·로그 파일·명령 줄 셋·cwd·SIGTERM 의 까닭. 읽어 검사하고(Job), spawn 이 떼어 띄울 run 에
그대로 다시 건넨다(argv)."""
import json
import os

from libs.errors import Stop

ON_TERM = "SIGTERM 을 받았다"  # --on-term 을 안 주면


def add(parser):
    parser.add_argument("--every", type=float, required=True, help="간격(초, 양의 숫자) — 명령을 마친 뒤 이만큼 자고 다시")
    parser.add_argument("--log", required=True, help="줄을 덧붙일 로그 파일(절대 경로, 그 폴더는 있어야 한다)")
    parser.add_argument("--look", required=True, help="간격마다 돌릴 명령 줄(JSON 문자열 배열)")
    parser.add_argument("--begin", help="처음 한 번 돌릴 명령 줄(JSON 문자열 배열) — 답이 끝이면 --end 없이 끝")
    parser.add_argument("--end", help="끝낼 때 한 번 돌릴 명령 줄(JSON 문자열 배열) — {why} 에 끝낸 까닭")
    parser.add_argument("--cwd", help="명령을 돌릴 폴더(없는 폴더면 부른 자리 그대로)")
    parser.add_argument("--on-term", default=ON_TERM, help="SIGTERM 으로 끝날 때 --end 에 건넬 까닭(기본 %r)" % ON_TERM)


def _argv(text, flag):
    if text is None:
        return None
    try:
        value = json.loads(text)
    except ValueError:
        raise Stop("%s 는 JSON 문자열 배열이다: %r" % (flag, text))
    if not isinstance(value, list) or not value or not all(isinstance(v, str) for v in value):
        raise Stop("%s 는 비지 않은 JSON 문자열 배열이다: %r" % (flag, text))
    return value


class Job(object):
    def __init__(self, opts):
        if not opts.every > 0:
            raise Stop("--every 는 양의 숫자(초)다: %r" % opts.every)
        if not os.path.isabs(opts.log):
            raise Stop("--log 는 절대 경로다: %r" % opts.log)
        if not os.path.isdir(os.path.dirname(opts.log)):
            raise Stop("--log 의 폴더가 없다: %s" % os.path.dirname(opts.log))
        if not opts.on_term or "\n" in opts.on_term:
            raise Stop("--on-term 은 비지 않은 한 줄이다: %r" % opts.on_term)
        self.every = opts.every
        self.log = opts.log
        self.look = _argv(opts.look, "--look")
        self.begin = _argv(opts.begin, "--begin")
        self.end = _argv(opts.end, "--end")
        self.cwd = opts.cwd if opts.cwd and os.path.isdir(opts.cwd) else None
        self.on_term = opts.on_term

    def argv(self):
        """run 에 다시 건넬 인자."""
        out = ["--every", repr(self.every), "--log", self.log, "--look", json.dumps(self.look, ensure_ascii=False),
               "--on-term=" + self.on_term]
        for flag, value in (("--begin", self.begin), ("--end", self.end)):
            if value is not None:
                out += [flag, json.dumps(value, ensure_ascii=False)]
        if self.cwd:
            out += ["--cwd", self.cwd]
        return out
