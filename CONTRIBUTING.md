# Contributing

Thanks for looking. This is a small, one-person project, so the most useful
contributions are also small: a bug report with the command that failed, a
fix with a test, or a new kind of surprise that worked on your project.

## Before a large change

Open an issue first and say what you want to change and why. The director
and the library decide what a surprise feels like, and a rewrite of either
is hard to judge from a diff.

## Setup

You need [uv](https://docs.astral.sh/uv/) and Python 3.11 or newer.

```bash
uv sync
uv run pre-commit install
```

## The gate

```bash
uv run pre-commit run --all-files
```

CI runs exactly this, on the oldest and the newest supported Python. A local
pass predicts a CI pass.

## Making a change

- Work on a branch and open a pull request against `main`.
- Sign off every commit with `git commit -s`. The sign-off certifies the
  [Developer Certificate of Origin](https://developercertificate.org/): you
  wrote the change, or have the right to submit it under the project's
  licence. CI rejects a pull request with an unsigned commit.
- New source files carry an SPDX header; copy one from a neighbouring file.
  `reuse lint` in the gate checks it.
- Contributions are licensed under [MIT](LICENSE), like the rest of the
  project.

## What goes where

- **`skills/surprise/director.md` and `skills/surprise/library/`** are the
  product. Change them the way you would change code, and say in the pull
  request which real surprise showed the change was needed or that it worked.
  A new library entry should come from a surprise that landed.
- **`src/surprise_me/cli.py`** is the helper. It is standard library only
  and runs as a plain script, because the skills call it with no install.
  Don't add dependencies.
- **The skills, the director and the README describe the same commands.**
  Change them together.
- **Tests** follow [tests/AGENTS.md](tests/AGENTS.md). They run against
  throwaway git repositories and never reach the network.

[AGENTS.md](AGENTS.md) has the full conventions; it is written for coding
agents and is accurate for people too.

## Maintainer-only parts

`.skeleton/`, `.claude/skills/adopt/`, `.claude/skills/checkup/` and
`.copier-answers.yml` come from a project template that isn't public yet.
Leave them as they are.

## Security

Report vulnerabilities privately; see [SECURITY.md](SECURITY.md).
