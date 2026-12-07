"""토큰 하나의 지금 사용률 재기.

재는 일은 따로 두는 부분(measure_api)이 하고 아래 결과 꼴을 돌려준다. 이 층은 그 결과를 그대로 쓴다.
measure_api 가 없는 판에서는 모든 토큰이 못 잼이다(칸 "reason" 에 까닭).

시험용: 환경 변수 AGENTS_AGENT_AUTH_USAGE_FILE 에 JSON 파일을 주면 재는 대신 그것을 쓴다. 꼴은 토큰 이름마다 결과 꼴
{토큰 이름: {"five_hour": {"used": 퍼센트, "reset": …, "status": …}, "seven_day": {…}, "status": …}}
(창 사용률이 하나라도 없으면 못 잼), {토큰 이름: {"state": "쓸 수 없음"}}, {토큰 이름: {"error": "…"}}(못 잼). 없는 이름도 못 잼.
칸 "sleep"(초)을 주면 그만큼 잔 뒤 답한다(느린 재기 — 판정 사이의 틈을 보는 시험).

결과 꼴:
    {"state": "잼" | "쓸 수 없음" | "못 잼",
     "five_hour": {"used": 퍼센트, "reset": "YYYY-MM-DD HH:MM", "status": 창 상태},
     "seven_day": {…}, "status": 전체 상태}
"""
import json
import os
import time

_API = os.path.join(os.path.dirname(os.path.abspath(__file__)), "measure_api.py")
_UNLOADED = object()
measure_api = _UNLOADED  # 재는 부분 — 처음 잴 때 불러온다(무거운 네트워크 모듈을 재지 않는 명령마다 불러오지 않게)


def _api():
    global measure_api
    if measure_api is _UNLOADED:
        try:
            from agent_auth.libs import measure_api as loaded
        except ImportError as e:
            # 파일이 없는 판이거나 패키지 밖에서 이 파일만 불렀을 때만 None — 파일 안의 import 오류는 그대로 드러낸다
            if os.path.exists(_API) and getattr(e, "name", None) not in ("agent_auth", "agent_auth.libs"):
                raise
            loaded = None
        measure_api = loaded
    return measure_api


FAKE_ENV = "AGENTS_AGENT_AUTH_USAGE_FILE"
NO_API = "이 판에는 사용률 재기가 없다"
WINDOWS = ("five_hour", "seven_day")

MEASURED = "잼"
UNUSABLE = "쓸 수 없음"
UNMEASURED = "못 잼"


def _empty(state):
    out = {"state": state, "status": None}
    for key in WINDOWS:
        out[key] = {"used": None, "reset": None, "status": None}
    return out


def _fake(row):
    """가짜 파일의 한 줄(결과 꼴) → 결과. 창 사용률이 하나라도 없으면 못 잼."""
    if row.get("state") in (UNUSABLE, UNMEASURED):
        return _empty(row["state"])
    out = {"state": MEASURED, "status": row.get("status")}
    for key in WINDOWS:
        window = row.get(key) or {}
        out[key] = {"used": window.get("used"), "reset": window.get("reset"), "status": window.get("status")}
        if out[key]["used"] is None:
            out["state"] = UNMEASURED
    return out


def measure(name, token):
    """토큰 하나를 잰다. 예외 글은 내지 않는다(토큰이 섞일 수 있다)."""
    fake = os.environ.get(FAKE_ENV)
    if fake:
        with open(fake, encoding="utf-8") as f:
            found = json.load(f).get(name)
        if found and found.get("sleep"):
            time.sleep(float(found["sleep"]))
        if not found or "error" in found:
            return _empty(UNMEASURED)
        return _fake(found)
    api = _api()
    if api is None:
        return dict(_empty(UNMEASURED), reason=NO_API)
    try:
        return api.measure(token)
    except Exception:  # noqa: BLE001  네트워크·시간 초과 등
        return _empty(UNMEASURED)
