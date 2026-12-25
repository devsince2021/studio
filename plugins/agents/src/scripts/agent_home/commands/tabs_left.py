"""tabs-left {get,add,remove} [--terminal <프리셋 이름> --handle <손잡이> [--tab-id <탭 id>]] --folder <작업 경로 폴더>
--exec-prefix <JSON 배열> — 못 닫은 탭들(<홈>/records/tabs-left.json, 0600)을 읽고(get) 더하고(add) 뺀다(remove). 맡아 두기만 한다."""
import argparse
import json
import sys

from agent_home.libs import runner, tabs_left


def main(args):
    parser = argparse.ArgumentParser(prog="main.py tabs-left")
    parser.add_argument("action", choices=["get", "add", "remove"])
    parser.add_argument("--terminal", help="add·remove: 터미널 프리셋 이름")
    parser.add_argument("--handle", help="add·remove: 터미널 손잡이")
    parser.add_argument("--tab-id", help="add: 터미널이 되살아나도 그대로인 탭 id(있으면)")
    parser.add_argument("--folder", required=True, help="홈을 둔 작업 경로 폴더(절대 경로)")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    opts = parser.parse_args(args)
    if (opts.action != "get") != (opts.terminal is not None and opts.handle is not None):
        parser.error("--terminal·--handle 은 add·remove 에만, 거기에는 둘 다 준다")
    book = tabs_left.TabsLeft(opts.folder, runner.Runner(runner.parse(opts.exec_prefix)))
    if opts.action == "get":
        tabs = book.get()
    elif opts.action == "add":
        tabs = book.add(opts.terminal, opts.handle, opts.tab_id)
    else:
        tabs = book.remove(opts.terminal, opts.handle)
    sys.stdout.write(json.dumps({"home": book.home, "tabs": tabs}, ensure_ascii=False, indent=2) + "\n")
    return 0
