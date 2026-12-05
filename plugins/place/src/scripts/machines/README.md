# machines (안쪽 부품 설명)

이 패키지의 관리 명령(`add`·`remove`·`show`·`whoami`)은 `src/skills/machines/SKILL.md`, 세팅 칸 안내(`config example`·`config check`)는 `src/skills/settings/SKILL.md`. `config skeleton`은 이 칸의 빈 뼈대(`{"place": {"machines": {}}}` — 세팅 파일을 읽지 않는다)로, `workspace skeleton`이 모아 agents 의 `agent adopt`가 세팅 파일이 없을 때 쓴다. 이 문서는 다른 패키지가 부르는 쓰임을 만드는 사람용으로 적는다. 에이전트가 직접 부르지 않는다.

기기 목록은 스튜디오 세팅 파일(`<본 저장소>/.claude/studio.local.json`)의 `place.machines` 칸이다. 이 패키지는 그 칸만 읽고(`libs/settings.py` — 찾는 차례는 `STUDIO_SETTINGS` → cwd가 든 git 저장소의 본 저장소 자리), `add`·`remove`는 그 칸만 고쳐 쓴다(나머지 칸은 그대로, 권한 0600, 커밋하지 않음).

## 다른 패키지가 부르는 명령

| 명령 | 하는 일 |
|---|---|
| `show <기기>` | 기기 하나면 설정 값에 `exec`·`exec_error` 칸을 덧붙여 낸다(아래). `exec`는 명령이 아니라 이 칸이다 |
| `run <기기> -- <명령…>` | 그 기기에서 명령을 실행. 표준 출력·오류·종료 코드를 그대로 돌려준다 |

- 실행 앞머리(`show <기기>`의 `exec`): 지금 기기에서 그 기기로 명령을 돌리는 방법. **앞머리 argv 뒤에 셸 한 줄을 붙여 실행하면 그 기기에서 그 한 줄이 돈다.** 지금 기기면 `["sh","-c"]`, 다른 기기면 ssh argv(대상 `user@host`까지). 그 기기의 `bin`이 비어 있지 않으면 한 줄이 그 경로를 `PATH` 앞에 둔 채로 돈다: 다른 기기면 ssh argv 끝에 `PATH=<bin…>:"$PATH"; export PATH;` 한 낱말이 더 붙고, 지금 기기면 `["sh","-c","PATH=<bin…>:\"$PATH\"; export PATH; eval \"$1\"","sh"]`(붙인 한 줄이 `$1`). 다른 기기이고 그 기기의 `init`(명령 앞에 먼저 돌 셸 한 줄)이 있으면 ssh argv 와 `bin` 낱말 사이에 `eval '<init>' || { printf 'machines: %s 기기의 init 이 실패했다(종료 코드 %s) — 명령을 돌리지 않았다\n' <기기> "$?" >&2; exit 125; };` 한 낱말이 더 붙는다 — 차례는 init → bin → 한 줄(세팅에 적은 `bin`이 init 이 잡은 `PATH`보다 앞선다). `init`에 줄바꿈이 있으면 앞머리를 내지 않는다(`exec_error`, `run`은 멈춤). 지금 기기에는 `init`을 붙이지 않는다(부르는 세션의 환경 그대로 — init 은 그 기기에 ssh로 들어오는 비대화 셸을 위한 값이다). 다른 기기에서는 그 기기 사용자의 셸(맥은 zsh)이 한 줄을 읽으므로, 한 줄은 `shlex.quote`로 감싼 낱말만으로 짠다(필요하면 `sh -c '<스크립트>'`를 그렇게 감싸 넣는다). 길이 없거나 지금 기기를 가릴 수 없으면 `show`는 멈추지 않고 `exec`를 null, `exec_error`에 까닭을 둔다. 설정 파일에는 이 칸이 없다.
- `run`: 같은 앞머리에 명령을 한 줄로 붙여 실행한다(`libs/reach.py` 한 곳에서 계산). 다른 기기면 설정 값으로 ssh를 짠다(키는 `from[지금 기기].key`, `from`의 host/port가 있으면 그 값, `via`가 있으면 그 기기를 거친다). 비밀번호를 묻지 않고(BatchMode), 접속 시간 제한 10초. 대상 `user`·`host`는 짜기 전에 꼴을 다시 보고(영문·숫자·`._-`이고 `-`로 시작하지 않음, 또는 IP 주소 — 아니면 멈춘다), 대상 앞에 `--`를 둔다. `~/.ssh/config`는 쓰지 않는다.

## 멈추는 경우 (종료 코드 2)

- 설정에 없는 기기
- 지금 기기에서 그 기기(또는 거쳐 가는 기기)로 가는 길이 `from`에 없다 — "길이 없다"
- 지금 기기가 하나로 가려지지 않는다 — "내가 어느 기기인지 알 수 없다" (`remove`도 지금 기기를 알아야 하므로 같이 멈춘다)
- 세팅 파일을 못 찾음·JSON이 아님·`place.machines` 칸이 없거나 `{기기 이름: 기기}` 꼴이 아님

시험은 임시 세팅 파일을 `STUDIO_SETTINGS`로 가리키거나, 임시 git 저장소(+워크트리)의 `.claude/studio.local.json`을 cwd로 찾게 한다.
