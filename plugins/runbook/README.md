# runbook — 일하는 차례

축(tasks·coding-tools)을 위에서 엮어 부르는 **케이스 패키지들의 모음**이다. 케이스 하나 = 패키지 하나 = "이런 일은 이 차례로"를 감싸는 명령과 그것을 지키는 훅. 상태를 두지 않는다 — 기록 파일·세팅 칸·캐시를 만들지 않고, 기록은 task(tasks)와 흐름(coding-tools)에 있다. 축은 runbook 을 모르고, 축끼리도 서로 모른다.

## 설치

```
/plugin install runbook --marketplace devsince2021/studio
/plugin install runbook@studio
```

첫 줄은 모음 등록까지 한 번에 한다(Claude Code 2.1.275 이상). 둘째 줄은 `/plugin marketplace add devsince2021/studio`로 모음을 등록한 뒤의 꼴이다. 이 플러그인은 `tasks`·`coding-tools`를 부르니 함께 깐다. 셸 명령·다른 Claude 홈에 깔기·의존 플러그인·업데이트와 지우기는 [모음 README](../../README.md#install).

## 스킬

| 스킬 | 한 줄 |
|---|---|
| `open-flow-from-task` | 코딩 흐름을 task 에서 연다 — task 를 찾거나 열고 요구사항을 들여놓고 같은 이름의 coding-job 흐름을 연다(관계만, 상태는 옮기지 않는다). 옛 이름으로 이미 연 흐름은 `bind`로 task 에 묶고 `unbind`로 푼다(task 이력에 한 줄) |
| `keep-task-in-step-with-flow` | 흐름의 상태가 바뀌면 같은 이름 task 도 맞춰 옮긴다(열림 → active, 멈춤 → hold, 합쳐짐·버림 → done) — 옮기는 것은 에이전트, 훅이 알리고 턴 끝에 막는다. 거꾸로(task 는 done 인데 흐름이 아직 열림·멈춤, 최근 7일 안에 끝난 것) 도 잡아 흐름을 닫게 한다(done 은 되돌리지 않는다) |

## 패키지(케이스)

| 패키지 | 한 줄 | 스킬 |
|---|---|---|
| `open-flow-from-task` | 감싸는 명령 `open`·묶기 `bind`·풀기 `unbind`, 막는 훅 `gate`(coding-job open 이 task 와 짝이 맞나), 세션 시작 안내 `brief` — 관계만 | 있음 |
| `keep-task-in-step-with-flow` | 흐름 명령 직후 알림 `after`(PostToolUse), 턴 끝 막기 `stop`(Stop) — 상태 | 있음 |

케이스 패키지는 무엇을 하는지 드러나는 설명적인 이름으로 짓는다(예 `open_flow_from_task` — 부르는 이름·스킬은 `open-flow-from-task`). 케이스끼리는 서로 부르지 않고, 같이 쓸 것(이웃 플러그인 찾기·훅 입출력 꼴·작은 셸 읽기)은 공용 자리 `src/scripts/libs/`에 둔다.

## 의존

```
open-flow-from-task ──→ tasks: task        (list·open·show·requirements·which·note)
                    └─→ coding-tools: coding-job  (open·whoami·state)
keep-task-in-step-with-flow ──→ tasks: task        (list·show)
                            └─→ coding-tools: coding-job  (state·whoami)
```

- runbook 만 축의 입구를 부른다(위 → 아래 한 방향, 입구 명령으로만 — import 하지 않는다).
- tasks·coding-tools 가 없으면 `open`은 멈추고, 훅은 지나간다.
- 세션 환경 `STUDIO_AGENT`(agents 가 세션을 띄울 때 넣는 에이전트 이름)를 리드 이름으로 읽는다.

## 훅

케이스마다 자기 폴더에 선언한다(`src/scripts/<케이스>/hooks.json` — 정본, Claude 의 hooks.json 과 같은 꼴). Claude 가 읽는 것은 그것들을 묶은 `src/hooks/hooks.json` 한 파일이다 — 손으로 고치지 않고 저장소 꼭대기에서 `python3 .agents/tools/bundle_hooks.py`로 묶어 함께 커밋한다(어긋나면 구조 검사가 실패). 지금: PreToolUse(Bash) → `open_flow_from_task/main.py gate`, SessionStart(startup·resume·clear·compact) → `open_flow_from_task/main.py brief`, PostToolUse(Bash) → `keep_task_in_step_with_flow/main.py after`, Stop → `keep_task_in_step_with_flow/main.py stop`.

케이스를 새로 더할 때: `src/scripts/<설명적인 이름>/` 폴더(패키지 꼴) → 그 폴더에 `hooks.json`(훅이 있으면) → `python3 .agents/tools/bundle_hooks.py` → 스킬·구조 검사의 `WEAVERS`·`SKILL_COUNT` → 커밋.

## 설정

세팅 칸이 없다. 이 플러그인을 켠 홈이 곧 "이 방식으로 일한다"다 — 끄려면 플러그인을 끈다.

## 저장소에서 바로 부르기

이 플러그인 자체를 개발·시험할 때만. 설치해 쓰는 세션은 스킬 문서가 보여 주는 명령 줄을 그대로 부른다.

```
python3 plugins/runbook/src/scripts/open_flow_from_task/main.py open …
```
