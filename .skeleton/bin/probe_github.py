#!/usr/bin/env python3

# SPDX-FileCopyrightText: 2026 The project-skeleton authors
#
# SPDX-License-Identifier: Apache-2.0

"""Report which GitHub features a repository can use, without changing anything.

Skeleton-owned (Level 0). The ``bootstrap`` and ``adopt`` skills run it before
they offer to turn a feature on, so they report what the account's plan allows
instead of promising it. Every call is a GET through the ``gh`` CLI, with the
caller's own credentials.

Each feature is reported as one of:

    enabled      on now
    available    the plan allows it, but it is off
    unavailable  the plan or visibility does not allow it (the note says what would)
    unknown      the probe could not tell (for example, no admin access)

Usage:
    python3 .skeleton/bin/probe_github.py OWNER/REPO [--json]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections.abc import Callable
from dataclasses import asdict, dataclass

# One GET: route -> (HTTP status, decoded JSON body or None).
Getter = Callable[[str], tuple[int, object]]

_PRO_HINT = "needs GitHub Pro, an organization plan that includes it, or a public repository"


@dataclass(frozen=True)
class Probe:
    """One feature's state, with a note on what would change it."""

    feature: str
    state: str
    note: str = ""


def gh_get(route: str) -> tuple[int, object]:
    """GET ``route`` with ``gh api --include``; return the status and the JSON body."""
    proc = subprocess.run(
        ["gh", "api", "--include", route], capture_output=True, text=True, check=False
    )
    head, _, body = proc.stdout.partition("\r\n\r\n")
    if not body:
        head, _, body = proc.stdout.partition("\n\n")
    try:
        status = int(head.split()[1])
    except (IndexError, ValueError):
        return 0, None
    try:
        return status, json.loads(body) if body.strip() else None
    except json.JSONDecodeError:
        return status, None


def _message(body: object) -> str:
    return str(body.get("message", "")) if isinstance(body, dict) else ""


def classify_protection(status: int, body: object) -> Probe:
    """Branch protection on the default branch."""
    if status == 200:
        return Probe("branch_protection", "enabled")
    if status == 404 and "not protected" in _message(body).lower():
        return Probe("branch_protection", "available", "the default branch is not protected yet")
    if status == 403:
        return Probe("branch_protection", "unavailable", _PRO_HINT)
    return Probe("branch_protection", "unknown", f"HTTP {status}: {_message(body)}".strip())


def classify_rulesets(status: int, body: object) -> Probe:
    """Repository rulesets (the newer form of branch protection)."""
    if status == 200:
        state = "enabled" if isinstance(body, list) and body else "available"
        return Probe("rulesets", state)
    if status == 403:
        return Probe("rulesets", "unavailable", _PRO_HINT)
    return Probe("rulesets", "unknown", f"HTTP {status}: {_message(body)}".strip())


def classify_vulnerability_alerts(status: int) -> Probe:
    """Dependabot alerts, available on every plan."""
    if status == 204:
        return Probe("dependabot_alerts", "enabled")
    if status == 404:
        return Probe("dependabot_alerts", "available", "off; every plan allows it")
    return Probe("dependabot_alerts", "unknown", f"HTTP {status}")


def classify_secret_scanning(repo: object) -> Probe:
    """Secret scanning: public repos, or private ones in an org with Secret Protection."""
    if not isinstance(repo, dict):
        return Probe("secret_scanning", "unknown", "could not read the repository")
    analysis = repo.get("security_and_analysis") or {}
    status = (analysis.get("secret_scanning") or {}).get("status")
    owner_type = (repo.get("owner") or {}).get("type")
    if status == "enabled":
        return Probe("secret_scanning", "enabled")
    if not repo.get("private"):
        return Probe("secret_scanning", "available", "off; public repositories allow it")
    if owner_type == "User":
        return Probe(
            "secret_scanning",
            "unavailable",
            "private personal repositories don't get it; it needs GitHub Secret "
            "Protection on a Team or Enterprise organization, or a public repository",
        )
    if status == "disabled":
        return Probe("secret_scanning", "available", "off")
    return Probe("secret_scanning", "unknown", "needs Secret Protection on the organization")


def probe(repo: str, get: Getter = gh_get) -> list[Probe]:
    """Probe every feature of ``repo`` (``OWNER/NAME``)."""
    status, info = get(f"repos/{repo}")
    if status != 200 or not isinstance(info, dict):
        raise RuntimeError(f"cannot read {repo}: HTTP {status} {_message(info)}".strip())
    branch = str(info.get("default_branch") or "main")
    return [
        classify_protection(*get(f"repos/{repo}/branches/{branch}/protection")),
        classify_rulesets(*get(f"repos/{repo}/rulesets")),
        classify_vulnerability_alerts(get(f"repos/{repo}/vulnerability-alerts")[0]),
        classify_secret_scanning(info),
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("repo", help="OWNER/NAME")
    parser.add_argument("--json", action="store_true", help="print JSON instead of a table")
    args = parser.parse_args(argv)
    try:
        results = probe(args.repo)
    except RuntimeError as exc:
        print(f"probe_github: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps([asdict(r) for r in results], indent=2))
        return 0
    for r in results:
        print(f"{r.feature:<18} {r.state:<12} {r.note}".rstrip())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
