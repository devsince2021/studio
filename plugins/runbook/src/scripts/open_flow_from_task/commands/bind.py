"""bind — 이미 열린 흐름을 있는 task 에 묶는다(인자는 main.py 머리 주석). 결과 JSON 하나를 표준 출력으로."""
import json
import sys

from open_flow_from_task.libs import bind


def main(args):
    sys.stdout.write(json.dumps(bind.bind_(args), ensure_ascii=False, indent=2) + "\n")
    return 0
