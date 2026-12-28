이 패키지는 `coding-job`가 부르고 긱·리드의 훅으로 걸리는 안쪽 부품이다. 에이전트가 직접 부르지 않는다.

# guard — 울타리 (C5)

하면 안 되는 것을 훅으로 막는다. 흐름(`coding-job`)을 부르지도 import하지도 않고, 규칙은 **`--rules <coding-job.json>`으로 받은 파일만** 읽는다(정본은 플러그인 `src/rules/coding-job.json` — 단계 이름·차례·누가·관문·막는 git 명령·지적 줄 꼴). 그래서 규칙을 고치면 훅과 흐름이 함께 바뀐다.

부르는 꼴:

```
python3 plugins/coding-tools/src/scripts/guard/main.py <명령> …
```

## 역할 가리기

훅은 작업 경로와 브랜치로 역할을 가린다. **긱 작업 경로**는 브랜치가 `gig/<리드>/<흐름>`이고 작업 경로 이름이 `<…>-gig-<흐름>`인 git 꼭대기다(둘 다 맞을 때만 — `flowrules.gig_of`, `turns`·`probe`·`can`이 쓰는 경로 판정). **이 세션이 긱인가**는 그와 따로 한 자리(`flowrules.session_gig`)에서 가린다:

| 역할 | 조건 |
|---|---|
| 긱(작업·리뷰) | **띄울 때의 표지** — 흐름이 긱 훅 줄(`pre-tool`·`stop`)에 박은 `--gig-worktree <긱 작업 경로>`. 그 자리가 지금도 긱 작업 경로 꼭대기면 그 긱이고, 훅 입력의 `cwd`는 상대 경로·기준 자리를 푸는 데만 쓴다(cwd 가 작업 경로 밖·안쪽 저장소·하위 작업 트리여도 울타리 그대로). 표지를 확인하지 못하면(작업 경로가 없음·가지가 `gig/…`가 아님·꼭대기가 아님) 도구 앞 훅은 **다 막는다**(모르면 막는다), 턴 끝 훅은 받고 stderr 한 줄(붙잡으면 도구가 다 막힌 긱이 턴을 끝내지 못해 되풀이한다). 표지가 없는 훅 줄(표지 전에 띄운 긱)은 세션이 시작한 자리(Claude Code 가 훅 프로세스에 주는 `CLAUDE_PROJECT_DIR`)가 긱 작업 경로면 그 긱, 그다음 `cwd`. 작업 긱·리뷰 긱은 같은 작업 경로에서 돌므로 훅 줄의 `--role work|review`로 가린다(흐름이 긱 설정에 적는다) |
| 리드 | 긱 세션이 아닌 것 — 시작한 자리도 `cwd`도 긱 작업 경로가 아닐 때(긱도 리드 홈이라 리드 훅이 긱 세션에서 돈다 — 긱의 cwd 가 리드 작업 경로·안쪽 저장소여도 시작한 자리로 긱임을 안다). `lead-stop`은 git 작업 경로에서, `lead-pre-tool`은 모든 자리에서(판정은 명령이 향한 저장소로) |

그 밖(git 밖, 맞지 않는 브랜치)에서는 아무것도 하지 않는다(종료 0).

**왜 cwd 가 아닌가**: 훅 입력의 `cwd`는 세션을 따라간다(공식 hooks 문서 — `cd` 뒤 새 자리, 작업 트리에 들어가면 그 꼭대기). 작업 폴더 밖으로의 `cd`는 시작 자리로 되돌려지지만, 작업 경로 **안**에 `git init` 한 폴더나 하위 작업 트리로 `cd` 하면 되돌려지지 않고 꼭대기·가지가 바뀐다 — 옛 판정(cwd 로 `gig_of`)은 그다음 호출부터 울타리를 통째로 껐다(시험 `GigAnchorTest`). 표지는 띄울 때 `--settings`로 얹은 훅 줄에 있어 세션이 못 바꾼다(환경 변수는 세션이 명령 안에서 다시 정할 수 있어 쓰지 않는다). **이미 떠 있는 긱**은 옛 훅 줄(표지 없음)로 돈다 — 시작한 자리·cwd 판정이고, `coding-job pause`·`resume`(또는 `reauth`·`move`)으로 다시 띄우면 표지가 실린다.

## 훅 넷 (표준 입력 = 훅 JSON)

긱 훅 둘(`pre-tool`·`stop`), 리드 훅 둘(`lead-stop`·`lead-pre-tool`). 모든 세션의 명령 규칙 훅은 agents 플러그인 `command_rules`로 옮겼다(아래 "명령 규칙").
막으면 종료 2와 이유 한 줄(`[coding-tools guard] …`). **자기 오류로는 막지 않는다** — 입력이 깨졌거나 규칙 파일을 못 읽거나 예상 밖 오류면 종료 0과 stderr 한 줄(`판정하지 못해 지나간다`).

**리드 훅 둘(`lead-stop`·`lead-pre-tool`)은 기본 꺼짐이다.** 시작하자마자 훅 입력의 `cwd`(없으면 지금 자리)로 세팅 파일을 찾아 `coding-tools.guard`의 `lead_stop`·`lead_pre_tool`을 보고, `true`가 아니면 아무것도 하지 않고 종료 0. 세팅을 읽지 못하면(깨진 JSON·꼴이 틀림) 꺼짐으로 보고 stderr 한 줄(`세팅을 읽지 못해 리드 훅을 꺼짐으로 지나간다`). 긱 훅 둘(`pre-tool`·`stop`)은 세팅과 무관하게 늘 판정한다. 아래 "세팅".

### `pre-tool --role work|review --rules <파일> [--gig-worktree <긱 작업 경로>] [--trusted <상대 경로>]…` (PreToolUse — Bash·Edit·Write·MultiEdit·NotebookEdit·AskUserQuestion·Agent·Task)

| 대상 | 작업 긱 | 리뷰 긱 |
|---|---|---|
| 쓰기 — Edit류와 셸 쓰기 대상(한 판정 `path_problem`) | 자기 작업 경로 안만. 그 안이라도 `requirements.md`(리드 것)·`plan-review.md`(리뷰 긱 것)·`.git/` 은 안 됨. 같은 저장소의 다른 작업 경로(리드·다른 긱)·홈(`CLAUDE_CONFIG_DIR`)은 안 됨(임시 폴더 안에 있어도). 시스템 임시 폴더(`/tmp`·`/var/folders`·`$TMPDIR`)는 됨. `/dev/null` 같은 장치는 됨 | `<흐름 폴더>/plan-review.md` 하나만 |
| 셸 쓰기 대상 | 리다이렉트(`>`·`>>`·`>|`·`&>`·`>&파일`), `tee`, `cp`·`mv`(옮기는 쪽도)·`ln`·`install`(`-t` 포함)·`rsync`·`scp`, `rm`·`rmdir`·`unlink`·`touch`·`mkdir`·`truncate`·`shred`·`chmod`·`chown`, `sed -i`·`perl -i`, `dd of=`, `curl -o`·`wget -O|-P`, `tar -x`(`-C`)·`unzip -d`, `find … -delete`, `git clone`·`git init`의 대상. 상대 경로·`~`·`$HOME`·`$TMPDIR`·`$PWD`·`..`·글롭(첫 글롭 앞 폴더)을 풀어, `cd`·`pushd`·`popd`·`( … )`·`env -C`로 옮긴 기준 자리에서 판정. **풀 수 없는 대상**(다른 변수·명령 치환·xargs 로 넘긴 인자·모르는 기준 자리·원격 `host:`)은 막는다 | 위 쓰기 명령 자체(rm·mv·cp·touch·mkdir·ln·chmod…·`sed -i`·`perl -i`)를 막음, `>`·`tee` 등은 `plan-review.md`만, `git add` 다른 파일·`-A` |
| git | `coding-job.json`의 `git_blocked`(push·merge·pull·rebase·reset --hard/--keep/--merge·branch 지우기·옮기기·checkout·switch·worktree(list 빼고)·update-ref·filter-branch·am·cherry-pick·revert·`stash`(읽기 `list`·`show` 빼고 — 인자 없는 `git stash`·push·save·pop·apply·drop·clear·branch 모두. stash 스택은 모든 작업 경로가 같이 쓰는 자리라 다른 세션 것과 섞인다. 까닭 글에 "스테이징을 풀려면 `git restore --staged <파일>`" — 그것은 열려 있다), 강제 삭제(아래 "강제 삭제" — 리드와 같은 판정), 자기 작업 경로에서 HEAD 를 바꾸는 `git symbolic-ref <이름> <ref>`·`-d`(읽는 꼴 `symbolic-ref [-q] [--short] HEAD`는 됨 — 가지를 벗어나지 않게), `-c alias.*`, 풀 수 없는 하위 명령. 읽기 아닌 git이 `-C`·`--git-dir`·`--work-tree`·`GIT_DIR`·`cd`로 자기 작업 경로·임시 폴더 밖을 가리키면 막음(못 풀면 막음). 읽기(`log`·`status`·`diff`·`show`…)는 어디든 됨 | 같음 |
| 커밋 | 아래 "커밋 판정"(자기 작업 경로를 향한 커밋만 — 임시 폴더 저장소의 커밋은 사슬과 무관) | 단계 `plan-review` 하나만, 작업 경로의 변경이 `plan-review.md` 하나뿐일 때만. 곁 단계 `ask`는 인덱스에 올린 것이 `asks.md` 하나뿐이고 커밋이 더 싣지 않으면(`-a`·`-i`·`-o`·`-p`·경로 없음) 작업 경로에 남은 다른 파일(작업 긱이 남긴 추적 안 된 파일 등 — 이 커밋에 실리지 않는다)로 막지 않는다 — 막히면 리드에게 닿을 길이 없어 멈춤 훅과 서로 막았다 |
| AskUserQuestion | 막음(리드에게 SendMessage로) | 막음 |

(AskUserQuestion: 긱이 아닌 세션 모두는 agents 플러그인의 질문 창 막기 훅이 막는다 — 긱도 리드 홈이라 그 훅이 함께 걸리지만, 긱의 묻는 길(asks.md)은 여기서 알린다.)
| 하위 에이전트(Agent·Task) | 역할 표(규칙 `subagents.roles` — `reviewer`=opus, `runner`=sonnet, `finder`=sonnet)로만: `subagent_type`이 표에 없거나 `model`이 표의 값과 다르면(앞뒤 빈칸·대소문자 무시 — 빈 값·fable·전체 이름 `claude-opus-…`도 다름) 막고 막는 글에 표를 싣는다. 역할은 긱을 띄울 때 `claude --agents`로 실린다(coding-job). 모든 세션의 공통 판정(빈 model·fable — 세팅 `agents.command-rules.allow_fable`로 허락)은 agents `command-rules`의 내장 판정 `subagent-model`이 정본이라 여기서 다시 하지 않는다 — 긱은 세팅을 읽지 않아 그 칸이 긱에는 먹지 않는다 | 같음 |

명령 글 읽기(`libs/shell.py`, 최선을 다한 읽기, OS 경계가 아님): heredoc 본문은 명령에서 떼어 그 명령의 표준 입력으로 붙이고(따옴표 없는 본문의 `$( )`는 명령으로 다시 푼다), 따옴표 밖 줄바꿈·`;`·`&&`·`||`·`|`·`&`·`( )`로 나누고(따옴표 안 글자는 구분자가 아님, 따옴표 밖 `#` 뒤는 주석, `2>` 의 파일 번호는 걷음), `$( )`·`` ` ` ``·프로세스 치환 `<( )`·`>( )` 안을 다시 푼다(`$'…'` ANSI-C 따옴표는 글로 읽고, `$(( ))`와 명령 자리의 맨 산술 `(( ))`·`for (( ))`·`if (( ))` 안의 `<<`는 heredoc 이 아니고 리다이렉트도 아니다(heredoc 떼기가 건넌 산술 안의 `<`·`>`를 가려 낱말 나누기가 같은 판정을 따른다 — 뒤 heredoc 셸 본문을 산술이 가져가지 않는다, `$( )` 안 heredoc 은 안쪽 풀이가 뗀다) — 셸과 같게 둘째 `(`의 짝이 끝 `)` 바로 앞일 때만 산술이고, 아니면(`$((rm x); :)`) 서브셸 치환·겹친 서브셸로 안을 명령으로 푼다, `$( )` 안 `case`는 명령 자리 낱말만 갈래로 센다 — 낱말 처음의 `{`(함수 본문 `f() { case …`) 뒤도 명령 자리). 앞머리 `VAR=값`·`env`(`-u`·`-C`·`-S`)·`command`·`exec`·`nohup`·`time`·`builtin`·`sudo`·`nice`·`timeout`·`stdbuf`·`xargs`·`caffeinate`·zsh `noglob`·`nocorrect`·`repeat N`·`script [옵션] <파일>`(리눅스 `-c <글>`은 그 글을 푼다)와 `if`·`then`·`{` 같은 낱말은 건너뛴다. 안을 다시 푸는 것: `sh|bash|zsh [옵션] -c '<글>'`(`--norc`·`-o pipefail`·묶음 `-euo pipefail` 같은 옵션 뒤도 — 묶음 안 `o`·`O`는 값 하나를 받는다), 셸 스크립트 파일(`sh <파일>`·`source`·`.`·셸 shebang 실행 파일), 셸의 heredoc·here-string 표준 입력, `eval`, `find … -exec <명령> ;|+`. 셸이 파이프로 받은 표준 입력(`… | sh`)은 볼 수 없어 막는다. `python|node|ruby|perl -c|-e` 코드와 그 heredoc 표준 입력 안에 프로세스를 띄우는 길(`subprocess`·`os.system`·`child_process`·`system(`…)과 `git`, 막힌 하위 명령(또는 `commit`)이 함께 있으면 막는다(글로 `git commit`을 파일에 적기만 하는 코드는 지나간다). 따옴표 짝이 안 맞거나 너무 깊게 감싸 못 읽은 글은 막는다.

#### 믿는 스크립트 (`--trusted`, 작업 긱만)

프로젝트가 "반드시 이 스크립트로 감싸 돌린다"고 정한 스크립트(예: 출력을 로그로 돌리는 `quiet-run.sh`, 단위 잠금 스크립트)는 안에서 변수로 쓰기 대상을 만들어(`ROOT=$(git rev-parse --show-toplevel)`, `"$@" > "$LOG"`) 위 판정이 풀지 못해 막는다. 그런 스크립트를 훅 인자 `--trusted <저장소 꼭대기 기준 상대 경로>`(여럿이면 되풀이)로 받는다 — 흐름이 프로젝트 설정 `gig.trusted_scripts`를 읽어 작업 긱의 `pre-tool` 훅 줄에 넣는다(guard는 설정 파일을 모른다). 리뷰 긱에는 넘기지 않고, `--role review`로 받아도 쓰지 않는다(지금 규칙 그대로). 목록이 없으면 지금 동작 그대로(못 풀면 막음).

- **받는 낱말**: 상대 경로만. 절대 경로·`..` 조각·빈 글은 버린다(흐름은 설정을 읽을 때 거절한다).
- **믿는 파일**(실제 경로로 견줌): 리드 작업 경로의 `<리드 작업 경로>/<상대 경로>`(긱이 쓸 수 없는 자리), 그리고 긱 작업 경로의 `<긱 작업 경로>/<상대 경로>` — 이것은 링크로 다른 데를 가리키지 않고 **리드 작업 경로의 같은 파일과 내용이 같을 때만**. 이름만 같은 다른 자리의 파일(긱이 만든 사본·임시 폴더의 사본)과 바뀐 사본은 믿지 않는다(보통 스크립트처럼 내용을 읽어 판정 — 대개 막힌다). 리드 쪽이 앞서 바뀌어 긱의 사본과 다르면 그 긱에서는 믿지 않는다.
- **지문**(`--trusted <상대 경로>#sha256=<hex>`): 흐름이 열 때·다시 띄울 때 리드 작업 경로의 그 파일 지문을 맨 경로 낱말과 함께 싣는다. 지문이 있으면 그것 하나로 본다 — 긱 작업 경로의 사본(링크 아님)·리드 작업 경로의 파일(이 기기에 있으면)은 지문이 같을 때만 믿는다(리드 작업 경로가 없는 다른 기기의 긱도 같은 길). 지문 낱말만 있고 맨 경로 낱말이 없으면 믿지 않는다. 지문이 없으면(지문 전에 연 흐름) 위의 옛 판정 — 다른 기기라 맞대 볼 수 없거나 사본 지문이 다르면 막힌 까닭에 `coding-job pause`·`resume`으로 다시 띄우라는 글을 붙인다.
- **판정**: 명령이 믿는 파일을 실행하면(`sh|bash|zsh [옵션] <파일> …`, `source`·`.`, 경로로 직접 실행) 그 내용은 읽지 않는다. 대신 **스크립트 뒤 인자들을 감싼 명령으로 보고, 인자 자리마다 거기서 시작하는 명령으로 다시 푼다** — `quiet-run.sh 이름 git push`의 `git push`, `quiet-run.sh 이름 sh -c '…'`의 안쪽까지. 첫 인자가 이름표인 꼴을 모르고도 놓치지 않게 보수적으로 본다(그래서 이름표가 `rm`·`mv` 같은 쓰기 명령 이름이면 뒤 인자를 그 대상으로 보고 판정한다). 바깥 명령의 리다이렉트(`> 밖`)도 그대로 본다. 믿는 것은 스크립트 자신의 쓰기뿐이다.
- **스크립트 지키기**: 믿는 자리(긱 쪽·리드 쪽)를 고치는 쓰기 — Edit·Write·MultiEdit와 셸 쓰기 대상(`>`·`sed -i`·`cp`·`mv`·`rm`·`chmod`…) — 는 막는다("믿는 스크립트는 고치지 않는다"). 흐름은 금지 목록에도 `Edit(/<긱 작업 경로>/<상대 경로>)`를 더한다.

#### 기기 자리의 믿는 스크립트 (세팅 `coding-tools.guard.trusted_scripts`, 작업 긱만)

저장소 밖, 기기마다 자리가 다른 스크립트(예: 단위 잠금 `/home/<사용자>/…/run-lock.sh`)는 프로젝트 설정(커밋)에 둘 수 없다 — 아래 "세팅"의 `trusted_scripts`(절대 경로의 배열)에 둔다. 저장소 안 스크립트는 프로젝트 설정 `gig.trusted_scripts`(상대 경로), 기기 자리 스크립트는 세팅 파일이다.

- **누가 읽나**: 작업 긱의 `pre-tool` 훅이 **실행 때마다 자기 칸을 읽는다**(훅 입력의 `cwd`로 세팅 파일을 찾는다 — 리드 훅과 같은 찾는 차례). 흐름은 넘기지 않는다(패키지는 자기 칸만 읽는다). 그래서 리드가 세팅을 고치면 떠 있는 긱에도 다음 판정부터 닿는다. 흐름은 첫 지시에 알릴 목록만 `trusted-scripts` 명령으로 묻는다.
- **받는 낱말**: 절대 경로나 `~/…`(이 기기의 홈 `HOME`으로 푼다 — 여러 기기에 물려줄 세팅은 이 꼴로, 기기별 칸은 없다. `~이름/…`·맨 `~`는 받지 않는다). 풀린 실제 경로(링크를 푼 것)가 같은 저장소의 작업 경로(긱·리드·다른 긱) 안이거나 시스템 임시 폴더 안이면 거절한다 — 긱이 쓸 수 있는 자리의 파일을 믿으면 바꿔치기가 된다. 그 밖의 자리는 긱이 어차피 쓸 수 없으므로(작업 경로 밖 쓰기 막음) 내용 해시는 두지 않는다. 낱말 하나가 틀려도 나머지 낱말·다른 판정은 그대로다.
- **믿는 조건**: 명령이 실행하는 파일의 실제 경로가 목록의 실제 경로와 같을 때. 판정(감싼 명령은 그대로 봄, 감싼 `git push`는 막힘)과 스크립트 지키기("믿는 스크립트는 고치지 않는다")는 저장소 안 믿는 스크립트와 같다. 리뷰 긱은 읽지도 쓰지도 않는다.
- **모르면 안 믿는다**: 세팅이 없거나 읽지 못하거나(깨진 JSON) 칸이 배열이 아니면 기기 자리 스크립트는 하나도 믿지 않고 stderr 한 줄을 남긴 채 판정을 이어 간다(막는 쪽). 리드 훅의 "읽지 못하면 꺼짐(열림 실패)"과 반대다.

#### 환경을 다시 정한 명령 (`libs/shell.py` — 긱·리드 훅이 같은 읽기)

훅은 `~`·`$HOME`을 훅 프로세스의 `HOME`으로 풀지만, 명령 글 안에서 환경을 다시 정하면 셸은 그 값으로 `~`·시작 파일(zsh `$ZDOTDIR`·`$HOME/.zshenv`, bash `$BASH_ENV`, sh `$ENV`)·명령 찾기(`PATH`)를 한다 — `HOME=/tmp/x zsh ~/…/run-lock.sh …`는 훅에게 믿는 잠금 스크립트로 보이지만 실제로는 긱이 임시 폴더에 만든 가짜가 돈다(안을 읽지 않으니 그대로 지나갔다). 그래서:

- **모으는 것**: 접두나 홀로 쓴 `VAR=값`·`VAR+=값`, `env VAR=값`·`env -i`·`env -u VAR`, `export`·`declare`·`typeset`·`local`·`readonly`·`unset`·`read`, `printf -v`. 한 셸 안에서 모으고(`eval`·`source`는 같은 셸, `sh -c`·셸 스크립트·`$( )`·믿는 스크립트의 인자는 새 셸 — 물려받기만 하고 바깥으로 올리지 않는다), **그 셸의 글 전체**에 건다(뒤에서 다시 정해도·`for` 되풀이여도 같게 — 있으면 처음부터 다시 읽는다).
- **판정**: 무엇이든 다시 정했으면 믿는 스크립트로 보지 않고 막는다(안을 보지 않는 스크립트의 동작을 환경이 바꾼다 — 예: 잠금 자리를 정하는 변수. 어느 변수가 무엇을 바꾸는지 플러그인은 모른다). `HOME`·`PATH`(zsh `path`)·`ZDOTDIR`·`BASH_ENV`·`ENV`면 믿는 스크립트가 아니어도 셸 실행(`sh|bash|zsh …`·경로로 실행하는 파일·`source`·`.`)을 막는다. 까닭 글: "환경(HOME)을 다시 정한 명령은 믿는 스크립트(잠금)로 감싼 것으로 보지 않는다 — …".
- **풀이**: `HOME`이면 `~`·`~/…`·`$HOME`·`${HOME}`·인자 없는 `cd`, `TMPDIR`·`PWD`면 그 변수, `CDPATH`면 상대 `cd`를 풀지 않는다(풀 수 없음 — 쓰기 대상이면 막고, 리드 훅의 강제 삭제 판정도 대상을 풀 수 없어 막는다).
- **그대로 지나가는 것**: 환경을 바꾸지 않은 감싼 꼴(`zsh ~/…/run-lock.sh <주제> <명령>`·`$HOME/…`·절대 경로), 감싼 명령 쪽의 환경(`<잠금> <주제> env FOO=1 <명령>` — 새 프로세스), 셸이 아닌 명령의 접두(`FOO=1 python3 -m unittest`).

#### 흐름이 건 리베이스 (작업 긱만)

리베이스는 리드만 시작한다(`git_blocked`의 `rebase`). 다만 흐름(`coding-job rebase`·`merge`)이 시작한 리베이스가 부딪히면 긱이 이어서 푼다. 그때만 여는 것:

- **조건**: 긱 작업 경로에 리베이스가 진행 중이고(`rebase-merge`·`rebase-apply`), 리베이스하는 브랜치가 긱 브랜치이고, **표지** `<긱 작업 경로의 git 자리>/<rebase_marker>`(`tools-rebase.json` — 흐름이 부딪힌 리베이스를 넘길 때 쓴다)의 `onto`가 진행 중인 리베이스의 `onto`와 같을 때(`flowrules.flow_rebase`). 표지 자리는 리드 작업 경로의 `.git` 안이라 긱이 쓰지 못한다(작업 경로 밖·`.git` 쓰기 막음). 표지 없이 진행 중인 리베이스·표지가 다른 리베이스의 것·진행 중이 아님이면 예외가 없다.
- **여는 git**: `git rebase --continue`·`git rebase --abort`(정확히 그 한 인자), `git checkout --ours|--theirs -- <파일>…`(`--`가 꼭 있고 그 뒤에 옵션이 없을 때). `git add`·`status`·`diff`·`restore --source … -- <파일>`은 원래 막히지 않는다. 다른 작업 경로를 가리키는 `-C`·`cd`는 그대로 막는다(기준 자리 판정은 예외 뒤에도 돈다).
- **그대로 막는 것**: `git rebase --skip`(커밋이 사라진다), 새 리베이스(`git rebase <브랜치>`·`-i`), 브랜치 옮기는 `checkout`·`switch`, 그 밖 `git_blocked`. 리뷰 긱에는 예외가 없다.
- **리베이스 중 커밋**: `--continue`가 다시 쓰는 커밋은 `git commit`이 아니라 판정하지 않는다(원래 커밋 제목이 그대로 옮겨진다). 끝난 뒤의 기록 커밋 `<흐름> rebase: …`는 곁 단계 — 관문 `rebase-done`: 표지가 있고, 리베이스가 끝났고(진행 중 아님), 표지의 `onto`가 HEAD의 조상이고(되돌렸으면 안 됨), 이 리베이스가 끝난 뒤에 `rebase` 기록이 아직 없을 때 한 번. '끝난 뒤'는 리베이스가 끝난 머리 — 긱 브랜치 reflog 의 가장 새 `rebase (finish): refs/heads/<긱 브랜치> onto <표지 onto>` 줄의 커밋(`flowrules.rebase_finished`) — 뒤다: 앞 리베이스의 기록 커밋이 이번 리베이스에서 `onto` 위로 다시 얹힌 것(새 sha)은 세지 않는다. 그 줄을 못 찾으면(reflog 없음 등) `onto` 뒤 전부를 본다.
- **리베이스 중의 역할 가리기**: HEAD가 떨어져 있어도(detached) `rebase-merge|rebase-apply/head-name`의 브랜치로 긱을 가린다 — 리베이스 중에도 긱 울타리가 그대로 걸린다(전에는 브랜치를 못 읽어 긱이 아닌 것으로 지나갔다).
- **턴 끝**: 작업 긱이 리베이스가 진행 중인 채 턴을 끝내려면 리드에게 알려야 한다(`대기: 리드 …` + `SendMessage`).

#### 커밋 판정

1. `git commit`은 `-m "<흐름> <단계>: <한 줄>"`로만 — `-F`·`--file`·`-C`·`-c`·`--amend`·`--fixup`·`--squash`·`-t`·`-e`·`--no-verify`, `-m` 없음, 메시지 안 `$( )`·`` ` ``는 막는다.
2. 제목 꼴 `coding-job.json`의 `title`, 흐름 이름은 브랜치의 것.
3. 단계가 있고, 그 단계의 `by`가 이 긱의 역할이다(리드 단계 `req`·`plan-review-ask`·`check`·`pass`·`merge`는 긱이 남기지 못한다).
4. 단계 사슬 — 그 단계의 `needs`가 앞 커밋에 있다, `once`면 처음이다, `pause`(plan-review-ask 뒤 plan-review 전)면 `plan-review`만.
5. `todo` 단계(test·run)는 제목 콜론 바로 뒤에 `#N`(맨 앞에 이어진 `#N` 묶음만 할 일 번호 — 묶음 속 `#7a` 같은 번호 꼴 아닌 `#` 낱말은 건너뛰되 묶음은 잇고, 설명 속 `#N`은 읽지 않는다, 공용 `libs/flowlog.py` `todo_numbers`).
6. 관문(`gates`): `plan-outside`(plan) — `plan.md`에 `## <plan_outside.section>` 절과 목록 줄(`- 없음` 한 줄이어도, `- 없음`과 다른 줄을 섞으면 막음), 사슬에 `plan_outside.skip_after` 단계(`test`·`run` — 구현 시작)가 이미 있으면 보지 않음(이 절 전에 설계를 낸 흐름); `plan-handled`(test·run) — `plan-review.md` `## 지적` 마다 `plan.md` `## 설계 검토 처리`에 처리 줄; `test-first`(run) — `#N`이 `plan.md` 할 일에 있고, `TDD 예외`가 아니면 앞에 `test: #N` 커밋; `code-handled`(done) — `review.md` `## 지적`마다 `## 처리` 줄. `narrow-checked`(done) — 좁은 검사 증거(규칙 `narrow.file`, 흐름 기록 폴더 안 — `coding-job narrow`가 씀)가 있고 읽히고, `checks`가 모두 종료 0이고, 기록 폴더 밖에 커밋 안 된 변경(올린 것·안 올린 것·추적 안 된 파일)이 없고, 증거의 `tree`가 지금 머리의 코드 트리(기록 폴더만 뺀 정의)와 같아야 함 — 어떤 검사를 돌릴지는 모른다(설정 `verify.narrow`는 coding-job 몫).

흐름 한 번의 커밋 = HEAD에서 거슬러 제 `req` 커밋까지 — 제목이 `<흐름> req:`이면서 **제 기록 폴더(`folder`, 리드가 든 자리)의 `requirements.md`를 건드린 커밋**(`flowrules.own_req`). 리드들이 같은 바탕을 받아 다른 리드의 같은 이름 흐름 커밋이 이력에 들기 때문에 제목만으로는 가리지 않는다. 긱 브랜치는 리베이스·앞으로만 합침으로 한 줄이라 그 사이 커밋은 모두 이 흐름의 것이다(코드만 바꾼 단계·빈 커밋 포함, 리베이스로 해시가 바뀌어도 경로는 그대로). `turns`·`can`·긱 커밋 판정·긱·리드 Stop이 이 한 함수를 쓰고, inspect·coding-job도 같은 판정이다. 곁 단계(`side: true` — `rebase`)는 어느 단계 사이에나 오고 앞 단계·멈춤 판정과 "마지막 단계"에 들지 않는다.

### `stop --role work|review --rules <파일> [--gig-worktree <긱 작업 경로>]` (긱 Stop)

- 먼저 차례 판정(`turns`·리드 턴 끝 훅과 같은 한 벌 `turn_of`)을 그 긱이 "지금 턴을 끝내는 중"으로 보아(일하는 중으로 세되, 제 단계 뒤 턴을 아직 안 끝냄으로는 세지 않음) **제 차례가 아니면 늘 받는다** — 리드 차례(`done`·`check` 뒤 검증 끝·`pass`·`plan-review` 뒤 리뷰 긱이 떠 있음·흐름이 걸지 않은 리베이스)·검증 기다림·`merge` 뒤·다른 긱 차례(`plan-review-ask` 뒤 작업 긱). 상태별 예외 목록은 두지 않는다(`pass` 뒤 멈추지 못해 긱이 `ask`를 남긴 결함).
- 제 차례일 때 작업 긱이 턴을 끝낼 수 있는 때: 마지막 단계가 `plan`이고 `plan.md` `## 할 일`에 할 일이 있음(설계 끝, 검토 기다림) · 막혀서 물음. `resume` 뒤(리뷰 긱 없음) `plan-review`·`req`·`test`~`fix`·흐름이 건 리베이스 중은 막는다.
- 리뷰 긱(제 차례 = `plan-review-ask` 뒤): 막혀서 물음. 작업 경로에 `plan-review.md`·`asks.md` 밖의 변경이 남아 있으면 막는 글이 그 파일들을 적고 "지우거나 옮기지 말고 `asks.md`에 적어 그 파일만 `git add` 한 뒤 ask 커밋"을 가리킨다 — 그 커밋은 위 "커밋" 줄대로 막히지 않으므로 두 훅이 서로 막지 않는다(커밋 훅이 남의 파일을 안 보게 하지는 않는다 — plan-review 의 깨끗함 판정은 그대로).
- "막혀서 물음" = 이 흐름의 마지막 단계 커밋이 곁 단계 `<흐름> ask:`(흐름 기록 폴더의 `asks.md`를 실은 커밋 — 관문 `ask-recorded`)다. 긱은 리드에게 직접 보내지 않는다(리드 쪽 지켜보기가 알린다). 막는 글은 그 길을 가리킨다.
- 옛 길(이 판 전에 뜬 긱의 첫 지시): 마지막 답의 마지막 줄이 `대기: 리드…`이고 대화 기록(`transcript_path`)에서 이번 턴에 `SendMessage`를 썼으면 그대로 받는다(기록을 못 읽으면 쓴 것으로 본다 — 열림 실패).
- 같은 까닭으로 세 번 잇따라 막으면(`stop_hook_active`) 네 번째는 풀어 준다. 횟수 파일은 그 작업 경로의 git 자리 `<git-dir>/tools-stop-<역할>.json`(작업 트리를 더럽히지 않고, 작업 경로와 함께 사라진다).

### 강제 삭제 (`libs/danger.py` — 긱과 리드가 함께 쓰는 한 자리)

`git branch`의 `-D`·`-d --force`(`-df`)·`-f`·`-M`·`-C`, `git worktree remove --force|-f`, `git update-ref -d`, `git push --delete|-d|--prune|--mirror`·`git push <원격> :<브랜치>`, 그리고 `rm -r`로 긱 작업 경로(`git worktree list`에서 `gig/` 브랜치인 것, 또는 `.git` 파일이 있는 `…-gig-…` 폴더)·흐름 기록·그것들을 품은 폴더를 지우는 것. 흐름 기록은 뿌리(`.agents/coding-jobs`) 안의 뿌리 자신·`<뿌리>/.local`(커밋 안 돼 되살릴 수 없다)·`<뿌리>/<리드>`(흐름 폴더가 아직 없어도)·흐름 폴더 `<뿌리>/<리드>/<흐름>`(`requirements.md`나 `<뿌리>/.local/<리드>/<흐름>/record.json`이 있는 것)과 그 안 — 리드가 `<뿌리>/<리드>/` 아래 둔 다른 것(검증 스크립트 폴더·그 캐시)은 지운다. 글롭은 첫 글롭 조각 앞 폴더로 보므로 `<뿌리>/<리드>/*`는 `<리드>`를 지우는 것으로 막힌다. 막는 문구: "합쳐지지 않은 브랜치·작업 경로는 사용자 명령이 있을 때 사람이 지운다 — 흐름을 버리는 것은 `coding-job abandon`(긱 가지는 남김)". 보통 삭제(`branch -d`, `worktree remove`)는 git이 합쳐지지 않은 것·고친 것이 남은 것을 스스로 거절하므로 막지 않는다(긱에게는 `git_blocked`로 따로 막혀 있다). 긱의 `rm -r`은 자기 작업 경로 안 대상은 이 판정에서 뺀다(쓰기 판정은 그대로).

**허락한 임시 원격 가지**(리드만): 세팅 `coding-tools.guard.deletable_remote_branches`에 적은 가지는 리드가 `git push <원격> --delete|-d <가지> …`로 지운다. 세팅이 없으면 하나도 허락하지 않는다. 지나가는 것은 이 꼴 하나다 — 원격은 이름 하나(주소·경로 아님), 가지가 하나 이상이고 **모두** 허락에 들며 안전한 글자(`A-Za-z0-9._/-`)뿐, 함께 와도 되는 옵션은 `--atomic`·`-q`·`--quiet`·`-v`·`--verbose`·`--porcelain`뿐. 그 밖은 그대로 막는다: 섞인 이름, `:<가지>`, `refs/…`·`heads/…` 꼴, 변수·치환·글롭·중괄호, 모르는 옵션(`--force`·`--no-verify`·`--prune`·묶은 `-qd` 등), `-C` 밖의 git 앞 옵션(`-c` 등), `GIT_*`·`HOME`·`PATH` 등을 다시 정한 명령, `xargs`가 낀 명령, 세션이 선 저장소가 아닌 저장소를 향한 것. 긱 훅은 이 세팅을 보지 않는다. 훅은 그 가지를 **누가 만들었는지 알 수 없다** — 허락한 앞의 가지면 남이 만든 것도 지워진다. 그러니 앞은 버려도 되는 임시 가지만 쓰는 것으로 정한다.

### `lead-pre-tool --rules <파일>` (리드 PreToolUse — Bash)

긱 작업 경로가 아닌 세션(리드)에서 "강제 삭제"와 아래 "앞 통과 재사용을 깨는 리드 가지 커밋"을 막는다. 흐름이 한 번이라도 열린 저장소(꼭대기에 `.agents/coding-jobs/`가 있거나 `gig/` 브랜치가 있는 곳)를 향한 명령만 판정한다 — 대상 저장소는 명령의 `cd`·`git -C`·`--git-dir`로 가리고, 못 풀면 막는다. 그 밖의 저장소 명령, 읽기, 보통 삭제는 건드리지 않는다. 명령 글은 긱과 같은 읽기(감싼 꼴 `sh -c`·`eval`·`&&`·`;`도)로 편다. 못 읽은 글과 자기 오류는 지나간다(종료 0).

흐름 기록 뿌리(기본 `.agents/coding-jobs`)는 세팅 `coding-tools.coding-job.records`의 뿌리들도 본다(공용 `libs/records.py`) — 그 뿌리가 있으면 흐름이 열린 저장소로 보고, 그 뿌리 안의 흐름 기록(위 강제 삭제 절과 같은 것)·그 뿌리를 품은 폴더의 `rm -r`을 막는다. 긱 훅(`pre-tool`·`stop`)과 `probe`·`can`은 흐름이 박은 `--records <뿌리>`(기본이면 없다)로 기록 폴더·검증 기록 자리를 정하고 세팅은 읽지 않는다. `turns`는 리드 작업 경로에서 뿌리 후보마다 흐름 기록을 훑어 흐름마다 그 뿌리로 판정한다.

**앞 통과 재사용을 깨는 리드 가지 커밋**도 막는다(`libs/reusebreak.py`): 리드 작업 경로(긱 작업 경로가 아닌 곳)의 `git commit`이 실을 경로 — 인덱스, `-a`·`--all`이면 추적된 파일의 바뀜까지, 경로 인자면 그 경로(`-i`면 인덱스도) — 가운데 흐름 설정 `verify.reuse_never` 글롭(맞춤과 칸 읽기는 coding-job 재사용 판정과 같은 공용 `libs/reusenever.py`, 설정 찾는 차례는 `libs/records.py` `settings_paths`)에 걸리는 것이 있고, 이 리드 작업 경로가 연 흐름(`stop.gigs_of`, 그 흐름의 `lead_branch`가 지금 가지인 것) 가운데 검증 중(마지막 주 단계 `check` — 검증 기록 없음·`none`·`running`·`passed`)이거나 `pass`인 것이 있으면 막는다. 문구: "흐름 N개(<이름들>)의 검증 통과를 다시 쓸 수 없게 된다(verify.reuse_never: <경로>) — 그 흐름들을 먼저 합치거나, 그래도 넣으려면 `CODING_JOB_ALLOW_REUSE_BREAK=1 git commit …`". 우회는 커밋 명령 앞 환경 변수 `CODING_JOB_ALLOW_REUSE_BREAK=1`. 흐름 가지의 커밋·흐름 없음·걸린 경로 없음·`reuse_never: []`·검증이 `failed`·`dead`인 흐름은 지나가고, 판정 중 오류(깨진 설정 등)도 지나간다. 다른 기기의 긱은 그 기기가 남긴 사실(`facts.json`)로 본다.

믿는 스크립트는 긱과 같은 판정 한 벌이다(`pretool.lead_trusted`): 세팅 `coding-tools.guard.trusted_scripts`(기기 자리 — `~/…` 풀기, 작업 경로·임시 폴더 안 거절이 긱과 같다)와 훅 인자 `--trusted <저장소 꼭대기 기준 상대 경로>`(여럿이면 되풀이 — 프로젝트 설정 `gig.trusted_scripts`와 같은 목록을 적는다. 리드에게는 자기 작업 경로의 파일이라 **그 파일 자체**를 믿는다 — 지문 견주기는 긱 사본용). 믿는 스크립트는 안을 읽지 않고(예: 단위 잠금 스크립트 안의 `rm -r $d`), 뒤 인자는 감싼 명령으로 그대로 판정한다 — `<잠금 스크립트> 이름 git branch -D x`는 막힌다.

**디스크에 있던 스크립트 파일 본문의 명령은 판정하지 않는다**(믿든 안 믿든 — 명령 풀기가 단 `in_file`): 리드 훅은 리드가 그 명령 글에 쓴 명령만 본다(agents `command_rules`의 `rm-bare-var`와 같은 기준). 같은 명령에 쓴 `sh -c '…'`·heredoc·같은 명령 안에서 heredoc 으로 만든 파일(`cat > x.sh <<…; sh x.sh` — 디스크에 옛 본문이 있어도 만든 파일로 친다)·직접 쓴 `rm -rf <보호 경로>`는 그대로 막는다. 믿지 않는 스크립트의 뒤 인자는 명령으로 풀지 않는다(믿는 감싸개의 인자만).

### `lead-stop --rules <파일>` (리드 Stop)

이 리드 작업 경로가 연 긱(`git worktree list`에서 `<리드 작업 경로>-gig-<흐름>`이고 브랜치 `gig/<리드>/<흐름>`)마다 차례(`turns`)를 셈해 리드 차례가 하나라도 있으면 막는다. 세 번 풀어 주기는 긱과 같다(역할 `lead`). 막을 것이 없고 밀린 흐름(`reason` `unreached`)만 있으면 종료 0 과 stdout `{"systemMessage": "[coding-tools guard] …"}` 한 줄로 알리기만 한다(`stop.lead_check` — 막는 까닭과 알릴 글).

묶음 검증 권함(`stop.batchable`·`batch_open`): 설정 `verify.batch`가 있고(공용 `libs/batchrec.py` `size_of` — coding-job 설정 파일 차례 그대로) 혼자 가면 다음 할 일이 새 검증인 흐름(리드 차례·묶음 밖·긱 쉼·리뷰 긱 없음, `reason`이 `done`·`pass-stale`·`verify-dead`)이 같은 리드·리드 브랜치에 둘 이상이면, `turns`가 그 흐름마다 `batch_open` `{batch, flows}`를 두고 `action`을 규칙 `lead_actions`의 `batch-open`(`coding-job batch open <묶음> <흐름> …`)으로 바꾼다(`reason`은 그대로). 묶음 이름은 `b-<첫 흐름>`(있는 묶음·흐름 이름과 겹치면 `-2` …), 흐름은 done 시각 순, `size`를 넘으면 고르게 나눈다(한 흐름만 남는 조각은 혼자 check). `--flow`를 주어도 나머지 흐름까지 보고 고른다 — 리드 턴 끝 훅·`coding-job status`·지켜보기가 같은 줄을 낸다. 리드 턴 끝 훅은 같은 묶음의 흐름을 `fa·fb: <할 일>` 한 줄로 모은다.
들일 흐름이 하나뿐이면(`stop._wait`) 공용 `batchrec.wait_of`(설정 `verify.batch.wait_seconds`, 없거나 틀리면 0)가 0 보다 크고 같은 리드·뿌리·리드 브랜치의 묶음 밖 다른 흐름의 마지막 단계가 `NEAR_END`(`run`·`review`·`fix`, `reason` `paused` 빼고)이며 지금이 그 흐름의 done 시각 + wait 앞일 때 `turn` `none`·`reason` `batch-wait`·`batch_wait` `{batch, others, until, deadline}`·`action` 규칙 `lead_actions`의 `batch-wait`로 바꾼다 — 리드 턴 끝 훅은 붙잡지 않는다. 시각이 넘으면 손대지 않는다(보통 `done` 줄).

묶음에서 빠진 흐름(`stop.left_out`, `in_batch` 바로 뒤): 리드 차례·묶음 밖·`reason`이 `done`·`pass-stale`·`verify-dead`인 흐름의 리드 쪽 긱 기록에 빠짐 표시 `batch_left` `{batch, head, why, time, handed}`(coding-job batch 가 쌓다 빠질 때 남기고 구성원이 되면 걷는다)가 있으면, 긱 머리가 `head` 그대로면 `reason` `batch-left`, 넘겼고(`handed`) 머리가 달라졌으면 `batch-readd`로 바꾸고 `action`을 규칙 `lead_actions`의 그 열쇠 글로, `batch_left`를 줄에 싣는다. 그 묶음의 마지막 단계가 구성(`batchrec.SHAPE`)이 아니면 열쇠 끝에 `-later`(같은 묶음에 `batch add` 못 함). 넘기지 않았는데 머리가 달라졌으면 손대지 않는다. 이 까닭은 `CHECK_NEXT`가 아니라 `batch_open`이 다시 묶지 않는다. 넘긴 리베이스가 도는 동안은 `judge`의 리베이스 판정(긱이 일하면 `work`)이 먼저다.

## 명령 규칙 (옮김)

모든 세션의 명령 규칙 훅은 agents 플러그인 `src/scripts/command_rules/`로 옮겼다(README 는 그 폴더). 세팅 칸은 `agents.command-rules.rules`·`paths`다. 이 패키지는 `coding-tools.guard`·옛 칸 `tools.guard`에 남은 그 둘을 읽지 않고 `config check`에서 옮기라고 짚는다. 명령 풀기의 넓은 꼴(`libs/shell.py`의 `wide=True`)은 이 패키지에 남은 `shell.py`와 바이트까지 같은 사본이 agents 에 있다 — 구조 검사가 둘이 같은지 본다.

### 배포·되돌리기 주의

리드 훅은 플러그인이 켜진 모든 세션의 Bash 앞·턴 끝에서 돈다(스위치가 꺼져도 입구는 돈다). 판을 되돌려 훅 줄(`hooks.json`·손으로 건 세팅)이 코드보다 새 판이 되면(모르는 하위 명령), guard 입구는 **훅 꼴 이름**(`…pre-tool`·`…post-tool`·`…stop`·`…start`)이면 종료 0 과 stderr 한 줄로 지나간다 — 종료 2 면 그 세션의 모든 Bash 가 막힌다. 그 밖 이름은 쓰는 법(종료 2). 훅 입구(`pre-tool`·`stop`·`lead-stop`·`lead-pre-tool`)에 **모르는 옵션**이 붙으면 stderr 한 줄과 함께 버리고 판정을 이어 가고(긱 울타리를 끄지 않는다), 그래도 인자를 읽지 못하면(꼭 있을 옵션이 없음·모르는 값) 종료 0 과 stderr 한 줄로 지나간다 — 리드 훅은 스위치를 보기 전에 인자를 읽어, 꺼져 있어도 argparse 종료 2 가 모든 도구를 막았다. 되돌릴 때는 훅 줄과 코드의 판을 함께 맞춘다.

## 차례 (`turns`)

긱 상태는 홈의 Claude 등록 파일 `sessions/<pid>.json`에서 이름(`coding-job.json` `names`)·작업 경로(cwd)가 같고 pid가 살아 있는 것의 `status` — `idle`·없음은 "쉼". `waiting`(긱이나 그 하위 에이전트가 확인 창을 띄움 — 등록의 `waitingFor`가 질문 창 `input needed`, 권한·확인 창 `permission prompt`)은 쉼이 아니다: 차례는 긱 그대로이고 결과의 `waiting_for`에 무슨 창인지 싣는다(리드 쪽 지켜보기가 알린다). **어느 홈인가**: `turns`(와 그것을 쓰는 리드 턴 끝 훅)는 흐름 기록(`<리드 작업 경로>/.agents/coding-jobs/.local/<리드>/<흐름>/record.json`)의 `home`(긱이 쓰는 홈 — 같은 기기면 리드 홈)을 읽고, 기록에 `home`이 없을 때만 부른 쪽 환경(`CLAUDE_CONFIG_DIR`, 없으면 `~/.claude`)으로 본다 — 부른 세션의 홈을 믿으면 리드가 아닌 세션이 부를 때 일하는 긱을 `absent`로 본다. `probe`는 `--home`으로 받은 홈(coding-job 이 기록의 `home`을 준다), 긱 멈춤 훅은 긱 자신의 세션에서 돌아 환경의 홈이 곧 긱 홈이다. 결과의 `lead_seat`는 부른 쪽 홈이 기록의 리드 홈(`lead_home`, 없으면 `home`)과 같은가(`true`·`false`, 기록에 홈이 없으면 `null`) — `false`면 옛 토큰 견주기(`stale_token`)를 하지 않는다(부른 쪽 토큰은 리드 계정이 아니다).

판정은 `libs/stop.py`의 `judge` 한 벌(git·파일을 보지 않는 몸통)이다 — `turns`·리드 턴 끝 훅·`coding-job status`·지켜보기(`reason`·`prompt`를 그대로 옮긴다)·긱 멈춤 훅(`gig_block`, 그 긱을 '턴을 끝내는 중'으로)이 모두 이것을 탄다. 결과의 `reason`은 할 일의 `lead_actions` 열쇠, `prompt`는 확인 창에 걸린 역할. **판정 순서**(앞이 이긴다):

1. **내려 둠**(아래) → `none`.
2. **옛 토큰**(아래) → 리드(`reauth`). 단 긱 기기에 닿지 못해 `reauth`·`pause`가 밀렸으면(아래) `none`(`unreached`).
3. **확인 창**(`waiting`) → 그 긱 차례(`prompt`) — 답 안 한 물음도 창 뒤에 쌓인다(지켜보기가 창 알림에 싣는다). 리드 턴 끝 훅은 붙잡지 않는다. 긱 멈춤 판정에서는 보지 않는다(다른 긱의 창이 턴을 끝내는 긱을 제 몫에서 풀어 주지 않는다).
4. **리베이스 중**(아래) → 흐름이 건 것이고 작업 긱이 일하면 긱(`rebase-work`), 아니면 리드(`rebase-stuck`).
5. **답 안 한 물음**(가장 새로 들은 것이 `ask`, 바탕 올리기 기록은 건너뜀) → 리드: `ask`(작업 긱에게), 설계 검토 중(`plan-review-ask` 뒤)이면 `ask-review`(`--to review`), 받을 긱이 없으면 `down`(`coding-job resume`)·`review-gone`(`coding-job review`). 리드의 다음 단계가 남았으면(긱이 쉰다고 볼 때의 6) 할 일 글에 `— 답한 뒤 리드 몫: …`을 붙인다. **답한 물음은 없는 것처럼** 6으로.
6. **마지막 단계의 꼴과 긱 상태**:

| 마지막 단계의 turn | 차례 |
|---|---|
| `work` (req·test·run·review·fix, 검토 뒤 다시 낸 plan) | 작업 긱 일함 → 긱 · 쉼 → 리드 `rest`(깨우기) · 없음 → 리드 `down`(`coding-job resume`) |
| `work-then-lead` (plan, 검토 전) | 작업 긱 쉼·없음 → 리드 `plan`(`coding-job review`) · 일함 → 긱. 단 가장 새로 들은 것이 **답한 물음**이고 작업 긱이 리드의 단계 없이는 더 낼 단계가 없으면(규칙의 사슬로 셈 — `stuck`, plan 뒤 test·run 은 plan-review 가 있어야 한다) 일해도 리드 `plan-busy`(`coding-job review <흐름> --wait` — 쉬면 연다) |
| `review` (plan-review-ask) | 리뷰 긱 일함 → 리뷰 긱 · 쉼 → 리드 `review-rest`(`send --to review`) · 없음 → 리드 `review-gone`(`coding-job review`로 다시 연다) |
| `lead-resume` (plan-review) | 리뷰 긱이 있으면: 일함 → 리뷰 긱(resume 은 리뷰 긱이 쉬어야 돈다) · 쉼 → 리드 `plan-review`(`coding-job resume`). 없으면: 작업 긱 일함 → 긱 · 쉼·없음 → 리드 `plan-review` |
| `lead` (done·pass) | 작업 긱 일함 → 긱(check·merge 는 긱이 쉬어야 돈다) · 쉼·없음 → 리드 `done`(`coding-job check`)·`pass`(`coding-job merge`), pass 커밋 본문의 코드 트리가 지금 긱 머리의 것과 다르면 `pass-stale`(`coding-job check` 부터) |
| `verify` (check) | 흐름이 직접 돌린 검증(아래 "검증 기록")이 통과·실패·죽음 → 리드 `verify-passed`(`coding-job pass` — 긱 쉼과 상관없다)·`verify-failed`·`verify-dead`. 단 실패 뒤 리드가 `coding-job send`로 작업 긱에게 보냈으면(`fix_sent` — 리드 쪽 긱 기록의 `fix_sent`가 그 check 커밋) 긱이 고칠 차례: 일하면 작업 긱(리드 턴 끝을 막지 않는다), 쉬면 리드 `rest`, 내려갔으면 `down`. 도는 중·기록 없음(밖에 맡긴 길) → 검증 기다림(`verify`) |
| `none` (merge) | 아님 |

긱 멈춤 판정에서 턴을 끝내는 긱은 일하는 중으로 세되, 마지막 단계를 남긴 쪽(또는 마지막 단계가 리드의 것)이 리드 단계를 기다리는 꼴(`lead`·`lead-resume`)이면 일함으로 세지 않는다 — 제 몫을 끝내고 멈추는 중이다(`plan-review` 뒤 작업 긱은 test 가 남아 그대로 일함).

**경우 표**: 축 넷(마지막 단계 · 물음 없음/답 안 함/답함/앞선 것/뒤에 바탕 올리기 기록 · 작업 긱 쉼/일함/확인 창/없음/내려 둠 · 리드 긱 없음/쉼/일함/확인 창)의 칸마다 기대 답(차례·할 일·답한 뒤 리드 몫·작업 긱 멈춤·리뷰 긱 멈춤·지켜보기 알림)을 시험 `test/scripts/guard/turn_table.py`(107줄 → 495칸)에 두고 `TurnTableTest`(차례·할 일·긱 멈춤, 원칙 "리드가 할 수 없는 명령을 가리키지 않는다"도 칸마다)와 coding-job 의 `test_the_watcher_follows_the_turn_table`(지켜보기)이 돈다. 답한 물음·앞선 물음·물음 뒤 바탕 올리기 기록은 따로 줄을 두지 않고 "물음 없음"·"답 안 함" 줄과 같은 답이어야 한다(다른 칸은 표의 `ANSWERED` — 지금 하나: plan 뒤 답한 물음 + 작업 긱 일함). 구멍이 드러나면 표에 줄을 더한다. 요약:

| 꼴 | 작업 긱 쉼 | 일함 | 확인 창 | 없음 |
|---|---|---|---|---|
| req·test~fix·다시 낸 plan | 리드 깨우기 | 긱 | 긱(창) | 리드 resume |
| plan(검토 전) | 리드 review | 긱(답한 물음 뒤면 리드 review --wait) | 긱(창) | 리드 review |
| plan-review-ask(리뷰 긱 기준) | 쉼 → 리드 send --to review | 리뷰 긱 | 리뷰 긱(창) | 리드 review(다시 열기) |
| plan-review | 리드 resume(리뷰 긱이 일하면 리뷰 긱) | 긱(리뷰 긱이 있고 쉬면 리드 resume) | 긱(창) | 리드 resume |
| done · pass | 리드 check · merge | 긱 | 긱(창) | 리드 check · merge |
| check | 검증 끝이면 리드(pass 등), 아니면 기다림 | 같음 | 긱(창) | 같음 |
| 답 안 한 물음(창 없음) | 리드 답하기 | 리드 답하기 | 긱(창) | 리드 resume |

pass 무효 판정은 coding-tools 공용 `src/scripts/libs/codetree.py` 한 벌 — `coding-job`의 pass 유효(merge 가 멈추는 판정)와 같다. 긱 쪽 사실(`probe`)의 `pass_stale`(마지막 단계가 pass 일 때만 참·거짓, 아니면 null)로 실려 다른 기기의 긱도 같은 판정을 탄다(지켜보기·리드 턴 끝 훅·`status`가 모두 `turns`를 쓴다).

리베이스가 진행 중이면 단계는 리베이스 앞 머리(`orig-head`)로 세고(결과의 `rebase`: `flow`·`other`·`null`), 흐름이 건 것이면 작업 긱이 일할 때 긱 차례(`lead_actions.rebase-work` — "리베이스 충돌 — 긱 차례"), 쉬면 리드 차례(`rebase-stuck` — "긱이 리베이스 충돌을 못 풀었다"). 흐름이 걸지 않은 리베이스는 늘 리드 차례. 곁 단계 커밋은 `last`(마지막 단계)에 들지 않는다.

**버린 흐름**: 리드가 `coding-job abandon`으로 버린 흐름은 긱 작업 경로·리드 쪽 긱 기록이 없어 `turns`(와 리드 턴 끝 훅)가 보지 않는다 — 남는 것은 긱 가지와 리드 가지의 곁 단계 빈 커밋 `<흐름> abandon: <까닭>`(규칙 `abandon`, by lead)뿐이다. `--keep-worktree`로 남긴 작업 경로는 같은 커밋에 detached 로 떼어 있어 `gig_of`가 흐름으로 보지 않는다.

**내려 둠**: 리드 쪽 긱 기록 `record.json`에 `paused` 칸이 있고(`coding-job pause`가 남긴다) 작업·리뷰 긱이 둘 다 없으면 마지막 단계와 상관없이 리드 차례가 아니다(`turn` `none`, 결과 `paused: true`, 할 일 `lead_actions.paused` — `coding-job resume <흐름>`). 자원 비움 시간처럼 일부러 세운 흐름을 리드 턴 끝 훅이 되돌리지 않게. 표시 없이 긱이 없으면 위 표 그대로(리드 차례). 단 마지막 단계가 `check`이고 흐름이 직접 돌린 검증 기록이 **pause 뒤에도 리드가 기다리는 것**이면 내려 둠이 가리지 않는다 — 도는 중은 검증 기다림(`verify`), 끝은 리드 차례(`verify-*`), 물음·내려감은 보지 않는다(pause 중 check — 검증은 긱이 필요 없다, 0.4.14). 기다리는 것: pause 를 건 뒤에 띄운 검증(기록의 `started` > pause 시각)·pause 를 걸 때 돌던 검증(아직 도는 중이거나 `ended` > pause 시각). pause 전에 이미 끝난 검증(`ended` < pause 시각)·`dead`인데 pause 전에 띄운 것(언제 죽었는지 모른다)은 내려 둠 그대로(0.4.14 의 되돌림을 고침 — 버려 둔 흐름이 며칠 전 검증 통과로 되살아나 리드 턴 끝 훅이 붙잡았다). pause 시각은 긱 기록 `paused.time`(유닉스 초, 없으면 `paused.at` 글), 둘 다 없는 옛 기록은 'pause 전에 끝난 것'으로 본다(되살아나지 않는 쪽). 기록 없음(밖에 맡긴 길)은 내려 둠 그대로.

그 위에 **옛 토큰**: 떠 있는 긱의 토큰 지문(리드 쪽 긱 기록 `record.json`의 `gigs.<역할>.fingerprint`)이 마더 세션의 지금 토큰 지문과 다르면 마지막 단계와 상관없이 리드 차례이고 할 일은 `lead_actions.reauth`(`coding-job reauth <흐름>`). 결과의 `stale_token`에 그 역할들. 마더 세션 찾기는 `libs/mother.py`(gig 의 계정 찾기와 같은 약속을 이 패키지 안에 따로 — 조상 프로세스에서 같은 홈의 claude 프로세스, 이 프로세스의 환경이 먼저). 지금 지문을 모르면 보지 않는다.

**밀림**(옛 토큰 안에서): 다른 기기 흐름이고 리드 쪽 긱 기록에 `unreached`(coding-job 의 `reauth`·`pause`가 그 기기에 닿지 못해 남긴 것 — `time`·`machine`·`command`)가 있으며, 그 기기의 사실 기록(`facts.json`의 `at`)이 없거나 그 시각 이하면 `turn` `none`·`reason` `unreached`·할 일 `lead_actions.unreached`(밀린 명령과 기기가 돌아오면 부를 명령), 결과 `unreached`에 그 표시. 사실 기록이 그 뒤에 새로 쓰였으면(기기가 돌아옴) 표시는 죽고 다시 `reauth`. guard 는 그 기기에 닿지 않고 시각만 견준다(`stop.held_back`).

### `whoami --rules <파일> --cwd <자리>` (읽기 — 이 세션이 긱인가)

위 "역할 가리기"의 긱 판정 `flowrules.session_gig`를 표지 없이 그대로 — 세션이 시작한 자리(`CLAUDE_PROJECT_DIR`, 부른 프로세스의 환경)가 긱 작업 경로면 긱, 그다음 `--cwd`. 결과 `{"gig": true|false, "lead", "flow"}`(긱이 아니면 둘 다 null), 늘 종료 0. 흐름의 `coding-job whoami`가 부른다(긱이 아닌 세션에만 무엇을 넣고 싶은 쪽이 묻는 입구). 표지(`--gig-worktree`)는 긱 훅 줄에만 있어 여기서는 보지 않는다 — 표지 없이 시작한 자리로 가리는 것은 옛 긱 훅 줄과 같은 판정이다.

### 검증 기록 (coding-tools 공용 `src/scripts/libs/verifyrec.py`)

설정 `verify.run`(흐름이 직접 돌리는 검증)이면 `coding-job check`가 떼어 띄운 러너가 코드 트리마다 기록을 남긴다. 꼴의 정본은 `coding-job.json`의 `verify`(자리 `record`·파일 `state`·`log`·check 커밋 본문의 `tree_line`과 `state.json` 칸) — 판정은 coding-tools 공용 자리 한 벌이라 guard(`turns`·리드 턴 끝 훅)와 `coding-job`(`check`·`pass`·`status`)이 같이 쓴다. 흐름을 부르지 않고 그 자리만 읽는다. 마지막 `check` 커밋 본문의 `코드 트리: <id>`로 기록 자리 `<리드 작업 경로>/.agents/coding-jobs/.local/_verify/<id>/state.json`을 찾아 가린다:

| 상태 | 조건 |
|---|---|
| `none` | 기록 없음(밖에 맡긴 길이거나 아직 안 띄움) |
| `running` | 끝 기록 없음, pid가 살아 있고 그 프로세스의 실행 줄(`ps -ww -p <pid> -o command=`)에 기록 자리 경로가 있음 — pid 재사용을 거른다 |
| `passed` · `failed` | 끝 기록 있음, 종료 코드 0 · 0 아님. 판정은 종료 코드만(로그는 읽지 않는다) |
| `dead` | 끝 기록 없는데 위 러너가 없음(재부팅·강제 종료), 또는 기록을 읽을 수 없음 |

`turns`의 흐름마다 `verify`(마지막 `check`가 없거나 본문에 코드 트리가 없으면 `null`)에 `{"state","tree","folder","log","pid","exit_code","started","ended","minutes","seconds","flow","commit"}`(`minutes`·`seconds`는 도는 중이면 지금까지, 끝났으면 걸린 시간).

## 세팅 (`libs/settings.py`, `commands/config.py`)

스튜디오 세팅 파일(쓰는 프로젝트의 `<본 저장소>/.claude/studio.local.json`)의 `coding-tools.guard` 칸 하나만 읽는다 — 다른 칸은 읽지도 내지도 않고, 쓰지 않는다. 찾는 차례는 스튜디오 패키지들과 같은 약속을 이 패키지 안에 따로 구현한다(남의 코드를 부르지 않는다): `STUDIO_SETTINGS`(준 경로에 파일이 없으면 꺼짐, 다른 자리는 안 봄) → 자리가 든 git 저장소의 본 저장소 자리(`--git-common-dir`의 부모) `.claude/studio.local.json`. 다른 패키지와 달리 못 찾아도 멈추지 않는다 — 꺼짐이 기본이다.

```json
{"coding-tools": {"guard": {"lead_stop": true, "lead_pre_tool": true, "trusted_scripts": ["~/<홈 기준 경로>/run-lock.sh"],
                            "deletable_remote_branches": ["check/*", "!check/keep"]}}}
```

| 열쇠 | 뜻 | 없음·틀린 값 |
|---|---|---|
| `lead_stop` | `lead-stop`(리드 Stop)을 켬 | 꺼짐 |
| `lead_pre_tool` | `lead-pre-tool`(리드 PreToolUse — 강제 삭제)을 켬 | 꺼짐 |
| `trusted_scripts` | 기기 자리의 믿는 스크립트(절대 경로나 `~/…` — 그 기기의 홈으로 푼다, 작업 긱 `pre-tool`이 실행 때 읽음 — 위 "기기 자리의 믿는 스크립트") | 아무것도 믿지 않음 |
| `deletable_remote_branches` | 리드가 `git push --delete`로 지워도 되는 임시 원격 가지 — `<앞>/*`는 그 앞으로 시작하는 가지, `!<정확한 이름>`은 그 가운데 계속 막을 이름(차례는 상관없다). `lead-pre-tool`이 막을 명령을 만났을 때 읽음 — 위 "강제 삭제" | 하나도 허락하지 않음(낱말 하나만 틀려도 목록 전체) |
| `rules`·`paths` | 옛 명령 규칙 칸 — 이 패키지는 읽지 않는다(`agents.command-rules`로 옮긴다, 위 "명령 규칙") | `config check`가 옮기라고 짚는다(종료 1) |

- `config example` — 이 칸의 예시(꼭대기부터).
- `config check` — 지금 자리에서 찾은 세팅 파일의 이 칸만 검사: `{"file","section","ok","problems","lead_stop","lead_pre_tool","trusted_scripts","deletable_remote_branches"[,"note"]}`(`trusted_scripts`는 받아들인 것, `deletable_remote_branches`는 틀린 낱말이 있으면 빈 목록). 명령 규칙 검사는 agents `command_rules/main.py config check`. 모르는 열쇠·`true`/`false`가 아닌 값, `trusted_scripts`가 배열이 아님·절대 경로나 `~/…`가 아님·(풀린 경로에) 파일이 없음·작업 경로(지금 자리의 저장소)나 임시 폴더 안, `deletable_remote_branches`가 배열이 아님·두 꼴 밖의 낱말(`*`·`/*`·가운데 별표·빈 글·`refs/*`·`heads/*` 등)·어느 `<앞>/*`에도 들지 않는 `!<이름>`은 문제(종료 1). 세팅 파일·칸이 없으면 `note`에 "꺼짐(기본)"(종료 0).
- `lead-hooks --worktree <자리>` — 그 자리 기준 켜짐 여부 `{"section","lead_stop","lead_pre_tool","file","missing","error"}`(읽기 오류는 둘 다 `false`와 `error`, 종료 0). `coding-job open`·`status`가 불러 꺼져 있으면 한 줄 알린다.
- `trusted-scripts --worktree <자리>` — 그 자리 기준 기기 자리 믿는 스크립트 `{"section","trusted_scripts":[실제 경로…],"rejected":[{"path","why"}],"error"}`(읽기 오류는 빈 목록과 `error`, 종료 0). `coding-job open`이 첫 지시 줄에 넣고, 거절한 것·오류는 `notices`로 알린다.
- 시험용 환경 변수 `CODING_TOOLS_GUARD_TEMP_ROOTS`(`:`로 나눈 경로들) — 있으면 "시스템 임시 폴더" 목록을 이것으로 바꾼다. 쓰기 허락(임시 폴더는 됨)과 믿기 거절(임시 폴더 안은 안 믿음)이 함께 바뀌어 서로 어긋나지 않는다. 시험의 임시 폴더 전체가 시스템 임시 폴더 안이라 저장소 밖 자리를 흉내 내려고 둔다.

꺼졌을 때 훅 한 번은 파이썬 시작과 `git rev-parse` 한 번이다(이 기기에서 잰 값은 `.agents/decisions.md`의 결정 줄).

## 읽기 명령 (JSON)

- `turns --rules <파일> --worktree <리드 작업 경로> [--flow <흐름>]` → `{"worktree", "coding_jobs": [{"flow","lead","worktree","branch","machine","facts_at","tip","last","last_time","steps":[{sha,step,todos,time}],"work","review","turn","action","reason","prompt","batch_open","stale_token","rebase","verify","paused","asked","answered","fix_sent","waiting_for","transcript","on_resume"}]}`. 다른 기기의 긱(리드 쪽 긱 기록 `record.json`에 `machine` 칸)은 `git worktree list`에 없으므로 그 기록으로 찾고, 긱 쪽 사실은 coding-job 이 그 기기에서 `probe`로 모아 같은 자리의 `facts.json`에 둔 것을 읽는다 — guard 는 다른 기기에 닿지 않는다(없으면 `work`·`review`가 `unknown`, 차례 `none`). `asked` — 이 흐름의 가장 새 단계 커밋이 `ask`면 `{sha, title, time}` — 답하지 않았으면 긱이 쉬든 일을 이어 가든(물음을 남기고 다른 할 일을 하는 것은 정상 꼴 — VM 요청을 기다리며 등) 리드 차례, action `lead_actions.ask`. 확인 창(`waiting`)이 떠 있을 때만 창이 먼저(긱 차례 — 지켜보기가 창 알림에 물음을 싣는다). 기록만 남기는 빈 곁 커밋(rebase 기록)은 이 셈에서 건너뛴다 — 바탕 올리기가 ask 를 가리지 않는다. 설계 검토(plan-review-ask) 뒤 다시 낸 plan 은 검토를 기다리는 설계가 아니라 일하는 단계로 본다(`coding-job review`를 다시 가리키지 않는다). `answered` — 리드가 그 ask 뒤 `coding-job send`로 긱에게 글을 보냈다(리드 쪽 긱 기록의 `answered_ask`가 그 ask 커밋): 그 ask 는 리드 차례가 아니고 긱 쪽 상태(일함·쉼·확인 창)로 본다 — 리드 턴 끝 훅·지켜보기도 같은 답. `fix_sent` — 마지막 단계가 check 이고 리드가 그 check 뒤 `coding-job send`로 작업 긱에게 글을 보냈다(리드 쪽 긱 기록의 `fix_sent`가 그 check 커밋): 검증이 실패했으면 긱이 고칠 차례로 본다(위 "차례"의 `verify` 줄). `reason` — 할 일의 `lead_actions` 열쇠(없으면 null), `prompt` — 확인 창이 먼저인 역할(`work`·`review`, 아니면 null). 판정 순서·경우 표는 위 "차례". `waiting_for` — `{work, review}` 확인 창 이름 또는 null. `on_resume` — `{turn, reason}`: 내려간 작업 긱을 다시 띄우면 볼 차례(같은 판정에 pause 표시를 걷고 작업 긱을 쉼으로, 계정 어긋남은 다시 띄우며 풀리니 뺀다) — `coding-job resume`이 첫 글을 고른다.
- `probe --rules <파일> --worktree <긱 작업 경로> --home <긱 홈> [--verify-root <자리>] [--session <역할>=<세션 id>]…` → 긱 쪽 사실만 `{"flow","lead","worktree","branch","tip","steps":[…, title],"rebase","work","review","command": {"work","review"},"verify","transcript": {"work","review"},"pass_stale"}`(`command` — 그 긱이 하위 명령을 돌리는 중인가: 세션 등록의 `status`가 `shell`이거나 긱 claude 바로 아래에 제 프로세스 묶음에서 도는 자식이 살아 있으면 참, 긱이 없으면 null. claude 의 묶음에 붙은 자식(MCP 서버·caffeinate)은 거른다 — 실측은 coding-tools `.agents/decisions.md`. 대화 기록 크기 바이트, 세션을 안 주거나 기록이 없으면 null. `pass_stale` — 마지막 단계가 pass 이고 그 본문의 코드 트리가 지금 머리와 다르면 참, 같으면 거짓, 그 밖 null). 리드 쪽 기록·마더 지문은 보지 않는다 — 긱이 있는 기기에서 돌아(coding-job 이 실행 앞머리 너머로 부른다) 그 기기의 긱 세션 등록·검증 기록(`--verify-root` 아래)을 읽는다.
- `can --rules <파일> --worktree <긱 작업 경로> --step <단계>` → `{"ok", "problems", "seen"}` — 단계 사슬만(관문 빼고).

## 리드에 거는 법

coding-tools 플러그인 꼭대기의 `src/hooks/hooks.json`(플러그인 훅 꼴, `${CLAUDE_PLUGIN_ROOT}` = `plugins/coding-tools`, 명령은 `${CLAUDE_PLUGIN_ROOT}/src/scripts/guard/main.py`)의 Stop 훅(`lead-stop`)과 PreToolUse 훅(Bash, `lead-pre-tool`) 둘(명령 규칙 훅은 agents 플러그인 hooks.json). 플러그인으로 설치하지 않고 쓸 때 리드 설정에 거는 줄은 `plugins/coding-tools/src/skills/coding-job/SKILL.md`. 긱의 훅은 여기 두지 않는다: 흐름이 긱을 띄울 때 `--settings`로 얹는다(플러그인 설치 없이 걸린다).

## 알려진 틈

훅과 금지 목록은 같은 사용자 권한 안의 약속이다(OS 경계가 아니다). 긱 지시는 "막힌 것을 돌아가지 않는다"를 적는다. 지금 보지 못하는 것:

- **인터프리터의 파일 쓰기**: `python3 x.py`·`node x.js`·`make`·시험 실행기 같은 프로그램 안에서 쓰는 파일과 부르는 git 은 보지 않는다(`-c`/`-e` 코드와 heredoc 표준 입력만 낱말로 본다 — 띄우는 길·`git`·막힌 하위 명령이 함께 있으면 막음. ruby·perl 의 백틱 실행은 못 가린다). 인터프리터 스크립트 파일 내용은 읽지 않는다(셸 스크립트만 읽는다).
- **다시 정한 PATH 로 셸 아닌 명령 부르기**: `PATH=/tmp/x:$PATH git status`처럼 셸이 아닌 명령은 PATH 를 다시 정해도 막지 않는다(가짜 `git`이 돌 수 있다 — 아래 "다른 이름의 링크로 git 부르기"와 같은 틈, 경로로 실행하는 인터프리터 파일과 같은 수준). 셸·믿는 스크립트 실행만 막는다(위 "환경을 다시 정한 명령").
- **이름을 만들어 부르기**: 명령 이름이 변수·치환이면 뒤 낱말에 막힌 git 하위 명령이나 `commit`이 있을 때만 막는다(`$G push`). 그 밖(`$G -C <밖> add`, `alias`·셸 함수로 감싸기, 다른 이름의 링크로 git 부르기)은 못 가린다.
- **이 목록에 없는 쓰기 명령**: 위 "셸 쓰기 대상"에 없는 프로그램(`patch`·`git apply --directory`·`cpio`·`7z` 등)의 대상은 보지 않는다(리뷰 긱은 `patch`를 명령째 막는다).
- **변수 지정 추적**: `D=/x; cd $D`처럼 앞에서 지정한 변수는 따라가지 않고 "풀 수 없음"으로 막는다(덜 막는 틈이 아니라 더 막는 쪽).
- **파이프로 받는 셸**만 막고, 셸이 읽는 파일이 훅 판정 뒤 바뀌는 경우(판정과 실행 사이)는 못 막는다.
- **믿는 스크립트가 하는 일**: 목록의 스크립트 안의 쓰기는 보지 않는다 — 그 스크립트가 엉뚱한 데(리드 작업 경로·홈) 쓰면 못 막는다. 목록에는 쓰는 자리가 긱 자기 작업 경로·임시 폴더뿐인 스크립트만 둔다(기기 자리 목록도 같다 — 예: 단위 잠금이 홈 아래 잠금 파일을 쓰는 것은 스크립트 몫이라 보지 않는다). 감싼 명령의 판정은 인자 자리마다 다시 푸는 최선의 읽기라, 스크립트가 인자를 가공해 부르는 꼴(인자를 이어 붙여 `eval` 등)은 못 가린다. git 명령(`git rm`·`git apply`·`git stash pop` 등)으로 긱 쪽 사본을 바꾸는 것은 쓰기로 보지 않지만, 바뀐 사본은 리드 것과 내용이 달라 믿지 않는다.
- **흐름이 건 리베이스의 예외**: 충돌을 푸는 동안 긱이 고르는 내용(어느 쪽을 남기는지)은 보지 않는다 — 결과는 `check`·`pass`·`merge`의 끝 확인과 검증이 본다. 긱이 리베이스 중에 `git commit`을 손으로 하면 사슬 판정이 리베이스 중의 HEAD로 돌아 대개 막힌다(풀 때는 `--continue`만 쓴다). 작업 긱의 금지 목록(접두어 일치)은 `rebase --continue`와 시작하는 리베이스를 가르지 못해 `rebase`·`checkout`을 통째로 막지 않고 시작하는 꼴(`--skip`·`-i`·`--onto`·`checkout -b` 등)만 막는다 — 나머지는 이 훅 하나가 지킨다. 표지는 흐름이 다음 `rebase`·`merge` 때 치우므로, 그 사이 같은 `onto`로 진행 중인 리베이스가 다시 생기면(긱은 새 리베이스를 시작하지 못한다) 예외가 다시 열린다.
- **표지 없는 긱**: 표지(`--gig-worktree`) 전에 띄운 긱은 세션이 시작한 자리(`CLAUDE_PROJECT_DIR`)로 긱을 안다 — 그 값을 훅 프로세스에 주지 않는 Claude Code 에서는 옛 판정(cwd) 그대로라, cwd 가 안쪽 저장소·작업 경로 밖이면 울타리가 꺼진다(시험 `test_without_anchor_or_start_dir_cwd_decides`가 못 박는다). 다시 띄우면 표지가 실린다. 다른 기기의 guard 가 표지를 모르는 옛 판이면 흐름은 표지를 싣지 않고 notices 에 한 줄 남긴다(그 긱은 그 기기 guard 의 옛 판정 — cwd — 그대로, 모음을 올린 뒤 다시 띄운다).
- **리드 쪽**은 강제 삭제만 본다. 리드가 흐름 밖 다른 길(손으로 `.git/refs` 지우기, 인터프리터)로 지우는 것은 못 막는다. 흐름이 열린 적 없는 저장소는 판정하지 않는다.
