import importlib.util
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
SRC = os.path.join(PLUGIN_DIR, "src")
SCRIPTS = os.path.join(SRC, "scripts")  # import 길 — 공용 libs 와 패키지를 이름으로 찾는다
PACKAGE_DIR = os.path.join(SCRIPTS, "agent_auth")
ENTRY = os.path.join(PACKAGE_DIR, "main.py")
# 다른 패키지의 scripts 와 이름이 겹치지 않게 파일로 불러온다(measure 는 scripts 의 다른 모듈을 쓰지 않는다).
_spec = importlib.util.spec_from_file_location("agent_auth_measure", os.path.join(PACKAGE_DIR, "libs", "measure.py"))
measure = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(measure)

GIT_ENV = {
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
}

# 가짜 토큰만 쓴다.
FAKE = {"a": "sk-ant-oatFAKE-aaaaaaaaaaaaaaaaaaaa", "b": "sk-ant-oatFAKE-bbbbbbbbbbbbbbbbbbbb",
        "c": "sk-ant-oatFAKE-cccccccccccccccccccc"}
NEW = "sk-ant-oatFAKE-newnewnewnewnewnewnew"


FULL_POLICY = {"limit": {"five_hour": 85, "seven_day": 95},
               "fallback": {"five_hour": 95, "seven_day": 99.5},
               "recover": {"five_hour": 15, "seven_day": 2},
               "reset_grace": 15}
# 남의 칸·모르는 칸 — 고쳐 써도 그대로 남아야 한다
OTHERS = {"place": {"machines": {"m": {"host": "192.0.2.1"}}, "project": {"repo": "r"}},
          "agents": {"agent-home": {"git": {"name": "n", "email": "e"}}}, "someone": [1, {"a": None}]}


def entry(name, order, enabled=True):
    return {"token": FAKE[name], "account": "acct-" + name, "issued": None,
            "policy": dict(json.loads(json.dumps(FULL_POLICY)), order=order, enabled=enabled)}


def headers(five, seven, status="allowed", five_status="allowed", seven_status="allowed"):
    """퍼센트 → 가짜 재기 파일의 한 줄(결과 꼴)."""
    return {"status": status,
            "five_hour": {"used": five, "reset": "2027-01-15 17:00", "status": five_status},
            "seven_day": {"used": seven, "reset": "2027-01-16 20:46", "status": seven_status}}


def reset_at(row, when):
    """가짜 재기 한 줄의 7일 창 풀리는 시각을 바꾼다(None 이면 모름)."""
    row["seven_day"]["reset"] = when
    return row


class Base(unittest.TestCase):
    """세팅 파일은 git 저장소의 .claude/studio.local.json(무시됨) — 지금 자리(cwd)로 찾는다."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        top = os.path.realpath(self.tmp.name)
        self.repo = os.path.join(top, "repo")
        os.makedirs(os.path.join(self.repo, ".claude"))
        self.git("init", "-q")
        self.file = os.path.join(self.repo, ".claude", "studio.local.json")
        self.usage_file = os.path.join(top, "usage.json")
        with open(os.path.join(self.repo, ".gitignore"), "w") as f:
            f.write(".claude/*.local.json\n")
        with open(os.path.join(self.repo, "other.txt"), "w") as f:
            f.write("x\n")
        self.git("add", ".gitignore", "other.txt")
        self.git("commit", "-q", "-m", "init")
        self.write_pool({"a": entry("a", 1), "b": entry("b", 2), "c": entry("c", 3)})
        self.usage({})
        self.now = None  # 지금 시각(로컬 "YYYY-MM-DD HH:MM") — 주면 AGENTS_AGENT_AUTH_NOW 로 넘긴다

    def tearDown(self):
        self.tmp.cleanup()

    def env(self):
        env = {k: v for k, v in os.environ.items() if k != "STUDIO_SETTINGS"}
        env.update(GIT_ENV)
        env["AGENTS_AGENT_AUTH_USAGE_FILE"] = self.usage_file
        env["GIT_CEILING_DIRECTORIES"] = os.path.realpath(self.tmp.name)
        env.pop("AGENTS_AGENT_AUTH_NOW", None)
        if self.now:
            env["AGENTS_AGENT_AUTH_NOW"] = self.now
        return env

    def git(self, *args):
        done = subprocess.run(["git", "-C", self.repo] + list(args), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, env=dict(os.environ, **GIT_ENV))
        return done.returncode, done.stdout.strip()

    def write_pool(self, tokens):
        value = json.loads(json.dumps(OTHERS))
        value["agents"]["agent-auth"] = {"tokens": tokens}
        with open(self.file, "w") as f:
            f.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
        os.chmod(self.file, 0o600)

    def whole(self):
        with open(self.file) as f:
            return json.load(f)

    def read_pool(self):
        return self.whole()["agents"]["agent-auth"]["tokens"]

    def usage(self, rows):
        with open(self.usage_file, "w") as f:
            json.dump(rows, f)

    def cmd(self, *args, **kw):
        return subprocess.run([sys.executable, ENTRY] + list(args), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, env=kw.get("env") or self.env(),
                              input=kw.get("stdin", ""), cwd=kw.get("cwd", self.repo))

    def ok(self, *args, **kw):
        done = self.cmd(*args, **kw)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNoValue(done.stdout + done.stderr, allow=kw.get("allow"))
        return json.loads(done.stdout)

    def stops(self, text, *args, **kw):
        done = self.cmd(*args, **kw)
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertIn(text, done.stderr)
        self.assertNoValue(done.stdout + done.stderr)
        return done

    def assertNoValue(self, text, allow=None):
        for value in list(FAKE.values()) + [NEW]:
            if value != allow:
                self.assertNotIn(value, text)

    def assertKeptOthers(self):
        whole = self.whole()
        for key in ("place", "someone"):
            self.assertEqual(whole[key], OTHERS[key])
        self.assertEqual(whole["agents"]["agent-home"], OTHERS["agents"]["agent-home"])
        self.assertEqual(list(whole), ["place", "agents", "someone"])
        self.assertEqual(stat.S_IMODE(os.stat(self.file).st_mode), 0o600)
        self.assertEqual(self.git("log", "--format=%s")[1], "init")
        self.assertEqual(self.git("status", "--porcelain")[1], "")

    def head(self):
        return self.git("rev-parse", "HEAD")[1]


class AgentAuthTest(Base):
    # show

    def test_show_masks_values(self):
        shown = self.ok("show")
        self.assertEqual(list(shown), ["a", "b", "c"])
        self.assertEqual(shown["a"]["token"]["head"], FAKE["a"][:10])
        self.assertEqual(len(shown["a"]["token"]["sha256"]), 8)
        self.assertEqual(shown["b"]["policy"]["recover"], {"five_hour": 15, "seven_day": 2})

    # usage

    def test_usage_all_and_one(self):
        self.usage({"a": headers(10, 20), "b": {"state": "쓸 수 없음"}, "c": {"error": "network"}})
        rows = self.ok("usage")
        self.assertEqual([(r["name"], r["state"]) for r in rows], [("a", "잼"), ("b", "쓸 수 없음"), ("c", "못 잼")])
        self.assertEqual(rows[0]["five_hour"]["used"], 10.0)
        rows = self.ok("usage", "--token", "b")
        self.assertEqual([r["name"] for r in rows], ["b"])
        self.stops("풀에 없는 토큰", "usage", "--token", "zz")

    def test_without_measure_api_every_token_is_unmeasured(self):
        """요청을 보내는 부분(libs/measure_api.py)을 뺀 판(공개판) — import 오류 없이 모두 못 잼, 기존 못 잼 길을 탄다."""
        src = os.path.join(os.path.realpath(self.tmp.name), "src")
        shutil.copytree(SRC, src, ignore=shutil.ignore_patterns("__pycache__", "measure_api.py"))
        scripts = os.path.join(src, "scripts")
        self.assertFalse(os.path.exists(os.path.join(scripts, "agent_auth", "libs", "measure_api.py")))
        env = {k: v for k, v in self.env().items() if k != "AGENTS_AGENT_AUTH_USAGE_FILE"}
        entry_ = os.path.join(scripts, "agent_auth", "main.py")

        def run(*args):
            return subprocess.run([sys.executable, entry_] + list(args), stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, universal_newlines=True, env=env, cwd=self.repo)

        done = run("usage")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNoValue(done.stdout + done.stderr)
        rows = json.loads(done.stdout)
        self.assertEqual([(r["name"], r["state"], r["reason"]) for r in rows],
                         [(n, "못 잼", "이 판에는 사용률 재기가 없다") for n in ("a", "b", "c")])
        done = run("pick")
        self.assertEqual(done.returncode, 2, done.stdout)
        self.assertIn("쓸 수 있는 토큰이 없다", done.stderr)
        done = run("check", "--token", "a")
        self.assertEqual(done.returncode, 0, done.stderr)
        judged = json.loads(done.stdout)
        self.assertEqual((judged["measured"], judged["blocked"]), (False, False))

    def test_measure_reads_what_the_request_part_returns(self):
        """재는 부분이 있으면 그 결과를 그대로 쓴다. 예외는 못 잼(글은 내지 않는다)."""
        class Api(object):
            def __init__(self, answer):
                self.answer = answer

            def measure(self, token):
                if isinstance(self.answer, Exception):
                    raise self.answer
                return self.answer

        kept = measure.measure_api
        old = os.environ.pop("AGENTS_AGENT_AUTH_USAGE_FILE", None)
        try:
            answer = dict(headers(10, 20), state="잼")
            measure.measure_api = Api(answer)
            found = measure.measure("a", FAKE["a"])
            self.assertEqual(found, answer)
            self.assertNotIn("reason", found)
            measure.measure_api = Api(OSError("down"))
            self.assertEqual(measure.measure("a", FAKE["a"])["state"], "못 잼")
        finally:
            measure.measure_api = kept
            if old is not None:
                os.environ["AGENTS_AGENT_AUTH_USAGE_FILE"] = old

    # pick

    def test_pick_first_limit_in_order(self):
        self.usage({"a": headers(90, 10), "b": headers(50, 50), "c": headers(0, 0)})
        chosen = self.ok("pick", allow=FAKE["b"])
        self.assertEqual((chosen["name"], chosen["token"]), ("b", FAKE["b"]))
        self.assertIn("첫째 문턱", chosen["reason"])

    def test_pick_limit_is_inclusive(self):
        self.usage({"a": headers(85, 95)})
        self.assertEqual(self.ok("pick", "--name-only")["name"], "a")

    def test_pick_second_limit(self):
        self.usage({"a": headers(96, 10), "b": headers(90, 99), "c": headers(10, 99.5)})
        chosen = self.ok("pick", "--name-only")
        self.assertEqual(chosen["name"], "b")
        self.assertNotIn("token", chosen)
        self.assertIn("둘째 문턱", chosen["reason"])

    def test_pick_skips_disabled_rejected_unusable_unmeasured(self):
        tokens = self.read_pool()
        tokens["a"]["policy"]["enabled"] = False
        self.write_pool(tokens)
        self.usage({"a": headers(0, 0), "b": headers(0, 0, status="rejected"), "c": {"error": "x"}})
        self.stops("쓸 수 있는 토큰이 없다", "pick")
        self.usage({"a": headers(0, 0), "b": {"state": "쓸 수 없음"}, "c": headers(20, 20)})
        self.assertEqual(self.ok("pick", "--name-only")["name"], "c")

    def test_pick_none(self):
        self.usage({"a": headers(99, 10), "b": headers(10, 99.9), "c": headers(100, 100)})
        self.stops("쓸 수 있는 토큰이 없다", "pick", "--name-only")

    def test_pick_forced(self):
        self.usage({"a": headers(0, 0), "b": headers(100, 100, status="rejected")})
        chosen = self.ok("pick", "--token", "b", allow=FAKE["b"])
        self.assertEqual((chosen["name"], chosen["token"]), ("b", FAKE["b"]))
        tokens = self.read_pool()
        tokens["c"]["policy"]["enabled"] = False
        self.write_pool(tokens)
        self.stops("꺼진 토큰은 내주지 않는다", "pick", "--token", "c")
        self.stops("풀에 없는 토큰", "pick", "--token", "zz")

    # 쓰는 차례: 7일 창이 먼저 풀리는(리셋이 가까운) 토큰 먼저 — 풀리면 남은 주간량은 버려진다

    def test_pick_nearest_seven_day_reset_first(self):
        """예: a(차례 1) 0%·리셋 4일 뒤, b(차례 2) 48%·리셋 내일 → b 먼저."""
        self.usage({"a": reset_at(headers(0, 0), "2027-01-20 20:00"), "b": reset_at(headers(10, 48), "2027-01-17 20:00"),
                    "c": reset_at(headers(0, 0), "2027-01-19 20:00")})
        self.assertEqual(self.ok("pick", "--name-only")["name"], "b")

    def test_pick_same_reset_falls_back_to_order(self):
        self.usage({"a": reset_at(headers(0, 0), "2027-01-20 20:00"), "b": reset_at(headers(0, 0), "2027-01-17 20:00"),
                    "c": reset_at(headers(0, 0), "2027-01-17 20:00")})
        self.assertEqual(self.ok("pick", "--name-only")["name"], "b")
        tokens = self.read_pool()
        tokens["b"]["policy"]["order"], tokens["c"]["policy"]["order"] = 3, 2
        self.write_pool(tokens)
        self.assertEqual(self.ok("pick", "--name-only")["name"], "c")

    def test_pick_unknown_reset_goes_after_known(self):
        """리셋을 모르는 것(칸 없음·꼴 모름)은 아는 것들 뒤, 저희끼리는 order 로."""
        self.usage({"a": reset_at(headers(0, 0), None), "b": reset_at(headers(0, 0), "모름"),
                    "c": reset_at(headers(50, 50), "2027-01-30 20:00")})
        self.assertEqual(self.ok("pick", "--name-only")["name"], "c")
        self.usage({"a": reset_at(headers(90, 0), "2027-01-17 20:00"), "b": reset_at(headers(0, 0), "모름"),
                    "c": reset_at(headers(0, 0), None)})
        self.assertEqual(self.ok("pick", "--name-only")["name"], "b")

    def test_pick_nearest_reset_over_limit_is_skipped(self):
        """문턱 판정은 그대로 — 리셋이 가장 가까워도 첫째 문턱을 넘으면 건너뛰고, 둘째 문턱 고르기도 리셋 차례로."""
        self.usage({"a": reset_at(headers(0, 0), "2027-01-20 20:00"), "b": reset_at(headers(90, 10), "2027-01-17 20:00"),
                    "c": reset_at(headers(0, 96), "2027-01-18 20:00")})
        self.assertEqual(self.ok("pick", "--name-only")["name"], "a")
        self.usage({"a": reset_at(headers(90, 10), "2027-01-20 20:00"), "b": reset_at(headers(99, 10), "2027-01-17 20:00"),
                    "c": reset_at(headers(90, 96), "2027-01-18 20:00")})
        chosen = self.ok("pick", "--name-only")
        self.assertEqual(chosen["name"], "c")
        self.assertIn("둘째 문턱", chosen["reason"])

    def test_check_switch_goes_to_nearest_reset(self):
        self.usage({"a": reset_at(headers(90, 10), "2027-01-17 20:00"), "b": reset_at(headers(0, 0), "2027-01-20 20:00"),
                    "c": reset_at(headers(0, 0), "2027-01-18 20:00")})
        judged = self.ok("check", "--token", "a")
        self.assertEqual((judged["result"], judged["to"]), ("switch", "c"))

    def test_check_recover_follows_reset_turn(self):
        """회복의 '앞 차례'도 리셋 차례다 — 리셋이 더 가까운 토큰이 회복하면 그리로, order 만 앞선 토큰으로는 가지 않는다."""
        self.usage({"a": reset_at(headers(0, 0), "2027-01-20 20:00"), "b": reset_at(headers(10, 10), "2027-01-17 20:00")})
        self.assertEqual(self.ok("check", "--token", "b")["result"], "keep")
        self.usage({"a": reset_at(headers(0, 0), "2027-01-17 20:00"), "b": reset_at(headers(10, 10), "2027-01-20 20:00"),
                    "c": reset_at(headers(0, 0), "2027-01-16 20:00")})
        judged = self.ok("check", "--token", "b")
        self.assertEqual((judged["result"], judged["to"]), ("switch", "c"))
        self.assertIn("앞 차례 회복", judged["reason"])

    def test_check_unmeasured_in_use_is_not_pushed_back(self):
        """쓰는 토큰을 못 재면 리셋을 모를 뿐 — 뒤로 밀어 order 가 뒤인 토큰으로 옮기지 않는다(앞선 order 의 회복은 그대로)."""
        self.usage({"a": {"error": "x"}, "b": reset_at(headers(0, 0), "2027-01-17 20:00")})
        judged = self.ok("check", "--token", "a")
        self.assertEqual((judged["result"], judged["measured"]), ("keep", False))
        self.usage({"a": reset_at(headers(0, 0), "2027-01-17 20:00"), "b": {"error": "x"}})
        self.assertEqual(self.ok("check", "--token", "b")["to"], "a")

    def test_usage_shows_the_turn_in_use(self):
        """usage(전체)의 turn: 지금 쓰는 차례(켜진 토큰만 1부터, 꺼진 것은 null). 줄의 순서는 order 그대로."""
        tokens = self.read_pool()
        tokens["a"]["policy"]["enabled"] = False
        self.write_pool(tokens)
        self.usage({"a": reset_at(headers(0, 0), "2027-01-16 20:00"), "b": reset_at(headers(0, 0), "2027-01-20 20:00"),
                    "c": reset_at(headers(0, 0), "2027-01-17 20:00")})
        rows = self.ok("usage")
        self.assertEqual([(r["name"], r["turn"]) for r in rows], [("a", None), ("b", 2), ("c", 1)])
        self.assertNotIn("turn", self.ok("usage", "--token", "b")[0])

    # check

    def test_check_keep(self):
        self.usage({"a": headers(80, 10), "b": headers(10, 10)})
        judged = self.ok("check", "--token", "b")
        self.assertEqual((judged["result"], judged["to"]), ("keep", None))

    def test_check_switch_when_over(self):
        self.usage({"a": headers(90, 10), "b": headers(10, 10), "c": headers(0, 0)})
        judged = self.ok("check", "--token", "a")
        self.assertEqual((judged["result"], judged["to"]), ("switch", "b"))

    def test_check_switch_when_disabled_or_unusable(self):
        tokens = self.read_pool()
        tokens["a"]["policy"]["enabled"] = False
        self.write_pool(tokens)
        self.usage({"a": headers(0, 0), "b": {"state": "쓸 수 없음"}, "c": headers(0, 0)})
        self.assertEqual(self.ok("check", "--token", "a")["to"], "c")
        self.assertEqual(self.ok("check", "--token", "b")["to"], "c")

    def test_check_keep_when_self_picked_on_second_limit(self):
        self.usage({"a": headers(90, 10), "b": headers(97, 10), "c": headers(99, 10)})
        judged = self.ok("check", "--token", "a")
        self.assertEqual(judged["result"], "keep")

    def test_check_none(self):
        self.usage({"a": headers(99, 10), "b": headers(99, 10), "c": headers(99, 10)})
        judged = self.ok("check", "--token", "a")
        self.assertEqual((judged["result"], judged["to"]), ("none", None))
        self.stops("풀에 없는 토큰", "check", "--token", "zz")

    def test_check_recover_switches_back(self):
        self.usage({"a": headers(70, 93), "b": headers(10, 10)})
        judged = self.ok("check", "--token", "b")
        self.assertEqual((judged["result"], judged["to"]), ("switch", "a"))
        self.assertIn("앞 차례 회복", judged["reason"])

    def test_check_recover_picks_earliest(self):
        self.usage({"a": headers(0, 0), "b": headers(0, 0), "c": headers(0, 0)})
        self.assertEqual(self.ok("check", "--token", "c")["to"], "a")

    def test_check_no_recover_inside_margin(self):
        self.usage({"a": headers(71, 10), "b": headers(10, 10)})
        self.assertEqual(self.ok("check", "--token", "b")["result"], "keep")
        self.usage({"a": headers(10, 94), "b": headers(10, 10)})
        self.assertEqual(self.ok("check", "--token", "b")["result"], "keep")

    def test_check_blocked_only_when_the_token_cannot_be_used_now(self):
        """blocked: 그 토큰이 한도에 닿았거나(rejected) 쓸 수 없어(401) 지금은 못 쓴다 — 문턱을 넘었을 뿐·꺼짐·못 잼은 아니다."""
        self.usage({"a": headers(100, 40, status="rejected", five_status="rejected"), "b": headers(10, 10),
                    "c": headers(0, 0)})
        judged = self.ok("check", "--token", "a")
        self.assertEqual((judged["result"], judged["to"], judged["blocked"]), ("switch", "b", True))
        self.usage({"a": headers(10, 10), "b": {"state": "쓸 수 없음"}, "c": headers(0, 0)})
        self.assertEqual(self.ok("check", "--token", "b")["blocked"], True)
        self.usage({"a": headers(90, 10), "b": headers(10, 10), "c": headers(0, 0)})
        over = self.ok("check", "--token", "a")
        self.assertEqual((over["result"], over["blocked"]), ("switch", False))  # 문턱만 넘음 — 아직 쓸 수 있다
        self.assertEqual(self.ok("check", "--token", "b")["blocked"], False)  # keep
        self.usage({"a": {"error": "x"}, "b": headers(10, 10), "c": headers(0, 0)})
        self.assertEqual(self.ok("check", "--token", "a")["blocked"], False)  # 못 잼 — 근거 없음
        self.usage({"a": headers(99, 10, status="rejected"), "b": headers(99, 10), "c": headers(99, 10)})
        none = self.ok("check", "--token", "a")
        self.assertEqual((none["result"], none["blocked"]), ("none", True))
        tokens = self.read_pool()
        tokens["a"]["policy"]["enabled"] = False
        self.write_pool(tokens)
        self.usage({"a": headers(0, 0), "b": headers(10, 10), "c": headers(0, 0)})
        self.assertEqual(self.ok("check", "--token", "a")["blocked"], False)  # 꺼짐은 정책 — 토큰은 쓸 수 있다

    def test_check_no_recover_from_disabled_or_rejected(self):
        self.usage({"a": headers(0, 0, status="rejected"), "b": headers(10, 10)})
        self.assertEqual(self.ok("check", "--token", "b")["result"], "keep")
        tokens = self.read_pool()
        tokens["a"]["policy"]["enabled"] = False
        self.write_pool(tokens)
        self.usage({"a": headers(0, 0), "b": headers(10, 10)})
        self.assertEqual(self.ok("check", "--token", "b")["result"], "keep")

    # 리셋 유예: 첫째 문턱을 넘었어도 그 창의 리셋이 곧(policy.reset_grace 분 안)이면 그 창 때문에는 옮기지 않는다.
    # headers 의 5시간 창 리셋은 2027-01-15 17:00, 7일 창은 2027-01-16 20:46.

    def test_check_grace_keeps_when_five_hour_resets_soon(self):
        """예: 5시간 89%(첫째 문턱 85 넘음)인데 4분 뒤 풀린다 — 세션을 옮기지 않는다."""
        self.now = "2027-01-15 16:56"
        self.usage({"a": headers(89, 10), "b": headers(10, 10), "c": headers(0, 0)})
        judged = self.ok("check", "--token", "a")
        self.assertEqual((judged["result"], judged["to"], judged["blocked"]), ("keep", None, False))
        self.assertIn("리셋 유예", judged["reason"])
        self.now = "2027-01-15 16:45"  # 경계(꼭 15분 뒤) — 들어간다
        self.assertEqual(self.ok("check", "--token", "a")["result"], "keep")
        self.now = "2027-01-15 16:44"  # 16분 뒤 — 지금처럼 옮긴다
        judged = self.ok("check", "--token", "a")
        self.assertEqual((judged["result"], judged["to"]), ("switch", "b"))
        self.assertIn("첫째 문턱 넘음", judged["reason"])

    def test_check_grace_does_not_cover_blocked_or_over_fallback(self):
        """유예는 첫째 문턱에만 — 둘째 문턱을 넘었거나 rejected 면 리셋이 곧이어도 옮긴다."""
        self.now = "2027-01-15 16:56"
        self.usage({"a": headers(96, 10), "b": headers(10, 10)})
        self.assertEqual(self.ok("check", "--token", "a")["to"], "b")
        self.usage({"a": headers(90, 10, status="rejected", five_status="rejected"), "b": headers(10, 10)})
        judged = self.ok("check", "--token", "a")
        self.assertEqual((judged["result"], judged["to"], judged["blocked"]), ("switch", "b", True))

    def test_check_grace_seven_day_window(self):
        """7일 창도 같다 — 그 창의 리셋으로 본다(다른 창의 리셋이 곧이어도 넘은 창의 유예가 되지 않는다)."""
        self.usage({"a": headers(10, 97), "b": headers(10, 10)})
        self.now = "2027-01-16 20:40"
        self.assertEqual(self.ok("check", "--token", "a")["result"], "keep")
        self.now = "2027-01-15 16:56"  # 5시간 창만 곧 풀린다 — 넘은 것은 7일 창
        self.assertEqual(self.ok("check", "--token", "a")["to"], "b")
        self.now = "2027-01-16 20:40"
        self.usage({"a": headers(10, 99.6), "b": headers(10, 10)})  # 둘째 문턱 99.5 넘음
        self.assertEqual(self.ok("check", "--token", "a")["to"], "b")

    def test_check_grace_both_windows_over(self):
        """두 창이 다 넘었으면 둘 다 곧 풀려야 남는다."""
        self.usage({"a": headers(89, 97), "b": headers(10, 10)})
        self.now = "2027-01-15 16:56"
        self.assertEqual(self.ok("check", "--token", "a")["to"], "b")
        row = headers(89, 97)
        row["seven_day"]["reset"] = "2027-01-15 17:05"
        self.usage({"a": row, "b": headers(10, 10)})
        self.assertEqual(self.ok("check", "--token", "a")["result"], "keep")

    def test_check_grace_unknown_or_past_reset_is_no_grace(self):
        """리셋을 모르면(칸 없음·꼴 모름) 또는 이미 지난 시각이면 유예 없음 — 지금처럼 옮긴다."""
        self.now = "2027-01-15 16:56"
        for reset in (None, "모름", "2027-01-15 16:50"):
            with self.subTest(reset=reset):
                row = headers(89, 10)
                row["five_hour"]["reset"] = reset
                self.usage({"a": row, "b": headers(10, 10)})
                self.assertEqual(self.ok("check", "--token", "a")["to"], "b")

    def test_grace_setting_zero_turns_off_and_minutes_change(self):
        """policy.reset_grace(분): 0 이면 끔, 늘리면 더 먼 리셋까지."""
        tokens = self.read_pool()
        tokens["a"]["policy"]["reset_grace"] = 0
        self.write_pool(tokens)
        self.now = "2027-01-15 16:59"
        self.usage({"a": headers(89, 10), "b": headers(10, 10)})
        self.assertEqual(self.ok("check", "--token", "a")["to"], "b")
        tokens["a"]["policy"]["reset_grace"] = 60
        self.write_pool(tokens)
        self.now = "2027-01-15 16:10"
        self.assertEqual(self.ok("check", "--token", "a")["result"], "keep")
        del tokens["a"]["policy"]["reset_grace"]  # 없으면 기본값 15분
        self.write_pool(tokens)
        self.assertEqual(self.ok("check", "--token", "a")["to"], "b")
        self.now = "2027-01-15 16:50"
        self.assertEqual(self.ok("check", "--token", "a")["result"], "keep")

    def test_pick_grace_does_not_skip_token_resetting_soon(self):
        self.usage({"a": headers(89, 10), "b": headers(10, 10)})
        self.now = "2027-01-15 16:56"
        chosen = self.ok("pick", "--name-only")
        self.assertEqual(chosen["name"], "a")
        self.assertIn("리셋 유예", chosen["reason"])
        self.now = "2027-01-15 16:00"
        self.assertEqual(self.ok("pick", "--name-only")["name"], "b")
        self.now = "2027-01-15 16:56"
        self.usage({"a": headers(96, 10), "b": headers(10, 10)})  # 둘째 문턱 넘음 — 건너뛴다
        self.assertEqual(self.ok("pick", "--name-only")["name"], "b")

    def test_check_grace_recover_stays_strict(self):
        """앞 차례 회복은 유예 없이 본다 — 리셋이 곧일 뿐 문턱을 넘은 앞 차례 토큰으로 옮기지 않는다.
        유예로 남은 토큰도 앞 차례가 참으로 회복하면 그리로(유예는 '이 창 때문에 옮기지 않음'일 뿐이다)."""
        self.now = "2027-01-15 16:56"
        self.usage({"a": headers(89, 10), "b": headers(10, 10)})
        self.assertEqual(self.ok("check", "--token", "b")["result"], "keep")
        self.usage({"a": headers(89, 10), "b": headers(10, 10), "c": reset_at(headers(0, 0), "2027-01-16 10:00")})
        judged = self.ok("check", "--token", "a")
        self.assertEqual((judged["result"], judged["to"]), ("switch", "c"))
        self.assertIn("앞 차례 회복", judged["reason"])

    def test_set_and_config_check_grace(self):
        out = self.ok("set", "b", "--reset-grace", "30")
        self.assertEqual(out["change"], "agent-auth: b 리셋 유예 30분")
        self.assertEqual(self.read_pool()["b"]["policy"]["reset_grace"], 30)
        self.stops("바뀌는 것이 없다", "set", "b", "--reset-grace", "30")
        self.stops("--reset-grace", "set", "b", "--reset-grace", "-1")
        self.stops("--reset-grace", "set", "b", "--reset-grace", "곧")
        done = self.cmd("config", "check")
        self.assertEqual(done.returncode, 0, done.stdout)
        for bad in (-1, "15", True, None):
            with self.subTest(bad=bad):
                tokens = self.read_pool()
                tokens["a"]["policy"]["reset_grace"] = bad
                self.write_pool(tokens)
                done = self.cmd("config", "check")
                self.assertEqual(done.returncode, 1, done.stdout)
                self.assertIn("tokens.a.policy.reset_grace", "\n".join(json.loads(done.stdout)["problems"]))

    # set

    def test_set_writes_only_its_section_without_commit(self):
        out = self.ok("set", "b", "--enabled", "false", "--limit-5h", "80", "--recover-7d", "3")
        self.assertEqual(out["change"], "agent-auth: b 끔, 첫째 문턱 5시간 80, 되돌리기 여유 7일 3")
        self.assertEqual(out["file"], self.file)
        policy = self.read_pool()["b"]["policy"]
        self.assertEqual((policy["enabled"], policy["limit"]["five_hour"], policy["recover"]["seven_day"]),
                         (False, 80, 3))
        self.assertEqual(self.read_pool()["a"], entry("a", 1))
        self.assertKeptOthers()

    def test_set_on_defaults_writes_only_given(self):
        tokens = self.read_pool()
        tokens["b"]["policy"] = {"order": 2, "enabled": True}
        self.write_pool(tokens)
        self.stops("바뀌는 것이 없다", "set", "b", "--limit-5h", "85")
        out = self.ok("set", "b", "--fallback-7d", "98")
        self.assertEqual(out["policy"], dict(FULL_POLICY, order=2, enabled=True,
                                             fallback={"five_hour": 95, "seven_day": 98}))
        self.assertEqual(self.read_pool()["b"]["policy"], {"order": 2, "enabled": True,
                                                            "fallback": {"seven_day": 98}})

    def test_set_order_renumbers(self):
        out = self.ok("set", "c", "--order", "1")
        self.assertEqual(out["order"], {"c": 1, "a": 2, "b": 3})
        self.ok("set", "c", "--order", "3")
        self.assertEqual({n: e["policy"]["order"] for n, e in self.read_pool().items()}, {"a": 1, "b": 2, "c": 3})

    def test_set_checks(self):
        before = self.head()
        self.stops("풀에 없는 토큰", "set", "zz", "--enabled", "false")
        self.stops("0~100", "set", "a", "--limit-5h", "101")
        self.stops("0~100", "set", "a", "--enabled", "false", "--fallback-7d", "-1")
        self.stops("하나도", "set", "a")
        self.stops("1~3", "set", "a", "--order", "4")
        self.stops("바뀌는 것이 없다", "set", "a", "--enabled", "true")
        self.assertEqual(self.head(), before)
        self.assertEqual(self.read_pool(), {"a": entry("a", 1), "b": entry("b", 2), "c": entry("c", 3)})

    def test_write_failure_leaves_file(self):
        folder = os.path.dirname(self.file)
        with open(self.file, "rb") as f:
            original = f.read()
        os.chmod(folder, 0o500)
        try:
            self.stops("쓰지 못했다", "set", "a", "--enabled", "false")
        finally:
            os.chmod(folder, 0o700)
        with open(self.file, "rb") as f:
            self.assertEqual(f.read(), original)
        self.assertEqual(os.listdir(folder), ["studio.local.json"])

    def test_works_from_worktree_and_env(self):
        tree = os.path.join(os.path.realpath(self.tmp.name), "repo-wt")
        self.git("worktree", "add", "-q", "-b", "w", tree)
        self.assertEqual(list(self.ok("show", cwd=tree)), ["a", "b", "c"])
        self.ok("set", "a", "--enabled", "false", cwd=tree)
        self.assertFalse(self.read_pool()["a"]["policy"]["enabled"])
        self.assertFalse(os.path.exists(os.path.join(tree, ".claude", "studio.local.json")))
        loose = os.path.join(os.path.realpath(self.tmp.name), "loose")
        os.makedirs(loose)
        self.stops("git 저장소 안이 아니다", "show", cwd=loose)
        env = dict(self.env(), STUDIO_SETTINGS=self.file)
        self.assertEqual(list(self.ok("show", cwd=loose, env=env)), ["a", "b", "c"])
        done = self.stops("STUDIO_SETTINGS 가 가리키는 세팅 파일이 없다", "show",
                          env=dict(env, STUDIO_SETTINGS=os.path.join(loose, "none.json")))
        self.assertIn("agents 플러그인의 settings 스킬", done.stderr)
        os.unlink(self.file)
        self.stops("세팅 파일이 없다", "show")

    def test_bad_section_stops_without_values(self):
        tokens = self.read_pool()
        del tokens["a"]["policy"]["order"]
        tokens["b"]["token"] = "nope-" + FAKE["b"]
        self.write_pool(tokens)
        done = self.stops("config check", "show")
        self.assertIn("tokens.a.policy.order", done.stderr)
        self.assertIn("tokens.b.token: 꼴 틀림", done.stderr)
        with open(self.file, "w") as f:
            json.dump(OTHERS, f)
        self.stops("agents.agent-auth 칸이 없다", "pick")

    # add

    def test_add_reads_value_from_stdin(self):
        out = self.ok("add", "d", "--account", "acct-d", "--issued", "2026-11-19", stdin=NEW + "\n")
        self.assertEqual(out["change"], "agent-auth: d 더함")
        self.assertEqual(out["entry"]["policy"], dict(FULL_POLICY, order=4, enabled=True))
        added = self.read_pool()["d"]
        self.assertEqual(added["token"], NEW)
        self.assertEqual(added["policy"], {"order": 4, "enabled": True})
        self.assertKeptOthers()

    def test_add_checks(self):
        before = self.head()
        self.stops("토큰 값의 꼴", "add", "d", "--account", "x", stdin="")
        self.stops("토큰 값의 꼴", "add", "d", "--account", "x", stdin="sk-ant-api03-nope")
        self.stops("이미 있는 이름", "add", "a", "--account", "x", stdin=NEW)
        self.stops("같은 값이 이미 풀에 있다: b", "add", "d", "--account", "x", stdin=FAKE["b"])
        self.stops("YYYY-MM-DD", "add", "d", "--account", "x", "--issued", "어제", stdin=NEW)
        done = self.cmd("add", "d", NEW, "--account", "x", stdin="")
        self.assertEqual(done.returncode, 2)
        self.assertEqual(self.head(), before)
        self.assertNotIn("d", self.read_pool())

    # remove

    def test_remove(self):
        out = self.ok("remove", "a")
        self.assertEqual(out["order"], {"b": 1, "c": 2})
        self.assertIn("만료되지 않았다", out["note"])
        self.assertIn("user:inference", out["note"])
        self.assertEqual(out["change"], "agent-auth: a 뺌")
        self.assertNotIn("a", self.read_pool())
        self.assertKeptOthers()
        self.stops("풀에 없는 토큰", "remove", "a")

    def test_changes_tell_how_to_match_copies_on_other_machines(self):
        """풀·정책을 바꾸면 다른 기기에 물려준 세팅 사본은 이 판과 달라진다 — 바꾼 그 결과에 맞추는 법 한 줄(예:
        token-c 을 1순위로 바꿔도 다른 기기 사본에는 실리지 않는다). 이 패키지는 기기를 모르므로 견주지 않고 알리기만."""
        told = ["세팅 파일을 바꿨다 — 다른 기기에 물려준 세팅 사본(agent reach·start --machine·move 가 둔 것)이 있으면 "
                "이 판과 다르다(저절로 맞지 않는다). 그 기기마다 `agent reach <기기> --hand-settings` 로 맞춘다"]
        self.assertEqual(self.ok("set", "c", "--order", "1")["notices"], told)
        self.assertEqual(self.ok("add", "d", "--account", "acct-d", stdin=NEW)["notices"], told)
        self.assertEqual(self.ok("remove", "a")["notices"], told)


class DefaultsTest(Base):
    def test_show_fills_missing_or_partial_policy_with_defaults(self):
        tokens = self.read_pool()
        tokens["a"]["policy"] = {"order": 1, "enabled": True}
        tokens["b"]["policy"] = {"order": 2, "enabled": False, "limit": {"five_hour": 70}, "recover": {}}
        self.write_pool(tokens)
        shown = self.ok("show")
        self.assertEqual(shown["a"]["policy"], dict(FULL_POLICY, order=1, enabled=True))
        self.assertEqual(shown["b"]["policy"]["limit"], {"five_hour": 70, "seven_day": 95})
        self.assertEqual(shown["b"]["policy"]["recover"], FULL_POLICY["recover"])
        self.usage({"a": headers(86, 10), "b": headers(10, 10), "c": headers(0, 0)})
        self.assertEqual(self.ok("pick", "--name-only")["name"], "c")
        self.assertEqual(self.read_pool()["a"]["policy"], {"order": 1, "enabled": True})

    def test_policy_file_holds_the_decided_numbers(self):
        with open(os.path.join(SRC, "presets", "policy.json"), encoding="utf-8") as f:
            value = json.load(f)
        self.assertEqual({k: value[k] for k in ("limit", "fallback", "recover", "reset_grace")}, FULL_POLICY)


class ConfigCommandTest(Base):
    def test_example_has_placeholders_only(self):
        value = self.ok("config", "example")
        self.assertEqual(list(value), ["agents"])
        self.assertEqual(list(value["agents"]), ["agent-auth"])
        (name, item), = value["agents"]["agent-auth"]["tokens"].items()
        self.assertTrue(name.startswith("<") and item["token"].startswith("<"))
        self.assertEqual(item["policy"], {"order": 1, "enabled": True})

    def test_skeleton_is_an_empty_pool(self):
        """config skeleton — 빈 뼈대의 이 칸(토큰 없음). 세팅 파일을 읽지 않는다. 빈 풀은 검사에 문제가 아니다(토큰은 골라서 add)."""
        value = self.ok("config", "skeleton")
        self.assertEqual(value, {"agents": {"agent-auth": {"tokens": {}}}})
        self.write_pool({})
        done = self.cmd("config", "check")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_check_good_shows_states_not_values(self):
        tokens = self.read_pool()
        tokens["c"]["policy"] = {"order": 3, "enabled": True}
        self.write_pool(tokens)
        done = self.cmd("config", "check")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertNoValue(done.stdout + done.stderr)
        report = json.loads(done.stdout)
        self.assertEqual((report["ok"], report["section"], report["file"]), (True, "agents.agent-auth", self.file))
        self.assertEqual(report["tokens"]["a"], {"token": "있음", "order": 1, "enabled": True, "defaults": []})
        self.assertEqual(report["tokens"]["c"]["defaults"], ["limit", "fallback", "recover", "reset_grace"])

    def test_check_reports_problems_without_values(self):
        tokens = self.read_pool()
        tokens["a"]["token"] = "x" + FAKE["a"]
        del tokens["b"]["token"]
        tokens["c"]["policy"]["enabled"] = "yes"
        tokens["c"]["policy"]["limit"]["five_hour"] = 120
        tokens["c"]["extra"] = 1
        tokens["bad name"] = dict(entry("a", 1), token=NEW)
        self.write_pool(tokens)
        done = self.cmd("config", "check")
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertNoValue(done.stdout + done.stderr)
        report = json.loads(done.stdout)
        problems = "\n".join(report["problems"])
        for words in ("tokens.a.token: 꼴 틀림", "tokens.b: 열쇠가 맞지 않다 (빠짐: token",
                      "tokens.c.policy.enabled", "tokens.c.policy.limit.five_hour", "모름: extra", "이름 꼴",
                      "policy.order 가 1부터"):
            self.assertIn(words, problems)
        self.assertEqual((report["tokens"]["a"]["token"], report["tokens"]["b"]["token"]), ("꼴 틀림", "없음"))

    def test_no_value_in_any_output(self):
        self.usage({"a": headers(10, 10)})
        for args in (("show",), ("usage",), ("check", "--token", "a"), ("pick", "--name-only"), ("config", "check"),
                     ("config", "example"), ("set", "a", "--order", "2"), ("remove", "c")):
            with self.subTest(args=args):
                done = self.cmd(*args)
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertNoValue(done.stdout + done.stderr)


class IndependenceTest(unittest.TestCase):
    """세팅 찾기 코드는 이 패키지 안에 따로 둔다 — 다른 패키지·플러그인의 코드를 불러 쓰지 않고 남의 칸을 모른다."""

    def test_settings_code_is_its_own(self):
        with open(os.path.join(PACKAGE_DIR, "libs", "settings.py"), encoding="utf-8") as f:
            self.assertIn('KEYS = ("agents", "agent-auth")', f.read())
        pattern = re.compile(r"importlib|\.\./|packages/|plugins/|machines|project|agent-home|worker-thread|commit")
        for sub in ("commands", "libs"):
            folder = os.path.join(PACKAGE_DIR, sub)
            for name in sorted(os.listdir(folder)):
                if name.endswith(".py"):
                    with open(os.path.join(folder, name), encoding="utf-8") as f:
                        source = f.read()
                    self.assertIsNone(pattern.search(source), name)
                    self.assertNotIn("sys.path", source, name)
        self.assertFalse(os.path.exists(os.path.join(PACKAGE_DIR, "libs", "save.py")))


if __name__ == "__main__":
    unittest.main()
