---
name: settings
description: 스튜디오 세팅 파일(커밋하지 않는 값을 모은 JSON 하나)에서 agents 몫 — 셋업 토큰 풀(agent-auth)·홈의 커밋 이름과 메일(agent-home)·손 세션을 찾는 세션 가리킴 표와 옮길 때 함께 옮길 자리(agent)·사람 알림의 웹훅 주소 파일 자리(notify)·모든 세션의 명령 규칙의 기기 몫과 하위 에이전트 fable 허락(command-rules) — 을 어디서 찾는지, 없으면 어디에 만드는지, 예시와 검사를 알려 준다. "토큰 세팅이 없대", "커밋 이름 어디서 넣어", "세팅 검사해", "디스코드 알림 켜", "명령 규칙 기기 몫 어디에 넣어", "하위 에이전트에 fable 허락해" 같은 때 쓴다.
---

# settings (agents)

셋업 토큰 값·커밋 메일처럼 **커밋되면 안 되는 값**은 플러그인 안에 두지 않고, 쓰는 프로젝트의 세팅 파일 하나에 둔다. 이 플러그인의 `agent-auth`·`agent-home`·`agent`·`notify`·`command-rules`가 그 파일에서 **자기 칸만** 읽는다(남의 칸은 읽지 않는다). 커밋해도 되는 값(모델·고정 설정·깔 플러그인, 정책의 기본 숫자)은 그대로 패키지 안(`agent-home.json`·`policy.json`)에 있다.

## 파일 자리 (찾는 차례)

1. 환경 변수 `STUDIO_SETTINGS`가 있으면 그 경로. 그 경로에 파일이 없으면 다음으로 넘어가지 않고 멈춘다.
2. 없으면 지금 자리(cwd)가 든 git 저장소의 **본 저장소 자리** 아래 `.claude/studio.local.json`. 본 저장소 자리는 `git rev-parse --path-format=absolute --git-common-dir`의 부모 — 작업 경로(워크트리)에서 불러도 본 저장소의 파일 하나를 읽는다(작업 경로마다 복사하지 않는다).

못 찾으면 명령이 어디를 봤는지 알리고 멈춘다(종료 코드 2). `agent-home`은 `open`만 세팅을 읽는다.

## 없으면 만들기

**`agent adopt`가 세팅 파일을 못 찾으면 빈 뼈대를 만든다**(플러그인 가운데 세팅 파일을 만드는 곳은 여기 하나 — agent 스킬 `adopt`). 찾는 차례가 가리키는 자리(`STUDIO_SETTINGS`, 아니면 본 저장소 `.claude/studio.local.json`)에, 0600, 그 저장소의 공용 `info/exclude`에 그 파일 한 줄. 칸 자리만 있고 값은 없다:

```json
{
  "place": { "machines": {}, "project": { "repo": null, "origin": null, "hub": null, "base": null } },
  "agents": { "agent-auth": { "tokens": {} }, "agent-home": { "git": { "name": null, "email": null }, "env": {} }, "agent": {} }
}
```

칸마다 그 칸의 패키지가 낸 뼈대다(`config skeleton` — place 는 `workspace skeleton`이 `machines`·`project`의 것을 모은다). 뼈대는 `config check`에서 죽지 않고 채울 것을 알린다(`agent-auth`·`agent`는 문제 없음 0, `agent-home`·`machines`·`project`는 1). 채우는 것은 사용자다: `place.machines`(이 기기 — place 의 `machines add`), `place.project`(손으로), `agents.agent-home.git`(손으로), 토큰은 골라서 `agent-auth add`. 뼈대만으로는 adopt 가 들이지 못하고 이것들을 채우라며 멈춘다(채운 뒤 다시 부르면 들인다).

손으로 만들 때는 본 저장소 자리에 권한 0600으로 만든다.

```
root=$(dirname "$(git rev-parse --path-format=absolute --git-common-dir)")
mkdir -p "$root/.claude"
(umask 077; [ -e "$root/.claude/studio.local.json" ] || printf '{}\n' > "$root/.claude/studio.local.json")
```

그다음 아래 예시를 받아 `agents` 열쇠 아래 칸을 채운다(`agent` 칸은 손 세션(플러그인 밖 윗선)이 있거나 옮길 때 함께 옮길 자리가 있을 때 — 손 세션이 `agent start`로 에이전트를 만들려면 그 세션의 가리킴이 있어야 한다). 다른 플러그인의 칸(`place` 등)은 그 플러그인의 `settings` 스킬을 본다. 한 파일에 같이 둔다.

## 예시 (agents 몫)

패키지 다섯이 각자 자기 칸의 예시를 낸다(`config skeleton`이면 값 없는 빈 뼈대). 차례로 부른다(값은 `<…>` 자리 표시):

```
python3 "${CLAUDE_PLUGIN_ROOT}/src/scripts/agent_auth/main.py" config example
python3 "${CLAUDE_PLUGIN_ROOT}/src/scripts/agent_home/main.py" config example
python3 "${CLAUDE_PLUGIN_ROOT}/src/scripts/agent/main.py" config example
python3 "${CLAUDE_PLUGIN_ROOT}/src/scripts/notify/main.py" config example
python3 "${CLAUDE_PLUGIN_ROOT}/src/scripts/command_rules/main.py" config example
```

꼴:

```json
{
  "agents": {
    "agent-auth": { "tokens": { "<토큰 이름>": { "token": "<셋업 토큰 값>", "account": "<발급한 계정>", "issued": null, "policy": { "order": 1, "enabled": true } } } },
    "agent-home": { "git": { "name": "<커밋 이름>", "email": "<커밋 메일>" }, "env": { "<환경 변수 이름>": "<값>" } },
    "agent": {
      "sessions": {
        "<손 세션 이름(플러그인 밖 윗선)>": { "home": "<그 세션의 Claude 홈(절대 경로)>", "session": "<등록 이름(claude --name)>",
                                     "folder": "<골라서: 그 세션의 작업 경로>", "machine": "<골라서: 그 홈이 있는 기기>" }
      },
      "carry": ["<작업 경로 기준 상대 경로 — 옮길 때 함께 옮길 자리>"],
      "areas": { "<에이전트 이름>": { "paths": ["<작업 경로 기준 상대 경로 — 맡는 자리>"],
                                    "tools": ["Read", "Edit"], "root_guides": true },
                 "<도구별로 거는 에이전트 이름>": {
                   "paths": { "Read": ["<읽는 자리>"], "Edit": ["<읽는 자리>/<고치는 자리>"] },
                   "deny": { "Read": ["**/.env", "**/.env.*", "~/<홈 기준 자리>/**"], "Edit": ["<작업 경로 기준 — 홈>/settings.json"] } } },
      "handoff_prompt": "<골라서: 교대 직전에 보낼 인계 글 — 빈 글이면 끔, 없으면 기본 글>",
      "handoff_wait_seconds": "<골라서: 그 턴을 기다리는 상한(초) — 없으면 600>",
      "work_wait_seconds": "<골라서: 세션 안에서 도는 하위 에이전트·백그라운드 셸이 끝나길 기다리는 상한(초) — 없으면 1800>",
      "pick": { "enabled": true, "machines": ["<골라서: 후보 기기 이름 — 같을 때의 차례도 이것, 없으면 place 의 기기 전부>"],
                "lock_dir": "<골라서: 단위 잠금 자리(그 아래 slot*/owner 하나가 단위 하나, ~ 는 그 기기의 홈) — 없으면 단위는 안 본다>",
                "units_file": "<골라서: 그 기기의 단위 수를 적은 파일(정수 하나, ~ 는 그 기기의 홈) — 없거나 못 읽으면 1>" },
      "adopted": { "<이름>": { "machine": "<기기 이름>", "folder": "<작업 경로(절대 경로)>", "home": "<Claude 홈(절대 경로)>",
                             "session": "<들일 때 이은 세션 id>", "adopted_at": "<시각>",
                             "moved_from": "<move --worktree 로 옮긴 에이전트만: 옛 작업 경로>",
                             "base": "<move --worktree 로 옮긴 에이전트만: 바탕 가지, 없으면 null>" } }
    },
    "notify": { "webhook_file": "<골라서: Discord 웹훅 주소 한 줄을 담은 파일의 절대 경로(0600) — 없거나 비면 알림 꺼짐>" },
    "command-rules": { "allow_fable": false,
                       "paths": { "<@이름>": "<이 기기의 값(경로)>" },
                       "rules": [ { "name": "<기기에서 더 막을 규칙>", "deny": { "names": ["<명령 이름>"], "args": "<인자 정규식>" }, "message": "<막을 때 보일 글>" },
                                  { "name": "<감싸서만 돌릴 명령>", "wrap": { "names": ["<명령 이름>"], "except": ["--version"], "with": "@<이름>" }, "message": "<막을 때 보일 글>" },
                                  { "name": "glob-dotdot", "glob-dotdot": {}, "message": "<막을 때 보일 글>" },
                                  { "name": "settings-deny", "settings-deny": { "kinds": ["Read", "Edit", "Write"] }, "message": "<막을 때 보일 글>" },
                                  { "name": "<막을 mcp 도구>", "tool-deny": { "names": ["mcp__<서버 이름>__*"] }, "message": "<막을 때 보일 글 — 까닭과 대신 쓸 길>" },
                                  { "name": "<이 세션들만 막을 하위 명령>", "deny": { "names": ["git"], "sub": ["push"] },
                                    "scripts": false, "homes": ["<골라서: 세션 홈 경로>"], "agents": ["<골라서: 에이전트 이름>"], "message": "<막을 때 보일 글>" } ] }
  }
}
```

- `agent-auth.tokens`: 토큰 이름이 열쇠. `policy`의 `order`(1부터 겹치지 않게)·`enabled`는 꼭 둔다. `limit`·`fallback`·`recover`(각각 `five_hour`·`seven_day`)와 `reset_grace`(리셋 유예, 분 — 0 이상 숫자 하나, 0 이면 끔)는 없거나 일부만 있으면 `src/presets/policy.json`의 기본값으로 채운다. 토큰은 손으로 넣지 말고 `agent-auth add`(값은 표준 입력)·`remove`·`set`을 쓴다 — 이 칸만 고쳐 쓰고 나머지 칸은 그대로 두며, 커밋하지 않는다.
- `agent.sessions`: **손 세션(플러그인으로 띄우지 않은 윗선)을 찾는 세션 가리킴 표** — 이름 → `home`(그 세션의 Claude 홈 `CLAUDE_CONFIG_DIR`, 절대 경로)·`session`(등록 이름 — `claude --name`으로 준 것)이 꼭, `folder`(그 세션의 작업 경로 — 같은 이름이 둘 이상이거나 한 홈을 여러 세션이 쓸 때 좁힌다, 절대 경로)·`machine`(그 홈이 다른 기기에 있을 때 place 기기 이름)은 골라서, 다른 칸은 없다. 쓰는 곳 셋(agent 스킬 "부모와 윗선"): ① 손 세션이 `agent start`·`adopt`로 에이전트를 만들 때 **부른 쪽의 이름**을 찾는다(지금 Claude 홈과 `home`이 같은 가리킴 — 하나로 못 정하면 `--parent`를 줘야 한다) ② 부모가 손 세션인 에이전트의 `send --upward`·확인 창 알림이 그 세션의 소켓을 찾는다 ③ 받는 쪽 플러그인 에이전트를 못 찾은 보통 `agent send <이름>`의 다른 길. 부를 때마다 그 홈의 등록에서 살아 있는 세션의 소켓을 읽어 직접 쓴다. 받는 쪽 홈에 `crossSessionInbound: "accept"`가 없으면 그 세션이 글을 보류할 수 있다 — 그 홈은 플러그인이 고치지 않는다. 쓰는 프로젝트의 사정이라 플러그인에 박지 않는다. 바꾸는 명령이 없다. 손으로 고친다.
- `agent.handoff_prompt`·`agent.handoff_wait_seconds`: 쉴 때를 기다려 옮기는 `agent rotate`가 내리기 전에 그 세션에 보내는 **인계 글**(빈 글이면 이 걸음을 끈다, 없으면 기본 글)과 그 턴을 기다리는 **상한 초**(양의 숫자, 없으면 600 — 넘으면 그대로 내린다). agent 스킬 "교대 직전 인계 한 턴". 바꾸는 명령이 없다. 손으로 고친다.
- `agent.work_wait_seconds`: 기다림 스크립트(`stop`·`restart`·`remove`·쉴 때 옮기는 `rotate`)가 내리기 전에 그 세션 안에서 도는 하위 에이전트·백그라운드 셸이 끝나길 기다리는 **상한 초**(양의 숫자, 없으면 조절 값 — 운영 1800. 넘으면 그 일을 죽이고 내리며 부모에게 알린다). agent 스킬 "내리기 전 살아 있는 일". 바꾸는 명령이 없다. 손으로 고친다.
- `agent.pick`: **기기 고르기**(`agent reach --pick` — coding-job `open`이 `--machine` 없이 긱을 열 때 이 길로 기기를 고른다, agent 스킬 "기기 고르기"). 칸이 없으면 켬·place 의 기기 전부·부하만 본다. `enabled`(참거짓, 없으면 true — false 면 재지 않고 지금 기기: 고르기 전과 같은 길), `machines`(후보 기기 이름 목록 — 같을 때의 차례, 없으면 place 의 기기 전부(세팅에 적힌 차례)), `lock_dir`(쓰는 프로젝트의 단위 잠금 자리 — 그 아래 `slot*/owner` 하나를 잡힌 단위 하나로 센다, `~`는 그 기기의 홈, 없으면 단위는 안 본다), `units_file`(그 기기의 단위 수를 적은 파일 — 정수 하나, 없거나 못 읽으면 1). 프로젝트 값이라 플러그인에 박지 않는다(경계 8). 다른 칸은 없다 — `config check`가 꼴을 본다. 다른 기기의 리드는 그 기기의 세팅 사본을 읽는다. 바꾸는 명령이 없다. 손으로 고친다.
- `agent.carry`: `agent move`가 작업 경로와 함께 새 기기로 복사할 자리 — 작업 경로 기준 상대 경로 목록(git 이 무시하는 자리도 된다 — 예: 다른 도구가 리드 작업 경로 아래에 두는 운영 기록 폴더). 작업 경로 밖(절대 경로·`..`)·작업 경로 자신(`.`)·`-`로 시작·`.git`·에이전트 홈(`.agents/home`)과 겹치는 자리·빈 것·여러 줄은 거절한다(move 가 무엇을 하기 전에 멈춘다). 없는 자리는 건너뛴다. 백업·`restore`에는 들지 않는다(agent 스킬 `move`). 두 칸 모두 다른 기기로 옮겨 간(다른 기기에서 도는) 에이전트는 **그 기기의 세팅 파일**을 읽는다(확인 창 알림도 그 기기의 살핌 프로세스가 그 기기 세팅의 `sessions`로 손 세션 부모를 찾는다 — 부모 쪽 기기의 손 세션이면 가리킴에 `machine`)(처음 세팅할 때 물려준 사본 — 그 뒤 더한 칸은 그 기기에도 손으로). 바꾸는 명령이 없다. 손으로 고친다.
- `agent.areas`: **영역 울타리** — 에이전트 이름 → 그 에이전트가 맡는 자리. `paths`(작업 경로 기준 상대 경로, 꼴 규칙은 `carry`와 같다 — 두 꼴: 목록이면 `tools`의 도구 모두에 거는 자리, 도구별 객체 `{"Read": [넓은 자리…], "Edit": [좁은 자리…]}`면 적은 도구에만 거는 자리 — 이때 `tools`는 쓰지 않고, 둘 다 적으면 `Edit` 자리는 `Read` 자리 안이어야 한다: Read 막기가 같은 자리의 쓰기도 막는다)·`tools`(골라서 — `Read`·`Edit` 가운데, 없으면 둘, 목록 꼴 `paths`에만)·`deny`(골라서 — 영역과 따로 더 막을 자리, 도구별 객체 `{"Read": […], "Edit": […]}`: 작업 경로 기준 상대 경로·glob은 작업 경로 절대 경로를 앞에 붙여 `Read(//<작업 경로>/**/.env)`로, `/`로 시작하면 절대 경로 `Read(//…)`, `~/`로 시작하면 사용자 홈 기준 `Read(~/…)` 그대로 — `..`·괄호·여러 줄은 거절. 영역이 덮지 못하는 자리 — 작업 경로 어디에나 있는 `.env`, 작업 경로 밖, 영역 안의 한 파일(홈의 `settings.json` 고치기) — 를 막는다)·`root_guides`(골라서 — 작업 경로 꼭대기부터 영역 바로 위까지 조상 폴더의 지침 `CLAUDE.md`·`CLAUDE.local.md`·`AGENTS.md`·`.claude/`를 읽힐지, 없으면 true). `paths`와 `deny` 가운데 하나는 꼭 있다. 모르는 칸·꼴 틀림은 `start`·`adopt`·`fill`이 무엇을 하기 전에 멈춘다. `start`(띄우기 직전 — `restart`도)·`adopt`·`fill`이 그 에이전트 홈 `settings.json`에 두 칸을 맞춘다 — `permissions.deny`에 영역 밖 자리마다 `Read(//<절대 경로>)`·`Edit(//<절대 경로>)`(폴더는 `/**`), `claudeMdExcludes`에 영역 밖 폴더마다 `<절대 경로>/**`(`root_guides: false`면 조상 폴더의 지침도 — 그때는 그 지침의 읽기도 막는다, true 면 고치기만 막는다). deny 는 예외를 뚫을 수 없어 영역의 조상 폴더마다 형제를 하나씩 적는다 — 영역 밖에 새로 생긴 자리는 다음 `fill`·`start`부터 막힌다. 에이전트 홈은 작업 경로 안에 있으면 늘 영역 안으로 본다. `deny`의 칸도 우리 칸이다. 우리가 넣은 칸은 홈의 `records/fence.json`에 적어 다시 맞출 때 그 칸만 갈고 사람이 넣은 칸은 두며(같은 칸이 이미 사람 칸이면 사람 칸으로 둔다), 이 칸에서 그 에이전트를 빼면 다음 그때 우리 칸을 모두 걷는다. 고치기 전 백업 하나(`settings.json.bak-fence-<시각>`), 알림은 더함·뺌 수. 띄운 세션에는 다시 띄운 뒤부터 먹는다(`rotate`는 맞추지 않는다). 셸(Bash)로 읽고 쓰는 길은 이 칸이 막지 않는다 — 명령 규칙의 `settings-deny`가 이 deny 를 읽어 막는다. 바꾸는 명령이 없다. 손으로 고친다.
- `agent.adopted`: 들인 에이전트(손으로 띄운 세션의 자리를 그대로 에이전트로 — agent 스킬 `adopt`)의 등록 기록. 이름이 열쇠, `machine`·`folder`·`home`이 꼭. **`agent adopt`·`agent move --worktree`(같은 기기에서 관리 워크트리로 옮길 때 — `moved_from`에 옛 작업 경로, `base`에 바탕 가지)가 쓰고 `agent remove`·`discard`·`move --hidden`(숨은 작업 경로로 되돌릴 때)이 지운다 — 손으로 고치지 않는다**(이 칸만 고쳐 쓰고 커밋하지 않는다). 이 칸에 있는 이름은 계산식 작업 경로 대신 이 기록의 작업 경로·홈으로 다룬다.
- 다른 기기에서 에이전트를 돌리면 그 기기의 place 기기 설정 `bin`에 그 기기에서 쓸 python·git·orca·claude가 있는 폴더를 적는다(`place:machines` — 그 기기의 살핌 프로세스·agent 명령이 거기서 찾은 `python3`로 돈다).
- `notify.webhook_file`: `agent notify`(사람에게 알림 한 건 — agent 스킬 "notify")가 쓸 **Discord 웹훅 주소를 담은 파일의 절대 경로**. 주소는 비밀이라 세팅에 값을 넣지 않는다 — 세팅은 `agent reach`가 다른 기기로 통째로 물려주는 파일이다. 파일에는 `https://discord.com/api/webhooks/<숫자>/<토큰>` 한 줄, 권한 0600(열려 있으면 보내되 알린다), 내용을 출력·복사해 붙이지 않는다. 칸이 없거나 `null`·빈 글이면 알림이 꺼진 것(`agent notify`가 까닭을 말하며 멈춘다). 절대 경로만(`~`·상대 경로 거절). 다른 기기에서 부르면 그 기기 세팅 사본의 이 칸과 그 기기의 파일을 쓴다 — 기기마다 파일을 따로 둔다. `agent adopt`의 빈 뼈대에는 이 칸이 없다(골라서). 바꾸는 명령이 없다. 손으로 고친다.
- `command-rules.rules`·`paths`: **모든 세션의 명령 규칙**(Bash·mcp 도구 앞 훅 — 스위치 없음)의 **기기 몫**. 프로젝트 몫은 쓰는 저장소의 커밋되는 `<저장소 꼭대기>/.agents/guard/rules.json`이고(자리 이름 `guard`는 역사적 이름), 기기 몫은 **더하기만** 한다 — `rules`는 이 기기에서 더 막을 규칙(꼴은 프로젝트 규칙과 같고 예외 표지 `unless`는 못 단다), `paths`는 프로젝트 규칙이 `@이름`으로 가리킨 기기 값(경로). 판정 종류는 여섯 — `deny`(명령 막기), `wrap`(감싸서만 돌리기 — 코드의 종류 `kind` 또는 명령 이름 목록 `names`와 통과시킬 인자 `except`), `protect`(경로 쓰기 막기), `glob-dotdot`(글롭 뒤 `..` 마디 막기 — 규칙을 두면 켜지고 빼면 꺼진다), `settings-deny`(세션 홈·프로젝트 설정의 `permissions.deny` `Read`·`Edit`·`Write`가 잡는 경로를 셸로 읽고 쓰기 막기 — 막는 글에 걸린 deny 규칙을 적는다), `tool-deny`(mcp 도구 막기 — `names`의 도구 이름 glob(`mcp__`로 시작)에 맞는 도구 부름을 PreToolUse deny 와 `message`로 막는다, 예 `mcp__claude-artifacts__*`). `deny.sub`은 하위 명령 낱말로 좁힌다(`git`은 `-C <자리>`·`-c <열쇠>=<값>` 같은 앞 전역 옵션을 건너뛰어 `git -C x push`도 `push`로 본다). `deny.from`(정규식)은 찾은 결과를 그대로 넘기는 꼴만 막는다(앞 명령이 맞고 인자가 xargs·`$( )`·백틱에서 올 때 — `pgrep … | xargs kill`). deny 규칙의 `scripts`(기본 `true`)를 `false`로 두면 디스크 스크립트 파일 본문에서 나온 명령은 그 규칙이 보지 않는다 — 안에서 push 하는 믿는 검사 스크립트를 push 를 막는 세션이 돌릴 수 있게(명령 글에 직접 쓴 것은 계속 막는다). 어느 규칙이든 `agents`(에이전트 이름 — 세션의 `STUDIO_AGENT`)·`homes`(세션 홈 경로 — `CLAUDE_CONFIG_DIR`)로 걸 세션을 좁힐 수 있다 — 없으면 모든 세션, 있으면 하나라도 맞는 세션만. 꼴·막는 법은 `src/scripts/command_rules/README.md`. 칸이 없어도 된다(프로젝트 규칙만). 비밀 파일(세팅 파일·토큰 풀·`.env`) 읽기와 Vault 원문 읽기는 칸 없이 늘 막는다(내장 판정 `secret-read` — 끄는 칸 없음). 더 막을 비밀 파일은 세션 권한 `permissions.deny`의 `Read(…)`와 규칙 `settings-deny`로 더한다. 다른 기기는 그 기기의 세팅 사본을 읽는다. 바꾸는 명령이 없다. 손으로 고친다.
- `command-rules.allow_fable`: **모든 세션의 하위 에이전트 부름(Agent·Task)에 fable 모델을 허락하는 스위치** — 기본 꺼짐(`false`·칸 없음). 하위 에이전트는 `model`을 `opus`나 `sonnet`으로 적어 부르고(빈 `model`은 이 칸과 상관없이 늘 막는다), fable 은 **사용자가 허락했을 때만** 이 칸을 `true`로 켜서 쓴다(막는 글이 이 칸을 알린다). `true`·`false`가 아닌 값은 꺼짐으로 보고 `config check`가 문제로 짚는다(종료 1). 긱은 세팅을 읽지 않으므로 이 칸을 켜도 긱의 하위 에이전트(역할 표 — coding-tools)는 바뀌지 않고, 긱·에이전트를 fable 모델로 **띄우는** 것(gig·coding-job open·review·agent up 의 `--model`)도 그대로 거절한다 — 이 칸은 하위 에이전트 부름만 연다. 판정은 `src/scripts/command_rules/README.md`의 "내장 판정 `subagent-model`".
  - **옛 칸 `tools.guard.rules`·`paths`**(명령 규칙이 tools guard 에 있던 때)와 그 칸을 통째로 옮긴 **`coding-tools.guard.rules`·`paths`**는 **읽지 않는다**(0.9.0 한 판만 읽었다) — 남아 있으면 `command_rules … config check`가 칸마다 짚는다(종료 1). 옮기는 법: 두 값을 꼴 그대로 `agents.command-rules`로 옮기고 옛 칸(`coding-tools.guard`·`tools.guard`)에서 지운다(그 칸의 다른 값 — 리드 훅 스위치·믿는 스크립트 — 은 그대로). `command_rules … config check`의 `source`가 `agents.command-rules`이고 옛 칸 문제가 없으면 끝.
- `agent-home.git`: `agent-home open`이 홈 `settings.json`의 `env`에 `GIT_AUTHOR_NAME`·`GIT_COMMITTER_NAME`(=`name`), `GIT_AUTHOR_EMAIL`·`GIT_COMMITTER_EMAIL`(=`email`)로 넣는다. 바꾸는 명령이 없다. 손으로 고친다.
- `agent-home.env`: 골라서 — 홈 `settings.json`의 `env`에 더할 환경 변수(예: `CLAUDE_CODE_AUTO_COMPACT_WINDOW` — 기기·프로젝트마다 다른 값). 글 열쇠(영문·숫자·`_`, 숫자로 시작하지 않음) → 글 값만 받고, 커밋 이름·메일 열쇠(`GIT_AUTHOR_…`·`GIT_COMMITTER_…`)는 거절한다(그것은 `git` 칸). `git`과 같은 길로 `agent-home open`이 새 홈에 넣고, `fill`(agent `fill`·`adopt`)은 빠진 열쇠만 더한다 — 홈에 이미 있고 값이 다른 열쇠는 덮지 않고 이름만 알린다(`git` 값도 같다, 맞추려면 그 열쇠를 홈 `settings.json`에서 지운 뒤 `fill`). 세팅에서 지운 열쇠는 홈에서 빼지 않는다. `config check`는 이름만 낸다(값은 내지 않는다). 바꾸는 명령이 없다. 손으로 고친다.

## 옛 칸에서 옮기기 (윗선 칸 정리)

윗선이 두 칸에 흩어져 있던 것을 걷었다 — 윗선은 이제 **에이전트마다의 부모 기록**(agent 스킬 "부모와 윗선")이고, 세팅에는 손 세션을 찾는 세션 가리킴 표 `agents.agent.sessions` 한 자리만 남는다. 옛 칸은 읽지 않는다(남아 있어도 홈 열기·띄우기는 막지 않는다). `config check`가 옛 칸을 문제 하나로 알리고 옮길 곳을 이름으로 적는다. 한 번에 옮긴다:

| 옛 칸 | 할 일 |
|---|---|
| `agents.agent.upward`의 **세션 가리킴**(`{"home", "session", …}`) | 꼴 그대로 `agents.agent.sessions`로 옮긴다(이름도 그대로) |
| `agents.agent.upward`의 **명령 꼴**(argv 틀 — `["ssh", …, "{text}"]`) | 지운다(쓰는 길이 없다 — 다른 기기의 세션은 세션 가리킴의 `machine`으로) |
| `agents.agent-home.ask_user` | 지운다(옮길 곳 없음 — 질문 창은 부모 기록이 없는 세션만 쓴다) |

예 — 옛:

```json
{"agents": {"agent-home": {"git": {…}, "ask_user": ["<손 세션>"]},
            "agent": {"upward": {"<손 세션>": {"home": "<홈>", "session": "<등록 이름>"},
                                 "<받는 쪽>": ["ssh", "<기기>", "<받는 명령> {to} {text}"]},
                      "carry": […]}}}
```

새:

```json
{"agents": {"agent-home": {"git": {…}},
            "agent": {"sessions": {"<손 세션>": {"home": "<홈>", "session": "<등록 이름>"}},
                      "carry": […]}}}
```

그 뒤 이미 떠 있는 에이전트마다 부모를 한 번 적는다(`agent parent <이름> --set <부모 이름>` — 손 세션 부모면 위 `sessions`의 이름, 플러그인 에이전트 부모면 그 이름).

## 검사

1. 칸 검사 — 패키지 다섯을 차례로(`agent`·`notify` 칸을 안 쓰면 그 검사는 "칸이 없다"로 2 — 괜찮다. `command-rules`는 파일·칸이 없어도 멈추지 않고 프로젝트 규칙만 본다). 문제가 없으면 종료 0, 있으면 1(`problems`에 빠진 칸·모르는 칸·꼴 틀린 값), 파일·칸을 못 찾으면 2. **토큰 값·이름·메일은 찍지 않고 `있음`·`없음`(토큰은 `꼴 틀림`도)만 낸다.**

   ```
   python3 "${CLAUDE_PLUGIN_ROOT}/src/scripts/agent_auth/main.py" config check
   python3 "${CLAUDE_PLUGIN_ROOT}/src/scripts/agent_home/main.py" config check
   python3 "${CLAUDE_PLUGIN_ROOT}/src/scripts/agent/main.py" config check
   python3 "${CLAUDE_PLUGIN_ROOT}/src/scripts/notify/main.py" config check
   python3 "${CLAUDE_PLUGIN_ROOT}/src/scripts/command_rules/main.py" config check
   ```

   `notify`의 검사는 `webhook_file`을 `있음`·`꺼짐`·`없음`·`꼴 틀림`으로만 내고(경로·주소 글자는 내지 않는다) 파일 권한이 열려 있으면 문제로 알린다. `agent-auth`의 검사는 토큰마다 `order`·`enabled`와 기본값으로 채운 정책 칸(`defaults`)도 알린다. `command-rules`의 검사는 지금 자리(cwd)·지금 세션에서 걸린 규칙(이름·종류·어디서, 범위가 있으면 `agents`·`homes`)과 범위가 맞지 않아 여기서는 걸리지 않는 규칙(`elsewhere`), 문제(꼴 틀린 규칙·값 없는 `@이름`·옛 칸을 읽었거나 버림), 기기 몫을 읽은 칸(`source`), 하위 에이전트 fable 허락(`allow_fable` — `true`·`false`)을 낸다.
2. 안전 검사 — 결과에 나온 `file` 경로로:

   ```
   stat -f '%Lp' <file>                    # 600 이어야 한다. 아니면 chmod 600 <file>
   git -C <본 저장소> check-ignore -q .claude/studio.local.json && echo 무시됨
   ```

   무시되지 않으면 그 저장소의 `.git/info/exclude`(나만) 또는 `.gitignore`(모두)에 `.claude/*.local.json` 한 줄을 넣는다. 세팅 파일은 커밋하지 않는다. 파일 내용을 화면에 내지 않는다(`cat`·`jq`·Read 등 — 찍은 값은 대화 기록에 남는다. 명령 규칙의 내장 판정 `secret-read`가 막는다) — 검사는 위 명령으로만. 어떤 칸이 있는지 보려면 값 없이 키 이름과 꼴만 낸다: `python3 "${CLAUDE_PLUGIN_ROOT}/src/scripts/command_rules/main.py" secret-view <세팅 파일>`(토큰 풀·`.env`도 같다. Vault 는 `vault kv get -format=json <경로> | python3 "${CLAUDE_PLUGIN_ROOT}/src/scripts/command_rules/main.py" secret-view -`).

**설치해 쓰는 세션은 이 문서가 보여 주는 명령 줄을 그대로 부른다** — `${CLAUDE_PLUGIN_ROOT}`는 모음 폴더(디렉터리 소스로 등록된 모음, 예: release 작업 폴더) 안 이 플러그인 꼭대기 경로로 치환돼 보이고, 설치 사본(cache)이 아니다(Bash 도구 환경에는 `CLAUDE_PLUGIN_ROOT` 변수가 없으니 보이는 경로 글자를 쓴다). 모음 폴더가 새 판으로 옮겨지면 update·세션 다시 켜기 없이 다음 명령부터 새 코드다. `${CLAUDE_PLUGIN_ROOT}` 대신 저장소 작업본의 `plugins/agents`로 부르는 것은 **이 플러그인 자체를 개발·시험할 때만**이다.
