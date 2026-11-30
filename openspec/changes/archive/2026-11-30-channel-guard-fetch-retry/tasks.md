## 1. The read tolerates a transient answer

- [x] 1.1 In `tests/scripts/test_published_release.py`, pin the policy against an injected transport and
      an injected clock: a 503 then a good `SHA256SUMS` succeeds with one retry and one stderr line; a
      connection error then a good body succeeds; 404/410 is answered once with no wait; a malformed body
      fails on the first answer with no wait; a spent budget raises `ReleaseUnavailable` naming the URL,
      the four attempts and the last error. Run the file and see it fail.
- [x] 1.2 In `scripts/published_release.py`, give `fetch_sums` the bounded retry — four attempts, 2/4/8 s
      waits, retrying transport failures and 408/425/429/5xx only, one stderr line per retry, the same
      `ReleaseUnavailable` (now naming the attempts) once the budget is spent — with `open_url`, `sleep`
      and the attempt count injectable and the call sites unchanged. Run the test file and see it pass.
- [x] 1.3 Prove the two live readers still behave: `python3 scripts/check-channel-manifests.py --root .`
      passes against the published release, and `python3 scripts/docs-sync --check` is up to date.

## 2. Docs and the gate

- [x] 2.1 In `docs/dev/distribution.md`, say that the guard's read of the published release is retried
      within a bounded budget, and that a red on that step therefore means the manifests drifted or the
      host stayed unreachable.
- [x] 2.2 Run the fast gate: `dotnet csharpier check .`, the platform profile's changed steps
      (`tests/scripts/test_published_release.py`, the channel-manifest guard self-test and check,
      `scripts/docs-sync --check`), `openspec validate --all --strict` and the workflow wiring tests.
- [x] 2.3 Run `openspec validate channel-guard-fetch-retry --strict`, sync the delta, and archive the
      change as the branch's last commit.

## 3. Changelog

- [x] 3.1 Write `changes/<pull request number>.md` under the release's own headings, before the archive
      commit.
