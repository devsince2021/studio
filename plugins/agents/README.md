# agents — 일꾼 (A축)

이름 하나(작업 경로 이름)로 Claude 일꾼을 띄우고, 내리고, 다시 띄우고, 치운다. 에이전트 홈·인증(셋업 토큰 풀)·작업 쓰레드(탭과 Claude 한 번)·위아래(부모 기록 `hierarchy`)·돌리는 틀(살핌 프로세스 `scheduler`)·사람 알림(`notify`)을 `agent`가 엮는다. 모든 세션의 명령 규칙(`command-rules` — Bash·mcp 도구 앞 훅)도 이 플러그인이 맡는다. 작업 경로는 아래 축 `place`의 `workspace`를 부른다. Claude 전용이고 일반화하지 않는다.

## 설치

```
/plugin install agents --marketplace devsince2021/studio
/plugin install agents@studio
```

첫 줄은 모음 등록까지 한 번에 한다(Claude Code 2.1.275 이상). 둘째 줄은 `/plugin marketplace add devsince2021/studio`로 모음을 등록한 뒤의 꼴이다. 이 플러그인은 `place`를 부르니 함께 깐다. 셸 명령·다른 Claude 홈에 깔기·의존 플러그인·업데이트와 지우기는 [모음 README](../../README.md#install).

**권한 경고.** 이 플러그인이 띄우는 세션(에이전트·워커 스레드)은 늘 `--dangerously-skip-permissions --permission-mode bypassPermissions`로 뜬다. 셸 명령·파일 고치기를 포함한 모든 도구를 묻지 않고 돌린다는 뜻이다. 또 에이전트 홈을 만들거나 채울 때(`open`·`adopt`·`fill`) 홈 `settings.json`에 `permissions.defaultMode: "bypassPermissions"`·`skipDangerousModePermissionPrompt: true`·`crossSessionInbound: "accept"`를 쓴다(`src/presets/agent-home.json`). 마지막 값은 같은 기기의 다른 Claude 세션이 소켓으로 보낸 메시지를 붙잡아 두지 않고 받는다는 뜻이다. 띄우는 플래그를 끄는 스위치는 없다. 믿는 기기·저장소에서 전용 홈으로만 쓴다(`adopt`는 기본 홈 `~/.claude`를 거절한다). `fill`은 있는 칸을 덮지 않으므로 홈에 다른 `permissions.defaultMode`나 `permissions.disableBypassPermissionsMode`, 다른 `crossSessionInbound`를 두면 그대로 남는다. 단 bypass를 끄면 띄운 세션이 권한 질문에서 멈춘다. 막을 도구·명령은 `permissions.deny`로 둔다 — 에이전트마다 맡는 자리 밖의 파일 읽기·고치기는 세팅 `agents.agent.areas`(영역 울타리)가 그 칸에 채운다. 자세한 것은 [모음 README](../../README.md#permissions-and-cross-session-messages).

## 스킬

| 스킬 | 한 줄 |
|---|---|
| `agent` | 에이전트 띄우기(`start`, 같은 대화를 잇는다, 새 자식의 자리에 없으면 세팅 파일·모음을 처음 한 번 물려준다)·내리기(`stop`, 일이 끝나길 기다렸다 내리고 탭까지 닫음 — 세션 안에서 도는 하위 에이전트·백그라운드 셸도 끝나길 상한까지 기다리고, 넘겨 죽이면 부모에게 알림)·`restart`·`remove`·`discard`·`state`·`info`·`send`(세션 간 소켓 글)·`rotate`(토큰 갈아 끼우기 — 지금 토큰이 한도에 막혔으면 기다리지 않고 바로, 쉴 때를 기다리는 길은 내리기 전에 인계 한 턴, `--all`은 떠 있는 에이전트 전부, 토큰이 바뀌어 다시 떴으면 이어 가라는 글 한 줄)·`fetch`(자식의 작업 가지를 부모 자리로 받기). 에이전트마다 살핌 프로세스 하나가 그 에이전트를 간격마다 스스로 rotate 하고(`start`가 띄우고 `stop`·`discard`·`remove`가 내림, 손으로 부른 `restart`·`rotate`는 지금 코드로 갈아 태움), 부모에게 한 줄 알린다 — 확인 창(AskUserQuestion·권한 묻기 — 상태 `waiting`)이 15분 넘게 이어지면 풀릴 때까지 15분마다(`state`·`info`에는 몇 분째인지 보임), 쓸 토큰이 없으면 켜질 때와 풀릴 때 한 번씩·`reach`(다른 기기를 준비하고 닿는 법 — 띄운 세션의 환경 `STUDIO_REACH`가 이 명령 줄, `--pick`이면 덜 바쁜 기기를 골라서 — 부하·단위 잠금·필요 명령을 재고 고른 까닭은 알림 한 줄, 세팅 `agents.agent.pick`으로 끔·후보)·`move`(다른 기기로 옮기기 — 새 기기에서 대화가 이어지는 것을 확인한 뒤에야 옛 홈을 백업 자리로 이름만 옮김, 실패하면 걷고 옛 기기에서 다시 띄움. 같은 기기에서 숨은 작업 경로 ↔ 터미널이 관리하는 워크트리는 `--worktree`·`--hidden`(Orca 워크트리에 들인 에이전트도) — 같은 대화를 잇는다)·`restore`(그 기기의 백업에서 대화와 설정만 꺼내 되살리기)·`send --upward`(부모에게 — 만들 때 적은 부모 기록으로)·`parent`(부모 기록 보기·소급해 적기)·`adopt`(손 세션 들이기 — `--root`면 부모 없이 루트로, 세팅 파일이 없으면 빈 뼈대를 만든다)·`fill`(홈 설정의 빠진 칸과 새 홈과 같은 플러그인 묶음의 빠진 것만 채우기 — 들인 홈, 모음이 자란 뒤의 홈)·`notify`(사람에게 알림 한 건 — Discord 웹훅, 같은 열쇠는 한 번만, 세팅 `agents.notify`가 비면 꺼짐)·`config`. 새로 만들 때(`start`)·들일 때(`adopt`) 부른 쪽을 부모로 적는다(`adopt --root`만 부모 없이). 질문 창 훅은 부모가 있는 세션의 질문 창을 막고 부모에게 묻게 한다. 다른 기기의 에이전트의 살핌 프로세스는 그 기기에서 돈다 |
| `agent-auth` | 토큰 풀 보기·사용률·정책 바꾸기·토큰 더하고 빼기(관리 명령만) |
| `settings` | 세팅 파일(커밋하지 않는 값)에서 agents 몫 — 찾는 자리·만들기·예시·검사 |

## 패키지

| 패키지 | 한 줄 | 스킬 |
|---|---|---|
| `agent-home` (A4) | 작업 경로 안 `.agents/home/claude`에 Claude 홈을 만들고(설정·신뢰·플러그인 설치 — 같은 기기면 studio 모음의 플러그인 전부도, 다른 기기면 부르는 쪽이 정한 그 기기의 모음 폴더에서(없으면 지금 내용을 보내) — ·무시 목록 줄) 치움. 지금 기기의 모음 자리 보기·그 기기에 모음 보내 두기(우리가 보낸 사본은 지금 판으로 바꿔 끼우기)·보낸 모음 치우기(`marketplace`). 에이전트에 늘 더할 환경 맡아 두기(`env`). 세션 id마다 기록(터미널 손잡이·토큰 이름·우리의 상태·결과)과 합친 상태(일곱)를 내놓음. 홈에 딸린 뒤의 프로세스 하나(`watch` — pid·시작 시각·간격, 살았는지, 그 기기에서 SIGTERM, 그 프로세스가 다음 번으로 이어 갈 메모 `note-get·note-put`). 살핌이 알린 기록(`alert --kind` — 종류마다). 아무 Claude 홈에서 이름으로 살아 있는 세션 찾기(`live`), 대화 기록 끝의 답 없는 도구 부름(`open-tool` — 확인 창이 무슨 도구 때문인지), 있는 홈의 빠진 칸·플러그인만 채우기(`fill`), 이 작업 경로의 대화 기록들(`talks`), 세션 안에서 아직 도는 일 — 백그라운드 셸·하위 에이전트(`work`). 홈의 오래 남는 것(대화 기록 등)을 다른 홈으로 옮겨 담기(`copy` — 대화 기록 폴더를 새 경로 이름으로)·지문(`prints`)·홈 백업(`backup` — 이름만 옮겨 두기, 기기마다 폴더당 최신 하나, 대화와 설정만 꺼내기) | 없음 — `src/scripts/agent_home/README.md` |
| `agent-auth` (A5) | 셋업 토큰 풀. 토큰마다 정책(켜고 끄기·차례·문턱)과 사용률, 고르기(`pick`)·바꿀지 판정(`check`) | 있음(관리 명령만) |
| `worker-thread` (A6) | 건네받은 재료로 탭에 Claude를 띄움(`start`·`resume`, 탭은 닻 아래·Claude는 작업 폴더에서)·내림(`stop`, SIGTERM — `--close-tab`이면 띄움 스크립트·탭까지)·탭 닫기(`close`)·소켓으로 글 보내기(`send`)·탭을 걸 자리 고르기(`anchor`, 그 터미널에 보이는 자리인지)·그 저장소에서 탭을 열 수 있게 준비(`prepare`, orca 등록) | 없음 — `src/scripts/worker_thread/README.md` |
| `hierarchy` | 에이전트 사이의 위아래 — 지금은 부모 하나. 건네받은 기록 자리(그 홈의 `records`)의 `hierarchy.json` 한 파일을 보고·적고·지움(`parent get·set·remove`) — 홈·세팅·다른 패키지를 모른다 | 없음 — `src/scripts/hierarchy/README.md` |
| `scheduler` | 돌리는 틀 — 건네받은 명령 줄을 간격마다 실행(`run`)·새 세션으로 떼어 띄우기(`spawn`), 답(`{"end", "lines"}`)으로 계속·끝만 가리고 줄을 로그 파일에 덧붙임. 무엇을 돌리는지 모른다 — 에이전트마다의 살핌 프로세스가 이것 | 없음 — `src/scripts/scheduler/README.md` |
| `notify` | 사람에게 알림 한 건(Discord 웹훅) — 같은 열쇠는 한 번만, 멘션 막음·`?wait=true`·리다이렉트 거부, 보낸 기록은 그 기기의 `~/.claude/studio/notify/`. 세팅 `agents.notify.webhook_file`(주소 파일의 자리)이 비면 꺼짐. 주소·토큰을 어디에도 싣지 않는다 | 없음 — `src/scripts/notify/README.md` |
| `command-rules` | 모든 세션의 명령 규칙(Bash·mcp 도구·Read·Grep 앞 훅) — 프로젝트 규칙 파일과 세팅의 기기 몫을 합쳐 막고, 비밀 파일·Vault 를 값 그대로 읽는 것은 설정 없이 막고(`secret-read`), `config`로 칸 안내·검사, `secret-view`로 비밀을 값 없이 키 이름과 꼴만 본다. 다른 패키지를 부르지 않고 불리지 않는다. 셸 풀이는 coding-tools guard 의 사본 | 없음(`README.md`) |
| `agent` (A7·A8) | 위 여섯과 `workspace`를 차례로 불러 꼴을 맞춰 건넴. 기다림 스크립트(`src/scripts/agent/libs/waiter.py`)를 떼어 띄우고, 에이전트마다의 살핌 프로세스를 `scheduler`로 띄워 한 번 보기(`agent look`)를 간격마다 부르게 함 | 있음 |

## 훅

`src/hooks/hooks.json`(손으로 쓰는 한 파일):

| 사건 | 명령 | 하는 일 |
|---|---|---|
| PreToolUse(matcher `AskUserQuestion`) | `agent/main.py ask-gate` | 질문 창 가르기 — 지금 Claude 홈에 부모 기록이 있으면 막고 부모에게 묻는 길(`agent send <부모> '<글>' --upward`)을 돌려준다, 없으면(부모 없는 손 세션) 지나간다, 못 읽으면 막는다 |
| PreToolUse(matcher `Bash`) | `command_rules/main.py pre-tool` | 모든 세션의 명령 규칙 — 프로젝트 규칙 파일 `<저장소 꼭대기>/.agents/guard/rules.json`과 세팅 `agents.command-rules`의 기기 몫을 합쳐 맞는 명령을 막는다(종료 2), 자기 오류·세팅 못 찾음은 지나간다. 스위치 없음. 세부는 `src/scripts/command_rules/README.md` |
| PreToolUse(matcher `mcp__.*`) | `command_rules/main.py pre-tool` | 도구 막기 — 같은 규칙 자리의 종류 `tool-deny`(도구 이름 glob)에 맞는 mcp 도구 부름을 PreToolUse JSON `permissionDecision: deny`와 까닭(규칙 `message`)으로 막는다(종료 0), 규칙 없음·설정 깨짐·자기 오류는 지나간다. mcp 아닌 도구에는 돌지 않는다 |
| PreToolUse(matcher `Read|Grep`) | `command_rules/main.py pre-tool` | 비밀 읽기 막기(내장 판정 `secret-read`) — 세팅 파일·토큰 풀·`.env`를 Read 하거나 Grep 으로 내용을 내면 PreToolUse deny 와 값 없이 꼴만 보는 `secret-view` 줄로 막는다(종료 0). 세팅·규칙 파일을 읽지 않고, 자기 오류는 지나간다 |
| PermissionRequest(matcher `Bash`) | `command_rules/main.py permission-request` | 확인 창 — bypassPermissions 세션에서 셸이 헷갈릴 수 있는 명령이라 뜨는 창을 deny 와 단순한 문법으로 나눠 다시 보내라는 글로 바꾼다. 지우거나 비우는 것이 보이거나 가려지면, 사용자가 적은 `ask` 규칙의 창이면 결정하지 않아 창이 그대로 뜬다. allow 는 내지 않는다 |

## 의존

```
agent ──→ workspace(place) ──→ machines, project
   ├────→ agent-home
   ├────→ agent-auth
   ├────→ worker-thread
   ├────→ hierarchy
   ├────→ scheduler   (살핌 프로세스 — 건네받은 agent look 명령 줄을 간격마다)
   └────→ notify      (사람 알림 — agent notify 가 부를 때만)

command-rules        (혼자 — 모든 세션의 Bash·mcp 도구·Read·Grep 앞 훅)
```

- `agent`만 남을 부른다. `agent-home`·`agent-auth`·`worker-thread`·`hierarchy`·`scheduler`·`notify`는 서로와 place를 부르지 않고 건네받은 것만으로 돈다(`scheduler`가 돌리는 명령 줄이 `agent look`이어도 누구 것인지 모른 채 실행할 뿐이다).
- 다른 플러그인을 부르는 곳은 `src/scripts/agent/libs/packages.py`의 `find_place` 하나다(`PLACE_ROOT` → 저장소 안 형제 `../place` → 설치된 캐시의 같은 판).
- `tasks`·`coding-tools`와는 서로 부르지 않는다.

## 설정 파일

커밋되면 안 되는 값은 쓰는 프로젝트의 세팅 파일 하나(`<본 저장소>/.claude/studio.local.json`, 0600, 커밋 제외)에 둔다. 찾는 차례·꼴은 `src/skills/settings/SKILL.md`, 정본은 `.agents/rules/architecture.md` "세팅 파일". 없으면 `agent adopt`가 빈 뼈대(칸 자리만, 값 없음)를 만든다 — 값은 사용자가 채운다.

| 자리 | 담는 것 | 시험용 바꾸기 |
|---|---|---|
| 세팅 파일 `agents.agent-auth.tokens` | 토큰 풀(토큰 이름이 열쇠, 값·계정·발급일·토큰별 정책). **진짜 토큰 — 열어 보거나 출력하지 않는다** | `STUDIO_SETTINGS`(임시 세팅 파일), 사용률은 `AGENTS_AGENT_AUTH_USAGE_FILE` |
| 세팅 파일 `agents.agent.sessions` | 손 세션(플러그인 밖 윗선)을 찾는 세션 가리킴 표 — 이름 → `home`·`session`, 골라서 `folder`·`machine`(그 세션의 소켓에 직접). 손 세션이 `agent start`·`adopt`를 부를 때 부른 쪽 이름 찾기, 부모가 손 세션인 에이전트의 `send --upward`·확인 창 알림, 받는 쪽을 못 찾은 `agent send` | `STUDIO_SETTINGS`(부른 손 세션은 `CLAUDE_CONFIG_DIR`) |
| 세팅 파일 `agents.agent.adopted` | 들인 에이전트(손으로 띄운 세션)의 등록 기록 — 이름 → `machine`·`folder`·`home`·`session`(관리 워크트리로 옮긴 에이전트는 `moved_from`·`base`도). `agent adopt`·`move --worktree`가 쓰고 `remove`·`discard`·`move --hidden`이 지운다 | `STUDIO_SETTINGS` |
| 세팅 파일 `agents.agent.handoff_prompt`·`handoff_wait_seconds` | 교대 직전 인계 한 턴 — 쉴 때를 기다려 옮기는 `rotate`가 내리기 전에 보낼 글(빈 글이면 끔, 없으면 기본 글)과 그 턴을 기다리는 상한(초, 없으면 조절 값 `AGENTS_AGENT_HANDOFF_WAIT_SECONDS`) | `STUDIO_SETTINGS` |
| 세팅 파일 `agents.agent.work_wait_seconds` | 내리기 전 세션 안에서 도는 하위 에이전트·백그라운드 셸이 끝나길 기다리는 상한(초, 없으면 조절 값 `AGENTS_AGENT_WORK_WAIT_SECONDS` — 운영 1800) | `STUDIO_SETTINGS` |
| 세팅 파일 `agents.agent.due` | 기다림 꼴 명령 — `{"command": "<명령 줄>", "only": ["<에이전트>"…](골라서)}`. 살핌이 간격마다 `<명령> --agent <이름> --home <Claude 홈>`을 불러 JSON `{"waits": [{"id","name","who","why","check_by","late_seconds","counterpart"}…], "open", "idle_ok"}`를 읽고 기한 지난 기다림·내려간 상대 기다림·깨움 없는 쉼을 깨우고 알린다(스킬 "기다림 기한 알림"). 누가 그 명령을 주는지는 모른다 — 꼴만 약속(`.agents/rules/plugin-structure.md` "기다림 꼴"). 없으면 건너뛴다. 빈 곳: 알림 기록이 세션 id 에 묶여 새 대화로 다시 띄우면 문턱·횟수를 처음부터 다시 센다(같은 대화를 잇는 교대는 이어진다 — 에이전트 이름 기준은 agent-home 기록 꼴을 바꿔야 해 미룸). | `STUDIO_SETTINGS`, 가짜 명령 줄 |
| 세팅 파일 `agents.agent.carry` | `agent move`가 작업 경로와 함께 옮길 자리(작업 경로 기준 상대 경로 목록, 무시된 자리도) | `STUDIO_SETTINGS` |
| 세팅 파일 `agents.agent.areas` | 영역 울타리 — 에이전트 이름 → `paths`(맡는 자리, 작업 경로 기준 — 목록이면 `tools`의 도구 모두에, 도구별 객체 `{"Read": [넓은 자리], "Edit": [좁은 자리]}`면 그 도구에만)·`tools`(`Read`·`Edit`, 없으면 둘, 목록 꼴에만)·`deny`(영역과 따로 더 막을 자리 — 도구별 객체, 작업 경로 기준 상대 경로·glob, `/`절대, `~/`홈 기준)·`root_guides`(조상 폴더의 지침을 읽힐지, 없으면 true). `paths`·`deny` 가운데 하나는 꼭. `start`·`restart`·`adopt`·`fill`이 영역 밖을 그 홈 `settings.json`의 `permissions.deny`·`claudeMdExcludes`로 막는다(우리 칸만 갈고 사람 칸은 둔다, 우리 칸 목록은 홈의 `records/fence.json`) | `STUDIO_SETTINGS` |
| 세팅 파일 `agents.notify.webhook_file` | 그 기기의 Discord 웹훅 주소 한 줄을 담은 파일의 절대 경로(주소는 비밀이라 세팅엔 자리만 — 세팅은 `agent reach`가 다른 기기로 물려준다). 없거나 비면 `agent notify`가 꺼짐 | `STUDIO_SETTINGS`, 보낸 기록 자리 `AGENTS_NOTIFY_STATE_DIR`, 보낼 곳 `AGENTS_NOTIFY_FAKE_BASE`(시험의 로컬 서버 — 127.0.0.1·localhost 만 받는다) |
| 세팅 파일 `agents.command-rules.rules`·`paths` | 명령 규칙의 기기 몫 — 더할 규칙(`rules`)과 프로젝트 규칙의 `@이름`이 가리킬 기기 값(`paths`). 프로젝트 규칙을 덮지 못한다. 규칙마다 하위 명령(`deny.sub` — `git push` 같은)·인자의 출처(`deny.from` — `pgrep … \| xargs kill` 같은)과 걸 세션(`agents`·`homes`)으로 좁힐 수 있다. 옛 칸 `coding-tools.guard`·`tools.guard`의 `rules`·`paths`는 읽지 않는다(남아 있으면 `config check`가 짚는다) | `STUDIO_SETTINGS` |
| 세팅 파일 `agents.agent-home.git` | 홈의 커밋 이름·메일(`name`·`email` → `GIT_AUTHOR_*`·`GIT_COMMITTER_*`) | `STUDIO_SETTINGS` |
| `src/presets/policy.json` | 토큰 정책의 기본 숫자(`limit`·`fallback`·`recover`) — 세팅의 토큰에 없거나 일부만 있으면 채운다 | — |
| `src/presets/agent-home.json` | 홈에 넣을 값 — `settings.json`(모델 opus·권한 건너뛰기 확인 끄기·커밋 표시 없음·다른 세션 글 받아들이기·권한 모드 bypass 등), `.claude.json` 값, 모음·플러그인 | `AGENTS_AGENT_HOME_FILE` |
| `src/rules/status-map.json` | Claude 등록 파일의 status → Claude 상태, 우리의 상태와 합치는 표 | `AGENTS_AGENT_HOME_STATUS_FILE` |
| `src/presets/terminals.json` | 터미널 프리셋(`orca` 기본·`tmux`·`detached` — Orca 가 멎거나 없을 때 넘어가는 분리된 pty, `src/scripts/libs/ptyhost.py`) — 열기·닫기, 그리고 orca는 보이는 자리 목록(`anchor`)·연 탭이 걸린 자리(`attached`) 보는 법·저장소 등록(`prepare`) | `AGENTS_WORKER_THREAD_TERMINALS_FILE` |

`agent-auth`의 `set`·`add`·`remove`는 세팅 파일의 `agents.agent-auth` 칸만 고쳐 쓰고 커밋하지 않는다. 토큰 값은 `pick` 출력에서 `worker-thread`의 표준 입력으로만 건너가고 다른 출력에는 싣지 않는다.

## 탭 자리 정하기 (`--anchor`)

에이전트 탭은 Orca 에 보이는 워크트리 아래에 걸린다(닻). 그 자리를 정하려면 `start`·`restart`에 `--anchor <워크트리 경로>`를 준다 — 이번 띄움의 닻이 되고, 에이전트 기록(`agent-home anchor`)에 남아 뒤의 이어 띄우기(`restart`·`rotate`·살핌 프로세스)에서도 쓴다.

```
python3 plugins/agents/src/scripts/agent/main.py start a1 --branch feat/a1 --anchor /path/to/lead-worktree
python3 plugins/agents/src/scripts/agent/main.py restart a1 --anchor /path/to/other-worktree   # 같은 대화, 새 닻 아래 새 탭(옛 탭은 닫음)
python3 plugins/agents/src/scripts/agent/main.py restart a1 --anchor ''                         # 기록을 지우고 기존 규칙으로
```

차례: `--anchor` > 기록된 닻 > 옛 탭의 워크트리 > 부모 닻 > 부른 자리(cwd) → 본 저장소 자리. 준 경로가 보이지 않으면 아무것도 하기 전에 멈추고, 기록된 닻이 보이지 않게 되면 알리고 다음 차례로 간다. 부모 닻은 자식(부모가 같은 기기의 플러그인 에이전트)의 기본값이다 — 부모가 기록한 닻, 그다음 부모 작업 경로가 터미널이 관리하는 워크트리면 그것. 그래서 `--anchor`로 자리를 정한 부모가 띄운 자식은 따로 주지 않아도 부모 탭 옆에 뜬다(부모 닻이 보이지 않으면 알리고 다음 차례로, 자식 기록에는 남기지 않는다). Orca 밖에서 `git worktree`로만 만든 작업 경로는(그 저장소의 바깥 워크트리 보이기가 hide 면) Orca 가 모르는 자리라 닻이 될 수 없다 — Orca 관리 워크트리를 만들어(`orca worktree create --repo path:<본 저장소> --name <이름> --base-branch <가지>`) 그 경로를 준다. 자세한 것은 `src/skills/agent/SKILL.md`의 "정한 닻".

## 저장소에서 바로 부르기

이 플러그인 자체를 개발·시험할 때만 쓴다. 설치해 쓰는 세션은 스킬 문서가 보여 주는 명령 줄을 그대로 부른다 — `${CLAUDE_PLUGIN_ROOT}`가 모음 폴더(디렉터리 소스로 등록된 모음, 예: release 작업 폴더) 안 이 플러그인 꼭대기로 치환돼 보이고, 설치 사본(cache)이 아니다. 모음 폴더가 새 판으로 옮겨지면 update·세션 다시 켜기 없이 다음 명령부터 새 코드다(루트 `.agents/rules/architecture.md` "설치와 반영").

```
python3 plugins/agents/src/scripts/<패키지 폴더>/main.py <명령> …   # 폴더 이름은 하이픈을 밑줄로(agent_home·agent_auth·worker_thread)
```

명령·상수·멈추는 경우는 `src/skills/agent/SKILL.md`·`src/skills/agent-auth/SKILL.md`·`src/skills/settings/SKILL.md`, 안쪽 명령은 각 패키지 `README.md`.
