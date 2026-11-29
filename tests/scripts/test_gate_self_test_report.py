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

# The same for a check that failed once and passed on the retry: the step ends green.
CALL_FLAKE = 'set -euo pipefail; . "$0"; report_gate_flake "$@"'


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


class GateFlakeReportTests(unittest.TestCase):
    """A pass-on-retry is a green step, so its check has to be named by a warning."""

    def report_flake(self, check: str, summary: str | None = None) -> subprocess.CompletedProcess:
        environment = {key: value for key, value in os.environ.items() if key != "GITHUB_STEP_SUMMARY"}
        if summary is not None:
            environment["GITHUB_STEP_SUMMARY"] = summary
        return subprocess.run(
            ["bash", "-c", CALL_FLAKE, str(LIB), check],
            capture_output=True,
            text=True,
            env=environment,
            check=False,
        )

    def test_the_flaked_check_is_named_in_a_warning_annotation(self) -> None:
        """The annotation is the one place a reader without an account sees which check flaked."""
        result = self.report_flake("the four-shard plan is not deterministic")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout,
            "::warning::gate-tests: the four-shard plan is not deterministic "
            "(failed once, passed on the retry)\n",
        )

    def test_the_job_summary_keeps_its_flake_row(self) -> None:
        """The summary row the wrapper wrote before is unchanged; it moved into the one report."""
        handle = tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8")
        handle.close()
        summary = Path(handle.name)
        try:
            result = self.report_flake("wait-for-nuget.sh reported no wait", str(summary))
            written = summary.read_text(encoding="utf-8")
        finally:
            summary.unlink()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            written, "- flake: gate self-tests (wait-for-nuget.sh reported no wait) passed on retry\n"
        )

    def test_an_unnamed_flake_still_reports(self) -> None:
        """The wrapper may not find the first attempt's sentence; it says `unknown`, never nothing."""
        result = self.report_flake("")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("::warning::gate-tests: unknown (failed once, passed on the retry)", result.stdout)

    def test_a_warning_never_uses_the_error_level(self) -> None:
        """An `::error::` on a green step reddens nothing but reads as a failure; the level is warning."""
        result = self.report_flake("a shard that would own zero test projects must fail")

        self.assertNotIn("::error::", result.stdout)


class GateFailureWiringTests(unittest.TestCase):
    def test_every_failure_goes_through_the_report(self) -> None:
        """One `gate-tests: FAIL:` printer is left: the one inside `gate_fail`."""
        text = without_comments(GATE_TESTS.read_text(encoding="utf-8"))

        self.assertEqual(text.count('echo "gate-tests: FAIL:'), 1)
        self.assertIn('echo "gate-tests: FAIL:', function_body(text, "gate_fail"))
        self.assertNotIn("shard_fail", text)

    def test_the_trap_is_installed_once_before_the_first_check(self) -> None:
        """Two EXIT traps would replace each other, and the cleanup is one of them."""
        text = without_comments(GATE_TESTS.read_text(encoding="utf-8"))

        self.assertEqual(text.count("trap gate_exit EXIT"), 1)
        self.assertNotIn("trap cleanup EXIT", text)
        self.assertLess(text.index("trap gate_exit EXIT"), text.index("gate_check \""))

    def test_every_check_announces_itself_to_the_trap(self) -> None:
        """The trap's attribution is only as good as the last check it was told about."""
        text = without_comments(GATE_TESTS.read_text(encoding="utf-8"))
        bare = [line for line in text.splitlines() if line.startswith('echo "gate-tests: ')]

        self.assertGreaterEqual(text.count('gate_check "'), 30)
        # Only the closing line is printed without becoming "the check that is running".
        self.assertEqual(bare, ['echo "gate-tests: OK"'])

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


def gate_exit(status: str, check: str, reported: str) -> subprocess.CompletedProcess:
    """Runs the step's EXIT trap on its own, the way bash fires it: with the exit status in `$?`."""
    text = without_comments(GATE_TESTS.read_text(encoding="utf-8"))
    bodies = "\n".join(function_body(text, name) for name in ("gate_check", "gate_exit"))
    script = (
        "set -uo pipefail\n"
        f'. "{LIB}"\n'
        f"{bodies}\n"
        f'GATE_CHECK="{check}"\n'
        f'GATE_REPORTED="{reported}"\n'
        f"( exit {status} )\n"
        "gate_exit\n"
        f"exit {status}\n"
    )
    return subprocess.run(["bash", "-c", script], capture_output=True, text=True, check=False)


class GateExitTrapTests(unittest.TestCase):
    """A failure nothing named -- a command dying under `set -e` -- still has to reach the check run."""

    def test_an_unnamed_failure_names_the_check_that_was_running(self) -> None:
        """The check names are printed before they run, so the last one is the one that died."""
        result = gate_exit("1", "the balance check must reject a lane whose pole is a third of it", "")

        self.assertIn(
            "::error::gate-tests: the the balance check must reject a lane whose pole is a third of it "
            "check did not finish: the gate self-tests exited 1 without naming a failure",
            result.stdout,
        )

    def test_a_failure_before_the_first_check_still_reports_something(self) -> None:
        """Nothing has run yet, and an annotation with no check is still better than a bare exit code."""
        result = gate_exit("2", "", "")

        self.assertIn(
            "::error::gate-tests: the first check did not finish: the gate self-tests exited 2 "
            "without naming a failure",
            result.stdout,
        )

    def test_a_failure_that_named_itself_is_not_reported_twice(self) -> None:
        """`gate_fail` already wrote the exact sentence; a second annotation would bury it."""
        result = gate_exit("1", "the four-shard plan is not deterministic", "1")

        self.assertEqual(result.stdout, "")

    def test_a_green_run_carries_no_annotation(self) -> None:
        """A passing leg must not leave an error annotation behind."""
        result = gate_exit("0", "a shard that would own zero test projects must fail", "")

        self.assertEqual(result.stdout, "")

    def test_the_trap_runs_the_cleanup_it_can_find(self) -> None:
        """The scratch directories are removed on a red run too; an undefined cleanup must not exit 127."""
        text = without_comments(GATE_TESTS.read_text(encoding="utf-8"))
        body = function_body(text, "gate_exit")

        self.assertIn("declare -F cleanup", body)
        self.assertIn('return "$status"', body)


class GateRetryWrapperTests(unittest.TestCase):
    """The retry wrapper names the status the first attempt exited with, not the `if`'s."""

    def test_the_first_attempts_exit_status_is_the_one_reported(self) -> None:
        """`if cmd; then ...; fi` leaves `$?` at 0 when the branch is not taken, which read as exit 0."""
        environment = dict(os.environ)
        environment.update({"RID": "no-such-rid"})
        result = subprocess.run(
            ["bash", str(REPOSITORY_ROOT / "scripts" / "gate-tests-retry.sh")],
            capture_output=True,
            text=True,
            env=environment,
            cwd=str(REPOSITORY_ROOT),
            check=False,
        )

        self.assertEqual(result.returncode, 1)
        self.assertIn("gate-tests: failed once (exit 1)", result.stderr)
        self.assertIn("failed twice in a row", result.stderr)

    def test_a_pass_on_retry_names_the_check_in_the_check_run(self) -> None:
        """The second attempt is green, so only a warning can carry the check that flaked (#1058)."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            scripts = root / "scripts"
            scripts.mkdir()
            for copy in ("gate-tests-retry.sh", "lib.sh"):
                (scripts / copy).write_bytes((REPOSITORY_ROOT / "scripts" / copy).read_bytes())
            attempts = root / "attempts"
            (scripts / "gate-tests.sh").write_text(
                "#!/usr/bin/env bash\n"
                "label='the four-shard plan is not deterministic'\n"
                f'if [ ! -f "{attempts}" ]; then\n'
                f'  : >"{attempts}"\n'
                '  echo "gate-tests: $label"\n'
                '  echo "gate-tests: FAIL: $label" >&2\n'
                "  exit 1\n"
                "fi\n"
                'echo "gate-tests: OK"\n',
                encoding="utf-8",
            )
            summary = root / "summary.md"
            ledger = root / "flake-ledger.jsonl"
            environment = dict(os.environ)
            environment.update(
                {
                    "GITHUB_STEP_SUMMARY": str(summary),
                    "LUNATE_FLAKE_LEDGER": str(ledger),
                }
            )
            result = subprocess.run(
                ["bash", str(scripts / "gate-tests-retry.sh")],
                capture_output=True,
                text=True,
                env=environment,
                cwd=str(root),
                check=False,
            )
            written = summary.read_text(encoding="utf-8")
            recorded = ledger.read_text(encoding="utf-8")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("failed once (exit 1)", result.stderr)
        self.assertIn(
            "::warning::gate-tests: gate-tests: FAIL: the four-shard plan is not deterministic "
            "(failed once, passed on the retry)",
            result.stdout,
        )
        self.assertIn("- flake: gate self-tests (", written)
        self.assertIn("the four-shard plan is not deterministic", written)
        self.assertIn("the four-shard plan is not deterministic", recorded)
        self.assertIn('"step": "gate self-tests"', recorded)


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
