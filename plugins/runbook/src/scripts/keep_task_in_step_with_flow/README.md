이 패키지는 runbook 의 케이스 'task 를 흐름에 맞춘다'다. 쓰는 법은 스킬 문서 `src/skills/keep-task-in-step-with-flow/SKILL.md`, 여기는 고치는 사람용 안쪽 설명.

## 명령

| 명령 | 누가 | 하는 일 |
|---|---|---|
| `after` | 훅(PostToolUse, Bash) | `libs/after.py` — 표준 입력의 훅 JSON. 알릴 것이 있으면 `hookSpecificOutput.additionalContext`(사건 PostToolUse), 늘 종료 0 |
| `stop` | 훅(Stop) | `libs/stop.py` — 막으면 종료 2 와 표준 오류(까닭과 옮길 명령), 아니면 0 |

모르는 입구 이름은 인자와 관계없이 종료 0 과 stderr 한 줄(입구가 모두 훅 — 판을 되돌려도 훅 줄이 막지 않게), 입구 이름이 없으면 쓰는 법과 종료 2(`main.py`).

짝(흐름 상태 → task 상태)·흐름 명령 목록·흐름 이름 규칙은 `libs/names.py` 한 자리, 두 훅이 같이 쓰는 판정과 글은 `libs/sync.py`. task 의 짝 흐름은 `sync.with_flows` — task 이력의 흐름 묶음(1번 케이스 `bind`, 꼴은 공용 `src/scripts/libs/binding.py`)이 있으면 그 흐름, 없으면 이름 짝 `<번호>-<이름>`. 볼 task(`sync.watched`)마다 `task show` 한 번 — `stop`은 그 앞에 긱인지 묻는다(긱이면 show 를 띄우지 않는다). show 가 실패한 task·묶음 이름이 흐름 이름 규칙 밖인 task 는 짝 없이 두고 그 task 만 뺀다(두 훅 모두 stderr 에 한 줄씩, 나머지는 맞춘다).

`stop`이 보는 task 는 끝나지 않은 것과 done 이 된 지 `names.DONE_DAYS`(7일 — 조절 값, runbook 에 `.env.*`가 없어 코드 상수) 안의 것 — 시각은 tasks `list`의 `done_at`. done task 의 흐름이 열림·멈춤이면(거꾸로 어긋남) `sync.out_of_step`이 있어야 할 상태 None 으로 내고 글은 흐름을 닫는 명령(done 은 되돌리지 않는다).

## 부르는 축의 입구

`libs/packages.py`의 `AXES` — tasks 의 `task`(`list`·`show` — 흐름 묶음은 이력에 있다), coding-tools 의 `coding-job`(`state`·`whoami`). 플러그인 찾기는 공용 `src/scripts/libs/axes.py`, 명령 글 읽기는 공용 `src/scripts/libs/shell.py`. import 하지 않는다. `task move`는 부르지 않는다(옮기는 것은 에이전트 — 알림 글에 그 명령 줄만 적는다).

## 같은 까닭의 두 번째

상태를 두지 않으므로 앞에서 막았는지는 대화 기록(Stop 입력의 `transcript_path`, 끝 512KB)에서 막은 글의 열쇠 줄 `(맞출 것: …)`을 찾아 안다 — 막은 글은 기록에 `Stop hook feedback:` 아래 그대로 남는다. 열쇠 줄은 JSON 으로 감싸도 바뀌지 않는 글자만 쓴다.

## 상태

두지 않는다 — 파일을 쓰지 않는다(시험 `open_flow_from_task`의 `StatelessTest`가 모든 케이스 코드의 쓰기 낱말을, 이 케이스의 `StatelessTest`가 실행 뒤 남은 파일을 본다).
