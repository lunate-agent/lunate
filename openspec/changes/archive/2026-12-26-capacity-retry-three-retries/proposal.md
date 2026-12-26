## Why

The 2026-12-25 maintainer Decision allows a capacity-cancelled macOS leg **three retries** after the
initial run, with the not-run gate treatment applying once those three retries are spent. The archived
`capacity-retry-three-attempts` change set the budget to three attempts total (only two retries), so the
scheduled retry stops one retry early and `ci-ok` and the smoke gate can treat a never-acquired macOS leg
as not run at attempt three instead of after the third retry.

## What Changes

- Raise the capacity retry budget to three retries after the initial run: attempts 2, 3 and 4 are
  allowed as retries, and attempt 4 is the last.
- Keep the retry decision, the scheduled re-check's candidate filter, the reporter's deferral, `ci-ok`
  and the smoke gate on the same threshold: retry while fewer than four attempts are spent
  (attempts one to three), and apply the never-acquired macOS not-run treatment from attempt four.
- Update the captured-fixture decision tests, gate tests and reporter self-test for the three-retry
  budget, and update the synced `ci-pipeline` and `distribution` specs and documentation.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ci-pipeline`: the capacity retry budget is three retries (four attempts in all), so retries are due
  at attempts one to three and the not-run gate treatment applies once attempt four is reached.
- `distribution`: the release smoke gate treats a never-acquired macOS smoke leg as not run once the
  three capacity retries are spent (attempt four).

## Impact

- `.github/workflows/ci-capacity-retry.yml` — candidate filter allows retries from attempts 1-3.
- `scripts/ci-issue-triage`, `scripts/nightly-issue.sh`, `scripts/ci-ok.sh`, `scripts/smoke-gate` —
  the shared threshold and reporter wording.
- `tests/scripts/test_ci_capacity_retry.py`, `scripts/nightly-issue-test.sh` — threshold assertions.
- `openspec/specs/ci-pipeline/spec.md`, `openspec/specs/distribution/spec.md`, `CONTRIBUTING.md`,
  `docs/dev/distribution.md` and the release-note fragment.
- No product source, public API or NuGet change.
