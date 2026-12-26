"""Pins the flake retry (#1072): a red `main` run is rerun once before its reporting files anything.

`perf (macos-latest)` went red in run 46380909002 on `52ebe30734` at 376 ms on a busy pool — a measurement
the same job had passed on a retry in the run before — and it was filed as #1069. The reporter now files
nothing at a red run's first attempt: it names the red jobs in the run summary and fails, and
`.github/workflows/ci-flake-retry.yml` requests one rerun of the run's failed jobs. The card is filed at
the rerun, names both attempts, and a leg the rerun cleared files no card but comments on the open card for
it. The flake decision is the capacity decision's complement, so `ci-capacity-retry.yml` and this workflow
can never both rerun one run.

These tests read the workflows and the reporter as text, like `test_ci_capacity_retry.py`: there is no YAML
parser in the gate's Python, and the assertions are about wiring — which trigger, which run, which
permission, which decision, which budget. The pure decisions are exercised directly.
"""

import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = REPOSITORY_ROOT / ".github" / "workflows" / "ci-flake-retry.yml"
CAPACITY_WORKFLOW = REPOSITORY_ROOT / ".github" / "workflows" / "ci-capacity-retry.yml"
CI = REPOSITORY_ROOT / ".github" / "workflows" / "ci.yml"
REPORTER = REPOSITORY_ROOT / "scripts" / "nightly-issue.sh"
TRIAGE = REPOSITORY_ROOT / "scripts" / "ci-issue-triage"

RETRY_JOB = "gh api -X POST \"repos/${GITHUB_REPOSITORY}/actions/runs/${RUN_ID}/rerun-failed-jobs\""

FLAKE_RED = {
    "id": 1,
    "name": "perf (macos-latest)",
    "conclusion": "failure",
    "run_attempt": 1,
    "runner_id": 1000009801,
    "steps": [{"name": "Startup budget (dedicated measurement)", "conclusion": "failure"}],
}
ABANDONED = {
    "id": 2,
    "name": "verify (macos-latest, 1/2)",
    "conclusion": "cancelled",
    "run_attempt": 1,
    "runner_id": 0,
    "steps": [],
}
DERIVED = {
    "id": 3,
    "name": "ci-ok",
    "conclusion": "failure",
    "run_attempt": 1,
    "runner_id": 1000009802,
    "steps": [{"name": "Every required job succeeded", "conclusion": "failure"}],
}
GREEN = {
    "id": 4,
    "name": "verify (ubuntu-latest, 1/4)",
    "conclusion": "success",
    "run_attempt": 1,
    "runner_id": 1000009803,
    "steps": [{"name": "Verify (bash)", "conclusion": "success"}],
}


def without_comments(text: str) -> str:
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))


def text_of(path: Path) -> str:
    return without_comments(path.read_text(encoding="utf-8"))


def triage_module():
    loader = SourceFileLoader("ci_issue_triage", str(TRIAGE))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def jobs_document(jobs: list) -> Path:
    handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
    with handle:
        json.dump({"jobs": jobs}, handle)
    return Path(handle.name)


def decision(function, jobs: list, attempt: int | None = None) -> str:
    """What a pure decision prints for one jobs document."""
    path = jobs_document(jobs)
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            if attempt is None:
                function(path)
            else:
                function(path, attempt)
    finally:
        path.unlink()
    return out.getvalue().strip()


def lines(function, jobs: list, attempt: int) -> list:
    """The `id<TAB>name` lines a pure decision prints, as names."""
    path = jobs_document(jobs)
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            function(path, attempt)
    finally:
        path.unlink()
    return [line.split("\t", 1)[1] for line in out.getvalue().splitlines()]


class FlakeRetryWorkflowTests(unittest.TestCase):
    def test_the_retry_waits_for_the_run_to_complete(self) -> None:
        text = text_of(WORKFLOW)

        self.assertIn("workflow_run:", text)
        self.assertIn("workflows: [CI]", text)
        self.assertIn("types: [completed]", text)

    def test_only_a_red_run_on_the_full_matrix_events_is_retried(self) -> None:
        text = text_of(WORKFLOW)

        self.assertIn("github.event.workflow_run.conclusion == 'failure'", text)
        self.assertIn("github.event.workflow_run.event == 'push'", text)
        self.assertIn("github.event.workflow_run.event == 'schedule'", text)
        self.assertIn("github.event.workflow_run.head_branch == 'main'", text)
        # A pull request or a merge group must never reach it: neither runs macOS, and both are
        # re-triggered by a push.
        self.assertNotIn("pull_request", text)
        self.assertNotIn("merge_group", text)

    def test_the_budget_is_one_retry(self) -> None:
        text = text_of(WORKFLOW)

        self.assertIn("github.event.workflow_run.run_attempt < 2", text)

    def test_the_retry_is_the_run_it_was_triggered_by(self) -> None:
        text = text_of(WORKFLOW)

        self.assertIn(RETRY_JOB, text)
        self.assertIn("RUN_ID: ${{ github.event.workflow_run.id }}", text)
        # `rerun` (all jobs) would repeat the green Ubuntu and Windows work; only the failures are retried.
        self.assertNotIn("/rerun\"", text)

    def test_the_rerun_call_needs_and_declares_actions_write(self) -> None:
        text = text_of(WORKFLOW)

        self.assertIn("actions: write", text)
        self.assertIn("permissions:", text)

    def test_the_decision_is_the_triage_decision(self) -> None:
        """One predicate: the workflow calls the decision the triage module owns, never its own copy."""
        text = text_of(WORKFLOW)

        self.assertIn("python3 scripts/ci-issue-triage --flake-json", text)
        self.assertIn("--flake-json", text_of(TRIAGE))
        # The reporter defers every red that is not a capacity red, so it needs no flake decision of its
        # own; it must not grow a second one that could disagree.
        self.assertNotIn("--flake-json", text_of(REPORTER))

    def test_the_two_retries_are_disjoint_and_never_double_retry(self) -> None:
        flake = text_of(WORKFLOW)
        capacity = text_of(CAPACITY_WORKFLOW)

        # The capacity retry keeps its own decision and never looks at the flake one.
        self.assertIn("--retry-decision-json", capacity)
        self.assertNotIn("--flake-json", capacity)
        self.assertIn("--flake-json", flake)
        self.assertNotIn("--capacity-json", flake)
        # The flake rerun stops at attempt two; the capacity retry is scheduled and checks its own
        # three-attempt budget before acting, so one run is handed to exactly one of them.
        self.assertIn("github.event.workflow_run.run_attempt < 2", flake)
        self.assertNotIn("workflow_run:", capacity)
        self.assertIn("schedule:", capacity)


class FlakeDecisionTests(unittest.TestCase):
    def test_a_red_that_ran_is_a_flake_and_never_a_capacity_red(self) -> None:
        triage = triage_module()

        self.assertEqual(decision(triage.capacity_red, [FLAKE_RED, GREEN]), "")
        self.assertEqual(decision(triage.flake_red, [FLAKE_RED, GREEN]), "flake")

    def test_a_capacity_red_is_never_a_flake(self) -> None:
        triage = triage_module()

        self.assertEqual(decision(triage.capacity_red, [ABANDONED, GREEN]), "capacity")
        self.assertEqual(decision(triage.flake_red, [ABANDONED, GREEN]), "")

    def test_a_derived_only_red_is_a_flake_so_it_is_rerun_too(self) -> None:
        triage = triage_module()

        self.assertEqual(decision(triage.capacity_red, [DERIVED, GREEN]), "")
        self.assertEqual(decision(triage.flake_red, [DERIVED, GREEN]), "flake")

    def test_a_green_run_is_neither(self) -> None:
        triage = triage_module()

        self.assertEqual(decision(triage.capacity_red, [GREEN]), "")
        self.assertEqual(decision(triage.flake_red, [GREEN]), "")

    def test_the_decisions_are_complementary_wherever_a_red_exists(self) -> None:
        triage = triage_module()

        for jobs in ([FLAKE_RED], [ABANDONED], [DERIVED], [FLAKE_RED, ABANDONED, DERIVED, GREEN]):
            with self.subTest(jobs=[job["name"] for job in jobs]):
                reds = {decision(triage.capacity_red, jobs), decision(triage.flake_red, jobs)} - {""}
                self.assertEqual(len(reds), 1, "exactly one retry owns a red run")


class AttemptScopedDecisionTests(unittest.TestCase):
    def test_the_reds_of_the_rerun_are_not_the_first_attempt_s(self) -> None:
        triage = triage_module()
        rerun_green = dict(FLAKE_RED, id=5, conclusion="success", run_attempt=2)
        rerun_red = dict(FLAKE_RED, id=6, run_attempt=2)

        self.assertEqual(decision(triage.flake_red, [FLAKE_RED, rerun_green], attempt=2), "")
        self.assertEqual(decision(triage.flake_red, [FLAKE_RED, rerun_red], attempt=2), "flake")
        self.assertEqual(decision(triage.capacity_red, [FLAKE_RED, rerun_green], attempt=2), "")

    def test_a_document_without_attempt_fields_is_one_attempt(self) -> None:
        triage = triage_module()
        flat = [{key: value for key, value in FLAKE_RED.items() if key != "run_attempt"}]

        self.assertEqual(decision(triage.flake_red, flat, attempt=2), "flake")

    def test_a_leg_the_rerun_cleared_is_reported_and_one_it_did_not_is_not(self) -> None:
        triage = triage_module()
        cleared = dict(FLAKE_RED, id=7, conclusion="success", run_attempt=2)
        still_red = dict(FLAKE_RED, id=8, run_attempt=2)

        self.assertEqual(lines(triage.flaked_jobs, [FLAKE_RED, cleared], 2), ["perf (macos-latest)"])
        self.assertEqual(lines(triage.flaked_jobs, [FLAKE_RED, still_red], 2), [])

    def test_an_abandoned_or_derived_leg_is_never_a_cleared_leg(self) -> None:
        triage = triage_module()
        abandoned_cleared = dict(ABANDONED, id=9, conclusion="success", run_attempt=2)
        derived_cleared = dict(DERIVED, id=10, conclusion="success", run_attempt=2)

        self.assertEqual(lines(triage.flaked_jobs, [ABANDONED, abandoned_cleared], 2), [])
        self.assertEqual(lines(triage.flaked_jobs, [DERIVED, derived_cleared], 2), [])

    def test_a_leg_absent_from_the_rerun_is_not_a_pass(self) -> None:
        triage = triage_module()
        other = dict(GREEN, id=11, run_attempt=2)

        self.assertEqual(lines(triage.flaked_jobs, [FLAKE_RED, other], 2), [])

    def test_a_one_attempt_document_clears_nothing(self) -> None:
        triage = triage_module()
        flat = [{key: value for key, value in FLAKE_RED.items() if key != "run_attempt"}]

        self.assertEqual(lines(triage.flaked_jobs, flat, 2), [])


class ReporterDeferralTests(unittest.TestCase):
    def test_the_reporter_defers_below_the_budget_and_files_at_it(self) -> None:
        reporter = text_of(REPORTER)

        self.assertIn("RETRY_BUDGET=2", reporter)
        self.assertIn('[ "$attempt" -lt "$RETRY_BUDGET" ]', reporter)
        self.assertIn("defer_flake_red", reporter)
        self.assertIn("report_flaked", reporter)
        # The deferral fails the job so `rerun-failed-jobs` includes the reporter in the rerun.
        self.assertIn("return 1", reporter)

    def test_the_card_names_both_attempts(self) -> None:
        reporter = text_of(REPORTER)

        self.assertIn("/attempts/", reporter)

    def test_the_reporter_reads_every_attempt(self) -> None:
        ci = text_of(CI)

        self.assertIn("filter=all", ci)
        self.assertIn("--attempt", text_of(REPORTER))


if __name__ == "__main__":
    unittest.main()
