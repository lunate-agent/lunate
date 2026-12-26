import json
import unittest
from pathlib import Path

from swebench_adapter_support import SECRET, AdapterTestCase, REPOSITORY_ROOT


class SwebenchAdapterRunTests(AdapterTestCase):
    def test_dry_run_writes_patch_and_trajectory_and_redacts_the_key(self) -> None:
        result = self.run_adapter(
            *self.base_arguments(
                "--dry-run",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-1",
                "--env",
                "FAKE_API_KEY",
            )
        )

        self.assertEqual(0, result.returncode, result.stderr)
        instance = self.run_root() / "alpha__one-1"
        self.assertTrue((instance / "trajectory.jsonl").is_file())
        self.assertTrue((instance / "patch.diff").is_file())
        self.assertIn("[REDACTED:FAKE_API_KEY]", (instance / "trajectory.jsonl").read_text())
        self.assertIn("[REDACTED:FAKE_API_KEY]", (instance / "lunate.log").read_text())
        run = json.loads((self.run_root() / "run.json").read_text())
        self.assertEqual(["FAKE_API_KEY"], run["forwardedEnvironment"])
        self.assertEqual(1, len(run["instances"]))
        self.assertTrue(run["instances"][0]["hasPatch"])
        self.assertTrue(run["instances"][0]["hasTrajectory"])
        self.assertFalse(Path(run["instances"][0]["patchPath"]).is_absolute())
        self.assertFalse(Path(run["instances"][0]["trajectoryPath"]).is_absolute())
        self.assertFalse(run["evaluation"]["requested"])
        self.assertGreaterEqual(run["secretsRedactedFiles"], 2)
        for path in self.run_root().rglob("*"):
            if path.is_file():
                self.assertNotIn(SECRET.encode(), path.read_bytes())

    def test_container_gets_the_testbed_and_the_variable_name_only(self) -> None:
        result = self.run_adapter(
            *self.base_arguments(
                "--dry-run",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-2",
                "--env",
                "FAKE_API_KEY",
            )
        )

        self.assertEqual(0, result.returncode, result.stderr)
        arguments = json.loads(self.docker_args.read_text())
        self.assertEqual("/testbed", arguments[arguments.index("--workdir") + 1])
        self.assertIn("--platform", arguments)
        self.assertEqual("linux/amd64", arguments[arguments.index("--platform") + 1])
        self.assertIn("LUNATE_MODEL=example/model", arguments)
        self.assertIn("DOTNET_SYSTEM_GLOBALIZATION_INVARIANT=1", arguments)
        self.assertIn("FAKE_API_KEY", arguments)
        self.assertIn("example/alpha-one:latest", arguments)
        self.assertNotIn(SECRET, json.dumps(arguments))
        instance = self.run_root("run-2") / "alpha__one-1"
        container_script = (instance / "run.sh").read_text()
        self.assertIn('/opt/lunate/lunate "${args[@]}"', container_script)
        self.assertIn("args=(-p --json --yolo", container_script)
        self.assertIn("LUNATE_TOOLS", container_script)
        self.assertIn("prompt.md", container_script)
        self.assertIn("collector.log", container_script)
        self.assertIn("collector-exit-code", container_script)
        collector = (instance / "collect_patch.py").read_text()
        self.assertIn('def git(*args: str) -> "subprocess.CompletedProcess[bytes]":', collector)
        self.assertNotIn("from __future__ import annotations", collector)
        self.assertIn("Fix the alpha parser.", (instance / "prompt.md").read_text())
        environment = (self.docker_args.parent / (self.docker_args.name + ".envs")).read_text()
        self.assertIn("FAKE_API_KEY", environment)
        self.assertNotIn(SECRET, environment)

    def test_the_instance_records_the_binary_version_it_ran(self) -> None:
        result = self.run_adapter(
            *self.base_arguments(
                "--dry-run",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-version",
                "--env",
                "FAKE_API_KEY",
            ),
            environment=self.adapter_environment(
                FAKE_LUNATE_VERSION=(
                    "0.9.0+deadbeef\nhome /lunate-run/lunate-home (LUNATE_HOME)\n"
                )
            ),
        )

        self.assertEqual(0, result.returncode, result.stderr)
        instance = self.run_root("run-version") / "alpha__one-1"
        # The probe runs before the agent and its output is what the record is read from.
        self.assertIn(
            "/opt/lunate/lunate --version > /lunate-run/lunate-version.txt 2> /dev/null",
            (instance / "run.sh").read_text(),
        )
        self.assertEqual(
            "0.9.0+deadbeef\nhome /lunate-run/lunate-home (LUNATE_HOME)",
            (instance / "lunate-version.txt").read_text().strip(),
        )
        run = json.loads((self.run_root("run-version") / "run.json").read_text())
        # The version comes first and the resolved home after it, so the build is the first line.
        self.assertEqual("0.9.0+deadbeef", run["instances"][0]["lunateVersion"])

    def test_a_binary_without_a_version_leaves_the_record_absent(self) -> None:
        result = self.run_adapter(
            *self.base_arguments(
                "--dry-run",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-no-version",
                "--env",
                "FAKE_API_KEY",
            ),
            environment=self.adapter_environment(FAKE_LUNATE_VERSION=""),
        )

        # A probe that printed nothing leaves the record absent; it does not fail the instance.
        self.assertEqual(0, result.returncode, result.stderr)
        run = json.loads((self.run_root("run-no-version") / "run.json").read_text())
        self.assertIsNone(run["instances"][0]["lunateVersion"])
        self.assertTrue(run["instances"][0]["completed"])

    def framing(self, text: str) -> Path:
        path = self.tmp / "framing.md"
        path.write_text(text, encoding="utf-8")
        return path

    def test_a_framing_wraps_the_issue_and_the_tool_selection_reaches_the_agent(self) -> None:
        framing = self.framing(
            "<!-- the reader's note: equivalent to mini-swe-agent's template -->\n"
            "## Workflow\n\nFix the issue:\n\n{{problem_statement}}\n\n## Stop\n\nStop when verified.\n"
        )

        result = self.run_adapter(
            *self.base_arguments(
                "--dry-run",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-framed",
                "--env",
                "FAKE_API_KEY",
                "--framing",
                str(framing),
                "--tools",
                "read, write,edit,bash",
            )
        )

        self.assertEqual(0, result.returncode, result.stderr)
        instance = self.run_root("run-framed") / "alpha__one-1"
        prompt = (instance / "prompt.md").read_text()
        # The issue is in the template at its placeholder, and the reader's comment is not sent.
        self.assertIn("Fix the issue:\n\nFix the alpha parser.", prompt)
        self.assertIn("## Stop", prompt)
        self.assertNotIn("{{problem_statement}}", prompt)
        self.assertNotIn("<!--", prompt)
        self.assertNotIn("reader's note", prompt)
        # The selection is normalised once and reaches the product's own flag inside the image.
        arguments = json.loads(self.docker_args.read_text())
        self.assertIn("LUNATE_TOOLS=read,write,edit,bash", arguments)
        self.assertIn('--tools "$LUNATE_TOOLS"', (instance / "run.sh").read_text())
        run = json.loads((self.run_root("run-framed") / "run.json").read_text())
        self.assertEqual(str(framing), run["framing"])
        self.assertEqual("read,write,edit,bash", run["tools"])

    def test_a_framing_without_the_issue_placeholder_is_refused(self) -> None:
        framing = self.framing("Fix whatever is broken.\n")

        result = self.run_adapter(
            *self.base_arguments(
                "--dry-run",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-no-placeholder",
                "--env",
                "FAKE_API_KEY",
                "--framing",
                str(framing),
            )
        )

        self.assertEqual(2, result.returncode, result.stderr)
        self.assertIn("{{problem_statement}}", result.stderr)
        self.assertFalse(self.docker_args.exists())
        self.assertFalse(self.run_root("run-no-placeholder").exists())

    def test_a_missing_framing_file_is_refused(self) -> None:
        result = self.run_adapter(
            *self.base_arguments(
                "--dry-run",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-missing-framing",
                "--env",
                "FAKE_API_KEY",
                "--framing",
                str(self.tmp / "absent.md"),
            )
        )

        self.assertEqual(2, result.returncode, result.stderr)
        self.assertIn("absent.md", result.stderr)
        self.assertFalse(self.docker_args.exists())

    def test_an_empty_tool_selection_is_refused(self) -> None:
        result = self.run_adapter(
            *self.base_arguments(
                "--dry-run",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-empty-tools",
                "--env",
                "FAKE_API_KEY",
                "--tools",
                " , ",
            )
        )

        self.assertEqual(2, result.returncode, result.stderr)
        self.assertIn("comma-separated list of tool names", result.stderr)
        self.assertFalse(self.docker_args.exists())

    def test_a_lunate_home_carries_only_settings_and_providers(self) -> None:
        home = self.tmp / "home"
        home.mkdir()
        (home / "settings.json").write_text(
            json.dumps({"schemaVersion": 2, "tools": {"extra": ["semantic_search"]}}),
            encoding="utf-8",
        )
        (home / "providers.json").write_text(json.dumps({"providers": {}}), encoding="utf-8")
        (home / "auth.json").write_text(json.dumps({"openai": SECRET}), encoding="utf-8")

        result = self.run_adapter(
            *self.base_arguments(
                "--dry-run",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-home",
                "--lunate-home",
                str(home),
                "--env",
                "FAKE_API_KEY",
            )
        )

        self.assertEqual(0, result.returncode, result.stderr)
        copied = self.run_root("run-home") / "lunate-home"
        self.assertEqual(
            ["providers.json", "settings.json"],
            sorted(path.name for path in copied.iterdir()),
        )
        self.assertIn(
            "semantic_search", (copied / "settings.json").read_text(encoding="utf-8")
        )
        instance_home = self.run_root("run-home") / "alpha__one-1" / "lunate-home"
        self.assertIn(
            "semantic_search",
            (instance_home / "settings.json").read_text(encoding="utf-8"),
        )
        run = json.loads((self.run_root("run-home") / "run.json").read_text())
        self.assertEqual(str(home), run["lunateHome"])
        instance = self.run_root("run-home") / "alpha__one-1"
        self.assertIn("LUNATE_HOME=/lunate-run/lunate-home", (instance / "run.sh").read_text())

    def test_a_home_with_a_model_catalog_copies_it_beside_settings_and_providers(self) -> None:
        home = self.tmp / "home-models"
        home.mkdir()
        (home / "settings.json").write_text(
            json.dumps({"schemaVersion": 2, "tools": {"extra": ["semantic_search"]}}),
            encoding="utf-8",
        )
        (home / "providers.json").write_text(
            json.dumps({"schemaVersion": 1, "providers": []}), encoding="utf-8"
        )
        (home / "models.json").write_text(
            json.dumps(
                {
                    "schemaVersion": 2,
                    "models": [
                        {
                            "id": "bench/embed",
                            "provider": "openai",
                            "contextWindow": 8191,
                            "supportsTools": False,
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )

        result = self.run_adapter(
            *self.base_arguments(
                "--dry-run",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-home-models",
                "--lunate-home",
                str(home),
                "--env",
                "FAKE_API_KEY",
            )
        )

        self.assertEqual(0, result.returncode, result.stderr)
        copied = self.run_root("run-home-models") / "lunate-home"
        self.assertEqual(
            ["models.json", "providers.json", "settings.json"],
            sorted(path.name for path in copied.iterdir()),
        )
        self.assertEqual(
            "bench/embed",
            json.loads((copied / "models.json").read_text(encoding="utf-8"))["models"][0]["id"],
        )
        instance_home = self.run_root("run-home-models") / "alpha__one-1" / "lunate-home"
        self.assertEqual(
            "bench/embed",
            json.loads((instance_home / "models.json").read_text(encoding="utf-8"))["models"][0][
                "id"
            ],
        )

    def test_a_home_that_names_a_credential_gets_it_forwarded(self) -> None:
        # #1035: the home's provider is not the chat model's. Forwarding only the chat model's
        # variable leaves the embeddings provider unresolvable in the container, and the tool is
        # not offered at all — so the "tool on" arm silently measures the "tool off" arm.
        home = self.tmp / "home-on"
        home.mkdir()
        (home / "settings.json").write_text(
            json.dumps(
                {
                    "schemaVersion": 2,
                    "profiles": {"embed": {"provider": "or-embed", "model": "text-embedding-3-small"}},
                    "usages": {"embeddings": "embed"},
                    "tools": {"extra": ["semantic_search"]},
                }
            ),
            encoding="utf-8",
        )
        (home / "providers.json").write_text(
            json.dumps(
                {
                    "schemaVersion": 1,
                    "providers": [
                        {
                            "name": "or-embed",
                            "kind": "openai",
                            "baseUrl": "https://example.invalid/v1",
                            "credentialReference": "env:HOME_API_KEY",
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )

        result = self.run_adapter(
            *self.base_arguments(
                "--dry-run",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-home-credentials",
                "--lunate-home",
                str(home),
                "--env",
                "FAKE_API_KEY",
            ),
            environment=self.adapter_environment(HOME_API_KEY=SECRET),
        )

        self.assertEqual(0, result.returncode, result.stderr)
        run = json.loads((self.run_root("run-home-credentials") / "run.json").read_text())
        self.assertEqual(["FAKE_API_KEY", "HOME_API_KEY"], run["forwardedEnvironment"])
        environment = (self.docker_args.parent / (self.docker_args.name + ".envs")).read_text()
        self.assertIn("HOME_API_KEY", environment)

    def test_a_home_referencing_an_unset_credential_is_refused(self) -> None:
        home = self.tmp / "home-missing"
        home.mkdir()
        (home / "settings.json").write_text(
            json.dumps({"schemaVersion": 2, "usages": {"embeddings": "embed"}}), encoding="utf-8"
        )
        (home / "providers.json").write_text(
            json.dumps(
                {
                    "schemaVersion": 1,
                    "providers": [{"name": "or-embed", "credentialReference": "env:ABSENT_API_KEY"}],
                }
            ),
            encoding="utf-8",
        )

        result = self.run_adapter(
            *self.base_arguments(
                "--dry-run",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-home-missing",
                "--lunate-home",
                str(home),
                "--env",
                "FAKE_API_KEY",
            )
        )

        self.assertNotEqual(0, result.returncode)
        self.assertIn("ABSENT_API_KEY", result.stderr)

    def test_the_dry_run_selects_exactly_one_instance(self) -> None:
        result = self.run_adapter(
            *self.base_arguments(
                "--dry-run",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-10",
                "--env",
                "FAKE_API_KEY",
            )
        )

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue((self.run_root("run-10") / "alpha__one-1").is_dir())
        self.assertFalse((self.run_root("run-10") / "beta__two-2").exists())

    def test_two_instances_with_dry_run_is_a_usage_error(self) -> None:
        result = self.run_adapter(
            *self.base_arguments(
                "--dry-run",
                "--instance",
                "alpha__one-1",
                "--instance",
                "beta__two-2",
            )
        )

        self.assertEqual(2, result.returncode)
        self.assertIn("exactly one", result.stderr)
        self.assertFalse(self.output.exists())

    def test_the_official_dataset_loader_is_used_without_a_local_file(self) -> None:
        arguments = self.base_arguments(
            "--dry-run",
            "--instance",
            "alpha__one-1",
            "--run-id",
            "run-9",
            "--env",
            "FAKE_API_KEY",
        )
        arguments = [
            argument for argument in arguments if argument not in ("--dataset-file", str(self.dataset))
        ]

        result = self.run_adapter(*arguments)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue((self.run_root("run-9") / "alpha__one-1" / "trajectory.jsonl").is_file())

    def test_the_official_harness_receives_the_prediction_and_its_report_is_kept(self) -> None:
        result = self.run_adapter(
            *self.base_arguments(
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-5",
                "--env",
                "FAKE_API_KEY",
                "--evaluate",
                "always",
            )
        )

        self.assertEqual(0, result.returncode, result.stderr)
        prediction = json.loads(
            (self.run_root("run-5") / "predictions.jsonl").read_text().splitlines()[0]
        )
        self.assertEqual("alpha__one-1", prediction["instance_id"])
        self.assertEqual("example/model", prediction["model_name_or_path"])
        self.assertIn("+42", prediction["model_patch"])
        run = json.loads((self.run_root("run-5") / "run.json").read_text())
        command = run["evaluation"]["command"]
        self.assertEqual("swebench.harness.run_evaluation", command[command.index("-m") + 1])
        self.assertTrue(run["evaluation"]["requested"])
        self.assertEqual(0, run["evaluation"]["exitCode"])
        self.assertTrue((self.run_root("run-5") / "official-results.json").is_file())
        self.assertTrue((self.run_root("run-5") / "alpha__one-1" / "official-report.json").is_file())
        self.assertIn("resolved=True", result.stderr)

    def test_a_missing_image_is_pulled(self) -> None:
        result = self.run_adapter(
            *self.base_arguments(
                "--dry-run",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-7",
                "--env",
                "FAKE_API_KEY",
            ),
            environment=self.adapter_environment(FAKE_IMAGE_MISSING="1"),
        )

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertTrue((self.run_root("run-7") / "alpha__one-1" / "image-pull.log").is_file())
        self.assertIn("pulling example/alpha-one:latest", result.stderr)

    def test_a_patch_collector_failure_is_reported_as_itself(self) -> None:
        traceback = (
            "Traceback (most recent call last):\n"
            '  File "/lunate-run/collect_patch.py", line 8, in <module>\n'
            "    def git(*args: str) -> subprocess.CompletedProcess[bytes]:\n"
            "TypeError: 'type' object is not subscriptable\n"
        )

        result = self.run_adapter(
            *self.base_arguments(
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-10",
                "--evaluate",
                "always",
                "--env",
                "FAKE_API_KEY",
            ),
            environment=self.adapter_environment(
                FAKE_COLLECTOR_EXIT="1", FAKE_COLLECTOR_LOG=traceback
            ),
        )

        self.assertEqual(1, result.returncode)
        self.assertIn("patch collector failed", result.stderr)
        instance = self.run_root("run-10") / "alpha__one-1"
        self.assertTrue((instance / "collector.log").is_file())
        self.assertTrue((instance / "patch.diff").is_file())
        run = json.loads((self.run_root("run-10") / "run.json").read_text())
        row = run["instances"][0]
        self.assertFalse(row["completed"])
        self.assertFalse(row["hasPatch"])
        self.assertEqual(1, row["collectorExitCode"])
        self.assertIn("patch collector failed", row["failure"])
        self.assertIn("TypeError: 'type' object is not subscriptable", row["failure"])
        self.assertIn("Traceback (most recent call last)", row["collectorTraceback"])
        self.assertFalse(run["evaluation"]["requested"])
        prediction = json.loads(
            (self.run_root("run-10") / "predictions.jsonl").read_text().splitlines()[0]
        )
        self.assertEqual("", prediction["model_patch"])

    def test_a_non_zero_lunate_exit_is_an_honest_failure(self) -> None:
        result = self.run_adapter(
            *self.base_arguments(
                "--dry-run",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-8",
                "--env",
                "FAKE_API_KEY",
            ),
            environment=self.adapter_environment(FAKE_EXIT="2"),
        )

        self.assertEqual(1, result.returncode)
        self.assertIn("exit 2", result.stderr)
        run = json.loads((self.run_root("run-8") / "run.json").read_text())
        self.assertEqual(2, run["instances"][0]["exitCode"])
        self.assertFalse(run["instances"][0]["completed"])

    def test_cost_and_time_limits_reach_the_agent(self) -> None:
        result = self.run_adapter(
            *self.base_arguments(
                "--dry-run",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-limits",
                "--env",
                "FAKE_API_KEY",
                "--max-cost",
                "12.5",
                "--max-time",
                "600",
            )
        )

        self.assertEqual(0, result.returncode, result.stderr)
        arguments = json.loads(self.docker_args.read_text())
        self.assertIn("LUNATE_MAX_COST=12.5", arguments)
        self.assertIn("LUNATE_MAX_TIME=600", arguments)
        script = (self.run_root("run-limits") / "alpha__one-1" / "run.sh").read_text()
        self.assertIn("--max-cost", script)
        self.assertIn("--max-time", script)
        run = json.loads((self.run_root("run-limits") / "run.json").read_text())
        self.assertEqual(12.5, run["maxCostUsd"])
        self.assertEqual(600, run["maxTimeSeconds"])

    def test_the_step_ceiling_reaches_the_agent(self) -> None:
        result = self.run_adapter(
            *self.base_arguments(
                "--dry-run",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-steps",
                "--env",
                "FAKE_API_KEY",
                "--max-steps",
                "50",
            )
        )

        self.assertEqual(0, result.returncode, result.stderr)
        arguments = json.loads(self.docker_args.read_text())
        self.assertIn("LUNATE_MAX_STEPS=50", arguments)
        script = (self.run_root("run-steps") / "alpha__one-1" / "run.sh").read_text()
        self.assertIn('--max-steps "$LUNATE_MAX_STEPS"', script)
        run = json.loads((self.run_root("run-steps") / "run.json").read_text())
        self.assertEqual(50, run["maxSteps"])

    def test_the_official_harness_receives_the_worker_count(self) -> None:
        result = self.run_adapter(
            *self.base_arguments(
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-workers",
                "--env",
                "FAKE_API_KEY",
                "--evaluate",
                "always",
                "--max-workers",
                "2",
            )
        )

        self.assertEqual(0, result.returncode, result.stderr)
        run = json.loads((self.run_root("run-workers") / "run.json").read_text())
        command = run["evaluation"]["command"]
        self.assertEqual("2", command[command.index("--max_workers") + 1])

    def test_a_local_dataset_record_without_an_image_gets_the_resolved_image(self) -> None:
        dataset = self.tmp / "old-dataset.json"
        dataset.write_text(
            json.dumps(
                [
                    {
                        "instance_id": "alpha__one-1",
                        "problem_statement": "Fix the alpha parser.",
                        "repo": "alpha/one",
                    }
                ]
            ),
            encoding="utf-8",
        )
        arguments = self.base_arguments(
            "--dry-run",
            "--instance",
            "alpha__one-1",
            "--run-id",
            "run-image",
            "--env",
            "FAKE_API_KEY",
        )
        arguments[arguments.index("--dataset-file") + 1] = str(dataset)

        result = self.run_adapter(*arguments)

        self.assertEqual(0, result.returncode, result.stderr)
        written = json.loads((self.run_root("run-image") / "dataset.json").read_text())
        self.assertEqual("swebench/sweb.eval.x86_64.alpha_1776_one-1", written[0]["image"])


    def test_a_402_marks_the_instance_as_infrastructure(self) -> None:
        trajectory = json.dumps(
            {
                "type": "run_error",
                "runId": "run_1",
                "message": "Run failed: HTTP 402 Payment Required: credits exhausted",
            }
        ) + "\n"

        result = self.run_adapter(
            *self.base_arguments(
                "--dry-run",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-402",
                "--env",
                "FAKE_API_KEY",
            ),
            environment=self.adapter_environment(FAKE_EXIT="1", FAKE_TRAJECTORY=trajectory),
        )

        self.assertEqual(1, result.returncode)
        self.assertIn("provider billing error", result.stderr)
        run = json.loads((self.run_root("run-402") / "run.json").read_text())
        self.assertEqual("billing", run["instances"][0]["infraFailure"]["kind"])
        self.assertEqual(402, run["instances"][0]["infraFailure"]["status"])
        self.assertEqual("billing", run["infraFailure"]["kind"])
        self.assertEqual("alpha__one-1", run["infraFailure"]["instanceId"])

    def test_no_session_instance_is_an_infrastructure_failure_not_an_arm_result(self) -> None:
        result = self.run_adapter(
            *self.base_arguments(
                "--dry-run",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-no-session",
                "--env",
                "FAKE_API_KEY",
            ),
            environment=self.adapter_environment(
                FAKE_EXIT="2", FAKE_TRAJECTORY="", FAKE_COLLECTOR_LOG=""
            ),
        )

        self.assertEqual(1, result.returncode)
        run = json.loads((self.run_root("run-no-session") / "run.json").read_text())
        row = run["instances"][0]
        self.assertEqual("no_session", row["infraFailure"]["kind"])
        self.assertIn("no session", row["failure"])
        self.assertFalse(row["hasTrajectory"])

    def test_a_signal_killed_run_is_an_infrastructure_failure_naming_the_signal(self) -> None:
        trajectory = (
            REPOSITORY_ROOT / "tests" / "fixtures" / "swebench" / "infra" / "killed-mid-run.jsonl"
        ).read_text(encoding="utf-8")

        result = self.run_adapter(
            *self.base_arguments(
                "--dry-run",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-killed",
                "--env",
                "FAKE_API_KEY",
            ),
            environment=self.adapter_environment(
                FAKE_DOCKER_EXIT="137",
                FAKE_EXIT_FILE="missing",
                FAKE_PATCH_MISSING="1",
                FAKE_COLLECTOR_EXIT_FILE="missing",
                FAKE_TRAJECTORY=trajectory,
            ),
        )

        self.assertEqual(1, result.returncode)
        self.assertIn("SIGKILL", result.stderr)
        run = json.loads((self.run_root("run-killed") / "run.json").read_text())
        row = run["instances"][0]
        self.assertEqual(137, row["exitCode"])
        self.assertFalse(row["hasExitCodeFile"])
        self.assertFalse(row["hasPatch"])
        self.assertEqual("killed", row["infraFailure"]["kind"])
        self.assertEqual("SIGKILL", row["infraFailure"]["signal"])
        self.assertEqual(9, row["infraFailure"]["signalNumber"])
        self.assertIn("SIGKILL", row["infraFailure"]["message"])
        self.assertIn("SIGKILL", row["failure"])
        self.assertNotEqual("exit 137", row["failure"])

    def test_a_recorded_terminal_event_is_not_signal_killed(self) -> None:
        trajectory = "\n".join(
            json.dumps(event)
            for event in (
                {"type": "run_started", "runId": "run_1"},
                {"type": "run_finished", "stopReason": "stop"},
            )
        ) + "\n"

        result = self.run_adapter(
            *self.base_arguments(
                "--dry-run",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-terminal-event",
                "--env",
                "FAKE_API_KEY",
            ),
            environment=self.adapter_environment(
                FAKE_DOCKER_EXIT="137",
                FAKE_EXIT_FILE="missing",
                FAKE_PATCH_MISSING="1",
                FAKE_COLLECTOR_EXIT_FILE="missing",
                FAKE_TRAJECTORY=trajectory,
            ),
        )

        self.assertEqual(1, result.returncode)
        self.assertNotIn("SIGKILL", result.stderr)
        run = json.loads((self.run_root("run-terminal-event") / "run.json").read_text())
        row = run["instances"][0]
        self.assertEqual(137, row["exitCode"])
        self.assertFalse(row["hasExitCodeFile"])
        self.assertFalse(row["hasPatch"])
        self.assertIsNone(row["infraFailure"])

    def test_a_written_exit_code_file_is_not_signal_killed_even_when_failing(self) -> None:
        trajectory = (
            REPOSITORY_ROOT / "tests" / "fixtures" / "swebench" / "infra" / "killed-mid-run.jsonl"
        ).read_text(encoding="utf-8")
        for exit_code in ("1", "137"):
            with self.subTest(exit_code=exit_code):
                result = self.run_adapter(
                    *self.base_arguments(
                        "--dry-run",
                        "--instance",
                        "alpha__one-1",
                        "--run-id",
                        f"run-wrote-{exit_code}",
                        "--env",
                        "FAKE_API_KEY",
                    ),
                    environment=self.adapter_environment(
                        FAKE_DOCKER_EXIT=exit_code,
                        FAKE_EXIT=exit_code,
                        FAKE_PATCH_MISSING="1",
                        FAKE_TRAJECTORY=trajectory,
                    ),
                )

                self.assertEqual(1, result.returncode)
                run = json.loads(
                    (self.run_root(f"run-wrote-{exit_code}") / "run.json").read_text()
                )
                row = run["instances"][0]
                self.assertTrue(row["hasExitCodeFile"])
                self.assertEqual(int(exit_code), row["exitCode"])
                self.assertIsNone(row["infraFailure"])

    def test_a_started_session_without_a_model_call_is_not_no_session(self) -> None:
        trajectory = json.dumps({"type": "run_started", "runId": "run_1"}) + "\n"
        result = self.run_adapter(
            *self.base_arguments(
                "--dry-run",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-started-no-call",
                "--env",
                "FAKE_API_KEY",
            ),
            environment=self.adapter_environment(
                FAKE_EXIT="2",
                FAKE_TRAJECTORY=trajectory,
                FAKE_COLLECTOR_LOG="",
            ),
        )

        self.assertEqual(1, result.returncode)
        run = json.loads((self.run_root("run-started-no-call") / "run.json").read_text())
        row = run["instances"][0]
        self.assertIsNone(row["infraFailure"])
        self.assertEqual(2, row["exitCode"])
        self.assertNotIn("no session", str(row.get("failure") or ""))

    def test_a_402_starts_no_further_instance(self) -> None:
        trajectory = json.dumps(
            {
                "type": "run_error",
                "runId": "run_1",
                "message": "Run failed: HTTP 402 Payment Required: credits exhausted",
            }
        ) + "\n"
        calls = self.tmp / "docker-calls.jsonl"

        result = self.run_adapter(
            *self.base_arguments(
                "--instance",
                "alpha__one-1",
                "--instance",
                "beta__two-2",
                "--run-id",
                "run-402-two",
                "--env",
                "FAKE_API_KEY",
                "--evaluate",
                "never",
            ),
            environment=self.adapter_environment(
                FAKE_EXIT="1",
                FAKE_TRAJECTORY=trajectory,
                FAKE_DOCKER_CALLS=str(calls),
            ),
        )

        self.assertEqual(1, result.returncode, result.stderr)
        run = json.loads((self.run_root("run-402-two") / "run.json").read_text())
        self.assertEqual(["alpha__one-1"], [item["instanceId"] for item in run["instances"]])
        runs = [
            json.loads(line)
            for line in calls.read_text(encoding="utf-8").splitlines()
            if line
        ]
        self.assertEqual(1, len([call for call in runs if call["kind"] == "run"]))



if __name__ == "__main__":
    unittest.main()
