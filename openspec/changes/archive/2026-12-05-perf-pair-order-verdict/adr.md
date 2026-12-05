# ADR Review Manifest

- Status: completed
- Review date: 2026-12-05

## Review Summary

ADR review completed for this change. The change amends an accepted decision — the gate's statistic
on `perf (macos-latest)` — so the prior record is left untouched and the amendment is a new addendum
file beside it, the repository's established form for ADR 0005.

## In-Force ADRs Reviewed

- `adr/0005-budget-calibration.md` — startup budgets per runner; its absolute budgets stay in force for
  the verify legs and the release gate.
- `adr/0005-addendum-startup-floor.md` — the gate reads the floor, not the median; unchanged, and this
  change's report keeps the floor.
- `adr/0005-addendum-relative-startup-gate.md` — the relative gate this change amends (decision 2's
  method and the verdict); its four passes, margin, absolute budget as information and no-retry rule
  stay in force.
- `adr/0008-*.md` — the release build shape the measured binaries are published in; unchanged.
- `adr/0037-*.md` — the perf leg runs on a push to `main` and the nightly; unchanged.

## New Durable ADRs Created

- `adr/0005-addendum-paired-order-verdict.md` — ADR 0005's third addendum: the gate's verdict is
  measured in both orders (a head over the margin against the release pass before it and against the
  release pass after it), because a machine that drifts across the four passes lands in one order only.
