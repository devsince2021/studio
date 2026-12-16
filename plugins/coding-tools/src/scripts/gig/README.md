이 패키지는 `coding-job`가 부르는 안쪽 부품이다. 에이전트가 직접 부르지 않는다.

# gig — 긱 (C6)

흐름이 열고 닫는 일회성 Claude 세션(에이전트가 아니다)의 작업 경로·브랜치·탭·띄우기·내리기·치우기. 다른 패키지와 다른 축을 부르지 않는다. 받은 값만으로 돈다 — 어느 흐름의 긱인지, 어떤 설정을 얹는지는 부르는 쪽(`coding-job`)이 정해 넘긴다. **이 패키지는 기기를 모른다** — 긱이 있는 기기에서 돈다. 다른 기기의 긱이면 coding-job 이 그 기기의 모음 폴더 안 이 입구를 실행 앞머리 너머로 부른다(토큰은 `launch --token-stdin`의 표준 입력으로).

```
python3 plugins/coding-tools/src/scripts/gig/main.py <명령> …
```

## 띄우는 꼴

탭을 만들 때의 `--command` 한 줄로만 띄운다. **탭에 글을 쳐 넣는 명령(`orca terminal send`, `tmux send-keys`)은 어디에도 없다**(시험이 지킨다).

```
cd <작업 경로> && CLAUDE_CONFIG_DIR=<리드 홈> [CLAUDE_CODE_OAUTH_TOKEN="$(cat <임시 파일>; rm -f <임시 파일>)"] \
  claude --dangerously-skip-permissions --permission-mode bypassPermissions --name <이름> --model <모델> --settings <설정 파일> \
         [--agents <하위 에이전트 정의 JSON>] (--session-id <새 id> | --resume <이을 id>) <첫 지시>
```

- 권한 모드: 한 줄에 늘 `--permission-mode bypassPermissions`를 박고 긱 설정 파일에도 `permissions.defaultMode: "bypassPermissions"`를 둔다 — 리드 홈의 `defaultMode`와 상관없이 모든 긱(open·relaunch·move)이 같은 모드로 뜬다(모드가 갈리면 세션끼리 글 받기에 허락 창이 뜬다).
- 모델: 한 줄에 늘 `--model`(꼭 받는 입력)을 박는다 — 홈 settings의 `model`은 `/model` 한 번에 바뀌어 믿지 않는다. fable을 담은 값(대소문자 무시)은 아무것도 하기 전에 거절한다.
- 하위 에이전트: `--agents <JSON 글>`을 주면 한 줄에 `claude --agents`로 그대로 싣는다 — 비지 않은 JSON 객체(이름 → `description`·`prompt`·`model`)가 아니면 아무것도 하기 전에 거절한다. 무엇을 실을지는 부르는 쪽이 정한다(coding-job 은 규칙의 역할 표 `subagents.roles`). 안 주면 싣지 않는다.

- 홈: 긱은 리드의 Claude 홈(`--home`)을 같이 쓴다.
- 계정(`libs/account.py`): 긱은 그것을 띄우는 세션(**마더 세션**)의 계정을 따라간다. 차례 ① `launch`를 부른 프로세스의 환경 `CLAUDE_CODE_OAUTH_TOKEN` ② 마더 세션 Claude 프로세스의 환경 ③ 없음(홈의 로그인). Claude는 자기가 띄우는 도구 셸(Bash)의 자식에게 이 값을 넘기지 않아 ①만으로는 늘 ③으로 떨어졌다(그래서 긱이 로그인 없이 뜰 수 있었다).
  - 마더 세션 찾기: 부모 프로세스(ppid)를 거슬러 올라가 처음 만나는 claude 프로세스(명령 줄 첫 낱말이 `claude`, 또는 인터프리터로 돈 스크립트 이름이 `claude`). 그 환경의 `CLAUDE_CONFIG_DIR`(없으면 `~/.claude`)가 `--home`과 같을 때만 마더 세션이다(다르면 `other-home`, 조상에 없으면 `none`, 환경을 못 읽으면 `unread`). 환경은 리눅스 `/proc/<pid>/environ`, 그 밖 `ps eww`에서 두 이름만 뽑아 메모리에서 다룬다(출력을 통째로 찍지 않는다).
  - 토큰은 `--token-dir` 안의 0600 임시 파일(`.gig-token.*`)로 넘기고, 띄운 쪽이 읽자마자 지운다. 값은 한 줄·출력·기록·오류 글 어디에도 남지 않는다 — 밖에 내는 것은 **지문**(sha256 앞 12자)뿐. `--wait` 안에 지워지지 않으면 이쪽이 지우고 `token_file_left: true`.
  - 홈의 로그인(값은 읽지 않고 있는지만): `<홈>/.credentials.json`이 있으면 `yes`. macOS는 키체인 항목 `Claude Code-credentials`(기본 홈) 또는 `Claude Code-credentials-<CLAUDE_CONFIG_DIR 글자의 sha256 앞 8자>`가 있으면 `yes`, 없으면 `no`, `security` 오류는 `unknown`(이 기기의 로그인된 홈·로그인 없는 홈을 견줘 확인한 꼴). **토큰도 없고 홈 로그인이 `no`면 아무것도 만들기 전에 멈춘다**("긱에 줄 계정이 없다").
  - 띄운 뒤 확인: 프리셋에 `read`가 있으면 조절 값 `CODING_TOOLS_GIG_LOGIN_CHECK_SECONDS`초 동안 탭 화면에 `Not logged in`·`Please run /login`·`Invalid API key`가 뜨는지 본다. 뜨면 그 긱을 내리고(SIGTERM) 탭을 닫고 이번에 켠 신뢰 칸을 거둔 뒤 멈춘다. 한도에 닿아 멈춘 것은 세션 등록의 상태 값(idle·busy·shell·waiting)으로는 가릴 수 없어 보지 않는다.
- 세션 id: 새로 띄울 때 id를 정해(`--session-id`, 안 주면 새 uuid) 넘기고 돌려준다. `--resume <id>`면 같은 대화를 이어 띄운다 — 그 대화 기록(`<홈>/projects/*/<id>.jsonl`)이 없으면 멈춘다(새 대화로 바꾸지 않는다).
- 신뢰: 새 작업 경로를 홈 `.claude.json`의 `projects.<경로>.hasTrustDialogAccepted`에 켠다(임시 파일에 쓴 뒤 갈아 끼움, 권한 유지, 다른 칸은 그대로). 새로 켰는지를 `trust_added`로 돌려주고, `remove --untrust`는 그 경로 칸 하나만 지운다.
- 이름으로 찾기: 띄운 뒤 홈의 등록 파일 `sessions/<pid>.json`에서 `name`이 같고 `cwd`가 그 작업 경로인 살아 있는 것(pid 살아 있고 명령 줄에 `claude`)을 `--wait`초까지 기다려 pid·세션 id를 돌려준다.
- 시험용: claude 명령은 `CODING_TOOLS_GIG_CLAUDE`, 프리셋 파일은 `CODING_TOOLS_GIG_TERMINALS_FILE`, 조절 값은 아래 "조절 값".

## 터미널 프리셋 (플러그인 `src/presets/terminals.json`)

| 열쇠 | 뜻 |
|---|---|
| `tool` | 이 기기에 있어야 하는 도구 |
| `open` | 여는 argv — `{folder}`·`{title}`·`{command}` |
| `handle` | `{"from":"json","path":[…]}` 또는 `{"from":"stdout"}` |
| `close` | 닫는 argv — `{handle}` |
| `gone` | 닫기가 실패해도 출력에 이 글이 있으면 "이미 없음"으로 성공(없으면 `null`) |
| `retry` | (있을 때만) 열기가 실패하고 출력에 이 글이 있으면 다시 시도(orca `selector_not_found`) |
| `read` | 탭 화면을 읽는 argv(읽기만) — `{handle}`. 띄운 뒤 로그인 없음 확인에 쓴다. orca `terminal read --screen --json`, tmux `capture-pane -p` |
| `tty` | (있을 때만, 없거나 `null`이면 "물을 길 없음") 손잡이로 그 탭의 tty 를 묻는 argv — `{handle}`. 표준 출력 첫 줄이 `/dev/…` 경로, 빈 출력이면 탭이 이미 없다. `close`가 셸만 남았는지 볼 때 부르는 쪽이 tty 를 건네지 못했을 때만 쓴다. tmux `has-session` 뒤 `display-message -p '#{pane_tty}'`, orca `null`(손잡이로 tty 를 얻는 명령을 확인하지 못했다) |
| `prepare` | 그 저장소에서 탭을 열 수 있게 하는 단계 또는 `null`(tmux). `{"check": argv, "register": [argv, …], "notice": 글}` — `{root}`는 본 저장소 자리(준 자리가 든 git 저장소의 본 작업 경로). `check`가 종료 0이면 이미 됨(아무것도 안 한다), 아니면 `register`를 차례로 돌리고 `notice`를 알린다. orca: `repo show --repo path:{root}` → `repo add --path {root}`·`repo set --repo path:{root} --external-worktree-visibility hide` |

기본 `orca`(`orca terminal create --worktree path:<작업 경로> --title <이름> --command <한 줄> --json`, 닫기 `orca terminal close --terminal <손잡이> --tab`), 고를 수 있는 `tmux`(분리 세션).

- `orca` 프리셋은 **저장소가 Orca에 등록돼 있어야** 탭을 연다 — `path:` 선택자는 등록된 저장소의 작업 경로만 찾는다(등록 안 된 저장소면 `selector_not_found`). 그래서 `launch`는 탭을 열기 전에 프리셋의 `prepare`를 돈다(`ready`와 같은 판정): 등록돼 있으면 아무것도 안 하고(있는 등록의 설정은 바꾸지 않는다), 없으면 등록하고 **새로 등록할 때만** 바깥 작업 경로 숨김(`hide` — 아래 줄의 까닭)을 넣은 뒤 결과 `notices`에 "Orca에 저장소를 등록했다(<자리>, 바깥 작업 경로 숨김)". 등록이 실패하면 탭을 열기 전에 멈춘다. 다른 기기의 긱도 같은 길이다(이 패키지는 긱이 있는 기기에서 돈다). `orca repo show`가 없는 저장소에 종료 0이 아닌 값을 내는지는 진짜 Orca로 확인 못 함(`repo set --repo path:`가 사람 손으로 된 것만 봄).
- **긱 탭은 사이드바에 걸리지 않는 것이 의도한 동작이다.** 긱 탭은 긱 작업 경로(`path:<긱 작업 경로>`)에 붙여 만든다. 긱 작업 경로는 Orca 밖에서 만든 git 작업 경로라, 그 저장소의 바깥 작업 경로 보이기(`externalWorktreeVisibility`)가 `hide`이면 Orca는 탭을 열어 그 자리에 걸지만 사이드바에는 올리지 않는다(같은 꼴의 탭으로 확인한 것 — 긱으로 직접 띄워 보지는 않았다). 리드는 화면을 손잡이로 읽는다 — 그 프리셋의 `read`로: orca 면 `orca terminal read --terminal <손잡이>`, 분리된 pty(`detached`)면 손잡이가 자리 경로라 `python3 <ptyhost.py> read <손잡이>`(붙어 보기는 `attach`). 손잡이·프리셋은 `launch` 결과와 리드 쪽 긱 기록 `record.json`에 있다. 저장소의 설정이 바깥 작업 경로 보이기 `show`이면 긱 작업 경로도 사이드바에 보이게 된다(확인 못 함). 에이전트(리드) 탭은 다르다 — agents 플러그인이 띄운 쪽의 Orca 워크트리 아래에 건다.
- 탭을 못 열면 이번에 켠 신뢰 칸과 토큰 임시 파일을 거둔다. 프리셋에 `retry` 글이 있고 실패 출력에 그 글이 있으면(orca의 `selector_not_found` — 막 만든 긱 작업 경로를 Orca가 아직 모름 — 첫 `open`이 이것으로 실패할 수 있다) 조절 값 안에서 다시 시도하고(다른 실패는 다시 시도하지 않는다), 그래도 안 되면 "터미널이 그 작업 경로를 아직 모른다 … 다시 부르면 이어 연다"와 기다린 초·시도 수를 까닭에 적고 멈춘다(`coding-job open`을 다시 부르면 이어 연다). 한계는 5초였다가 다른 기기에서 잇달아 만든 셋째 긱이 그 안에 못 열려 30초로 늘렸다. 미리 볼 읽기 명령(`orca worktree show --worktree path:…`)은 두지 않았다 — 숨김(`hide`) 저장소의 바깥 작업 경로를 그 명령이 찾는지 진짜 Orca로 확인 못 해, 늘 못 찾으면 탭을 영영 못 연다.

## 터미널이 멎거나 없을 때 (`alive`·`fallback`·`detached`)

실행은 터미널에 매이지 않는다 — 탭은 보는 창일 뿐이다. Orca 가 멎어도(`runtime_timeout`·답 없음) 없어도 띄우기·잇기·닫기는 돈다.

- **터미널 명령에 시간 한계** — 열기·닫기·목록·준비·tty 묻기·화면 읽기 하나하나가 `CODING_TOOLS_GIG_TERMINAL_SECONDS`(운영 30초) 안에 끝나야 한다. 넘기면 프로세스 묶음을 끊고 실패로 본다. 긱 탭은 늘 이 기기에서 연다(`--machine`이어도 탭은 긱 작업 경로가 보이는 이 기기에서).
- **살아 있나 먼저 묻기** — 프리셋의 `alive`(`{check, path, equals, errors, fallback}`)가 있으면 열기 전에 `check`(orca: `orca status --json`의 `result.runtime.reachable`이 참)를 `CODING_TOOLS_GIG_ALIVE_SECONDS`(5초) 안에 묻는다. 도구가 없거나·답이 없거나·`errors`의 글(`runtime_timeout`·`runtime_unavailable`)이 나오면 멎은 것으로 보고 그 기기의 ptyhost 자리(`$STUDIO_PTY_DIR`, 없으면 `~/.cache/studio-pty`)에 표지 `down.<프리셋>`을 남긴다 — 표지가 `CODING_TOOLS_GIG_DOWN_SECONDS`(120초)보다 젊으면 다시 묻지 않고 바로 죽은 것으로 본다(멎은 Orca 를 명령마다 30초씩 기다리지 않게). 여는 도중 멎은 것이 드러나도(시간 한계·실패한 답의 `errors` 글 — 종료 0 인 답은 보지 않는다: 목록에 탭 제목·화면 글이 실려 와 그 글이 보일 수 있다) 같다. 표지는 멎은 것을 새로 알았을 때만 찍는다 — 표지가 젊어 죽은 것으로 본 때 다시 찍으면 띄우기가 이어지는 동안 표지가 늘 새것이라 돌아온 Orca 로 끝내 돌아가지 않는다.
- **fallback** — 멎은 프리셋은 `fallback` 프리셋(`detached`)으로 연다. `detached`는 플러그인의 `src/scripts/libs/ptyhost.py`(표준 라이브러리만)로 한 줄을 제 pty 에서 돌린다 — 데몬이 된 주인 프로세스가 출력을 늘 빼내(상한 있는 로그) 아무도 보지 않아도 Claude 가 출력에 막히지 않는다. 손잡이는 그 자리 폴더(`<ptyhost 자리>/<12자>`), 닫기는 `close`(남은 것이 끝나면 자리도 걷힌다), 보기는 `python3 <ptyhost.py> attach <손잡이>`(Ctrl-] 로 빠짐) — 결과 `notices`에 그 명령이 한 줄로 실린다(`notice` 글). 자식 환경에서 `CLAUDE*`·`ANTHROPIC_*`·`STUDIO_*`·`ORCA_*`와 터미널 표지(`TMUX`·`TERM_PROGRAM` 등)는 빼고 `TERM`은 `xterm-256color`, 부른 쪽이 무시로 둔 신호(`SIGPIPE` 등)는 기본으로 돌려준다. 자리에는 부팅 표지와 프로세스 시작 시각을 적어, 재부팅 뒤 남은 자리의 pid 가 남의 것이면 죽은 것으로 보고 신호를 보내지 않는다(`prune`으로 걷고, `open`도 열기 전에 오래된 죽은 자리를 걷는다).
- **돌아가기** — `detached`에는 `back: "orca"`가 있어 `--terminal detached`로 콕 집어 열라고 해도 Orca 가 살아 있으면 Orca 탭으로 연다(의도 — `detached`는 멎은 동안의 대신이지 고르는 터미널이 아니다. 멎었던 동안 연 것만 분리된 채로 남는다).
- **늦은 탭이 둘째를 띄우지 않게** — 멎은 Orca 가 시간 한계 뒤에 탭을 늦게 열어도 같은 것이 둘 돌지 않는다. 탭에 넣는 한 줄 맨 앞이 한 번 표지 `mkdir <홈>/.gig-once/<띄움 id> 2>/dev/null || exit 0;`다. 여는 명령이 멎어 `detached`로 다시 열 때는 그 표지를 이쪽이 먼저 잡고(`mkdir`) 다시 여는 한 줄은 새 표지로 바꾼다 — 늦게 뜬 Orca 탭은 잡힌 표지를 보고 바로 끝나고, 기록되는 쪽(분리된 pty)이 긱을 띄운다. 표지를 이미 남이 잡았으면 멎은 Orca 탭이 긱을 먼저 띄운 것이라 다시 열지 않고 멈춘다("이미 긱을 띄웠다"). 하루 넘은 표지는 띄울 때 걷는다.
- **닫기** — 멎은 터미널의 탭은 닫기를 부르지 않고(멎은 명령을 기다리지 않게) `notices`에 "터미널이 응답하지 않아 탭 … 을 닫지 않았다 — 터미널이 돌아오면 손으로 닫는다"로 알린다. 실행(띄움 스크립트·Claude)은 그와 상관없이 끝낸다.

## 조절 값 (`.env.*`)

| 열쇠 | 운영 값(초) | 시험 값(초) | 뜻 |
|---|---|---|---|
| `CODING_TOOLS_GIG_OPEN_RETRY_SECONDS` | 30 | 0.3 | 탭 열기가 `retry` 글로 실패할 때 다시 시도하는 한계 |
| `CODING_TOOLS_GIG_OPEN_RETRY_STEP_SECONDS` | 1 | 0.1 | 그 간격 |
| `CODING_TOOLS_GIG_TERMINAL_SECONDS` | 30 | 3 | 터미널 명령 하나의 시간 한계 |
| `CODING_TOOLS_GIG_ALIVE_SECONDS` | 5 | 1 | 터미널이 살아 있나 묻기 한 번의 한계 |
| `CODING_TOOLS_GIG_DOWN_SECONDS` | 120 | 60 | 멎음 표지가 살아 있는 동안(다시 묻지 않음) |
| `CODING_TOOLS_GIG_LOGIN_CHECK_SECONDS` | 6 | 0.5 | 띄운 뒤 화면에 로그인 없음 표지가 뜨는지 보는 시간 |
| `CODING_TOOLS_GIG_POLL_SECONDS` | 0.5 | 0.05 | 긱이 떴는지(`launch --wait`)·내려갔는지(`stop`)·띄운 뒤 화면을 다시 보는 간격 |
| `CODING_TOOLS_GIG_TOKEN_STEP_SECONDS` | 0.2 | 0.05 | 띄운 긱이 토큰 임시 파일을 집어 갔는지 다시 보는 간격 |

값의 정본은 플러그인 한 벌 `src/.env.production`(이 패키지 몫은 앞머리 `CODING_TOOLS_GIG_`, 열쇠와 뜻은 `.env.example`, 시험 값은 `.env.test` — 셋 다 커밋), 같은 이름의 환경 변수가 이긴다. 이 패키지와 `coding-job`의 시험이 `.env.test`를 그 파일에서 읽어 환경 변수로 넣는다. 파일이 없거나 열쇠가 빠졌거나 값이 양의 숫자가 아니면 멈춘다(공용 `src/scripts/libs/tuning.py`). 소스 검사 시험이 세 파일의 열쇠·코드가 읽는 열쇠·운영 값을 맞춰 본다. 한계(`--wait`·`stop`의 30초)는 부르는 쪽이 건네는 인자라 여기 없다.

## 명령 (JSON 출력)

| 명령 | 하는 일 |
|---|---|
| `make --lead-worktree <> --worktree <> --branch <> [--start <갈라 낼 자리> \| --existing]` | 리드 작업 경로(다른 기기면 그 기기의 본 저장소)의 지금 HEAD — `--start`면 그 자리(리드 브랜치 이름) — 에서 브랜치와 작업 경로(`git worktree add -b`). 이미 있으면 멈춤. `--existing`이면 **이미 있는 그 브랜치**를 그대로 연다(`git worktree add`, `--start`는 보지 않음 — coding-job `move`가 받아 온 긱 브랜치), 브랜치가 없으면 멈춤. 작업 경로는 어느 쪽이든 새로(있으면 멈춤). `{"worktree","branch","base"}`(`--existing`이면 `base`는 그 브랜치 끝) |
| `launch --worktree <> --home <> --name <> --model <모델> --settings <설정 파일> --prompt <첫 지시> [--terminal] [--token-dir] [--wait 30] [--session-id <id> \| --resume <id>] [--agents <JSON>]` | 위 "띄우는 꼴". 같은 이름의 긱이 그 작업 경로에서 이미 돌면 멈춤. `{"name","terminal","handle","pid","session_id","resumed","state","trust_added","account": token\|mother-token\|home-login,"fingerprint","mother","home_login","login_checked","token_file_left","model","settings","opened_at","tty","notices"}`(`tty` — 그 긱이 도는 탭의 tty, OS 로 읽음, 없으면 null)(`notices` — 탭 자리를 준비한 것, 없으면 빈 목록) |
| `ready --root <자리> [--terminal]` | 그 저장소에서 탭을 열 수 있게 준비(프리셋의 `prepare`) — `launch`가 탭을 열기 전에 도는 것과 같다. 부르는 쪽이 무엇을 만들기 전에 "탭을 열 수 있나"를 먼저 볼 때(coding-job `open`이 긱 작업 경로·`req` 커밋 전에). `{"terminal","root","prepared": none\|present\|registered,"notices"}`. 못 하면 멈춤 |
| `show --home <> --worktree <> --name <>` | `{"state": absent|idle|busy|waiting|unknown, "pid", "session_id", "raw", "since", "socket"}`(`socket` — 등록의 받은 편지함 소켓, coding-job 이 글을 직접 쓸 자리) |
| `account --home <> [--reveal]` | 긱에 줄 계정 `{"source": env\|mother\|none, "fingerprint", "mother": {"pid","state"}, "mother_fingerprint", "home_login": yes\|no\|unknown\|null}` — 값 없음. `--reveal`이면 `token` 칸에 값도 — **부르는 쪽(coding-job)이 받아 다른 기기의 `launch --token-stdin` 표준 입력으로만 넘길 때**만 쓴다(화면·기록에 내지 않는다) |
| `home --home <자리>` | 다른 기기에서 긱이 쓸 Claude 홈을 마련한다 — 폴더(0700)와 `src/presets/gig-home.json`의 `.claude.json`·`settings.json`을 **없는 것만**(0600, 있으면 손대지 않음). `{"home","made":[…]}`. 같은 기기의 긱은 리드 홈을 같이 쓰므로 부르지 않는다 |
| `transcript --home <> --session-id <>` | 그 세션의 대화 기록이 있나 `{"session_id","exists","file"}` |
| `named --home <> --name <>` | 그 이름으로 살아 있는 등록 모두(자리 상관없이) `{"name", "sessions": [{"pid", "cwd", "status", "socket"}]}` — 흐름이 `open` 때 리드 이름의 자리를 확인하고, 지켜보기가 리드 세션의 소켓을 찾는 데 쓴다(리드를 띄운 쪽의 보내는 법이 없는 리드만 — 있으면 그 명령이 이름으로 찾는다) |
| `under --home <> --root <자리>` | 그 자리(하위 폴더 포함)에서 살아 있는 등록 모두(이름 상관없이) `{"root", "sessions": [{"pid", "name", "cwd", "socket"}]}` — 흐름이 `open` 때 환경에 에이전트 이름이 없는 리드 세션의 이름을 안다 |
| `stop --home <> --worktree <> --name <> [--wait 30]` | 그 긱의 claude에 SIGTERM, 끝날 때까지 기다림. **SIGKILL 없음** — 안 끝나면 멈춤. 보내기 전에 그 프로세스의 tty 를 읽어 낸다(`close --tty`로 건넬 것, 없으면 null). `{"process": ended|already-gone, "tty"}` |
| `close --handle <> [--terminal] [--tty <tty>] [--settle 5]` | 그 탭에 **셸만 남았을 때만** 프리셋의 닫는 명령. 셸만 남았나: `--tty`(그 긱이 돌던 탭의 tty — `launch`·`stop` 결과의 `tty`, 부르는 쪽 기록)가 있으면 그것, 없으면 프리셋의 `tty` 동작으로 물어 — 그 tty 에 붙은 프로세스를 OS(`ps -t`)로 보고 모두 맨 셸(명령 이름이 셸이고 뒤 낱말이 모두 `-`로 시작, `login` 은 통과)이거나 아무것도 없으면(tty 장치가 없어도) 셸만. 방금 내린 긱의 자식이 사라지길 `--settle`초 안에서 다시 본다. 도는 것이 있음(`kept: busy` — "탭 <손잡이> 에 아직 도는 것이 있어 닫지 않았다(<명령 줄>) — 끝난 뒤 손으로 닫는다")·볼 수 없음(`kept: unknown` — "… 셸만 남았는지 확인할 수 없어 닫지 않았다(이 터미널은 셸만 남았는지 물을 길이 없다 등) — 셸만 남았으면 닫아도 된다")·닫기 명령 실패는 멈추지 않고 `notices`, 프리셋이 이미 없다고 하면 조용히 `gone`. `{"terminal","handle","closed","gone","kept","notices"}` |
| `remove --lead-worktree <> --worktree <> --branch <> [--home <> --untrust] [--merged-into <가지> \| --keep-branch]` | 브랜치가 리드 HEAD(`--merged-into`면 그 가지 — 다른 기기의 본 저장소는 HEAD 가 리드 브랜치가 아니다)에 **합쳐졌을 때만** `git worktree remove`(강제 없음)·`git branch -d`(보통 삭제 — `--merged-into`면 확인한 커밋일 때만 지우는 `update-ref -d`). `--home`이면 그 작업 경로에서 도는 Claude가 있을 때 멈춤. `--untrust`면 신뢰 칸 지움. `--keep-branch`면 합쳐졌는지 보지 않고 **브랜치는 두고 작업 경로만** 지운다(강제 없음 — 커밋 안 된 변경이 있으면 git 이 거절해 멈춤, coding-job `move`가 옛 자리를 치울 때) |

## 멈추는 경우 (종료 코드 2)

경로가 절대 경로가 아님·없음, 설정 파일이 JSON이 아님, 이름·첫 지시가 빔, 이미 있는 작업 경로·브랜치, 같은 이름의 긱이 돎, 이 기기에 프리셋 도구가 없음, 탭을 열 수 있게 준비하지 못함(저장소 등록 실패), 탭을 못 엶·손잡이를 못 얻음, `--token-dir` 없이 토큰이 있음, 긱에 줄 계정이 없음(토큰 없음·홈 로그인 없음), 띄운 긱의 화면에 로그인 없음 표지, `--resume`의 대화 기록 없음, 끝나지 않는 긱, 합쳐지지 않은 브랜치, 깨끗하지 않은 작업 경로(git이 지우기를 거절), 그 작업 경로에서 Claude가 돎.
