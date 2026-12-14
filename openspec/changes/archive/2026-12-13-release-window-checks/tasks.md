# Tasks

## 1. The channel-manifest guard scopes its currency requirement to the change

- [x] 1.1 Add a failing case to `tests/scripts/test_fill_release_hashes.py`: a tree whose manifests
      name the previous published release, verified with `--base` at a revision the manifests are
      unchanged against, passes and names the release it verified against; the same tree without
      `--base` still fails.
- [x] 1.2 Add a failing case: a manifest set with a wrong digest stays red under `--base`, and a
      `--base` revision the checkout does not carry falls back to the strict verdict.
- [x] 1.3 Implement `--base` in `scripts/check-channel-manifests.py`: `changed_manifests` and
      `manifest_tag`, the strict fallback, and the "OK" line naming the release and the base.

## 2. The README release line scopes its currency requirement to the change

- [x] 2.1 Add a failing case to `docs-sync --self-test`: a version region that names the previous
      published release is clean under `--check --base <rev>` when the region is unchanged against
      that revision, and is red without `--base` and when the change moves the region.
- [x] 2.2 Implement `--base` in `scripts/docs-sync`: `version_region`, `unchanged_version_region`,
      the expected-lines override in `replace_version_region`/`page`/`plan`, and `run`'s report.

## 3. The gate passes the change's base

- [x] 3.1 `scripts/verify.sh`: one `release_base` helper (`GITHUB_BASE_SHA` or `origin/main`, empty
      on `schedule`, and empty whenever the revision cannot be read or resolves to HEAD), passed to
      `check-channel-manifests.py` and `docs-sync --check` in the platform and docs profiles.
- [x] 3.2 `scripts/tree-checks.sh`: pass its own `--base` to `docs-sync --check`.
- [x] 3.3 `.github/workflows/process.yml`: fetch the pull request's base commit and pass it to
      `docs-sync --check`.
- [x] 3.4 `tests/scripts/test_tree_checks.py`: pin the new command line.
- [x] 3.5 `.github/workflows/ci.yml`: the `platform` job exports `GITHUB_BASE_SHA` as the pushed
      range's start on a push and the base commit on a pull request (neither on the nightly), so the
      gate is not left with `origin/main`, which on a push to `main` is the pushed head. It exports
      `GITHUB_BASE_STRICT=1` instead for a ref's first push, whose `github.event.before` is all
      zeros.
- [x] 3.6 `tests/scripts/test_verify_base.py`: pin that wiring, run `release_base` to prove the
      first-push strict verdict, the strict verdict for a manual dispatch on `main` and for a base
      equal to the checked-out head, and the `origin/main` fallback on a branch; pin that the
      platform profile runs the test.

## 4. Docs, changelog and archive

- [x] 4.1 `docs/dev/distribution.md`: state the rule where the guard is documented, and the runbook's
      step 4.
- [x] 4.2 `changes/<pr>.md`: the release note under `### Fixed`.
- [x] 4.3 `dotnet csharpier format .`, `openspec validate --all --strict`, then
      `openspec archive release-window-checks --yes` as the last commit.
