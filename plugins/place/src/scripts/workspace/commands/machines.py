"""machines — 세팅에 적힌 기기들(적힌 차례)과 지금 기기에서 그 기기로 명령을 돌리는 실행 앞머리를 JSON 으로. 그 기기에 닿아 보지는
않는다(읽기만 — 닿는지·얼마나 바쁜지 재기는 부르는 쪽 몫).

답: {"current": <지금 기기>, "machines": [{"name", "local", "path", "exec", "exec_error"}…]} — exec 는 machines show <기기> 의 실행
앞머리(그 뒤에 셸 한 줄을 붙여 돌린다), 낼 수 없으면 null 과 까닭(exec_error)."""
import argparse
import json
import sys

from workspace.libs import packages


def main(args):
    argparse.ArgumentParser(prog="main.py machines").parse_args(args)
    here = packages.whoami()
    listed = []
    for name in packages.machines():
        conf = packages.machine(name)
        listed.append({"name": name, "local": name == here, "path": conf.get("path"), "exec": conf.get("exec"),
                       "exec_error": conf.get("exec_error")})
    sys.stdout.write(json.dumps({"current": here, "machines": listed}, ensure_ascii=False, indent=2) + "\n")
    return 0
