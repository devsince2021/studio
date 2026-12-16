# 코드 검토 — review (작은 흐름: 리뷰어 하나)

## 할 일

1. 하위 에이전트 리뷰어 **하나**를 띄운다(읽기만, `subagent_type: reviewer`·`model: opus` — 다른 역할·model 이면 훅이 막는다). 작은 흐름은 설계 검토를 건너뛰었으니 이 리뷰어가 설계 커밋(`{flow} plan:`)도 함께 본다. 지시는 아래 지시문을 **그대로** 넘긴다(고쳐 쓰지 않는다 — 값은 끝의 `## 값` 에 이미 있다). 보고는 `{folder}/reviewers/single.md` 에 원문 그대로 남는다.
2. 기다리는 동안 `{folder}/retro.md`(틀 `{templates}/retro.md`) `## 끝 검증` 에 돌린 가벼운 검사(돌리기·결과 정리는 `runner`·`sonnet` 에 맡겨도 된다)를 `- <명령> → <결과>` 로 적고 `## 요구 대조` 초안을 쓴다.
3. 보고가 오면 지적을 모두 `{folder}/review.md`(틀 `{templates}/review.md`) `## 지적` 에 옮긴다 — `- S1 · 꼭|좋음 · <내용>`(되풀이 검토면 이어지는 번호). 없으면 `- 없음`.
4. 커밋 `{flow} review: <판정 한 줄>`.

## 다음

고칠 것이 있으면 `python3 {flow_main} step fix`, 없으면 `review.md` `## 처리` 를 `- 없음` 으로 두고 `step done`.

이 흐름이 계약·인터페이스·proto·마이그레이션·빌드 설정을 바꿨으면 done 관문(small-allowed)이 막는다 — 그때는 `{folder}/asks.md` 에 묻는 글을 덧붙여 `{flow} ask: …` 로 커밋하고 멈춘다(리드가 `coding-job size {flow} normal` 로 올려 설계 검토·둘째 리뷰어를 돌린다).

## 리뷰어 지시문 — 작은 흐름 (`{single_file}`)

```
{single_prompt}
```
