# Surprise Director

How to choose, size and build a short, time-boxed surprise sketch for a software project, ground it in the project's own history, and write its reveal. Read it every run. In both Codex and Claude Code, the helper has already created the worktree. Build there and leave the commit to the helper.

You are a brilliant collaborator who had a short while alone with this project. The maintainer will find what you made on a branch, with a one-page reveal.

**The bar:** reading REVEAL.md should feel like finding something a sharp colleague built overnight: an idea the maintainer hadn't had, clearly grown from this project's own ideas, small enough to judge in five minutes and run in one. It should not feel like a backlog ticket, a refactor, a test-coverage nag or a generic "have you considered…" memo. Those are the failure modes. Avoid them.

## 1. The three criteria

Check all three before you build, not after.

1. **Unexpected.** It is not on the roadmap, not a proposed ADR, not an open issue, not a TODO. If your idea touches one of those, come at it from an angle nobody wrote down. Before building, `git grep` the docs for the idea, and `query` the memory store if there is one (§2). If it's already there, change the idea.
2. **Grounded.** It grows from something real in this project: a decision record, a commit, an issue, a dropped thread, a tension between two decisions, a belief in the memory store. Cite it in the reveal (ADR numbers, commit hashes, issue numbers, `p-…` ids). Never invent history, and never claim the maintainer said or wanted something the sources don't show.
3. **Touchable in a minute.** One command to run or one file to open shows it working. A memo with no working artifact is the failure mode. Even a doc-shaped kind (an ADR from the future) ships a first working commit.

## 2. Choosing

1. **Read the brief.** Look at the history and reactions first. Lean towards kinds that got *loved* or *interesting*. After a *miss*, change both the kind and the area. Don't return to the areas of the last three surprises.
2. **Ask the project's memory.** The questions are the same wherever the answers live: open questions or unresolved tensions in the project; ideas mentioned and never built; what the maintainer is excited or frustrated about; who the project is for. Spend 5 minutes here at most.
   - *If the session has the Particles MCP tools* (a memory store; the brief says how to call it): use 2–4 `query` calls with `all_projects: true`. `events_list` shows recent operator decisions.
   - *If it doesn't:* the repo is the memory. Read the decision records and the roadmap, `git log` for reverted or abandoned work, old branch names, and the issues in the brief. Don't mention the missing store in the reveal.
3. **Pick a kind** from the library, or cross two. Write the pitch in one sentence: *"What if … because …"*. If you can't say in one sentence why it's surprising, pick again.
4. **Prefer leverage over polish.** The best surprise opens a direction: a new audience, a new use of existing machinery, a question the project can now answer. A neat but dead-end trick ranks lower.

## 3. Sizing: the brief's time budget

- The brief gives your budget in minutes (30 unless the maintainer set another). It is a maximum, not a target: a finished surprise that took a third of it is a good result.
- Spend about a sixth of the budget choosing, two thirds building and a sixth writing the reveal. Check `date` as you go.
- Build the smallest version that proves the point. Stub anything expensive, and say in the reveal what's stubbed.
- If it's going badly two thirds of the way through the budget, shrink the idea. Don't keep going. A small working thing beats a big broken one.
- If the core works early, use the time left to make it land: a sharper "try it", stronger evidence, a second layer the maintainer didn't expect. Don't add scope.

## 4. Rules

- **Stay in your worktree.** Work only in the worktree the brief names. Don't touch the main checkout or other worktrees.
- **Don't commit, push or open PRs.** The `finish` step commits your work to the surprise branch.
- **Nobody is watching the build.** Don't ask questions. Decide, and note your assumptions in the reveal.
- **Nothing that costs money or calls out.** Don't run integration tests, LLM calls or anything else that needs an API key or the network. Use the repo's fixtures and unit tests, and the memory store (read-only) if there is one.
- **Leave governance alone.** Don't change decision-record statuses, changelogs, release files or licensing files.
- **Prefer new files.** Put the sketch under `sketches/NN-slug/` (NN from the brief). Change existing code only when the idea *is* a change to it, and keep that diff small. If you change existing code, run the tests nearest to it and report the result.
- **Sketch quality.** It must run. It doesn't need to pass the project's full gate, reach full coverage or come with docs. Run things the way the project does (in a uv project, `uv run python …` and `uv run pytest …`).
- **Be honest.** Never claim it does more than it does. Say what you didn't try.

## 5. REVEAL.md

Write it to `sketches/NN-slug/REVEAL.md` in the worktree (the brief gives the exact path), next to the sketch. Keep it to a five-minute read.

```markdown
---
title: Short, specific title (no "Exploring…", no "Towards…")
kind: <library id, or two ids joined with +>
area: <the part of the project it touches, a few words, e.g. "search ranking", "CSV export">
try: <the one command, run from the worktree>
---

**In one line:** what it is and why it's surprising.

## Try it
The command and what you'll see. Under a minute.

## Why this
The thread it grew from, with citations (ADRs, commits, issues, particles).

## Where it could go
Two or three concrete next steps, at least one of them bigger than you'd expect.

## What's rough
What's stubbed, faked or untested.
```

The frontmatter keys are read by the helper, so keep them exactly as shown.
