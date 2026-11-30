## Context

`platform` (job `Platform checks`) is the one job that runs the platform-independent half of the gate on
`ubuntu-latest` — a push to `main`, the nightly and a full-profile pull request. Two of its steps need a
fact only the release host has: the newest *published* stable release.

```text
                    ┌──────────────────────────────────────────────────────────┐
  platform job      │  scripts/verify.sh --profile platform                    │
  (ubuntu-latest)   │                                                          │
                    │  platform_checks                                         │
                    │   ├─ "channel manifests"                                 │
                    │   │     └─ check-channel-manifests.py ──┐                │
                    │   └─ "generated docs regions"           │                │
                    │         └─ docs-sync --check ───────────┤                │
                    └─────────────────────────────────────────┼────────────────┘
                                                              │ both call
                                              ┌───────────────▼───────────────┐
                                              │ scripts/published_release.py  │
                                              │  stable_tags()  ← git tags    │
                                              │  newest_published_tag()       │
                                              │  fetch_sums(tag)              │
                                              └───────────────┬───────────────┘
                                                              │ one GET
                                          ┌───────────────────▼───────────────────┐
                                          │ github.com/…/releases/download/…      │
                                          │ SHA256SUMS                            │
                                          └───────────────────────────────────────┘
```

`published_release.py` already owns the definition of "newest published release" for both readers, and it
already separates the three answers that matter: `ReleaseMissing` (404/410 — a tag whose release attached
no assets, which `newest_published_tag` steps back from), `ReleaseUnavailable` (the host could not be
asked — an outage must not be read as "the older release is still current") and a parse failure (the
release is wrong).

What `fetch_sums` does not do is tell those three apart from a *single* lost packet. A transport failure
and an HTTP 503 raise `ReleaseUnavailable` on the first answer, `check-channel-manifests.py` exits 1, and
the gate is red. Run 46502416455 is that: the step with the only network read in it failed in one second
against a release (`v0.8.0`, published 2026-11-26) and manifests that had not moved since the green run
63 minutes earlier.

## Goals / Non-Goals

**Goals:**

- One transient answer from the release host no longer reds the gate; the same read correctly reports a
  real outage or a drifted manifest after a bounded wait.
- Both readers inherit the policy from the one place that reads the host, so no future step can forget it.
- The behaviour is pinned without contacting the host.

**Non-Goals:**

- No offline fixture, cache or vendored checksums: the guard's value is that it reads the *live* published
  release, and a fixture would make it a tautology.
- No change to what counts as the newest published release, to the manifests, to the workflow, to the job
  timeout or to any budget.
- No retry of the git-tag read (`stable_tags`): it reads the checkout, not the host.

## Decisions

**Retry inside `fetch_sums`, not inside its two callers.** The two readers (`check-channel-manifests.py`
and `docs-sync`) run in the same job, within seconds of each other, and both go through `fetch_sums`. A
retry in the guard would leave "generated docs regions" red on the same blip, and the next reader would
need the policy copied into it. `fetch_sums` is the boundary where "the host did not answer" is decided,
so the policy belongs there.

**Four attempts with 2 s, 4 s and 8 s waits.** The step normally takes under a second and the job's
timeout is 12 minutes, so the budget is chosen for the failure it covers, not for the job: ~14 s of
waiting, and at most ~134 s including the existing 30 s per-attempt timeout — well inside the job, and
long enough to outlast the blips a shared runner's egress sees (a rate-limit window, a dropped
connection, a truncated body). An exponential wait rather than a fixed one, because the failures that
last longer are the ones a host asks us to slow down for (429).

**Retry only the answers that say nothing about the release.** Transport failures (`OSError`/`URLError`,
`http.client.HTTPException` for a truncated body), 408, 425, 429 and 5xx. `ReleaseMissing` (404/410) is
the answer `newest_published_tag` steps back from — retrying it would add ~14 s to the ordinary case of a
tag that was cut before its assets were attached. A `SHA256SUMS` that does not parse, and any other 4xx,
describe the release or the request: retrying them cannot help and would hide a defect for 14 s.

**The spent budget raises the failure that exists today.** After the last attempt the function raises
`ReleaseUnavailable` naming the URL, the attempt count and the last error. The verdict, the exception
type and the callers' handling are unchanged; only the wait in front of them is new, and the message
gains the attempts, so a red step still says whether the host stayed unreachable (that message) or the
manifests drifted (`check()`'s own errors).

**Inject the transport and the clock.** `fetch_sums(tag, attempts=…, sleep=…, open_url=…)` defaults to
`urllib.request.urlopen`, `time.sleep` and the module's constants, so the tests drive a fake response, a
fake `HTTPError` and a recording clock, in the repository's idiom that tests never call a live API. The
defaults keep both call sites unchanged.

**One stderr line per retry.** `check-channel-manifests.py` prints its decision to stdout and its failures
to stderr; a retry note belongs on stderr beside them, so a step that took 14 s says why instead of
looking slow. Nothing else about the step's output changes.

## Risks / Trade-offs

- **A real outage delays the red by ~14 s** → the step still fails, with the attempt count in the message,
  and the job has 12 minutes of headroom.
- **Three extra requests against a host that just asked us to slow down** → the budget is four attempts
  with increasing waits, not a loop, and each attempt is one small file.
- **The retry could mask a manifest drift** → it cannot: a drift is `check()`'s own error, raised after a
  successful read, and the read is not retried on a parse failure.
- **A future caller imports `fetch_sums` and expects no waiting** → the waits are bounded and named in the
  docstring; the docstring and `docs/dev/distribution.md` say what the read tolerates.

## Migration Plan

None: no stored data, no configuration, no interface. The script ships with the change; a rollback is the
revert of one function body.

## Open Questions

- None. The in-force ADRs this touches are `adr/0037-ci-gate-sized-by-event.md` (which legs run where —
  unchanged: no job, trigger or verdict moves), `adr/0005-budget-calibration.md` and its addenda (a
  budget is re-calibrated from measurement; nothing is measured here) and
  `adr/0011-repo-quality-tooling.md` (the gate's checks are pinned tools and committed scripts; this adds
  cases to one of their test files). None needs revisiting.
