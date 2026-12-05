"""notify 시험 — 사람에게 알림 한 건(Discord 웹훅)만 보낸다. 답·읽음은 추정하지 않는다.

실제 Discord 로는 보내지 않는다: 시험용 환경 변수 AGENTS_NOTIFY_FAKE_BASE 로 주소의 앞머리(https://discord.com)만 이 시험이 띄운
로컬 HTTP 서버로 바꿔 끼운다 — 주소 검사·경로·?wait=true·본문·리다이렉트 거부는 진짜 길 그대로 돈다. 세팅은 임시 파일(STUDIO_SETTINGS),
보낸 기록 자리는 임시 폴더(AGENTS_NOTIFY_STATE_DIR). 기다림은 조건으로(wait_for).
"""
import fcntl
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
PACKAGE_DIR = os.path.join(PLUGIN_DIR, "src", "scripts", "notify")
ENTRY = os.path.join(PACKAGE_DIR, "main.py")
TOKEN = "abc_DEF-9"
HOOK = "https://discord.com/api/webhooks/123/" + TOKEN
HOOK_ID = "/webhooks/123/"  # 주소의 웹훅 id 자리 — 토큰처럼 어디에도 싣지 않는다
# 전송 상한(hook.TIMEOUT, 10초)을 줄여 입구를 부른다 — 접수 불명(타임아웃) 시험이 10초를 기다리지 않게. short_timeout.py <입구> <인자…>
SHORT_TIMEOUT = """import runpy, sys
entry = sys.argv[1]
namespace = runpy.run_path(entry)  # 입구가 import 길을 맞춘다(__main__ 이 아니라 돌지는 않는다)
from notify.libs import hook
hook.TIMEOUT = 0.5
sys.exit(namespace["main"](sys.argv[2:]))
"""
# 기록 덧붙이기(ledger.add)만 실패하게 바꿔 끼워 입구를 부른다 — 보낸 뒤 기록 실패의 길. add_fails.py <입구> <인자…>
ADD_FAILS = """import runpy, sys
entry = sys.argv[1]
namespace = runpy.run_path(entry)
from libs.errors import Stop
from notify.libs import ledger
def add(row, where=None):
    raise Stop("보낸 기록을 적지 못했다: 시험 (No space left on device)")
ledger.add = add
sys.exit(namespace["main"](sys.argv[2:]))
"""
QUESTION = ["--key", "lead-a.card-scope", "--from", "lead-a", "--title", "캐시 만료를 줄일까요?",
            "--body", "줄이면 첫 응답이 느려집니다."]


def wait_for(check, seconds=20.0):
    end = time.time() + seconds
    while time.time() < end:
        got = check()
        if got:
            return got
        time.sleep(0.05)
    return None


class _Server(ThreadingMixIn, HTTPServer):
    daemon_threads = True


class Fake(object):
    """가짜 Discord — 받은 요청을 적고, mode 대로 답한다(ok·fail·redirect·junk·hold)."""

    def __init__(self):
        self.calls = []
        self.mode = "ok"
        self.release = threading.Event()
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                size = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(size).decode("utf-8")
                fake.calls.append({"path": self.path, "body": body, "type": self.headers.get("Content-Type")})
                if fake.mode == "hold":
                    fake.release.wait(30)
                if fake.mode == "redirect" and not self.path.startswith("/moved"):
                    self.send_response(307)
                    self.send_header("Location", "/moved" + self.path)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if fake.mode == "fail":
                    reply, code = b"{}", 500
                elif fake.mode == "junk":
                    reply, code = b"not json", 200
                else:
                    reply, code = json.dumps({"id": "9", "channel_id": "8"}).encode(), 200
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(reply)))
                self.end_headers()
                self.wfile.write(reply)

        self.server = _Server(("127.0.0.1", 0), Handler)
        self.base = "http://127.0.0.1:%d" % self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever)
        self.thread.daemon = True
        self.thread.start()

    def close(self):
        self.release.set()
        self.server.shutdown()
        self.server.server_close()


class Base(unittest.TestCase):
    def setUp(self):
        self.top = os.path.realpath(tempfile.mkdtemp(prefix="notify-"))
        self.addCleanup(shutil.rmtree, self.top, True)
        self.fake = Fake()
        self.addCleanup(self.fake.close)
        self.state = os.path.join(self.top, "state")
        self.hook = os.path.join(self.top, "secret", "discord-webhook")
        os.makedirs(os.path.dirname(self.hook))
        self.write_hook(HOOK)
        self.settings = os.path.join(self.top, "studio.local.json")
        self.set_section({"webhook_file": self.hook})
        self.env = dict(os.environ, STUDIO_SETTINGS=self.settings, AGENTS_NOTIFY_STATE_DIR=self.state,
                        AGENTS_NOTIFY_FAKE_BASE=self.fake.base)
        self.env.pop("STUDIO_AGENT", None)

    def write_hook(self, text, mode=0o600):
        with open(self.hook, "w") as f:
            f.write(text + "\n")
        os.chmod(self.hook, mode)

    def set_section(self, section):
        data = {"agents": {"agent": {}}}
        if section is not None:
            data["agents"]["notify"] = section
        with open(self.settings, "w") as f:
            json.dump(data, f)

    def run_(self, *args):
        return subprocess.run([sys.executable, ENTRY] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, env=self.env, cwd=self.top)

    def send(self, *extra, **kw):
        args = list(kw.get("base", QUESTION)) + list(extra)
        return self.run_("send", *args)

    def ok(self, *extra, **kw):
        done = self.send(*extra, **kw)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertNotIn(TOKEN, done.stdout + done.stderr)
        return json.loads(done.stdout)

    def refused(self, done, word):
        self.assertEqual(done.returncode, 2, done.stdout + done.stderr)
        self.assertTrue(done.stderr.startswith("notify: "), done.stderr)
        self.assertNotIn("Traceback", done.stderr)
        self.assertIn(word, done.stderr)
        self.assertEqual(done.stdout, "")
        self.no_secret(done.stderr)
        return done.stderr

    def no_secret(self, text):
        """주소의 비밀 부분 — 토큰만으로도, 웹훅 id 자리만으로도 — 이 글에 없다(전체 주소만 보면 잘린 토큰을 놓친다)."""
        for part in (TOKEN, TOKEN[:5], HOOK_ID):
            self.assertNotIn(part, text)

    def ledger_text(self):
        path = os.path.join(self.state, "sent.jsonl")
        if not os.path.isfile(path):
            return ""
        with open(path, "rb") as f:
            return f.read().decode("utf-8", "replace")

    def ledger(self):
        path = os.path.join(self.state, "sent.jsonl")
        if not os.path.exists(path):
            return []
        with open(path) as f:
            return [json.loads(line) for line in f if line.strip()]


class SendTest(Base):
    def test_sends_with_wait_true_and_no_mentions_and_records(self):
        got = self.ok()
        self.assertEqual(len(self.fake.calls), 1)
        call = self.fake.calls[0]
        self.assertEqual(call["path"], "/api/webhooks/123/%s?wait=true" % TOKEN)
        self.assertEqual(call["type"], "application/json")
        body = json.loads(call["body"])
        self.assertEqual(body["allowed_mentions"], {"parse": []})
        self.assertEqual(body["content"].split("\n")[:3], ["[알림] lead-a", "캐시 만료를 줄일까요?", "줄이면 첫 응답이 느려집니다."])
        self.assertEqual((got["sent"], got["repeated"], got["dry_run"], got["messageId"], got["key"]),
                         (True, False, False, "9", "lead-a.card-scope"))
        self.assertEqual(got["notices"], [])
        rows = self.ledger()
        self.assertEqual([(r["key"], r["from"], r["messageId"]) for r in rows], [("lead-a.card-scope", "lead-a", "9")])
        ledger = os.path.join(self.state, "sent.jsonl")
        with open(ledger) as f:
            self.assertNotIn(TOKEN, f.read())
        self.assertEqual(stat.S_IMODE(os.stat(ledger).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(self.state).st_mode), 0o700)

    def test_same_key_is_sent_once(self):
        first = self.ok()
        again = self.ok()
        self.assertEqual(len(self.fake.calls), 1)
        self.assertEqual((again["sent"], again["repeated"], again["messageId"], again["sent_at"]),
                         (False, True, "9", first["sent_at"]))
        self.assertEqual(len(self.ledger()), 1)

    def test_dry_run_neither_sends_nor_records(self):
        got = self.ok("--dry-run")
        self.assertEqual(self.fake.calls, [])
        self.assertEqual(self.ledger(), [])
        self.assertEqual((got["dry_run"], got["sent"], got["repeated"], got["enabled"]), (True, False, False, True))
        self.assertTrue(0 < got["length"] <= 2000)

    def test_dry_run_reads_no_webhook_file(self):
        os.unlink(self.hook)
        got = self.ok("--dry-run")
        self.assertEqual(got["dry_run"], True)

    def test_only_discord_webhook_addresses_and_never_echoes_them(self):
        for hook in ("http://discord.com/api/webhooks/1/" + TOKEN, "https://evil.example/api/webhooks/1/" + TOKEN,
                     "https://discord.com:444/api/webhooks/1/" + TOKEN, "https://discord.com/api/other/1/" + TOKEN,
                     "https://discordapp.com/api/webhooks/1/" + TOKEN, "https://ptb.discord.com/api/webhooks/1/" + TOKEN,
                     "https://u:p@discord.com/api/webhooks/1/" + TOKEN, "https://discord.com/api/webhooks/x/" + TOKEN,
                     "https://discord.com/api/webhooks/1/" + TOKEN + "/extra", "not a url " + TOKEN):
            self.write_hook(hook)
            text = self.refused(self.send(), "웹훅")
            self.assertNotIn(hook, text)
        self.assertEqual(self.fake.calls, [])
        self.assertEqual(self.ledger(), [])

    def test_query_and_fragment_in_the_file_are_replaced(self):
        self.write_hook(HOOK + "?thread_id=5#x")
        self.ok()
        self.assertEqual(self.fake.calls[0]["path"], "/api/webhooks/123/%s?wait=true" % TOKEN)

    def test_over_2000_and_empty_fields_are_refused(self):
        base = ["--key", "lead-a.long", "--from", "lead-a", "--title", "t", "--body", "x" * 2000]
        self.refused(self.send(base=base), "2000자")
        base = ["--key", "lead-a.empty", "--from", "lead-a", "--title", " ", "--body", "b"]
        self.refused(self.send(base=base), "title")
        base = ["--key", "lead-a.nofrom", "--from", "", "--title", "t", "--body", "b"]
        self.refused(self.send(base=base), "from")
        self.assertEqual(self.fake.calls, [])

    def test_bad_key_is_refused(self):
        for key in ("A B", "ab", "Mgr.x", "-mgr", "x" * 81):
            base = ["--key=" + key] + QUESTION[2:]
            self.refused(self.send(base=base), "key")
        self.assertEqual(self.fake.calls, [])

    def test_failure_is_not_recorded_so_the_same_key_can_be_sent_again(self):
        for mode in ("fail", "junk"):
            self.fake.mode = mode
            self.refused(self.send(), "접수 불명")
            self.assertEqual(self.ledger(), [])
            self.no_secret(self.ledger_text())
        self.fake.mode = "ok"
        got = self.ok()
        self.assertEqual((got["sent"], got["messageId"]), (True, "9"))
        self.assertEqual(len(self.fake.calls), 3)

    def test_redirect_is_not_followed(self):
        self.fake.mode = "redirect"
        self.refused(self.send(), "접수 불명")
        self.assertEqual([c["path"] for c in self.fake.calls], ["/api/webhooks/123/%s?wait=true" % TOKEN])
        self.assertEqual(self.ledger(), [])

    def test_open_webhook_file_permission_is_told_not_refused(self):
        self.write_hook(HOOK, mode=0o644)
        got = self.ok()
        self.assertTrue(got["sent"])
        self.assertEqual(len(got["notices"]), 1)
        self.assertIn("chmod 600", got["notices"][0])


class FailureTest(Base):
    """전송·기록·잠금이 틀어질 때 — 종료 2·`notify: <까닭>`(traceback 없이), 주소의 비밀 부분은 어디에도 없다."""

    def test_timeout_is_unknown_receipt_and_not_recorded(self):
        self.fake.mode = "hold"  # 답하지 않는다 — 상한(줄인 0.5초)을 넘긴다
        script = os.path.join(self.top, "short_timeout.py")
        with open(script, "w") as f:
            f.write(SHORT_TIMEOUT)
        began = time.time()
        done = subprocess.run([sys.executable, script, ENTRY, "send"] + QUESTION, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, env=self.env, cwd=self.top)
        self.assertLess(time.time() - began, 9)  # 10초 상한이 아니라 줄인 상한으로 끝났다
        self.refused(done, "접수 불명")
        self.assertEqual(len(self.fake.calls), 1)
        self.assertEqual(self.ledger(), [])
        self.fake.release.set()

    def test_ledger_that_cannot_be_appended_is_refused_before_sending(self):
        """기록에 덧붙일 수 없으면(폴더·읽기 전용) 보내기 전에 멈춘다 — 보낸 뒤에야 알면 부를 때마다 다시 나갔다."""
        path = os.path.join(self.state, "sent.jsonl")
        os.makedirs(path)  # 기록 자리에 폴더
        for _ in range(2):  # 다시 불러도 보내지 않는다
            self.refused(self.send(), "덧붙일 수 없어")
        self.assertEqual(self.fake.calls, [])
        os.rmdir(path)
        with open(path, "w") as f:
            f.write("")
        os.chmod(path, 0o400)  # 읽기 전용 기록
        self.addCleanup(os.chmod, path, 0o600)
        for _ in range(2):
            self.refused(self.send(), "덧붙일 수 없어")
        self.assertEqual(self.fake.calls, [])

    def test_sent_but_not_recorded_is_a_success_with_a_notice(self):
        """열어 본 뒤에도 기록을 못 적으면(그 사이 디스크가 참 등) 보낸 것은 성공 — 기록 덧붙이기만 실패하게 바꿔 끼워 부른다."""
        script = os.path.join(self.top, "add_fails.py")
        with open(script, "w") as f:
            f.write(ADD_FAILS)
        done = subprocess.run([sys.executable, script, ENTRY, "send"] + QUESTION, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, env=self.env, cwd=self.top)
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        self.assertEqual((got["sent"], got["messageId"]), (True, "9"))
        said = [n for n in got["notices"] if "기록 못 함" in n]
        self.assertEqual(len(said), 1, got["notices"])
        self.assertIn("9", said[0])
        self.no_secret(json.dumps(got, ensure_ascii=False))
        self.assertEqual(len(self.fake.calls), 1)

    def test_unreadable_ledger_is_refused_before_sending(self):
        os.makedirs(self.state)
        with open(os.path.join(self.state, "sent.jsonl"), "wb") as f:
            f.write(b"\xff\xfe not utf-8\n")
        self.refused(self.send(), "보낸 기록")
        self.assertEqual(self.fake.calls, [])

    def test_lock_that_cannot_be_opened_is_refused(self):
        os.makedirs(os.path.join(self.state, "send.lock"))  # 잠금 자리에 폴더
        self.refused(self.send(), "잠금")
        self.assertEqual(self.fake.calls, [])

    def test_state_folder_that_cannot_be_made_is_refused(self):
        with open(self.state, "w") as f:
            f.write("file, not a folder\n")
        self.refused(self.send(), "보낸 기록")
        self.assertEqual(self.fake.calls, [])


class FakeBaseTest(Base):
    """시험용 바꾸기(AGENTS_NOTIFY_FAKE_BASE)는 이 기기의 루프백(127.0.0.1·localhost)만 받는다 — 경로에 웹훅 id·토큰이 들어 있어
    운영에 이 값이 남아 있어도 다른 호스트로(평문 http 로도) 내보내지 않는다."""

    def test_only_loopback_is_taken_and_nothing_is_sent_otherwise(self):
        port = self.fake.base.rsplit(":", 1)[1]
        for base in ("http://example.com:%s" % port, "http://10.0.0.1:%s" % port, "http://127.0.0.1.nip.io:%s" % port,
                     "ftp://127.0.0.1:%s" % port, "http://u:p@127.0.0.1:%s" % port, "http://127.0.0.1:x", "127.0.0.1"):
            self.env["AGENTS_NOTIFY_FAKE_BASE"] = base
            self.refused(self.send(), "127.0.0.1")
        self.assertEqual(self.fake.calls, [])
        self.assertEqual(self.ledger(), [])
        self.env["AGENTS_NOTIFY_FAKE_BASE"] = self.fake.base  # 루프백은 그대로 받는다
        self.assertTrue(self.ok()["sent"])


class LockTest(Base):
    def test_refuses_without_waiting_while_another_send_holds_the_lock(self):
        os.makedirs(self.state)
        with open(os.path.join(self.state, "send.lock"), "a") as held:
            fcntl.flock(held.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.refused(self.send(), "보내는 중")
        self.assertEqual(self.fake.calls, [])
        self.assertTrue(self.ok()["sent"])  # 잠금이 풀리면 보낸다

    def test_a_left_lock_file_nobody_holds_does_not_block(self):
        os.makedirs(self.state)
        open(os.path.join(self.state, "send.lock"), "a").close()
        self.assertTrue(self.ok()["sent"])

    def test_two_sends_of_the_same_key_at_once_send_one(self):
        self.fake.mode = "hold"
        first = subprocess.Popen([sys.executable, ENTRY, "send"] + QUESTION, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, universal_newlines=True, env=self.env, cwd=self.top)
        self.addCleanup(lambda: first.poll() is None and first.kill())
        self.assertTrue(wait_for(lambda: len(self.fake.calls) == 1), "첫 전송이 서버에 닿지 않았다")
        self.refused(self.send(), "보내는 중")
        self.fake.release.set()
        out, err = first.communicate(timeout=30)
        self.assertEqual(first.returncode, 0, err)
        self.assertTrue(json.loads(out)["sent"])
        self.fake.mode = "ok"
        self.assertTrue(self.ok()["repeated"])
        self.assertEqual(len(self.fake.calls), 1)


class OffTest(Base):
    def test_no_section_no_field_empty_or_null_is_off(self):
        for section in (None, {}, {"webhook_file": ""}, {"webhook_file": None}, {"webhook_file": "  "}):
            self.set_section(section)
            self.refused(self.send(), "꺼져")
        self.assertEqual(self.fake.calls, [])
        self.assertEqual(self.ledger(), [])

    def test_no_settings_file_is_off(self):
        self.env["STUDIO_SETTINGS"] = os.path.join(self.top, "none.json")
        self.refused(self.send(), "꺼져")

    def test_dry_run_says_it_is_off(self):
        self.set_section({})
        got = self.ok("--dry-run")
        self.assertEqual(got["enabled"], False)
        self.assertEqual(len(got["notices"]), 1)

    def test_relative_or_missing_webhook_file_is_refused(self):
        self.set_section({"webhook_file": "secret/discord-webhook"})
        self.refused(self.send(), "절대 경로")
        self.set_section({"webhook_file": os.path.join(self.top, "nothing")})
        self.refused(self.send(), "웹훅 파일")
        self.set_section({"webhook_file": 5})
        self.refused(self.send(), "webhook_file")
        self.assertEqual(self.fake.calls, [])


class ConfigTest(Base):
    def config(self, *args):
        return self.run_("config", *args)

    def test_example_and_skeleton(self):
        done = self.config("example")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("webhook_file", json.loads(done.stdout)["agents"]["notify"])
        done = self.config("skeleton")
        self.assertEqual(json.loads(done.stdout), {"agents": {"notify": {}}})

    def test_check_ok_off_and_problems_without_values(self):
        done = self.config("check")
        self.assertEqual(done.returncode, 0, done.stdout)
        got = json.loads(done.stdout)
        self.assertEqual((got["ok"], got["webhook_file"]), (True, "있음"))
        self.assertNotIn(self.hook, done.stdout)
        self.assertNotIn(TOKEN, done.stdout)
        self.set_section({})
        got = json.loads(self.config("check").stdout)
        self.assertEqual((got["ok"], got["webhook_file"]), (True, "꺼짐"))
        self.write_hook("https://evil.example/api/webhooks/1/" + TOKEN, mode=0o644)
        self.set_section({"webhook_file": self.hook, "other": 1})
        done = self.config("check")
        self.assertEqual(done.returncode, 1)
        got = json.loads(done.stdout)
        self.assertEqual(got["webhook_file"], "꼴 틀림")
        self.assertEqual(len(got["problems"]), 3)  # 모르는 칸·주소 꼴·권한
        self.assertNotIn(TOKEN, done.stdout)


class SourceTest(unittest.TestCase):
    def sources(self):
        for base, _, names in os.walk(PACKAGE_DIR):
            for name in names:
                if name.endswith(".py"):
                    with open(os.path.join(base, name), encoding="utf-8") as f:
                        yield name, f.read()

    def test_knows_no_other_package_or_session_names(self):
        for name, text in self.sources():
            for word in ("agent_home", "agent-home", "worker_thread", "hierarchy", "scheduler", "agent_auth",
                         "workspace", "STUDIO_AGENT", "packages"):
                self.assertNotIn(word, text, name)


if __name__ == "__main__":
    unittest.main()
