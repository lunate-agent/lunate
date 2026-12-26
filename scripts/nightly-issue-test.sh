#!/usr/bin/env bash
# Self-test for scripts/nightly-issue.sh, run through `nightly-issue.sh --self-test`.
#
# `gh` is stubbed on PATH, so the production script runs unchanged and the assertions read what it
# called: a red nightly job and a red push job each file a card naming the leg and the run, the card
# takes the lowest open version milestone in both the bare and the `--paginate --slurp` response shape
# (numerically, never `backlog`) and is filed without one when none is open, the area label follows the
# failing test's project (`area/tui` for the theme-file failure that lived in the coding test project,
# `area/core` for a coding test with no TUI in its source, none for a job that does not decide it, and
# none when any failing test is outside the classified projects), an open card is commented on instead
# of duplicated, a job no runner ever acquired files nothing and is named with the run link, and a
# green run calls nothing at all.
#
# The capacity cases (#923) cover the red the gate cannot report: a run whose red jobs were cancelled
# before a single step started, because GitHub never acquired a hosted runner for them. A leg that never
# started is never filed and never commented on -- the remedy is a rerun (#922) -- so the attempts below
# the three-retry capacity budget name the abandoned legs in the run summary and defer to the retry
# (`.github/workflows/ci-capacity-retry.yml`, two hours apart), and the attempt the budget does not cover
# says the rerun is the remedy and exits clean. The aggregate `ci-ok` and this reporter are derived
# results and are never named as abandoned legs.
#
# The flake cases (#1072) cover the other half: a red job that ran is rerun once before anything is
# filed. Attempt one files no card, names the red jobs in the summary and defers to
# `.github/workflows/ci-flake-retry.yml`; at the rerun a leg that is still red files one card whose body
# names both attempts, and a leg the rerun cleared files no card and comments on the open card for it
# when one exists. The two attempts are told apart by `run_attempt`, and a document without one is read
# as a single attempt.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPORTER="${SCRIPT_DIR}/nightly-issue.sh"

CASES=0
FAILURES=0

tmp="$(mktemp -d "${TMPDIR:-/tmp}/nightly-issue-test.XXXXXX")"
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/bin" "$tmp/logs"

cat >"$tmp/bin/gh" <<'GH'
#!/usr/bin/env bash
set -euo pipefail
printf '%s\n' "$*" >>"${FAKE_GH_LOG}"
case "$1" in
    api)
        last=""
        for arg in "$@"; do last="$arg"; done
        case "$last" in
            */milestones*)
                if [ -n "${FAKE_GH_MILESTONES:-}" ]; then
                    cat "$FAKE_GH_MILESTONES"
                fi
                ;;
            */actions/jobs/*/logs)
                id="${last#*/actions/jobs/}"
                id="${id%/logs}"
                if [ -f "${FAKE_GH_LOGS}/${id}.log" ]; then
                    cat "${FAKE_GH_LOGS}/${id}.log"
                else
                    echo "gh: no log for job ${id}" >&2
                    exit 1
                fi
                ;;
            *)
                echo "unexpected gh api call: $*" >&2
                exit 99
                ;;
        esac
        ;;
    label)
        case "${2:-}" in
            list) cat "${FAKE_GH_LABELS}" ;;
            *)
                echo "unexpected gh call: $*" >&2
                exit 99
                ;;
        esac
        ;;
    issue)
        case "${2:-}" in
            list)
                if [ -n "${FAKE_GH_EXISTING:-}" ]; then
                    printf '%s\n' "${FAKE_GH_EXISTING}"
                fi
                ;;
            create | comment) ;;
            *)
                echo "unexpected gh call: $*" >&2
                exit 99
                ;;
        esac
        ;;
    *)
        echo "unexpected gh call: $*" >&2
        exit 99
        ;;
esac
GH
chmod +x "$tmp/bin/gh"

# The open milestones: `0.5.0` is the lowest version, `1.0.0` the highest, and `backlog` never
# matches. A release closes `0.5.0`, which is what the numeric fixture below stands in for.
cat >"$tmp/milestones.json" <<'JSON'
[{"title":"1.0.0"},{"title":"backlog"},{"title":"0.6.0"},{"title":"0.5.0"}]
JSON
cat >"$tmp/milestones-numeric.json" <<'JSON'
[{"title":"0.10.0"},{"title":"0.9.0"}]
JSON
# `gh api --paginate --slurp` answers the milestones list endpoint with one array per page, so the
# production document is a list of lists. `0.9.0` is below `0.10.0` and `1.0.0`; `backlog` never matches.
cat >"$tmp/milestones-slurp.json" <<'JSON'
[[{"title":"1.0.0"},{"title":"0.10.0"}],[{"title":"backlog"},{"title":"0.9.0"}]]
JSON
cat >"$tmp/milestones-backlog.json" <<'JSON'
[{"title":"backlog"}]
JSON

# The repository's label set, and a repository whose area labels have not been created yet.
printf 'kind/bug\narea/tui\narea/core\n' >"$tmp/labels.txt"
printf 'kind/bug\n' >"$tmp/labels-no-area.txt"

# The logs of the red jobs the cases reuse. The theme-file failure is the one #888 filed by hand: it
# lives in `Lunate.Coding.Tests` and its test names `Lunate.Tui.LiveAreaRenderer`, so it is `area/tui`.
cat >"$tmp/logs/27.log" <<'LOG'
  failed Lunate.Coding.Tests.InteractiveSessionThemeFileTests.An_unknown_token_warns_and_the_built_in_theme_stands (12s)
  total: 1, failed: 1
LOG
cat >"$tmp/logs/28.log" <<'LOG'
  failed Lunate.Coding.Tests.CanonicalJsonTests.A_canonical_form_is_stable (3ms)
LOG
cat >"$tmp/logs/29.log" <<'LOG'
  error: the build failed before any test ran
LOG
cat >"$tmp/logs/30.log" <<'LOG'
  failed Lunate.Agent.Tests.FakeFailure.Case (1ms)
LOG
cat >"$tmp/logs/31.log" <<'LOG'
  failed Lunate.Coding.Tests.CanonicalJsonTests.A_canonical_form_is_stable (3ms)
  failed Lunate.Coding.Tests.InteractiveSessionThemeFileTests.An_unknown_token_warns_and_the_built_in_theme_stands (12s)
LOG
cat >"$tmp/logs/32.log" <<'LOG'
  failed Lunate.Coding.Tests.CanonicalJsonTests.A_canonical_form_is_stable (3ms)
  failed Lunate.Agent.Tests.FakeFailure.Case (1ms)
LOG
cat >"$tmp/logs/33.log" <<'LOG'
  failed Lunate.Agent.Tests.Truncation.Test1 (1ms)
  failed Lunate.Agent.Tests.Truncation.Test2 (1ms)
  failed Lunate.Agent.Tests.Truncation.Test3 (1ms)
  failed Lunate.Agent.Tests.Truncation.Test4 (1ms)
  failed Lunate.Agent.Tests.Truncation.Test5 (1ms)
  failed Lunate.Agent.Tests.Truncation.Test6 (1ms)
  failed Lunate.Agent.Tests.Truncation.Test7 (1ms)
LOG
# A job on GitHub Actions logs the runner's colored output -- `GITHUB_ACTIONS=true` colors a redirected
# stream too -- so `failed` arrives wrapped in SGR sequences. The card for `verify (macos-latest, 2/2)` of
# run 44722124911 carried neither a test nor an area label because this reader matched only the plain
# line; the reader strips the escapes the way the gate's own readers do (#954).
printf '\033[31mfailed\033[m Lunate.Tui.Tests.UnixRawModeTests.Enter_restores_a_pty_slave \033[90m(8ms)\033[m\n' \
    >"$tmp/logs/34.log"
printf '\033[31m  posix_openpt failed\n' >>"$tmp/logs/34.log"

CASE_EVENT="schedule"
CASE_MILESTONES="$tmp/milestones.json"
CASE_LOGS="$tmp/logs"
CASE_LABELS="$tmp/labels.txt"

_defaults() {
    CASE_EVENT="schedule"
    CASE_MILESTONES="$tmp/milestones.json"
    CASE_LOGS="$tmp/logs"
    CASE_LABELS="$tmp/labels.txt"
    # The reporter files only after the rerun, so the filing cases run at the second attempt; a case
    # that exercises the deferral or the capacity path sets it back to 1.
    CASE_ATTEMPT=2
}

_run() {
    local name="$1" expected_exit="$2" jobs="$3" existing="${4:-}"
    printf '%s\n' "$jobs" >"$tmp/jobs.json"
    : >"$tmp/gh.log"
    : >"$tmp/err.log"
    : >"$tmp/summary.md"
    local status=0
    PATH="$tmp/bin:${PATH}" \
        FAKE_GH_LOG="$tmp/gh.log" \
        FAKE_GH_EXISTING="$existing" \
        FAKE_GH_MILESTONES="$CASE_MILESTONES" \
        FAKE_GH_LOGS="$CASE_LOGS" \
        FAKE_GH_LABELS="$CASE_LABELS" \
        GITHUB_STEP_SUMMARY="$tmp/summary.md" \
        bash "$REPORTER" --jobs-json "$tmp/jobs.json" --repo lunate-agent/lunate \
            --run-url https://example.test/runs/1 --commit abc123 --event "$CASE_EVENT" \
            --attempt "${CASE_ATTEMPT:-2}" \
            >/dev/null 2>"$tmp/err.log" || status=$?
    CASES=$((CASES + 1))
    if [ "$status" -ne "$expected_exit" ]; then
        echo "self-test: FAIL: ${name}: expected exit ${expected_exit}, got ${status}" >&2
        sed 's/^/    /' "$tmp/err.log" >&2
        FAILURES=$((FAILURES + 1))
    fi
}

_expect_gh() {
    local name="$1" pattern="$2"
    CASES=$((CASES + 1))
    if ! grep -Fq -- "$pattern" "$tmp/gh.log"; then
        echo "self-test: FAIL: ${name}: gh was not called with '${pattern}'" >&2
        sed 's/^/    /' "$tmp/gh.log" >&2
        FAILURES=$((FAILURES + 1))
    fi
}

_expect_no_gh() {
    local name="$1" pattern="$2"
    CASES=$((CASES + 1))
    if grep -Fq -- "$pattern" "$tmp/gh.log"; then
        echo "self-test: FAIL: ${name}: gh was called with '${pattern}'" >&2
        sed 's/^/    /' "$tmp/gh.log" >&2
        FAILURES=$((FAILURES + 1))
    fi
}

_expect_gh_count() {
    local name="$1" pattern="$2" expected="$3"
    local count
    count="$(grep -Fc -- "$pattern" "$tmp/gh.log" || true)"
    CASES=$((CASES + 1))
    if [ "$count" -ne "$expected" ]; then
        echo "self-test: FAIL: ${name}: expected ${expected} '"'"'${pattern}'"'"' call(s), got ${count}" >&2
        sed 's/^/    /' "$tmp/gh.log" >&2
        FAILURES=$((FAILURES + 1))
    fi
}

_expect_stderr() {
    local name="$1" pattern="$2"
    CASES=$((CASES + 1))
    if ! grep -Fq -- "$pattern" "$tmp/err.log"; then
        echo "self-test: FAIL: ${name}: stderr does not say '${pattern}'" >&2
        sed 's/^/    /' "$tmp/err.log" >&2
        FAILURES=$((FAILURES + 1))
    fi
}

_expect_no_stderr() {
    local name="$1" pattern="$2"
    CASES=$((CASES + 1))
    if grep -Fq -- "$pattern" "$tmp/err.log"; then
        echo "self-test: FAIL: ${name}: stderr unexpectedly says '${pattern}'" >&2
        sed 's/^/    /' "$tmp/err.log" >&2
        FAILURES=$((FAILURES + 1))
    fi
}

# A card's acceptance prose names only what its worker can carry out (#1071): `Triage the failing step.`
# is the worker's, and the flake instruction — rerun the run and comment what you saw — is a person's, so
# it lives under its own `## Maintainer steps` heading after that prose and never inside it. A card that
# ends its prose on the instruction parked #1069 and #1064 on a sentence no sandboxed worker can meet.
# The instruction is person-only wherever it appears above the heading, so an instruction line there fails
# even when the same instruction also appears under the heading.
_expect_maintainer_steps() {
    local name="$1"
    CASES=$((CASES + 1))
    if ! awk '
        index($0, "Triage the failing step.") && !/If it is a runner flake/ { triage = NR }
        $0 == "## Maintainer steps" { heading = NR }
        index($0, "If it is a runner flake, rerun the run and comment what you saw instead of opening a second card.") {
            if (!heading) before = NR
            instruction = NR
        }
        END { exit !(triage && heading && instruction && !before && triage < heading && heading < instruction) }
    ' "$tmp/gh.log"; then
        echo "self-test: FAIL: ${name}: the card does not put the flake instruction under '## Maintainer steps' after the triage paragraph, and out of it" >&2
        sed 's/^/    /' "$tmp/gh.log" >&2
        FAILURES=$((FAILURES + 1))
    fi
}

_expect_summary() {
    local name="$1" pattern="$2"
    CASES=$((CASES + 1))
    if ! grep -Fq -- "$pattern" "$tmp/summary.md"; then
        echo "self-test: FAIL: ${name}: the job summary does not say '${pattern}'" >&2
        sed 's/^/    /' "$tmp/summary.md" >&2
        FAILURES=$((FAILURES + 1))
    fi
}

_expect_no_summary() {
    local name="$1" pattern="$2"
    CASES=$((CASES + 1))
    if grep -Fq -- "$pattern" "$tmp/summary.md"; then
        echo "self-test: FAIL: ${name}: the job summary says '${pattern}'" >&2
        sed 's/^/    /' "$tmp/summary.md" >&2
        FAILURES=$((FAILURES + 1))
    fi
}

_defaults
_run "a red nightly job creates one card" 0 \
    '{"jobs":[{"id":11,"name":"verify (windows-latest, 2/4)","conclusion":"failure"},{"id":12,"name":"plan","conclusion":"success"},{"id":13,"name":"perf (macos-latest)","conclusion":"skipped"}]}'
_expect_gh "the card names the failing job" "CI failed: verify (windows-latest, 2/4)"
_expect_gh "the card carries the run link" "https://example.test/runs/1"
_expect_gh "the card names the nightly" "The nightly \`ci.yml\` run failed"
_expect_gh "the card is a kind/bug" "--label kind/bug"
_expect_gh "the card takes the lowest open version milestone" "--milestone 0.5.0"
_expect_no_gh "a job without a failing test names no area" "--label area/"
_expect_no_gh "the green jobs are not named" "plan"

_defaults
CASE_EVENT="push"
_run "a red push job creates one card" 0 \
    '{"jobs":[{"id":27,"name":"verify (macos-latest, 1/2)","conclusion":"failure"},{"id":12,"name":"plan","conclusion":"success"}]}'
_expect_gh "the push card names the failing leg" "CI failed: verify (macos-latest, 1/2)"
_expect_gh "the push card carries the run link" "https://example.test/runs/1"
_expect_gh "the push card names the event" "The push to main \`ci.yml\` run failed"
_expect_gh "the push card takes the milestone" "--milestone 0.5.0"
_expect_gh "the theme-file failure is area/tui" "--label area/tui"

# A card has to say what to triage. Run 44052312654's `verify (macos-latest, 2/2)` card named neither the
# step that failed nor a test, so a session began with an API round trip through the run's jobs before it
# could look at anything. Both facts are in documents the reporter already holds: the step is in the jobs
# document, and the failing tests are in the log it downloads for the area label.
_defaults
CASE_EVENT="push"
_run "a card names the failing step and the failing tests" 0 \
    '{"jobs":[{"id":27,"name":"verify (macos-latest, 2/2)","conclusion":"failure","runner_id":1000009875,"steps":[{"name":"Checkout","conclusion":"success"},{"name":"Verify (bash)","conclusion":"failure"},{"name":"Upload shard timing","conclusion":"success"}]}]}'
_expect_gh "the card names the step that failed" 'The failing step is **`Verify (bash)`**.'
_expect_gh "the card names the test the log names" '`Lunate.Coding.Tests.InteractiveSessionThemeFileTests.An_unknown_token_warns_and_the_built_in_theme_stands`'
_expect_no_gh "a step that succeeded is not named" 'The failing step is **`Checkout`**'
_expect_maintainer_steps "the card's person-only instruction is a maintainer step"

# The reporter writes what it read and never a guess: a document without a failed step and a log without a
# failing test (a build or a format leg) file the card with the paragraph it has always carried.
_defaults
_run "a card without a failed step or a failing test writes neither line" 0 \
    '{"jobs":[{"id":29,"name":"verify (ubuntu-latest, 4/4)","conclusion":"failure"}]}'
_expect_gh "the card is still filed" "CI failed: verify (ubuntu-latest, 4/4)"
_expect_no_gh "no step was read, so no step is named" "The failing step is"
_expect_no_gh "no failing test was read, so none is named" "The log names"

# A red leg that fails many tests still files a readable card: five names, and how many the log names.
_defaults
_run "the card caps the test list and says how many the log names" 0 \
    '{"jobs":[{"id":33,"name":"verify (ubuntu-latest, 1/4)","conclusion":"failure","steps":[{"name":"Verify (bash)","conclusion":"failure"}]}]}'
_expect_gh "the card names the fifth test" '`Lunate.Agent.Tests.Truncation.Test5`'
_expect_no_gh "the sixth test is not named" 'Test6'
_expect_gh "the card says how many the log names" 'The log names these failing tests: `Lunate.Agent.Tests.Truncation.Test1`, `Lunate.Agent.Tests.Truncation.Test2`, `Lunate.Agent.Tests.Truncation.Test3`, `Lunate.Agent.Tests.Truncation.Test4`, `Lunate.Agent.Tests.Truncation.Test5` (7 in all).'

# The runner colors its output on GitHub Actions, and a card that did not strip the escapes named neither
# the test nor its area (#954).
_defaults
CASE_EVENT="push"
_run "the card names a failing test the log colors" 0 \
    '{"jobs":[{"id":34,"name":"verify (macos-latest, 2/2)","conclusion":"failure"}]}'
_expect_gh "the colored failing test is named" '`Lunate.Tui.Tests.UnixRawModeTests.Enter_restores_a_pty_slave`'
_expect_gh "the colored test still decides the area" "--label area/tui"

_defaults
CASE_EVENT="push"
_run "a coding test with no TUI source is area/core" 0 \
    '{"jobs":[{"id":28,"name":"verify (ubuntu-latest, 1/4)","conclusion":"failure"}]}'
_expect_gh "the coding test is area/core" "--label area/core"

_defaults
CASE_LABELS="$tmp/labels-no-area.txt"
_run "a repository without the area label files the card unlabelled" 0 \
    '{"jobs":[{"id":27,"name":"verify (macos-latest, 1/2)","conclusion":"failure"}]}'
_expect_gh "the card is still filed" "CI failed: verify (macos-latest, 1/2)"
_expect_no_gh "a label the repository lacks is not passed" "--label area/"
_expect_stderr "the run says the label is missing" "has no 'area/tui' label"

_defaults
_run "a test outside Coding and Tui names no area" 0 \
    '{"jobs":[{"id":30,"name":"verify (ubuntu-latest, 2/4)","conclusion":"failure"}]}'
_expect_no_gh "another project's test names no area" "--label area/"

_defaults
_run "an unclassifiable test beside a coding test names no area" 0 \
    '{"jobs":[{"id":32,"name":"verify (ubuntu-latest, 3/4)","conclusion":"failure"}]}'
_expect_gh "the mixed job still files a card" "CI failed: verify (ubuntu-latest, 3/4)"
_expect_no_gh "any unclassifiable test makes the job abstain" "--label area/"

_defaults
_run "a job with no failing test names no area" 0 \
    '{"jobs":[{"id":29,"name":"verify-powershell (windows-latest)","conclusion":"failure"}]}'
_expect_gh "the failing PowerShell job still files a card" "CI failed: verify-powershell (windows-latest)"
_expect_no_gh "a build failure names no area" "--label area/"

_defaults
_run "failing tests that disagree name no area" 0 \
    '{"jobs":[{"id":31,"name":"verify (macos-latest, 2/2)","conclusion":"failure"}]}'
_expect_no_gh "disagreeing areas name no area" "--label area/"

_defaults
CASE_MILESTONES="$tmp/milestones-numeric.json"
_run "milestones are compared numerically" 0 \
    '{"jobs":[{"id":11,"name":"verify (windows-latest, 1/4)","conclusion":"failure"}]}'
_expect_gh "0.9.0 is below 0.10.0" "--milestone 0.9.0"

_defaults
CASE_MILESTONES="$tmp/milestones-slurp.json"
_run "a slurped milestone response takes the numeric lowest version" 0 \
    '{"jobs":[{"id":11,"name":"verify (windows-latest, 1/4)","conclusion":"failure"}]}'
_expect_gh "the slurped page list selects 0.9.0" "--milestone 0.9.0"

_defaults
CASE_MILESTONES="$tmp/milestones-backlog.json"
_run "a card is filed without a milestone when none is open" 0 \
    '{"jobs":[{"id":11,"name":"verify (windows-latest, 1/4)","conclusion":"failure"}]}'
_expect_gh "the card is still filed" "CI failed: verify (windows-latest, 1/4)"
_expect_no_gh "backlog is never the milestone" "--milestone"
_expect_stderr "the run says it filed without a milestone" "no open version milestone"

_defaults
_run "a paginated jobs document is read" 0 \
    '[{"jobs":[{"id":13,"name":"verify (macos-latest, 1/2)","conclusion":"timed_out"}]},{"jobs":[{"id":14,"name":"ci-ok","conclusion":"success"}]}]'
_expect_gh "the paginated job is named" "CI failed: verify (macos-latest, 1/2)"

_defaults
_run "an open card is commented on, not duplicated" 0 \
    '{"jobs":[{"id":11,"name":"ci-ok","conclusion":"failure"}]}' "42"
_expect_gh "the existing card receives a comment" "issue comment 42"
_expect_no_gh "an existing card is duplicated" "issue create"

_defaults
_run "a green run files nothing" 0 \
    '{"jobs":[{"id":12,"name":"plan","conclusion":"success"},{"id":15,"name":"verify (ubuntu-latest, 1/4)","conclusion":"skipped"}]}'
CASES=$((CASES + 1))
if [ -s "$tmp/gh.log" ]; then
    echo "self-test: FAIL: a green run called gh" >&2
    sed 's/^/    /' "$tmp/gh.log" >&2
    FAILURES=$((FAILURES + 1))
fi

_defaults
_run "a cancelled job is red" 0 \
    '{"jobs":[{"id":16,"name":"red-main-issue","conclusion":"cancelled"}]}'
_expect_gh "a cancelled job is reported" "CI failed: red-main-issue"

# A job GitHub never gave a runner is not a red job (#922): it concluded `cancelled`, holds no runner and
# its `steps` list is present and empty. A missing list is not evidence of anything, so the cancelled case
# above stays red. The leg is never filed beside a red that ran, and the run's summary names it with the
# run link anyway: the card for the job that ran does not speak for the leg that never started.
_defaults
CASE_ATTEMPT=2
_run "a leg that never started is not filed beside a red that ran" 0 \
    '{"jobs":[{"id":"301","name":"verify (macos-latest, 1/2)","conclusion":"cancelled","runner_id":0,"steps":[]},{"id":"302","name":"verify (ubuntu-latest, 2/4)","conclusion":"failure","runner_id":1000009117,"steps":[{"name":"Verify (bash)","conclusion":"failure"}]},{"id":"303","name":"ci-ok","conclusion":"failure","runner_id":1000009118,"steps":[{"name":"Every required job succeeded","conclusion":"failure"}]}]}'
_expect_gh "a run with a red leg that ran still files its cards" "CI failed: verify (ubuntu-latest, 2/4)"
_expect_no_gh "the abandoned leg is not filed beside the red that ran" "CI failed: verify (macos-latest, 1/2)"
_expect_stderr "the run names the leg that never started" "verify (macos-latest, 1/2): never started"
_expect_summary "the summary names the leg that never started beside the card that ran" "verify (macos-latest, 1/2)"
_expect_summary "the summary carries the run link" "Run: https://example.test/runs/1"
_expect_no_summary "the leg that ran is not named as an abandoned leg" "verify (ubuntu-latest, 2/4)"
_expect_no_summary "the aggregate is not named as an abandoned leg" "ci-ok"
_expect_no_stderr "a run with a red leg that ran is not deferred" "deferring to the capacity retry"

# The aggregate and the reporter restate the other jobs' results (#1002): `ci-ok` fails because a required
# leg did not succeed, so the leg's card is the finding and a second card for the aggregate would name no
# failure of its own. Run 45013417456 filed exactly that card because its `ci-ok` record concluded before
# the reporter read the jobs; the rule must not depend on that race.
_defaults
CASE_EVENT="push"
CASE_ATTEMPT=2
_run "an aggregate beside a red leg that ran is not filed" 0 \
    '{"jobs":[{"id":"601","name":"verify-powershell (windows)","conclusion":"failure","runner_id":1000009121,"steps":[{"name":"Verify (PowerShell)","conclusion":"failure"}]},{"id":"602","name":"ci-ok","conclusion":"failure","runner_id":1000009122,"steps":[{"name":"Every required job succeeded","conclusion":"failure"}]}]}'
_expect_gh "the leg that failed is filed" "CI failed: verify-powershell (windows)"
_expect_no_gh "the aggregate is not filed beside the leg it restates" "CI failed: ci-ok"
_expect_stderr "the run names the aggregate it did not file" "ci-ok: only restates"
_expect_stderr "the aggregate line carries the run link" "ci-ok: only restates the jobs that ran; no card is filed for it; run https://example.test/runs/1"

# The other half of the rule: when nothing else in the run explains the gate's red, the aggregate's card is
# the whole finding and must still be filed.
_defaults
CASE_EVENT="push"
CASE_ATTEMPT=2
_run "an aggregate that is the run's only red still files" 0 \
    '{"jobs":[{"id":"701","name":"verify (ubuntu-latest, 1/4)","conclusion":"success","runner_id":1000009123,"steps":[{"name":"Verify (bash)","conclusion":"success"}]},{"id":"702","name":"ci-ok","conclusion":"failure","runner_id":1000009124,"steps":[{"name":"Every required job succeeded","conclusion":"failure"}]}]}'
_expect_gh "the aggregate is filed when nothing else explains the red" "CI failed: ci-ok"
_expect_no_stderr "a filed aggregate is not named as unfiled" "ci-ok: only restates"

# The run 43904858046 shape (#923): two legs GitHub never gave a runner, the aggregate that failed
# because they did not succeed, the reporter that deferred them, and everything that ran green.
CAPACITY_JOBS='{"jobs":[{"id":"101","name":"verify (macos-latest, 1/2)","conclusion":"cancelled","runner_id":0,"steps":[]},{"id":"102","name":"perf (macos-latest)","conclusion":"cancelled","runner_id":0,"steps":[]},{"id":"103","name":"verify (macos-latest, 2/2)","conclusion":"success","runner_id":1000009114,"steps":[{"name":"Verify (bash)","conclusion":"success"}]},{"id":"104","name":"ci-ok","conclusion":"failure","runner_id":1000009115,"steps":[{"name":"Every required job succeeded","conclusion":"failure"}]},{"id":"105","name":"red-main-issue","conclusion":"failure","runner_id":1000009116,"steps":[{"name":"File the rerun cards, or defer to the retry","conclusion":"failure"}]}]}'

_defaults
CASE_ATTEMPT=1
_run "a capacity red is named in the run summary, not filed" 1 "$CAPACITY_JOBS"
CASES=$((CASES + 1))
if [ -s "$tmp/gh.log" ]; then
    echo "self-test: FAIL: a capacity red called gh" >&2
    sed 's/^/    /' "$tmp/gh.log" >&2
    FAILURES=$((FAILURES + 1))
fi
_expect_no_gh "a capacity red opens no card" "issue create"
_expect_no_gh "a capacity red comments on nothing" "issue comment"
_expect_stderr "the run says no hosted runner was acquired" "no hosted runner was acquired"
_expect_stderr "the run defers to the capacity retry" "deferring to the capacity retry"
_expect_summary "the summary names the first abandoned leg" "verify (macos-latest, 1/2)"
_expect_summary "the summary names the perf leg" "perf (macos-latest)"
_expect_summary "the summary says the run is retried" "retried up to three times"
# The aggregate and the reporter failed because a leg did not succeed; neither is an abandoned leg.
_expect_no_summary "the aggregate is not named as an abandoned leg" "ci-ok"
_expect_no_summary "the reporter is not named as an abandoned leg" "red-main-issue"
_expect_no_summary "a green leg is not named in the summary" "verify (macos-latest, 2/2)"
# The capacity path is its own: the flake retry never touches a red no runner reached.
_expect_no_summary "a capacity red is not deferred to the flake retry" "ci-flake-retry.yml"
_expect_no_stderr "a capacity red is not deferred to the flake rerun" "deferring to the flake rerun"

# Attempts two and three are still below the capacity budget of three retries, so the run defers again
# rather than spending the budget before the third retry has happened.
for CASE_ATTEMPT in 2 3; do
    _defaults
    _run "a capacity red at attempt ${CASE_ATTEMPT} still defers" 1 "$CAPACITY_JOBS"
    _expect_no_gh "the attempt-${CASE_ATTEMPT} capacity red opens no card" "issue create"
    _expect_no_gh "the attempt-${CASE_ATTEMPT} capacity red comments on nothing" "issue comment"
    _expect_stderr "the attempt-${CASE_ATTEMPT} capacity red defers" "deferring to the capacity retry"
    _expect_summary "the summary names the longer capacity retry" "retried up to three times"
done

# An open card for such a leg gets no comment either: a leg that never started is not an event a card
# reports on, and the retry is already the answer (#922).
_defaults
CASE_ATTEMPT=1
_run "a capacity red comments on no open card" 1 "$CAPACITY_JOBS" "42"
_expect_no_gh "an open card is not commented on for a leg that never started" "issue comment"
_expect_no_gh "an open card is not duplicated" "issue create"

# The attempt the capacity budget does not cover: the fourth attempt is the last, so the run says the
# retry is spent and names the rerun, and still files nothing, because a runner shortage is not a code
# failure to triage.
_defaults
CASE_ATTEMPT=4
_run "a capacity red that survives the retries names the rerun and files nothing" 0 "$CAPACITY_JOBS"
_expect_no_gh "the spent retry files no card" "issue create"
_expect_no_gh "the spent retry comments on nothing" "issue comment"
_expect_stderr "the run says the retry is spent" "the capacity retry is spent"
_expect_summary "the summary names the abandoned leg" "verify (macos-latest, 1/2)"
_expect_summary "the summary says the retry is spent" "The retry is spent"
_expect_no_summary "the aggregate is not named at the budget" "ci-ok"

# The aggregate and the reporter can be the run's only red jobs when every leg that ran was green and
# nothing else was requested: they are still derived, so no card names them.
_defaults
CASE_ATTEMPT=1
_run "a run whose only abandoned job is the aggregate still defers" 1 \
    '{"jobs":[{"id":"401","name":"ci-ok","conclusion":"cancelled","runner_id":0,"steps":[]}]}'
_expect_no_gh "the aggregate is never filed as an abandoned leg" "issue create"
_expect_summary "the summary says the reds only restate the others" "only restates the other jobs"

_defaults
CASE_ATTEMPT=2
_run "a job that ran is never a capacity red" 0 \
    '{"jobs":[{"id":"201","name":"verify (macos-latest, 1/2)","conclusion":"cancelled","runner_id":1000009114,"steps":[{"name":"Verify (bash)","conclusion":"cancelled"}]},{"id":"202","name":"perf (macos-latest)","conclusion":"cancelled","runner_id":0,"steps":[]}]}'
_expect_gh "a started job is filed, not deferred" "CI failed: verify (macos-latest, 1/2)"
_expect_no_gh "the leg that never started is not filed" "CI failed: perf (macos-latest)"
_expect_no_stderr "a started job is never deferred" "deferring to the capacity retry"

# A single leg GitHub never gave a runner is the same red one level down: in the union it is a capacity
# red, so the run names it with the run link and defers, and no card is filed for it (#922).
_defaults
CASE_EVENT="push"
CASE_ATTEMPT=1
_run "a job no runner ever acquired files nothing" 1 \
    '{"jobs":[{"id":20,"name":"perf (macos-latest)","conclusion":"cancelled","runner_id":0,"steps":[]},{"id":21,"name":"verify (macos-latest, 2/2)","conclusion":"success","runner_id":3,"steps":[{"name":"Set up job","conclusion":"success"}]}]}'
CASES=$((CASES + 1))
if [ -s "$tmp/gh.log" ]; then
    echo "self-test: FAIL: an unstarted job called gh" >&2
    sed 's/^/    /' "$tmp/gh.log" >&2
    FAILURES=$((FAILURES + 1))
fi
_expect_no_gh "the unstarted job opens no card" "issue create"
_expect_stderr "the run names the job that never started" "perf (macos-latest): no hosted runner was acquired"
_expect_stderr "the run links the job that never started" "perf (macos-latest): no hosted runner was acquired; no card is filed for it; run https://example.test/runs/1"
_expect_summary "the summary names the unstarted job" "perf (macos-latest)"
_expect_no_summary "the green leg is not named in the summary" "verify (macos-latest, 2/2)"

# A cancellation that reached a step is a job that ran and did not pass, so it still files.
_defaults
_run "a cancelled job that started is red" 0 \
    '{"jobs":[{"id":16,"name":"red-main-issue","conclusion":"cancelled","runner_id":7,"steps":[{"name":"Set up job","conclusion":"cancelled"}]}]}'
_expect_gh "a started cancellation is reported" "CI failed: red-main-issue"
_expect_no_stderr "a started cancellation is not called unstarted" "never started"

# No steps is not enough on its own: a job cancelled by a superseding run also has an empty step list,
# and it held a runner, so it is red and still files.
_defaults
_run "a cancellation by a superseding run is red" 0 \
    '{"jobs":[{"id":23,"name":"verify (macos-latest, 2/2)","conclusion":"cancelled","runner_id":5,"steps":[]}]}'
_expect_gh "the superseded cancellation is reported" "CI failed: verify (macos-latest, 2/2)"
_expect_no_stderr "the superseded cancellation is not called unstarted" "never started"

# The rule fails closed: without a runner id the document is not evidence that no runner was acquired.
_defaults
_run "a cancelled job with no runner_id stays red" 0 \
    '{"jobs":[{"id":24,"name":"verify (ubuntu-latest, 4/4)","conclusion":"cancelled","steps":[]}]}'
_expect_gh "a missing runner_id files a card" "CI failed: verify (ubuntu-latest, 4/4)"

# The rule never swallows a real failure beside an unstarted job, and the mixed run's log still links
# the abandoned leg so the red run is visible without a card.
_defaults
CASE_EVENT="push"
_run "a real failure beside an unstarted job files exactly one card" 0 \
    '{"jobs":[{"id":22,"name":"verify (macos-latest, 1/2)","conclusion":"cancelled","runner_id":0,"steps":[]},{"id":11,"name":"verify (windows-latest, 2/4)","conclusion":"failure","runner_id":4,"steps":[{"name":"Run the gate","conclusion":"failure"}]}]}'
_expect_gh "the real failure is filed" "CI failed: verify (windows-latest, 2/4)"
_expect_no_gh "the unstarted job is not filed" "CI failed: verify (macos-latest, 1/2)"
_expect_stderr "the mixed run links the unstarted job" "verify (macos-latest, 1/2): never started (no runner was acquired); no card is filed for it; rerun https://example.test/runs/1"


# A red run is rerun once before anything is filed (#1072): `perf (macos-latest)` failable at 376 ms on a
# busy pool was filed as #1069 although the same job passed on a retry. At the first attempt the reporter
# files nothing, says in the run summary that the rerun decides, and fails — `rerun-failed-jobs` reruns
# only failed jobs, so the reporter has to be one of them to see the rerun.
_defaults
CASE_EVENT="push"
CASE_ATTEMPT=1
FLAKE_JOBS_FIRST='{"jobs":[{"id":"801","name":"perf (macos-latest)","conclusion":"failure","runner_id":1000009801,"steps":[{"name":"Startup budget (dedicated measurement)","conclusion":"failure"}]}]}'
_run "a red that ran defers to the flake rerun at the first attempt" 1 "$FLAKE_JOBS_FIRST"
_expect_no_gh "the first attempt opens no card" "issue create"
_expect_no_gh "the first attempt comments on nothing" "issue comment"
_expect_no_gh "the first attempt reads no job log" "/actions/jobs/"
_expect_stderr "the first attempt defers to the flake rerun" "deferring to the flake rerun"
_expect_stderr "the first attempt names the red job" "perf (macos-latest): red in attempt 1; no card is filed until its rerun is red too"
_expect_no_stderr "a red that ran is not deferred to the capacity retry" "deferring to the capacity retry"
_expect_summary "the summary says no card is filed yet" "no card is filed yet"
_expect_summary "the summary names the red job" "perf (macos-latest)"
_expect_summary "the summary names the flake retry" "ci-flake-retry.yml"
_expect_summary "the summary carries the run link" "Run: https://example.test/runs/1"

# The rerun is red again: one card, and its body names both runs — the first red attempt and the rerun.
# The first attempt's `verify` passed the rerun, so nothing is done for it on this run.
_defaults
CASE_EVENT="push"
CASE_ATTEMPT=2
FLAKE_JOBS_PERSISTS='{"jobs":[
  {"id":"901","name":"perf (macos-latest)","conclusion":"failure","run_attempt":1,"runner_id":1000009811,"steps":[{"name":"Startup budget (dedicated measurement)","conclusion":"failure"}]},
  {"id":"902","name":"verify (ubuntu-latest, 1/4)","conclusion":"success","run_attempt":1,"runner_id":1000009812,"steps":[{"name":"Verify (bash)","conclusion":"success"}]},
  {"id":"903","name":"perf (macos-latest)","conclusion":"failure","run_attempt":2,"runner_id":1000009813,"steps":[{"name":"Startup budget (dedicated measurement)","conclusion":"failure"}]},
  {"id":"904","name":"verify (ubuntu-latest, 1/4)","conclusion":"success","run_attempt":2,"runner_id":1000009814,"steps":[{"name":"Verify (bash)","conclusion":"success"}]}]}'
_run "a flake that persists files one card naming both runs" 0 "$FLAKE_JOBS_PERSISTS"
_expect_gh_count "one card is filed" "issue create" 1
_expect_gh "the card names the leg" "CI failed: perf (macos-latest)"
_expect_gh "the card names the first red attempt" "https://example.test/runs/1/attempts/1"
_expect_gh "the card names the rerun" "https://example.test/runs/1/attempts/2"
_expect_gh "the card says the run was red in both attempts" "red at attempt 1 and again in the rerun at attempt 2"
_expect_gh "the card says the run was rerun once before it was filed" "The run was rerun once"
_expect_gh "the card says the failure is not a one-off" "so this is not a one-off"
_expect_gh "the card names the step of the rerun" 'The failing step is **`Startup budget (dedicated measurement)`**'
_expect_no_gh "a persisted flake is not commented on" "issue comment"
_expect_no_gh "the green leg files nothing" "CI failed: verify (ubuntu-latest, 1/4)"

# The rerun cleared the leg: no card, and the open card for it carries what happened at both attempts.
_defaults
CASE_EVENT="push"
CASE_ATTEMPT=2
FLAKE_JOBS_CLEARED='{"jobs":[
  {"id":"921","name":"perf (macos-latest)","conclusion":"failure","run_attempt":1,"runner_id":1000009821,"steps":[{"name":"Startup budget (dedicated measurement)","conclusion":"failure"}]},
  {"id":"922","name":"perf (macos-latest)","conclusion":"success","run_attempt":2,"runner_id":1000009822,"steps":[{"name":"Startup budget (dedicated measurement)","conclusion":"success"}]}]}'
_run "a flake that passes comments on the open card" 0 "$FLAKE_JOBS_CLEARED" "42"
_expect_gh "the open card receives the outcome" "issue comment 42"
_expect_no_gh "a cleared flake files no card" "issue create"
_expect_gh "the comment names the first red attempt" "https://example.test/runs/1/attempts/1"
_expect_gh "the comment names the rerun" "https://example.test/runs/1/attempts/2"
_expect_gh "the comment says the rerun passed" "passed when its failed jobs were rerun once"
_expect_stderr "the run says the leg passed on the rerun" "perf (macos-latest): passed on the rerun; commenting on #42"
_expect_summary "the summary says the rerun cleared the leg" "The rerun cleared these jobs"

# No card is open for it: the rerun's pass still files nothing, and the run names the leg.
_defaults
CASE_EVENT="push"
CASE_ATTEMPT=2
_run "a flake that passes with no open card files nothing" 0 "$FLAKE_JOBS_CLEARED"
_expect_no_gh "a cleared flake with no open card files no card" "issue create"
_expect_no_gh "a cleared flake with no open card comments on nothing" "issue comment"
_expect_stderr "the run says the leg passed and no card is open" "perf (macos-latest): passed on the rerun; no card is open for it"
_expect_summary "the summary names the cleared leg" "perf (macos-latest)"

# The two attempts are read apart: a leg red only in the first attempt is not filed, and a leg red only in
# the rerun is — the run is red at both attempts, which is what the card's body records.
_defaults
CASE_EVENT="push"
CASE_ATTEMPT=2
_run "a rerun's new red is filed while the first attempt's cleared red is not" 0 \
    '{"jobs":[
      {"id":"931","name":"perf (macos-latest)","conclusion":"failure","run_attempt":1,"runner_id":1000009831,"steps":[{"name":"Startup budget (dedicated measurement)","conclusion":"failure"}]},
      {"id":"932","name":"verify (macos-latest, 1/2)","conclusion":"success","run_attempt":1,"runner_id":1000009832,"steps":[{"name":"Verify (bash)","conclusion":"success"}]},
      {"id":"933","name":"perf (macos-latest)","conclusion":"success","run_attempt":2,"runner_id":1000009833,"steps":[{"name":"Startup budget (dedicated measurement)","conclusion":"success"}]},
      {"id":"934","name":"verify (macos-latest, 1/2)","conclusion":"failure","run_attempt":2,"runner_id":1000009834,"steps":[{"name":"Verify (bash)","conclusion":"failure"}]}]}'
_expect_gh_count "only the rerun's red files a card" "issue create" 1
_expect_gh "the rerun's red is filed" "CI failed: verify (macos-latest, 1/2)"
_expect_no_gh "the first attempt's cleared red is not filed" "--title CI failed: perf (macos-latest)"
_expect_stderr "the cleared leg is named in the log" "perf (macos-latest): passed on the rerun; no card is open for it"

# A document without attempt information is one attempt, so a fixture or a `filter=latest` read keeps its
# old answers: the rerun's red is the whole document.
_defaults
CASE_EVENT="push"
CASE_ATTEMPT=2
_run "a jobs document with no attempt field is read as one attempt" 0 \
    '{"jobs":[{"id":"941","name":"verify (ubuntu-latest, 2/4)","conclusion":"failure","runner_id":1000009841,"steps":[{"name":"Verify (bash)","conclusion":"failure"}]}]}'
_expect_gh "the attempt-less document files its red" "CI failed: verify (ubuntu-latest, 2/4)"


if [ "$FAILURES" -ne 0 ]; then
    echo "self-test: FAIL: ${FAILURES} of ${CASES} checks failed" >&2
    exit 1
fi
echo "self-test: OK (${CASES} checks)"
