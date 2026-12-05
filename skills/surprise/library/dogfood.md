---
id: dogfood
title: The project uses itself
deliverable: a script that turns the project's own material (ADRs, changelog, git history) into something the project can reason about, using existing fixtures or the read-only store
---
Point the project at itself. Examples: find contradictions between ADRs, show which decisions rest on which others, or list the beliefs about the project that the code no longer supports.

**Good when:** the project's own history is rich enough to be interesting data.
**Avoid when:** it would need LLM extraction to work. Use structure (frontmatter, links, git) instead.
