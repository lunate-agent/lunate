import contextlib
import http.server
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock
from pathlib import Path

REPOSITORY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY / "scripts" / "eval"))

from swebench_run_support import (  # noqa: E402
    arm_chat_model,
    arm_credentials,
    arm_framing,
    arm_print_overlay,
    arm_id,
    arm_instance_spend,
    arm_tool,
    arm_tools,
    arm_tools_flag,
    build_commit,
    build_record,
    decision_home_files,
    decision_model_id,
    elapsed_seconds,
    embeddings_model_id,
    evidence_path,
    instance_spend,
    load_definition,
    load_presets,
    load_subset,
    official_counts,
    print_overlay_home_files,
    priced_spend,
    provider_preset,
    record_spend,
    render_markdown,
    row_infrastructure_failure,
    same_build,
    semantic_search_enabled,
    semantic_search_home_files,
    summarize_arm,
    trajectory_totals,
)
import swebench_baseline  # noqa: E402
import swebench_budget  # noqa: E402
from swebench_baseline import baseline_command, run_baseline_instance  # noqa: E402
from swebench_pricing import (  # noqa: E402
    declared_role_prices,
    lunate_price,
    missing_price_error,
    price_records,
)
from swebench_support import forwarded_environment, home_credentials  # noqa: E402
from swebench_process import safe  # noqa: E402
import swebench_run  # noqa: E402

EVAL = REPOSITORY / "eval" / "swebench"
FRAMING = "framings/swebench-task-template.md"


def on_arm() -> dict:
    """The tool-on arm the prepared-home tests exercise; the pinned definition is framed now."""
    return {
        "arm": "semantic-search-on",
        "tool": "lunate",
        "tier": "budget",
        "id": "opencode-go/deepseek-v4.1-flash",
        "credential": "OPENCODE_GO_API_KEY",
        "semanticSearch": "on",
        "embeddings": {
            "id": "openrouter/openai/text-embedding-3-small",
            "credential": "OPENROUTER_API_KEY",
        },
        "note": "The same budget model with semantic_search enabled.",
    }


def table_rows(markdown: str) -> tuple[list[str], list[dict[str, str]]]:
    """The rendered arm table's column names and its rows, keyed by column."""
    lines = markdown.splitlines()
    header = next(line for line in lines if line.startswith("| Arm |"))
    columns = [cell.strip() for cell in header.strip("|").split("|")]
    rows = [
        dict(zip(columns, [cell.strip() for cell in line.strip("|").split("|")]))
        for line in lines
        if line.startswith("| ") and "---" not in line and not line.startswith("| Arm |")
    ]
    return columns, rows


def clean_docker(root: Path) -> Path:
    """A fake container engine whose names are all absent, for orchestrator subprocess tests."""
    script = root / "fake-docker"
    script.write_text(
        "#!/usr/bin/env python3\n"
        "import sys\n"
        "if sys.argv[1:3] == ['container', 'inspect']:\n"
        "    print('Error response from daemon: No such container: ' + sys.argv[-1],\n"
        "          file=sys.stderr)\n"
        "    sys.exit(1)\n"
        "sys.exit(0)\n",
        encoding="utf-8",
    )
    script.chmod(0o755)
    return script


class StubProvider:
    """A local HTTP endpoint that answers one canned body, so no test reaches a provider."""

    def __init__(self, status: int, body: object):
        self.status = status
        self.body = body
        self.requests: list[str] = []
        stub = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                stub.requests.append(self.path)
                payload = json.dumps(stub.body).encode("utf-8")
                self.send_response(stub.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *arguments: object) -> None:
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self) -> str:
        self.thread.start()
        return f"http://127.0.0.1:{self.server.server_address[1]}"

    def __exit__(self, *exception: object) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(5)


class SwebenchRunDefinitionTests(unittest.TestCase):
    def test_the_pinned_subset_is_the_stride_rule(self) -> None:
        subset = load_subset(EVAL / "instances.txt")
        official = [
            line.strip()
            for line in (REPOSITORY / "tests" / "fixtures" / "swebench" / "verified-test-ids.txt")
            .read_text(encoding="utf-8")
            .splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]

        self.assertEqual(500, len(official))
        # The fixed sample: 100 unique instances, every 5th id of the official order.
        self.assertEqual(100, len(subset))
        self.assertEqual(100, len(set(subset)))
        self.assertEqual([official[index] for index in range(0, 500, 5)], subset)
        # It keeps every id of the previous 50-instance sample and the #1154 runs' 27.
        previous = [official[index] for index in range(0, 500, 10)]
        compared = load_subset(EVAL / "runs" / "1044-frontier-luna" / "instances.txt")
        self.assertEqual(27, len(compared))
        self.assertLessEqual(set(previous), set(subset))
        self.assertLessEqual(set(compared), set(subset))

    def test_the_pinned_arms_are_the_three_comparison_arms(self) -> None:
        definition = load_definition(EVAL / "run.json")
        arms = definition["models"]

        self.assertEqual(
            ["framed", "framed-minimal", "off-fresh"],
            [arm_id(arm) for arm in arms],
        )
        self.assertEqual({"lunate"}, {arm_tool(arm) for arm in arms})
        self.assertEqual("SWE-bench/SWE-bench_Verified", definition["dataset"])
        self.assertIn("Every 5th instance id", definition["selection"])
        # The card's cap: one run stops at US$3.00 and reports what it got.
        self.assertEqual(3, definition["limits"]["maxCostUsd"])
        self.assertEqual(3, definition["baseline"]["costLimitUsd"])
        # All three arms run the one budget model, so the comparison is the framing and the tools.
        self.assertEqual(
            {"opencode-go/deepseek-v4.1-flash"}, {arm_chat_model(arm) for arm in arms}
        )

    def test_the_framed_pair_names_the_template_and_the_minimal_tool_set(self) -> None:
        definition = load_definition(EVAL / "run.json")
        framed, minimal, off = definition["models"]

        self.assertEqual(FRAMING, arm_framing(framed))
        self.assertEqual(FRAMING, arm_framing(minimal))
        # The framed arm runs the product's full set; only the minimal arm restricts it, through
        # the CLI's own --tools list, which the orchestrator passes verbatim.
        self.assertIsNone(arm_tools(framed))
        self.assertIsNone(arm_tools_flag(framed))
        self.assertEqual(["read", "write", "edit", "bash"], arm_tools(minimal))
        self.assertEqual("read,write,edit,bash", arm_tools_flag(minimal))
        self.assertIsNone(arm_framing(off))
        self.assertIsNone(arm_tools(off))

    def test_the_off_fresh_arm_is_the_unchanged_off_arm(self) -> None:
        off = next(
            arm
            for arm in load_definition(EVAL / "run.json")["models"]
            if arm_id(arm) == "off-fresh"
        )

        # fifty-instance-off-baseline's off arm: budget model, semantic_search off, no home, all
        # tools. Only the name and note differ, so its numbers move with the collector fix alone.
        self.assertEqual(
            {
                "arm": "off-fresh",
                "tool": "lunate",
                "tier": "budget",
                "id": "opencode-go/deepseek-v4.1-flash",
                "credential": "OPENCODE_GO_API_KEY",
                "semanticSearch": "off",
            },
            {key: value for key, value in off.items() if key != "note"},
        )
        self.assertFalse(semantic_search_enabled(off))
        self.assertIsNone(embeddings_model_id(off))
        self.assertIn("fifty-instance-off-baseline", off["note"])

    def test_the_pinned_framing_is_a_committed_file_that_names_its_equivalent(self) -> None:
        framing = EVAL / FRAMING
        text = framing.read_text(encoding="utf-8")

        self.assertTrue(framing.is_file())
        # The equivalence is reviewable in the file, not asserted by the harness.
        self.assertIn("mini-swe-agent 2.4.6", text)
        self.assertIn("minisweagent/config/benchmarks/swebench.yaml", text)
        self.assertIn("{{problem_statement}}", text)
        # The template's three parts: the workflow, the boundaries and the stop.
        for step in (
            "Analyze the codebase by finding and reading relevant files",
            "Create a script to reproduce the issue",
            "Edit the source code to resolve the issue",
            "Verify your fix works by running your script again",
            "Test edge cases to ensure your fix is robust",
        ):
            self.assertIn(step, text)
        self.assertIn("MODIFY: Regular source code files in /testbed", text)
        self.assertIn("DO NOT MODIFY: Tests, configuration files", text)
        self.assertIn("You CANNOT continue working", text)
        self.assertIn("stop", text)

    def test_the_on_arm_carries_a_prepared_home(self) -> None:
        on = on_arm()

        home = semantic_search_home_files(on)
        settings = home["settings.json"]
        providers = home["providers.json"]["providers"]

        self.assertEqual(["semantic_search"], settings["tools"]["extra"])
        self.assertEqual("embeddings", settings["usages"]["embeddings"])
        self.assertEqual(
            "openrouter/openai/text-embedding-3-small",
            settings["profiles"]["embeddings"]["model"],
        )
        # The chat model stays on --model, so the home carries no chat profile.
        self.assertNotIn("chat", settings["usages"])
        self.assertEqual(1, len(providers))
        entry = providers[0]
        self.assertEqual("openrouter", entry["kind"])
        self.assertEqual("https://openrouter.ai/api/v1", entry["baseUrl"])
        self.assertEqual(
            "https://openrouter.ai/api/v1", entry["baseUrls"]["openai-chat"]
        )
        self.assertEqual(
            "https://openrouter.ai/api/v1/systemone", entry["baseUrls"]["systemone"]
        )
        self.assertEqual("env:OPENROUTER_API_KEY", entry["credentialReference"])
        self.assertEqual(
            settings["profiles"]["embeddings"]["provider"], entry["name"]
        )
        # The entry is the openrouter preset's own headers, so the provider's attribution
        # headers travel with the arm's embeddings calls; a preset that drops them fails here.
        self.assertEqual(load_presets()["openrouter"]["headers"], entry["headers"])
        self.assertEqual(
            {
                "HTTP-Referer": "https://github.com/lunate-agent/lunate",
                "X-Title": "Lunate",
            },
            entry["headers"],
        )
        self.assertNotIn("OPENROUTER_API_KEY", json.dumps(home).replace("env:OPENROUTER_API_KEY", ""))

    def test_a_print_overlay_home_is_the_row_and_an_off_arm_has_no_home(self) -> None:
        on = {"tier": "budget", "id": "opencode-go/budget", "credential": "KEY", "printOverlay": True}
        off = {"tier": "budget", "id": "opencode-go/budget", "credential": "KEY"}

        self.assertEqual(
            {"settings.json": {"schemaVersion": 2, "printOverlay": True}},
            print_overlay_home_files(on),
        )
        with self.assertRaises(ValueError):
            print_overlay_home_files(off)
        with tempfile.TemporaryDirectory() as directory:
            home = swebench_run.write_print_overlay_home(Path(directory), on)
            self.assertEqual(
                {"schemaVersion": 2, "printOverlay": True},
                json.loads((home / "settings.json").read_text(encoding="utf-8")),
            )
            self.assertIsNone(swebench_run.arm_home(Path(directory), off))
            self.assertEqual(home, swebench_run.arm_home(Path(directory), on))

    def test_a_print_overlay_adds_its_row_to_another_arms_home(self) -> None:
        arm = {
            "tier": "budget",
            "id": "opencode-go/budget",
            "credential": "KEY",
            "semanticSearch": "on",
            "embeddings": {"id": "openrouter/openai/text-embedding-3-small", "credential": "OR"},
            "printOverlay": True,
        }

        files = swebench_run.with_print_overlay(arm, semantic_search_home_files(arm))

        self.assertTrue(files["settings.json"]["printOverlay"])
        self.assertEqual(["semantic_search"], files["settings.json"]["tools"]["extra"])

    def test_the_generated_home_is_the_fixture_the_csharp_binding_test_reads(self) -> None:
        on = on_arm()

        home = semantic_search_home_files(on)
        fixture = REPOSITORY / "tests" / "fixtures" / "eval" / "semantic-search-on"

        self.assertEqual(
            ["models.json", "providers.json", "settings.json"],
            sorted(home),
        )
        for name, payload in home.items():
            with self.subTest(name=name):
                self.assertEqual(
                    payload,
                    json.loads((fixture / name).read_text(encoding="utf-8")),
                )

    def test_the_home_overlays_the_openrouter_embedding_model(self) -> None:
        on = on_arm()

        overlay = semantic_search_home_files(on)["models.json"]["models"][0]

        self.assertEqual("openrouter/openai/text-embedding-3-small", overlay["id"])
        self.assertEqual("openrouter", overlay["provider"])
        self.assertEqual("openai/text-embedding-3-small", overlay["wireId"])
        self.assertEqual("openai-chat", overlay["apiFamily"])
        self.assertEqual(["embeddings"], overlay["capabilities"]["apis"])

    def test_a_configured_embeddings_price_reaches_the_overlay(self) -> None:
        on = on_arm()
        on["embeddings"]["pricing"] = {"input": 5, "output": 0}

        overlay = semantic_search_home_files(on)["models.json"]["models"][0]

        # The product learns the rate the pre-flight resolved, so the overlay's price and the rate
        # the run accounts at are the same entry (#1132).
        self.assertEqual({"input": 5.0, "output": 0.0}, overlay["pricing"])

    def test_the_on_arms_home_credential_is_the_one_the_run_forwards(self) -> None:
        on = on_arm()

        with tempfile.TemporaryDirectory() as directory:
            home = swebench_run.write_semantic_search_home(Path(directory), on)
            names = home_credentials(home)

        # What the adapter forwards for this arm: --env OPENROUTER_API_KEY, whichever route names
        # it. The home's provider entry is the route the tool-on arm resolves its embeddings on.
        self.assertEqual(["OPENROUTER_API_KEY"], names)
        self.assertIn("OPENROUTER_API_KEY", arm_credentials(on))
        with mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": "sk-or-test"}):
            forwarded = forwarded_environment(names)
        # run.json's forwardedEnvironment is exactly these keys (scripts/eval/swebench.py:168,196).
        self.assertEqual({"OPENROUTER_API_KEY": "sk-or-test"}, forwarded)
        self.assertEqual(["OPENROUTER_API_KEY"], sorted(forwarded))

    def test_a_second_decision_arm_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "run.json"
            decision = {
                "tier": "decision",
                "main": {"id": "opencode-go/main", "credential": "KEY"},
                "decision": {"id": "opencode-go/decision", "credential": "KEY"},
                "decisionLayer": "on",
                "note": "advises on routing and stops",
            }
            path.write_text(
                json.dumps(
                    {
                        "dataset": "SWE-bench/SWE-bench_Verified",
                        "split": "test",
                        "instancesFile": "instances.txt",
                        "limits": {"maxCostUsd": 2},
                        "models": [
                            {"tier": "budget", "id": "opencode-go/budget"},
                            {"tier": "frontier", "id": "opencode-go/frontier"},
                            decision,
                            decision,
                        ],
                    }
                ),
                encoding="utf-8",
            )

            with self.assertRaises(ValueError) as raised:
                load_definition(path)

            self.assertIn("at most one decision arm", str(raised.exception))

    def test_a_decision_arm_without_both_models_is_rejected(self) -> None:
        base = {
            "dataset": "SWE-bench/SWE-bench_Verified",
            "split": "test",
            "instancesFile": "instances.txt",
            "limits": {"maxCostUsd": 2},
        }
        single = [
            {"tier": "budget", "id": "opencode-go/budget"},
            {"tier": "frontier", "id": "opencode-go/frontier"},
        ]
        complete = {
            "tier": "decision",
            "main": {"id": "opencode-go/main", "credential": "KEY"},
            "decision": {"id": "opencode-go/decision", "credential": "KEY"},
            "decisionLayer": "on",
            "note": "advises on routing and stops",
        }
        flavours = {
            "'decision' model id": {**complete, "decision": {"credential": "KEY"}},
            "'main' model id": {k: v for k, v in complete.items() if k != "main"},
            "credential variable": {
                **complete,
                "decision": {"id": "opencode-go/decision"},
            },
            "'decisionLayer'": {**complete, "decisionLayer": "sometimes"},
            "note": {k: v for k, v in complete.items() if k != "note"},
        }
        for expected, arm in flavours.items():
            with self.subTest(expected=expected), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "run.json"
                path.write_text(
                    json.dumps({**base, "models": [*single, arm]}), encoding="utf-8"
                )

                with self.assertRaises(ValueError) as raised:
                    load_definition(path)

                self.assertIn(expected, str(raised.exception))

    def test_a_duplicate_instance_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "instances.txt"
            path.write_text("# comment\nalpha__one-1\nalpha__one-1\n", encoding="utf-8")

            with self.assertRaises(ValueError):
                load_subset(path)

    def test_the_baseline_command_carries_the_registry_and_session_header(self) -> None:
        definition = load_definition(EVAL / "run.json")
        baseline = {
            "arm": "baseline",
            "tool": "mini-swe-agent",
            "tier": "budget",
            "id": "opencode-go/deepseek-v4.1-flash",
            "credential": "OPENCODE_GO_API_KEY",
        }

        command = baseline_command(
            definition,
            "alpha__one-1",
            baseline,
            Path("trajectory.json"),
            5.0,
        )

        self.assertIn("swebench-single", command)
        self.assertIn("--exit-immediately", command)
        self.assertIn("swebench.yaml", command)
        self.assertTrue(any("mini-swe-agent.yaml" in part for part in command))
        self.assertTrue(any("model.litellm_model_registry=" in part for part in command))
        self.assertTrue(any("model.model_kwargs.api_base=" in part for part in command))
        self.assertIn("agent.step_limit=50", command)
        self.assertIn("agent.cost_limit=3.0000", command)


class SwebenchFrontierDefinitionTests(unittest.TestCase):
    """The frontier comparison's definition is committed with the allowance it spends against."""

    def definition(self) -> dict:
        return load_definition(EVAL / "frontier.json")

    def test_every_provider_its_arms_spend_with_names_its_allowance_endpoint(self) -> None:
        definition = self.definition()
        providers = {provider_preset(arm_chat_model(arm)) for arm in definition["models"]}
        balance = definition["providerBalance"]

        self.assertEqual({"opencode-go"}, providers)
        self.assertLessEqual(providers, set(balance))
        self.assertEqual(
            "https://opencode.ai/inference/go/v1/usage", balance["opencode-go"]["url"]
        )
        self.assertEqual("quota", balance["opencode-go"]["kind"])

    def test_the_definition_is_the_1044_comparison_over_its_committed_sample(self) -> None:
        definition = self.definition()
        arms = {arm_id(arm): arm for arm in definition["models"]}

        self.assertEqual({"semantic-search-off", "baseline"}, set(arms))
        self.assertEqual({"lunate", "mini-swe-agent"}, {arm_tool(arm) for arm in arms.values()})
        self.assertEqual(
            {"opencode-go/gpt-6-luna"}, {arm_chat_model(arm) for arm in arms.values()}
        )
        # The definition repeats the #1044 sample instead of inventing a new one.
        summary = json.loads(
            (
                EVAL
                / "runs"
                / "1044-frontier-luna"
                / "semantic-search-off.summary.json"
            ).read_text(encoding="utf-8")
        )
        self.assertEqual(summary["subset"], load_subset(EVAL / definition["instancesFile"]))

    def test_every_model_the_definition_names_resolves_a_price(self) -> None:
        # The price pre-flight runs before the balance check, so an unpriced baseline model would
        # stop the run before the allowance is ever read.
        definition = self.definition()

        records = price_records(definition, definition["models"])

        self.assertIsNone(missing_price_error(records))


class SwebenchRunAdapterCommandTests(unittest.TestCase):
    def definition(self, home: str | None) -> dict:
        return {
            "_adapter": str(REPOSITORY / "scripts" / "eval" / "swebench.py"),
            "_lunate_bin": str(REPOSITORY / "artifacts" / "linux-x64" / "lunate"),
            "_lunate_home": home,
            "_config_dir": str(EVAL),
            "_eval_python": sys.executable,
            "_docker": "docker",
            "dataset": "SWE-bench/SWE-bench_Verified",
            "split": "test",
            "limits": {"maxTimeSeconds": 1800},
            "instanceTimeoutSeconds": 1800,
        }

    def test_a_lunate_home_reaches_the_adapter_and_the_off_arm_omits_it(self) -> None:
        model = {"tier": "budget", "id": "example/model", "credential": "OPENROUTER_API_KEY"}

        with_home = swebench_run.adapter_command(
            self.definition("/tmp/prepared-home"), "alpha__one-1", model, 5.0, Path("/tmp/out")
        )
        without_home = swebench_run.adapter_command(
            self.definition(None), "alpha__one-1", model, 5.0, Path("/tmp/out")
        )

        self.assertEqual("/tmp/prepared-home", with_home[with_home.index("--lunate-home") + 1])
        self.assertNotIn("--lunate-home", without_home)
        self.assertEqual(
            [part for part in without_home if part != "--lunate-home"],
            [part for part in with_home if part not in ("--lunate-home", "/tmp/prepared-home")],
        )

    def test_the_framed_minimal_arm_passes_exactly_its_tool_selection(self) -> None:
        definition = load_definition(EVAL / "run.json")
        minimal = next(arm for arm in definition["models"] if arm_id(arm) == "framed-minimal")

        command = swebench_run.adapter_command(
            {**self.definition(None), "_config_dir": str(EVAL)},
            "alpha__one-1",
            minimal,
            5.0,
            Path("/tmp/out"),
        )

        self.assertEqual("read,write,edit,bash", command[command.index("--tools") + 1])
        self.assertEqual(
            str((EVAL / FRAMING).resolve()), command[command.index("--framing") + 1]
        )

    def test_the_framed_arm_passes_the_template_and_the_off_arm_passes_neither(self) -> None:
        definition = load_definition(EVAL / "run.json")
        framed = next(arm for arm in definition["models"] if arm_id(arm) == "framed")
        off = next(arm for arm in definition["models"] if arm_id(arm) == "off-fresh")
        prepared = {**self.definition(None), "_config_dir": str(EVAL)}

        framed_command = swebench_run.adapter_command(
            prepared, "alpha__one-1", framed, 5.0, Path("/tmp/out")
        )
        off_command = swebench_run.adapter_command(
            prepared, "alpha__one-1", off, 5.0, Path("/tmp/out")
        )

        # The framed arm wraps the issue and keeps the product's full tool set; the off control
        # names neither, so its command is the same one the old off arm ran.
        self.assertIn("--framing", framed_command)
        self.assertNotIn("--tools", framed_command)
        self.assertNotIn("--framing", off_command)
        self.assertNotIn("--tools", off_command)

    def test_the_decision_arm_passes_the_main_model_home_and_credential(self) -> None:
        model = {
            "tier": "decision",
            "main": {"id": "opencode-go/main", "credential": "FAKE_KEY"},
            "decision": {"id": "opencode-go/decision", "credential": "FAKE_KEY"},
            "decisionLayer": "on",
            "note": "advises on routing and stops",
        }

        with mock.patch.dict(__import__("os").environ, {"FAKE_KEY": "placeholder"}):
            command = swebench_run.adapter_command(
                self.definition(None),
                "alpha__one-1",
                model,
                2.0,
                Path("/tmp/out"),
                "home/decision",
            )

        self.assertEqual("opencode-go/main", command[command.index("--model") + 1])
        self.assertEqual("home/decision", command[command.index("--lunate-home") + 1])
        forwarded = [command[index + 1] for index, part in enumerate(command) if part == "--env"]
        self.assertIn("FAKE_KEY", forwarded)
        self.assertEqual(1, forwarded.count("FAKE_KEY"), "the shared credential is forwarded once")

    def test_the_decision_home_binds_the_decision_profile(self) -> None:
        model = {
            "tier": "decision",
            "main": {"id": "opencode-go/main", "credential": "KEY"},
            "decision": {"id": "opencode-go/decision", "credential": "KEY"},
            "decisionLayer": "on",
            "note": "advises on routing and stops",
        }

        home = decision_home_files(model)
        settings = home["settings.json"]
        providers = home["providers.json"]["providers"]

        self.assertEqual("opencode-go/main", settings["profiles"]["main"]["model"])
        self.assertEqual("opencode-go/decision", settings["profiles"]["decision"]["model"])
        self.assertEqual("main", settings["usages"]["chat"])
        self.assertEqual("decision", settings["decisions"]["profile"])
        self.assertEqual("shadow", settings["decisions"]["routing"])
        self.assertEqual(["main", "decision"], settings["decisions"]["routingProfiles"])
        self.assertEqual("shadow", settings["decisions"]["approvals"])
        # The note says the decision model advises on routing and stops, so the home turns on
        # both consumers — the approval gate included — and neither acts (all shadow).
        self.assertNotIn("enforce", settings["decisions"].values())
        # A profile resolves only against a configured provider, so the home names one per preset
        # and resolves the credential from the environment, never from the file.
        self.assertEqual(1, len(providers))
        entry = providers[0]
        self.assertEqual(settings["profiles"]["main"]["provider"], entry["name"])
        self.assertEqual(settings["profiles"]["decision"]["provider"], entry["name"])
        self.assertEqual("opencode-go", entry["kind"])
        self.assertEqual("env:KEY", entry["credentialReference"])
        self.assertEqual(
            "https://opencode.ai/inference/go/openai/v1", entry["baseUrls"]["openai-chat"]
        )
        self.assertIn("x-opencode-session", entry["headers"])
        self.assertNotIn("KEY", json.dumps(home).replace("env:KEY", ""))

    def test_a_model_on_an_unknown_provider_is_refused(self) -> None:
        model = {
            "tier": "decision",
            "main": {"id": "opencode-go/main", "credential": "KEY"},
            "decision": {"id": "nowhere/decision", "credential": "KEY"},
            "decisionLayer": "on",
            "note": "advises on routing and stops",
        }

        with self.assertRaises(ValueError) as raised:
            decision_home_files(model)

        self.assertIn("nowhere/decision", str(raised.exception))

    def test_a_layer_off_arm_writes_no_decisions_block(self) -> None:
        model = {
            "tier": "decision",
            "main": {"id": "opencode-go/main", "credential": "KEY"},
            "decision": {"id": "opencode-go/decision", "credential": "KEY"},
            "decisionLayer": "off",
            "note": "the layer stays off",
        }

        settings = decision_home_files(model)["settings.json"]

        self.assertNotIn("decisions", settings)
        self.assertEqual("opencode-go/decision", settings["profiles"]["decision"]["model"])

    def test_the_decision_home_is_written_lf_and_readable(self) -> None:
        model = {
            "tier": "decision",
            "main": {"id": "opencode-go/main", "credential": "KEY"},
            "decision": {"id": "opencode-go/decision", "credential": "KEY"},
            "decisionLayer": "on",
            "note": "advises on routing and stops",
        }
        with tempfile.TemporaryDirectory() as directory:
            home = swebench_run.write_decision_home(Path(directory), model)

            written = (home / "settings.json").read_bytes()
            providers = (home / "providers.json").read_bytes()
            self.assertNotIn(b"\r\n", written)
            self.assertNotIn(b"\r\n", providers)
            self.assertNotIn(b"\xef\xbb\xbf", written)
            self.assertEqual("decision", json.loads(written)["decisions"]["profile"])
            self.assertEqual("shadow", json.loads(written)["decisions"]["approvals"])
            self.assertEqual(
                "env:KEY", json.loads(providers)["providers"][0]["credentialReference"]
            )

    def test_only_a_decision_arm_carries_a_prepared_home(self) -> None:
        with self.assertRaises(ValueError):
            decision_home_files({"tier": "budget", "id": "opencode-go/budget"})


class SwebenchRunSpendTests(unittest.TestCase):
    def test_trajectory_totals_and_catalog_price(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trajectory.jsonl"
            path.write_text(
                "\n".join(
                    [
                        json.dumps(
                            {
                                "type": "usage_updated",
                                "usage": {"inputTokenCount": 2_000_000, "outputTokenCount": 1000},
                                "cacheReadTokens": 1000,
                            }
                        ),
                        json.dumps({"type": "run_finished", "stopReason": "stop"}),
                    ]
                ),
                encoding="utf-8",
            )

            totals = trajectory_totals(path)
            spend = priced_spend({"input": 0.15, "output": 0.6, "cacheRead": 0.003}, totals)

            self.assertEqual(1, totals["steps"])
            self.assertEqual(2_000_000, totals["inputTokens"])
            self.assertAlmostEqual(0.300453, spend, places=9)

    def test_a_cost_limit_event_reports_its_own_spend(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trajectory.jsonl"
            path.write_text(
                json.dumps(
                    {
                        "type": "cost_limit_reached",
                        "maxCostUsd": 5,
                        "spendUsd": 5.25,
                    }
                ),
                encoding="utf-8",
            )

            totals = trajectory_totals(path)

            self.assertEqual({"kind": "cost", "maxCostUsd": 5, "spendUsd": 5.25}, totals["limit"])
            self.assertEqual(5.25, instance_spend(totals, {"input": 1}))

    def test_an_unpriced_lane_is_not_zero(self) -> None:
        totals = {
            "inputTokens": 1000,
            "outputTokens": 0,
            "cacheReadTokens": 0,
            "cacheWriteTokens": 0,
            "costUsd": 0.0,
            "steps": 1,
            "limit": None,
        }

        self.assertIsNone(priced_spend({"output": 1}, totals))

    def test_a_decision_call_is_not_an_agent_step(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trajectory.jsonl"
            lines = [
                {
                    "type": "usage_updated",
                    "modelId": "opencode-go/main",
                    "usage": {"inputTokenCount": 10, "outputTokenCount": 2},
                    "costUsd": 0.25,
                }
                for _ in range(3)
            ] + [
                {
                    "type": "usage_updated",
                    "modelId": "opencode-go/decision",
                    "usage": {"inputTokenCount": 5, "outputTokenCount": 1},
                    "costUsd": 0.01,
                }
            ]
            path.write_text("\n".join(json.dumps(line) for line in lines), encoding="utf-8")

            totals = trajectory_totals(path, "opencode-go/decision")

            self.assertEqual(3, totals["steps"])
            self.assertEqual(1, totals["decisionSteps"])
            self.assertEqual(4, totals["usageRecords"])

    def test_a_multi_model_arm_prices_every_record(self) -> None:
        model = {
            "tier": "decision",
            "main": {"id": "opencode-go/main", "credential": "KEY"},
            "decision": {"id": "opencode-go/decision", "credential": "KEY"},
            "decisionLayer": "on",
            "note": "advises on routing and stops",
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trajectory.jsonl"
            path.write_text(
                "\n".join(
                    json.dumps(line)
                    for line in (
                        {
                            "type": "usage_updated",
                            "modelId": "opencode-go/main",
                            "usage": {"inputTokenCount": 2_000_000, "outputTokenCount": 0},
                            "costUsd": 0.3,
                        },
                        {
                            "type": "usage_updated",
                            "modelId": "opencode-go/decision",
                            "usage": {"inputTokenCount": 1_000_000, "outputTokenCount": 0},
                            "costUsd": 0.02,
                        },
                    )
                ),
                encoding="utf-8",
            )

            totals = trajectory_totals(path, "opencode-go/decision")

            # The two records are priced at their own rates, not both at the main model's.
            self.assertAlmostEqual(0.32, arm_instance_spend(model, totals, {"input": 0.15}))
            self.assertAlmostEqual(0.32, record_spend(totals))

    def test_a_definition_rate_prices_the_role_it_names(self) -> None:
        model = {
            "tier": "decision",
            "main": {"id": "opencode-go/main", "credential": "KEY"},
            "decision": {
                "id": "opencode-go/decision",
                "credential": "KEY",
                "pricing": {"input": 2, "output": 0},
            },
            "decisionLayer": "on",
            "note": "advises on routing and stops",
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trajectory.jsonl"
            path.write_text(
                "\n".join(
                    json.dumps(line)
                    for line in (
                        {
                            "type": "usage_updated",
                            "modelId": "opencode-go/main",
                            "usage": {"inputTokenCount": 1_000_000, "outputTokenCount": 0},
                            "costUsd": 0.1,
                        },
                        {
                            "type": "usage_updated",
                            "modelId": "opencode-go/decision",
                            "usage": {"inputTokenCount": 1_000_000, "outputTokenCount": 0},
                        },
                    )
                ),
                encoding="utf-8",
            )

            totals = trajectory_totals(path, "opencode-go/decision")
            spend = arm_instance_spend(model, totals, None, declared_role_prices(model))

            # The definition's rate prices the decision record, which the product stamped no price
            # on because the catalog does not carry the model; the main record keeps its price.
            self.assertAlmostEqual(2.1, spend)

    def test_a_definition_rate_prices_the_embedding_records(self) -> None:
        model = {
            "tier": "budget",
            "id": "opencode-go/main",
            "credential": "KEY",
            "semanticSearch": "on",
            "embeddings": {
                "id": "openrouter/openai/text-embedding-3-small",
                "credential": "EMBED",
                "pricing": {"input": 5, "output": 0},
            },
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trajectory.jsonl"
            path.write_text(
                "\n".join(
                    json.dumps(line)
                    for line in (
                        {
                            "type": "usage_updated",
                            "modelId": "opencode-go/main",
                            "usage": {"inputTokenCount": 1_000_000, "outputTokenCount": 0},
                            "costUsd": 0.1,
                        },
                        {
                            "type": "usage_updated",
                            "modelId": "openrouter/openai/text-embedding-3-small",
                            "usage": {"inputTokenCount": 1_000_000, "outputTokenCount": 0},
                        },
                    )
                ),
                encoding="utf-8",
            )

            totals = trajectory_totals(path, None, "openrouter/openai/text-embedding-3-small")
            spend = arm_instance_spend(model, totals, None, declared_role_prices(model))

            self.assertAlmostEqual(5.1, spend)

    def test_a_record_without_a_price_makes_the_arm_unpriced(self) -> None:
        model = {
            "tier": "decision",
            "main": {"id": "opencode-go/main", "credential": "KEY"},
            "decision": {"id": "opencode-go/decision", "credential": "KEY"},
            "decisionLayer": "on",
            "note": "advises on routing and stops",
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trajectory.jsonl"
            path.write_text(
                json.dumps(
                    {
                        "type": "usage_updated",
                        "modelId": "opencode-go/main",
                        "usage": {"inputTokenCount": 1000, "outputTokenCount": 10},
                    }
                ),
                encoding="utf-8",
            )

            totals = trajectory_totals(path, "opencode-go/decision")

            self.assertIsNone(arm_instance_spend(model, totals, {"input": 0.15}))

    def test_a_single_model_arm_keeps_the_lane_price(self) -> None:
        model = {"tier": "budget", "id": "opencode-go/budget", "credential": "KEY"}
        totals = {
            "inputTokens": 1_000_000,
            "outputTokens": 0,
            "cacheReadTokens": 0,
            "cacheWriteTokens": 0,
            "costUsd": 0.0,
            "recordCostUsd": 99.0,
            "uncostedRecords": 0,
            "steps": 1,
            "limit": None,
        }

        self.assertAlmostEqual(0.15, arm_instance_spend(model, totals, {"input": 0.15}))

    def test_a_cost_limit_event_wins_over_both_price_paths(self) -> None:
        model = {
            "tier": "decision",
            "main": {"id": "opencode-go/main", "credential": "KEY"},
            "decision": {"id": "opencode-go/decision", "credential": "KEY"},
            "decisionLayer": "on",
            "note": "advises on routing and stops",
        }
        totals = {
            "uncostedRecords": 2,
            "recordCostUsd": 0.0,
            "limit": {"kind": "cost", "maxCostUsd": 2, "spendUsd": 2.01},
        }

        self.assertAlmostEqual(2.01, arm_instance_spend(model, totals, None))

    def test_a_definition_rate_prices_a_row_that_hit_the_cost_limit(self) -> None:
        model = {
            "tier": "budget",
            "id": "opencode-go/budget",
            "credential": "KEY",
            "pricing": {"input": 2, "output": 0},
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trajectory.jsonl"
            path.write_text(
                "\n".join(
                    json.dumps(line)
                    for line in (
                        {
                            "type": "usage_updated",
                            "usage": {"inputTokenCount": 1_000_000, "outputTokenCount": 0},
                            "costUsd": 0.3,
                        },
                        {"type": "cost_limit_reached", "maxCostUsd": 1, "spendUsd": 1.0},
                    )
                ),
                encoding="utf-8",
            )

            totals = trajectory_totals(path)
            spend = arm_instance_spend(
                model, totals, lunate_price(model), declared_role_prices(model)
            )

        # The definition's rate over the row's own token lanes, not the 1.0 the arm's own limit
        # event reported: the spend the cap compares is the rate the pre-flight accepted (#1132).
        self.assertAlmostEqual(2.0, spend)

    def test_a_definition_rate_prices_the_decision_records_of_a_limited_row(self) -> None:
        model = {
            "tier": "decision",
            "main": {"id": "opencode-go/main", "credential": "KEY"},
            "decision": {
                "id": "opencode-go/decision",
                "credential": "KEY",
                "pricing": {"input": 2, "output": 0},
            },
            "decisionLayer": "on",
            "note": "advises on routing and stops",
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "trajectory.jsonl"
            path.write_text(
                "\n".join(
                    json.dumps(line)
                    for line in (
                        {
                            "type": "usage_updated",
                            "modelId": "opencode-go/main",
                            "usage": {"inputTokenCount": 1_000_000, "outputTokenCount": 0},
                            "costUsd": 0.1,
                        },
                        {
                            "type": "usage_updated",
                            "modelId": "opencode-go/decision",
                            "usage": {"inputTokenCount": 500_000, "outputTokenCount": 0},
                            "costUsd": 0.005,
                        },
                        {"type": "cost_limit_reached", "maxCostUsd": 1, "spendUsd": 1.0},
                    )
                ),
                encoding="utf-8",
            )

            totals = trajectory_totals(path, "opencode-go/decision")
            spend = arm_instance_spend(model, totals, None, declared_role_prices(model))

        # Only the role the definition prices is recharged: the decision record is 500k input at
        # its entry's rate, and the chat record keeps the 0.1 the product stamped on it.
        self.assertAlmostEqual(1.1, spend)

    def test_a_limited_row_keeps_the_event_when_no_priced_role_has_a_record(self) -> None:
        model = {
            "tier": "decision",
            "main": {"id": "opencode-go/main", "credential": "KEY"},
            "decision": {
                "id": "opencode-go/decision",
                "credential": "KEY",
                "pricing": {"input": 2, "output": 0},
            },
            "decisionLayer": "on",
            "note": "advises on routing and stops",
        }
        totals = {
            "usageRecords": 0,
            "byModel": {},
            "uncostedRecords": 0,
            "recordCostUsd": 0.0,
            "limit": {"kind": "cost", "maxCostUsd": 2, "spendUsd": 2.01},
        }

        # Nothing carries the decision role, so there is no record to charge its rate against and
        # the arm's own account of the row stands.
        self.assertAlmostEqual(2.01, arm_instance_spend(model, totals, None, declared_role_prices(model)))

    def test_elapsed_seconds_reads_the_run_stamps(self) -> None:
        self.assertEqual(90.0, elapsed_seconds("2026-11-14T11:25:15Z", "2026-11-14T11:26:45Z"))
        self.assertIsNone(elapsed_seconds(None, "2026-11-14T11:26:45Z"))
        self.assertIsNone(elapsed_seconds("yesterday", "2026-11-14T11:26:45Z"))


class SwebenchRunBaselinePricingTests(unittest.TestCase):
    """A baseline call cost of 0 aborts the instance, so the arm's alias must be priced (card #1075)."""

    def pinned(self) -> tuple[dict, dict]:
        definition = load_definition(EVAL / "run.json")
        # The pinned definition runs no baseline arm of its own: it records the baseline whose
        # committed numbers its arms are read against. Price that record's one model.
        model = {
            "arm": "baseline",
            "tool": "mini-swe-agent",
            "tier": "budget",
            "id": "opencode-go/deepseek-v4.1-flash",
            "credential": "OPENCODE_GO_API_KEY",
        }
        return definition, model

    def registry(self) -> dict:
        return json.loads((EVAL / "litellm-models.json").read_text(encoding="utf-8"))

    def catalog_pricing(self, model_id: str) -> dict:
        catalog = json.loads(
            (REPOSITORY / "src" / "Lunate.Ai" / "models.json").read_text(encoding="utf-8")
        )
        return next(item["pricing"] for item in catalog["models"] if item["id"] == model_id)

    def test_the_baseline_command_runs_an_alias_the_registry_prices_for_its_provider(self) -> None:
        definition, model = self.pinned()

        command = baseline_command(definition, "alpha__one-1", model, Path("trajectory.json"), 5.0)
        alias = command[command.index("--model") + 1]

        # LiteLLM bills a provider-stated `usage.cost` before the price map, and OpenCode Go's is the
        # plan's zero charge, so an `openai/` alias priced 0 and mini-swe-agent aborted the instance.
        # Only a provider billed from the price map consults the registry at all.
        self.assertEqual("opencode_go", alias.split("/", 1)[0])
        self.assertIn(alias, self.registry())
        entry = self.registry()[alias]
        self.assertEqual("opencode_go", entry["litellm_provider"])
        self.assertGreater(entry["input_cost_per_token"], 0)
        self.assertGreater(entry["output_cost_per_token"], 0)

    def test_the_registry_prices_the_baseline_like_the_lunate_arms(self) -> None:
        definition, model = self.pinned()
        alias = definition["baseline"]["models"][arm_chat_model(model)]
        entry = self.registry()[alias]
        pricing = self.catalog_pricing(arm_chat_model(model))

        # The comparison is spend against spend: the baseline is charged the rate the Lunate arms are.
        self.assertAlmostEqual(pricing["input"] / 1_000_000, entry["input_cost_per_token"])
        self.assertAlmostEqual(pricing["output"] / 1_000_000, entry["output_cost_per_token"])
        self.assertAlmostEqual(pricing["cacheRead"] / 1_000_000, entry["cache_read_input_token_cost"])

    def test_the_registry_does_not_price_the_baseline_model_twice_at_two_rates(self) -> None:
        _, model = self.pinned()
        model_name = arm_chat_model(model).rsplit("/", 1)[-1]
        rates = {
            (
                entry["input_cost_per_token"],
                entry["output_cost_per_token"],
                entry.get("cache_read_input_token_cost"),
            )
            for key, entry in self.registry().items()
            if key.rsplit("/", 1)[-1] == model_name
        }

        # The same model under another provider key is the same price, so a rerun of a committed
        # definition cannot land on a second rate.
        self.assertEqual(1, len(rates))

    def test_the_baseline_environment_carries_the_provider_credential_and_the_run_engine(self) -> None:
        definition, model = self.pinned()
        definition["_docker"] = "podman"

        with mock.patch.dict(os.environ, {"OPENCODE_GO_API_KEY": "secret-value"}):
            env = swebench_baseline.baseline_environment(definition, model)

        # The `opencode_go` provider reads its own variable; mini-swe-agent reads the engine here.
        self.assertEqual("secret-value", env["OPENCODE_GO_API_KEY"])
        self.assertEqual("secret-value", env["OPENAI_API_KEY"])
        self.assertEqual("podman", env["MSWEA_DOCKER_EXECUTABLE"])
        self.assertEqual("default", env["MSWEA_COST_TRACKING"])

    def test_the_baseline_environment_defaults_the_engine_to_docker(self) -> None:
        definition, model = self.pinned()
        definition.pop("_docker", None)

        with mock.patch.dict(os.environ, {"OPENCODE_GO_API_KEY": "secret-value"}):
            env = swebench_baseline.baseline_environment(definition, model)

        self.assertEqual("docker", env["MSWEA_DOCKER_EXECUTABLE"])


class SwebenchRunBaselineSpendTests(unittest.TestCase):
    def baseline_definition(self) -> dict:
        return {
            "dataset": "SWE-bench/SWE-bench_Verified",
            "split": "test",
            "instanceTimeoutSeconds": 60,
            "_docker": "docker",
            "_eval_python": sys.executable,
            "_mini_extra": "mini-extra",
            "baseline": {
                "models": {"opencode-go/deepseek-v4.1-flash": "openai/deepseek-v4.1-flash"},
                "stepLimit": 50,
                "costLimitUsd": 3,
            },
        }

    def run_baseline_with_cost(self, cost: object) -> dict:
        import subprocess
        from unittest import mock

        model = {"tier": "budget", "id": "opencode-go/deepseek-v4.1-flash"}
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory) / "work"
            trajectory = work / "baseline" / "budget-alpha__one-1.traj.json"
            trajectory.parent.mkdir(parents=True)
            trajectory.write_text(
                json.dumps(
                    {
                        "info": {
                            "model_stats": {"instance_cost": cost, "api_calls": 3},
                            "exit_status": "Submitted",
                            "submission": "diff --git a/x b/x\n",
                        }
                    }
                ),
                encoding="utf-8",
            )
            completed = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")
            with mock.patch.object(
                swebench_baseline, "run_command", return_value=completed
            ), mock.patch.object(
                swebench_baseline,
                "baseline_counts",
                return_value={
                    "resolved": 1,
                    "resolvedIds": ["alpha__one-1"],
                },
            ):
                return run_baseline_instance(
                    self.baseline_definition(), "alpha__one-1", model, work, 10.0
                )

    def test_a_zero_baseline_cost_is_unpriced_not_zero(self) -> None:
        row = self.run_baseline_with_cost(0)

        self.assertIsNone(row["spendUsd"])
        self.assertTrue(row["resolved"])

    def test_a_missing_baseline_cost_is_unpriced_not_zero(self) -> None:
        row = self.run_baseline_with_cost(None)

        self.assertIsNone(row["spendUsd"])
        self.assertTrue(row["resolved"])

    def test_a_positive_baseline_cost_is_reported(self) -> None:
        row = self.run_baseline_with_cost(0.0423)

        self.assertAlmostEqual(0.0423, row["spendUsd"])

    def run_zero_call_baseline(
        self, *, exit_status: object, returncode: int, write_trajectory: bool = True
    ) -> dict:
        import subprocess
        from unittest import mock

        model = {"tier": "budget", "id": "opencode-go/deepseek-v4.1-flash"}
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory) / "work"
            trajectory = work / "baseline" / "budget-alpha__one-1.traj.json"
            if write_trajectory:
                trajectory.parent.mkdir(parents=True)
                info = {
                    "model_stats": {"instance_cost": 0.1, "api_calls": 0},
                    "submission": "diff --git a/x b/x\n",
                }
                if exit_status is not None:
                    info["exit_status"] = exit_status
                trajectory.write_text(json.dumps({"info": info}), encoding="utf-8")
            completed = subprocess.CompletedProcess(
                args=[], returncode=returncode, stdout="", stderr=""
            )
            with mock.patch.object(
                swebench_baseline, "run_command", return_value=completed
            ), mock.patch.object(
                swebench_baseline,
                "baseline_counts",
                return_value={"resolved": 1, "resolvedIds": ["alpha__one-1"]},
            ):
                return run_baseline_instance(
                    self.baseline_definition(), "alpha__one-1", model, work, 10.0
                )

    def test_a_completed_zero_call_baseline_instance_remains_an_arm_result(self) -> None:
        row = self.run_zero_call_baseline(exit_status="Submitted", returncode=0)
        arm = summarize_arm("mini-swe-agent", "budget", "opencode-go/deepseek-v4.1-flash", [row])

        self.assertIsNone(row["infraFailure"])
        self.assertIsNone(row["failure"])
        self.assertTrue(row["resolved"])
        self.assertEqual(0, arm["infrastructureFailureCount"])
        self.assertEqual([], arm["infrastructureFailures"])
        self.assertEqual(1, arm["resolved"])
        self.assertEqual(0, arm["unresolved"])

    def test_an_incomplete_zero_call_baseline_instance_is_no_session_infrastructure(self) -> None:
        row = self.run_zero_call_baseline(exit_status="Error", returncode=0)

        self.assertEqual("no_session", row["infraFailure"]["kind"])
        self.assertIn("no session", row["failure"])

    def test_a_failed_zero_call_baseline_run_without_a_trajectory_is_no_session(self) -> None:
        row = self.run_zero_call_baseline(exit_status=None, returncode=1, write_trajectory=False)

        self.assertEqual("no_session", row["infraFailure"]["kind"])
        self.assertIn("no session", row["failure"])

    def test_a_signal_killed_baseline_run_is_killed_not_no_session(self) -> None:
        row = self.run_zero_call_baseline(exit_status=None, returncode=137, write_trajectory=False)

        self.assertEqual("killed", row["infraFailure"]["kind"])
        self.assertEqual("SIGKILL", row["infraFailure"]["signal"])
        self.assertIn("SIGKILL", row["failure"])


class SwebenchRunBaselineCountTests(unittest.TestCase):
    """One official report per instance is not an arm: the arm's counts are their sum."""

    def report(self, root: Path, name: str, payload: dict) -> None:
        (root / name).write_text(json.dumps(payload), encoding="utf-8")

    def test_the_counts_aggregate_every_per_instance_report_of_the_arm(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.report(
                root,
                "opencode-go__deepseek-v4.1-flash.baseline-budget-alpha__one-1.json",
                {
                    "resolved_instances": 1,
                    "unresolved_instances": 0,
                    "dataset_instances": 1,
                    "resolved_ids": ["alpha__one-1"],
                },
            )
            self.report(
                root,
                "opencode-go__deepseek-v4.1-flash.baseline-budget-beta__two-2.json",
                {
                    "resolved_instances": 1,
                    "unresolved_instances": 0,
                    "dataset_instances": 1,
                    "resolved_ids": ["beta__two-2"],
                },
            )
            self.report(
                root,
                "opencode-go__deepseek-v4.1-flash.baseline-budget-gamma__three-3.json",
                {
                    "resolved_instances": 0,
                    "unresolved_instances": 1,
                    "dataset_instances": 1,
                    "unresolved_ids": ["gamma__three-3"],
                },
            )

            counts = swebench_baseline.baseline_counts(
                root, "baseline-budget", ["alpha__one-1", "beta__two-2", "gamma__three-3"]
            )

        # Each report counts its own single instance; the arm's count is their sum, never one file.
        self.assertEqual(3, counts["total"])
        self.assertEqual(2, counts["resolved"])
        self.assertEqual(1, counts["unresolved"])
        self.assertEqual(["alpha__one-1", "beta__two-2"], counts["resolvedIds"])
        self.assertEqual(["gamma__three-3"], counts["unresolvedIds"])

    def test_another_arms_report_is_not_counted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.report(
                root,
                "opencode-go__deepseek-v4.1-flash.baseline-budget-alpha__one-1.json",
                {"resolved_instances": 1, "dataset_instances": 1, "resolved_ids": ["alpha__one-1"]},
            )
            self.report(
                root,
                "opencode-go__deepseek-v4.1-flash.baseline-other-beta__two-2.json",
                {"resolved_instances": 7, "dataset_instances": 7, "resolved_ids": ["beta__two-2"]},
            )

            counts = swebench_baseline.baseline_counts(
                root, "baseline-budget", ["alpha__one-1", "beta__two-2"]
            )

        self.assertEqual(1, counts["total"])
        self.assertEqual(["alpha__one-1"], counts["resolvedIds"])

    def test_a_prefix_related_arms_report_is_not_counted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.report(
                root,
                "opencode-go__deepseek-v4.1-flash.baseline-budget-alpha__one-1.json",
                {"resolved_instances": 1, "dataset_instances": 1, "resolved_ids": ["alpha__one-1"]},
            )
            self.report(
                root,
                "opencode-go__deepseek-v4.1-flash.baseline-budget-plus-beta__two-2.json",
                {"resolved_instances": 1, "dataset_instances": 1, "resolved_ids": ["beta__two-2"]},
            )

            budget = swebench_baseline.baseline_counts(
                root, "baseline-budget", ["alpha__one-1", "beta__two-2"]
            )
            budget_plus = swebench_baseline.baseline_counts(
                root, "baseline-budget-plus", ["alpha__one-1", "beta__two-2"]
            )

        # One arm id is a prefix of the other's run id; neither arm's counts include the other's.
        self.assertEqual(1, budget["total"])
        self.assertEqual(["alpha__one-1"], budget["resolvedIds"])
        self.assertEqual(1, budget_plus["total"])
        self.assertEqual(["beta__two-2"], budget_plus["resolvedIds"])

    def test_an_arm_without_reports_has_no_counts(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            counts = swebench_baseline.baseline_counts(
                Path(directory), "baseline-budget", ["alpha__one-1"]
            )

        self.assertIsNone(counts)


class SwebenchRunBaselineArmTests(unittest.TestCase):
    """Priced per instance, the arm's own reports aggregate to the sample and the run is complete."""

    instances = ["alpha__one-1", "beta__two-2", "gamma__three-3"]

    def definition(self) -> dict:
        return {
            "dataset": "SWE-bench/SWE-bench_Verified",
            "split": "test",
            "limits": {"maxCostUsd": 10, "maxTimeSeconds": 600},
            "instanceTimeoutSeconds": 60,
            "models": [
                {"arm": "baseline", "tool": "mini-swe-agent", "tier": "budget", "id": "opencode-go/budget"}
            ],
            "baseline": {
                "models": {"opencode-go/budget": "opencode_go/budget"},
                "stepLimit": 50,
                "costLimitUsd": 4,
            },
            "_docker": "docker",
            "_eval_python": sys.executable,
            "_mini_extra": "mini-extra",
            "_subset": self.instances,
            "_run_id": "run-1",
            "_started_at": "2026-11-30T00:00:00Z",
        }

    def fake_run_command(self, cost: float):
        """One trajectory per mini-extra call and one official report per instance."""
        import subprocess

        def run(command, cwd, env, log, timeout=None):
            if command[0] == "mini-extra":
                trajectory = Path(command[command.index("-o") + 1])
                trajectory.write_text(
                    json.dumps(
                        {
                            "info": {
                                "model_stats": {"instance_cost": cost, "api_calls": 2},
                                "exit_status": "Submitted",
                                "submission": "diff --git a/x b/x\n",
                            }
                        }
                    ),
                    encoding="utf-8",
                )
            elif "--run_id" in command:
                instance = command[command.index("--instance_ids") + 1]
                (Path(cwd) / f"report.baseline-baseline-{safe(instance)}.json").write_text(
                    json.dumps(
                        {
                            "resolved_instances": 0,
                            "unresolved_instances": 1,
                            "dataset_instances": 1,
                            "unresolved_ids": [instance],
                        }
                    ),
                    encoding="utf-8",
                )
            return subprocess.CompletedProcess(args=command, returncode=0, stdout="", stderr="")

        return run

    def run_arm(self, cost: float) -> dict:
        with tempfile.TemporaryDirectory() as directory:
            work_root = Path(directory) / "run-1"
            with mock.patch.object(
                swebench_baseline, "run_command", side_effect=self.fake_run_command(cost)
            ):
                return swebench_run.run_arm(self.definition(), self.instances, "baseline", work_root)

    def test_a_priced_baseline_arm_attempts_every_instance_of_its_sample(self) -> None:
        arm = self.run_arm(0.05)

        # Each instance's own official report says dataset_instances: 1; the arm's total is their sum.
        self.assertEqual(3, arm["arms"][0]["attempted"])
        self.assertEqual(3, arm["arms"][0]["sampleSize"])
        self.assertFalse(arm["arms"][0]["failed"])
        self.assertEqual([], arm["shortArms"])
        self.assertAlmostEqual(0.15, arm["totalSpendUsd"])
        self.assertEqual(3, arm["total"])

    def test_a_zero_priced_baseline_instance_stops_the_arm_and_shortens_the_sample(self) -> None:
        arm = self.run_arm(0.0)

        # The failure the card reports: one instance priced 0 stops the arm after the first.
        self.assertEqual(1, arm["arms"][0]["attempted"])
        self.assertEqual(3, arm["arms"][0]["sampleSize"])
        self.assertTrue(arm["arms"][0]["failed"])
        self.assertEqual(["baseline"], arm["shortArms"])
        self.assertIsNone(arm["totalSpendUsd"])


class SwebenchRunSummaryTests(unittest.TestCase):
    def test_the_summary_carries_the_official_counts_and_spend(self) -> None:
        rows = [
            {
                "instanceId": "alpha__one-1",
                "resolved": True,
                "spendUsd": 0.25,
                "failure": None,
            },
            {
                "instanceId": "beta__two-2",
                "resolved": False,
                "spendUsd": 0.5,
                "failure": "unresolved",
            },
        ]

        arm = summarize_arm("lunate", "budget", "opencode-go/model", rows)

        self.assertEqual(1, arm["resolved"])
        self.assertEqual(2, arm["total"])
        self.assertAlmostEqual(0.75, arm["spendUsd"])
        self.assertEqual("beta__two-2", arm["failures"][0]["instanceId"])

    def test_the_arm_reports_wall_time_and_cost_per_resolve(self) -> None:
        rows = [
            {
                "instanceId": "alpha__one-1",
                "resolved": True,
                "spendUsd": 0.25,
                "steps": 4,
                "decisionSteps": 2,
                "seconds": 30.0,
                "failure": None,
            },
            {
                "instanceId": "beta__two-2",
                "resolved": False,
                "spendUsd": 0.35,
                "steps": 6,
                "decisionSteps": 3,
                "seconds": 60.0,
                "failure": "unresolved",
            },
        ]

        arm = summarize_arm("lunate", "decision", "opencode-go/main", rows)

        self.assertEqual(90.0, arm["seconds"])
        self.assertEqual(10, arm["steps"])
        self.assertEqual(5, arm["decisionSteps"])
        self.assertAlmostEqual(0.6, arm["costPerResolvedUsd"])

    def test_the_arm_reports_spend_and_steps_per_resolved(self) -> None:
        rows = [
            {
                "instanceId": "alpha__one-1",
                "resolved": True,
                "spendUsd": 0.25,
                "steps": 4,
                "failure": None,
            },
            {
                "instanceId": "beta__two-2",
                "resolved": False,
                "spendUsd": 0.35,
                "steps": 6,
                "failure": "unresolved",
            },
        ]

        arm = summarize_arm("lunate", "budget", "opencode-go/budget", rows)

        self.assertEqual(1, arm["resolved"])
        self.assertAlmostEqual(arm["spendUsd"] / arm["resolved"], arm["spendPerResolved"])
        self.assertAlmostEqual(arm["steps"] / arm["resolved"], arm["stepsPerResolved"])
        self.assertAlmostEqual(0.6, arm["spendPerResolved"])
        self.assertAlmostEqual(10.0, arm["stepsPerResolved"])

    def test_per_resolved_values_exclude_infrastructure_failure_rows(self) -> None:
        rows = [
            {
                "instanceId": "alpha__one-1",
                "resolved": True,
                "spendUsd": 0.25,
                "steps": 4,
                "failure": None,
            },
            {
                "instanceId": "beta__two-2",
                "resolved": False,
                "spendUsd": 0.35,
                "steps": 6,
                "failure": "unresolved",
            },
            {
                "instanceId": "gamma__three-3",
                "resolved": True,
                "spendUsd": 0.9,
                "steps": 0,
                "failure": "no session: instance ended with no session (0 steps)",
                "infraFailure": {
                    "kind": "no_session",
                    "status": None,
                    "message": "instance ended with no session (0 steps)",
                    "source": "summary",
                },
            },
        ]

        arm = summarize_arm("lunate", "budget", "opencode-go/budget", rows)

        self.assertEqual(1, arm["resolved"])
        self.assertEqual(1, arm["infrastructureFailureCount"])
        self.assertAlmostEqual(0.6, arm["spendPerResolved"])
        self.assertAlmostEqual(10.0, arm["stepsPerResolved"])

    def test_a_zero_resolve_arm_renders_the_ratios_as_undefined(self) -> None:
        rows = [
            {
                "instanceId": "alpha__one-1",
                "resolved": False,
                "spendUsd": 0.5,
                "steps": 4,
                "seconds": 10.0,
                "failure": "unresolved",
            }
        ]

        arm = summarize_arm("lunate", "budget", "opencode-go/budget", rows)
        markdown = render_markdown(
            {
                "runId": "run-1",
                "dataset": "SWE-bench/SWE-bench_Verified",
                "split": "test",
                "total": 1,
                "maxCostUsd": 1.0,
                "totalSpendUsd": 0.5,
                "capReached": False,
                "arms": [arm],
            }
        )
        columns, rendered = table_rows(markdown)

        self.assertEqual(0, arm["resolved"])
        self.assertIsNone(arm["spendPerResolved"])
        self.assertIsNone(arm["stepsPerResolved"])
        self.assertIn("$/resolved", columns)
        self.assertIn("Steps/resolved", columns)
        self.assertEqual("undefined", rendered[0]["$/resolved"])
        self.assertEqual("undefined", rendered[0]["Steps/resolved"])

    def test_an_arm_without_a_resolve_has_no_cost_per_resolve(self) -> None:
        rows = [
            {
                "instanceId": "alpha__one-1",
                "resolved": False,
                "spendUsd": 0.5,
                "steps": 4,
                "seconds": 10.0,
                "failure": "unresolved",
            }
        ]

        arm = summarize_arm("lunate", "budget", "opencode-go/budget", rows)

        self.assertEqual(0, arm["resolved"])
        self.assertIsNone(arm["costPerResolvedUsd"])

    def test_an_unpriced_arm_has_no_cost_per_resolve(self) -> None:
        rows = [
            {
                "instanceId": "alpha__one-1",
                "resolved": True,
                "spendUsd": None,
                "steps": 4,
                "seconds": 10.0,
                "failure": None,
            }
        ]

        arm = summarize_arm("lunate", "budget", "opencode-go/budget", rows)

        self.assertIsNone(arm["spendUsd"])
        self.assertIsNone(arm["costPerResolvedUsd"])

    def test_an_unpriced_arm_reports_its_priced_spend_beside_its_unknown_total(self) -> None:
        rows = [
            {
                "instanceId": "alpha__one-1",
                "resolved": False,
                "spendUsd": 0.25,
                "steps": 4,
                "seconds": 10.0,
                "failure": "baseline run failed",
            },
            {
                "instanceId": "beta__two-2",
                "resolved": False,
                "spendUsd": None,
                "steps": 0,
                "seconds": 10.0,
                "failure": "baseline run failed",
            },
        ]

        arm = summarize_arm("mini-swe-agent", "budget", "opencode-go/model", rows)

        # The arm's total stays unknown; the priced rows alone are what a cap can be compared with.
        self.assertIsNone(arm["spendUsd"])
        self.assertAlmostEqual(0.25, arm["pricedSpendUsd"])
        self.assertEqual(["beta__two-2"], arm["unpricedInstances"])

    def test_an_unpriced_row_prints_its_basis_beside_the_cap(self) -> None:
        summary = {
            "runId": "run-1",
            "dataset": "SWE-bench/SWE-bench_Verified",
            "split": "test",
            "total": 27,
            "maxCostUsd": 7.5,
            "totalSpendUsd": None,
            "pricedSpendUsd": 1.3356,
            "unpricedInstances": ["django__django-13568"],
            "capBasis": "priced rows only",
            "capReached": False,
            "arms": [
                {
                    "arm": "mini-swe-agent",
                    "armId": "baseline",
                    "tier": "budget",
                    "model": "openrouter/anthropic/claude-opus-5.5",
                    "resolved": 3,
                    "total": 13,
                    "spendUsd": None,
                    "failures": [],
                }
            ],
        }

        markdown = render_markdown(summary)

        self.assertIn("Unpriced instances (1)", markdown)
        self.assertIn("`django__django-13568`", markdown)
        self.assertIn("priced rows only", markdown)
        self.assertIn("$1.3356", markdown)
        self.assertIn("$7.50", markdown)
        self.assertNotIn("reached its cost cap", markdown)

    def test_a_cap_stop_on_priced_spend_prints_the_cap_line(self) -> None:
        summary = {
            "runId": "run-1",
            "dataset": "SWE-bench/SWE-bench_Verified",
            "split": "test",
            "total": 2,
            "maxCostUsd": 7.5,
            "totalSpendUsd": 7.5,
            "pricedSpendUsd": 7.5,
            "unpricedInstances": [],
            "capBasis": "all rows priced",
            "capReached": True,
            "arms": [],
        }

        markdown = render_markdown(summary)

        self.assertIn("reached its cost cap on its priced rows", markdown)
        self.assertNotIn("Unpriced instances", markdown)

    def test_the_markdown_names_the_cap_and_the_arms(self) -> None:
        summary = {
            "runId": "run-1",
            "dataset": "SWE-bench/SWE-bench_Verified",
            "split": "test",
            "total": 1,
            "maxCostUsd": 30.0,
            "totalSpendUsd": 0.25,
            "capReached": False,
            "arms": [
                {
                    "arm": "lunate",
                    "tier": "budget",
                    "model": "opencode-go/model",
                    "resolved": 1,
                    "total": 1,
                    "spendUsd": 0.25,
                    "failures": [],
                }
            ],
        }

        markdown = render_markdown(summary)

        self.assertIn("$30.00", markdown)
        self.assertIn("$0.2500", markdown)
        self.assertIn("lunate", markdown)
        self.assertIn("1/1", markdown)

    def test_the_markdown_shows_wall_time_and_cost_per_resolve(self) -> None:
        summary = {
            "runId": "run-1",
            "dataset": "SWE-bench/SWE-bench_Verified",
            "split": "test",
            "total": 1,
            "maxCostUsd": 2.0,
            "totalSpendUsd": 0.4,
            "capReached": False,
            "arms": [
                {
                    "arm": "lunate",
                    "tier": "decision",
                    "model": "opencode-go/deepseek-v4.1-flash",
                    "decisionModel": "opencode-go/glm-5.3-flash",
                    "resolved": 1,
                    "total": 1,
                    "spendUsd": 0.4,
                    "steps": 12,
                    "seconds": 245.5,
                    "costPerResolvedUsd": 0.4,
                    "failures": [],
                }
            ],
        }

        markdown = render_markdown(summary)

        self.assertIn("Wall time", markdown)
        self.assertIn("$/resolved", markdown)
        self.assertIn("245.5s", markdown)
        self.assertIn("$0.4000", markdown)
        self.assertIn("| 12 |", markdown)

    def test_the_markdown_records_the_decision_arm_under_both_model_ids(self) -> None:
        main = "opencode-go/deepseek-v4.1-flash"
        decision = "opencode-go/glm-5.3-flash"
        summary = {
            "runId": "run-1",
            "dataset": "SWE-bench/SWE-bench_Verified",
            "split": "test",
            "total": 1,
            "maxCostUsd": 2.0,
            "totalSpendUsd": 0.4,
            "capReached": False,
            "arms": [
                {
                    "arm": "lunate",
                    "tier": "decision",
                    "model": main,
                    "decisionModel": decision,
                    "resolved": 1,
                    "total": 1,
                    "spendUsd": 0.4,
                    "steps": 12,
                    "failures": [],
                },
                {
                    "arm": "lunate",
                    "tier": "budget",
                    "model": main,
                    "resolved": 1,
                    "total": 1,
                    "spendUsd": 0.1,
                    "steps": 7,
                    "failures": [],
                },
            ],
        }

        markdown = render_markdown(summary)
        header = next(line for line in markdown.splitlines() if line.startswith("| Arm |"))
        _, rows = table_rows(markdown)

        self.assertIn("Decision model", header)
        self.assertEqual(2, len(rows))
        by_tier = {row["Tier"]: row for row in rows}
        self.assertEqual(f"`{main}`", by_tier["decision"]["Model"])
        self.assertEqual(f"`{decision}`", by_tier["decision"]["Decision model"])
        self.assertEqual(f"`{main}`", by_tier["budget"]["Model"])
        self.assertEqual("—", by_tier["budget"]["Decision model"])

    def test_the_markdown_shows_each_arms_framing_and_tool_selection(self) -> None:
        summary = {
            "runId": "run-1",
            "dataset": "SWE-bench/SWE-bench_Verified",
            "split": "test",
            "total": 3,
            "maxCostUsd": 3.0,
            "totalSpendUsd": 0.3,
            "capReached": False,
            "arms": [
                {
                    "arm": "lunate",
                    "armId": "framed",
                    "tier": "budget",
                    "model": "opencode-go/deepseek-v4.1-flash",
                    "framing": FRAMING,
                    "tools": None,
                    "resolved": 1,
                    "total": 1,
                    "spendUsd": 0.1,
                    "steps": 7,
                    "failures": [],
                },
                {
                    "arm": "lunate",
                    "armId": "framed-minimal",
                    "tier": "budget",
                    "model": "opencode-go/deepseek-v4.1-flash",
                    "framing": FRAMING,
                    "tools": ["read", "write", "edit", "bash"],
                    "resolved": 0,
                    "total": 1,
                    "spendUsd": 0.1,
                    "steps": 9,
                    "failures": [],
                },
                {
                    "arm": "lunate",
                    "armId": "off-fresh",
                    "tier": "budget",
                    "model": "opencode-go/deepseek-v4.1-flash",
                    "framing": None,
                    "tools": None,
                    "printOverlay": True,
                    "resolved": 1,
                    "total": 1,
                    "spendUsd": 0.1,
                    "steps": 6,
                    "failures": [],
                },
            ],
        }

        markdown = render_markdown(summary)
        header = next(line for line in markdown.splitlines() if line.startswith("| Arm |"))
        _, rows = table_rows(markdown)
        by_name = {row["Arm"]: row for row in rows}

        self.assertIn("Framing", header)
        self.assertIn("Tools", header)
        self.assertIn("Print overlay", header)
        self.assertEqual(f"`{FRAMING}`", by_name["framed"]["Framing"])
        self.assertEqual("all tools", by_name["framed"]["Tools"])
        self.assertEqual("off", by_name["framed"]["Print overlay"])
        self.assertEqual("read,write,edit,bash", by_name["framed-minimal"]["Tools"])
        self.assertEqual("none", by_name["off-fresh"]["Framing"])
        self.assertEqual("all tools", by_name["off-fresh"]["Tools"])
        self.assertEqual("on", by_name["off-fresh"]["Print overlay"])

    def test_no_session_row_is_counted_apart_and_excluded_from_resolved(self) -> None:
        rows = [
            {
                "instanceId": "alpha__one-1",
                "resolved": True,
                "spendUsd": 0.1,
                "steps": 4,
                "seconds": 10.0,
                "failure": None,
            },
            {
                "instanceId": "beta__two-2",
                "resolved": False,
                "spendUsd": 0.1,
                "steps": 3,
                "seconds": 10.0,
                "failure": "unresolved",
            },
            {
                "instanceId": "gamma__three-3",
                "resolved": True,
                "spendUsd": 0.0,
                "steps": 0,
                "seconds": 1.0,
                "failure": "no session: instance ended with no session (0 steps)",
            },
        ]

        arm = summarize_arm("lunate", "budget", "opencode-go/model", rows)
        rendered = render_markdown(
            {
                "runId": "run-1",
                "dataset": "SWE-bench/SWE-bench_Verified",
                "split": "test",
                "total": 3,
                "maxCostUsd": 1.0,
                "totalSpendUsd": 0.2,
                "capReached": False,
                "arms": [arm],
            }
        )

        self.assertEqual(1, arm["resolved"])
        self.assertEqual(1, arm["unresolved"])
        self.assertEqual(1, arm["infrastructureFailureCount"])
        self.assertEqual(["gamma__three-3"], [item["instanceId"] for item in arm["infrastructureFailures"]])
        self.assertIn("gamma__three-3", rendered)
        self.assertIn("Infra failures", rendered)

    def test_official_counts_come_from_the_harness_summary(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "official-results.json").write_text(
                json.dumps(
                    {
                        "resolved_instances": 1,
                        "unresolved_instances": 0,
                        "dataset_instances": 1,
                        "resolved_ids": ["alpha__one-1"],
                    }
                ),
                encoding="utf-8",
            )

            counts = official_counts(root)

            self.assertEqual(1, counts["resolved"])
            self.assertEqual(["alpha__one-1"], counts["resolvedIds"])


class SwebenchRunBuildTests(unittest.TestCase):
    """The build each arm ran: recorded per instance, printed per arm, flagged when not the head."""

    BUILD_ADAPTER = """\
import json
import sys
from pathlib import Path

args = sys.argv[1:]
def value(flag):
    return args[args.index(flag) + 1]

if "--collector-preflight" in args:
    sys.exit(0)

instance = value("--instance")
output = Path(value("--output-dir"))
run_dir = output / value("--run-id")
(run_dir / instance).mkdir(parents=True, exist_ok=True)
(run_dir / instance / "trajectory.jsonl").write_text(
    json.dumps({"type": "usage_updated", "usage": {"inputTokenCount": 1000000, "outputTokenCount": 0}, "costUsd": 0.01}) + "\\n",
    encoding="utf-8",
)
(run_dir / "run.json").write_text(
    json.dumps({"instances": [{"instanceId": instance, "exitCode": 0, "hasPatch": True, "lunateVersion": @VERSION@}]}),
    encoding="utf-8",
)
(run_dir / "official-results.json").write_text(
    json.dumps({"resolved_instances": 1, "unresolved_instances": 0, "dataset_instances": 1, "resolved_ids": [instance]}),
    encoding="utf-8",
)
"""

    def summary(self, rows: list[dict], expected: object = "abc1234") -> dict:
        arm = summarize_arm("lunate", "budget", "opencode-go/budget", rows)
        arm["armId"] = "framed"
        arm["build"] = build_record(rows, expected)
        return {
            "runId": "run-1",
            "dataset": "SWE-bench/SWE-bench_Verified",
            "split": "test",
            "total": len(rows),
            "maxCostUsd": 4.0,
            "totalSpendUsd": 0.05,
            "expectedHead": expected,
            "capReached": False,
            "arms": [arm],
        }

    def rows(self, *versions: object) -> list[dict]:
        return [
            {
                "instanceId": f"alpha__one-{index}",
                "resolved": True,
                "spendUsd": 0.05,
                "steps": 3,
                "decisionSteps": 0,
                "seconds": 10.0,
                "failure": None,
                "lunateVersion": version,
            }
            for index, version in enumerate(versions, start=1)
        ]

    def run_harness(self, root: Path, version: str | None, *extra: str) -> None:
        """Write a one-instance definition and run the Lunate arm, then a merge over it."""
        (root / "instances.txt").write_text("alpha__one-1\n", encoding="utf-8")
        (root / "run.json").write_text(
            json.dumps(
                {
                    "dataset": "SWE-bench/SWE-bench_Verified",
                    "split": "test",
                    "instancesFile": "instances.txt",
                    "limits": {"maxCostUsd": 2, "maxTimeSeconds": 60},
                    "instanceTimeoutSeconds": 60,
                    "models": [
                        {
                            "tier": "budget",
                            "id": "opencode-go/deepseek-v4.1-flash",
                            "credential": "FAKE_KEY",
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        adapter = root / "fake_adapter.py"
        adapter.write_text(
            self.BUILD_ADAPTER.replace("@VERSION@", json.dumps(version)), encoding="utf-8"
        )
        binary = root / "lunate"
        binary.write_bytes(b"\x7fELF" + b"\x00" * 64)
        binary.chmod(0o755)
        commands = [
            [
                "--arm",
                "lunate",
                "--adapter",
                str(adapter),
                "--lunate-bin",
                str(binary),
                # The fake adapter runs no container, so there is no image to remove.
                "--keep-images",
                *extra,
            ],
            ["--arm", "merge"],
        ]
        with mock.patch.object(swebench_run, "preflight_containers"):
            for command in commands:
                code = swebench_run.main(
                    [
                        "--config",
                        str(root / "run.json"),
                        "--work-dir",
                        str(root / "work"),
                        "--summary-dir",
                        str(root / "summary"),
                        "--run-id",
                        "run-build",
                        *command,
                    ]
                )
                self.assertEqual(0, code)

    def test_the_report_prints_the_build_each_arm_ran(self) -> None:
        rows = self.rows("0.9.0+abc1234", "0.9.0+abc1234")

        record = build_record(rows, "abc1234")
        markdown = render_markdown(self.summary(rows))
        _, rendered = table_rows(markdown)

        self.assertEqual("match", record["status"])
        self.assertEqual("0.9.0+abc1234", rendered[0]["Build"].strip("`"))
        self.assertIn("Expected head: `abc1234`", markdown)
        self.assertNotIn("not the expected head", markdown)

    def test_a_build_from_another_commit_is_flagged(self) -> None:
        rows = self.rows("0.9.0+def5678")

        record = build_record(rows, "abc1234")
        markdown = render_markdown(self.summary(rows))
        _, rendered = table_rows(markdown)

        self.assertEqual("mismatch", record["status"])
        self.assertEqual(["0.9.0+def5678"], record["versions"])
        self.assertIn("not the expected head", rendered[0]["Build"])
        self.assertIn(
            "The build recorded for framed is not the expected head `abc1234`", markdown
        )

    def test_an_absent_build_is_reported_as_absent(self) -> None:
        rows = self.rows(None)

        record = build_record(rows, "abc1234")
        _, rendered = table_rows(render_markdown(self.summary(rows)))

        self.assertEqual("absent", record["status"])
        self.assertEqual([], record["versions"])
        self.assertNotEqual("match", record["status"])
        self.assertEqual("absent", rendered[0]["Build"])

    def test_a_build_missing_from_some_rows_is_not_a_match(self) -> None:
        rows = self.rows("0.9.0+abc1234", None)

        record = build_record(rows, "abc1234")
        _, rendered = table_rows(render_markdown(self.summary(rows)))

        self.assertEqual("partial", record["status"])
        self.assertEqual(["alpha__one-2"], record["absentInstances"])
        self.assertIn("absent in 1 instance", rendered[0]["Build"])

    def test_the_commit_compares_by_prefix_and_a_version_without_one_never_matches(self) -> None:
        self.assertTrue(same_build(build_commit("0.9.0+674addf5"), "674addf5a1b2c3"))
        self.assertFalse(same_build(build_commit("0.9.0"), "674addf5"))

        record = build_record(self.rows("0.9.0"), "674addf5")

        self.assertEqual("mismatch", record["status"])

    def test_a_run_without_an_expected_head_compares_nothing(self) -> None:
        rows = self.rows("0.9.0+abc1234")

        record = build_record(rows, None)
        _, rendered = table_rows(render_markdown(self.summary(rows, None)))

        self.assertEqual("unchecked", record["status"])
        self.assertNotEqual("match", record["status"])
        self.assertIn("not compared", rendered[0]["Build"])

    def test_the_expected_head_travels_from_the_arm_file_to_the_merged_summary(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            self.run_harness(root, "0.9.0+abc1234", "--expect-head", "abc1234")

            arm = json.loads((root / "summary" / "run-build.lunate.json").read_text())
            summary = json.loads((root / "summary" / "summary.json").read_text())
            markdown = (root / "summary" / "summary.md").read_text()
            _, rendered = table_rows(markdown)

        self.assertEqual("abc1234", arm["expectedHead"])
        self.assertEqual("match", arm["arms"][0]["build"]["status"])
        self.assertEqual("abc1234", summary["expectedHead"])
        self.assertEqual("0.9.0+abc1234", rendered[0]["Build"].strip("`"))

    def test_a_mismatched_build_is_flagged_without_failing_the_run(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            self.run_harness(root, "0.9.0+def5678", "--expect-head", "abc1234")

            summary = json.loads((root / "summary" / "summary.json").read_text())
            markdown = (root / "summary" / "summary.md").read_text()

        self.assertFalse(summary["failed"])
        self.assertEqual("mismatch", summary["arms"][0]["build"]["status"])
        self.assertIn("The build recorded for lunate is not the expected head", markdown)


class SwebenchRunOrchestrationTests(unittest.TestCase):
    def test_a_definition_with_no_baseline_arm_starts_no_baseline_instance(self) -> None:
        import subprocess

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            adapter = root / "adapter.py"
            marker = root / "invoked"
            adapter.write_text(
                "import sys\nfrom pathlib import Path\n"
                f"Path({str(marker)!r}).write_text('invoked', encoding='utf-8')\n"
                "sys.exit(1)\n",
                encoding="utf-8",
            )

            # The pinned definition names three Lunate arms and is read against a committed
            # baseline, so its baseline pass is complete with no arm and no instance.
            result = subprocess.run(
                [
                    sys.executable,
                    str(REPOSITORY / "scripts" / "eval" / "swebench_run.py"),
                    "--config",
                    str(EVAL / "run.json"),
                    "--work-dir",
                    str(root / "work"),
                    "--summary-dir",
                    str(root / "summary"),
                    "--run-id",
                    "run-baseline",
                    "--arm",
                    "baseline",
                    "--adapter",
                    str(adapter),
                ],
                capture_output=True,
                text=True,
                check=False,
                env={**os.environ, "OPENCODE_GO_API_KEY": "placeholder"},
            )

            self.assertEqual(0, result.returncode, result.stderr)
            self.assertFalse(marker.exists())
            baseline = json.loads(
                (root / "summary" / "run-baseline.baseline.json").read_text(encoding="utf-8")
            )
            self.assertEqual([], baseline["arms"])
            self.assertEqual(0.0, baseline["totalSpendUsd"])

    def test_the_lunate_arm_invokes_the_adapter_and_aggregates_the_spend(self) -> None:
        import subprocess

        fake_adapter = """\
import json
import sys
from pathlib import Path

args = sys.argv[1:]
def value(flag):
    return args[args.index(flag) + 1]

instance = value("--instance")
output = Path(value("--output-dir"))
run_id = value("--run-id")
run_dir = output / run_id
(run_dir / instance).mkdir(parents=True, exist_ok=True)
(run_dir / instance / "trajectory.jsonl").write_text(
    json.dumps({
        "type": "usage_updated",
        "usage": {"inputTokenCount": 1000000, "outputTokenCount": 1000},
        "cacheReadTokens": 0,
    }) + "\\n",
    encoding="utf-8",
)
(run_dir / "run.json").write_text(
    json.dumps({
        "instances": [{"instanceId": instance, "exitCode": 0, "hasPatch": True}],
        "evaluation": {"requested": True},
    }),
    encoding="utf-8",
)
(run_dir / "official-results.json").write_text(
    json.dumps({
        "resolved_instances": 1,
        "unresolved_instances": 0,
        "dataset_instances": 1,
        "resolved_ids": [instance],
    }),
    encoding="utf-8",
)
"""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subset = root / "instances.txt"
            subset.write_text("alpha__one-1\n", encoding="utf-8")
            config = root / "run.json"
            config.write_text(
                json.dumps(
                    {
                        "dataset": "SWE-bench/SWE-bench_Verified",
                        "split": "test",
                        "instancesFile": "instances.txt",
                        "limits": {"maxCostUsd": 10, "maxTimeSeconds": 60},
                        "instanceTimeoutSeconds": 60,
                        "models": [
                            {
                                "tier": "budget",
                                "id": "opencode-go/deepseek-v4.1-flash",
                                "credential": "FAKE_KEY",
                            },
                            {
                                "tier": "frontier",
                                "id": "openrouter/anthropic/claude-opus-5.5",
                                "credential": "FAKE_KEY",
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            adapter = root / "fake_adapter.py"
            adapter.write_text(fake_adapter, encoding="utf-8")
            binary = root / "lunate"
            binary.write_bytes(b"\x7fELF" + b"\x00" * 64)
            binary.chmod(0o755)
            work = root / "work"
            summary = root / "summary"
            docker = clean_docker(root)

            result = subprocess.run(
                [
                    sys.executable,
                    str(REPOSITORY / "scripts" / "eval" / "swebench_run.py"),
                    "--config",
                    str(config),
                    "--work-dir",
                    str(work),
                    "--summary-dir",
                    str(summary),
                    "--run-id",
                    "run-1",
                    "--arm",
                    "lunate",
                    "--adapter",
                    str(adapter),
                    "--lunate-bin",
                    str(binary),
                    "--docker",
                    str(docker),
                ],
                capture_output=True,
                text=True,
                check=False,
                env={**__import__("os").environ, "FAKE_KEY": "placeholder"},
            )

            self.assertEqual(0, result.returncode, result.stderr)
            arm = json.loads((summary / "run-1.lunate.json").read_text(encoding="utf-8"))
            self.assertEqual(2, len(arm["arms"]))
            self.assertEqual(1, arm["arms"][0]["resolved"])
            self.assertAlmostEqual(4.1706, arm["totalSpendUsd"], places=6)

            marker = root / "invoked"
            adapter.write_text(
                "import sys\nfrom pathlib import Path\n"
                f"Path({str(marker)!r}).write_text('invoked', encoding='utf-8')\n"
                "sys.exit(1)\n",
                encoding="utf-8",
            )
            resumed = subprocess.run(
                [
                    sys.executable,
                    str(REPOSITORY / "scripts" / "eval" / "swebench_run.py"),
                    "--config",
                    str(config),
                    "--work-dir",
                    str(work),
                    "--summary-dir",
                    str(summary),
                    "--run-id",
                    "run-1",
                    "--arm",
                    "lunate",
                    "--resume",
                    "--adapter",
                    str(adapter),
                    "--lunate-bin",
                    str(binary),
                    "--docker",
                    str(docker),
                ],
                capture_output=True,
                text=True,
                check=False,
                env={**__import__("os").environ, "FAKE_KEY": "placeholder"},
            )

            self.assertEqual(0, resumed.returncode, resumed.stderr)
            self.assertFalse(marker.exists())
            resumed_arm = json.loads((summary / "run-1.lunate.json").read_text(encoding="utf-8"))
            self.assertEqual(1, resumed_arm["arms"][0]["resolved"])

    def test_the_decision_arm_is_a_third_lunate_arm_with_its_own_home(self) -> None:
        import subprocess

        fake_adapter = """\
import json
import sys
from pathlib import Path

args = sys.argv[1:]
def value(flag):
    return args[args.index(flag) + 1]

instance = value("--instance")
model = value("--model")
output = Path(value("--output-dir"))
run_dir = output / value("--run-id")
(run_dir / instance).mkdir(parents=True, exist_ok=True)
records = [{
    "type": "usage_updated",
    "modelId": model,
    "usage": {"inputTokenCount": 1000, "outputTokenCount": 10},
    "costUsd": 0.01,
}]
if "--lunate-home" in args:
    home = Path(value("--lunate-home"))
    settings = json.loads((home / "settings.json").read_text(encoding="utf-8"))
    records.append({
        "type": "usage_updated",
        "modelId": settings["profiles"]["decision"]["model"],
        "usage": {"inputTokenCount": 100, "outputTokenCount": 5},
        "costUsd": 0.02,
    })
(run_dir / instance / "trajectory.jsonl").write_text(
    "\\n".join(json.dumps(record) for record in records), encoding="utf-8"
)
(run_dir / "run.json").write_text(
    json.dumps({
        "instances": [{
            "instanceId": instance,
            "exitCode": 0,
            "hasPatch": True,
            "startedAt": "2026-11-14T11:25:15Z",
            "finishedAt": "2026-11-14T11:26:15Z",
        }],
        "evaluation": {"requested": True},
    }),
    encoding="utf-8",
)
(run_dir / "official-results.json").write_text(
    json.dumps({
        "resolved_instances": 1,
        "unresolved_instances": 0,
        "dataset_instances": 1,
        "resolved_ids": [instance],
    }),
    encoding="utf-8",
)
"""
        decision_main = "opencode-go/deepseek-v4.1-flash"
        decision_model = "opencode-go/glm-5.3-flash"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "instances.txt").write_text("alpha__one-1\n", encoding="utf-8")
            config = root / "run.json"
            config.write_text(
                json.dumps(
                    {
                        "dataset": "SWE-bench/SWE-bench_Verified",
                        "split": "test",
                        "instancesFile": "instances.txt",
                        "limits": {"maxCostUsd": 2, "maxTimeSeconds": 60},
                        "instanceTimeoutSeconds": 60,
                        "models": [
                            {
                                "tier": "budget",
                                "id": "opencode-go/budget",
                                "credential": "FAKE_KEY",
                                # The catalog does not carry this id, so the definition prices it.
                                "pricing": {"input": 0.15, "output": 0.6},
                            },
                            {
                                "tier": "frontier",
                                "id": "openrouter/anthropic/claude-opus-5.5",
                                "credential": "FAKE_KEY",
                            },
                            {
                                "tier": "decision",
                                "main": {"id": decision_main, "credential": "FAKE_KEY"},
                                "decision": {"id": decision_model, "credential": "FAKE_KEY"},
                                "decisionLayer": "on",
                                "note": "advises on routing and stops",
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            adapter = root / "fake_adapter.py"
            adapter.write_text(fake_adapter, encoding="utf-8")
            binary = root / "lunate"
            binary.write_bytes(b"\x7fELF" + b"\x00" * 64)
            binary.chmod(0o755)
            work = root / "work"
            summary = root / "summary"
            docker = clean_docker(root)

            result = subprocess.run(
                [
                    sys.executable,
                    str(REPOSITORY / "scripts" / "eval" / "swebench_run.py"),
                    "--config",
                    str(config),
                    "--work-dir",
                    str(work),
                    "--summary-dir",
                    str(summary),
                    "--run-id",
                    "run-1",
                    "--arm",
                    "lunate",
                    "--adapter",
                    str(adapter),
                    "--lunate-bin",
                    str(binary),
                    "--docker",
                    str(docker),
                ],
                capture_output=True,
                text=True,
                check=False,
                env={**__import__("os").environ, "FAKE_KEY": "placeholder"},
            )

            self.assertEqual(0, result.returncode, result.stderr)
            arm = json.loads((summary / "run-1.lunate.json").read_text(encoding="utf-8"))
            self.assertEqual(["budget", "frontier", "decision"], [item["tier"] for item in arm["arms"]])
            decision_row = arm["arms"][2]
            self.assertEqual("lunate", decision_row["arm"])
            self.assertEqual(decision_main, decision_row["model"])
            self.assertEqual(decision_model, decision_row["decisionModel"])
            self.assertEqual("on", decision_row["decisionLayer"])
            self.assertEqual(1, decision_row["resolved"])
            self.assertEqual(1, decision_row["steps"])
            self.assertEqual(1, decision_row["decisionSteps"])
            self.assertAlmostEqual(0.03, decision_row["spendUsd"])
            self.assertEqual(60.0, decision_row["instances"][0]["seconds"])
            self.assertAlmostEqual(0.03, decision_row["costPerResolvedUsd"])
            # The configuration travels with the numbers: the generated home is in the run tree.
            home = json.loads(
                (work / "run-1" / "lunate-home" / "decision" / "settings.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertEqual("decision", home["decisions"]["profile"])
            self.assertEqual("shadow", home["decisions"]["approvals"])
            self.assertEqual(decision_model, home["profiles"]["decision"]["model"])
            # The rendered summary names the arm under both model ids, not only the JSON.
            merged = subprocess.run(
                [
                    sys.executable,
                    str(REPOSITORY / "scripts" / "eval" / "swebench_run.py"),
                    "--config",
                    str(config),
                    "--work-dir",
                    str(work),
                    "--summary-dir",
                    str(summary),
                    "--run-id",
                    "run-1",
                    "--arm",
                    "merge",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(0, merged.returncode, merged.stderr)
            markdown = (summary / "summary.md").read_text(encoding="utf-8")
            decision_line = next(
                line
                for line in markdown.splitlines()
                if line.startswith("| lunate |") and f"`{decision_model}`" in line
            )
            self.assertIn(f"`{decision_main}`", decision_line)
            self.assertIn(f"`{decision_model}`", decision_line)


COLLECTOR_PREFLIGHT_ADAPTER = """\
import json
import sys
from pathlib import Path

args = sys.argv[1:]
mode = "collector-preflight" if "--collector-preflight" in args else "instance"
instances = [args[index + 1] for index, value in enumerate(args) if value == "--instance"]
with Path(@CALLS@).open("a", encoding="utf-8") as handle:
    handle.write(json.dumps({"mode": mode, "instances": instances}) + "\\n")
if mode == "collector-preflight" and Path(@FAILURE@).exists():
    print(
        "swebench: the patch collector does not run on Python 3.6.15 "
        "(image 'example/alpha-one:latest', instance 'alpha__one-1'): "
        "SyntaxError: future feature annotations is not defined",
        file=sys.stderr,
    )
    sys.exit(1)
if mode == "instance":
    output = Path(args[args.index("--output-dir") + 1])
    run_dir = output / args[args.index("--run-id") + 1]
    (run_dir / instances[0]).mkdir(parents=True, exist_ok=True)
    (run_dir / instances[0] / "trajectory.jsonl").write_text(
        json.dumps(
            {
                "type": "usage_updated",
                "usage": {"inputTokenCount": 1000000, "outputTokenCount": 1000},
                "cacheReadTokens": 0,
            }
        )
        + "\\n",
        encoding="utf-8",
    )
    (run_dir / "run.json").write_text(
        json.dumps(
            {"instances": [{"instanceId": instances[0], "exitCode": 0, "hasPatch": True}]}
        ),
        encoding="utf-8",
    )
sys.exit(0)
"""


class SwebenchRunCollectorPreflightTests(unittest.TestCase):
    """The collector runs in each Python version of the sample before any instance spends."""

    def write_run(self, root: Path, instances: list[str]) -> tuple[Path, Path, Path]:
        (root / "instances.txt").write_text(
            "".join(f"{instance}\n" for instance in instances), encoding="utf-8"
        )
        config = root / "run.json"
        config.write_text(
            json.dumps(
                {
                    "dataset": "SWE-bench/SWE-bench_Verified",
                    "split": "test",
                    "instancesFile": "instances.txt",
                    "limits": {"maxCostUsd": 10, "maxTimeSeconds": 60},
                    "instanceTimeoutSeconds": 60,
                    "models": [
                        {
                            "tier": "budget",
                            "id": "opencode-go/deepseek-v4.1-flash",
                            "credential": "KEY",
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        adapter = root / "adapter.py"
        adapter.write_text(
            COLLECTOR_PREFLIGHT_ADAPTER.replace(
                "@CALLS@", repr(str(root / "calls.jsonl"))
            ).replace("@FAILURE@", repr(str(root / "failing-preflight"))),
            encoding="utf-8",
        )
        binary = root / "lunate"
        binary.write_bytes(b"\x7fELF" + b"\x00" * 64)
        binary.chmod(0o755)
        return config, adapter, binary

    def run_orchestrator(
        self, root: Path, config: Path, adapter: Path, binary: Path, *extra: str
    ):
        import subprocess

        return subprocess.run(
            [
                sys.executable,
                str(REPOSITORY / "scripts" / "eval" / "swebench_run.py"),
                "--config",
                str(config),
                "--work-dir",
                str(root / "work"),
                "--summary-dir",
                str(root / "summary"),
                "--run-id",
                "run-1",
                "--arm",
                "lunate",
                "--adapter",
                str(adapter),
                "--lunate-bin",
                str(binary),
                "--docker",
                str(clean_docker(root)),
                *extra,
            ],
            capture_output=True,
            text=True,
            check=False,
            env={**os.environ, "KEY": "placeholder"},
        )

    def calls(self, root: Path) -> list[dict]:
        path = root / "calls.jsonl"
        if not path.is_file():
            return []
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]

    def test_the_preflight_runs_over_the_sample_before_the_first_instance(self) -> None:
        instances = ["alpha__one-1", "beta__two-2"]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config, adapter, binary = self.write_run(root, instances)

            result = self.run_orchestrator(root, config, adapter, binary)

            self.assertEqual(0, result.returncode, result.stderr)
            calls = self.calls(root)
            self.assertEqual(
                [{"mode": "collector-preflight", "instances": instances}], calls[:1]
            )
            self.assertEqual(
                ["instance", "instance"], [call["mode"] for call in calls[1:]]
            )
            self.assertEqual(
                instances, [call["instances"][0] for call in calls[1:]]
            )
            record = json.loads(
                (
                    root / "work" / "run-1" / "preflight" / "collector" / "preflight.json"
                ).read_text(encoding="utf-8")
            )
            self.assertTrue(record["passed"])
            self.assertEqual(instances, record["subset"])

    def test_a_failed_preflight_starts_no_instance_and_names_the_version(self) -> None:
        instances = ["alpha__one-1", "beta__two-2"]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config, adapter, binary = self.write_run(root, instances)
            (root / "failing-preflight").write_text("1", encoding="utf-8")

            result = self.run_orchestrator(root, config, adapter, binary)

            self.assertEqual(1, result.returncode)
            self.assertIn("patch collector preflight failed", result.stderr)
            self.assertIn("Python 3.6.15", result.stderr)
            self.assertEqual(
                ["collector-preflight"], [call["mode"] for call in self.calls(root)]
            )
            self.assertFalse((root / "summary" / "run-1.lunate.json").exists())

    def test_a_resumed_run_reuses_the_recorded_preflight(self) -> None:
        instances = ["alpha__one-1", "beta__two-2"]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config, adapter, binary = self.write_run(root, instances)
            first = self.run_orchestrator(root, config, adapter, binary)

            self.assertEqual(0, first.returncode, first.stderr)
            recorded = self.calls(root)
            resumed = self.run_orchestrator(root, config, adapter, binary, "--resume")

            self.assertEqual(0, resumed.returncode, resumed.stderr)
            # The recorded pass names the same sample, so no image is probed again, and the
            # completed instances are read from the run tree instead of being run again.
            self.assertEqual(recorded, self.calls(root))

    def test_a_run_without_a_lunate_arm_never_calls_the_preflight(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config, adapter, binary = self.write_run(root, ["alpha__one-1"])
            (root / "failing-preflight").write_text("1", encoding="utf-8")

            import subprocess

            result = subprocess.run(
                [
                    sys.executable,
                    str(REPOSITORY / "scripts" / "eval" / "swebench_run.py"),
                    "--config",
                    str(config),
                    "--work-dir",
                    str(root / "work"),
                    "--summary-dir",
                    str(root / "summary"),
                    "--run-id",
                    "run-1",
                    "--arm",
                    "baseline",
                    "--adapter",
                    str(adapter),
                    "--lunate-bin",
                    str(binary),
                    "--mini-extra",
                    "missing-mini-extra",
                ],
                capture_output=True,
                text=True,
                check=False,
                env={**os.environ, "KEY": "placeholder"},
            )

            self.assertEqual(0, result.returncode, result.stderr)
            self.assertEqual([], self.calls(root))


class SwebenchRunCapTests(unittest.TestCase):
    def definition(self, cap: float = 30.0) -> dict:
        return {
            "_run_id": "run-1",
            "_started_at": "2026-11-10T00:00:00Z",
            "dataset": "SWE-bench/SWE-bench_Verified",
            "split": "test",
            "limits": {"maxCostUsd": cap, "maxTimeSeconds": 60},
            "models": [
                {"tier": "budget", "id": "opencode-go/budget"},
                {"tier": "frontier", "id": "opencode-go/frontier"},
            ],
            "_keep_images": True,
            "_resume": False,
        }

    def with_baseline(self, definition: dict) -> dict:
        """The same run plus the one baseline arm the tool runs explicitly."""
        definition["models"] = definition["models"] + [
            {
                "arm": "baseline",
                "tool": "mini-swe-agent",
                "tier": "budget",
                "id": "opencode-go/budget",
                "credential": "KEY",
            }
        ]
        return definition

    def test_an_unpriced_instance_stops_the_run_and_leaves_the_total_unknown(self) -> None:
        from unittest import mock

        calls: list[tuple[str, str]] = []

        def runner(definition, instance_id, model, work_root, remaining):
            calls.append((instance_id, model["tier"]))
            return {
                "instanceId": instance_id,
                "resolved": False,
                "spendUsd": None if model["tier"] == "budget" else 0.5,
                "failure": None,
            }

        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.object(swebench_run, "run_lunate_instance", side_effect=runner):
                arm = swebench_run.run_arm(
                    self.definition(), ["alpha__one-1", "beta__two-2"], "lunate", Path(directory)
                )

        self.assertEqual(
            {("alpha__one-1", "budget"), ("alpha__one-1", "frontier")}, set(calls)
        )
        self.assertIsNone(arm["totalSpendUsd"])
        # An unpriced row is an accounting stop, not the cap: only the priced row is compared.
        self.assertFalse(arm["capReached"])
        self.assertAlmostEqual(0.5, arm["pricedSpendUsd"])
        self.assertEqual(["alpha__one-1"], arm["unpricedInstances"])
        self.assertEqual("priced rows only", arm["capBasis"])
        self.assertEqual([1, 1], [len(item["instances"]) for item in arm["arms"]])

    def test_the_baseline_arm_keeps_completed_lunate_artifacts(self) -> None:
        from unittest import mock

        def runner(definition, instance_id, model, work_root, remaining):
            return {
                "instanceId": instance_id,
                "resolved": False,
                "spendUsd": 0.5,
                "failure": None,
            }

        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            lunate = work / "lunate" / "budget-alpha__one-1"
            lunate.mkdir(parents=True)
            (lunate / "run.json").write_text("{}", encoding="utf-8")
            with mock.patch.object(swebench_run, "run_baseline_instance", side_effect=runner):
                swebench_run.run_arm(self.definition(), ["alpha__one-1"], "baseline", work)

            self.assertTrue(lunate.is_dir())
            self.assertTrue((lunate / "run.json").is_file())

    def test_an_unpriced_baseline_instance_stops_the_baseline_arm(self) -> None:
        from unittest import mock

        calls: list[tuple[str, str]] = []

        def runner(definition, instance_id, model, work_root, remaining):
            calls.append((instance_id, model["tier"]))
            return {
                "instanceId": instance_id,
                "resolved": False,
                "spendUsd": None,
                "failure": None,
            }

        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.object(swebench_run, "run_baseline_instance", side_effect=runner):
                arm = swebench_run.run_arm(
                    self.with_baseline(self.definition()),
                    ["alpha__one-1", "beta__two-2"],
                    "baseline",
                    Path(directory),
                )

        self.assertEqual({("alpha__one-1", "budget")}, set(calls))
        self.assertIsNone(arm["totalSpendUsd"])
        # Every row is unpriced, so there is no priced spend and no cap stop to report.
        self.assertFalse(arm["capReached"])
        self.assertIsNone(arm["pricedSpendUsd"])
        self.assertEqual(["alpha__one-1"], arm["unpricedInstances"])
        self.assertEqual("priced rows only", arm["capBasis"])
        self.assertEqual(["baseline"], [item["armId"] for item in arm["arms"]])

    def test_the_cap_stops_before_the_next_instance(self) -> None:
        from unittest import mock

        calls: list[str] = []

        def runner(definition, instance_id, model, work_root, remaining):
            calls.append(instance_id)
            return {
                "instanceId": instance_id,
                "resolved": False,
                "spendUsd": remaining,
                "failure": None,
            }

        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.object(swebench_run, "run_lunate_instance", side_effect=runner):
                arm = swebench_run.run_arm(
                    self.definition(cap=15.0),
                    ["alpha__one-1", "beta__two-2"],
                    "lunate",
                    Path(directory),
                )

        self.assertEqual(["alpha__one-1", "alpha__one-1"], calls)
        self.assertTrue(arm["capReached"])
        self.assertAlmostEqual(15.0, arm["totalSpendUsd"])
        self.assertEqual([1, 1], [len(item["instances"]) for item in arm["arms"]])

    def test_a_definition_rate_under_the_cap_does_not_report_the_cap(self) -> None:
        from unittest import mock

        model = {
            "tier": "budget",
            "id": "opencode-go/budget",
            "credential": "KEY",
            "pricing": {"input": 0.2, "output": 0},
        }
        definition = {
            "_run_id": "run-1",
            "_started_at": "2026-11-10T00:00:00Z",
            "dataset": "SWE-bench/SWE-bench_Verified",
            "split": "test",
            "limits": {"maxCostUsd": 0.5, "maxTimeSeconds": 60},
            "models": [model],
            "_keep_images": True,
            "_resume": False,
        }

        def runner(defn, instance_id, arm_model, work_root, remaining):
            # The arm's own limit event reports 0.6, above the cap; its token lanes price to 0.2 at
            # the rate the definition pinned, which is what the cap must compare (#1132).
            run_dir = work_root / "lunate" / f"budget-{safe(instance_id)}"
            (run_dir / safe(instance_id)).mkdir(parents=True)
            (run_dir / safe(instance_id) / "trajectory.jsonl").write_text(
                json.dumps(
                    {
                        "type": "usage_updated",
                        "usage": {"inputTokenCount": 1_000_000, "outputTokenCount": 0},
                        "costUsd": 0.6,
                    }
                )
                + "\n"
                + json.dumps(
                    {"type": "cost_limit_reached", "maxCostUsd": 1, "spendUsd": 0.6}
                ),
                encoding="utf-8",
            )
            return swebench_run.read_lunate_row(
                defn, instance_id, arm_model, work_root, run_dir, 0
            )

        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.object(swebench_run, "run_lunate_instance", side_effect=runner):
                arm = swebench_run.run_arm(
                    definition, ["alpha__one-1", "beta__two-2"], "lunate", Path(directory)
                )

        self.assertFalse(arm["capReached"])
        self.assertEqual(2, len(arm["arms"][0]["instances"]))
        self.assertAlmostEqual(0.4, arm["totalSpendUsd"])
        self.assertEqual([], arm["unpricedInstances"])

    def test_merge_carries_the_priced_spend_and_the_unpriced_rows(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "run-1.lunate.json").write_text(
                json.dumps(
                    {
                        "runId": "run-1",
                        "dataset": "SWE-bench/SWE-bench_Verified",
                        "split": "test",
                        "subset": ["alpha__one-1", "beta__two-2"],
                        "total": 2,
                        "maxCostUsd": 7.5,
                        "totalSpendUsd": None,
                        "pricedSpendUsd": 1.3356,
                        "unpricedInstances": ["beta__two-2"],
                        "capBasis": "priced rows only",
                        "capReached": False,
                        "startedAt": "2026-12-09T00:00:00Z",
                        "finishedAt": "2026-12-09T00:10:00Z",
                        "arms": [
                            {
                                "arm": "lunate",
                                "tier": "budget",
                                "model": "opencode-go/model",
                                "attempted": 2,
                                "total": 2,
                                "resolved": 0,
                                "spendUsd": None,
                                "unpricedInstances": ["beta__two-2"],
                                "failures": [],
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )

            summary = swebench_run.merge(root, "run-1")
            markdown = (root / "summary.md").read_text(encoding="utf-8")

        self.assertIsNone(summary["totalSpendUsd"])
        self.assertAlmostEqual(1.3356, summary["pricedSpendUsd"])
        self.assertEqual(["beta__two-2"], summary["unpricedInstances"])
        self.assertEqual("priced rows only", summary["capBasis"])
        self.assertFalse(summary["capReached"])
        self.assertIn("`beta__two-2`", markdown)

    def test_merge_reads_an_arm_file_written_before_the_priced_spend(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "run-1.lunate.json").write_text(
                json.dumps(
                    {
                        "runId": "run-1",
                        "dataset": "SWE-bench/SWE-bench_Verified",
                        "split": "test",
                        "subset": ["alpha__one-1"],
                        "total": 1,
                        "maxCostUsd": 7.5,
                        "totalSpendUsd": 0.4,
                        "capReached": False,
                        "startedAt": "2026-12-09T00:00:00Z",
                        "finishedAt": "2026-12-09T00:10:00Z",
                        "arms": [],
                    }
                ),
                encoding="utf-8",
            )

            summary = swebench_run.merge(root, "run-1")

        self.assertAlmostEqual(0.4, summary["pricedSpendUsd"])
        self.assertEqual([], summary["unpricedInstances"])
        self.assertEqual("all rows priced", summary["capBasis"])

    def test_merge_does_not_turn_an_unknown_total_into_a_number(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "run-1.lunate.json").write_text(
                json.dumps(
                    {
                        "runId": "run-1",
                        "dataset": "SWE-bench/SWE-bench_Verified",
                        "split": "test",
                        "subset": ["alpha__one-1"],
                        "total": 1,
                        "maxCostUsd": 30.0,
                        "totalSpendUsd": None,
                        "capReached": True,
                        "startedAt": "2026-11-10T00:00:00Z",
                        "finishedAt": "2026-11-10T00:01:00Z",
                        "arms": [],
                    }
                ),
                encoding="utf-8",
            )

            summary = swebench_run.merge(root, "run-1")
            markdown = (root / "summary.md").read_text(encoding="utf-8")

        self.assertIsNone(summary["totalSpendUsd"])
        # The file was written when an unpriced row set the cap flag; merge cannot pay for the cap
        # with an unknown total, so the flag is re-derived from the priced spend (#1135).
        self.assertIsNone(summary["pricedSpendUsd"])
        self.assertFalse(summary["capReached"])
        self.assertEqual("priced rows only", summary["capBasis"])
        self.assertIn("unknown", markdown)
        self.assertNotIn("reached its cost cap", markdown)

    def test_merge_keeps_the_cap_reached_when_the_priced_total_reached_it(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "run-1.lunate.json").write_text(
                json.dumps(
                    {
                        "runId": "run-1",
                        "dataset": "SWE-bench/SWE-bench_Verified",
                        "split": "test",
                        "subset": ["alpha__one-1"],
                        "total": 1,
                        "maxCostUsd": 7.5,
                        "totalSpendUsd": 7.5,
                        "capReached": True,
                        "startedAt": "2026-11-10T00:00:00Z",
                        "finishedAt": "2026-11-10T00:01:00Z",
                        "arms": [],
                    }
                ),
                encoding="utf-8",
            )

            summary = swebench_run.merge(root, "run-1")

        # An arm file written before pricedSpendUsd existed still reports a real cap stop through
        # its priced total, so re-deriving the flag keeps that stop (#1135).
        self.assertAlmostEqual(7.5, summary["pricedSpendUsd"])
        self.assertTrue(summary["capReached"])

    def test_merge_clears_a_legacy_baseline_cap_flag_on_an_unknown_total(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "run-1.lunate.json").write_text(
                json.dumps(
                    {
                        "runId": "run-1",
                        "dataset": "SWE-bench/SWE-bench_Verified",
                        "split": "test",
                        "subset": ["alpha__one-1", "beta__two-2"],
                        "total": 2,
                        "maxCostUsd": 7.5,
                        "totalSpendUsd": 0.0841,
                        "pricedSpendUsd": 0.0841,
                        "capReached": False,
                        "startedAt": "2026-12-10T00:00:00Z",
                        "finishedAt": "2026-12-10T00:10:00Z",
                        "arms": [],
                    }
                ),
                encoding="utf-8",
            )
            (root / "run-1.baseline.json").write_text(
                json.dumps(
                    {
                        "runId": "run-1",
                        "arm": "baseline",
                        "dataset": "SWE-bench/SWE-bench_Verified",
                        "split": "test",
                        "subset": ["alpha__one-1", "beta__two-2"],
                        "total": 2,
                        "maxCostUsd": 7.5,
                        "totalSpendUsd": None,
                        "unpricedInstances": ["beta__two-2"],
                        "capReached": True,
                        "startedAt": "2026-12-10T00:00:00Z",
                        "finishedAt": "2026-12-10T00:10:00Z",
                        "arms": [],
                    }
                ),
                encoding="utf-8",
            )

            summary = swebench_run.merge(root, "run-1")

        # The shape #1044 hit: the baseline arm flagged the cap when its one unknown row stopped it.
        # A merge must not keep that flag without priced spend that reached the cap (#1135).
        self.assertIsNone(summary["totalSpendUsd"])
        self.assertFalse(summary["capReached"])
        self.assertEqual(["beta__two-2"], summary["unpricedInstances"])
        self.assertEqual("priced rows only", summary["capBasis"])


    def test_baseline_is_not_started_when_the_lunate_total_is_unknown(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "instances.txt").write_text("alpha__one-1\n", encoding="utf-8")
            (root / "run.json").write_text(
                json.dumps(
                    {
                        "dataset": "SWE-bench/SWE-bench_Verified",
                        "split": "test",
                        "instancesFile": "instances.txt",
                        "limits": {"maxCostUsd": 10, "maxTimeSeconds": 60},
                        "models": [
                            {
                                "tier": "budget",
                                "id": "opencode-go/budget",
                                "credential": "KEY",
                                "pricing": {"input": 0.1, "output": 0.2},
                            },
                            {
                                "tier": "frontier",
                                "id": "opencode-go/frontier",
                                "credential": "KEY",
                                "pricing": {"input": 0.1, "output": 0.2},
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            (root / "run-1.lunate.json").write_text(
                json.dumps({"totalSpendUsd": None}), encoding="utf-8"
            )

            result = swebench_run.main(
                [
                    "--config",
                    str(root / "run.json"),
                    "--work-dir",
                    str(root / "work"),
                    "--summary-dir",
                    str(root),
                    "--run-id",
                    "run-1",
                    "--arm",
                    "baseline",
                    "--mini-extra",
                    "missing-mini-extra",
                ]
            )

            self.assertEqual(0, result)
            self.assertFalse((root / "run-1.baseline.json").exists())

    def test_the_baseline_arm_skips_the_decision_tier(self) -> None:
        from unittest import mock

        tiers: list[str] = []

        def runner(definition, instance_id, model, work_root, remaining):
            tiers.append(model["tier"])
            return {
                "instanceId": instance_id,
                "resolved": True,
                "spendUsd": 0.1,
                "steps": 3,
                "seconds": 12.0,
                "failure": None,
            }

        definition = self.definition()
        definition["models"] = definition["models"] + [
            {
                "tier": "decision",
                "main": {"id": "opencode-go/main", "credential": "KEY"},
                "decision": {"id": "opencode-go/decision", "credential": "KEY"},
                "decisionLayer": "on",
                "note": "advises on routing and stops",
            }
        ]
        self.with_baseline(definition)

        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.object(swebench_run, "run_baseline_instance", side_effect=runner):
                arm = swebench_run.run_arm(
                    definition, ["alpha__one-1"], "baseline", Path(directory)
                )

        # mini-swe-agent has no decision layer: the baseline arm is the explicit baseline entry,
        # never the decision arm beside it.
        self.assertEqual(["budget"], tiers)
        self.assertEqual(["baseline"], [item["armId"] for item in arm["arms"]])


class SwebenchRunContainerPreflightTests(unittest.TestCase):
    """A stale container is detected by name, with its id, before the first instance starts."""

    def write_run(self, root: Path, instances: list[str]) -> Path:
        (root / "instances.txt").write_text(
            "".join(f"{instance}\n" for instance in instances), encoding="utf-8"
        )
        config = root / "run.json"
        config.write_text(
            json.dumps(
                {
                    "dataset": "SWE-bench/SWE-bench_Verified",
                    "split": "test",
                    "instancesFile": "instances.txt",
                    "limits": {"maxCostUsd": 10, "maxTimeSeconds": 60},
                    "instanceTimeoutSeconds": 60,
                    "models": [
                        {
                            "tier": "budget",
                            "id": "opencode-go/deepseek-v4.1-flash",
                            "credential": "KEY",
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        return config

    def fake_docker(self, root: Path, stale: dict[str, str]) -> Path:
        script = root / "stale-docker"
        script.write_text(
            "#!/usr/bin/env python3\n"
            "import json\n"
            "import sys\n"
            "from pathlib import Path\n"
            "Path(str(Path(__file__)) + '.calls').open('a', encoding='utf-8').write(\n"
            "    json.dumps(sys.argv[1:]) + '\\n'\n"
            ")\n"
            "stale = " + repr(stale) + "\n"
            "if sys.argv[1:3] == ['container', 'inspect']:\n"
            "    name = sys.argv[-1]\n"
            "    if name in stale:\n"
            "        print(stale[name])\n"
            "        sys.exit(0)\n"
            "    print('Error response from daemon: No such container: ' + name, file=sys.stderr)\n"
            "    sys.exit(1)\n"
            "sys.exit(0)\n",
            encoding="utf-8",
        )
        script.chmod(0o755)
        return script

    def run_with(self, root: Path, config: Path, docker: Path, calls: list[str]):
        def runner(definition, instance_id, model, work_root, remaining):
            calls.append(instance_id)
            return {
                "instanceId": instance_id,
                "resolved": False,
                "spendUsd": 0.1,
                "steps": 2,
                "seconds": 1.0,
                "failure": "unresolved",
            }

        output = io.StringIO()
        with mock.patch.object(
            swebench_run, "run_lunate_instance", side_effect=runner
        ), mock.patch.object(
            swebench_run, "preflight_collector"
        ) as collector, contextlib.redirect_stderr(output):
            code = swebench_run.main(
                [
                    "--config",
                    str(config),
                    "--work-dir",
                    str(root / "work"),
                    "--summary-dir",
                    str(root),
                    "--run-id",
                    "run-1",
                    "--arm",
                    "lunate",
                    "--lunate-bin",
                    str(root / "lunate"),
                    "--docker",
                    str(docker),
                    "--keep-images",
                ]
            )
        return code, output.getvalue(), collector

    def test_a_stale_container_name_is_reported_with_its_id_before_the_run_starts(self) -> None:
        from swebench_execution import container_name
        from swebench_run_support import arm_id

        instances = ["alpha__one-1", "beta__two-2"]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = self.write_run(root, instances)
            (root / "lunate").write_bytes(b"x")
            model = {"tier": "budget", "id": "opencode-go/deepseek-v4.1-flash", "credential": "KEY"}
            stale_name = container_name("alpha__one-1", arm_id(model), arm_chat_model(model))
            docker = self.fake_docker(root, {stale_name: "0082e79f1f98592d09e"})
            calls: list[str] = []

            code, errors, collector = self.run_with(root, config, docker, calls)
            record = json.loads(
                (
                    root
                    / "work"
                    / "run-1"
                    / "preflight"
                    / "containers"
                    / "containers.json"
                ).read_text(encoding="utf-8")
            )

        self.assertEqual(1, code)
        self.assertEqual([], calls)
        collector.assert_not_called()
        self.assertIn("stale container", errors)
        self.assertIn(stale_name, errors)
        self.assertIn("0082e79f1f98592d09e", errors)
        self.assertIn("alpha__one-1", errors)
        self.assertTrue(record["stale"][0]["stale"])
        self.assertEqual("0082e79f1f98592d09e", record["stale"][0]["containerId"])

    def test_a_clean_host_passes_and_starts_the_first_instance(self) -> None:
        instances = ["alpha__one-1", "beta__two-2"]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = self.write_run(root, instances)
            (root / "lunate").write_bytes(b"x")
            docker = self.fake_docker(root, {})
            calls: list[str] = []

            code, errors, _ = self.run_with(root, config, docker, calls)

        self.assertEqual(0, code, errors)
        self.assertEqual(instances, calls)

    def on_run(self, root: Path, instances: list[str]) -> Path:
        config = self.write_run(root, instances)
        definition = json.loads(config.read_text(encoding="utf-8"))
        definition["models"] = [
            {
                "arm": "semantic-search-on",
                "tool": "lunate",
                "tier": "budget",
                "id": "opencode-go/deepseek-v4.1-flash",
                "credential": "KEY",
                "semanticSearch": "on",
                "embeddings": {
                    "id": "openrouter/openai/text-embedding-3-small",
                    "credential": "OPENROUTER_API_KEY",
                },
            },
            {
                "arm": "framed-minimal",
                "tool": "lunate",
                "tier": "budget",
                "id": "opencode-go/deepseek-v4.1-flash",
                "credential": "KEY",
                "semanticSearch": "off",
            },
            {
                "arm": "freehand-budget",
                "tool": "freehand",
                "tier": "budget",
                "id": "opencode-go/deepseek-v4.1-flash",
                "credential": "KEY",
            },
        ]
        config.write_text(json.dumps(definition), encoding="utf-8")
        return config

    def test_preflight_and_run_names_are_distinct_after_truncation(self) -> None:
        from swebench_containers import run_container_name
        from swebench_execution import (
            CONTAINER_NAME_LIMIT,
            container_name,
            preflight_container_name,
        )
        from swebench_run_support import semantic_search_enabled

        instances = ["astropy__astropy-12907", "pylint-dev__pylint-6528"]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = self.on_run(root, instances)
            models = json.loads(config.read_text(encoding="utf-8"))["models"]

        names: list[str] = []
        run_names: list[str] = []
        preflight_names: list[str] = []
        for model in models:
            arm = arm_id(model)
            tool = arm_tool(model)
            model_id = arm_chat_model(model)
            for instance_id in instances:
                run_name = run_container_name(instance_id, arm, model_id)
                names.append(run_name)
                run_names.append(run_name)
                if tool == "lunate" and semantic_search_enabled(model):
                    preflight = preflight_container_name(instance_id, arm, model_id)
                    names.append(preflight)
                    preflight_names.append(preflight)
                    self.assertNotEqual(
                        container_name(instance_id, arm, model_id),
                        preflight,
                    )

        self.assertTrue(all(len(name) <= CONTAINER_NAME_LIMIT for name in names))
        self.assertEqual(len(run_names), len(set(run_names)))
        self.assertEqual(len(preflight_names), len(set(preflight_names)))
        self.assertTrue(set(run_names).isdisjoint(preflight_names))

    def test_a_stale_container_under_a_preflight_name_is_reported_and_left_untouched(self) -> None:
        from swebench_execution import preflight_container_name

        instances = ["astropy__astropy-12907", "pylint-dev__pylint-6528"]
        arm = "semantic-search-on"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = self.on_run(root, instances)
            models = json.loads(config.read_text(encoding="utf-8"))["models"]
            model_id = arm_chat_model(next(item for item in models if arm_id(item) == arm))
            (root / "lunate").write_bytes(b"x")
            preflight_name = preflight_container_name(instances[0], arm, model_id)
            docker = self.fake_docker(root, {preflight_name: "other-live-run-id"})
            calls: list[str] = []

            code, errors, collector = self.run_with(root, config, docker, calls)
            record = json.loads(
                (
                    root
                    / "work"
                    / "run-1"
                    / "preflight"
                    / "containers"
                    / "containers.json"
                ).read_text(encoding="utf-8")
            )
            invoked = [
                json.loads(line)
                for line in Path(str(docker) + ".calls")
                .read_text(encoding="utf-8")
                .splitlines()
                if line
            ]

        self.assertEqual(1, code)
        self.assertEqual([], calls)
        collector.assert_not_called()
        self.assertIn("stale pre-flight container", errors)
        self.assertIn(preflight_name, errors)
        self.assertIn("other-live-run-id", errors)
        self.assertEqual("preflight", record["stale"][0]["kind"])
        self.assertEqual(preflight_name, record["stale"][0]["name"])
        self.assertEqual("other-live-run-id", record["stale"][0]["containerId"])
        self.assertTrue(all(call[:2] == ["container", "inspect"] for call in invoked))

    def test_a_preflight_run_name_collision_is_refused_before_the_sample(self) -> None:
        from swebench_execution import container_name

        instances = ["astropy__astropy-12907"]
        arm = "semantic-search-on"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = self.on_run(root, instances)
            models = json.loads(config.read_text(encoding="utf-8"))["models"]
            model_id = arm_chat_model(next(item for item in models if arm_id(item) == arm))
            (root / "lunate").write_bytes(b"x")
            run_name = container_name(instances[0], arm, model_id)
            docker = self.fake_docker(root, {})
            calls: list[str] = []

            with mock.patch(
                "swebench_containers.preflight_container_name", return_value=run_name
            ):
                code, errors, collector = self.run_with(root, config, docker, calls)
            record = json.loads(
                (
                    root
                    / "work"
                    / "run-1"
                    / "preflight"
                    / "containers"
                    / "containers.json"
                ).read_text(encoding="utf-8")
            )

        self.assertEqual(1, code)
        self.assertEqual([], calls)
        collector.assert_not_called()
        self.assertGreaterEqual(errors.count(run_name), 2)
        self.assertIn("collides with", errors)
        self.assertEqual(run_name, record["collisions"][0]["name"])
        self.assertIn(run_name, record["failure"])


class SwebenchRunShortSampleTests(unittest.TestCase):
    """An arm short of the sample must not leave a green run behind."""

    def write_run(self, root: Path, instances: list[str]) -> Path:
        (root / "instances.txt").write_text(
            "".join(f"{instance}\n" for instance in instances), encoding="utf-8"
        )
        config = root / "run.json"
        config.write_text(
            json.dumps(
                {
                    "dataset": "SWE-bench/SWE-bench_Verified",
                    "split": "test",
                    "instancesFile": "instances.txt",
                    "limits": {"maxCostUsd": 10, "maxTimeSeconds": 60},
                    "instanceTimeoutSeconds": 60,
                    "models": [
                        {
                            "tier": "budget",
                            "id": "opencode-go/budget",
                            "credential": "KEY",
                            "pricing": {"input": 0.15, "output": 0.6},
                        },
                        {
                            "arm": "baseline",
                            "tool": "mini-swe-agent",
                            "tier": "budget",
                            "id": "opencode-go/budget",
                            "credential": "KEY",
                            # The same pinned price the pre-flight resolves the baseline at; the
                            # arm itself is a fake runner in these tests.
                            "pricing": {"input": 0.15, "output": 0.6},
                        },
                    ],
                }
            ),
            encoding="utf-8",
        )
        return config

    def run_with(self, root: Path, config: Path, lunate, baseline, limit: int | None = None) -> int:
        arguments = [
            "--config",
            str(config),
            "--work-dir",
            str(root / "work"),
            "--summary-dir",
            str(root),
            "--run-id",
            "run-1",
            "--arm",
            "all",
            "--lunate-bin",
            str(root / "lunate"),
            "--mini-extra",
            "mini-extra",
            "--keep-images",
        ]
        if limit is not None:
            arguments += ["--limit", str(limit)]
        with mock.patch.object(
            swebench_run, "run_lunate_instance", side_effect=lunate
        ), mock.patch.object(swebench_run, "run_baseline_instance", side_effect=baseline):
            # The collector and container preflights are the adapter's and Docker's; these tests
            # replace the instance runners, so the pre-spend checks are replaced with them.
            with mock.patch.object(swebench_run, "preflight_collector"), mock.patch.object(
                swebench_run, "preflight_containers"
            ):
                return swebench_run.main(arguments)

    def row(self, instance_id: str, spend: object) -> dict:
        return {"instanceId": instance_id, "resolved": False, "spendUsd": spend, "failure": None}

    def test_an_arm_short_of_the_sample_fails_the_run(self) -> None:
        instances = ["alpha__one-1", "beta__two-2", "gamma__three-3"]

        def lunate(definition, instance_id, model, work_root, remaining):
            return self.row(instance_id, 0.1)

        def baseline(definition, instance_id, model, work_root, remaining):
            # The first instance is unpriced, which stops the arm where the cap rule says it does.
            return self.row(instance_id, None if instance_id == "alpha__one-1" else 0.1)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = self.write_run(root, instances)

            result = self.run_with(root, config, lunate, baseline)

            arm = json.loads((root / "run-1.baseline.json").read_text(encoding="utf-8"))
            summary = json.loads((root / "summary.json").read_text(encoding="utf-8"))
            markdown = (root / "summary.md").read_text(encoding="utf-8")

        self.assertEqual(1, result)
        self.assertTrue(arm["failed"])
        self.assertEqual(["baseline"], arm["shortArms"])
        baseline_arm = next(item for item in summary["arms"] if item.get("armId") == "baseline")
        self.assertTrue(baseline_arm["failed"])
        self.assertEqual(1, baseline_arm["attempted"])
        self.assertEqual(3, baseline_arm["sampleSize"])
        self.assertEqual("1 of 3 instances", baseline_arm["shortfall"])
        lunate_arm = next(item for item in summary["arms"] if item.get("armId") is None)
        self.assertFalse(lunate_arm["failed"])
        self.assertTrue(summary["failed"])
        self.assertEqual(["baseline"], summary["shortArms"])
        self.assertIn("failed (1 of 3 instances)", markdown)

    def test_a_run_holding_an_infrastructure_failure_does_not_release_its_hold_as_finished(self) -> None:
        instances = ["alpha__one-1", "beta__two-2", "gamma__three-3"]
        calls: list[str] = []

        def runner(definition, instance_id, model, work_root, remaining):
            calls.append(instance_id)
            if instance_id == "beta__two-2":
                return {
                    "instanceId": instance_id,
                    "resolved": False,
                    "spendUsd": 0.0,
                    "steps": 0,
                    "seconds": 1.0,
                    "failure": "no session: instance ended with no session (0 steps)",
                    "infraFailure": {
                        "kind": "no_session",
                        "status": None,
                        "message": "instance ended with no session (0 steps)",
                        "source": "trajectory",
                    },
                }
            return self.row(instance_id, 0.1)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = self.write_run(root, instances)

            result = self.run_with(root, config, runner, runner)

            arm = json.loads((root / "run-1.lunate.json").read_text(encoding="utf-8"))
            summary = json.loads((root / "summary.json").read_text(encoding="utf-8"))
            markdown = (root / "summary.md").read_text(encoding="utf-8")

        self.assertEqual(1, result)
        # The no-session instance is recorded on its own row and the arm continues through the set.
        self.assertEqual(instances, sorted(set(calls)))
        self.assertEqual(2 * len(instances), len(calls))
        self.assertTrue(arm["failed"])
        self.assertFalse(arm["complete"])
        self.assertEqual(1, arm["arms"][0]["infrastructureFailureCount"])
        self.assertTrue(summary["failed"])
        self.assertFalse(summary["complete"])
        self.assertEqual(
            {"beta__two-2"},
            {item["instanceId"] for item in summary["infrastructureFailures"]},
        )
        self.assertEqual(
            {"lunate", "baseline"},
            {item["arm"] for item in summary["infrastructureFailures"]},
        )
        self.assertIn("The run is incomplete", markdown)
        self.assertIn("beta__two-2", markdown)

    def test_a_signal_killed_row_marks_the_run_incomplete_and_exits_nonzero(self) -> None:
        instances = ["alpha__one-1"]

        def lunate(definition, instance_id, model, work_root, remaining):
            return {
                "instanceId": instance_id,
                "exitCode": 137,
                "hasExitCodeFile": False,
                "hasPatch": False,
                "resolved": False,
                "spendUsd": 0.0,
                "steps": 1,
                "seconds": 10.0,
                "failure": "infrastructure failure: arm killed by signal 9 (SIGKILL)",
                "infraFailure": {
                    "kind": "killed",
                    "signal": "SIGKILL",
                    "signalNumber": 9,
                    "exitCode": 137,
                    "status": None,
                    "message": "arm killed by signal 9 (SIGKILL) before writing an exit-code file or a patch",
                    "source": "exit",
                },
            }

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = self.write_run(root, instances)

            result = self.run_with(
                root,
                config,
                lunate,
                lambda *arguments, **kwargs: self.row("alpha__one-1", 0.1),
            )

            summary = json.loads((root / "summary.json").read_text(encoding="utf-8"))
            markdown = (root / "summary.md").read_text(encoding="utf-8")

        self.assertEqual(1, result)
        self.assertTrue(summary["failed"])
        self.assertFalse(summary["complete"])
        failure = next(
            item
            for item in summary["infrastructureFailures"]
            if item["instanceId"] == "alpha__one-1" and item["arm"] == "lunate"
        )
        self.assertEqual("killed", failure["kind"])
        self.assertEqual("SIGKILL", failure["signal"])
        self.assertIn("SIGKILL", failure["message"])
        self.assertIn("The run is incomplete", markdown)
        self.assertIn("SIGKILL", markdown)

    def test_a_complete_run_exits_zero_and_records_no_failed_arm(self) -> None:
        instances = ["alpha__one-1", "beta__two-2", "gamma__three-3"]

        def runner(definition, instance_id, model, work_root, remaining):
            return self.row(instance_id, 0.1)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = self.write_run(root, instances)

            result = self.run_with(root, config, runner, runner)

            summary = json.loads((root / "summary.json").read_text(encoding="utf-8"))
            markdown = (root / "summary.md").read_text(encoding="utf-8")

        self.assertEqual(0, result)
        self.assertFalse(summary["failed"])
        self.assertEqual([], summary["shortArms"])
        self.assertEqual([3, 3], [item["attempted"] for item in summary["arms"]])
        self.assertNotIn("failed (", markdown)

    def test_a_smoke_run_is_complete_when_every_arm_attempts_its_selection(self) -> None:
        instances = ["alpha__one-1", "beta__two-2", "gamma__three-3"]

        def runner(definition, instance_id, model, work_root, remaining):
            return self.row(instance_id, 0.1)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = self.write_run(root, instances)

            result = self.run_with(root, config, runner, runner, limit=2)

            summary = json.loads((root / "summary.json").read_text(encoding="utf-8"))

        # The sample is the selected subset, so a --limit run is complete when every arm ran it.
        self.assertEqual(0, result)
        self.assertEqual(2, summary["total"])
        self.assertFalse(summary["failed"])
        self.assertEqual([2, 2], [item["attempted"] for item in summary["arms"]])
        self.assertEqual([2, 2], [item["sampleSize"] for item in summary["arms"]])


class SwebenchRunRowTests(unittest.TestCase):
    """One instance row carries the four numbers the card compares."""

    def test_a_run_outside_the_repository_is_named_by_its_place_in_the_run_tree(self) -> None:
        work_root = Path("/home/someone/swebench/runs/1028-tool-off")
        run_dir = work_root / "lunate" / "budget-astropy__astropy-12907"

        named = evidence_path(run_dir, work_root)

        self.assertEqual(
            "eval/swebench/runs/1028-tool-off/lunate/budget-astropy__astropy-12907", named
        )
        self.assertFalse(Path(named).is_absolute())

    def test_a_run_inside_the_repository_keeps_its_repository_relative_path(self) -> None:
        work_root = REPOSITORY / "eval" / "swebench" / "runs" / "run-1"
        run_dir = work_root / "baseline" / "frontier-instance"

        named = evidence_path(run_dir, work_root)

        self.assertEqual("eval/swebench/runs/run-1/baseline/frontier-instance", named)

    def run_dir(self, root: Path) -> Path:
        run_dir = root / "lunate" / "decision-alpha__one-1"
        (run_dir / "alpha__one-1").mkdir(parents=True)
        (run_dir / "alpha__one-1" / "trajectory.jsonl").write_text(
            "\n".join(
                json.dumps(line)
                for line in (
                    {
                        "type": "usage_updated",
                        "modelId": "opencode-go/main",
                        "usage": {"inputTokenCount": 1000, "outputTokenCount": 100},
                        "costUsd": 0.01,
                    },
                    {
                        "type": "usage_updated",
                        "modelId": "opencode-go/main",
                        "usage": {"inputTokenCount": 2000, "outputTokenCount": 200},
                        "costUsd": 0.02,
                    },
                    {
                        "type": "usage_updated",
                        "modelId": "opencode-go/glm-5.3-flash",
                        "usage": {"inputTokenCount": 500, "outputTokenCount": 50},
                        "costUsd": 0.005,
                    },
                )
            ),
            encoding="utf-8",
        )
        (run_dir / "run.json").write_text(
            json.dumps(
                {
                    "instances": [
                        {
                            "instanceId": "alpha__one-1",
                            "exitCode": 0,
                            "hasPatch": True,
                            "startedAt": "2026-11-14T11:25:15Z",
                            "finishedAt": "2026-11-14T11:28:20Z",
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        (run_dir / "official-results.json").write_text(
            json.dumps(
                {
                    "resolved_instances": 1,
                    "unresolved_instances": 0,
                    "dataset_instances": 1,
                    "resolved_ids": ["alpha__one-1"],
                }
            ),
            encoding="utf-8",
        )
        return run_dir

    def decision_arm(self) -> dict:
        return {
            "tier": "decision",
            "main": {"id": "opencode-go/deepseek-v4.1-flash", "credential": "KEY"},
            "decision": {"id": "opencode-go/glm-5.3-flash", "credential": "KEY"},
            "decisionLayer": "on",
            "note": "advises on routing and stops",
        }

    def test_the_row_records_resolved_spend_steps_and_wall_time(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            run_dir = self.run_dir(Path(directory))

            row = swebench_run.read_lunate_row(
                {}, "alpha__one-1", self.decision_arm(), Path(directory), run_dir, 0
            )

        self.assertTrue(row["resolved"])
        self.assertAlmostEqual(0.035, row["spendUsd"])
        self.assertEqual(2, row["steps"])
        self.assertEqual(1, row["decisionSteps"])
        self.assertEqual(185.0, row["seconds"])
        self.assertIsNone(row["failure"])

    def test_the_row_charges_the_configured_decision_rate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            run_dir = self.run_dir(Path(directory))
            arm = self.decision_arm()
            arm["decision"]["pricing"] = {"input": 2, "output": 4}

            row = swebench_run.read_lunate_row(
                {}, "alpha__one-1", arm, Path(directory), run_dir, 0
            )

        # The decision record is the fixture's 500 input and 50 output tokens at the definition's
        # rate, not the 0.005 the trajectory stamped: the pre-flight's rate is the rate the row
        # accounts at (#1132).
        self.assertAlmostEqual(0.0312, row["spendUsd"])

    def test_the_row_charges_the_configured_rate_after_a_cost_limit_event(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            run_dir = self.run_dir(Path(directory))
            path = run_dir / "alpha__one-1" / "trajectory.jsonl"
            path.write_text(
                path.read_text(encoding="utf-8")
                + "\n"
                + json.dumps({"type": "cost_limit_reached", "maxCostUsd": 1, "spendUsd": 1.0}),
                encoding="utf-8",
            )
            arm = self.decision_arm()
            arm["decision"]["pricing"] = {"input": 2, "output": 4}

            row = swebench_run.read_lunate_row(
                {}, "alpha__one-1", arm, Path(directory), run_dir, 0
            )

        # The row's own limit event does not replace the rate the pre-flight accepted: the
        # decision record is still charged at the definition's rate (#1132).
        self.assertAlmostEqual(0.0312, row["spendUsd"])
        self.assertEqual("cost", row["limit"]["kind"])

    def test_a_collector_failure_is_the_row_failure_not_an_empty_patch(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            run_dir = self.run_dir(Path(directory))
            run = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
            traceback = (
                "Traceback (most recent call last):\n"
                "TypeError: 'type' object is not subscriptable\n"
            )
            run["instances"][0].update(
                {
                    "hasPatch": False,
                    "collectorExitCode": 1,
                    "collectorTraceback": traceback,
                    "failure": "patch collector failed (exit 1): TypeError: 'type' object is not subscriptable",
                }
            )
            (run_dir / "run.json").write_text(json.dumps(run), encoding="utf-8")

            row = swebench_run.read_lunate_row(
                {}, "alpha__one-1", self.decision_arm(), Path(directory), run_dir, 0
            )

        self.assertIn("patch collector failed", row["failure"])
        self.assertNotEqual("empty patch", row["failure"])
        self.assertEqual(1, row["collectorExitCode"])
        self.assertIn("Traceback (most recent call last)", row["collectorTraceback"])

    def test_a_row_without_run_stamps_has_no_wall_time(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            run_dir = self.run_dir(Path(directory))
            (run_dir / "run.json").write_text(
                json.dumps({"instances": [{"instanceId": "alpha__one-1", "exitCode": 0}]}),
                encoding="utf-8",
            )

            row = swebench_run.read_lunate_row(
                {}, "alpha__one-1", self.decision_arm(), Path(directory), run_dir, 0
            )

        self.assertIsNone(row["seconds"])


class SwebenchRunEvidenceTests(unittest.TestCase):
    """The committed summary must point at evidence a clean checkout can read."""

    def test_the_default_work_dir_is_the_committed_runs_tree(self) -> None:
        arguments = swebench_run.parse_args([])

        self.assertEqual(EVAL / "runs", Path(arguments.work_dir))

    def test_every_instance_row_and_arm_records_the_search_call_count(self) -> None:
        summary = json.loads((EVAL / "summary.json").read_text(encoding="utf-8"))

        for arm in summary["arms"]:
            self.assertTrue(arm.get("armId"), "arm has no id")
            self.assertIn("semanticSearchCalls", arm)
            self.assertEqual(
                arm["semanticSearchCalls"],
                sum(row["semanticSearchCalls"] for row in arm["instances"]),
                f"{arm['armId']}: arm total disagrees with its rows",
            )
            self.assertIn("costPerResolvedUsd", arm)
            for row in arm["instances"]:
                for field in ("resolved", "spendUsd", "steps", "seconds", "semanticSearchCalls"):
                    self.assertIn(field, row, f"{row['instanceId']}: row has no {field}")
                self.assertIsInstance(row["semanticSearchCalls"], int)

    def test_every_instance_row_links_committed_official_evidence(self) -> None:
        summary = json.loads((EVAL / "summary.json").read_text(encoding="utf-8"))

        for arm in summary["arms"]:
            for row in arm["instances"]:
                directory = Path(row["workDir"])
                self.assertFalse(
                    directory.is_absolute(), f"{row['instanceId']}: workDir is a machine-local path"
                )
                self.assertEqual(
                    ("eval", "swebench", "runs"),
                    directory.parts[:3],
                    f"{row['instanceId']}: workDir is outside the committed run tree",
                )
                predictions_path = REPOSITORY / directory / "predictions.jsonl"
                self.assertTrue(
                    predictions_path.is_file(), f"missing committed prediction: {predictions_path}"
                )
                predictions = [
                    json.loads(line)
                    for line in predictions_path.read_text(encoding="utf-8").splitlines()
                    if line.strip()
                ]
                self.assertEqual(1, len(predictions), f"{row['instanceId']}: not one prediction")
                self.assertEqual(row["instanceId"], predictions[0]["instance_id"])
                self.assertEqual(arm["model"], predictions[0]["model_name_or_path"])
                self.assertEqual(
                    row["hasPatch"],
                    bool(predictions[0]["model_patch"].strip()),
                    f"{row['instanceId']}: the committed prediction disagrees with the row",
                )
                report_path = REPOSITORY / directory / "report.json"
                if not report_path.is_file():
                    # The official harness was not asked to evaluate an empty patch, so an
                    # instance without one has no report; the committed prediction is its record.
                    self.assertFalse(row["hasPatch"], f"{row['instanceId']}: patched row has no report")
                    self.assertFalse(row["resolved"], f"{row['instanceId']}: unresolved row has no report")
                    continue
                report = json.loads(report_path.read_text(encoding="utf-8"))[row["instanceId"]]
                self.assertEqual(
                    row["resolved"],
                    report["resolved"],
                    f"{row['instanceId']}: the committed official report disagrees with the row",
                )
                self.assertEqual(
                    row["hasPatch"],
                    report["patch_exists"],
                    f"{row['instanceId']}: the committed submission record disagrees with the row",
                )


class SwebenchRunProviderFailureTests(unittest.TestCase):
    """A provider's balance and its billing/auth wall decide whether the run spends."""

    MODEL = "openrouter/deepseek/deepseek-v4.1-flash"
    CREDITS = {
        "data": {"total_credits": 60.0, "total_usage": 57.54},
    }
    RUN_ERROR_402 = (
        "Run failed: HTTP 402 Payment Required: This request would exceed your available "
        "credits given your current in-flight requests."
    )

    def write_run(self, root: Path, instances: list[str], **options: object) -> Path:
        (root / "instances.txt").write_text(
            "".join(f"{instance}\n" for instance in instances), encoding="utf-8"
        )
        definition = {
            "dataset": "SWE-bench/SWE-bench_Verified",
            "split": "test",
            "instancesFile": "instances.txt",
            "limits": {
                "maxCostUsd": options.get("cap", 3.0),
                "maxTimeSeconds": 60,
            },
            "instanceTimeoutSeconds": 60,
            "models": [
                {
                    "tier": "budget",
                    "id": options.get("model", self.MODEL),
                    "credential": "OPENROUTER_API_KEY",
                }
            ],
        }
        if "balance" in options:
            definition["providerBalance"] = options["balance"]
        config = root / "run.json"
        config.write_text(json.dumps(definition), encoding="utf-8")
        return config

    def balance(self, url: str) -> dict:
        return {"openrouter": {"url": f"{url}/credits", "kind": "credits"}}

    def allowance(self, url: str) -> dict:
        return {"opencode-go": {"url": f"{url}/usage", "kind": "quota"}}

    def frontier_config(self, root: Path, url: str | None = None) -> Path:
        """The committed frontier definition, with its allowance field pointed at a local stub or
        removed while its opencode-go arms stay, so a test can read the checked and unchecked paths."""
        definition = load_definition(EVAL / "frontier.json")
        definition.pop("_config_dir", None)
        if url is None:
            definition.pop("providerBalance", None)
        else:
            definition["providerBalance"] = self.allowance(url)
        # The copy lives in the temporary root, so the definition's own relative paths are pinned
        # to the files they name in the repository.
        definition["instancesFile"] = str((EVAL / definition["instancesFile"]).resolve())
        definition["baseline"]["priceRegistry"] = str(
            (EVAL / definition["baseline"]["priceRegistry"]).resolve()
        )
        config = root / "run.json"
        config.write_text(json.dumps(definition), encoding="utf-8")
        return config

    def row(self, instance_id: str) -> dict:
        return {"instanceId": instance_id, "resolved": False, "spendUsd": 0.1, "failure": None}

    def run_with(self, root: Path, config: Path, runner=None, **options: object):
        arguments = [
            "--config",
            str(config),
            "--work-dir",
            str(root / "work"),
            "--summary-dir",
            str(root),
            "--run-id",
            "run-1",
            "--arm",
            str(options.get("arm", "lunate")),
            "--lunate-bin",
            str(options.get("lunate_bin", root / "lunate")),
            "--keep-images",
        ]
        if "adapter" in options:
            arguments += ["--adapter", str(options["adapter"])]
        output = io.StringIO()
        with contextlib.ExitStack() as stack:
            if runner is not None:
                stack.enter_context(
                    mock.patch.object(swebench_run, "run_lunate_instance", side_effect=runner)
                )
            if "baseline_runner" in options:
                stack.enter_context(
                    mock.patch.object(
                        swebench_run,
                        "run_baseline_instance",
                        side_effect=options["baseline_runner"],
                    )
                )
            elif runner is not None:
                stack.enter_context(
                    mock.patch.object(swebench_run, "run_baseline_instance", side_effect=runner)
                )
            stack.enter_context(mock.patch.object(swebench_run, "preflight_collector"))
            stack.enter_context(mock.patch.object(swebench_run, "preflight_containers"))
            variable = str(options.get("credential_variable", "OPENROUTER_API_KEY"))
            if options.get("credential", "test-key") is None:
                stack.enter_context(self.without_credential(variable))
            else:
                stack.enter_context(
                    mock.patch.dict(
                        os.environ,
                        {variable: str(options.get("credential", "test-key"))},
                    )
                )
            stack.enter_context(contextlib.redirect_stderr(output))
            code = swebench_run.main(arguments)
        return code, output.getvalue()

    @contextlib.contextmanager
    def without_credential(self, variable: str = "OPENROUTER_API_KEY"):
        """The environment an unattended box has: the arm's provider credential is not set."""
        saved = os.environ.pop(variable, None)
        try:
            yield
        finally:
            if saved is not None:
                os.environ[variable] = saved

    def test_a_balance_below_the_cap_refuses_before_any_instance(self) -> None:
        calls: list[str] = []

        def runner(definition, instance_id, model, work_root, remaining):
            calls.append(instance_id)
            return self.row(instance_id)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with StubProvider(200, self.CREDITS) as url:
                config = self.write_run(
                    root, ["alpha__one-1", "beta__two-2"], balance=self.balance(url)
                )
                code, errors = self.run_with(root, config, runner)

            files = [path.name for path in root.iterdir() if path.is_file()]

        self.assertEqual(1, code)
        self.assertEqual([], calls)
        self.assertIn("openrouter", errors)
        self.assertIn("$2.46", errors)
        self.assertIn("$3.00", errors)
        self.assertNotIn("run-1.lunate.json", files)
        self.assertNotIn("summary.json", files)

    def test_an_unreadable_balance_stops_the_run_before_spend(self) -> None:
        calls: list[str] = []

        def runner(definition, instance_id, model, work_root, remaining):
            calls.append(instance_id)
            return self.row(instance_id)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with StubProvider(500, {"error": "provider unavailable"}) as url:
                config = self.write_run(root, ["alpha__one-1"], balance=self.balance(url))
                code, errors = self.run_with(root, config, runner)

        self.assertEqual(1, code)
        self.assertEqual([], calls)
        self.assertIn("openrouter", errors)
        self.assertIn(f"{url}/credits", errors)
        self.assertIn("HTTP 500", errors)

    def test_a_balance_at_the_cap_starts_the_sample(self) -> None:
        calls: list[str] = []

        def runner(definition, instance_id, model, work_root, remaining):
            calls.append(instance_id)
            return self.row(instance_id)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with StubProvider(200, {"data": {"remaining": 3.0}}) as url:
                config = self.write_run(root, ["alpha__one-1"], balance=self.balance(url))
                code, errors = self.run_with(root, config, runner)

            arm = json.loads((root / "run-1.lunate.json").read_text(encoding="utf-8"))

        self.assertEqual(0, code, errors)
        self.assertEqual(["alpha__one-1"], calls)
        self.assertEqual("credits", arm["balance"][0]["kind"])
        self.assertTrue(arm["balance"][0]["checked"])
        self.assertAlmostEqual(3.0, arm["balance"][0]["remainingUsd"])

    def test_a_402_on_the_first_instance_stops_the_run(self) -> None:
        fake_adapter = """\
import json
import sys
from pathlib import Path

args = sys.argv[1:]
def value(flag):
    return args[args.index(flag) + 1]

instance = value("--instance")
output = Path(value("--output-dir")) / value("--run-id")
(output / instance).mkdir(parents=True, exist_ok=True)
(output / instance / "trajectory.jsonl").write_text(
    json.dumps({
        "type": "run_error",
        "runId": "run_1",
        "message": "Run failed: HTTP 402 Payment Required: This request would exceed your "
        "available credits given your current in-flight requests.",
    }) + "\\n",
    encoding="utf-8",
)
(output / "run.json").write_text(
    json.dumps({"instances": [{"instanceId": instance, "exitCode": 1, "hasPatch": False}]}),
    encoding="utf-8",
)
"""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            adapter = root / "fake_adapter.py"
            adapter.write_text(fake_adapter, encoding="utf-8")
            binary = root / "lunate"
            binary.write_bytes(b"\x7fELF" + b"\x00" * 64)
            binary.chmod(0o755)
            with StubProvider(200, self.CREDITS) as url:
                config = self.write_run(
                    root,
                    ["alpha__one-1", "beta__two-2", "gamma__three-3"],
                    cap=1.0,
                    balance=self.balance(url),
                )
                code, errors = self.run_with(
                    root,
                    config,
                    arm="all",
                    adapter=adapter,
                    lunate_bin=binary,
                )

            summary = json.loads((root / "summary.json").read_text(encoding="utf-8"))
            markdown = (root / "summary.md").read_text(encoding="utf-8")
            work = root / "work" / "run-1" / "lunate"
            started = sorted(path.name for path in work.iterdir() if path.is_dir())

        self.assertEqual(1, code, errors)
        self.assertEqual("billing", summary["infraFailure"]["kind"])
        self.assertEqual(402, summary["infraFailure"]["status"])
        self.assertAlmostEqual(2.46, summary["infraFailure"]["remaining"])
        self.assertEqual("alpha__one-1", summary["infraFailure"]["instanceId"])
        arm = summary["arms"][0]
        self.assertEqual(1, arm["attempted"])
        self.assertEqual(3, arm["sampleSize"])
        self.assertTrue(arm["failed"])
        self.assertEqual("billing", arm["infraFailure"]["kind"])
        self.assertEqual(["budget-alpha__one-1"], started)
        self.assertIn("infrastructure failure", markdown)
        self.assertIn("HTTP 402", markdown)
        self.assertIn("$2.46", markdown)

    def test_a_missing_credential_is_recorded_unchecked_and_the_sample_starts(self) -> None:
        calls: list[str] = []

        def runner(definition, instance_id, model, work_root, remaining):
            calls.append(instance_id)
            return self.row(instance_id)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stub = StubProvider(200, self.CREDITS)
            with stub as url:
                config = self.write_run(root, ["alpha__one-1"], balance=self.balance(url))
                code, errors = self.run_with(root, config, runner, credential=None)
                requests = list(stub.requests)

            arm = json.loads((root / "run-1.lunate.json").read_text(encoding="utf-8"))
            preflight = json.loads(
                (
                    root
                    / "work"
                    / "run-1"
                    / "preflight"
                    / "balance"
                    / "balance.json"
                ).read_text(encoding="utf-8")
            )

        self.assertEqual(0, code, errors)
        self.assertEqual(["alpha__one-1"], calls)
        self.assertEqual([], requests)
        record = preflight[0]
        self.assertFalse(record["checked"])
        self.assertIn("OPENROUTER_API_KEY", record["reason"])
        self.assertEqual("openrouter", record["provider"])
        self.assertFalse(arm["balance"][0]["checked"])
        self.assertIn("not checked", errors)

    def test_a_billing_wall_in_the_lunate_arm_starts_no_baseline_instance(self) -> None:
        lunate_calls: list[str] = []
        baseline_calls: list[str] = []

        def lunate(definition, instance_id, model, work_root, remaining):
            lunate_calls.append(instance_id)
            return {
                "instanceId": instance_id,
                "resolved": False,
                "spendUsd": 0.1,
                "failure": "provider billing error: HTTP 402 Payment Required",
                "infraFailure": {
                    "kind": "billing",
                    "status": 402,
                    "message": "HTTP 402 Payment Required",
                    "source": "trajectory",
                },
            }

        def baseline(definition, instance_id, model, work_root, remaining=0.0):
            baseline_calls.append(instance_id)
            return self.row(instance_id)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with StubProvider(200, self.CREDITS) as url:
                config = self.write_run(
                    root,
                    ["alpha__one-1", "beta__two-2", "gamma__three-3"],
                    cap=1.0,
                    balance=self.balance(url),
                )
                code, errors = self.run_with(
                    root, config, lunate, arm="all", baseline_runner=baseline
                )

            summary = json.loads((root / "summary.json").read_text(encoding="utf-8"))
            baseline_written = (root / "run-1.baseline.json").exists()
            baseline_tree = (root / "work" / "run-1" / "baseline").exists()

        self.assertEqual(1, code, errors)
        self.assertEqual(["alpha__one-1"], lunate_calls)
        self.assertEqual([], baseline_calls)
        self.assertFalse(baseline_written)
        self.assertFalse(baseline_tree)
        self.assertEqual("billing", summary["infraFailure"]["kind"])
        self.assertTrue(summary["failed"])
        self.assertIn("not started", errors)

    QUOTA = {
        "usage": {
            "rolling": {"percent": 95.0, "resetsAt": "2026-12-10T09:00:00Z"},
            "weekly": {"percent": 40.0, "resetsAt": "2026-12-15T00:00:00Z"},
            "monthly": {"percent": 10.0, "resetsAt": "2027-01-01T00:00:00Z"},
        }
    }

    def test_the_frontier_definition_reads_a_quota_response_end_to_end(self) -> None:
        calls: list[str] = []

        def runner(definition, instance_id, model, work_root, remaining):
            calls.append(instance_id)
            return self.row(instance_id)

        stub = StubProvider(200, self.QUOTA)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with stub as url:
                config = self.frontier_config(root, url)
                code, errors = self.run_with(
                    root,
                    config,
                    runner,
                    arm="all",
                    credential_variable="OPENCODE_GO_API_KEY",
                )
                requests = list(stub.requests)

            summary = json.loads((root / "summary.json").read_text(encoding="utf-8"))
            markdown = (root / "summary.md").read_text(encoding="utf-8")
            preflight = json.loads(
                (
                    root / "work" / "run-1" / "preflight" / "balance" / "balance.json"
                ).read_text(encoding="utf-8")
            )

        self.assertEqual(0, code, errors)
        # One GET for the provider, before any instance of either arm started.
        self.assertEqual(["/usage"], requests)
        # Both arms run the definition's 27-instance sample.
        self.assertEqual(27, len(set(calls)))
        for record in (preflight[0], summary["balance"][0]):
            self.assertTrue(record["checked"])
            self.assertEqual("opencode-go", record["provider"])
            self.assertEqual("quota", record["kind"])
            self.assertEqual("rolling", record["window"])
            self.assertAlmostEqual(5.0, record["remainingPercent"])
            self.assertEqual("2026-12-10T09:00:00Z", record["resetsAt"])
        # The log line names the window it read and when it resets, not only a percentage.
        self.assertIn("5% of the rolling quota remaining", errors)
        self.assertIn("resets at 2026-12-10T09:00:00Z", errors)
        self.assertIn("against the $7.50 cap", errors)
        self.assertIn("5% of the rolling quota remaining", markdown)
        self.assertIn("resets at 2026-12-10T09:00:00Z", markdown)

    def test_the_committed_frontier_definition_records_the_quota_it_reads(self) -> None:
        # The next frontier run passes the committed definition as it stands, so this reads the
        # endpoint the file names - not one a test wrote - and asserts what the pre-flight records.
        calls: list[str] = []
        requested: list[str] = []

        def runner(definition, instance_id, model, work_root, remaining):
            calls.append(instance_id)
            return self.row(instance_id)

        def fetch(url: str, headers: dict, timeout: float) -> object:
            requested.append(url)
            return self.QUOTA

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with mock.patch.object(swebench_budget, "fetch_json", side_effect=fetch):
                code, errors = self.run_with(
                    root,
                    EVAL / "frontier.json",
                    runner,
                    arm="all",
                    credential_variable="OPENCODE_GO_API_KEY",
                )
            summary = json.loads((root / "summary.json").read_text(encoding="utf-8"))
            markdown = (root / "summary.md").read_text(encoding="utf-8")
            preflight = json.loads(
                (
                    root / "work" / "run-1" / "preflight" / "balance" / "balance.json"
                ).read_text(encoding="utf-8")
            )

        self.assertEqual(0, code, errors)
        # The request went to the endpoint the committed definition names, once, before any arm.
        self.assertEqual(["https://opencode.ai/inference/go/v1/usage"], requested)
        self.assertEqual(27, len(set(calls)))
        for record in (preflight[0], summary["balance"][0]):
            self.assertTrue(record["checked"])
            self.assertEqual("opencode-go", record["provider"])
            self.assertEqual("quota", record["kind"])
            self.assertEqual("rolling", record["window"])
            self.assertAlmostEqual(5.0, record["remainingPercent"])
            self.assertEqual("2026-12-10T09:00:00Z", record["resetsAt"])
        self.assertIn("provider balance for 'opencode-go'", errors)
        self.assertIn("5% of the rolling quota remaining", errors)
        self.assertIn("resets at 2026-12-10T09:00:00Z", errors)
        self.assertIn("against the $7.50 cap", errors)
        self.assertIn("5% of the rolling quota remaining", markdown)
        self.assertIn("resets at 2026-12-10T09:00:00Z", markdown)

    def test_the_frontier_definition_without_its_endpoint_is_recorded_unchecked(self) -> None:
        # The frontier definition keeps its opencode-go arms and loses only its allowance field:
        # the pre-flight then records the provider unchecked with its reason instead of spending.
        calls: list[str] = []

        def runner(definition, instance_id, model, work_root, remaining):
            calls.append(instance_id)
            return self.row(instance_id)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = self.frontier_config(root)
            definition = load_definition(config)
            code, errors = self.run_with(
                root, config, runner, arm="all", credential_variable="OPENCODE_GO_API_KEY"
            )
            summary = json.loads((root / "summary.json").read_text(encoding="utf-8"))
            markdown = (root / "summary.md").read_text(encoding="utf-8")

        self.assertEqual(0, code, errors)
        # Only the endpoint is gone: both arms still name opencode-go, and both run the sample.
        self.assertNotIn("providerBalance", definition)
        self.assertEqual(
            {"opencode-go"},
            {provider_preset(arm_chat_model(arm)) for arm in definition["models"]},
        )
        self.assertEqual(27, len(set(calls)))
        record = summary["balance"][0]
        self.assertEqual("opencode-go", record["provider"])
        self.assertFalse(record["checked"])
        self.assertIn("no providerBalance endpoint for 'opencode-go'", record["reason"])
        self.assertIn("provider balance not checked for 'opencode-go'", errors)
        self.assertIn("no providerBalance endpoint for 'opencode-go'", errors)
        self.assertIn("was not checked", markdown)

    def test_a_provider_without_an_endpoint_is_recorded_unchecked(self) -> None:
        calls: list[str] = []

        def runner(definition, instance_id, model, work_root, remaining=0.0):
            calls.append(instance_id)
            return self.row(instance_id)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = self.write_run(root, ["alpha__one-1"])
            code, errors = self.run_with(
                root, config, runner, arm="all", baseline_runner=runner
            )

            summary = json.loads((root / "summary.json").read_text(encoding="utf-8"))
            markdown = (root / "summary.md").read_text(encoding="utf-8")

        self.assertEqual(0, code, errors)
        self.assertEqual(["alpha__one-1"], calls)
        record = summary["balance"][0]
        self.assertEqual("openrouter", record["provider"])
        self.assertFalse(record["checked"])
        self.assertIn("no providerBalance endpoint", record["reason"])
        self.assertIn("was not checked", markdown)

    def test_a_401_is_recorded_as_authentication(self) -> None:
        run_dir = self.write_instance(
            "gamma__three-3",
            json.dumps(
                {
                    "type": "run_error",
                    "runId": "run_1",
                    "message": "Run failed: HTTP 401 Unauthorized: invalid api key provided",
                }
            ),
        )

        row = swebench_run.read_lunate_row(
            {}, "gamma__three-3", self.model(), run_dir.parents[1], run_dir, 1
        )

        self.assertEqual("auth", row["infraFailure"]["kind"])
        self.assertEqual(401, row["infraFailure"]["status"])
        self.assertIn("provider auth error", row["failure"])

    def test_a_rate_limit_keeps_its_exit_classification(self) -> None:
        run_dir = self.write_instance(
            "alpha__one-1",
            (REPOSITORY / "tests" / "fixtures" / "swebench" / "infra" / "rate-limit-429.jsonl")
            .read_text(encoding="utf-8"),
        )

        row = swebench_run.read_lunate_row(
            {}, "alpha__one-1", self.model(), run_dir.parents[1], run_dir, 1
        )

        self.assertIsNone(row["infraFailure"])
        self.assertEqual("run_error", row["terminalEvent"])
        self.assertEqual("exit 1", row["failure"])

    def test_a_recorded_rate_limit_is_not_a_no_session_failure_in_the_summary(self) -> None:
        run_dir = self.write_instance(
            "alpha__one-1",
            (REPOSITORY / "tests" / "fixtures" / "swebench" / "infra" / "rate-limit-429.jsonl")
            .read_text(encoding="utf-8"),
        )
        row = swebench_run.read_lunate_row(
            {}, "alpha__one-1", self.model(), run_dir.parents[1], run_dir, 1
        )

        arm = summarize_arm("lunate", "budget", self.MODEL, [row])

        self.assertEqual(0, arm["infrastructureFailureCount"])
        self.assertEqual([], arm["infrastructureFailures"])
        self.assertEqual(0, arm["resolved"])
        self.assertEqual(1, arm["unresolved"])

    def test_a_zero_step_row_with_a_recorded_limit_is_not_a_no_session_failure(self) -> None:
        arm = summarize_arm(
            "lunate",
            "budget",
            self.MODEL,
            [
                {
                    "instanceId": "alpha__one-1",
                    "resolved": False,
                    "spendUsd": 1.0,
                    "steps": 0,
                    "seconds": 1.0,
                    "limit": {"kind": "cost", "maxCostUsd": 1.0, "spendUsd": 1.0},
                    "failure": "cost limit (1.0 of 1.0)",
                }
            ],
        )

        self.assertEqual(0, arm["infrastructureFailureCount"])
        self.assertEqual([], arm["infrastructureFailures"])
        self.assertEqual(0, arm["resolved"])
        self.assertEqual(1, arm["unresolved"])

    def test_a_zero_step_instance_with_no_session_is_infrastructure(self) -> None:
        run_dir = self.write_instance("alpha__one-1", "")

        row = swebench_run.read_lunate_row(
            {}, "alpha__one-1", self.model(), run_dir.parents[1], run_dir, 2
        )

        self.assertEqual("no_session", row["infraFailure"]["kind"])
        self.assertIn("no session", row["failure"])
        self.assertFalse(row["resolved"])

    def test_a_no_session_instance_reaches_the_summary_as_infrastructure(self) -> None:
        run_dir = self.write_instance("alpha__one-1", "")
        (run_dir / "official-results.json").write_text(
            json.dumps(
                {
                    "resolved_instances": 1,
                    "unresolved_instances": 0,
                    "dataset_instances": 1,
                    "resolved_ids": ["alpha__one-1"],
                }
            ),
            encoding="utf-8",
        )

        row = swebench_run.read_lunate_row(
            {}, "alpha__one-1", self.model(), run_dir.parents[1], run_dir, 2
        )
        arm = summarize_arm("lunate", "budget", self.MODEL, [row])

        self.assertEqual("no_session", row["infraFailure"]["kind"])
        self.assertTrue(row["resolved"])
        self.assertEqual(0, arm["resolved"])
        self.assertEqual(0, arm["unresolved"])
        self.assertEqual(1, arm["infrastructureFailureCount"])
        self.assertEqual(
            ["alpha__one-1"],
            [item["instanceId"] for item in arm["infrastructureFailures"]],
        )
        self.assertEqual(1, arm["attempted"])

    def test_a_started_session_without_a_model_call_is_not_no_session(self) -> None:
        run_dir = self.write_instance(
            "alpha__one-1", json.dumps({"type": "run_started", "runId": "run_1"}) + "\n"
        )

        row = swebench_run.read_lunate_row(
            {}, "alpha__one-1", self.model(), run_dir.parents[1], run_dir, 2
        )
        arm = summarize_arm("lunate", "budget", self.MODEL, [row])

        self.assertIsNone(row["infraFailure"])
        self.assertTrue(row["runStarted"])
        self.assertEqual(0, arm["infrastructureFailureCount"])
        self.assertEqual([], arm["infrastructureFailures"])
        self.assertEqual(1, arm["unresolved"])

    def test_a_zero_step_row_with_a_started_run_is_not_no_session_in_the_summary(self) -> None:
        arm = summarize_arm(
            "lunate",
            "budget",
            self.MODEL,
            [
                {
                    "instanceId": "alpha__one-1",
                    "resolved": False,
                    "spendUsd": 0.1,
                    "steps": 0,
                    "seconds": 1.0,
                    "runStarted": True,
                    "failure": "exit 2",
                }
            ],
        )

        self.assertEqual(0, arm["infrastructureFailureCount"])
        self.assertEqual([], arm["infrastructureFailures"])
        self.assertEqual(0, arm["resolved"])
        self.assertEqual(1, arm["unresolved"])

    def test_an_infrastructure_row_stops_the_arm_after_the_instance_in_flight(self) -> None:
        calls: list[str] = []

        def runner(definition, instance_id, model, work_root, remaining):
            calls.append(instance_id)
            return {
                "instanceId": instance_id,
                "resolved": False,
                "spendUsd": 0.0,
                "failure": "provider billing error: HTTP 402 Payment Required",
                "infraFailure": {
                    "kind": "billing",
                    "status": 402,
                    "message": "HTTP 402 Payment Required",
                    "source": "trajectory",
                },
            }

        definition = {
            "_run_id": "run-1",
            "_started_at": "2026-12-10T00:00:00Z",
            "dataset": "SWE-bench/SWE-bench_Verified",
            "split": "test",
            "limits": {"maxCostUsd": 10, "maxTimeSeconds": 60},
            "models": [{"tier": "budget", "id": self.MODEL, "credential": "KEY"}],
            "_keep_images": True,
            "_resume": False,
            "_balance": [
                {
                    "provider": "openrouter",
                    "checked": True,
                    "remainingUsd": 0.4,
                    "remainingPercent": None,
                    "resetsAt": None,
                }
            ],
        }
        with tempfile.TemporaryDirectory() as directory:
            with mock.patch.object(swebench_run, "run_lunate_instance", side_effect=runner):
                arm = swebench_run.run_arm(
                    definition,
                    ["alpha__one-1", "beta__two-2", "gamma__three-3"],
                    "lunate",
                    Path(directory),
                )

        self.assertEqual(["alpha__one-1"], calls)
        self.assertEqual(1, arm["arms"][0]["attempted"])
        self.assertEqual(3, arm["arms"][0]["sampleSize"])
        self.assertTrue(arm["failed"])
        self.assertEqual("billing", arm["infraFailure"]["kind"])
        self.assertEqual("alpha__one-1", arm["infraFailure"]["instanceId"])
        self.assertAlmostEqual(0.4, arm["infraFailure"]["remaining"])

    def test_the_report_prints_the_infrastructure_failure(self) -> None:
        summary = {
            "runId": "run-1",
            "dataset": "SWE-bench/SWE-bench_Verified",
            "split": "test",
            "total": 3,
            "maxCostUsd": 3.0,
            "totalSpendUsd": 0.1,
            "capReached": False,
            "failed": True,
            "shortArms": ["framed"],
            "infraFailure": {
                "kind": "billing",
                "status": 402,
                "message": "HTTP 402 Payment Required: credits exhausted",
                "remaining": 2.46,
                "provider": "openrouter",
                "arm": "framed",
                "instanceId": "alpha__one-1",
            },
            "arms": [
                {
                    "arm": "lunate",
                    "armId": "framed",
                    "tier": "budget",
                    "model": self.MODEL,
                    "resolved": 0,
                    "total": 1,
                    "spendUsd": 0.1,
                    "failures": [],
                    "failed": True,
                    "shortfall": "1 of 3 instances",
                }
            ],
        }

        markdown = render_markdown(summary)

        self.assertIn("infrastructure failure", markdown)
        self.assertIn("billing", markdown)
        self.assertIn("HTTP 402", markdown)
        self.assertIn("$2.46", markdown)
        self.assertIn("framed", markdown)

    def test_the_pinned_definition_names_the_card_endpoints(self) -> None:
        definition = load_definition(EVAL / "run.json")
        balance = definition["providerBalance"]

        self.assertEqual("https://openrouter.ai/api/v1/credits", balance["openrouter"]["url"])
        self.assertEqual("credits", balance["openrouter"]["kind"])
        self.assertEqual(
            "https://opencode.ai/inference/go/v1/usage", balance["opencode-go"]["url"]
        )
        self.assertEqual("quota", balance["opencode-go"]["kind"])

    def test_a_balance_entry_without_a_kind_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = self.write_run(
                root,
                ["alpha__one-1"],
                balance={"openrouter": {"url": "https://example.invalid/credits"}},
            )

            with self.assertRaises(ValueError):
                load_definition(config)

    def model(self) -> dict:
        return {"tier": "budget", "id": self.MODEL, "credential": "OPENROUTER_API_KEY"}

    def write_instance(self, instance_id: str, trajectory: str) -> Path:
        """A run directory the adapter would have left, under a temporary run tree."""
        root = Path(tempfile.mkdtemp(prefix="lunate-swebench-row-"))
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        run_dir = root / "lunate" / f"budget-{instance_id}"
        (run_dir / instance_id).mkdir(parents=True, exist_ok=True)
        (run_dir / instance_id / "trajectory.jsonl").write_text(trajectory, encoding="utf-8")
        (run_dir / "run.json").write_text(
            json.dumps(
                {
                    "instances": [
                        {"instanceId": instance_id, "exitCode": 1, "hasPatch": False}
                    ]
                }
            ),
            encoding="utf-8",
        )
        return run_dir


class SwebenchRunSignalKilledTests(unittest.TestCase):
    """An arm killed mid-run by a signal is infrastructure, not an unresolved arm result (#1242)."""

    MODEL = "opencode-go/deepseek-v4.1-flash"
    TRAJECTORY = (
        REPOSITORY / "tests" / "fixtures" / "swebench" / "infra" / "killed-mid-run.jsonl"
    ).read_text(encoding="utf-8")

    def model(self, arm: str | None = None) -> dict:
        model = {"tier": "budget", "id": self.MODEL, "credential": "OPENCODE_GO_API_KEY"}
        if arm is not None:
            model["arm"] = arm
        return model

    def write_instance(
        self,
        instance_id: str,
        *,
        exit_code: int = 137,
        trajectory: str | None = None,
        exit_file: str | None = None,
        has_exit_flag: bool | None = None,
        has_patch: bool = False,
    ) -> Path:
        root = Path(tempfile.mkdtemp(prefix="lunate-swebench-killed-"))
        self.addCleanup(shutil.rmtree, root, ignore_errors=True)
        run_dir = root / "lunate" / f"budget-{instance_id}"
        (run_dir / instance_id).mkdir(parents=True, exist_ok=True)
        (run_dir / instance_id / "trajectory.jsonl").write_text(
            self.TRAJECTORY if trajectory is None else trajectory, encoding="utf-8"
        )
        instance = {
            "instanceId": instance_id,
            "exitCode": exit_code,
            "hasPatch": has_patch,
        }
        if has_exit_flag is not None:
            instance["hasExitCodeFile"] = has_exit_flag
        (run_dir / "run.json").write_text(
            json.dumps({"instances": [instance]}), encoding="utf-8"
        )
        if exit_file is not None:
            (run_dir / instance_id / "exit-code").write_text(exit_file, encoding="utf-8")
        return run_dir

    def row(self, instance_id: str, resolved: bool, failure: str | None) -> dict:
        return {
            "instanceId": instance_id,
            "resolved": resolved,
            "spendUsd": 0.1,
            "steps": 4,
            "seconds": 10.0,
            "failure": failure,
        }

    def test_framed_minimal_and_off_fresh_signal_kills_are_counted_apart_from_unresolved(self) -> None:
        arms: list[dict] = []
        killed_ids: dict[str, str] = {}
        for arm_name, killed_id in (
            ("framed-minimal", "framed__one-1"),
            ("off-fresh", "off__two-2"),
        ):
            killed_ids[arm_name] = killed_id
            run_dir = self.write_instance(killed_id)
            killed_row = swebench_run.read_lunate_row(
                {}, killed_id, self.model(arm_name), run_dir.parents[1], run_dir, 137
            )
            self.assertEqual("killed", killed_row["infraFailure"]["kind"])
            self.assertEqual("SIGKILL", killed_row["infraFailure"]["signal"])
            self.assertEqual(9, killed_row["infraFailure"]["signalNumber"])
            self.assertIn("SIGKILL", killed_row["infraFailure"]["message"])
            self.assertIn("SIGKILL", killed_row["failure"])
            self.assertNotEqual("exit 137", killed_row["failure"])
            self.assertFalse(killed_row["hasExitCodeFile"])

            rows = [
                self.row(f"resolved-{arm_name}", True, None),
                self.row(f"unresolved-{arm_name}", False, "unresolved"),
                killed_row,
            ]
            arm = summarize_arm("lunate", "budget", self.MODEL, rows)
            arm["armId"] = arm_name
            arm["tool"] = "lunate"
            self.assertEqual(1, arm["resolved"])
            self.assertEqual(1, arm["unresolved"])
            self.assertEqual(1, arm["infrastructureFailureCount"])
            self.assertEqual(3, arm["attempted"])
            self.assertEqual(
                [killed_id], [item["instanceId"] for item in arm["infrastructureFailures"]]
            )
            failure = arm["infrastructureFailures"][0]
            self.assertEqual("killed", failure["kind"])
            self.assertEqual("SIGKILL", failure["signal"])
            arms.append(arm)

        markdown = render_markdown(
            {
                "runId": "smoke-m1-base",
                "dataset": "SWE-bench/SWE-bench_Verified",
                "split": "test",
                "total": 6,
                "maxCostUsd": 3.0,
                "totalSpendUsd": 0.6,
                "capReached": False,
                "failed": True,
                "arms": arms,
            }
        )
        for arm_name, killed_id in killed_ids.items():
            self.assertIn(arm_name, markdown)
            self.assertIn(killed_id, markdown)
        self.assertIn("killed SIGKILL", markdown)
        self.assertIn("The run is incomplete", markdown)

    def test_an_exit_code_file_is_not_signal_killed_even_when_failing(self) -> None:
        for exit_code in (1, 137):
            with self.subTest(exit_code=exit_code):
                run_dir = self.write_instance(
                    "alpha__one-1",
                    exit_code=exit_code,
                    exit_file=f"{exit_code}\n",
                )
                row = swebench_run.read_lunate_row(
                    {}, "alpha__one-1", self.model(), run_dir.parents[1], run_dir, exit_code
                )
                arm = summarize_arm("lunate", "budget", self.MODEL, [row])

                self.assertTrue(row["hasExitCodeFile"])
                self.assertEqual(exit_code, row["exitCode"])
                self.assertIsNone(row["infraFailure"])
                self.assertEqual(0, arm["infrastructureFailureCount"])
                self.assertEqual(0, arm["resolved"])
                self.assertEqual(1, arm["unresolved"])

    def test_a_signal_exit_with_a_patch_is_not_signal_killed(self) -> None:
        run_dir = self.write_instance("alpha__one-1", exit_code=137, has_patch=True)

        row = swebench_run.read_lunate_row(
            {}, "alpha__one-1", self.model(), run_dir.parents[1], run_dir, 137
        )
        arm = summarize_arm("lunate", "budget", self.MODEL, [row])

        self.assertTrue(row["hasPatch"])
        self.assertIsNone(row["infraFailure"])
        self.assertEqual(0, arm["infrastructureFailureCount"])
        self.assertEqual(0, arm["resolved"])
        self.assertEqual(1, arm["unresolved"])

    def test_a_recorded_terminal_event_is_not_signal_killed(self) -> None:
        run_dir = self.write_instance(
            "alpha__one-1",
            exit_code=137,
            trajectory=json.dumps({"type": "run_finished", "stopReason": "stop"}) + "\n",
        )
        row = swebench_run.read_lunate_row(
            {}, "alpha__one-1", self.model(), run_dir.parents[1], run_dir, 137
        )
        summary_row = {
            "instanceId": "beta__two-2",
            "exitCode": 137,
            "hasExitCodeFile": False,
            "hasPatch": False,
            "steps": 3,
            "terminalEvent": "run_finished",
            "failure": "exit 137",
        }

        arm = summarize_arm("lunate", "budget", self.MODEL, [row, summary_row])

        self.assertEqual("run_finished", row["terminalEvent"])
        self.assertIsNone(row["infraFailure"])
        self.assertEqual("exit 137", row["failure"])
        self.assertIsNone(row_infrastructure_failure(summary_row))
        self.assertEqual(0, arm["infrastructureFailureCount"])
        self.assertEqual(0, arm["resolved"])
        self.assertEqual(2, arm["unresolved"])

    def test_the_zero_step_no_session_rule_still_holds_beside_a_signal_kill(self) -> None:
        zero_dir = self.write_instance("zero__one-1", exit_code=2, trajectory="")
        zero_row = swebench_run.read_lunate_row(
            {}, "zero__one-1", self.model(), zero_dir.parents[1], zero_dir, 2
        )
        killed_dir = self.write_instance("killed__two-2", exit_code=137)
        killed_row = swebench_run.read_lunate_row(
            {}, "killed__two-2", self.model(), killed_dir.parents[1], killed_dir, 137
        )

        arm = summarize_arm("lunate", "budget", self.MODEL, [zero_row, killed_row])

        self.assertEqual("no_session", zero_row["infraFailure"]["kind"])
        self.assertEqual("killed", killed_row["infraFailure"]["kind"])
        self.assertEqual("SIGKILL", killed_row["infraFailure"]["signal"])
        self.assertEqual(0, arm["resolved"])
        self.assertEqual(0, arm["unresolved"])
        self.assertEqual(2, arm["infrastructureFailureCount"])
        self.assertEqual(
            {"zero__one-1": "no_session", "killed__two-2": "killed"},
            {item["instanceId"]: item["kind"] for item in arm["infrastructureFailures"]},
        )


class SwebenchRunPricePreflightTests(unittest.TestCase):
    """A model with no price refuses the run before an instance spends (#1132)."""

    def write_run(self, root: Path, models: list[dict], baseline: dict | None = None) -> Path:
        (root / "instances.txt").write_text("alpha__one-1\n", encoding="utf-8")
        definition = {
            "dataset": "SWE-bench/SWE-bench_Verified",
            "split": "test",
            "instancesFile": "instances.txt",
            "limits": {"maxCostUsd": 7.5, "maxTimeSeconds": 60},
            "instanceTimeoutSeconds": 60,
            "models": models,
        }
        if baseline is not None:
            definition["baseline"] = baseline
        config = root / "run.json"
        config.write_text(json.dumps(definition), encoding="utf-8")
        return config

    def row(self, instance_id: str) -> dict:
        return {
            "instanceId": instance_id,
            "resolved": False,
            "spendUsd": 0.1,
            "steps": 1,
            "seconds": 1.0,
            "failure": None,
        }

    def run_with(self, root: Path, config: Path, arm: str = "lunate") -> tuple[int, str, list[str]]:
        calls: list[str] = []
        arguments = [
            "--config",
            str(config),
            "--work-dir",
            str(root / "work"),
            "--summary-dir",
            str(root),
            "--run-id",
            "run-1",
            "--arm",
            arm,
            "--lunate-bin",
            str(root / "lunate"),
            "--mini-extra",
            "mini-extra",
            "--keep-images",
        ]

        def runner(definition, instance_id, model, work_root, remaining):
            calls.append(instance_id)
            return self.row(instance_id)

        output = io.StringIO()
        with contextlib.ExitStack() as stack:
            stack.enter_context(
                mock.patch.object(swebench_run, "run_lunate_instance", side_effect=runner)
            )
            stack.enter_context(
                mock.patch.object(swebench_run, "run_baseline_instance", side_effect=runner)
            )
            stack.enter_context(mock.patch.object(swebench_run, "preflight_collector"))
            stack.enter_context(mock.patch.object(swebench_run, "preflight_containers"))
            stack.enter_context(contextlib.redirect_stderr(output))
            code = swebench_run.main(arguments)
        return code, output.getvalue(), calls

    def pricing_record(self, root: Path) -> Path:
        return root / "work" / "run-1" / "preflight" / "pricing" / "pricing.json"

    def test_a_lunate_model_with_no_price_refuses_the_run_and_names_it(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = self.write_run(
                root,
                [{"tier": "budget", "id": "opencode-go/unpriced-frontier", "credential": "KEY"}],
            )

            code, errors, calls = self.run_with(root, config)

            self.assertEqual(1, code)
            self.assertIn("opencode-go/unpriced-frontier", errors)
            self.assertIn("arm 'budget'", errors)
            self.assertIn("'pricing' entry", errors)
            self.assertEqual([], calls)
            self.assertFalse(self.pricing_record(root).exists())
            self.assertFalse((root / "run-1.lunate.json").exists())
            self.assertFalse((root / "summary.json").exists())

    def test_a_decision_arms_main_price_starts_the_run_and_names_its_rate(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = self.write_run(
                root,
                [
                    {
                        "tier": "decision",
                        "main": {
                            "id": "opencode-go/unpriced-frontier",
                            "credential": "KEY",
                            "pricing": {"input": 6, "output": 9},
                        },
                        "decision": {
                            "id": "opencode-go/deepseek-v4.1-flash",
                            "credential": "KEY",
                        },
                        "decisionLayer": "on",
                        "note": "advises on routing and stops",
                    }
                ],
            )

            code, errors, calls = self.run_with(root, config)

            # The chat model a decision arm names under `main` is priced by `main.pricing`, so the
            # run starts rather than refusing a model the catalog does not carry.
            self.assertEqual(0, code, errors)
            self.assertEqual(["alpha__one-1"], calls)
            record = json.loads(self.pricing_record(root).read_text(encoding="utf-8"))
            chat = next(item for item in record["models"] if item["role"] == "chat")
            self.assertEqual("opencode-go/unpriced-frontier", chat["model"])
            self.assertEqual("definition", chat["pricedBy"])
            self.assertEqual({"input": 6.0, "output": 9.0}, chat["pricing"])

    def test_a_baseline_alias_with_no_registry_price_refuses_the_run_and_names_it(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = self.write_run(
                root,
                [
                    {
                        "tier": "budget",
                        "id": "opencode-go/deepseek-v4.1-flash",
                        "credential": "KEY",
                    },
                    {
                        "arm": "baseline",
                        "tool": "mini-swe-agent",
                        "tier": "budget",
                        "id": "opencode-go/deepseek-v4.1-flash",
                        "credential": "KEY",
                    },
                ],
                baseline={
                    "models": {
                        "opencode-go/deepseek-v4.1-flash": "opencode_go/anthropic/claude-opus-5.5"
                    }
                },
            )

            code, errors, calls = self.run_with(root, config, arm="baseline")

            self.assertEqual(1, code)
            self.assertIn("arm 'baseline'", errors)
            self.assertIn("opencode_go/anthropic/claude-opus-5.5", errors)
            self.assertEqual([], calls)
            self.assertFalse((root / "run-1.baseline.json").exists())

    def test_a_lunate_pass_refuses_an_unpriced_baseline_model(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = self.write_run(
                root,
                [
                    {
                        "tier": "budget",
                        "id": "opencode-go/deepseek-v4.1-flash",
                        "credential": "KEY",
                    },
                    {
                        "arm": "baseline",
                        "tool": "mini-swe-agent",
                        "tier": "budget",
                        "id": "opencode-go/deepseek-v4.1-flash",
                        "credential": "KEY",
                    },
                ],
            )

            code, errors, calls = self.run_with(root, config, arm="lunate")

            # The baseline arm this pass does not run is still an arm the definition says the
            # run cannot price, so the Lunate pass refuses it too (#1132).
            self.assertEqual(1, code)
            self.assertIn("arm 'baseline'", errors)
            self.assertIn("'opencode-go/deepseek-v4.1-flash'", errors)
            self.assertEqual([], calls)
            self.assertFalse(self.pricing_record(root).exists())
            self.assertFalse((root / "run-1.lunate.json").exists())
            self.assertFalse((root / "summary.json").exists())

    def test_a_baseline_pass_refuses_an_unpriced_lunate_model(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = self.write_run(
                root,
                [
                    {
                        "tier": "budget",
                        "id": "opencode-go/unpriced-frontier",
                        "credential": "KEY",
                    },
                    {
                        "arm": "baseline",
                        "tool": "mini-swe-agent",
                        "tier": "budget",
                        "id": "opencode-go/unpriced-frontier",
                        "credential": "KEY",
                    },
                ],
                baseline={
                    "models": {
                        "opencode-go/unpriced-frontier": "opencode_go/deepseek-v4.1-flash"
                    }
                },
            )

            code, errors, calls = self.run_with(root, config, arm="baseline")

            self.assertEqual(1, code)
            self.assertIn("arm 'budget'", errors)
            self.assertIn("opencode-go/unpriced-frontier", errors)
            self.assertEqual([], calls)
            self.assertFalse(self.pricing_record(root).exists())
            self.assertFalse((root / "run-1.baseline.json").exists())
            self.assertFalse((root / "summary.json").exists())

    def test_the_pricing_record_is_written_before_the_sample(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = self.write_run(
                root,
                [
                    {
                        "tier": "budget",
                        "id": "opencode-go/deepseek-v4.1-flash",
                        "credential": "KEY",
                    }
                ],
            )

            code, errors, calls = self.run_with(root, config)

            self.assertEqual(0, code, errors)
            self.assertEqual(["alpha__one-1"], calls)
            record = json.loads(self.pricing_record(root).read_text(encoding="utf-8"))
            entry = record["models"][0]
            self.assertEqual("budget", entry["arm"])
            self.assertEqual("opencode-go/deepseek-v4.1-flash", entry["model"])
            self.assertEqual("catalog", entry["pricedBy"])
            self.assertAlmostEqual(0.15, entry["pricing"]["input"])

    def test_an_embeddings_model_with_no_price_refuses_the_run_and_names_it(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = self.write_run(
                root,
                [
                    {
                        "tier": "budget",
                        "id": "opencode-go/deepseek-v4.1-flash",
                        "credential": "KEY",
                        "semanticSearch": "on",
                        "embeddings": {
                            "id": "openrouter/openai/unpriced-embed",
                            "credential": "EMBED",
                        },
                    }
                ],
            )

            code, errors, calls = self.run_with(root, config)

            self.assertEqual(1, code)
            self.assertIn("arm 'budget'", errors)
            self.assertIn("openrouter/openai/unpriced-embed", errors)
            self.assertEqual([], calls)
            self.assertFalse(self.pricing_record(root).exists())
            self.assertFalse((root / "run-1.lunate.json").exists())
            self.assertFalse((root / "summary.json").exists())

    def test_a_merge_pass_resolves_no_price(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = self.write_run(
                root,
                [{"tier": "budget", "id": "opencode-go/unpriced-frontier", "credential": "KEY"}],
            )
            (root / "run-1.lunate.json").write_text(
                json.dumps(
                    {
                        "runId": "run-1",
                        "dataset": "SWE-bench/SWE-bench_Verified",
                        "split": "test",
                        "subset": ["alpha__one-1"],
                        "total": 1,
                        "maxCostUsd": 7.5,
                        "totalSpendUsd": 0.1,
                        "capReached": False,
                        "startedAt": "2026-12-09T00:00:00Z",
                        "finishedAt": "2026-12-09T00:10:00Z",
                        "arms": [],
                    }
                ),
                encoding="utf-8",
            )

            code, errors, _ = self.run_with(root, config, arm="merge")

            self.assertEqual(0, code, errors)
            self.assertFalse(self.pricing_record(root).exists())


class SwebenchPrintOverlayDefinitionTests(unittest.TestCase):
    """The print overlay's definition is the paired gate ADR-0048 needs, committed as data."""

    def definition(self) -> dict:
        return load_definition(EVAL / "print-overlay.json")

    def test_every_model_runs_a_paired_on_and_off_arm_on_one_cost_cap(self) -> None:
        definition = self.definition()
        arms = definition["models"]
        pairs: dict[str, dict[bool, dict]] = {}
        for arm in arms:
            pairs.setdefault(arm_chat_model(arm), {})[arm_print_overlay(arm)] = arm

        # The gate is paired per model: the same instances, the same model, one cost cap, and the
        # overlay the only difference.
        self.assertEqual(
            {"opencode-go/deepseek-v4.1-flash", "opencode-go/gpt-6-luna"}, set(pairs)
        )
        for model, pair in pairs.items():
            with self.subTest(model=model):
                self.assertEqual({False, True}, set(pair))
                self.assertEqual(definition["limits"]["maxCostUsd"], 7.5)
                self.assertNotIn("framing", pair[True])
                self.assertNotIn("tools", pair[True])
                self.assertEqual(
                    {k: v for k, v in pair[False].items() if k not in {"arm", "note"}},
                    {
                        k: v
                        for k, v in pair[True].items()
                        if k not in {"arm", "note", "printOverlay"}
                    },
                )

    def test_it_runs_the_reference_lines_instances_and_records_its_allowance(self) -> None:
        definition = self.definition()
        reference = load_definition(EVAL / "frontier.json")

        self.assertEqual(
            str(EVAL / "runs" / "1044-frontier-luna" / "instances.txt"),
            str((Path(definition["_config_dir"]) / definition["instancesFile"]).resolve()),
        )
        self.assertEqual(reference["instancesFile"], definition["instancesFile"])
        providers = {provider_preset(arm_chat_model(arm)) for arm in definition["models"]}
        self.assertLessEqual(providers, set(definition["providerBalance"]))

    def test_it_names_the_1044_reference_line_beside_the_unframed_arms(self) -> None:
        reference = self.definition()["reference"]

        # The card measures the overlay against the unframed arm and names `1044-frontier-framed`
        # as the reference line, so the definition records both rather than leaving a reader to
        # read the two arms as the whole comparison.
        self.assertEqual("1044-frontier-framed", reference["name"])
        self.assertEqual(16, reference["resolved"])
        self.assertEqual(24, reference["attempted"])
        self.assertEqual(479, reference["steps"])
        self.assertEqual(
            {"explore": 271, "edit": 53, "verify": 45, "after-fix": 110},
            reference["phases"],
        )

    def test_a_reference_line_with_an_unknown_phase_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "run.json"
            path.write_text(
                json.dumps(
                    {
                        **json.loads((EVAL / "print-overlay.json").read_text(encoding="utf-8")),
                        "reference": {
                            "name": "line",
                            "resolved": 1,
                            "attempted": 1,
                            "steps": 4,
                            "phases": {"thinking": 4},
                        },
                    }
                ),
                encoding="utf-8",
            )

            with self.assertRaisesRegex(ValueError, "thinking"):
                load_definition(path)


if __name__ == "__main__":
    unittest.main()
