class Stop(Exception):
    """멈춰야 하는 경우. 입구가 메시지를 알리고 종료 코드 2로 끝낸다. result(dict)를 주면 입구가 그것을 결과 JSON(error 칸
    더함)으로 stdout 에도 낸다 — 멈추기 전에 이미 한 일(남긴 커밋·띄운 검증의 pid·기록 자리)을 알리려고."""

    def __init__(self, message, result=None):
        super().__init__(message)
        self.result = result
