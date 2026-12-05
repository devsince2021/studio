# 설계 검토 — plan-review (리뷰 긱)

## 할 일

1. 리뷰어 지시문(첫 지시의 아래쪽)을 따라 `{folder}/requirements.md`·`{folder}/plan.md` 와 코드를 읽는다.
2. `{folder}/plan-review.md` 를 지시문의 보고 꼴 그대로 쓴다(지적 `- P1 · 꼭|좋음 · …`, 없으면 `- 없음`).
3. `git add {folder}/plan-review.md` 뒤 커밋 `{flow} plan-review: <판정 한 줄>`. 이 파일 밖은 쓰지도 커밋하지도 않는다.

## 다음

`plan-review` 를 남겼으면 턴을 끝낸다 — 리드에게 따로 보내지 않는다(리드 쪽 지켜보기가 알린다). 막혀서 검토를 끝낼 수 없으면 `{folder}/asks.md` 에 묻는 글을 덧붙여 `git add {folder}/asks.md` 뒤 `{flow} ask: <한 줄>` 로 커밋하고 멈춘다.
