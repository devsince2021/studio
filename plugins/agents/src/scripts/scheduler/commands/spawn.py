"""spawn (run 과 같은 인자) — run 을 새 세션으로 떼어 띄우고 표준 출력에 {"pid": <run 의 pid>} 한 줄을 내고 끝.
인자는 띄우기 전에 검사한다(틀리면 띄우지 않고 종료 2)."""
import argparse
import json
import sys

from scheduler.libs import detach, job


def main(args):
    parser = argparse.ArgumentParser(prog="main.py spawn")
    job.add(parser)
    pid = detach.spawn(job.Job(parser.parse_args(args)))
    sys.stdout.write(json.dumps({"pid": pid}) + "\n")
    return 0
