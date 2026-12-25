이 패키지는 `agent`가 부르는 안쪽 부품이다. 에이전트가 직접 부르지 않는다.

# worker-thread

작업 쓰레드는 재료를 건네받아 **띄워지는 대상**이다. 스스로 엮지 않고, **다른 패키지를 부르지 않고, 홈의 등록 파일도 읽지 않는다.** 상태를 읽는 명령은 없다(그것은 agent-home의 `state`). "정말 떴는지·끝났는지·일하는 중이면 기다릴지"는 부르는 쪽이 정한다.

부르는 꼴 — 저장소에서 바로 부를 때. 다른 패키지(`agent`)는 같은 플러그인 안의 `src/scripts/worker_thread/main.py`로 찾아 부른다(플러그인으로 설치해도 자리는 `${CLAUDE_PLUGIN_ROOT}/src/scripts/worker_thread/main.py`로 같다):

```
python3 plugins/agents/src/scripts/worker_thread/main.py <명령> …
```

## 실행 앞머리 (`--exec-prefix`, 모든 명령)

JSON 배열. **앞머리 argv 뒤에 셸 한 줄을 붙여 실행하면 그 기기에서 그 한 줄이 돈다.** 이 기기면 `["sh","-c"]`, 다른 기기면 ssh argv 같은 것. 한 줄은 `shlex.quote`로 감싼 낱말만으로 짜고, 표준 입력은 그 한 줄로 넘어간다.

## 터미널 프리셋 (`presets/terminals.json`)

```json
{"default": "orca",
 "presets": {"<이름>": {"tool": "orca", "open": [argv…], "handle": {"from": "json", "path": ["result","terminal","handle"]},
                        "close": [argv…], "gone": "…",
                        "anchor": {"list": [argv…], "rows": ["result","worktrees"], "path": "path"},
                        "attached": {"list": [argv…], "rows": ["result","terminals"], "handle": "handle",
                                     "orphaned": "orphaned", "worktree": "worktreePath", "tab": "tabId"},
                        "panes": {"list": [argv…], "rows": ["result","worktrees"], "each": "sessions",
                                  "key": "paneKey", "pid": "pid"},
                        "prepare": {"check": [argv…], "register": [[argv…], …], "notice": "…{root}…"},
                        "worktree": {"create": [argv…], "path": ["result","worktree","path"], "remove": [argv…]}}}}
```

| 열쇠 | 뜻 |
|---|---|
| `tool` | 그 기기에 있어야 하는 도구(`command -v`로 본다). 없으면 "이 기기에는 <도구> 가 없다"로 멈춘다 |
| `open` | 여는 argv. `{folder}`·`{anchor}`·`{title}`·`{command}`를 값으로 바꾼다. `{anchor}`를 쓰면 `start`·`resume`에 `--anchor`가 꼭 있어야 한다 |
| `handle` | 손잡이 얻는 법: `{"from":"json","path":[…]}`(여는 명령의 JSON 출력에서 그 길) 또는 `{"from":"stdout"}`(출력 그대로) |
| `close` | 닫는 argv. `{handle}`을 바꾼다 |
| `closed` | (고를 수 있음) 닫기가 종료 0 일 때 탭까지 닫혔다는 답의 꼴 `{"path": [JSON 길], "equals": 값}` — 닫기 출력의 그 길 값이 `equals`와 같아야 닫음. 없으면 종료 0 이 곧 닫음. 답이 없으면 닫았다고 하지 않고 `kept: "unconfirmed"`로 알린다(터미널이 탭의 프로세스만 끝내고 탭은 남긴 채 성공을 돌려줄 수 있다). orca는 `result.close.closeMode` = `"tab"`, tmux는 없음 |
| `gone` | (고를 수 있음) 닫기가 실패했을 때 출력에 이 글이 있으면 "탭이 이미 없다"로 보고 성공으로 친다. orca는 `terminal_handle_stale` |
| `anchor` | (`open`이 `{anchor}`를 쓰면 꼭) 그 터미널에 **보이는 자리**의 목록을 내는 argv와 JSON 길(`rows`), 줄마다 자리 열쇠(`path`). orca는 `orca worktree list --limit 10000 --json`의 `result.worktrees[].path` — Orca 사이드바에 올리는 워크트리 |
| `prepare` | (고를 수 있음, 없거나 `null`이면 할 것 없음 — tmux) 그 저장소에서 탭을 열 수 있게 하는 단계. `{root}`는 본 저장소 자리(준 자리가 든 git 저장소의 본 작업 경로). `check`가 종료 0이면 이미 됨(아무것도 안 한다 — 있는 등록의 설정도 바꾸지 않는다), 아니면 `register`를 차례로 돌리고 `notice`를 알린다. orca: `repo show --repo path:{root}` → 없으면 `repo add --path {root}`·`repo set --repo path:{root} --external-worktree-visibility hide`(새로 등록할 때만 바깥 작업 경로 숨김 — 아래 "닻"의 까닭) |
| `tty` | (고를 수 있음, 없거나 `null`이면 "물을 길 없음") 손잡이로 그 탭의 tty 를 묻는 argv(`{handle}`) — 표준 출력 첫 줄이 `/dev/…` 경로, 빈 출력이면 탭이 이미 없다. 옛 탭을 닫기 전에 셸만 남았는지 볼 때, 터미널과 무관한 길(아래 "옛 탭 닫기")로 tty 를 모를 때만 쓴다. tmux: `has-session` 뒤 `display-message -p -t <손잡이> '#{pane_tty}'`(세션이 없으면 빈 출력). orca: `null` — 손잡이로 tty 를 얻는 명령이 없다(대신 아래 `panes`) |
| `worktree` | (고를 수 있음, 없거나 `null`이면 워크트리를 만들지 않는다 — tmux) 터미널이 관리하는 워크트리(Orca 사이드바에 실제 가지로 보이는 자리)를 만들고 치우는 argv. `create`는 `{root}`(본 저장소)·`{name}`·`{base}`(갈라질 가지)로 새 가지의 워크트리를 만들고, 그 JSON 출력의 `path` 길이 만든 자리. 가지 이름은 터미널이 정한다(Orca는 사용자 접두를 붙인 새 가지만 만든다 — 있는 가지를 꺼내는 길이 없다). `remove`는 `{worktree}`를 치운다(Orca는 꺼내 있던 가지도 지우려 한다 — 부르는 쪽은 지키려는 가지를 먼저 다른 자리로 옮긴다). orca: `orca worktree create --repo path:{root} --name {name} --base-branch {base} --setup skip --no-parent --json`(부르는 자리를 부모로 적지 않는다), `orca worktree rm --worktree path:{worktree} --json`. 고를 수 있는 `find`는 `{root}` 저장소의 관리 워크트리 목록 argv와 JSON 길(`rows`), 줄마다 자리(`path`)·가지(`branch`) 열쇠 — 만들기 전에 같은 이름이 이미 있는지 본다(터미널은 이름이 겹치면 다른 이름을 말없이 붙인다). orca: `orca worktree list --repo path:{root} --limit 10000 --json`의 `result.worktrees[]`(`path`·`branch`) |
| `attached` | (고를 수 있음) 연 탭이 어디에 걸렸는지 보는 argv와 JSON 길, 줄마다 손잡이·orphaned·걸린 자리 열쇠, 고를 수 있는 제목 열쇠(`title` — 한 워크트리에 걸린 탭을 알릴 때)와 탭 id 열쇠(`tab` — 터미널 앱이 탭을 되살려 손잡이가 바뀌어도 그대로인 것. `pty:`로 시작하는 임시 값은 쓰지 않는다). orca는 `orca terminal list --json`의 `result.terminals[]`(`handle`·`orphaned`·`worktreePath`·`title`·`tabId`). 없으면 확인하지 않는다(tmux) |
| `panes` | (고를 수 있음) 탭 id 마다 셸의 pid 를 묻는 argv 와 JSON 길 — `rows` 줄마다 `each` 목록, 그 안의 `key`(`<탭 id>:<판 id>`)와 `pid`. `tty` 동작이 없는 터미널에서 옛 탭의 tty 를 아는 길. orca는 `orca diagnostics memory --json`(`paneKey`·`pid`) |

- 있는 프리셋: `orca`(기본) — `orca terminal create --worktree path:<닻> --title <이름> --command <한 줄> --json`(한 줄은 Orca가 탭의 로그인 셸에 넣어 돌린다 — 셸은 닻에서 시작하고 띄움 스크립트가 `--folder`로 들어가 Claude를 띄운다), 손잡이 `result.terminal.handle`, 닫기 `orca terminal close --terminal <손잡이> --tab`. `tmux` — `tmux new-session -d -s <이름> -c <폴더> -P -F '#{session_id}' <한 줄>`(ssh로 들어가 실행하므로 tmux 세션 밖일 수 있어 새 분리 세션으로 연다), 손잡이는 세션 id(`$7` 꼴), 닫기는 세션이 남아 있을 때만 `tmux kill-session`.
- **프리셋이 맡는 것은 열기와 닫기(와 그 둘을 돕는 읽기 — 보이는 자리·걸림·tty)뿐이다.** 터미널에 글을 쳐 넣는 명령(`orca terminal send`, `tmux send-keys` 등)은 두지 않는다. 글은 어느 터미널이든 `send`(소켓)로 보낸다.
- 어느 프리셋을 쓸지는 부르는 쪽이 건넨다(worker-thread는 기기를 모른다).

## 터미널이 멎거나 없을 때 (`alive`·`fallback`·`detached`)

실행은 터미널에 매이지 않는다 — 탭은 보는 창일 뿐이다. Orca 가 멎어도(`runtime_timeout`·답 없음) 없어도 띄우기·잇기·닫기는 돈다.

- **터미널 명령에 시간 한계** — 열기·닫기·목록·준비·tty 묻기 하나하나가 `AGENTS_WORKER_THREAD_TERMINAL_SECONDS`(운영 30초) 안에 끝나야 한다. 넘기면 프로세스 묶음을 끊고 실패로 본다. 다른 기기(앞머리가 `sh -c`가 아님)면 그 기기 쪽에서도 1초 늦은 한계로 끊는다(`timeout` 또는 `perl` — ssh 만 끊겨 그 기기의 명령이 남지 않게). 관리 워크트리 만들기·치우기(`worktree-create`·`worktree-remove`)는 한계가 없다 — git 작업이 커서 30초 안에 끝난다고 볼 수 없고, Orca 가 멎었을 때 걸리는 것은 그 명령을 부른 쪽뿐이다.
- **살아 있나 먼저 묻기** — 프리셋의 `alive`(`{check, path, equals, errors, fallback}`)가 있으면 열기 전에 `check`(orca: `orca status --json`의 `result.runtime.reachable`이 참)를 `AGENTS_WORKER_THREAD_ALIVE_SECONDS`(5초) 안에 묻는다. 도구가 없거나·답이 없거나·`errors`의 글(`runtime_timeout`·`runtime_unavailable`)이 나오면 멎은 것으로 보고 그 기기의 ptyhost 자리(`$STUDIO_PTY_DIR`, 없으면 `~/.cache/studio-pty`)에 표지 `down.<프리셋>`을 남긴다 — 표지가 `AGENTS_WORKER_THREAD_DOWN_SECONDS`(120초)보다 젊으면 다시 묻지 않고 바로 죽은 것으로 본다(멎은 Orca 를 명령마다 30초씩 기다리지 않게). 여는 도중 멎은 것이 드러나도(시간 한계·실패한 답의 `errors` 글 — 종료 0 인 답은 보지 않는다: 목록에 탭 제목·화면 글이 실려 와 그 글이 보일 수 있다) 같다. 표지는 멎은 것을 새로 알았을 때만 찍는다 — 표지가 젊어 죽은 것으로 본 때 다시 찍으면 띄우기가 이어지는 동안 표지가 늘 새것이라 돌아온 Orca 로 끝내 돌아가지 않는다.
- **fallback** — 멎은 프리셋은 `fallback` 프리셋(`detached`)으로 연다. `detached`는 플러그인의 `src/scripts/libs/ptyhost.py`(표준 라이브러리만)로 한 줄을 제 pty 에서 돌린다 — 데몬이 된 주인 프로세스가 출력을 늘 빼내(상한 있는 로그) 아무도 보지 않아도 Claude 가 출력에 막히지 않는다. 손잡이는 그 자리 폴더(`<ptyhost 자리>/<12자>`), 닫기는 `close`(남은 것이 끝나면 자리도 걷힌다), 보기는 `python3 <ptyhost.py> attach <손잡이>`(Ctrl-] 로 빠짐) — 결과 `notices`에 그 명령이 한 줄로 실린다(`notice` 글). 자식 환경에서 `CLAUDE*`·`ANTHROPIC_*`·`STUDIO_*`·`ORCA_*`와 터미널 표지(`TMUX`·`TERM_PROGRAM` 등)는 빼고 `TERM`은 `xterm-256color`, 부른 쪽이 무시로 둔 신호(`SIGPIPE` 등)는 기본으로 돌려준다. 자리에는 부팅 표지와 프로세스 시작 시각을 적어, 재부팅 뒤 남은 자리의 pid 가 남의 것이면 죽은 것으로 보고 신호를 보내지 않는다(`prune`으로 걷고, `open`도 열기 전에 오래된 죽은 자리를 걷는다). 다른 기기에서는 이 기기의 플러그인 경로가 없을 수 있어 그 기기의 ptyhost 자리 아래 `bin/ptyhost-<글 해시>.py`에 사본을 놓고(없을 때만) 그 경로로 부른다(`notices`의 attach 명령도 그 경로).
- **돌아가기** — `detached`에는 `back: "orca"`가 있어 `--terminal detached`로 콕 집어 열라고 해도 Orca 가 살아 있으면 Orca 탭으로 연다(의도 — `detached`는 멎은 동안의 대신이지 고르는 터미널이 아니다. 멎었던 동안 연 것만 분리된 채로 남는다).
- **늦은 탭이 둘째를 띄우지 않게** — 멎은 Orca 가 시간 한계 뒤에 탭을 늦게 열어도 같은 것이 둘 돌지 않는다. 띄움 스크립트를 놓을 때마다 새 주인 표(nonce)를 자리의 `owner`에 적고 탭의 한 줄에 인자로 준다(`sh <자리>/launch.sh <표>`). 띄움 스크립트는 시작할 때·기다리는 고리마다·토큰을 본 뒤 `owner`가 제 표가 아니면 끝난다 — 다시 놓은 뒤 늦게 뜬 옛 탭은 먼저 돌고 있었어도 새 주인에게 자리를 넘긴다. 같은 표로 둘이 돌면(같은 한 줄을 두 번) pid 파일의 산 것이 이긴다.
- **닫기** — 멎은 터미널의 탭은 닫기를 부르지 않고(멎은 명령을 기다리지 않게) `notices`에 "터미널이 응답하지 않아 탭 … 을 닫지 않았다 — 터미널이 돌아오면 손으로 닫는다"로 알린다. 실행(띄움 스크립트·Claude)은 그와 상관없이 끝낸다.
- **resume** — 기다리던 탭의 터미널이 멎었으면(`alive` 거짓, `fallback`이 있는 프리셋) 그 탭에서 잇지 않고 새 탭(`detached`)으로 바꿔 끼운다(`replaced_reason: "down"`). 옛 띄움 스크립트는 끝내고 옛 탭은 위 닫기처럼 알린다.

## 닻 (탭을 걸 자리)

Orca는 자기가 아는 워크트리(`orca worktree list`)만 사이드바에 올린다. `git worktree`로만 만든 작업 경로는 그 저장소의 바깥 작업 경로 보이기(`externalWorktreeVisibility`)가 `hide`이면 사이드바에 없다 — 그 자리를 `path:`로 주어 탭을 열면 Orca는 탭을 열어 그 자리에 걸지만(`orphaned: false`, `worktreePath`가 그 자리) 사이드바 어디에도 보이지 않는다(실제 확인. 결함 보고에서는 그런 탭이 `orphaned: true`로 보였다 — 어느 쪽이든 "보이지 않음"으로 본다). 그래서 탭은 **닻** — 사이드바에 보이는 워크트리의 꼭대기 — 아래에 열고, 그 안에서 작업 폴더로 들어가 띄운다.

- 닻 고르기는 부르는 쪽(`agent`)이 후보를 차례로 `anchor`에 묻는다. 보이는지 판정은 프리셋의 `anchor` 목록으로 이 패키지가 한다.
- Orca는 등록된 저장소만 안다 — 새로 준비한 기기의 저장소는 사이드바에 없어 닻이 없다. 부르는 쪽은 닻을 묻기 전에 `prepare`로 그 기기의 본 저장소를 준비한다(등록됐으면 그대로).
- **연 뒤 확인**: 프리셋에 `attached`가 있으면 연 탭의 손잡이를 터미널 목록에서 찾아(최대 3초, `AGENTS_WORKER_THREAD_ATTACH_SECONDS`), `orphaned`가 아니고 걸린 자리가 `anchor` 목록에도 있어야 "보인다"로 친다. 아니면 이번에 연 탭을 닫고(띄움 스크립트·띄움 자리도) 멈춘다. 모델·첫 지시·토큰은 이 확인을 지난 뒤에 놓는다 — 보이지 않는 탭에 토큰이 닿지 않는다.
- tmux는 닻이 필요 없다(`open`이 `{folder}`만 쓴다). `anchor`는 첫 후보를 그대로 돌려준다.

## 띄움 스크립트

탭에는 `claude …`를 바로 넣지 않고 **띄움 스크립트**를 돌리는 한 줄(`sh <띄움 자리>/launch.sh`)만 넣는다. 띄움 스크립트는 토큰이 오면 Claude를 띄우고, **Claude가 끝나도 스스로 끝나지 않고** 다음 토큰을 기다렸다가 같은 탭에서 `claude --resume <세션 id>`로 이어 띄운다. 그래서 다시 띄워도 탭의 옛 출력이 남는다. 폴더·홈·이름·세션 id는 띄움 스크립트가 처음부터 안다(놓을 때 `shlex.quote`로 박아 넣는다).

- **띄움 자리**: 세션마다 하나, `<홈>/worker-thread/<세션 id>/`(0700). 안에 `launch.sh`(띄움 스크립트), `pid`(띄움 스크립트가 스스로 적는 자기 pid), `tty`(띄움 스크립트가 스스로 적는 제 탭의 tty — `tty` 명령, tty 가 없으면 두지 않는다), `phase`(`waiting` 토큰을 기다림 · `running` Claude가 돎 — 읽을 때는 마지막 줄만 보고, 비었으면 `running`, 모르는 값이면 띄움 스크립트에 `sleep` 말고 도는 자식이 있을 때만 `running`으로, 없으면 `waiting`으로 친다), `ended`(탭이 살아 있는 채 끝난 claude 의 종료 코드 — 다음에 띄울 때 지운다. 탭을 잃고 끝났거나 tty 없이 시작했으면 없다), 그리고 건넬 때만 `token`·`prompt`·`model`.
- **판 표시**: 띄움 스크립트를 놓을 때 그 판(띄움 스크립트 틀 글의 sha256 앞 12자, `LAUNCHER_VERSION`)을 같은 자리의 `version`에 적는다. 돌고 있는 띄움 스크립트는 파일을 다시 써도 바뀌지 않으므로, 띄움 스크립트를 고친 뒤 기다리던 옛 판 탭을 그대로 다시 쓰면 고친 것이 적용되지 않는다 — 그래서 `resume`이 판을 견준다(아래).
- **권한 모드**: claude 실행 줄에 늘 `--dangerously-skip-permissions --permission-mode bypassPermissions`를 박는다 — 홈 settings의 `defaultMode`가 무엇이든 띄우는 모든 길(start·resume·restart·rotate·move·restore — 모두 이 띄움 스크립트)이 같은 모드로 뜬다. 모드가 갈리면 세션끼리 글 받기에 허락 창이 뜬다. 세션 안에서 Shift+Tab·plan 모드로 바꾸는 것은 막지 못한다.
- **모델**: claude 실행 줄에 늘 `--model <값>`을 박는다(홈 settings의 `model`은 `/model` 한 번에 바뀌어 믿지 않는다). 값은 `start`·`resume`의 `--model`(꼭)로 받아 띄울 때마다 토큰보다 먼저 `model` 파일로 놓고, 띄움 스크립트가 읽자마자 지운다 — 기다리던 탭에 이어 띄울 때도 그때 건넨 값으로 뜬다. `model`이 없으면 띄우지 않고 토큰을 버린 뒤 다음 토큰을 기다린다. fable을 담은 값(대소문자 무시, `claude-fable-…` 포함)은 아무것도 놓기 전에 거절한다("fable은 띄우지 않는다 — 설정의 model을 고쳐라").
- **토큰이 닿는 법**: 토큰은 표준 입력으로만 받아, 띄움 자리 안의 0600 임시 파일(`.token.XXXXXX`)에 쓴 뒤 이름 바꾸기로 `token`에 놓는다(띄움 스크립트가 반쯤 쓰인 파일을 읽지 않는다). 첫 지시가 있으면 토큰보다 먼저 `prompt`에 같은 방법으로 놓는다.
- **살피기**: 띄움 스크립트는 `token` 파일이 있는지 **1초마다** 본다(`AGENTS_WORKER_THREAD_POLL_SECONDS`). 보이면 `CLAUDE_CODE_OAUTH_TOKEN="$(cat token; rm -f token)"`로 읽자마자 지우고, `prompt`도 읽고 지운 뒤 Claude를 띄운다. 처음(`start`)은 `--session-id <세션 id>`, 그다음부터는 늘 `--resume <세션 id>`.
- **살아 있는지 아는 법**: `pid` 파일의 프로세스가 있고(`ps -p`), 그 명령 줄에 `<띄움 자리>/launch.sh`가 들어 있을 때만 산 것으로 본다(pid가 다른 프로세스에 다시 쓰인 경우를 거른다). 그다음 `phase`로 기다리는지·돌리는지 가린다.
- 토큰 값은 명령 글·argv·탭 화면·Orca 기록·띄움 스크립트 글에 글자로 남지 않는다. 값은 claude 프로세스의 환경 변수로만 들어간다 — 같은 사용자의 `ps eww`처럼 환경을 보이는 도구에는 보인다.
- 띄움 스크립트는 INT를 `:`로 받아 넘기고(탭에서 Ctrl-C로 띄움 스크립트가 끝나지 않게, claude에는 기본 동작이 간다), 탭이 닫히면 HUP으로 끝난다.
- **탭을 잃으면 끝난다**: claude가 앞단인 동안 탭이 끊기면 띄움 스크립트는 HUP을 받지 않고 남는다. 그래서 시작할 때 tty가 있었으면 claude가 끝난 뒤와 기다리는 고리마다 그 tty가 살아 있는지 보고, 없어졌으면 `pid`·`phase`·`tty`를 지우고 끝난다 — 다음 `resume`은 새 탭을 연다(탭 없는 자리에서 claude가 뜨지 않게). tty 없이 시작한 것은 그대로 기다린다. 화면에 내는 글은 모두 서브셸(`say`)에서 낸다 — 탭이 없어 쓰지 못한 글이 셸의 출력 버퍼에 남으면 다음에 쓰는 `phase` 파일에 섞인다.
- **claude는 탭의 앞단 우두머리로 뜬다.** 띄움 스크립트는 claude를 띄울 때만 셸의 작업 제어(`set -m`)를 켜고 끝나면 끈다. claude가 도는 동안 `ps -o pid,pgid,tpgid,comm -t <tty>`에서 claude의 PGID = claude의 pid = 그 tty의 TPGID이고, claude가 끝나면(SIGTERM·비정상 종료 모두) 셸이 앞단을 되찾아 정지(T) 없이 다음 토큰을 기다린다. Ctrl-C·창 크기 바뀜은 앞단인 claude에 간다. 까닭: 띄움 스크립트가 앞단이면(`zsh → sh launch.sh → claude`, TPGID가 sh) Orca 사이드바의 에이전트 수에 잡히지 않았다 — Orca가 탭 앞단 프로세스로 에이전트를 알아보는 것으로 보인다(추정, 명령으로 확인할 길 없음). 기다리는 동안 작업 제어를 끄는 까닭: 켜 두면 기다림의 `sleep`도 하나씩 앞단을 받아, 탭이 닫힐 때 띄움 스크립트가 HUP을 못 받고 남는 일이 있었다(시험 중 확인). macOS `/bin/sh`(bash 3.2)·`/bin/dash`에서 시험한다(dash는 tty가 없으면 "job control turned off"를 내고 그냥 띄운다).
- claude가 스스로 멈추면(Ctrl-Z로 SIGTSTP) 띄움 스크립트가 기다린 채 탭이 멈춘다 — 고치기 전과 같다(다루지 않음).

## 명령

### `prepare --path <자리> [--terminal <프리셋>] --exec-prefix <JSON 배열>`

그 기기에서 그 저장소에서 탭을 열 수 있게 준비한다(프리셋의 `prepare`). 결과: `{"terminal", "root": "<본 저장소>"|null, "prepared": "none"|"present"|"registered", "notices": [<글>…]}` — `registered`면 `notices`에 "Orca에 저장소를 등록했다(<자리>, 바깥 작업 경로 숨김)". 등록이 실패하거나 git 작업 경로가 아니면 멈춘다.

### `worktree check|find|create|remove … [--terminal <프리셋>] --exec-prefix <JSON 배열>`

터미널이 관리하는 워크트리를 다룬다(프리셋의 `worktree`). `check` → `{"terminal", "can": true|false}`(그 프리셋에 `worktree`가 있고 그 기기에 도구가 있는가). `find --path <저장소 안 자리> --name <이름>` → `{"terminal", "root", "checked": true|false, "found": null | {"path", "branch", "tabs": [{"handle", "title"}]}}` — 그 저장소에 자리의 끝 이름이 `<이름>`인 관리 워크트리가 이미 있으면 그 자리·가지(`refs/heads/`를 뗀 이름)·걸린 탭(orphaned 는 빼고). 본 작업 경로 자신은 셈하지 않는다. 프리셋에 `worktree.find`가 없으면 볼 길이 없어 `checked: false`. `create --path <저장소 안 자리> --name <이름> --base <가지>` → `{"terminal", "root": "<본 저장소>", "path": "<만든 워크트리>"}` — 만든 가지 이름은 돌려주지 않는다(부르는 쪽이 그 자리에서 git으로 읽는다). `remove --worktree <자리>` → `{"terminal", "removed": true}`. 프리셋에 `worktree`가 없으면(tmux) "워크트리를 만들지 않는다"로 멈춘다.

### `anchor --path <후보> [--path <후보> …] [--handle <옛 탭 손잡이>] [--terminal <프리셋>] --exec-prefix <JSON 배열>`

후보를 차례로 보고, 그 기기에서 후보가 든 git 작업 경로의 꼭대기(`git rev-parse --show-toplevel`)가 프리셋의 보이는 자리 목록에 있는 첫 것을 `anchor`로 돌려준다. 아무것도 아니면 `anchor`는 null(종료 코드 0 — 멈출지는 부르는 쪽이 정한다). `--handle`(이어 띄울 때 옛 탭)을 주면 그 탭이 터미널 목록에서 걸린 자리를 맨 앞 후보로 둔다 — 교대·다시 띄움이 새 탭을 열어도 옛 탭이 있던 워크트리를 잇는다(그 탭이 목록에 없거나 `orphaned`거나 보이지 않는 자리면 후보 차례 그대로).

결과: `{"terminal", "needed": true, "anchor": "<꼭대기>"|null, "checked": [{"path", "top": "<꼭대기>"|null, "visible"}]}`. 프리셋이 닻을 쓰지 않으면 `{"needed": false, "anchor": <첫 후보>, "checked": []}`.

### `start --folder <폴더> --home <홈> --name <이름> --session-id <UUID> --model <모델> [--prompt <첫 지시>] [--terminal <프리셋>] [--anchor <닻>] [--env <이름=값>]… --exec-prefix <JSON 배열>`

토큰은 **표준 입력으로만** 받는다(인자 없음). 새 탭·새 대화.

`--env <이름=값>`(되풀이 가능): 이번 띄움에서 Claude 에 더할 환경 하나. 뜻은 모르고 넘기기만 한다(agent 가 `STUDIO_REACH`를 넘긴다). 이름은 셸 변수 꼴, 값은 한 줄 — 아니면 무엇도 하기 전에 멈춘다. 토큰처럼 띄움 자리의 `env` 파일(0600, 임시 파일 뒤 이름 바꾸기, 한 줄에 하나)로 건너가고 띄움 스크립트가 읽자마자 지운 뒤 `env <이름=값>… claude …`로 띄운다(띄울 때마다 건넨 것만 — 이어 띄울 때 안 건네면 없다). 비밀값은 넣지 않는다(토큰은 따로).

1. 프리셋의 도구가 그 기기에 있는지, 프리셋이 닻을 쓰면 `--anchor`(절대 경로)가 있는지 본다. 그 세션의 띄움 스크립트가 이미 살아 있으면 멈춘다(이어 띄우기는 `resume`).
2. 띄움 자리에 띄움 스크립트를 놓는다(`--session-id`로 띄우는 꼴).
3. 프리셋의 여는 명령으로 새 탭을 닻 아래에 열어 띄움 스크립트를 돌린다. 열기에 실패하면 띄움 자리를 걷고 멈춘다.
4. 연 탭이 보이는 자리에 걸렸는지 본다(위 "닻"). 아니면 탭을 닫고 멈춘다.
5. 모델·첫 지시·토큰을 놓는다.

결과: `{"launched": true, "tab": "new", "terminal": "<프리셋>", "handle": "<손잡이>", "tab_id": "<탭 id>"|null, "folder", "home", "name", "session_id", "model", "launcher": "<띄움 자리>", "anchor": "<닻>"|null, "worktree": "<탭이 걸린 자리>"|null, "replaced": null, "replaced_reason": null, "old_tab": null, "notices": []}`.

`--session-id`(UUID, 대문자는 소문자로 맞춘다)는 꼭 준다 — 등록 파일의 sessionId와 대화 기록 파일 이름(`<세션 id>.jsonl`)이 그 값이 되고(Claude Code 2.1.328에서 확인), 띄움 자리도 이 값으로 가린다.

### `resume` (`start`와 같은 인자(`--env` 포함) + `[--handle <옛 탭의 손잡이>] [--tab-id <옛 탭의 탭 id>] [--old-tty <tty>]`, 토큰은 표준 입력)

`--handle`: 부르는 쪽 기록에 있는 그 세션의 탭. `--old-tty`: 부르는 쪽이 방금 내린 Claude 가 돌던 tty(`stop` 결과의 `tty`) — 옛 탭을 볼 길(아래 "옛 탭 닫기").

같은 대화를 이어 띄운다(`claude --resume <세션 id>`). `--prompt`가 있으면 이어 띄울 때 넣는다.

- 그 세션의 띄움 스크립트가 **토큰을 기다리고 있고** `--handle`을 주었으면, 그 탭이 보이는 자리에 걸렸는지 먼저 본다(위 "닻"의 연 뒤 확인과 같은 판정). **보이지 않으면**(닻 없이 작업 폴더에 건 옛 탭) 다시 쓰지 않는다 — 닻이 없으면 닫기 전에 멈추고, 있으면 그 탭을 `close`처럼 닫은 뒤(띄움 스크립트를 끝내고 띄움 자리를 걷고 탭을 닫음) 새 탭으로 띄운다. 결과의 `replaced`는 닫은 옛 손잡이. 터미널 목록에 그 손잡이가 없으면 판정하지 않고 다시 쓴다.
- 기다리는 띄움 스크립트의 **판이 지금 코드의 판과 다르거나 판 표시가 없으면**(옛 판) 다시 쓰지 않고 위와 같은 길로 바꿔 끼운다 — 옛 띄움 스크립트를 끝내고 그 탭을 닫은 뒤(손잡이가 없으면 띄움 스크립트만 끝낸다) 닻 아래 새 탭에서 새 판으로 `--resume`. 탭은 두고 프로세스만 갈아타는 길은 탭에 글을 쳐 넣어야 해서 쓰지 않는다. 결과의 `replaced_reason`은 바꿔 끼운 까닭 — `hidden`(옛 탭이 안 보임)·`anchor`(옛 탭이 보이지만 준 `--anchor`가 아닌 워크트리에 걸림 — 그 닻 아래 새 탭으로 옮긴다)·`launcher`(띄움 스크립트 판 다름), 바꿔 끼우지 않았으면 null.
- 그 밖에 띄움 스크립트가 **토큰을 기다리고 있으면** 그 탭에 토큰을 넘긴다(새 탭을 열지 않는다). 5초 안에 집어 가지 않으면 토큰·첫 지시를 거둬들이고 멈춘다. 결과의 `tab`은 `"reused"`, `terminal`·`handle`은 null(손잡이는 부르는 쪽이 이미 가진 것).
- 띄움 스크립트가 **없으면**(탭이 닫혔거나 띄움 스크립트가 끝남) `start`처럼 새 탭(닻 아래)에 띄움 스크립트를 넣고 처음부터 `--resume`으로 띄운다. `tab`은 `"new"`, 새 손잡이를 돌려준다.
- 띄움 스크립트가 아직 Claude를 돌리는 중이면 멈춘다(먼저 `stop`).

### 옛 탭 닫기 (`resume`·`close`·`stop --close-tab`)

손잡이를 건네받은 탭(부르는 쪽 기록에 있는 탭)만 닫는다 — 이름·제목으로 찾지 않는다. 그 손잡이가 목록에 없거나 닫기가 `gone`이면, 건네받은 `--tab-id`와 탭 id가 같은 줄 하나를 찾아 새 손잡이로 **셸만 남았는지 새로 보고** 닫는다(결과의 `handle`은 새 손잡이). 닫기 전에 **셸만 남았는지** 본다. 판정은 터미널과 무관한 길부터:

1. tty 를 알면(띄움 스크립트가 띄움 자리에 적은 `tty`, 또는 `resume --old-tty`) 그 tty 에 붙은 프로세스를 그 기기에서 OS 로 본다(`ps -o stat=,args= -t <tty>`, 좀비 빼고). 모두 맨 셸(명령 이름이 `sh`·`bash`·`zsh`·`dash`·`fish`·`ksh`·`mksh`·`tcsh`·`csh`이고 뒤 낱말이 모두 `-`로 시작 — `sh launch.sh`는 아니다, `login`은 감싸는 것이라 통과)이거나 아무것도 없으면(tty 장치가 없어도) 셸만이다. 방금 띄움 스크립트를 끝냈으면 그 자식(기다림의 `sleep`)이 사라지길 END 초 안에서 다시 본다.
2. tty 를 모르지만 그 탭의 띄움 스크립트가 이때까지 살아 있었으면(방금 끝냈다) 셸만으로 친다 — 그 셸은 띄움 스크립트를 돌리느라 사람이 다른 것을 칠 수 없었다.
3. 프리셋의 `tty` 동작으로 tty 를 물어 1처럼(빈 출력이면 이미 없음 — 조용히 건너뛴다). 그 동작이 없으면 `panes`로 탭 id 의 셸 pid 를 얻어 그 tty 를 1처럼(판이 여럿이면 볼 수 없음).
4. 프리셋의 `attached` 목록에 그 손잡이가 없으면 이미 없음(목록이 통째로 비었으면 볼 수 없음).
5. 그 밖은 볼 수 없음.

도는 것이 있으면 "탭 <손잡이> 에 아직 도는 것이 있어 닫지 않았다(<명령 줄>) — 끝난 뒤 손으로 닫는다", 볼 수 없으면 "탭 <손잡이> 은 셸만 남았는지 확인할 수 없어 닫지 않았다(<까닭 — 이 터미널은 셸만 남았는지 물을 길이 없다 등>) — 셸만 남았으면 닫아도 된다", 닫기 명령이 실패하면 "탭을 닫지 못했다(…)", 닫기가 종료 0 인데 프리셋 `closed`의 답이 없으면 "탭 <손잡이> 닫기 명령은 성공했지만 탭까지 닫았다는 답이 없다(<출력>) — 프로세스만 끝났을 수 있다, 탭이 남았으면 손으로 닫는다" — 모두 `notices`로 알리고 멈추지 않는다. 탭 결과의 `kept`는 `busy`·`unknown`·`unconfirmed`·null.

`stop --close-tab`·`close`에서 띄움 스크립트가 **토큰을 기다리고 있으면**(`running`이면 끝 시간 안에서 기다림이 되길 본다) 띄움 스크립트를 끝내기 **전에** 탭을 닫는다 — 손잡이가 살아 있을 때. tty 를 알면 띄움 스크립트와 그 자식을 뺀 나머지가 셸만인지 본다(사람이 띄운 작업이 있으면 닫지 않음). 그 밖(손잡이 없음·기다림이 아님·셸만 아님)은 옛 차례 — 띄움 스크립트를 끝낸 뒤 위 판정으로 닫는다. 까닭: 탭의 프로세스가 띄움 스크립트와 함께 끝나는 터미널에서는 끝낸 뒤에는 손잡이가 죽어, 닫기가 탭을 못 찾고 프로세스만 끝낸 채 성공을 돌려줄 수 있다.

`resume`에서 옛 탭(`--handle`)은 **새 탭이 뜬 것을 확인한 뒤에** 닫는다 — 바꿔 끼울 때(`replaced`)는 옛 띄움 스크립트만 먼저 끝내고(같은 띄움 자리를 새 탭이 쓴다) 탭은 새 탭 뒤에, 띄움 스크립트가 없어 새 탭을 열 때는 기록에 남은 옛 탭을 새 탭 뒤에. 새 탭이 못 뜨면 옛 탭은 그대로다. 기다리는 탭을 그대로 다시 쓰면(`reused`) 닫을 것이 없다. `--handle`이 없는데 `--old-tty`가 있으면(손으로 연 탭에서 돌던 Claude) 닫지 않고 "옛 탭(tty <tty>)은 탭 기록이 없어(손으로 연 탭) 닫지 않았다 — 셸만 남았으면 닫아도 된다"를 알린다. 결과에 `old_tab`(`{terminal, handle, closed, gone, kept}` 또는 null)·`notices`.

### `send --socket <소켓 경로> --text <글> --from <보내는 쪽> --exec-prefix <JSON 배열>`

떠 있는 Claude의 받은 편지함 유닉스 소켓(agent-home `meta`의 `socket`)에, 그 소켓이 있는 기기에서(`python3`) 줄 단위 JSON 한 줄을 쓴다:

```json
{"type":"user","message":{"role":"user","content":"<글>"},"from":"<보내는 쪽>","msg_id":"<uuid>"}
```

결과: `{"sent": true, "socket", "msg_id", "reply"}`(`reply`는 받는 쪽이 돌려준 것, 없으면 null). 전달 확인은 부르는 쪽의 일이다(대화 기록에 `origin.msg_id`로 남는다). 글에 자기 주장 표시(`from-mode` 등)는 넣지 않는다 — 권한 건너뛰기로 뜬 쪽이 붙잡아 두는 것은 받는 쪽 설정(`crossSessionInbound: "accept"`)으로 푼다. 인증 줄(`{"type":"auth",…}`)은 보내지 않는다(맥에서 없어도 받았다).

### `stop [--pid <pid> [--kill]] [--close-tab --home <홈> --session-id <UUID> [--terminal <프리셋>] [--handle <손잡이>] [--tab-id <탭 id>]] --exec-prefix <JSON 배열>`

Claude에 SIGTERM을 보내 곱게 끝내고 끝날 때까지(최대 30초) 기다린다. 기다림이 다하면 멈춘다 — 다만 `--kill`(부르는 쪽이 청할 때만 — `agent`의 `restart`·`rotate`처럼 내렸다 다시 띄우는 길)이면 그 뒤 직계 자식(백그라운드 셸 등, Claude 가 끝나며 거두던 것)에 SIGTERM, Claude 에 SIGKILL 을 보내고 같은 만큼 더 기다린다(`process: "killed"`, 그래도 살아 있으면 멈춘다) — SIGTERM 을 받고도 30초 안에 끝나지 않은 Claude 가 내려간 채 남아 새 세션이 뜨지 않았다(2026-12-07). 이미 없으면 그대로 성공. 보내기 전에 그 프로세스의 tty(제어 터미널, OS `ps -o tty=`)를 읽어 결과 `tty`로 낸다(없으면 null) — 부르는 쪽이 이어 띄울 때 옛 탭을 볼 길로 `resume --old-tty`에 건넨다. 글을 쳐 넣어 끝내지 않는다. 일하는 중이면 기다릴지는 부르는 쪽이 정한다.

- 기본(`--close-tab` 없음): **Claude에만**. 탭과 띄움 스크립트는 남는다(띄움 스크립트는 다음 토큰을 기다린다 — `agent`의 `restart`·`rotate`가 같은 탭에서 잇는 길). 결과: `{"pid", "process": "ended"|"killed"|"already-gone", "tty"}`.
- `--close-tab`(`--home`·`--session-id` 꼭): Claude가 끝난 뒤 `close`와 같은 차례로 띄움 스크립트를 끝내고(SIGTERM, 5초 — 기다리던 띄움 스크립트면 그 전에 탭부터) 띄움 자리를 걷고 손잡이의 탭을 셸만 남았을 때 닫는다(위 "옛 탭 닫기") — `agent stop`의 길. 다만 **닫지 못한 것은 멈추지 않고** `notices`로 알린다(종료 코드 0): 탭 닫기 명령이 실패했다(띄움 스크립트는 끝났다) · `--handle`이 없다(닫을 탭의 기록이 없음 — 띄움 스크립트만 끝낸다) · 띄움 스크립트가 5초 안에 끝나지 않았다(탭은 닫지 않는다). 탭이 이미 없으면(`gone`) 알림이 아니다. Claude가 이미 없으면 `--pid`를 빼도 된다. 탭에 다른 것이 돌거나 볼 수 없으면 닫지 않고 알린다(위 "옛 탭 닫기"). tmux는 프리셋의 닫기(`tmux kill-session`, 세션이 남아 있을 때만)로 그 세션을 닫는다. 결과: `{"pid"|null, "process"|null, "tab": {"launcher": "ended"|"absent"|"alive", "terminal", "handle", "closed", "gone"}, "notices": [글…]}`.
- `--home`·`--session-id`·`--terminal`·`--handle`은 `--close-tab`과 함께만 쓴다(아니면 멈춘다).

### `ended --home <홈> --session-id <UUID> --exec-prefix <JSON 배열>`

그 세션의 claude 가 탭이 살아 있는 채 끝났으면 `{"code": <종료 코드>}`, 모르면(아직 돎·탭을 잃음·tty 없음·`ended`를 남기지 않는 옛 띄움 스크립트) `{"code": null}`. 사람이 세션 안에서 끝내면(`/exit`·Ctrl-C 두 번·Ctrl-D 두 번) 0, SIGTERM 143, SIGHUP 129 — 탭이 끊긴 claude 도 0으로 끝날 수 있어 탭이 살아 있을 때만 적는다.

### `close --home <홈> --session-id <UUID> [--terminal <프리셋>] [--handle <손잡이>] [--tab-id <탭 id>] --exec-prefix <JSON 배열>`

탭 닫기. 그 세션의 띄움 스크립트가 기다리고 있으면 탭부터 닫고(위 "옛 탭 닫기"), 띄움 스크립트가 살아 있으면 SIGTERM으로 끝내고(5초 안에 끝나야 한다, 좀비는 끝난 것), 띄움 자리를 걷고(우리가 둔 파일만 지우고 빈 폴더만 걷는다), 손잡이가 있으면 셸만 남았을 때 프리셋의 닫는 명령으로 탭을 닫는다(위 "옛 탭 닫기" — 못 닫은 것은 `notices`). 탭이 이미 없으면(프리셋의 `gone`) 성공으로 친다.

결과: `{"launcher": "ended"|"absent", "terminal", "handle", "closed", "gone", "kept", "notices"}`.

### `tab {id|close} --handle <손잡이> [--terminal <프리셋>] [--tab-id <탭 id>] --exec-prefix <JSON 배열>`

세션과 무관하게 탭 하나만 본다(띄움 스크립트·띄움 자리는 건드리지 않는다). `id` — 그 손잡이의 탭 id 를 목록에서 읽기만: `{"terminal", "handle", "known": <이 터미널이 탭 id 를 주는가>, "tab_id": "<탭 id>"|null}`. `close` — 전에 못 닫은 옛 탭을 위 "옛 탭 닫기" 판정으로 닫는다: `{"terminal", "handle", "closed", "gone", "kept", "notices"}`.

## 멈추는 경우 (종료 코드 2)

- 입력: 폴더·홈·소켓이 절대 경로가 아니다, 이름·글·보내는 쪽이 비었다, `--session-id`가 없거나 UUID 꼴이 아니다, 토큰이 표준 입력으로 오지 않았다, `--exec-prefix`가 문자열의 JSON 배열이 아니다, 모르는 프리셋
- start: 그 기기에 프리셋의 도구가 없다("이 기기에는 orca 가 없다"), 프리셋이 닻을 쓰는데 `--anchor`가 없다, 그 세션의 띄움 스크립트가 이미 있다, 띄움 스크립트·토큰을 놓지 못했다, 터미널을 열지 못했다(띄움 자리를 걷는다), 손잡이를 얻지 못했다, 연 탭이 보이는 자리에 걸리지 않았다·터미널 목록에서 찾지 못했다(탭을 닫는다)
- resume: 띄움 스크립트가 Claude를 돌리는 중이다, 기다리는 띄움 스크립트가 5초 안에 토큰을 집어 가지 않았다(거둬들인다), 옛 탭이 보이지 않는데 `--anchor`가 없다(닫기 전에), 새 탭이 필요할 때 start와 같은 경우
- anchor: 그 기기에 프리셋의 도구가 없다, 보이는 자리 목록을 읽지 못했다
- prepare: 그 기기에 프리셋의 도구가 없다, 자리가 git 작업 경로가 아니다, 등록 명령이 실패했다
- worktree: 프리셋에 `worktree`가 없다(`find`는 멈추지 않고 `checked: false`), 그 기기에 도구가 없다, `find`에 `--path`가 git 작업 경로가 아니다·`--name`이 한 낱말이 아니다·목록을 읽지 못했다, `create`에 `--path`가 절대 경로가 아니거나 git 작업 경로가 아니다·`--name`이 한 낱말(영문·숫자·`.-_`)이 아니다·`--base`가 없다, 만드는 명령이 실패했거나 답에서 자리를 읽지 못했다, `remove`에 `--worktree`가 절대 경로가 아니거나 치우는 명령이 실패했다
- send: 소켓에 쓰지 못했다
- stop: 30초 안에 끝나지 않았다, `--pid`도 `--close-tab`도 없다, `--close-tab`에 `--home`·`--session-id`가 없다, 탭 닫기 인자를 `--close-tab` 없이 줬다, 모르는 프리셋(탭을 닫지 못한 것은 멈추지 않는다 — 위)
- close: 띄움 스크립트가 5초 안에 끝나지 않았다(탭은 닫지 않는다). 탭을 닫지 못한 것은 멈추지 않는다(`notices`)

## 환경 변수

| 이름 | 쓰임 | 값 |
|---|---|---|
| `AGENTS_WORKER_THREAD_POLL_SECONDS` | 조절 값 — 띄움 스크립트가 토큰 파일을 살피는 간격(띄움 스크립트를 놓을 때 박아 넣는다) | 운영 1, 시험 0.05 |
| `AGENTS_WORKER_THREAD_ATTACH_SECONDS` · `_ATTACH_STEP_SECONDS` | 조절 값 — 연 탭이 터미널 목록에 나타나길 기다림(한계·간격) | 운영 3·0.3, 시험 1.5·0.05 |
| `AGENTS_WORKER_THREAD_TERMINAL_SECONDS` | 조절 값 — 터미널 명령 하나의 시간 한계 | 운영 30, 시험 3 |
| `AGENTS_WORKER_THREAD_ALIVE_SECONDS` | 조절 값 — 터미널이 살아 있나 묻기 한 번의 한계 | 운영 5, 시험 1 |
| `AGENTS_WORKER_THREAD_DOWN_SECONDS` | 조절 값 — 멎음 표지가 살아 있는 동안(다시 묻지 않음) | 운영 120, 시험 60 |
| `STUDIO_PTY_DIR` | 분리된 pty 자리·멎음 표지의 뿌리(시험이 임시 자리로 바꾼다) | 없으면 `~/.cache/studio-pty` |
| `AGENTS_WORKER_THREAD_TAKE_SECONDS` · `_TAKE_STEP_SECONDS` | 조절 값 — 기다리는 띄움 스크립트가 토큰을 집어 가길 기다림 | 운영 5·0.2, 시험 2·0.05 |
| `AGENTS_WORKER_THREAD_END_SECONDS` · `_END_STEP_SECONDS` | 조절 값 — close·stop --close-tab 이 띄움 스크립트가 끝나길 기다림 | 운영 5·0.2, 시험 2·0.05 |
| `AGENTS_WORKER_THREAD_TERMINATE_SECONDS` · `_TERMINATE_STEP_SECONDS` | 조절 값 — stop 이 SIGTERM 뒤 Claude 가 끝나길 기다림 | 운영 30·0.5, 시험 5·0.05 |
| `AGENTS_WORKER_THREAD_TERMINALS_FILE` | 시험이 그때그때 넣는 값 — 터미널 프리셋 파일을 바꾼다(시험마다 임시 경로라 `.env.test`에 두지 않는다) | 없으면 플러그인의 `src/presets/terminals.json` |

조절 값의 정본은 플러그인 한 벌 `src/.env.production`(이 패키지 몫은 앞머리 `AGENTS_WORKER_THREAD_`)(열쇠 목록과 뜻은 `.env.example`, 시험 값은 `.env.test` — 셋 다 커밋한다). 같은 이름의 환경 변수가 이긴다. **시험에서만 줄인다** — 이 패키지와 `agent`의 시험이 `.env.test`를 그 파일에서 읽어 환경 변수로 넣는다. 파일이 없거나 열쇠가 빠졌거나 값이 양의 숫자가 아니면 멈춘다(읽기는 공용 `src/scripts/libs/tuning.py`).
