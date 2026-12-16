"""duty — 맡은 일(duty)의 기록 파일이 원본이고 에이전트는 명령으로만 고친다. 훅 셋이 그 파일을 본다:
UserPromptSubmit(이번 턴 시작 표시)·Stop(기록 관문·기한 없는 대기 — 장부와 답 끝 `대기:` 줄·남은 열림·진행·올리지 않은 다음 일,
네 줄 보여 주기)·SessionStart(열린 duty 넣기)·
PreCompact(정리 전 기록). 걷은 턴 끝 판정(헛돌기·오래된 대기·자기 일 대기 다섯)은 막지 않는지만 본다.

명령과 훅 모두 실제 입구(src/scripts/duty/main.py)를 하위 프로세스로 부르고, 훅은 표준 입력에 Claude Code 훅 입력 꼴 JSON 을 그대로
넣는다. Claude 홈은 시험마다 새 임시 폴더(CLAUDE_CONFIG_DIR), HOME 도 임시 폴더, STUDIO_SETTINGS 는 없는 경로(기본값).
"""
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
SRC = os.path.join(PLUGIN_DIR, "src")
SCRIPTS = os.path.join(SRC, "scripts")
ENTRY = os.path.join(SCRIPTS, "duty", "main.py")
HOOKS = os.path.join(PLUGIN_DIR, "src", "hooks", "hooks.json")
ENVS = (".env.example", ".env.production", ".env.test")


def env_file(name):
    """플러그인의 조절 값 파일 하나 → {열쇠: 글}(빈 줄·# 주석·KEY=VALUE 만)."""
    values = {}
    with open(os.path.join(SRC, name), encoding="utf-8") as f:
        for line in f.read().splitlines():
            text = line.strip()
            if text and not text.startswith("#"):
                key, _, value = text.partition("=")
                values[key] = value
    return values


# 시험은 플러그인의 .env.test(시험 값)를 환경 변수로 넣는다 — 운영 값(.env.production)을 이긴다.
TEST_TUNING = env_file(".env.test")

FAKE_SEND = r'''#!/usr/bin/env python3
import json, os, sys
log = os.environ["FAKE_SEND_LOG"]
calls = json.load(open(log)) if os.path.exists(log) else []
calls.append(sys.argv[1:])
tmp = log + ".tmp"
with open(tmp, "w") as f:
    json.dump(calls, f, ensure_ascii=False)
os.replace(tmp, log)
if os.environ.get("FAKE_SEND_FAIL"):
    sys.stderr.write("agent: 보내지 못했다\n")
    sys.exit(2)
print(json.dumps({"sent": True}))
'''

ORDERS = """# 지시 장부

- [ ] 2000-01-01 사용자: 0.7.3 machine-b 전체 시험 돌리기
- [x] 1999-12-31 사용자: 기록 자리 맞추기
- [ ] 문서 다시 만들기 | 대기: 사용자 — 설정값 답 기다림
- [ ] 2000-01-01 21:05 lead-a: 로그 정리 | 대기: lead-b
아무 줄
"""


def hm(text):
    """UTC ISO → 이 기기 HH:MM(없으면 00:00 — 시험 답 끝 줄의 꼴만 맞춘다)."""
    return datetime.datetime.fromisoformat(text).astimezone().strftime("%H:%M") if text else "00:00"


def ago(days):
    return (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days)).replace(
        microsecond=0).isoformat()


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.top = os.path.realpath(self.tmp.name)
        self.home = os.path.join(self.top, "claude-home")
        os.makedirs(self.home)
        self.fake_user = os.path.join(self.top, "user")
        os.makedirs(self.fake_user)
        self.env = dict(os.environ, CLAUDE_CONFIG_DIR=self.home, HOME=self.fake_user,
                        STUDIO_SETTINGS="/nonexistent", PYTHONDONTWRITEBYTECODE="1", STUDIO_AGENT="lead1",
                        CLAUDE_CODE_SESSION_ID="s1", **TEST_TUNING)
        for key in ("STUDIO_DUTIES", "STUDIO_SEND", "STUDIO_PARENT", "FAKE_SEND_FAIL"):
            self.env.pop(key, None)
        self.transcript = os.path.join(self.top, "t.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    def run_entry(self, args, payload=None, env=None):
        stdin = json.dumps(payload, ensure_ascii=False) if payload is not None else ""
        return subprocess.run([sys.executable, ENTRY] + list(args), input=stdin, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, env=env or self.env, cwd=self.top,
                              timeout=60)

    def duty(self, *args, env=None):
        done = self.run_entry(list(args), env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def prompt(self, text="이거 해 줘", session="s1", env=None):
        done = self.run_entry(["hook-prompt"], {"session_id": session, "transcript_path": self.transcript,
                                                "cwd": self.top, "permission_mode": "default",
                                                "hook_event_name": "UserPromptSubmit", "prompt": text}, env)
        self.assertEqual(done.returncode, 0, done.stderr)
        return self.context(done)

    def stop(self, session="s1", active=False, env=None, **extra):
        """last_assistant_message 를 안 주면 저장을 보고 맞는 답 끝 세 줄(대기 항목마다 확인 시각)을 단 답(지키는 에이전트 흉내)."""
        payload = {"session_id": session, "transcript_path": self.transcript, "cwd": self.top,
                   "permission_mode": "default", "hook_event_name": "Stop", "stop_hook_active": active,
                   "last_assistant_message": self.right_answer(session, env), "background_tasks": [],
                   "session_crons": []}
        payload.update(extra)
        if payload["last_assistant_message"] is None:
            del payload["last_assistant_message"]
        return self.run_entry(["hook-stop"], payload, env)

    def right_answer(self, session="s1", env=None):
        env = env or self.env
        key = "agents/" + env["STUDIO_AGENT"] if env.get("STUDIO_AGENT") else "sessions/" + session
        path = self.store_path(home=env.get("CLAUDE_CONFIG_DIR"), key=key)
        rows = []
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                rows = json.load(f).get("duties") or []
        left = ["#%d %s" % (d["n"], d["name"]) for d in rows if d["state"] != "done"]
        waits = ["#%d %s (확인 %s)" % (d["n"], d["name"], hm(d["wait"].get("check_by"))) for d in rows if d["state"] == "waiting"]
        return "했다.\n\n지시: 없음\n남은 지시: %s\n대기: %s" % (", ".join(left) or "없음", ", ".join(waits) or "없음")

    def start(self, source="startup", session="s1", env=None):
        done = self.run_entry(["hook-start"], {"session_id": session, "transcript_path": self.transcript,
                                               "cwd": self.top, "hook_event_name": "SessionStart", "source": source},
                              env)
        return self.context(done)

    def context(self, done):
        self.assertEqual(done.returncode, 0, done.stderr)
        if not done.stdout.strip():
            return ""
        return json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]

    def shown(self, done):
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)["systemMessage"] if done.stdout.strip() else ""

    def store_path(self, home=None, key="agents/lead1"):
        return os.path.join(home or self.home, "studio", "duties", key + ".json")

    def saved(self, home=None, key="agents/lead1"):
        with open(self.store_path(home, key), encoding="utf-8") as f:
            return json.load(f)

    def rewrite(self, change, key="agents/lead1"):
        data = self.saved(key=key)
        change(data)
        with open(self.store_path(key=key), "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)

    def transcript_with(self, *texts):
        with open(self.transcript, "w", encoding="utf-8") as f:
            for text in texts:
                f.write(text + "\n")

    def files_under(self, top):
        found = []
        for dp, dn, fn in os.walk(top):
            found += [os.path.join(dp, f) for f in fn]
        return sorted(found)

    def write(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path


class CommandTest(Case):
    def test_add_numbers_and_fields(self):
        one = self.duty("add", "machine-b 전체 시험", "--from", "사용자", "--text", "0.7.3 판을 machine-b 에서 전체 시험")
        two = self.duty("add", "교대 인계")
        self.assertEqual((one["duty"]["n"], two["duty"]["n"]), (1, 2))
        self.assertEqual(one["duty"]["state"], "open")
        self.assertEqual((one["duty"]["from"], one["duty"]["text"]), ("사용자", "0.7.3 판을 machine-b 에서 전체 시험"))
        self.assertTrue(one["duty"]["at"])
        self.assertEqual(one["key"], "agents/lead1")

    def test_state_moves(self):
        self.duty("add", "시험")
        self.assertEqual(self.duty("start", "1")["duty"]["state"], "active")
        got = self.duty("wait", "1", "--who", "사용자", "--why", "판 확인", "--check-by", "60")["duty"]
        self.assertEqual((got["state"], got["wait"]["who"], got["wait"]["why"]), ("waiting", "사용자", "판 확인"))
        self.assertTrue(got["wait"]["at"])
        self.assertEqual(self.duty("note", "1", "machine-b 대신 machine-a")["duty"]["notes"][0]["text"], "machine-b 대신 machine-a")
        got = self.duty("done", "1", "--evidence", "EXIT=0")["duty"]
        self.assertEqual((got["state"], got["done"]["evidence"]), ("done", "EXIT=0"))
        self.assertEqual(self.duty("list")["duties"], [])
        self.assertEqual([d["n"] for d in self.duty("list", "--all")["duties"]], [1])

    def test_done_needs_evidence_and_cancel_is_done(self):
        self.duty("add", "시험")
        for bad in (["done", "1"], ["done", "1", "--evidence", "  "]):
            refused = self.run_entry(bad)
            self.assertEqual(refused.returncode, 2, bad)
            self.assertIn("근거", refused.stderr)
        self.assertEqual(self.duty("done", "1", "--evidence", "취소: 필요 없어짐")["duty"]["state"], "done")

    def test_unknown_number_refused(self):
        done = self.run_entry(["start", "9"])
        self.assertEqual(done.returncode, 2)
        self.assertIn("#9", done.stderr)

    def test_show_whole_store(self):
        self.duty("add", "시험")
        got = self.duty("show")
        self.assertEqual(got["home"], self.home)
        self.assertEqual(got["store"]["duties"][0]["name"], "시험")
        every = self.duty("show", "--every")
        self.assertIn("lead1", every["agents"])

    def test_nameless_session_uses_session_id(self):
        env = dict(self.env)
        env.pop("STUDIO_AGENT")
        self.assertEqual(self.duty("add", "손 세션 일", env=env)["key"], "sessions/s1")
        env.pop("CLAUDE_CODE_SESSION_ID")
        done = self.run_entry(["add", "x"], env=env)
        self.assertEqual(done.returncode, 2)


class DueTest(Case):
    """due — 바깥 살핌이 읽는 그 에이전트의 기다림 꼴(축 사이 약속 "기다림 꼴"). 세션 밖에서(STUDIO_AGENT 없이) --agent·--home 으로
    읽고 아무것도 쓰지 않는다."""

    def due(self, agent="lead1", home=None):
        env = dict(self.env)
        env.pop("STUDIO_AGENT")
        env.pop("CLAUDE_CODE_SESSION_ID")
        args = ["due", "--agent", agent] + (["--home", home] if home else [])
        return self.duty(*args, env=env)

    def test_no_store_is_empty_and_idle_ok(self):
        got = self.due("nobody", home=self.home)
        self.assertEqual((got["agent"], got["waits"], got["open"], got["idle_ok"]), ("nobody", [], 0, True))
        self.assertFalse(os.path.exists(os.path.join(self.home, "studio", "duties", "agents", "nobody.json")))

    def test_waits_with_lateness_and_counterpart(self):
        for name in ("리뷰 받기", "시험", "사용자 답", "남은 일"):
            self.duty("add", name)
        self.duty("wait", "1", "--who", "billing-lead (리뷰 답)", "--why", "설계 검토", "--check-by", "30")
        self.duty("wait", "2", "--who", "4차 시험", "--why", "끝", "--check-by", "60")
        self.duty("wait", "3", "--who", "사용자", "--why", "판 확인", "--check-by", "90")

        def late(data):
            data["duties"][0]["wait"]["check_by"] = ago(1 / 24.0)  # 한 시간 지남
        self.rewrite(late)
        before = self.saved()
        got = self.due(home=self.home)
        self.assertEqual(self.saved(), before)  # 쓰지 않는다
        self.assertEqual((got["open"], got["idle_ok"]), (4, False))  # #4 가 열림으로 남았다
        rows = {w["id"]: w for w in got["waits"]}
        self.assertEqual(sorted(rows), [1, 2, 3])
        self.assertEqual((rows[1]["who"], rows[1]["why"], rows[1]["name"], rows[1]["counterpart"]),
                         ("billing-lead (리뷰 답)", "설계 검토", "리뷰 받기", "billing-lead"))
        self.assertTrue(3500 <= rows[1]["late_seconds"] <= 3700, rows[1])
        self.assertTrue(rows[2]["late_seconds"] < 0 and rows[2]["counterpart"] is None)  # 자기 일은 상대 없음
        self.assertIsNone(rows[3]["counterpart"])  # 이름 꼴이 아니다
        self.assertTrue(rows[3]["check_by"].endswith("+00:00"))

    def test_open_or_active_is_not_idle_ok_even_with_dated_wait(self):
        self.duty("add", "남은 일")
        self.duty("add", "답 기다림")
        self.duty("wait", "2", "--who", "사용자", "--why", "판 확인", "--check-by", "30")
        self.assertEqual(self.due(home=self.home)["idle_ok"], False)  # 열림 + 확인 시각 있는 대기
        self.duty("start", "1")
        self.assertEqual(self.due(home=self.home)["idle_ok"], False)  # 진행 + 확인 시각 있는 대기
        self.duty("wait", "1", "--who", "lead2", "--why", "리뷰", "--check-by", "30")
        got = self.due(home=self.home)
        self.assertEqual((got["open"], got["idle_ok"]), (2, True))  # 모두 확인 시각 있는 대기

    def test_open_without_deadline_is_not_idle_ok(self):
        self.duty("add", "남은 일")
        self.duty("add", "옛 대기")
        self.duty("wait", "2", "--who", "lead2", "--why", "답", "--check-by", "30")

        def legacy(data):
            data["duties"][1]["wait"]["check_by"] = None
        self.rewrite(legacy)
        got = self.due(home=self.home)
        self.assertEqual((got["open"], got["idle_ok"]), (2, False))
        self.assertEqual((got["waits"][0]["late_seconds"], got["waits"][0]["counterpart"]), (None, "lead2"))
        self.duty("done", "1", "--evidence", "끝")
        self.duty("done", "2", "--evidence", "취소: 필요 없음")
        self.assertEqual(self.due(home=self.home)["idle_ok"], True)

    def test_counterpart_names_with_run_check_job_and_not_self(self):
        """상대는 글머리 이름 꼴로만 — 이름에 run·check·job 이 들어도 상대(자기 일 낱말을 보지 않는다), 자기 이름만 뺀다. 자기
        이름 뒤가 `-`면 다른 이름이다(`lead1-helper` — 이름 꼴 글자 . _ - 는 이름의 일부)."""
        whos = ("shop 리드", "checker-lead", "coding-job-lead (리뷰)", "lead1 시험 돌림", "lead1-helper", "4차 시험")
        for n, who in enumerate(whos, 1):
            self.duty("add", "일%d" % n)
            self.duty("wait", str(n), "--who", who, "--why", "답", "--check-by", "30")
        rows = {w["id"]: w["counterpart"] for w in self.due(home=self.home)["waits"]}
        self.assertEqual(rows, {1: "shop", 2: "checker-lead", 3: "coding-job-lead", 4: None, 5: "lead1-helper", 6: None})

    def test_home_from_environment_and_bad_name(self):
        self.duty("add", "일")
        self.assertEqual(self.due()["open"], 1)  # --home 없으면 CLAUDE_CONFIG_DIR
        for bad in (["due"], ["due", "--agent", "../x"]):
            done = self.run_entry(bad)
            self.assertEqual(done.returncode, 2, bad)
            self.assertTrue(done.stderr.startswith("duty: "), done.stderr)


class ImportTest(Case):
    def test_import_orders(self):
        path = self.write(os.path.join(self.top, "orders.md"), ORDERS)
        got = self.duty("import", "--orders", path)
        self.assertEqual(len(got["added"]), 3)
        self.assertEqual(got["skipped_done"], 1)
        rows = self.duty("list")["duties"]
        first, second, third = rows
        self.assertEqual((first["from"], first["at"][:10], first["state"]), ("사용자", "2000-01-01", "open"))
        self.assertEqual(first["text"], "0.7.3 machine-b 전체 시험 돌리기")
        self.assertEqual((second["state"], second["wait"]["who"], second["wait"]["why"]),
                         ("waiting", "사용자", "설정값 답 기다림"))
        self.assertEqual(second["from"], None)
        self.assertEqual((third["from"], third["at"][:16], third["wait"]["who"], third["wait"]["why"]),
                         ("lead-a", "2000-01-01T21:05", "lead-b", ""))
        again = self.duty("import", "--orders", path)
        self.assertEqual((again["added"], again["skipped_seen"]), ([], 3))
        self.assertEqual(len(self.duty("list")["duties"]), 3)


class GateTest(Case):
    def test_human_turn_without_write_blocks(self):
        self.prompt("이거 해 줘")
        done = self.stop()
        self.assertEqual(done.returncode, 2)
        self.assertIn("duty 기록이 없다", done.stderr)
        self.assertIn("(duties-key: gate)", done.stderr)

    def test_write_in_this_turn_passes(self):
        self.prompt()
        self.duty("none", "질문에 답만")
        self.assertEqual(self.stop().returncode, 0)

    def test_none_does_not_carry_to_next_turn(self):
        self.prompt()
        self.duty("none", "답만")
        self.assertEqual(self.stop().returncode, 0)
        self.prompt("다음 지시")
        self.assertEqual(self.stop().returncode, 2)

    def test_automatic_turn_is_not_gated(self):
        self.prompt("<task-notification>\n<task-id>x</task-id>\n</task-notification>")
        self.assertEqual(self.stop().returncode, 0)

    def test_gig_environment_has_no_gate(self):
        env = dict(self.env)
        env.pop("STUDIO_AGENT")
        env["CLAUDE_CODE_SESSION_ID"] = "gig-1"
        self.assertEqual(self.prompt(session="gig-1", env=env), "")
        done = self.stop(session="gig-1", env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.shown(done), "")
        self.assertEqual(self.start(session="gig-1", env=env), "")
        self.assertEqual(self.files_under(self.home), [])

    def test_gig_leaves_lead_store_alone(self):
        self.prompt()
        self.duty("add", "리드 일")
        before = self.saved()
        env = dict(self.env)
        env.pop("STUDIO_AGENT")
        self.prompt(session="gig-1", env=env)
        self.assertEqual(self.stop(session="gig-1", env=env).returncode, 0)
        self.assertEqual(self.saved(), before)

    def test_second_same_gate_passes(self):
        self.prompt()
        first = self.stop()
        self.assertEqual(first.returncode, 2)
        self.transcript_with("{}", json.dumps({"content": first.stderr}))
        again = self.stop(active=True)
        self.assertEqual(again.returncode, 0)
        self.assertIn("두 번째", again.stderr)


class BusyTest(Case):
    """남은 일 — 열림·진행 duty 가 하나라도 있으면 대기와 무관하게 막는다(busy=<번호>). 쉬어도 되는 것은 끝나지 않은 duty 가 없거나
    남은 것이 모두 확인 시각 있는 대기일 때. 헛돌기 표지(spins)는 걷었다."""

    def setUp(self):
        super().setUp()
        self.prompt()
        self.duty("add", "machine-b 시험")
        self.duty("add", "교대 인계")
        self.duty("start", "1")

    def test_open_and_active_block_once(self):
        done = self.stop()
        self.assertEqual(done.returncode, 2)
        self.assertIn("남은 일: #1 machine-b 시험(진행), #2 교대 인계(열림)", done.stderr)
        self.assertIn("duty start <번호>", done.stderr)
        self.assertIn("duty done <번호>", done.stderr)
        self.assertIn("(duties-key: busy=1,2)", done.stderr)
        self.transcript_with(json.dumps({"content": done.stderr}))
        again = self.stop(active=True)  # 같은 까닭의 두 번째는 지나간다
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertIn("두 번째", again.stderr)
        self.assertNotIn("spins", self.saved()["duties"][0])

    def test_open_with_dated_wait_blocks(self):
        self.duty("wait", "1", "--who", "사용자", "--why", "판 확인", "--check-by", "60")
        done = self.stop()
        self.assertEqual(done.returncode, 2)
        self.assertIn("(duties-key: busy=2)", done.stderr)
        self.assertIn("#2 교대 인계(열림)", done.stderr)
        self.assertNotIn("#1 machine-b", done.stderr)

    def test_active_with_dated_wait_blocks(self):
        self.duty("wait", "2", "--who", "lead2", "--why", "리뷰", "--check-by", "60")
        done = self.stop()
        self.assertEqual(done.returncode, 2)
        self.assertIn("(duties-key: busy=1)", done.stderr)
        self.assertIn("#1 machine-b 시험(진행)", done.stderr)

    def test_all_waiting_passes(self):
        self.duty("wait", "1", "--who", "사용자", "--why", "판 확인", "--check-by", "60")
        self.duty("wait", "2", "--who", "lead2", "--why", "리뷰", "--check-by", "90")
        done = self.stop()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("duties-key", done.stderr)

    def test_nothing_left_passes(self):
        self.duty("done", "1", "--evidence", "통과 12개")
        self.duty("done", "2", "--evidence", "취소: 필요 없음")
        done = self.stop()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("duties-key", done.stderr)

    def test_waiting_or_done_lets_stop_and_shows_lines(self):
        self.duty("wait", "1", "--who", "사용자", "--why", "판 확인", "--check-by", "60")
        self.duty("done", "2", "--evidence", "388c3ac")
        done = self.stop()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertRegex(self.shown(done),  # 대기 줄 끝은 확인 시각
                         r"^지시: #1 machine-b 시험, #2 교대 인계\n진행 중: 없음\n남은 지시: 없음\n대기: 사용자 — #1 machine-b 시험 "
                         r"\(확인 \d\d:\d\d\)$")

    def test_no_duties_nothing(self):
        env = dict(self.env, STUDIO_AGENT="lead2")
        self.prompt(env=env)
        self.duty("none", "답만", env=env)
        done = self.stop(env=env)
        self.assertEqual(done.returncode, 0)
        self.assertEqual(self.shown(done), "지시: 없음 — 답만\n진행 중: 없음\n남은 지시: 없음\n대기: 없음")


class NextWorkTest(Case):
    """답 끝에 스스로 정한 다음 일 문장(답 끝 머리 줄 앞 몇 줄)이 있는데 이번 턴에 add·note 가 없으면 막는다(next)."""

    def setUp(self):
        super().setUp()
        self.prompt()

    def answer(self, body, left="없음", waits="없음"):
        return "%s\n\n지시: 없음\n남은 지시: %s\n대기: %s" % (body, left, waits)

    def test_next_sentence_without_add_blocks(self):
        self.duty("none", "질문에 답만")
        for body in ("문서를 고쳤다.\n다음은 README 표를 맞추겠다.", "시험 통과.\n이어서 전체 시험을 돌린다.",
                     "정리했다.\n내일 배포할 예정이다.", "끝.\n- **다음으로 billing 설정을 옮깁니다.**"):
            done = self.stop(last_assistant_message=self.answer(body))
            self.assertEqual(done.returncode, 2, body)
            self.assertIn("(duties-key: next)", done.stderr, body)
            self.assertIn("duty add", done.stderr, body)
            self.assertIn(body.splitlines()[-1].replace("- ", "").replace("**", ""), done.stderr, body)

    def test_add_or_note_this_turn_passes(self):
        self.duty("add", "README 표 맞추기")
        self.duty("wait", "1", "--who", "사용자", "--why", "표 꼴 답", "--check-by", "60")  # 남은 일(busy)은 따로 — 여기선 대기로
        body = "물었다.\n다음은 README 표를 맞추겠다."
        done = self.stop(last_assistant_message=self.answer(body, "#1 README 표 맞추기", "사용자 — #1 (확인 10:00)"))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.prompt("표 꼴은 그대로")
        self.duty("note", "1", "표 꼴 그대로")
        done = self.stop(last_assistant_message=self.answer(body, "#1 README 표 맞추기", "사용자 — #1 (확인 10:00)"))
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_no_next_sentence_passes(self):
        self.duty("none", "질문에 답만")
        for body in ("문서를 고쳤다.", "다음은 확인 차례다.", "잘 돌면 좋겠다.", "이걸 하겠습니까?",
                     "```\n다음은 고치겠다\n```", "> 이어서 돌린다."):
            done = self.stop(last_assistant_message=self.answer(body))
            self.assertEqual(done.returncode, 0, body + "\n" + done.stderr)

    def test_only_last_lines_and_untracked_work(self):
        self.duty("none", "질문에 답만")
        far = "다음은 README 표를 맞추겠다.\n" + "\n".join("줄 %d." % n for n in range(6))
        self.assertEqual(self.stop(last_assistant_message=self.answer(far)).returncode, 0)
        self.duty("add", "표 맞추기")
        self.duty("wait", "1", "--who", "사용자", "--why", "답", "--check-by", "60")
        self.prompt("계속")
        self.duty("none", "이어 감")
        done = self.stop(last_assistant_message=self.answer("답 오면 #1 을 이어 하겠다.", "#1 표 맞추기",
                                                            "사용자 — #1 (확인 10:00)"))
        self.assertEqual(done.returncode, 0, done.stderr)  # 끝나지 않은 duty 번호를 대면 이미 올라간 일

    def test_second_same_next_passes(self):
        self.duty("none", "질문에 답만")
        first = self.stop(last_assistant_message=self.answer("다음은 정리하겠다."))
        self.assertEqual(first.returncode, 2)
        self.transcript_with("{}", json.dumps({"content": first.stderr}))
        again = self.stop(active=True, last_assistant_message=self.answer("다음은 정리하겠다!"))
        self.assertEqual(again.returncode, 0)
        self.assertIn("두 번째", again.stderr)


class NoDueWaitTest(Case):
    """기한 없는 대기 — 장부의 대기에 확인 시각(wait.check_by)이 없으면 막는다. 오래된 대기(건 날짜 문턱)는 걷었다."""

    def setUp(self):
        super().setUp()
        self.prompt()
        self.duty("add", "판 확인")
        self.duty("wait", "1", "--who", "사용자", "--why", "판 확인", "--check-by", "60")

    def legacy(self):
        def change(data):  # 확인 시각을 꼭 받기 전에 적은 대기
            data["duties"][0]["wait"]["check_by"] = None
        self.rewrite(change)

    def test_wait_without_check_by_blocks_once(self):
        self.legacy()
        done = self.stop()
        self.assertEqual(done.returncode, 2)
        self.assertIn("확인 시각 없는 대기: #1 판 확인(사용자)", done.stderr)
        self.assertIn("--check-by", done.stderr)
        self.assertIn("(duties-key: nodue=1)", done.stderr)
        self.transcript_with(json.dumps({"content": done.stderr}))
        again = self.stop(active=True)
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertIn("두 번째", again.stderr)
        self.duty("wait", "1", "--who", "사용자", "--why", "다시 물음", "--check-by", "60")
        self.assertEqual(self.stop().returncode, 0)

    def test_imported_waits_block(self):
        path = self.write(os.path.join(self.top, "orders.md"), ORDERS)
        self.duty("import", "--orders", path)
        done = self.stop()
        self.assertEqual(done.returncode, 2)
        self.assertIn("(duties-key: nodue=3,4)", done.stderr)

    def test_old_wait_with_check_by_passes(self):
        def change(data):
            data["duties"][0]["wait"]["at"] = ago(30)
        self.rewrite(change)
        done = self.stop()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("duties-key", done.stderr)

    def test_old_setting_says_remove(self):
        settings = self.write(os.path.join(self.top, "studio.local.json"),
                              json.dumps({"duties": {"duty": {"stale_wait_days": 10}}}))
        done = self.stop(env=dict(self.env, STUDIO_SETTINGS=settings))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("stale_wait_days 는 걷었다 — 지운다", done.stderr)


def ahead(seconds):
    return (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=seconds)).replace(
        microsecond=0).isoformat()


class SelfWaitTest(Case):
    """자기 일 대기 — 확인 시각을 꼭 받고, 그 시각에 세션을 깨운다. 지난 확인 시각은 턴 끝·턴 시작이 말하지 않는다(바깥 살핌)."""

    def setUp(self):
        super().setUp()
        self.prompt()
        self.duty("add", "전체 시험")
        self.duty("start", "1")
        self.send = self.write(os.path.join(self.top, "bin", "send.py"), FAKE_SEND)
        self.log = os.path.join(self.top, "send.json")
        self.sending = dict(self.env, STUDIO_SEND="%s %s" % (sys.executable, self.send), FAKE_SEND_LOG=self.log)

    def reap(self, wake):
        if wake and wake.get("pid"):
            try:
                os.kill(wake["pid"], 15)
            except OSError:
                pass

    def wake_log(self):
        path = os.path.join(self.home, "studio", "duties", "wake.log")
        if not os.path.exists(path):
            return ""
        with open(path, encoding="utf-8") as f:
            return f.read()

    def until(self, check, seconds=20):
        end = datetime.datetime.now() + datetime.timedelta(seconds=seconds)
        while datetime.datetime.now() < end:
            if check():
                return True
            subprocess.run([sys.executable, "-c", "import time; time.sleep(0.1)"])
        return False

    def test_every_wait_needs_check_by(self):
        for who in ("백그라운드 시험", "사용자", "lead2"):  # 자기 일이든 남이든 확인 시각은 꼭
            done = self.run_entry(["wait", "1", "--who", who, "--why", "끝 기다림"])
            self.assertNotEqual(done.returncode, 0, who)
            self.assertIn("--check-by", done.stderr, who)
        self.assertEqual(self.saved()["duties"][0]["state"], "active")
        self.duty("wait", "1", "--who", "사용자", "--why", "판 확인", "--check-by", "60")

    def test_other_wait_check_by_without_wake_path_does_not_block(self):
        """남(사람·다른 세션) 대기의 확인 시각은 깨울 길이 없어도 턴 끝을 막지 않는다 — 지나면 바깥 살핌(due)이 본다."""
        self.duty("wait", "1", "--who", "사용자", "--why", "판 확인", "--check-by", "60")
        done = self.stop()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("duties-key: wake", done.stderr)

    def test_bad_check_by_refused(self):
        for text in ("곧", "0", "25h", "99:00"):
            done = self.run_entry(["wait", "1", "--who", "시험", "--why", "끝", "--check-by", text])
            self.assertNotEqual(done.returncode, 0, text)
            self.assertIn("--check-by", done.stderr)

    def test_check_by_saved_and_shown(self):
        out = self.duty("wait", "1", "--who", "시험", "--why", "끝 기다림", "--check-by", "30")
        self.assertIn("notice", out)  # 깨울 길(STUDIO_SEND)이 없다
        wait = self.saved()["duties"][0]["wait"]
        self.assertIsNone(wait["wake"])
        at = datetime.datetime.fromisoformat(wait["check_by"])
        left = (at - datetime.datetime.now(datetime.timezone.utc)).total_seconds()
        self.assertTrue(1700 < left <= 1800, left)
        self.assertIn("(확인 %s)" % at.astimezone().strftime("%H:%M"), self.start(source="resume"))

    def test_wake_sends_to_itself_at_check_by(self):
        out = self.duty("wait", "1", "--who", "시험", "--why", "끝 기다림", "--check-by", "2s", env=self.sending)
        wake = out["duty"]["wait"]["wake"]
        self.addCleanup(self.reap, wake)
        self.assertEqual(wake["how"], "send")
        self.assertNotIn("notice", out)
        self.assertTrue(self.until(lambda: os.path.exists(self.log)), self.wake_log())
        with open(self.log, encoding="utf-8") as f:
            calls = json.load(f)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], "lead1")
        self.assertIn("#1 전체 시험", calls[0][1])
        self.assertIn("확인 시각", calls[0][1])
        self.assertEqual(calls[0][2:], ["--from", "lead1"])
        self.assertTrue(self.until(lambda: "보냄" in self.wake_log()))

    def test_wake_quits_without_sending_when_duty_moved(self):
        out = self.duty("wait", "1", "--who", "시험", "--why", "끝 기다림", "--check-by", "3s", env=self.sending)
        self.addCleanup(self.reap, out["duty"]["wait"]["wake"])
        self.duty("done", "1", "--evidence", "통과 12개")
        self.assertTrue(self.until(lambda: "바뀌었다" in self.wake_log()), self.wake_log())
        self.assertFalse(os.path.exists(self.log))

    def test_overdue_and_background_work_do_not_block(self):
        """지난 확인 시각·도는 백그라운드 일·깨울 길 없는 확인 시각은 턴 끝이 막지 않는다(바깥 살핌이 본다), 턴 시작도 말하지 않는다."""
        self.duty("wait", "1", "--who", "시험", "--why", "끝 기다림", "--check-by", "30")
        done = self.stop(background_tasks=[{"id": "b1"}])  # 깨울 길 없음(wake null) + 도는 일
        self.assertEqual(done.returncode, 0, done.stderr)

        def late(data):
            data["duties"][0]["wait"]["check_by"] = ago(0.001)
        self.rewrite(late)
        done = self.stop(background_tasks=[{"id": "b1"}])
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("duties-key", done.stderr)
        self.assertNotIn("확인 시각이 지난", self.prompt("[duties] 깨움"))


class IdleSelfWaitTest(Case):
    """자기 자신 대기 — 명령 입력 검사로 거절한다(턴 끝 판정 idle 은 걷었다)."""

    def setUp(self):
        super().setUp()
        self.prompt()
        self.duty("add", "전체 시험")
        self.duty("start", "1")

    def tail(self, wait_line):
        return "했다.\n\n지시: 없음\n남은 지시: #1 전체 시험\n대기: %s" % wait_line

    def test_wait_refuses_bare_self(self):
        for who in ("저", "저(4차 이어 돌리기)", "나 — 다음 묶음", "제가", "자기", "본인", "self", "Me", "myself", "lead1",
                    "lead1(이어서)"):
            done = self.run_entry(["wait", "1", "--who", who, "--why", "이어 돌리기", "--check-by", "30"])
            self.assertNotEqual(done.returncode, 0, who)
            self.assertIn("자기 자신", done.stderr, who)
        self.assertEqual(self.saved()["duties"][0]["state"], "active")
        for who in ("저(4차 시험)", "저장소 정리", "나머지 검토 — reviewer", "lead2"):  # 자기 일 낱말·남·다른 에이전트
            self.duty("wait", "1", "--who", who, "--why", "끝", "--check-by", "30")

    def test_self_wait_without_background_work_passes(self):
        """자기 자신·자기 일 대기인데 도는 일이 없어도 막지 않는다(idle·idle-tail 은 걷었다) — 답 끝 항목에 확인 시각만 있으면 된다."""
        self.duty("wait", "1", "--who", "4차 시험", "--why", "끝 기다림", "--check-by", "30")
        done = self.stop(background_tasks=[], last_assistant_message=self.tail("저(4차 시험 — 확인 10:00)"))
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn("duties-key", done.stderr)


class PromptAndStartTest(Case):
    def test_prompt_reminds_with_open_list(self):
        self.prompt()
        self.duty("add", "machine-b 시험")
        text = self.prompt("다음")
        self.assertIn("duty", text)
        self.assertIn("#1 machine-b 시험", text)

    def test_start_puts_open_duties_with_notes(self):
        self.prompt()
        self.duty("add", "machine-b 시험", "--from", "사용자", "--text", "0.7.3 전체 시험")
        self.duty("add", "판 확인")
        self.duty("add", "끝난 일")
        self.duty("wait", "2", "--who", "사용자", "--why", "판 번호", "--check-by", "60")
        self.duty("done", "3", "--evidence", "abc")
        for i in range(12):
            self.duty("note", "1", "덧붙임 %d" % i)
        for source in ("startup", "resume", "clear", "compact"):
            text = self.start(source)
            self.assertIn("#1 machine-b 시험", text)
            self.assertIn("0.7.3 전체 시험", text)
            self.assertIn("사용자", text)
            self.assertIn("#2 판 확인", text)
            self.assertIn("판 번호", text)
            self.assertNotIn("끝난 일", text)
            self.assertNotIn("덧붙임 1\n", text)
            self.assertIn("덧붙임 2", text)
            self.assertIn("덧붙임 11", text)
            self.assertLess(text.index("덧붙임 2"), text.index("덧붙임 11"))
            self.assertIn("더 있음: duty show", text)

    def test_start_points_previous_session(self):
        self.prompt()
        self.duty("add", "machine-b 시험")
        at = self.saved()["last_write_at"]
        text = self.start("startup", session="s2")
        self.assertIn("직전 세션: s1 · %s · %s" % (self.transcript, at), text)
        self.assertNotIn("직전 세션", self.start("resume", session="s1"))

    def test_named_session_without_store_gets_form(self):
        text = self.start()
        self.assertIn("duty add", text)


def human_line(text, **extra):
    return json.dumps(dict({"type": "user", "message": {"role": "user", "content": text}}, **extra), ensure_ascii=False)


def queued_line(text, mode="prompt", **extra):
    """Claude 가 도는 중에 친 글 — 대화 기록에 type attachment·attachment.type queued_command 로만 남는다(prompt 칸에 글)."""
    return json.dumps({"type": "attachment", "attachment": dict({"type": "queued_command", "prompt": text, "commandMode": mode,
                                                                 "origin": {"kind": "human"}}, **extra)}, ensure_ascii=False)


def said_line(text):
    return json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}},
                      ensure_ascii=False)


def tool_line():
    return json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "ls"}}]}})


def result_line(text):
    return json.dumps({"type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": "t1", "content": text}]}}, ensure_ascii=False)


# 대화 기록의 user 줄 가운데 사람 지시가 아닌 것 — 훅이 넣은 글·정리 요약·다른 세션 메시지·도구 결과·자동 알림·끊김 표시·하위 에이전트
NOT_HUMAN = (
    ("훅이 넣은 글(감싼 꼴)", human_line("<system-reminder>훅이 넣은 맥락</system-reminder>")),
    ("훅이 넣은 글(isMeta)", human_line("훅이 넣은 맥락", isMeta=True)),
    ("정리 요약", human_line("This session is being continued from a previous conversation that ran out of context.",
                          isCompactSummary=True)),
    ("다른 세션 메시지", human_line("Another Claude session sent a message: 이거 해 줘")),
    ("도구 결과", result_line("파일 목록")),
    ("작업 알림", human_line("<task-notification>뒤에서 돈 일이 끝났다</task-notification>")),
    ("로컬 명령", human_line("<command-name>/compact</command-name>")),
    ("끊김 표시", human_line("[Request interrupted by user]")),
    ("하위 에이전트", human_line("하위 에이전트에 준 지시", isSidechain=True)),
    ("훅 붙임 줄", json.dumps({"type": "attachment", "attachment": {"type": "hook_additional_context",
                                                                "content": ["훅이 넣은 맥락"]}})),
    ("도는 중 작업 알림", queued_line("<task-notification>뒤에서 돈 일</task-notification>", mode="task-notification")),
    ("도는 중 다른 세션 메시지(isMeta)", queued_line("다른 세션이 보낸 글", isMeta=True)),
    ("도는 중 감싼 자동 글", queued_line("<system-reminder>자동 글</system-reminder>")),
)


class CompactKeepTest(Case):
    """정리(compact) 전후 이어받기 — PreCompact(hook-pre-compact)가 대화 기록 끝에서 사람의 마지막 지시와 그 뒤 마지막 진행을
    세션별 파일에 적고, SessionStart(compact)가 그 두 줄을 열린 duty 앞에 붙인다. 훅은 늘 종료 0."""

    def pre(self, session="s1", env=None, transcript=None):
        return self.run_entry(["hook-pre-compact"], {"session_id": session, "transcript_path": transcript or self.transcript,
                                                     "cwd": self.top, "hook_event_name": "PreCompact", "trigger": "auto",
                                                     "custom_instructions": ""}, env)

    def keep_path(self, session="s1"):
        return os.path.join(self.home, "studio", "duties", "compact", session + ".json")

    def kept(self, session="s1"):
        with open(self.keep_path(session), encoding="utf-8") as f:
            return json.load(f)

    def test_records_last_human_ask_and_progress_after_it(self):
        self.transcript_with(human_line("첫 지시"), said_line("첫 답"), human_line("둘째 지시 — 진짜 마지막"), tool_line(),
                             said_line("진행 A"), result_line("결과"), said_line("진행 B\n둘째 줄"), tool_line())
        done = self.pre()
        self.assertEqual((done.returncode, done.stdout), (0, ""), done.stderr)
        kept = self.kept()
        self.assertEqual((kept["ask"], kept["progress"]), ("둘째 지시 — 진짜 마지막", "진행 B 둘째 줄"))
        self.assertEqual((kept["session"], kept["key"], kept["trigger"]), ("s1", "agents/lead1", "auto"))

    def test_queued_prompt_while_running_is_a_human_ask(self):
        """Claude 가 도는 중에 친 글(queued_command, commandMode prompt)도 사람 지시다 — 기록 차례상 더 뒤면 그것이 마지막 지시."""
        self.transcript_with(human_line("처음 지시"), tool_line(), queued_line("도는 중에 친 새 지시"), said_line("새 지시 진행"))
        self.assertEqual(self.pre().returncode, 0)
        self.assertEqual((self.kept()["ask"], self.kept()["progress"]), ("도는 중에 친 새 지시", "새 지시 진행"))
        self.transcript_with(queued_line("먼저 끼운 지시"), human_line("뒤 지시"), said_line("답"))
        self.assertEqual(self.pre().returncode, 0)
        self.assertEqual(self.kept()["ask"], "뒤 지시")

    def test_what_is_not_a_human_ask(self):
        for name, line in NOT_HUMAN:
            with self.subTest(name):
                self.transcript_with(human_line("진짜 지시"), said_line("답"), line)
                self.assertEqual(self.pre().returncode, 0)
                self.assertEqual((self.kept()["ask"], self.kept()["progress"]), ("진짜 지시", "답"))

    def test_human_text_blocks_without_hook_blocks(self):
        self.transcript_with(json.dumps({"type": "user", "message": {"role": "user", "content": [
            {"type": "text", "text": "블록 지시"}, {"type": "text", "text": "<system-reminder>붙은 글</system-reminder>"}]}},
            ensure_ascii=False))
        self.pre()
        self.assertEqual((self.kept()["ask"], self.kept()["progress"]), ("블록 지시", None))

    def test_limits_cut_the_lines(self):
        ask, progress = int(TEST_TUNING["DUTIES_DUTY_COMPACT_ASK_CHARS"]), int(TEST_TUNING["DUTIES_DUTY_COMPACT_PROGRESS_CHARS"])
        self.transcript_with(human_line("가" * (ask + 30)), said_line("나 " * (progress + 30)))
        self.pre()
        kept = self.kept()
        self.assertEqual(len(kept["ask"]), ask)
        self.assertTrue(kept["ask"].endswith("…"))
        self.assertEqual(len(kept["progress"]), progress)
        self.assertTrue(kept["progress"].endswith("…"))

    def test_only_the_tail_is_read(self):
        tail = int(TEST_TUNING["DUTIES_DUTY_COMPACT_TAIL_BYTES"])
        self.transcript_with(human_line("먼 지시"), result_line("x" * (tail + 100)), said_line("가까운 진행"))
        self.pre()
        self.assertEqual((self.kept()["ask"], self.kept()["progress"]), (None, "가까운 진행"))

    def test_start_after_compact_puts_two_lines_before_open_duties_once(self):
        self.prompt()
        self.duty("add", "machine-b 시험")
        self.transcript_with(human_line("machine-b 에서 시험 돌려"), said_line("machine-b 잠금을 기다리는 중"))
        self.pre()
        text = self.start("compact")
        lines = text.splitlines()
        self.assertTrue(lines[0].startswith("[duties] 정리 전 사람의 마지막 지시"), text)
        self.assertIn("machine-b 에서 시험 돌려", lines[0])
        self.assertEqual(lines[1], "정리 전 마지막 진행: machine-b 잠금을 기다리는 중")
        self.assertLess(text.index("machine-b 잠금"), text.index("열린 duty"))
        self.assertIn("#1 machine-b 시험", text)
        self.assertFalse(os.path.exists(self.keep_path()))  # 한 번 넣으면 치운다 — 낡은 것이 다음 정리에 다시 들지 않게
        self.assertNotIn("정리 전", self.start("compact"))

    def test_other_sources_leave_the_file(self):
        self.transcript_with(human_line("지시"), said_line("진행"))
        self.pre()
        for source in ("startup", "resume", "clear"):
            self.assertNotIn("정리 전", self.start(source))
        self.assertTrue(os.path.exists(self.keep_path()))

    def test_missing_broken_or_other_sessions_file_is_skipped_quietly(self):
        self.prompt()
        self.duty("add", "machine-b 시험")
        cases = (("없음", None), ("깨짐", "{not json"), ("배열", "[1]"),
                 ("다른 세션", json.dumps({"session": "s2", "key": "agents/lead1", "ask": "남의 지시", "progress": "남의 진행"})),
                 ("다른 열쇠", json.dumps({"session": "s1", "key": "agents/other", "ask": "남의 지시", "progress": "남의 진행"})))
        for name, body in cases:
            with self.subTest(name):
                if body is not None:
                    self.write(self.keep_path(), body)
                done = self.run_entry(["hook-start"], {"session_id": "s1", "transcript_path": self.transcript,
                                                       "cwd": self.top, "hook_event_name": "SessionStart",
                                                       "source": "compact"})
                self.assertEqual((done.returncode, done.stderr), (0, ""))
                text = self.context(done)
                self.assertNotIn("정리 전", text)
                self.assertNotIn("남의", text)
                self.assertIn("#1 machine-b 시험", text)

    def test_pre_compact_never_blocks(self):
        for name, env, transcript in (("대화 기록 없음", None, os.path.join(self.top, "none.jsonl")),
                                      ("조절 값 틀림", dict(self.env, DUTIES_DUTY_COMPACT_ASK_CHARS="abc"), None)):
            with self.subTest(name):
                self.transcript_with(human_line("지시"))
                done = self.pre(env=env, transcript=transcript)
                self.assertEqual((done.returncode, done.stdout), (0, ""))
                self.assertFalse(os.path.exists(self.keep_path()))
        done = self.run_entry(["hook-pre-compact"], None)
        self.assertEqual(done.returncode, 0)

    def test_gig_and_switched_off_write_nothing(self):
        self.transcript_with(human_line("지시"), said_line("진행"))
        gig = dict(self.env)
        gig.pop("STUDIO_AGENT")
        for env in (gig, dict(self.env, STUDIO_DUTIES="0")):
            self.assertEqual(self.pre(env=env).returncode, 0)
        sub = self.run_entry(["hook-pre-compact"], {"session_id": "s1", "transcript_path": self.transcript, "cwd": self.top,
                                                    "hook_event_name": "PreCompact", "trigger": "auto", "agent_id": "x"})
        self.assertEqual(sub.returncode, 0)
        self.assertEqual(self.files_under(self.home), [])

    def test_nameless_session_with_a_store_is_kept(self):
        env = dict(self.env)
        env.pop("STUDIO_AGENT")
        self.prompt(env=env)
        self.duty("add", "손 세션 일", env=env)
        self.transcript_with(human_line("손 지시"), said_line("손 진행"))
        self.pre(env=env)
        self.assertEqual(self.kept()["key"], "sessions/s1")
        self.assertIn("손 지시", self.start("compact", env=env))


class TuningTest(unittest.TestCase):
    """조절 값(src/.env.example·.env.production·.env.test) — 셋의 열쇠가 같고, 코드가 읽는 열쇠와 맞고, 시험 값은 양의 수."""

    def test_three_files_and_code_agree(self):
        files = dict((name, env_file(name)) for name in ENVS)
        for name in ENVS:
            self.assertEqual(sorted(files[name]), sorted(files[".env.example"]), name)
        used = set()
        for dp, dn, fn in os.walk(SCRIPTS):
            for name in fn:
                if name.endswith(".py"):
                    with open(os.path.join(dp, name), encoding="utf-8") as f:
                        used |= set(re.findall(r"[\"'](DUTIES_DUTY_[A-Z0-9_]*)[\"']", f.read()))
        self.assertEqual(sorted(used), sorted(files[".env.example"]))
        self.assertEqual(files[".env.example"], files[".env.production"])
        for key, value in files[".env.test"].items():
            self.assertTrue(float(value) > 0, key)


class TailTest(Case):
    """답 끝 `대기:` 줄 — 열린 duty 가 있으면 항목마다 확인 시각(HH:MM)이 있어야 한다. 줄의 있음·차례·장부 맞춤은 걷었다."""

    def setUp(self):
        super().setUp()
        self.prompt()

    def waiting_one(self):
        self.duty("add", "판 확인")
        self.duty("wait", "1", "--who", "사용자", "--why", "판 확인", "--check-by", "60")

    def test_undated_wait_item_blocks(self):
        self.waiting_one()
        done = self.stop(last_assistant_message="했다.\n\n지시: #1 판 확인\n남은 지시: #1 판 확인\n대기: 사용자 — #1 판 확인")
        self.assertEqual(done.returncode, 2)
        self.assertIn("확인 시각 없는 항목: 사용자 — #1 판 확인", done.stderr)
        self.assertIn("(duties-key: nodue-tail)", done.stderr)

    def test_only_undated_items_named(self):
        self.duty("add", "일")
        done = self.stop(last_assistant_message="했다.\n\n지시: 없음\n남은 지시: #1 일\n"
                                                "대기: lead2 — 리뷰 (확인 14:30), 하위 에이전트 결과")
        self.assertEqual(done.returncode, 2)
        self.assertIn("확인 시각 없는 항목: 하위 에이전트 결과.", done.stderr)
        self.assertNotIn("lead2 — 리뷰", done.stderr)

    def test_dated_or_none_or_missing_lines_pass(self):
        """기한 있는 항목·`대기: 없음`(대기 duty 가 있어도)·끝 줄 없음·`남은 지시` 어긋남은 막지 않는다."""
        self.waiting_one()
        for text in ("했다.\n\n지시: #1 판 확인\n남은 지시: #1 판 확인\n대기: 사용자 — #1 판 확인 (확인 09:05)",
                     "했다.\n\n- **지시:** 없음\n- **남은 지시:** 없음\n- **대기:** 사용자 — #1 (확인 23:59), lead2 9:00 까지",
                     "했다.\n\n지시: #1 판 확인\n남은 지시: #1 판 확인\n대기: 없음",
                     "했다.", "했다.\n지시: 없음\n대기: 없음"):
            done = self.stop(last_assistant_message=text)
            self.assertEqual(done.returncode, 0, text + "\n" + done.stderr)

    def test_no_open_duty_not_checked(self):
        self.duty("none", "답만")
        done = self.stop(last_assistant_message="답.\n\n지시: 없음 — 질문\n남은 지시: 문서 고치기\n대기: 하위 에이전트 결과")
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_switched_off_by_setting(self):
        self.waiting_one()
        settings = self.write(os.path.join(self.top, "studio.local.json"),
                              json.dumps({"duties": {"duty": {"tail_lines": False}}}))
        done = self.stop(env=dict(self.env, STUDIO_SETTINGS=settings), last_assistant_message="했다.\n대기: 사용자")
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_bad_setting_keeps_it_on_and_says(self):
        self.waiting_one()
        settings = self.write(os.path.join(self.top, "studio.local.json"),
                              json.dumps({"duties": {"duty": {"tail_lines": "off"}}}))
        done = self.stop(env=dict(self.env, STUDIO_SETTINGS=settings), last_assistant_message="했다.\n대기: 사용자")
        self.assertEqual(done.returncode, 2)
        self.assertIn("tail_lines", done.stderr)

    def test_reads_transcript_when_no_message(self):
        self.waiting_one()
        self.transcript_with(human_line("해 줘"), said_line("했다.\n\n대기: 사용자 (확인 10:00)"))
        self.assertEqual(self.stop(last_assistant_message=None).returncode, 0)
        self.transcript_with(human_line("해 줘"), said_line("했다.\n\n대기: 사용자 (확인 10:00)"),
                             tool_line(), said_line("했다.\n대기: 사용자"))
        self.assertEqual(self.stop(last_assistant_message=None).returncode, 2)

    def test_no_answer_to_read_passes_with_note(self):
        self.waiting_one()
        done = self.stop(last_assistant_message=None, transcript_path=None)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("답 끝", done.stderr)

    def test_second_same_tail_passes(self):
        self.waiting_one()
        first = self.stop(last_assistant_message="했다.\n대기: 사용자")
        self.assertEqual(first.returncode, 2)
        self.transcript_with("{}", json.dumps({"content": first.stderr}))
        again = self.stop(active=True, last_assistant_message="했다!\n대기: 사용자")
        self.assertEqual(again.returncode, 0)
        self.assertIn("두 번째", again.stderr)

    def test_with_gate_both_said(self):
        self.duty("add", "일")
        self.prompt("다음 지시")
        done = self.stop(last_assistant_message="했다.\n대기: 사용자")  # 사람 글 턴에 쓰기 없음 + 기한 없는 대기 항목
        self.assertEqual(done.returncode, 2)
        self.assertIn("(duties-key: gate)", done.stderr)
        self.assertIn("(duties-key: nodue-tail)", done.stderr)


class SwitchTest(Case):
    def test_switched_off(self):
        env = dict(self.env, STUDIO_DUTIES="0")
        self.assertEqual(self.prompt(env=env), "")
        self.assertEqual(self.stop(env=env).returncode, 0)
        self.assertEqual(self.start(env=env), "")
        self.assertEqual(self.files_under(self.home), [])

    def test_subagent_passes(self):
        self.prompt()
        self.assertEqual(self.stop(agent_id="def456", agent_type="Explore").returncode, 0)

    def test_state_stays_in_home_and_homes_do_not_mix(self):
        self.prompt()
        self.duty("add", "시험")
        outside = [p for p in self.files_under(self.top) if not p.startswith(self.home + os.sep)]
        self.assertEqual(outside, [])
        other = os.path.join(self.top, "other-home")
        os.makedirs(other)
        env = dict(self.env, CLAUDE_CONFIG_DIR=other)
        self.duty("add", "다른 홈 일", env=env)
        self.assertEqual([d["name"] for d in self.saved()["duties"]], ["시험"])
        self.assertEqual([d["name"] for d in self.saved(other)["duties"]], ["다른 홈 일"])


class HooksFileTest(unittest.TestCase):
    def test_hooks(self):
        with open(HOOKS, encoding="utf-8") as f:
            hooks = json.load(f)["hooks"]
        self.assertEqual(sorted(hooks), ["PreCompact", "SessionStart", "Stop", "UserPromptSubmit"])
        self.assertEqual(hooks["SessionStart"][0]["matcher"], "startup|resume|clear|compact")
        self.assertNotIn("matcher", hooks["PreCompact"][0])  # 손(manual)·자동(auto) 정리 둘 다
        for event, command in (("Stop", "hook-stop"), ("UserPromptSubmit", "hook-prompt"), ("SessionStart", "hook-start"),
                               ("PreCompact", "hook-pre-compact")):
            line = hooks[event][0]["hooks"][0]["command"]
            self.assertTrue(line.endswith("/src/scripts/duty/main.py\" %s" % command), line)

    def test_no_other_plugin(self):
        for dp, dn, fn in os.walk(SCRIPTS):
            for name in fn:
                if name.endswith(".py"):
                    with open(os.path.join(dp, name), encoding="utf-8") as f:
                        text = f.read()
                    for other in ("plugins/", "coding_job", "agent_home", "STUDIO_REACH", "orders.local.md"):
                        self.assertNotIn(other, text, name)
                    self.assertIsNone(re.search(r"(?m)^\s*(from|import)\s+(agent|task|workspace)\b", text), name)


if __name__ == "__main__":
    unittest.main()
