# duties — 맡은 일

받은 지시를 **duty** 로 적고 끝까지 지키게 한다. 원본은 Claude 홈 안 duty 파일이고 에이전트는 `duty` 명령으로만 고친다. 훅 넷이 그 파일을 보고 턴 끝에 지키게 하며, 통과할 때 네 줄(지시·진행 중·남은 지시·대기)을 사용자에게 보여 주고, 세션 시작·맥락 줄임 뒤 열린 duty 를 다시 넣는다. 맥락 줄임(정리) 직전에는 사람의 마지막 지시와 그 뒤 마지막 진행을 적어 두었다가 줄임 뒤 그 두 줄을 열린 duty 앞에 붙인다. 축이 아니다 — 에이전트를 띄운 뒤 일하며 생기는 것이라 agents(A축)가 아니고, 다른 플러그인을 부르지도 알지도 않는다.

## 설치

```
/plugin install duties --marketplace devsince2021/studio
/plugin install duties@studio
```

첫 줄은 모음 등록까지 한 번에 한다(Claude Code 2.1.275 이상). 둘째 줄은 `/plugin marketplace add devsince2021/studio`로 모음을 등록한 뒤의 꼴이다. 셸 명령·다른 Claude 홈에 깔기·의존 플러그인·업데이트와 지우기는 [모음 README](../../README.md#install).

## 스킬

| 스킬 | 한 줄 |
|---|---|
| `duty` | 명령·턴마다 할 것·막는 것과 푸는 법·네 줄·이어받기·장부 가져오기 |

## 패키지

| 패키지 | 한 줄 | 스킬 |
|---|---|---|
| `duty` | 쓰기 명령(add·start·wait·done·note·none·import), 읽기(list·show·due), 깨움(wake — wait --check-by 가 떼어 띄운다), 훅 넷(hook-prompt·hook-stop·hook-start·hook-pre-compact) | 있음 |

## 훅

`src/hooks/hooks.json`(손으로 쓰는 한 파일):

| 사건 | 명령 | 하는 일 |
|---|---|---|
| UserPromptSubmit | `duty/main.py hook-prompt` | 이번 턴을 연다 — 연 글이 사람 글인가(작업 알림·시스템 알림 꼴이면 아님), 쓰기 표시 비움. 이름 있는 세션은 사람 글이면 열린 일·명령 한 줄 일깨움 |
| Stop | `duty/main.py hook-stop` | 넷을 막는다 — 기록 관문(이름 있는 세션 — 사람 글로 연 턴에 쓰기 없음)·기한 없는 대기·남은 일·올리지 않은 다음 일(아래). 같은 까닭의 두 번째는 지나간다. 통과하면 네 줄을 `systemMessage`로 |
| SessionStart(startup·resume·clear·compact) | `duty/main.py hook-start` | 열린 duty 를 모든 칸과 함께(notes 최근 10개), 세션이 바뀌었으면 직전 세션 가리킴. compact 면 그 앞에 정리 전 두 줄(아래)을 붙이고 그 기록을 지운다 |
| PreCompact(manual·auto) | `duty/main.py hook-pre-compact` | 대화 기록 끝에서 사람의 마지막 지시와 그 뒤 마지막 진행(어시스턴트 마지막 글)을 뽑아 세션별 파일에 적는다. 맥락은 내지 않는다 |

훅은 자기 오류로 막지 않는다. 하위 에이전트(입력에 `agent_id`)는 지나간다.

**기한 없는 대기** — 열린 duty(열림·진행·대기)가 있으면 기다림마다 확인 시각이 있어야 한다. 둘 가운데 하나라도 없으면 막는다:

- 장부: 대기 duty 의 `wait.check_by`가 없다(`(duties-key: nodue=<번호들>)` — 꼭 받기 전에 적은 옛 대기·장부 가져오기).
- 답 끝 `대기:` 줄: 마지막 답(입력 `last_assistant_message`, 없으면 대화 기록의 마지막 어시스턴트 글)의 끝에 붙은 머리 줄(`지시:`·`진행 중:`·`남은 지시:`·`대기:` — 끝의 빈 줄·코드 울타리, 줄머리 `- `·`**`는 건너 본다) 가운데 `대기:`의 값이 `없음`이 아니면, `,`로 나눈 항목마다 확인 시각 `HH:MM`이 있어야 한다(`(duties-key: nodue-tail)`). 줄이 없거나 다른 줄이 장부와 어긋나는 것은 보지 않는다. 답을 못 읽으면 보지 않고 한 줄. 끄기: 세팅 `duties.duty.tail_lines: false`.

**남은 일** — 열림·진행 duty 가 하나라도 있으면 대기가 있어도 막는다(`(duties-key: busy=<번호들>)`, 글은 남은 번호·이름과 "시작(`start`)하거나, 남의 일이면 `wait`, 끝났으면 `done`"). 턴을 끝내도 되는 것은 끝나지 않은 duty 가 없거나 남은 것이 모두 확인 시각 있는 대기일 때뿐이다.

**올리지 않은 다음 일** — 마지막 답 끝에 스스로 정한 다음 일을 적었는데 이번 턴에 `add`·`note`가 없으면 막는다(`(duties-key: next)`, "duty add 로 올리거나 지금 한다"). 판단 꼴(`libs/tail.next_work`): 답 끝 머리 줄(`지시:`…`대기:`)과 그 앞 빈 줄·코드 울타리를 걷은 뒤 마지막 5줄(빈 줄 빼고)에서, 코드 울타리 안·인용(`>`)·물음(`?`로 끝남)·끝나지 않은 duty 번호(`#<번호>`)를 댄 줄은 빼고, `…겠다`·`…겠습니다`(`좋겠다`·`알겠다`·`있겠다`·`없겠다`·`되겠다`는 뺌)·줄 끝 `… 예정(이다|입니다)`·`다음은`·`다음으로`·`이어서`로 시작해 `ㄴ다`·`는다`·`ㅂ니다`로 끝나는 줄이 있고, 이번 턴에 `add`·`note`가 없을 때만 막는다. 답을 못 읽으면 보지 않는다.

기다림의 나머지 — 지난 확인 시각, 내려간 상대, 기한 없는 쉼 — 는 턴 끝이 막지 않는다. 턴이 끝나도 도는 바깥 살핌이 기다림 꼴(`due`, 아래)을 읽어 깨운다. 걷은 턴 끝 판정은 `.agents/decisions.md` "걷은 턴 끝 판정".

**대기 명령과 깨움**:

- `wait`는 `--check-by <분|<N>m|<N>h|<N>s|HH:MM>`(지금부터 24시간 안)이 없으면 거절한다 — 상대가 무엇이든(자기 일 낱말 시험·검사·셸·빌드·실행·백그라운드·test·check·shell·build·job·run 이 들면 그 일을 직접 보라는 거절 글). `--who`가 자기 자신만 가리키면(`저`·`나`·`본인`·`me`·자기 에이전트 이름 …, 자기 일 낱말 없이) 거절한다 — 명령 입력 검사다(훅이 아님). 확인 시각은 `wait.check_by`(UTC)에 적는다.
- 깨움: 세션 환경에 `STUDIO_SEND`·`STUDIO_AGENT`가 있으면 떼어 띄운 `main.py wake` 가 확인 시각까지 자다가(`DUTIES_DUTY_WAKE_POLL_MS`마다 저장을 다시 본다), 그 duty 가 아직 같은 확인 시각으로 대기면 `<STUDIO_SEND> <STUDIO_AGENT> <글> --from <STUDIO_AGENT>` 로 그 세션 자신에게 한 줄 보낸다 — 쉬는 세션도 새 턴이 열린다(교대 뒤면 같은 이름의 새 세션). 그 duty 가 끝났거나 확인 시각이 바뀌었으면 보내지 않고 끝난다. 결과는 `wake.log` 한 줄. 깨울 길이 없으면 `wait.wake` 가 `null`이고 명령 출력에 `notice` 한 줄(막지는 않는다).

## 기록 자리

`<Claude 홈>/studio/duties/`(Claude 홈 = `CLAUDE_CONFIG_DIR`, 없으면 `~/.claude`):

- `agents/<에이전트 이름>.json` — 세션 환경에 `STUDIO_AGENT`가 있는 세션(교대·`/clear` 뒤에도 이어짐).
- `sessions/<세션 id>.json` — 이름이 없는 세션(훅은 입력 `session_id`, 명령은 `CLAUDE_CODE_SESSION_ID`). 훅은 저장이 있을 때만 만지므로 같은 기기의 긱(리드 홈을 같이 씀, 이름 없음)은 아무 일 없다.

```json
{"next_number": 4,
 "duties": [{"n": 1, "name": "machine-b 전체 시험", "text": "0.7.3 판을 machine-b 에서", "from": "사용자", "at": "2000-01-01T21:00:00+00:00",
             "state": "waiting", "wait": {"who": "사용자", "why": "판 확인", "at": "…", "check_by": null, "wake": null}, "done": null,
             "notes": [{"at": "…", "text": "…"}], "source": null}],
 "turn": {"at": "…", "human": true, "writes": [{"cmd": "add", "n": 1, "at": "…"}]},
 "session": {"id": "<세션 id>", "transcript": "<대화 기록 자리>"},
 "last_write_at": "…"}
```

쓰기는 같은 폴더의 임시 파일 뒤 바꿔치기. `wait.check_by`는 확인 시각(UTC — 꼭 받기 전에 적은 옛 대기·장부 가져오기는 `null`), `wait.wake`는 깨움(`{"how": "send", "pid"}` 또는 `null`).

- `wake.log` — 깨움 프로세스의 결과 한 줄씩(보냄·바뀌어서 안 보냄·보내지 못함). 깨움은 저장을 고치지 않는다.

- `compact/<세션 id>.json` — 정리 직전 기록(PreCompact). 그 세션의 정리 뒤 SessionStart(compact)가 한 번 꺼내고 지운다. 파일이 없거나 깨졌거나 세션·열쇠가 지금 것과 다르면 조용히 건너뛴다.

```json
{"session": "<세션 id>", "key": "agents/lead1", "at": "2000-01-01T21:10:00+00:00", "trigger": "auto",
 "ask": "machine-b 에서 시험 돌려", "progress": "machine-b 잠금을 기다리는 중"}
```

정리 뒤 들어가는 글(열린 duty 앞):

```
[duties] 정리 전 사람의 마지막 지시(2000-01-01T21:10:00+00:00): machine-b 에서 시험 돌려
정리 전 마지막 진행: machine-b 잠금을 기다리는 중
[duties] 열린 duty — 이것만으로 이어받는다(바뀌면 명령으로 고친다):
…
```

사람 지시로 보지 않는 것: `isMeta`(훅·명령이 넣은 글)·`isCompactSummary`(정리 요약)·`isSidechain`(하위 에이전트)·도구 결과·`<`로 시작하는 글(시스템 알림·작업 알림·명령 출력)·다른 세션 메시지(`Another Claude session sent`)·끊김 표시. 지시·진행은 한 줄로 펴서 상한(아래 조절 값)에서 자른다.

## 기다림 꼴 — `due`

바깥 살핌(턴이 끝나지 않아도 도는 자리)이 그 에이전트의 기다림을 읽는 읽기 명령 — 축 사이 약속 "기다림 꼴"(루트 `.agents/rules/plugin-structure.md`)의 건네는 쪽이다. duties 는 누가 부르는지 모른다.

```
python3 <duties 꼭대기>/src/scripts/duty/main.py due --agent <이름> [--home <Claude 홈>]
```

`<Claude 홈>/studio/duties/agents/<이름>.json`을 읽기만 한다(없으면 빈 꼴). 세션 밖에서 불러도 된다(`STUDIO_AGENT` 안 봄). 표준 출력 JSON 하나·종료 0:

```json
{"agent": "lead1", "home": "<Claude 홈>",
 "waits": [{"id": 3, "name": "설계 검토 받기", "who": "billing-lead (리뷰 답)", "why": "설계 검토",
            "check_by": "2026-12-08T03:00:00+00:00", "late_seconds": 420, "counterpart": "billing-lead"}],
 "open": 2, "idle_ok": true}
```

- `waits` — 대기 duty 마다. `late_seconds`는 확인 시각에서 지난 초(아직이면 음수, 확인 시각 없는 옛 대기면 `null`). `counterpart`는 `--who`의 글머리가 에이전트 이름 꼴(`[A-Za-z0-9][A-Za-z0-9._-]*` — `store.NAME_CHARS`)이면 그 이름, 이름 꼴이 아니거나(`사용자`·`4차 시험`) 자기 자신(`me`·`--agent`의 이름 — `checkby.names_self`)이면 `null`. 자기 일 낱말(run·check·job …)은 보지 않는다 — `shop 리드`·`checker-lead`·`coding-job-lead`도 상대다. 그런 에이전트가 있는지는 읽는 쪽이 가린다.
- `open` — 끝나지 않은 duty 수(열림·진행·대기). `idle_ok` — 쉬어도 되나: `open`이 0 이거나, 남은 것이 모두 대기이고 대기마다 확인 시각이 있다(열림·진행이 하나라도 있으면 거짓 — 턴 끝의 "남은 일"과 같은 뜻).
- 실패: 종료 2·표준 오류 `duty: <까닭>`(`--agent` 없음·이름 꼴이 틀림).

## 의존

없음. 세션 환경 가운데 축 사이 약속(루트 `.agents/rules/plugin-structure.md`)의 `STUDIO_AGENT`(기록 열쇠·관문)·`STUDIO_SEND`만 읽는다. 대기의 깨움은 그 약속으로 자기 자신에게 — `<STUDIO_SEND> <STUDIO_AGENT> <글> --from <STUDIO_AGENT>`. 거꾸로 건네는 것은 기다림 꼴(`due`, 위) 하나 — 부르는 쪽을 모른다.

## 설정

- 세팅 파일(`STUDIO_SETTINGS`, 없으면 훅 입력 cwd 의 본 저장소 `.claude/studio.local.json`)의 자기 칸 `duties.duty` — `tail_lines`(답 끝 `대기:` 줄 검사, 기본 `true`, `false`면 끔). 못 읽거나 틀리면 켬과 한 줄 알림. 걷은 옛 칸 `stale_wait_days`가 남아 있으면 턴 끝마다 표준 오류에 "걷었다 — 지운다" 한 줄(옮길 곳 없음).
- 끄기: 환경 변수 `STUDIO_DUTIES=0`(훅만).
- 조절 값 `src/.env.production`(열쇠와 뜻은 `src/.env.example`, 시험 값은 `src/.env.test`, 같은 이름의 환경 변수가 이긴다): `DUTIES_DUTY_COMPACT_ASK_CHARS`(지시 글자 수 상한, 200)·`DUTIES_DUTY_COMPACT_PROGRESS_CHARS`(진행 글자 수 상한, 200)·`DUTIES_DUTY_COMPACT_TAIL_BYTES`(대화 기록 끝에서 읽는 바이트, 2MiB)·`DUTIES_DUTY_WAKE_POLL_MS`(깨움이 저장을 다시 보는 간격, 30초). 틀리면 정리 전 기록·깨움만 건너뛴다.

## 저장소에서 바로 부르기

```
python3 plugins/duties/src/scripts/duty/main.py show --every --home <Claude 홈>
```
