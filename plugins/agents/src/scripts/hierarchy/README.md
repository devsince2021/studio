# hierarchy — 에이전트 사이의 위아래(부모)

에이전트 사이의 위아래를 맡아 두는 안쪽 부품이다. 지금은 **부모 하나만** 둔다 — 자식·형제·이웃은 적지 않는다(꼴만 열어 둔다: 파일 꼭대기의 다른 칸은 읽은 그대로 남긴다). 부르는 쪽은 `agent` 하나다(경계 3). 쓰는 법은 agent 스킬 "부모와 윗선".

- **기록 자리는 건네받는다.** `agent`가 `agent-home show`의 `records`(그 홈의 기록 자리 — 홈의 꼴은 agent-home 이 안다)를 받아 `--records`로, 그 기기의 실행 앞머리를 `--exec-prefix`로 건넨다. 이 패키지는 그 자리가 누구의 홈인지, 부모에게 어떻게 닿는지(세팅의 세션 가리킴·소켓)를 모른다.
- **읽고 쓰는 것은 이 패키지뿐**이다 — 그 파일을 agent-home 은 홈의 오래 남는 기록(세션 기록이 아닌 기록 파일)으로 통째로 옮겨 담을 뿐(move·restore) 열지 않는다.
- 세팅 파일을 읽지 않는다(칸이 없다). 조절 값도 없다.

## 기록

`<기록 자리>/hierarchy.json` 한 파일:

```json
{"parent": {"name": "<부모 이름>", "machine": "<부모가 있는 기기>", "kind": "agent|session",
            "created_by": "<적은 쪽 — 예: agent start>", "created_at": "<로컬 ISO 8601>"}}
```

- `kind`: `agent` — 플러그인 에이전트(이름 = 작업 경로 이름, 그 기기에서), `session` — 플러그인 밖 세션(손으로 띄운 윗선 — `agent`가 세팅의 세션 가리킴 표에서 이름으로 찾는다).
- 쓰기는 같은 폴더의 임시 파일에 쓴 뒤 이름 바꾸기로 갈아 끼운다. 기록 자리가 없으면 만들되 그 위 폴더(홈)는 만들지 않는다.
- 깨진 기록(JSON 아님·꼴 틀림)은 읽을 때 멈춘다(종료 2) — 추측하지 않는다.

## 명령

모두 `--records <기록 자리(절대 경로)> --exec-prefix <JSON 배열>`을 받고, 결과는 표준 출력 JSON 하나, 실패는 종료 2와 표준 오류 `hierarchy: <까닭>`.

| 명령 | 하는 일 | 결과 |
|---|---|---|
| `parent get` | 부모 기록 보기 | `{"file", "found", "parent"}`(없으면 `parent` null) |
| `parent set --name <이름> --machine <기기> --kind <agent\|session> --by <적은 쪽>` | 부모를 적는다(있으면 바꾼다) | `{"file", "parent", "replaced"}`(바꾼 옛 것 또는 null) |
| `parent remove` | 부모 기록을 지운다(남은 칸이 없으면 파일째) | `{"file", "removed", "parent"}` |

값(`--name`·`--machine`·`--by`)은 비지 않은 한 줄, 앞뒤 빈칸 없음.

## 시험

`test/scripts/hierarchy/test_hierarchy.py` — 임시 자리에서 진짜 입구를 부른다. 다른 기기는 가짜 `ssh`. 소스 검사가 다른 패키지·세팅·홈 꼴을 가리키지 않는지 본다.
