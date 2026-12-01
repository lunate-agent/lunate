## ADDED Requirements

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
