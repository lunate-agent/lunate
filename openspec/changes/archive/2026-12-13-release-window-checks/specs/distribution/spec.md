## ADDED Requirements

### Requirement: The release-state checks prove the change, not the world

The two platform-independent checks that compare the tree against the newest *published* stable
release — the channel-manifest guard (`scripts/check-channel-manifests.py`) and the README release
line (`scripts/docs-sync --check`) — SHALL judge the revision they are given against the release
state of that revision's base, not against a release published after it. A release is published some
minutes before the change that carries its manifests and README line merges, and in that window a
tree that predates the release is not stale: it is what the base was, and holding it to the newer
release reds every push and every pull request that meets the window.

Both commands SHALL therefore accept `--base <revision>`. With a base:

- `scripts/check-channel-manifests.py` SHALL verify the manifests against the release they name when
  `packaging/**` is unchanged against the base, and SHALL hold them to the newest published release
  when the change moves them. The named release SHALL be a published stable release carrying the
  assets the manifests name, verified against that release's `SHA256SUMS`, so a wrong URL, version
  or hash still fails.
- `scripts/docs-sync --check` SHALL accept a version region that names an older published release
  when the region is unchanged against the base, and SHALL hold a region it writes to the newest
  published release.

Without `--base` both commands SHALL behave as before, holding the tree to the newest published
release, and a base that cannot be read (an unknown revision, a shallow clone) SHALL fall back to
that strict verdict rather than pass. A tolerated region or manifest set SHALL be named on stdout
with the release it was verified against and the base it was compared with, so a green step says
what it proved.

The gate SHALL pass the change's own base to both, never a revision the change itself produced.
`scripts/verify.sh` takes it from `GITHUB_BASE_SHA`, falling back to `origin/main` when nothing is
supplied, and SHALL use none — the strict verdict — whenever that revision cannot be read or
resolves to the checked-out head. The rule SHALL hold for every event, not as a list of events: a
manual dispatch of `main`, whose fallback `origin/main` is the checked-out head, is strict without a
`workflow_dispatch` case of its own. The job that runs the gate SHALL supply the base it judges the
change by: the `platform` job SHALL set `GITHUB_BASE_SHA` to the pushed range's start on a push
(`github.event.before`, never the pushed head, which `origin/main` is on `main`) and to the pull
request's base commit on a pull request. A push with no range before it — a ref's first push, whose
`github.event.before` is all zeros — SHALL be marked strict instead of leaving the fallback to name
the pushed head. `scripts/tree-checks.sh` takes its own `--base` (a push's range, the queue's base),
and the always-on `docs-region` job the pull request's base. The nightly SHALL pass none, so a
channel update that was never merged is still red within a day.

#### Scenario: A push that predates a published release is not red

- **GIVEN** a tree whose channel manifests and README release line name the previous stable release,
  and a release published after that tree's base
- **WHEN** `check-channel-manifests.py --base <base>` and `docs-sync --check --base <base>` run on it
- **THEN** both pass, naming the release they verified against and the base they compared with

#### Scenario: The change that carries the release is still held to it

- **GIVEN** a tree that moves `packaging/**` or the README's version region to a release
- **WHEN** the two checks run with that tree's base
- **THEN** both hold the moved manifests and region to the newest published release, so a wrong
  hash, a wrong version or a stale line fails as before

#### Scenario: A push to main is judged against the commit it pushed onto

- **GIVEN** a push to `main` whose tree moves `packaging/**` or the README's version region, onto a
  base that named the previous stable release
- **WHEN** the `platform` job runs the two checks
- **THEN** the base it supplies is the pushed range's start, not the pushed head, so both checks see
  the move and hold the tree to the newest published release

#### Scenario: A ref's first push is strict, never compared with itself

- **GIVEN** a push whose `github.event.before` is all zeros, so the pushed head is what `origin/main`
  names
- **WHEN** the `platform` job runs the two checks
- **THEN** it marks the run strict instead of falling back to `origin/main`, so a moved
  `packaging/**` or version region is never treated as unchanged

#### Scenario: A manual dispatch on main is strict

- **GIVEN** a `workflow_dispatch` run on `main`, which supplies neither a push range nor a pull
  request base, and whose checked-out head is what `origin/main` names
- **WHEN** the `platform` job runs the two checks
- **THEN** `release_base` supplies no base and both take the strict verdict, so a moved
  `packaging/**` or version region is never compared with itself

#### Scenario: A base equal to the checked-out head is strict

- **GIVEN** any event whose supplied base or fallback resolves to the checked-out head
- **WHEN** the two release-state checks run through `scripts/verify.sh`
- **THEN** `release_base` supplies no base and both take the strict verdict

#### Scenario: A pull request is judged against its base commit

- **GIVEN** a pull request that does not move `packaging/**` or the version region, and a release
  published after its base commit
- **WHEN** the `platform` job runs the two checks
- **THEN** the base it supplies is the pull request's base commit, so the release is not held against
  a tree that predates it

#### Scenario: A wrong hash fails whatever the base is

- **GIVEN** manifests that name a published release and carry a digest its `SHA256SUMS` does not
- **WHEN** the guard runs with a base that the manifests are unchanged against
- **THEN** the guard fails naming the manifest, the asset and both digests

#### Scenario: No base keeps the strict verdict

- **GIVEN** a tree whose channel manifests and README release line name the previous stable release,
  and a newer published release
- **WHEN** both checks run without `--base`, as the nightly does
- **THEN** both fail naming the stale manifest and the stale region, as they do today

#### Scenario: An unreadable base is strict, never a pass

- **GIVEN** a base revision the checkout does not carry
- **WHEN** the guard runs with that base
- **THEN** it falls back to the newest published release and fails on the stale manifests rather than
  passing without a comparison
