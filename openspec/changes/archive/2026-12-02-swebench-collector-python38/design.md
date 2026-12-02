## Context

`scripts/eval/swebench_execution.py` embeds two files that run inside the official instance image:
`run.sh` and `collect_patch.py`. The collector is the adapter's only producer of `patch.diff`; the
container script runs it after Lunate exits and currently discards its exit status with `|| true`.

The official images are not uniform: some ship Python 3.8, which evaluates function annotations when
the function is defined. The collector's `def git(*args: str) -> subprocess.CompletedProcess[bytes]`
is a PEP 585 subscript (Python 3.9+), so on those images the collector raises before its first `git`
call. The adapter sees no patch and the summary says `empty patch`, which is indistinguishable from a
model that made no edit.

```
Host                     Instance container (/testbed)
----                     ----------------------------
swebench.py
  └─ run_instance  ─────► docker run ─► run.sh
                                       ├─ lunate -p --json ... ─► trajectory.jsonl / lunate.log
                                       ├─ collect_patch.py ────► patch.diff
                                       │     (3.8: TypeError before collecting)
                                       └─ exit-code
  ◄──── run dir ───────────────────────┘
  └─ write_predictions ─► predictions.jsonl
swebench_run.py
  └─ read_lunate_row ─► summary.json / summary.md
```

The failure is a harness failure, so it must be visible as one at every step: the collector, the
adapter's row, the prediction and the committed summary.

## Goals / Non-Goals

**Goals:**

- The collector defines its functions on Python 3.8, keeping its byte-typed return annotation.
- A collector failure is recorded as itself, with its traceback, and never as an empty patch.
- A failed collector cannot contribute a partial patch to the official evaluation.
- A test catches a later 3.8-incompatible annotation before a fifty-instance run.

**Non-Goals:**

- Making the harness's own Python modules run on 3.8. They run on the host, where the adapter's
  documented Python is the operator's interpreter. Only the files the adapter drops into an instance
  run under the image's Python.
- Changing the patch format, the official evaluation handoff, the summary schema, or the agent's
  exit code.
- Re-running the fifty-instance arm. Docker, the official images and live credentials stay on the
  run host; the failure path is pinned with the fake Docker fixture.

## Decisions

### Defer the collector's annotations with `from __future__ import annotations`

The collector keeps `subprocess.CompletedProcess[bytes]`, but the future import stores every
annotation as a string, so Python 3.8 never evaluates the subscript at definition time. This is the
smallest change that keeps the byte-typed intent. The alternative was to write
`subprocess.CompletedProcess` without the subscript, which is 3.8-safe but loses the type and would
not protect the next annotation someone adds.

The check is two-part: `ast.parse(source, feature_version=(3, 8))` proves the syntax is 3.8-shaped,
and the test requires the future import plus rejects a module-level `ast.Subscript` outside
annotations. The future import protects annotations; the module-level check protects a later
`X = list[int]`, which the future import cannot save.

### Execute the collector on a real 3.8 in the gate, not only parse it as 3.8

A source-shaped check cannot fail the way the card's run failed: it never evaluates an annotation, so
it argues about the source rather than proving the collector runs on the image's interpreter. The gate
therefore installs Python 3.8 in the `platform` job and runs the collector's test with
`LUNATE_PYTHON38` pointing at it; the test executes the collector over a git repository, and it also
executes the pre-fix form, whose `TypeError` is what proves the interpreter is really 3.8 rather than
the runner's newer Python. `LUNATE_PYTHON38` fails the test when it names something that is not 3.8,
so the leg cannot pass by skipping; a developer host without a 3.8 interpreter skips the execution and
keeps the syntax check, which is why the CI leg owns the evidence.

The interpreter comes from the pinned standalone CPython 3.8 build, downloaded and checksum-verified
in the leg the way the verify leg installs hyperfine, not from `actions/setup-python`: that action
publishes no 3.8 build for a newer Ubuntu runner image, because 3.8 is past end of life and a new
image never gets one, so the earlier form of this step failed the `platform` job before it ran
anything (#1091). Keeping the leg on the current runner image, rather than downgrading the whole
platform job or adding a second job on an older image, keeps the other platform checks on the same
interpreter and toolchain as every branch that touches them.

The alternative -- pulling an official `swebench` image inside the gate -- was rejected: the images
are multi-gigabyte, need a Docker host and emulate x86_64 on arm64 runners, so the leg would cost far
more than the collector check is worth. The card's failure is interpreter-level (`TypeError` when the
function is defined) and identical on any CPython 3.8; the instance-image run stays the on-arm run's
evidence.

### Keep the collector's output as its own artifact and its exit code separate

`run.sh` writes the collector's stdout/stderr to `collector.log`, its exit status to
`collector-exit-code`, then appends both to `lunate.log` and still exits 0. The script's own exit
status stays Lunate's, so the container result does not confuse an agent failure with a harness
failure. The adapter reads the two files; a missing exit-code file (a run from before this change)
means no collector failure. The patch directory stays the run's evidence even when collection fails.

### The adapter row owns the failure and the summary carries it forward

`run_instance` adds `collectorExitCode`, `collectorTraceback` and `failure` to the row. `hasPatch`
is false when the collector failed even if a partial `patch.diff` exists, `completed` is false, and
`write_predictions` writes an empty `model_patch` for a row that is not `hasPatch`, so the official
harness is never asked to score a harness failure. `read_lunate_row` prefers the row's `failure` over
its derived `empty patch` and copies `collectorTraceback`, so the committed summary names the
harness bug.

The alternative — deriving the collector failure only in the orchestrator — was rejected: the
adapter is the component that knows the collector, and its own `run.json` must be honest before the
orchestrator reads it.

## Risks / Trade-offs

- [A collector that fails after writing a complete patch is still marked unpatched.] -> That is the
  safe direction: a nonzero collector is not a trusted patch, and the diff remains on disk for a
  human to inspect. A clean collector exits 0.
- [An older run has no `collector-exit-code`.] -> The adapter treats the missing file as success,
  exactly as before, so archived artifacts still read.
- [The gate runs a stock CPython 3.8, not an instance image.] -> The card's failure is
  interpreter-level, so any 3.8 build reproduces it; the image's git version and `/testbed` layout are
  not what raised. The executing check is what keeps the source-shaped check honest, and the on-arm
  run remains the end-to-end evidence.

## Migration Plan

No data migration. The committed evidence of earlier runs keeps its existing shape. The next run
writes `collector.log` and `collector-exit-code` in each instance directory; an older directory still
loads because a missing exit-code file means "no collector failure recorded".

## Open Questions

None. No in-force ADR constrains which Python a generated benchmark helper targets or how the harness
reports an internal failure. The change is contained in `scripts/eval/`, `eval/`, `tests/scripts/`
and `eval/README.md`.
