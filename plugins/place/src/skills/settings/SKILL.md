---
name: settings
description: 스튜디오 세팅 파일(커밋하지 않는 값을 모은 JSON 하나)에서 place 몫 — 기기 목록(machines)·저장소 설정(project) — 을 어디서 찾는지, 없으면 어디에 만드는지, 예시와 검사를 알려 준다. "세팅 파일이 없대", "기기 설정 어디 있어", "세팅 검사해" 같은 때 쓴다.
---

# settings (place)

기기 주소·사용자·저장소 원본처럼 **커밋되면 안 되는 값**은 플러그인 안에 두지 않고, 쓰는 프로젝트의 세팅 파일 하나에 둔다. 이 플러그인의 `machines`·`project`가 그 파일에서 **자기 칸만** 읽는다(남의 칸은 읽지 않는다).

## 파일 자리 (찾는 차례)

1. 환경 변수 `STUDIO_SETTINGS`가 있으면 그 경로. 그 경로에 파일이 없으면 다음으로 넘어가지 않고 멈춘다.
2. 없으면 지금 자리(cwd)가 든 git 저장소의 **본 저장소 자리** 아래 `.claude/studio.local.json`. 본 저장소 자리는 `git rev-parse --path-format=absolute --git-common-dir`의 부모 — 작업 경로(워크트리)에서 불러도 본 저장소의 파일 하나를 읽는다(작업 경로마다 복사하지 않는다).

못 찾으면 명령이 어디를 봤는지 알리고 멈춘다(종료 코드 2).

## 없으면 만들기

본 저장소 자리에 권한 0600으로 만든다.

```
root=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")
mkdir -p "$root/.claude"
(umask 077; [ -e "$root/.claude/studio.local.json" ] || printf '{}\n' > "$root/.claude/studio.local.json")
```

그다음 아래 예시를 받아 `place` 열쇠 아래 두 칸을 채운다. 다른 플러그인의 칸(`agents` 등)은 그 플러그인의 `settings` 스킬을 본다. 한 파일에 같이 둔다.

## 예시 (place 몫)

패키지 둘이 각자 자기 칸의 예시를 낸다(`config skeleton`이면 값 없는 빈 뼈대 — `machines`는 `{}`, `project`는 칸 넷이 null. 세팅 파일이 없을 때 agents 의 `agent adopt`가 `workspace skeleton`으로 모아 빈 뼈대를 만든다). 차례로 부른다(값은 `<…>` 자리 표시):

```
python3 "${CLAUDE_PLUGIN_ROOT}/src/scripts/machines/main.py" config example
python3 "${CLAUDE_PLUGIN_ROOT}/src/scripts/project/main.py" config example
```

꼴:

```json
{
  "place": {
    "machines": { "<기기 이름>": { "method": "ssh", "host": "…", "user": "…", "port": 22, "via": null, "from": {}, "kind": "mac", "use": "…", "path": "/…", "bin": [], "init": null } },
    "project":  { "repo": "…", "origin": "…", "hub": "<가운데 기기 이름>", "base": "<바탕 브랜치>" }
  }
}
```

- `machines`의 칸 열하나(그리고 선택 칸 `units`)와 꼴은 `machines` 스킬의 `add` 설명과 같다. 기기를 더하고 뺄 때는 손으로 고치지 말고 `machines add`·`remove`를 쓴다 — 이 칸만 고쳐 쓰고 나머지 칸은 그대로 두며, 커밋하지 않는다.
- `project`는 바꾸는 명령이 없다. 손으로 고친다.

## 검사

1. 칸 검사 — 패키지 둘을 차례로. 문제가 없으면 종료 0, 있으면 1(`problems`에 빠진 칸·모르는 칸·꼴 틀린 값), 파일·칸을 못 찾으면 2.

   ```
   python3 "${CLAUDE_PLUGIN_ROOT}/src/scripts/machines/main.py" config check
   python3 "${CLAUDE_PLUGIN_ROOT}/src/scripts/project/main.py" config check
   ```

   `machines`의 검사는 문제가 없으면 지금 기기(`current`)도 알린다.
2. 안전 검사 — 결과에 나온 `file` 경로로:

   ```
   stat -f '%Lp' <file>                    # 600 이어야 한다. 아니면 chmod 600 <file>
   git -C <본 저장소> check-ignore -q .claude/studio.local.json && echo 무시됨
   ```

   무시되지 않으면 그 저장소의 `.git/info/exclude`(나만) 또는 `.gitignore`(모두)에 `.claude/*.local.json` 한 줄을 넣는다. 세팅 파일은 커밋하지 않는다.

**설치해 쓰는 세션은 이 문서가 보여 주는 명령 줄을 그대로 부른다** — `${CLAUDE_PLUGIN_ROOT}`는 모음 폴더(디렉터리 소스로 등록된 모음, 예: release 작업 폴더) 안 이 플러그인 꼭대기 경로로 치환돼 보이고, 설치 사본(cache)이 아니다(Bash 도구 환경에는 `CLAUDE_PLUGIN_ROOT` 변수가 없으니 보이는 경로 글자를 쓴다). 모음 폴더가 새 판으로 옮겨지면 update·세션 다시 켜기 없이 다음 명령부터 새 코드다. `${CLAUDE_PLUGIN_ROOT}` 대신 저장소 작업본의 `plugins/place`로 부르는 것은 **이 플러그인 자체를 개발·시험할 때만**이다.
