"""Pins the runner-capacity retry (#923) and its three-retry two-hour budget (#1230).

Run 43904858046 went red on `main` without a step failing: `verify (macos-latest, 1/2)` and
`perf (macos-latest)` were cancelled before their first step because GitHub never acquired a hosted
macOS arm64 runner for them. The reporter names such a red in the run summary and defers it to
`.github/workflows/ci-capacity-retry.yml`, which reruns the run's failed jobs for a capacity red.

The budget is three retries (four attempts in all), at least two hours apart, paced by a scheduled
re-check that holds the attempt count in GitHub's `run_attempt`. Only capacity-cancelled legs are
retried; a leg that ran and failed returns `stop` at any attempt count, and the fourth attempt is the
last. Once the three retries are spent, `ci-ok` and the release smoke gate treat a never-acquired
macOS job as not run, passing with the
`not run (runner capacity)` note and the release-record line `macOS smoke not run: capacity`.

Run 51755591381 (smoke cancelled `smoke (macos-latest)`) and run 51784181530 (CI cancelled
`verify (macos-latest, 1/2)` while `2/2` and `perf (macos-latest)` ran) are the captured jobs fixtures.
"""

import contextlib
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = REPOSITORY_ROOT / ".github" / "workflows" / "ci-capacity-retry.yml"
FLAKE_WORKFLOW = REPOSITORY_ROOT / ".github" / "workflows" / "ci-flake-retry.yml"
CI = REPOSITORY_ROOT / ".github" / "workflows" / "ci.yml"
SMOKE = REPOSITORY_ROOT / ".github" / "workflows" / "smoke.yml"
REPORTER = REPOSITORY_ROOT / "scripts" / "nightly-issue.sh"
TRIAGE = REPOSITORY_ROOT / "scripts" / "ci-issue-triage"
CI_OK = REPOSITORY_ROOT / "scripts" / "ci-ok.sh"
SMOKE_GATE = REPOSITORY_ROOT / "scripts" / "smoke-gate"
FIXTURES = REPOSITORY_ROOT / "tests" / "fixtures" / "capacity-retry"

RETRY_JOB = "gh api -X POST \\\n              \"repos/${GITHUB_REPOSITORY}/actions/runs/${run_id}/rerun-failed-jobs\""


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


def decision(function, jobs, attempts_spent: int) -> str:
    """What a pure decision prints for one jobs document path or job list."""
    temporary = not isinstance(jobs, (str, Path))
    path = jobs_document(jobs) if temporary else Path(jobs)
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            function(path, attempts_spent)
    finally:
        if temporary:
            path.unlink()
    return out.getvalue().strip()


class CapacityRetryWorkflowTests(unittest.TestCase):
    def test_the_retry_is_a_scheduled_recheck_not_a_delayed_sleep(self) -> None:
        text = text_of(WORKFLOW)

        self.assertIn("schedule:", text)
        self.assertIn("cron: '*/15 * * * *'", text)
        self.assertNotIn("workflow_run:", text)
        self.assertNotIn("sleep ", text)

    def test_the_recheck_scans_ci_and_smoke_on_the_full_matrix_events(self) -> None:
        text = text_of(WORKFLOW)

        self.assertIn("ci.yml smoke.yml", text)
        self.assertIn('event not in ("push", "schedule")', text)
        self.assertIn('event != "workflow_dispatch"', text)
        self.assertIn('run.get("head_branch") != "main"', text)
        self.assertIn("actions/runs/${run_id}/jobs?per_page=100&filter=all", text)

    def test_the_budget_is_three_retries_and_held_in_run_attempt(self) -> None:
        triage = triage_module()
        text = text_of(WORKFLOW)

        self.assertEqual(triage.CAPACITY_ATTEMPT_BUDGET, 4)
        self.assertIn('run.get("run_attempt")', text)
        self.assertIn("attempt >= 4", text)
        self.assertIn("--attempts-spent", text)
        self.assertNotIn("run_attempt < 2", text)

    def test_the_retry_is_paced_two_hours_from_the_prior_attempt(self) -> None:
        triage = triage_module()
        text = text_of(WORKFLOW)

        self.assertEqual(triage.CAPACITY_RETRY_DELAY_SECONDS, 7200)
        self.assertIn("--retry-due-json", text)
        self.assertIn("--fallback-time", text)
        self.assertIn("two-hour gap", text)

    def test_the_retry_reruns_failed_jobs_not_every_job(self) -> None:
        text = text_of(WORKFLOW)

        self.assertIn(RETRY_JOB, text)
        self.assertNotIn("/rerun\"", text)

    def test_the_rerun_call_needs_and_declares_actions_write(self) -> None:
        text = text_of(WORKFLOW)

        self.assertIn("actions: write", text)
        self.assertIn("permissions:", text)
        self.assertIn("cancel-in-progress: false", text)

    def test_the_decision_is_the_reporters_decision(self) -> None:
        """One predicate: the workflow and the reporter cannot disagree about capacity."""
        workflow = text_of(WORKFLOW)
        reporter = text_of(REPORTER)

        self.assertIn("python3 scripts/ci-issue-triage --retry-decision-json", workflow)
        self.assertIn("--attempts-spent", workflow)
        self.assertIn("--capacity-json", reporter)
        self.assertIn("CAPACITY_ATTEMPT_BUDGET=4", reporter)

    def test_the_derived_job_names_are_the_workflow_job_names(self) -> None:
        triage = triage_module()
        ci = text_of(CI)
        smoke = text_of(SMOKE)

        self.assertTrue(triage.DERIVED_JOBS, "the predicate must ignore the derived gate jobs")
        for name in triage.DERIVED_JOBS:
            self.assertTrue(
                f"name: {name}\n" in ci + "\n" or f"name: {name}\n" in smoke + "\n",
                f"{name} is not a job in ci.yml or smoke.yml",
            )

    def test_the_reporter_keeps_flake_budget_one_rerun_and_capacity_budget_three_retries(self) -> None:
        reporter = text_of(REPORTER)

        self.assertIn("RETRY_BUDGET=2", reporter)
        self.assertIn("CAPACITY_ATTEMPT_BUDGET=4", reporter)
        self.assertIn('[ "$attempt" -lt "$CAPACITY_ATTEMPT_BUDGET" ]', reporter)

    def test_the_summary_names_the_abandoned_legs_and_no_derived_job(self) -> None:
        """`ci-ok` and the reporter restate the others' results, so they are never an abandoned leg."""
        reporter = text_of(REPORTER)
        triage = triage_module()
        path = jobs_document(
            [
                {"id": "1", "name": "verify (macos-latest, 1/2)", "conclusion": "cancelled", "runner_id": 0, "steps": []},
                {"id": "2", "name": "perf (macos-latest)", "conclusion": "cancelled", "runner_id": 0, "steps": []},
                {"id": "3", "name": "ci-ok", "conclusion": "cancelled", "runner_id": 0, "steps": []},
                {"id": "4", "name": "red-main-issue", "conclusion": "cancelled", "runner_id": 0, "steps": []},
            ]
        )
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                triage.abandoned_jobs(path)
        finally:
            path.unlink()

        self.assertIn("--abandoned-json", reporter)
        named = [line.split("\t", 1)[1] for line in out.getvalue().splitlines()]
        self.assertEqual(named, ["verify (macos-latest, 1/2)", "perf (macos-latest)"])


class RetryDecisionTests(unittest.TestCase):
    def test_the_smoke_run_fixture_retries_until_three_retries_are_spent(self) -> None:
        triage = triage_module()
        jobs = str(FIXTURES / "51755591381" / "jobs.json")

        self.assertEqual(decision(triage.retry_decision, jobs, 1), "retry")
        self.assertEqual(decision(triage.retry_decision, jobs, 2), "retry")
        self.assertEqual(decision(triage.retry_decision, jobs, 3), "retry")
        self.assertEqual(decision(triage.retry_decision, jobs, 4), "stop")

    def test_the_ci_run_fixture_retries_until_three_retries_are_spent(self) -> None:
        triage = triage_module()
        jobs = str(FIXTURES / "51784181530" / "jobs.json")

        self.assertEqual(decision(triage.retry_decision, jobs, 1), "retry")
        self.assertEqual(decision(triage.retry_decision, jobs, 2), "retry")
        self.assertEqual(decision(triage.retry_decision, jobs, 3), "retry")
        self.assertEqual(decision(triage.retry_decision, jobs, 4), "stop")

    def test_a_leg_that_ran_and_failed_is_never_retried_at_any_attempt_count(self) -> None:
        triage = triage_module()
        jobs = str(FIXTURES / "final-macos-ran-failed" / "jobs.json")

        for attempts in (1, 2, 3, 4, 5):
            with self.subTest(attempts=attempts):
                self.assertEqual(decision(triage.retry_decision, jobs, attempts), "stop")

    def test_a_ran_failure_beside_an_abandoned_leg_stops_the_retry(self) -> None:
        triage = triage_module()
        jobs = [
            {"id": "1", "name": "verify (macos-latest, 1/2)", "conclusion": "cancelled", "runner_id": 0, "steps": []},
            {
                "id": "2",
                "name": "verify (windows-latest, 2/4)",
                "conclusion": "failure",
                "runner_id": 4,
                "steps": [{"name": "Run the gate", "conclusion": "failure"}],
            },
        ]

        self.assertEqual(decision(triage.retry_decision, jobs, 1), "stop")

    def test_the_retry_waits_two_hours_after_the_prior_attempt_completed(self) -> None:
        triage = triage_module()
        jobs = str(FIXTURES / "51784181530" / "jobs.json")

        self.assertFalse(triage.retry_due(jobs, 1, "2026-12-25T13:21:59Z"))
        self.assertTrue(triage.retry_due(jobs, 1, "2026-12-25T13:22:00Z"))
        self.assertTrue(triage.retry_due(jobs, 1, "2026-12-25T13:27:00Z"))


class NotRunDecisionTests(unittest.TestCase):
    def test_a_never_acquired_macos_job_is_not_run_once_the_budget_is_spent(self) -> None:
        triage = triage_module()
        jobs = str(FIXTURES / "final-macos-never-acquired" / "jobs.json")

        names = [
            job["name"] for job in triage.capacity_not_run_jobs(jobs, 4, 4)
        ]
        self.assertEqual(names, ["verify (macos-latest, 1/2)"])
        for attempts in (1, 2, 3):
            with self.subTest(attempts=attempts):
                self.assertEqual(triage.capacity_not_run_jobs(jobs, attempts, attempts), [])

    def test_the_captured_fixture_has_an_empty_runner_name_and_zero_steps(self) -> None:
        data = json.loads((FIXTURES / "final-macos-never-acquired" / "jobs.json").read_text())
        job = next(job for job in data["jobs"] if job["name"] == "verify (macos-latest, 1/2)")

        self.assertEqual(job["conclusion"], "cancelled")
        self.assertEqual(job["runner_name"], "")
        self.assertEqual(job["steps"], [])

    def test_a_macos_job_that_ran_and_failed_is_not_not_run(self) -> None:
        triage = triage_module()

        for attempts in (1, 3, 4, 5):
            with self.subTest(attempts=attempts):
                self.assertEqual(
                    triage.capacity_not_run_jobs(
                        str(FIXTURES / "final-macos-ran-failed" / "jobs.json"),
                        attempts,
                        attempts,
                    ),
                    [],
                )

    def test_a_cancelled_linux_job_is_not_not_run(self) -> None:
        triage = triage_module()
        self.assertEqual(
            triage.capacity_not_run_jobs(
                str(FIXTURES / "final-linux-cancelled" / "jobs.json"), 4, 4
            ),
            [],
        )

    def test_the_smoke_fixture_names_the_macos_smoke_leg(self) -> None:
        triage = triage_module()
        jobs = str(FIXTURES / "smoke-macos-never-acquired" / "jobs.json")
        names = [job["name"] for job in triage.capacity_not_run_jobs(jobs, 4, 4)]
        self.assertEqual(names, ["smoke (macos-latest)"])


class GateTests(unittest.TestCase):
    def run_ci_ok(self, fixture: Path, attempt: str, verify: str) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env.update(
            {
                "EVENT_NAME": "push",
                "DRAFT": "",
                "PLAN": "success",
                "PROFILE": "full",
                "MACOS": "true",
                "VERIFY": verify,
                "POWERSHELL": "skipped",
                "PS_REQUIRED": "false",
                "CHANGES": "success",
                "DOCS": "skipped",
                "PERF": "success",
                "PLATFORM": "success",
                "TREE": "skipped",
                "FRAGMENTS": "skipped",
                "CI_OK_JOBS_JSON": str(fixture),
                "CI_OK_ATTEMPTS_SPENT": attempt,
            }
        )
        return subprocess.run(
            ["bash", str(CI_OK)],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )

    def test_ci_ok_passes_a_never_acquired_macos_job_at_the_spent_budget(self) -> None:
        result = self.run_ci_ok(
            FIXTURES / "final-macos-never-acquired" / "jobs.json", "4", "cancelled"
        )

        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertIn("not run (runner capacity)", result.stdout)
        self.assertIn("verify (macos-latest, 1/2)", result.stdout)

    def test_ci_ok_fails_a_never_acquired_macos_job_before_the_budget_is_spent(self) -> None:
        for attempt in ("1", "2", "3"):
            with self.subTest(attempt=attempt):
                result = self.run_ci_ok(
                    FIXTURES / "final-macos-never-acquired" / "jobs.json", attempt, "cancelled"
                )

                self.assertEqual(1, result.returncode)
                self.assertNotIn("not run (runner capacity)", result.stdout + result.stderr)

    def test_ci_ok_fails_a_macos_job_that_ran_and_failed_at_any_retry_count(self) -> None:
        for attempt in ("1", "3", "4", "5"):
            with self.subTest(attempt=attempt):
                result = self.run_ci_ok(
                    FIXTURES / "final-macos-ran-failed" / "jobs.json", attempt, "failure"
                )
                self.assertEqual(1, result.returncode)
                self.assertNotIn("not run (runner capacity)", result.stdout + result.stderr)

    def test_ci_ok_fails_a_cancelled_linux_job(self) -> None:
        result = self.run_ci_ok(
            FIXTURES / "final-linux-cancelled" / "jobs.json", "4", "cancelled"
        )

        self.assertEqual(1, result.returncode)
        self.assertNotIn("not run (runner capacity)", result.stdout + result.stderr)

    def run_smoke_gate(self, fixture: Path, attempt: str) -> tuple[subprocess.CompletedProcess[str], str]:
        summary = tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8")
        summary.close()
        env = os.environ.copy()
        env["GITHUB_STEP_SUMMARY"] = summary.name
        result = subprocess.run(
            [
                "python3",
                str(SMOKE_GATE),
                "--jobs-json",
                str(fixture),
                "--attempt",
                attempt,
                "--attempts-spent",
                attempt,
            ],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        body = Path(summary.name).read_text(encoding="utf-8")
        Path(summary.name).unlink()
        return result, body

    def run_smoke_gate_jobs(
        self, jobs: list[dict], attempt: str
    ) -> tuple[subprocess.CompletedProcess[str], str]:
        path = jobs_document(jobs)
        try:
            return self.run_smoke_gate(path, attempt)
        finally:
            path.unlink()

    def test_smoke_gate_passes_when_every_smoke_leg_succeeded(self) -> None:
        jobs = [
            {
                "id": str(index),
                "name": name,
                "status": "completed",
                "conclusion": "success",
                "runner_name": f"GitHub Actions {index}",
                "runner_id": index,
                "steps": [{"name": "Run", "conclusion": "success", "status": "completed"}],
            }
            for index, name in enumerate(
                (
                    "smoke (ubuntu-latest)",
                    "smoke (macos-latest)",
                    "smoke (windows-latest)",
                ),
                start=1,
            )
        ]

        result, summary = self.run_smoke_gate_jobs(jobs, "1")

        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertIn("every smoke leg succeeded", result.stdout)
        self.assertNotIn("macOS smoke not run: capacity", summary)

    def test_smoke_gate_fails_a_skipped_smoke_leg(self) -> None:
        result, summary = self.run_smoke_gate(
            FIXTURES / "smoke-skipped-leg" / "jobs.json", "4"
        )

        self.assertEqual(1, result.returncode)
        self.assertIn("smoke (ubuntu-latest)", result.stderr)
        self.assertNotIn("macOS smoke not run: capacity", summary)

    def test_smoke_gate_fails_a_missing_smoke_leg(self) -> None:
        result, summary = self.run_smoke_gate(
            FIXTURES / "smoke-missing-leg" / "jobs.json", "4"
        )

        self.assertEqual(1, result.returncode)
        self.assertIn("smoke (windows-latest)", result.stderr)
        self.assertNotIn("macOS smoke not run: capacity", summary)

    def test_smoke_gate_fails_a_capacity_leg_beside_a_skipped_leg(self) -> None:
        data = json.loads(
            (FIXTURES / "smoke-macos-never-acquired" / "jobs.json").read_text(
                encoding="utf-8"
            )
        )
        for job in data["jobs"]:
            if job["name"] == "smoke (ubuntu-latest)":
                job["conclusion"] = "skipped"

        result, summary = self.run_smoke_gate_jobs(data["jobs"], "4")

        self.assertEqual(1, result.returncode)
        self.assertNotIn("not run (runner capacity)", result.stdout + result.stderr)
        self.assertNotIn("macOS smoke not run: capacity", summary)

    def test_smoke_gate_passes_a_never_acquired_macos_job_with_the_capacity_note(self) -> None:
        result, summary = self.run_smoke_gate(
            FIXTURES / "smoke-macos-never-acquired" / "jobs.json", "4"
        )

        self.assertEqual(0, result.returncode, result.stdout + result.stderr)
        self.assertIn("not run (runner capacity)", result.stdout)
        self.assertIn("macOS smoke not run: capacity", result.stdout)
        self.assertIn("macOS smoke not run: capacity", summary)

    def test_smoke_gate_fails_a_never_acquired_macos_job_before_the_budget_is_spent(self) -> None:
        for attempt in ("1", "2", "3"):
            with self.subTest(attempt=attempt):
                result, summary = self.run_smoke_gate(
                    FIXTURES / "smoke-macos-never-acquired" / "jobs.json", attempt
                )

                self.assertEqual(1, result.returncode)
                self.assertNotIn("not run (runner capacity)", result.stdout + result.stderr)
                self.assertNotIn("macOS smoke not run: capacity", summary)

    def test_smoke_gate_fails_a_macos_job_that_ran_and_failed(self) -> None:
        for attempt in ("1", "3", "4", "5"):
            with self.subTest(attempt=attempt):
                result, summary = self.run_smoke_gate(
                    FIXTURES / "smoke-macos-ran-failed" / "jobs.json", attempt
                )
                self.assertEqual(1, result.returncode)
                self.assertNotIn("not run (runner capacity)", result.stdout + result.stderr)
                self.assertNotIn("macOS smoke not run: capacity", summary)

    def test_smoke_gate_fails_a_cancelled_linux_job(self) -> None:
        result, summary = self.run_smoke_gate(
            FIXTURES / "smoke-linux-cancelled" / "jobs.json", "4"
        )

        self.assertEqual(1, result.returncode)
        self.assertNotIn("macOS smoke not run: capacity", summary)


if __name__ == "__main__":
    unittest.main()
