"""agent notify 시험 — 쓰는 쪽의 입구. agent 가 보내는 쪽 이름(--from, 없으면 STUDIO_AGENT)을 정해 notify send 로 넘기고 결과를
그대로 낸다. 실제 Discord 로는 보내지 않는다 — notify 시험과 같은 가짜(AGENTS_NOTIFY_FAKE_BASE 의 로컬 HTTP 서버), 세팅·보낸 기록은
임시 자리.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
ENTRY = os.path.join(PLUGIN_DIR, "src", "scripts", "agent", "main.py")
TOKEN = "abc_DEF-9"
HOOK = "https://discord.com/api/webhooks/123/" + TOKEN


class AgentNotifyTest(unittest.TestCase):
    def setUp(self):
        self.top = os.path.realpath(tempfile.mkdtemp(prefix="agt-notify-"))
        self.addCleanup(shutil.rmtree, self.top, True)
        self.calls = []
        calls = self.calls

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                size = int(self.headers.get("Content-Length") or 0)
                calls.append({"path": self.path, "body": json.loads(self.rfile.read(size).decode("utf-8"))})
                reply = json.dumps({"id": "9", "channel_id": "8"}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(reply)))
                self.end_headers()
                self.wfile.write(reply)

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever)
        thread.daemon = True
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.hook = os.path.join(self.top, "discord-webhook")
        with open(self.hook, "w") as f:
            f.write(HOOK + "\n")
        os.chmod(self.hook, 0o600)
        self.settings = os.path.join(self.top, "studio.local.json")
        self.set_section({"webhook_file": self.hook})
        self.env = dict(os.environ, STUDIO_SETTINGS=self.settings, AGENTS_NOTIFY_STATE_DIR=os.path.join(self.top, "state"),
                        AGENTS_NOTIFY_FAKE_BASE="http://127.0.0.1:%d" % server.server_address[1])
        self.env.pop("STUDIO_AGENT", None)

    def set_section(self, section):
        with open(self.settings, "w") as f:
            json.dump({"agents": {"notify": section}}, f)

    def run_(self, *args):
        return subprocess.run([sys.executable, ENTRY, "notify"] + list(args), stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, universal_newlines=True, env=self.env, cwd=self.top)

    def test_sends_with_from_and_gives_the_result(self):
        done = self.run_("--key", "lead-a.scope", "--from", "lead-a", "--title", "제목", "--body", "본문")
        self.assertEqual(done.returncode, 0, done.stderr)
        got = json.loads(done.stdout)
        self.assertEqual((got["sent"], got["repeated"], got["messageId"]), (True, False, "9"))
        self.assertEqual(self.calls[0]["body"]["content"].split("\n")[0], "[알림] lead-a")
        self.assertNotIn(TOKEN, done.stdout + done.stderr)
        again = json.loads(self.run_("--key", "lead-a.scope", "--from", "lead-a", "--title", "제목", "--body", "본문").stdout)
        self.assertTrue(again["repeated"])
        self.assertEqual(len(self.calls), 1)

    def test_from_defaults_to_studio_agent(self):
        self.env["STUDIO_AGENT"] = "lead-a"
        done = self.run_("--key", "lead-a.ask", "--title", "제목", "--body", "본문")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.calls[0]["body"]["content"].split("\n")[0], "[알림] lead-a")

    def test_no_from_and_no_studio_agent_is_refused(self):
        done = self.run_("--key", "x.ask", "--title", "제목", "--body", "본문")
        self.assertEqual(done.returncode, 2)
        self.assertTrue(done.stderr.startswith("agent: "), done.stderr)
        self.assertIn("--from", done.stderr)
        self.assertEqual(self.calls, [])

    def test_off_is_refused_with_the_reason(self):
        self.set_section({})
        done = self.run_("--key", "lead-a.scope", "--from", "lead-a", "--title", "제목", "--body", "본문")
        self.assertEqual(done.returncode, 2)
        self.assertTrue(done.stderr.startswith("agent: "), done.stderr)
        self.assertIn("꺼져", done.stderr)
        self.assertEqual(self.calls, [])

    def test_dry_run_passes_through(self):
        done = self.run_("--key", "lead-a.scope", "--from", "lead-a", "--title", "제목", "--body", "본문", "--dry-run")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(json.loads(done.stdout)["dry_run"])
        self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
