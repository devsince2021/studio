"""show — 세팅 파일의 저장소 설정(place.project)을 JSON 으로 그대로."""
import json
import sys

from project.libs.config import load


def main(args):
    sys.stdout.write(json.dumps(load(), ensure_ascii=False, indent=2) + "\n")
    return 0
