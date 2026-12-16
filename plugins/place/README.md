# place — 자리 (Z축)

일할 자리를 두고 연다: 기기(컴퓨터 한 대)·프로젝트(어느 저장소인가)·작업 경로(그 저장소 옆의 git 워크트리). 가장 아래 축이라 다른 플러그인을 부르지 않는다. 위 축 `agents`의 `agent`가 이 플러그인의 `workspace`를 부른다.

## 설치

```
/plugin install place --marketplace devsince2021/studio
/plugin install place@studio
```

첫 줄은 모음 등록까지 한 번에 한다(Claude Code 2.1.275 이상). 둘째 줄은 `/plugin marketplace add devsince2021/studio`로 모음을 등록한 뒤의 꼴이다. 셸 명령·다른 Claude 홈에 깔기·의존 플러그인·업데이트와 지우기는 [모음 README](../../README.md#install).

## 스킬

| 스킬 | 한 줄 |
|---|---|
| `machines` | 기기 목록 보기, 지금 기기가 어느 것인지, 기기 더하기·빼기 |
| `settings` | 세팅 파일(커밋하지 않는 값)에서 place 몫 — 찾는 자리·만들기·예시·검사 |

## 패키지

| 패키지 | 한 줄 | 스킬 |
|---|---|---|
| `machines` (Z1) | 기기 설정, 지금 기기 가리기(`whoami`), 그 기기로 명령을 돌리는 앞머리(`show <기기>`가 내는 `exec` 칸 — 그 기기의 `bin`(명령을 찾을 폴더)과 다른 기기일 때 `init`(명령 앞에 먼저 돌 셸 한 줄, 비대화 ssh 셸에 없는 도구 환경)을 녹여 넣는다)과 실행(`run`), 세팅 칸 안내(`config`) | 있음(관리 명령만) |
| `project` (Z2) | 저장소 설정을 그대로 내놓음(`show`), 세팅 칸 안내(`config`) | 없음 — `src/scripts/project/README.md` |
| `workspace` (Z3) | 기기의 저장소 옆에 워크트리를 열고(`open`)·닫고(`close`)·보고(`show`)·그 기기의 작업 경로 이름들(`list`)·닫을 수 있는지 봄(`check`), 그 작업 경로의 가지를 이 기기의 본 저장소로 가져옴(`fetch`)·한 기기의 본 저장소의 가지를 다른 기기로 보냄(`send`), 그 기기의 본 저장소 자리를 보고 마련함(`root`), 그 기기의 본 저장소 자리에 파일 하나를 그대로 두고 치움(`put-file`·`drop-file`), 작업 경로의 커밋 안 된 변경을 다른 기기의 같은 이름 작업 경로에 옮겨 놓음(`copy-changes`)·작업 경로 안 자리들을 무시된 자리까지 복사(`copy-paths`)·이미 있는 가지를 그대로 엶(`open --as-is`)·가지는 두고 작업 경로만 치움(`close --keep-branch`), 기기 목록과 실행 앞머리(`machines` — 위 계층의 기기 고르기), 세팅 칸의 빈 뼈대(`skeleton` — machines·project 의 `config skeleton`을 모음) | 없음 — `src/scripts/workspace/README.md`(쓰는 쪽은 agents의 `agent`를 부른다) |

## 의존

```
workspace ──→ machines, project
```

- `workspace`만 남을 부른다: 정보는 `machines show`·`project show`로 받고, 자기 git 명령은 `machines run <기기> -- …`에 맡긴다.
- `machines`·`project`는 서로와 다른 패키지를 부르지 않는다.
- 다른 플러그인에 기대지 않는다. `agents`의 `agent`가 `find_place`로 이 플러그인 자리를 찾아 `workspace` 입구를 부른다(`.agents/rules/architecture.md` "의존 흐름").

## 설정 파일

커밋되면 안 되는 값은 쓰는 프로젝트의 세팅 파일 하나(`<본 저장소>/.claude/studio.local.json`, 0600, 커밋 제외)에 둔다. 찾는 차례·꼴은 `src/skills/settings/SKILL.md`, 정본은 `.agents/rules/architecture.md` "세팅 파일".

| 자리 | 담는 것 | 시험용 바꾸기 |
|---|---|---|
| 세팅 파일 `place.machines` | 기기마다 접속·자리·명령 경로(기기 이름이 열쇠, 모든 기기가 같은 칸 — 선택 칸 `units`만 없어도 된다) | `STUDIO_SETTINGS`(임시 세팅 파일) |
| 세팅 파일 `place.project` | 저장소 이름·원본·가운데 기기·바탕 브랜치 | `STUDIO_SETTINGS` |

`machines`의 `add`·`remove`는 세팅 파일의 `place.machines` 칸만 고쳐 쓰고 커밋하지 않는다. `project`는 바꾸는 명령이 없다. `workspace`는 설정 파일이 없고, 연 브랜치의 바탕 브랜치를 그 브랜치의 git 설정에 적어 두었다가 `close`가 읽는다.

## 저장소에서 바로 부르기

이 플러그인 자체를 개발·시험할 때만 쓴다. 설치해 쓰는 세션은 스킬 문서가 보여 주는 명령 줄을 그대로 부른다 — `${CLAUDE_PLUGIN_ROOT}`가 모음 폴더(디렉터리 소스로 등록된 모음, 예: release 작업 폴더) 안 이 플러그인 꼭대기로 치환돼 보이고, 설치 사본(cache)이 아니다. 모음 폴더가 새 판으로 옮겨지면 update·세션 다시 켜기 없이 다음 명령부터 새 코드다(루트 `.agents/rules/architecture.md` "설치와 반영").

```
python3 plugins/place/src/scripts/<패키지>/main.py <명령> …
```

명령과 멈추는 경우는 `src/skills/machines/SKILL.md`·`src/skills/settings/SKILL.md`, 다른 패키지가 부르는 쓰임은 `src/scripts/machines/README.md`·`src/scripts/project/README.md`·`src/scripts/workspace/README.md`.
