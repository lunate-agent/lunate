"""The patch-collector preflight the run performs once per distinct Python version.

The sample's images disagree about ``python3`` (#1105), so the adapter reads each image's version in
that image's own container and executes the collector once per distinct version before the sample
spends. The fake Docker reports the versions a test maps to its images and fails a collector a test
maps to a nonzero exit; no container and no model call happens.
"""

import json
import subprocess
import unittest
import sys
from pathlib import Path

from swebench_adapter_support import AdapterTestCase

IMAGES = {
    "alpha__one-1": "example/alpha-one:latest",
    "beta__two-2": "example/beta-two:latest",
    "gamma__three-3": "example/gamma-three:latest",
}


class CollectorPreflightTests(AdapterTestCase):
    def sample(self, instance_ids: list[str]) -> Path:
        """A dataset file whose records name the images this module's tests map."""
        path = self.tmp / "sample.json"
        path.write_text(
            json.dumps(
                [
                    {
                        "instance_id": instance_id,
                        "problem_statement": "Fix it.",
                        "image": IMAGES[instance_id],
                        "repo": "example/repo",
                        "base_commit": "0" * 40,
                    }
                    for instance_id in instance_ids
                ]
            ),
            encoding="utf-8",
        )
        return path

    def preflight(
        self, dataset: Path, instance_ids: list[str], **environment: str
    ) -> subprocess.CompletedProcess[str]:
        """Run the adapter's collector preflight over a sample, logging every Docker call."""
        calls = self.tmp / "docker-calls.jsonl"
        arguments = [
            "--collector-preflight",
            *[item for instance_id in instance_ids for item in ("--instance", instance_id)],
            "--dataset-file",
            str(dataset),
            "--output-dir",
            str(self.output),
            "--docker",
            str(self.docker),
            "--eval-python",
            sys.executable,
            "--run-id",
            "collector-preflight",
        ]
        environment.setdefault("FAKE_DOCKER_CALLS", str(calls))
        environment.setdefault(
            "FAKE_PYTHON_VERSIONS",
            json.dumps(
                {
                    IMAGES["alpha__one-1"]: "3.6.15",
                    IMAGES["beta__two-2"]: "3.8.20",
                    IMAGES["gamma__three-3"]: "3.6.15",
                }
            ),
        )
        return self.run_adapter(
            *arguments, environment=self.adapter_environment(**environment)
        )

    def calls(self) -> list[dict]:
        path = self.tmp / "docker-calls.jsonl"
        if not path.is_file():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]

    def record(self, run_id: str = "collector-preflight") -> dict:
        return json.loads(
            (self.run_root(run_id) / "collector-preflight.json").read_text(encoding="utf-8")
        )

    def test_each_distinct_version_executes_the_collector_once(self) -> None:
        dataset = self.sample(["alpha__one-1", "beta__two-2", "gamma__three-3"])

        result = self.preflight(
            dataset, ["alpha__one-1", "beta__two-2", "gamma__three-3"]
        )

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("patch collector preflight passed", result.stderr)
        runs = [call for call in self.calls() if call["kind"] == "run"]
        # Every image is probed; only the first image of each version executes the collector.
        self.assertEqual(
            [IMAGES[instance_id] for instance_id in IMAGES],
            [call["image"] for call in runs if call["detail"] == "version"],
        )
        self.assertEqual(
            [IMAGES["alpha__one-1"], IMAGES["beta__two-2"]],
            [call["image"] for call in runs if call["detail"] == "collector"],
        )
        record = self.record()
        self.assertEqual(["3.6", "3.8"], [entry["python"] for entry in record["versions"]])
        self.assertEqual(
            ["3.6.15", "3.8.20"], [entry["version"] for entry in record["versions"]]
        )
        self.assertEqual([0, 0], [entry["exitCode"] for entry in record["versions"]])
        self.assertEqual(
            [IMAGES[instance_id] for instance_id in IMAGES],
            [image["image"] for image in record["images"]],
        )
        self.assertIsNone(record["failure"])

    def test_the_preflight_writes_evidence_and_no_sample_artifact(self) -> None:
        dataset = self.sample(["alpha__one-1", "beta__two-2"])

        result = self.preflight(dataset, ["alpha__one-1", "beta__two-2"])

        self.assertEqual(0, result.returncode, result.stderr)
        run_root = self.run_root("collector-preflight")
        for name in ("collect_patch.py", "collector.log", "patch.diff"):
            self.assertTrue((run_root / "images" / "alpha__one-1" / name).is_file(), name)
            self.assertTrue((run_root / "images" / "beta__two-2" / name).is_file(), name)
        record = self.record()
        self.assertEqual(
            ["images/alpha__one-1/collector.log", "images/beta__two-2/collector.log"],
            [entry["logPath"] for entry in record["versions"]],
        )
        for name in ("predictions.jsonl", "run.json", "dataset.json", "evaluation.log"):
            self.assertFalse((run_root / name).exists(), name)

    def test_a_repeated_version_is_probed_but_not_executed_again(self) -> None:
        dataset = self.sample(["alpha__one-1", "gamma__three-3"])

        result = self.preflight(dataset, ["alpha__one-1", "gamma__three-3"])

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertFalse(
            (self.run_root("collector-preflight") / "images" / "gamma__three-3" / "collector.log")
            .exists()
        )
        self.assertEqual(1, len(self.record()["versions"]))

    def test_a_version_that_cannot_run_the_collector_stops_the_preflight(self) -> None:
        dataset = self.sample(["alpha__one-1", "beta__two-2"])
        traceback = (
            "Traceback (most recent call last):\n"
            "  File \"/lunate-run/collect_patch.py\", line 1\n"
            "SyntaxError: future feature annotations is not defined\n"
        )

        result = self.preflight(
            dataset,
            ["alpha__one-1", "beta__two-2"],
            FAKE_COLLECTOR_EXITS=json.dumps({IMAGES["beta__two-2"]: "1"}),
            FAKE_COLLECTOR_LOG=traceback,
        )

        self.assertEqual(1, result.returncode)
        self.assertIn("Python 3.8.20", result.stderr)
        self.assertIn(IMAGES["beta__two-2"], result.stderr)
        self.assertIn("beta__two-2", result.stderr)
        self.assertIn("future feature annotations is not defined", result.stderr)
        self.assertIn("Python 3.8.20", self.record()["failure"])
        # The 3.6 image was executed before the failing version, so the stop is the run's, not a
        # first-image accident.
        self.assertEqual(
            [IMAGES["alpha__one-1"], IMAGES["beta__two-2"]],
            [call["image"] for call in self.calls() if call["detail"] == "collector"],
        )
        self.assertFalse((self.run_root("collector-preflight") / "predictions.jsonl").exists())

    def test_an_unreadable_python_version_names_the_image_and_its_instance(self) -> None:
        dataset = self.sample(["alpha__one-1"])

        result = self.preflight(
            dataset,
            ["alpha__one-1"],
            FAKE_PYTHON_VERSIONS=json.dumps({IMAGES["alpha__one-1"]: "not-a-version"}),
        )

        self.assertEqual(1, result.returncode)
        # The requirement names the image, the instance it was read from and the container's
        # own output, so a reader can find the sample row and re-run the probe.
        self.assertIn(IMAGES["alpha__one-1"], result.stderr)
        self.assertIn("alpha__one-1", result.stderr)
        self.assertIn("python3 version", result.stderr)
        self.assertIn("not-a-version", result.stderr)
        self.assertIn(IMAGES["alpha__one-1"], self.record()["failure"])
        self.assertIn("alpha__one-1", self.record()["failure"])
        self.assertIn("not-a-version", self.record()["failure"])

    def test_the_preflight_needs_no_model_binary_or_credential(self) -> None:
        # Nothing here runs the product: the collector needs Docker and the image, not a model, a
        # Lunate build or a provider credential.
        result = self.run_adapter(
            "--collector-preflight",
            "--instance",
            "alpha__one-1",
            "--dataset-file",
            str(self.sample(["alpha__one-1"])),
            "--output-dir",
            str(self.output),
            "--docker",
            str(self.docker),
            "--eval-python",
            sys.executable,
            "--run-id",
            "collector-preflight",
            environment=self.adapter_environment(
                FAKE_DOCKER_CALLS=str(self.tmp / "docker-calls.jsonl"),
                FAKE_PYTHON_VERSIONS=json.dumps(
                    {IMAGES["alpha__one-1"]: "3.6.15"}
                ),
            ),
        )

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(["3.6.15"], [entry["version"] for entry in self.record()["versions"]])

    def test_an_image_the_preflight_pulled_is_removed_again(self) -> None:
        dataset = self.sample(["alpha__one-1"])

        result = self.preflight(
            dataset, ["alpha__one-1"], FAKE_IMAGE_MISSING="1"
        )

        self.assertEqual(0, result.returncode, result.stderr)
        removed = [call["image"] for call in self.calls() if call["kind"] == "rmi"]
        self.assertEqual([IMAGES["alpha__one-1"]], removed)

    def test_an_image_already_present_is_left_for_the_sample(self) -> None:
        dataset = self.sample(["alpha__one-1"])

        result = self.preflight(dataset, ["alpha__one-1"])

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual([], [call for call in self.calls() if call["kind"] == "rmi"])


if __name__ == "__main__":
    unittest.main()
