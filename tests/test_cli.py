# SPDX-FileCopyrightText: 2026 Jeff Gage
#
# SPDX-License-Identifier: MIT

"""The helper, end to end, against throwaway git repositories."""

from __future__ import annotations

import io
import json
import os
import subprocess
from pathlib import Path

import pytest

from surprise_me import cli

GIT_HOOK_VARIABLES = (
    "GIT_DIR",
    "GIT_INDEX_FILE",
    "GIT_WORK_TREE",
    "GIT_PREFIX",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_COMMON_DIR",
)


def sh(cwd: Path, *args: str) -> str:
    return subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture(autouse=True)
def isolated_git(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the owner's git config (signing, hooks, identity) out of these tests.

    Also clear the variables git exports to its hooks: under the pre-commit hook,
    GIT_INDEX_FILE and friends point every git call at this repository instead of
    the throwaway ones.
    """
    for name in GIT_HOOK_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    home = tmp_path_factory.mktemp("home")
    config = home / ".gitconfig"
    config.write_text(
        "[user]\n\tname = Test\n\temail = test@example.com\n[init]\n\tdefaultBranch = main\n"
    )
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    monkeypatch.setenv("CLAUDE_CODE_HOST_SESSION_ID", "local_test")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    path = tmp_path / "target"
    path.mkdir()
    sh(path, "git", "init", "-q", "-b", "main")
    (path / "a.txt").write_text("hi\n")
    sh(path, "git", "add", "a.txt")
    sh(path, "git", "commit", "-q", "-m", "Add the first thing")
    return path


def write_reveal(worktree: Path, sid: str, title: str = "Demo", area: str = "testing") -> Path:
    folder = worktree / "sketches" / f"{sid}-demo"
    folder.mkdir(parents=True)
    (folder / "demo.txt").write_text("x\n")
    reveal = folder / "REVEAL.md"
    reveal.write_text(
        f"---\ntitle: {title}\nkind: spike\narea: {area}\ntry: cat demo.txt\n---\n\n"
        "**In one line:** a demo.\n"
    )
    return reveal


def test_frontmatter_reads_keys_and_strips_quotes() -> None:
    text = '---\ntitle: "Confidence on trial"\nkind: dogfood+stress-test\n---\nbody'
    assert cli.frontmatter(text) == {"title": "Confidence on trial", "kind": "dogfood+stress-test"}
    assert cli.frontmatter("no frontmatter") == {}


def test_dry_run_prints_the_brief_and_creates_nothing(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["start", "--dry-run", "--target", str(repo)]) == 0
    brief = capsys.readouterr().out
    assert brief.startswith("# Surprise 01")
    assert "Add the first thing" in brief
    assert "This is the first" in brief
    assert not (repo / ".claude").exists()


def test_a_surprise_from_start_to_clean(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ctx = cli.load_context(str(repo))
    s = cli.start(ctx)
    assert s.worktree == repo / ".claude" / "worktrees" / "surprise-01"
    assert sh(s.worktree, "git", "branch", "--show-current") == "surprise/01"
    assert s.brief_file.read_text().startswith("# Surprise 01")
    assert sh(repo, "git", "status", "--porcelain") == ""  # state and worktree are excluded

    write_reveal(s.worktree, s.sid, title="Demo sketch")
    done = cli.finish(ctx, "1")
    assert done.ok and done.commit
    assert "Surprise 01: Demo sketch" in sh(repo, "git", "log", "-1", "--format=%B", "surprise/01")
    assert "Signed-off-by: Test <test@example.com>" in sh(
        repo, "git", "log", "-1", "--format=%B", "surprise/01"
    )
    assert (ctx.state / "01" / "REVEAL.md").exists()

    cli.react(ctx, "1", "interesting", "nice shape")
    cli.discussed(ctx, "1", "They liked the shape but want less scaffolding.\n")
    [entry] = cli.read_history(ctx)
    assert entry["status"] == "ready"
    assert entry["title"] == "Demo sketch"
    assert entry["reaction"] == "interesting"
    assert entry["hostSessionId"] == "local_test"

    brief = cli.preview(ctx)
    assert '#01 "Demo sketch" (spike, testing) · reaction: **interesting** — "nice shape"' in brief
    assert "Discussed: They liked the shape but want less scaffolding." in brief
    assert "Do not return to the areas of the last three: testing." in brief

    capsys.readouterr()
    cli.show(ctx, "1")
    shown = capsys.readouterr().out
    assert "**In one line:** a demo." in shown
    assert "Made in desktop session local_test" in shown

    cli.clean(ctx, "1")
    assert not s.worktree.exists()
    assert sh(repo, "git", "branch", "--list", "surprise/01")  # the branch stays


def test_finish_without_a_reveal_records_a_failure(repo: Path) -> None:
    ctx = cli.load_context(str(repo))
    s = cli.start(ctx)
    (s.worktree / "half.txt").write_text("started\n")
    done = cli.finish(ctx, "1")
    assert not done.ok
    assert done.reason == "no REVEAL.md"
    assert done.commit  # the partial work is kept on the branch
    assert cli.read_history(ctx)[0]["status"] == "failed"


def test_a_crashed_run_never_has_its_number_reused(repo: Path) -> None:
    ctx = cli.load_context(str(repo))
    (ctx.state / "03").mkdir(parents=True)
    assert cli.next_number(ctx) == 4


def test_the_target_is_found_from_inside_a_worktree(repo: Path) -> None:
    ctx = cli.load_context(str(repo))
    s = cli.start(ctx)
    assert cli.resolve_target(str(s.worktree)) == repo.resolve()


def test_exclusions_are_written_once(repo: Path) -> None:
    cli.ensure_excluded(repo)
    cli.ensure_excluded(repo)
    exclude = (repo / ".git" / "info" / "exclude").read_text()
    assert exclude.count(".claude/surprises/") == 1
    assert exclude.count(".claude/worktrees/") == 1


def test_the_reveal_is_found_in_its_sketch_folder_or_at_the_root(tmp_path: Path) -> None:
    assert cli.find_reveal(tmp_path, "02") is None
    (tmp_path / "REVEAL.md").write_text("root")
    assert cli.find_reveal(tmp_path, "02") == tmp_path / "REVEAL.md"
    sketch = write_reveal(tmp_path, "02")
    assert cli.find_reveal(tmp_path, "02") == sketch


def test_the_time_budget_can_be_set_for_one_surprise(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["start", "--dry-run", "--target", str(repo)]) == 0
    assert "a budget of 30 minutes at most" in capsys.readouterr().out
    assert cli.main(["start", "--dry-run", "--minutes", "10", "--target", str(repo)]) == 0
    assert "a budget of 10 minutes at most" in capsys.readouterr().out
    assert cli.main(["run", "--dry-run", "--minutes", "10", "--target", str(repo)]) == 0
    assert "a budget of 10 minutes at most; the run is stopped at 45" in capsys.readouterr().out


def test_a_time_budget_that_makes_no_sense_is_refused(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["start", "--minutes", "0", "--target", str(repo)]) == 1
    assert "above zero" in capsys.readouterr().err
    # A headless run is stopped at hardStopMinutes, so a longer budget could never be used.
    assert cli.main(["run", "--minutes", "60", "--target", str(repo)]) == 1
    assert "hardStopMinutes" in capsys.readouterr().err
    assert not (repo / ".claude").exists()  # nothing was set up
    with pytest.raises(cli.SurpriseError):
        cli.set_budget({**cli.DEFAULTS, "minutes": "ten"})


@pytest.mark.parametrize(
    ("text", "says"),
    [
        ('"allowTools": ["Bash(npm test:*)"]', "not valid JSON"),  # a fragment, no braces
        ('["minutes", 10]', "does not hold a JSON object"),
        ('{"allowTool": []}', "does not know: allowTool"),  # a misspelt key is not ignored
    ],
)
def test_a_broken_config_is_reported_in_one_message(
    repo: Path, capsys: pytest.CaptureFixture[str], text: str, says: str
) -> None:
    state = repo / ".claude" / "surprises"
    state.mkdir(parents=True)
    (state / "config.json").write_text(text)
    assert cli.main(["start", "--target", str(repo)]) == 1
    err = capsys.readouterr().err
    assert says in err and "config.json" in err
    assert "Traceback" not in err
    assert not (repo / ".claude" / "worktrees").exists()  # nothing was set up


def test_config_overrides_the_defaults(repo: Path) -> None:
    state = repo / ".claude" / "surprises"
    state.mkdir(parents=True)
    (state / "config.json").write_text(json.dumps({"minutes": 10}))
    ctx = cli.load_context(str(repo))
    assert ctx.cfg["minutes"] == 10
    assert ctx.cfg["baseBranch"] == "main"


def test_unknown_surprise_and_bad_reaction_are_reported(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["show", "7", "--target", str(repo)]) == 1
    assert "No surprise #7" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        cli.main(["react", "1", "amazing", "--target", str(repo)])


def test_discussed_reads_the_summary_from_stdin(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx = cli.load_context(str(repo))
    cli.start(ctx)
    monkeypatch.setattr("sys.stdin", io.StringIO("A summary.\n"))
    assert cli.main(["discussed", "1", "--target", str(repo)]) == 0
    assert cli.read_history(ctx)[0]["discussion"] == "A summary."


def test_the_headless_allow_list_grows_only_by_the_targets_config() -> None:
    base = cli.headless_tools(dict(cli.DEFAULTS))
    assert base == list(cli.CLI_TOOLS)
    assert not any("particles:" in tool for tool in base)  # no target-specific command
    cfg = {**cli.DEFAULTS, "webResearch": True, "allowTools": ["Bash(npm test:*)"]}
    assert cli.headless_tools(cfg) == [*base, "WebSearch", "WebFetch", "Bash(npm test:*)"]
    with pytest.raises(cli.SurpriseError, match="allowTools"):
        cli.headless_tools({**cli.DEFAULTS, "allowTools": "Bash(npm test:*)"})


def test_the_headless_run_refuses_without_a_subscription_login(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-a-real-key")
    seen: list[dict[str, str]] = []

    def logged_in(env: dict[str, str]) -> bool:
        seen.append(env)
        return False

    monkeypatch.setattr(cli, "cli_logged_in", logged_in)
    assert cli.main(["run", "--target", str(repo)]) == 1
    assert "no subscription login" in capsys.readouterr().err
    assert "ANTHROPIC_API_KEY" not in seen[0]  # the key is hidden from the agent
    assert not (repo / ".claude").exists()  # nothing was set up


def test_progress_lines_come_from_the_top_level_agent_only() -> None:
    init = {"type": "system", "subtype": "init", "apiKeySource": "none", "model": "m"}
    assert cli.describe_event(init) == ["  (auth: subscription, model: m)"]
    tool = {
        "type": "tool_use",
        "name": "mcp__particles__query",
        "input": {"question": "what is\nopen?"},
    }
    top = {"type": "assistant", "message": {"content": [tool, {"type": "text", "text": "hi"}]}}
    assert cli.describe_event(top) == ["  · particles.query what is open?"]
    assert cli.describe_event({**top, "parent_tool_use_id": "toolu_1"}) == []


def test_a_codex_command_event_without_a_command_does_not_stop_the_run() -> None:
    def started(command: object) -> dict[str, object]:
        return {"type": "item.started", "item": {"type": "command_execution", "command": command}}

    assert cli.describe_event(started("uv run\npytest")) == ["  · uv run pytest"]
    assert cli.describe_event(started(None)) == ["  · "]
    assert cli.describe_event(started(["uv", "run"])) == ["  · ['uv', 'run']"]


def test_the_plugin_and_package_versions_agree() -> None:
    plugin = json.loads((cli.ROOT / ".claude-plugin" / "plugin.json").read_text())
    pyproject = (cli.ROOT / "pyproject.toml").read_text()
    assert f'version = "{plugin["version"]}"' in pyproject


def test_the_skills_point_at_files_that_exist() -> None:
    assert cli.DIRECTOR.exists()
    assert cli.LIBRARY.exists()
    for skill in ("surprise", "surprise-review"):
        text = (cli.ROOT / "skills" / skill / "SKILL.md").read_text()
        assert "${CLAUDE_PLUGIN_ROOT}/src/surprise_me/cli.py" in text


def test_codex_marketplace_packages_the_shared_skills() -> None:
    marketplace = json.loads((cli.ROOT / ".agents/plugins/marketplace.json").read_text())
    [entry] = marketplace["plugins"]
    root = cli.ROOT / entry["source"]["path"]
    plugin = json.loads((root / "plugin.json").read_text())
    assert entry["name"] == plugin["name"] == "surprise-me"
    assert (
        plugin["version"]
        == json.loads((root / ".claude-plugin/plugin.json").read_text())["version"]
    )
    for name in ("surprise", "surprise-review"):
        skill = root / plugin["skills"] / name
        assert "../../src/surprise_me/cli.py" in (skill / "SKILL.md").read_text()
        assert (skill / "../../src/surprise_me/cli.py").resolve() == cli.SELF


def test_codex_session_shares_history(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CODEX_THREAD_ID", "thread-1")
    assert cli.main(["start", "--agent", "codex", "--target", str(repo)]) == 0
    ctx = cli.load_context(str(repo))
    [entry] = cli.read_history(ctx)
    assert entry["sessionId"] == "thread-1"
    assert not entry.get("hostSessionId")
    write_reveal(ctx.worktree(1), "01")
    assert cli.finish(ctx, "1").ok
    assert "Co-Authored-By: Codex" in sh(repo, "git", "log", "-1", "--format=%B", "surprise/01")
    cli.react(ctx, "1", "loved", "More!")
    assert "More!" in cli.start(ctx).brief_file.read_text()


@pytest.mark.parametrize("failed", [True, False])
def test_codex_exec(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], failed: bool
) -> None:
    fake = repo.parent / "codex"
    fake.write_text(
        """#!/bin/sh
set -eu
test -z "${CODEX_API_KEY-}${OPENAI_API_KEY-}${ANTHROPIC_API_KEY-}"
if [ "$1" = login ]; then
    echo "Logged in using ChatGPT" >&2
    exit 0
fi
test "$1" = exec
echo "$@" > args.txt
echo '{"type":"thread.started","thread_id":"demo-id"}'
mkdir -p sketches/01-demo
echo demo > sketches/01-demo/REVEAL.md
"""
        + (
            """echo '{"type":"turn.failed","error":{"message":"oops"}}'
"""
            if failed
            else """echo '{"type":"turn.completed"}'
"""
        )
    )
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{repo.parent}:{os.environ['PATH']}")
    monkeypatch.setenv("CODEX_API_KEY", "test")
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")  # the other vendor's key is hidden too
    ctx = cli.load_context(str(repo))
    ctx.cfg["notify"] = False
    assert cli.run(ctx, "codex") == int(failed)
    [entry] = cli.read_history(ctx)
    assert entry["status"] == ("failed" if failed else "ready")
    assert entry["sessionId"] == "demo-id"
    args = (ctx.worktree(1) / "args.txt").read_text()
    assert "--json --sandbox workspace-write" in args
    assert 'web_search="disabled"' in args
    assert "approval_policy=" in args and "--allowedTools" not in args
    assert "--ignore-user-config" in args
    output = capsys.readouterr().out
    assert "codex resume demo-id" in output
    assert "$surprise-me:surprise-review 1" in output
    cli.show(ctx, "1")
    assert "codex resume demo-id" in capsys.readouterr().out


@pytest.mark.parametrize("value", ["false", "true", 1])
def test_non_boolean_values_cannot_enable_codex_user_config(value: object) -> None:
    args = cli.codex_command({**cli.DEFAULTS, "codexUserConfig": value}, "go")
    assert "--ignore-user-config" in args


def test_headless_codex_loads_the_users_config_only_when_asked() -> None:
    args = cli.codex_command(dict(cli.DEFAULTS), "go")
    assert "--ignore-user-config" in args  # so none of the user's MCP servers are loaded
    assert args[-1] == "go"
    assert 'web_search="disabled"' in args
    opted_in = cli.codex_command(
        {**cli.DEFAULTS, "codexUserConfig": True, "webResearch": True}, "go"
    )
    assert "--ignore-user-config" not in opted_in
    assert 'web_search="live"' in opted_in


def test_codex_requires_chatgpt_before_start(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = repo.parent / "codex"
    fake.write_text("#!/bin/sh\necho 'Logged in using an API key'\n")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{repo.parent}:{os.environ['PATH']}")
    assert cli.main(["run", "--agent", "codex", "--target", str(repo)]) == 1
    assert not (repo / ".claude").exists()


def test_default_headless_agent_is_still_claude(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = repo.parent / "claude"
    fake.write_text("""#!/bin/sh
set -eu
test -z "${ANTHROPIC_API_KEY-}${OPENAI_API_KEY-}${CODEX_API_KEY-}"
if [ "$1" = auth ]; then
    echo '{"loggedIn":true}'
    exit 0
fi
test "$1" = -p
echo "$@" > args.txt
echo demo > REVEAL.md
echo '{"type":"result","total_cost_usd":0.25}'
""")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{repo.parent}:{os.environ['PATH']}")
    for key in cli.API_KEYS:
        monkeypatch.setenv(key, "test")
    ctx = cli.load_context(str(repo))
    ctx.cfg["notify"] = False
    assert cli.run(ctx) == 0
    [entry] = cli.read_history(ctx)
    assert entry["costUsd"] == 0.25
    args = (ctx.worktree(1) / "args.txt").read_text()
    assert "--allowedTools" in args and "--max-budget-usd 5" in args
    assert f"claude --resume {entry['sessionId']}" in capsys.readouterr().out
