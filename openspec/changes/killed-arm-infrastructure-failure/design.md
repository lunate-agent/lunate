## Context

The SWE-bench harness classifies a provider billing/auth wall and a no-session instance as
infrastructure failures (`scripts/eval/swebench_infra.py`), but a container killed while Lunate
was still working leaves a third signature: `docker run` returns `128 + signal` (137 for
SIGKILL), the run script never reaches `echo "$code" > /exit-code`, and no `patch.diff` exists.
Because the trajectory may already contain `run_started` and usage records, the #1205 zero-step
no-session rule cannot catch it and the row lands as an ordinary unresolved instance.

## Goals / Non-Goals

**Goals:**

- Classify a signal exit with no `exit-code` file and no patch as an infrastructure failure with
  kind `killed`, carrying the signal number and name, on every path that records an instance.
- Count it apart from resolved and unresolved and keep the gate from reporting a delta over it,
  using the same summary/gate machinery #1205 introduced.
- Keep the #1205 zero-step no-session rule, provider walls, recorded terminal events and
  exit-code-file runs unchanged.

**Non-Goals:**

- Changing product process handling, container behaviour or any .NET code.
- Changing official SWE-bench evaluation or adding a retry for killed arms.
- Rewriting committed summaries or older run trees.

## Decisions

- **One pure classifier in `swebench_infra.py` decides a signal kill.** `signal_failure` takes
  `exit_code`, `exit_file_present`, `has_patch` and `source`; it returns `None` unless the code is
  in `129..255` (the shell `128 + signal` convention) and both no `exit-code` file and no patch are
  present. It records `kind: "killed"`, `signal`, `signalNumber`, `exitCode` and a message naming
  both the signal number and name (`SIGKILL` for 9). A static common-signal map with a fallback to
  `signal.Signals` avoids depending on the host OS's signal table.
- **Presence is evidence, not inference.** The adapter checks `run_dir/exit-code` and records
  `hasExitCodeFile` on its instance record and `run.json`. The orchestrator reads the file's
  presence from its run tree (and accepts the recorded flag); the summary fallback reads the row's
  flag, treating an absent flag on an older row as no file. An `exit-code` file always prevents
  `killed`, even when it holds a failing or signal-shaped code; a patch always prevents it too.
- **Precedence matches existing classification.** The adapter and orchestrator check provider
  walls from the trajectory/log first, then the signal rule, then no-session. The baseline arm
  checks the signal rule before no-session. The FreeHand arm keeps a provider rejection when it has
  one, but a missing meta/no-session outcome is replaced by the signal kill when the container
  died by signal without exit-code or patch.
- **Summary and gate reuse `infraFailure`.** `infrastructure_failures` copies the signal fields
  beside `kind` and `message`; `row_infrastructure_failure` derives the same failure for older or
  hand-written rows; `render_markdown` names the signal beside the instance. The existing gate
  scans rows for any infrastructure failure, so a signal-killed row makes the pair `incomplete`
  with empty gained/lost lists and no delta.
- **`hasExitCodeFile` is additive.** Existing rows without the field keep loading; old summaries
  are not rewritten. A run tree's actual `exit-code` file, when present, is still read directly by
  `read_lunate_row`.

## Risks / Trade-offs

- [A program intentionally returns a 129-255 exit code on a path with no exit-code file and no
  patch] -> On the Lunate/FreeHand container paths the script writes `exit-code` before anything
  else can fail, so the signature only occurs when the container died before the script continued;
  the baseline path is Linux-limited to the same convention.
- [An older run row has no `hasExitCodeFile` flag yet wrote an `exit-code` file holding a signal
  code] -> The fallback treats absent as no file only when the exit is signal-shaped and there is
  no patch; new runs always carry the flag and the orchestrator reads the file directly.
- [A signal-killed row has an empty trajectory and also looks zero-step no-session] -> The signal
  rule runs first and names the actual host kill; a zero-step exit without a signal still uses
  `no_session`.

## Migration Plan

Additive fields (`hasExitCodeFile`, signal fields in `infraFailure` and summary failures); no
format migration. Rollback reverts the harness code and the new OpenSpec delta.

## Open Questions

None. The change is a harness correction inside the existing `benchmark-harness` contract and
introduces no durable architectural decision.
