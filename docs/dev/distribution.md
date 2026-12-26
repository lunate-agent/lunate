# Distribution runbook

How Lunate reaches users: what a release carries, how the one-command installers work, and the exact steps that take each channel live. The mechanics are proven by the verify gate on all three CI runners (`scripts/verify.sh` and `scripts/verify.ps1` build a fixture release, install from it and run the binary; both also pack the extension package and install it from a folder feed, verify and uninstall it); this document drives the ops part that runs once per release.

## Asset contract

| Asset | What it is |
| --- | --- |
| `lunate-osx-arm64.tar.gz` | macOS Apple Silicon single-file binary (`lunate` at the archive root) |
| `lunate-linux-x64.tar.gz` | Linux x86_64 binary |
| `lunate-win-x64.zip` | Windows x64 binary (`lunate.exe`) |
| `lunate.<version>.nupkg` | framework-dependent `dotnet tool` (package and command `lunate`); its `net11.0` asset requires the .NET 11 runtime |
| `Lunate.Extensions.Subagents.<version>.nupkg` | the reference subagents extension, installed with `lunate install Lunate.Extensions.Subagents` |
| `Lunate.Contracts.<ExtensionApi.Current>[-rc.<n>].nupkg` | the message/tool contract half (versioned with `ExtensionApi`, not the tool; an RC tag publishes the `-rc.<n>` prerelease and only the final tag publishes the stable version) |
| `Lunate.Decisions.Model.<ExtensionApi.Current>[-rc.<n>].nupkg` | the decision model and its two seams, versioned with the contract pair; the Abstractions package depends on it |
| `Lunate.Extensibility.Abstractions.<ExtensionApi.Current>.nupkg` | the stable extension contract the template installs from NuGet |
| `Lunate.Agent.<product version>.nupkg` | the embedded harness, preview — the product version while it is a prerelease (`0.2.0-rc.<n>`), `<version>-preview.<n>` on a final tag |
| `Lunate.Extensibility.Testing.<product version>.nupkg` | the test kit, preview, versioned the same way |
| `SHA256SUMS` | `<hash>  <filename>` lines covering every other asset |

- Installers: [`install.sh`](../../install.sh) (`curl | sh`, macOS arm64 + Linux x64) and [`install.ps1`](../../install.ps1) (`irm | iex`, Windows x64). Both verify SHA-256 before installing, never need `sudo`/admin, and are served from the repository (`raw.githubusercontent.com/lunate-agent/lunate/main/...`), not from the release assets. Both download from this repository's releases page (`https://github.com/lunate-agent/lunate/releases`) when `LUNATE_INSTALL_BASE_URL` is unset, and that variable overrides the base — the seam the gate's install roundtrip uses. The install-contract check (`tests/scripts/test_install_contract.py`, in the gate's `install contract` step) fails when the two installers' default base and the base the distribution spec names are not that one URL.
- Channel artifacts live in [`packaging/`](../../packaging): Homebrew formula, Scoop manifest, winget manifests. Their URLs and SHA-256 values are filled per release by [`scripts/fill-release-hashes`](../../scripts/fill-release-hashes) (step 4). The guard in [`scripts/check-channel-manifests.py`](../../scripts/check-channel-manifests.py) measures them against the newest *published* stable release — the newest stable tag whose release attached its `SHA256SUMS`, the same definition [`scripts/docs-sync`](../../scripts/docs-sync) uses for the README — so a tag whose release workflow failed before attaching assets is not current. Both read that release through [`scripts/published_release.py`](../../scripts/published_release.py), which retries an answer that says nothing about the release (a dropped connection, a timeout, HTTP 408/425/429 or 5xx) within a bounded budget of four attempts with 2/4/8 s waits; a 404/410, a malformed `SHA256SUMS` or any other 4xx is answered once and fails. The release a tree is held to is the *change's*: `--base <rev>` lets a change that did not move `packaging/**` (the guard) or the README's version region (`scripts/docs-sync --check`) keep the release its base knew, and still holds the change that moves them to the newest published release, so the minutes between a release and the channel pull request that carries it cannot red every other tree. The gate passes that base from the event it judges: the `platform` job exports it as
`GITHUB_BASE_SHA` -- the pushed range's start on a push (`github.event.before`), the base commit
on a pull request -- because on a push to `main` the fallback `origin/main` is the pushed head,
and a tree compared with itself would never be held to the release it carries. A ref's first push
has no range before it, so the job marks that run strict. Every other event, a manual dispatch of
`main` included, supplies no base there; `release_base` in `scripts/verify.sh` resolves the fallback
itself and uses none -- the strict verdict -- whenever the revision cannot be read or resolves to
the checked-out head, so the rule lives once rather than per event. A local run on a branch keeps
`origin/main`, and the nightly passes none and stays strict: between a release and the channel pull
request that fills its manifests and README line, that nightly is expected to be red on the
`channel manifests` and `generated docs regions` steps, and landing the channel pull request clears
it. A tolerated manifest set or version region is reported with the release it was verified against and the base it was compared with, so a green step says what it proved. A red on the gate's `channel manifests` step therefore means the manifests drifted from the release they are held to, or the host stayed unreachable across those attempts.
- Every package version is derived from the tag in one place, [`scripts/release-versions.sh`](../../scripts/release-versions.sh): an RC tag publishes `-rc.<n>` for every package (the contracts too), and only a final tag publishes the stable API version and the `-preview.<n>` previews. [`scripts/pack-dry-run.sh`](../../scripts/pack-dry-run.sh) proves that derivation on every pull request, and the release workflow computes the same values from the tag before it packs or pushes anything.
- The extension package is the distribution channel for extensions: the same tag that publishes the tool pushes it to nuget.org, so `lunate install <package-id>` installs the version the tag names. It is attached to the release as well, so a machine without feed access can point a `nuget.config` at the downloaded folder.
- Release asset names, the installer platform map and the `LUNATE_INSTALL_*` environment seams are pinned in the distribution spec (`openspec/specs/distribution/spec.md` after archive).

## Single-file release shape: size vs startup

The archives are published self-contained, single file and ReadyToRun, without
`EnableCompressionInSingleFile` ([ADR-0008](../../adr/0008-release-publish-flags.md));
[`scripts/verify.sh`](../../scripts/verify.sh) and the release workflow publish the same flags, so the
verify gate measures the artifact users get. Three flags decide what the asset weighs and what a
launch costs, and they were measured per component in
[spike S-9](spikes/S-9/report.md) — `osx-arm64`, version 0.5.0, .NET 11, Apple M4, startup floor as
the gate measures it (hyperfine, fastest of 20 runs, ADR-0005):

| Publish shape | Binary | `tar.gz` asset | Startup floor, `lunate --version` |
| --- | --- | --- | --- |
| Single file + ReadyToRun (shipped) | 440.6 MiB | 139.0 MB | 139–177 ms |
| Single file + ReadyToRun + compression | 137.2 MiB | 134.2 MB | 860–910 ms |
| Single file, no ReadyToRun | 136.9 MiB | 51.2 MB | 38–66 ms |
| Single file + compression, no ReadyToRun | 54.9 MiB | 51.1 MB | 92–334 ms |

What the numbers say, and what the next person to touch the publish step should keep in mind:

- **ReadyToRun is the size.** It is +318.5 MB of the binary and 2.7× the download (139.0 → 51.2 MB);
  the same delta appears on `linux-x64` (149.7 → 53.4 MB) and `win-x64` (148.5 → 53.9 MB). The Roslyn
  ring is the largest component of the payload (24.0 MB of the 150.0 MB loose publish, 16%) but it is
  not what makes the asset large.
- **Single-file compression barely touches the download**, because the archive is `gzip` already: it
  halves the binary (440.6 → 137.2 MiB) for 3.5% of the asset, and 0.1% without ReadyToRun. It is not
  the flag to reach for when the asset feels big.
- **Compression costs a factor of five at startup** (139–177 → 860–910 ms), so it stays off. ADR-0008
  also kept it off for a macOS crash under .NET 10; that crash did not reproduce in 100 starts under
  .NET 11, and the startup cost alone is enough to keep the flag out.
- **Dropping ReadyToRun is the lever for the size**, and the measurement on `osx-arm64` says it would
  also lower the startup floor. That flips an accepted ADR and needs the `linux-x64` and `win-x64`
  floors, which only the CI matrix can take, so it is a follow-up change rather than something a
  packaging measurement settles.

Re-measure before changing a flag; the commands are in the [S-9 report](spikes/S-9/report.md#reproducing-it)
and the startup number is the gate's own (`scripts/perf.sh`), so the result is comparable with the
budget it feeds.

## Pre-release checks (manual, T-33)

Before tagging, run the terminal matrix from the guide: Windows Terminal, conhost, Git Bash, macOS Terminal, one Linux terminal, and tmux over SSH. The Release workflow runs the full verify gate on ubuntu before anything is published; the branch push already ran the three-OS CI matrix.

### 0. Re-read the README, the guide and the security model against the shipped behaviour

Re-read `README.md`, `docs/dev/guide.md` and `SECURITY.md` against the state the code ships: every
command, flag and credential source those pages name must exist in the tree, and the generated docs
regions must be fresh (`scripts/docs-sync --check` is always-on in Process). The 0.2.0-rc.1 review
found pages documenting a `helper:` credential source and an `--allow-path` flag the code never
implemented (#450) — this step exists to name that class of drift before a tag.

## Release smoke

[`smoke.yml`](../../.github/workflows/smoke.yml) verifies a *published* release rather than a branch, on ubuntu, macos and windows: both installers install the tag's archive, the binary prints that version and starts, and the extension package the same tag published is installed by id from nuget.org, listed by `lunate packages`, verified, discovered by `lunate extensions` (pending trust) and uninstalled with nothing left behind.

It also installs through every channel the docs name and checks what that channel serves against the tag: Homebrew on macOS, Scoop on Windows, and winget on Windows once `wdaniel1993.lunate` is live in `microsoft/winget-pkgs`. A stable tag must match exactly — a channel a release behind fails the smoke, naming the channel and the version it actually serves. A prerelease stays on the stable channel and is reported as such, not failed.

Run it after the Release workflow finishes:

```sh
gh workflow run smoke.yml -f tag=v0.1.0
gh run list --workflow smoke.yml --limit 1
```

It is keyless by design: a session against a real model needs the maintainer's provider key, so that part of the smoke stays on a machine that has one. A tag cut before the extension package existed has no package to install; the step fails by name, which is the honest answer for that tag. A macOS smoke leg that never acquired a runner is retried by the capacity workflow; once its three retries are spent the smoke gate counts it as **not run**, passes with `not run (runner capacity)`, and records `macOS smoke not run: capacity` instead of blocking the release record.

nuget.org indexes a fresh push asynchronously, so the extension step waits for the feed before it installs: `scripts/wait-for-nuget.sh` polls the flatcontainer index, the package content and the registration resource under one ten-minute budget, installs once the version is visible everywhere, and on exhaustion fails naming the version and what each resource served — an indexing lag looks different from a tag that never pushed a package. Do not answer a red smoke by re-running it immediately; read the feed state in the step's log first.

## First-release checklist

The commands below use `0.1.0`; substitute the version from `Directory.Build.props` for later releases.

Before the first tag, run the Release workflow once via `workflow_dispatch` (dry run) to exercise the pack job and the archives; the attach job only runs on tags, so nothing is published:

```sh
gh workflow run release.yml --ref main -f version=v0.2.0
gh run list --workflow release.yml --limit 1
```

### 1. Assemble the changelog (release pull request)

Only the release pull request edits `CHANGELOG.md`. Cut it from `main` on `release/<version>` (or
title it `chore(release): <version>`), then do the whole changelog edit in one run:

```sh
python3 scripts/changelog-assemble --release <version>   # --date YYYY-MM-DD overrides today in UTC
python3 scripts/changelog-assemble --check --strict
```

`--release` folds every `changes/<pr-number>.md` under its heading in ascending pull-request order,
leaves text written before the fragments existed where it is, promotes `## [Unreleased]` to
`## [<version>] - <date>` with the generated `changelog-fragments` marker comments removed, leaves a
fresh empty `## [Unreleased]` above it, deletes the consumed fragments and sets `<Version>` in
`Directory.Build.props`. `git status` then shows exactly three kinds of change: `CHANGELOG.md`,
`Directory.Build.props` and the deleted `changes/<n>.md` files. It refuses, writing nothing and
naming the reason, when the version is not newer than the current `<Version>`, when a
`## [<version>]` section already exists, or when a fragment is invalid — so running it twice is
refused and never promotes twice. It refuses the same way when `CHANGELOG.md` itself is a shape the
assembler cannot read reliably — a `##` or `###` heading repeated within one version section, a
non-blank line outside any `###` heading in the unreleased section, or a second `## [Unreleased]` —
and prints the line that carries each one, because each of those loses or misplaces an entry. A
fragment's relative link is rewritten for the root, because a fragment is written from `changes/`; a
link that leaves the repository from there is refused, naming the fragment, the link and the path it
resolves to. A pull request runs `--check` without `--strict`, which validates its open fragments
without requiring `CHANGELOG.md` to match them. The Release workflow runs
`--check --strict --tag <tag>` on the tag, so a fragment that merged after this pull request fails
the tag by name instead of shipping unassembled notes, and so does a `CHANGELOG.md` whose first
heading below `## [Unreleased]` is not the tag's
`## [<version>] - <YYYY-MM-DD>` or a `Directory.Build.props` whose `<Version>` is not the tag's
version.

The repository verifies the lane contract at the tag instead of trusting this runbook. A pull
request on `release/<version>` or titled `chore(release): <version>` is exempt from the changelog
rule and is the only pull request that may assemble the changelog; the lane's own release and merge
execution is tracked in lunate-lane#21. The Release workflow refuses a tag whose commit is not on
`main`, and `scripts/release-contract` additionally requires that commit to be associated with a
merged release pull request before the gate runs. After the assets are attached, the workflow reads
the release back and fails unless it is published and carries `SHA256SUMS`. Verify a release against
the same contract with `git merge-base --is-ancestor <tag> origin/main`, `gh api
repos/lunate-agent/lunate/commits/<sha>/pulls`, and `gh release view <tag>`.

### 2. Tag the release

The Release workflow fails the tag when `CHANGELOG.md`'s first release heading or `<Version>` in
`Directory.Build.props` is not the tag's version, when the tagged commit is not on `main`, or when
that commit is not a merged release pull request; the release pull request must be merged first.

```sh
git switch main
git pull
git tag v0.1.0
git push origin v0.1.0
```

### 3. Verify the release assets

Wait for the Release workflow, then verify all six release assets are attached — the three archives, `SHA256SUMS`, the tool `.nupkg` and the extension `.nupkg` — and that the checksums verify.

```sh
gh release view v0.1.0
gh release download v0.1.0 --dir /tmp/lunate-release
cd /tmp/lunate-release
sha256sum -c SHA256SUMS   # macOS: shasum -a 256 -c SHA256SUMS
```

### 4. Fill the channel manifests

Run the fill command on the release's `SHA256SUMS`, then let `docs-sync` write the README line, and
commit on `main`.

```sh
scripts/fill-release-hashes v<version> --sums /tmp/lunate-release/SHA256SUMS
scripts/docs-sync --write
```

The command reads only the checksum file it is given. It rewrites the two Homebrew URLs and their
`sha256` values, the Scoop `version`, `url` and `hash`, and `PackageVersion` in all three winget
manifests plus `InstallerUrl` and the uppercase `InstallerSha256` in the installer manifest. It
refuses, naming the missing archive or the manifest whose shape moved and writing nothing, when
`SHA256SUMS` does not carry `lunate-osx-arm64.tar.gz`, `lunate-linux-x64.tar.gz` or
`lunate-win-x64.zip`, or when a manifest no longer carries the lines it edits; a second run is a
no-op. `scripts/check-channel-manifests.py` then measures the result against the same release.

```sh
git add packaging README.md
git commit -m "chore: fill <version> release hashes"
git push
```

### 5. Homebrew tap

The tap repo `lunate-agent/homebrew-tap` hosts a copy of the formula (recreate it if it does not exist yet).

```sh
gh repo create lunate-agent/homebrew-tap --public --description "Homebrew tap for Lunate"
gh repo clone lunate-agent/homebrew-tap /tmp/homebrew-tap
mkdir -p /tmp/homebrew-tap/Formula
cp packaging/homebrew/lunate.rb /tmp/homebrew-tap/Formula/lunate.rb
cd /tmp/homebrew-tap
git add Formula/lunate.rb
git commit -m "lunate 0.1.0"
git push
brew tap lunate-agent/tap
brew audit --formula lunate-agent/tap/lunate
brew install lunate-agent/tap/lunate
lunate --version
```

### 6. Scoop bucket

The bucket repo `lunate-agent/scoop-bucket` hosts a copy of the manifest; `checkver`/`autoupdate` then track future releases automatically.

```sh
gh repo create lunate-agent/scoop-bucket --public --description "Scoop bucket for Lunate"
gh repo clone lunate-agent/scoop-bucket /tmp/scoop-bucket
mkdir -p /tmp/scoop-bucket/bucket
cp packaging/scoop/lunate.json /tmp/scoop-bucket/bucket/lunate.json
cd /tmp/scoop-bucket
git add bucket/lunate.json
git commit -m "Add lunate 0.1.0"
git push
scoop bucket add lunate https://github.com/lunate-agent/scoop-bucket
scoop install lunate
```

### 7. winget

Check the identifier is free (pre-release name check; also look under `manifests/w/wdaniel1993/` in `microsoft/winget-pkgs`), then submit with WingetCreate, which validates and opens the PR.

```powershell
winget search wdaniel1993.lunate
winget install Microsoft.WingetCreate
wingetcreate new https://github.com/lunate-agent/lunate/releases/download/v0.1.0/lunate-win-x64.zip
wingetcreate submit --token <github-token>
```

The `packaging/winget/` manifests are the reference for the answers (`Identifier: wdaniel1993.lunate`, portable nested `lunate.exe` with command alias `lunate`). `winget validate packaging\winget` checks them locally.

### 8. NuGet

Publishing is passwordless. A Trusted Publishing policy on nuget.org names
`lunate-agent/lunate`, the `release.yml` workflow and the `production` environment; the
`pack` job asks GitHub for an OIDC token, trades it for a key valid for minutes, and pushes
both packages — the `lunate` tool and `Lunate.Extensions.Subagents`. There is no API key in the
repository and nothing to rotate. Both packages carry a licence, the readme at their root and a
repository link: [`scripts/check-package-metadata.sh`](../../scripts/check-package-metadata.sh)
opens the packed `.nupkg` and fails the verify gate, and the pack job before the push, when either
package loses one — the 0.1.0 pages rendered with no licence and no introduction because nothing
checked it. The Windows gate reads the archive itself, with `[System.IO.Compression.ZipFile]`
([`scripts/package-metadata.ps1`](../../scripts/package-metadata.ps1)), and hands the script the
unpacked package: Git Bash ships no `unzip`, and a check that asks for one reports missing tooling
as missing metadata (#1143). The tag
does it, so the only manual step is proving the result:

```sh
dotnet tool install --global lunate --version 0.1.0   # requires the .NET 11 runtime
lunate --version
lunate install Lunate.Extensions.Subagents@0.1.0 --dry-run
```

The `--dry-run` prints the identical identity the install would write — canonical id, exact
version, source and the nupkg's SHA-512 — without touching the store, so it proves the feed
serves the version the tag published without leaving an extension behind in the operator's
home. The full install is `smoke.yml`'s job (see *Release smoke* above), which runs it in a
throwaway state root on all three operating systems.

If the policy's repository, workflow file or environment ever stops matching the job, the
login step fails before anything is pushed — fix the policy on nuget.org rather than
reaching for an API key. A failed release is retried by re-running the *tag* run, which
carries the `push` event the publishing steps require:

```sh
gh run list --workflow release.yml --limit 5
gh run rerun <run-id>
```

`--skip-duplicate` makes the retry safe: a package version that already landed is a no-op,
and a version number is never reused for different bytes.

## Later releases

Every release after the first runs through the lane (`lane.py release`, lunate-lane#21) as a train:
**weekly** from the lane's cron (`lane.py release --train`: the milestone the lane works, when at least one
changelog fragment has merged since the last tag), or **on the maintainer's word** (`lane.py release <version>`).
Whatever has merged since the last tag ships. Open cards never hold a release: they move to the next milestone at
the cut. The one human step is approving the release pull request. The lane's steps, in order, with the step of
this runbook each one performs:

1. **preflight**: `main`'s `ci-ok` is green, the version is newer than `<Version>` in `Directory.Build.props`,
   `scripts/changelog-assemble` has `--release`, and every script the release runs passes a `--help` self-test
   under `python3 -I` in the lane's sandbox.
2. **pr**: `release/<version>`, titled `chore(release): <version>`, opened by `lunate-worker`, ready and not
   armed. This is step 1 (`changelog-assemble --release <version>`, then `--check`).
3. **merge**: the maintainer runs the *Pre-release checks*, reads the changelog as it ships in the pull request
   body, and approves the release pull request at its head. The lane then enqueues it.
4. **tag**: `v<version>` on the merged commit, as `lunate-worker`. This is step 2; the Release workflow publishes it.
5. **forward**: the cut. Every open issue and pull request of the released milestone moves to the next minor
   milestone, created if missing, and the lane works that milestone from here on. A card in rework moves with its
   pull request.
6. **published**: the tag's Release workflow succeeded, and the release reads back published with its six assets
   and `SHA256SUMS`. This is step 3.
7. **channels**: `chore/<version>-channels`, filled by `scripts/fill-release-hashes` and `scripts/docs-sync` in
   the sandbox. This is step 4. The reviewer identity approves it once it is green and touches only the channel
   manifests and the README, and the lane enqueues it. When `main` already carries them, there is nothing to do.
8. **mirror**: `main`'s formula and Scoop manifest are copied to `lunate-agent/homebrew-tap` and
   `lunate-agent/scoop-bucket` as `lunate-worker`. This is the copy in steps 5 and 6; creating those repositories
   was first-release only.
9. **smoke**: `smoke.yml` on the tag, dispatched once and waited for (see *Release smoke*).
10. **close**: anything opened in the released milestone since the cut moves forward too. Then the milestone is
    closed and reads back with no open item, so its counts are what shipped.

Still manual: a winget submission (`wingetcreate update wdaniel1993.lunate --version <v> --urls <zip-url>`). NuGet
needs nothing: the tag pushes both `.nupkg` files (step 8), and the smoke installs them.
