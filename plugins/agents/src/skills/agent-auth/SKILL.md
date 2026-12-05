---
name: agent-auth
description: 에이전트 인증(A5). 셋업 토큰을 전체에 풀 하나로 두고, 토큰마다 지금 사용률을 보고, 정책(켜고 끄기·차례·문턱)을 바꾸고, 토큰을 더하고 뺀다. "토큰 사용률 봐 줘", "token-b 꺼", "새 토큰 넣어" 같은 때 쓴다.
---

# agent-auth

풀은 스튜디오 세팅 파일(`<본 저장소>/.claude/studio.local.json`, 커밋하지 않음)의 `agents.agent-auth.tokens` 칸(토큰 이름이 열쇠). 이 패키지는 그 칸만 읽는다. 세팅 파일을 찾는 차례·만드는 법·검사는 `settings` 스킬. 토큰은 에이전트를 모른다. 다른 패키지에 기대지 않는다.

부르는 꼴(플러그인으로 설치해 쓸 때 — `${CLAUDE_PLUGIN_ROOT}`는 이 플러그인의 꼭대기):

```
python3 "${CLAUDE_PLUGIN_ROOT}/src/scripts/agent_auth/main.py" <명령> …
```

**설치해 쓰는 세션은 이 문서가 보여 주는 위 명령 줄을 그대로 부른다** — `${CLAUDE_PLUGIN_ROOT}`는 모음 폴더(디렉터리 소스로 등록된 모음, 예: release 작업 폴더) 안 이 플러그인 꼭대기 경로로 치환돼 보이고, 그 자리는 설치 사본(`<Claude 홈>/plugins/cache/…`)이 아니다. Bash 도구 환경에는 `CLAUDE_PLUGIN_ROOT` 변수가 없으니 보이는 경로 글자를 그대로 쓴다. 모음 폴더가 새 판으로 옮겨지면 `claude plugin update`·세션 다시 켜기 없이 다음 명령부터 새 코드가 돈다(이 문서 본문은 세션을 시작할 때 읽은 그대로다). 같은 명령을 저장소 작업본에서 바로 `python3 plugins/agents/src/scripts/agent_auth/main.py …`로 부르는 것은 **이 플러그인 자체를 개발·시험할 때만**이다.

이 패키지가 하는 일은 "풀을 두고, 재고, 골라 주고, 판정해 주고, 설정을 바꾼다"까지다.

- **발급과 취소는 사람이 브라우저에서 한다**(claude.ai 설정의 인증 토큰). 이 패키지는 발급·취소하지 않는다.
- 돌고 있는 세션을 내렸다 띄우는 일도 이 패키지 밖이다.

## 설정 (세팅 파일 `agents.agent-auth.tokens`)

| 열쇠 | 뜻 |
|---|---|
| `token` | 셋업 토큰 값(`sk-ant-oat…`) |
| `account` | 발급한 계정 |
| `issued` | 발급한 날(`YYYY-MM-DD`, 모르면 null) |
| `policy.order` | 차례(1부터, 겹치지 않음) — 꼭 둔다 |
| `policy.enabled` | 켜짐 — 꼭 둔다 |
| `policy.limit` | 첫째 문턱 `{five_hour, seven_day}`(퍼센트) |
| `policy.fallback` | 둘째 문턱 `{five_hour, seven_day}`(퍼센트) |
| `policy.recover` | 되돌리기 여유 `{five_hour, seven_day}`(퍼센트포인트) |

"문턱 안"은 5시간 사용률 ≤ `five_hour` 이고 7일 사용률 ≤ `seven_day`.

`limit`·`fallback`·`recover`가 없거나 일부만 있으면 플러그인 기본값 `src/presets/policy.json`(기본 숫자: 85/95, 95/99.5, 15/2)으로 채운다. `show`·`set`의 결과와 고르기·판정은 채운 값으로 하고, 세팅 파일에는 준 값만 남는다. 칸이 맞지 않으면(빠진 칸·모르는 칸·꼴) 모든 명령이 멈추고 `config check`로 보라고 알린다 — 값은 알리지 않는다.


## 토큰 값 다루기

- 그 밖의 명령은 값을 내지 않는다. `show`·`add`는 값 대신 앞 10글자와 지문(sha256 앞 8자리)만.
- `add`는 값을 **표준 입력으로만** 받는다(인자로 주지 않는다 — 셸 기록·프로세스 목록에 남는다).
- 결과·오류 글에 값은 들어가지 않는다. 세팅 파일을 고쳐 쓸 때 권한 0600을 지킨다. `config check`도 값 대신 `있음`·`없음`·`꼴 틀림`만 낸다.

## 명령

### `show`

풀의 토큰 목록과 정책을 차례 순 JSON으로. 값은 가린다.

### `usage [--token <이름>]`

토큰마다(또는 하나만, 꺼진 것도) 지금 사용률을 재 JSON 배열로: `name`, `five_hour`·`seven_day` 각각 `{used(퍼센트), reset(풀리는 시각, 로컬 YYYY-MM-DD HH:MM), status}`, 전체 `status`(allowed·allowed_warning·rejected), `state`.

- 재는 법: 사용률 재기는 따로 두는 부분(`libs/measure_api.py`)이 한다. 그 부분이 없는 판에서는 모든 토큰이 `못 잼`이고 칸 `reason`에 까닭(이 판에는 사용률 재기가 없다)이 붙는다 — 판정은 `못 잼` 길을 그대로 탄다.
- 창의 status가 rejected면 그 창 사용률은 100%.
- `state`: `잼`, `쓸 수 없음`(401 — 폐기·무효), `못 잼`(네트워크 등, 또는 창 사용률 머리가 없음).

### `set <이름> [옵션…]`

정책을 바꾼다. 옵션: `--enabled true|false`, `--order N`, `--limit-5h N`, `--limit-7d N`, `--fallback-5h N`, `--fallback-7d N`, `--recover-5h N`, `--recover-7d N`(퍼센트는 0~100).

- `--order`를 바꾸면 그 토큰을 그 자리에 두고 나머지를 밀어 1부터 겹치지 않게 다시 매긴다.

### `add <이름> --account <계정> [--issued YYYY-MM-DD]`

토큰 값을 표준 입력으로 받아 풀에 넣는다. 정책은 차례 맨 뒤·켬만 적고, 문턱·여유는 기본값(`src/presets/policy.json`)을 따른다.

```
pbpaste | python3 "${CLAUDE_PLUGIN_ROOT}/src/scripts/agent_auth/main.py" add <이름> --account <계정>
```

### `remove <이름>`

풀에서 빼고 나머지 차례를 1부터 다시 매긴다. 결과의 `note`: 이 토큰은 만료되지 않았으므로 claude.ai 설정의 인증 토큰 목록에서 사람이 취소해야 한다(발급한 때, 범위가 `user:inference` 하나뿐인 줄).

### 설정을 바꾸는 명령(`set`·`add`·`remove`)

세팅 파일에서 **이 칸(`agents.agent-auth`)만** 고쳐 쓴다 — 나머지 칸은 읽은 그대로 두고, 같은 폴더의 임시 파일에 권한 0600으로 쓴 뒤 갈아 끼운다. **커밋하지 않는다.** 결과의 `change`에 바뀐 것 한 줄(`agent-auth: <이름> 끔`, `agent-auth: <이름> 차례 2`, `agent-auth: <이름> 더함`, `agent-auth: <이름> 뺌` 꼴), `file`에 쓴 세팅 파일 경로. 쓰지 못하면 파일을 바꾸지 않고 멈춘다.

결과의 `notices`에 늘 한 줄: 다른 기기에 물려준 세팅 사본(`agent reach`·`start --machine`·`move`가 둔 것)은 저절로 맞지 않아 이 판과 다르다 — 그 기기마다 `agent reach <기기> --hand-settings`로 맞춘다. 이 패키지는 기기를 모르므로(다른 패키지·남의 칸을 부르지 않는다) 어느 기기에 사본이 있는지 견주지 않는다 — 견주기는 `agent reach <기기>`(다르면 그 결과 `notices`에 한 줄).

## 멈추는 경우 (종료 코드 2, 표준 오류에 까닭)

- 풀에 없는 토큰(`usage --token`·`set`·`remove`)
- `set`: 아무 옵션도 없음, 퍼센트가 0~100 밖이거나 숫자가 아님, `--order`가 1~토큰 수 밖, 바뀌는 것이 없음 — 아무것도 안 바꿈
- `add`: 값의 꼴이 `sk-ant-oat…`가 아님(빈 입력 포함), 이름 겹침, 같은 값 겹침, 이름 꼴(영문·숫자·`. _ -`), `--issued` 꼴
- `set`·`add`·`remove`: 세팅 파일을 쓰지 못했다(바꾸지 않음)
- 모든 명령: 세팅 파일을 못 찾음(본 자리와 `settings` 스킬을 알린다), JSON이 아님, `agents.agent-auth` 칸이 없거나 맞지 않음

시험은 임시 세팅 파일을 환경 변수 `STUDIO_SETTINGS`로 가리키고, 사용률 재기는 `AGENTS_AGENT_AUTH_USAGE_FILE`(재는 대신 쓸 가짜 결과 JSON, 꼴은 `src/scripts/agent_auth/libs/measure.py` 머리말)로 바꾼다.

다른 패키지가 부르는 명령(`pick`·`check`)은 `README.md`.
