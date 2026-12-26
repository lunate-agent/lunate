#!/usr/bin/env bash
# Reports a red CI run on `main` as one card per failing job.
#
# A push to `main` and the nightly are the two events that run the full three-OS matrix, the PowerShell
# twin and the perf measurement (#831), so a red run there must not wait to be noticed by hand (#888
# failed on a macOS push leg and filed nothing). This script reads the run's jobs from the API, names
# every job whose conclusion is red, and files one `kind/bug` card per job, or comments on the open card
# for that job: a week of red runs for the same job is one card with comments, not seven cards.
#
# A flake red is rerun once before anything is filed (#1072). The reporter files nothing at a flake red's
# first attempt: it names the red jobs and the rerun in the run summary and fails, so the run's failed
# jobs are rerun once by `.github/workflows/ci-flake-retry.yml` (a capacity red by the scheduled capacity
# retry), and the card is filed only at the rerun. Its body names both attempts, the first red and the rerun. A leg the rerun
# cleared files no card and comments on the open card for that leg when one exists. The two retries are
# disjoint -- the flake decision is the capacity decision's complement -- so one run is owned by one
# retry: the flake retry reruns once, while the capacity retry makes up to three retries two hours
# apart (four attempts in all). A runner flake or an infrastructure hiccup passes the rerun far more often than a change fixes
# it, and #1069 is the case: `perf (macos-latest)` failed the startup budget at 376 ms on a busy pool.
#
# A job that never started files nothing. GitHub concludes a job it never acquired a hosted runner for as
# `cancelled`, with `runner_id: 0` and an empty step list, and no change in this repository can fix that:
# the remedy is a rerun, which an issue cannot carry out, so `scripts/ci-issue-triage` names the job and
# the run link on stderr and this script says in the run log that the run is fixed by rerunning it (#922
# filed a card for such a leg, and one for its twin on the same run). A run reddened only through such
# jobs is a capacity red: it is deferred to the capacity retry (#923) like any red, and this script still
# names every abandoned leg.
#
# The card takes the lowest open version milestone (`0.5.0`, never `backlog`), read from the GitHub API
# so it works on a runner that cannot see the lane's state; a release closes its milestone and the next
# version becomes the target. The area label comes from the failing test's project, and only when it
# decides it: `scripts/ci-issue-triage` owns that decision and is covered by the same self-test.
#
# The two jobs whose result is derived from the others' file nothing beside a job that ran: `ci-ok` fails
# because a required leg did not succeed and this reporter fails because it deferred a red, so the
# leg's card is the finding and a second card would name no failure of its own (#1002 -- run 45013417456
# filed "CI failed: ci-ok" beside the card for `verify-powershell (windows)`, which is all its failing step
# restated). Their record is in the document at the read only when the aggregate happened to finish first,
# because this job does not need `ci-ok`, so the card appeared on one run of a red tree and not on the
# next. `scripts/ci-issue-triage` names the derived job it did not file, with the run link, on stderr;
# a run whose only red is the aggregate still files, because then nothing else speaks for the gate.
#
# `--jobs-json` is the GitHub Actions jobs endpoint for one run: an object with a `jobs` list, the
# `--paginate --slurp` list of page objects, or a bare job list. `ci.yml` reads it with `filter=all`, so
# both the first attempt and the rerun are in it, and `--attempt` tells every decision which attempt is
# current; a document whose jobs carry no `run_attempt` is read as one attempt. The decisions are pure
# (read the files, pick the red jobs, decide whether the red is a capacity red or a flake, pick the
# milestone and the area); the only side effects are the `gh` calls.
#
# A **capacity red** (#923) is a run whose every red job was cancelled before its first step, because
# GitHub never acquired a hosted runner for it -- run 43904858046's `verify (macos-latest, 1/2)` and
# `perf (macos-latest)`. Nothing the repository builds or tests ran, so a card would send a session after
# a step that never executed, and no change in this repository acquires a hosted runner: a job that never
# started is not filed here and is not commented on (#922). The reporter names the abandoned leg in the
# run's job summary -- also in an ordinary red, where another job that ran is filed as its own card, so a
# run never loses sight of a leg it did not file. A capacity red fails, so that
# scheduled `.github/workflows/ci-capacity-retry.yml` reruns the run's failed
# jobs two hours later -- a succeeded job is not rerun, which is why this job has to be one of the
# failures. The capacity budget is three retries two hours apart; the attempt the budget does not cover
# says so in the same summary and exits clean, with the rerun as the remedy. `ci-ok` does not need this job, so the gate's
# verdict is unchanged either way.
#
# Usage:
#   nightly-issue.sh --jobs-json <file> --repo <owner/name> --run-url <url> [--commit <sha>] [--event <name>] [--attempt <n>]
#   nightly-issue.sh --self-test
#
# `--attempt` defaults to `GITHUB_RUN_ATTEMPT` (then 1) and is the run's attempt number: below the flake
# retry budget every flake red defers and fails, below the capacity budget of three retries every capacity red
# defers and fails; at the budget the rerun's outcome decides — a card for a red that persists, a comment
# for a leg the rerun cleared, and for a capacity red the summary saying the retry is spent and a rerun is
# the remedy.
#
# `--self-test` stubs `gh` on PATH and asserts create/comment/no-op, the milestone, the area label, the
# capacity deferral, the flake deferral and the leg a rerun cleared, for synthetic runs.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
TRIAGE="${SCRIPT_DIR}/ci-issue-triage"

LABEL_KIND="kind/bug"
TITLE_PREFIX="CI failed: "
# One retry of a flake red: below this attempt the reporter defers to the flake retry, and at it the
# rerun's outcome decides what is filed. A capacity red has its own budget of three retries, two hours
# apart, so the two retries remain disjoint while the capacity pool gets the longer grace.
RETRY_BUDGET=2
CAPACITY_ATTEMPT_BUDGET=4

usage() {
    echo "usage: nightly-issue.sh --jobs-json <file> --repo <owner/name> --run-url <url> [--commit <sha>] [--event <name>] [--attempt <n>]" >&2
}

issue_title() {
    printf '%s%s' "$TITLE_PREFIX" "$1"
}

event_phrase() {
    case "${1:-}" in
        schedule) printf 'nightly' ;;
        push) printf 'push to main' ;;
        "") printf 'CI' ;;
        *) printf '%s' "$1" ;;
    esac
}

issue_body() {
    local job="$1" run_url="$2" commit="$3" event="$4" step="$5" tests="$6" attempt="${7:-1}"
    local body
    body="The $(event_phrase "$event") \`ci.yml\` run failed in **${job}**.

Run: ${run_url}"
    if [ -n "$commit" ]; then
        body="${body}
Commit: \`${commit}\`"
    fi
    # A card is filed only at the rerun, so it names both runs: the first red attempt and the rerun. The
    # rerun is the same run id, so the two are named by their attempt links.
    if [ "$attempt" -ge 2 ]; then
        body="${body}

The run was red at attempt $((attempt - 1)) and again in the rerun at attempt ${attempt}.

First red run: ${run_url}/attempts/$((attempt - 1))
Rerun: ${run_url}/attempts/${attempt}"
    fi
    # What to triage comes before the standing paragraph: the step that failed, read from the run's jobs
    # document, and the tests the job's log names. A card that named neither (#945's card for run
    # 44052312654) began its session with an API round trip instead of the failure.
    if [ -n "$step" ]; then
        body="${body}

The failing step is **\`${step}\`**."
    fi
    if [ -n "$tests" ]; then
        body="${body}

${tests}"
    fi
    # The standing paragraph comes last, and the flake instruction is a section of its own rather than the
    # paragraph's last sentence: a worker in a lane has no GitHub credentials, so `rerun the run and comment`
    # is an acceptance item it cannot meet, and a card that ends its prose on it parks on a person (#1069,
    # #1064). The prose keeps the triage line, which is the worker's, and says the run was already rerun
    # once before this card was filed (#1072), so the person's instruction is a second rerun, not the first.
    body="${body}

This job carries the full matrix, the PowerShell twin or the perf measurement that runs on \`main\` and
the nightly rather than on every pull request (#831). Triage the failing step. The run was rerun once
before this card was filed and the failure persisted, so this is not a one-off.

## Maintainer steps

If it is a runner flake, rerun the run and comment what you saw instead of opening a second card."
    printf '%s' "$body"
}

# The failing tests as one sentence, capped at five names: a card that pastes every name of a wide red
# leg is a card nobody reads, and the count keeps the rest countable.
MAX_NAMED_TESTS=5
failing_tests_line() {
    local log="$1" names total listed="" name
    [ -n "$log" ] && [ -s "$log" ] || return 0
    names="$(python3 "$TRIAGE" --failed-tests-file "$log")"
    [ -n "$names" ] || return 0
    total="$(printf '%s\n' "$names" | wc -l | tr -d '[:space:]')"
    while IFS= read -r name; do
        [ -n "$name" ] || continue
        listed="${listed:+${listed}, }\`${name}\`"
    done <<<"$(printf '%s\n' "$names" | head -n "$MAX_NAMED_TESTS")"
    if [ "$total" -gt "$MAX_NAMED_TESTS" ]; then
        printf 'The log names these failing tests: %s (%s in all).' "$listed" "$total"
    elif [ "$total" -eq 1 ]; then
        printf 'The log names this failing test: %s.' "$listed"
    else
        printf 'The log names these failing tests: %s.' "$listed"
    fi
}

# The step of the job that did not succeed, from the run's jobs document; nothing for a job whose document
# carries no such step, so the card writes what it read and never a guess.
failed_step() {
    local jobs_json="$1" job_id="$2"
    [ -n "$job_id" ] || return 0
    python3 "$TRIAGE" --failed-step-json "$jobs_json" --job-id "$job_id"
}

# The number of an open issue whose title is exactly this job's card, or empty.
existing_issue() {
    local repo="$1" title="$2"
    gh issue list --repo "$repo" --state open \
        --search "in:title \"${title}\"" --json number --jq '.[0].number // empty'
}

# The lowest open version milestone's title, or empty. `backlog` and other non-version titles never
# match, and a release that closes its milestone takes it out of the open list.
lowest_milestone() {
    local repo="$1" out="$2"
    if ! gh api --paginate --slurp "repos/${repo}/milestones?state=open&per_page=100" >"$out" 2>/dev/null; then
        echo "nightly-issue: could not read the open milestones; filing without one" >&2
        return 0
    fi
    python3 "$TRIAGE" --milestones-json "$out"
}

# The repository's label names, one per line, or empty when they cannot be read. A card carries an area
# label only when the repository has it: the card matters more than the label, so a missing one is a
# loud line and an unlabelled card, not a failed report.
repo_labels() {
    local repo="$1"
    gh label list --repo "$repo" --limit 200 --json name --jq '.[].name' 2>/dev/null || true
}

has_label() {
    local labels="$1" label="$2"
    [ -n "$label" ] || return 1
    printf '%s\n' "$labels" | grep -Fxq -- "$label"
}

# One red job's log, when GitHub still has it. A cancelled or expired log is not a failure: the card is
# filed without an area label.
job_log() {
    local repo="$1" job_id="$2" out="$3"
    [ -n "$job_id" ] || return 0
    gh api "repos/${repo}/actions/jobs/${job_id}/logs" >"$out" 2>/dev/null || true
}

report() {
    local jobs_json="$1" repo="$2" run_url="$3" commit="$4" event="$5" attempt="$6"
    local jobs job_id job title body existing area milestone log labels tmp capacity abandoned
    capacity="$(python3 "$TRIAGE" --capacity-json "$jobs_json" --attempt "$attempt")"
    if [ -n "$capacity" ]; then
        defer_capacity_red "$jobs_json" "$run_url" "$attempt" || return 1
        return 0
    fi
    # An ordinary red can still hold a leg that never started while another job ran and failed. The leg
    # files no card, so the run's own summary has to name it and link the run; the card for the job that
    # ran does not speak for it (#923).
    abandoned="$(python3 "$TRIAGE" --abandoned-json "$jobs_json" --attempt "$attempt")"
    if [ -n "$abandoned" ]; then
        name_abandoned_legs "$abandoned" "$run_url"
    fi
    jobs="$(python3 "$TRIAGE" --jobs-json "$jobs_json" --run-url "$run_url" --attempt "$attempt")"
    if [ -z "$jobs" ]; then
        # Either the run was green, or every red job was one GitHub never acquired a runner for; the
        # triage names those on stderr, each with the run link. A rerun is the remedy for the second
        # case and no card can carry it out, so the red run says so here rather than in an issue that
        # nothing can close. At the rerun, the legs the first attempt lost may be named and commented on.
        if [ "$attempt" -ge "$RETRY_BUDGET" ]; then
            report_flaked "$jobs_json" "$repo" "$run_url" "$event" "$attempt"
        fi
        echo "nightly-issue: nothing to file: no job in the run ran and did not pass; a job that never started is not a red job, and a run reddened by one is fixed by rerunning ${run_url}" >&2
        return 0
    fi
    # A red that ran is rerun once before anything is filed (#1072). The reporter fails so that
    # `rerun-failed-jobs` includes it; only the rerun's outcome decides what is filed.
    if [ "$attempt" -lt "$RETRY_BUDGET" ]; then
        defer_flake_red "$jobs" "$run_url" "$attempt"
        return 1
    fi
    tmp="$(mktemp -d "${RUNNER_TEMP:-${TMPDIR:-/tmp}}/nightly-issue.XXXXXX")"
    milestone="$(lowest_milestone "$repo" "${tmp}/milestones.json")"
    if [ -z "$milestone" ]; then
        echo "nightly-issue: no open version milestone; the card is filed without a milestone" >&2
    fi
    labels="$(repo_labels "$repo")"
    while IFS=$'\t' read -r job_id job; do
        [ -n "$job" ] || continue
        title="$(issue_title "$job")"
        log="${tmp}/job-${job_id:-unknown}.log"
        job_log "$repo" "$job_id" "$log"
        body="$(issue_body "$job" "$run_url" "$commit" "$event" \
            "$(failed_step "$jobs_json" "$job_id")" "$(failing_tests_line "$log")" "$attempt")"
        area="$(python3 "$TRIAGE" --log-file "$log" --source-root "$REPO_ROOT")"
        if [ -n "$area" ] && ! has_label "$labels" "$area"; then
            echo "nightly-issue: ${job}: the repository has no '${area}' label; filing without it" >&2
            area=""
        fi
        existing="$(existing_issue "$repo" "$title")"
        if [ -n "$existing" ]; then
            echo "nightly-issue: ${job}: commenting on #${existing}" >&2
            gh issue comment "$existing" --repo "$repo" --body "$body"
        else
            echo "nightly-issue: ${job}: filing a new card" >&2
            local args=(issue create --repo "$repo" --title "$title" --body "$body" --label "$LABEL_KIND")
            if [ -n "$area" ]; then
                args+=(--label "$area")
            fi
            if [ -n "$milestone" ]; then
                args+=(--milestone "$milestone")
            fi
            gh "${args[@]}"
        fi
    done <<<"$jobs"
    rm -rf "$tmp"
    # A leg the rerun cleared is the other half of the rule: no card, and the open card for it carries
    # what happened at both attempts.
    report_flaked "$jobs_json" "$repo" "$run_url" "$event" "$attempt"
}

# The `- leg` lines of a summary that names abandoned legs, or the note for a run whose only abandoned
# reds are the derived ones.
abandoned_lines() {
    local abandoned="$1" job_id job
    if [ -n "$abandoned" ]; then
        while IFS=$'\t' read -r job_id job; do
            [ -n "$job" ] || continue
            printf -- '- `%s` -- cancelled before its first step; no hosted runner was acquired\n' "$job"
        done <<<"$abandoned"
    else
        printf -- '- every red job of this run only restates the other jobs\n'
    fi
}

# An ordinary red's abandoned leg: the card for the job that ran does not cover it, so the run's summary
# names it and the run link, and says which card the run did file (#923).
name_abandoned_legs() {
    local abandoned="$1" run_url="$2"
    [ -n "${GITHUB_STEP_SUMMARY:-}" ] || return 0
    {
        printf '### Runner capacity: a leg never started, so no card is filed for it\n\n'
        printf 'GitHub cancelled these legs before their first step because it never acquired a hosted runner for them, so nothing the repository builds or tests ran for them:\n\n'
        abandoned_lines "$abandoned"
        printf '\nThe red jobs that ran are filed as their own cards.\n\n'
        printf 'Run: %s\n' "$run_url"
    } >>"$GITHUB_STEP_SUMMARY"
}

# A red that ran is rerun once before it is filed (#1072). A flake -- a runner hiccup, a measurement on a
# busy pool -- passes the rerun, and a card for it would send a session after a failure that no longer
# exists; only a red that survives the rerun is a finding. The reporter writes the red jobs and the
# promise of the rerun into the run's summary, names each job on stderr, and fails while the budget is
# unspent: `.github/workflows/ci-flake-retry.yml` reruns only the run's failed jobs, so this job has to be
# one of them to observe the rerun. Nothing is filed at this attempt.
defer_flake_red() {
    local jobs="$1" run_url="$2" attempt="$3"
    local job_id job
    while IFS=$'\t' read -r job_id job; do
        [ -n "$job" ] || continue
        echo "nightly-issue: ${job}: red in attempt ${attempt}; no card is filed until its rerun is red too; run ${run_url}" >&2
    done <<<"$jobs"
    if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
        {
            printf '### Rerun before filing: no card is filed yet\n\n'
            printf 'These jobs ran and did not pass in attempt %s, so the run'"'"'s failed jobs are rerun once (`.github/workflows/ci-flake-retry.yml`) before anything is filed:\n\n' "$attempt"
            while IFS=$'\t' read -r job_id job; do
                [ -n "$job" ] || continue
                printf -- '- `%s`\n' "$job"
            done <<<"$jobs"
            printf '\nThe card is filed only if the rerun is red again; a rerun that passes files no card and comments on the open card for the leg when there is one.\n\n'
            printf 'Run: %s\n' "$run_url"
        } >>"$GITHUB_STEP_SUMMARY"
    fi
    echo "nightly-issue: deferring to the flake rerun: ${run_url}" >&2
    return 1
}

# The comment a leg the rerun cleared leaves on the card that is already open for it: what was red, what
# passed, and both attempts, so the card is the record and no second card is opened for the same leg.
flake_passed_body() {
    local job="$1" run_url="$2" event="$3" attempt="$4"
    local previous=$((attempt - 1))
    printf 'The %s `ci.yml` run failed in **%s** at attempt %s and passed when its failed jobs were rerun once, so no card is filed for it.

First red run: %s/attempts/%s
Rerun: %s/attempts/%s

If it fails again, the next red run files the card with both attempts in it.' \
        "$(event_phrase "$event")" "$job" "$previous" "$run_url" "$previous" "$run_url" "$attempt"
}

# The legs the rerun cleared: no card is opened for them, the open card for each is commented on when one
# exists, and the run's summary names them -- a red that a rerun proved to be a flake is still visible.
report_flaked() {
    local jobs_json="$1" repo="$2" run_url="$3" event="$4" attempt="$5"
    local flaked job_id job title existing cleared=()
    flaked="$(python3 "$TRIAGE" --flaked-json "$jobs_json" --attempt "$attempt")"
    [ -n "$flaked" ] || return 0
    while IFS=$'\t' read -r job_id job; do
        [ -n "$job" ] || continue
        cleared+=("$job")
        title="$(issue_title "$job")"
        existing="$(existing_issue "$repo" "$title")"
        if [ -z "$existing" ]; then
            echo "nightly-issue: ${job}: passed on the rerun; no card is open for it" >&2
            continue
        fi
        echo "nightly-issue: ${job}: passed on the rerun; commenting on #${existing}" >&2
        gh issue comment "$existing" --repo "$repo" --body "$(flake_passed_body "$job" "$run_url" "$event" "$attempt")"
    done <<<"$flaked"
    if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
        {
            printf '### The rerun cleared these jobs: no card is filed\n\n'
            printf 'These jobs were red in attempt %s and passed when the run'"'"'s failed jobs were rerun:\n\n' "$((attempt - 1))"
            for job in "${cleared[@]}"; do
                printf -- '- `%s`\n' "$job"
            done
            printf '\nRun: %s\n' "$run_url"
        } >>"$GITHUB_STEP_SUMMARY"
    fi
}

# A capacity red is named in the run, never in an issue (#922, #923). The abandoned legs never ran, so
# there is no step to triage and no change in this repository acquires a hosted runner. The reporter
# writes the legs into the run's job summary, calls nothing else, and fails while the three-retry
# capacity budget is unspent: `.github/workflows/ci-capacity-retry.yml` reruns only the run's failed jobs
# two hours later, so this job has to be one of the failures to be here for the retry's outcome. At the
# budget the same summary says the retry is spent and the rerun is the remedy, and the reporter exits
# clean: failing again would only turn a runner shortage into a red reporting step. The derived `ci-ok`
# and this reporter are never named: they failed because a leg did not succeed, not because they were
# abandoned.
defer_capacity_red() {
    local jobs_json="$1" run_url="$2" attempt="$3"
    local abandoned job_id job
    abandoned="$(python3 "$TRIAGE" --abandoned-json "$jobs_json" --attempt "$attempt")"
    while IFS=$'\t' read -r job_id job; do
        [ -n "$job" ] || continue
        echo "nightly-issue: ${job}: no hosted runner was acquired; no card is filed for it; run ${run_url}" >&2
    done <<<"$abandoned"
    if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
        {
            printf '### Runner capacity: no card is filed\n\n'
            printf 'GitHub cancelled these legs before their first step because it never acquired a hosted runner for them, so nothing the repository builds or tests ran:\n\n'
            abandoned_lines "$abandoned"
            printf '\n'
            if [ "$attempt" -lt "$CAPACITY_ATTEMPT_BUDGET" ]; then
                printf 'The run is retried up to three times, two hours apart (`.github/workflows/ci-capacity-retry.yml`); rerun it if it is still red afterwards.\n\n'
            else
                printf 'The retry is spent, so the remedy is a rerun: this red is a runner shortage, not a code failure, and no card is filed for it.\n\n'
            fi
            printf 'Run: %s\n' "$run_url"
        } >>"$GITHUB_STEP_SUMMARY"
    fi
    if [ "$attempt" -lt "$CAPACITY_ATTEMPT_BUDGET" ]; then
        echo "nightly-issue: deferring to the capacity retry: ${run_url}" >&2
        return 1
    fi
    echo "nightly-issue: the capacity retry is spent; rerunning ${run_url} is the remedy" >&2
    return 0
}

mode=""
jobs_json=""
repo=""
run_url=""
commit=""
event="${GITHUB_EVENT_NAME:-}"
attempt="${GITHUB_RUN_ATTEMPT:-1}"
while [ $# -gt 0 ]; do
    case "$1" in
        --jobs-json)
            jobs_json="${2:-}"
            shift 2
            ;;
        --repo)
            repo="${2:-}"
            shift 2
            ;;
        --run-url)
            run_url="${2:-}"
            shift 2
            ;;
        --commit)
            commit="${2:-}"
            shift 2
            ;;
        --event)
            event="${2:-}"
            shift 2
            ;;
        --attempt)
            attempt="${2:-}"
            shift 2
            ;;
        --self-test)
            mode="self-test"
            shift
            ;;
        *)
            echo "nightly-issue: unknown argument '$1'" >&2
            usage
            exit 2
            ;;
    esac
done

if [ "$mode" = "self-test" ]; then
    exec bash "${SCRIPT_DIR}/nightly-issue-test.sh"
fi

if [ -z "$jobs_json" ] || [ ! -f "$jobs_json" ]; then
    echo "nightly-issue: --jobs-json is required and must exist" >&2
    usage
    exit 2
fi
if [ -z "$repo" ]; then
    echo "nightly-issue: --repo is required" >&2
    usage
    exit 2
fi
if [ -z "$run_url" ]; then
    echo "nightly-issue: --run-url is required" >&2
    usage
    exit 2
fi
case "$attempt" in
    '' | *[!0-9]* | 0)
        echo "nightly-issue: --attempt must be a positive integer, got '${attempt}'" >&2
        usage
        exit 2
        ;;
esac

report "$jobs_json" "$repo" "$run_url" "$commit" "$event" "$attempt"
