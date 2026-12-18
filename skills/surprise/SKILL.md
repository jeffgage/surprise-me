---
name: surprise
description: Make one short, time-boxed surprise sketch for a software project, something its maintainer hasn't thought of, built in a throwaway git worktree with a one-page reveal. Use when the user or a scheduled task asks for a surprise, or types /surprise.
argument-hint: "[path to the target repo]"
allowed-tools: Read, Write, Edit, Glob, Grep, TodoWrite, Bash(python3 ${CLAUDE_PLUGIN_ROOT}/src/surprise_me/cli.py *), Bash(date), Bash(git -C *), mcp__particles__query, mcp__particles__particle_search, mcp__particles__particle_show, mcp__particles__particles_list, mcp__particles__subjects_list, mcp__particles__subjects_search, mcp__particles__subjects_show, mcp__particles__graph_view, mcp__particles__events_list, mcp__particles__event_show, mcp__particles__lint, mcp__particles__quality_report, mcp__particles__list_taxonomies
---

# Surprise

Make one surprise for the target project, then hand it to the maintainer in this session.

## 1. Set up

- **Target:** the path in the request (Claude Code passes `$ARGUMENTS`). If none was given, use the git repository of the current folder. If there's neither, say a target repo is needed and stop.
- **Helper:** In Codex, resolve `../../src/surprise_me/cli.py` relative to the directory containing this installed SKILL.md. Use the absolute path, never a script found in the target. In Claude Code, use `${CLAUDE_PLUGIN_ROOT}/src/surprise_me/cli.py`. If Claude left the placeholder unresolved, look under `~/.claude/plugins` for the newest matching installation. HELPER below means `python3 "<absolute helper path>"`. Quote paths in commands.
- In Codex run `HELPER start --agent codex --target <target>`. In Claude Code run `HELPER start --target <target>`. If the request names a time budget ("a 10-minute surprise"), add `--minutes <n>`; otherwise leave it off and the target's setting applies (30 minutes by default). It creates branch `surprise/NN`, a worktree at `<target>/.claude/worktrees/surprise-NN` and a brief, and prints their paths and the exact `finish` command. If it fails, report the error and stop.

## 2. Build

1. Read the brief, then the director it names (`director.md` next to this file), and follow the director. It decides everything about choosing, sizing and building.
2. Work only in the worktree. Use absolute paths for files, and run commands as `cd <worktree> && …`. Never touch the main checkout.
3. **Nobody is watching this part.** Scheduled runs are unattended, so don't ask questions. Decide, and note your assumptions in the reveal.
4. Don't commit, push or open a PR. The finish step commits.

## 3. Finish

1. Run the `finish` command that `start` printed. It commits the sketch to `surprise/NN` (local only) and records the result in the target's `.claude/surprises/history.jsonl`.
2. End with a short message to the maintainer, who may read it hours later in this session:
   - the title and the one-line pitch
   - the try-it command, including the `cd` into the worktree
   - the most interesting "where it could go"
   - one line saying they can reply here to talk it over, and that you'll record how it landed when they're done.

## 4. If they reply

Follow the **surprise-review** skill (read `../surprise-review/SKILL.md` relative to this skill directory): discuss it with them, then record their reaction and a summary of the discussion. You made the sketch, so draw on what you looked at and rejected while choosing it. That context is the value of talking to you rather than to a fresh session.
