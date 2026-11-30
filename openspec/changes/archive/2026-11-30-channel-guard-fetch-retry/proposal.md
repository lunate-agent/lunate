## Why

The push to `main` at `a79e5dec` (run 46502416455) was red in `platform`, in the `Platform checks` step.
The job's check run names the failing step: *"verify: the channel manifests step failed (exit 1, 1s)"*.
That step is `scripts/check-channel-manifests.py --root "$PWD"`, whose only non-deterministic work is one
download of `https://github.com/lunate-agent/lunate/releases/download/v0.8.0/SHA256SUMS` — the newest
published stable release, the definition `scripts/published_release.py` owns.

Nothing it compares had moved. `packaging/**` is byte-identical to the previous push (`912b921f`, 19:21Z,
green) and `v0.8.0` was published on 2026-11-26; the same command passes on `main` today against the same
release. So the release host answered once and the guard took that answer as final: one blip in a network
read reds the gate, files this card and asks a maintainer for a rerun that carries no new information.

## What Changes

- `scripts/published_release.fetch_sums` SHALL retry a **transient** failure within a bounded budget —
  four attempts, with waits of 2 s, 4 s and 8 s between them — and SHALL raise the same failure it raises
  today once that budget is spent, naming the URL, the attempt count and the last error.
- SHALL be retried: transport failures (name resolution, connection reset, timeout, truncated body), HTTP
  408, 425, 429 and 5xx. SHALL NOT be retried: HTTP 404 and 410 (a stable tag whose release attached no
  assets, which the caller steps back from by design), a malformed `SHA256SUMS`, and any other 4xx — a
  real defect stays red on its first answer.
- A retry SHALL write one line to stderr saying what failed and when the next attempt is, so a slow step
  explains itself in the job log.
- Both live readers of the published release — `scripts/check-channel-manifests.py` ("channel manifests")
  and `scripts/docs-sync --check` ("generated docs regions") — SHALL go through that one retried read, so
  neither step can red the gate on a single blip.
- `tests/scripts/test_published_release.py` SHALL pin the behaviour against an injected transport and an
  injected clock: a transient HTTP status followed by a good body succeeds, a transport error followed by
  a good body succeeds, 404/410 and a malformed body are answered once with no wait, and a spent budget
  fails once naming the URL, the attempt count and the last error.
- `docs/dev/distribution.md` SHALL say that the guard's read of the published release is retried within a
  bounded budget, so a red on that step means the manifests drifted or the host stayed unreachable.

No budget, job timeout, gate verdict, workflow trigger, matrix, label or milestone changes.

## Capabilities

### New Capabilities

_None._

### Modified Capabilities

- `distribution`: a new requirement that the repository's read of the newest published stable release
  tolerates a transient failure — bounded retry of exactly the transient answers, the unchanged failure
  once the budget is spent — because the channel guard and the README release line are measured against
  it. No existing requirement's wording is weakened: the guard still reads the live published release and
  a missing release is still stepped back from.

## Impact

- `scripts/published_release.py` (`fetch_sums` and the constants it reads).
- `scripts/check-channel-manifests.py` and `scripts/docs-sync` — unchanged call sites, they inherit the
  retried read.
- `tests/scripts/test_published_release.py` (the new cases, wired into the platform profile already).
- `docs/dev/distribution.md` (the guard's sentence).
- No product code, no public API, no NuGet dependency, no workflow file, no new job.

## Intent decisions

The grill-me questions, answered from the card, the specs and the code (nobody answers an unattended run):

1. **Was the red a runner flake or a repository defect?** Both readings point at one place: the failing
   step is the live release read, the compared data was unchanged since a green run 63 minutes earlier,
   and the command passes now. A single unanswered fetch is enough to red the gate, so the repository
   defect is that the read has no tolerance for the host.
2. **Should the card simply be rerun and commented, per its maintainer step?** That is evidence
   collection, not a fix, and the card asks for triage of the step; a rerun also needs credentials this
   lane does not have. Triage ends in the read tolerating one transient answer. The maintainer step stays
   unticked for the maintainer.
3. **Where does the retry belong — the guard, or the shared definition?** The shared definition, because
   `docs-sync --check` reads the same release in the same job and would otherwise keep the flake.
4. **Which answers are transient?** Transport errors, 408/425/429 and 5xx. 404/410 keeps meaning "this tag
   has no release", which is a fact the caller steps back from; a malformed body means the release is
   wrong; other 4xx means the request is wrong. None of those becomes a retry.
5. **How big is the budget?** Four attempts, 2/4/8 s waits: at most ~14 s of waiting and ~134 s with the
   existing 30 s per-attempt timeout, against a 12-minute job whose step normally takes under a second.
6. **Can the retry hide a real outage?** No: it only delays the failure, and a spent budget raises the
   unchanged `ReleaseUnavailable`, so the gate is still red — with the attempt count named.
7. **Can it hide an unpublished release?** No. Only 404/410 step back, exactly as today.
8. **Should the platform gate use an offline fixture instead?** No: the guard's point is the live published
   release; a fixture would make it a tautology. The live read stays, its flakiness is bounded.
9. **Do the tests touch the network?** No — the transport and the clock are injected, per the rule that
   tests never drive a live host.
10. **Does this need an ADR?** No: no dependency, boundary, protocol or verdict changes; it is one
    function's failure policy inside the existing distribution contract.
