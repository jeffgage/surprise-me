---
name: adopt
description: Adopt, remove, decline or upgrade a project-skeleton practice module, one pull request per change. Use when the owner says "adopt <module>", "remove <module>", "decline <module>", "upgrade the skeleton", "what practices do we have", or when a checkup reports a fired trigger the owner wants to act on.
---

# adopt: change which practices this project uses

Skeleton-owned. This project was rendered from project-skeleton, and
`.copier-answers.yml` records which practice modules it has. This skill
changes that set, one module per pull request, with
`.skeleton/bin/adopt.py` doing the mechanical part.

Run the script from the project root, with Copier available:

```bash
uv run --no-project --with copier==9.19.1 python .skeleton/bin/adopt.py <mode> …
```

## Steps

1. **Show the catalog.** Run `adopt.py status`. It lists every module at the
   project's current skeleton tag and whether it is adopted.
2. **Explain before changing anything.** For the module the owner named, read
   its catalog entry (`modules/<id>/MODULE.md` in the skeleton at the tag that
   `status` printed): what it installs, its trigger, the GitHub features it
   needs, and the lessons behind it. Tell the owner in a few sentences what
   will change, and wait for a yes.
3. **Run one mode:**
   - `adopt.py adopt <module> --reason "<why now>"`
   - `adopt.py remove <module> --reason "<why>"`
   - `adopt.py decline <module> --reason "<why not>"` (records the decline only)
   - `adopt.py upgrade --reason "<why>"` (moves to the newest skeleton tag)

   The script refuses a dirty tree, an unmet dependency, a missing GitHub
   feature, or removing a module another adopted module depends on. Report
   any refusal as it stands; don't work around it.
4. **Review the diff.** Run `git status` and `git diff`. An adoption must
   change only that module's files, its marked blocks in the shared files, the
   answers file, and `docs/practices.md`. If anything else changed, stop and
   tell the owner: an upgrade rode along, which `--vcs-ref=:current:` exists to
   prevent. An upgrade can conflict in the shared files; resolve the inline
   markers, keeping the project's edits and the template's change.
5. **Gate and commit.** Run `uv sync` and `uv run pre-commit run --all-files`,
   then stage the changed paths by name and commit with `git commit -s`.
6. **Open the pull request** with `gh pr create`, titled after the change (for
   example, "Adopt the adr practice module"), and give the owner the link.

## Never

- Edit `.copier-answers.yml` by hand.
- Delete a module's files by hand to remove it: Copier would stop updating
  them for good. Use `remove`.
- Combine two modes, or an upgrade and an adoption, in one pull request.
