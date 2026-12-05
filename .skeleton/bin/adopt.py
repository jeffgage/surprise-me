#!/usr/bin/env python3

# SPDX-FileCopyrightText: 2026 The project-skeleton authors
#
# SPDX-License-Identifier: Apache-2.0

"""Adopt, remove, decline or upgrade a project-skeleton practice module.

Skeleton-owned (Level 0). The ``adopt`` skill (.claude/skills/adopt/SKILL.md)
drives this script; each run makes exactly one change, on a new branch, for one
pull request. It never commits: the skill (or you) reviews the diff, commits
with ``git commit -s`` and opens the PR.

    adopt <module>       copier update --defaults --data <module>=true --vcs-ref=:current:
    remove <module>      copier update --defaults --data <module>=false --vcs-ref=:current:
    decline <module>     records the decline in docs/practices.md only
    upgrade              copier update --defaults (to the newest skeleton tag)
    status               lists every module in the catalog and its answer

``--vcs-ref=:current:`` re-renders at the project's current skeleton tag, so an
adoption never carries a template upgrade with it; upgrades always travel in
their own PR. Removal flips the answer to false: deleting a module's files by
hand would make Copier treat them as deliberately excluded and stop updating
them. The answers file is never edited by hand.

Run it with Copier available, from the project root:

    uv run --no-project --with copier==9.19.1 python .skeleton/bin/adopt.py status
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import fnmatch
import shlex
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

ANSWERS = ".copier-answers.yml"
PRACTICES = Path("docs/practices.md")


@dataclass(frozen=True)
class Module:
    """The parts of a catalog entry (modules/<id>/MODULE.md) this script uses."""

    id: str
    title: str
    depends: tuple[str, ...]
    requires_github: tuple[str, ...]
    verify: tuple[str, ...]
    when: str = ""
    signals: tuple[dict[str, Any], ...] = ()
    owns: tuple[str, ...] = ()
    # Owned paths that belong to the project once rendered (copier.yml's
    # _skip_if_exists): removal keeps them.
    project_owned: tuple[str, ...] = ()


def _run(cmd: list[str], cwd: Path, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=check)


def read_answers(root: Path) -> dict[str, Any]:
    data = yaml.safe_load((root / ANSWERS).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "_src_path" not in data:
        raise SystemExit(f"adopt: {ANSWERS} is missing or has no _src_path")
    return data


def parse_module(text: str) -> Module:
    """Read a MODULE.md's YAML frontmatter."""
    if not text.startswith("---\n"):
        raise ValueError("MODULE.md has no frontmatter")
    front = yaml.safe_load(text[4 : text.index("\n---", 4)])
    return Module(
        id=str(front["id"]),
        title=str(front["title"]),
        depends=tuple(front.get("depends") or ()),
        requires_github=tuple(front.get("requires_github") or ()),
        verify=tuple(front.get("verify") or ()),
        when=" ".join(str((front.get("trigger") or {}).get("when", "")).split()),
        signals=tuple((front.get("trigger") or {}).get("signals") or ()),
        owns=tuple(front.get("owns") or ()),
    )


def load_catalog(src: str, ref: str) -> dict[str, Module]:
    """Every module in the skeleton at ``ref``, read from a temporary clone."""
    with tempfile.TemporaryDirectory(prefix="skeleton-catalog-") as tmp:
        _run(["git", "clone", "--quiet", "--no-checkout", src, tmp], Path.cwd())
        _run(["git", "checkout", "--quiet", ref], Path(tmp))
        copier = yaml.safe_load(Path(tmp, "copier.yml").read_text(encoding="utf-8")) or {}
        skip = [str(p) for p in copier.get("_skip_if_exists") or []]
        modules = {}
        for path in sorted(Path(tmp, "modules").glob("*/MODULE.md")):
            module = parse_module(path.read_text(encoding="utf-8"))
            kept = tuple(p for p in module.owns if any(fnmatch.fnmatch(p, g) for g in skip))
            modules[module.id] = dataclasses.replace(module, project_owned=kept)
        return modules


def unmet_depends(module: Module, answers: dict[str, Any]) -> list[str]:
    """Modules ``module`` depends on that the project has not adopted."""
    return [dep for dep in module.depends if not answers.get(dep)]


def dependents(module_id: str, catalog: dict[str, Module], answers: dict[str, Any]) -> list[str]:
    """Adopted modules that depend on ``module_id``."""
    return [m.id for m in catalog.values() if answers.get(m.id) and module_id in m.depends]


def practices_row(day: dt.date, module: str, action: str, reason: str) -> str:
    """One row of the docs/practices.md log."""
    cell = reason.replace("|", "\\|").replace("\n", " ").strip() or "—"
    return f"| {day.isoformat()} | {module} | {action} | {cell} |\n"


def log_practice(root: Path, module: str, action: str, reason: str) -> None:
    path = root / PRACTICES
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if text and not text.endswith("\n"):
        text += "\n"
    path.write_text(text + practices_row(dt.date.today(), module, action, reason), "utf-8")


def ensure_clean(root: Path) -> None:
    status = _run(["git", "status", "--porcelain"], root).stdout.strip()
    if status:
        raise SystemExit("adopt: the working tree is not clean; commit or stash first:\n" + status)


def new_branch(root: Path, name: str) -> None:
    """Switch to a new branch ``name``, or ``name-2``, ``name-3``… if it is taken."""
    candidate, n = name, 1
    while _run(["git", "rev-parse", "--verify", "--quiet", candidate], root, check=False).stdout:
        n += 1
        candidate = f"{name}-{n}"
    proc = _run(["git", "switch", "-c", candidate], root, check=False)
    if proc.returncode:
        raise SystemExit(f"adopt: cannot create branch {candidate}: {proc.stderr.strip()}")


def copier_update(root: Path, *extra: str) -> None:
    cmd = [sys.executable, "-m", "copier", "update", "--defaults", "--quiet", *extra]
    proc = _run(cmd, root, check=False)
    if proc.returncode:
        raise SystemExit(f"adopt: copier update failed:\n{proc.stdout}{proc.stderr}")
    refresh_environment(root)


def refresh_environment(root: Path) -> None:
    """Re-lock and sync when the change touched pyproject.toml (a module's dependencies).

    A module's verify commands run inside the project environment, so they
    need its new dependencies installed first.
    """
    changed = _run(["git", "status", "--porcelain", "--", "pyproject.toml"], root).stdout
    if not changed.strip():
        return
    for cmd in (["uv", "lock", "-q"], ["uv", "sync", "-q"]):
        proc = _run(cmd, root, check=False)
        if proc.returncode:
            raise SystemExit(f"adopt: {' '.join(cmd)} failed:\n{proc.stdout}{proc.stderr}")


def run_verify(root: Path, module: Module) -> bool:
    ok = True
    for command in module.verify:
        proc = _run(shlex.split(command), root, check=False)
        mark = "pass" if proc.returncode == 0 else "FAIL"
        print(f"verify [{mark}] {command}")
        if proc.returncode:
            print(proc.stdout + proc.stderr)
            ok = False
    return ok


def probe_features(root: Path, wanted: tuple[str, ...]) -> list[str]:
    """Features in ``wanted`` that the GitHub repository lacks (empty if no remote)."""
    if not wanted:
        return []
    proc = _run(
        ["gh", "repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"], root, check=False
    )
    if proc.returncode:
        print("adopt: notice: no GitHub repository found; skipping the feature probe")
        return []
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from probe_github import probe  # noqa: PLC0415 (sibling script, imported on demand)

    states = {p.feature: p for p in probe(proc.stdout.strip())}
    return [f for f in wanted if states.get(f) is None or states[f].state == "unavailable"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="mode", required=True)
    for mode in ("adopt", "remove", "decline"):
        p = sub.add_parser(mode)
        p.add_argument("module")
        p.add_argument("--reason", default="", required=(mode == "decline"))
    up = sub.add_parser("upgrade")
    up.add_argument("--reason", default="")
    sub.add_parser("status")
    args = parser.parse_args(argv)

    root = Path.cwd()
    answers = read_answers(root)
    current = str(answers.get("_commit", "HEAD"))
    catalog = load_catalog(str(answers["_src_path"]), current)

    if args.mode == "status":
        print(f"skeleton: {answers['_src_path']} @ {current}")
        for m in catalog.values():
            print(f"  {m.id:<20} {'adopted' if answers.get(m.id) else 'dormant':<8} {m.title}")
        return 0

    if args.mode == "upgrade":
        ensure_clean(root)
        new_branch(root, "skeleton/upgrade")
        copier_update(root)
        after = str(read_answers(root).get("_commit"))
        log_practice(root, "(skeleton)", f"upgraded {current} → {after}", args.reason)
        print(f"Upgraded the skeleton from {current} to {after}. Review `git diff`, then commit.")
        return 0

    module = catalog.get(args.module)
    if module is None:
        print(f"adopt: no module {args.module!r} in the catalog at {current}", file=sys.stderr)
        return 2

    ensure_clean(root)
    if args.mode == "decline":
        new_branch(root, f"skeleton/decline-{module.id}")
        log_practice(root, module.id, "declined", args.reason)
        print(f"Recorded the decline of {module.id} in {PRACTICES}. Commit it.")
        return 0

    if args.mode == "adopt":
        if answers.get(module.id):
            print(f"adopt: {module.id} is already adopted", file=sys.stderr)
            return 2
        missing = unmet_depends(module, answers)
        if missing:
            print(
                f"adopt: {module.id} depends on {', '.join(missing)}; adopt those first",
                file=sys.stderr,
            )
            return 2
        lacking = probe_features(root, module.requires_github)
        if lacking:
            print(
                f"adopt: the repository lacks {', '.join(lacking)}, which {module.id} needs",
                file=sys.stderr,
            )
            return 2
        new_branch(root, f"skeleton/adopt-{module.id}")
        copier_update(root, "--data", f"{module.id}=true", "--vcs-ref=:current:")
        log_practice(root, module.id, f"adopted at {current}", args.reason)
        ok = run_verify(root, module)
        print(f"Adopted {module.id}. Review `git diff`, then commit with `git commit -s`.")
        return 0 if ok else 1

    # remove
    if not answers.get(module.id):
        print(f"adopt: {module.id} is not adopted", file=sys.stderr)
        return 2
    blockers = dependents(module.id, catalog, answers)
    if blockers:
        print(
            f"adopt: {', '.join(blockers)} depend on {module.id}; remove those first",
            file=sys.stderr,
        )
        return 2
    new_branch(root, f"skeleton/remove-{module.id}")
    # Copier deletes everything the module rendered; the project's own files
    # (its pages, its changelog) are put back, so a removal never loses work.
    saved = {p: (root / p).read_bytes() for p in module.project_owned if (root / p).is_file()}
    copier_update(root, "--data", f"{module.id}=false", "--vcs-ref=:current:")
    for rel, content in saved.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(content)
    log_practice(root, module.id, f"removed at {current}", args.reason)
    print(f"Removed {module.id}. Review `git diff`, then commit with `git commit -s`.")
    if saved:
        print("Kept these files, which belong to the project; delete any you don't want:")
        for rel in saved:
            print(f"  {rel}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
