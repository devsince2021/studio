"""들이기 시험의 공용 자리 — 손으로 띄운 Claude(Hand)와 AdoptBase. 손 세션의 꼴은 test_adopt.py 머리 글.
"""
import json
import os
import subprocess
import sys
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from agent_base import Base, wait_for  # noqa: E402

NAME = "hand"


class Hand(object):
    """손으로 띄운 Claude — 사람의 셸이 띄운 꼴처럼 시험 프로세스의 자식이 아니다(끝나면 바로 거둬진다). poll·terminate 만."""

    def __init__(self, pid):
        self.pid = pid

    def poll(self):
        try:
            os.kill(self.pid, 0)
        except OSError:
            return 0
        return None

    def terminate(self):
        try:
            os.kill(self.pid, 15)
        except OSError:
            pass


class AdoptBase(Base):
    def setUp(self):
        super().setUp()
        self.other = os.path.join(self.top, "elsewhere", "other-repo")  # 세팅 project 의 저장소가 아닌 다른 저장소
        os.makedirs(self.other)
        self.git(self.other, "init", "-q", "-b", "dev")
        self.git(self.other, "commit", "-q", "--allow-empty", "-m", "first")
        self.hand_home = os.path.join(self.other, ".agents", "home", "claude")
        self.set_lines("repos", self.root)  # 다른 저장소는 Orca 에 아직 없다 — 들인 에이전트를 띄울 때 등록되어야 한다
        self.procs = []

    def make_home(self, home=None, settings=None):
        home = home or self.hand_home
        os.makedirs(home, exist_ok=True)
        if settings is not None:
            with open(os.path.join(home, "settings.json"), "w") as f:
                json.dump(settings, f)
        return home

    def talk(self, sid, home=None, folder=None):
        """대화 기록 하나(손으로 띄웠다 내린 지난 대화)."""
        home, folder = home or self.hand_home, folder or self.other
        key = "".join(c if c.isalnum() and c.isascii() else "-" for c in os.path.realpath(folder))
        path = os.path.join(home, "projects", key, sid + ".jsonl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a") as f:
            f.write("{}\n")
        return path

    def hand(self, sid=None, home=None, folder=None, said="준비", name=NAME):
        """손으로 띄운 세션 하나(가짜 claude 를 그 홈·그 자리에서 직접) — 등록 이름은 name(기본 NAME)."""
        sid = sid or str(uuid.uuid4())
        home, folder = home or self.hand_home, folder or self.other
        env = dict(self.env, CLAUDE_CONFIG_DIR=home, FAKE_CLAUDE_NAME=name)
        env.pop("CLAUDE_CODE_OAUTH_TOKEN", None)
        argv = [os.path.join(self.bin, "claude"), "--session-id", sid] + ([said] if said else [])
        out = subprocess.run(["sh", "-c", '"$@" >/dev/null 2>&1 & echo $!', "sh"] + argv, cwd=folder, env=env,
                             stdout=subprocess.PIPE, universal_newlines=True).stdout
        proc = Hand(int(out.strip()))
        self.procs.append(proc)
        self.addCleanup(lambda: proc.poll() is None and proc.terminate())
        reg = os.path.join(home, "sessions", "%d.json" % proc.pid)
        self.assertTrue(wait_for(lambda: os.path.exists(reg)))
        return proc, sid

    def settings_file(self):
        with open(self.files["settings"]) as f:
            return json.load(f)

    def registered(self):
        return ((self.settings_file().get("agents") or {}).get("agent") or {}).get("adopted") or {}

    def adopt(self, *extra, home=None):
        return self.agent("adopt", NAME, "--folder", self.other, "--home", home or self.hand_home, *extra)

    def hand_state(self):
        return self.ok("state", NAME)["state"]

    def launched(self):
        """플러그인이 띄운 claude(손으로 띄운 것 빼고 — 손으로 띄운 것은 첫 줄들)."""
        return [r for r in self.runs() if r["token"]]


ASK = {"session_id": "11111111-2222-3333-4444-555555555555", "hook_event_name": "PreToolUse",
       "tool_name": "AskUserQuestion", "tool_input": {"questions": []}}
