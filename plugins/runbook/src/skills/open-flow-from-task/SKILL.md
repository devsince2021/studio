---
name: open-flow-from-task
description: 코딩 흐름을 task 에서 연다 — 작업(task)을 찾거나 열고, 요구사항을 들여놓고, 같은 이름(<번호>-<이름>)의 coding-job 흐름을 명령 하나로 연다(관계만 — task 상태는 흐름에 맞춰 직접 옮긴다, runbook:keep-task-in-step-with-flow). 옛 이름으로 이미 연 흐름은 bind 로 있는 task 에 묶고 unbind 로 푼다. 코딩 작업을 시작할 때("작업 열자", "흐름 열어", "이거 coding-job 으로 하자", "일하는 차례"), 옛 흐름을 task 에 이을 때("이 흐름 task 에 묶어") 쓴다. coding-job open 을 직접 부르면 훅이 task 와의 짝을 본다.
---

# open-flow-from-task — 코딩 흐름을 task 에서 연다

runbook 의 케이스 하나. 축을 위에서 엮어 부르기만 하고 상태를 두지 않는다 — 기록은 task(tasks 플러그인)와 흐름(coding-tools 플러그인의 coding-job)에 있다.

```
python3 "${CLAUDE_PLUGIN_ROOT}/src/scripts/open_flow_from_task/main.py" open …
```

**설치해 쓰는 세션은 이 문서가 보여 주는 위 명령 줄을 그대로 부른다** — `${CLAUDE_PLUGIN_ROOT}`는 모음 폴더 안 이 플러그인 꼭대기로 치환돼 보인다(Bash 도구 환경에는 그 변수가 없으니 보이는 경로 글자를 그대로). 저장소 작업본에서 바로 부르는 것은 이 플러그인을 개발·시험할 때만이다.

## 약속

- **task 하나 ↔ 흐름 하나.** 흐름이 여럿 필요한 일이면 요구사항을 쪼갠다(task 를 나눈다).
- **이름으로 잇는다 — 어디에도 따로 적지 않는다.** 흐름 이름 = task 폴더 이름 `<번호>-<이름>`, 리드 이름 = task 의 에이전트 이름. 예외 하나: 이미 옛 이름으로 연 흐름은 `bind`로 task 에 묶는다(task 이력에 한 줄 — 아래 "이미 열린 흐름을 task 에 묶기").

```
task    <작업 경로>/.agents/tasks/<리드>/12-refund-api/requirements.md
흐름    <작업 경로>/.agents/coding-jobs/<리드>/12-refund-api/requirements.md   (task·흐름 기록 뿌리는 각 세팅으로 바뀔 수 있다)
```

- 흐름으로 갈 task 는 이름을 **영문·숫자·`-`** 로 짓는다(흐름 이름 규칙 — `<번호>-<이름>`이 64자까지). 한글 이름의 task 는 흐름으로 열지 못한다.
- **짝 흐름이 열린 동안 진행을 `task note`로 적지 않는다 — 흐름 기록(단계 커밋·plan·retro)에 적는다.** 리드 가지에 task 커밋이 쌓이면 merge 리베이스로 트리가 바뀐다 — 흐름 설정 `verify.exclude`에 task 기록 자리(예 `.agents/tasks`)를 적으면 pass 는 지켜진다. `task note`는 상태 바뀜과 task 자체의 사실(범위 바뀜·넘길 일·묶음)만.
- **이 케이스는 관계만 본다** — task 와 흐름의 짝(같은 이름·이 리드의 task·요구사항 꼴). task 의 상태는 옮기지 않는다. 흐름에 맞춰 task 를 옮기는 것은 에이전트이고, 케이스 `keep-task-in-step-with-flow`(스킬 `runbook:keep-task-in-step-with-flow`)가 알리고 턴 끝에 막는다 — 흐름을 연 뒤 `task move <번호> active`.

## 일하는 차례

1. 요구사항을 쓴다(꼴은 tasks 의 task 스킬 "요구사항 꼴" — 제목·요청·출발·문제·요구·범위·수용 기준). 새 일이면 아무 자리(임시 폴더 등)에, 이미 task 가 있으면 그 `requirements.md`를 고쳐 써도 된다.
2. 연다 — 둘 가운데 하나:
   - 새 일: `open --new <영문 이름> --requirements <파일>`
   - 있는 task: `open <번호>` 또는 `open <번호>-<이름>` (`--requirements <파일>`을 주면 그 글로 바꿔 들여놓는다, 안 주면 task 의 지금 글)
3. task 를 흐름에 맞춘다: `task move <번호> active`(tasks 의 task 스킬). 그 뒤 흐름 명령마다(`pause`·`resume`·`merge`·`abandon`) 같은 차례 — 짝 표는 `runbook:keep-task-in-step-with-flow`. runbook 은 대신 옮기지 않는다.
4. 그다음은 coding-job 흐름 그대로다(coding-tools 의 coding-job 스킬 "리드가 도는 법" 3번부터 — 알림을 기다린다).

## `open`

```
open <번호>|<번호>-<이름> [--requirements <파일>] [--lead <이름>] [coding-job open 에 넘길 인자…]
open --new <이름> --requirements <파일> [--lead <이름>] [coding-job open 에 넘길 인자…]
```

- 넘길 인자(`--terminal`·`--machine` 등)는 그대로 coding-job open 뒤에 붙는다. 헷갈리면 `--` 뒤에 둔다(그 뒤는 모두 넘김).
- 리드(에이전트) 이름: `--lead`, 없으면 세션 환경 `STUDIO_AGENT`(agents 로 띄운 세션), 둘 다 없으면 tasks 의 규칙(작업 경로 폴더 이름). 이 이름이 task 의 `--agent`이고 coding-job 의 `--lead`다. `--lead`와 `STUDIO_AGENT`가 다르면 아무것도 하기 전에 멈춘다.
- 차례: 이웃 플러그인(tasks·coding-tools)을 찾는다(없으면 멈춤) → task 를 찾는다(`--new`면 같은 이름의 끝나지 않은 task 가 있으면 그것, 없으면 흐름 이름 규칙을 **열기 전에** 보고 `task open`) → 흐름 이름 규칙 → `task requirements <번호> [--from <파일>]`(꼴 검사 뒤 그 파일만 커밋 — tasks 의 일) → `coding-job open <번호>-<이름> --requirements <task 의 requirements.md> --lead <task 의 에이전트> [넘긴 인자]`. task 의 상태는 건드리지 않는다.
- 결과(JSON 하나): `{"task": {task, number, name, state, folder, requirements}, "flow": "<번호>-<이름>", "lead", "coding_job": <coding-job open 의 결과>, "notices": [이번에 한 것]}` — `state`는 task 의 지금 상태 그대로(새 task 면 `open`).
- **멈추면**(종료 2, `runbook: <까닭>`): 이미 만든 것은 그대로 남고(task 는 만든 그대로) 어디서 왜 멈췄는지와 이미 한 것을 알린다 — **고친 뒤 같은 명령을 다시 부르면 이어 간다**(있는 task 는 다시 만들지 않는다). coding-job 의 거절(같은 이름의 흐름이 이미 열림 등)은 그대로 전한다. 끝난(`done`) task 로는 열지 않는다.

## 이미 열린 흐름을 task 에 묶기 — `bind`·`unbind`

runbook 이전에 옛 이름으로 연 흐름(이름이 task 폴더 이름 `<번호>-<이름>`과 다른 것)은 이름 짝이 없어 task 와 잇지 못한다 — task 상태 맞추기(`runbook:keep-task-in-step-with-flow`)에서 통째로 빠진다. 그런 흐름을 있는 task 에 묶는다:

```
python3 "${CLAUDE_PLUGIN_ROOT}/src/scripts/open_flow_from_task/main.py" bind <번호>|<번호>-<이름> <흐름> [--lead <이름>]
python3 "${CLAUDE_PLUGIN_ROOT}/src/scripts/open_flow_from_task/main.py" unbind <번호>|<번호>-<이름> [--lead <이름>]
```

- 묶음은 **task 의 이력에 한 줄**로 남는다(tasks 의 `task note` — 커밋까지 tasks 의 일): `runbook 흐름 묶음 — <흐름>`, 풀면 `runbook 흐름 묶음 풀림 — <흐름>`. 지금 묶음은 마지막 줄이 정한다. runbook 은 자기 기록을 두지 않고 흐름(coding-job)은 건드리지 않는다. 이 줄을 손으로 `task note`로 써도 같은 뜻이지만 거절 검사를 거치지 않으니 이 명령으로 쓴다.
- 묶인 뒤에는 **그 흐름이 task 의 짝이다**(이름 짝 대신 — task 하나 ↔ 흐름 하나). 상태 맞추기의 알림·턴 끝 막기가 이름 짝과 똑같이 본다. 묶은 다음 턴 끝에 흐름 상태에 맞춰 task 를 옮기라는 글이 나오면 그대로 따른다(예: 흐름이 열림이면 `task move <번호> active`).
- 리드 이름: `--lead`, 없으면 세션 환경 `STUDIO_AGENT`, 둘 다 없으면 tasks 의 규칙. 흐름은 그 task 의 에이전트를 리드로 해서 묻는다(`coding-job state <흐름> --lead <에이전트>`).
- **거절**(종료 2, `runbook: <까닭>` — 아무것도 쓰지 않는다): 흐름 이름이 규칙(영문·숫자·`-`) 밖 · 없는 task · 끝난(`done`) task · 없는 흐름(`state`가 `none`) · 이미 다른 흐름에 묶인 task(먼저 `unbind`) · 이름 짝 흐름이 이미 있는 task · 다른 task 에 묶였거나 다른 task 의 이름 짝인 흐름. 닫힌(합쳐짐·버림) 흐름도 묶을 수 있다 — 그러면 task 를 `done`으로 옮기라고 알린다.
- 결과(JSON 하나): bind `{"task", "number", "name", "state", "flow", "flow_state", "lead", "commit"}`, unbind `{"task", "number", "name", "state", "flow"(푼 흐름), "lead", "commit"}`.
- `unbind`는 잘못 묶었을 때 푸는 길이다 — 묶인 흐름이 없으면 거절한다(이름 짝은 이름이 곧 짝이라 풀 수 없다). 푼 뒤에는 이름 짝으로 돌아가고 다른 task 에 다시 묶을 수 있다.
- 묶인 task 로는 `open`이 흐름을 새로 열지 않고, 막는 훅도 그 task 의 이름 짝 `coding-job open`을 막는다(흐름이 둘이 된다).

예: 옛 이름 흐름 `refund-v1`을 한글 이름 task 7(`7-환불`)에 묶는다.

```
python3 "<…>/open_flow_from_task/main.py" bind 7 refund-v1
→ {"task": "w1/7", "number": 7, "name": "환불", "state": "active", "flow": "refund-v1", "flow_state": "open", "lead": "w1", "commit": "…"}
```

## 막는 훅 (PreToolUse, Bash)

명령 글에 coding-job open(`…/coding_job/main.py open …`)이 있으면 — 한 줄에 묶인 조각(`;`·`&&`·`|`)과 `sh -c '…'` 안까지 — 넷을 본다. 누가 불렀나가 아니라 조건이다(직접 불러도 맞으면 지나간다):

1. `--requirements`가 task 폴더의 `requirements.md`이고, 그 task 가 흐름을 여는 작업 경로의 것
2. 흐름 이름이 그 task 폴더 이름과 같음
3. 그 task 의 에이전트가 이 리드(`--lead`, 없으면 `STUDIO_AGENT`)
4. 요구사항 꼴 검사 통과

하나라도 아니면 막고 이 스킬의 `open`과 직접 부르는 맞는 꼴을 알린다. 변수·치환으로 값을 풀 수 없으면 막는다. 다른 명령에는 걸리지 않는다. `open` 자신이 안에서 부르는 coding-job 은 훅에 보이지 않는다(조건을 스스로 채운다). tasks·coding-tools 가 안 깔렸으면 지나간다.

## 세션 시작 안내

새로 뜰 때·이어 뜰 때·`/clear` 뒤·대화를 줄인 뒤 긱이 아닌 세션에 서너 줄("코딩 작업은 task 에서 연다 …")이 들어간다. 긱 세션에는 넣지 않는다.

## 켜고 끄기

세팅 칸이 없다. 이 플러그인을 켠 홈이 곧 "이 방식으로 일한다"다 — 끄려면 플러그인을 끈다.
