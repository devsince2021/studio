"""branding-tools brand-design-brief — 스킬 문서와 템플릿의 글로 된 약속.

스크립트가 없는 스킬이라 시험은 파일만 읽는다: 파일이 있는지, SKILL.md 앞머리, 상대 링크가 닿는지, 템플릿의 절 01~09 차례,
foundation-job 과 이어지는 문장. 브리프를 실제로 쓰는 동작은 Claude 를 돌려야 보여 여기서 보지 않는다(README "검증 안 된 것").
"""
import os
import re
import unittest

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
SKILL_DIR = os.path.join(PLUGIN_DIR, "src", "skills", "brand-design-brief")
SKILL = os.path.join(SKILL_DIR, "SKILL.md")
TEMPLATE = os.path.join(PLUGIN_DIR, "src", "steps", "brand-design-brief", "template.md")
FOUNDATION = os.path.join(PLUGIN_DIR, "src", "skills", "foundation-job", "SKILL.md")
DOCS = ["01-mission.md", "02-brand-definition.md", "03-audience-market.md", "04-voice.md"]


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class FilesTest(unittest.TestCase):
    def test_files_exist(self):
        self.assertTrue(os.path.isfile(SKILL))
        self.assertTrue(os.path.isfile(TEMPLATE))

    def test_step_folder_has_only_template(self):
        self.assertEqual(os.listdir(os.path.dirname(TEMPLATE)), ["template.md"])


class SkillTest(unittest.TestCase):
    def setUp(self):
        self.text = read(SKILL)

    def test_frontmatter(self):
        m = re.match(r"^---\n(.*?)\n---\n", self.text, re.S)
        self.assertIsNotNone(m)
        front = dict(line.partition(":")[::2] for line in m.group(1).splitlines())
        self.assertEqual(front["name"].strip(), "brand-design-brief")
        self.assertTrue(front["description"].strip())

    def test_relative_links_resolve(self):
        links = re.findall(r"\]\(([^)\s]+)\)", self.text)
        self.assertIn("../../steps/brand-design-brief/template.md", links)
        for target in links:
            self.assertTrue(os.path.isfile(os.path.normpath(os.path.join(SKILL_DIR, target))), target)

    def test_input_search_order(self):
        """입력 찾기: 말한 자리 → foundation-job 이 쓰는 폴더 → 묻는다."""
        line = [l for l in self.text.splitlines() if l.startswith("- 입력은 이 차례로 찾는다")]
        self.assertEqual(len(line), 1)
        for doc in DOCS:
            self.assertIn("`%s`" % doc, line[0])
        self.assertLess(line[0].index("말한 자리"), line[0].index("foundation-job"))
        self.assertLess(line[0].index("foundation-job"), line[0].index("묻는다"))

    def test_foundation_documents_match_foundation_job(self):
        foundation = read(FOUNDATION)
        for doc in DOCS:
            self.assertIn("`%s`" % doc, foundation)

    def test_no_repo_rules_fallback(self):
        self.assertIn("저장소 규칙이 없으면", self.text)
        self.assertIn("`버전 x.y.z · YYYY-MM-DD · 작성: <포지션>`", self.text)
        self.assertIn("바뀌는 부분을 보여 주고 확인을 받은 뒤 파일에 쓰며, 커밋은 사용자가 말할 때만 한다", self.text)

    def test_sections(self):
        heads = [l[3:].strip() for l in self.text.splitlines() if l.startswith("## ")]
        self.assertEqual(heads, ["입력과 근거", "작성", "저장과 대조"])

    def test_foundation_job_points_here(self):
        self.assertIn("이 결과가 `brand-design-brief` 스킬의 입력이 된다.", read(FOUNDATION))


class TemplateTest(unittest.TestCase):
    def test_numbered_sections_in_order(self):
        text = read(TEMPLATE)
        numbers = re.findall(r"^## (\d\d) — ", text, re.M)
        self.assertEqual(numbers, ["%02d" % i for i in range(1, 10)])

    def test_title(self):
        self.assertIn("\n# 브랜드 디자인 브리프\n", read(TEMPLATE))


class PublicTextTest(unittest.TestCase):
    def test_no_order_traces(self):
        for path in (SKILL, TEMPLATE):
            text = read(path)
            self.assertNotRegex(text, r"\b20\d\d-\d\d-\d\d\b", path)
            self.assertNotRegex(text, r"[(]사용자[ —:]", path)


if __name__ == "__main__":
    unittest.main()
