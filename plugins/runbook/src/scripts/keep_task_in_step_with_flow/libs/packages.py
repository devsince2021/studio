"""이 케이스가 부르는 축의 입구 — tasks 의 task(list), coding-tools 의 coding-job(state·whoami). 입구 명령으로만 부른다(import 하지
않는다 — 경계 4). 플러그인 찾기는 공용 자리 libs/axes.py 한 벌."""
import json

from libs import axes
from libs.errors import Stop

AXES = {"task": ("tasks", "task"), "coding-job": ("coding-tools", "coding_job")}  # 부르는 이름 → (플러그인, 패키지 폴더)


def entry(package):
    plugin, folder = AXES[package]
    return axes.entry(plugin, folder)


def ok(package, args, cwd=None):
    """JSON 결과. 실패하면 그 입구가 낸 까닭으로 멈춘다. 플러그인이 없으면 axes.Missing."""
    code, out, err = axes.run(entry(package), args, cwd=cwd)
    if code != 0:
        raise Stop(err.strip() or "%s %s 실패(종료 코드 %d)" % (package, args[0], code))
    try:
        return json.loads(out)
    except ValueError:
        raise Stop("%s %s 의 출력이 JSON 이 아니다: %s" % (package, args[0], out.strip()[:300]))


def coding_job_tail():
    """명령 글에서 coding-job 입구를 알아보는 꼬리 — '<…>/coding_job/main.py'."""
    return "/%s/main.py" % AXES["coding-job"][1]
