"""hierarchy 시험 — 에이전트 사이의 위아래(지금은 부모 하나)를 건네받은 기록 자리의 hierarchy.json 한 파일에 맡아 두기만 한다.

기록 자리(--records)와 실행 앞머리(--exec-prefix)는 부르는 쪽(agent)이 건넨다 — 이 패키지는 홈도 세팅도 다른 패키지도 모른다.
다른 기기는 가짜 ssh(마지막 낱말을 이 기기에서 돈다)로 흉내 낸다.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
PACKAGE_DIR = os.path.join(PLUGIN_DIR, "src", "scripts", "hierarchy")
ENTRY = os.path.join(PACKAGE_DIR, "main.py")
LOCAL = json.dumps(["sh", "-c"])
FAKE_SSH = """#!/bin/sh
for a; do last=$a; done
exec sh -c "$last"
"""


class Base(unittest.TestCase):
    def setUp(self):
        self.top = os.path.realpath(tempfile.mkdtemp(prefix="hier-"))
        self.addCleanup(shutil.rmtree, self.top, True)
        self.home = os.path.join(self.top, "home")
        os.makedirs(self.home)
        self.records = os.path.join(self.home, "records")
        self.file = os.path.join(self.records, "hierarchy.json")

    def run_(self, *args, prefix=LOCAL):
        return subprocess.run([sys.executable, ENTRY] + list(args) + ["--records", self.records, "--exec-prefix", prefix],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)

    def ok(self, *args, **kw):
        done = self.run_(*args, **kw)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def set_(self, name="mgr", machine="me", kind="session", by="agent start", **kw):
        return self.ok("parent", "set", "--name", name, "--machine", machine, "--kind", kind, "--by", by, **kw)

    def kept(self):
        with open(self.file) as f:
            return json.load(f)


class ParentTest(Base):
    def test_get_without_a_record_is_not_found(self):
        got = self.ok("parent", "get")
        self.assertEqual((got["found"], got["parent"], got["file"]), (False, None, self.file))
        self.assertFalse(os.path.exists(self.records))  # 보기만으로 자리를 만들지 않는다

    def test_set_then_get(self):
        got = self.set_()
        parent = got["parent"]
        self.assertEqual((parent["name"], parent["machine"], parent["kind"], parent["created_by"]),
                         ("mgr", "me", "session", "agent start"))
        self.assertTrue(parent["created_at"].startswith("20"))
        self.assertIsNone(got["replaced"])
        self.assertEqual(self.kept(), {"parent": parent})
        seen = self.ok("parent", "get")
        self.assertEqual((seen["found"], seen["parent"]), (True, parent))

    def test_set_again_replaces_and_says_what_it_replaced(self):
        first = self.set_()["parent"]
        got = self.set_(name="lead", kind="agent", by="agent parent --set")
        self.assertEqual(got["replaced"], first)
        self.assertEqual((got["parent"]["name"], got["parent"]["kind"]), ("lead", "agent"))

    def test_other_keys_of_the_file_stay(self):
        os.makedirs(self.records)
        with open(self.file, "w") as f:
            json.dump({"children": ["x"]}, f)  # 나중에 트리로 넓힐 칸 — 이 판은 모르지만 지우지 않는다
        self.set_()
        self.assertEqual(self.kept()["children"], ["x"])
        self.ok("parent", "remove")
        self.assertEqual(self.kept(), {"children": ["x"]})

    def test_remove(self):
        self.assertFalse(self.ok("parent", "remove")["removed"])
        parent = self.set_()["parent"]
        got = self.ok("parent", "remove")
        self.assertEqual((got["removed"], got["parent"]), (True, parent))
        self.assertFalse(os.path.exists(self.file))  # 남은 칸이 없으면 파일째
        self.assertFalse(self.ok("parent", "get")["found"])

    def test_broken_record_stops(self):
        os.makedirs(self.records)
        for text in ("{not json", "[1]", '{"parent": "mgr"}', '{"parent": {"name": "mgr"}}',
                     '{"parent": {"name": "mgr", "machine": "me", "kind": "boss", "created_by": "x", "created_at": "y"}}'):
            with open(self.file, "w") as f:
                f.write(text)
            done = self.run_("parent", "get")
            self.assertEqual(done.returncode, 2, text)
            self.assertIn("부모 기록", done.stderr)
            self.assertIn(self.file, done.stderr)

    def test_bad_values_are_refused_before_writing(self):
        for args in (["--kind", "boss"], ["--name", ""], ["--name", "a\nb"], ["--machine", " m"], ["--by", ""]):
            values = {"--name": "mgr", "--machine": "me", "--kind": "session", "--by": "agent start"}
            values[args[0]] = args[1]
            done = self.run_("parent", "set", *[x for pair in values.items() for x in pair])
            self.assertEqual(done.returncode, 2, args)
        self.assertFalse(os.path.exists(self.records))

    def test_set_does_not_make_the_place_above_the_records(self):
        shutil.rmtree(self.home)
        done = self.run_("parent", "set", "--name", "mgr", "--machine", "me", "--kind", "session", "--by", "x")
        self.assertEqual(done.returncode, 2)
        self.assertIn("없다", done.stderr)
        self.assertFalse(os.path.exists(self.home))

    def test_through_an_exec_prefix(self):
        bindir = os.path.join(self.top, "bin")
        os.makedirs(bindir)
        ssh = os.path.join(bindir, "ssh")
        with open(ssh, "w") as f:
            f.write(FAKE_SSH)
        os.chmod(ssh, 0o755)
        far = json.dumps([ssh, "-o", "BatchMode=yes", "u@192.0.2.1"])
        self.set_(name="lead", kind="agent", prefix=far)
        self.assertEqual(self.ok("parent", "get", prefix=far)["parent"]["name"], "lead")
        self.assertTrue(self.ok("parent", "remove", prefix=far)["removed"])

    def test_usage(self):
        done = subprocess.run([sys.executable, ENTRY], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True)
        self.assertEqual(done.returncode, 2)
        done = self.run_("parent", "nope")
        self.assertEqual(done.returncode, 2)


class SourceTest(unittest.TestCase):
    def sources(self):
        paths = [ENTRY]
        for sub in ("commands", "libs"):
            folder = os.path.join(PACKAGE_DIR, sub)
            paths += [os.path.join(folder, n) for n in sorted(os.listdir(folder)) if n.endswith(".py")]
        for path in paths:
            with open(path, encoding="utf-8") as f:
                yield os.path.relpath(path, PACKAGE_DIR), f.read()

    def test_no_other_package_no_settings_no_home(self):
        # 기록 자리는 건네받는다 — 홈 꼴(.agents/home·sessions)·세팅 파일·다른 패키지를 모른다.
        pattern = re.compile(r"plugins/place|PLACE_ROOT|workspace|agent[-_]home|agent[-_]auth|worker[-_]thread|"
                             r"studio\.local|STUDIO_SETTINGS|from libs import settings|\.agents/home|sessions/|"
                             r"[\"']main\.py[\"']|PACKAGES?_DIR")
        for name, text in self.sources():
            self.assertIsNone(pattern.search(text), name)


if __name__ == "__main__":
    unittest.main()
