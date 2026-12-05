"""watch {put,get,remove,end} [--pid <프로세스 번호>] [--every <초>] --folder <작업 경로 폴더> --exec-prefix <JSON 배열>
watch {note-get,note-put} --pid <프로세스 번호> [--note <JSON 객체>] --folder … --exec-prefix …
— 홈에 딸려 뒤에서 도는 프로세스 하나(pid·시작 시각·간격)를 맡아 두고(put), 그 pid 가 아직 그때 그 프로세스인지와 함께
읽고(get — alive), 지운다(remove — --pid 를 주면 그 pid 의 기록일 때만). end 는 그 프로세스가 아직 그때 그 프로세스면 SIGTERM 을
보낸다(기록은 그대로). 그 프로세스는 홈의 기기에서 돈다. note-put·note-get 은 그 프로세스가 다음 번으로 이어 갈 메모(JSON 객체 —
뜻은 모른다)를 적은 pid 와 함께 맡아 두고, 그 pid 로만 읽어 준다(다른 pid 면 found false)."""
import argparse
import json
import sys

from agent_home.libs import runner, watch


def main(args):
    parser = argparse.ArgumentParser(prog="main.py watch")
    parser.add_argument("action", choices=["put", "get", "remove", "end", "note-get", "note-put"])
    parser.add_argument("--pid", type=int, help="put·note-get·note-put: 그 프로세스 번호(꼭), remove: 이 pid 의 기록일 때만 지운다(선택)")
    parser.add_argument("--every", type=float, help="put: 그 프로세스가 도는 간격(초, 꼭 — 맡아 두기만 한다)")
    parser.add_argument("--note", help="note-put: 맡아 둘 메모(JSON 객체, 꼭)")
    parser.add_argument("--folder", required=True, help="홈을 둔 작업 경로 폴더(절대 경로)")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    opts = parser.parse_args(args)
    book = watch.Watch(opts.folder, runner.Runner(runner.parse(opts.exec_prefix)))
    if opts.action != "note-put" and opts.note is not None:
        parser.error("--note 는 note-put 에만 준다")
    if opts.action in ("note-get", "note-put"):
        if opts.pid is None or opts.every is not None:
            parser.error("%s 에는 --pid 가 있어야 하고 --every 는 주지 않는다" % opts.action)
        if opts.action == "note-get":
            result = book.note_get(opts.pid)
        else:
            if opts.note is None:
                parser.error("note-put 에는 --note 가 있어야 한다")
            try:
                note = json.loads(opts.note)
            except ValueError:
                parser.error("--note 는 JSON 객체다")
            result = book.note_put(opts.pid, note)
    elif opts.action == "put":
        if opts.pid is None or opts.every is None:
            parser.error("put 에는 --pid 와 --every 가 있어야 한다")
        result = book.put(opts.pid, opts.every)
    elif opts.action == "get":
        if opts.pid is not None or opts.every is not None:
            parser.error("get 에는 --pid·--every 를 주지 않는다")
        result = book.get()
    elif opts.action == "end":
        if opts.pid is not None or opts.every is not None:
            parser.error("end 에는 --pid·--every 를 주지 않는다")
        result = book.end()
    else:
        if opts.every is not None:
            parser.error("remove 에는 --every 를 주지 않는다")
        result = book.remove(opts.pid)
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
