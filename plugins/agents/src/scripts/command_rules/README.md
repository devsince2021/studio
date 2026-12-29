이 패키지는 플러그인 훅(`src/hooks/hooks.json`의 PreToolUse Bash·`mcp__.*`·`Agent|Task`·`Read|Grep`, PermissionRequest Bash)으로 걸리는 안쪽 부품이다. 에이전트가 직접 부르는 것은 `secret-view` 하나 — 훅이 비밀 읽기를 막을 때 그 줄을 그대로 주고, agents `settings` 스킬이 세팅 파일 보기로 안내한다(스킬을 따로 두지 않는다). 세팅 검사 `config`도 `settings` 스킬이 안내한다.

# command-rules — 모든 세션의 명령 규칙

**모든 세션**(플러그인이 켜진 홈이면 손 세션·에이전트·긱 모두)의 Bash 앞에서 설정으로 정한 명령을, mcp 도구 앞에서 설정으로 정한 도구를, 하위 에이전트 부름(Agent·Task) 앞에서 model 을 적지 않았거나 허락 없는 fable 인 부름을, Bash·Read·Grep 앞에서 비밀 파일·Vault 비밀을 값 그대로 읽는 부름을 막는다. 스위치가 없다 — 규칙이 하나도 없으면 아무것도 하지 않는다. 판정 **종류는 코드**(deny·wrap·protect·glob-dotdot·settings-deny·tool-deny), **내용은 설정**이다(쓰는 프로젝트의 명령 이름·경로·표지는 코드에 없다 — 예외는 아래 내장 판정 넷). 다른 패키지를 부르지 않고, 엮는 `agent`도 이 패키지를 부르지 않는다 — 훅 하나로 혼자 돈다. coding-tools 플러그인 `guard`에 `rules-pre-tool`로 있다가 옮겨 왔다.

부르는 꼴:

```
python3 plugins/agents/src/scripts/command_rules/main.py pre-tool              # 훅(표준 입력 = 훅 JSON)
python3 plugins/agents/src/scripts/command_rules/main.py permission-request    # 확인 창 훅(표준 입력 = 훅 JSON)
python3 plugins/agents/src/scripts/command_rules/main.py config example|skeleton|check
python3 plugins/agents/src/scripts/command_rules/main.py secret-view <파일|->   # 비밀을 키 이름과 꼴만(아래 "secret-view")
```

## 훅 `pre-tool` (PreToolUse — Bash)

막으면 종료 2와 이유 한 줄(`[agents command-rules] 명령 규칙 <name>: …` — stderr, Claude 에게 돌아간다). **자기 오류로는 막지 않는다** — 입력이 깨졌거나 예상 밖 오류면 종료 0과 stderr 한 줄(`판정하지 못해 지나간다`). 인자는 받지 않는다 — 모르는 인자는 stderr 한 줄과 함께 버리고 판정한다. 판을 되돌려 훅 줄이 코드보다 새 판이 되면(모르는 하위 명령) 입구는 **훅 꼴 이름**(`…pre-tool`·`…post-tool`·`…permission-request`·`…stop`·`…start`)이면 종료 0 과 stderr 한 줄로 지나간다 — 종료 2 면 그 세션의 모든 Bash 가 막힌다. 그 밖 이름은 쓰는 법(종료 2). 되돌릴 때는 훅 줄과 코드의 판을 함께 맞춘다.

**모든 세션**(리드·긱·손 세션 — 플러그인이 켜진 곳이면)의 PreToolUse(Bash) 훅이다. 리드 훅·긱 울타리와 따로 돌고 스위치가 없다 — 규칙이 하나도 없으면 아무것도 하지 않는다. 판정 **종류는 코드**(deny·wrap·protect·glob-dotdot·settings-deny·tool-deny), **내용은 설정**이다(쓰는 프로젝트의 명령 이름·경로·표지는 코드에 없다).

## 훅 `pre-tool` (PreToolUse — mcp 도구, 종류 `tool-deny`)

같은 `pre-tool`을 hooks.json 이 matcher `mcp__.*`로도 건다 — mcp 도구(`mcp__<서버>__<도구>`) 부름마다 돈다. mcp 아닌 도구에는 돌지 않는다(Agent·Task 는 아래 내장 판정 `subagent-model`만, Read·Grep 은 내장 판정 `secret-read`만 — matcher `Read|Grep`). 훅 입력의 `tool_name`이 `Bash`·`Agent`·`Task`·`Read`·`Grep`이 아니면 명령 판정(내장 판정 포함)은 하지 않고 `tool-deny` 규칙만 맞댄다. 맞으면 **종료 0 과 PreToolUse JSON** `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "[agents command-rules] 명령 규칙 <name>: 도구 <도구 이름> 는 막혔다 — <message>"}}`로 막는다 — 까닭이 Claude 에게 보인다. 규칙 자리·합치기·세션 범위(`agents`·`homes`)·설정이 틀릴 때(막지 않고 stderr 한 줄과 세션마다 한 번의 추가 맥락)·자기 오류(지나감)는 Bash 와 같다. 규칙이 없으면 파일 몇 개를 보기만 하고 지나간다.

### 내장 판정 `rm-bare-var` — 설정 없이 늘 건다

규칙: **지우기는 `"${VAR:?}"` 꼴이나 실제 경로로만 한다. 빈 변수 경로로 rm 하지 않는다.** 명령 자리(아래 "명령 풀기" — `sh -c`·`$( )`·되풀이 몸·함수 몸·`sudo` 뒤·ssh 너머 포함)의 바탕 이름이 `rm`인 명령의 대상(`-`로 시작하는 옵션 낱말은 뺀다, `--` 뒤는 모두 대상)에 **맨 변수** — `$X`·`${X}`·`${X:-…}`·`$1`·`$@`·`$*`처럼 비면 빈 글이 되는 참조 — 가 있으면 막는다(`[agents command-rules] 명령 규칙(내장) rm-bare-var: rm 대상 … 고친 꼴: rm -rf "${D:?}"`). 지나가는 것: `${X:?}`·`${X:?글}`, 실제 경로·`~/…`, 수·pid·종료 코드(`$$`·`$!`·`$?`·`$#`), xargs 가 붙일 인자·`$( )` 자리(변수가 아니다), `rmdir`·`git rm` 같은 다른 이름, 읽지 못한 명령. 규칙 파일·세팅과 상관없이 늘 걸고(설정의 규칙보다 먼저), 끄는 칸이 없다 — 고친 꼴이 늘 있다. 글에 `rm`과 `$`가 함께 없으면 명령 풀기를 부르지 않는다. 따옴표 안의 글자 `$`(`rm '$x'`)도 막는다(풀린 낱말만 보므로). 디스크에 있던 스크립트 파일 본문의 rm(`zsh run-lock.sh <이름> <명령>`의 잠금 스크립트 안 같은)은 보지 않는다 — 에이전트가 쓴 글이 아니다. 같은 명령에 직접 쓴 `sh -c`·heredoc·그 명령 안에서 만든 스크립트와 감싸는 스크립트의 인자 자리는 계속 본다. 판정은 `libs/cmdrules.py`의 `bare_rm`. 까닭: 빈 변수 rm 은 다른 자리를 지우고, Claude 도 확인 창을 띄워 세션이 멈춘다 — 모든 세션과 하위 에이전트의 Bash 가 지나는 이 한 자리에서 쓰는 순간 고칠 꼴을 알린다.

### 내장 판정 `cd-file-op` — 설정 없이 늘 건다

규칙: **자리를 옮긴(`cd`·`pushd`) 뒤 같은 명령에서 파일을 바꾸지 않는다 — cd 없이 전체 경로로 한 명령씩 돌린다**(`rm /abs/dir/file`, git 은 `git -C <dir> …`). 명령 안에서 `cd`·`pushd`로 기준 자리가 바뀐 뒤(이음 `&&`·`;`·`||`·줄바꿈·`( )` 서브셸 모두)에 오는 명령 자리의 바탕 이름이 `rm`·`rmdir`·`mv`·`cp`·`ln`·`chmod`·`chown`·`touch`·`mkdir`이면 대상 꼴(상대·절대·`~/`·변수)과 상관없이 막는다(`[agents command-rules] 명령 규칙(내장) cd-file-op: 자리를 옮긴(cd) 뒤 같은 명령에서 … 로 파일을 바꾼다 — …`와 고친 꼴). 지나가는 것: `cd` 앞의 명령, `git -C <dir> rm`·`git rm` 같은 다른 이름, 다른 명령(`cd dir && ls`), `$( )` 안의 `cd`(바깥 자리를 바꾸지 않는다), 디스크 스크립트 파일 본문, 읽지 못한 명령. 글에 `cd`·`pushd` 낱말과 그 이름들이 함께 없으면 명령 풀기를 부르지 않는다. 판정은 `libs/cmdrules.py`의 `cd_file_op`. 까닭: Claude Code 의 자체 검사는 명령 안의 자리 옮김을 따라가지 못해, 그 뒤의 쓰기(만들기·바꾸기·지우기·옮기기·복사)를 대상과 상관없이 확인 창으로 묻고(`rm` 의 위험 꼴은 bypass 에서도 — `Dangerous rm operation … can't follow the directory changes`) 세션이 멈춘다. 절대 경로 대상도 같은 갈래라 대상 꼴로 가르지 않는다.

### 내장 판정 `secret-read` — 설정 없이 늘 건다

규칙: **비밀을 담은 파일과 Vault 비밀은 원문을 찍지 않는다 — 키 이름과 꼴만 `secret-view`로 본다.** 비밀 파일은 마지막 이름이 `studio.local.json`(스튜디오 세팅 파일)·`tokens.json`(토큰 풀)·`.env`·`.env.<무엇>`인 것(`.env.example`·`.env.sample`·`.env.template`은 값 없는 본보기라 뺀다). 명령 자리(`sh -c`·heredoc·`$( )`·ssh 너머 포함)에서 막는 것:

| 꼴 | 예 |
|---|---|
| 값을 그대로 내는 명령의 파일 인자·`<` — `cat`·`tac`·`nl`·`head`·`tail`·`less`·`more`·`sort`·`uniq`·`diff`·`comm`·`base64`·`xxd`·`hexdump`·`od`·`strings`·`bat`·`cut`·`paste`·`rev`·`fold`·`column`·`pr`, `dd if=` | `cat .claude/studio.local.json`, `head -n 5 tokens.json`, `cut -d= -f2 .env`, `cat < .env` |
| 식이 먼저인 명령(`grep`·`rg`·`sed`·`awk`·`jq`)의 식 뒤 파일 | `grep TOKEN .env`, `jq . studio.local.json`, `sed -n 1,5p .env` |
| 인터프리터 코드(`python -c`·`node -e`·heredoc 표준 입력)에 비밀 파일 이름 | `python3 -c "json.load(open('.claude/studio.local.json'))"` |
| `vault kv get`(어느 mount 든)·`vault read secret/…` — 출력이 `secret-view`로 파이프되지 않으면 | `vault kv get -field=password secret/app`, `vault kv get -format=json secret/app \| jq .` |
| `curl`·`wget`로 Vault HTTP API `…/v1/secret/…`(metadata 빼고) GET — `secret-view`로 파이프되지 않으면 | `curl -H 'X-Vault-Token: …' https://<vault>/v1/secret/data/app` |
| Read 도구의 `file_path`, Grep 도구의 내용 꼴(`output_mode: content`)에서 `path`가 비밀 파일이거나 `glob`이 비밀 이름을 고름 | `Read(…/.env)` |

글롭(`cat .env*`)은 펼친 파일도 본다. 막는 글은 `[agents command-rules] 명령 규칙(내장) secret-read: … 값 대신 키 이름과 꼴만 본다:` 뒤에 부를 줄 `python3 <이 패키지>/main.py secret-view <파일>`(Vault 는 `vault kv get -format=json <경로> | python3 <이 패키지>/main.py secret-view -`) — 이 패키지 입구의 절대 경로를 적어 그대로 부르면 된다. Bash 는 종료 2와 stderr, Read·Grep 은 종료 0과 PreToolUse deny JSON.

지나가는 것: 쓰기(`secret-put <경로> <키>`·`vault kv put`·`vault kv patch`, Edit·Write 도구 — 이 판정의 범위 밖), 이름·권한만 보기(`ls`·`stat`·`test -f`·`chmod`·`git check-ignore`·`git status`), 값을 내지 않는 읽기(`grep -l`·`-L`·`-c`·`-q`, `rg -l`, `wc`·`shasum` 같은 지문, `sed -i`, Grep 의 `files_with_matches`·`count`), 불러 쓰기(`source .env`)와 복사(`cp`), 본보기(`.env.example` 등), `secret-view`에 준 경로, 비밀 파일을 인자로 받지 않는 도구 안 읽기(`python3 …/agent_auth/main.py show`), `echo`·`printf`·커밋 메시지 안 글자로서의 경로, `vault kv list`·`vault kv metadata …`·`vault read secret/` 밖 경로, `-X PUT`·`-d` 같은 보내기 curl, 읽지 못한 명령, 디스크 스크립트 파일 본문. 글에 비밀 이름·`vault`·`v1/secret`이 없으면 명령 풀기를 부르지 않는다. Read·Grep 갈래는 세팅·규칙 파일을 읽지 않는다. 판정은 `libs/cmdrules.py`의 `secret_read`·`secret_tool`.

파일 이름은 코드에 둔다 — 이 플러그인이 아는 비밀 파일(세팅 파일·토큰 풀)과 어디에나 있는 `.env`뿐이라 프로젝트마다 다르지 않다. 프로젝트마다 더 막을 파일은 세팅 칸을 새로 두지 않고 세션 권한 `permissions.deny`의 `Read(…)`와 규칙 종류 `settings-deny`로 더한다(셸 읽기까지 막는다). 끄는 칸은 없다 — 값을 볼 길(`secret-view`)이 늘 있다.

**받아들인 틈**(막지 않는다 — 이 판정은 실수로 통째로 찍는 것을 막는 자리이고, 일부러 돌아가는 길까지 막지는 못한다): 재귀 검색(`grep -r TOKEN .`, Grep 도구의 폴더 검색) — 폴더 안 어느 파일인지 글에 없다. 변수·`$( )`·심볼릭 링크로 가리킨 경로(`cat "$F"`), xargs·파이프로 받은 경로(`find . -name .env | xargs cat`, `find … -exec cat {} +`), 디스크 스크립트 파일 안 읽기와 인터프리터에 준 스크립트 파일 안의 열기(`python3 read.py`), `while read …; done < .env`, `git show <커밋>:.env`·`git diff`, 다른 이름으로 복사한 뒤 읽기(`cp .env /tmp/x; cat /tmp/x`), `source .env` 뒤 `echo $KEY`·`env`, `vault kv get` 밖 Vault 읽기(`vault read` 의 다른 mount, `vault kv get`을 감싼 스크립트), `curl`이 아닌 HTTP 도구, 다른 이름의 비밀 파일(`settings-deny`로 더한다), `secret-view`로 파이프한다는 꼴만 흉내 낸 명령(이름이 `command_rules/main.py secret-view`인 다른 스크립트). JSON 의 객체 열쇠 자체가 비밀인 꼴(값이 아닌 열쇠에 토큰을 담은 것)은 `secret-view`도 열쇠를 그대로 보인다. 인터프리터 코드에 비밀 이름이 나오면 쓰기 코드여도 막는다(쓰기는 Edit·Write 나 `secret-put`으로).

### 두 곳을 읽어 합친다

| 자리 | 꼴 | 누가 |
|---|---|---|
| 프로젝트 `<저장소 꼭대기>/.agents/guard/rules.json`(커밋 — 자리 이름의 `guard`는 tools `guard`에 있던 때의 역사적 이름이다. 이미 쓰는 저장소에 있어 그대로 둔다) | `{"rules": [규칙, …]}` | 저장소 꼭대기는 **세션이 시작한 자리**(Claude Code 가 훅 프로세스에 주는 `CLAUDE_PROJECT_DIR`)에서 위로 찾은 `.git`의 자리가 먼저(작업 경로면 그 작업 경로의 파일), 그 값이 없거나 거기 규칙 파일이 없으면 훅 입력의 `cwd`에서. 둘 다 저장소 밖이면 프로젝트 규칙 없음. 까닭: 훅 입력의 `cwd`는 세션을 따라가(`cd` 뒤 새 자리) 저장소 밖으로 `cd` 하면 규칙이 조용히 꺼졌다 — 시작한 자리는 세션이 못 바꾼다 |
| 기기 세팅 `agents.command-rules.rules`·`agents.command-rules.paths`(아래 "세팅") | `rules`: 규칙 배열, `paths`: `{이름: 경로}` | 세팅 파일 찾는 차례는 다른 칸과 같다(이 훅은 본 저장소를 git 을 부르지 않고 `.git` 파일로 찾는다). 자리는 프로젝트 규칙과 같게 시작한 자리가 먼저, 거기서 못 찾으면 `cwd` |

- **기기 세팅은 더하기만 한다.** 프로젝트 규칙이 먼저 걸리고, 기기 규칙은 뒤에 붙는다. 프로젝트 규칙과 **같은 이름**의 기기 규칙은 덮어쓰지 못하고 빠진다(알림). **예외 표지(`unless`)는 프로젝트 규칙에만** — 기기 규칙의 `unless`는 그 칸만 무시하고 예외 없이 건다(알림). 기기마다 다른 값은 프로젝트 규칙이 `@이름`으로 가리키고 기기 세팅 `paths`가 값을 준다 — `@이름`은 `paths`로만 풀고, 프로젝트가 글자로 적은 값은 기기가 바꾸지 못한다.
- **값이 없으면**(`@이름`이 `paths`에 없음): wrap 규칙은 **걸지 않고 알린다** — 감쌀 스크립트가 없는 기기에서 막으면 따를 길이 없어 그 기기의 모든 해당 명령이 멈춘다. protect 는 그 경로만 빼고 나머지 경로로 건다(남는 것이 없으면 걸지 않음), 알림. `$VAR` 경로는 그 환경 값이 없으면 명령 글의 `$VAR`·`${VAR}` 참조만 본다(알림 없음 — 보통의 꼴).
- **설정이 틀리면 막지 않는다.** 규칙 파일이 JSON 이 아니거나 `{"rules": […]}` 꼴이 아니면 그 파일 전체를, 꼴이 틀린 규칙은 그 규칙만 빼고 나머지를 건다(모르는 칸은 무시하고 건다). 세팅이 깨졌으면 기기 규칙만 빠진다. 훅은 stderr 한 줄(`명령 규칙 설정에 문제가 있어 그 부분은 걸지 않는다(config check): …`, 종료 0)과 **세션마다 한 번 에이전트에게 보이는 알림**(종료 0 의 PreToolUse JSON `hookSpecificOutput.additionalContext` — Claude 가 다음 요청에서 읽는다. 종료 0 의 stderr 는 Claude 에게 닿지 않는다. 같은 세션의 같은 문제 묶음은 다시 내지 않는다 — 표지는 임시 폴더 `studio-agents-command-rules-notices/<세션 id>.json`)로, `config check`는 `problems`(종료 1)로 짚는다. 막을 때(종료 2)는 막는 글만 낸다. 까닭: 이 훅은 모든 Bash 앞에서 돌아, 설정 하나가 틀렸다고 막으면 그 저장소의 세션 전부가 멈춘다. 규칙 하나만 빼면 나머지 지킴은 그대로다.
- **빠르기**: 규칙이 없으면(규칙 파일 없음·기기 세팅에 `rules` 없음, 그리고 글에 `rm`과 `$`가 함께, `cd`·`pushd`와 파일 바꾸기 이름이 함께, 비밀 이름·`vault`·`v1/secret`이 있지 않으면 — 있으면 내장 판정이 명령을 푼다) 파이썬 시작, 훅 입력 읽기, 위로 `.git` 찾기(stat 몇 번), 규칙 파일 자리 stat, 세팅 파일 읽기(있을 때)뿐이고 종료 0 — git 을 부르지 않고 명령 풀기(`shell.py`)를 불러오지도 않는다.

### 규칙 꼴

공통 칸: `name`(글, 유일 — 막는 글 머리 `명령 규칙 <name>:`), `message`(막을 때 보일 글), 종류 칸 하나(`deny`·`wrap`·`protect`·`glob-dotdot`·`settings-deny`·`tool-deny` 가운데 하나만). 골라서 — 세션 범위 `agents`(에이전트 이름 배열 — 세션 환경 `STUDIO_AGENT`)·`homes`(세션 홈 경로 배열 — 절대·`~/…`·`$VAR/…`·`@이름`, 프로젝트 규칙은 저장소 꼭대기 기준 상대 경로도. 세션의 `CLAUDE_CONFIG_DIR`(없으면 `~/.claude`)를 실제 경로로 맞대고 글롭 없이 같은 자리만). 둘 다 없으면 모든 세션에, 하나라도 있으면 그 가운데 하나가 맞는 세션에만 건다(`agents`·`homes`를 같이 두면 어느 쪽이든 맞으면). 틀린 값은 그 값만 빼고 알리고, 남는 값이 없으면 그 규칙을 빼고 알린다(모든 세션에 걸리지 않게).

| 종류 | 칸 | 판정 |
|---|---|---|
| `deny` | `deny.names`: 명령 이름(바탕 이름, `/` 없이)의 배열. `deny.sub`(골라서): 하위 명령 낱말의 배열 — 있으면 첫 하위 명령이 그 가운데 하나일 때만 걸고, `args`는 하위 명령 **뒤** 인자에 맞댄다. `git`은 앞 전역 옵션(`-C <자리>`·`-c <열쇠>=<값>`·`--git-dir=…` 같은 값 받는 옵션 포함)을 건너뛰어 하위 명령을 찾고, `-c alias.<이름>=…`으로 별칭을 준 호출은 하위 명령과 상관없이 막는다. 다른 이름은 `-`로 시작하지 않는 첫 낱말(`--` 뒤면 그다음 낱말). `deny.args`(없으면 아무 인자나): 인자들을 빈칸 하나로 이은 글에 `re.search`할 파이썬 정규식. `deny.from`(골라서, 정규식): 인자가 **실행 때 정해지고**(xargs·`$( )`·백틱, 그것을 담은 변수, `for`·`while read`의 변수) 같은 명령 글의 **앞 명령**(`바탕 이름 인자…`)이 맞을 때만 막는다 — `{"names": ["kill"], "from": "^pgrep\\b"}`는 `pgrep x \| xargs kill`·`kill $(pgrep x)`를 막고 `kill 123`·`kill "$PID"`는 둔다. 꼴이 틀리면 규칙을 빼고 알린다. `remote`(기본 `false`): ssh 너머 명령도 볼지. `scripts`(기본 `true`): `false`면 디스크 스크립트 파일 본문에서 나온 명령(`sh ./x.sh`·`./x.sh`·감싸는 스크립트로 돌린 스크립트의 본문 — 그 안의 `-c`·`$( )` 포함)은 이 규칙이 보지 않는다(명령 글에 직접 쓴 것·`sh -c`·heredoc·같은 명령에서 만든 스크립트는 계속 본다). `unless`(프로젝트 규칙만): `["KEY=VAL", …]` | **명령 자리**(앞머리 지정·감싸는 명령·`sh -c`·`$( )`·백틱·heredoc 셸 본문·`eval`·`find -exec`·셸 스크립트 본문·스크립트 뒤 인자를 걷고 푼 뒤의 머리)의 바탕 이름이 `names`에 있고 인자가 `args`에 맞으면 막는다. echo 인자·따옴표 안 글·셸에 넘기지 않은 heredoc 본문은 명령 자리가 아니다. `unless`의 하나가 그 명령이 보는 **셸 변수**(앞머리 `KEY=VAL`·`env KEY=VAL`·같은 셸의 앞선 `KEY=VAL;`·`export KEY=VAL`, 바깥 셸이 `sh -c`·파이프 셸에 물려준 것)에 같은 값으로 있으면 통과. 훅 프로세스의 환경 변수는 보지 않는다 |
| `wrap` | 둘 가운데 하나 — `wrap.kind`: 코드에 있는 종류 이름(지금 `pytest-wide`), 또는 `wrap.names`: 명령 이름(바탕 이름, `/` 없이)의 배열과 `wrap.except`(골라서): 통과시킬 인자 낱말의 배열. `wrap.with`: 감쌀 스크립트(절대 경로·`~/…`·`$VAR/…`·`@이름`, 프로젝트 규칙은 저장소 꼭대기 기준 상대 경로도) | 그 종류(·그 이름)의 명령이 `with` 스크립트의 인자로 돌지 않으면 막는다(그 스크립트는 안을 읽지 않는 믿는 스크립트로 푼다 — 스크립트 뒤 인자 자리마다 다시 푼 명령이 '감싼 것'). ssh 너머는 보지 않는다(그 기기 몫) |
| `protect` | `protect.paths`: 지킬 자리(절대 경로·`~/…`·`$VAR[/…]`·`@이름`)의 배열 | 그 아래를 **바꾸는** 명령을 막는다 — `rm`·`rmdir`·`unlink`·`mv`·`touch`·`mkdir`·`chmod`·`chown`·`chflags`·`truncate`·`tee`·`shred`·`trash`·`srm`, `cp`·`ln`·`install`·`rsync`·`ditto`의 대상, `>`·`>>` 덮어쓰기, `find -delete`·`-exec <바꾸는 명령>`(시작 자리가 그 아래거나, 시작 자리 아래의 그 자리(나 그 조상)를 이름·경로 거르개 `-name`·`-iname`·`-path`·`-ipath`·`-wholename`·`-regex`·`-iregex`가 고를 때 — 거르개가 없거나 부정 `!`·`-not`·갈래 `-o`·`-or`가 있으면 시작 자리 아래 모두, 다른 거르개는 판정하지 않는다. 시작 자리는 같은 셸의 변수(`D=…; find "$D"`)를 풀어 보고, 그래도 모르는 자리(`"$d"`·`$(…)`)는 다른 쓰기 대상처럼 판정하지 않는다), `sed -i`·`perl -i`, 앞 명령이 그 자리를 넘긴 `xargs <바꾸는 명령>`, 그 자리 글(또는 `$VAR` 경로의 이름 — `os.environ["VAR"]`)과 지우기 낱말(remove·rmtree·unlink …)이 함께 든 인터프리터 코드(`python -c`·heredoc). 읽기는 둔다. 경로는 실제 경로로 맞대고(`/tmp`↔`/private/tmp` 같은 링크 꼴), 같은 셸에서 지정한 변수(`B=…; rm $B/x`)·`cd` 뒤 상대 경로·글롭(`/tmp/x-*`)도 본다. `$VAR` 경로는 명령 글의 `$VAR`·`${VAR}` 참조를 늘 막고, 그 환경 값이 있으면 그 자리도 지킨다. ssh 너머도 본다 |
| `glob-dotdot` | 칸 없음(`{}`) | 글롭 글자(`*`·`?`·`[` — 따옴표·`\` 밖) **뒤에** `..` 마디가 오는 낱말(`ls backend/*/../x`)을 막는다. 셸이 펼친 뒤에야 경로가 정해져 Claude Code 가 확인 창을 띄우는 꼴이다. `..` 이 글롭 앞(`../*`)·마디가 아닌 것(`a*..b`·`{1..3}`)·따옴표 안 글롭·`${…}`·`$((…))` 안·heredoc 본문·주석은 보지 않는다. 명령 풀기 없이 글로 본다 |
| `settings-deny` | `settings-deny.kinds`(골라서, 기본 셋 다): `Read`·`Edit`·`Write` 가운데 고른 배열. `settings-deny.files`(골라서): 더 읽을 설정 파일(절대·`~/…`·`$VAR/…`·`@이름`, 프로젝트 규칙은 저장소 꼭대기 기준 상대 경로도) | 세션 권한 `permissions.deny`의 `Read(…)`·`Edit(…)`·`Write(…)`가 잡는 경로를 셸로 **읽거나(Read)·바꾸면(Edit·Write)** 막고, 막는 글에 걸린 deny 규칙 원문과 그 설정 파일을 적는다(아래). ssh 너머·디스크 스크립트 파일 본문은 보지 않는다 |
| `tool-deny` | `tool-deny.names`: 도구 이름 glob(`fnmatch` — `*`·`?`·`[…]`, 대소문자 그대로)의 배열. 모두 `mcp__`로 시작하고 빈칸이 없어야 한다(훅이 mcp 도구에만 돈다 — 그 밖의 이름은 걸리지 않으니 규칙을 빼고 알린다) | **Bash 가 아니라 도구 부름**을 본다 — 도구 이름이 `names`의 하나에 맞으면 PreToolUse deny 로 막는다(위 "mcp 도구"). Bash 판정·읽지 못한 명령의 판정은 이 종류를 보지 않는다. `remote`·`scripts`·`unless`는 쓰지 않는다(알림) |

wrap 종류 `pytest-wide`: 명령 자리의 `pytest`·`py.test`·`python… -m pytest`(경로의 파이썬·`uv|poetry|pipenv|pdm|hatch|rye run` 뒤 포함)가 감싸지 않았고 ① **좁히지 않았으면**(대상 없음·파일 전체·폴더, `-n` 2 이상 — 좁힌 것은 `-k <식>`이 있거나 대상이 모두 `<파일>::<이름>`, 조회 `--version`·`--help`·`--collect-only` 등) 막고, ② 좁혔어도 **병렬**(뒤로 띄운 pytest 가 둘 이상이거나 되풀이 `for|while|until|select` 안에서 뒤로 띄움, `xargs -P <1 아님>`)이면 막는다.

wrap 이름 목록 꼴(`names`): 명령 자리(deny 와 같은 풀이)의 바탕 이름이 `names`에 있고 `with`로 감싸지 않았으면 막는다(``감싸지 않은 `./gradlew test` — <message>``). 인자 낱말 하나가 `except`의 하나와 **같으면** 통과(`./gradlew --version` — 조회처럼 가벼운 실행). 글자로 쓴 이름(`echo ./gradlew`·`ls gradlew`·`git add gradlew`)은 명령 자리가 아니라 둔다. 같은 규칙 파일에 `kind` 꼴과 함께 둘 수 있고, 한 규칙에 `kind`와 `names`를 함께 두면 빠진다(알림).

settings-deny 의 자리와 맞대기:
- **읽는 설정 파일** — 세션 홈(`CLAUDE_CONFIG_DIR`, 없으면 `~/.claude`)의 `settings.json`·`settings.local.json`, 프로젝트 뿌리(시작 자리·`cwd`가 든 저장소 꼭대기, 저장소 밖이면 그 자리)의 `.claude/settings.json`·`settings.local.json`, 그리고 `files`. 판정 때마다 읽는다(규칙이 있을 때만). 없거나 깨진 파일·`Read`·`Edit`·`Write` 아닌 줄(`Bash(…)`·괄호 없는 `Read`)은 건너뛴다(막지 않는 쪽).
- **패턴** — `//p`는 절대, `~/p`는 홈, `/p`는 절대와 프로젝트 뿌리 기준 둘 다(쓰는 설정에 두 꼴이 섞여 있다), 그 밖(`p`·`./p`)은 시작 자리·`cwd` 기준. `*`·`?`·`[…]`는 `/`를 넘지 않고 `**`는 넘는다(`/**/`는 0 단계도, 끝의 `/**`는 그 폴더 자신도). 패턴에 경로나 그 조상 하나가 맞으면 걸린다(폴더를 막은 규칙은 그 아래도). 글롭 앞 자리는 실제 경로로도 맞대고(`/tmp`↔`/private/tmp`), macOS 는 대소문자를 가리지 않는다.
- **읽기(Read)** — 읽는 명령(`cat`·`head`·`tail`·`less`·`wc`·`sort`·`diff`·`base64`·`xxd`·`od`·`shasum` …)의 파일 인자, 식이 먼저인 명령(`grep`·`rg`·`sed`·`awk`·`jq` — `-e`·`-f`가 없으면 첫 위치 인자는 식이라 뺀다)의 뒤 인자, 복사 원본(`cp`·`rsync`·`scp`·`install`·`ditto`), 돌리는 스크립트 파일(`sh x`·`source x`·`python3 x` — `-c`·`-e`·`-m`이면 없음), `dd if=`, `<`. **쓰기(Edit·Write)** — protect 와 같은 쓰기 대상(`>`·`>>`·`tee`·`cp`·`mv`·`sed -i`·`touch`·`rm` …). 글롭은 펼쳐 보고, 풀 수 없는 `$…`·`$( )` 자리는 보지 않는다. `ls`·`echo`·`stat`처럼 내용을 읽지 않는 명령의 인자, 식 자리의 글(`grep <경로 글> f`)은 두고, Read 만 막은 자리에 쓰기·Edit 만 막은 자리 읽기도 둔다(도구마다 따로).
- **막는 글** — ``명령 규칙 <name>: `cat /x/secret/a` 가 `/x/secret/a` 를 읽는다 — <설정 파일> 의 deny 규칙 Read(//x/secret/**) 에 걸린다. <message>``.
- 못 보는 것(받아들인 틈): 조상 폴더를 통째로 읽는 것(`grep -r x /x`·`tar c /x`), `find … -exec cat {}`, `git show <rev>:<경로>`, xargs·파이프로 받은 경로, 인터프리터 코드 안의 열기.

**읽지 못한 명령**(따옴표 짝이 안 맞음·너무 깊음 — 셸도 돌리지 못한다)은 글 전체에 deny 의 이름(과 `args`, `sub`이 있으면 그 낱말 하나도, `from`이 있으면 그에 맞는 토막도)이나 protect 의 경로·`$VAR`, wrap(`pytest-wide`)의 `pytest`·`py.test`·`-m pytest` 낱말이나 wrap 이름 목록의 이름(`except` 낱말이 없을 때 — 둘 다 감쌀 스크립트 이름이 글에 없을 때), glob-dotdot 의 낱말, settings-deny 패턴의 글롭 앞 자리가 보이면 막고(고쳐 다시 쓰게), 아니면 둔다. `$'…'`(ANSI-C 따옴표)는 읽는다.

### 예 — 규칙 셋(Gradle 데몬 끄기·orca 메시지·단위 잠금·빌드 잠금·글롭 뒤 `..`·세션 권한)

프로젝트 `.agents/guard/rules.json`:

```json
{"rules": [
  {"name": "gradle-daemon-stop", "deny": {"names": ["gradlew", "gradle"], "args": "(?:^|\\s)--stop(?:\\s|=|$)"},
   "remote": true, "message": "Gradle 데몬 전체 정지는 금지다 — 다른 세션의 빌드가 끊긴다. 정리는 자기 작업본 pid 만 kill 한다."},
  {"name": "gradle-daemon-kill", "deny": {"names": ["pkill", "killall"], "args": "(?i)gradle"},
   "remote": true, "message": "Gradle 데몬 전체 정지는 금지다 — 다른 세션의 빌드가 끊긴다. 정리는 자기 작업본 pid 만 kill 한다."},
  {"name": "orca-message",
   "deny": {"names": ["orca"],
            "args": "(?:^|\\s)(?:terminal(?:\\s+-\\S+(?:\\s+(?!send(?:\\s|$)|dispatch(?:\\s|$))[^-\\s]\\S*)?)*\\s+send|orchestration(?:\\s+-\\S+(?:\\s+(?!send(?:\\s|$)|dispatch(?:\\s|$))[^-\\s]\\S*)?)*\\s+(?:send|dispatch))(?:\\s|$)"},
   "unless": ["ORCA_KEYS=1"],
   "message": "같은 기기 세션에 orca 로 메시지를 보내지 않는다 — SendMessage(to: \"uds:/tmp/cc-socks/<pid>.sock\")로. 다른 기기는 ssh 너머로, 키 입력·소켓 없는 상대는 앞에 ORCA_KEYS=1."},
  {"name": "unit-lock-pytest", "wrap": {"kind": "pytest-wide", "with": "@lock_script"},
   "message": "넓은 pytest 와 병렬 되풀이는 단위 잠금 안에서 — zsh ~/tools/run-lock.sh <이름> <명령>. 잠금 밖은 -k 나 <파일>::<이름> 으로 좁힌 실행만."},
  {"name": "unit-lock-slots", "protect": {"paths": ["/tmp/example-repo-run.slots", "$RUN_LOCK_BASE"]},
   "message": "잠금 칸은 손대지 않는다 — 죽은 칸은 잠금 스크립트가 스스로 치운다."},
  {"name": "build-lock", "wrap": {"names": ["gradlew", "gradle"], "except": ["--version", "-v"], "with": "@lock_script"},
   "message": "빌드는 단위 잠금 안에서 — zsh ~/tools/run-lock.sh <이름> ./gradlew …"},
  {"name": "glob-dotdot", "glob-dotdot": {},
   "message": "글롭 뒤 .. 는 쓰지 않는다 — 펼친 뒤에야 경로가 정해져 확인 창이 뜬다. 실제 경로를 쓴다."},
  {"name": "settings-deny", "settings-deny": {"kinds": ["Read", "Edit", "Write"]},
   "message": "세션 권한(permissions.deny)이 막은 자리다 — 셸로 돌아 읽거나 쓰지 않는다."}
]}
```

- `orca-message`의 `args`는 묶음 낱말(`terminal`·`orchestration`) 뒤 옵션들(값이 붙을 수 있다 — 값이 메시지 낱말이면 그것이 하위 명령)을 건너 첫 하위 명령이 `send`(·`dispatch`)인지 본다: `orca terminal --terminal t send`·`orca --json terminal send`는 막고 `orca terminal read --terminal send`는 둔다. ssh 너머(`remote` 없음 = false)와 `ORCA_KEYS=1 orca …`는 통과.
- Gradle 둘은 `remote: true` — `ssh machine-b './gradlew --stop'`도 막는다. 글 전체 grep 과 달리 `echo './gradlew --stop'`·커밋 글은 막지 않는다.
- `build-lock`은 `./gradlew test`(감싸개 없음)를 막고 `./gradlew --version`·`zsh ~/tools/run-lock.sh t ./gradlew test`는 둔다. `--stop`은 감싸도 `gradle-daemon-stop`이 막는다.
- `glob-dotdot`을 빼면 그 판정이 꺼진다(켜고 끄기 = 규칙을 두고 빼기, 기기에서만 켜려면 기기 세팅 `rules`에 둔다).

기기 세팅(`<본 저장소>/.claude/studio.local.json`):

```json
{"agents": {"command-rules": {"paths": {"lock_script": "~/tools/run-lock.sh"}}}}
```

세션 범위 — 리드 홈에서 도는 세션(그 홈을 함께 쓰는 하위 세션 포함)과 이름 붙은 에이전트에서만 `git push`를 막는 프로젝트 규칙:

```json
{"name": "lead-no-push", "deny": {"names": ["git"], "sub": ["push"]},
 "homes": ["services/mod-a/.agents/home/claude"], "agents": ["mod-a-lead"],
 "message": "이 세션은 푸시하지 않는다 — 부모가 받아 합친다."}
```

`git push`·`git -C x push origin`·`git -c core.pager=cat push`·`sh -c 'git push'`는 막고 `git log --grep push`·`echo git push`는 둔다. 다른 홈·다른 이름의 세션에는 걸지 않는다.

`paths.lock_script`이 없는 기기는 `unit-lock-pytest`·`build-lock`을 걸지 않고 알린다(나머지 여섯은 그대로 — 알림은 stderr 와 세션마다 한 번의 추가 맥락). 기기가 더 막고 싶은 것은 같은 꼴의 규칙을 `agents.command-rules.rules`에 더한다(`unless`는 쓸 수 없다).

### 예 — 도구 막기

claude-artifacts mcp 도구(아티팩트 만들기·올리기·읽기 전부)를 막는 규칙 — 프로젝트 `.agents/guard/rules.json`의 `rules`에 두거나 기기 세팅에 둔다:

```json
{"agents": {"command-rules": {"rules": [
  {"name": "no-artifacts", "tool-deny": {"names": ["mcp__claude-artifacts__*"]},
   "message": "아티팩트 금지 — 시각 자료는 로컬 HTML 파일로 만들어 브라우저에서 연다"}]}}}
```

`mcp__claude-artifacts__publish_version`은 `[agents command-rules] 명령 규칙 no-artifacts: 도구 mcp__claude-artifacts__publish_version 는 막혔다 — 아티팩트 금지 — …`로 막고, `mcp__easel__chart` 같은 다른 mcp 도구는 둔다.

### 명령 풀기 (`libs/shell.py`의 wide)

긱 울타리와 같은 풀이에 몇 가지를 더 편다(`parse(…, wide=True)` — 긱 울타리는 쓰지 않는다): 믿지 않는 스크립트의 뒤 인자도 자리마다 명령으로(`sh <감싸는 스크립트> <이름> <명령>` — 믿는 스크립트나 ssh 로 시작하는 자리에서 멈춘다). **훑기는 한 층만**: 훑어 나온 자리는 다시 훑지 않고(같은 셸로 다시 푸는 `eval`·`source` 자리에서도 되살아나지 않는다), 그 자리의 경로 꼴 낱말은 그 훑기에서 처음 만난 **실행 권한 있는 셸 스크립트**(셸 shebang) 파일 하나만 본문을 읽는다(`<감싸개> n ./x.sh`도 `<감싸개> n sh x.sh`처럼 본다 — 실행 권한 없는 인자 파일 `scripts/x.sh`·`a/`는 읽지 않는다, 바이너리·셸 아닌 shebang 은 몫을 쓰지 않고 다음 후보로 넘긴다(`./w.sh ./tool 10 ./x.sh`의 `x.sh`를 읽는다), 셸 머리로 준 `sh x.sh`는 늘 읽는다, 믿는 스크립트의 훑기는 그대로) — 옛 풀이는 `/` 든 인자 n 개에 2^n 이었다(시험은 시간 대신 풀이 호출 수가 낱말 수에 선형인지 잰다). 경로 꼴 `ssh`(`/usr/bin/ssh`)는 스크립트가 아니라 ssh 다. `셸 <스크립트> <인자…>`는 `[스크립트]+인자` 명령도 하나 더 낸다(deny 가 머리를 본다). 스크립트 본문을 읽지 못하면 명령 전체를 읽지 못함으로 올리지 않고 그 명령만 모름으로 둔다. 같은 pytest 를 본 명령과 훑기 양쪽에서 보면 한 번만 센다(`spot`). 그리고 같은 명령 안 heredoc 으로 만든 파일(`cat > f <<E`·`tee f <<E`)을 뒤에서 돌리면 그 본문, 파이프로 셸에 넘긴 heredoc 본문(`cat <<E | sh`·`bash -s`·`zsh -`·`/dev/stdin`), 환경을 다시 정해도 믿는 스크립트는 믿고 셸 안도 본다(정직 신호 — 긱 울타리의 '바꿔치기' 걱정은 여기 몫이 아니다). ssh 너머는 이 모듈이 원격 명령 글(옵션·호스트 뒤)을 다시 풀어 `remote`로 단다. 명령마다 셸 변수(`vars`)·뒤로 띄움(`bg`)·첫 낱말(`lead`)·`xargs -P`·감싼 믿는 스크립트(`wrapped_by`)를 싣는다.

못 보는 것(받아들인 틈): 훑기 자리의 둘째 뒤 실행 파일·실행 권한 없이 셸로 돌리는 인자 파일(한 층 훑기의 값), `$((cd x; ls))`처럼 둘째 `(`의 짝이 끝 `)` 바로 앞인 서브셸(셸도 산술로 읽는다), 인터프리터 스크립트 파일 안의 명령(`python3 run.py`), `python -c 'pytest.main()'`, GNU `parallel`, 변수로 만든 명령 이름(`$P tests/`), 셸 함수·alias, 판정과 실행 사이에 바뀌는 스크립트 파일. 스크립트 뒤 인자를 자리마다 명령으로 보는 것은 막는 쪽으로 넘친다(`./x.sh echo orca terminal send`도 막는다).

## 훅 `pre-tool` (PreToolUse — 하위 에이전트 Agent·Task, 내장 판정 `subagent-model`)

같은 `pre-tool`을 hooks.json 이 matcher `Agent|Task`로도 건다 — 모든 세션의 하위 에이전트 부름마다 돈다. 규칙: **하위 에이전트는 `model`을 `opus`나 `sonnet`으로 적어 부른다. `fable`은 명시적 허락이 있을 때만.** 훅 입력 `tool_input.model`이 없거나 빈 글(공백만·글이 아닌 값 포함)이면 막고, `fable`을 담으면(대소문자 무시 — `Claude-Fable-5`도) 세팅 `agents.command-rules.allow_fable`이 `true`일 때만 지나간다(기본 꺼짐). 그 밖의 값(`opus`·`sonnet`·`haiku`·전체 이름)은 지나간다. 막으면 mcp 도구와 같이 **종료 0 과 PreToolUse JSON** deny — 까닭은 `[agents command-rules] 명령 규칙(내장) subagent-model: …`이고 fable 이면 "사용자가 허락하면 세팅 agents.command-rules.allow_fable 를 true 로 켠다"를 적는다. 세팅은 fable 일 때만 읽고(빈 model 은 칸과 무관하게 막는다), 세팅을 못 읽거나 칸이 `true`·`false`가 아니면 꺼짐(막음)으로 본다. 자기 오류로는 막지 않는다. 규칙 파일·`tool-deny` 규칙은 이 부름에 맞대지 않는다. 판정은 `libs/cmdrules.py`의 `subagent_model`·`fable_allowed`. 까닭: model 을 빼면 하위가 부른 세션의 모델을 물려받아 메인이 fable 인 세션의 하위가 말없이 fable 로 돈다 — 이 판정의 정본은 여기 한 자리다(coding-tools 긱 울타리는 같은 판정을 다시 하지 않고 긱 역할 표 `subagents`만 맞댄다 — 역할 표의 모델이 opus·sonnet 이라 빈 값·fable 은 거기서도 막힌다, 긱은 세팅을 읽지 않으므로 `allow_fable`도 보지 않는다).

## 훅 `permission-request` (PermissionRequest — Bash, `commands/permission_request.py`, `libs/erase.py`)

bypassPermissions 세션에서도 Claude Code 는 셸이 읽는 대로 읽었는지 자신 없는 명령(zsh 확장·함수와 heredoc 이 섞인 것 등)에 확인 창을 띄운다("Claude Code can't be sure it read this command the way the shell will…"). 하위 에이전트는 거기서 사용자 답을 기다리며 멈춘다. 이 훅은 창이 뜨려 할 때만 돌아, 창 대신 `{"hookSpecificOutput": {"hookEventName": "PermissionRequest", "decision": {"behavior": "deny", "message": …}}}`(종료 0)로 거부하고 단순한 문법으로 짧게 나눠 다시 보내라고 알린다(지우는 것이 있으면 다시 보내지 말고 사용자에게 묻는다). 창은 훅이 도는 동안 잠깐 보였다가 저절로 닫힌다. 스위치 없음, 설정은 읽지 않는다.

**allow 는 어떤 때도 내지 않는다.** 다음 가운데 하나라도 어긋나면 아무것도 내지 않아 창이 그대로 뜬다.

- `permission_mode`가 `bypassPermissions`이고 도구가 `Bash`.
- `permission_suggestions`가 빈 목록 — 그 창의 꼴이다. 사용자가 세팅의 `permissions.ask`에 적은 명령의 창에는 이 칸이 없다(Claude Code 2.1.358 에서 본 것, 문서에는 없는 차이 — 바뀌면 창이 다시 뜨는 쪽으로 틀린다).
- 지우거나 비우는 것이 보이지 않고 가려지지도 않음. 글 전체(heredoc·따옴표·주석 안까지)에서 지우기·덮어쓰기 낱말(`rm`·`rmdir`·`unlink`·`-delete`·`clean`·`truncate`·`rmtree`·`remove`·`mv`·`cp`·`tee`·`drop`·`git reset --hard`·`push --force` …), 가린 꼴(`eval`·`source`·`sh`·`bash`·`zsh`에 넘기기·`base64`·글자 번호·명령 자리의 변수나 글롭), 이미 있는 파일이나 알 수 없는 자리로 가는 `>`를 찾는다. 해 없는 명령도 낱말 하나로 창이 남을 수 있다(그쪽으로 틀리게 했다).

못 보는 것: 부른 프로그램·스크립트 파일(`python3 x.py`, `./x.sh`)이 안에서 지우는 것 — 거부 글이 "지우는 것이 있으면 사용자에게 물어라"를 함께 말한다. 거부는 명령을 돌리지 않으므로 이 훅이 지우기를 일으키지는 않는다. 자기 오류는 stderr 한 줄과 종료 0(창이 뜬다). PermissionRequest 는 종료 2를 결정으로 읽지 않는다.

## `secret-view` — 비밀을 키 이름과 꼴만 (`commands/secret_view.py`, `libs/secretview.py`)

```
python3 <플러그인>/src/scripts/command_rules/main.py secret-view <파일>
vault kv get -format=json secret/<경로> | python3 <플러그인>/src/scripts/command_rules/main.py secret-view -
```

스튜디오 세팅 파일·토큰 풀·`.env`·Vault 비밀을 **키 이름과 꼴만** 보인다. 값은 모두 `***`이고 길이·앞 몇 글자도 내지 않는다 — 키 이름(`token`·`password` 등)과 상관없이 모든 말단 값을 가린다.

- JSON 이면 같은 모양(객체의 키·배열의 차례·빈 `{}`·`[]`)을 두고 말단 값마다 `"***(글)"`·`"***(수)"`·`"***(참거짓)"`·`"***(null)"`. 첫 줄 `JSON — 값은 모두 ***(꼴)`.
- JSON 이 아니고 빈 줄·주석이 아닌 줄이 모두 `KEY=VAL`(앞에 `export ` 가능) 꼴이면 줄마다 `KEY=***`, 주석 줄은 `# ***`(주석에도 값이 있을 수 있다), 빈 줄은 그대로. 첫 줄 `KEY=VAL <수>개 — 값은 모두 ***`.
- 그것도 아니면(`vault kv get`의 표 꼴 등) `줄 <수>, 바이트 <수>`만.

Vault 는 이 명령이 부르지 않는다 — 플러그인은 쓰는 프로젝트의 비밀 저장소를 모르므로 출력을 파이프(`-`)로 받는다. 파일을 열지 못하면 값 없이 `command-rules: 열지 못했다: <경로> (<까닭>)`와 종료 2, 인자가 하나가 아니거나 `-` 밖의 옵션이면 쓰는 법과 종료 2.

## 세팅 (`libs/settings.py`, `commands/config.py`)

스튜디오 세팅 파일(쓰는 프로젝트의 `<본 저장소>/.claude/studio.local.json`)의 `agents.command-rules` 칸 하나만 읽는다(`config check`가 옛 칸이 남았는지 보는 것만 예외) — 쓰지 않는다. 찾는 차례는 스튜디오 패키지들과 같은 약속(`STUDIO_SETTINGS`(준 경로에 파일이 없으면 기기 몫 없음, 다른 자리는 안 봄) → 자리가 든 git 저장소의 본 저장소 자리(`--git-common-dir`의 부모) `.claude/studio.local.json`)을 이 패키지 안에 따로 둔다 — 훅이 모든 Bash 앞에서 돌아 git 을 부르지 않고 `.git` 파일로 본 저장소를 찾고, 못 찾아도 멈추지 않는다(기기 몫 없음 — 프로젝트 규칙만 건다).

```json
{"agents": {"command-rules": {"allow_fable": false,
                              "paths": {"lock_script": "~/<홈 기준 경로>/run-lock.sh"},
                              "rules": [{"name": "<기기에서 더 막을 규칙>", "deny": {"names": ["<명령 이름>"]}, "message": "<막을 때 보일 글>"},
                                        {"name": "<감싸서만 돌릴 명령>", "wrap": {"names": ["<명령 이름>"], "except": ["--version"], "with": "@lock_script"}, "message": "<막을 때 보일 글>"},
                                        {"name": "glob-dotdot", "glob-dotdot": {}, "message": "<막을 때 보일 글>"},
                                        {"name": "settings-deny", "settings-deny": {"kinds": ["Read", "Edit", "Write"]}, "message": "<막을 때 보일 글>"}]}}}
```

| 열쇠 | 뜻 | 없음·틀린 값 |
|---|---|---|
| `rules` | 이 기기에서 더 거는 명령 규칙의 배열(위 "규칙 꼴" — 프로젝트 규칙을 끄거나 덮지 못하고 `unless`는 무시) | 기기 규칙 없음(배열이 아니면 알림) |
| `paths` | 명령 규칙이 `@이름`으로 가리키는 기기 값 `{이름: 경로}`(절대·`~/…`·`$VAR/…`) | 그 `@이름`을 쓰는 wrap 규칙은 걸지 않고, protect 는 그 경로만 빼고 건다(알림) |
| `allow_fable` | 하위 에이전트 부름(Agent·Task)에 fable 모델을 허락하는가 — **사용자가 허락했을 때만** `true`(내장 판정 `subagent-model`) | 꺼짐(fable 부름을 막는다). `true`·`false`가 아니면 꺼짐으로 보고 `config check`가 문제로 짚는다 |

**옛 칸**: 명령 규칙이 tools `guard`에 있던 때의 칸 `tools.guard.rules`·`paths`와, 그 칸을 통째로 옮긴 `coding-tools.guard.rules`·`paths`. 0.9.0 한 판만 읽었고 0.9.1 에 걷었다 — 훅은 읽지도 알리지도 않는다. `config check`만 옛 칸에 그 둘이 남았는지 보아 칸마다 "옛 칸이라 읽지 않는다 — `agents.command-rules`로 옮긴다"를 `problems`에 넣는다(종료 1, 값은 쓰지 않는다). 옛 칸의 다른 값(리드 훅 스위치·믿는 스크립트)은 coding-tools 몫이라 보지 않는다.

- `config example` — 이 칸의 예시(꼭대기부터).
- `config skeleton` — 이 칸의 빈 뼈대 `{"agents": {"command-rules": {}}}`(세팅 파일을 읽지 않는다).
- `config check` — 지금 자리에서 프로젝트 규칙 파일과 기기 몫을 합친 결과 `{"file","section","source","project_file","ok","allow_fable","active":[{"name","kind","source"}],"elsewhere":[…],"problems"}`(`source`는 기기 몫을 읽은 칸 — `agents.command-rules`·`null`). `active`는 이 세션(환경의 `STUDIO_AGENT`·`CLAUDE_CONFIG_DIR`)에 걸리는 규칙, `elsewhere`는 세션 범위가 맞지 않아 여기서는 걸리지 않는 규칙이다. 범위가 있는 규칙은 `agents`·`homes`(실제 경로)를 함께 보인다. 문제(꼴이 틀려 뺀 규칙·무시한 칸·값이 없는 `@이름`·옛 칸에 남은 `rules`·`paths`·`true`·`false`가 아닌 `allow_fable`)가 있으면 종료 1, 없으면 0. 세팅 파일·칸이 없어도 멈추지 않는다.

조절 값(`.env.*`)은 없다 — 기다림이 없고, 남은 숫자(ssh 너머를 푸는 깊이 `MAX_REMOTE`)는 환경과 무관한 판정이라 코드에 둔다.

## 셸 풀이 사본

`libs/shell.py`는 coding-tools `guard`의 `src/scripts/guard/libs/shell.py`(긱 울타리가 쓰는 정본)와 **바이트까지 같은 사본**이다 — 플러그인 사이에는 코드를 나눠 쓰지 않으므로(경계 10) 복사해 두고, 루트 구조 검사(`.agents/tools/structure.py`의 `COPIES`)가 두 파일이 같은지 본다. 고칠 때는 두 자리를 함께 고친다(한쪽만 고치면 구조 검사가 실패한다). 이 패키지는 `parse(…, wide=True)`만 쓴다.

## 시험

`test/scripts/command_rules/test_command_rules.py` — 예시 규칙(example-repo 저장소의 Bash 앞 훅 셋을 옮긴 것)으로 판정 종류마다, wrap 이름 목록 꼴(`NameWrapTest`)·glob-dotdot(`GlobDotdotTest`)·settings-deny(임시 세션 홈·프로젝트 설정 — `SettingsDenyTest`)와 그 셋의 훅 전체(`NewKindsHookTest`), 도구 막기 tool-deny(`ToolDenyTest`)와 그 훅 전체(`ToolDenyHookTest`)·이 README 의 도구 막기 예(`ReadmeToolDenyTest`), 훅 전체(임시 저장소·임시 세팅 파일), 옛 칸을 읽지 않고 `config check`만 짚음(`OldKeyTest`), 이 README 의 예(`ReadmeExampleTest`), 코드에 프로젝트 낱말이 없음(`SourceTest`). 내장 판정 secret-read 는 막히는 꼴·지나가는 꼴 표(`SECRET_BLOCKED`·`SECRET_PASSED`)와 Read·Grep 판정(`SecretReadTest`), 훅 전체(`SecretReadHookTest`), 확인 창 훅은 훅 입력만 넣어 본다(`PermissionRequestTest` — 지우는 명령을 돌리지 않는다). `secret-view`는 가짜 값(`sk-ant-oat-FAKE…`·`hunter2`)이 어떤 꼴로도 결과에 나오지 않음과 막는 글의 줄을 그대로 돌림(`SecretViewTest`) — 모두 임시 가짜 파일로만.
