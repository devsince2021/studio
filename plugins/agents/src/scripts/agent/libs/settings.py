"""스튜디오 세팅 파일에서 이 패키지의 칸 `agents.agent` 만 읽는다 — 찾는 약속(찾는 차례·읽기)은 플러그인 공용 `libs/settings.py` 한 벌을
같이 쓰고, 칸은 여기 KEYS 로 정해 자기 칸만 준다(남의 칸은 읽지도 알지도 않는다).

칸: `sessions` — 이름 → 세션 가리킴(플러그인으로 띄우지 않은 손 세션의 홈·등록 이름 — libs/upward.py: 부모가 손 세션일 때 닿는 길·
부른 손 세션 찾기). `carry` — move 가 작업 경로와 함께 옮길 자리(작업 경로 기준 상대 경로 목록 — libs/carry.py). `areas` — 에이전트마다 맡는 자리(모든 도구에 또는 도구별)와 더 막을
자리(영역 울타리 — libs/area.py). `adopted` — 들인 에이전트(libs/adopt.py). `handoff_prompt`·`handoff_wait_seconds` — 교대 직전 인계 한 턴의 글·상한(libs/handoff.py). `work_wait_seconds` — 내리기 전 살아 있는
일(하위 에이전트·백그라운드 셸)을 기다리는 상한(libs/work.py). 쓰는 프로젝트의 사정(세션 자리·운영 기록 자리)이라 플러그인에 박지 않고 세팅 파일로 받는다(경계 8).
옛 칸 `upward`(윗선 길)는 걷었다 — config check 가 옮길 곳을 알린다.
"""
from libs import settings as studio

KEYS = ("agents", "agent")
WHERE = ".".join(KEYS)
SKELETON = {}  # 빈 뼈대의 이 칸 — 칸들(sessions·carry·adopted·handoff_*·work_wait_seconds)은 모두 골라서라 비워 둔다(adopted 는 adopt 가 쓴다)


def skeleton():
    """세팅 꼭대기부터 이 칸까지의 빈 뼈대."""
    value = dict(SKELETON)
    for key in reversed(KEYS):
        value = {key: value}
    return value


def load():
    """(경로, 자기 칸의 값). 칸이 없으면 멈춘다."""
    return studio.load(KEYS)
