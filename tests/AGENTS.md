# Test policy

This file belongs to the project: adjust it as the project grows.

## What requires tests

- Every behaviour a user or another module depends on: public functions,
  CLI commands, file formats, error messages someone matches on.
- Every bug fix: a test that fails before the fix and passes after.
- Any decision logic worth getting right (parsing, scoring, permissions):
  test it as a pure function, without the I/O around it.

## What doesn't

- Thin glue over a library (argument plumbing, logging calls), when the only
  test would be an expensive mock of the library itself.
- Generated files, which their generator's tests cover.

When in doubt, write the test.

## Tiers

| Tier | Selected by | Runs | May use the network or a paid service |
|---|---|---|---|
| Unit | `-m "not integration"` | Every commit (pre-commit) and every CI run | **No.** `tests/_network_guard.py` refuses it |
| Integration | `@pytest.mark.integration` | By hand, or a scheduled job | Yes, with the owner's approval when it costs money |

Select tests by marker, never by a shell glob of file names: a glob that
matches nothing can expand to the whole test tree, live tier included.

## Python versions

CI runs the gate on the oldest supported Python (3.11) and the
newest. A change that only passes on the newest is not done.
