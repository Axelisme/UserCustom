#!/usr/bin/env python3
"""Stall watcher for one effort map; exits with a report so a background shell wakes the coordinator.

Usage: python3 stall_watch.py <map-dir> <state-file> [--skip <task-id>]...

Every INTERVAL seconds it collects the conditions below. A condition that lasts THRESH
seconds is due; `blocked:` and `dq-done:` conditions are due at once. When any condition is
due, it prints `<time> stall report:` and one line per due condition, mutes each reported
key for MUTE seconds, and exits 0. Run it again after handling the report.

- `idle:<task>`: a running task's agent is not working, no other pane in its workspace is
  working, no `run_heavy` job runs in its worktree, and it has no open question file.
- `lost:<task>`: a running task's herdr name is gone.
- `question:<path>`: an open question file older than QUESTION_AGE that no question
  designer holds.
- `blocked:<pane>`: any agent sits at an approval or question dialog.
- `orphan:<id>`: a pi subagent of this repository is running, starting, or in admission,
  but its pane is gone (or it waits in admission with no pane).
- `dq-lost:<file>`, `dq-idle:<name>`: an active designer-queue file whose question designer
  is gone, or whose workspace has no working pane while it has no open ask.
- `ask:<path>`: an ask a question designer wrote stays without `## Answer` past QUESTION_AGE.
- `dq-done:<name>`: a `dq-*` agent no longer named by any active queue file; close its
  workspace.
- `dq-open`: queue files wait while fewer than four question designers work.

`<map-dir>` is `<repo>/.agent_state/maps/<effort-id>`. `<state-file>` is a JSON file the
watcher creates and rewrites; keep it between runs so mutes survive. `--skip` names a task
that idles by design (for example a measurement task waiting on the user).
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import time
from pathlib import Path
from typing import Any

PATROL = Path(__file__).resolve().with_name("patrol.py")
SUBAGENT_SESSIONS = Path.home() / ".pi/agent/herdr-subagents/sessions"
THRESH = 360
QUESTION_AGE = 1200
MUTE = 1800
INTERVAL = 90
DESIGNERS_WORKING = 4
TASK_LINE = re.compile(r"- (\S+) — step \S+ — Base: \S+ — herdr: (\S+) — running$")


def herdr_json(*args: str) -> dict[str, Any]:
    out = subprocess.run(["herdr", *args], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)["result"]


def running_tasks(map_dir: Path, skip: set[str]) -> dict[str, str]:
    """Map each running task id on the Tasks list to its herdr name."""
    tasks = {}
    for line in (map_dir / "MAP.md").read_text(encoding="utf-8").splitlines():
        if (m := TASK_LINE.match(line)) and m.group(1) not in skip:
            tasks[m.group(1)] = m.group(2)
    return tasks


def open_questions(map_dir: Path) -> dict[str, list[str]]:
    """Map task id to its open question paths, as patrol.py prints them."""
    out = subprocess.run(["python3", str(PATROL), str(map_dir)], capture_output=True, text=True)
    questions: dict[str, list[str]] = {}
    current = None
    for line in out.stdout.splitlines():
        if m := re.match(r"== (\S+)", line):
            current = m.group(1)
        elif "QUESTION" in line and current:
            questions.setdefault(current, []).append(line.split()[-1])
    return questions


def heavy_worktrees() -> set[str]:
    out = subprocess.run(["ps", "-eo", "args"], capture_output=True, text=True)
    lines = [line for line in out.stdout.splitlines() if "tools/run_heavy" in line and "python" in line]
    return set(re.findall(r"worktrees/([a-z0-9-]+)", "\n".join(lines)))


def orphan_subagents(repo: Path, now: float, live_panes: set[str]) -> dict[str, str]:
    """Pi subagents of this repository whose state says running but whose pane is gone."""
    found: dict[str, str] = {}
    for state_path in SUBAGENT_SESSIONS.glob("*/*/state.json"):
        if now - state_path.stat().st_mtime > 6 * 3600:
            continue
        try:
            state = json.loads(state_path.read_text())
        except (OSError, json.JSONDecodeError):
            continue  # a state file mid-write; the next poll reads it
        status = state.get("status")
        if status not in ("running", "admission", "starting"):
            continue
        prompts = sorted((state_path.parent / "attempts").glob("*.prompt.md"))
        text = prompts[-1].read_text(errors="replace") if prompts else ""
        if str(repo) not in text:
            continue
        lane = re.search(r"worktrees/([a-z0-9-]+)/lanes/([a-z0-9-]+)", text)
        where = f"{lane.group(1)}/{lane.group(2)}" if lane else "?"
        ref = ((state.get("activeChild") or {}).get("claim") or {}).get("ref") or {}
        pane_id = ref.get("id") if isinstance(ref, dict) else None
        sid = str(state.get("subagentId", state_path.parent.name))[:8]
        if pane_id and pane_id not in live_panes:
            found[f"orphan:{sid}"] = f"subagent {sid} ({where}) is {status} but its pane {pane_id} is gone"
        elif not pane_id and status == "admission":
            found[f"orphan:{sid}"] = f"subagent {sid} ({where}) stuck in admission with no pane"
    return found


def workspace_busy(agent: dict[str, Any], agents: list[dict[str, Any]], *, other_panes_only: bool) -> bool:
    ws = agent["pane_id"].split(":")[0] + ":"
    return any(
        b["pane_id"].startswith(ws)
        and b["agent_status"] == "working"
        and not (other_panes_only and b["pane_id"] == agent["pane_id"])
        for b in agents
    )


def field(text: str, name: str) -> list[str]:
    return re.findall(rf"^{name}:\s*(\S+)", text, re.M)


def open_ask(repo: Path, map_dir: Path, question: str) -> Path | None:
    """The unanswered ask for one queued question, or None.

    A question designer writes its ask at the map's `scratch/<question>/ask.md`, where
    `<question>` is a slug it picks; that directory's `question.md` names the queued question
    file. An ask beside the queued question file itself also counts.
    """
    name = Path(question).name
    candidates = [repo / Path(question).parent / "ask.md"]
    for qfile in (map_dir / "scratch").glob("*/question.md"):
        if name in qfile.read_text(errors="replace"):
            candidates.append(qfile.with_name("ask.md"))
    for ask in candidates:
        if ask.exists() and "## Answer" not in ask.read_text(errors="replace"):
            return ask
    return None


def conditions(map_dir: Path, skip: set[str], now: float) -> dict[str, str]:
    """Every condition present now, keyed as in the module docstring."""
    repo = map_dir.parents[2]
    live_panes = {p["pane_id"] for p in herdr_json("pane", "list")["panes"]}
    found = orphan_subagents(repo, now, live_panes)
    agents = herdr_json("agent", "list")["agents"]
    by_name = {a["name"]: a for a in agents if a.get("name")}
    questions = open_questions(map_dir)
    heavy = heavy_worktrees()
    queue = map_dir / "scratch" / "designer-queue"
    active = sorted((queue / "active").glob("*.md"))
    active_text = {path: path.read_text(errors="replace") for path in active}
    held = {str(repo / q) for text in active_text.values() for q in field(text, "Question")}

    for a in agents:
        if a["agent_status"] == "blocked":
            found[f"blocked:{a['pane_id']}"] = f"{a.get('name') or a['pane_id']} is blocked on a dialog"

    for task, name in running_tasks(map_dir, skip).items():
        agent = by_name.get(name)
        if agent is None:
            found[f"lost:{task}"] = f"{task}: herdr name {name} not found"
            continue
        if agent["agent_status"] == "working" or workspace_busy(agent, agents, other_panes_only=True) or task in heavy:
            continue
        if questions.get(task):
            for path in questions[task]:
                p = Path(path)
                if path not in held and p.exists() and now - p.stat().st_mtime > QUESTION_AGE:
                    found[f"question:{path}"] = f"{task}: question open > {QUESTION_AGE // 60} min: {path}"
            continue
        found[f"idle:{task}"] = f"{task}: agent {agent['agent_status']}, no helper pane, no heavy run, no open question"

    working = 0
    for path, text in active_text.items():
        names = field(text, "Designer")
        name = names[-1] if names else None
        question = field(text, "Question")
        ask = open_ask(repo, map_dir, question[0]) if question else None
        asking = ask is not None
        if ask is not None and now - ask.stat().st_mtime > QUESTION_AGE:
            found[f"ask:{ask}"] = f"ask waiting on the liaison > {QUESTION_AGE // 60} min: {ask}"
        agent = by_name.get(name) if name else None
        if agent is None:
            found[f"dq-lost:{path.name}"] = f"question designer {name} for {path.name} is gone"
            continue
        if asking:
            continue
        working += 1
        if not workspace_busy(agent, agents, other_panes_only=False):
            found[f"dq-idle:{name}"] = f"question designer {name} {agent['agent_status']}, no open ask"

    holders = {n for text in active_text.values() for n in field(text, "Designer")}
    for name in by_name:
        if name.startswith("dq-") and name not in holders:
            found[f"dq-done:{name}"] = f"question designer {name} has no active file: close its workspace"
    waiting = sorted(queue.glob("*.md"))
    if waiting and working < DESIGNERS_WORKING:
        found["dq-open"] = f"{len(waiting)} queue file(s) waiting, {working} question designer(s) working"
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description="Stall watcher for one effort map.")
    parser.add_argument("map_dir", type=Path)
    parser.add_argument("state_file", type=Path)
    parser.add_argument("--skip", action="append", default=[], help="task id that idles by design")
    args = parser.parse_args()
    map_dir = args.map_dir.resolve()
    if not (map_dir / "MAP.md").is_file():
        parser.error(f"{map_dir} has no MAP.md")
    skip = set(args.skip)
    state = json.loads(args.state_file.read_text()) if args.state_file.exists() else {"first": {}, "muted": {}}
    while True:
        now = time.time()
        found = conditions(map_dir, skip, now)
        state["first"] = {k: state["first"].get(k, now) for k in found}
        state["muted"] = {k: t for k, t in state["muted"].items() if now - t < MUTE}
        due = [
            k
            for k in found
            if k not in state["muted"]
            and (k.startswith(("blocked:", "dq-done:")) or now - state["first"][k] >= THRESH)
        ]
        if due:
            for k in due:
                state["muted"][k] = now
            args.state_file.write_text(json.dumps(state))
            print(time.strftime("%H:%M:%S"), "stall report:")
            for k in due:
                print(" -", found[k], f"(since {time.strftime('%H:%M', time.localtime(state['first'][k]))})")
            return
        args.state_file.write_text(json.dumps(state))
        time.sleep(INTERVAL)


if __name__ == "__main__":
    main()
