# SPDX-FileCopyrightText: 2026 Jeff Gage
#
# SPDX-License-Identifier: MIT

"""surprise-me: the helper behind the plugin's skills, and a headless fallback.

The surprise skill uses ``start`` and ``finish``; ``run`` builds a surprise
headless with ``claude -p`` or ``codex exec``. State lives in the target repository, under
``.claude/surprises/``, and each surprise gets a worktree in ``.claude/worktrees/``.

  surprise start  [--dry-run]           set up the next surprise (--dry-run prints the brief)
                  [--minutes N]         this surprise's time budget (also on `run`)
  surprise finish <n>                   commit the sketch to its branch, record the result
  surprise run    [--dry-run]           headless build (default: claude, or --agent codex)
  surprise list                         past surprises, reactions and discussions
  surprise show   <n>                   a reveal, and where its branch and session are
  surprise react  <n> <reaction> [note]  reaction: loved | interesting | meh | miss
  surprise discussed <n>                record a discussion summary, read from stdin
  surprise clean  <n>                   remove a surprise's worktree (its branch stays)

Every command takes --target <repo>; the default is the repository of the current folder,
even from inside one of its worktrees.

Stdlib only, so the skills run it with plain ``python3``, no install needed.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SKILL_DIR = ROOT / "skills" / "surprise"
DIRECTOR = SKILL_DIR / "director.md"
LIBRARY = SKILL_DIR / "library" / "INDEX.md"
SELF = Path(__file__).resolve()

REACTIONS = ("loved", "interesting", "meh", "miss")
DEFAULTS: dict[str, Any] = {
    "baseBranch": "main",
    "minutes": 30,
    "hardStopMinutes": 45,
    "usdCap": 5,
    "model": None,
    "billing": "subscription",
    "webResearch": False,
    "allowTools": [],
    "codexUserConfig": False,
    "notify": True,
}
PARTICLES_READ_TOOLS = tuple(
    f"mcp__particles__{t}"
    for t in (
        "query",
        "particle_search",
        "particle_show",
        "particles_list",
        "subjects_list",
        "subjects_search",
        "subjects_show",
        "graph_view",
        "events_list",
        "event_show",
        "lint",
        "quality_report",
        "list_taxonomies",
    )
)
# The headless run's allow-list. Anything else is denied (--permission-prompts none).
# No commit, push, gh, network or memory-store write tools: `finish` commits the result.
# A target adds its own commands with the `allowTools` setting.
CLI_TOOLS = (
    "Read",
    "Write",
    "Edit",
    "MultiEdit",
    "Glob",
    "Grep",
    "TodoWrite",
    "Bash(uv run python:*)",
    "Bash(uv run pytest:*)",
    "Bash(uv run ruff:*)",
    "Bash(uv sync:*)",
    "Bash(git status:*)",
    "Bash(git diff:*)",
    "Bash(git log:*)",
    "Bash(git show:*)",
    "Bash(git grep:*)",
    "Bash(ls:*)",
    "Bash(date:*)",
    "Bash(node:*)",
    *PARTICLES_READ_TOOLS,
)

Entry = dict[str, Any]


def headless_tools(cfg: dict[str, Any]) -> list[str]:
    """The headless run's whole allow-list: the defaults plus what the target's config adds."""
    extra = cfg.get("allowTools") or []
    if not isinstance(extra, list) or not all(isinstance(t, str) for t in extra):
        raise SurpriseError('"allowTools" in config.json must be a list of tool patterns.')
    web = ["WebSearch", "WebFetch"] if cfg.get("webResearch") else []
    return [*CLI_TOOLS, *web, *extra]


class SurpriseError(Exception):
    """A problem to report to the user in one message, without a traceback."""


def pad(n: int) -> str:
    return f"{n:02d}"


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


# ---- git and processes -------------------------------------------------------------------


def git(cwd: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True)
    if done.returncode != 0:
        raise SurpriseError(f"git {' '.join(args)} failed: {done.stderr.strip()}")
    return done.stdout.strip()


def quiet(
    cmd: list[str],
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    timeout: float = 20,
) -> str:
    """Run a command; return its output, or "" if it fails or is missing."""
    try:
        done = subprocess.run(
            cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.strip() if done.returncode == 0 else ""


def is_ignored(target: Path, path: str) -> bool:
    cmd = ["git", "-C", str(target), "check-ignore", "-q", "--no-index", path]
    return subprocess.run(cmd, capture_output=True).returncode == 0


# ---- the target and its state ------------------------------------------------------------


def resolve_target(given: str | None) -> Path:
    """The main checkout of the target repository, even from inside one of its worktrees."""
    start = Path(given).expanduser().resolve() if given else Path.cwd()
    cmd = ["git", "-C", str(start), "rev-parse", "--path-format=absolute", "--git-common-dir"]
    common = quiet(cmd)
    if not common:
        raise SurpriseError(f"Not inside a git repository: {start}. Pass --target <repo>.")
    return Path(common).parent


@dataclass
class Context:
    target: Path
    cfg: dict[str, Any] = field(default_factory=lambda: dict(DEFAULTS))

    @property
    def state(self) -> Path:
        return self.target / ".claude" / "surprises"

    @property
    def history_file(self) -> Path:
        return self.state / "history.jsonl"

    def worktree(self, n: int) -> Path:
        return self.target / ".claude" / "worktrees" / f"surprise-{pad(n)}"


def load_context(given: str | None) -> Context:
    ctx = Context(resolve_target(given))
    config = ctx.state / "config.json"
    if config.exists():
        ctx.cfg.update(read_config(config))
    return ctx


def read_config(config: Path) -> dict[str, Any]:
    """The target's settings, or one message saying what is wrong with the file."""
    shape = 'It must be one JSON object in braces, for example:\n{\n  "minutes": 20\n}'
    try:
        given = json.loads(config.read_text())
    except json.JSONDecodeError as err:
        raise SurpriseError(
            f"{config} is not valid JSON ({err.msg}, line {err.lineno}). {shape}"
        ) from err
    if not isinstance(given, dict):
        raise SurpriseError(f"{config} does not hold a JSON object. {shape}")
    unknown = sorted(set(given) - set(DEFAULTS))
    if unknown:
        raise SurpriseError(
            f"{config} has a setting the helper does not know: {', '.join(unknown)}. "
            f"The settings are: {', '.join(DEFAULTS)}."
        )
    return given


def set_budget(cfg: dict[str, Any], minutes: float | None = None, headless: bool = False) -> None:
    """Apply a one-run time budget, if given, and refuse a budget that makes no sense."""
    if minutes is not None:
        cfg["minutes"] = minutes
    budget = cfg["minutes"]
    if isinstance(budget, bool) or not isinstance(budget, int | float) or budget <= 0:
        raise SurpriseError('The time budget ("minutes") must be a number above zero.')
    if headless and budget > cfg["hardStopMinutes"]:
        raise SurpriseError(
            f"The time budget ({budget:g} min) is above hardStopMinutes "
            f"({cfg['hardStopMinutes']:g}), where a headless run is stopped. Raise "
            "hardStopMinutes in .claude/surprises/config.json or ask for less time."
        )


def ensure_excluded(target: Path) -> None:
    """Keep surprise state and worktrees out of the target's git status (.git/info/exclude)."""
    missing = [
        p for p in (".claude/surprises/", ".claude/worktrees/") if not is_ignored(target, p + "x")
    ]
    if missing:
        exclude = Path(git(target, "rev-parse", "--path-format=absolute", "--git-common-dir"))
        exclude = exclude / "info" / "exclude"
        exclude.parent.mkdir(parents=True, exist_ok=True)
        with exclude.open("a") as f:
            f.write("\n# surprise-me\n" + "\n".join(missing) + "\n")


# ---- history: append-only JSONL, folded per surprise -------------------------------------


def read_history(ctx: Context) -> list[Entry]:
    if not ctx.history_file.exists():
        return []
    by_n: dict[int, Entry] = {}
    for line in ctx.history_file.read_text().splitlines():
        if not line.strip():
            continue
        event: Entry = json.loads(line)
        n = event["n"]
        kind = event.get("type")
        if kind == "surprise":
            entry = by_n.setdefault(n, {"startedAt": event.get("at")})
            entry.update({k: v for k, v in event.items() if v is not None})
        elif kind == "reaction" and n in by_n:
            by_n[n].update(reaction=event.get("reaction"), note=event.get("note"))
        elif kind == "discussion" and n in by_n:
            by_n[n]["discussion"] = event.get("summary")
    return [by_n[n] for n in sorted(by_n)]


def record(ctx: Context, **event: Any) -> None:
    ctx.state.mkdir(parents=True, exist_ok=True)
    clean = {k: v for k, v in event.items() if v is not None}
    with ctx.history_file.open("a") as f:
        f.write(json.dumps({**clean, "at": now_iso()}) + "\n")


def next_number(ctx: Context) -> int:
    # Folders count too, so a crashed run never has its number reused.
    used = [int(p.name) for p in ctx.state.glob("[0-9]*") if p.is_dir() and p.name.isdigit()]
    used += [h["n"] for h in read_history(ctx)]
    return max(used, default=0) + 1


def find(ctx: Context, n_text: str) -> Entry:
    try:
        n = int(n_text)
    except ValueError:
        raise SurpriseError(f"Not a surprise number: {n_text}") from None
    for entry in read_history(ctx):
        if entry["n"] == n:
            return entry
    raise SurpriseError(f"No surprise #{n_text} in {ctx.target}. See: surprise list")


def frontmatter(text: str) -> dict[str, str]:
    m = re.match(r"^---\n(.*?)\n---", text, re.S)
    out: dict[str, str] = {}
    for line in m.group(1).splitlines() if m else []:
        kv = re.match(r"^(\w+):\s*(.*)$", line)
        if kv:
            out[kv.group(1)] = kv.group(2).strip().strip("\"'")
    return out


# ---- the brief ---------------------------------------------------------------------------


def md_title(path: Path) -> str:
    m = re.search(r"^#\s+(.+)$", path.read_text(), re.M)
    return m.group(1).strip() if m else path.stem


def project_context(repo: Path, base: str) -> str:
    out: list[str] = []
    log = quiet(
        ["git", "-C", str(repo), "log", base, "--no-merges", "--since=14.days", "--date=short"]
        + ["--pretty=format:%ad\t%s", "-n", "60"]
    )
    seen: set[str] = set()
    commits: list[str] = []
    for line in log.splitlines():
        date, _, subject = line.partition("\t")
        if subject and subject not in seen:
            seen.add(subject)
            commits.append(f"- {date} {subject}")
    out += [
        "### Recent commits (last 14 days, newest first, at most 40, repeats dropped)",
        "\n".join(commits[:40]) or "- (none)",
        "",
    ]

    proposed = repo / "docs" / "ADR" / "proposed"
    if proposed.is_dir():
        titles = [f"- {md_title(p)}" for p in sorted(proposed.glob("*.md"))] or ["- (none)"]
        out += ["### Proposed ADRs (already planned: do not just build one of these)", *titles, ""]

    changed = quiet(
        ["git", "-C", str(repo), "log", base, "--since=30.days", "--name-only", "--pretty=format:"]
        + ["--", "docs/ADR/active"]
    )
    adrs = [repo / f for f in dict.fromkeys(changed.splitlines()) if f and (repo / f).exists()]
    if adrs:
        out += [
            "### Active ADRs changed in the last 30 days",
            *[f"- {md_title(p)}" for p in adrs[:15]],
        ]
        out.append("")

    # Issues come from GitHub, so ask only when the repository lives there.
    if "github.com" in quiet(["git", "-C", str(repo), "remote", "get-url", "origin"]):
        jq = '.[] | "- #\\(.number) \\(.title)"'
        issues = quiet(
            ["gh", "issue", "list", "--limit", "20", "--json", "number,title", "--jq", jq], cwd=repo
        )
        if issues:
            out += ["### Open issues (already known: do not just close one)", issues, ""]
    return "\n".join(out)


def build_brief(ctx: Context, n: int, worktree: Path, base_sha: str, mode: str) -> str:
    cfg = ctx.cfg
    sid = pad(n)
    history = [h for h in read_history(ctx) if h["n"] != n]
    started = datetime.now().strftime("%H:%M")
    lines = [f"# Surprise {sid} · {datetime.now().strftime('%a %b %d %Y')}", ""]
    lines.append(
        f"- **Project:** {ctx.target.name}. Work only in its throwaway worktree, {worktree}, "
        f"on branch `surprise/{sid}`, made from `{cfg['baseBranch']}` at {base_sha}. "
        f"Use absolute paths, and run commands as `cd {worktree} && …`."
    )
    if mode == "cli":
        lines.append(
            f"- **Time:** a budget of {cfg['minutes']:g} minutes at most; the run is stopped at "
            f"{cfg['hardStopMinutes']:g}. Started {started}. Check the time with `date`."
        )
    else:
        lines.append(
            f"- **Time:** a budget of {cfg['minutes']:g} minutes at most. Nothing stops you, "
            "so keep to it. "
            f"Started {started}. Check the time with `date`."
        )
    lines.append(
        f"- **Reveal:** write it to `{worktree}/sketches/{sid}-<slug>/REVEAL.md` "
        "(format in the director)."
    )
    lines.append(
        f"- **How to choose and build:** {DIRECTOR}. **Kinds of surprise:** {LIBRARY}, "
        "then any entry you like. Inspiration, never a quota."
    )
    lines.append(
        "- **Memory:** optional. If this session has the Particles MCP tools, use them "
        "read-only, and pass `all_projects: true` to `query`: the store is scoped by "
        "project, and this worktree is not one. If it has none, work from the repo."
    )
    lines.append(
        "- **Web:** Web searches and fetches are fine, for reading only."
        if cfg["webResearch"]
        else "- **Web:** none. Work from the repo, and the memory store if there is one."
    )
    lines += ["", "## Past surprises and how they landed"]
    if not history:
        lines.append(
            "- None yet. This is the first: pick something with a high chance of delight, "
            "not the strangest idea you have."
        )
    for h in history:
        tags = ", ".join(x for x in (h.get("kind"), h.get("area")) if x)
        reason = f": {h['reason']}" if h.get("reason") else ""
        what = f'"{h["title"]}" ({tags})' if h.get("title") else f"({h.get('status')}{reason})"
        note = f' — "{h["note"]}"' if h.get("note") else ""
        reaction = (
            f"reaction: **{h['reaction']}**{note}" if h.get("reaction") else "no reaction yet"
        )
        lines.append(f"- #{pad(h['n'])} {what} · {reaction}")
        if h.get("discussion"):
            lines.append(f"  - Discussed: {clip(' '.join(h['discussion'].split()), 600)}")
    areas = list(dict.fromkeys(h["area"] for h in history[-3:] if h.get("area")))
    if areas:
        lines += ["", f"Do not return to the areas of the last three: {'; '.join(areas)}."]
    lines += ["", "## The project right now", "", project_context(ctx.target, cfg["baseBranch"])]
    return "\n".join(lines) + "\n"


# ---- start and finish --------------------------------------------------------------------


@dataclass
class Started:
    n: int
    worktree: Path
    branch: str
    base_sha: str
    brief_file: Path

    @property
    def sid(self) -> str:
        return pad(self.n)

    @property
    def folder(self) -> Path:
        return self.brief_file.parent


def preview(ctx: Context, mode: str = "session") -> str:
    """The brief the next surprise would get. Creates nothing."""
    n = next_number(ctx)
    base_sha = git(ctx.target, "rev-parse", "--short", ctx.cfg["baseBranch"])
    return build_brief(ctx, n, ctx.worktree(n), base_sha, mode)


def start(ctx: Context, mode: str = "session", agent: str = "claude") -> Started:
    n = next_number(ctx)
    sid = pad(n)
    worktree = ctx.worktree(n)
    branch = f"surprise/{sid}"
    base_sha = git(ctx.target, "rev-parse", "--short", ctx.cfg["baseBranch"])
    if quiet(
        ["git", "-C", str(ctx.target), "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"]
    ):
        raise SurpriseError(f"Branch {branch} already exists in {ctx.target}.")
    if worktree.exists():
        raise SurpriseError(f"{worktree} already exists.")

    brief = build_brief(ctx, n, worktree, base_sha, mode)
    ensure_excluded(ctx.target)
    folder = ctx.state / sid
    folder.mkdir(parents=True, exist_ok=True)
    brief_file = folder / "BRIEF.md"
    brief_file.write_text(brief)
    git(
        ctx.target, "worktree", "add", "--quiet", "-b", branch, str(worktree), ctx.cfg["baseBranch"]
    )
    session: dict[str, str | None] = {}
    if mode == "session" and agent == "codex":
        session = {"sessionId": os.environ.get("CODEX_THREAD_ID")}
    elif mode == "session":
        session = {
            "sessionId": os.environ.get("CLAUDE_CODE_SESSION_ID"),
            "hostSessionId": os.environ.get("CLAUDE_CODE_HOST_SESSION_ID"),
        }
    record(
        ctx,
        type="surprise",
        n=n,
        branch=branch,
        worktree=str(worktree),
        base=base_sha,
        status="running",
        mode=mode,
        agent=agent,
        **session,
    )
    return Started(n, worktree, branch, base_sha, brief_file)


def find_reveal(worktree: Path, sid: str) -> Path | None:
    sketches = worktree / "sketches"
    if sketches.is_dir():
        for folder in sorted(sketches.iterdir()):
            if (folder.name == sid or folder.name.startswith(f"{sid}-")) and (
                folder / "REVEAL.md"
            ).exists():
                return folder / "REVEAL.md"
    root_reveal = worktree / "REVEAL.md"
    return root_reveal if root_reveal.exists() else None


@dataclass
class Finished:
    ok: bool
    reason: str | None
    meta: dict[str, str]
    reveal: Path | None
    commit: str | None
    minutes: int


def finish(ctx: Context, n_text: str, reason: str | None = None, **fields: Any) -> Finished:
    h = find(ctx, n_text)
    sid = pad(h["n"])
    worktree = Path(h["worktree"])
    if not worktree.exists():
        raise SurpriseError(f"The worktree of #{sid} is gone: {worktree}")
    reveal = find_reveal(worktree, sid)
    meta = frontmatter(reveal.read_text()) if reveal else {}
    if reveal:
        (ctx.state / sid).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(reveal, ctx.state / sid / "REVEAL.md")

    commit: str | None = h.get("commit")
    if git(worktree, "status", "--porcelain"):
        # A sketch branch, never pushed: skip the repo's pre-commit gate, keep a DCO sign-off.
        author = (
            "Codex <noreply@openai.com>"
            if h.get("agent") == "codex"
            else "Claude <noreply@anthropic.com>"
        )
        message = (
            f"Surprise {sid}: {meta.get('title', 'untitled sketch')}\n\n"
            "Made by surprise-me in a throwaway worktree. A sketch: not reviewed, "
            f"not for merging as is.\n\nCo-Authored-By: {author}"
        )
        git(worktree, "add", "-A")
        git(worktree, "commit", "--quiet", "--no-verify", "-s", "-m", message)
        commit = git(worktree, "rev-parse", "--short", "HEAD")

    reason = reason or (None if reveal else "no REVEAL.md")
    ok = reason is None
    started = datetime.fromisoformat(h["startedAt"]) if h.get("startedAt") else datetime.now(UTC)
    minutes = round((datetime.now(UTC) - started).total_seconds() / 60)
    record(
        ctx,
        type="surprise",
        n=h["n"],
        status="ready" if ok else "failed",
        reason=reason,
        title=meta.get("title"),
        kind=meta.get("kind"),
        area=meta.get("area"),
        tryIt=meta.get("try"),
        commit=commit,
        minutes=minutes,
        **fields,
    )
    if ok:
        at = f" @ {commit}" if commit else ""
        print(
            f'Surprise {sid} is ready: "{meta.get("title", "untitled")}" ({minutes} min). '
            f"Committed on {h['branch']}{at}."
        )
        print(f"Reveal: {reveal}")
    else:
        partial = f" Partial work is committed on {h['branch']}." if commit else ""
        print(f"Surprise {sid} did not finish ({reason}; {minutes} min).{partial}")
    return Finished(ok, reason, meta, reveal, commit, minutes)


# ---- the headless run --------------------------------------------------------------------


def describe_event(event: Entry) -> list[str]:
    """Progress lines for one Claude or Codex JSON event (top-level agent only)."""
    if event.get("type") == "item.started":
        item = event.get("item") or {}
        if item.get("type") == "command_execution":
            return [f"  · {' '.join(str(item.get('command') or '').split())[:90]}"]
    if event.get("type") == "system" and event.get("subtype") == "init":
        source = event.get("apiKeySource")
        auth = "subscription" if source in (None, "none") else source
        return [f"  (auth: {auth}, model: {event.get('model')})"]
    if event.get("type") != "assistant" or event.get("parent_tool_use_id"):
        return []
    lines = []
    for item in (event.get("message") or {}).get("content") or []:
        if item.get("type") != "tool_use":
            continue
        args = item.get("input") or {}
        hint = next(
            (
                args[k]
                for k in ("file_path", "command", "question", "pattern", "description")
                if args.get(k)
            ),
            "",
        )
        name = str(item.get("name", "")).replace("mcp__particles__", "particles.")
        lines.append(f"  · {name} {' '.join(str(hint).split())[:90]}".rstrip())
    return lines


@dataclass
class RunResult:
    code: int | None
    timed_out: bool = False
    is_error: bool = False
    cost: float | None = None
    error: str | None = None
    thread_id: str | None = None


def launch(
    args: list[str], cwd: Path, env: dict[str, str], log_file: Path, hard_stop_minutes: float
) -> RunResult:
    try:
        proc = subprocess.Popen(
            args,
            stdin=subprocess.DEVNULL,
            cwd=cwd,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
    except OSError as err:
        return RunResult(code=None, is_error=True, error=str(err))
    timed_out = threading.Event()

    def stop() -> None:
        timed_out.set()
        proc.terminate()
        threading.Timer(10, proc.kill).start()

    timer = threading.Timer(hard_stop_minutes * 60, stop)
    timer.daemon = True
    timer.start()
    result: Entry | None = None
    thread_id = None
    assert proc.stdout is not None
    with log_file.open("w") as log:
        for line in proc.stdout:
            log.write(line)
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(event, dict):
                continue
            if event.get("type") == "thread.started":
                thread_id = event.get("thread_id")
            if event.get("type") == "turn.failed":
                result = {"is_error": True, "subtype": str(event.get("error") or "turn failed")}
            if event.get("type") == "result" and not event.get("parent_tool_use_id"):
                result = event
            for progress in describe_event(event):
                print(progress, flush=True)
    code = proc.wait()
    timer.cancel()
    is_error = code != 0 or bool(result and result.get("is_error"))
    return RunResult(
        code=code,
        thread_id=thread_id,
        timed_out=timed_out.is_set(),
        is_error=is_error,
        cost=result.get("total_cost_usd") if result else None,
        error=result.get("subtype") if result and result.get("is_error") else None,
    )


# Hidden from a subscription run of either agent: the agent runs code, so it must not see
# the other vendor's key either.
API_KEYS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "OPENAI_API_KEY", "CODEX_API_KEY")


def subscription_env() -> dict[str, str]:
    """This environment without API keys, so the agent falls back to its subscription login."""
    return {k: v for k, v in os.environ.items() if k not in API_KEYS}


def codex_command(cfg: dict[str, Any], prompt: str) -> list[str]:
    search = "live" if cfg["webResearch"] else "disabled"
    args = [
        "codex", "exec", "--json", "--sandbox", "workspace-write",
        "-c", 'approval_policy="never"',
        "-c", "sandbox_workspace_write.network_access=false",
        "-c", f'web_search="{search}"',
    ]  # fmt: skip
    if cfg.get("codexUserConfig") is not True:
        # Codex has no tool allow-list and never asks here, so leave out the user's
        # config.toml and with it every MCP server it configures.
        args.append("--ignore-user-config")
    return [*args, prompt]


def cli_logged_in(env: dict[str, str]) -> bool:
    try:
        return bool(
            json.loads(quiet(["claude", "auth", "status"], env=env) or "{}").get("loggedIn")
        )
    except json.JSONDecodeError:
        return False


def claude_env(cfg: dict[str, Any]) -> dict[str, str]:
    env = dict(os.environ)
    if cfg["billing"] != "api-key":
        env = subscription_env()
        if not cli_logged_in(env):
            raise SurpriseError(
                "The claude CLI has no subscription login, so this run would have nothing "
                "to bill.\n"
                'Run `claude auth login` once, or set "billing": "api-key" in '
                ".claude/surprises/config.json to use ANTHROPIC_API_KEY."
            )

    return env


def claude_command(
    cfg: dict[str, Any], s: Started, prompt: str, session_id: str, tools: list[str]
) -> list[str]:
    args = [
        "claude", "-p", prompt, "--output-format", "stream-json", "--verbose",
        "--session-id", session_id, "--name", f"surprise {s.sid}",
        "--add-dir", str(SKILL_DIR), "--add-dir", str(s.folder),
        "--permission-mode", "acceptEdits", "--permission-prompts", "none",
        "--allowedTools", *tools,
    ]  # fmt: skip
    if cfg["usdCap"]:
        args += ["--max-budget-usd", str(cfg["usdCap"])]
    return args


def resume_command(worktree: Path, agent: str, session_id: str) -> str:
    resume = "codex resume" if agent == "codex" else "claude --resume"
    return f"cd {shlex.quote(str(worktree))} && {resume} {shlex.quote(session_id)}"


def run(ctx: Context, agent: str = "claude") -> int:
    cfg = ctx.cfg
    if agent == "codex":
        if not shutil.which("codex"):
            raise SurpriseError("Install the Codex CLI and run `codex login` first.")
        env = dict(os.environ)
        if cfg["billing"] != "api-key":
            env = subscription_env()
            try:
                login = subprocess.run(
                    ["codex", "login", "status"],
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=20,
                )
            except (OSError, subprocess.TimeoutExpired) as err:
                raise SurpriseError(f"Could not check Codex login: {err}") from err
            if login.returncode or not re.search(
                r"logged in (?:using|with) chatgpt\b", login.stdout + login.stderr, re.I
            ):
                raise SurpriseError("Sign in to Codex with ChatGPT using `codex login` first.")
    else:
        env = claude_env(cfg)
        tools = headless_tools(cfg)  # validate before allocating a worktree

    s = start(ctx, mode="cli", agent=agent)
    prompt = (
        f"Read {s.brief_file} and follow {DIRECTOR}. Work in the current folder, which is the "
        "worktree. Nobody is watching this run: don't ask questions, decide and note your "
        "assumptions in the reveal. The helper handles setup and finish. Do not start another run."
    )
    session_id = None
    if agent == "codex":
        args = codex_command(cfg, prompt)
    else:
        session_id = str(uuid.uuid4())
        record(ctx, type="surprise", n=s.n, sessionId=session_id)
        args = claude_command(cfg, s, prompt, session_id, tools)
    if cfg["model"]:
        args += ["--model", str(cfg["model"])]

    log_file = s.folder / "run.jsonl"
    cap = f", capped at ${cfg['usdCap']} (estimated)" if cfg["usdCap"] else ""
    if agent == "codex":
        cap = ", no USD cap"
    print(f"Surprise {s.sid}: making it in {s.worktree}")
    print(
        f"  budget {cfg['minutes']:g} min, stopped at {cfg['hardStopMinutes']:g}{cap}. "
        f"Log: {log_file}",
        flush=True,
    )
    result = launch(args, s.worktree, env, log_file, cfg["hardStopMinutes"])
    reason = None
    if result.timed_out:
        reason = f"stopped at {cfg['hardStopMinutes']} min"
    elif result.error or result.is_error:
        reason = result.error or f"agent exited with {result.code}"
    if agent == "codex" and result.thread_id:
        session_id = result.thread_id
        record(ctx, type="surprise", n=s.n, sessionId=session_id)
    done = finish(ctx, str(s.n), reason=reason, costUsd=result.cost)

    print("\nTalk it over with the agent that made it:")
    if session_id:
        print(f"  {resume_command(s.worktree, agent, session_id)}")
    review = "$surprise-me:surprise-review" if agent == "codex" else "/surprise-me:surprise-review"
    print(f"In a new session: {review} {s.n}")
    if cfg["notify"] and sys.platform == "darwin":
        what = "A surprise is ready" if done.ok else "The surprise did not finish"
        quiet(
            ["osascript", "-e", f'display notification "{what}: #{s.sid}" with title "surprise-me"']
        )
    return 0 if done.ok else 1


# ---- the other commands ------------------------------------------------------------------


def list_surprises(ctx: Context) -> None:
    history = read_history(ctx)
    if not history:
        print(f"No surprises yet for {ctx.target}.")
        return
    for h in history:
        cost = f" ~${h['costUsd']:.2f}" if h.get("costUsd") is not None else ""
        note = f": {h['note']}" if h.get("note") else ""
        reaction = f"  [{h['reaction']}{note}]" if h.get("reaction") else ""
        discussed = "  (discussed)" if h.get("discussion") else ""
        what = h.get("title") or h.get("reason") or ""
        when = str(h.get("startedAt", ""))[:10]
        print(
            f"#{pad(h['n'])}  {when}  {h.get('status', ''):<7} {h.get('kind') or '-':<24} "
            f"{what}{cost}{reaction}{discussed}"
        )


def show(ctx: Context, n_text: str) -> None:
    h = find(ctx, n_text)
    sid = pad(h["n"])
    worktree = Path(h["worktree"])
    live = find_reveal(worktree, sid) if worktree.exists() else None
    saved = ctx.state / sid / "REVEAL.md"
    reveal = live or (saved if saved.exists() else None)
    if reveal is None:
        reason = f": {h['reason']}" if h.get("reason") else ""
        raise SurpriseError(f"#{sid} has no reveal ({h.get('status')}{reason}).")
    print(reveal.read_text())
    print("---")
    where = str(worktree) if worktree.exists() else "(removed)"
    at = f" @ {h['commit']}" if h.get("commit") else ""
    print(f"Branch {h['branch']}{at} (from {h.get('base')}) · worktree {where}")
    if h.get("mode") == "cli" and h.get("sessionId"):
        resume = resume_command(worktree, h.get("agent", "claude"), h["sessionId"])
        print(f"Made by a headless run: {resume}")
    if h.get("mode") == "session" and h.get("hostSessionId"):
        print(f"Made in desktop session {h['hostSessionId']}")
    if h.get("reaction"):
        note = f" — {h['note']}" if h.get("note") else ""
        print(f"Reaction: {h['reaction']}{note}")
    if h.get("discussion"):
        print(f"Discussed: {h['discussion']}")


def react(ctx: Context, n_text: str, reaction: str, note: str | None) -> None:
    h = find(ctx, n_text)
    if reaction not in REACTIONS:
        raise SurpriseError(f"Reaction must be one of: {', '.join(REACTIONS)}")
    record(ctx, type="reaction", n=h["n"], reaction=reaction, note=note or None)
    print(f"Noted. The next brief shows #{pad(h['n'])} as {reaction}.")


def discussed(ctx: Context, n_text: str, summary: str) -> None:
    h = find(ctx, n_text)
    if not summary.strip():
        raise SurpriseError("Pipe the discussion summary on stdin.")
    record(ctx, type="discussion", n=h["n"], summary=summary.strip())
    print(f"Saved the discussion of #{pad(h['n'])}. The next brief includes it.")


def clean(ctx: Context, n_text: str) -> None:
    h = find(ctx, n_text)
    worktree = Path(h["worktree"])
    if not worktree.exists():
        print(f"#{pad(h['n'])}: worktree already removed. Branch {h['branch']} remains.")
        return
    git(ctx.target, "worktree", "remove", str(worktree))
    print(
        f"Removed the worktree of #{pad(h['n'])}. Branch {h['branch']} remains "
        f"(delete it with: git -C {ctx.target} branch -D {h['branch']})."
    )


# ---- main --------------------------------------------------------------------------------


def parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--target", help="the target repository (default: the current one)")
    p = argparse.ArgumentParser(
        prog="surprise", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = p.add_subparsers(dest="command", required=True)
    for name in ("start", "run"):
        build = sub.add_parser(name, parents=[common])
        build.add_argument("--dry-run", action="store_true")
        build.add_argument("--agent", choices=("claude", "codex"), default="claude")
        build.add_argument(
            "--minutes", type=float, help="time budget for this surprise (default: config, or 30)"
        )
    sub.add_parser("list", parents=[common])
    for name in ("finish", "show", "discussed", "clean"):
        sub.add_parser(name, parents=[common]).add_argument("n")
    r = sub.add_parser("react", parents=[common])
    r.add_argument("n")
    r.add_argument("reaction", choices=REACTIONS)
    r.add_argument("note", nargs="*")
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        ctx = load_context(args.target)
        if args.command in ("start", "run"):
            set_budget(ctx.cfg, args.minutes, headless=args.command == "run")
        if args.command == "start":
            if args.dry_run:
                print(preview(ctx), end="")
                return 0
            s = start(ctx, agent=args.agent)
            print(f"Surprise {s.sid} is set up.")
            print(f"  number:    {s.n}")
            print(f"  worktree:  {s.worktree}  (branch {s.branch}, from {s.base_sha})")
            print(f"  brief:     {s.brief_file}")
            print(f"  director:  {DIRECTOR}")
            print(f"  library:   {LIBRARY}")
            print(f"  reveal:    {s.worktree}/sketches/{s.sid}-<slug>/REVEAL.md")
            print(
                f"  finish:    python3 {shlex.quote(str(SELF))} finish {s.n} "
                f"--target {shlex.quote(str(ctx.target))}"
            )
        elif args.command == "run":
            if args.dry_run:
                print(preview(ctx, mode="cli"), end="")
                return 0
            return run(ctx, args.agent)
        elif args.command == "finish":
            return 0 if finish(ctx, args.n).ok else 1
        elif args.command == "list":
            list_surprises(ctx)
        elif args.command == "show":
            show(ctx, args.n)
        elif args.command == "react":
            react(ctx, args.n, args.reaction, " ".join(args.note))
        elif args.command == "discussed":
            discussed(ctx, args.n, sys.stdin.read())
        elif args.command == "clean":
            clean(ctx, args.n)
    except SurpriseError as err:
        print(err, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
