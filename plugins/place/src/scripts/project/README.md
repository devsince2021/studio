이 패키지는 `workspace`가 부르는 안쪽 부품이다. 에이전트가 직접 부르지 않는다.

# project

설정은 스튜디오 세팅 파일(커밋하지 않는 값, `<본 저장소>/.claude/studio.local.json`)의 `place.project` 칸 — `repo`·`origin`·`hub`·`base`. 이 패키지는 그 칸만 읽고 남의 칸은 읽지 않는다. 찾는 차례·만드는 법은 `src/skills/settings/SKILL.md`, 정본은 `.agents/rules/architecture.md` "세팅 파일". 바꾸는 명령은 없다(손으로 고친다).

부르는 꼴 — 저장소에서 바로 부를 때. 다른 패키지(`workspace`)는 같은 플러그인 안의 `src/scripts/project/main.py`로 찾아 부른다(플러그인으로 설치해도 자리는 `${CLAUDE_PLUGIN_ROOT}/src/scripts/project/main.py`로 같다):

```
python3 plugins/place/src/scripts/project/main.py show
python3 plugins/place/src/scripts/project/main.py config {example,skeleton,check}
```

## 명령

| 명령 | 하는 일 |
|---|---|
| `show` | 세팅의 `place.project` 칸을 JSON으로 그대로 |
| `config example` | 이 칸의 예시(값은 `<…>` 자리 표시) — 세팅 파일 꼭대기부터 이 칸까지의 꼴 |
| `config skeleton` | 이 칸의 빈 뼈대 — 칸 넷의 자리만(값은 null). 세팅 파일을 읽지 않는다(`workspace skeleton`이 모아 agents 의 `agent adopt`가 세팅 파일이 없을 때 쓴다) |
| `config check` | 찾은 세팅 파일에서 이 칸만 검사: 열쇠 넷이 다 있고 모르는 열쇠가 없는지, 값이 비지 않은 글인지. `{file, section, ok, problems}`, 문제가 없으면 종료 0, 있으면 1 |

그 밖의 일은 하지 않는다. 기기(machines)는 모른다.

## 멈추는 경우

- 모르는 명령
- 세팅 파일을 못 찾음(`STUDIO_SETTINGS`가 가리키는 파일이 없음, cwd가 git 저장소 밖, 본 저장소 자리에 파일이 없음 — 본 자리와 안내 스킬을 알린다), JSON이 아님, `place.project` 칸이 없음

시험은 임시 세팅 파일을 `STUDIO_SETTINGS`로 가리킨다.
