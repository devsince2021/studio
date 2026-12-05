# tasks — 작업 상태 (B축)

작업 하나의 상태를 기록한다: 요구사항·진행 상태(`open`·`active`·`hold`·`done`)·이력·넘길 일. 에이전트마다 자기 작업 경로의 `<기록 뿌리>/<에이전트 이름>/<번호>-<이름>/`(뿌리 기본 `.agents/tasks`, 스튜디오 세팅으로 바꿈)에 자기 번호로 열고, 명령 하나가 바꾼 기록 파일을 스스로 커밋한다. 다른 축(place·agents·coding-tools)을 부르지도 알지도 않는다.

## 설치

```
/plugin install tasks --marketplace devsince2021/studio
/plugin install tasks@studio
```

첫 줄은 모음 등록까지 한 번에 한다(Claude Code 2.1.275 이상). 둘째 줄은 `/plugin marketplace add devsince2021/studio`로 모음을 등록한 뒤의 꼴이다. 셸 명령·다른 Claude 홈에 깔기·의존 플러그인·업데이트와 지우기는 [모음 README](../../README.md#install).

## 스킬

| 스킬 | 한 줄 |
|---|---|
| `task` | 작업 열기·진행 상태 옮기기·보기·목록(열린 넘길 일 모음 포함)·이력 한 줄·넘길 일 남기기와 정하기·요구사항 들여놓기(`requirements`)·경로가 어느 작업의 것인가(`which`) |

## 패키지

| 패키지 | 한 줄 | 스킬 |
|---|---|---|
| `requirements` (B1) | `requirements.md` 틀 만들기·꼴 검사(제목·요청·출발·문제·요구·범위·수용 기준) | 없음 |
| `progress` (B3) | 진행 상태 값과 옮기는 길(`src/rules/progress.json`)·길 검사 이름 | 없음 |
| `history` (B4) | `history.md`에 한 줄씩 덧붙이기 | 없음 |
| `carry` (B5) | `carry.md` 넘길 일 표 — `open`으로 남기고 `taken`·`dropped`로 정함 | 없음 |
| `task` (B6) | 번호로 작업 폴더를 찾아 아래 넷에 `--folder`로 넘기고, 바뀐 기록을 커밋 하나로 묶음 | 있음 |

아래 넷은 README도 따로 없다 — 명령은 각 `main.py` 머리 주석과 `src/skills/task/SKILL.md`.

## 의존

```
task ──→ requirements, progress, history, carry
```

- `task`만 아래 넷의 입구를 부른다. 아래 넷은 서로와 `task`를 부르지 않고, 파일만 고치며 git을 모른다.
- `progress`의 길 검사는 이름뿐이다 — 검사는 `task`가 돌려 `--passed`로 알린다.
- 지금 git 작업 경로 안에서만 읽고 쓴다(세팅 파일은 자기 칸 `tasks.task.records`만 읽는다). coding-tools(C축)와는 서로 부르지 않는다 — 잇는 것은 둘을 함께 쓰는 에이전트다.

## 설정·규칙 파일

| 파일 | 담는 것 |
|---|---|
| `src/rules/progress.json` | 상태 넷·처음 값 `open`·받는 길 여섯(`open→active`는 요구사항 검사, `open→hold`, `active↔hold`, `active→done`, `hold→done`) |

기록 파일(커밋함): `<작업 경로>/<기록 뿌리>/<에이전트>/<번호>-<이름>/` 아래 `task.json`·`requirements.md`·`history.md`·`carry.md`.

세팅 파일(커밋 안 함, 스튜디오 세팅 `<본 저장소>/.claude/studio.local.json`)의 이 플러그인 칸 — 기록 뿌리(없으면 기본 `.agents/tasks`):

```json
{"tasks": {"task": {"records": {"default": ".agents/tasks", "by_agent": {"<에이전트>": "<하위 폴더>/.agents/tasks"}}}}}
```

여는 순간 뿌리를 `task.json`의 `records`에 박고, 찾을 때는 세팅의 뿌리와 기본 뿌리를 훑는다(`src/skills/task/SKILL.md` "기록 자리").

## 저장소에서 바로 부르기

이 플러그인 자체를 개발·시험할 때만 쓴다. 설치해 쓰는 세션은 스킬 문서가 보여 주는 명령 줄을 그대로 부른다 — `${CLAUDE_PLUGIN_ROOT}`가 모음 폴더(디렉터리 소스로 등록된 모음, 예: release 작업 폴더) 안 이 플러그인 꼭대기로 치환돼 보이고, 설치 사본(cache)이 아니다. 모음 폴더가 새 판으로 옮겨지면 update·세션 다시 켜기 없이 다음 명령부터 새 코드다(루트 `.agents/rules/architecture.md` "설치와 반영").

```
python3 plugins/tasks/src/scripts/task/main.py <명령> … [--agent <에이전트 이름>]
```

명령·기록 꼴·멈추는 경우는 `src/skills/task/SKILL.md`.
