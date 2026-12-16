# agent-auth (안쪽 부품 설명)

이 패키지는 `agent`가 부르는 안쪽 부품이다. 에이전트가 직접 부르지 않는다. 관리 명령(`show`·`usage`·`add`·`remove`·`set`)과 설정(세팅 파일 `agents.agent-auth.tokens`) 열쇠는 `src/skills/agent-auth/SKILL.md`, 세팅 칸 안내(`config example`·`config check`)는 `src/skills/settings/SKILL.md`. `config skeleton`은 이 칸의 빈 뼈대(빈 풀 `{"tokens": {}}` — 세팅 파일을 읽지 않는다, `agent adopt`가 세팅 파일이 없을 때 쓴다). 세팅 파일 찾기는 `scripts/settings.py`(이 패키지 안에만, 다른 패키지와 나눠 쓰지 않는다), 정책 기본 숫자(문턱·여유·리셋 유예 분)는 `policy.json`. 아래는 `agent`가 부르는 `pick`·`check`를 만드는 사람용 설명이다.

부르는 꼴: `python3 plugins/agents/src/scripts/agent_auth/main.py <명령> …`

## 토큰 값 다루기

- `pick`(이름 없이 또는 `--token`)의 출력은 **토큰 값을 담는다.** 화면·기록·대화에 남기지 말고 바로 환경 변수로 넘겨라. 이름만 필요하면 `--name-only`.

## 명령

### `pick [--token <이름>] [--name-only]`

토큰 하나를 골라 `{name, token, reason}`(`--name-only`면 `{name, reason}`).

- 이름 없이: 켜진 토큰을 모두 재서 쓰는 차례(7일 창 `seven_day.reset`이 가까운 것 먼저, 같으면 `policy.order`, 리셋을 모르는 것은 아는 것들 뒤에 `policy.order` — `SKILL.md`의 "쓰는 차례")로 보아 **첫째 문턱 안**의 첫 토큰(리셋 유예 포함 — 넘은 창이 둘째 문턱 안이고 그 창의 `reset`이 지금부터 `policy.reset_grace`분 안이면 그 창은 안으로 본다, `SKILL.md`의 "리셋 유예"). 없으면 잰 것 가운데 **둘째 문턱 안**의 첫 토큰. rejected·쓸 수 없음·못 잼은 둘 다에서 건너뛴다.
- `--token <이름>`: 차례·문턱을 따지지 않고 그 토큰(재지 않는다). 꺼진 토큰은 내주지 않는다.

### `check --token <이름>`

그 토큰을 지금 쓰는 쪽이 계속 써도 되는지: `{token, result, to, reason, blocked, measured}`, `result`는 `keep`·`switch`(`to`에 갈 토큰)·`none`(갈아야 하는데 갈 토큰이 없다). `blocked`는 그 토큰이 **지금 못 쓰는가** — 잰 값이 rejected(한도에 닿음)이거나 쓸 수 없음(401)이면 `true`, 문턱만 넘음·못 잼·꺼짐(꺼짐은 정책이지 토큰의 사정이 아니다)은 `false`. `agent rotate`가 이 값으로 쉼을 기다릴지 바로 옮길지를 가른다. `measured`는 그 토큰을 재서 답을 얻었는가 — 못 잼(재지 못함·이 판에 재기 없음)이면 `false`이고 그때 `keep`은 "판정할 근거가 없어 그대로"다(살핌의 쓸 토큰 없음 알림이 이것을 풀림으로 보지 않는다).

1. 그 토큰이 꺼졌거나, 쓸 수 없거나, rejected거나, 첫째 문턱을 넘었으면(리셋 유예로 봐준 창은 넘지 않은 것으로 — 그때 reason 에 "리셋 유예", 둘째 문턱을 넘거나 rejected 면 유예 없음) `pick`과 같은 규칙으로 고른다. 고른 것이 다른 토큰이면 `switch`, 없으면 `none`, 자신이면(둘째 문턱에서 자신이 뽑힘) 아래 3으로.
2. 문턱 안이면(못 재면 근거가 없으므로 그대로) 아래 3으로.
3. 앞 차례 회복: 쓰는 차례(`pick`과 같은 차례 — 리셋이 가까운 것 먼저)가 더 앞선 켜진 토큰 가운데 rejected·쓸 수 없음·못 잼이 아니고 5시간 ≤ `limit.five_hour − recover.five_hour`, 7일 ≤ `limit.seven_day − recover.seven_day`(그 토큰의 정책)인 것이 있으면 `switch`(`to`는 그 가운데 차례가 가장 앞선 것, reason에 "앞 차례 회복"). 없으면 `keep`. 회복은 리셋 유예 없이 본다(곧 풀릴 뿐 문턱을 넘은 토큰으로 되돌아가지 않는다). 유예로 남은 토큰도 이 회복은 똑같이 탄다.

지금 시각은 로컬 시각(분까지), 시험에서는 환경 변수 `AGENTS_AGENT_AUTH_NOW`(`YYYY-MM-DD HH:MM`)로 준다. 리셋을 모르거나 이미 지난 시각이면 유예 없음.

## 멈추는 경우 (종료 코드 2, 표준 오류에 까닭)

- 풀에 없는 토큰(`pick --token`·`check`)
- `pick`: 쓸 수 있는 토큰이 없다, `--token`으로 꺼진 토큰을 달라 함

시험용 설정·사용률 가짜 응답을 바꾸는 환경 변수는 `SKILL.md` 끝.
