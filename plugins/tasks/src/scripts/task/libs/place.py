"""기록 자리: <작업 경로 루트>/<기록 뿌리>/<에이전트 이름>/<번호>-<이름>/ (뿌리 기본 .agents/tasks — libs/records.py)

- 작업 경로 루트 = 지금 자리의 git 최상위.
- 에이전트 이름 = --agent, 안 주면 작업 경로 폴더 이름에서 '<저장소 이름>-' 머리를 뗀 것.
  저장소 이름 = git 공용 저장소(common dir)가 든 폴더 이름. 머리가 안 맞으면 멈춘다.
- 번호는 에이전트마다 1부터, 뿌리를 넘어 하나의 줄.
"""
import json
import os
import re
import subprocess

from libs.errors import Stop
from task.libs import records

TASK_FILE = "task.json"
NAME = re.compile(r"^[^\s/\\.][^\s/\\]{0,79}$")
AGENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
FOLDER = re.compile(r"^([1-9][0-9]*)-(.+)$")


def git(where, *args):
    return subprocess.run(["git", "-c", "core.quotepath=off", "-C", where] + list(args), stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, universal_newlines=True)


def top(where=None):
    done = git(where or os.getcwd(), "rev-parse", "--show-toplevel")
    if done.returncode != 0:
        raise Stop("git 작업 경로 밖이다: %s" % (where or os.getcwd()))
    return os.path.realpath(done.stdout.strip())


def repo_name(root):
    done = git(root, "rev-parse", "--git-common-dir")
    if done.returncode != 0:
        raise Stop("git 공용 저장소를 찾지 못했다: %s" % done.stderr.strip())
    common = os.path.realpath(os.path.join(root, done.stdout.strip()))
    if os.path.basename(common) == ".git":
        return os.path.basename(os.path.dirname(common))
    name = os.path.basename(common)
    return name[:-4] if name.endswith(".git") else name


def agent(root, given):
    if given is not None:
        if not AGENT.match(given):
            raise Stop("에이전트 이름 꼴이 틀렸다(영문·숫자·._-): %s" % given)
        return given
    repo, base = repo_name(root), os.path.basename(root)
    head = repo + "-"
    if base.startswith(head) and AGENT.match(base[len(head):]):
        return base[len(head):]
    raise Stop("작업 경로 '%s' 가 '%s<이름>' 꼴이 아니라 에이전트 이름을 정할 수 없다 — --agent <이름> 을 준다"
               % (base, head))


def agent_dir(root, name, records_root=None):
    """<작업 경로>/<뿌리>/<에이전트> — 뿌리를 안 주면 기본(.agents/tasks)."""
    return os.path.join(root, *((records_root or records.DEFAULT).split("/") + [name]))


def check_name(name):
    if not NAME.match(name):
        raise Stop("작업 이름 꼴이 틀렸다(빈칸·'/'·'\\' 없이, '.' 로 시작하지 않게, 80자까지): %s" % name)


def entries(folder):
    """에이전트 폴더 안의 작업 [(번호, 이름, 폴더)] 번호순."""
    found = []
    if os.path.isdir(folder):
        for item in os.listdir(folder):
            m = FOLDER.match(item)
            if m and os.path.isdir(os.path.join(folder, item)):
                found.append((int(m.group(1)), m.group(2), os.path.join(folder, item)))
    return sorted(found)


def all_entries(root, name):
    """그 에이전트의 작업 [(번호, 이름, 폴더)] 번호순 — 기록 뿌리 후보마다(세팅의 뿌리들·기본·박힌 뿌리)."""
    found = []
    for one in records.candidates(root, name):
        found += entries(agent_dir(root, name, one))
    return sorted(found)


def next_number(root, name):
    """번호는 에이전트 하나에 하나의 줄 — 뿌리를 넘어 겹치지 않게 모든 뿌리의 가장 큰 번호 + 1."""
    return max([number for number, _, _ in all_entries(root, name)] or [0]) + 1


def find(root, name, number):
    """번호의 작업 폴더와 task.json 내용(뿌리 후보를 다 훑는다)."""
    hits = [path for n, _, path in all_entries(root, name) if n == number]
    if not hits:
        raise Stop("작업이 없다: %s/%d" % (name, number))
    if len(hits) > 1:
        raise Stop("같은 번호의 작업 폴더가 여럿이다: %s" % ", ".join(hits))
    return hits[0], read(hits[0])


def read(folder):
    try:
        with open(os.path.join(folder, TASK_FILE), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as error:
        raise Stop("%s 를 읽지 못했다: %s" % (os.path.join(folder, TASK_FILE), error))


def write(folder, data):
    with open(os.path.join(folder, TASK_FILE), "w", encoding="utf-8") as f:
        f.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def number_arg(text):
    if not re.match(r"^[1-9][0-9]*$", text):
        raise Stop("번호는 1 이상의 정수다: %s" % text)
    return int(text)
