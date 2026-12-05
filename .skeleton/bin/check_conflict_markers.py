#!/usr/bin/env python3

# SPDX-FileCopyrightText: 2026 The project-skeleton authors
#
# SPDX-License-Identifier: Apache-2.0

"""Fail if any tracked file carries an unresolved merge-conflict marker.

Skeleton-owned (Level 0): the local pre-commit hook and CI both run it, so the
two gates cannot disagree. It replaces the stock ``check-merge-conflict`` hook,
which has two gaps: it does nothing unless git is mid-merge (so it never runs
on an ordinary commit, an amend, or after ``git rebase --continue``, which runs
no hooks), and it has no pattern for the seven-bar base marker that
``merge.conflictstyle = diff3`` / ``zdiff3`` writes.

``git grep`` over the worktree, not a diff, so the result does not depend on
which files a change touches. Each marker is anchored at line start; the bare
``=======`` divider is matched only at exactly seven characters, so a Markdown
setext underline (longer) does not match.

Usage:
    python3 .skeleton/bin/check_conflict_markers.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

# The four marker forms git writes: ours, theirs, the diff3/zdiff3 base, and the
# divider. Built from repeated characters so this file never matches itself.
PATTERN = "^(" + "|".join(["<" * 7 + " ", ">" * 7 + " ", r"\|" * 7 + " ", "=" * 7 + "$"]) + ")"


def find_markers(root: Path) -> list[str]:
    """``path:line:text`` for every conflict-marker line in ``root``'s tracked files."""
    proc = subprocess.run(
        ["git", "grep", "-n", "-I", "-E", PATTERN, "--", "."],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    # git grep exits 1 when nothing matches, 0 on a match, >1 on an error.
    if proc.returncode > 1:
        raise RuntimeError(proc.stderr.strip() or f"git grep exited {proc.returncode}")
    return proc.stdout.splitlines()


def main() -> int:
    hits = find_markers(Path.cwd())
    if not hits:
        return 0
    for hit in hits:
        print(hit)
    print(f"error: {len(hits)} unresolved merge-conflict marker line(s) found.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
