import json
import sys
import tempfile
import unittest
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY / "scripts" / "eval"))

from swebench_infra import (  # noqa: E402
    classify_infra_failure,
    instance_infra_failure,
    no_session_failure,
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


if __name__ == "__main__":
    unittest.main()
