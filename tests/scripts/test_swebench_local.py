"""The local-model arm: committed config, zero price, prepared home and endpoint preflight."""

import contextlib
import http.server
import io
import json
import os
import socket
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

REPOSITORY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPOSITORY / "scripts" / "eval"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from swebench_pricing import lunate_price, missing_price_error, price_records  # noqa: E402
from swebench_run_support import (  # noqa: E402
    arm_api_family,
    arm_base_url,
    arm_chat_model,
    arm_context_window,
    arm_credentials,
    arm_id,
    arm_tool,
    is_local_arm,
    load_definition,
    load_subset,
    local_home_files,
    render_markdown,
    summarize_arm,
)
from swebench_support import (  # noqa: E402
    PROVIDER_ENV,
    forwarded_environment,
    home_credentials,
    home_needs_no_credential,
)
import swebench_run  # noqa: E402

EVAL = REPOSITORY / "eval" / "swebench"
LOCAL = EVAL / "local.json"


class LocalEndpointStub:
    """A local HTTP endpoint that answers every GET with one status."""

    def __init__(self, status: int = 200):
        self.status = status
        stub = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                self.send_response(stub.status)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, *arguments: object) -> None:
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self) -> str:
        self.thread.start()
        return f"http://127.0.0.1:{self.server.server_address[1]}/api/v1"

    def __exit__(self, *exception: object) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(5)


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class SwebenchLocalConfigTests(unittest.TestCase):
    def test_the_local_config_parses_with_an_openai_family_and_no_credential(self) -> None:
        definition = load_definition(LOCAL)
        arms = definition["models"]

        self.assertEqual(1, len(arms))
        arm = arms[0]
        self.assertEqual("lunate", arm_tool(arm))
        self.assertTrue(is_local_arm(arm))
        self.assertTrue(arm_base_url(arm).startswith(("http://", "https://")))
        self.assertEqual("openai-chat", arm_api_family(arm))
        self.assertGreater(arm_context_window(arm), 0)
        self.assertNotIn("credential", arm)
        self.assertEqual("off", arm.get("semanticSearch"))
        self.assertEqual([], arm_credentials(arm))
        self.assertEqual(
            100, len(load_subset(LOCAL.parent / definition["instancesFile"]))
        )

    def test_the_local_model_id_is_recorded_in_the_registry_at_zero(self) -> None:
        definition = load_definition(LOCAL)
        arm = definition["models"][0]
        registry = json.loads((EVAL / "litellm-models.json").read_text(encoding="utf-8"))
        entry = registry[arm_chat_model(arm)]

        for lane in (
            "input_cost_per_token",
            "output_cost_per_token",
            "cache_read_input_token_cost",
            "cache_creation_input_token_cost",
        ):
            self.assertEqual(0, entry[lane])

        records = price_records(definition)
        record = next(item for item in records if item["role"] == "chat")
        self.assertEqual("registry", record["pricedBy"])
        self.assertEqual(
            {"input": 0.0, "output": 0.0, "cacheRead": 0.0, "cacheWrite": 0.0},
            record["pricing"],
        )
        self.assertIsNone(missing_price_error(records))
        self.assertEqual(record["pricing"], lunate_price(arm, definition))

    def test_the_local_home_binds_endpoint_family_window_and_zero_price_without_a_key(self) -> None:
        arm = load_definition(LOCAL)["models"][0]

        home = local_home_files(arm)

        self.assertEqual({"schemaVersion": 2}, home["settings.json"])
        self.assertEqual(2, home["models.json"]["schemaVersion"])
        entry = home["models.json"]["models"][0]
        self.assertEqual(arm_chat_model(arm), entry["id"])
        self.assertEqual(arm_base_url(arm), entry["endpoint"])
        self.assertEqual("openai-chat", entry["apiFamily"])
        self.assertEqual(arm_context_window(arm), entry["contextWindow"])
        self.assertTrue(entry["supportsTools"])
        self.assertEqual(
            {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0}, entry["pricing"]
        )
        text = json.dumps(home)
        self.assertNotIn("credential", text)
        self.assertNotIn("api_key", text)
        self.assertIn("endpoint", text)

    def test_a_malformed_local_arm_is_refused_by_field(self) -> None:
        definition = load_definition(LOCAL)
        base = definition["models"][0]
        cases = {
            "baseUrl": {key: value for key, value in base.items() if key != "baseUrl"},
            "apiFamily": {**base, "apiFamily": "not-a-family"},
            "contextWindow": {**base, "contextWindow": 0},
            "credential": {**base, "credential": "SOME_KEY"},
        }
        for field, arm in cases.items():
            with self.subTest(field=field), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "run.json"
                path.write_text(json.dumps({**definition, "models": [arm]}), encoding="utf-8")
                with self.assertRaises(ValueError) as raised:
                    load_definition(path)
                self.assertIn(arm_id(arm), str(raised.exception))
                if field == "credential":
                    self.assertIn("credential", str(raised.exception))
                else:
                    self.assertIn(field, str(raised.exception))


class SwebenchLocalReportTests(unittest.TestCase):
    def test_a_local_run_prices_at_zero_while_reporting_tokens_and_steps(self) -> None:
        definition = load_definition(LOCAL)
        arm = definition["models"][0]
        instance = "alpha__one-1"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run_dir = root / "lunate" / "local-alpha__one-1"
            instance_dir = run_dir / instance
            instance_dir.mkdir(parents=True)
            trajectory = instance_dir / "trajectory.jsonl"
            records = [
                {"type": "run_started", "runId": "run_1"},
                {"type": "tool_call_start", "callId": "c1", "toolName": "bash"},
                {
                    "type": "usage_updated",
                    "modelId": "openai/qwen4",
                    "usage": {"inputTokenCount": 1000, "outputTokenCount": 100},
                },
                {
                    "type": "usage_updated",
                    "modelId": "openai/qwen4",
                    "usage": {"inputTokenCount": 1000, "outputTokenCount": 100},
                },
            ]
            trajectory.write_text(
                "\n".join(json.dumps(record) for record in records) + "\n",
                encoding="utf-8",
            )
            (run_dir / "run.json").write_text(
                json.dumps(
                    {
                        "instances": [
                            {
                                "instanceId": instance,
                                "exitCode": 0,
                                "hasPatch": True,
                                "startedAt": "2026-12-25T00:00:00Z",
                                "finishedAt": "2026-12-25T00:00:10Z",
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
                        "resolved_ids": [instance],
                    }
                ),
                encoding="utf-8",
            )

            row = swebench_run.read_lunate_row(
                definition, instance, arm, root, run_dir, returncode=0
            )
            summary_arm = summarize_arm("lunate", "local", arm_chat_model(arm), [row])
            markdown = render_markdown(
                {
                    "runId": "run-local",
                    "dataset": definition["dataset"],
                    "split": definition["split"],
                    "total": 1,
                    "maxCostUsd": definition["limits"]["maxCostUsd"],
                    "totalSpendUsd": summary_arm["spendUsd"],
                    "pricedSpendUsd": summary_arm["pricedSpendUsd"],
                    "capReached": False,
                    "arms": [summary_arm],
                }
            )

        self.assertEqual(0.0, row["spendUsd"])
        self.assertEqual(2, row["steps"])
        self.assertEqual(2000, row["inputTokens"])
        self.assertEqual(200, row["outputTokens"])
        self.assertEqual(0.0, summary_arm["spendUsd"])
        self.assertEqual(2, summary_arm["steps"])
        self.assertEqual(2000, summary_arm["inputTokens"])
        self.assertEqual(200, summary_arm["outputTokens"])
        self.assertIn("$0.0000", markdown)
        self.assertIn("2,000 / 200", markdown)
        self.assertNotIn("unpriced", markdown)


    def test_the_orchestrator_writes_a_zero_spend_summary_for_a_local_run(self) -> None:
        definition = load_definition(LOCAL)
        definition["models"][0]["baseUrl"] = "http://placeholder"
        with LocalEndpointStub(404) as url, tempfile.TemporaryDirectory() as directory:
            definition["models"][0]["baseUrl"] = url
            root = Path(directory)
            (root / "instances.txt").write_text("alpha__one-1\n", encoding="utf-8")
            config = root / "run.json"
            config.write_text(json.dumps(definition), encoding="utf-8")
            adapter = root / "fake_adapter.py"
            adapter.write_text(
                "import json, sys\n"
                "from pathlib import Path\n"
                "args = sys.argv[1:]\n"
                "def value(flag): return args[args.index(flag) + 1]\n"
                "instance = value('--instance')\n"
                "run_dir = Path(value('--output-dir')) / value('--run-id')\n"
                "(run_dir / instance).mkdir(parents=True, exist_ok=True)\n"
                "records = [\n"
                "  {'type': 'run_started', 'runId': 'run_1'},\n"
                "  {'type': 'usage_updated', 'modelId': 'openai/qwen4',"
                " 'usage': {'inputTokenCount': 1000, 'outputTokenCount': 100}},\n"
                "  {'type': 'usage_updated', 'modelId': 'openai/qwen4',"
                " 'usage': {'inputTokenCount': 1000, 'outputTokenCount': 100}},\n"
                "]\n"
                "(run_dir / instance / 'trajectory.jsonl').write_text("
                "'\\n'.join(json.dumps(record) for record in records) + '\\n', encoding='utf-8')\n"
                "(run_dir / 'run.json').write_text(json.dumps({'instances': ["
                "{'instanceId': instance, 'exitCode': 0, 'hasPatch': True,"
                " 'startedAt': '2026-12-25T00:00:00Z',"
                " 'finishedAt': '2026-12-25T00:00:10Z'}]}), encoding='utf-8')\n"
                "(run_dir / 'official-results.json').write_text(json.dumps({"
                "'resolved_instances': 1, 'unresolved_instances': 0, 'dataset_instances': 1,"
                " 'resolved_ids': [instance]}), encoding='utf-8')\n",
                encoding="utf-8",
            )
            binary = root / "lunate"
            binary.write_bytes(b"\x7fELF" + b"\x00" * 64)
            binary.chmod(0o755)
            work = root / "work"
            summary_dir = root / "summary"
            errors = io.StringIO()
            with (
                mock.patch.object(swebench_run, "repository_head", return_value=None),
                mock.patch.object(swebench_run, "preflight_containers"),
                mock.patch.object(swebench_run, "preflight_collector"),
                contextlib.redirect_stderr(errors),
            ):
                code = swebench_run.main(
                    [
                        "--config",
                        str(config),
                        "--work-dir",
                        str(work),
                        "--summary-dir",
                        str(summary_dir),
                        "--run-id",
                        "run-local",
                        "--arm",
                        "lunate",
                        "--adapter",
                        str(adapter),
                        "--lunate-bin",
                        str(binary),
                        "--docker",
                        "/usr/bin/true",
                    ]
                )
            if code == 0:
                swebench_run.merge(summary_dir, "run-local")
            summary = json.loads((summary_dir / "summary.json").read_text(encoding="utf-8"))
            markdown = (summary_dir / "summary.md").read_text(encoding="utf-8")
            home = json.loads(
                (
                    work
                    / "run-local"
                    / "lunate-home"
                    / "local"
                    / "models.json"
                ).read_text(encoding="utf-8")
            )

        self.assertEqual(0, code, errors.getvalue())
        arm = summary["arms"][0]
        self.assertEqual("local", arm.get("armId"))
        self.assertEqual(0.0, arm["spendUsd"])
        self.assertEqual(2, arm["steps"])
        self.assertEqual(2000, arm["inputTokens"])
        self.assertEqual(200, arm["outputTokens"])
        self.assertIn("$0.0000", markdown)
        self.assertIn("2,000 / 200", markdown)
        self.assertEqual("openai-chat", home["models"][0]["apiFamily"])
        self.assertEqual(131072, home["models"][0]["contextWindow"])


class SwebenchLocalEndpointTests(unittest.TestCase):
    def test_an_unreachable_endpoint_stops_the_run_before_any_instance(self) -> None:
        definition = load_definition(LOCAL)
        definition["models"][0]["baseUrl"] = f"http://127.0.0.1:{free_port()}/api/v1"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "instances.txt").write_text("alpha__one-1\n", encoding="utf-8")
            config = root / "run.json"
            config.write_text(json.dumps(definition), encoding="utf-8")
            binary = root / "lunate"
            binary.write_bytes(b"\x7fELF" + b"\x00" * 64)
            binary.chmod(0o755)
            marker = root / "adapter-called"
            adapter = root / "fake_adapter.py"
            adapter.write_text(
                "import os, sys\n"
                "open(os.environ['FAKE_ADAPTER_MARKER'], 'w').write('called')\n"
                "sys.exit(0)\n",
                encoding="utf-8",
            )

            errors = io.StringIO()
            with (
                mock.patch.object(swebench_run, "repository_head", return_value=None),
                contextlib.redirect_stderr(errors),
            ):
                returncode = swebench_run.main(
                    [
                        "--config",
                        str(config),
                        "--work-dir",
                        str(root / "work"),
                        "--summary-dir",
                        str(root / "summary"),
                        "--run-id",
                        "run-unreachable",
                        "--arm",
                        "lunate",
                        "--adapter",
                        str(adapter),
                        "--lunate-bin",
                        str(binary),
                    ]
                )

            record_path = (
                root
                / "work"
                / "run-unreachable"
                / "preflight"
                / "endpoint"
                / "endpoint.json"
            )
            record = json.loads(record_path.read_text(encoding="utf-8"))
            stderr = errors.getvalue()
            self.assertEqual(1, returncode)
            self.assertIn("infrastructure", stderr)
            self.assertIn(definition["models"][0]["baseUrl"], stderr)
            self.assertIn("unreachable", stderr)
            self.assertFalse(marker.exists())
            self.assertFalse(
                (root / "work" / "run-unreachable" / "lunate").exists()
            )
            self.assertEqual([], list((root / "summary").glob("run-unreachable.*.json")))
            self.assertFalse(record["passed"])
            self.assertEqual("infrastructure", record["endpoints"][0]["kind"])
            self.assertFalse(record["endpoints"][0]["reachable"])

    def test_a_reachable_endpoint_passes_the_preflight(self) -> None:
        definition = load_definition(LOCAL)
        with tempfile.TemporaryDirectory() as directory, LocalEndpointStub(404) as url:
            root = Path(directory)
            definition["models"][0]["baseUrl"] = url

            records = swebench_run.preflight_endpoints(
                definition, definition["models"], root
            )

            written = json.loads(
                (root / "preflight" / "endpoint" / "endpoint.json").read_text(
                    encoding="utf-8"
                )
            )

        self.assertTrue(records[0]["reachable"])
        self.assertTrue(written["passed"])
        self.assertEqual(url, written["endpoints"][0]["endpoint"])


class SwebenchLocalCredentialTests(unittest.TestCase):
    def test_a_local_prepared_home_needs_no_forwarded_credential(self) -> None:
        arm = load_definition(LOCAL)["models"][0]
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            for name, payload in local_home_files(arm).items():
                (home / name).write_text(json.dumps(payload), encoding="utf-8")
            self.assertTrue(home_needs_no_credential(home))
            self.assertEqual([], home_credentials(home))
            with mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": "sk-test"}, clear=False):
                for name in PROVIDER_ENV:
                    if name != "OPENROUTER_API_KEY":
                        os.environ.pop(name, None)
                self.assertEqual({}, forwarded_environment([], allow_empty=True))

    def test_a_named_missing_credential_is_still_refused(self) -> None:
        with mock.patch.dict(os.environ, {"MISSING_PROVIDER_KEY": ""}, clear=False):
            with self.assertRaises(Exception) as raised:
                forwarded_environment(["MISSING_PROVIDER_KEY"], allow_empty=True)
        self.assertIn("MISSING_PROVIDER_KEY", str(raised.exception))



if __name__ == "__main__":
    unittest.main()
