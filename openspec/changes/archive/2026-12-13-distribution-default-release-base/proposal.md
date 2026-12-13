## Why

The distribution spec names a release base the installers do not use: `openspec/specs/distribution/spec.md`
calls `https://github.com/wdaniel1993/lunate/releases` the default for `install.sh`, while `install.sh:99`
and `install.ps1:56-59` download from `https://github.com/lunate-agent/lunate/releases` when
`LUNATE_INSTALL_BASE_URL` is unset — the path every plain `sh install.sh` and `irm | iex` call takes. Spec
and code disagree about what a user's install fetches, and nothing in the gate compares them: the install
roundtrip supplies `LUNATE_INSTALL_BASE_URL` as a local fixture, so it proves the seam and never the
default (#1165).

The canonical repository is `lunate-agent/lunate`. `#733` moved the project, the tap and the bucket to the
`lunate-agent` organisation and repointed every live reference — the installers, the channel manifests,
`scripts/published_release.py`, `scripts/docs-sync`, the README and `smoke.yml` — and left this spec alone on
purpose, because a spec is amended by a change and never by hand. So the installers are right and the
requirement's default is stale.

## What Changes

- The distribution requirement **Install script (sh)** SHALL name
  `https://github.com/lunate-agent/lunate/releases` as the default releases base — the canonical repository,
  the one `origin`, the channel manifests and the published-release read all name — and SHALL say that the
  script composes `latest/download/<asset>` or `download/<tag>/<asset>` from it when
  `LUNATE_INSTALL_BASE_URL` is not set.
- The requirement **Install script (PowerShell)** SHALL name that same default base for `install.ps1`
  instead of leaving it implied by "same seams as `install.sh`", so both installers state one release base.
- Both requirements SHALL carry a scenario that a run with no override downloads from that base, so the
  checked-in default is a requirement and not a comment.
- `tests/scripts/test_install_contract.py` SHALL assert the contract from the files: the default releases
  base in `install.sh`, in `install.ps1` and in the living spec are one and the same canonical URL, both
  scripts compose `latest/download` and `download/<tag>` from it, and both still honour the
  `LUNATE_INSTALL_BASE_URL` override.
- `scripts/verify.sh` SHALL run that test in the platform profile, beside the packaging-file check, because
  the full-profile install roundtrip sets the base to a fixture and therefore cannot see the default.

No change to either installer's bytes, no change to the winget `PackageIdentifier` `wdaniel1993.lunate`
(a published id cannot change, `#733`), no release asset, workflow, job or dependency.

## Capabilities

### New Capabilities

_None._

### Modified Capabilities

- `distribution`: the **Install script (sh)** and **Install script (PowerShell)** requirements name one
  canonical default releases base (`https://github.com/lunate-agent/lunate/releases`), each with a
  no-override scenario, so the documented default is the one a user's install uses.

## Impact

- `openspec/specs/distribution/spec.md` — through this change's delta and `openspec archive`, never by hand.
- `install.sh` and `install.ps1` — unchanged; the diff proves the default they already carry is the one the
  requirement now names.
- `tests/scripts/test_install_contract.py` (new, Python 3 standard library only, no build, no network).
- `scripts/verify.sh` (one line in the platform profile's packaging step).
- No product code, no public API, no NuGet dependency.
