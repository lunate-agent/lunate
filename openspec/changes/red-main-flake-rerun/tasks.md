## 1. The decisions (test-first)

- [ ] 1.1 Add the failing cases to `scripts/nightly-issue-test.sh`: an ordinary red at the first attempt
      files nothing, exits 1 and says a rerun decides; a red that persists in the rerun files one card whose
      body names both attempts; a red that passes in the rerun files no card and comments on the open card
      (and nothing when no card is open); the capacity cases keep their answers.
- [ ] 1.2 Teach `scripts/ci-issue-triage` a run attempt (`--attempt`) on the red-job, abandoned and capacity
      decisions, with a document that carries no `run_attempt` read as one attempt, plus two new pure
      decisions: `--flake-json` (red and not capacity) and `--flaked-json` (a leg red in the previous
      attempt and not red now).
- [ ] 1.3 Change `scripts/nightly-issue.sh`: at the first attempt an ordinary red defers to the flake
      rerun (summary, log, exit 1, no `gh` write); at the budget it files the rerun's reds with both attempt
      links in the body and comments on the open card of a leg the rerun cleared.

## 2. The retry workflow

- [ ] 2.1 Add `.github/workflows/ci-flake-retry.yml`: `workflow_run: [CI] completed`, a red `main` push or
      nightly at attempt one, the `--flake-json` decision, and one `rerun-failed-jobs` call.
- [ ] 2.2 Read the run's jobs with `filter=all` in `ci.yml` so the reporter sees both attempts.
- [ ] 2.3 Add `tests/scripts/test_ci_flake_retry.py`: the trigger, the budget, the one side effect, the
      decision being the reporter's and the capacity decision's complement, and that the capacity workflow
      still reruns only a capacity red. Register it in `scripts/verify.sh` beside the capacity wiring test.

## 3. Prose

- [ ] 3.1 Update the header comments of `scripts/nightly-issue.sh`, the reporter comment in
      `.github/workflows/ci.yml`, the triage module docstring and the red-run paragraph in `CONTRIBUTING.md`.
- [ ] 3.2 Write `changes/<pull-request>.md` under `### Fixed`.

## 4. Verification

- [ ] 4.1 Run `bash scripts/nightly-issue.sh --self-test`, the new wiring test and the capacity wiring test
      green, and the touched fast-gate checks (`scripts/verify.sh --fast`, `dotnet csharpier check .`).
- [ ] 4.2 Run `openspec validate red-main-flake-rerun --type change --strict` and
      `openspec validate --all --strict`.

## 5. Archive

- [ ] 5.1 Sync the `ci-pipeline` delta with the `openspec-sync-specs` workflow.
- [ ] 5.2 Archive the change as the branch's last commit (`openspec archive red-main-flake-rerun --yes`).
