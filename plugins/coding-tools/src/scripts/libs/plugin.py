"""이 플러그인의 판 — .claude-plugin/plugin.json 의 version 읽기(패키지를 모른다)."""
import json
import os

from libs import paths

PLUGIN_JSON = os.path.join(paths.PLUGIN, ".claude-plugin", "plugin.json")


def version(path=None):
    """plugin.json 의 version 글. 못 읽으면 None(꼴은 부르는 쪽이 본다)."""
    try:
        with open(path or PLUGIN_JSON, encoding="utf-8") as f:
            return json.load(f).get("version")
    except (OSError, ValueError, AttributeError):
        return None
