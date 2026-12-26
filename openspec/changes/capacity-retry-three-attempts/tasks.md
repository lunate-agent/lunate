## 1. Pure decisions and fixtures

- [ ] 1.1 Add captured jobs JSON fixtures for runs 51755591381 and 51784181530, plus final-attempt
      never-acquired macOS, ran-and-failed macOS and cancelled non-macOS cases.
- [ ] 1.2 Extend `scripts/ci-issue-triage` with the never-acquired runner_name rule, the pure
      capacity retry decision (`--retry-decision-json --attempts-spent`), the retry-due delay check
      and the shared not-run gate decision.
- [ ] 1.3 Add unit tests for retry at attempts one/two, stop at attempt three, and stop for a leg
      that ran and failed at any attempt.

## 2. Retry workflow and reporter

- [ ] 2.1 Replace the `workflow_run` capacity retry with a scheduled re-check that scans recent CI
      and Smoke runs, waits two hours between attempts, holds the count in `run_attempt`, and
      reruns only capacity reds.
- [ ] 2.2 Update `scripts/nightly-issue.sh` to a capacity budget of three attempts separate from the
      flake budget of one rerun, preserving the no-card note and spent-budget summary.
- [ ] 2.3 Update workflow wiring and shell self-tests for the new budget and pacing.

## 3. Gate behavior after the retries

- [ ] 3.1 Fetch the run's jobs in `ci.yml` and make `scripts/ci-ok.sh` pass a never-acquired macOS
      leg at the spent capacity budget with the `not run (runner capacity)` note.
- [ ] 3.2 Add the `smoke-gate` job to `smoke.yml` and `scripts/smoke-gate` so a never-acquired macOS
      smoke leg passes with the capacity note and `macOS smoke not run: capacity` summary.
- [ ] 3.3 Add tests that a never-acquired macOS job passes both gates with the note, while a macOS
      job that ran and failed still fails at any retry count and Linux/Windows cancellations fail.

## 4. Documentation and verification

- [ ] 4.1 Update `CONTRIBUTING.md` for the three-attempt two-hour capacity retry and the not-run
      rule, and add the release-note fragment.
- [ ] 4.2 Run the fast checks, targeted workflow tests, `openspec validate --all --strict`, sync
      specs and archive the change as the last commit.
