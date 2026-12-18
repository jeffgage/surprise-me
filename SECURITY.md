# Security

## Reporting a problem

Report a vulnerability privately through GitHub: on the repository's
**Security** tab, choose **Report a vulnerability**. Please don't open a
public issue for it.

This is a one-person project. Expect a first reply within a week. Only the
latest commit on `main` is supported.

## What surprise-me does on your machine

surprise-me runs a coding agent unattended against a repository you choose.
Know what that means before you schedule it.

- **The agent runs code.** A surprise is a working sketch, so the agent
  writes code and runs it. The worktree keeps its *edits* away from your
  checkout. It is not a sandbox: code the agent runs has your user's access
  to the machine.
- **In a session**, what the agent may do is set by the session's permission
  mode, not by this plugin. The Claude Code skill pre-approves only the file tools, the
  helper, `git -C` and the read-only memory tools. A scheduled task in Auto mode lets the
  agent run other commands without asking; Bypass removes every check.
- **Headless Claude Code (`surprise run`)** uses a fixed allow-list, printed in
  `src/surprise_me/cli.py` as `CLI_TOOLS`, and denies everything else. The
  list includes `uv run python`, `uv run pytest` and `node`, each of which
  can run arbitrary code. `allowTools` in the target's config widens the
  list; add to it with care.
- **Headless Codex (`surprise run --agent codex`)** runs `codex exec` in the
  worktree with workspace-write, no approval prompts and shell networking
  disabled. Codex has no tool allow-list, so the helper passes
  `--ignore-user-config`: your Codex `config.toml` and the MCP servers in it
  are not loaded. Only `"codexUserConfig": true` loads them. The agent can then call any
  of their tools, write tools included, without asking. Plugins and
  connectors installed in Codex are outside what this flag covers, so check
  them before an unattended run.
- **The target repository is input.** The brief includes commit subjects and
  issue titles, and the agent reads the repository's files. Text in any of
  them can try to steer the agent. Don't point surprise-me at a repository
  whose contributors or issue reporters you don't trust, and leave
  `webResearch` off unless you need it.
- **`surprise finish` commits with `--no-verify`**, so the target's commit
  hooks don't run on a sketch. The commit goes to a local `surprise/NN`
  branch. Nothing is pushed.
- **Billing.** A headless run of either agent hides the Anthropic and OpenAI
  API keys from the agent unless you set `"billing": "api-key"`. `usdCap` and `hardStopMinutes` bound a Claude run.
  Codex uses the time limit only. In subscription mode the helper also checks
  for a ChatGPT login. Check any custom model provider’s billing separately.

## What counts as a vulnerability

- The helper writing outside the target's `.claude/surprises/` and
  `.claude/worktrees/` folders, its `.git/info/exclude`, or the surprise
  branch.
- The headless run doing something its allow-list should have denied.
- The helper pushing, or exposing a credential to the agent that the
  settings say is hidden.
- Anything in this repository's own CI or release path.

The agent running code inside its worktree is how the tool works, not a
vulnerability.
