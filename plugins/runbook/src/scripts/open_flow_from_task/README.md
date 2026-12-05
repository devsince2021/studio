이 패키지는 runbook 의 케이스 '코딩 흐름을 task 에서 연다'다. 쓰는 법은 스킬 문서 `src/skills/open-flow-from-task/SKILL.md`, 여기는 고치는 사람용 안쪽 설명.

## 명령

| 명령 | 누가 | 하는 일 |
|---|---|---|
| `open …` | 리드(스킬) | `libs/flow.py` — 차례와 멈춤은 스킬 문서 |
| `bind …`·`unbind …` | 리드(스킬) | `libs/bind.py` — 옛 이름으로 연 흐름을 task 에 묶고 푼다. 묶음은 `task note`로 이력에 한 줄(꼴은 공용 `src/scripts/libs/binding.py`), 흐름은 `coding-job state`로 묻기만 |
| `gate` | 훅(PreToolUse, Bash) | `libs/gate.py` — 표준 입력의 훅 JSON. 막으면 종료 2 와 표준 오류(까닭과 할 일), 아니면 0 |
| `brief` | 훅(SessionStart) | `libs/brief.py` — 긱이 아니면 `hookSpecificOutput.additionalContext`로 서너 줄. 늘 종료 0 |

모르는 입구 이름: 인자 없는 한 낱말이면 종료 0 과 stderr 한 줄(판을 되돌려 이 판에 없는 입구를 부르는 훅 줄이 도구를 막지 않게), 인자가 붙으면 잘못 친 명령으로 보고 쓰는 법과 종료 2(`main.py`).

## 부르는 축의 입구

`libs/packages.py`의 `AXES` 한 자리 — tasks 의 `task`(`list`·`open`·`show`·`requirements`·`which`·`note`), coding-tools 의 `coding-job`(`open`·`whoami`·`state`). 플러그인 찾기는 공용 `src/scripts/libs/axes.py`(환경 변수 `TASKS_ROOT`·`CODING_TOOLS_ROOT` → 모음 안 형제 → 캐시 꼴). import 하지 않는다.

## 흐름 이름 규칙

`libs/names.py`의 `FLOW_NAME` — coding-tools coding-job 의 흐름 이름 규칙(영문·숫자·`-`, 64자)과 같은 글. coding-job 이 바꾸면 여기도 고친다(open 이 task 를 만들기 전에 보려고 둔 사본 — 최종 판정은 coding-job open 이 다시 한다).

## 상태

두지 않는다 — 파일을 쓰지 않는다(시험 `StatelessTest`가 코드의 쓰기 낱말과 실행 뒤 남은 파일을 본다).
