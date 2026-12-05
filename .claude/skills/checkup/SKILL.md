---
name: checkup
description: Report which project-skeleton practice modules' triggers have fired, and propose adopting the ones that have. Read-only. Use when the owner says "checkup", "which practices should we adopt", "is it time for <module>", or from a scheduled task.
---

# checkup: which practices does this project need now?

Skeleton-owned. Run the script from the project root, with Copier available:

```bash
uv run --no-project --with copier==9.19.1 python .skeleton/bin/checkup.py
```

Add `--unattended` when no one is there to answer (a scheduled task): the
script then asks nothing and lists each question as the owner's call.

## Steps

1. **Run it.** Interactively, it asks the owner each trigger question it
   can't settle from the repository. Pass the owner's answers through as they
   give them; don't answer for them.
2. **Report** the result in a few lines: which modules fired, which are the
   owner's call, whether any adopted module's verify commands now fail, and
   whether a newer skeleton tag exists.
3. **Propose, don't act.** For each fired module, say in one sentence what it
   would add and why its trigger fired, and offer to adopt it with the adopt
   skill. A module marked "new since this project's skeleton tag" needs
   `adopt.py upgrade` first, in its own pull request.
4. **Record what the owner decides.** A yes goes through the adopt skill. A
   no is recorded with `adopt.py decline <module> --reason "<their words>"`,
   which checkup then respects until a machine signal fires again.

checkup never changes a file. A failing verify command is a drift report:
show it to the owner rather than fixing it unasked.
