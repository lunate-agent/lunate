## MODIFIED Requirements

### Requirement: Aggregate merge gate

The CI workflow SHALL expose a single aggregate status check (`ci-ok`) that succeeds only when every
verification job the event and profile require has completed successfully and every job they do not
require was skipped, so renaming, adding, or removing a matrix leg cannot silently drop required
coverage. The repository ruleset SHALL require the aggregate check for `main` — a one-time maintainer
configuration outside the workflow's control. The aggregate SHALL report a result on every pull
request: the workflow SHALL NOT apply path filters to pull-request events. A required job that is
skipped or cancelled SHALL NOT count as success, except that once the three retries are spent (attempt four)
a macOS leg that never acquired a runner SHALL count as **not run** rather than failed: the
aggregate SHALL pass and carry the `not run (runner capacity)` note. A macOS leg that ran and failed
SHALL still fail whatever the retry count, and a cancelled Linux or Windows leg SHALL still fail. A
job that ran although the event and profile did not require it SHALL fail the aggregate, and a run
whose profile cannot be read SHALL fail rather than pass.

The required job set SHALL follow the event. A pull request SHALL require `plan`, `changes`, the
changelog fragment guard, the platform checks (full profile) or the documentation profile (docs
profile), and, on the full profile, the Ubuntu verify legs; it SHALL NOT require macOS, Windows, the
PowerShell twin or the perf leg, and their skip SHALL be a pass. A `merge_group` run SHALL require
`plan`, the tree checks and the Ubuntu verify legs (or `plan` and the tree checks for a docs batch),
and SHALL fail when the tree checks did not succeed, or when `changes`, the changelog guard, the
platform checks, the docs profile, the PowerShell twin, the perf leg or a macOS or Windows verify leg
ran, because the pull request already proved them. A push to `main`, the
nightly and a manual dispatch SHALL require the full matrix, `changes`, the platform checks, the
PowerShell twin and the docs profile skipped; the nightly SHALL also require the perf leg and a
manual dispatch SHALL require it skipped; a missing macOS leg SHALL fail them.

For a pull request, the aggregate SHALL decide from the pull request's live draft state and the live
head commit's check runs read through the GitHub API, not from the triggering run's frozen `draft`
payload or its own `needs` results. It SHALL take, for each required job, the newest attempt across
all runs on that live head. A run whose newest plan check run was skipped is a draft-payload run and
SHALL NOT count; a cancelled attempt SHALL NOT count when any other attempt of that job exists, and
SHALL never be a pass when it is the only evidence. While the live gate's required jobs are still
queued or running, the aggregate SHALL fail with `gate still running` and SHALL name those jobs; it
SHALL NOT report green and SHALL NOT turn this run's payload into a red. The live head SHALL carry a
check run for every leg of the plan's verify matrix: the aggregate SHALL take the matrix's shard
count from the legs that ran, and SHALL fail, naming each missing leg, when a shard or a whole OS leg
the plan requires has no check run at all, so a missing leg cannot count as another shard's pass.
Because the plan puts Ubuntu legs only in a pull-request matrix, the live decision SHALL require the
Ubuntu legs and SHALL NOT require a Windows or macOS leg. Rerunning an older or draft-payload run
SHALL therefore yield the live head's verdict: green when the head's ready gate passed and carried
every required leg, red when it failed or a required leg is absent. `merge_group`, push, `schedule`
and `workflow_dispatch` decisions SHALL keep the payload decision.

Five jobs are conditional. The tree checks SHALL run on a `merge_group` run and SHALL be skipped on
every other event: a skip SHALL be a pass outside a merge group, and a merge group in which the job
did not succeed SHALL fail the aggregate. The Windows PowerShell twin SHALL run on a push to `main`,
the nightly and a manual dispatch, and its skip on a pull request or a merge group SHALL be a pass.
The changelog fragment gate SHALL run on every non-draft pull request regardless of profile, and
SHALL fail when the pull request is not the release pull request and its changed paths include
`CHANGELOG.md`; its skip SHALL count as success outside a pull-request event, and a pull-request run
in which it did not succeed SHALL fail the aggregate. The `changes` job SHALL run on a pull request and on a push,
nightly or manual dispatch, and its skip SHALL be a pass only in a merge group. The dedicated perf
leg SHALL run on the nightly and on a push to `main`; it SHALL feed the nightly's verdict and SHALL
NOT feed a push's verdict, because a shared runner varies by a few percent.

#### Scenario: Aggregate green when every job passes

- **GIVEN** a pull request whose verification jobs all succeed
- **WHEN** the aggregate check runs
- **THEN** it completes green

#### Scenario: Aggregate red when a job fails or is skipped

- **GIVEN** a pull request where any required verification job fails or is skipped
- **WHEN** the aggregate check runs
- **THEN** it fails, so the merge stays blocked

#### Scenario: A pull request does not require the Windows or macOS legs

- **GIVEN** a pull request whose plan put only Ubuntu legs in its verify matrix
- **WHEN** the aggregate check runs
- **THEN** it completes green without a Windows or macOS leg and without the PowerShell twin

#### Scenario: A path-filtered leg skipped legitimately

- **GIVEN** a pull request that touches only Linux-only code
- **WHEN** the PowerShell leg is skipped because a pull request does not run the Windows twin
- **THEN** the aggregate completes green

#### Scenario: A path-filtered leg skipped illegitimately

- **GIVEN** a push to `main` that changes a PowerShell script
- **WHEN** the PowerShell leg is skipped or cancelled although the decision says it is required
- **THEN** the aggregate fails

#### Scenario: A Windows leg on a pull request is not required but is not a failure to skip

- **GIVEN** a manual dispatch run on the same live head that carried the full matrix
- **WHEN** the pull-request aggregate reads the head
- **THEN** the Windows and macOS legs are permitted, because the pull request's own matrix did not require them

#### Scenario: A merge group rejects the work the pull request proved

- **GIVEN** a `merge_group` run in which `changes`, the changelog guard, the platform checks, the docs profile or the PowerShell twin ran
- **WHEN** the aggregate check runs
- **THEN** it fails, naming the job that should have been skipped

#### Scenario: A merge group whose tree checks failed is red

- **GIVEN** a `merge_group` run whose tree checks reported a duplicate ADR number or a hand-edited spec
- **WHEN** the aggregate check runs
- **THEN** it fails and names the tree checks, so the queue rejects the batch

#### Scenario: A merge group whose tree checks were skipped is red
- **GIVEN** a `merge_group` run in which the tree-checks job was skipped
- **WHEN** the aggregate check runs
- **THEN** it fails, because the batch's own tree was never judged

#### Scenario: A merge group with a missing Ubuntu shard is red

- **GIVEN** a `merge_group` run whose Ubuntu verify matrix is missing a shard
- **WHEN** the aggregate check runs
- **THEN** it fails and names the missing shard

#### Scenario: A push without macOS legs is red

- **GIVEN** a push to `main` whose verify matrix contains no macOS leg
- **WHEN** the aggregate check runs
- **THEN** it fails, so the event that owns the three-OS coverage cannot silently drop an OS

#### Scenario: A nightly without its perf leg is red

- **GIVEN** the nightly run in which the dedicated perf leg did not succeed
- **WHEN** the aggregate check runs
- **THEN** it fails

#### Scenario: A push whose perf leg is red is not gated on it

- **GIVEN** a push to `main` whose performance measurement failed
- **WHEN** the aggregate check runs
- **THEN** the perf result does not feed the push's verdict

#### Scenario: Aggregate reports on every pull request

- **GIVEN** a pull request that touches only documentation paths
- **WHEN** CI runs for the pull request
- **THEN** the aggregate check reports a result (no path filter can leave a required check pending)

#### Scenario: Aggregate green for a prose pull request

- **GIVEN** a pull request whose changed paths are all prose and whose docs leg succeeds
- **WHEN** the aggregate check runs
- **THEN** it completes green while the full matrix legs are skipped

#### Scenario: Aggregate red when the plan is unreadable
- **GIVEN** a run whose plan job produced no usable profile
- **WHEN** the aggregate check runs
- **THEN** it fails instead of passing vacuously

#### Scenario: Aggregate red when a non-release pull request edits the changelog

- **GIVEN** a pull request that edits `CHANGELOG.md` and is not the release pull request
- **WHEN** the aggregate check runs
- **THEN** it fails, and the changelog job names `changes/<pull-request-number>.md`

#### Scenario: The release pull request's changelog edit is allowed

- **GIVEN** a pull request on `release/0.4.0` that edits `CHANGELOG.md`
- **WHEN** the aggregate check runs
- **THEN** the changelog job succeeds and the aggregate can complete green

#### Scenario: A rerun of a draft payload does not override a passed ready run (#815)

- **GIVEN** a ready run on the live head whose required jobs passed, and a newer rerun of an earlier draft-payload run whose plan skipped
- **WHEN** the rerun's aggregate check runs
- **THEN** it reads the live head, ignores the draft-payload attempt, and completes green

#### Scenario: A rerun of a draft payload does not override a failed ready run (#815)

- **GIVEN** a ready run on the live head whose required jobs failed, and a newer rerun of an earlier draft-payload run
- **WHEN** the rerun's aggregate check runs
- **THEN** it reads the live head, ignores the draft-payload attempt, and fails naming the failed required job

#### Scenario: Cancelled legs do not override the ready run (#816)

- **GIVEN** a ready run whose required legs were cancelled, a draft run beside it, and a later ready run on the same live head that passed
- **WHEN** the aggregate check runs
- **THEN** it ignores the cancelled and draft-payload attempts and completes green

#### Scenario: A re-executed ready run is judged by its newest attempt

- **GIVEN** a ready run on the live head whose required jobs passed, and a newer rerun of an older ready run that re-executed its jobs and passed as well
- **WHEN** the aggregate check runs
- **THEN** it takes the newest attempt of each required job and completes green

#### Scenario: A failed re-execution of a ready run is red

- **GIVEN** a ready run on the live head whose required jobs failed, and a newer rerun of an older ready run that re-executed its jobs and failed again
- **WHEN** the aggregate check runs
- **THEN** it takes the newest attempt of each required job and fails, naming the failed required job

#### Scenario: A ready gate with running jobs says so

- **GIVEN** a live ready pull request whose required jobs include a check run that is queued or in progress
- **WHEN** the aggregate check runs
- **THEN** it fails with `gate still running`, names those jobs, and neither reports green nor derives a red from its own payload

#### Scenario: A missing required matrix leg is red

- **GIVEN** a live ready pull request whose gate passed every leg it ran, but one shard of the plan's verify matrix has no check run on the head at all
- **WHEN** the aggregate check runs
- **THEN** it fails and names the missing leg instead of completing green on the shards that did run

#### Scenario: A whole missing OS leg is red

- **GIVEN** a live ready pull request whose gate ran no Ubuntu verify leg at all
- **WHEN** the aggregate check runs
- **THEN** it fails and names the missing Ubuntu legs, so a matrix that shrank silently cannot pass

#### Scenario: A live draft is red

- **GIVEN** a pull request that is currently a draft, even though an earlier run on the same head passed
- **WHEN** the aggregate check runs
- **THEN** it fails because the head is a draft, from the pull request's live state

#### Scenario: A merge group keeps its payload decision

- **GIVEN** a `merge_group` run
- **WHEN** the aggregate check runs
- **THEN** it decides from that run's required jobs exactly as before, not through the pull-request API path

#### Scenario: A never-acquired macOS leg passes the aggregate after the capacity budget

- **GIVEN** a completed fourth-attempt run whose only red job is `verify (macos-latest, 1/2)` concluded `cancelled` with `runner_name` empty and zero steps, while every other required job succeeded
- **WHEN** the aggregate check runs
- **THEN** it passes and carries the `not run (runner capacity)` note

#### Scenario: A macOS leg that ran and failed still fails the aggregate

- **GIVEN** a run whose `perf (macos-latest)` or `verify (macos-latest, 1/2)` job has a runner name, executed steps and conclusion `failure`, at any retry count
- **WHEN** the aggregate check runs
- **THEN** it fails and carries no capacity note

#### Scenario: A cancelled non-macOS leg still fails the aggregate

- **GIVEN** a fourth-attempt run whose `verify (windows-latest, 2/4)` or `verify (ubuntu-latest, 2/4)` job concluded `cancelled` with an empty runner name and zero steps
- **WHEN** the aggregate check runs
- **THEN** it fails, because only a never-acquired macOS leg counts as not run

#### Scenario: A never-acquired macOS leg stays red before the capacity budget is spent

- **GIVEN** an early-attempt run whose only red job is a macOS leg that never acquired a runner
- **WHEN** the aggregate check runs before the three retries are spent (attempts one to three)
- **THEN** it fails so the scheduled capacity retry can rerun the run

### Requirement: Main-run failure reporting

A red `push` run on `main` and a red nightly `schedule` run SHALL each report themselves so a failure
cannot sit unnoticed: the CI workflow SHALL run the same reporter for both events, and it SHALL read the
run's jobs and, for every job whose conclusion is red in the run's current attempt, open a `kind/bug` issue
naming the failing job and the run link, or comment on the already-open issue for that job instead of
filing a duplicate. The reporter SHALL key the duplicate check on the job's title, so a week of red runs
for the same failing job is one open card. A green run SHALL file nothing.

The reporter SHALL NOT file a card for a flake red at its first attempt: the run's failed jobs SHALL be rerun once
first, and a card SHALL be filed only for a job that is red again in that rerun. Such a card's body SHALL
name both runs — the first red attempt and the rerun — beside the failing job. A job that was red in the
first attempt and not red in the rerun SHALL file no card; when an issue for that job is already open, the
reporter SHALL comment on it with what happened at both attempts instead, and SHALL never open a second
card for that leg. The reporter SHALL read the run's jobs across attempts, so the first attempt's reds and
the rerun's are in the document it decides from, and SHALL read a document that carries no attempt
information as one attempt. A capacity red follows the capacity-retry budget below instead of this single
flake rerun.

A job that never started is not a red job of the repository's build or tests: a job whose conclusion is
`cancelled`, whose `steps` list is present and empty, and whose `runner_id` is `0` or whose `runner_name`
is present and empty was never acquired by a runner, so the reporter SHALL treat it as not red, file no
card and post no comment for it on the strength of this requirement, and SHALL name it, with the run link,
in the run's own log and job summary, so the red run is still visible even when another job of the same
run files. All conditions SHALL hold, because each alone is ambiguous: a job cancelled by a superseding
run also has no steps, and a started job can still report `runner_id: 0`. The rule SHALL NOT cover a job
that ran and did not pass: a `cancelled` job that reached at least one step, a `failure`, a `timed_out`
and every other red conclusion SHALL still file, and a job whose `steps` list is missing, or whose runner
identity is absent in both fields or unreadable, SHALL be treated as red, so the rule fails closed instead
of passing on a document it cannot read.

The two jobs whose result is derived from the others' results — the `ci-ok` aggregate and this
reporter — SHALL NOT be opened as a card or commented on when the run also holds a red job that ran and is
neither of those, because that job's card already names the failure the derived job restates; the reporter
SHALL name the derived red it did not file, with the run link, in the run's own log instead. When the run's
only red jobs that ran are the derived ones, the aggregate's card SHALL still be filed, because then
nothing else in the run speaks for the gate. A derived job that never started keeps the never-started rule
above: it is named, not filed, like any other abandoned job.

A run whose red jobs never reached a machine SHALL be a capacity red, not a code red: GitHub cancels a
job when it never acquires a hosted runner for it, so nothing the repository builds or tests has run and
no step exists to triage. The two jobs whose result is derived from the others' — the `ci-ok` aggregate
and this reporter — SHALL be allowed beside the abandoned jobs, because they fail exactly because a leg
did not succeed; they SHALL NOT be named as abandoned jobs themselves, and no card and no comment SHALL
be produced for them as part of a capacity red. One red job that ran and is neither of those SHALL make
the run an ordinary red.

The reporter SHALL NOT open a card for a capacity red, in any attempt: it SHALL record the abandoned jobs
and what it saw in the run's job summary, SHALL fail while the capacity retry budget is unspent, because
the retry reruns only failed jobs and the reporter has to be one of them to observe the retry, and SHALL
succeed at the budget with the summary naming the rerun as the remedy. The pipeline SHALL retry a capacity
red's failed jobs up to three retries (four attempts in all), two hours apart, through a scheduled re-check that reads recent
completed CI and release-smoke runs and their jobs, because GitHub has no native delayed rerun and a
two-hour gap cannot be a sleep inside a job. The attempt count SHALL be held in GitHub's `run_attempt` on
the run, and a retry SHALL start only after at least two hours since the prior attempt's jobs completed.
The retry SHALL be limited to a `push` to `main`, the nightly, and release smoke dispatches from the
events that run the full matrix and that this requirement reports on. The budget SHALL be three retries after
the initial run: the fourth attempt SHALL be the last, and a run at its fourth attempt SHALL NOT be
retried again, so a runner shortage costs at most three extra attempts rather than a loop. A red job that ran SHALL NEVER be retried
this way, so no failure that executed is retried away.

Once the three retries are spent (attempt four), a macOS leg whose job never acquired a runner SHALL count
as **not run**, not failed: `ci-ok` and the release smoke gate SHALL pass, carrying the
`not run (runner capacity)` note, and the release record SHALL read `macOS smoke not run: capacity` instead
of `smoke: blocked`. A macOS leg that ran and failed SHALL still block, whatever the retry count, and a
cancelled Linux or Windows leg SHALL still fail, because those are the branch's problem rather than a
runner supply gap.

A red run with at least one job that ran and did not pass SHALL be a flake red, and the pipeline SHALL
rerun its failed jobs once, from a workflow triggered when the run completes, on a `push` to `main` and
the nightly with its own budget of one rerun, because a runner flake and an infrastructure hiccup are
cleared by a rerun far more often than by a change in this repository. The flake retry's decision SHALL be
the complement of the capacity-retry decision, so the two are disjoint and a run is retried by at most one
of them: a capacity red SHALL be retried only by the capacity retry and SHALL NOT be retried by the flake
retry, and a flake red SHALL be retried only by the flake retry and SHALL NOT be retried by the capacity
retry. The reporter SHALL NOT open a card for a flake red at the first attempt: it SHALL record the red
jobs and what it saw in the run's job summary, SHALL fail while its rerun budget is unspent — because the
retry reruns only failed jobs, and the reporter has to be one of them to observe the rerun — and at that
budget SHALL file the cards the rerun's reds call for. A failed job that ran SHALL NEVER be filed before
its rerun, so no executed failure is reported until a rerun has had the chance to clear it.

The issue SHALL be placed in the lowest-numbered open milestone whose title is a version
(`MAJOR.MINOR.PATCH`), read from the GitHub API so the rule works on a GitHub runner from repository
state alone. A release closes its milestone, so the next lowest open version becomes the target without
a code change, and a `backlog` or any other non-version milestone SHALL never be selected. When no
version milestone is open, the card SHALL still be filed and the reporter SHALL say it filed the card
without a milestone.

The reporter SHALL add `area/tui` or `area/core` from the failing test's project only when the project,
its namespace and the failing test decide it: a test in the `Lunate.Tui` project is `area/tui`, a test
in the `Lunate.Coding` project is `area/tui` when its test source names the `Lunate.Tui` namespace and
`area/core` otherwise, and a card whose red job names no failing test, names a test in another project,
or names failing tests that disagree SHALL carry neither area label instead of a guess. The reporter
SHALL pass an area label only when the repository's label set has it, and SHALL file the card unlabelled
when it does not.

A card's body SHALL name the failing job and the run link and, when the run's jobs document and the job's
log give them, the step that failed and the failing tests. Because the card is filed only at the rerun,
its prose SHALL say that the run was rerun once before the card was filed and the failure persisted. Its
acceptance prose SHALL name only what the card's worker can carry out, and an instruction that only a
person can carry out — rerunning the run and commenting what was seen instead of opening a second card —
SHALL be written under its own `## Maintainer steps` heading after that prose, never inside it, because a
sandboxed worker can neither rerun a run nor comment on one, and a card that asks it to is a card that
parks on a person.

#### Scenario: A red push run files a card naming the job

- **GIVEN** a `push` run on `main` in which `verify (macos-latest, 1/2)` failed in the first attempt and again in the rerun
- **WHEN** the reporter runs at the second attempt
- **THEN** it opens a `kind/bug` issue whose title names `verify (macos-latest, 1/2)` and whose body carries the run link, the first red attempt and the rerun

#### Scenario: A red nightly files a card naming the job

- **GIVEN** a nightly run in which `verify (windows-latest, 2/4)` failed in the first attempt and again in the rerun
- **WHEN** the reporter runs at the second attempt
- **THEN** it opens a `kind/bug` issue whose title names `verify (windows-latest, 2/4)` and whose body carries the first red attempt and the rerun

#### Scenario: A flake that passes on the rerun files no card

- **GIVEN** a red run in which `perf (macos-latest)` failed in the first attempt and passed in the rerun
- **WHEN** the reporter runs at the second attempt
- **THEN** it opens no card, and the run's log and job summary say the leg passed on the rerun

#### Scenario: A flake that passes on the rerun comments on the open card

- **GIVEN** a red run in which `perf (macos-latest)` failed in the first attempt, passed in the rerun, and an open issue already names that job
- **WHEN** the reporter runs at the second attempt
- **THEN** it comments on that issue with the first red attempt and the rerun and creates no second card

#### Scenario: A flake that persists files one card naming both runs

- **GIVEN** a `push` run on `main` in which `perf (macos-latest)` failed at 376 ms in the first attempt and failed again in the rerun
- **WHEN** the reporter runs at the second attempt
- **THEN** it files exactly one card for `perf (macos-latest)` whose body names the first red attempt and the rerun and says the run was rerun once before the card was filed

#### Scenario: A red job that ran is rerun once before anything is filed

- **GIVEN** a red `push` run on `main` in which `verify (ubuntu-latest, 1/4)` ran and failed
- **WHEN** the reporter runs at the run's first attempt
- **THEN** it files no card, names the red job and the rerun in the run's job summary, and the run's failed jobs are rerun once by the flake retry

#### Scenario: A job that ran is never retried away

- **GIVEN** a red run in which at least one red job started a step and failed in the first attempt and again in the rerun
- **WHEN** the reporter and the retry decisions run
- **THEN** the run's failed jobs are rerun once before the card is filed, and that job's card is filed at the second attempt, so a failure that persists is never retried away

#### Scenario: The flake retry and the capacity retry never retry the same run

- **GIVEN** a red `push` run on `main` at its first attempt
- **WHEN** the reporter and both retry decisions run
- **THEN** a capacity red is handled only by the capacity retry, a red with a job that ran is handled only by the flake retry, the flake retry reruns no run at its second attempt, and the capacity retry stops at its fourth attempt

#### Scenario: A job no runner ever acquired files nothing (#922)

- **GIVEN** a `push` run on `main` whose `perf (macos-latest)` job concluded `cancelled` with `runner_id: 0` and an empty `steps` list, because the hosted runner was never acquired after multiple attempts
- **WHEN** the reporter runs
- **THEN** it files no card and posts no comment for that job, and the run's log names the job and the run link

#### Scenario: A run whose only red jobs never started files nothing

- **GIVEN** a push run in which every red job concluded `cancelled` with `runner_id: 0` and an empty `steps` list
- **WHEN** the reporter runs
- **THEN** it creates and comments on no issue, and the run's log says the jobs never got a runner and that a rerun is the remedy

#### Scenario: A cancellation that started stays red

- **GIVEN** a nightly run whose `verify (macos-latest, 2/2)` job concluded `cancelled` after reaching its first step, and a push run whose `perf (macos-latest)` job concluded `cancelled` with no `steps` field at all
- **WHEN** the reporter runs on each after the rerun
- **THEN** both file a card, because neither is evidence of a job that never started

#### Scenario: A cancellation that held a runner stays red

- **GIVEN** a job concluded `cancelled` with an empty `steps` list and `runner_id: 7`, as a superseding run leaves it, and a job concluded `cancelled` with an empty `steps` list and no `runner_id` at all
- **WHEN** the reporter runs on each after the rerun
- **THEN** both file a card, because an empty step list alone is not evidence that a runner was acquired

#### Scenario: The aggregate is not filed beside the leg it restates (#1002)

- **GIVEN** a push run on `main` in which `verify-powershell (windows)` failed and `ci-ok` failed because that required leg did not succeed, in the first attempt and again in the rerun
- **WHEN** the reporter runs at the second attempt
- **THEN** it files exactly one card, naming `verify-powershell (windows)`, and the run's log names `ci-ok` together with the run link

#### Scenario: The aggregate's card is filed when it is the run's only red

- **GIVEN** a push run on `main` in which every leg the plan required succeeded and `ci-ok` concluded `failure` in the first attempt and again in the rerun
- **WHEN** the reporter runs at the second attempt
- **THEN** it files a card naming `ci-ok`, because nothing else in the run explains the gate's red

#### Scenario: A real failure beside an unstarted job still files

- **GIVEN** a push run in which `verify (macos-latest, 1/2)` concluded `cancelled` with `runner_id: 0` and an empty `steps` list and `verify (windows-latest, 2/4)` failed, in the first attempt and again in the rerun
- **WHEN** the reporter runs at the second attempt
- **THEN** it files exactly one card, naming `verify (windows-latest, 2/4)`, and the run's log names `verify (macos-latest, 1/2)` together with the run link

#### Scenario: A leg that never acquired a runner is retried, not reported

- **GIVEN** a `push` run on `main` in which `verify (macos-latest, 1/2)` and `perf (macos-latest)` were cancelled before any step started, and every job that ran succeeded
- **WHEN** the reporter runs at the run's first attempt
- **THEN** it opens no card, names the abandoned legs in the run's job summary, and the run's failed jobs are retried by the capacity retry after two hours

#### Scenario: A capacity retry waits two hours and the third attempt is last

- **GIVEN** a capacity red at attempt one, two or three whose last job completed less than two hours ago, and a capacity red at attempt four
- **WHEN** the retry decision and scheduled re-check run
- **THEN** the early run is not yet retried, a capacity red at attempt one, two or three whose last attempt completed over two hours ago is retried, and the fourth attempt is never retried again

#### Scenario: A leg that ran is never retried by the capacity retry

- **GIVEN** a red run whose jobs document contains any red job that executed steps, at any attempt count
- **WHEN** the capacity retry decision runs
- **THEN** it stops and the run is never rerun by the capacity retry

#### Scenario: A capacity red that survives the retry names the rerun and files nothing

- **GIVEN** the fourth attempt of that run in which the same legs were cancelled before any step started
- **WHEN** the reporter runs at the fourth attempt
- **THEN** it opens and comments on no card, and the run's job summary says the retry is spent and that a rerun is the remedy

#### Scenario: A never-acquired macOS leg counts as not run at the spent budget

- **GIVEN** a fourth-attempt run whose only red job is a macOS job concluded `cancelled` with `runner_name` empty and zero steps, and a smoke run in the same shape
- **WHEN** `ci-ok` and the smoke gate run
- **THEN** both pass carrying the `not run (runner capacity)` note and the release record reads `macOS smoke not run: capacity`

#### Scenario: A macOS leg that ran and failed still blocks at any retry count

- **GIVEN** a run whose macOS job has a runner name, executed steps and conclusion `failure`, at any attempt count
- **WHEN** `ci-ok` and the smoke gate run
- **THEN** both fail and carry no capacity note

#### Scenario: The derived jobs are never named as abandoned legs

- **GIVEN** a capacity red in which `ci-ok` and `red-main-issue` are red because the abandoned legs did not succeed
- **WHEN** the reporter runs
- **THEN** the run's job summary names neither job, and neither `CI failed: ci-ok` nor `CI failed: red-main-issue` is filed

#### Scenario: A leg that never started is named beside the card a run files

- **GIVEN** a red run in which `verify (macos-latest, 1/2)` was cancelled before any step started and `verify (ubuntu-latest, 2/4)` started a step and failed in the first attempt and again in the rerun
- **WHEN** the reporter runs at the second attempt
- **THEN** it files the card for `verify (ubuntu-latest, 2/4)` and the run's job summary names `verify (macos-latest, 1/2)` with the run link

#### Scenario: The card takes the lowest open version milestone

- **GIVEN** the open milestones `0.6.0`, `0.5.0` and `backlog`
- **WHEN** the reporter files a card
- **THEN** the card is placed in `0.5.0`, and after a release closes `0.5.0` the next card takes `0.6.0`

#### Scenario: A card is filed without a milestone when no version is open

- **GIVEN** only `backlog` is open
- **WHEN** the reporter files a card
- **THEN** the card is filed without a milestone and the run says so, rather than landing in `backlog`

#### Scenario: The area label follows the failing test's project

- **GIVEN** a red verify job whose log names `Lunate.Coding.Tests.InteractiveSessionThemeFileTests.An_unknown_token_warns_and_the_built_in_theme_stands`
- **WHEN** the reporter files the card
- **THEN** the card carries `kind/bug` and `area/tui`, and a card for a coding test whose source names no `Lunate.Tui` namespace carries `area/core`

#### Scenario: No area label when the project does not decide it

- **GIVEN** a red job that names no failing test, names a test in another project, or names failing tests that disagree
- **WHEN** the reporter files the card
- **THEN** the card carries `kind/bug` and no area label

#### Scenario: An open card is reused instead of duplicated

- **GIVEN** an open issue whose title already names the failing job
- **WHEN** the next red run's reporter runs after the rerun
- **THEN** it comments on that issue and creates no second one

#### Scenario: A green nightly files nothing

- **GIVEN** a run in which every job succeeded
- **WHEN** the reporter runs, on a push or the nightly
- **THEN** it creates and comments on no issue

#### Scenario: A card's person-only instruction is a maintainer step

- **GIVEN** any red job the reporter files a card for
- **WHEN** it writes the card body
- **THEN** the triage paragraph names the job, the run link and the failing step, and the instruction to rerun the run and comment what was seen is under a `## Maintainer steps` heading after it, not in the prose above it
