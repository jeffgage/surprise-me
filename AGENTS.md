# AGENTS.md

How work is done in surprise-me. This file belongs to the project: edit
it freely. Rules that come from project-skeleton live in `.skeleton/rules/`
and are imported by `CLAUDE.md`; don't copy them here.

## Project overview

Surprise sketches for your software project, made by your coding agent.

surprise-me is a Claude Code and Codex plugin. Its two skills (`skills/surprise/` and
`skills/surprise-review/`) make a short, time-boxed sketch for a target repository
in a throwaway worktree, then talk it over with the maintainer and record how
it landed. `src/surprise_me/cli.py` is the helper they call: the predictable
steps (numbering, the brief, the history, the commit) and a headless
fallback. Two ideas matter most:

- **The markdown is the product.** `skills/surprise/director.md` and the
  library decide whether a surprise is delightful or boring. Treat changes to
  them like code changes, and judge them by real surprises.
- **State lives in the target repo**, under `.claude/surprises/` (an
  append-only `history.jsonl`) and `.claude/worktrees/`. Never in this repo.

## Setup

```bash
uv sync
uv run pre-commit install
```

## Build and test

```bash
uv run pre-commit run --all-files   # the whole gate, exactly as CI runs it
uv run pytest -m "not integration"  # unit tests only
```

## Workflow

- Work on a branch and land it through a pull request.
- Commit with `git commit -s`.
- Record each practice you adopt or decline in `docs/practices.md`, through
  the adopt skill.

## Conventions

- `cli.py` is stdlib only and runs as a plain script (`python3 …/cli.py`),
  because the skills call it without an install. Don't add dependencies or
  import it through the package `__init__`.
- User-facing errors raise `SurpriseError`; `main` prints them without a
  traceback.
- `history.jsonl` is append-only: add events, never rewrite lines. Older
  entries may lack newer fields, so read them with `.get`.
- The skills, the director and the README describe the same commands. Change
  them together.
- Tests run against throwaway git repos with an isolated git config
  (`GIT_CONFIG_GLOBAL`), never the owner's.

## Rules learned

<!-- One rule per incident, with what happened. For example:
- Stage named paths, never `git add -A`: a broad add swept another session's
  half-done work into an unrelated commit (2026-03-02). -->
