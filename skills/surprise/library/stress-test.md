---
id: stress-test
title: Stress test
deliverable: a failing (or surprisingly passing) test or script that probes one assumption, with a short write-up
---
Pick one assumption the design leans on, such as scale, adversarial sources, clock skew, contradictory provenance or Unicode subjects, and push on it with a runnable probe. Report what held and what didn't.

**Good when:** a recent ADR rests on an assumption nobody has measured.
**Avoid when:** it would need the network or real LLM extraction.
