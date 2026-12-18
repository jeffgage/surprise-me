# SPDX-FileCopyrightText: 2026 Jeff Gage
#
# SPDX-License-Identifier: MIT

"""The helper, end to end, against throwaway git repositories."""

from __future__ import annotations

import io
import json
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
