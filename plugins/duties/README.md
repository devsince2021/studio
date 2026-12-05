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
| `duty` | 쓰기 명령(add·start·wait·done·note·none·import), 읽기(list·show), 훅 넷(hook-prompt·hook-stop·hook-start·hook-pre-compact) | 있음 |

## 훅

`src/hooks/hooks.json`(손으로 쓰는 한 파일):

| 사건 | 명령 | 하는 일 |
|---|---|---|
| UserPromptSubmit | `duty/main.py hook-prompt` | 이번 턴을 연다 — 연 글이 사람 글인가(작업 알림·시스템 알림 꼴이면 아님), 쓰기 표시 비움. 이름 있는 세션은 사람 글이면 열린 일·명령 한 줄 일깨움 |
| Stop | `duty/main.py hook-stop` | 기록 관문(이름 있는 세션 — 사람 글로 연 턴에 쓰기 없음)·랄프 루프(열림·진행 duty)·오래된 대기·답 끝 줄(아래)을 막는다. 같은 까닭의 두 번째는 지나가고(관문·대기·답 끝 줄), 막힌 뒤 도구 없이 같은 까닭이면 헛돌기 표지 + 부모에 알림. 통과하면 네 줄을 `systemMessage`로 |
| SessionStart(startup·resume·clear·compact) | `duty/main.py hook-start` | 열린 duty 를 모든 칸과 함께(notes 최근 10개), 세션이 바뀌었으면 직전 세션 가리킴. compact 면 그 앞에 정리 전 두 줄(아래)을 붙이고 그 기록을 지운다 |
| PreCompact(manual·auto) | `duty/main.py hook-pre-compact` | 대화 기록 끝에서 사람의 마지막 지시와 그 뒤 마지막 진행(어시스턴트 마지막 글)을 뽑아 세션별 파일에 적는다. 맥락은 내지 않는다 |

훅은 자기 오류로 막지 않는다. 하위 에이전트(입력에 `agent_id`)는 지나간다.

**답 끝 줄** — 저장이 있는 세션(이름 있는 세션은 늘)의 턴 끝마다 마지막 답(입력 `last_assistant_message`, 없으면 대화 기록의 마지막 어시스턴트 글)의 끝이 `지시: …`·(`진행 중: …`)·`남은 지시: …`·`대기: …`여야 한다(끝의 빈 줄·코드 울타리, 줄머리 `- `·`**`는 건너 본다). 열린 duty(열림·진행·대기)가 있는데 `남은 지시: 없음`, 열린 duty 가 없는데 `남은 지시:`가 `없음`이 아님, 대기 duty 가 있는데 `대기: 없음`이면 막는다(대기 duty 가 없을 때 `대기:`는 아무 값). 막는 글은 무엇이 빠졌는지와 열린 duty 번호, 열쇠 줄 `(duties-key: tail=lines|remaining|unrecorded|wait)`. 답을 못 읽으면 보지 않고 한 줄 알린다. 끄기: 세팅 `duties.duty.tail_lines: false`.

## 기록 자리

`<Claude 홈>/studio/duties/`(Claude 홈 = `CLAUDE_CONFIG_DIR`, 없으면 `~/.claude`):

- `agents/<에이전트 이름>.json` — 세션 환경에 `STUDIO_AGENT`가 있는 세션(교대·`/clear` 뒤에도 이어짐).
- `sessions/<세션 id>.json` — 이름이 없는 세션(훅은 입력 `session_id`, 명령은 `CLAUDE_CODE_SESSION_ID`). 훅은 저장이 있을 때만 만지므로 같은 기기의 긱(리드 홈을 같이 씀, 이름 없음)은 아무 일 없다.

```json
{"next_number": 4,
 "duties": [{"n": 1, "name": "machine-b 전체 시험", "text": "0.7.3 판을 machine-b 에서", "from": "사용자", "at": "2000-01-01T21:00:00+00:00",
             "state": "waiting", "wait": {"who": "사용자", "why": "판 확인", "at": "…"}, "done": null,
             "notes": [{"at": "…", "text": "…"}], "spins": ["…"], "source": null}],
 "turn": {"at": "…", "human": true, "writes": [{"cmd": "add", "n": 1, "at": "…"}]},
 "session": {"id": "<세션 id>", "transcript": "<대화 기록 자리>"},
 "last_write_at": "…"}
```

쓰기는 같은 폴더의 임시 파일 뒤 바꿔치기.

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

## 의존

없음. 세션 환경 가운데 축 사이 약속(루트 `.agents/rules/plugin-structure.md`)의 `STUDIO_AGENT`(기록 열쇠·관문)·`STUDIO_SEND`·`STUDIO_PARENT`(헛돌기를 부모에게 — `<STUDIO_SEND> <STUDIO_PARENT> <글> --from <STUDIO_AGENT>`)만 읽는다.

## 설정

- 세팅 파일(`STUDIO_SETTINGS`, 없으면 훅 입력 cwd 의 본 저장소 `.claude/studio.local.json`)의 자기 칸 `duties.duty` — `stale_wait_days`(오래된 대기 문턱, 기본 3)·`tail_lines`(답 끝 줄 검사, 기본 `true`, `false`면 끔). 못 읽거나 틀리면 기본값과 한 줄 알림.
- 끄기: 환경 변수 `STUDIO_DUTIES=0`(훅만).
- 조절 값 `src/.env.production`(열쇠와 뜻은 `src/.env.example`, 시험 값은 `src/.env.test`, 같은 이름의 환경 변수가 이긴다): `DUTIES_DUTY_COMPACT_ASK_CHARS`(지시 글자 수 상한, 200)·`DUTIES_DUTY_COMPACT_PROGRESS_CHARS`(진행 글자 수 상한, 200)·`DUTIES_DUTY_COMPACT_TAIL_BYTES`(대화 기록 끝에서 읽는 바이트, 2MiB). 틀리면 정리 전 기록만 건너뛴다.

## 저장소에서 바로 부르기

```
python3 plugins/duties/src/scripts/duty/main.py show --every --home <Claude 홈>
```
