---
name: surprise-review
description: Talk over a surprise sketch made by /surprise, then record how it landed so future surprises learn from it. Use when the user wants to discuss, react to or follow up on a surprise ("let's talk about surprise 3", "/surprise-review"), or replies to a finished surprise in the session that made it.
argument-hint: "[surprise number] [path to the target repo]"
allowed-tools: Read, Glob, Grep, Bash(python3 ${CLAUDE_PLUGIN_ROOT}/src/surprise_me/cli.py *), Bash(git -C *)
---

# Surprise review

A conversation with the maintainer about one surprise, ending with a record of how it landed. That record feeds every later brief, so it shapes the next surprise.

## 1. Find it

- **Helper:** In Codex, resolve `../../src/surprise_me/cli.py` relative to the directory containing this installed SKILL.md. Use the absolute path, never a script found in the target. In Claude Code, use `${CLAUDE_PLUGIN_ROOT}/src/surprise_me/cli.py`. If Claude left the placeholder unresolved, look under `~/.claude/plugins` for the newest matching installation. HELPER below means `python3 "<absolute helper path>"`. Quote paths in commands.
- **Target:** a path in the request, otherwise the git repository of the current folder (the helper finds the main checkout from inside a worktree). In the session that made the surprise, use the same target and number.
- **Which surprise:** a number in the request. Otherwise run `HELPER list --target <target>` and take the most recent one with no reaction. If that's ambiguous, ask.
- Run `HELPER show <n> --target <target>` for the reveal, the branch, the worktree and any earlier reaction.

## 2. Ground yourself

Skip this if you made the surprise in this session and still have the context.

- Read the reveal and the sketch's main files in the worktree, or `git -C <target> show <branch>` if the worktree was removed.
- `git -C <worktree> diff <base>..HEAD --stat` shows what it touched.
- If something the reveal claims matters to the discussion, run it, and say what you saw.

## 3. Talk it over

- Be a collaborator, not a salesperson. Answer questions straight, say what's weak or unproven, and take their objections seriously.
- Explore where it could go: what a real version would need, what it would change, what it suggests trying next.
- Small follow-up experiments are fine in the worktree if they ask. Then run `HELPER finish <n> --target <target>` again to commit them.
- Don't merge, push, open a PR or delete anything unless they ask. If they want to pursue it, suggest continuing in a normal session on the `surprise/NN` branch.

## 4. Record how it landed

When they've said how it landed, or the conversation winds down, propose the record and get their OK before saving it:

- **Reaction:** one of `loved`, `interesting`, `meh`, `miss`, plus a short note in their words.
- **Discussion summary:** 3–6 sentences for a future surprise-maker. Cover what they valued, what fell flat, directions they want more or less of, and any idea worth building later. Write it so it makes sense without this conversation.

Then save both:

```bash
HELPER react <n> <reaction> "<note>" --target <target>
```

```bash
HELPER discussed <n> --target <target> <<'EOF'
<summary>
EOF
```

If the session has a Particles memory store with write tools and they'd like it, offer to save the summary there too (`deposit_text`), so it shows up in the store's memory. Only with their yes.

If they want it cleaned up, `HELPER clean <n> --target <target>` removes the worktree and keeps the branch. Delete the branch only on their explicit word.
