"""3d-modeling-tools design-3d — 3D 디자인 스킬 여덟(길잡이와 단계 일곱)의 글로 된 약속.

스크립트가 없는 스킬이라 시험은 파일만 읽는다: 앞머리(name 이 폴더 이름, description 있음), 길잡이 단계 표가 단계 스킬 일곱을
차례대로 가리키는지, 상대 링크가 닿는지, 공개판에 날짜·지시 흔적이 없는지. 모델을 실제로 만드는 동작은 Claude 를 돌려야 보여
여기서 보지 않는다(README "검증 안 된 것").
"""
import os
import re
import unittest

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
SKILLS_DIR = os.path.join(PLUGIN_DIR, "src", "skills")
STAGES = ["grammar", "concept", "turnaround", "blockout", "sculpt", "lookdev", "deliver"]
NAMES = ["design-3d"] + ["design-3d-%s" % s for s in STAGES]


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def skill(name):
    return os.path.join(SKILLS_DIR, name, "SKILL.md")


class FrontmatterTest(unittest.TestCase):
    def test_each_skill(self):
        for name in NAMES:
            text = read(skill(name))
            m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
            self.assertIsNotNone(m, name)
            front = dict(line.partition(":")[::2] for line in m.group(1).splitlines())
            self.assertEqual(sorted(front), ["description", "name"], name)
            self.assertEqual(front["name"].strip(), name)
            self.assertTrue(front["description"].strip(), name)

    def test_one_heading(self):
        for name in NAMES:
            heads = [l for l in read(skill(name)).splitlines() if l.startswith("# ")]
            self.assertEqual(len(heads), 1, name)


class LinksTest(unittest.TestCase):
    def test_hub_table_points_to_stages_in_order(self):
        rows = re.findall(r"^\| (\d)\. \[[^\]]+\]\(\.\./([^/]+)/SKILL\.md\) \|", read(skill("design-3d")), re.M)
        self.assertEqual(rows, [(str(i + 1), "design-3d-%s" % s) for i, s in enumerate(STAGES)])

    def test_relative_links_resolve(self):
        for name in NAMES:
            for target in re.findall(r"\]\(([^)\s]+)\)", read(skill(name))):
                self.assertTrue(os.path.isfile(os.path.normpath(os.path.join(SKILLS_DIR, name, target))), (name, target))


class PublicTextTest(unittest.TestCase):
    def test_no_order_traces(self):
        for name in NAMES:
            text = read(skill(name))
            self.assertNotRegex(text, r"\b20\d\d-\d\d-\d\d\b", name)
            self.assertNotRegex(text, r"[(]사용자[ —:]", name)
            self.assertNotRegex(text, r"^/[A-Z][a-z]+/|[ (`]/[A-Z][a-z]+/|~/|https?://", name)  # 집 폴더 절대 경로·외부 주소


if __name__ == "__main__":
    unittest.main()
