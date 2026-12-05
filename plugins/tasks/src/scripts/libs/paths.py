"""이 플러그인의 자리 — 규칙 파일이 놓인 `src/rules/`. 패키지를 모른다."""
import os

SRC = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # plugins/tasks/src
RULES_DIR = os.path.join(SRC, "rules")
