## Context

`scripts/perf.sh` measures one binary: 3 warmups and 20 hyperfine runs, the floor (fastest run) as the gate
statistic, one retry on a miss, and `BUDGET_MS` — 300 ms on `perf (macos-latest)`, 250/350 on the Ubuntu and
Windows verify legs, 150 ms locally. ADR 0005 calibrated those budgets and its 2026-10-25 addendum moved the
statistic from the median to the floor because a shared runner inflates the middle of a distribution without
touching its fastest sample.

A runner that is slow for the length of the job is not that shape. Both attempts of the noise policy share one
runner, so the floor itself moves: the same head that floors at 136–139 ms in a local `osx-arm64` publish read
346–467 ms with a 300 ms budget on three `main` pushes in eight days (#1037, #1039, #1069), each triaged as the
machine and rerun. The absolute budget cannot separate "this build got slower" from "this runner was busy",
because it is one number compared against a constant taken from a different machine's quiet state. ADR 0005's
addendum already named the fallback this change adopts: "publish a baseline binary in the same job and compare
the two floors", rejected then because it doubled the publish cost on every leg, which the dedicated perf job
already pays once.

Constraints: the perf leg runs only on a push to `main` and the nightly (ADR-0037); it runs nothing beside the
measurement; the verify legs keep their absolute budgets on their own machines; `scripts/verify.ps1` carries an
inline twin of the *single-binary* measurement that this change does not touch.

## Goals / Non-Goals

**Goals:**
- Judge startup by what the head costs relative to its predecessor, on the runner that happens to run the job.
- Make the numbers — head and release floors and medians, the ratio, the margin — readable from the run alone.
- Keep the absolute budget as a reported number, and keep the verify legs' existing behaviour.
- Make the comparison and its report covered by tests that need neither a published binary nor hyperfine.

**Non-Goals:**
- Changing the release build shape (ADR-0008) or the local/verify budgets (ADR 0005).
- Comparing Linux or Windows legs to a release binary; only macOS had the bimodal runner and only the dedicated
  perf leg is the costly-to-measure, quiet one.
- Auto-tuning the margin; it starts at 25 % and the maintainer revisits it from observed pairs.
- Replacing the `--version` subject of the measurement or the floor statistic.

## Decisions

**The reference is the newest published stable release, fetched by its own asset.** `scripts/published_release.py`
already defines that release (the newest stable tag whose `SHA256SUMS` resolves) for `scripts/docs-sync` and the
channel manifests, so the perf job asks it rather than GitHub's `/releases/latest`. `install.sh --prefix` then
downloads `lunate-osx-arm64.tar.gz` for that version into `artifacts/release/`, verifying it against the release's
`SHA256SUMS`: the same asset a user installs, in the release build shape, from the repository's own tested path.
Alternative: `gh release download` — a second, untested copy of asset naming and checksum handling.

**Both binaries are measured in one job, alternating order: release, head, head, release.** Each measurement is
one `hyperfine` invocation with 3 warmups and 20 runs — the existing method. Each binary's floor is the fastest
of its two measurements and its median the lower of the two. The second half reverses the first, so a machine
that drifts linearly over the four measurements moves both binaries by the same amount; the pairing, not the
retry, is what removes the machine. Alternative: release first, head second — one pass leaves the head always
later and a warming machine reads as a head regression or (head first) hides one.

**The gate is exact integer arithmetic, not the displayed percentage.**
`head_floor * 100 > release_floor * (100 + margin)` in `awk`; the printed ratio is rounded for the reader only.
`PERF_MARGIN_PCT` defaults to 25. A release floor of 0 ms is refused as unreadable rather than divided by.

**No retry in comparison mode.** ADR 0005's noise policy separates a burst from a sustained slowdown in a single
measurement on one machine; here both measurements share the machine and the pair itself is the signal, so a
second pair would only add three minutes to a red. The single-binary path (verify legs) keeps its retry.

**A missing or unreadable reference fails the step.** Falling back to the absolute budget would restore the gate
this change replaces, silently. The step fails closed and names what could not be read (the download, the
`--version` preflight, the hyperfine JSON), so the red is triaged as a fetch/measurement problem.

**The absolute budget is reported, never enforced.** On the comparison path `perf.sh` writes one notice
annotation and one job-summary line per run — head floor and median, release floor and median, ratio, margin,
budget — and a failure adds an error annotation carrying both floors, both medians, the ratio and the margin.
`BUDGET_MS` keeps its matrix value.

**`perf.sh` keeps one measurement path.** The comparison is the existing function called four times plus a
compare step; `verify.sh` and `scripts/verify.ps1` keep calling it with one binary and no reference, so the
absolute gates are untouched. The optional reference is the second positional argument (or `PERF_REFERENCE`).

```mermaid
sequenceDiagram
    participant Job as perf (macos-latest)
    participant Relay as published_release.py + install.sh
    participant HF as hyperfine
    Job->>Relay: newest published release for osx-arm64
    Relay-->>Job: artifacts/release/lunate (checksum verified)
    Job->>Job: dotnet publish head -> artifacts/publish/osx-arm64/lunate
    Job->>HF: perf.sh --reference: 3 warmups, 20 runs (release)
    Job->>HF: head
    Job->>HF: head
    Job->>HF: release
    HF-->>Job: four floors and medians
    Job->>Job: compare floors against PERF_MARGIN_PCT
    Job-->>Job: notice + summary (budget information only)
    Job-->>Job: error + failure only when head > release * (1 + margin)
```

## Risks / Trade-offs

- **The release binary can be older than the last .NET SDK bump**, so the pair mixes a framework update with the
  tree. Both are self-contained single-file ReadyToRun publishes, and a runtime regression is a startup
  regression the gate should surface; the S-3/S-9 measurements put the same code shape at 136–177 ms across
  SDKs. Mitigation: the summary prints both floors, so a pair with an outsized release number is visible.
- **A regression that lands together with a release that carries the same slowdown** cancels (both sides slow).
  Mitigation: the absolute budget stays in the report, and the nightly's history is the place a slow drift shows.
- **The fetch adds a network dependency to a gate.** Mitigation: fail closed with a named annotation; a rerun
  is the remedy, and the asset is the same one the installer resolves.
- **25 % is a starting value, not a calibrated one.** Mitigation: the card's maintainer step revisits it from the
  first weeks of real pairs; the ratio is printed on every run, so the spread is recorded before the change.
- **Four measurements instead of one** cost roughly ten seconds of hyperfine wall clock on a job that already
  spends minutes publishing. Accepted.

## Migration Plan

One pull request: `perf.sh` gains the comparison path, the perf job fetches the release and passes it, the tests
and `CONTRIBUTING.md` follow. The first push to `main` after the merge is the first real pair; the summary
carries it. Rollback is the reverse: drop the reference argument from the job, and `perf.sh`'s single-binary path
is exactly what it was.

## Open Questions

None for implementation. The margin's value is deliberate: 25 % now, revisited from observed pairs (the card's
maintainer step).
