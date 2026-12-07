"""fence --folder <작업 경로 폴더> --exec-prefix <JSON 배열> [--home <홈>] [--area <작업 경로 기준 자리>]… [--tool Read|Edit]…
[--tool-area <도구>=<자리>]… [--deny <도구>=<자리>]… [--drop-root-guides] [--check] — 영역 울타리: 홈 settings.json 의
permissions.deny 와 claudeMdExcludes 에 영역 밖 자리를 막는 칸을 넣고(우리 칸만 갈고 사람 칸은 둔다), 우리 칸은
<홈>/records/fence.json 에 적는다. 영역도 --deny 도 없으면 우리 칸을 모두 걷는다.
--area 는 --tool 의 도구 모두에(없으면 Read·Edit 둘), --tool-area 는 그 도구에만 거는 영역(둘을 섞지 않는다 — Read·Edit 둘 다
주면 Edit 영역은 Read 영역 안). --deny 는 영역과 따로 더 막을 자리(작업 경로 기준 상대 경로·glob, /절대 경로, ~/사용자 홈 기준).
--drop-root-guides 면 영역의 조상 폴더(작업 경로 꼭대기 포함)의 지침 파일도 빼고 읽힌다.
결과: home·settings·areas·tool_areas·deny·claudeMdExcludes(각 added·removed·human·count)·backup·record·changed·check·notices."""
import argparse
import json
import sys

from agent_home.libs import fence, runner
from libs.errors import Stop


def _pairs(values, what):
    """'<도구>=<자리>' 글들 → [(도구, 자리)…]."""
    out = []
    for value in values:
        tool, sep, path = value.partition("=")
        if not sep or tool not in fence.TOOLS:
            raise Stop("%s 는 <도구>=<자리> 꼴이고 도구는 %s 가운데 하나다: %r" % (what, "·".join(fence.TOOLS), value))
        out.append((tool, path))
    return out


def main(args):
    parser = argparse.ArgumentParser(prog="main.py fence")
    parser.add_argument("--folder", required=True, help="홈을 둔 작업 경로 폴더(절대 경로)")
    parser.add_argument("--exec-prefix", required=True,
                        help="그 기기에서 셸 한 줄을 돌리는 실행 앞머리(JSON 배열, 예: [\"sh\",\"-c\"])")
    parser.add_argument("--area", action="append", default=[], help="이 에이전트가 맡는 자리(작업 경로 기준, 여러 번)")
    parser.add_argument("--tool", action="append", choices=fence.TOOLS, help="막을 도구(여러 번, 없으면 Read·Edit)")
    parser.add_argument("--tool-area", action="append", default=[],
                        help="그 도구에만 거는 영역 <도구>=<작업 경로 기준 자리>(여러 번, --area·--tool 과 섞지 않는다)")
    parser.add_argument("--deny", action="append", default=[],
                        help="영역과 따로 더 막을 자리 <도구>=<자리>(작업 경로 기준 상대 경로·glob, /절대, ~/홈 기준 — 여러 번)")
    parser.add_argument("--drop-root-guides", action="store_true",
                        help="영역의 조상 폴더(작업 경로 꼭대기 포함)의 지침 파일(CLAUDE.md·AGENTS.md·.claude/)도 빼고 읽힌다")
    parser.add_argument("--check", action="store_true", help="쓰지 않고 더하고 뺄 것만 돌려준다")
    opts = parser.parse_args(args)
    if opts.tool_area and opts.tool:
        raise Stop("--tool-area 는 --tool 과 섞지 않는다(도구가 자리 앞에 붙는다)")
    tool_areas = {}
    for tool, path in _pairs(opts.tool_area, "--tool-area"):
        tool_areas.setdefault(tool, []).append(path)
    result = fence.fence(opts.folder, runner.Runner(runner.parse(opts.exec_prefix)), opts.area,
                         tuple(opts.tool or fence.TOOLS), not opts.drop_root_guides, opts.check,
                         tool_areas, _pairs(opts.deny, "--deny"))
    sys.stdout.write(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return 0
