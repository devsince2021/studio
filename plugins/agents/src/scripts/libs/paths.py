"""이 플러그인의 자리 — 기본값 src/presets/·규칙 src/rules/·조절 값 src/.env.*. 패키지를 모른다."""
import os

SRC = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # plugins/agents/src
PRESETS_DIR = os.path.join(SRC, "presets")
RULES_DIR = os.path.join(SRC, "rules")
