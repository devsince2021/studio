"""open — 코딩 흐름을 task 에서 연다(인자는 main.py 머리 주석). 결과 JSON 하나를 표준 출력으로."""
import json
import sys

from open_flow_from_task.libs import flow


def main(args):
    sys.stdout.write(json.dumps(flow.open_(args), ensure_ascii=False, indent=2) + "\n")
    return 0
