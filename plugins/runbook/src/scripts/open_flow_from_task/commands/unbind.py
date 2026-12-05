"""unbind — task 에 묶인 흐름을 푼다(인자는 main.py 머리 주석). 결과 JSON 하나를 표준 출력으로."""
import json
import sys

from open_flow_from_task.libs import bind


def main(args):
    sys.stdout.write(json.dumps(bind.unbind_(args), ensure_ascii=False, indent=2) + "\n")
    return 0
