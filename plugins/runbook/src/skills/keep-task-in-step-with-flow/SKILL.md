---
name: keep-task-in-step-with-flow
description: 코딩 흐름(coding-job)의 상태가 바뀌면 같은 이름(<번호>-<이름>)의 task 도 맞춰 옮긴다 — 흐름을 열면 active, 멈추면 hold, 다시 띄우면 active, 합치거나 버리면 done. 옮기는 것은 에이전트이고, 흐름 명령 직후 알림과 턴 끝 막기로 강제한다. "흐름 합쳤어", "흐름 멈춰", "task 상태 맞춰", 훅이 task 를 옮기라고 알릴 때 쓴다.
---

# keep-task-in-step-with-flow — task 를 흐름에 맞춘다

runbook 의 케이스 하나. 감싸는 명령은 없다 — 에이전트가 흐름 명령 뒤에 task 를 직접 옮기고, 이 케이스는 훅 둘로 그것을 지키게 한다. 상태를 두지 않는다 — 그때그때 task(tasks)와 흐름(coding-tools)에 묻는다.

## 왜

task 의 상태는 `task move`로만 바뀌고, 흐름이 합쳐져도 task 는 모른다(축이 다르다 — 축은 서로 모른다). 그래서 둘이 따로 논다. 짝은 이름으로 찾는다: **흐름 이름 = task 폴더 이름 `<번호>-<이름>`, 리드 = task 의 에이전트** — 단 task 이력에 흐름 묶음이 있으면 그 흐름(흐름을 task 에서 여는 법과 옛 흐름을 묶는 법은 `runbook:open-flow-from-task` — 그 케이스는 관계만 보고 상태는 옮기지 않는다).

## 짝 — 흐름 명령 뒤 task 를 옮기는 차례

| 흐름 명령(성공) | 흐름 상태 | task 가 있어야 할 상태 | 옮기는 명령 |
|---|---|---|---|
| `coding-job open` | 열림(`open`) | `active` | `task move <번호> active` |
| `coding-job pause` | 멈춤(`paused`) | `hold` | `task move <번호> hold` |
| `coding-job resume` | 열림(`open`) | `active` | `task move <번호> active` |
| `coding-job merge` | 합쳐짐(`merged`) | `done` | `task move <번호> done` |
| `coding-job abandon` | 버림(`abandoned`) | `done` | `task move <번호> done` |

- 흐름 명령이 성공하면 **곧바로** 같은 이름 task 를 옮긴다(`task`는 tasks 의 task 스킬 — 알림 글이 설치된 입구의 명령 줄 그대로를 준다).
- `open`인 task 를 `done`으로는 바로 못 간다(tasks 의 받는 길) — `active`를 거친다(알림 글이 두 명령을 차례로 준다). `hold → done`은 바로 된다(멈춰 둔 채 버린 흐름).
- **묶인 흐름도 똑같이 본다** — 옛 이름으로 연 흐름을 `bind`로 task 에 묶었으면(task 이력의 한 줄 `runbook 흐름 묶음 — <흐름>`, `runbook:open-flow-from-task` "이미 열린 흐름을 task 에 묶기") 그 흐름이 task 의 짝이다(이름 짝 대신). 이름이 흐름 이름 규칙 밖인 task(한글 이름 등)도 묶으면 본다. 알림 글은 `… 묶인 흐름 <흐름> 은 <상태>`로 가른다.
- **짝 task 가 없으면 아무것도 하지 않는다** — 묶지 않은 옛 이름 흐름, task 없이 연 흐름. 이름이 흐름 이름 규칙(영문·숫자·`-`) 밖이고 묶음도 없는 task 는 흐름이 있을 수 없어 보지 않는다.
- runbook 은 task 를 대신 옮기지 않는다.

## 명령 직후 알림 (PostToolUse, Bash)

Bash 명령 글에 coding-job 의 `open`·`pause`·`resume`·`merge`·`abandon` 호출이 있으면(한 줄에 묶인 조각·`cd`·`sh -c '…'` 안까지) 그 흐름의 같은 이름 task 를 찾고, 흐름의 **지금 상태**를 coding-tools 에 묻는다(`coding-job state`). task 가 짝의 상태가 아니면 도구 결과 옆에 글을 붙인다(막지 않는다 — 이미 실행됐다):

```
[runbook · task 를 흐름에 맞춘다] 흐름이 바뀌었다 — 같은 이름의 task 를 지금 옮긴다(…):
- task w1/12-refund-api 을 done 로 옮긴다(지금 active, 같은 이름 흐름은 merged): `python3 "<…>/task/main.py" move 12 done --agent w1`
```

- '성공했나'는 흐름의 지금 상태로 가린다 — 실패한 명령은 흐름이 그대로라(짝이 맞으면) 조용하다. 끊긴 명령은 묻지 않는다.
- 리드는 `--lead`, 없으면 세션 환경 `STUDIO_AGENT`, 그도 없으면 tasks 의 규칙(작업 경로 폴더 이름).

## 턴 끝 막기 (Stop)

턴을 끝낼 때 이 세션 리드의 **끝나지 않은 task**(`open`·`active`·`hold`)와 **최근 7일 안에 끝난 task**(`done`)마다 같은 이름 흐름의 상태를 coding-tools 에 한 번에 묻고, 짝이 아니면 막는다 — 무엇을 어디로 옮기는지 명령 그대로:

```
[runbook · task 를 흐름에 맞춘다] 턴을 끝내기 전에 task 를 같은 이름 흐름에 맞춘다(…):
- task w1/12-refund-api 을 active 로 옮긴다(지금 open, 같은 이름 흐름은 open): `python3 "<…>/task/main.py" move 12 active --agent w1`
(맞출 것: w1/12-refund-api open>active)
```

- **거꾸로 어긋남도 잡는다** — task 는 `done`인데 같은 이름 흐름이 아직 열림·멈춤이면 막는다. tasks 에는 `done`에서 나가는 길이 없어 task 는 되돌리지 않는다 — **흐름을 닫는다**(일이 끝났으면 `coding-job merge <흐름>`, 그만뒀으면 `coding-job abandon <흐름> "<까닭>"`). 흐름이 합쳐짐·버림·연 적 없음이면 맞다. 볼 `done` task 는 **최근 7일 안에 끝난 것**만(done 이 된 때는 tasks `list`의 `done_at`) — 끝나지 않은 task 와 한 번에 묻는다:

```
- task w1/12-refund-api 은 done 인데 같은 이름 흐름이 아직 열림(open)이다 — 일이 끝났으면 흐름을 닫는다: `python3 "<…>/coding_job/main.py" merge 12-refund-api --lead w1` 또는 `python3 "<…>/coding_job/main.py" abandon 12-refund-api "<까닭>" --lead w1` (done 은 되돌리지 않는다)
(맞출 것: w1/12-refund-api done<open)
```

- 흐름을 연 적 없는 task(상태 `none`)는 보지 않는다. 볼 task(끝나지 않은 것·최근에 끝난 것)가 없으면 아무것도 묻지 않는다. 볼 task 는 묶음을 읽으려 `task show`를 하나씩 부른다(묶음은 이력에 있고 `task list`에는 없다). 명령 직후 알림도 같은 볼 task 만 본다.
- 긱 세션은 지나간다 — 턴 끝 막기는 볼 task 가 있으면 긱인지 **먼저** 묻고(`task show`를 띄우기 전에) 긱이면 끝낸다. tasks·coding-tools 가 없거나 묻지 못하면 지나간다(stderr 한 줄).
- **task 하나 때문에 나머지를 놓지 않는다**: 볼 task 하나의 `task show`가 실패하거나, 이력의 묶음 이름이 흐름 이름 규칙 밖이면(손으로 쓴 `task note "runbook 흐름 묶음 — <흐름>"` 줄은 `bind`의 거절을 건너뛴다) 그 task 만 빼고 나머지를 맞춘다 — 뺀 것마다 stderr 에 한 줄(`runbook: task <리드>/<번호>-<이름> …`). 규칙 밖 묶음은 `unbind <번호>`로 풀고 `bind`로 다시 묶는다. 묶음은 손으로 쓰지 말고 `bind`로.
- **같은 까닭으로 두 번째면 지나간다**: 훅 때문에 이어 도는 중(`stop_hook_active`)이고 대화 기록에 같은 열쇠 줄(`(맞출 것: …)`)이 이미 있으면 stderr 한 줄만 남기고 끝낸다(끝없이 막지 않는다). 옮기지 못하는 까닭(받지 않는 길 등)이 있으면 사람에게 알린다.

## 흐름의 상태를 묻는 입구

coding-tools 의 `coding-job state <흐름>… --lead <리드>`(묻는 쪽이 누구든 쓰는 읽기 입구) — `open`·`paused`·`merged`·`abandoned`·`none`을 닫힌 흐름까지 답한다(합침·버림은 리드 가지의 기록 커밋으로). 리드 작업 경로에서 부른다.

## 켜고 끄기

세팅 칸이 없다. 이 플러그인을 켠 홈이 곧 "이 방식으로 일한다"다 — 끄려면 플러그인을 끈다.
