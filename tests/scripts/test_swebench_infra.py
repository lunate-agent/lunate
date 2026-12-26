import json
import sys
import tempfile
import unittest
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY / "scripts" / "eval"))

from swebench_infra import (  # noqa: E402
    classify_infra_failure,
    infra_failure_text,
    instance_infra_failure,
    no_session_failure,
    signal_failure,
    trajectory_no_session_evidence,
    trajectory_steps,
)

FIXTURES = REPOSITORY / "tests" / "fixtures" / "swebench" / "infra"


class SwebenchInfraClassificationTests(unittest.TestCase):
    """A provider billing/auth wall is infrastructure, not an instance without a patch."""

    def test_a_402_run_error_is_a_billing_failure(self) -> None:
        failure = instance_infra_failure(
            FIXTURES / "credits-402.jsonl", FIXTURES / "credits-402.log"
        )

        self.assertEqual("billing", failure["kind"])
        self.assertEqual(402, failure["status"])
        self.assertIn("exceed your available credits", failure["message"])
        self.assertNotIn("Run failed:", failure["message"])
        self.assertEqual("trajectory", failure["source"])

    def test_a_401_run_error_is_an_auth_failure(self) -> None:
        failure = instance_infra_failure(
            FIXTURES / "tool-output-402.jsonl", FIXTURES / "auth-401.log"
        )

        self.assertEqual("auth", failure["kind"])
        self.assertEqual(401, failure["status"])
        self.assertEqual("log", failure["source"])

    def test_a_402_in_tool_output_is_not_an_infrastructure_failure(self) -> None:
        self.assertIsNone(
            instance_infra_failure(
                FIXTURES / "tool-output-402.jsonl", FIXTURES / "missing.log"
            )
        )

    def test_a_rate_limit_is_not_an_infrastructure_failure(self) -> None:
        self.assertIsNone(
            instance_infra_failure(
                FIXTURES / "rate-limit-429.jsonl", FIXTURES / "missing.log"
            )
        )

    def test_the_trajectory_wins_over_the_log(self) -> None:
        failure = instance_infra_failure(
            FIXTURES / "credits-402.jsonl", FIXTURES / "auth-401.log"
        )

        self.assertEqual(402, failure["status"])

    def test_a_quota_message_without_a_status_is_billing(self) -> None:
        failure = classify_infra_failure(
            "You exceeded your current quota, please check your plan and billing details"
        )

        self.assertEqual("billing", failure["kind"])
        self.assertIsNone(failure["status"])

    def test_a_tool_failure_line_is_not_a_run_error(self) -> None:
        # Only the run's own failure is the provider wall; a tool's 402 text is test output.
        self.assertIsNone(
            instance_infra_failure(
                FIXTURES / "missing.jsonl", FIXTURES / "tool-failure-402.log"
            )
        )

    def test_a_missing_session_400_is_a_rejected_failure(self) -> None:
        failure = classify_infra_failure(
            'Run failed: HTTP 400: {"type":"error","error":{"type":"MissingSessionID",'
            '"message":"Request is missing x-opencode-session and cannot be routed efficiently."}}'
        )

        self.assertEqual("rejected", failure["kind"])
        self.assertEqual(400, failure["status"])
        self.assertIn("MissingSessionID", failure["message"])


    def test_an_empty_trajectory_is_a_no_session_failure(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            trajectory = Path(directory) / "trajectory.jsonl"
            trajectory.write_text("", encoding="utf-8")

            failure = no_session_failure(**trajectory_no_session_evidence(trajectory))

        self.assertEqual("no_session", failure["kind"])
        self.assertIn("no session", failure["message"])

    def test_a_missing_trajectory_is_a_no_session_failure(self) -> None:
        failure = no_session_failure(
            **trajectory_no_session_evidence(Path("/nonexistent/trajectory.jsonl"))
        )

        self.assertEqual("no_session", failure["kind"])

    def test_a_run_started_without_a_model_call_or_terminal_event_is_not_no_session(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            trajectory = Path(directory) / "trajectory.jsonl"
            trajectory.write_text(
                '{"type": "run_started", "runId": "run_1"}\n', encoding="utf-8"
            )

            failure = no_session_failure(**trajectory_no_session_evidence(trajectory))

        self.assertIsNone(failure)

    def test_a_rate_limit_run_error_keeps_its_classification(self) -> None:
        trajectory = FIXTURES / "rate-limit-429.jsonl"

        self.assertIsNone(no_session_failure(**trajectory_no_session_evidence(trajectory)))

    def test_a_session_with_usage_is_not_no_session(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            trajectory = Path(directory) / "trajectory.jsonl"
            trajectory.write_text(
                json.dumps(
                    {
                        "type": "usage_updated",
                        "usage": {"inputTokenCount": 1, "outputTokenCount": 1},
                    }
                )
                + "\n",
                encoding="utf-8",
            )

            self.assertEqual(1, trajectory_steps(trajectory))
            self.assertIsNone(
                no_session_failure(**trajectory_no_session_evidence(trajectory))
            )

    def test_a_completed_baseline_run_is_never_no_session(self) -> None:
        self.assertIsNone(no_session_failure(steps=0, completed=True))


class SwebenchSignalKilledClassificationTests(unittest.TestCase):
    """An arm killed mid-run by a signal is infrastructure, not an unresolved result."""

    def test_a_137_exit_without_exit_code_or_patch_is_killed_by_sigkill(self) -> None:
        failure = signal_failure(
            exit_code=137, exit_file_present=False, has_patch=False
        )

        self.assertEqual("killed", failure["kind"])
        self.assertEqual("SIGKILL", failure["signal"])
        self.assertEqual(9, failure["signalNumber"])
        self.assertEqual(137, failure["exitCode"])
        self.assertIn("SIGKILL", failure["message"])
        self.assertIn("9", failure["message"])
        self.assertIn("SIGKILL", infra_failure_text(failure))

    def test_any_signal_exit_names_its_signal(self) -> None:
        for exit_code, name, number in (
            (137, "SIGKILL", 9),
            (143, "SIGTERM", 15),
            (139, "SIGSEGV", 11),
            (134, "SIGABRT", 6),
        ):
            with self.subTest(exit_code=exit_code):
                failure = signal_failure(
                    exit_code=exit_code, exit_file_present=False, has_patch=False
                )

                self.assertEqual("killed", failure["kind"])
                self.assertEqual(name, failure["signal"])
                self.assertEqual(number, failure["signalNumber"])

    def test_a_written_exit_code_file_means_the_arm_answered(self) -> None:
        for exit_code in (137, 143, 1):
            with self.subTest(exit_code=exit_code):
                self.assertIsNone(
                    signal_failure(
                        exit_code=exit_code, exit_file_present=True, has_patch=False
                    )
                )

    def test_a_patch_means_the_arm_answered(self) -> None:
        self.assertIsNone(
            signal_failure(exit_code=137, exit_file_present=False, has_patch=True)
        )

    def test_a_normal_or_timeout_exit_is_not_a_signal_kill(self) -> None:
        for exit_code in (0, 1, 2, 124, 128, 255, None, True):
            with self.subTest(exit_code=exit_code):
                self.assertIsNone(
                    signal_failure(
                        exit_code=exit_code,
                        exit_file_present=False,
                        has_patch=False,
                    )
                )

    def test_a_recorded_terminal_event_keeps_precedence_over_the_signal_rule(self) -> None:
        for terminal_event in (
            "run_error",
            "run_finished",
            "time_limit_reached",
            "cost_limit_reached",
        ):
            with self.subTest(terminal_event=terminal_event):
                self.assertIsNone(
                    signal_failure(
                        exit_code=137,
                        exit_file_present=False,
                        has_patch=False,
                        terminal_event=terminal_event,
                    )
                )

    def test_a_mid_run_trajectory_is_not_no_session_and_its_signal_names_the_kill(self) -> None:
        trajectory = FIXTURES / "killed-mid-run.jsonl"

        self.assertEqual(1, trajectory_steps(trajectory))
        self.assertIsNone(no_session_failure(**trajectory_no_session_evidence(trajectory)))
        self.assertEqual(
            "SIGKILL",
            signal_failure(
                exit_code=137, exit_file_present=False, has_patch=False
            )["signal"],
        )


if __name__ == "__main__":
    unittest.main()
