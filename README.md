# surprise-me

Serendipity for a software project. Your coding agent spends a few minutes alone with the project and builds something you hadn't thought of. It works on its own branch in a throwaway git worktree and leaves a one-page reveal. Then you talk it over in the session that made it, and how it landed shapes the next surprise.

Ask for a surprise whenever you want one, or put it on a schedule. Every surprise has a maximum time budget, 30 minutes unless you change it, so a run can't quietly eat your tokens. In practice one takes 5 to 12 minutes. [Budget](#budget) says what is enforced and how to change it.

Inspired by [Advent Agent](https://github.com/DeskMenace/Advent-Agent), with gifts swapped for project surprises. It works with Claude Code and Codex through the same plugin, with two skills plus a small stdlib-only Python helper.

## Install

You need Git, Python 3.11 or newer and either Codex or [Claude Code](https://claude.com/claude-code). The GitHub CLI (`gh`) is optional: with it, the brief lists the target's open issues.

### Codex desktop

Open this checkout as a project in the desktop app, then quit and reopen the app. In the **Plugins Directory**, select **Surprise Me** as the marketplace and install **surprise-me**. Start a new chat in the project you want to surprise. You can use both skills without installing a separate CLI.

The [local marketplace](https://developers.openai.com/plugins/build/plugins) is defined in [`.agents/plugins/marketplace.json`](.agents/plugins/marketplace.json). If the source doesn't appear, use the CLI instructions below to register the checkout.

### Codex CLI

With a [Codex CLI that supports plugins](https://developers.openai.com/plugins/build/plugins), run these commands, then start a fresh session in the target repo.

```bash
codex plugin marketplace add jeffgage/surprise-me
codex plugin add surprise-me@surprise-me
```

To test a local clone, replace `jeffgage/surprise-me` with the absolute path to a clean checkout. Codex copies the plugin into its cache, so reinstall after editing.

### Claude Code

```bash
claude plugin marketplace add jeffgage/surprise-me
```

```bash
claude plugin install surprise-me@surprise-me
```

To work on the plugin itself, add your clone instead (`claude plugin marketplace add /path/to/surprise-me`). Edits in a local folder apply to new sessions.

## Use

In **Codex**, type `$` and select the **surprise** or **surprise-review** skill from surprise-me. Try `$surprise-me:surprise` in the target repo, or `$surprise-me:surprise-review 3` to discuss a previous sketch. You can also reply in the chat that made it. For a recurring run, use the same prompt in a Codex automation with the target as its working directory. Test the permissions first. Setup and finish need to write Git metadata and may require approval.

In **Claude Code** use these commands.

- **`/surprise-me:surprise [repo]`** makes one surprise. With no argument, it uses the repo of the current folder.
- **`/surprise-me:surprise-review [n] [repo]`** talks over a surprise and records how it landed. In the session that made a surprise, just reply to it: the agent that built it knows why.
- **A scheduled task** in the Claude desktop app can run `/surprise-me:surprise <repo>` every morning. Each run is a session in the sidebar, billed to the app's subscription. Scheduled tasks run while the app is open. If the app was closed when one was due, it runs at the next launch.

### Setting up the Claude Code scheduled task

A scheduled run is unattended, so nobody is there to answer a permission prompt. In the task's **Edit** dialog, under the instructions box, set:

- **Approval: Auto.** The default, Manual, stops the run at its first Bash command that isn't pre-approved (building and trying the sketch needs more than the helper and `git -C`), and the prompt goes unanswered. Auto lets the run finish while still refusing risky actions. Bypass works too, but nothing then checks what the run does.
- **Worktree: on.** Each run then gets its own checkout of the task's folder, so it never touches a checkout you or another session are using.

- **Model: Default, or a model that has Auto.** The dropdown next to Approval picks the model. Default follows the app's default model, so runs change when that default does. If you pick a specific model, make sure it supports Auto: on a model without it, a task saved in Auto runs in a lower mode and may stop to ask.

A task created from a session in Auto mode may already be saved in Auto. Check these settings after creating the task, because none of them is stored in the task's prompt.

## Where things go (in the target repo)

| | |
|---|---|
| `.claude/worktrees/surprise-NN/` | the worktree, on branch `surprise/NN` from `main` |
| `…/sketches/NN-slug/REVEAL.md` | the reveal, committed with the sketch |
| `.claude/surprises/history.jsonl` | every surprise, reaction and discussion summary (append-only) |
| `.claude/surprises/NN/` | the brief, a copy of the reveal, and the log of a headless run |
| `.claude/surprises/config.json` | optional settings (below) |

Both agents use the same `.claude/` paths so numbering, config and feedback carry over when you switch. Both folders are added to the target's `.git/info/exclude` (local only), so they never show in `git status`. Nothing is pushed.

## How a surprise is made

1. `surprise start` creates the branch and worktree and writes a brief. The brief covers recent commits, open GitHub issues, and every past surprise with its reaction and discussion. If the target keeps decision records in `docs/ADR/proposed/` and `docs/ADR/active/`, it lists the proposed and recently changed ones too.
2. The agent follows [`skills/surprise/director.md`](skills/surprise/director.md). It browses [`skills/surprise/library/`](skills/surprise/library/INDEX.md) for kinds of surprise, reads the project's memory, builds under `sketches/NN-slug/` and writes the reveal.
3. `surprise finish` commits the sketch to `surprise/NN` with `--no-verify` (it's a sketch, so the target's full gate is skipped) and a DCO sign-off, then records the result.

### Memory (optional)

surprise-me was first built for a project that has a [Particles](https://linkedparticles.org) memory store, a store of sourced, dated claims that earlier sessions learned, read through MCP tools named `mcp__particles__…`. Particles is open source; its site says how to [connect it to a coding agent](https://docs.linkedparticles.org/user-guide/coding-agents/). If a session has those tools, the agent reads the store (never writes to it) to ground its idea. Without them, it works from the repo alone: decision records, the roadmap, git history and issues. Nothing else in the plugin depends on the store.

The [library](skills/surprise/library/INDEX.md) of surprise kinds draws its examples from that first project. They are starting points; edit them for yours.

## Budget

Every surprise is made inside a time budget: 30 minutes at most by default. The brief states it, and the director tells the agent to size the idea to fit, check the clock as it works and shrink the idea when time runs short. The budget is a ceiling, not a target.

Change it in either of two ways:

- **For a project:** set `minutes` in the target's `.claude/surprises/config.json`.
- **For one surprise:** say so when you ask ("a 10-minute surprise"), or pass `--minutes 10` to `surprise start` or `surprise run`.

What holds the agent to it depends on how it runs:

- **In a session** the budget is an instruction to the agent. Nothing stops the session when the time is up; your plan's own usage limits still apply.
- **A headless run** is also stopped by the helper at `hardStopMinutes` (45 by default). With Claude Code it is capped in dollars too, by `usdCap`. Codex has no dollar cap.

## Guardrails

- **In a session:** the director's rules (stay in the worktree, don't commit or push, nothing that costs money or calls out, no writes to the memory store) plus the session's permission mode. In Claude Code the skill pre-approves the helper, `git -C` and the read-only Particles tools. Other tools follow the session's mode.
- **Headless Claude Code:** a strict allow-list: file tools, read-only `git`, `uv run python|pytest|ruff`, `uv sync`, `node`, and the read-only memory tools. Everything else is denied (`--permission-prompts none`), and there's no commit, push, `gh`, network or memory-store write tool. `allowTools` adds a target's own commands. The agent can still run code it wrote, so the worktree is a boundary for its edits, not a sandbox. The run is stopped at `hardStopMinutes` and capped with `--max-budget-usd`.

- **Headless Codex** uses [`codex exec`](https://developers.openai.com/codex/noninteractive/) with the workspace-write sandbox, no approval prompts and shell network access disabled. Web search is disabled unless you enable `webResearch`. Codex has no tool allow-list, so the run passes `--ignore-user-config`: your Codex `config.toml` isn't loaded, and neither are the MCP servers it configures. That also drops your other Codex settings, and the memory store with them. Only the JSON boolean `true` enables `codexUserConfig`. Review every MCP server before enabling it. The agent can then call any of their tools, including write tools, without asking. The time limit applies. Codex has no equivalent dollar cap.

## The helper

The skills call `python3 <plugin>/src/surprise_me/cli.py`. It needs Python 3.11 or newer and nothing else. In this repo, `uv run surprise …` works too. Both `start` and `run` accept `--agent claude|codex` and default to Claude. Every command takes `--target <repo>`; the default is the repo of the current folder, even from inside a worktree.

```
surprise start [--dry-run] [--minutes N]   set up the next surprise (--dry-run prints the brief)
surprise finish <n>                        commit and record
surprise run [--dry-run] [--minutes N]     headless: start, a build with the selected agent, finish
surprise list | show <n>
surprise react <n> loved|interesting|meh|miss [note]
surprise discussed <n>                     discussion summary on stdin
surprise clean <n>                         remove the worktree; the branch stays
```

For a headless Codex run, sign in with `codex login` and run the following from this clone. Omit `--dry-run` to build the sketch. The helper prints a `codex resume` command when Codex returns a thread ID.

```bash
uv run surprise run --agent codex --target /path/to/repo --dry-run
```

By default the helper checks for a ChatGPT login and removes `CODEX_API_KEY`, `OPENAI_API_KEY` and the Anthropic keys from the Codex process. Setting `"billing": "api-key"` skips that check and passes through your environment. Configure your Codex credentials first.

With Claude Code, `surprise run` bills your subscription by default. It hides `ANTHROPIC_API_KEY` and the OpenAI keys from the agent and refuses to start if the `claude` CLI has no subscription login (run `claude auth login` once). Set `"billing": "api-key"` to use the key instead. When it finishes, it prints how to resume the agent that made the surprise.

## Settings (`<target>/.claude/surprises/config.json`)

The file is optional. When present it is one JSON object, braces included, holding only the settings you want to change:

```json
{
  "minutes": 20,
  "allowTools": ["Bash(npm test:*)"]
}
```

The helper refuses to start, and says why, if the file isn't valid JSON or names a setting it doesn't know.

| key | default | meaning |
|---|---|---|
| `baseBranch` | `main` | where surprises branch from |
| `minutes` | 30 | the most time a surprise may take; most finish well inside it. `--minutes` overrides it for one run |
| `hardStopMinutes` | 45 | headless only: the helper stops the run at this point. Must not be below `minutes` |
| `usdCap` | 5 | headless Claude only: `--max-budget-usd` (an estimate on a subscription) |
| `model` | `null` | headless only: `--model` (leave unset when switching agents) |
| `billing` | `subscription` | headless only: `subscription` or `api-key` |
| `webResearch` | false | allow read-only web research |
| `allowTools` | `[]` | headless Claude only: extra tool patterns for the allow-list, such as `"Bash(npm test:*)"` |
| `codexUserConfig` | false | headless Codex only: load your Codex `config.toml`, including its MCP servers |
| `notify` | true | headless only: macOS notification when done |

## Development

```bash
uv sync
uv run pre-commit install
uv run pre-commit run --all-files
```

Commit with `git commit -s`. [CONTRIBUTING.md](CONTRIBUTING.md) says how to send a change, and [SECURITY.md](SECURITY.md) says what the tool does on your machine and how to report a vulnerability. See [AGENTS.md](AGENTS.md) for how work is done here, and [docs/practices.md](docs/practices.md) for which practices the project has adopted. The project was rendered from project-skeleton, a template that isn't public yet. Until it is, the `adopt` and `checkup` skills under `.claude/skills/` and the scripts in `.skeleton/` only work for the maintainer; contributors can ignore them.

## License

[MIT](LICENSE)
