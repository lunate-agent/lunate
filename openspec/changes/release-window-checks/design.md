## Context

`platform` (job `Platform checks`) runs `scripts/verify.sh --profile platform`, which is where the
two checks that read the live newest published stable release live. `Tree checks` and the always-on
`Process` → `docs-region` job run the same region check. All three compare the whole tree with a
release host answer, so the tree's own age decides the verdict.

```text
   push main / PR            ┌──────────────────────────────────────────────┐
   ────────────────          │ scripts/verify.sh --profile platform|docs    │
                             │  ├─ "channel manifests"                      │
                             │  │    └─ check-channel-manifests.py ──┐      │
                             │  └─ "generated docs regions"          │      │
                             │       └─ docs-sync --check ───────────┤      │
   Tree checks ── tree-checks.sh ─ docs-sync --check ────────────────┤      │
   Process    ── docs-region ────── docs-sync --check ────────────────┤      │
                                                                     │      │
                                   ┌─────────────────────────────────▼──┐   │
                                   │ scripts/published_release.py       │   │
                                   │  newest_published_tag(stable_tags) │   │
                                   └─────────────────┬──────────────────┘   │
                                                     │ GET SHA256SUMS       │
                                   ┌─────────────────▼──────────────────┐   │
                                   │ github.com/…/releases/download/…   │   │
                                   └────────────────────────────────────┘   │
```

The failure this change answers is not a check that lies: on `23100741` the manifests really named
`v0.9.0` while `v0.10.0` was published. The defect is that the *verdict* depends on an event of the
outside world that happened after the change's base: the release (07:56), the push's run (08:02), the
channel update (#1173, 08:20). Any tree that meets the window is red, though nothing in it moved,
and a release therefore blocks every unrelated pull request until its channel update lands.

## Goals / Non-Goals

**Goals:**

- A tree that predates a published release, and did not itself move the manifests or the README
  release line, is green — on a push, in the `Process` job and in the queue.
- A change that moves them is still held to the newest published release, with the same hash proof
  as today.
- A red step still says what it verified and against which release, so the log explains a green
  window as well as a red one.
- No job, trigger, matrix entry or step is added or removed; the same steps still fail.

**Non-Goals:**

- No change to *who* fills the manifests: the channel update stays a reviewed pull request (#1173),
  not a push from the release workflow. Moving that write to `release.yml` is a release-architecture
  decision and belongs to its own card.
- No offline fixture or vendored checksums: a tolerated tree is still verified against a real
  published release's `SHA256SUMS`, never against a copy.
- No change to `src/`, the public API or the session format.

## Decisions

**Scope the verdict by the change's base, not by time or by age.** The repository already decides
"is this tree a release?" from a diff against a base (`tree-checks.sh`'s `git diff --quiet "$base" --
CHANGELOG.md`, `check-spec-archive.py --base`, `check-scratch-paths.py --base`). A window is the same
shape of question: did *this change* move the manifests or the region? A clock-based tolerance would
be a flake of another kind (a long-lived branch or a slow runner would move the verdict), and
dropping the currency requirement altogether would stop the channel pull request from being held to
the release it fills.

**Verify the named release when the manifests did not move.** The guard keeps its hash proof in the
window: it asks the release the manifests *name* for its `SHA256SUMS` and checks the URLs, version
and digests against it. Only the "and it is the newest" clause is scoped to the change, so a wrong
digest, a renamed asset or an unpublished tag is still red on a tree that predates the release.

**Read the base's own page for the README region.** `docs-sync --check` compares the version region
at the base (`git show <base>:README.md`) with the one on disk. Equal means the change did not move
the line, so the on-disk line is the expected text and the newest release is not asked for; different
means the change writes the region, so the newest published release is required, exactly as today.
`--write` ignores `--base`: the fill always writes the newest.

**Fail closed on an unreadable base.** An unknown revision, a shallow clone or a failing `git diff`
falls back to today's strict verdict. A gate that cannot read the base must not read that as "nothing
moved".

**The nightly keeps the strict check.** `scripts/verify.sh` passes `GITHUB_BASE_SHA` or `origin/main`
on a push and a pull request, no base when `GITHUB_EVENT_NAME` is `schedule`, and no base when the
job marks the run strict with `GITHUB_BASE_STRICT=1`. A channel update that was never merged is
therefore still red within a day, which is what the nightly exists for (the same reason it keeps the
path-filtered PowerShell leg honest).

**The job supplies a base the change made.** `origin/main` is not a base on a push to `main`: the
checkout puts it at the pushed head, so `manifests_moved` would see nothing moved and a change that
moves the manifests or the region would be tolerated instead of held to the release it carries. The
`platform` job therefore exports `GITHUB_BASE_SHA` before it runs the gate -- `github.event.before`
on a push, `github.event.pull_request.base.sha` on a pull request, neither on the nightly -- so the
script's `origin/main` fallback is what a local run gets, not what CI gets. A ref's first push has no
range before it (`github.event.before` is all zeros), so the job exports `GITHUB_BASE_STRICT=1`
instead: the checks take the strict verdict rather than compare the pushed tree with `origin/main`,
which on `main` is that same head. `tests/scripts/test_verify_base.py` pins that wiring and runs
`release_base`, so the first-push verdict is proven, not just the text that marks it: a base that is
not the change's own makes every scenario in the delta look green for the wrong reason.

**Say what was verified.** A tolerated tree prints one line naming the release it was verified
against and the base it was compared with, so the job log of a green window explains itself instead
of looking like a check that did not run.

## Risks / Trade-offs

- A channel update that is never merged is no longer red on a push; the nightly and the next
  release's smoke (`smoke.yml` reads the tap and the bucket back) still catch it.
- The window's green depends on the base being the change's own base. The `platform` job supplies
  it (`GITHUB_BASE_SHA`, or `GITHUB_BASE_STRICT=1` when a ref's first push has no range before it)
  and `tests/scripts/test_verify_base.py` pins that, including the strict first-push verdict; without
  it the fallback on a push to `main` is the pushed head, which would tolerate a channel update that
  never landed. The nightly keeps one strict run per day, and the review of a channel pull request
  still proves the fill.
