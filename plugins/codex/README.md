# codex — Codex 하위

Claude 부모 세션이 자기 아래 **Codex 세션(하위)**을 알고 명령을 주고받는다. Codex 쪽이 부모에게 "하위로 둬 달라"(탭 손잡이·Codex 세션 id)를 보내면 부모가 `accept`로 적고, `send`로 그 Orca 탭에 글+엔터를 넣고, `list`로 하위와 대략 상태를 보고, `resume`으로 `codex resume <id>`를 띄운다. 플러그인 자체는 Claude 세션에서 돈다 — Claude 부모가 Codex 하위를 부르는 것이다. 부모 세션에 밀어 넣는 훅은 없고, 다른 플러그인을 부르지 않는다. 토큰 교대·살핌·인계·하위 관리는 하지 않는다.

## 설치

```
/plugin install codex --marketplace devsince2021/studio
/plugin install codex@studio
```

첫 줄은 모음 등록까지 한 번에 한다(Claude Code 2.1.275 이상). 둘째 줄은 `/plugin marketplace add devsince2021/studio`로 모음을 등록한 뒤의 꼴이다. 셸 명령·다른 Claude 홈에 깔기·의존 플러그인·업데이트와 지우기는 [모음 README](../../README.md#install).

## 스킬

| 스킬 | 한 줄 |
|---|---|
| `codex` | 등록 요청 받기(accept)·글 넣기(send)·목록과 상태(list)·다시 띄우기(resume), Codex 쪽 요청 글의 꼴 |

## 패키지

| 패키지 | 한 줄 | 스킬 |
|---|---|---|
| `codex` | accept·send·list·resume — 세팅 칸 `codex.codex.children`, Orca CLI, Codex 대화 기록(읽기만) | 있음 |

## 쓰는 바깥 도구

- **Orca CLI** — `terminal list`(탭 살아 있음·자리·도는 에이전트 `agentIdentity`), `terminal send --text … --enter`(글+엔터 한 번, 에이전트 입력칸이면 제출 관찰 `--wait-submit 10`), `terminal create --worktree path:<부모의 워크트리> --title <이름> --command "cd <등록 자리> && codex resume <id>"`(두 자리가 같으면 `cd` 없음), `worktree list`(새 탭을 걸 자리가 사이드바에 보이나). 자리: 환경 변수 `CODEX_CODEX_ORCA` → PATH 의 `orca` → `/Applications/Orca.app/Contents/Resources/bin/orca`. 글 넣기는 키 입력 표지 `ORCA_KEYS=1`을 환경에 얹어 부른다.
- **Codex 대화 기록** — `<Codex 홈>/sessions/YYYY/MM/DD/rollout-<시각>-<세션 id>.jsonl`(Codex 홈 = 등록의 `codex_home`, 없으면 `~/.codex` — 하위 Codex 가 도는 자리이고 부모 세션의 환경과 다를 수 있어서 accept 때 적는다). 끝 512KiB 의 마지막 `task_started`·`task_complete`·`turn_aborted`로 일함·쉼, 파일 바뀐 시각으로 쉰 초. 읽기만 한다.

## 의존

없음. 세션 환경 가운데 축 사이 약속(루트 `.agents/rules/plugin-structure.md`)의 `STUDIO_AGENT`만 읽는다 — 부모 이름(`--parent`가 없을 때), `send`의 보내는 쪽 이름, `resume`을 부른 세션이 부모인가. 부모면 Orca 가 탭에 주는 `ORCA_TERMINAL_HANDLE`로 제 탭을 찾는다. Codex 쪽이 부모에게 요청을 보낼 때 쓰는 에이전트 보내기 명령은 Codex 쪽이 손으로 부른다 — 이 플러그인은 부르지 않는다.

## 설정

세팅 파일(`STUDIO_SETTINGS`, 없으면 지금 자리의 본 저장소 `.claude/studio.local.json`)의 자기 칸 `codex.codex`:

```json
{"codex": {"codex": {"children": {
  "c1": {"parent": "lead1", "tab": "term_…", "session": "<Codex 세션 id>", "folder": "/…/작업 경로",
         "codex_home": "/…/.codex-home", "accepted_at": "2026-12-07T00:00:00+00:00"}}}}}
```

`accept`·`resume`(새 탭을 열었을 때)만 쓴다 — 파일 전체를 다시 읽어 자기 등록 하나만 바꾸고, 같은 폴더 임시 파일(0600) 뒤 갈아 끼운다. 세팅 파일을 새로 만들지 않는다(없으면 `accept`는 멈춘다). 값(토큰 등)은 없다. `codex_home`은 `--codex-home` 또는 accept 를 부른 쪽 환경의 `CODEX_HOME`이 있을 때만 적고, 그때 `resume`은 `CODEX_HOME=<자리> codex resume <id>`를 넣는다.

## 저장소에서 바로 부르기

```
python3 plugins/codex/src/scripts/codex/main.py list
python3 plugins/codex/src/scripts/codex/main.py accept c1 --tab term_… --session <id> --parent lead1 [--codex-home <자리>]
```
