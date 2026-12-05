"""이 플러그인의 자리 — 꼭대기·기본값 src/presets/·규칙 src/rules/·조절 값 src/.env.*. 패키지를 모른다."""
import os

SRC = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # plugins/coding-tools/src
PLUGIN = os.path.dirname(SRC)  # plugins/coding-tools — .claude-plugin/plugin.json 이 있는 자리
PRESETS_DIR = os.path.join(SRC, "presets")
RULES_DIR = os.path.join(SRC, "rules")
