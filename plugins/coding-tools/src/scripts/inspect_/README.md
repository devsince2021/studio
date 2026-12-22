이 패키지는 `coding-job`가 부르는 안쪽 부품이다. 에이전트가 직접 부르지 않는다.

# inspect — 끝 확인 (C3)

긱 작업 경로 하나를 보고 빠진 것이 없는지 검사한다. 고치지 않고 읽기만 한다. 규칙은 `--rules <coding-job.json>`으로 받은 파일만 읽는다(흐름을 부르지 않는다).

```
python3 plugins/coding-tools/src/scripts/inspect_/main.py run --worktree <긱 작업 경로> --lead <리드> --flow <흐름> --rules <coding-job.json> [--base <리드 브랜치>]
```

## 검사 (끝 확인 여섯 가운데 다섯)

| 번호 | 무엇 | 규칙 칸 |
|---|---|---|
| 1 | 기록 파일이 다 있음(`<흐름 폴더>/` 아래) | `records` |
| 2 | 단계 커밋이 순서대로 다 있음 — 흐름 커밋(HEAD에서 첫째 부모 줄로 제 `req`까지 — 제목 `<흐름> req:`이면서 제 기록 폴더의 `requirements.md`를 건드린 커밋, guard와 같은 판정)마다 제목이 사슬 안(`title`)이고 앞 단계(`needs`)·한 번만(`once`)·멈춤(`pause`)을 지킴, 빈 단계(`empty`)는 빈 커밋, 할 일 단계(`todo`)는 `#N`(제목 콜론 뒤 맨 앞에 이어진 `#N` 묶음만 할 일 번호, 묶음 속 `#7a` 같은 번호 꼴 아닌 `#` 낱말은 건너뛰되 묶음은 잇는다 — 설명 속 `#239`·`PR #246`·`implement parser #3`은 읽지 않는다, 규칙 `todo`·`libs/flowlog.py` `todo_numbers`), 필수 단계(`required`)가 다 있음, 마지막 작업 긱 커밋이 `done`. 흐름 안의 병합 커밋(부모 둘 이상, 단계 없음)은 사슬 밖으로 세지 않고, 다른 부모 쪽에서 들어온 커밋(첫째 부모에 없는 것)이 이 브랜치 밖의 가지(로컬 가지·원격 가지)에 다 있는지만 본다 — 어느 다른 가지에도 없는 커밋이 있으면 막는다 | `steps`·`pause`·`title`·`todo` |
| 3 | 할 일마다 시험이 구현보다 먼저 — `plan.md` `## 할 일`(`- [x] N. …`)이 모두 `[x]`, 할 일마다 `run: #N`, `TDD 예외`가 아니면 첫 `test: #N`이 첫 `run: #N`보다 앞, 할 일에 없는 번호의 커밋 없음 | `plan_todos` |
| 5 | 요구 번호(`requirements.md` `## 요구`의 R1…)가 `plan.md`나 `retro.md`에서 모두 가리켜짐 | `requirements_refs` |
| 6 | 작업 경로가 깨끗함(`git status --porcelain --untracked-files=all`이 빔) | |

4(설계·코드 검토 지적이 모두 처리됨)는 `review` 패키지의 몫이다 — `coding-job inspect`가 둘을 함께 불러 여섯으로 묶는다.

## 출력

`{"ok", "folder", "checks": [{"n", "name", "ok", "problems": [...]}], "warnings": [...], "size"}` — 종료 코드 0(판정은 `ok`로). `size`는 커밋으로 안 마지막 크기(`small`·`normal`, `libs/sizes.py`) — `coding-job inspect`가 `small`이면 4에서 설계 검토를 건너뛴다.

`warnings`는 판정이 아닌 경고다(`ok`에 들지 않는다). `--base <리드 브랜치>`를 주면 제 `req` 아래에 그 브랜치에 없는 커밋(`<base>..<제 req>^`)이 있을 때 한 줄 — 개수, 그 가운데 흐름 기록 커밋(제목 `title` 꼴) 개수와 앞 셋. 리드 브랜치를 다시 쓴 뒤 옛 꼴 리베이스로 따라온 옛 리드 커밋일 수 있다(합치면 두 벌). `--base`가 없으면 이 경고는 없다. 규칙에 `plan_outside`가 있고 `plan.md`에 그 절(`## 범위 밖에 필요한 변경`)이 없으면 한 줄 — 이 절이 설계에 꼭 있게 되기 전에 낸 설계일 수 있다(판정 아님, 도는 흐름을 멈추지 않으려고).

## 멈추는 경우 (종료 코드 2)

작업 경로가 절대 경로의 폴더가 아님, 규칙 파일을 못 읽음·열쇠가 빠짐, 제 `req` 커밋(제 기록 폴더의 `requirements.md`를 건드린 `<흐름> req:`)을 찾지 못함 — 다른 리드의 같은 이름 흐름 `req`는 제 것으로 보지 않는다.
