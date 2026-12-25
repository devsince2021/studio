이 패키지는 `agent`가 부르는 안쪽 부품이다. 에이전트가 직접 부르지 않는다.

# agent-home

설정은 `presets/agent-home.json`(홈에 넣을 값 — 커밋해도 되는 것)과 `rules/status-map.json`(상태 규칙: 등록 파일의 status → Claude의 상태 이름, 우리의 상태와 합치는 표), 그리고 커밋 이름·메일과 홈 env 에 더할 환경 변수는 스튜디오 세팅 파일(`<본 저장소>/.claude/studio.local.json`)의 `agents.agent-home` 칸의 `git`·`env`(이 칸만 읽는다, `open`과 `fill`이 읽는다). **다른 패키지를 부르지 않는다.** 작업 경로 폴더와 실행 앞머리는 부르는 쪽이 건넨다.

부르는 꼴 — 저장소에서 바로 부를 때. 다른 패키지(`agent`)는 같은 플러그인 안의 `src/scripts/agent_home/main.py`로 찾아 부른다(플러그인으로 설치해도 자리는 `${CLAUDE_PLUGIN_ROOT}/src/scripts/agent_home/main.py`로 같다):

```
python3 plugins/agents/src/scripts/agent_home/main.py <명령> --folder <작업 경로 폴더> --exec-prefix <JSON 배열>
```

## 입력 (모든 명령에 공통)

| 인자 | 뜻 |
|---|---|
| `--folder` | 홈을 둘 작업 경로 폴더(절대 경로). 홈은 `<폴더>/.agents/home/claude`(`live`만 이것 대신 `--home`으로 아무 Claude 홈을 받는다) |
| `--home` (골라서) | `--folder`를 받는 명령에 더 주면 그 작업 경로의 홈을 기본 자리 대신 이 자리(절대 경로)로 본다 — 손으로 둔 홈을 그대로 쓰는 에이전트(agent `adopt`). 입구가 명령으로 넘기기 전에 빼내 `--folder`에 묶는다. **`open`·`close`·`backup`·`copy`에는 받지 않는다**(손으로 둔 홈을 만들거나 치우거나 옮기지 않는다). `live`의 `--home`은 제 뜻 그대로 |
| `--exec-prefix` | 그 폴더가 있는 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열). **앞머리 argv 뒤에 셸 한 줄을 붙여 실행하면 그 기기에서 그 한 줄이 돈다.** 이 기기면 `["sh","-c"]`, 다른 기기면 ssh argv 같은 것. 한 줄은 `shlex.quote`로 감싼 낱말만으로 짠다 |

## 설정 (`presets/agent-home.json`)

| 열쇠 | 뜻 |
|---|---|
| `claude` | 그 기기에서 부를 Claude 명령 |
| `marketplaces` | 플러그인 전에 더할 모음(`claude plugin marketplace add`에 넘기는 값) |
| `plugins` | 깔 플러그인(`claude plugin install`에 넘기는 값) |
| `.claude.json` | 홈의 `.claude.json`에 넣을 값(온보딩 끝 표시) |
| `settings.json` | 홈의 `settings.json`에 넣을 값. `crossSessionInbound: "accept"` — 권한 건너뛰기로 뜬 세션이 다른 세션(소켓)의 메시지를 붙잡아 두지 않고 받는다. `permissions.defaultMode: "bypassPermissions"` — 띄우는 플래그와 같은 모드를 홈에도 둔다(플래그 없이 뜬 세션도 같은 모드, 허락·막기 목록은 두지 않는다). `fill`은 이미 다른 `defaultMode`나 `disableBypassPermissionsMode`가 있으면 덮지 않고 `notices`에 알린다. `env`는 비어 있고 `open`이 세팅의 `env`와 커밋 이름·메일을 넣는다 |

세팅 파일 칸 `agents.agent-home`:

| 열쇠 | 뜻 |
|---|---|
| `git.name` | 홈 `settings.json`의 `env.GIT_AUTHOR_NAME`·`GIT_COMMITTER_NAME` |
| `git.email` | 홈 `settings.json`의 `env.GIT_AUTHOR_EMAIL`·`GIT_COMMITTER_EMAIL` |
| `env` | 골라서 — 홈 `settings.json`의 `env`에 그대로 더할 `{이름: 글 값}`(이름은 영문·숫자·`_`, 숫자로 시작하지 않음). 커밋 이름·메일 열쇠(`GIT_AUTHOR_…`·`GIT_COMMITTER_…`)는 거절 — `git` 칸에 둔다. 틀리면 `open`·`fill`이 아무것도 하기 전에 멈춘다 |

예시와 검사는 `config example`·`config check`(값은 내지 않고 `git`은 있음·없음만, `env`는 이름 목록만, `src/skills/settings/SKILL.md`). `config skeleton`은 이 칸의 빈 뼈대(`git`의 `name`·`email`이 null, `env`는 빈 객체 — 세팅 파일을 읽지 않는다, `agent adopt`가 세팅 파일이 없을 때 쓴다).

## 명령

### `open`

홈을 **새로** 갖춘다. 이미 있으면 멈춘다. 차례대로 한다.

1. 폴더 만들기.
2. 무시 목록: 저장소의 공용 `info/exclude`(`git rev-parse --git-common-dir`, 워크트리들이 함께 쓴다)에 `/.agents/home/` 한 줄 — 작업 경로 뿌리의 홈만 무시하고, 하위 경로의 `.agents/home/`(커밋되는 폴더일 수 있다)은 무시하지 않는다. 이미 있으면 그대로, 다른 줄(옛 `.agents/home/` 포함)은 건드리지 않는다. `.gitignore`는 건드리지 않는다.
3. `.claude.json`: 설정의 값에 폴더 신뢰 `projects["<폴더>"].hasTrustDialogAccepted = true`를 더해 쓴다.
4. `settings.json`: 설정의 값에 세팅의 `env`와 커밋 이름·메일을 `env`로 더해 쓴다. 세팅 파일·칸이 없거나 이름·메일이 비었거나 `env`가 틀렸으면 1보다 먼저 멈춘다(아무것도 만들지 않는다).
5. 모음과 플러그인: `env CLAUDE_CONFIG_DIR=<홈> <claude> plugin marketplace add <모음>`, 그다음 `… plugin install <플러그인>`.
6. studio 모음(`--studio-local`일 때만): 모음 꼭대기 — 모음 목록 `.claude-plugin/marketplace.json`이 있는 폴더 — 를 **지금 기기의 이 파일 자리에서 찾아**(차례: ① 환경 변수 `AGENTS_AGENT_HOME_MARKETPLACE_DIR` ② 저장소·모음 폴더에서 돌 때 — 이 패키지가 든 플러그인(agents) 꼭대기의 두 단계 위에 목록이 있으면 그것(디렉터리 소스로 설치해 쓰면 스킬이 모음 폴더를 부르므로 보통 이것) ③ 설치 사본 자리에서 불렸을 때 — 자기 자리가 `<Claude 홈>/plugins/cache/<모음>/<플러그인>/<판>/…` 꼴이면 그 `<Claude 홈>/plugins/known_marketplaces.json`에서 `<모음>`의 `source.path`(`source.source`가 `directory`일 때만)) `… plugin marketplace add <그 폴더>`, 그다음 목록의 플러그인 전부를 `… plugin install <플러그인>@<목록의 모음 이름>`(user 범위, 그 홈에만). 모음 이름·플러그인 이름은 목록에서 읽는다(코드에 박지 않는다). 로컬 폴더를 `marketplace add`하므로 studio 모음은 **디렉터리 소스로 등록된다** — 그 홈의 세션은 스킬·훅·명령을 모음 폴더에서 바로 읽는다(홈 안 `plugins/cache/` 사본은 판 기록용, 루트 `.agents/rules/architecture.md` "설치와 반영"). `--studio-local`이 없으면(다른 기기에 여는 홈 — 같은 기기인지는 부르는 쪽이 건넨다) 또는 꼭대기·목록을 못 찾거나 못 읽으면 건너뛰고 결과 `studio`에 까닭(본 자리마다)을 적는다 — 홈 열기는 실패시키지 않는다. 시험은 꼭대기를 환경 변수 `AGENTS_AGENT_HOME_MARKETPLACE_DIR`로 바꾼다(시험이 그때그때 넣는 값).
7. 다른 자리의 studio 모음(`--marketplace-dir <그 기기의 모음 폴더>`일 때만, `--studio-local`과 함께 줄 수 없다): 폴더는 부르는 쪽이 정한다(절대 경로). 그 폴더에 모음 목록(`.claude-plugin/marketplace.json`)이 있으면 **그것으로** 깐다(목록은 그 기기에서 읽는다, 보내지 않는다). 그 폴더가 없으면 위 6의 차례로 찾은 지금 기기의 모음 꼭대기의 **지금 내용만**(이력 없이 — 꼭대기가 git 저장소면 git이 아는 파일: 추적하는 것과 무시하지 않는 새 파일, 아니면 폴더 전체에서 `.git`·`__pycache__`·`.venv`를 뺀 것) tar 로 실행 앞머리의 표준 입력에 흘려 그 폴더로 보낸다 — 같은 부모 폴더의 임시 폴더(0700)에 다 풀린 뒤 그 이름으로 옮긴다(단계 이름 `모음 보내기 <폴더>`). 보낸 사본의 꼭대기에는 표시 파일 `.studio-sent.json`(`{"version": {"plugins": {<플러그인>: <plugin.json 의 version 또는 null>}, "commit": <보낸 쪽 git 머리 또는 null>}, "sent_at"}`)을 더한다 — 우리가 보낸 사본인지 가리는 표지(보낼 내용에서는 늘 뺀다). 그다음 `… plugin marketplace add <그 폴더>`와 목록의 플러그인 전부. 보낸 사본은 git 저장소가 아니다 — `claude plugin marketplace add`는 로컬 경로를 받고 git을 요구하지 않는다(도움말 "Add a marketplace from a URL, path, or GitHub repo"). 그 폴더에 모음 목록이 아닌 것이 있거나 지금 기기의 꼭대기를 못 찾으면 건너뛰고 `studio`에 까닭(덮지 않는다). 보낸 뒤 뒤 단계가 실패하면 **보낸 폴더는 치우고**(아래 `marketplace drop`과 같은 판정) 홈은 남긴 채 멈춘다("보낸 모음 폴더는 치웠다: …").

결과: `{"folder", "home", "done": [된 것…], "studio": {"marketplace", "plugins": [<플러그인>@<모음>…]}(`--marketplace-dir`이면 `"dir"`·`"sent"`(이번에 보냈는가)도) | "건너뜀 — <까닭>"}`. 인증과 Claude 띄우기는 하지 않는다.

### `show`

결과: `{"folder", "home", "records", "exists"}`. `records`는 홈 아래 기록 자리(`<홈>/records`) — 이 패키지의 세션 기록·살핌 기록·환경이 드는 폴더이고, 다른 패키지에 **자리만 빌려준다**(부르는 쪽이 받아 그 패키지에 건넨다 — 지금은 `hierarchy`의 부모 기록). 빌려 쓴 쪽의 파일은 열지 않고, `copy`·`backup take`가 홈의 오래 남는 것으로 파일째 옮긴다.

### `model` (`--folder`·`--exec-prefix` 없음)

홈에 넣을 settings의 `model` 값(`presets/agent-home.json`의 `settings.json.model`, 지금 `opus`)을 `{"model", "file"}`로 돌려준다. 띄우는 쪽(`agent`)이 실행 줄의 `--model`로 박는 데 쓴다. 값이 없거나 비었으면 멈춘다. fable 거절 같은 판정은 하지 않는다(부르는 쪽 몫).

### `marketplace show` · `marketplace put --dir <폴더> --exec-prefix <JSON 배열>` · `marketplace drop --dir <폴더> --exec-prefix <JSON 배열>`

- `show`(`--folder`·`--exec-prefix` 없음): 지금 기기의 studio 모음 꼭대기(`open` 6의 차례로 찾은 것)를 `{"source", "name"(그 폴더 이름), "reason"}`으로 — 못 찾거나 그 꼭대기에 모음 목록이 없으면 `source`·`name`이 null이고 `reason`에 본 자리. 부르는 쪽이 다른 자리의 모음 폴더(`--marketplace-dir`)를 정할 때 쓴다.
- `put`: 그 기기의 그 폴더에 studio 모음을 **보내 두기만** 한다 — `open --marketplace-dir`의 모음 단계와 같은 코드(`studio_at`·`send`): 없으면 지금 기기의 모음 내용(이력 없이)을 보낸다(`sent: true`). 모음 목록이 있으면(`sent: false`) — **우리가 보낸 사본일 때만**(`.git`이 없고 표시 파일이 있음) 표시의 판을 지금 기기의 모음 판(플러그인 `plugin.json`들의 version과 git 머리 커밋 — 지금 기기의 꼭대기가 git 저장소가 아니고 표시가 있으면 그 표시의 판)과 견줘 다르면 다시 보내 바꿔 끼운다(`refreshed: true` — 같은 부모 폴더의 임시 폴더에 다 푼 뒤 옛 폴더를 옆 이름으로 비키고 새 폴더를 그 자리로, 그다음 옛 폴더를 지운다. 옮기다 실패하면 옛 폴더를 되돌린다). 같으면 그대로. 우리가 보낸 사본이 아니면(표시 없음·git 저장소 — 사람이 둔 것, 개발 작업본) 손대지 않고 `notices`에 "그 기기의 모음(<자리>)은 우리가 보낸 사본이 아니라 그대로 쓴다 — 판이 다를 수 있다". 바꿔 끼우는 사이 아주 잠깐 그 자리가 비는 것은 막지 못한다(디렉터리 둘을 한 번에 맞바꾸는 이식 가능한 셸 명령이 없다). 홈을 만들지 않고 플러그인을 깔지 않는다(홈에 깔기와 분리). 모음 목록이 아닌 것이 있거나 보낼 모음 꼭대기를 못 찾으면 멈춘다("모음을 두지 못했다 — 건너뜀 — …"). 결과 `{"dir", "marketplace", "plugins", "sent", "refreshed", "notices"}`. agent `reach`가 다른 기기를 준비하며 부른다(긱은 리드가 관리하므로 리드의 판으로 돈다). `open --marketplace-dir`(agent `start`의 물려주기)은 바꿔 끼우지 않는다 — 처음 한 번 보내고(표시 파일만 남긴다) 그 뒤 자식은 독립.
- `drop`: `open --marketplace-dir`가 보낸 모음 폴더를 그 기기에서 치운다(`rm -r`, 강제 없이). 모음 목록이 있고 `.git`이 없는(보낸 사본인) 폴더만 — 아니면 멈춘다("모음 폴더가 아니다"·"git 저장소라 지우지 않는다"). 결과 `{"dir", "removed": true}`. 부르는 쪽이 하던 일이 실패해 이번에 보낸 것만 치울 때 쓴다.

### `close`

홈을 치운다. 차례대로 한다.

1. 그 홈으로 살아 있는 Claude가 있으면 멈춘다(떠 있는 것의 살림은 지우지 않는다) — 이 폴더의 것이든, **같은 홈을 다른 폴더에서 쓰는 것**이든("이 홈을 쓰는 다른 Claude 가 살아 있다: <cwd>(pid …)").
2. 홈(`<폴더>/.agents/home/claude`)을 지우고, 비게 된 `.agents/home`·`.agents`는 `rmdir`로 걷는다(비지 않았으면 둔다).
3. 무시 목록의 `/.agents/home/` 줄은 **그 저장소에 남은 홈이 더 없을 때만** 지운다 — `git worktree list`의 다른 작업 경로(뿌리 저장소 포함)에 `.agents/home`이 하나라도 있으면 둔다. 그 줄 말고 다른 줄(옛 `.agents/home/` 포함)은 건드리지 않는다.

결과: `{"folder", "home", "removed": 지운 홈이 있었는지, "ignore_line": "removed"·"kept"·"absent", "other_homes": [홈이 남은 작업 경로…]}`. 홈이 없으면 `removed: false`로 3만 한다(다시 불러도 된다). 폴더가 없으면 아무것도 하지 않고 `ignore_line: null`.

### `meta [--id <세션 id>]`

그 홈으로 **지금 떠 있는 Claude**가 누구이고 어디에 닿는지. `--id`(UUID)를 주면 살아 있는 것 가운데 sessionId가 그것인 것을 고른다(없으면 `running: false`). 안 주면 **이 폴더에서 도는 것**(아래 "이 에이전트의 Claude")이 하나라고 보고, 둘 이상이면 멈춘다.

- 떠 있으면: `{"home", "running": true, "name", "pid", "started_at", "socket", "session_id", "transcript", "cwd", "others"}`(`cwd`: 등록의 cwd — 작업 경로의 하위 폴더일 수 있다, 없으면 null). `started_at`은 로컬 시각 ISO 8601, `socket`은 받은 편지함 소켓 경로, `transcript`는 대화 기록 `<홈>/projects/*/<session_id>.jsonl`(하나로 찾아지지 않으면 null).
- 떠 있지 않으면: `{"home", "running": false, "others"}`.
- `others`: 이 홈을 같이 쓰는 **다른 폴더**의 살아 있는 Claude `[{"pid", "name", "cwd"}]`(이 에이전트의 것이 아니다 — 알리기만).

### `live --home <Claude 홈> --name <세션 이름> [--cwd <폴더>]`

**에이전트 홈이 아닌 아무 Claude 홈**(절대 경로 — `--folder` 대신 홈을 바로 받는다)에서 등록 `<홈>/sessions/*.json`의 `name`이 그것이고 **살아 있는** 세션들을 찾는다 — 플러그인으로 띄우지 않은 세션(`claude --name …`으로 뜬 윗선)에 닿는 길(`agent send`의 세션 가리킴). 살았는지는 `meta`와 같은 판정(그 pid 의 프로세스가 있고 시작 시각이 `procStart`와 같다 — 강제로 꺼져 남은 낡은 등록을 거른다). `--cwd`를 주면 등록의 `cwd`가 그 폴더(또는 그 아래 — 준 경로와 그 기기에서 푼 실제 경로 둘 다로)인 것만(`cwd`가 없는 등록은 뺀다). 읽기만 한다. 부를 때마다 등록을 새로 읽는다(그 세션이 다시 떠 소켓이 바뀌어도 따라간다).

결과: `{"home", "name", "cwd", "found": <수>, "sessions": [{"pid", "name", "cwd", "socket", "session_id", "status"}…]}`(pid 차례). 홈이나 `sessions/`가 없으면 `found: 0`. 몇 개를 고를지는 부르는 쪽이 정한다(`agent`는 꼭 하나일 때만 쓴다). 멈춤: `--home`·`--cwd`가 절대 경로가 아니다, `--name`이 비었다, 등록 파일이 JSON이 아니다.

### `transcript --id <세션 id>`

그 세션의 **대화 기록이 홈에 있는가**(이을 대화가 있는가) — 읽기만 한다. 대화 기록의 자리는 Claude가 정하는 `<홈>/projects/<작업 경로를 바꾼 이름>/<세션 id>.jsonl`인데, 폴더 이름 바꾸는 규칙은 Claude의 것이라 짐작하지 않고 `<홈>/projects/*/<세션 id>.jsonl`을 찾아본다(그 기기에서 — `--exec-prefix`). Claude는 대화가 한 번이라도 있을 때(첫 지시·받은 글) 이 파일을 만든다 — 첫 지시 없이 띄운 세션에는 없다.

결과: `{"home", "id", "found": true·false, "path": 찾은 경로(둘 이상이면 정렬 차례로 첫 것) 또는 null}`. `--id`는 UUID 꼴만(대문자는 소문자로). 홈이나 `projects/`가 없어도 `found: false`. 띄우는 쪽(`agent`)이 이어 띄우기 전에 묻는다.

### `open-tool --id <세션 id>`

그 세션의 **대화 기록 끝에 아직 답(`tool_result`)이 없는 도구 부름**이 있으면 그 이름 — 확인 창(AskUserQuestion·권한 묻기)이 무슨 도구 때문에 떴는지. 읽기만 한다. 대화 기록 끝 12줄(`tail`, 그 기기에서)을 끝에서부터 보아 도구 부름이나 도구 답이 든 첫 줄이 부름이면 그 줄의 마지막 도구, 답이거나 둘 다 없으면 null. 깨진 줄(쓰는 중)은 건너뛴다. 대화 기록이 없으면 null.

결과: `{"home", "id", "tool": <이름> 또는 null}`. 실측(Claude Code 2.1.330): AskUserQuestion 창이 떠 있는 동안 기록 끝은 `tool_use` AskUserQuestion, Bash 권한 묻기는 `tool_use` Bash(그 뒤에 `tools-used`·`data-flow-records` 같은 줄이 끼기도 한다), 붙잡힌 세션 간 글을 받을지 묻는 창은 도구 부름이 없다.

### `work --id <세션 id>` (세션 안에서 아직 도는 일)

그 세션의 Claude 안에서 **아직 도는 일** — 백그라운드 셸과 하위 에이전트. 읽기만 한다(그 기기에서 — `--exec-prefix`). 세션을 내리면 이 일들이 함께 죽어, 내리는 쪽(`agent`)이 내리기 전에 묻는다. 실측(Claude Code 2.1.336, macOS):

- **셸**: 등록(`<홈>/sessions/*.json`, `meta`와 같은 살았는지 판정)의 pid 의 **직계 자식** 가운데 명령 줄에 `<홈>/shell-snapshots/snapshot-`가 든 것 — Claude 는 백그라운드 셸을 `<셸> -c 'source <스냅숏> … eval '<명령>' …'` 꼴로 띄운다(하위 에이전트가 띄운 것도 같은 프로세스의 자식이다). 다른 직계 자식(`caffeinate`·MCP 서버)에는 이 표지가 없다. 결과의 `command`는 `eval '…'` 안쪽(못 찾으면 명령 줄)의 앞 120자, `full`은 자르지 않은 그것(`ps -ww`). `cwd`·`output`은 그 셸의 자리와 표준 출력 파일(진짜는 `<임시>/tasks/<id>.output`) — macOS 는 `lsof -a -p <pid> -d cwd,1 -Fn`, 리눅스는 `/proc/<pid>/cwd`·`fd/1`. 못 읽거나 출력이 파일이 아니면(파이프·`/dev/…`) `null`. 내리는 쪽이 죽인 일을 다시 걸 재료로 다시 뜬 세션에 넘긴다.
- **하위 에이전트**: `<홈>/projects/*/<세션 id>/subagents/agent-<id>.meta.json` 가운데 `"finished": true`가 없고 고친 시각이 등록의 `startedAt` 이후인 것 — 하위 에이전트는 같은 프로세스 안에서 돌아 프로세스로는 못 본다. 끝나면 Claude 가 그 칸을 더한다. 옛 프로세스에서 끝나지 못하고 죽은 것은 끝내 칸이 붙지 않아 시각으로 거른다. `description`은 그 파일의 `description`.
- **버린 안**: 임시 폴더의 `tasks/*.output`(끝난 것도 남는다), 대화 기록의 작업 알림 좇기(시작·끝 짝 맞추기가 길다), 자손 프로세스로 하위 에이전트 찾기(같은 프로세스).
- **한계**: 오래 사는 셸(조건 기다림 등)도 센다. 떼어 낸 일(`nohup … &` — 부모가 1)은 세지 않는다. 표지는 잰 판 기준이고 리눅스는 확인하지 못했다(`ps -A -o pid= -o ppid= -o args=`·`stat -c %Y`, 안 되면 `stat -f %m`).

결과: `{"home", "id", "running": 그 세션이 떠 있는가, "shells": [{"pid", "command", "full", "cwd", "output"}…], "agents": [{"id", "description"}…]}`. 떠 있지 않으면 `running: false`에 두 목록 모두 빈다(내려도 죽을 것이 없다). `--id`는 UUID 꼴만.

### `fill [--cwd <띄우는 자리>] [--studio-local] [--check]` (있는 홈에 설정·플러그인의 빠진 것만)

있는 홈의 `settings.json`에 홈 설정 프리셋(`presets/agent-home.json`의 `settings.json`, `env`에 세팅 파일의 `env`와 커밋 이름·메일 — `open`이 새 홈에 쓰는 값과 같다)의 **빠진 칸만** 더한다. `env`에 이미 있는 열쇠의 값이 세팅과 다르면 덮지 않고 그 이름만 `notices`에 알린다(값은 내지 않는다 — 맞추려면 그 열쇠를 지운 뒤 `fill`). 있는 칸은 덮지 않는다 — 양쪽이 JSON 객체인 칸만 안으로 내려가 빠진 열쇠를 더하고, 그 밖(글·수·목록·꼴이 다른 값)은 그대로. 더할 것이 있으면 고치기 전에 지금 파일을 `<홈>/settings.json.bak-<시각>`으로 백업하고(같은 이름이 있으면 멈춘다), 같은 폴더의 임시 파일(지금 파일의 권한 그대로)에 쓴 뒤 이름 바꾸기로 갈아 끼운다. 파일이 없으면 프리셋 그대로 새로 쓴다(백업 없음). 같은 때 아래 `claude-json`도 한다(결과 `claude_json`, 못 하면 `notices`에 한 줄 — 설정 채우기는 이어 간다). 무시 목록은 건드리지 않는다. 홈이 없으면 멈춘다(만드는 것은 `open`).

플러그인: `open`과 **같은 묶음·같은 코드**(`libs/home.py`의 `bundle`·`plugin_steps` — 프리셋의 `marketplaces`·`plugins`, `--studio-local`이면 `open` 6과 같은 차례로 찾은 지금 기기의 studio 모음과 그 목록의 플러그인 전부)에서 그 홈에 **빠진 것만** 켠다. 빠졌다는 것은 Claude 가 실제로 읽는 `enabledPlugins`에 그 이름이 없다는 것 — 홈 `settings.json` 위에 띄우는 자리(`--cwd`, 절대 경로, 없으면 작업 경로)의 프로젝트 설정 `.claude/settings.json`, 그 위에 `.claude/settings.local.json`을 얹은 값(값이 `false` — 꺼 둔 것 — 은 켜지 않고 `notices`에 끈 자리 — 이 홈·프로젝트 설정 — 를 갈라 알린다). **프로젝트 설정의 켬(`true`)은 그 홈에 깔려 있을 때만 켜짐으로 본다** — 그 홈의 `plugins/installed_plugins.json`(`plugins` 칸의 이름, 범위는 보지 않는다)에 그 이름이 있을 때(프리셋 무리는 같은 플러그인의 다른 모음 것도 — 아래 `elsewhere` 규칙, studio 모음 것은 모음 이름까지). 프로젝트 설정은 켜기만 하고 깔린 것은 홈마다 다르다 — 안 깔렸으면 빠짐으로 보고 깔며 `notices`에 한 줄. 다만 그 홈이 꺼 둔(`false`) 것은 깔지 않고 "… 이 홈이 꺼 두었고 깔려 있지도 않아 깔지 않았다" 한 줄로 따로 알린다("깐다"·"이 홈이 꺼 둔" 줄에는 넣지 않는다, `plugins`에도 없다). 설치 기록이 JSON 객체가 아니면 깔린 것이 없다고 보고 알린다(고치지 않는다). 프로젝트 설정에서 켜져(그 홈에 깔려) 있어 홈에 켜지 않은 것은 결과 `project`와 `notices` 한 줄(프로젝트 설정 파일은 고치지 않는다 — JSON 객체가 아니면 그 파일은 보지 않고 알린다). 파일은 홈과 같은 실행 앞머리로 읽는다(다른 기기의 홈도 같다). 프리셋의 플러그인은 같은 이름(`@` 앞)이 **다른 모음 이름으로 켜져(`true`) 있으면** 있는 것으로 보고 켜지 않는다(결과 `elsewhere`, `notices`에 한 줄) — studio 모음의 플러그인은 모음 이름까지 견준다. 모음은 빠진 플러그인의 모음 이름(`@` 뒤)이 그 홈의 `plugins/known_marketplaces.json`에 없고 그 자리(github `repo`·directory `path`·`url`)도 없을 때만 `marketplace add`. studio 모음의 같은 이름이 다른 자리를 가리키면 바꾸지 않고 알린다. 그 홈이 켜 둔 다른 플러그인·모음은 그대로. 백업은 설정 칸과 함께 하나(설정 칸이 그대로면 백업만 떠 두고 플러그인을 켠다 — `claude plugin install`이 같은 `settings.json`에 쓰므로). 깐 뒤 홈 설정을 다시 읽어 정말 켜진 것만 `plugins`에 두고, 깔기 명령은 끝났는데 켜지지 않은 것(같은 이름이 다른 범위로 이미 깔려 `install`이 아무것도 안 한 때 등)은 `not_enabled`와 `notices` 한 줄로 남긴다(명령은 실패시키지 않는다). 켠 플러그인은 그 홈의 세션을 다시 띄운 뒤부터 먹는다(`notices`). `--check`면 아무것도 쓰지 않고 더할 것만 돌려준다.

결과: `{"home", "settings", "created", "added": [더한 칸 이름(점으로 이은 경로)…], "backup": 백업 자리 또는 null, "plugins": [켠(깐 뒤 다시 읽어 켜진 것만, 또는 --check 면 켤) 플러그인…], "not_enabled": [깔았는데 안 켜진 것…], "marketplaces": [더한 모음 자리…], "elsewhere": {프리셋 플러그인: 그 홈에 켜진 다른 모음의 같은 플러그인…}, "project": {플러그인: 띄우는 자리의 프로젝트 설정에서 켜진 이름…}, "cwd": 본 띄우는 자리, "studio": {"marketplace", "plugins"} | "건너뜀 — <까닭>", "gone": [끈(또는 --check 면 끌) 이름…], "check", "notices"}` — 더할 것·끌 것이 없으면 `added: []`·`plugins: []`·`gone: []`이고 파일을 쓰지 않는다.

모음에서 사라진 플러그인: `--studio-local`로 studio 모음을 찾았을 때, 홈 `enabledPlugins`에 `true`로 켜진 `<이름>@<studio 모음>` 가운데 지금 모음 목록에 없는 것(이름을 바꾸거나 걷은 것 — 예: `tools@studio` → `coding-tools@studio`)을 `false`로 끄고 알림 한 줄을 `notices`에 싣는다(`libs/home.py` `turn_off_gone`). 쓰는 길은 더하기와 같다(백업 뒤 원자적으로). 다른 모음의 플러그인·이미 꺼 둔 것·studio 모음을 모를 때는 건드리지 않는다. 플러그인 켜기가 중간에 실패하면 된 것·안 된 것·백업 자리를 적고 멈춘다.

### `claude-json [--check]` (있는 홈의 `.claude.json`에 빠진 꼭대기 열쇠만)

홈 `.claude.json`에 프리셋 `.claude.json` 칸의 **빠진 꼭대기 열쇠만** 더한다(열쇠 목록의 정본은 프리셋 한 자리 — 코드에 이름을 박지 않는다). 있는 열쇠는 값이 달라도 덮지 않고, 파일이 없으면 프리셋 그대로 쓰고, 더할 것이 없으면 쓰지 않는다. 쓰기는 같은 폴더 임시 파일(지금 파일 권한 그대로)에 쓴 뒤 이름 바꾸기, 내용은 표준 입력으로 넘긴다(다른 기기도 같은 실행 앞머리). 읽은 뒤 크기가 바뀌었으면(떠 있는 Claude 가 쓴 것) 덮지 않고 멈춘다. 백업은 두지 않는다 — 열쇠를 더하기만 해 있던 값이 그대로 남고, 띄울 때마다 큰 파일을 복사해 쌓지 않으려고. `fill`이 같은 일을 하고, `agent`는 Claude 를 띄우기 직전마다 이것을 부른다. 파일이 JSON 객체가 아니면 고치지 않고 멈춘다. 결과: `{"path", "created", "added": [더한 열쇠…], "check"}`.

### `fence [--area <작업 경로 아래 자리>]… [--tool Read|Edit]… [--tool-area <도구>=<자리>]… [--deny <도구>=<자리>]… [--drop-root-guides] [--check]` (영역 울타리)

작업 경로 안에서 이 에이전트가 맡는 자리(영역 — 작업 경로 기준 상대 경로, 여럿) 밖을 홈 `settings.json`의 두 칸으로 막는다. 부르는 쪽은 `agent`(`start`·`fill`·`adopt` — 세팅 `agents.agent.areas`).

- '밖'은 한 줄로 쓸 수 없어(deny 는 allow 로 뚫리지 않고 `!` 되살리기도 좁다) 그 기기에서 작업 경로 트리를 읽어, 영역의 조상 폴더마다 영역도 조상도 아닌 형제를 하나씩 막는다. 에이전트 홈은 늘 영역 안으로 본다.
- `permissions.deny` — 형제마다 `Read(//<절대 경로>)`·`Edit(//<절대 경로>)`(폴더는 끝에 `/**`, `--tool`로 하나만도). 경로는 `//` 절대 꼴만, glob 글자(`* ? [ ] \`)와 끝 빈칸은 `\`로 가린다. Read 막기는 같은 자리의 쓰기도 막고, Edit 규칙이 쓰기 도구 전부에 먹는다.
- 도구별 영역 `--tool-area Read=<넓은 자리> --tool-area Edit=<좁은 자리>` — 그 도구에만 거는 영역(`--area`·`--tool`과 섞지 않는다). 영역이 같은 도구끼리 묶어 트리를 읽으므로 두 도구에 같은 자리를 주면 `--area`와 같은 칸이 나온다. Read·Edit 둘 다 주면 Edit 영역은 Read 영역 안이어야 한다(Read 막기가 같은 자리의 쓰기도 막는다 — 아니면 멈춘다). 적지 않은 도구는 영역으로 막지 않는다.
- 더 막을 자리 `--deny <도구>=<자리>` — 영역과 따로 그대로 한 칸: 작업 경로 기준 상대 경로·glob은 `<도구>(//<작업 경로>/<자리>)`(작업 경로만 glob 글자를 가리고 자리의 `*`는 glob 으로 둔다), `/`로 시작하면 `<도구>(//<절대 경로>)`, `~/`로 시작하면 `<도구>(~/…)`. `..`·괄호·여러 줄·빈 것은 멈춘다. 이 칸도 우리 칸이다(기록에 들고, 빼면 걷는다).
- `claudeMdExcludes` — 막은 형제 폴더마다 `<절대 경로>/**`(도구별 영역이면 묶음마다 낸 것의 합 — 고치는 영역 밖 지침은 읽혀도 불러오지 않는다).
- 조상 폴더의 지침(CLAUDE.md·CLAUDE.local.md·AGENTS.md·`.claude/`): 기본은 읽게 두고 `Edit`만 막는다(excludes 에 넣지 않음). `--drop-root-guides`면 Read·Edit 둘 다 막고 excludes 에도 넣는다.
- 우리 칸은 `<홈>/records/fence.json`(0600)에 적어 그 칸만 갈거나 걷는다. 사람이 넣은 칸은 두고, 바라는 칸이 이미 사람 칸이면 사람 칸으로 둔다(뒤에 영역을 빼도 지우지 않는다). 영역도 `--deny`도 없으면 우리 칸을 모두 걷고 기록을 지운다.
- 고칠 것이 있으면 먼저 `<홈>/settings.json.bak-fence-<시각>`으로 백업하고 `fill`과 같은 길로 갈아 끼운다. 비게 된 `deny`·`permissions`·`claudeMdExcludes`는 뺀다. `--check`면 쓰지 않고 더하고 뺄 것만.
- 영역 밖에 새로 생긴 자리는 다음 `fence` 때 막힌다(트리를 그때 읽는다). 띄운 세션에는 다시 띄운 뒤부터 먹는다.

결과: `{"home", "settings", "areas"(도구별 영역의 합), "tool_areas": {도구: [영역…]}, "deny": {"added", "removed", "human", "count"}, "claudeMdExcludes": {같은 꼴}, "backup", "record", "changed", "check", "notices"}` — `notices`에 더함·뺌 수 한 줄(바뀐 때만), 영역이 없을 때 걷은 것.

### `talks [--cwd <작업 경로 안 폴더>]` (이 작업 경로의 대화 기록들)

`<홈>/projects/<열쇠>/<세션 id>.jsonl` 가운데 이 작업 경로의 것을 고친 시각이 새것부터 — 열쇠는 작업 경로의 실제 경로를 `copy`와 같은 규칙으로 바꾼 이름(그 기기에서 푼다). 읽기만 한다. 결과: `{"home", "key", "talks": [{"id", "path", "size", "modified"}…]}`. `--cwd`를 주면 열쇠를 그 폴더(작업 경로 안이어야 한다 — 밖이면 멈춤)로 — 하위 폴더에서 띄운 세션의 대화 기록. agent `adopt`가 떠 있는 세션이 없을 때 이을 세션을 고르려고 묻는다(하나가 아니면 고르지 않는다 — 그것은 부르는 쪽 판단).

### `state` — `get`·`put`·`remove`

**정의:** 에이전트 홈의 상태는, 그 홈으로 띄운 작업 쓰레드가 생애(띄워짐 → 돎 → 내려짐)의 어디에 있는지를 Claude가 적은 사실과 우리가 걸어 둔 일을 합쳐 하나의 값으로 나타낸 것이다. 일의 내용(무슨 작업, 누구를 기다림)은 여기 들어가지 않는다.

| 명령 | 하는 일 | 결과 |
|---|---|---|
| `state get [--id <세션 id>]` | 합친 상태를 읽는다 | `{"home", "id", "state", "claude": {"state", "since", "raw", "waiting_for"}, "ours": null 또는 {"state", "pid", "written_at", "stale"}}` |
| `state put --id <세션 id> --state <starting·stopping> [--pid <프로세스 번호> [--pid-exec-prefix <JSON 배열>]] [--what <낱말>] [--note <한 줄>]` | **우리의 상태만** 적는다(덮어쓴다). `--pid`는 그 일을 맡아 뒤에서 도는 프로세스(예: 일이 끝나기를 기다렸다 내리는 스크립트). 그 프로세스가 홈과 다른 기기에서 돌면 `--pid-exec-prefix`에 그 기기의 실행 앞머리를 준다(안 주면 홈의 기기). `--what`은 그 표시를 남긴 쪽이 하려는 일 한 낱말(맡아 두기만 하고 `state get`의 `ours.what`으로 돌려준다 — agent는 기다림 스크립트의 뒤 일 stop·restart·remove·rotate). `--note`는 그 표시에 붙여 둘 한 줄(맡아 두기만 — `ours.note`, 토큰 꼴은 거절 — agent는 rotate 기다림의 대상 토큰 이름) | `{"home", "id", "found": true, "state", "pid", "pid_exec", "started", "what", "note", "written_at"}` — `started`는 적을 때 그 기기에서 읽은 그 프로세스의 시작 시각(`watch`와 같은 방법, 못 읽으면 null) |
| `state remove --id <세션 id>` | 우리의 상태를 지운다. 없으면 그대로 성공 | `{"home", "id", "removed": true·false}` |

- 우리의 상태로 받는 값은 규칙 파일 `combine`의 열쇠(`starting`·`stopping`)뿐이다. Claude의 상태(idle·busy·waiting·unknown·absent)는 Claude가 적는 사실이라 거절한다. 자리는 그 세션의 기록 파일의 `state` 칸(아래 "기록").
- `claude`는 등록 파일에서 읽은 Claude의 상태(`absent`·`idle`·`busy`·`waiting`·`unknown`), `since`는 그 상태가 된 때(`statusUpdatedAt`, 로컬 시각 ISO 8601, absent면 null), `raw`는 원래 값, `waiting_for`는 등록의 `waitingFor`(확인 창이 떠 있을 때만 Claude가 적는 칸 — 실측 Claude Code 2.1.330: AskUserQuestion 창 `"input needed"`, 권한 묻기·붙잡힌 세션 간 글 `"permission prompt"`, 쉴 때는 칸이 없어 null).
- **굳은 표시 거르기:** `ours.pid`가 있으면 그 기기(`pid_exec`가 있으면 그 앞머리의 기기, 없으면 홈의 기기)에서 그 프로세스가 살아 있는지 본다 — 적은 `started`가 있으면 그 pid 의 지금 시작 시각이 같은지(다르면 pid 가 다른 프로세스에 다시 쓰인 것), 없으면(못 읽었거나 그 전에 적은 표시) `ps -p`. 죽었으면 `ours.stale: true`로 알리고 우리의 상태가 없는 것으로 보고 합친다(파일은 고치지 않는다). `--pid` 없이 적은 표시는 그대로 믿는다(`stale: false`).
- `--id`를 주면 살아 있는 것 가운데 sessionId가 그것인 것과 그 세션의 기록을 합친다.
- `--id`를 안 주면: 살아 있는 것이 하나면 그것(그 sessionId의 기록과 합친다, `id`는 그 sessionId). 둘 이상이면 멈춘다. 없으면 기록에 굳지 않은 `starting`이 적힌 세션이 **정확히 하나**일 때만 그것(→ `starting`), 아니면 `absent`(`id` null, `ours` null).
- 예전의 `state --folder …`(get 없이) 꼴은 없다.

#### 합치는 규칙 — `rules/status-map.json`의 `combine`

| 우리의 상태 | Claude의 상태 | 내어 주는 상태 |
|---|---|---|
| 없음(또는 굳음) | 무엇이든 | Claude의 상태 그대로 |
| `starting` | absent | `starting` |
| `starting` | 떠 있음 | Claude의 상태 그대로 |
| `stopping` | 떠 있음 | `stopping` |
| `stopping` | absent | `absent` |

파일 꼴: `{"about": <정의 한 줄>, "map": {등록 파일 status: Claude의 상태}, "seen": {…}, "combine": {"starting": {"absent": "starting", "running": "claude"}, "stopping": {"absent": "absent", "running": "stopping"}}}` — `running`은 "떠 있음", 값 `"claude"`는 "Claude의 상태 그대로". 내어 주는 상태는 일곱: `absent`, `starting`, `idle`, `busy`, `waiting`, `stopping`, `unknown`.

| `state` | 뜻 |
|---|---|
| `absent` | 떠 있는 것 없음 |
| `starting` | 띄우는 중이라고 우리가 걸어 둠, 아직 등록 없음 |
| `idle` | 떠 있고 쉬는 중 |
| `busy` | 일하는 중 |
| `waiting` | 떠 있고 사람의 답을 기다림 — 확인 창(AskUserQuestion 질문 창, 권한 묻기, 붙잡힌 다른 세션 글을 받을지 묻는 창). 그냥 쉼(idle)과 섞이지 않는다(실측 Claude Code 2.1.330) |
| `stopping` | 떠 있고 내리는 중이라고 우리가 걸어 둠 |
| `unknown` | 떠 있지만 가릴 수 없음 — 원래 값이 `claude.raw`에 |

#### 근거 — 등록 파일

Claude Code가 스스로 적는 `<홈>/sessions/<pid>.json`(칸: name, pid, procStart, status, statusUpdatedAt, messagingSocketPath, sessionId, cwd, startedAt 등). **agent-home은 읽기만 한다.** 적는 손은 Claude 자신이다.

- 낡은 파일(강제로 꺼져 남은 것)은 그 pid의 프로세스가 살아 있고 시작 시각이 `procStart`와 같은 것만 남겨 거른다. 시작 시각은 Claude가 적는 방법 그대로 잰다: 맥 `LC_ALL=C TZ=UTC ps -o lstart= -p <pid>`, 리눅스 `/proc/<pid>/stat`의 starttime.
- **이 에이전트의 Claude** = 살아 있는 것 가운데 등록의 `cwd`가 이 홈의 폴더(`--folder`, 또는 그 아래)인 것. 폴더는 준 경로와 그 기기에서 푼 실제 경로(`pwd -P`) 둘 다로, 끝 슬래시 없이 견준다. 같은 홈을 다른 폴더에서 쓰는 Claude(예: 이 에이전트가 연 다른 작업 경로의 세션 — 그 쪽이 이 홈을 같이 쓰도록 만든 것)는 건너뛰고 `meta`의 `others`로만 알린다. 등록에 `cwd`가 없으면 가려낼 수 없어 이 폴더의 것으로 친다.
- `--id` 없이 이 폴더의 것이 둘 이상이면 추측하지 않고 멈춘다(작업 경로 하나에 작업 쓰레드 하나). 다른 폴더의 것만 살아 있으면 `absent`. `--id`가 있으면 폴더와 상관없이 그 sessionId인 것만 본다.
- 홈을 치워도 되는가(`close`)는 폴더로 좁히지 않고 홈 전체를 본다.
- status → Claude의 상태 이름은 `rules/status-map.json`의 `map` 표로 옮긴다. 표에 없는 값은 `unknown`. 실제로 띄워 본 값과 뜻은 같은 파일의 `seen`에 적는다(Claude Code 2.1.328에서 본 값: `idle`, `busy`, `shell`, `waiting` → waiting. `shell`(턴은 끝났고 Monitor·뒤 Bash 만 도는 중)은 2.1.334부터 idle 로 옮긴다 — 예전에는 busy 로 옮겨 뒤 감시를 건 세션의 쉼 기다림이 끝나지 않았다(`decisions.md`). 2.1.330에서 창마다 잰 값: AskUserQuestion 창·권한 묻기 창(권한 모드 default의 Bash)·붙잡힌 세션 간 글을 받을지 묻는 창 모두 `waiting`, 창을 닫으면 `idle`. 창이 떠 있는 동안 `statusUpdatedAt`은 바뀌지 않는다 — 창이 뜬 때로 쓴다).

### 기록 — `terminal`·`token`·`result`·`alert`·`records` (그리고 `state`의 우리 칸)

엮는 쪽이 Claude를 **세션 id를 정해** 띄운 뒤, 그 실행에 딸린 정보를 세션 id 아래로 맡겨 두고 내릴 때 읽는다. agent-home은 그 값이 어디서 왔는지 모른다 — 맡아 두기만 한다. `--id`는 UUID 꼴만 받는다(대문자는 소문자로 맞춘다).

| 명령 | 하는 일 | 결과 |
|---|---|---|
| `terminal put --id <세션 id> --terminal <프리셋 이름> --handle <손잡이> [--tab-id <탭 id>]` | 그 세션의 터미널 정보를 적는다(`tab_id`는 줄 때만 — 옛 기록에는 없다). 이미 있으면 덮어쓴다(다시 띄우면 손잡이가 바뀐다) | `{"home", "id", "found": true, "terminal", "handle", "written_at"}` |
| `terminal get --id <세션 id>` | 읽는다 | 있으면 위와 같고, 없으면 `{"home", "id", "found": false}` |
| `terminal remove --id <세션 id>` | 지운다. 없으면 그대로 성공 | `{"home", "id", "removed": true·false}`(지운 것이 있었는지) |
| `token put --id <세션 id> --name <토큰 이름>` | 띄울 때 쓴 **토큰의 이름**(값이 아니다). 덮어쓴다 | `{"home", "id", "found": true, "name", "written_at"}` |
| `token get --id <세션 id>` / `token remove --id <세션 id>` | `terminal`과 같다 | 같은 꼴 |
| `result put --id <세션 id> --what <한 일, 예: stop> --outcome <done·failed·cancelled> [--detail <한 줄>] [--handoff <JSON 객체>]` | 뒤에서 한 일의 결과를 적는다. 덮어쓴다. `--handoff`(교대 직전 인계 걸음의 결과 — agent rotate 의 기다림이 준다)는 뜻을 모르고 결과의 `handoff` 칸에 맡아 두기만 한다(JSON 객체가 아니거나 토큰 꼴이면 거절) | `{"home", "id", "found": true, "what", "outcome", "detail", "written_at"}`(준 때만 `handoff`) |
| `result get --id <세션 id>` / `result remove --id <세션 id>` | `terminal`과 같다 | 같은 꼴(알렸다고 적었으면 `"told": true`) |
| `result told --id <세션 id>` | 그 결과를 알렸다고 적는다 — 결과에 `"told": true`, 쓴 때(`written_at`)는 그대로. 다음 `result put`이 지운다(새 결과는 아직 안 알린 것). 결과가 없으면 `found: false` | `result get`과 같은 꼴 |
| `alert put --id <세션 id> [--kind <종류>] --since <글> --count <수>` | 알린 것의 기록 — 같은 일(`since`: 그 일이 시작된 때를 적은 한 줄)을 몇 번(`count`, 1 이상) 알렸고 마지막이 언제인지(`written_at`). 덮어쓴다. 무엇을 누구에게 알렸는지는 모른다. `--kind`(소문자로 시작하는 소문자·숫자·`-`)를 주면 그 알림 종류의 칸(`alert:<종류>`)에 따로 — 종류 없는 칸(`alert`)과 서로 덮거나 지우지 않는다, 종류 칸의 `count`는 0(켜졌으나 아직 알리지 못함)도 받는다(agent 의 알림 종류) | `{"home", "id", "found": true, "since", "count", "written_at"}` |
| `alert get --id <세션 id> [--kind <종류>]` / `alert remove --id <세션 id> [--kind <종류>]` | `terminal`과 같다 | 같은 꼴 |
| `records` | 기록이 있는 세션 id들(id 차례) | `{"home", "records": [{"id", "terminal", "token", "state", "result", "alert"(각각 true·false), "written_at"}]}` |

- **"없음"과 "오류"를 가르는 법**: 없음은 종료 코드 0에 `"found": false`(get) 또는 `"removed": false`(remove). 오류는 다른 명령처럼 종료 코드 2와 표준 오류. `get`·`remove`·`records`는 홈이 없어도 "없음"으로 답한다.
- `written_at`은 적은 때(로컬 시각 ISO 8601). `records`의 `written_at`은 그 세션의 칸들 가운데 가장 늦은 것.
- `--name`이 토큰 값처럼 생겼으면(`sk-ant-`를 담거나 64자를 넘음) 거절한다. `--terminal`·`--handle`·`--name`·`--what`·`--detail`·`--since`는 비거나 앞뒤 빈칸·줄바꿈이 있으면 거절한다.
- 자리와 꼴(agent-home 안의 일): `<홈>/records/<세션 id>.json` 하나에 `{"id", "terminal": {"terminal", "handle", "written_at"}, "token": {"name", "written_at"}, "state": {"state", "pid", "pid_exec", "written_at"}, "result": {"what", "outcome", "detail", "written_at", "told"(알렸다고 적었을 때만)}, "alert": {"since", "count", "written_at"}, "alert:<종류>": {같은 꼴}}`, 없는 칸은 열쇠째 없다. 쓰기는 그 파일을 읽어(없으면 새로) 해당 칸만 바꾸고, 같은 폴더의 임시 파일(`.<세션 id>.XXXXXX`)에 쓴 뒤 이름 바꾸기로 갈아 끼운다. 다른 칸은 그대로. `remove`로 남은 칸이 없으면 파일을 지운다. 같은 세션 id를 동시에 두 손이 쓰는 경우는 막지 않는다(나중에 쓴 것이 남는다).
- 홈이 없으면 `put`은 멈춘다(기록하려고 홈을 만들지 않는다). 홈은 무시 목록에 있어 기록도 커밋되지 않는다.

홈 자체를 지우는 것은 `close`다. 작업 경로를 지울 때 함께 사라지기도 한다(홈은 무시 목록에 있어 "커밋 안 된 변경"에 걸리지 않는다).

### `env` — `get`·`put` (에이전트에 늘 더할 환경)

`env put --pair <이름=값> [--pair …]`는 `<홈>/records/env.json`(0600 — 세션 id 꼴이 아닌 이름이라 `records` 목록에 섞이지 않는다)의 그 이름들만 바꾸고 나머지는 둔다. 값은 명령 줄이 아니라 표준 입력으로 그 기기에 건넨다(임시 파일 뒤 이름 바꾸기). `env get`은 `{"env": {<이름>: <값>}}`(없으면 빈 것). 뜻은 모르고 맡아 두기만 한다 — 어느 이름을 받을지(앞머리·토큰류 거절)는 부르는 쪽(`agent start --env`)이 정하고, 이 패키지는 셸 변수 꼴·한 줄 값만 본다. 홈이 없으면 `put`은 멈춘다.

### `anchor` — `get`·`put`·`remove` (탭을 걸 자리 하나)

`anchor put --path <절대 경로>`는 `<홈>/records/anchor.json`(0600, `{"anchor", "written_at"}` — 세션 id 꼴이 아닌 이름이라 `records` 목록에 섞이지 않는다)을 통째로 바꾼다(표준 입력으로 그 기기에 건네 임시 파일 뒤 이름 바꾸기). `anchor get`은 `{"home", "anchor": <경로>|null}`, `anchor remove`는 파일을 걷고 `{"home", "anchor": null, "removed": <걷었는가>}`. `--path`는 `put`에만, 꼭 준다. 보이는 자리인지는 보지 않고 맡아 두기만 한다(부르는 쪽 `agent start·restart --anchor`가 본다). 홈이 없으면 `put`은 멈춘다. 오래 남는 기록이라 `copy`가 함께 옮긴다.

### `tabs-left` — `get`·`add`·`remove` (못 닫은 탭들)

`tabs-left add --terminal <프리셋> --handle <손잡이> [--tab-id <탭 id>]`는 `<홈>/records/tabs-left.json`(0600, `{"tabs": [{"terminal", "handle", "tab_id"}]}`)에 하나를 더한다 — 같은 터미널에서 손잡이나 탭 id 가 같은 것은 새것으로 바꾼다. `remove`는 그 손잡이를 빼고, 비면 파일을 걷는다. 결과는 셋 다 `{"home", "tabs"}`. 읽히지 않는 파일은 빈 목록으로 친다. 홈이 없으면 `add`는 멈춘다. 맡아 두기만 한다 — 다시 닫아 보는 것은 `agent`. 그 기기 터미널의 손잡이라 `copy`가 옮기지 않는다.

### `watch` — `put`·`get`·`remove`·`end`·`note-get`·`note-put` (홈에 딸려 뒤에서 도는 프로세스 하나)

홈에 딸려 그 홈의 기기에서 뒤에서 도는 프로세스 **하나**를 맡아 두고, 그 pid가 아직 그때 그 프로세스인지 본다. 그 프로세스가 무슨 일을 하는지는 모른다(맡아 두기만 한다) — `agent`는 에이전트마다 하나 띄우는 살핌 프로세스를 여기 적는다(`agent` 스킬 "살핌 프로세스").

| 명령 | 하는 일 | 결과 |
|---|---|---|
| `watch put --pid <프로세스 번호> --every <초>` | 그 프로세스의 지금 시작 시각을 재어 pid·간격과 함께 적는다(덮어쓴다). 그 pid가 살아 있지 않으면 멈춘다 | `{"home", "found": true, "pid", "started", "every", "written_at", "alive": true}` |
| `watch get` | 읽고, 살았는지 본다 | 있으면 위와 같은 꼴(`alive`는 지금 본 값), 없으면 `{"home", "found": false, "alive": false}` |
| `watch remove [--pid <프로세스 번호>]` | 지운다. `--pid`를 주면 기록이 그 pid의 것일 때만(다른 프로세스가 갈아 적은 기록은 둔다) | `{"home", "removed": true·false}` |
| `watch end` | 적힌 프로세스가 아직 그때 그 프로세스면(아래 `alive`) **그 기기에서** SIGTERM 을 보낸다(실행 앞머리 너머 `kill -TERM`). 기록은 지우지 않는다(끝나길 기다려 `remove`는 부르는 쪽 몫) — 다른 기기에 떼어 띄운 프로세스를 그 기기에서 내리는 문 | `{"home", "found", "pid", "signalled"}` |

- **살았는지(`alive`)**: 그 기기에서 그 pid의 지금 시작 시각이 적은 `started`와 같을 때만 참 — pid가 다른 프로세스에 다시 쓰였으면(재사용) 거짓. 시작 시각은 등록 파일을 거를 때와 같은 방법으로 잰다(리눅스 `/proc/<pid>/stat`의 starttime, 그 밖 `LC_ALL=C TZ=UTC ps -o lstart=`).
- 자리: `<홈>/records/watch.json`(`{"pid", "started", "every", "written_at"}`) — 세션 기록과 같은 폴더지만 세션 id 꼴이 아닌 이름이라 `records` 목록에 섞이지 않는다. 쓰기는 세션 기록처럼 임시 파일에 쓴 뒤 이름 바꾸기. 홈이 없으면 `put`은 멈추고, `get`·`remove`는 "없음"으로 답한다.

**메모 — `note-get`·`note-put`** (그 프로세스가 다음 번으로 이어 갈 것): 그 프로세스가 볼 때마다 새 프로세스로 일하면(살핌 — `agent look`) 앞 번에서 이어 갈 것을 들고 있을 데가 없다. 그것을 적은 pid 와 함께 맡아 둔다. 뜻은 모른다(JSON 객체 하나).

| 명령 | 하는 일 | 결과 |
|---|---|---|
| `watch note-put --pid <프로세스 번호> --note <JSON 객체>` | 메모를 통째로 적는다(덮어쓴다). 홈이 없으면 멈춘다 | `{"home", "found": true, "pid", "note", "written_at"}` |
| `watch note-get --pid <프로세스 번호>` | 그 pid 가 적은 메모를 읽는다 — 다른 pid 가 적은 것(새로 뜬 프로세스)이거나 없으면 없음 | `{"home", "found", "note"}`(없으면 `note` null) |

- 자리: `<홈>/records/watch-note.json`(`{"pid", "note", "written_at"}`) — 기록(`watch.json`)과 따로 두어 `put`·`remove`와 서로를 덮지 않는다(읽고 고쳐 쓰는 사이 다른 프로세스가 `put`한 기록을 덮지 않게). 살핌 기록처럼 그때의 상태라 홈을 옮겨 담을 때(`copy`·`backup take`·`prints`) 빼고, 지우는 명령은 없다(적은 pid 로만 읽히므로 남아도 다음 프로세스가 읽지 않는다).
- 깨진 메모(JSON 아님·꼴 틀림)는 읽을 때 멈춘다.

### `copy --folder <옛> --exec-prefix … --to-folder <새> --to-exec-prefix …` (홈의 오래 남는 것을 다른 홈으로)

- 옛 홈(`--folder`의 홈, 그 기기는 `--exec-prefix`)의 **오래 남는 것**을 새 홈(`--to-folder`의 홈 — 이미 `open`으로 연 것, 그 기기는 `--to-exec-prefix`)으로 옮겨 담는다. 오래 남는 것(`libs/carry.py` `LASTING`): `projects`(대화 기록)·`file-history`·`todos`·`plans`(이어 쓰는 기록)·`records`의 오래 남는 기록(바로 아래 파일 가운데 세션 기록 `<id>.json`·살핌 기록 `watch.json`과 그 메모 `watch-note.json`·못 닫은 탭 `tabs-left.json`·임시 파일을 뺀 것 — 에이전트에 늘 더할 환경 `env.json`, 기록 자리를 빌려 쓴 쪽의 기록은 열지 않고 파일째). 그때의 상태 — 등록(`sessions`)·세션 기록(`records/<id>.json`)·살핌 기록(`records/watch.json`·`watch-note.json`)·띄움 스크립트·플러그인 설치·`settings.json`·`.claude.json`·입력 이력 — 은 옮기지 않는다(새 홈은 `open`이 그 자리의 경로·모음으로 만든다. 옛 홈을 통째로 옮기면 신뢰 등록·플러그인 자리가 옛 경로를 가리킨다).
- **대화 기록 폴더 이름**: Claude 는 작업 폴더의 실제 경로를 바꾼 이름의 폴더(`<홈>/projects/<열쇠>/`)에 대화 기록을 둔다. 열쇠 = 경로의 글자마다 영문·숫자는 그대로, 나머지는 `-`(BMP 밖 글자는 `--`) — 실제 홈의 폴더 이름들(밑줄·점·한글·빈칸이 든 경로)에서 확인. 옛 경로의 열쇠 폴더를 새 경로의 열쇠 이름으로 바꿔 담는다. `projects` 안 다른 폴더 열쇠(같은 홈을 다른 폴더에서 쓴 Claude 의 것, 탭 닻 자리에서 뜬 흔적)는 **대화 기록 파일(`*.jsonl`)이 들어 있을 때만** 이름 그대로 옮기고, 빈 것(`memory`만 든 것 등)은 두고 간다 — `prints`도 같은 고름으로 센다(옛 홈과 새 홈의 지문이 맞게). 실제 경로는 그 기기에서 푼다. 열쇠가 200자를 넘으면 멈춘다(긴 경로를 줄이는 규칙은 확인 못 함). 대화 기록 줄 안의 옛 `cwd` 값은 고치지 않는다.
- 옮기기: 옛 기기에서 `tar`로 묶어(맥의 `._*` 없이) 새 기기에서 홈 안 임시 폴더(0700)에 풀고, 열쇠 폴더 이름을 바꾼 뒤 제자리로 옮긴다. 받는 홈에 같은 것이 이미 있으면 아무것도 받지 않고 멈춘다. 옛 홈은 그대로.
- 결과 `{"from", "to", "key_from", "key_to", "entries"(옮긴 것 — `LASTING`의 이름 차례), "files"(받은 파일 수)}`. 홈이 하나라도 없으면 멈춘다.

### `prints [--id <세션 id> --bytes <수>]` (지문)

- 홈의 오래 남는 것의 파일마다 `{"sha256", "size"}`와 그 폴더의 열쇠: `{"home", "key", "files": {<홈 안 상대 경로>: …}}` — 옮기기 전후 양쪽에서 떠 견준다(부르는 쪽이 열쇠 폴더 이름을 맞춰 본다). 그 기기에서 `python3`으로 잰다.
- `--id <세션 id> --bytes <수>`: 그 세션 대화 기록 하나(이 폴더 열쇠 폴더에 있으면 그것, 아니면 아무 열쇠 폴더의 첫 것)의 `{"home", "id", "key", "path", "size"(지금 크기), "head_sha256"(앞 <수> 바이트의 지문, 그보다 작으면 null)}` — 이어 띄운 뒤 앞부분(옮겨 온 대화)이 그대로인지 본다. 없으면 `path`·`size`·`head_sha256` null. 읽기만 한다.

### `backup` — `put`·`show`·`take`·`drop` (홈 백업)

- 자리: **작업 경로의 부모 폴더** 아래 `.agent-home-backups/<작업 경로 폴더 이름>/` — `claude/`(홈)와 `backup.json`(`{"folder", "key", "written_at", "note"}`). 작업 경로(와 그 안의 홈)를 치워도 남는 자리이고, 폴더 경로만으로 정해져 작업 경로가 없어진 뒤에도 쓴다. 폴더는 주인만(0700). **그 기기에 폴더마다 최신 하나**.

| 명령 | 하는 일 | 결과 |
|---|---|---|
| `backup put [--note <JSON>]` | 홈 **전체**를 그 자리로 **이름만 옮긴다**(복사 아님). 옛 백업이 있으면 새것으로 바꾼다(새 자리에 다 옮긴 뒤 옛것을 비키고 지움 — 실패하면 홈을 되돌린다). 그 홈으로 살아 있는 Claude 가 있으면(이 폴더의 것이든 다른 폴더의 것이든) 멈춘다. 그 뒤 비게 된 `.agents/home`·`.agents`를 걷고, 그 저장소에 남은 홈이 없으면 무시 목록 줄도 지운다(`close`와 같다). `--note`는 맡겨 두기만 한다 | `{"path", "replaced", "written_at", "ignore_line"}` |
| `backup show` | 있는지와 표 | `{"found": true, "path", "folder", "key", "written_at", "note"}` 또는 `{"found": false, "path"}` |
| `backup take [--from-folder <폴더>]` | `--from-folder`(안 주면 `--folder`)의 백업에서 **대화와 설정만**(오래 남는 것 — `copy`와 같은 것) `--folder`의 홈(이미 열린 새 홈)으로 꺼낸다 — 대화 기록 폴더는 `--folder` 열쇠 이름으로. 백업한 홈을 그대로 다시 쓰지 않는다(그때의 프로세스 번호·살핌 기록 등은 안 온다). 백업은 그대로 | `{"from", "to", "key_from", "key_to", "entries", "files", "note"}` |
| `backup drop` | 그 자리를 지운다(비면 `.agent-home-backups`도) | `{"path", "removed"}` |

## 멈추는 경우 (종료 코드 2)

- 입력: `--folder`가 절대 경로가 아니다, `--exec-prefix`가 빈 칸 없는 문자열의 JSON 배열이 아니다, `--home`이 절대 경로가 아니다·`--folder` 없이 왔다·`open`·`close`·`backup`·`copy`에 왔다
- fill: 홈이 없다, `settings.json`이 JSON 객체가 아니다(고치지 않는다), 백업 자리에 이미 있다
- fence: 영역이 비었다·절대 경로다·`..`가 있다·작업 경로 자신이다, 도구가 Read·Edit 밖이다, 홈이 없다, `settings.json`·`permissions`가 JSON 객체가 아니다·`deny`·`claudeMdExcludes`가 목록이 아니다(고치지 않는다), 기록 `fence.json`이 깨졌다(지우지 않는다). 영역 자리가 작업 경로에 없거나 조상 폴더를 읽지 못하면 멈추지 않고 `notices`에 알린다
- open: 폴더가 없다, 홈이 이미 있다(덮어쓰지 않는다) — 아무것도 만들지 않음
- open: 폴더를 만든 뒤 멈춘 경우(예: "플러그인 설치 실패") — 홈은 지우지 않고 남겨 두며 된 것과 안 된 것을 알린다
- transcript: `--id`가 없거나 UUID 꼴이 아니다
- live: `--home`·`--cwd`가 절대 경로가 아니다, `--name`이 비었다, 등록 파일이 JSON이 아니다
- meta·state get: `--id` 없이 살아 있는 Claude가 둘 이상, 등록 파일이 JSON이 아니다, `--id`가 UUID 꼴이 아니다, 규칙 파일의 `combine`이 없거나 맞지 않다
- close: 그 홈으로 살아 있는 Claude가 있다, 무시 목록을 읽지 못했다
- state put·remove: `--id`가 없거나 UUID 꼴이 아니다, `--state`가 우리의 상태가 아니다, `--pid`가 1 이하, `--pid-exec-prefix`가 문자열의 JSON 배열이 아니거나 `--pid` 없이 왔다, put인데 홈이 없다
- terminal·token·result: `--outcome`이 done·failed·cancelled가 아니다, `--id`가 UUID 꼴이 아니다, put에 값이 빠졌거나 비었다, `--name`이 토큰 값처럼 생겼다, put인데 홈이 없다, 기록 파일이 JSON 객체가 아니다
- records: 기록 파일이 JSON 객체가 아니다
- copy: 옛 홈·새 홈이 없다, 새 홈에 받을 것이 이미 있다, 열쇠가 200자를 넘는다, 묶기·풀기 실패 · prints: `--id`·`--bytes`를 하나만 줬다
- backup: put 인데 홈이 없다·그 홈을 쓰는 Claude 가 살아 있다, take 인데 백업이 없다·새 홈이 없다, `--note`가 JSON 이 아니다
- watch: put 에 `--pid`·`--every` 가 없다, `--pid` 가 1 이하·살아 있지 않다, `--every` 가 양의 숫자가 아니다, put인데 홈이 없다, 기록 파일의 꼴이 틀렸다
- 실행 앞머리로 돌린 명령이 실패한 경우(길이 없다 등은 앞머리를 만든 쪽의 몫)

시험용 설정은 환경 변수 `AGENTS_AGENT_HOME_FILE`(presets/agent-home.json 대신)과 `AGENTS_AGENT_HOME_STATUS_FILE`(rules/status-map.json 대신)로, studio 모음 꼭대기는 `AGENTS_AGENT_HOME_MARKETPLACE_DIR`로 바꾸고, 세팅 파일은 임시 파일을 `STUDIO_SETTINGS`로 가리킨다.
