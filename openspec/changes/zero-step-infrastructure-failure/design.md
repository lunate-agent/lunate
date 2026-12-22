## Context

The SWE-bench orchestrator (`scripts/eval/swebench_run.py`) records each instance's result row from
the adapter's `run.json` and trajectory. A provider billing/auth wall is already classified as an
infrastructure failure by `swebench_infra.py`, and stops the arm before the next instance. A
zero-step instance — the adapter exits with a code such as 2, the image pull completed, the
collector log is empty and no session/run started — is not classified, so it lands as an ordinary
unresolved row (`exit 2`, no patch). The summary reads it as an arm result, the paired gate counts
it as a loss, and the run exits 0 because every instance "attempted" its row. The adapter removes a
container name with `docker rm -f` before starting a sample container, which is too late and does
not report the owning container id when a stale container prevents creation.

## Goals / Non-Goals

**Goals:**

- Classify an instance with no session as a `no_session` infrastructure failure in the adapter row,
  the orchestrator row and the summary.
- Count infrastructure failures apart from resolved and unresolved, exclude them from an arm's
  resolved count, and name the failed instances in the rendered report.
- Refuse a gate verdict when either arm's set holds an infrastructure failure, naming the missing
  instances rather than printing a gain/loss delta.
- Make a run holding an infrastructure failure report incomplete (`complete: false`, `failed: true`)
  and exit nonzero, so a host wrapper cannot release its hold as finished.
- Check the container name each Lunate instance will use before the sample starts, and report a
  stale name with its container id and instance.
- Preserve provider billing/auth stops, and preserve the existing classification when a terminal
  limit or run error is recorded.

**Non-Goals:**

- Changing the product's container or session behaviour.
- Removing stale containers automatically; the pre-flight reports them so the operator can clear
  the host rather than letting the run fail mid-sample.
- Changing the paired gate's required gains/losses rule.
- Adding a new dependency or touching the .NET solution.

## Decisions

- **One classification function decides no-session for every path.** `no_session_failure` in
  `swebench_infra.py` is called by the adapter/run row classifier, the summary fallback and the
  baseline arm; no path keeps its own rule. A row is no-session only if no run started: no
  `run_started`, no model call (zero steps/usage) and no terminal event (`run_error`,
  `run_finished`, `time_limit_reached`, `cost_limit_reached`). A recorded terminal event or a
  completed baseline run is never no-session. This distinguishes the #1154 host failures (no
  session at all) from a recorded rate-limit or limit stop and a completed zero-call baseline run
  that must keep their existing classification, as the existing benchmark-harness requirement
  demands.
- **Kind `no_session` is per row; the top-level `infraFailure` stays the provider wall.** Existing
  billing/auth stops keep their top-level shape and arm stop. A no-session row is recorded on its
  own row and in the arm's `infrastructureFailures` list/count; the arm continues through the
  sample so the summary can count and name every lost instance. `failed: true` and `complete:
  false` propagate to the arm file and merged summary and make `main` exit 1.
- **Counts are explicit.** Each arm summary carries `resolved`, `unresolved` and
  `infrastructureFailureCount` (plus named `infrastructureFailures`), with resolved excluding every
  infrastructure row. The merged summary keeps the same top-level list and `complete` flag. The
  rendered arm table adds an `Infra failures` column and the report lists the named instances and
  says the run is incomplete.
- **Gate completeness checks the rows, not only the arm flag.** `print_overlay_gate` scans both
  arms' rows for `infraFailure` before computing gains/losses. When any exist, the pair's
  `gained`/`lost` are empty, verdict is `incomplete`, `passed` is null, and the pair carries the
  missing instance ids and their arms; the gate section prints them.
- **Container pre-flight is local and per Lunate arm/instance.** It imports the adapter's
  `container_name` formula and inspects each computed name with `docker container inspect --format
  {{.Id}}` before any sample instance (and before the collector pre-flight pulls images). A
  positive hit writes the record under `preflight/containers/` and raises a pre-flight error naming
  the stale container name, its id, the arm and the instance; no sample instance starts. A missing
  container is the normal path. Docker errors that are not "No such container" stop the run with
  Docker's own message.
- **Test seam.** The pre-flight is a module function patched in the orchestrator tests, while its
  own test uses a fake Docker executable so the check is exercised end to end without a daemon.

## Risks / Trade-offs

- [A zero-step instance whose trajectory carries a terminal rate-limit error is not classified as
  no-session] -> intended: the existing provider requirement says a limited/refused request keeps
  its classification; the no-session classification is for an instance that never started a run.
- [A host ends a run with many no-session rows and the arm is incomplete] -> the summary names all
  of them and exits 1, which is the card's requested behaviour; a re-run under the same run id can
  replace the rows and merge cleanly.
- [Pre-flight Docker inspect fails on a host where Docker is broken] -> the run stops before spend
  with Docker's output rather than starting instances that would each fail mid-sample.
- [Old run trees lack the new fields] -> merge reads rows and derives infrastructure failures when
  an explicit `steps == 0` row lacks the field, and missing summary fields default to complete.

## Migration Plan

No persisted format is required to change. Existing committed run summaries are not rewritten; new
runs gain the fields. Rollback is reverting this change's commits.

## Open Questions

None.
