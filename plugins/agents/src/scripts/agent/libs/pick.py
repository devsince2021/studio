"""기기 고르기 — reach --pick 이 후보 기기를 재어 덜 바쁜 기기 하나를 고른다(세팅 칸 `agents.agent.pick`).

agent-auth pick 이 정책으로 토큰을 고르듯, 일을 둘 기기를 지금 여유로 고른다. 사람이 기기를 주면(reach <기기>) 재지 않는다.

- 후보: 칸 `machines`(이름 목록 — 같을 때의 차례도 이것)를 주면 그것, 없으면 place 가 낸 기기 전부(세팅에 적힌 차례). 본 저장소
  자리(path)나 지금 기기에서 닿는 길(exec)이 없는 기기는 재지 않고 건너뛴다.
- 재기: 기기마다 그 기기의 실행 앞머리에 파이썬 한 줄(PROBE)을 붙여 동시에 돌린다 — CPU 수·1분 부하·단위 잠금 자리에서 잡힌 단위 수
  (`lock_dir` 아래 slot*/owner 하나가 단위 하나)·그 기기의 단위 수(`units_file` 의 정수 — 없거나 못 읽으면 1)·필요한 명령이 있는지.
  한 번의 상한은 조절 값 AGENTS_AGENT_PICK_TIMEOUT_SECONDS. 시험은 AGENTS_AGENT_PICK_PROBE_FILE(기기 → 잰 값 또는 {"error"})로
  바꿔 끼운다(재기 파일에 없는 기기는 닿지 않은 것).
- 건너뜀: 재지 못함(닿지 않음·파이썬 없음·꼴 틀림), 단위 꽉 참(held >= units), 필요한 명령 없음.
- 바쁨: max(잡힌 단위/단위 수, 1분 부하/CPU 수) — 소수 둘째 자리. 가장 낮은 기기, 같으면 차례가 앞선 기기.
- 못 고르면(모두 건너뜀) 지금 기기 — 까닭 한 줄. 칸 `enabled` 가 false 면 재지 않고 지금 기기(조용히 — picked.how "off").
"""
import json
import os
import shlex
import subprocess
import threading

from agent.libs import packages, settings
from libs import tuning
from libs.errors import Stop

KEY = "pick"
FIELDS = ("enabled", "machines", "lock_dir", "units_file")
EXAMPLE = {KEY: {"enabled": True,
                 "machines": ["<골라서: 후보 기기 이름 — 같을 때의 차례도 이것, 없으면 place 의 기기 전부>"],
                 "lock_dir": "<골라서: 단위 잠금 자리(그 아래 slot*/owner 하나가 단위 하나, ~ 는 그 기기의 홈) — 없으면 단위는 안 본다>",
                 "units_file": "<골라서: 그 기기의 단위 수를 적은 파일(정수 하나, ~ 는 그 기기의 홈) — 없거나 못 읽으면 1>"}}
TIMEOUT = "AGENTS_AGENT_PICK_TIMEOUT_SECONDS"  # 기기 하나를 재는 상한
PROBE_FILE = "AGENTS_AGENT_PICK_PROBE_FILE"  # 시험용 — 재기를 가짜 재기 파일로 바꿔 끼운다
# 그 기기에서 도는 재기 한 줄 — 인자: <lock_dir 또는 ""> <units_file 또는 ""> <필요한 명령…>. 표준 출력 JSON 한 줄.
PROBE = ("import glob,json,os,shutil,sys\n"
         "lock,units=sys.argv[1],sys.argv[2]\n"
         "got={'cpus':os.cpu_count(),'load1':os.getloadavg()[0],'held':None,'units':None,"
         "'has':{n:bool(shutil.which(n)) for n in sys.argv[3:]}}\n"
         "if lock:\n"
         " got['held']=len(glob.glob(os.path.join(os.path.expanduser(lock),'slot*','owner')))\n"
         " try:\n"
         "  got['units']=max(int(open(os.path.expanduser(units)).read().strip()),1) if units else 1\n"
         " except Exception:\n"
         "  got['units']=1\n"
         "print(json.dumps(got))\n")


def problems(section):
    """칸의 꼴 검사 — 문제 글 목록(config check)."""
    if KEY not in section:
        return []
    value = section[KEY]
    if not isinstance(value, dict):
        return ["%s 는 {\"enabled\", \"machines\", \"lock_dir\", \"units_file\"} 객체여야 한다" % KEY]
    found = ["%s.%s 는 모르는 칸이다" % (KEY, k) for k in value if k not in FIELDS]
    if "enabled" in value and not isinstance(value["enabled"], bool):
        found.append("%s.enabled 는 true·false 여야 한다" % KEY)
    names = value.get("machines")
    if names is not None and not (isinstance(names, list) and names and all(isinstance(n, str) and n for n in names)):
        found.append("%s.machines 는 기기 이름 목록이어야 한다" % KEY)
    for k in ("lock_dir", "units_file"):
        if value.get(k) is not None and not (isinstance(value[k], str) and value[k].strip()):
            found.append("%s.%s 는 빈 글이 아닌 자리여야 한다" % (KEY, k))
    return found


def configured():
    """이 칸 — 없으면 {}(기본: 켬·place 의 기기 전부·단위 안 봄). 꼴이 틀리면 멈춘다."""
    try:
        _, section = settings.load()
    except Stop:
        return {}
    if not isinstance(section, dict) or KEY not in section:
        return {}
    found = problems(section)
    if found:
        raise Stop("기기 고르기 세팅(agents.agent.pick)의 꼴이 틀렸다: %s" % "; ".join(found))
    return section[KEY]


def _measure_real(entry, conf, need, limit):
    argv = list(entry["exec"]) + [" ".join(shlex.quote(a) for a in ["python3", "-c", PROBE, conf.get("lock_dir") or "",
                                                                    conf.get("units_file") or ""] + list(need))]
    try:
        done = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              universal_newlines=True, timeout=limit)
    except subprocess.TimeoutExpired:
        return {"error": "%g초 안에 답이 없다" % limit}
    except OSError as error:
        return {"error": str(error)}
    if done.returncode != 0:
        return {"error": (done.stderr.strip().splitlines() or ["종료 코드 %d" % done.returncode])[-1][:200]}
    try:
        return json.loads(done.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"error": "재기 답의 꼴이 틀렸다"}


def _measure_all(entries, conf, need):
    """{기기: 잰 값 또는 {"error"}} — 가짜 재기 파일이 있으면 그것, 없으면 기기마다 동시에."""
    fake = os.environ.get(PROBE_FILE)
    if fake:
        try:
            with open(fake, encoding="utf-8") as f:
                table = json.load(f)
        except (OSError, ValueError) as error:
            raise Stop("가짜 재기 파일(%s)을 읽지 못했다: %s" % (PROBE_FILE, error))
        return {e["name"]: table.get(e["name"], {"error": "재기 파일에 없다"}) for e in entries}
    limit = tuning.seconds(TIMEOUT)
    got = {}

    def one(entry):
        got[entry["name"]] = _measure_real(entry, conf, need, limit)

    threads = [threading.Thread(target=one, args=(e,)) for e in entries]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    return got


def _judge(name, seen, need):
    """(바쁨 또는 None, 건너뛴 까닭 또는 None)."""
    if not isinstance(seen, dict) or "error" in seen:
        return None, "닿지 않음: %s" % (seen.get("error") if isinstance(seen, dict) else "꼴 틀림")
    try:
        cpus, load1 = int(seen["cpus"]), float(seen["load1"])
        held, units = seen.get("held"), seen.get("units")
        if cpus < 1:
            raise ValueError
    except (KeyError, TypeError, ValueError):
        return None, "닿지 않음: 재기 답의 꼴이 틀렸다"
    missing = [n for n in need if not (seen.get("has") or {}).get(n)]
    if missing:
        return None, "명령 없음: %s" % ", ".join(missing)
    busy = load1 / cpus
    if held is not None and units:
        if held >= units:
            return None, "단위 꽉 참(%s/%s)" % (held, units)
        busy = max(busy, float(held) / units)
    return round(busy, 2), None


def _line(m):
    if m["skip"]:
        return "%s 건너뜀(%s)" % (m["machine"], m["skip"])
    units = "" if m["held"] is None else ", 단위 %s/%s" % (m["held"], m["units"])
    return "%s %.2f(부하 %.2f/%s%s)" % (m["machine"], m["busy"], m["load1"], m["cpus"], units)


def choose(need=()):
    """(기기 이름, picked) — picked: {"machine", "how": measured|fallback|off, "why", "measured": [...]}."""
    conf = configured()
    listed = packages.ok("workspace", ["machines"])
    here = listed["current"]
    if conf.get("enabled") is False:
        return here, {"machine": here, "how": "off", "why": None, "measured": []}
    known = {m["name"]: m for m in listed["machines"]}
    names = conf.get("machines") or [m["name"] for m in listed["machines"]]
    measured, entries = [], []
    for name in names:
        entry = known.get(name)
        skip = ("세팅(place.machines)에 없는 기기" if entry is None else
                "본 저장소 자리(path)가 없다" if not entry.get("path") else
                "닿는 길이 없다: %s" % entry.get("exec_error") if not entry.get("exec") else None)
        measured.append({"machine": name, "busy": None, "cpus": None, "load1": None, "held": None, "units": None,
                         "skip": skip})
        if skip is None:
            entries.append(entry)
    seen = _measure_all(entries, conf, need)
    for m in measured:
        if m["skip"] is None:
            raw = seen.get(m["machine"])
            m["busy"], m["skip"] = _judge(m["machine"], raw or {"error": "답이 없다"}, need)
            if m["skip"] is None:
                m.update(cpus=raw["cpus"], load1=raw["load1"], held=raw.get("held"), units=raw.get("units"))
    ready = [m for m in measured if m["skip"] is None]
    said = ", ".join(_line(m) for m in measured)
    if not ready:
        why = "고를 수 있는 기기가 없어 이 기기(%s)에 둔다 — %s" % (here, said)
        return here, {"machine": here, "how": "fallback", "why": why, "measured": measured}
    best = min(ready, key=lambda m: m["busy"])  # min 은 같으면 앞선 것 — 차례
    why = "덜 바쁜 기기 %s 를 골랐다 — %s" % (best["machine"], said)
    return best["machine"], {"machine": best["machine"], "how": "measured", "why": why, "measured": measured}
