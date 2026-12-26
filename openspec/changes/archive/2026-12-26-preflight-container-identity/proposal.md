## Why

Two concurrent SWE-bench invocations on one host can kill each other's live sample containers:
the semantic-search pre-flight derived its container name with the same truncating helper as a
sample container and then keyed `docker rm -f` on that name before probing, so a long name
truncated to a live run's container name and the engine returned 137 to the victim. A pre-flight
name must be distinguishable after truncation and a pre-flight must never remove a container it
did not create.

## What Changes

- Pre-flight containers use a distinct name prefix from sample containers, so the two names differ
  within the truncated portion the engine sees.
- The container-name pre-flight compares every computed run and pre-flight name after truncation and
  refuses a collision before any sample starts, naming both names; it also checks the pre-flight
  names for stale containers like it checks sample names.
- The semantic-search pre-flight no longer removes a container by name before probing. It inspects
  its own name first and leaves any existing container untouched and reported; it starts its own
  container with a recorded container id and kills only that id when the pre-flight times out.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `benchmark-harness`: container-name pre-flight covers pre-flight names and refuses name collisions
  after truncation; the semantic-search pre-flight is distinct from sample names, never removes a
  container by name, and clears only containers it created.

## Impact

- `scripts/eval/swebench_execution.py`, `scripts/eval/swebench_containers.py`,
  `scripts/eval/swebench_preflight.py`, `scripts/eval/swebench.py`.
- Python harness tests under `tests/scripts/` and the harness documentation in `eval/README.md`.
- No product code, public API or new dependency changes.
