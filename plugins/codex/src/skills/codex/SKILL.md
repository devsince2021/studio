---
name: codex
description: Claude 부모가 자기 아래 Codex 세션(하위)을 알고 명령을 주고받는다 — Codex 쪽 "하위로 둬 달라" 요청을 받으면 accept 로 적고, send 로 그 Orca 탭에 글을 넣고, list 로 하위와 대략 상태(일함·쉼, 탭 살아 있음)를 보고, resume 으로 Codex 대화를 다시 띄운다. "Codex 하위로 받아", "코덱스에게 이거 보내", "코덱스 하위 상태", "코덱스 다시 띄워" 같은 때 쓴다.
---

# codex — Codex 하위

부모(이 Claude 세션)가 아래에 둔 Codex 세션을 **하위**라 부른다. 플러그인은 부모 세션에 아무것도 밀어 넣지 않는다(훅 없음) — 부모가 아래 명령을 부를 때만 움직인다. 토큰 교대·살핌·인계·하위 관리는 하지 않는다.

명령: `python3 ${CLAUDE_PLUGIN_ROOT}/src/scripts/codex/main.py <명령>` — 결과는 JSON 하나, 거절은 종료 2 와 `codex: <까닭>`. (`${CLAUDE_PLUGIN_ROOT}`는 이 문서에 보이는 경로 글자를 그대로 쓴다.)

## 명령

| 명령 | 하는 일 |
|---|---|
| `accept <이름> --tab <손잡이> --session <id> [--parent <이름>] [--folder <자리>] [--codex-home <자리>]` | 하위로 적는다(같은 이름이면 새 등록으로 바꾸고 앞 것을 `replaced`로). Codex 홈은 `--codex-home`, 없으면 이 세션 환경의 `CODEX_HOME`, 둘 다 없으면 적지 않음(`~/.codex`) |
| `send <이름> "<글>" [--from <이름>]` | 그 하위의 Orca 탭에 `[보내는 쪽 → 이름] <글>`을 넣고 엔터 |
| `list [--parent <이름>]` | 하위마다 `tab_alive`·`agent`·`state`(일함·쉼·모름)·`idle_seconds` |
| `resume <이름> [--anchor <워크트리>]` | 탭이 셸이면 그 탭에 `codex resume <id>`, 탭이 없거나 사이드바에 안 보이는 자리에 걸려 있으면 **부모 탭의 워크트리** 밑에 새 탭을 열어 그 명령(등록의 탭도 바꾼다). 탭 자리가 등록 자리와 다르면 앞에 `cd <등록 자리> &&`. 등록에 Codex 홈이 있으면 `CODEX_HOME=<자리> codex resume <id>` |

- **부모** = `--parent`, 없으면 이 세션의 에이전트 이름(세션 환경 `STUDIO_AGENT` — 플러그인으로 띄운 세션에 들어 있다). 손으로 띄운 세션처럼 이름이 없으면 `--parent <내 이름>`을 준다.
- `send`는 탭에서 Codex 가 돌 때만 보낸다 — 탭이 없거나 셸이면 거절(셸에 넣으면 글이 명령으로 돈다). 그때는 `resume`.
- `resume`은 탭에서 Codex 가 이미 돌면 거절한다(그대로 `send`).
- `resume`이 새 탭을 걸 자리: `--anchor` → 부모 탭의 워크트리(이 세션이 부모면 제 탭, 아니면 제목이 부모 이름인 탭) → 등록 자리 가운데 Orca 워크트리 목록에 있는 첫 것. 없으면 열지 않고 멈춘다 — `--anchor <부모의 워크트리>`를 준다. 결과의 `left_tab`은 두고 온 옛 셸 탭(닫지 않는다).
- `list`는 아무것도 쓰지 않는다. `state`는 Codex 대화 기록 끝의 마지막 사건(`task_started`면 일함, `task_complete`·`turn_aborted`면 쉼), `idle_seconds`는 그 기록이 마지막으로 바뀐 뒤 지난 초. 대화 기록은 등록의 Codex 홈(없으면 `~/.codex`) 아래에서 찾는다 — 이 세션의 환경은 보지 않는다.

## 등록 — 요청을 받아 적는다

1. 사용자가 Codex 세션에 부모 이름을 알려 준다.
2. Codex 세션이 부모에게 요청을 보낸다 — 에이전트 보내기 명령(agents 플러그인 `agent send`)을 Codex 쪽이 손으로 부른다:

   ```
   python3 <agents 플러그인>/src/scripts/agent/main.py send <부모 이름> --from <하위 이름> \
     "하위로 둬 달라: 이름 <하위 이름>, 탭 $ORCA_TERMINAL_HANDLE, Codex 세션 $CODEX_THREAD_ID, CODEX_HOME ${CODEX_HOME:-없음}, 자리 $PWD. 받으면 codex accept <하위 이름> --tab <손잡이> --session <세션 id> --codex-home <CODEX_HOME> 로 적고(CODEX_HOME 이 없음이면 --codex-home 은 뺀다), 내게는 codex send <하위 이름> \"…\" 로 보낸다."
   ```

   Codex 셸 명령으로 부르면 `$…`가 그 세션의 값으로 풀린다.
   - 탭 손잡이: `$ORCA_TERMINAL_HANDLE`(`term_…` 전체, Orca 가 탭 환경에 준다).
   - 세션 id: `$CODEX_THREAD_ID` — Codex 가 자기가 띄우는 셸 명령의 환경에 주는 세션 id(같은 값이 `CODEX_SESSION_ID`에도 있다, Codex 0.174.0 에서 확인). 대화 기록 파일 이름 `rollout-…-<세션 id>.jsonl`의 끝과 같다.
   - Codex 홈: `$CODEX_HOME` — Codex 가 `~/.codex`가 아닌 자리로 돌면 그 자리. 부모는 다른 환경에서 돌아 이것을 모르므로 꼭 알려 준다.
3. 부모(이 세션)가 그 글을 받으면 그대로 적는다:

   ```
   python3 ${CLAUDE_PLUGIN_ROOT}/src/scripts/codex/main.py accept <하위 이름> --tab <손잡이> --session <세션 id> [--codex-home <CODEX_HOME>]
   ```

   결과 `notices`에 "탭이 없다"·"대화 기록을 못 찾았다"가 있으면 요청한 쪽에 손잡이·id 를 다시 묻는다(새 세션은 첫 턴 전까지 기록이 없을 수 있다).

## 주고받기

- 부모 → 하위: `send <이름> "<글>"`. 결과 `orca`에 받음·제출 관찰이 있다(Codex 입력칸이 받았는지).
- 하위 → 부모: Codex 쪽이 위 2의 보내기 명령으로 답한다. 이 플러그인은 답을 받아 오지 않는다.
- 하위가 무엇을 하는지는 `list`로 대략 보고, 자세히는 사용자가 그 탭을 본다.

## 기록

세팅 파일(`STUDIO_SETTINGS`, 없으면 본 저장소 `.claude/studio.local.json`)의 자기 칸 `codex.codex.children` — `{이름: {"parent", "tab", "session", "folder", "codex_home"(있을 때만), "accepted_at"}}`. 세팅 파일이 없으면 `accept`는 멈추고(만들지 않는다) `list`는 빈 목록과 알림. 값(토큰 등)은 두지 않는다.
