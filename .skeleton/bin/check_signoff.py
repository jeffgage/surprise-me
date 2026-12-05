#!/usr/bin/env python3

# SPDX-FileCopyrightText: 2026 The project-skeleton authors
#
# SPDX-License-Identifier: Apache-2.0

"""Enforce the DCO ``Signed-off-by`` trailer on every commit.

Skeleton-owned (Level 0). A Developer Certificate of Origin sign-off is the
contributor gate; this script enforces it in two places:

  check_signoff.py <commit-msg-file>
      ``commit-msg`` stage hook. The message being committed must carry a
      well-formed ``Signed-off-by: Name <email>`` trailer whose email matches
      ``git config user.email`` (what ``git commit -s`` produces).

  check_signoff.py --range <base>..<head>
      CI on a pull request. Every commit in the range must carry a
      ``Signed-off-by`` trailer whose email matches that commit's author.

Exempt: merge commits; autosquash commits (``fixup!`` / ``squash!`` /
``amend!``), which fold into a signed-off target; and bot authors (``--range``
only), such as Dependabot, which can never sign off as their noreply author.
The check runs last among the commit hooks, so a forgotten ``-s`` costs the
whole gate twice: always commit with ``git commit -s``.

``git commit --no-verify`` bypasses it locally; CI remains the backstop. Pure
stdlib, so it runs the same under ``git``, ``uv`` and a bare ``python3``.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys

# `Signed-off-by: Display Name <email@example.com>` — git's exact trailer key,
# tolerating trailing whitespace. The name must be non-empty and the email must
# look like an address (an `@` between non-`<>` runs).
_SIGNOFF_RE = re.compile(
    r"^Signed-off-by:\s+(?P<name>.+?)\s+<(?P<email>[^<>@\s]+@[^<>@\s]+)>\s*$",
    re.MULTILINE,
)
_AUTOSQUASH_RE = re.compile(r"^(fixup|squash|amend)! ", re.IGNORECASE)

# GitHub assigns App/bot commit authors a noreply address of the form
# `<id>+<app>[bot]@users.noreply.github.com`. The `[bot]@` marker is the
# distinguishing token (a human's noreply is `<id>+<username>@…`). Bots cannot
# emit a Signed-off-by matching this author, so `--range` exempts them. This is
# an honour-system provenance gate, not a security control (`--no-verify`
# already bypasses it locally), so the residual "human spoofs a bot address"
# case is out of scope — the same posture the standard DCO app takes.
_BOT_AUTHOR_SUFFIX = "[bot]@users.noreply.github.com"

_HOWTO = (
    "Add one with `git commit -s` (or `--signoff`), which appends:\n"
    "    Signed-off-by: Your Name <your.email@example.com>\n"
    "Fix an existing series with `git rebase --signoff <base>`.\n"
    "By signing off you certify the Developer Certificate of Origin\n"
    "(https://developercertificate.org). The name and email must match your\n"
    "git author identity."
)


def _strip_comments(message: str) -> str:
    """Drop git comment lines and anything past the `--- >8 ---` scissors line."""
    lines: list[str] = []
    for line in message.splitlines():
        if line.startswith("# ------------------------ >8"):
            break
        if line.startswith("#"):
            continue
        lines.append(line)
    return "\n".join(lines)


def _is_exempt(message: str) -> bool:
    """Merge and autosquash commits do not require a sign-off."""
    subject = next((ln for ln in message.splitlines() if ln.strip()), "")
    return subject.startswith("Merge ") or bool(_AUTOSQUASH_RE.match(subject))


def _is_bot_author(email: str) -> bool:
    """True for a GitHub App / bot commit author (e.g. Dependabot)."""
    return email.lower().endswith(_BOT_AUTHOR_SUFFIX)


def _signoff_emails(message: str) -> list[str]:
    return [m.group("email").lower() for m in _SIGNOFF_RE.finditer(message)]


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout.strip()


def check_message_file(path: str) -> int:
    """Validate a single in-progress commit message (commit-msg hook)."""
    with open(path, encoding="utf-8") as fh:
        message = _strip_comments(fh.read())

    if _is_exempt(message):
        return 0

    emails = _signoff_emails(message)
    if not emails:
        print(f"DCO: commit is missing a Signed-off-by line.\n\n{_HOWTO}", file=sys.stderr)
        return 1

    try:
        author_email = _git("config", "user.email").lower()
    except subprocess.CalledProcessError:
        author_email = ""  # unset locally — fall back to presence-only

    if author_email and author_email not in emails:
        print(
            f"DCO: Signed-off-by does not match your git identity "
            f"({author_email!r}).\nFound sign-off(s) for: "
            f"{', '.join(emails)}\n\n{_HOWTO}",
            file=sys.stderr,
        )
        return 1
    return 0


def check_range(rev_range: str) -> int:
    """Validate every non-merge commit in `base..head` (CI on a PR)."""
    shas = _git("rev-list", "--no-merges", rev_range).split()
    failures: list[str] = []
    for sha in shas:
        message = _git("show", "-s", "--format=%B", sha)
        if _is_exempt(message):
            continue
        author_email = _git("show", "-s", "--format=%ae", sha).lower()
        if _is_bot_author(author_email):
            continue
        if author_email not in _signoff_emails(message):
            subject = _git("show", "-s", "--format=%s", sha)
            failures.append(f"  {sha[:12]} {subject}  (author <{author_email}>)")

    if failures:
        print(
            "DCO: the following commit(s) lack a Signed-off-by matching their "
            "author:\n" + "\n".join(failures) + f"\n\n{_HOWTO}",
            file=sys.stderr,
        )
        return 1
    print(f"DCO: {len(shas)} commit(s) signed off.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "message_file",
        nargs="?",
        help="path to the commit message file (commit-msg stage)",
    )
    group.add_argument(
        "--range",
        dest="rev_range",
        help="commit range base..head to validate (CI)",
    )
    args = parser.parse_args(argv)

    if args.rev_range:
        return check_range(args.rev_range)
    return check_message_file(args.message_file)


if __name__ == "__main__":
    raise SystemExit(main())
