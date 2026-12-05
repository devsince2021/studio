"""run --every <초> --log <로그 파일> --look <JSON 배열> [--begin <JSON 배열>] [--end <JSON 배열>] [--cwd <폴더>] [--on-term <까닭>]
— 이 프로세스가 간격마다 --look 을 돌린다(끝날 때까지 돌아오지 않는다). 처음에 --begin, 끝날 때 --end 를 한 번씩. 꼴은 README.md."""
import argparse

from scheduler.libs import job, loop


def main(args):
    parser = argparse.ArgumentParser(prog="main.py run")
    job.add(parser)
    return loop.run(job.Job(parser.parse_args(args)))
