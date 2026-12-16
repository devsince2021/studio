"""branding-tools foundation-job — 스킬 문서·단계 안내·템플릿의 글로 된 약속.

스크립트가 없는 스킬이라 시험은 파일만 읽는다: 파일이 다 있는지, SKILL.md 의 상대 경로가 닿는지, 단계마다 guide·template 짝인지,
템플릿의 머리·버전 줄·절 차례가 SKILL.md 의 표와 맞는지, 버전 올리는 규칙·시작 세 걸음·빈 브랜드·끝의 대조 줄이 적혀 있는지.
묻고 답을 받아 파일에 쓰는 동작은 Claude 를 돌려야 보여 여기서 보지 않는다(README "검증 안 된 것").
"""
import json
import os
import re
import unittest

PLUGIN_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
SKILL_DIR = os.path.join(PLUGIN_DIR, "src", "skills", "foundation-job")
SKILL = os.path.join(SKILL_DIR, "SKILL.md")
STEPS_DIR = os.path.join(PLUGIN_DIR, "src", "steps")

# 단계 → (쓰는 문서, 템플릿의 제목)
STEPS = {
    "mission": ("01-mission.md", "미션"),
    "definition": ("02-brand-definition.md", "브랜드 정의"),
    "audience": ("03-audience-market.md", "고객과 시장"),
    "voice": ("04-voice.md", "말투"),
}
ORDER = ["mission", "definition", "audience", "voice"]
# 템플릿의 ## 절(차례대로) — SKILL.md 표의 "담는 것"과 같은 차례
SECTIONS = {
    "mission": ["미션", "고객", "해결할 문제", "서비스의 약속", "확장 원칙", "비전"],
    "definition": ["이름과 기원", "가치", "성격", "어떻게 다른가", "만들고 싶은 경험", "브랜드 말과 설정"],
    "audience": ["대상 고객", "경쟁 분석", "포지셔닝"],
    "voice": ["말투", "태그라인 후보"],
}
# 템플릿에서 "선택 절" 주석이 바로 앞에 붙는 절
OPTIONAL = {"mission": ["확장 원칙", "비전"]}
VERSION_LINE = "버전 {x.y.z} · {YYYY-MM-DD} · 작성: {포지션}"


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def frontmatter(text):
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return None
    out = {}
    for line in m.group(1).splitlines():
        key, _, value = line.partition(":")
        out[key.strip()] = value.strip()
    return out


def section(text, title):
    """'## 제목' 절의 본문(다음 '## ' 앞까지)."""
    m = re.search(r"^## %s\n(.*?)(?=^## |\Z)" % re.escape(title), text, re.S | re.M)
    return m.group(1) if m else ""


def headings(text):
    return [l[3:].strip() for l in text.splitlines() if l.startswith("## ")]


def table_rows(text):
    """SKILL.md "단계와 문서" 표의 줄 → {단계: (문서, 담는 것)}."""
    rows = {}
    for line in section(text, "단계와 문서").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 3 and cells[0].startswith("`"):
            rows[cells[0].strip("`")] = (cells[1], cells[2])
    return rows


class FilesTest(unittest.TestCase):
    def test_plugin_files(self):
        for rel in (".claude-plugin/plugin.json", "README.md", "AGENTS.md", "CLAUDE.md", ".agents/decisions.md",
                    "src/skills/foundation-job/SKILL.md"):
            self.assertTrue(os.path.isfile(os.path.join(PLUGIN_DIR, rel)), rel)

    def test_manifest(self):
        data = json.loads(read(os.path.join(PLUGIN_DIR, ".claude-plugin", "plugin.json")))
        self.assertEqual(data["name"], "branding-tools")
        self.assertEqual(data["skills"], "./src/skills")
        self.assertNotIn("hooks", data)
        self.assertRegex(data["version"], r"^\d+\.\d+\.\d+$")

    def test_two_skills(self):
        self.assertEqual(sorted(os.listdir(os.path.join(PLUGIN_DIR, "src", "skills"))), ["brand-design-brief", "foundation-job"])

    def test_no_code_or_hooks(self):
        """스킬 문서와 단계 글뿐 — 패키지·훅·조절 값이 없다."""
        for rel in ("src/scripts", "src/hooks", "src/rules", "src/presets", "src/.env.example"):
            self.assertFalse(os.path.exists(os.path.join(PLUGIN_DIR, rel)), rel)

    def test_each_step_has_guide_and_template(self):
        self.assertEqual(sorted(os.listdir(STEPS_DIR)), sorted(list(STEPS) + ["brand-design-brief"]))  # 브리프는 template.md 만(brand_design_brief 시험)
        for step in STEPS:
            self.assertEqual(sorted(os.listdir(os.path.join(STEPS_DIR, step))), ["guide.md", "template.md"], step)


class SkillPathsTest(unittest.TestCase):
    def setUp(self):
        self.text = read(SKILL)

    def test_relative_paths_resolve(self):
        """SKILL.md 의 `../…` 경로는 스킬 폴더 기준으로 닿는다(<단계>는 단계마다 풀어서)."""
        paths = set(re.findall(r"`(\.\./[^`]+)`", self.text))
        self.assertIn("../../steps/<단계>/guide.md", paths)
        self.assertIn("../../steps/<단계>/template.md", paths)
        for path in paths:
            for step in (STEPS if "<단계>" in path else [None]):
                rel = path.replace("<단계>", step) if step else path
                full = os.path.normpath(os.path.join(SKILL_DIR, rel))
                self.assertTrue(os.path.exists(full), "%s → %s" % (path, full))
                self.assertTrue(full.startswith(os.path.join(PLUGIN_DIR, "src") + os.sep), full)

    def test_named_folders_match_layout(self):
        """본문이 이름 대는 플러그인 안 자리(`src/…`)는 실제로 있다."""
        for rel in set(re.findall(r"`(src/[^`]+?)/?`", self.text)):
            for step in (STEPS if "<단계>" in rel else [None]):
                path = rel.replace("<단계>", step) if step else rel
                self.assertTrue(os.path.exists(os.path.join(PLUGIN_DIR, path)), rel)


class SkillContractTest(unittest.TestCase):
    def setUp(self):
        self.text = read(SKILL)
        self.front = frontmatter(self.text)

    def test_frontmatter(self):
        self.assertIsNotNone(self.front)
        self.assertEqual(self.front["name"], "foundation-job")
        self.assertTrue(self.front["description"])
        self.assertEqual(self.front["argument-hint"], '"[%s]"' % "|".join(ORDER))

    def test_table_lists_steps_and_documents(self):
        rows = table_rows(self.text)
        self.assertEqual(list(rows), ORDER)
        for step, (doc, title) in STEPS.items():
            self.assertEqual(rows[step][0], "`%s` %s" % (doc, title), step)

    def test_table_contents_follow_template_sections(self):
        """표의 "담는 것"은 템플릿 ## 절의 차례 그대로(첫 칸은 절 이름을 풀어 쓴 말일 수 있다)."""
        rows = table_rows(self.text)
        for step in ORDER:
            items = [s.strip() for s in rows[step][1].split("·")]
            self.assertEqual(len(items), len(SECTIONS[step]), step)
            for item, title in list(zip(items, SECTIONS[step]))[1:]:
                self.assertTrue(item.startswith(title), "%s: %s ↔ %s" % (step, item, title))

    def test_call_forms(self):
        body = section(self.text, "부르는 꼴")
        self.assertIn("**인자 없음**", body)
        self.assertIn("`%s`" % " → ".join(ORDER), body)
        self.assertIn("**단계 하나**", body)
        self.assertIn("확인하면 다음으로", body)

    def test_three_steps_at_start(self):
        body = section(self.text, "시작할 때")
        starts = re.findall(r"^(\d+)\. \*\*(.+?)\*\*", body, re.M)
        self.assertEqual(starts, [("1", "문서 자리를 정한다."), ("2", "있는 것을 읽는다."), ("3", "물을 목록을 보여 준다.")])
        self.assertIn("어디에 쓸지 묻는다", body)

    def test_empty_brand_from_scratch(self):
        body = section(self.text, "시작할 때")
        self.assertIn("빈 브랜드", body)
        self.assertIn("`mission`의 첫 칸부터", body)
        self.assertIn("새 문서", body)

    def test_one_question_at_a_time(self):
        body = section(self.text, "묻는 법")
        self.assertIn("**한 번에 하나씩**", body)
        self.assertIn("2~4개", body)
        self.assertIn("추론임을 밝힌다", body)
        self.assertIn("묻지도 정하지도 않는다", body)

    def test_version_rule(self):
        body = section(self.text, "쓰는 법")
        self.assertIn("`버전 x.y.z · YYYY-MM-DD · 작성: <포지션>`", body)
        self.assertIn("새 문서는 1.0.0", body)
        self.assertIn("문구 손질 패치, 절 내용 바뀜 마이너, 절 구조 바뀜 메이저", body)

    def test_version_rule_matches_template_line(self):
        """스킬 문서의 버전 줄과 템플릿의 버전 줄은 같은 꼴(템플릿은 칸을 {…}로)."""
        skill_line = re.search(r"`(버전 [^`]+)`", section(self.text, "쓰는 법")).group(1)
        self.assertEqual(VERSION_LINE.replace("{", "").replace("}", "").replace("포지션", "<포지션>"), skill_line)

    def test_write_rules(self):
        body = section(self.text, "쓰는 법")
        for phrase in ("`template.md` 꼴을 그대로", "`<!-- … -->` 안내 주석은 지운다", "선택 절은 통째로 뺀다",
                       "**정해진 사실만**", "확인을 받은 뒤 파일에 쓴다", "커밋은 사용자가 말할 때만"):
            self.assertIn(phrase, body)

    def test_end_of_step_check(self):
        body = section(self.text, "끝날 때")
        self.assertIn("**정본↔템플릿 대조 한 줄.**", body)
        self.assertIn("정본은 덮어쓰지 않는다", body)
        self.assertIn("`대조: 차이 없음`", body)
        self.assertRegex(body, r"`대조: \d+곳 — [^`]+`")
        self.assertIn("문서를 고칠지 템플릿을 고칠지 묻는다", body)

    def test_section_order(self):
        self.assertEqual(headings(self.text), ["단계와 문서", "부르는 꼴", "시작할 때", "묻는 법", "쓰는 법", "끝날 때"])


class TemplatesTest(unittest.TestCase):
    def test_head(self):
        for step, (_, title) in STEPS.items():
            text = read(os.path.join(STEPS_DIR, step, "template.md"))
            self.assertEqual(frontmatter(text), {"status": "확정"}, step)
            body = text.split("---\n", 2)[2].lstrip("\n").splitlines()
            self.assertEqual(body[0], "# " + title, step)
            self.assertEqual(body[2], VERSION_LINE, step)

    def test_sections(self):
        for step in ORDER:
            text = read(os.path.join(STEPS_DIR, step, "template.md"))
            self.assertEqual(headings(text), SECTIONS[step], step)

    def test_optional_sections_marked(self):
        for step in ORDER:
            text = read(os.path.join(STEPS_DIR, step, "template.md"))
            marked = re.findall(r"<!-- 선택 절[^>]*-->\n## (.+)", text)
            self.assertEqual(marked, OPTIONAL.get(step, []), step)

    def test_links_point_to_sibling_documents(self):
        """템플릿의 링크는 네 문서 가운데 다른 문서(또는 그 절)나 디자인 브리프 칸만 가리킨다."""
        docs = set(doc for doc, _ in STEPS.values())
        for step, (doc, _) in STEPS.items():
            text = read(os.path.join(STEPS_DIR, step, "template.md"))
            for target in re.findall(r"\]\(([^)]+)\)", text):
                if target == "<브리프 경로>":
                    continue
                name, _, anchor = target.partition("#")
                self.assertIn(name, docs - {doc}, "%s: %s" % (step, target))
                if anchor:
                    other = [s for s, (d, _) in STEPS.items() if d == name][0]
                    titles = headings(read(os.path.join(STEPS_DIR, other, "template.md")))
                    self.assertIn(anchor.replace("-", " "), titles, "%s: %s" % (step, target))


class GuidesTest(unittest.TestCase):
    def test_head_and_sections(self):
        for step, (_, title) in STEPS.items():
            text = read(os.path.join(STEPS_DIR, step, "guide.md"))
            self.assertEqual(text.splitlines()[0], "# %s — %s" % (step, title), step)
            self.assertEqual(headings(text), ["묻는 차례", "좋은 답"], step)
            numbers = re.findall(r"^(\d+)\. ", section(text, "묻는 차례"), re.M)
            self.assertEqual(numbers, [str(i) for i in range(1, len(numbers) + 1)], step)
            self.assertGreaterEqual(len(numbers), 2, step)


class PublicTextTest(unittest.TestCase):
    """공개판 — 스킬·단계 글에 날짜(지시 받은 날 흔적)와 여는 괄호 뒤 '사용자' 로 시작하는 지시 흔적이 없다. 이름은 공개 검사(deny)가 본다."""

    def test_no_order_traces(self):
        files = [SKILL] + [os.path.join(STEPS_DIR, s, n) for s in STEPS for n in ("guide.md", "template.md")]
        files.append(os.path.join(PLUGIN_DIR, "README.md"))
        for path in files:
            text = read(path)
            self.assertNotRegex(text, r"\b20\d\d-\d\d-\d\d\b", path)
            self.assertNotRegex(text, r"[(]사용자[ —:]", path)


if __name__ == "__main__":
    unittest.main()
