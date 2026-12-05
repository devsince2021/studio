"""look <이름> --machine <기기> --folder <작업 경로> --home <홈> --pid <살핌 pid> [--begin --every <초> | --end <까닭>]
— 살핌 프로세스(scheduler)가 부르는 한 번 보기. 사람이 부르는 명령이 아니다. 처음 한 번(--begin: 살핌 기록에 자기를 적고 겹쳤는지
보기), 간격마다(아무것도 없이: 자기 에이전트 하나에 확인 창 알림·rotate 와 같은 일), 끝날 때(--end: 제 기록을 지우기).
--pid 는 scheduler 의 pid(살핌 기록에 적히는 것). 늘 종료 0, 표준 출력은 scheduler 의 답 꼴 {"end": null | "<까닭>", "lines": […]}
— 멈춤(Stop)도 끝이 아니라 로그 줄로(한 번의 실패로는 끝나지 않는다)."""
import argparse
import json
import sys

from agent.libs import look


def main(args):
    parser = argparse.ArgumentParser(prog="main.py look")
    parser.add_argument("name")
    parser.add_argument("--machine", required=True, help="그 에이전트의 기기(살핌은 그 기기에서 돈다)")
    parser.add_argument("--folder", required=True, help="그 에이전트의 작업 경로(메모를 읽고 쓰는 자리)")
    parser.add_argument("--home", required=True, help="그 에이전트의 홈(없어졌으면 끝)")
    parser.add_argument("--pid", type=int, required=True, help="살핌 프로세스(scheduler)의 pid")
    parser.add_argument("--begin", action="store_true", help="처음 한 번")
    parser.add_argument("--every", type=float, help="--begin: 살핌 간격(초 — 기록에 적고 첫 줄에 쓴다)")
    parser.add_argument("--end", help="끝날 때 한 번 — 끝낸 까닭")
    opts = parser.parse_args(args)
    if opts.begin and (opts.every is None or opts.end is not None):
        parser.error("--begin 에는 --every 가 있어야 하고 --end 는 주지 않는다")
    if not opts.begin and opts.every is not None:
        parser.error("--every 는 --begin 에만 준다")
    job = {"name": opts.name, "machine": opts.machine, "folder": opts.folder, "home": opts.home}
    if opts.begin:
        got = look.begin(job, opts.pid, opts.every)
    elif opts.end is not None:
        got = look.end(job, opts.pid, opts.end)
    else:
        got = look.once(job, opts.pid)
    sys.stdout.write(json.dumps(got, ensure_ascii=False) + "\n")
    return 0
