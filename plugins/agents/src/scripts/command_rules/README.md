이 패키지는 플러그인 훅(`src/hooks/hooks.json`의 PreToolUse Bash)으로 걸리는 안쪽 부품이다. 에이전트가 직접 부르지 않는다(세팅 검사 `config`는 agents `settings` 스킬이 안내한다).

# command-rules — 모든 세션의 명령 규칙

**모든 세션**(플러그인이 켜진 홈이면 손 세션·에이전트·긱 모두)의 Bash 앞에서, 설정으로 정한 명령을 막는다. 스위치가 없다 — 규칙이 하나도 없으면 아무것도 하지 않는다. 판정 **종류는 코드**(deny·wrap·protect), **내용은 설정**이다(쓰는 프로젝트의 명령 이름·경로·표지는 코드에 없다). 다른 패키지를 부르지 않고, 엮는 `agent`도 이 패키지를 부르지 않는다 — 훅 하나로 혼자 돈다. coding-tools 플러그인 `guard`에 `rules-pre-tool`로 있다가 옮겨 왔다.

부르는 꼴:

```
python3 plugins/agents/src/scripts/command_rules/main.py pre-tool              # 훅(표준 입력 = 훅 JSON)
python3 plugins/agents/src/scripts/command_rules/main.py config example|skeleton|check
```

## 훅 `pre-tool` (PreToolUse — Bash)

막으면 종료 2와 이유 한 줄(`[agents command-rules] 명령 규칙 <name>: …` — stderr, Claude 에게 돌아간다). **자기 오류로는 막지 않는다** — 입력이 깨졌거나 예상 밖 오류면 종료 0과 stderr 한 줄(`판정하지 못해 지나간다`). 인자는 받지 않는다 — 모르는 인자는 stderr 한 줄과 함께 버리고 판정한다. 판을 되돌려 훅 줄이 코드보다 새 판이 되면(모르는 하위 명령) 입구는 **훅 꼴 이름**(`…pre-tool`·`…post-tool`·`…stop`·`…start`)이면 종료 0 과 stderr 한 줄로 지나간다 — 종료 2 면 그 세션의 모든 Bash 가 막힌다. 그 밖 이름은 쓰는 법(종료 2). 되돌릴 때는 훅 줄과 코드의 판을 함께 맞춘다.

**모든 세션**(리드·긱·손 세션 — 플러그인이 켜진 곳이면)의 PreToolUse(Bash) 훅이다. 리드 훅·긱 울타리와 따로 돌고 스위치가 없다 — 규칙이 하나도 없으면 아무것도 하지 않는다. 판정 **종류는 코드**(deny·wrap·protect), **내용은 설정**이다(쓰는 프로젝트의 명령 이름·경로·표지는 코드에 없다).

### 내장 판정 `rm-bare-var` — 설정 없이 늘 건다

규칙: **지우기는 `"${VAR:?}"` 꼴이나 실제 경로로만 한다. 빈 변수 경로로 rm 하지 않는다.** 명령 자리(아래 "명령 풀기" — `sh -c`·`$( )`·되풀이 몸·함수 몸·`sudo` 뒤·ssh 너머 포함)의 바탕 이름이 `rm`인 명령의 대상(`-`로 시작하는 옵션 낱말은 뺀다, `--` 뒤는 모두 대상)에 **맨 변수** — `$X`·`${X}`·`${X:-…}`·`$1`·`$@`·`$*`처럼 비면 빈 글이 되는 참조 — 가 있으면 막는다(`[agents command-rules] 명령 규칙(내장) rm-bare-var: rm 대상 … 고친 꼴: rm -rf "${D:?}"`). 지나가는 것: `${X:?}`·`${X:?글}`, 실제 경로·`~/…`, 수·pid·종료 코드(`$$`·`$!`·`$?`·`$#`), xargs 가 붙일 인자·`$( )` 자리(변수가 아니다), `rmdir`·`git rm` 같은 다른 이름, 읽지 못한 명령. 규칙 파일·세팅과 상관없이 늘 걸고(설정의 규칙보다 먼저), 끄는 칸이 없다 — 고친 꼴이 늘 있다. 글에 `rm`과 `$`가 함께 없으면 명령 풀기를 부르지 않는다. 따옴표 안의 글자 `$`(`rm '$x'`)도 막는다(풀린 낱말만 보므로). 디스크에 있던 스크립트 파일 본문의 rm(`zsh run-lock.sh <이름> <명령>`의 잠금 스크립트 안 같은)은 보지 않는다 — 에이전트가 쓴 글이 아니다. 같은 명령에 직접 쓴 `sh -c`·heredoc·그 명령 안에서 만든 스크립트와 감싸는 스크립트의 인자 자리는 계속 본다. 판정은 `libs/cmdrules.py`의 `bare_rm`. 까닭: 빈 변수 rm 은 다른 자리를 지우고, Claude 도 확인 창을 띄워 세션이 멈춘다 — 모든 세션과 하위 에이전트의 Bash 가 지나는 이 한 자리에서 쓰는 순간 고칠 꼴을 알린다.

### 두 곳을 읽어 합친다

| 자리 | 꼴 | 누가 |
|---|---|---|
| 프로젝트 `<저장소 꼭대기>/.agents/guard/rules.json`(커밋 — 자리 이름의 `guard`는 tools `guard`에 있던 때의 역사적 이름이다. 이미 쓰는 저장소에 있어 그대로 둔다) | `{"rules": [규칙, …]}` | 저장소 꼭대기는 **세션이 시작한 자리**(Claude Code 가 훅 프로세스에 주는 `CLAUDE_PROJECT_DIR`)에서 위로 찾은 `.git`의 자리가 먼저(작업 경로면 그 작업 경로의 파일), 그 값이 없거나 거기 규칙 파일이 없으면 훅 입력의 `cwd`에서. 둘 다 저장소 밖이면 프로젝트 규칙 없음. 까닭: 훅 입력의 `cwd`는 세션을 따라가(`cd` 뒤 새 자리) 저장소 밖으로 `cd` 하면 규칙이 조용히 꺼졌다 — 시작한 자리는 세션이 못 바꾼다 |
| 기기 세팅 `agents.command-rules.rules`·`agents.command-rules.paths`(아래 "세팅") | `rules`: 규칙 배열, `paths`: `{이름: 경로}` | 세팅 파일 찾는 차례는 다른 칸과 같다(이 훅은 본 저장소를 git 을 부르지 않고 `.git` 파일로 찾는다). 자리는 프로젝트 규칙과 같게 시작한 자리가 먼저, 거기서 못 찾으면 `cwd` |

- **기기 세팅은 더하기만 한다.** 프로젝트 규칙이 먼저 걸리고, 기기 규칙은 뒤에 붙는다. 프로젝트 규칙과 **같은 이름**의 기기 규칙은 덮어쓰지 못하고 빠진다(알림). **예외 표지(`unless`)는 프로젝트 규칙에만** — 기기 규칙의 `unless`는 그 칸만 무시하고 예외 없이 건다(알림). 기기마다 다른 값은 프로젝트 규칙이 `@이름`으로 가리키고 기기 세팅 `paths`가 값을 준다 — `@이름`은 `paths`로만 풀고, 프로젝트가 글자로 적은 값은 기기가 바꾸지 못한다.
- **값이 없으면**(`@이름`이 `paths`에 없음): wrap 규칙은 **걸지 않고 알린다** — 감쌀 스크립트가 없는 기기에서 막으면 따를 길이 없어 그 기기의 모든 해당 명령이 멈춘다. protect 는 그 경로만 빼고 나머지 경로로 건다(남는 것이 없으면 걸지 않음), 알림. `$VAR` 경로는 그 환경 값이 없으면 명령 글의 `$VAR`·`${VAR}` 참조만 본다(알림 없음 — 보통의 꼴).
- **설정이 틀리면 막지 않는다.** 규칙 파일이 JSON 이 아니거나 `{"rules": […]}` 꼴이 아니면 그 파일 전체를, 꼴이 틀린 규칙은 그 규칙만 빼고 나머지를 건다(모르는 칸은 무시하고 건다). 세팅이 깨졌으면 기기 규칙만 빠진다. 훅은 stderr 한 줄(`명령 규칙 설정에 문제가 있어 그 부분은 걸지 않는다(config check): …`, 종료 0)과 **세션마다 한 번 에이전트에게 보이는 알림**(종료 0 의 PreToolUse JSON `hookSpecificOutput.additionalContext` — Claude 가 다음 요청에서 읽는다. 종료 0 의 stderr 는 Claude 에게 닿지 않는다. 같은 세션의 같은 문제 묶음은 다시 내지 않는다 — 표지는 임시 폴더 `studio-agents-command-rules-notices/<세션 id>.json`)로, `config check`는 `problems`(종료 1)로 짚는다. 막을 때(종료 2)는 막는 글만 낸다. 까닭: 이 훅은 모든 Bash 앞에서 돌아, 설정 하나가 틀렸다고 막으면 그 저장소의 세션 전부가 멈춘다. 규칙 하나만 빼면 나머지 지킴은 그대로다.
- **빠르기**: 규칙이 없으면(규칙 파일 없음·기기 세팅에 `rules` 없음, 그리고 글에 `rm`과 `$`가 함께 있지 않으면 — 있으면 내장 판정이 명령을 푼다) 파이썬 시작, 훅 입력 읽기, 위로 `.git` 찾기(stat 몇 번), 규칙 파일 자리 stat, 세팅 파일 읽기(있을 때)뿐이고 종료 0 — git 을 부르지 않고 명령 풀기(`shell.py`)를 불러오지도 않는다.

### 규칙 꼴

공통 칸: `name`(글, 유일 — 막는 글 머리 `명령 규칙 <name>:`), `message`(막을 때 보일 글), 종류 칸 하나(`deny`·`wrap`·`protect` 가운데 하나만).

| 종류 | 칸 | 판정 |
|---|---|---|
| `deny` | `deny.names`: 명령 이름(바탕 이름, `/` 없이)의 배열. `deny.args`(없으면 아무 인자나): 인자들을 빈칸 하나로 이은 글에 `re.search`할 파이썬 정규식. `remote`(기본 `false`): ssh 너머 명령도 볼지. `unless`(프로젝트 규칙만): `["KEY=VAL", …]` | **명령 자리**(앞머리 지정·감싸는 명령·`sh -c`·`$( )`·백틱·heredoc 셸 본문·`eval`·`find -exec`·셸 스크립트 본문·스크립트 뒤 인자를 걷고 푼 뒤의 머리)의 바탕 이름이 `names`에 있고 인자가 `args`에 맞으면 막는다. echo 인자·따옴표 안 글·셸에 넘기지 않은 heredoc 본문은 명령 자리가 아니다. `unless`의 하나가 그 명령이 보는 **셸 변수**(앞머리 `KEY=VAL`·`env KEY=VAL`·같은 셸의 앞선 `KEY=VAL;`·`export KEY=VAL`, 바깥 셸이 `sh -c`·파이프 셸에 물려준 것)에 같은 값으로 있으면 통과. 훅 프로세스의 환경 변수는 보지 않는다 |
| `wrap` | `wrap.kind`: 코드에 있는 종류 이름(지금 `pytest-wide`). `wrap.with`: 감쌀 스크립트(절대 경로·`~/…`·`$VAR/…`·`@이름`) | 그 종류의 명령이 `with` 스크립트의 인자로 돌지 않으면 막는다(그 스크립트는 안을 읽지 않는 믿는 스크립트로 푼다 — 스크립트 뒤 인자 자리마다 다시 푼 명령이 '감싼 것'). ssh 너머는 보지 않는다(그 기기 몫) |
| `protect` | `protect.paths`: 지킬 자리(절대 경로·`~/…`·`$VAR[/…]`·`@이름`)의 배열 | 그 아래를 **바꾸는** 명령을 막는다 — `rm`·`rmdir`·`unlink`·`mv`·`touch`·`mkdir`·`chmod`·`chown`·`chflags`·`truncate`·`tee`·`shred`·`trash`·`srm`, `cp`·`ln`·`install`·`rsync`·`ditto`의 대상, `>`·`>>` 덮어쓰기, `find -delete`·`-exec <바꾸는 명령>`(시작 자리가 그 아래거나, 시작 자리 아래의 그 자리(나 그 조상)를 이름·경로 거르개 `-name`·`-iname`·`-path`·`-ipath`·`-wholename`·`-regex`·`-iregex`가 고를 때 — 거르개가 없거나 부정 `!`·`-not`·갈래 `-o`·`-or`가 있으면 시작 자리 아래 모두, 다른 거르개는 판정하지 않는다. 시작 자리는 같은 셸의 변수(`D=…; find "$D"`)를 풀어 보고, 그래도 모르는 자리(`"$d"`·`$(…)`)는 다른 쓰기 대상처럼 판정하지 않는다), `sed -i`·`perl -i`, 앞 명령이 그 자리를 넘긴 `xargs <바꾸는 명령>`, 그 자리 글(또는 `$VAR` 경로의 이름 — `os.environ["VAR"]`)과 지우기 낱말(remove·rmtree·unlink …)이 함께 든 인터프리터 코드(`python -c`·heredoc). 읽기는 둔다. 경로는 실제 경로로 맞대고(`/tmp`↔`/private/tmp` 같은 링크 꼴), 같은 셸에서 지정한 변수(`B=…; rm $B/x`)·`cd` 뒤 상대 경로·글롭(`/tmp/x-*`)도 본다. `$VAR` 경로는 명령 글의 `$VAR`·`${VAR}` 참조를 늘 막고, 그 환경 값이 있으면 그 자리도 지킨다. ssh 너머도 본다 |

wrap 종류 `pytest-wide`: 명령 자리의 `pytest`·`py.test`·`python… -m pytest`(경로의 파이썬·`uv|poetry|pipenv|pdm|hatch|rye run` 뒤 포함)가 감싸지 않았고 ① **좁히지 않았으면**(대상 없음·파일 전체·폴더, `-n` 2 이상 — 좁힌 것은 `-k <식>`이 있거나 대상이 모두 `<파일>::<이름>`, 조회 `--version`·`--help`·`--collect-only` 등) 막고, ② 좁혔어도 **병렬**(뒤로 띄운 pytest 가 둘 이상이거나 되풀이 `for|while|until|select` 안에서 뒤로 띄움, `xargs -P <1 아님>`)이면 막는다.

**읽지 못한 명령**(따옴표 짝이 안 맞음·너무 깊음 — 셸도 돌리지 못한다)은 글 전체에 deny 의 이름(과 `args`)이나 protect 의 경로·`$VAR`, wrap(`pytest-wide`)의 `pytest`·`py.test`·`-m pytest` 낱말(감쌀 스크립트 이름이 글에 없을 때)이 보이면 막고(고쳐 다시 쓰게), 아니면 둔다. `$'…'`(ANSI-C 따옴표)는 읽는다.

### 예 — 규칙 셋(Gradle 데몬 끄기·orca 메시지·단위 잠금)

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
   "message": "잠금 칸은 손대지 않는다 — 죽은 칸은 잠금 스크립트가 스스로 치운다."}
]}
```

- `orca-message`의 `args`는 묶음 낱말(`terminal`·`orchestration`) 뒤 옵션들(값이 붙을 수 있다 — 값이 메시지 낱말이면 그것이 하위 명령)을 건너 첫 하위 명령이 `send`(·`dispatch`)인지 본다: `orca terminal --terminal t send`·`orca --json terminal send`는 막고 `orca terminal read --terminal send`는 둔다. ssh 너머(`remote` 없음 = false)와 `ORCA_KEYS=1 orca …`는 통과.
- Gradle 둘은 `remote: true` — `ssh machine-b './gradlew --stop'`도 막는다. 글 전체 grep 과 달리 `echo './gradlew --stop'`·커밋 글은 막지 않는다.

기기 세팅(`<본 저장소>/.claude/studio.local.json`):

```json
{"agents": {"command-rules": {"paths": {"lock_script": "~/tools/run-lock.sh"}}}}
```

`paths.lock_script`이 없는 기기는 `unit-lock-pytest`를 걸지 않고 알린다(나머지 넷은 그대로 — 알림은 stderr 와 세션마다 한 번의 추가 맥락). 기기가 더 막고 싶은 것은 같은 꼴의 규칙을 `agents.command-rules.rules`에 더한다(`unless`는 쓸 수 없다).

### 명령 풀기 (`libs/shell.py`의 wide)

긱 울타리와 같은 풀이에 몇 가지를 더 편다(`parse(…, wide=True)` — 긱 울타리는 쓰지 않는다): 믿지 않는 스크립트의 뒤 인자도 자리마다 명령으로(`sh <감싸는 스크립트> <이름> <명령>` — 믿는 스크립트나 ssh 로 시작하는 자리에서 멈춘다). **훑기는 한 층만**: 훑어 나온 자리는 다시 훑지 않고(같은 셸로 다시 푸는 `eval`·`source` 자리에서도 되살아나지 않는다), 그 자리의 경로 꼴 낱말은 그 훑기에서 처음 만난 **실행 권한 있는 셸 스크립트**(셸 shebang) 파일 하나만 본문을 읽는다(`<감싸개> n ./x.sh`도 `<감싸개> n sh x.sh`처럼 본다 — 실행 권한 없는 인자 파일 `scripts/x.sh`·`a/`는 읽지 않는다, 바이너리·셸 아닌 shebang 은 몫을 쓰지 않고 다음 후보로 넘긴다(`./w.sh ./tool 10 ./x.sh`의 `x.sh`를 읽는다), 셸 머리로 준 `sh x.sh`는 늘 읽는다, 믿는 스크립트의 훑기는 그대로) — 옛 풀이는 `/` 든 인자 n 개에 2^n 이었다(시험은 시간 대신 풀이 호출 수가 낱말 수에 선형인지 잰다). 경로 꼴 `ssh`(`/usr/bin/ssh`)는 스크립트가 아니라 ssh 다. `셸 <스크립트> <인자…>`는 `[스크립트]+인자` 명령도 하나 더 낸다(deny 가 머리를 본다). 스크립트 본문을 읽지 못하면 명령 전체를 읽지 못함으로 올리지 않고 그 명령만 모름으로 둔다. 같은 pytest 를 본 명령과 훑기 양쪽에서 보면 한 번만 센다(`spot`). 그리고 같은 명령 안 heredoc 으로 만든 파일(`cat > f <<E`·`tee f <<E`)을 뒤에서 돌리면 그 본문, 파이프로 셸에 넘긴 heredoc 본문(`cat <<E | sh`·`bash -s`·`zsh -`·`/dev/stdin`), 환경을 다시 정해도 믿는 스크립트는 믿고 셸 안도 본다(정직 신호 — 긱 울타리의 '바꿔치기' 걱정은 여기 몫이 아니다). ssh 너머는 이 모듈이 원격 명령 글(옵션·호스트 뒤)을 다시 풀어 `remote`로 단다. 명령마다 셸 변수(`vars`)·뒤로 띄움(`bg`)·첫 낱말(`lead`)·`xargs -P`·감싼 믿는 스크립트(`wrapped_by`)를 싣는다.

못 보는 것(받아들인 틈): 훑기 자리의 둘째 뒤 실행 파일·실행 권한 없이 셸로 돌리는 인자 파일(한 층 훑기의 값), `$((cd x; ls))`처럼 둘째 `(`의 짝이 끝 `)` 바로 앞인 서브셸(셸도 산술로 읽는다), 인터프리터 스크립트 파일 안의 명령(`python3 run.py`), `python -c 'pytest.main()'`, GNU `parallel`, 변수로 만든 명령 이름(`$P tests/`), 셸 함수·alias, 판정과 실행 사이에 바뀌는 스크립트 파일. 스크립트 뒤 인자를 자리마다 명령으로 보는 것은 막는 쪽으로 넘친다(`./x.sh echo orca terminal send`도 막는다).

## 세팅 (`libs/settings.py`, `commands/config.py`)

스튜디오 세팅 파일(쓰는 프로젝트의 `<본 저장소>/.claude/studio.local.json`)의 `agents.command-rules` 칸 하나만 읽는다(`config check`가 옛 칸이 남았는지 보는 것만 예외) — 쓰지 않는다. 찾는 차례는 스튜디오 패키지들과 같은 약속(`STUDIO_SETTINGS`(준 경로에 파일이 없으면 기기 몫 없음, 다른 자리는 안 봄) → 자리가 든 git 저장소의 본 저장소 자리(`--git-common-dir`의 부모) `.claude/studio.local.json`)을 이 패키지 안에 따로 둔다 — 훅이 모든 Bash 앞에서 돌아 git 을 부르지 않고 `.git` 파일로 본 저장소를 찾고, 못 찾아도 멈추지 않는다(기기 몫 없음 — 프로젝트 규칙만 건다).

```json
{"agents": {"command-rules": {"paths": {"lock_script": "~/<홈 기준 경로>/run-lock.sh"},
                              "rules": [{"name": "<기기에서 더 막을 규칙>", "deny": {"names": ["<명령 이름>"]}, "message": "<막을 때 보일 글>"}]}}}
```

| 열쇠 | 뜻 | 없음·틀린 값 |
|---|---|---|
| `rules` | 이 기기에서 더 거는 명령 규칙의 배열(위 "규칙 꼴" — 프로젝트 규칙을 끄거나 덮지 못하고 `unless`는 무시) | 기기 규칙 없음(배열이 아니면 알림) |
| `paths` | 명령 규칙이 `@이름`으로 가리키는 기기 값 `{이름: 경로}`(절대·`~/…`·`$VAR/…`) | 그 `@이름`을 쓰는 wrap 규칙은 걸지 않고, protect 는 그 경로만 빼고 건다(알림) |

**옛 칸**: 명령 규칙이 tools `guard`에 있던 때의 칸 `tools.guard.rules`·`paths`와, 그 칸을 통째로 옮긴 `coding-tools.guard.rules`·`paths`. 0.9.0 한 판만 읽었고 0.9.1 에 걷었다 — 훅은 읽지도 알리지도 않는다. `config check`만 옛 칸에 그 둘이 남았는지 보아 칸마다 "옛 칸이라 읽지 않는다 — `agents.command-rules`로 옮긴다"를 `problems`에 넣는다(종료 1, 값은 쓰지 않는다). 옛 칸의 다른 값(리드 훅 스위치·믿는 스크립트)은 coding-tools 몫이라 보지 않는다.

- `config example` — 이 칸의 예시(꼭대기부터).
- `config skeleton` — 이 칸의 빈 뼈대 `{"agents": {"command-rules": {}}}`(세팅 파일을 읽지 않는다).
- `config check` — 지금 자리에서 프로젝트 규칙 파일과 기기 몫을 합친 결과 `{"file","section","source","project_file","ok","active":[{"name","kind","source"}],"problems"}`(`source`는 기기 몫을 읽은 칸 — `agents.command-rules`·`null`). 문제(꼴이 틀려 뺀 규칙·무시한 칸·값이 없는 `@이름`·옛 칸에 남은 `rules`·`paths`)가 있으면 종료 1, 없으면 0. 세팅 파일·칸이 없어도 멈추지 않는다.

조절 값(`.env.*`)은 없다 — 기다림이 없고, 남은 숫자(ssh 너머를 푸는 깊이 `MAX_REMOTE`)는 환경과 무관한 판정이라 코드에 둔다.

## 셸 풀이 사본

`libs/shell.py`는 coding-tools `guard`의 `src/scripts/guard/libs/shell.py`(긱 울타리가 쓰는 정본)와 **바이트까지 같은 사본**이다 — 플러그인 사이에는 코드를 나눠 쓰지 않으므로(경계 10) 복사해 두고, 루트 구조 검사(`.agents/tools/structure.py`의 `COPIES`)가 두 파일이 같은지 본다. 고칠 때는 두 자리를 함께 고친다(한쪽만 고치면 구조 검사가 실패한다). 이 패키지는 `parse(…, wide=True)`만 쓴다.

## 시험

`test/scripts/command_rules/test_command_rules.py` — 예시 규칙(example-repo 저장소의 Bash 앞 훅 셋을 옮긴 것)으로 판정 종류마다, 훅 전체(임시 저장소·임시 세팅 파일), 옛 칸을 읽지 않고 `config check`만 짚음(`OldKeyTest`), 이 README 의 예(`ReadmeExampleTest`), 코드에 프로젝트 낱말이 없음(`SourceTest`).
