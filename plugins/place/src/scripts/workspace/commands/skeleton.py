"""skeleton — place 의 세팅 칸 빈 뼈대: machines·project 가 각자 내는 자기 칸의 뼈대(config skeleton)를 모아 하나로.

칸 자리만 있고 값(기기·저장소)은 없다. 세팅 파일을 읽지 않는다. 세팅 파일이 없을 때 뼈대를 만드는 쪽(agents 의 `agent adopt`)이
place 의 칸을 알지 않고 받으려고 부른다 — 칸의 꼴은 그 칸의 패키지만 안다.
"""
import argparse
import json
import sys

from workspace.libs import packages


def _merge(into, value):
    for key, item in value.items():
        if isinstance(item, dict) and isinstance(into.get(key), dict):
            _merge(into[key], item)
        else:
            into[key] = item
    return into


def main(args):
    argparse.ArgumentParser(prog="main.py skeleton").parse_args(args)
    whole = {}
    for package in ("machines", "project"):
        _merge(whole, json.loads(packages.skeleton(package)))
    sys.stdout.write(json.dumps(whole, ensure_ascii=False, indent=2) + "\n")
    return 0
