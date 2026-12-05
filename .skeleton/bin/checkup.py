#!/usr/bin/env python3

# SPDX-FileCopyrightText: 2026 The project-skeleton authors
#
# SPDX-License-Identifier: Apache-2.0

"""Report which practice modules' triggers have fired, without changing anything.

Skeleton-owned (Level 0). The ``checkup`` skill (.claude/skills/checkup/SKILL.md)
drives this script. It reads the **newest** skeleton tag's catalog, so it sees
modules added since this project was rendered, and for every module reports:

    fired          a machine signal fired (or the owner answered yes): adopt it?
    owner's call   no machine signal fired, and a question needs the owner
    not fired      nothing fired
    declined       recorded as declined in docs/practices.md, and no signal
                   has fired since (a fired signal reopens it)
    adopted        already adopted; its verify commands are re-run to catch drift

It never edits a file or opens a pull request: writing a decline is
``adopt.py decline``'s job. Run unattended (``--unattended``, for example from a
scheduled task), it asks nothing and lists every question as the owner's call.

    uv run --no-project --with copier==9.19.1 python .skeleton/bin/checkup.py
"""

from __future__ import annotations

import argparse
import datetime as dt
import fnmatch
import json
import re
import shlex
import subprocess
import sys
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from adopt import PRACTICES, Module, load_catalog, read_answers  # noqa: E402

_TAG = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
_ROW = re.compile(r"^\|\s*(\d{4}-\d{2}-\d{2})\s*\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*(.*?)\s*\|$")


@dataclass(frozen=True)
class Facts:
    """What the signals look at, gathered once from the repository."""

    branches: tuple[str, ...]
    worktrees: int
    files: tuple[str, ...]
    age_days: int
    root: Path = Path(".")

    def lines(self, pattern: str) -> int:
        total = 0
        for name in self.files:
            if fnmatch.fnmatch(name, pattern):
                try:
                    total += len((self.root / name).read_text("utf-8").splitlines())
                except (OSError, UnicodeDecodeError):
                    continue
        return total


@dataclass
class SignalResult:
    kind: str
    fired: bool | None  # None: not machine-checkable here (needs the owner)
    detail: str


@dataclass
class ModuleReport:
    id: str
    title: str
    status: str
    when: str
    signals: list[SignalResult] = field(default_factory=list)
    note: str = ""


Asker = Callable[[str], bool | None]


def _git(root: Path, *args: str) -> str:
    proc = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)
    return proc.stdout if proc.returncode == 0 else ""


def gather_facts(root: Path, today: dt.date) -> Facts:
    refs = _git(root, "for-each-ref", "--format=%(refname:short)", "refs/heads", "refs/remotes")
    names = set()
    for ref in refs.split():
        if ref.endswith("/HEAD"):
            continue
        names.add(ref.split("/", 1)[1] if ref.startswith("origin/") else ref)
    worktrees = _git(root, "worktree", "list", "--porcelain").count("\nworktree ") + 1
    first = _git(root, "log", "--reverse", "--format=%as", "--max-parents=0").split()
    age = (today - dt.date.fromisoformat(first[0])).days if first else 0
    files = tuple(_git(root, "ls-files").splitlines())
    return Facts(tuple(sorted(names)), worktrees, files, age, root)


def evaluate(signal: dict[str, Any], facts: Facts, ask: Asker | None) -> SignalResult:
    """One signal against the facts. ``ask`` is None when running unattended."""
    kind = str(signal.get("kind"))
    need = int(signal.get("at_least", 1))
    if kind == "branches":
        pattern = str(signal.get("pattern", "*"))
        n = sum(fnmatch.fnmatch(b, pattern) for b in facts.branches)
        return SignalResult(kind, n >= need, f"{n} branch(es) match {pattern!r} (needs {need})")
    if kind == "worktrees":
        n = facts.worktrees
        return SignalResult(kind, n >= need, f"{n} worktree(s) (needs {need})")
    if kind == "paths":
        pattern = str(signal.get("glob", ""))
        n = sum(fnmatch.fnmatch(f, pattern) for f in facts.files)
        return SignalResult(kind, n >= need, f"{n} tracked file(s) match {pattern!r}")
    if kind == "lines":
        pattern = str(signal.get("glob", "*.py"))
        n = facts.lines(pattern)
        return SignalResult(kind, n >= need, f"{n} line(s) in {pattern!r} (needs {need})")
    if kind == "age":
        n = facts.age_days
        return SignalResult(kind, n >= need, f"{n} day(s) since the first commit (needs {need})")
    if kind == "ask":
        question = str(signal.get("question", ""))
        answer = ask(question) if ask else None
        detail = question if answer is None else f"{question} ({'yes' if answer else 'no'})"
        return SignalResult(kind, answer, detail)
    return SignalResult(kind, None, f"{kind} signals are not evaluated here yet")


def latest_declines(practices: str) -> dict[str, tuple[str, str]]:
    """Module id -> (date, reason) for modules whose latest logged action is a decline."""
    last: dict[str, tuple[str, str, str]] = {}
    for line in practices.splitlines():
        m = _ROW.match(line.strip())
        if m:
            day, module, action, reason = m.groups()
            last[module] = (day, action, reason)
    return {m: (day, reason) for m, (day, action, reason) in last.items() if action == "declined"}


def newest_tag(tags: list[str]) -> str | None:
    versions = [(tuple(int(x) for x in m.groups()), t) for t in tags if (m := _TAG.match(t))]
    return max(versions)[1] if versions else None


def remote_tags(src: str) -> list[str]:
    proc = subprocess.run(
        ["git", "ls-remote", "--tags", "--refs", src], capture_output=True, text=True, check=False
    )
    return [
        line.split("refs/tags/", 1)[1] for line in proc.stdout.splitlines() if "refs/tags/" in line
    ]


def classify(
    module: Module,
    answers: dict[str, Any],
    current_ids: set[str],
    declines: dict[str, tuple[str, str]],
    facts: Facts,
    ask: Asker | None,
    verify: Callable[[str], bool],
) -> ModuleReport:
    report = ModuleReport(module.id, module.title, "not fired", module.when)
    if answers.get(module.id):
        failed = [c for c in module.verify if not verify(c)]
        report.status = "adopted"
        report.note = "verify failed: " + "; ".join(failed) if failed else "verify passed"
        return report
    machine = [s for s in module.signals if s.get("kind") != "ask"]
    questions = [s for s in module.signals if s.get("kind") == "ask"]
    report.signals = [evaluate(s, facts, None) for s in machine]
    fired = any(r.fired for r in report.signals)
    if module.id in declines and not fired:
        day, reason = declines[module.id]
        report.status = "declined"
        report.note = f"declined {day}: {reason}"
        return report
    if not fired:
        answered = [evaluate(s, facts, ask) for s in questions]
        report.signals += answered
        fired = any(r.fired for r in answered)
        if not fired and any(r.fired is None for r in report.signals):
            report.status = "owner's call"
    if fired:
        report.status = "fired"
        if module.id in declines:
            report.note = f"declined {declines[module.id][0]}, but a signal has fired since"
    if module.id not in current_ids:
        extra = "new since this project's skeleton tag: run `adopt.py upgrade` first"
        report.note = f"{report.note}; {extra}" if report.note else extra
    return report


def render(reports: list[ModuleReport], header: list[str]) -> str:
    order = ["fired", "owner's call", "not fired", "declined", "adopted"]
    titles = {
        "fired": "Fired: consider adopting",
        "owner's call": "The owner's call",
        "not fired": "Not fired",
        "declined": "Declined",
        "adopted": "Adopted",
    }
    out = ["# Practice checkup", "", *header, ""]
    for status in order:
        group = [r for r in reports if r.status == status]
        if not group:
            continue
        out += [f"## {titles[status]}", ""]
        for r in group:
            line = f"- **{r.id}**: {r.title}"
            if r.note:
                line += f" ({r.note})"
            out.append(line)
            if status in ("fired", "owner's call"):
                out.append(f"  - Adopt when: {r.when}")
            for s in r.signals:
                mark = {True: "fired", False: "no", None: "ask"}[s.fired]
                out.append(f"  - [{mark}] {s.kind}: {s.detail}")
            if status == "fired":
                out.append(f'  - Adopt with: `adopt.py adopt {r.id} --reason "…"`')
        out.append("")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--unattended", action="store_true", help="ask nothing")
    parser.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    args = parser.parse_args(argv)

    root = Path.cwd()
    answers = read_answers(root)
    src = str(answers["_src_path"])
    current = str(answers.get("_commit", "HEAD"))
    latest = newest_tag(remote_tags(src)) or current
    catalog = load_catalog(src, latest)
    current_ids = set(load_catalog(src, current)) if latest != current else set(catalog)
    practices = (root / PRACTICES).read_text("utf-8") if (root / PRACTICES).exists() else ""
    facts = gather_facts(root, dt.date.today())

    def ask(question: str) -> bool | None:
        reply = input(f"{question} [y/N/skip] ").strip().lower()
        return None if reply in ("s", "skip") else reply in ("y", "yes")

    def verify(command: str) -> bool:
        return (
            subprocess.run(
                shlex.split(command), cwd=root, capture_output=True, check=False
            ).returncode
            == 0
        )

    asker = None if args.unattended or not sys.stdin.isatty() else ask
    reports = [
        classify(m, answers, current_ids, latest_declines(practices), facts, asker, verify)
        for m in catalog.values()
    ]
    if args.json:
        print(json.dumps([asdict(r) for r in reports], indent=2))
        return 0
    header = [f"Skeleton: `{src}` at {current}."]
    if latest != current:
        header.append(f"A newer skeleton, {latest}, exists: `adopt.py upgrade` moves to it.")
    print(render(reports, header))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
