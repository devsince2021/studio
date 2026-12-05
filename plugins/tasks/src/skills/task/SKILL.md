---
name: task
description: 작업 하나의 상태를 기록한다 — 요구사항·진행 상태(open·active·hold·done)·이력·넘길 일. 에이전트마다 자기 작업 경로의 기록 뿌리(기본 .agents/tasks, 세팅으로 바꿈)/<에이전트>/ 에 자기 번호로 작업을 열고, 명령마다 바꾼 기록 파일만 스스로 커밋한다. "작업 열어", "active로 옮겨", "이력 남겨", "넘길 일 남겨", "넘길 일 받았어", "내 작업 목록" 같은 때 쓴다.
---

# task

B축의 입구. 아래 넷(`requirements`·`progress`·`history`·`carry`)의 입구 명령을 불러 묶는다. 아래 넷은 스킬이 없고 `--folder <작업 폴더>`만 받는다 — 번호로 폴더를 찾아 넘기는 것은 task다. 다른 축은 부르지 않고, 지금 git 작업 경로 밖으로 나가지 않는다.

부르는 꼴(플러그인으로 설치해 쓸 때 — `${CLAUDE_PLUGIN_ROOT}`는 이 플러그인의 꼭대기):

```
python3 "${CLAUDE_PLUGIN_ROOT}/src/scripts/task/main.py" <명령> … [--agent <에이전트 이름>]
```

**설치해 쓰는 세션은 이 문서가 보여 주는 위 명령 줄을 그대로 부른다** — `${CLAUDE_PLUGIN_ROOT}`는 모음 폴더(디렉터리 소스로 등록된 모음, 예: release 작업 폴더) 안 이 플러그인 꼭대기 경로로 치환돼 보이고, 그 자리는 설치 사본(`<Claude 홈>/plugins/cache/…`)이 아니다. Bash 도구 환경에는 `CLAUDE_PLUGIN_ROOT` 변수가 없으니 보이는 경로 글자를 그대로 쓴다. 모음 폴더가 새 판으로 옮겨지면 `claude plugin update`·세션 다시 켜기 없이 다음 명령부터 새 코드가 돈다(이 문서 본문은 세션을 시작할 때 읽은 그대로다). 같은 명령을 저장소 작업본에서 바로 `python3 plugins/tasks/src/scripts/task/main.py …`로 부르는 것은 **이 플러그인 자체를 개발·시험할 때만**이다.

## 기록 자리

```
<작업 경로 루트>/<기록 뿌리>/<에이전트 이름>/<번호>-<이름>/      기록 뿌리 기본 .agents/tasks
├─ task.json          {"number", "name", "records", "state"}
├─ requirements.md    요구사항(사람·에이전트가 직접 고쳐 씀)
├─ history.md         '- <시각> · <무엇>' 한 줄씩 덧붙이기만
└─ carry.md           넘길 일 표
```

- 작업 경로 루트: 지금 자리의 `git rev-parse --show-toplevel`. git 밖이면 멈춘다.
- **기록 뿌리**: 기본 `.agents/tasks`. 쓰는 프로젝트가 스튜디오 세팅의 이 패키지 칸으로 바꾼다(예: 저장소의 자기 모듈 밖을 읽지 못하는 에이전트):

  ```json
  {"tasks": {"task": {"records": {"default": ".agents/tasks", "by_agent": {"<에이전트>": "<하위 폴더>/.agents/tasks"}}}}}
  ```

  - 뿌리는 작업 경로 꼭대기 기준 상대 경로만(절대 경로·`~`·`..`는 거절, 꼴이 틀리면 `open`이 멈춤). 칸이 없으면 기본. 에이전트마다 `by_agent` → `default` → 기본.
  - 정하는 때: `open`이 그때의 뿌리를 풀어 `task.json`의 `records` 칸에 박는다. 그 뒤로는 세팅이 바뀌어도 박힌 자리다. `records` 칸이 없는 옛 작업은 기본 뿌리.
  - 찾을 때(`move`·`show`·`list`·`note`·`carry`·`settle`·`requirements`, 번호 매기기): 그 에이전트의 `by_agent` 뿌리·`default`·기본 뿌리를 다 훑는다. `which`(경로로 찾기)는 세팅의 뿌리 모두·`default`·기본 뿌리. 세팅을 못 읽으면 찾기는 기본 뿌리로 이어 간다.
  - 세팅에서 그 에이전트의 뿌리를 바꾸거나 걷으면 옛 뿌리 아래의 작업은 찾지 못한다(coding-job 흐름 기록 뿌리와 같다) — 옮기기 전 작업은 끝내 두거나 옛 뿌리를 `default`로 남긴다.
  - 세팅 파일 찾는 차례: 환경 변수 `STUDIO_SETTINGS`(준 경로에 없으면 칸 없음) → 지금 자리가 든 저장소의 본 저장소 아래 `.claude/studio.local.json`. 이 칸만 읽는다. 꼴은 coding-tools coding-job 의 흐름 기록 뿌리(`coding-tools.coding-job.records` — 열쇠는 `by_lead`)와 같다.
- 에이전트 이름: `--agent <이름>`(영문·숫자·`._-`). 안 주면 작업 경로 폴더 이름에서 `<저장소 이름>-` 머리를 뗀 것(작업 경로는 `<path>/<repo>-<이름>`). 저장소 이름은 git 공용 저장소(`git rev-parse --git-common-dir`)가 든 폴더 이름. 머리가 안 맞으면(루트 체크아웃 등) `--agent`를 달라고 멈춘다. 담당자 칸은 없다 — 폴더 주인이 곧 담당자.
- 번호: 그 에이전트마다 1부터(가장 큰 번호 + 1) — **뿌리를 넘어 하나의 줄**(모든 뿌리의 그 에이전트 폴더를 본다. 작업은 `<에이전트 이름>/<번호>`로 가리키므로 뿌리가 달라도 번호가 겹치면 안 된다). 전체에서 가리킬 땐 `<에이전트 이름>/<번호>`.
- 작업 이름: 빈칸·`/`·`\` 없이, `.`로 시작하지 않게, 80자까지(한글 됨).

## 명령

모든 명령은 결과를 JSON으로 알린다. 기록을 바꾸는 명령은 `commit`(커밋 해시)도 준다.

| 명령 | 하는 일 |
|---|---|
| `open <이름>` | 자기 폴더에 작업을 열고 번호를 준다(상태 `open`). task.json·requirements.md 틀·빈 history·빈 carry를 만들고 첫 이력 줄 `열림 — <이름>`. 뿌리는 위 "기록 뿌리" — 결과 `records` |
| `move <번호> <상태>` | 받는 길로만 옮기고 이력에 `진행 상태 <앞> → <뒤>` |
| `show <번호>` | 요구사항(글·꼴 검사)·진행 상태·이력·넘길 일을 한 번에 |
| `list` | 자기 폴더의 작업(번호·이름·상태 — `done`이면 done 이 된 때 `done_at`, 이력의 마지막 `진행 상태 … → done` 줄 시각)과 **open인 넘길 일 모음**(`open_carry`) |
| `note <번호> "<글>"` | 이력에 한 줄. 다른 기록이 정본인 진행은 적지 않는다(상태 바뀜과 task 자체의 사실 — 범위 바뀜·넘길 일·묶음만) |
| `carry <번호> "<글>" [--to <받는 쪽>]` | 넘길 일을 `open`으로 남기고 이력에 한 줄 |
| `settle <번호> <넘길 일 번호> taken\|dropped "<근거>"` | `open`인 넘길 일만 정하고 이력에 한 줄. 끝난(`done`) 작업의 줄도 된다 |
| `requirements <번호> [--from <파일>]` | 요구사항을 들여놓는다 — `--from`의 글을 `requirements.md`로(없으면 그 자리에서 고쳐 쓴 글 그대로), 아래 "요구사항 꼴" 검사를 통과해야 하고 그 파일만 커밋. 글이 같고 커밋돼 있으면 꼴만 보고 바꾸지 않음(`changed: false`, `commit: null`). 꼴이 안 맞으면 바꾸지 않고 멈춤. 끝난 작업은 거절. 결과 `{task, file, changed, commit}` |
| `which --path <경로>` | 그 경로가 어느 작업의 것인가(읽기만 — 지금 자리·`--agent`와 무관하게 그 경로의 git 꼭대기로 보고, 상대 경로는 지금 자리 기준, 링크는 실제 자리로). 뿌리는 그 작업 경로의 세팅 뿌리 모두·`default`·기본을 훑는다. 작업이면 `{task, agent, number, name, state, folder, root, records, file}`(`records`는 그 작업의 기록 뿌리)(`file`은 작업 폴더 안 상대 경로, 폴더 자체면 null), 아니면 `{task: null, why}` — 둘 다 종료 0 |

`close`·`assign`은 없다.

## 진행 상태

`open`·`active`·`hold`·`done`. 받는 길은 여섯뿐이다(판정은 플러그인 규칙 `src/rules/progress.json`):

```
open → active   (요구사항 꼴 검사를 통과해야 함 — 처음 active로 갈 때만)
open → hold
active → hold
hold → active
active → done   (open인 넘길 일이 남아 있어도 된다)
hold → done     (멈춰 둔 채 그만둔 일)
```

그 밖(`open → done`, `done → *` 등)은 거절한다.

## 요구사항 꼴

```
# <한 줄 제목>

- 요청: <누가 요청했나>
- 출발: <어디서 왔나>

## 문제
## 요구
## 범위
## 수용 기준
```

- 제목, 요청·출발 줄, 절 넷이 있고 각 절에 내용이 한 줄 이상이어야 `open → active`가 된다. 틀의 안내 글(값 전체가 `<…>`)이 그대로면 빈 것으로 본다.
- 내용은 파일을 직접 고쳐 쓴다. 다른 자리에 쓴 글을 들여놓거나 고쳐 쓴 것을 커밋하려면 `requirements <번호> [--from <파일>]`(꼴 검사 뒤 그 파일만 커밋 — 묻는 쪽이 누구든 같은 입구).
- 받은 넘길 일에서 온 작업이면 출발 줄에 `<에이전트 이름>/<번호> 넘길 일 <N>`을 적는다(약속, 검사하지 않음). 그리고 낸 쪽이 `settle … taken <이 작업>`으로 닫는다.

## 넘길 일 (carry.md)

```
# 넘길 일

| 번호 | 받는 쪽 | 내용 | 상태 | 근거 |
|---|---|---|---|---|
| 1 | web | 로그인 문구 \| 영문판 | taken | web/4 |
| 2 |  | 시험 더할 것 | open |  |
```

- 번호는 그 작업 안에서 1부터. 받는 쪽은 비워도 된다.
- 상태 `open`·`taken`·`dropped`. 근거는 settle 때 필수 — `taken`이면 받은 작업 `<에이전트 이름>/<번호>`, `dropped`면 이유.
- 칸 안의 `|`는 `\|`, `\`는 `\\`로 적는다(GFM 표에서 그대로 보인다). 줄바꿈이 든 값은 거절한다.

## 커밋

- 명령마다 자기가 바꾼 기록 파일만 커밋한다(`git add -- <파일들>` 뒤 `git commit --only -- <파일들>`). 다른 변경이 스테이징돼 있어도 함께 실리지 않는다.
- `requirements.md`는 `open`(틀)·`open → active`(채운 내용)·`requirements`(들여놓은 글) 때 커밋한다. 그 밖의 명령은 건드리지 않으므로 고쳐 쓰는 중이어도 막지 않는다.
- `open` 말고는, 그 작업의 task.json·history.md·carry.md에 커밋 안 된 손 변경이 있으면 멈춘다.
- 커밋(또는 훅)이 실패하면 파일을 바꾸기 전으로 되돌리고 멈춘다.
- 커밋 글: `task <에이전트>/<번호>: <동작> — <요약>`

```
task w1/1: open — 로그인-고침
task w1/1: move open → active
task w1/1: note
task w1/1: carry — 넘길 일 2 open
task w1/1: settle — 넘길 일 1 taken
task w1/1: requirements
```

## 멈추는 경우 (종료 코드 2)

- git 작업 경로 밖, 에이전트 이름을 정할 수 없음, 이름·번호 꼴이 틀림, 그 번호의 작업이 없음
- 받지 않는 길, 요구사항 꼴이 안 맞음(맞지 않는 곳 목록을 알린다)
- 기록 파일에 손 변경, 글에 줄바꿈·빈 글, 이미 정해진 넘길 일, `taken` 근거가 `<에이전트>/<번호>` 꼴이 아님
- 커밋 실패(되돌림)

## 아래 패키지 (스킬 없음, task만 부른다)

| 패키지 | 명령 |
|---|---|
| `requirements` | `new` · `check` · `show` — `--folder` |
| `progress` | `init` · `show` · `path --to` · `move --to [--passed <검사>]` — `--folder` |
| `history` | `new` · `add --text` · `show` — `--folder` |
| `carry` | `new` · `add --text [--to]` · `settle --number --state --reason` · `show` — `--folder` |

아래 넷은 파일만 고치고 git을 모른다. 커밋은 task가 한다 — 한 명령이 여러 패키지의 파일을 바꾸므로 커밋 하나로 묶을 수 있는 자리가 task뿐이다.
