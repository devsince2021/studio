#!/usr/bin/env python3
"""agent-home 입구: 명령 이름을 받아 commands/ 의 해당 명령으로 넘긴다.

    main.py open  --folder <작업 경로 폴더> --exec-prefix <JSON 배열> [--studio-local | --marketplace-dir <그 기기의 모음 폴더>]
    main.py show  --folder <작업 경로 폴더> --exec-prefix <JSON 배열>
    main.py close --folder <작업 경로 폴더> --exec-prefix <JSON 배열>
    main.py meta  [--id <세션 id>] --folder <작업 경로 폴더> --exec-prefix <JSON 배열>
    main.py live  --home <Claude 홈> --name <세션 이름> [--cwd <폴더>] --exec-prefix <JSON 배열>   (아무 홈에서 그 이름으로 살아 있는 세션들)
    main.py state    get [--id <세션 id>] --folder … --exec-prefix …
    main.py state    {put,remove} --id <세션 id> [--state <starting|stopping> [--pid <pid> [--pid-exec-prefix <JSON 배열>]]]
                     --folder … --exec-prefix …
    main.py terminal {put,get,remove} --id <세션 id> [--terminal <프리셋> --handle <손잡이>] --folder … --exec-prefix …
    main.py token    {put,get,remove} --id <세션 id> [--name <토큰 이름>] --folder … --exec-prefix …
    main.py result   {put,get,remove} --id <세션 id> [--what <일> --outcome <done|failed|cancelled> [--detail <한 줄>]]
                     --folder … --exec-prefix …
    main.py records  --folder <작업 경로 폴더> --exec-prefix <JSON 배열>
    main.py transcript --id <세션 id> --folder … --exec-prefix …    (그 세션의 대화 기록이 있는가)
    main.py open-tool  --id <세션 id> --folder … --exec-prefix …    (대화 기록 끝의 답 없는 도구 부름 — 확인 창이 무슨 도구 때문인지)
    main.py work       --id <세션 id> --folder … --exec-prefix …    (그 세션 안에서 아직 도는 일 — 백그라운드 셸·끝나지 않은 하위 에이전트)
    main.py alert    {put,get,remove} --id <세션 id> [--kind <종류>] [--since <글> --count <수>] --folder … --exec-prefix …
                     (알린 것의 기록 — 같은 일을 몇 번, 마지막 알린 때)
    main.py watch    {put,get,remove,end} [--pid <pid>] [--every <초>] --folder … --exec-prefix …
                     (홈에 딸려 뒤에서 도는 프로세스 하나 — pid·시작 시각·간격, 살았는지, end 는 그 프로세스에 SIGTERM)
    main.py watch    {note-get,note-put} --pid <pid> [--note <JSON 객체>] --folder … --exec-prefix …
                     (그 프로세스가 다음 번으로 이어 갈 메모 — 적은 pid 로만 읽힌다)
    main.py env      {get,put} [--pair <이름=값>]… --folder … --exec-prefix …   (에이전트에 늘 더할 환경 — 맡아 두기만, 0600)
    main.py anchor   {get,put,remove} [--path <절대 경로>] --folder … --exec-prefix …   (탭을 걸 자리 하나 — 맡아 두기만, 0600)
    main.py tabs-left {get,add,remove} [--terminal <프리셋> --handle <손잡이> [--tab-id <탭 id>]] --folder … --exec-prefix …
                     (못 닫은 탭들 — 맡아 두기만, 0600)
    main.py copy     --folder <옛> --exec-prefix … --to-folder <새> --to-exec-prefix …   (대화 기록·이어 쓰는 기록·환경을 새 홈으로 옮겨 담기)
    main.py prints   --folder … --exec-prefix … [--id <세션 id> --bytes <수>]           (오래 남는 것의 지문, 한 대화 기록의 앞부분 지문)
    main.py backup   {put,show,take,drop} --folder … --exec-prefix … [--note <JSON>] [--from-folder <폴더>]   (홈 백업 — 기기에 폴더마다 최신 하나)
    main.py model                                                    (홈 settings 의 model 값)
    main.py marketplace show                                         (지금 기기의 studio 모음 꼭대기와 폴더 이름)
    main.py marketplace put  --dir <그 기기의 모음 폴더> --exec-prefix <JSON 배열>    (없을 때만 모음 내용을 보내 둔다 — 홈 없이)
    main.py marketplace drop --dir <그 기기의 모음 폴더> --exec-prefix <JSON 배열>   (open 이 보낸 모음 폴더 치우기)
    main.py fill  --folder … --exec-prefix …     (있는 홈에 홈 설정 프리셋의 빠진 칸만 더한다 — 있는 칸은 덮지 않음, 고치기 전 백업)
    main.py claude-json --folder … --exec-prefix … [--check]   (있는 홈 .claude.json 에 프리셋 칸의 빠진 꼭대기 열쇠만 — 띄우기 직전)
    main.py fence --folder … --exec-prefix … [--area <자리>]… [--tool Read|Edit]… [--drop-root-guides] [--check]
                  (영역 울타리 — 영역 밖을 홈 settings 의 permissions.deny·claudeMdExcludes 로 막는다, 우리 칸만 갈고 사람 칸은 둔다)
    main.py talks --folder … --exec-prefix … [--cwd <하위 폴더>]   (이 작업 경로(또는 그 하위 폴더)의 대화 기록들 — 새것부터)
    main.py config {example,skeleton,check}                          (세팅 파일의 이 패키지 칸 안내 — skeleton: 값 없는 빈 뼈대)

--folder 를 받는 명령(open·close·backup·copy 빼고)에는 --home <홈> 을 더 줄 수 있다 — 그 작업 경로의 홈을 기본 자리
(<폴더>/.agents/home/claude) 대신 이 자리로 본다(손으로 둔 홈을 그대로 쓰는 에이전트). live 의 --home 은 제 뜻 그대로.

다른 패키지를 부르지 않는다. 폴더와 실행 앞머리는 부르는 쪽이 건넨다.
open 은 커밋 이름·메일을 스튜디오 세팅 파일(agents.agent-home.git)에서 읽어 홈 settings.json 의 env 에 넣는다.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.dirname(HERE)  # src/scripts — 플러그인 공용 libs 와 이 패키지를 이름으로 찾는다
# 이 폴더는 import 길에서 뺀다 — 이 폴더 안 libs·commands 가 공용 libs 를 가리지 않게
sys.path[:] = [p for p in sys.path if os.path.realpath(p or os.curdir) != os.path.realpath(HERE)]
sys.path.insert(0, SCRIPTS)

from agent_home.libs import home  # noqa: E402
from libs.errors import Stop  # noqa: E402

COMMANDS = ("open", "show", "close", "meta", "live", "state", "terminal", "token", "result", "records", "transcript",
            "open-tool", "work", "alert", "watch", "env", "anchor", "tabs-left", "copy", "prints", "backup", "model", "marketplace",
            "fill", "claude-json", "fence", "talks", "config")


def command(name):
    """그 명령의 main — 부를 명령 하나만 불러온다(입구를 부를 때마다 모든 명령을 불러오지 않게)."""
    if name == "open":
        from agent_home.commands import open as module
    elif name == "show":
        from agent_home.commands import show as module
    elif name == "close":
        from agent_home.commands import close as module
    elif name == "meta":
        from agent_home.commands import meta as module
    elif name == "live":
        from agent_home.commands import live as module
    elif name == "state":
        from agent_home.commands import state as module
    elif name == "terminal":
        from agent_home.commands import terminal as module
    elif name == "token":
        from agent_home.commands import token as module
    elif name == "result":
        from agent_home.commands import result as module
    elif name == "records":
        from agent_home.commands import records as module
    elif name == "transcript":
        from agent_home.commands import transcript as module
    elif name == "open-tool":
        from agent_home.commands import open_tool as module
    elif name == "work":
        from agent_home.commands import work as module
    elif name == "alert":
        from agent_home.commands import alert as module
    elif name == "watch":
        from agent_home.commands import watch as module
    elif name == "env":
        from agent_home.commands import env as module
    elif name == "anchor":
        from agent_home.commands import anchor as module
    elif name == "tabs-left":
        from agent_home.commands import tabs_left as module
    elif name == "copy":
        from agent_home.commands import copy as module
    elif name == "prints":
        from agent_home.commands import prints as module
    elif name == "backup":
        from agent_home.commands import backup as module
    elif name == "model":
        from agent_home.commands import model as module
    elif name == "marketplace":
        from agent_home.commands import marketplace as module
    elif name == "fill":
        from agent_home.commands import fill as module
    elif name == "claude-json":
        from agent_home.commands import claude_json as module
    elif name == "fence":
        from agent_home.commands import fence as module
    elif name == "talks":
        from agent_home.commands import talks as module
    elif name == "config":
        from agent_home.commands import config as module
    return module.main


def main(argv):
    if not argv or argv[0] not in COMMANDS:
        sys.stderr.write("쓰는 법: main.py {%s} …\n" % ",".join(COMMANDS))
        return 2
    try:
        args = argv[1:] if argv[0] == "live" else home.pin(argv[0], argv[1:])
        return command(argv[0])(args)
    except Stop as stop:
        sys.stderr.write("agent-home: %s\n" % stop)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
