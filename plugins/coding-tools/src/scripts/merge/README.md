이 패키지는 `coding-job`가 부르는 안쪽 부품이다. 에이전트가 직접 부르지 않는다.

# merge — 합치기 (C4)

리베이스·기록 커밋·합치기. 받은 작업 경로와 브랜치만 다룬다 — 흐름·긱·규칙을 모른다. 강제(`--force`·`-D`·`reset --hard`)와 푸시는 없다.

```
python3 plugins/coding-tools/src/scripts/merge/main.py <명령> …
```

## 명령 (JSON 출력)

| 명령 | 하는 일 | 결과 |
|---|---|---|
| `rebase --worktree <작업 경로> --onto <브랜치> [--upstream <rev>] [--keep-conflict] [--exact]` | `--exact`(`--upstream`과 함께만)면 '할 일 없음'으로 건너뛰는 것은 `--upstream` rev 가 `<브랜치>`와 같을 때뿐이다 — `<브랜치>`가 HEAD 의 조상이어도 rev 뒤 커밋만 `<브랜치>` 위로 다시 놓는다(묶음 쌓기에서 앞 구성원을 뺀 뒤 위 구성원을 다시 쌓을 때). 그 작업 경로를 `<브랜치>` 위로 리베이스. 병합 커밋은 병합 그대로 옮긴다(`--rebase-merges` — 다른 부모 쪽 커밋을 펴서 새 해시로 다시 놓지 않는다, 다른 부모 쪽이 옮길 바탕의 자손이 아니면 그 커밋은 해시 그대로). `--upstream`을 주면 그 rev 뒤의 커밋(`<rev>..HEAD`)만 옮긴다(`git rebase --rebase-merges --onto <브랜치> <rev>` — `<브랜치>`가 다시 쓰여도 그 옛 커밋이 따라오지 않는다, `<rev>`는 HEAD의 조상이어야 하고 아니면 멈춤, 결과의 `base`가 된다). 없으면 `git rebase --rebase-merges <브랜치>`. 이미 위에 있으면(`merge-base`가 `<브랜치>` 머리) 하지 않음. 부딪히면 `rebase --abort`로 되돌리고 멈춤(까닭에 부딪힌 파일·`before` 머리·`onto` 머리) — `--keep-conflict`면 되돌리지 않고 진행 중인 채로 두고 `conflict: true`·`files`(부딪힌 파일)를 돌려준다(종료 0, 흐름이 긱에게 넘긴다). `base`는 옛 바탕(`--upstream`이면 그 rev, 아니면 리베이스 전 `merge-base`). 리베이스 중이거나 커밋 안 된(추적 파일) 변경이 있으면 멈춤. 리베이스했으면 `leftovers` — 옛 바탕 트리에 있다 새 바탕 트리에서 사라진 폴더 가운데, 지금 폴더가 남아 있고 안이 전부 무시된 파일인 것(맨 위 폴더만, 작업 경로 기준 상대 경로). 지우지 않는다 | `{"rebased", "conflict", "before", "after", "base", "onto", "leftovers"[, "files"]}` |
| `leftovers --worktree <작업 경로> --before <rev> --after <rev>` | `rebase`의 `leftovers`와 같은 셈을 두 rev 사이로(긱이 끝낸 리베이스 뒤 흐름이 부른다) | `{"leftovers"}` |
| `record --worktree <작업 경로> --title <한 줄> [--body <본문>]` | 빈 기록 커밋(`git commit --allow-empty --only`, 경로 없음 — 스테이징된 다른 변경은 싣지 않음). 같은 작업 경로의 다른 git이 잡은 `index.lock`으로 실패하면 0.25초 간격으로 20번까지 다시 시도(다른 실패는 바로 멈춤) | `{"commit", "title"}` |
| `merged --lead-worktree <리드 작업 경로> --branch <브랜치>` | 그 브랜치가 리드 HEAD에 들어갔나 | `{"branch", "exists", "merged", "tip"}` |
| `ff --lead-worktree <리드 작업 경로> --branch <브랜치>` | 리드 작업 경로에서 `merge --ff-only`. 리드 작업 경로에 커밋 안 된 추적 변경이나 리베이스 중이면 멈춤, fast-forward가 안 되면 멈춤 | `{"before", "after", "branch"}` |

흐름은 이 넷으로 `plan-review-ask`·`check`·`pass`·`merge` 빈 커밋을 남기고(`record`), 합칠 때 (합칠 조건은 흐름이 먼저 본다) → `rebase` → (끝 확인·pass 확인은 흐름) → `record` → `ff`를 차례로 부른다. 긱 치우기(내리기·탭·작업 경로·브랜치)는 `gig`의 몫이다.

## 멈추는 경우 (종료 코드 2)

경로가 절대 경로의 폴더가 아님, 리베이스 중, 커밋 안 된 변경, 리베이스 부딪힘(`--keep-conflict`가 아니면 — 되돌림 결과를 함께 알림), fast-forward 안 됨, 제목이 비었거나 여러 줄, git 실패.
