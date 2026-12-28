# coding-tools — 도구 상자 (C축)

코딩 작업 하나를 작업 흐름 `coding-job`(요구 → 설계 → 설계 검토 → 시험·구현 → 코드 검토 → 반영 → 마무리 → 검증(흐름이 직접 뒤에서 돌리거나 밖에 맡김)·통과 확인 → 합치기)으로 리드와 일회성 긱이 나눠 돈다. 단계는 긱 브랜치의 커밋 제목으로만 남고, 훅이 차례와 울타리를 지킨다. 다른 축(place·agents·tasks)을 부르지도 import하지도 않는다(완전 독립).

## 설치

```
/plugin install coding-tools --marketplace devsince2021/studio
/plugin install coding-tools@studio
```

첫 줄은 모음 등록까지 한 번에 한다(Claude Code 2.1.275 이상). 둘째 줄은 `/plugin marketplace add devsince2021/studio`로 모음을 등록한 뒤의 꼴이다. 셸 명령·다른 Claude 홈에 깔기·의존 플러그인·업데이트와 지우기는 [모음 README](../../README.md#install).

**권한 경고.** 이 플러그인이 여는 긱 세션은 늘 `--dangerously-skip-permissions --permission-mode bypassPermissions`로 뜬다. 셸 명령·파일 고치기를 포함한 모든 도구를 묻지 않고 돌린다는 뜻이다. 긱마다 넘기는 설정(`--settings`)에도 `permissions.defaultMode: "bypassPermissions"`·`crossSessionInbound: "accept"`가 막기 목록·흐름 훅과 함께 들고, 다른 기기의 긱 홈을 마련할 때는 `skipDangerousModePermissionPrompt: true`·`crossSessionInbound: "accept"`를 쓴다(`src/presets/gig-home.json`). `crossSessionInbound: "accept"`는 같은 기기의 다른 Claude 세션이 소켓으로 보낸 메시지를 붙잡아 두지 않고 받는다는 뜻이다. 띄우는 플래그를 끄는 스위치는 없다. 믿는 기기·저장소에서만 쓰고, 그렇지 않으면 이 플러그인을 깔지 않는다. 자세한 것은 [모음 README](../../README.md#permissions-and-cross-session-messages).

## 스킬

| 스킬 | 한 줄 |
|---|---|
| `coding-job` | 리드가 흐름을 열고(`open` — 작은 흐름은 `--size small` — 작업 긱을 `model.work_small`로, 설계 검토를 건너뛰고 리뷰어 하나, 계약·proto·마이그레이션·빌드 설정을 바꾸면 `done`에서 막힘(`size.small_forbid`), 올릴 때 `size` — 빠진 설계 검토·둘째 리뷰어를 돌림)·설계 검토를 맡기고(`review`·`resume` — `resume`은 내려간 작업 긱을 같은 대화로 다시 띄우기도)·흐름을 잠시 세우거나(`pause` — 쉬는 긱을 내리고 탭을 닫음) 버리고(`abandon` — 긱 가지는 남김)·검증을 뒤에서 돌리거나 맡기고 종료 코드로 통과를 확인하고(`check`·`pass`)·바탕을 올리고(`rebase` — 부딪히면 긱이 푼다)·합친다(`merge`). 긱을 다른 기기에서 돌릴 수 있다(`open --machine` — 리드 세션 환경의 닿는 법 명령 `STUDIO_REACH`로), 연 긱을 다른 기기로 옮길 수 있다(`move` — 복사·대조·이어 띄움 확인 뒤 옛 것 정리, 실패하면 되돌림). 긱에게 가는 글은 흐름이 직접 보내고(`send`), 긱은 막히면 기록(`asks.md`)에 묻는다 — 리드 쪽 지켜보기 프로세스가 리드 차례·멈춤·물음을 리드 세션에 알린다(`watch`는 사건 파일 길). 긱의 계정이 리드와 어긋나면 리드 계정으로 같은 대화를 다시 띄운다(`reauth` — `--all`은 어긋난 작업 긱 전부, 리드가 다시 뜰 때는 리드 시작 훅이 저절로). 긱은 `step`으로 단계 안내를 받는다. `inspect`·`status`, 묻는 쪽이 누구든 쓰는 읽기 `whoami`(이 세션이 긱인가)·`state`(닫힌 흐름까지 지금 상태) |

## 패키지

| 패키지 | 한 줄 | 스킬 |
|---|---|---|
| `coding-job` (C1) | 흐름 — 순서와 단계를 넘을 때 지킬 조건. 아래 다섯을 엮음 | 있음 |
| `review` (C2) | 리뷰어 지시문 셋(plan·behavior·docs)과 지적·처리 줄의 꼴과 확인 | 없음 — `src/scripts/review/README.md` |
| `inspect` (C3) | 긱 작업 경로 끝 확인(기록 파일·단계 차례·시험 먼저·요구 번호·깨끗함) | 없음 — `src/scripts/inspect_/README.md` |
| `merge` (C4) | 리베이스(부딪히면 되돌림)·빈 기록 커밋·합쳐졌나·`--ff-only` | 없음 — `src/scripts/merge/README.md` |
| `guard` (C5) | 긱 훅(`pre-tool`·`stop`)과 리드 훅(`lead-stop`·`lead-pre-tool`, 기본 꺼짐), 읽기(`turns`·`probe`·`can`·`lead-hooks`·`trusted-scripts`·`whoami`), 세팅 칸 `coding-tools.guard` 안내(`config`). 모든 세션의 명령 규칙은 agents `command-rules`로 옮겼다 | 없음 — `src/scripts/guard/README.md` |
| `gig` (C6) | 긱의 작업 경로·브랜치·탭·띄우기(`--model` 고정)·내리기·치우기, 탭 자리 준비(`ready`), 다른 기기의 긱 홈 마련(`home`), 살아 있는 세션 찾기(`show`·`named`·`under`). 긱이 있는 기기에서 돈다(다른 기기면 coding-job 이 그 기기의 이 입구를 실행 앞머리 너머로 부른다) | 없음 — `src/scripts/gig/README.md` |

## 의존

```
coding-job ──→ gig, review, inspect, merge, guard
```

- `coding-job`만 아래 다섯의 입구를 부른다. 아래 다섯은 서로와 다른 축을 부르지 않는다.
- `inspect`·`guard`는 규칙을 `--rules <coding-job.json>`으로 받은 파일에서만 읽는다(흐름을 import하지 않는다).
- 패키지끼리 같은 판정(이 흐름의 커밋 찾기·검증 기록의 상태·설계의 범위 밖 절·플러그인 판)은 축 안 공용 자리 `src/scripts/libs/`에 한 벌 두고 같이 쓴다(패키지 → libs 한 방향). 폴더 이름은 `src/scripts/coding_job`·`src/scripts/inspect_`(부르는 이름은 `coding-job`·`inspect`).
- 긱은 리드의 계정을 따르고 리드가 관리한다. 리드 세션의 기기와 관계없이 등록된 기기 어디서든 연다(`open --machine` — 리드 세션 환경의 `STUDIO_REACH`, 같은 기기면 리드 홈을 같이 쓴다. `--machine` 없이 새 흐름을 열면 그 명령에 덜 바쁜 기기를 고르게 한다 — `--pick`, 못 고르면 이 기기에 알림 한 줄). 리드 → 긱 글은 흐름이 긱 소켓에 직접 쓰고, 긱 → 리드는 커밋과 기록(`asks.md`)뿐이며 리드 쪽 지켜보기 프로세스가 리드에게 알린다.

## 설정·규칙 파일

| 파일 | 담는 것 | 바꾸기 |
|---|---|---|
| `src/rules/coding-job.json` | 단계 규칙의 정본 — 단계·차례·누가·관문·막는 git·지적 꼴·기록 자리·설계에 꼭 있는 절 `## 범위 밖에 필요한 변경`(`plan_outside`)·`done` 전 좁은 검사 증거 파일(`narrow`) | — |
| `src/presets/settings.json` | 프로젝트마다 바꾸는 값 — 터미널(`orca`)·긱 모델(`opus`, 작은 흐름 `open --size small`의 작업 긱은 `model.work_small` — 칸이 없으면 `model.work`, normal 흐름의 설계 검토 뒤 구현은 `model.work_impl` — 칸이 없으면 꺼짐)·작은 흐름의 `done`을 막을 경로 글롭(`size.small_forbid` — 칸이 없으면 규칙 `sizes.small_forbid` 기본값)·검증 길 하나 — 흐름이 직접 돌리는 `verify.run` 또는 밖에 맡기는 `verify.submit`·`confirm`(함께 적으면 멈춤, 모두 비면 `pass`가 멈춤 — 밖에 맡기는 길은 `verify.at`으로 리드 작업 경로에서도, 선택 `verify.status`는 지켜보기가 check 뒤 1분마다 묻는 상태 명령으로 종료 코드 0 통과·10 실패·11 도는 중·12 죽음 — 끝을 리드에 한 번 알릴 뿐 판정은 `confirm`)·긱 울타리가 믿는 스크립트(`gig.trusted_scripts`)·코드 트리에서 더 뺄 경로(`verify.exclude` — 흐름 밖 기록이 merge 리베이스로 pass 를 무효로 만들지 않게, 열 때 흐름 기록에 박음. 저장소 꼭대기 기준 경로 그대로만 — 글롭 글자(`*?[`)·`:`로 시작하는 글은 읽을 때 멈춤)·`done` 전 좁은 검사(`verify.narrow` — `[{"paths": [글롭…], "run": [명령…]}]`, 긱이 `coding-job narrow`로 흐름이 바꾼 곳에 맞는 것만 돌려 증거 `narrow-check.json`을 남기고 `done` 관문 `narrow-checked`가 그 증거를 요구, 없으면 `[]`)·리베이스 뒤 앞 통과를 다시 쓰지 않을 경로 글롭(`verify.reuse_never` — 바탕 변경이 걸리면 늘, 흐름 변경이 걸리면 바탕 변경이 그 파일이 내놓는 이름을 쓰거나 이름을 못 읽는 꼴일 때만, 칸이 없으면 이 파일의 기본 목록, `["*"]`이면 재사용 끔)·리베이스 뒤 재사용에서 겹침을 넘길 두 칸(`verify.reuse_overlap_ok` — 검증이 그 파일 내용에 기대지 않는다고 저장소가 보증하는 경로 글롭, 문서 가드·이름 검사가 읽는 문서면 넣지 않거나 그 검사를 둘째 칸에, `verify.reuse_overlap_check` — 겹침을 넘기기 전 합친 트리에서 차례로 돌릴 가벼운 검사 명령의 배열, 한 명령의 한계는 `verify.reuse_overlap_seconds`(초, 없으면 조절 값 `CODING_TOOLS_CODING_JOB_REUSE_OVERLAP_CHECK_SECONDS` 운영 3600 — VM 검사도 들어갈 수 있어 넉넉히). 겹친 파일이 모두 첫 칸에 걸리고 둘째 칸이 모두 종료 0 일 때만 넘기고, 둘째 칸이 비었음·실패·시간 넘김이면 재검증, 기본은 둘 다 `[]`)·묶음 검증(`verify.batch` — `{"size": <한 묶음의 흐름 수, 기본 3>, "first": [위험 흐름 글롭…, 기본 `verify.reuse_never`]}`, 칸이 없으면 `coding-job batch`가 멈추고 다른 동작은 그대로, 칸이 있고 새 검증을 기다리는 흐름이 둘 이상이면 리드 턴 끝 훅·`status`·지켜보기가 흐름마다 `check` 대신 `batch open` 한 줄을 권한다 — 이 파일에는 칸을 두지 않는다)·프로젝트가 주는 설계 안내(`plan.notes` — 리드 작업 경로의 글 파일 하나를 긱의 설계 지시·리뷰 긱 지시 뒤에 그대로 붙임, 없으면 꺼짐) | `CODING_TOOLS_CODING_JOB_SETTINGS` → 리드 파일 `<리드 작업 경로>/<기록 뿌리>/<리드>/settings.json` → 공용 파일 `<리드 작업 경로>/<기록 뿌리>/settings.json`(기본 뿌리 `.agents/coding-jobs`) → 이 파일, 처음 있는 파일 하나를 통째로(키 단위로 섞지 않음) |
| `src/scripts/coding_job/changes.json` | 바뀐 것 목록 — 판 → 리드·긱이 쓰는 법이 달라진 것 한 줄들. 리드 명령의 결과 `notices`가 그 리드가 마지막에 본 판 뒤의 줄을 한 번 알린다(SKILL "판이 바뀐 것 알림") | 판을 올릴 때 그 판의 줄을 넣는다 |
| `src/scripts/coding_job/steps/` · `templates/` | 단계 안내(긱이 `step`으로 받음)와 기록 틀·첫 지시 틀 | — |
| `src/scripts/review/reviewers/` | 리뷰어 지시문(고정 파일) | — |
| `src/presets/terminals.json` | 긱 터미널 프리셋(`orca` 기본·`tmux`·`detached` — Orca 가 멎거나 없을 때 넘어가는 분리된 pty, `src/scripts/libs/ptyhost.py`) — 열기·닫기·화면 읽기·탭 자리 준비(`prepare`, orca 저장소 등록) | `CODING_TOOLS_GIG_TERMINALS_FILE` |
| `src/hooks/hooks.json` | 플러그인으로 설치했을 때 걸리는 훅 셋 — 모두 리드 훅. 리드 시작(SessionStart `startup|resume` → `coding-job lead-start`)은 **늘 돈다** — 리드 작업 경로에서 계정이 어긋난 작업 긱을 다시 띄우고, 그 전에 연 흐름의 긱 설정에 박힌 옛 경로(판 0.2.0 전 `packages/`, 옛 꼭대기 `plugins/tools/`)를 새 자리로 고쳐 쓰고(옮김용 다리는 지웠다), 한 일을 추가 맥락으로(할 일이 없으면 조용히, 오류여도 세션 시작을 막지 않음). 나머지 둘(`lead-stop`, Bash `lead-pre-tool` — 강제 삭제와, 검증 중·`pass`인 흐름이 있을 때 `verify.reuse_never`에 걸리는 경로를 싣는 리드 가지 커밋을 막는다, 우회는 명령 앞 `CODING_JOB_ALLOW_REUSE_BREAK=1`)은 **기본 꺼짐**, 세팅에서 켠 것만 판정. 모든 세션의 명령 규칙 훅은 agents 플러그인 `command-rules`로 옮겼다 | 스튜디오 세팅 파일 `<본 저장소>/.claude/studio.local.json`의 `coding-tools.guard`(`lead_stop`·`lead_pre_tool`, 그리고 작업 긱 훅이 읽는 기기 자리 믿는 스크립트 `trusted_scripts` — 절대 경로, 리드가 지워도 되는 임시 원격 가지 `deletable_remote_branches`, `guard config example\|check` — 옛 명령 규칙 칸 `rules`·`paths`가 남았으면 `agents.command-rules`로, 옛 이름 칸 `tools.guard`가 남았으면 새 칸으로 옮기라고 짚는다) |

판정이 되는 끝 검증은 리드의 `check`·`pass`뿐이다(`verify.run` 기록의 종료 코드, 또는 `pass`가 부르는 `verify.confirm`). 밖에 맡기는 길의 상태 명령 `verify.status`는 끝을 알리기만 한다(지켜보기가 리드에 `verify` 사건 한 번 — 통과라 해도 `pass`를 대신하지 않는다). 긱은 구현 중 좁은 검사까지만 하고 긱이 돌린 결과는 `pass`의 근거가 아니다. 긱이 프로젝트의 검증 스크립트를 미리 돌려 보게 하려면 그 스크립트(와 감싸는 스크립트)를 `gig.trusted_scripts`(저장소 안, 상대 경로)나 세팅 `coding-tools.guard.trusted_scripts`(기기 자리, 절대 경로나 `~/…` — 여러 기기에 물려줄 세팅은 `~/…`로, 그 기기의 홈으로 푼다)에 넣는다 — 목록에 없는 셸 스크립트는 긱 울타리가 내용을 읽어, 변수로 만든 쓰기 대상을 풀지 못하면 막는다. 믿는 스크립트로 감싼 안쪽 명령도 따로 판정한다. 세부는 `src/skills/coding-job/SKILL.md` "검증 — 두 길".

긱의 훅과 금지 목록은 여기 두지 않는다 — `coding-job`이 긱을 띄울 때 `--settings`로 얹는다(세팅과 무관하게 늘 걸린다). 설치하지 않고 쓸 때 리드 설정에 거는 줄은 `src/skills/coding-job/SKILL.md` "울타리".

기록: `<작업 경로>/<기록 뿌리>/<리드>/<흐름>/`(커밋함), 리드 쪽 긱 기록 `<리드 작업 경로>/<기록 뿌리>/.local/…`(커밋 안 함, `info/exclude` — 리드가 마지막에 본 coding-tools 판 `.local/_seen/<리드>.json`도 여기). 기록 뿌리(기본 `.agents/coding-jobs`)는 스튜디오 세팅 `coding-tools.coding-job.records`(`default`·`by_lead` — 저장소 꼭대기 기준 상대 경로)로 바꾼다 — `open`이 풀어 흐름 기록에 박고 그 뒤는 박힌 자리만(`src/skills/coding-job/SKILL.md` "자리").

## 저장소에서 바로 부르기

이 플러그인 자체를 개발·시험할 때만 쓴다. 설치해 쓰는 세션은 스킬 문서가 보여 주는 명령 줄을 그대로 부른다 — `${CLAUDE_PLUGIN_ROOT}`가 모음 폴더(디렉터리 소스로 등록된 모음, 예: release 작업 폴더) 안 이 플러그인 꼭대기로 치환돼 보이고, 설치 사본(cache)이 아니다. 모음 폴더가 새 판으로 옮겨지면 update·세션 다시 켜기 없이 다음 명령부터 새 코드다(루트 `.agents/rules/architecture.md` "설치와 반영").

```
python3 plugins/coding-tools/src/scripts/coding_job/main.py <명령> …
```

단계 사슬·명령·합치기·울타리는 `src/skills/coding-job/SKILL.md`, 안쪽 명령은 각 패키지 `README.md`. 실제 세션으로 돌려 볼 때는 `.agents/guides/real-run.md`.
