## Why

The push to `main` at `23100741` (run 49084897068) was red in `platform` at its "channel
manifests" step, on both attempts, and the push's `Tree checks` run was red in the same window at
"generated docs regions". Neither tree was wrong: `v0.10.0` was published at 07:56, the push's run
started at 08:02, and the channel update that carries a release's manifests and README release line
merged at 08:20 (#1173). Both steps compare the tree against the *live* newest published release, so
for the minutes between a release and its channel update every push is red — and, because the
always-on `docs-region` job in `process.yml` runs the same check, so is every other pull request.
The gate then proves the state of the world rather than the change it was asked to gate, and a
release blocks unrelated merges until its channel update lands.

## What Changes

- `scripts/check-channel-manifests.py` takes `--base <rev>`: when the change did not move
  `packaging/**` against that revision, the manifests are verified against the release they *name*
  (a published release whose `SHA256SUMS` must match) instead of the newest published release. A
  change that moves the manifests, and every run without `--base`, is still held to the newest
  published release.
- `scripts/docs-sync` takes `--base <rev>` for `--check`: a version region the change did not move
  is not held to a release published after the base. A change that writes the region, and every run
  without `--base`, is still held to the newest published release.
- Both checks name what they verified and against which release, so a log says whether the tree is
  current or merely consistent with the release it names.
- The gate passes the change's base to both: `scripts/verify.sh` (platform and docs profiles, from
  `GITHUB_BASE_SHA`/`origin/main`; the nightly passes none, so it stays strict),
  `scripts/tree-checks.sh` (its pushed range) and the `docs-region` job of `process.yml` (the pull
  request's base). The `platform` job supplies `GITHUB_BASE_SHA` itself — the pushed range's start on
  a push, the base commit on a pull request — because on a push to `main` `origin/main` is the pushed
  head, and a tree compared with itself would never be held to the release it carries. A ref's first
  push has no range before it, so the job marks that run strict. The fallback itself refuses a
  revision equal to the checked-out head: any event that supplies no base, a manual dispatch of
  `main` included, takes the strict verdict when `origin/main` is the head, so the rule lives once
  rather than in a case per event.
- `docs/dev/distribution.md` states the rule.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `distribution`: the channel-manifest guard and the README release line are held to the newest
  published release by the change that moves them, not by every tree that predates a release.

## Impact

- `scripts/check-channel-manifests.py`, `scripts/docs-sync`, `scripts/verify.sh`,
  `scripts/tree-checks.sh`, `.github/workflows/ci.yml`, `.github/workflows/process.yml`,
  `docs/dev/distribution.md`.
- Tests: `tests/scripts/test_fill_release_hashes.py`, `tests/scripts/test_tree_checks.py`,
  `tests/scripts/test_verify_base.py`, and the `docs-sync --self-test` and
  `check-channel-manifests.py --self-test` cases the platform profile already runs.
- No product code, no public API, no session format, no new dependency, no job, trigger or matrix
  entry is added or removed: the same steps run on the same events and can still fail. The `platform`
  job gains one step that exports the base the gate is judged by.
