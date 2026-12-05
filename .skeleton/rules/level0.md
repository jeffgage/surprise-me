<!-- Skeleton-owned: rendered by project-skeleton. Don't edit by hand; put
project rules in AGENTS.md. -->

# Level 0 rules (project-skeleton)

## Every change

- Work on a branch and land it through a pull request.
- Commit with `git commit -s`. The sign-off check runs after every other
  commit hook, so a forgotten `-s` costs the whole gate twice.
- Stage named paths (`git add path/one path/two`), never `git add -A` or
  `git add .`: a broad add once swept another session's half-done work into
  an unrelated commit.
- Run the gate with `uv run pre-commit run --all-files` before pushing. CI
  runs exactly that file, so a local pass predicts a CI pass.
- Run tools with `uv run`, which already uses the project environment. Never
  prefix commands with `export PATH=…`.

## Tests

- Unit tests never reach the network or a paid service; `tests/_network_guard.py`
  enforces it. Mark a test that must with `@pytest.mark.integration`.
- Select tests by marker, never by a shell glob: a glob that matches nothing
  can run the whole tree, live tier included.
- CI tests the oldest and the newest supported Python. A change that passes
  only on the newest is not done.

## CI

- Gate a job with job-level `if:`, never a workflow-level `paths:` filter. A
  filtered-out workflow reports nothing, and a required check that never
  reports blocks its pull request forever.
- Pin every action to a full commit SHA with a version comment.

## Merges

- The conflict-marker check reads every tracked file on every commit, and
  knows all four marker forms, including diff3's base marker.

## Structure

- No import cycles between the package's top-level subpackages
  (`lint-imports`). Forbidding them early is cheap; removing them later isn't.

## Practices

- Practices beyond Level 0 are adopted one at a time, when their trigger
  fires, through the adopt skill (`.claude/skills/adopt/SKILL.md`). Each
  adoption, removal, decline or upgrade is its own pull request, logged in
  `docs/practices.md`.
- `.copier-answers.yml` is never edited by hand.
- Files marked "skeleton-owned" are updated by the skeleton; put project
  rules and changes in the project-owned files instead (`AGENTS.md`,
  `tests/AGENTS.md`, `docs/`).
