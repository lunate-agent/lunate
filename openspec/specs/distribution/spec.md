# distribution Specification

## Purpose

How Lunate reaches users: one-command installs (`install.sh` / `install.ps1`) that fetch checksum-verified release archives, the Homebrew/Scoop/winget artifacts and the `dotnet tool` package, and the runbook that drives the live distribution channels.

## Requirements

### Requirement: Install script (sh)

The repository SHALL provide `install.sh` for macOS and Linux: it detects the platform (`Darwin`+`arm64` → `osx-arm64`, `Linux`+`x86_64` → `linux-x64`), downloads the matching release archive and `SHA256SUMS` (latest, or the tag given via `--version` / `LUNATE_INSTALL_VERSION`), verifies the archive's SHA-256 before extracting, installs the `lunate` binary into `$HOME/.local/bin` (or `--prefix` / `LUNATE_INSTALL_PREFIX`), and prints the installed version plus a PATH hint when the directory is not on `PATH`. `LUNATE_INSTALL_BASE_URL` SHALL override the releases base (`https://github.com/lunate-agent/lunate/releases` — the canonical repository — by default) and the script SHALL compose `latest/download/<asset>` or `download/<tag>/<asset>` from it (the test seam; `file://` URLs SHALL work). Unsupported platforms SHALL be refused with a message pointing Windows users at `install.ps1`, and the script SHALL never require `sudo` or leave a partial install behind.

#### Scenario: A supported platform installs from a release

- **GIVEN** a release containing the platform's archive and `SHA256SUMS`
- **WHEN** `install.sh` runs against it
- **THEN** the checksum is verified, `lunate` is installed into the target directory, is executable, and the installed version is printed

#### Scenario: A checksum mismatch aborts

- **GIVEN** an archive whose bytes do not match `SHA256SUMS`
- **WHEN** `install.sh` runs
- **THEN** it exits non-zero with a clear error and installs nothing

#### Scenario: An unsupported platform is refused

- **GIVEN** a platform outside the map (for example macOS on x86_64, or a non-Unix shell)
- **WHEN** `install.sh` runs
- **THEN** it exits non-zero naming the platform, and Windows is pointed at `install.ps1`

#### Scenario: Version and prefix flags are honoured

- **GIVEN** `--version` and `--prefix` arguments
- **WHEN** `install.sh` runs
- **THEN** the download composes that tag into the URL and the binary lands in that directory

#### Scenario: No override means the canonical releases base

- **GIVEN** a run with `LUNATE_INSTALL_BASE_URL` unset
- **WHEN** `install.sh` composes its download URLs
- **THEN** it composes `https://github.com/lunate-agent/lunate/releases/latest/download/<asset>` for the latest release, or `https://github.com/lunate-agent/lunate/releases/download/<tag>/<asset>` for the tag it was given

### Requirement: Install script (PowerShell)

The repository SHALL provide `install.ps1` for Windows: on x86_64 it downloads `lunate-win-x64.zip` and `SHA256SUMS` (same seams as `install.sh`, settable via environment variables so `irm | iex` works without parameters), verifies the SHA-256 with `Get-FileHash`, expands into `%LOCALAPPDATA%\Programs\lunate`, adds that directory to the user `PATH` when missing, and prints the installed version plus a restart-shell hint. Its default releases base SHALL be the same canonical repository as `install.sh`,
`https://github.com/lunate-agent/lunate/releases`, and `LUNATE_INSTALL_BASE_URL` SHALL override it. Unsupported architectures SHALL be refused, and it SHALL make no machine-wide changes.

#### Scenario: Windows installs from a release

- **GIVEN** a release containing the zip and `SHA256SUMS`
- **WHEN** `install.ps1` runs
- **THEN** the checksum is verified, `lunate.exe` is installed, runs, and the user `PATH` contains the install directory

#### Scenario: A checksum mismatch aborts

- **GIVEN** a zip whose bytes do not match `SHA256SUMS`
- **WHEN** `install.ps1` runs
- **THEN** it exits non-zero with a clear error and installs nothing

#### Scenario: No override means the canonical releases base

- **GIVEN** a run with `LUNATE_INSTALL_BASE_URL` unset
- **WHEN** `install.ps1` composes its download URLs
- **THEN** it composes `https://github.com/lunate-agent/lunate/releases/latest/download/<asset>` for the latest release, or `https://github.com/lunate-agent/lunate/releases/download/<tag>/<asset>` for the tag it was given

### Requirement: Channel artifacts

The repository SHALL carry the distribution-channel artifacts next to the code: a Homebrew formula (`packaging/homebrew/lunate.rb`) with macOS arm64 and Linux x64 release URLs, a Scoop manifest (`packaging/scoop/lunate.json`) with `checkver`/`autoupdate`, and winget manifests (`packaging/winget/`) for a portable x64 install. Each artifact SHALL name the release asset filenames and a release version, with its SHA-256 values written by `scripts/fill-release-hashes` from that release's `SHA256SUMS` and not edited by hand. `docs/dev/distribution.md` SHALL document the live-channel runbook (tap and bucket repositories, winget submission including the pre-release name check, NuGet push, first-release checklist) and SHALL name the command in step 4.

#### Scenario: Packaging files carry the current version

- **GIVEN** the packaging files and `Directory.Build.props`
- **WHEN** the verify gate runs
- **THEN** every packaging file exists and contains the current version string

#### Scenario: The checksums are the only source of a channel hash

- **GIVEN** a release whose `SHA256SUMS` carries the three archives
- **WHEN** `scripts/fill-release-hashes` has run for its tag
- **THEN** every channel hash in the artifacts equals the checksum file's value for that asset

### Requirement: Dotnet tool package

`Lunate.Coding` SHALL pack as a framework-dependent .NET tool with package id `lunate` and command
`lunate`, targeting `net11.0` only, so installing and running it SHALL require the .NET 11 runtime;
it SHALL add no new dependencies. The release workflow SHALL attach the `.nupkg` to the GitHub
release; the release note SHALL state the .NET 11 runtime requirement; and the verify gate SHALL
prove a local roundtrip — pack, `dotnet tool install` from the local feed, run `lunate --version`.

#### Scenario: The tool roundtrips from a local feed

- **GIVEN** a `dotnet pack` of the CLI and an empty tool path
- **WHEN** the tool is installed from the local feed and run on a machine with the .NET 11 runtime
- **THEN** `lunate --version` reports the current version

#### Scenario: The tool package names its runtime requirement

- **GIVEN** a packed `lunate` tool package
- **WHEN** its target framework group is read
- **THEN** it carries one `tools/net11.0` asset, and the release note for that version states that
  the `dotnet tool` install requires the .NET 11 runtime

### Requirement: Extension package

The release SHALL publish one extension as a real NuGet package beside the tool: `Lunate.Extensions.Subagents`, the reference subagents extension under `extensions/subagents`, packed as a bundle — `lunate.package.json` at the package root and the extension's files under `extension/` — at the repository's `<Version>`, with no host assembly inside it. The same `v*` tag that publishes the tool SHALL push the package to nuget.org through the existing Trusted Publishing policy, and SHALL attach it to the GitHub release. The verify gate SHALL pack the supported extension and prove install, `lunate packages --verify` and uninstall from a folder feed with the published binary; the release smoke SHALL prove the same cycle against the published feed.

#### Scenario: The tag publishes the package

- **GIVEN** a `v*` tag that matches `<Version>` in `Directory.Build.props`
- **WHEN** the release workflow completes
- **THEN** the GitHub release carries `Lunate.Extensions.Subagents.<version>.nupkg`, `SHA256SUMS` covers it, and nuget.org serves that exact version

#### Scenario: A user installs the reference extension

- **GIVEN** a published `Lunate.Extensions.Subagents`
- **WHEN** `lunate install Lunate.Extensions.Subagents@<version>` runs against a feed that serves it
- **THEN** the extension is installed, listed by `lunate packages`, verifies with `--verify`, and `lunate uninstall` removes exactly what the install wrote

#### Scenario: A dry run publishes nothing

- **GIVEN** a manual workflow dispatch instead of a tag
- **WHEN** the release workflow runs
- **THEN** both packages are packed and uploaded as workflow artifacts, and neither is pushed to nuget.org

#### Scenario: The bundle layout is gated

- **GIVEN** a change to the extension's build output or packaging
- **WHEN** the verify gate runs
- **THEN** the packed nupkg installs from a folder feed, `lunate packages --verify` reports it verified, and the uninstall leaves no content and no record

### Requirement: Release smoke

The repository SHALL provide a `smoke.yml` workflow, dispatched with a release tag, that verifies that tag's *published* artifacts on ubuntu, macos and windows: both documented installers install the archive, the installed binary reports that version and starts, and the extension package the same tag published is installed by id from the feed a user reads, listed by `lunate packages`, verified with `--verify`, discovered by `lunate extensions` as pending trust, and uninstalled with neither content nor record left behind. The workflow SHALL keep the install in a state root outside the checkout, SHALL run keyless, and SHALL fail by name when the tag published no such package version. Before it installs the package, the workflow SHALL wait for the feed to list that version — polling the flatcontainer index, the package content and the registration resource under one budget of about ten minutes — and SHALL install once, against a feed it has just seen serve the version. When the budget runs out it SHALL fail naming the version it waited for and the state of each resource, rather than retrying a fixed number of times.

The workflow SHALL carry a smoke gate that judges the smoke matrix from the run's jobs document. It SHALL pass when every smoke leg succeeded, and once the three retries are spent (attempt four) it SHALL treat a macOS smoke leg that never acquired a runner — conclusion `cancelled`, `runner_name` empty, zero steps executed — as **not run** rather than failed, printing the `not run (runner capacity)` note and recording `macOS smoke not run: capacity` in the run's summary for the release record. A macOS smoke leg that ran and failed SHALL still fail the gate, and a cancelled Linux or Windows smoke leg SHALL still fail it.

#### Scenario: A published tag passes the smoke

- **GIVEN** a release tag whose archive and extension package were published
- **WHEN** `smoke.yml` runs for that tag
- **THEN** all three operating systems install the archive, run the binary, and complete install → verify → uninstall of the package

#### Scenario: A tag without the package fails by name

- **GIVEN** a release tag cut before the extension package existed
- **WHEN** `smoke.yml` runs for that tag
- **THEN** the package step fails naming the package and the version it asked the feed for

#### Scenario: The smoke cannot be made to pass by a local store

- **GIVEN** a runner whose home already holds a Lunate store
- **WHEN** `smoke.yml` runs
- **THEN** every package command reads and writes a state root under the runner's temporary directory, and the pre-existing store is neither read nor written

#### Scenario: A freshly pushed version is waited for, not retried

- **GIVEN** a tag whose package was pushed minutes ago and is not yet indexed by the feed
- **WHEN** the smoke reaches the extension step
- **THEN** it waits until the feed lists the version in the flatcontainer index, serves its `.nupkg`, and lists it in the registration resource, and then installs it once

#### Scenario: An exhausted budget names the feed state

- **GIVEN** a tag whose package version does not become visible within the budget
- **WHEN** the wait ends
- **THEN** the step fails naming the package and version and what each resource served — absent from the index, content not downloadable, registration not served, or unreachable — and the install is not attempted

#### Scenario: The wait is proven without the network

- **GIVEN** fixture feeds served from the filesystem
- **WHEN** the gate's self-tests run
- **THEN** the wait succeeds for a version that appears in the middle of the budget, fails when the version never appears, and refuses a version whose content is missing

#### Scenario: A never-acquired macOS smoke leg is not run after the capacity budget

- **GIVEN** a completed smoke run at its fourth attempt whose only red job is `smoke (macos-latest)` concluded `cancelled` with `runner_name` empty and zero steps, while Ubuntu and Windows passed
- **WHEN** the smoke gate runs
- **THEN** it passes, carries the `not run (runner capacity)` note, and records `macOS smoke not run: capacity` in the run summary

#### Scenario: A macOS smoke leg that ran and failed still fails the gate

- **GIVEN** a smoke run whose `smoke (macos-latest)` job has a runner name and executed steps, with conclusion `failure`
- **WHEN** the smoke gate runs, whatever the attempt count
- **THEN** the gate fails and no capacity note is recorded

#### Scenario: A cancelled Linux or Windows smoke leg still fails the gate

- **GIVEN** a smoke run at its fourth attempt whose `smoke (windows-latest)` or `smoke (ubuntu-latest)` job concluded `cancelled` with an empty runner name and zero steps
- **WHEN** the smoke gate runs
- **THEN** the gate fails, because only macOS capacity legs are treated as not run

### Requirement: The SDK packages publish on the same tag

The release SHALL publish the extension contract beside the tool on the same `v*` tag through the
Trusted Publishing path the tool uses: `Lunate.Contracts` and `Lunate.Extensibility.Abstractions` as
**stable** packages, and `Lunate.Agent` with `Lunate.Extensibility.Testing` as **preview** packages.
The stable packages SHALL carry the version `ExtensionApi.Current` names — `1.15.0` at publication,
not the tool's version — and the preview pair SHALL be `0.2.0-preview.<n>` with "no API stability
promise before 1.0" in the package description and README. Every nupkg the release pushes SHALL pass
`scripts/check-package-metadata.sh` — licence expression, packed readme, icon and git repository URL
— and the preview pair SHALL pass it under a prerelease flag, in the gate and before any push.

#### Scenario: The tag publishes the contract set

- **GIVEN** a `v*` tag that matches `<Version>` in `Directory.Build.props`
- **WHEN** the release workflow completes
- **THEN** nuget.org serves `Lunate.Contracts.<ExtensionApi.Current>`,
  `Lunate.Extensibility.Abstractions.<ExtensionApi.Current>`, `Lunate.Agent.0.2.0-preview.<n>` and
  `Lunate.Extensibility.Testing.0.2.0-preview.<n>`, and the GitHub release carries all of them with
  `SHA256SUMS` coverage

#### Scenario: A preview package says preview

- **GIVEN** a packed `Lunate.Agent` or `Lunate.Extensibility.Testing`
- **WHEN** `check-package-metadata.sh` runs on it with the prerelease flag
- **THEN** the check passes only because the version carries the preview suffix; feeding a stable
  package to the same check fails naming the requirement

#### Scenario: A dry run uploads everything and publishes nothing

- **GIVEN** a manual workflow dispatch instead of a tag
- **WHEN** the release workflow runs
- **THEN** every package — the tool, the reference extension and the four SDK packages — is packed,
  metadata-checked and uploaded as workflow artifacts, and none is pushed to nuget.org

### Requirement: The template installs the contract from NuGet

The packaged-extension template's contract references SHALL be package references pinned to the
version `ExtensionApi.Current` names, compile-only as the host requires
(`PrivateAssets="all"`, `ExcludeAssets="runtime"`). A template that sits inside this repository MAY
keep project references while the packages it needs are not on the machine's feed; the verify gate
SHALL prove the NuGet shape by binding the template to a folder feed of freshly packed packages and
building the template that way.

#### Scenario: A template copy outside the repository compiles against NuGet

- **GIVEN** the template's csproj copied into a project whose checkout does not sit inside this
  repository
- **WHEN** the project restores and builds
- **THEN** the contract assemblies come from the NuGet feed pinned at the ExtensionApi version and
  the two contract dll names are absent from the extension's output directory

#### Scenario: The gate proves the package path without the packages on nuget.org

- **GIVEN** a fresh checkout of this repository
- **WHEN** the verify gate runs
- **THEN** the four SDK packages are packed into a folder feed and the template is built with NuGet
  references bound to that feed, or the gate fails if packaging or the template drift apart

### Requirement: Channel manifests are filled from the release checksums

The repository SHALL provide a committed script, `scripts/fill-release-hashes`, that rewrites the
channel manifests for one stable release from that release's checksum file:

```text
scripts/fill-release-hashes v<version> --sums <SHA256SUMS file>
```

It SHALL use only the Python 3 standard library and SHALL read only the file named by `--sums`; it
SHALL NOT contact the release host, read the repository's tags or consult any other source. It SHALL
rewrite, under the repository root and for the tag it is given:

- `packaging/homebrew/lunate.rb`: the `lunate-osx-arm64.tar.gz` and `lunate-linux-x64.tar.gz` release
  URLs and the `sha256` value that follows each of them;
- `packaging/scoop/lunate.json`: `version`, the `lunate-win-x64.zip` `url` and the `hash`;
- `packaging/winget/wdaniel1993.lunate.yaml`,
  `packaging/winget/wdaniel1993.lunate.installer.yaml` and
  `packaging/winget/wdaniel1993.lunate.locale.en-US.yaml`: `PackageVersion`, and in the installer
  manifest `InstallerUrl` and `InstallerSha256` in uppercase hexadecimal.

It SHALL refuse, naming the missing asset or the manifest and the line it expected, and SHALL write
nothing at all, when `SHA256SUMS` does not carry `lunate-osx-arm64.tar.gz`,
`lunate-linux-x64.tar.gz` or `lunate-win-x64.zip`, when the checksum file is malformed, or when a
manifest no longer has the shape the command edits (a missing, duplicated or renamed URL, `sha256`,
`version`, `hash`, `PackageVersion`, `InstallerUrl` or `InstallerSha256` line). It SHALL refuse a
tag that is not a stable `v<major>.<minor>.<patch>` tag, because the channel guard and the README
release line are defined on stable releases only.

A second run with the same tag and checksum file SHALL leave every byte unchanged. The tests SHALL
run the command on 0.4.0's real `SHA256SUMS` against the 0.3.0 manifests and SHALL compare the result
with what #868 committed, and SHALL prove that the result passes `scripts/check-channel-manifests.py`
and that `scripts/docs-sync --write` then updates the README release line. The release runbook
(`docs/dev/distribution.md`, step 4) SHALL name the command instead of the manual list.

#### Scenario: The 0.4.0 checksums reproduce the committed manifests

- **GIVEN** the 0.3.0 channel manifests and 0.4.0's real `SHA256SUMS`
- **WHEN** `scripts/fill-release-hashes v0.4.0 --sums SHA256SUMS` runs
- **THEN** the Homebrew, Scoop and winget manifests are byte-identical to the ones #868 committed, and `scripts/check-channel-manifests.py --tag v0.4.0` passes against the same checksums

#### Scenario: The README release line follows through docs-sync

- **GIVEN** a filled tree whose README still carries the previous release
- **WHEN** `scripts/docs-sync --write` runs against the published 0.4.0 release
- **THEN** the README's version region names 0.4.0

#### Scenario: A missing asset is refused by name

- **GIVEN** a `SHA256SUMS` file without `lunate-linux-x64.tar.gz`
- **WHEN** the command runs on an otherwise valid tree
- **THEN** it fails naming `lunate-linux-x64.tar.gz`, and every manifest is byte-identical to before

#### Scenario: A manifest whose shape moved is refused by name

- **GIVEN** a winget installer manifest whose `InstallerSha256` line was renamed
- **WHEN** the command runs with complete checksums
- **THEN** it fails naming the manifest and the line it expected, and writes nothing

#### Scenario: A second run changes nothing

- **GIVEN** a tree the command already filled
- **WHEN** it runs again with the same tag and checksums
- **THEN** every manifest's bytes are unchanged

### Requirement: The published-release read tolerates a transient failure

The repository's one read of the newest published stable release — `scripts/published_release.py`, which
the channel-manifest guard (`scripts/check-channel-manifests.py`) and the README release line
(`scripts/docs-sync`) both ask — SHALL retry a transient failure within a bounded budget instead of
failing the gate on a single answer from the release host. The budget SHALL be four attempts in total,
with waits of 2 s, 4 s and 8 s between them, so a blip costs seconds and an outage still fails.

It SHALL retry only answers that say nothing about the release: transport failures (name resolution,
connection reset, timeout, truncated body) and the HTTP statuses 408, 425, 429 and every 5xx. It SHALL
NOT retry HTTP 404 or 410 — a stable tag whose release attached no assets, the answer the caller steps
back from to the previous published release — nor a `SHA256SUMS` that does not parse, nor any other 4xx:
those describe the release or the request, and a real defect SHALL stay red on its first answer.

Each retry SHALL write one line to stderr naming what failed and when the next attempt is, so a slow step
explains itself in the job log. When the budget is spent the command SHALL fail with the unchanged
`ReleaseUnavailable`, naming the URL, the number of attempts and the last error, so a red step says
whether the host stayed unreachable or the manifests drifted.

#### Scenario: A transient answer is retried before the gate decides

- **GIVEN** a release host that answers the first read with HTTP 503 and the second with the release's
  `SHA256SUMS`
- **WHEN** the newest published release is read
- **THEN** the read returns that release's checksums after the retry, writes one line naming the 503 and
  the next attempt to stderr, and the channel-manifest step passes

#### Scenario: A spent budget is the same failure as today, named

- **GIVEN** a release host that answers every read with a connection reset
- **WHEN** the newest published release is read
- **THEN** the read raises `ReleaseUnavailable` naming the URL, the four attempts and the last error, and
  the step that asked is red

#### Scenario: A missing release is not retried

- **GIVEN** a stable tag whose release attached no `SHA256SUMS` (HTTP 404)
- **WHEN** the newest published release is read
- **THEN** the tag is answered once, the read steps back to the previous published release, and no wait
  is spent retrying it

#### Scenario: A malformed checksum file is not retried

- **GIVEN** a release host that serves a `SHA256SUMS` with a line that is not a digest and an asset name
- **WHEN** the newest published release is read
- **THEN** the read fails on that first answer, naming the malformed line, and spends no wait

#### Scenario: The gate's steps share the one retried read

- **GIVEN** a tree whose channel manifests match the newest published release
- **WHEN** the platform profile's "channel manifests" step and its "generated docs regions" step run
- **THEN** both read the release through `scripts/published_release.py`, so a single transient host answer
  cannot red either step

### Requirement: Both installers and the spec name one release base

The default releases base named by this capability SHALL be the canonical repository's releases page,
`https://github.com/lunate-agent/lunate/releases`, in `install.sh`, in `install.ps1` and in this spec alike,
so a user's plain `sh install.sh` and `irm | iex` install fetches the release the project actually publishes
and the documented default cannot drift from the one the scripts carry. The gate SHALL check the three
against each other from the files, with no network access.

#### Scenario: The default is one URL in all three places

- **GIVEN** `install.sh`, `install.ps1` and this capability's spec
- **WHEN** the gate's install-contract check reads them
- **THEN** the releases base each installer falls back to without `LUNATE_INSTALL_BASE_URL`, and the base this spec names as the default, are `https://github.com/lunate-agent/lunate/releases`, and the check fails naming the file that disagrees when one of them differs

#### Scenario: The override still wins

- **GIVEN** a run with `LUNATE_INSTALL_BASE_URL` set to a local fixture
- **WHEN** either installer composes its download URLs
- **THEN** the fixture base is used instead of the canonical default, so the gate's roundtrips keep working offline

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
