# AGENTS.md

How work is done in surprise-me. This file belongs to the project: edit
it freely. Rules that come from project-skeleton live in `.skeleton/rules/`
and are imported by `CLAUDE.md`; don't copy them here.

## Project overview

Surprise sketches for your software project, made by your coding agent

<!-- What the project is, who uses it, and the one or two ideas a newcomer
must understand first. -->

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

<!-- Naming, layering, error handling, logging: whatever a newcomer would
otherwise get wrong. -->

## Rules learned

<!-- One rule per incident, with what happened. For example:
- Stage named paths, never `git add -A`: a broad add swept another session's
  half-done work into an unrelated commit (2026-03-02). -->
