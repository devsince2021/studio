# 3d-modeling-tools — 3D 모델링 도구

캐릭터·제품·소품에 쓰는 범용 3D 모델링 절차를 스킬로 담는다. 길잡이 `design-3d`가 단계 스킬 일곱을 차례대로 잇는다 — `design-3d` → `design-3d-grammar`(조형 문법) → `design-3d-concept`(2D 기준 원화) → `design-3d-turnaround`(턴어라운드와 치수) → `design-3d-blockout`(기본 메시) → `design-3d-sculpt`(세부 조형) → `design-3d-lookdev`(재질과 조명) → `design-3d-deliver`(비교와 전달). 요청한 구간만 돌고, 단계마다 따로 부를 수도 있다. 스크립트·훅이 없는 스킬 문서뿐이고, 다른 플러그인을 부르지 않는다.

## 설치

```
/plugin install 3d-modeling-tools --marketplace devsince2021/studio
/plugin install 3d-modeling-tools@studio
```

첫 줄은 모음 등록까지 한 번에 한다(Claude Code 2.1.275 이상). 둘째 줄은 `/plugin marketplace add devsince2021/studio`로 모음을 등록한 뒤의 꼴이다. 셸 명령·다른 Claude 홈에 깔기·의존 플러그인·업데이트와 지우기는 [모음 README](../../README.md#install).

## 스킬

| 스킬 | 한 줄 |
|---|---|
| `design-3d` | 조형 문법·2D 원화에서 캐릭터·제품·소품 3D 모델을 만들거나 고칠 때 아래 일곱 단계 스킬 가운데 필요한 구간을 잇는다 |
| `design-3d-grammar` | 1. 조형 문법 — 대상의 용도와 디자인 자료에서 형태·재질·배제 규칙을 도출하거나 있는 문법을 해석한다 |
| `design-3d-concept` | 2. 2D 기준 원화 — 문법을 적용한 대표 2D 시안을 만들거나 후보에서 기준 원화를 정한다 |
| `design-3d-turnaround` | 3. 턴어라운드와 치수 — 여러 시점의 그림을 준비하고 공통 배율로 모델링 치수를 읽는다 |
| `design-3d-blockout` | 4. 기본 메시 — 무채색 기본 메시를 만들거나 실루엣·비례를 고친다 |
| `design-3d-sculpt` | 5. 세부 조형 — 곡면·이음선·결합부·얼굴 같은 특정 부위를 다듬고 대안을 견준다 |
| `design-3d-lookdev` | 6. 재질과 조명 — 원화의 색·재질·조명을 입히고 렌더와 실시간 뷰어의 인상 차이를 맞춘다 |
| `design-3d-deliver` | 7. 비교와 전달 — 편집 원본·GLB·비교 렌더로 전달하거나 있는 3D 뷰어의 시안을 갱신한다 |

`design-3d`가 단계 스킬을 상대 링크(`../design-3d-<단계>/SKILL.md`)로 가리킨다. 제작 도구·출력 형식은 쓰는 사람이 정한 것을 따르고(예는 Blender), 경로·단위·판 이름·뷰어 주소는 그 프로젝트에서 찾는다.

## 의존

없음. 스크립트·훅·세팅 칸이 없다. 이미지 생성·Blender 같은 제작 도구는 쓰는 사람의 환경에 있는 것을 쓴다.

## 검증 안 된 것

시험(`sh .agents/tools/test.sh 3d-modeling-tools`)은 글로 된 약속만 본다 — 스킬 여덟의 앞머리(`name`이 폴더 이름), `design-3d` 단계 표가 단계 스킬 일곱을 차례대로 가리키는지, 상대 링크가 닿는지, 날짜·지시 흔적이 없는지. 아래는 Claude 를 실제로 돌려야만 볼 수 있어 시험하지 않는다.

- 요청한 구간만 도는지, 고른 판에서 시작하는지, 같은 카메라로 견주며 한 번에 가설 하나만 바꾸는지.
- 이미지 생성·Blender 실행·GLB 내보내기·뷰어 갱신이 실제로 되는지.
