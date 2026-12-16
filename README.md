# studio

studio is a collection of Claude Code plugins for running a small team of Claude agents on your own machines. Each plugin covers one concern — where work happens, the agents that do it, the state of each task, the coding workflow they follow, and the instructions they have been given — plus a small brand-writing tool and a 3D modeling tool. Each one is a separate install.

The plugins are opinionated: they were built for one way of working and are not meant to be general frameworks. They are Claude Code only — the `codex` plugin lets a Claude parent talk to Codex child sessions, but the plugin itself runs in the Claude session. All code is plain Python 3 (standard library only) and shell, called from skills and hooks.

## Plugins

| Plugin | What it does | Docs |
|---|---|---|
| `place` | Machines, projects and workspaces (git worktrees) — where work happens. | [README](plugins/place/README.md) |
| `agents` | Starts, stops, resumes and moves named Claude agents: agent homes, setup-token pool, terminal tabs, parent/child links, background watchers, Discord notifications, and command rules for every session. Uses `place`. | [README](plugins/agents/README.md) |
| `tasks` | Records the state of a task — requirements, status (`open`·`active`·`hold`·`done`), history and hand-offs — and commits its own record files. | [README](plugins/tasks/README.md) |
| `coding-tools` | The `coding-job` workflow: a long-lived lead and one-off worker sessions go through design, review, test-first implementation, code review and merge, with hooks enforcing the order. | [README](plugins/coding-tools/README.md) |
| `runbook` | Ways of working that tie `tasks` and `coding-tools` together, e.g. open a coding flow from a task and keep the task status in step with the flow. | [README](plugins/runbook/README.md) |
| `duties` | Writes down each instruction an agent receives as a duty and, through end-of-turn hooks, keeps the agent on it until it is done (with evidence). | [README](plugins/duties/README.md) |
| `codex` | Lets a Claude parent keep Codex sessions as children: accept a child's request to be registered, type messages into its Orca tab, list children with a rough working/idle state, and resume a Codex conversation. | [README](plugins/codex/README.md) |
| `branding-tools` | The `foundation-job` skill: asks one question at a time and writes four brand foundation documents (mission, brand definition, audience and market, voice) from step templates; the `brand-design-brief` skill writes a brand design brief from them. Skills and templates only; calls no other plugin. | [README](plugins/branding-tools/README.md) |
| `3d-modeling-tools` | A general 3D modeling procedure for characters, products and props: the `design-3d` guide skill links seven stage skills (form grammar → 2D concept → turnaround → blockout → sculpt → lookdev → deliver) and runs only the stages you ask for. Skills only; calls no other plugin. | [README](plugins/3d-modeling-tools/README.md) |

The plugin READMEs are currently written in Korean.

## Requirements

- [Claude Code](https://code.claude.com) (`claude` on your `PATH`). The one-step `--marketplace` install line below needs Claude Code 2.1.275 or later.
- `python3` 3.9 or later.
- `git`.
- For `agents`: a terminal it can open tabs in — Orca (the default preset) or tmux.
- For `codex`: Orca and the Codex CLI.

## Install

Add this repository as a marketplace, then install the plugins you want. Inside a Claude Code session:

```
/plugin marketplace add devsince2021/studio
/plugin install agents@studio
```

Or in one step (Claude Code 2.1.275 or later):

```
/plugin install agents --marketplace devsince2021/studio
```

From your shell:

```sh
claude plugin marketplace add devsince2021/studio
for p in place agents tasks coding-tools runbook duties codex branding-tools 3d-modeling-tools; do
  claude plugin install "$p@studio"
done
```

Some plugins call others: `agents` uses `place`, and `runbook` uses `tasks` and `coding-tools`. Install those together. Start a new session (or run `/reload-plugins`) after installing so the skills and hooks load.

### Install into another Claude home

To set up a different Claude home (for example one you keep for a single agent), point `CLAUDE_CONFIG_DIR` at it for each command:

```sh
CLAUDE_CONFIG_DIR=<home> claude plugin marketplace add devsince2021/studio
CLAUDE_CONFIG_DIR=<home> claude plugin install agents@studio
```

### Permissions and cross-session messages

Read this before installing `agents` or `coding-tools`.

- **Sessions run without permission prompts.** The sessions that `agents` starts (agents and their worker threads) and the gig sessions that `coding-tools` opens always launch with `--dangerously-skip-permissions --permission-mode bypassPermissions`. These sessions run every tool, including shell commands and file edits, without asking you first.
- **Agent homes use bypass mode and accept messages from other sessions.** When `agents` creates or fills an agent home, it writes `permissions.defaultMode: "bypassPermissions"` and `skipDangerousModePermissionPrompt: true` to that home's `settings.json`. It also writes `crossSessionInbound: "accept"`, so the session takes in messages that other local Claude sessions send it over the session socket and does not hold them back for you. The values come from [`plugins/agents/src/presets/agent-home.json`](plugins/agents/src/presets/agent-home.json). The settings that `coding-tools` passes to each gig (`--settings`) also set `permissions.defaultMode: "bypassPermissions"` and `crossSessionInbound: "accept"`, together with a deny list and the flow's hooks. A gig home that `coding-tools` prepares on another machine gets `skipDangerousModePermissionPrompt` and `crossSessionInbound: "accept"` from [`plugins/coding-tools/src/presets/gig-home.json`](plugins/coding-tools/src/presets/gig-home.json).

No switch turns the launch flags off. To limit the risk:

- Run agents and gigs only in their own homes, and only on machines and repositories you trust. `agent adopt` refuses your default home (`~/.claude`). It also refuses the home of the session that calls it (`CLAUDE_CONFIG_DIR`) unless you pass `--root`.
- `agent fill` adds only keys that are missing and never overwrites a key that is already there. If you set `permissions.defaultMode` to another value, or set `permissions.disableBypassPermissionsMode`, in an agent home's `settings.json`, `fill` leaves it as it is and reports it under `notices`. You can do the same for `crossSessionInbound`. With bypass mode disabled, launched sessions stop at permission prompts and wait for an answer, so they no longer run unattended.
- Use `permissions.deny` in a home's `settings.json` to block tools or commands that a session must never run.
- If you do not want unattended sessions at all, do not install `agents` or `coding-tools`. The other plugins (`place`, `tasks`, `duties`, `branding-tools`, `3d-modeling-tools`) do not launch sessions. `codex` types into the Orca tab of a Codex session you registered, and `codex resume` can open a tab that runs `codex resume <id>`; the Codex session keeps whatever approval settings you gave it.

### Dependency: superpowers

The `agents` plugin sets up each new agent home with the `superpowers` plugin from Anthropic's official marketplace (the list lives in [`plugins/agents/src/presets/agent-home.json`](plugins/agents/src/presets/agent-home.json)). To have it in your own home as well:

```sh
claude plugin marketplace add anthropics/claude-plugins-official
claude plugin install superpowers@claude-plugins-official
```

### Update and uninstall

```sh
claude plugin marketplace update studio      # fetch the latest catalog
claude plugin update agents@studio           # update one plugin
claude plugin uninstall agents@studio        # remove one plugin
claude plugin marketplace remove studio      # remove the marketplace and its plugins
```

In a session, `/plugin` opens the same actions (`/plugin uninstall agents@studio`, the **Installed** tab, and so on).

## Settings

Values that must not be committed (machine addresses, token pool, webhook file and so on) live in one settings file per project, `<repository>/.claude/studio.local.json`, which should be git-ignored. Each plugin's README describes its part of the file, and the `settings` skills of `place` and `agents` show where the file is and check it. This repository ships only empty examples.

## Concepts

Each plugin numbers the ideas it owns. The short version:

| Plugin | Concepts |
|---|---|
| `place` (Z) | Z1 machine — one computer · Z2 project — which repository · Z3 workspace — a git worktree where work happens |
| `agents` (A) | A4 agent home — where an agent keeps its Claude state · A5 agent auth — which account it runs as · A6 worker thread — one running Claude in a tab · A7 agent — the name and role attached to a thread, stable across restarts · A8 agent state — what it is doing now · A9 parent — who created or adopted it; also a per-agent watcher process and one-off human notifications |
| `tasks` (B) | B1 requirements · B3 status · B4 history · B5 hand-offs · B6 task — the four together, numbered per agent |
| `coding-tools` (C) | C1 flow (`coding-job`) · C2 reviews · C3 final check · C4 merge · C5 guard rails · C6 gig — a one-off worker session, not an agent |
| `runbook` (R) | R1 open a flow from a task · R2 keep the task in step with the flow |
| `duties` (D) | D1 duty — one instruction received, from open to done with evidence |
| `codex` (X) | X1 child — a Codex session registered under a Claude parent (Orca tab, Codex session id, folder) |
| `branding-tools` (F) | F1 foundation — four brand documents (mission, brand definition, audience and market, voice), one step each, written from that step's template |
| `3d-modeling-tools` | No numbered concepts — the guide skill `design-3d` and seven stage skills, one per stage |

## Tests

```sh
sh .agents/tools/test.sh
```

runs every plugin's tests (Python 3.9, pytest in a local venv under `.agents/tools/.venv/`) and finishes with `claude plugin validate`.
`sh .agents/tools/test.sh impact [--base <ref>]` runs only the tests touched by your changes since the fork point with `main` (plus the light checks); run the full suite once before merging.
A test folder can carry a group table (`groups.json`, one group per `test_<group>.py`) that maps source files to the groups that exercise them; `impact` then picks only those groups (`agents/agent:move`), and anything the table does not list runs the whole folder. Run one group by name with `sh .agents/tools/test.sh agents/agent:move`; add `--list` to print the chosen targets without running them.

## Intended use

These plugins drive the Claude Code CLI on your own machines. They do not call the Anthropic API on their own, and the published build has no usage measurement. Without it, every token's usage shows as `못 잼` (not measured).

Setup tokens (from `claude setup-token`) are passed only to the `claude` CLI, as `CLAUDE_CODE_OAUTH_TOKEN`; nothing here sends them anywhere else. The token pool in `agents` is a convenience for an individual who holds more than one Claude account, to choose which of their own accounts a session runs as. Each account's own limits still apply. Do not use it to share accounts, to resell access, or to get around usage limits. You are responsible for following the terms of the accounts you use, including Anthropic's [Consumer Terms](https://www.anthropic.com/legal/consumer-terms) and [Usage Policy](https://www.anthropic.com/legal/aup).

This project is not affiliated with or endorsed by Anthropic. "Claude" and "Claude Code" are trademarks of Anthropic.

## License

[MIT](LICENSE)
