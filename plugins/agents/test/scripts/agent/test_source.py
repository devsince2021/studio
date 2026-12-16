"""소스·설정 검사 — place 찾기 한 자리, 조절 값 세 벌, 경계(남의 파일·강제 종료 없음). 프로세스를 띄우지 않는다.

시험 자리·가짜 도구는 agent_base.py(Base·FarBase), 어느 소스가 바뀌면 이 묶음을 도는지는 groups.json.
"""
import os
import re
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from agent_base import ENTRY, PACKAGE_DIR, PLUGIN_DIR, SCRIPTS, SRC, tuning  # noqa: E402


class FindPlaceTest(unittest.TestCase):
    """다른 플러그인(place)을 찾는 한 자리 — 환경 변수 → 저장소 안 형제 → 설치된 캐시 꼴, 못 찾으면 멈춘다."""

    def setUp(self):
        sys.path.insert(0, SCRIPTS)
        from agent.libs import packages
        from libs.errors import Stop
        self.packages, self.Stop = packages, Stop
        self.top = os.path.realpath(tempfile.mkdtemp(prefix="agt-place-"))
        self.addCleanup(shutil.rmtree, self.top, True)

    def tearDown(self):
        sys.path.remove(SCRIPTS)

    def place(self, root):
        os.makedirs(os.path.join(root, "src", "scripts", "workspace"))
        open(os.path.join(root, "src", "scripts", "workspace", "main.py"), "w").close()
        return os.path.realpath(root)

    def find(self, plugin_root, **env):
        return self.packages.find_place(plugin_root, env)

    def test_repo_sibling(self):
        here = self.packages.find_place(environ={})
        self.assertTrue(os.path.isfile(os.path.join(here, "src", "scripts", "workspace", "main.py")))
        self.assertEqual(os.path.basename(here), "place")
        mine = os.path.join(self.top, "plugins", "agents")
        sibling = self.place(os.path.join(self.top, "plugins", "place"))
        self.assertEqual(self.find(mine), sibling)

    def test_env_first_and_wrong_env_stops(self):
        other = self.place(os.path.join(self.top, "elsewhere"))
        self.place(os.path.join(self.top, "plugins", "place"))
        mine = os.path.join(self.top, "plugins", "agents")
        self.assertEqual(self.find(mine, PLACE_ROOT=other), other)
        with self.assertRaises(self.Stop) as caught:
            self.find(mine, PLACE_ROOT=os.path.join(self.top, "nothing"))
        self.assertIn("PLACE_ROOT", str(caught.exception))

    def test_installed_cache(self):
        cache = os.path.join(self.top, "cache", "studio")
        mine = os.path.join(cache, "agents", "0.2.0")
        os.makedirs(mine)
        one = self.place(os.path.join(cache, "place", "0.1.0"))
        self.assertEqual(self.find(mine), one)  # 판이 하나뿐이면 그것
        same = self.place(os.path.join(cache, "place", "0.2.0"))
        self.assertEqual(self.find(mine), same)  # 같은 판이 먼저
        with self.assertRaises(self.Stop) as caught:
            self.find(os.path.join(cache, "agents", "0.3.0"))  # 여럿인데 같은 판이 없으면 고르지 않는다
        self.assertIn("여럿", str(caught.exception))

    def test_not_found_says_where(self):
        with self.assertRaises(self.Stop) as caught:
            self.find(os.path.join(self.top, "lonely", "agents"))
        text = str(caught.exception)
        for word in ("PLACE_ROOT", "형제", "캐시"):
            self.assertIn(word, text)


class TuningTest(unittest.TestCase):
    """조절 값(.env.example·.env.production·.env.test) — 열쇠가 셋 다 같고, 코드가 읽는 열쇠와 맞고,
    운영 값이 옮기기 전 코드 상수와 같다."""
    BEFORE = {'AGENTS_AGENT_START_WAIT_SECONDS': 10.0, 'AGENTS_AGENT_STOP_WAIT_SECONDS': 10.0, 'AGENTS_AGENT_MARK_WAIT_SECONDS': 10.0, 'AGENTS_AGENT_CANCEL_WAIT_SECONDS': 15.0, 'AGENTS_AGENT_POLL_SECONDS': 1.0, 'AGENTS_AGENT_CHECK_SECONDS': 0.5}  # 코드 상수에서 옮긴 운영 값(고정)

    ADDED = {'AGENTS_AGENT_WATCH_SECONDS': 300.0,  # 살핌 프로세스 간격(운영 300초)
             'AGENTS_AGENT_WAITING_ALERT_SECONDS': 900.0,  # 확인 창 알림 문턱·되풀이(15분)
             'AGENTS_AGENT_HANDOFF_WAIT_SECONDS': 600.0,  # 교대 직전 인계 턴의 상한(10분, 세팅이 이긴다)
             'AGENTS_AGENT_MARK_STALE_SECONDS': 900.0,  # 낡은 표지 상한(기본 15분)
             'AGENTS_AGENT_WORK_WAIT_SECONDS': 1800.0,  # 내리기 전 살아 있는 일의 상한(긴 시험에 여유, 세팅이 이긴다)
             'AGENTS_AGENT_DUE_TIMEOUT_SECONDS': 20.0,  # 기다림 꼴 명령 한 번의 상한(넘기면 그 간격 건너뜀)
             'AGENTS_AGENT_PICK_TIMEOUT_SECONDS': 15.0}  # reach --pick 이 기기 하나를 재는 상한(넘기면 그 기기 건너뜀)
    CHANGED = {'AGENTS_AGENT_START_WAIT_SECONDS': 60.0}  # 0.9.12 — 긴 대화를 이어 띄우면 등록까지 10초를 넘긴다
    LIMIT = dict(BEFORE, **dict(ADDED, **CHANGED))

    def files(self):
        # 플러그인 한 벌 .env.* 에서 이 패키지 몫(열쇠 앞머리 AGENTS_AGENT_)만
        return dict((name, dict((k, v) for k, v in tuning.parse(os.path.join(SRC, name)).items() if k.startswith("AGENTS_AGENT_")))
                    for name in (".env.example", ".env.production", ".env.test"))

    def test_three_files_have_the_same_keys(self):
        files = self.files()
        for name, values in files.items():
            self.assertEqual(sorted(values), sorted(files[".env.example"]), name)

    def test_code_reads_exactly_the_example_keys(self):
        # 조절 값 = 코드에 따옴표로 적힌 <패키지 접두>…_SECONDS 열쇠(시험이 그때그때 넣는 파일 경로 변수는 아니다)
        used = set()
        for sub in ("libs", "commands"):
            folder = os.path.join(PACKAGE_DIR, sub)
            for name in os.listdir(folder):
                if name.endswith(".py"):
                    with open(os.path.join(folder, name), encoding="utf-8") as f:
                        used |= set(re.findall(r"[\"'](AGENTS_AGENT_[A-Z0-9_]*_SECONDS)[\"']", f.read()))
        self.assertEqual(sorted(used), sorted(self.files()[".env.example"]))

    def test_production_values_are_the_old_constants(self):
        production = self.files()[".env.production"]
        self.assertEqual(dict((k, float(v)) for k, v in production.items()), self.LIMIT)
        self.assertEqual(self.files()[".env.example"], production)

    def test_test_values_are_positive_and_not_longer(self):
        test = self.files()[".env.test"]
        for key, value in test.items():
            self.assertTrue(0 < float(value) <= self.LIMIT[key], key)


class SourceTest(unittest.TestCase):
    def test_skills_of_the_plugin(self):
        plugin = PLUGIN_DIR
        found = sorted(os.path.relpath(os.path.join(base, n), plugin) for base, _, names in os.walk(plugin)
                       for n in names if n == "SKILL.md")
        self.assertEqual(found, sorted(os.path.join("src", "skills", s, "SKILL.md") for s in ("agent", "agent-auth", "settings")))

    def test_other_plugin_only_through_one_finder(self):
        for name, text in self.sources():
            if name == os.path.join("libs", "packages.py"):
                continue
            self.assertNotIn("PLACE_ROOT", text, name)
            self.assertNotIn("find_place", text, name)
            self.assertNotRegex(text, r"['\"/]place['\"/]", name)

    def sources(self):
        paths = [ENTRY]
        for sub in ("commands", "libs"):
            folder = os.path.join(PACKAGE_DIR, sub)
            paths += [os.path.join(folder, n) for n in sorted(os.listdir(folder)) if n.endswith(".py")]
        for path in paths:
            with open(path, encoding="utf-8") as f:
                yield os.path.relpath(path, PACKAGE_DIR), f.read()

    def test_other_packages_only_through_their_entries(self):
        pattern = re.compile(r"tokens\.json|machines\.json|project\.json|sessions/|records/|"
                             r"worker-thread/[0-9a-f<]|launch\.sh|import (machines|workspace)")
        for name, text in self.sources():
            self.assertIsNone(pattern.search(text), name)

    def test_never_types_into_a_terminal_and_no_force_kill(self):
        pattern = re.compile(r"terminal[\"',\s]+send|send-keys|SIGKILL|kill -9|update-ref|branch -D|rm -rf")
        for name, text in self.sources():
            self.assertIsNone(pattern.search(text), name)
