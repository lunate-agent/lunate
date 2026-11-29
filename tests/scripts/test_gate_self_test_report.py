"""Pins the gate self-tests naming the check they failed in.

A red `verify (macos-latest, 1/2)` on `main` is triaged from the run's check run, not from its log: the
job page of a public run answers "Sign in to view logs", while GitHub keeps every `::error::` line in the
check run's annotations, where `gh api .../check-runs/<id>/annotations` returns it without an account.
`scripts/gate-tests.sh` printed its thirty-eight check names, and the one that failed, into the log alone,
so the `Gate self-tests` red of run 46251147648 carried nothing but "Process completed with exit code 1"
and card #1058 could name the step but not the check (`#1058`). The same gap was closed for the gate's own
steps (`report_failed_step`) and for `scripts/perf.sh` before it, and this is the same report for the
self-tests.

Two halves must stay: the reporter in `scripts/lib.sh`, and every failure path in
`scripts/gate-tests.sh` going through it. A check that exits on its own prints nothing a check run can
carry, which is exactly how the macOS leg stayed unattributable.
"""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
LIB = REPOSITORY_ROOT / "scripts" / "lib.sh"
GATE_TESTS = REPOSITORY_ROOT / "scripts" / "gate-tests.sh"
VERIFY = REPOSITORY_ROOT / "scripts" / "verify.sh"

# Calls the report the way the gate does: one sentence about the check that failed.
CALL = 'set -euo pipefail; . "$0"; report_gate_failure "$@"'


def without_comments(text: str) -> str:
    return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))


def function_body(text: str, name: str) -> str:
    """The lines of one shell function, from its opening line to the closing brace in column 0."""
    lines = text.splitlines()
    start = next(index for index, line in enumerate(lines) if line.startswith(f"{name}() {{"))
    end = lines.index("}", start)
    return "\n".join(lines[start : end + 1])


def report(message: str, summary: str | None = None) -> subprocess.CompletedProcess:
    environment = {key: value for key, value in os.environ.items() if key != "GITHUB_STEP_SUMMARY"}
    if summary is not None:
        environment["GITHUB_STEP_SUMMARY"] = summary
    return subprocess.run(
        ["bash", "-c", CALL, str(LIB), message],
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )


class GateFailureReportTests(unittest.TestCase):
    def test_the_failing_check_is_named_in_an_error_annotation(self) -> None:
        """The annotation is the one place a reader without an account sees which check failed."""
        result = report("shard 2/2 carries 900s of the lane's 2000s, over a third")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout,
            "::error::gate-tests: shard 2/2 carries 900s of the lane's 2000s, over a third\n",
        )

    def test_the_job_summary_carries_the_failing_check_too(self) -> None:
        """The summary renders on the public run page, so it carries the same sentence."""
        handle = tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8")
        handle.close()
        summary = Path(handle.name)
        try:
            result = report("shard-weights.sh self-test failed: the slower culture pass did not win", str(summary))
            written = summary.read_text(encoding="utf-8")
        finally:
            summary.unlink()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("::error::gate-tests: shard-weights.sh self-test failed", result.stdout)
        self.assertIn(
            "- gate self-test failed: shard-weights.sh self-test failed: the slower culture pass did not win",
            written,
        )

    def test_a_message_that_spans_lines_becomes_one_annotation(self) -> None:
        """A workflow command is one line; the stale-row message carries a list and a remedy."""
        result = report(
            "scripts/verify-shard-weights.tsv names projects lunate.slnx no longer has:\n"
            "tests/Lunate.Gone.Tests/Lunate.Gone.Tests.csproj\n"
            "Refresh it with: scripts/shard-weights.sh weights --from <dir>"
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.count("\n"), 1, result.stdout)
        self.assertIn(
            "no longer has:; tests/Lunate.Gone.Tests/Lunate.Gone.Tests.csproj; Refresh it with:",
            result.stdout,
        )

    def test_an_empty_message_reports_nothing(self) -> None:
        """A green run carries no error annotation, and the variable may be unset."""
        result = report("")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")

    def test_the_summary_is_optional(self) -> None:
        """A local run has no `GITHUB_STEP_SUMMARY`; an unset variable is not a failure."""
        result = report("the four-shard plan is not deterministic")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")


class GateFailureWiringTests(unittest.TestCase):
    def test_every_failure_goes_through_the_report(self) -> None:
        """One `gate-tests: FAIL:` printer is left: the one inside `gate_fail`."""
        text = without_comments(GATE_TESTS.read_text(encoding="utf-8"))

        self.assertEqual(text.count('echo "gate-tests: FAIL:'), 1)
        self.assertIn('echo "gate-tests: FAIL:', function_body(text, "gate_fail"))
        self.assertNotIn("shard_fail", text)

    def test_the_failure_helper_reports_and_exits(self) -> None:
        """Exiting without the report is what left the macOS leg unattributable."""
        body = function_body(without_comments(GATE_TESTS.read_text(encoding="utf-8")), "gate_fail")

        self.assertIn('report_gate_failure "$1"', body)
        self.assertIn("exit 1", body)
        self.assertLess(body.index("report_gate_failure"), body.index("exit 1"))

    def test_a_recorder_self_test_names_what_it_failed_on(self) -> None:
        """A bare "self-test failed" is the shrug this report exists to remove (#1058)."""
        text = without_comments(GATE_TESTS.read_text(encoding="utf-8"))
        body = function_body(text, "self_test_failure_line")

        self.assertIn("self-test: FAIL", body)
        for recorder in ("shard-timing.sh", "shard-weights.sh"):
            self.assertIn(f'{recorder}" --self-test 2>&1', text)
            self.assertIn(f'gate_fail "{recorder} self-test failed:', text)

    def test_the_platform_profile_runs_this_test(self) -> None:
        """An unrun test is not a check: the platform job proves the report on every push."""
        text = without_comments(VERIFY.read_text(encoding="utf-8"))

        self.assertIn("tests/scripts/test_gate_self_test_report.py", text)


class GateFailureEndToEndTests(unittest.TestCase):
    """The gate itself, stopped at its first precondition: no build, no binary, no .NET required."""

    def test_a_failure_of_the_gate_is_in_the_annotation(self) -> None:
        """Run as the matrix job runs it, with `GITHUB_STEP_SUMMARY` set, on a RID with no binary."""
        handle = tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8")
        handle.close()
        summary = Path(handle.name)
        environment = dict(os.environ)
        environment.update({"RID": "no-such-rid", "GITHUB_STEP_SUMMARY": str(summary)})
        try:
            result = subprocess.run(
                ["bash", str(GATE_TESTS)],
                capture_output=True,
                text=True,
                env=environment,
                cwd=str(REPOSITORY_ROOT),
                check=False,
            )
            written = summary.read_text(encoding="utf-8")
        finally:
            summary.unlink()

        self.assertEqual(result.returncode, 1)
        self.assertIn(
            "::error::gate-tests: published binary not found or not executable: "
            "artifacts/publish/no-such-rid/lunate",
            result.stdout,
        )
        self.assertIn("- gate self-test failed: published binary not found", written)


if __name__ == "__main__":
    unittest.main()
