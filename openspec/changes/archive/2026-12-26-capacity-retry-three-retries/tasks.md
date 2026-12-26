## 1. Retry threshold correction

- [x] 1.1 Raise the shared capacity budget in `scripts/ci-issue-triage` to four attempts (initial plus three retries) and update the retry candidate filter in `.github/workflows/ci-capacity-retry.yml` to exclude `attempt >= 4`.
- [x] 1.2 Move the reporter deferral threshold in `scripts/nightly-issue.sh` to attempt four and keep its wording on three retries.
- [x] 1.3 Update comments and docs (`scripts/ci-ok.sh`, `scripts/smoke-gate`, `scripts/verify.sh`, `.github/workflows/ci.yml`, `.github/workflows/ci-flake-retry.yml`, `CONTRIBUTING.md`, `docs/dev/distribution.md`) and the release-note fragment.

## 2. Tests

- [x] 2.1 Update captured-fixture decision tests so attempts 1-3 return `retry` and attempt 4 returns `stop`, and a ran-and-failed leg still returns `stop` at any attempt.
- [x] 2.2 Update gate and reporter tests so `ci-ok`, the smoke gate and the reporter defer at attempts 1-3 and apply the spent behavior at attempt 4; keep the ran-and-failed and non-macOS failures red.
- [x] 2.3 Run the targeted Python tests, the reporter self-test, `dotnet csharpier check .` and `openspec validate --all --strict`.

## 3. Specs and archive

- [x] 3.1 Sync the corrected `ci-pipeline` and `distribution` delta specs and archive this change as the last commit.
