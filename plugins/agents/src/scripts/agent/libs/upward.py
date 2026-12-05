"""플러그인 밖 세션(손으로 띄운 윗선)에 닿기 — 세팅 파일 agents.agent.sessions 의 세션 가리킴 표.

표: {이름: {"home": <그 세션의 Claude 홈>, "session": <등록 이름>, "folder"?: <그 세션의 작업 경로>, "machine"?: <그 홈이 있는
기기>}}. 쓰는 곳 셋 — ① 부모가 손 세션(hierarchy 의 kind session)일 때 그 부모에게 보내기(send --upward·확인 창 알림) ② send 가 받는
쪽 플러그인 에이전트를 못 찾았을 때의 다른 길 ③ agent start·adopt 가 부른 손 세션의 이름 찾기(libs/parent.py — 지금 Claude 홈이
맞는 가리킴).

보내기(to_session): 부를 때마다 그 홈의 Claude 등록에서 이름이 같고 살아 있는 것을 agent-home live 로 찾아(folder 면 그 작업 경로의
것만) 그 messagingSocketPath 에 worker-thread send 로 쓴다 — 플러그인 에이전트에 보내는 send 와 같은 코드, 같은 글 꼴(보내는 쪽은
--from 그대로, 꾸며 낸 칸 없음). machine 이면 그 기기의 실행 앞머리(place workspace root 의 exec — place 가 아는 닿는 길) 너머에서
찾고 쓴다. 살아 있는 것이 하나가 아니면 홈·이름·찾은 수를 알리고 멈춘다.

옛 칸 agents.agent.upward(윗선 길 — 명령 꼴 argv 틀·세션 가리킴)는 걷었다(윗선은 이제 에이전트마다의 부모 기록). 읽지 않고,
config check 와 못 찾았을 때의 글이 옮길 곳을 알린다(OLD·moved).
"""
import json

from agent.libs import packages, settings
from libs.errors import Stop

KEY = "sessions"
WHERE = "%s.%s" % (settings.WHERE, KEY)
OLD = "upward"
OLD_WHERE = "%s.%s" % (settings.WHERE, OLD)
LOCAL = ["sh", "-c"]  # 이 기기의 실행 앞머리
POINT_KEYS = ("home", "session", "folder", "machine")
HINT = "플러그인으로 띄우지 않은 세션이면 세팅 %s 에 세션 가리킴({\"home\", \"session\"})을 둔다" % WHERE
FELL_BACK = "플러그인 에이전트 %%s 가 돌고 있지 않아 세팅 %s 의 세션 가리킴으로 보냈다(소켓 %%s)" % WHERE


def is_point(value):
    return isinstance(value, dict)


def _abs(value):
    return isinstance(value, str) and value.startswith("/") and "\n" not in value


def point_ok(value):
    if not is_point(value) or not set(value) <= set(POINT_KEYS) or not _abs(value.get("home")):
        return False
    if not isinstance(value.get("session"), str) or not value["session"].strip():
        return False
    if "folder" in value and not _abs(value["folder"]):
        return False
    return "machine" not in value or (isinstance(value["machine"], str) and bool(value["machine"].strip()))


def problems(table):
    """sessions 칸의 꼴 검사 — (이름마다 "있음"·"꼴 틀림", 문제 글 목록). 값의 글자(자리)는 내지 않는다."""
    shown, found = {}, []
    if not isinstance(table, dict):
        return shown, ["%s 는 이름 → 세션 가리킴(JSON 객체)의 JSON 객체여야 한다" % KEY]
    for name, value in table.items():
        ok = point_ok(value)
        shown[name] = "있음" if ok else "꼴 틀림"
        if not ok:
            found.append("%s.%s: 세션 가리킴은 home(절대 경로)·session(빈 글 아님)이 꼭, folder(절대 경로)·machine 은 골라서 — "
                         "다른 칸은 없다" % (KEY, name))
    return shown, found


def moved(old):
    """옛 칸 upward 를 만났을 때의 글 하나 — 세션 가리킴은 sessions 로 옮기고, 명령 꼴은 지운다(이름만 — 자리 글자는 내지 않는다)."""
    if not isinstance(old, dict):
        return "%s 는 걷었다 — 지운다(윗선은 이제 에이전트마다의 부모 기록 — agent parent)" % OLD_WHERE
    points = sorted(name for name, value in old.items() if is_point(value))
    others = sorted(name for name, value in old.items() if not is_point(value))
    parts = ["%s 는 걷었다(윗선은 이제 에이전트마다의 부모 기록 — agent parent)" % OLD_WHERE]
    if points:
        parts.append("세션 가리킴 %s 는 꼴 그대로 %s 로 옮긴다" % (", ".join(points), WHERE))
    if others:
        parts.append("명령 꼴(argv 틀) %s 는 지운다(쓰는 길이 없다 — 다른 기기의 세션은 세션 가리킴의 machine)" % ", ".join(others))
    parts.append("그 뒤 %s 칸을 지운다" % OLD)
    return " — ".join(parts)


def _section():
    try:
        _, section = settings.load()
    except Stop:
        return {}
    return section if isinstance(section, dict) else {}


def table():
    """sessions 칸(없거나 꼴이 틀리면 빈 것). 세팅 파일이나 agents.agent 칸이 없어도 빈 것."""
    value = _section().get(KEY)
    return value if isinstance(value, dict) else {}


def point_for(name):
    """이름의 세션 가리킴(꼴이 맞을 때만), 없으면 None."""
    value = table().get(name)
    return value if point_ok(value) else None


def missing(name):
    """세션 가리킴이 없을 때의 글 — 옛 칸에 그 이름이 있으면 옮기라고 덧붙인다."""
    old = _section().get(OLD)
    why = "세팅 %s 에 %s 의 세션 가리킴이 없다(또는 꼴이 틀렸다 — config check)" % (WHERE, name)
    if isinstance(old, dict) and name in old:
        why += " — 옛 칸 %s 에 있다: %s" % (OLD_WHERE, moved(old))
    return why


def live(point):
    """그 세션 가리킴의 홈에서 이름이 같고 살아 있는 등록들(agent-home live 의 답 — found·sessions)과 그 기기의 실행 앞머리(JSON 글).
    보내기와 agent state 의 손 세션 가리기가 같이 쓴다."""
    machine = point.get("machine")
    prefix = packages.ok("workspace", ["root", "--machine", machine])["exec"] if machine else LOCAL
    if not prefix:
        raise Stop("그 기기(%s)로 명령을 돌릴 길이 없다" % machine)
    prefix = json.dumps(prefix)
    seen = packages.ok("agent-home", ["live", "--home", point["home"], "--name", point["session"]]
                       + (["--cwd", point["folder"]] if point.get("folder") else []) + ["--exec-prefix", prefix])
    return seen, prefix


def to_session(to, point, text, sender):
    """세션 가리킴으로 보낸다 — 그때 살아 있는 등록 하나의 소켓에 worker-thread send. 결과의 sent 는 소켓에 썼다는 것뿐이다."""
    if not sender:
        raise Stop("세션 가리킴으로 보낼 때는 --from 이 꼭 있어야 한다(보내는 쪽 이름을 꾸며 내지 않는다)")
    if not text or not text.strip():
        raise Stop("보낼 글이 비었다")
    machine = point.get("machine")
    seen, prefix = live(point)
    where = "홈 %s%s%s" % (point["home"], " · 작업 경로 %s" % point["folder"] if point.get("folder") else "",
                          " · 기기 %s" % machine if machine else "")
    if seen["found"] != 1:
        raise Stop("%s 의 세션을 고르지 못했다 — %s 에서 이름 %s 로 살아 있는 세션 %d개%s"
                   % (to, where, point["session"], seen["found"],
                      "(둘 이상이면 추측하지 않는다 — folder 로 좁힌다)" if seen["found"] > 1 else ""))
    row = seen["sessions"][0]
    if not row.get("socket"):
        raise Stop("%s 의 세션(pid %s, %s)이 받은 편지함 소켓을 등록에 적지 않았다" % (to, row["pid"], where))
    body = "[%s → %s] %s" % (sender, to, text)
    got = packages.ok("worker-thread", ["send", "--socket", row["socket"], "--text", body, "--from", sender,
                                        "--exec-prefix", prefix])
    return {"to": to, "from": sender, "upward": True, "route": "upward-session", "sent": got["sent"],
            "msg_id": got["msg_id"], "socket": row["socket"],
            "session": {"home": point["home"], "name": row["name"], "pid": row["pid"], "machine": machine},
            "chars": len(body), "notices": []}
