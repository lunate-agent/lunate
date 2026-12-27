import ast
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from swebench_adapter_support import (
    ADAPTER,
    REPOSITORY_ROOT,
    AdapterTestCase,
    load_adapter_module,
)

sys.path.insert(0, str(REPOSITORY_ROOT / "scripts" / "eval"))
from swebench_execution import container_name, preflight_container_name  # noqa: E402


POST_36_SUBPROCESS_KEYWORDS = ("capture_output", "text")

PYTHON36 = ("LUNATE_PYTHON36", (3, 6))
PYTHON38 = ("LUNATE_PYTHON38", (3, 8))


def typing_rooted(node: ast.expr) -> bool:
    """Whether an annotation expression is a `typing` name, which Python 3.6 can subscript."""
    if isinstance(node, ast.Name):
        return node.id == "typing"
    if isinstance(node, ast.Attribute):
        return typing_rooted(node.value)
    return False


def annotation_problems(annotation: ast.expr) -> list[str]:
    """Why an annotation Python 3.6 evaluates at definition time is not safe there.

    A string annotation is never evaluated, and a `typing` subscript is allowed because
    `typing.List[bytes]` works on 3.6; a builtin or library subscript (PEP 585) and a `|` union
    (PEP 604) raise `TypeError` when the function is defined.
    """
    if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
        return []
    problems = []
    for node in ast.walk(annotation):
        if (
            isinstance(node, ast.Subscript)
            and not isinstance(node.slice, ast.Slice)
            and not typing_rooted(node.value)
        ):
            problems.append(
                "the collector evaluates a PEP 585 subscript in an annotation "
                f"on line {node.lineno}; quote it or use typing"
            )
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
            problems.append(
                "the collector evaluates a PEP 604 union in an annotation "
                f"on line {node.lineno}; quote it or use typing.Optional"
            )
    return problems


def evaluated_annotations(tree: ast.Module):
    """Every annotation Python 3.6 evaluates when the module is imported or a function defined."""
    for node in ast.walk(tree):
        if isinstance(node, ast.arg) and node.annotation is not None:
            yield node.annotation
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.returns is not None:
                yield node.returns
        elif isinstance(node, ast.AnnAssign):
            yield node.annotation


def subprocess_keyword_problems(tree: ast.Module) -> list[str]:
    """Why a `subprocess` call passes a keyword Python 3.6 rejects with `TypeError`."""
    problems = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        callee = node.func
        if not (
            isinstance(callee, ast.Attribute)
            and isinstance(callee.value, ast.Name)
            and callee.value.id == "subprocess"
        ):
            continue
        for keyword in node.keywords:
            if keyword.arg in POST_36_SUBPROCESS_KEYWORDS:
                problems.append(
                    f"`subprocess.{callee.attr}({keyword.arg}=...)` is Python 3.7 "
                    f"on line {node.lineno}; use a stdout/stderr pipe"
                )
    return problems


def python36_problems(source: str) -> list[str]:
    """Why the collector source is not safe on the images' Python 3.6, empty when it is.

    The oldest official images ship Python 3.6. `ast.parse(feature_version=(3, 6))` rejects syntax
    3.6 cannot compile and accepts the rest: `from __future__ import annotations` is 3.7, an
    annotation such as `subprocess.CompletedProcess[bytes]` is evaluated when the function is
    defined, and `subprocess.run(capture_output=...)` is 3.7, so each parsed form is checked by
    walking the tree rather than trusted to the parse.
    """
    tree = ast.parse(source, feature_version=(3, 6))
    problems = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.ImportFrom)
            and node.module == "__future__"
            and any(alias.name == "annotations" for alias in node.names)
        ):
            problems.append(
                "the collector must not use `from __future__ import annotations`: it is "
                "Python 3.7 and a SyntaxError on the images' Python 3.6"
            )
    for statement in tree.body:
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        for node in ast.walk(statement):
            if isinstance(node, ast.Subscript) and not isinstance(node.slice, ast.Slice):
                problems.append(
                    "the collector evaluates a PEP 585 subscript at module level "
                    f"on line {node.lineno}"
                )
    for annotation in evaluated_annotations(tree):
        problems.extend(annotation_problems(annotation))
    return problems + subprocess_keyword_problems(tree)


def pinned_interpreter(
    variable: str, version: tuple[int, int], command: str
) -> str | None:
    """The interpreter `variable` or `command` names, when it really is `version`.

    The variable names the interpreter a lane installs; a value that is set but cannot run or is
    another version fails the calling test instead of skipping it, so a lane that lost its
    interpreter cannot quietly pass without executing the collector on an old Python.
    """
    wanted = "%d.%d" % version
    named = os.environ.get(variable)
    candidates = [named] if named else []
    found = shutil.which(command)
    if found:
        candidates.append(found)
    for candidate in candidates:
        try:
            result = subprocess.run(
                [candidate, "-c", "import sys; print('%d.%d' % sys.version_info[:2])"],
                capture_output=True,
                text=True,
                check=False,
            )
            reported = result.stdout.strip()
        except OSError as error:
            reported = f"cannot run: {error}"
        if reported == wanted:
            return candidate
        if candidate == named:
            raise AssertionError(
                f"{variable}={candidate} is not a Python {wanted} interpreter ({reported})"
            )
    return None


def oldest_interpreter() -> str | None:
    """The oldest Python to execute the collector with, None when the host has neither floor.

    The collector runs under the image's `python3`, so the executing check takes 3.6 when the host
    has one and the 3.8 the CI gate installs otherwise.
    """
    for variable, version in (PYTHON36, PYTHON38):
        interpreter = pinned_interpreter(variable, version, f"python{version[0]}.{version[1]}")
        if interpreter is not None:
            return interpreter
    return None


class SwebenchAdapterPreflightTests(AdapterTestCase):
    def on_home(self) -> Path:
        home = self.tmp / f"home-{self._testMethodName}"
        home.mkdir()
        (home / "settings.json").write_text(
            json.dumps(
                {
                    "schemaVersion": 2,
                    "usages": {"embeddings": "embeddings"},
                    "tools": {"extra": ["semantic_search"]},
                }
            ),
            encoding="utf-8",
        )
        (home / "providers.json").write_text(
            json.dumps({"schemaVersion": 1, "providers": []}), encoding="utf-8"
        )
        return home

    def test_help_lists_the_documented_flags(self) -> None:
        result = self.run_adapter("--help")

        self.assertEqual(0, result.returncode, result.stderr)
        for flag in (
            "--dry-run",
            "--instance",
            "--model",
            "--lunate-bin",
            "--dataset-file",
            "--dataset-name",
            "--split",
            "--output-dir",
            "--run-id",
            "--evaluate",
            "--env",
            "--timeout",
            "--max-cost",
            "--max-time",
            "--max-workers",
            "--lunate-home",
            "--framing",
            "--tools",
            "--preflight",
        ):
            self.assertIn(flag, result.stdout)
        self.assertIn("ProgramBench", result.stdout)

    def test_a_missing_instance_is_a_usage_error_without_a_run_directory(self) -> None:
        result = self.run_adapter(*self.base_arguments("--dry-run"))

        self.assertEqual(2, result.returncode)
        self.assertIn("--instance", result.stderr)
        self.assertFalse(self.output.exists())

    def test_a_lunate_home_without_settings_is_a_usage_error(self) -> None:
        home = self.tmp / "home-missing-settings"
        home.mkdir()
        (home / "providers.json").write_text("{}", encoding="utf-8")

        result = self.run_adapter(
            *self.base_arguments(
                "--dry-run",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-home",
                "--lunate-home",
                str(home),
            )
        )

        self.assertEqual(2, result.returncode)
        self.assertIn("settings.json", result.stderr)
        self.assertFalse(self.output.exists())
        self.assertFalse(self.docker_args.exists())

    def test_a_preflight_the_startup_refuses_fails_before_the_sample(self) -> None:
        home = self.tmp / "home-on"
        home.mkdir()
        (home / "settings.json").write_text(
            json.dumps(
                {
                    "schemaVersion": 2,
                    "usages": {"embeddings": "embeddings"},
                    "tools": {"extra": ["semantic_search"]},
                }
            ),
            encoding="utf-8",
        )
        (home / "providers.json").write_text(
            json.dumps({"schemaVersion": 1, "providers": []}), encoding="utf-8"
        )

        result = self.run_adapter(
            *self.base_arguments(
                "--preflight",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-preflight",
                "--lunate-home",
                str(home),
                "--env",
                "FAKE_API_KEY",
            ),
            environment=self.adapter_environment(
                FAKE_PREFLIGHT_LOG=(
                    "lunate: semantic_search is enabled in 'tools.extra' but the embeddings "
                    "profile 'embeddings' is unavailable (provider 'bench-openrouter' declares "
                    "no URL for family 'openai-chat'); fix the profile or remove "
                    "'semantic_search' from 'tools.extra'.\n"
                )
            ),
        )

        self.assertEqual(1, result.returncode)
        self.assertIn("semantic_search preflight failed", result.stderr)
        self.assertIn("tools.extra", result.stderr)
        self.assertFalse((self.run_root("run-preflight") / "predictions.jsonl").exists())

    def test_a_clean_or_limit_stopped_preflight_passes(self) -> None:
        home = self.tmp / "home-on"
        home.mkdir()
        (home / "settings.json").write_text(
            json.dumps(
                {
                    "schemaVersion": 2,
                    "usages": {"embeddings": "embeddings"},
                    "tools": {"extra": ["semantic_search"]},
                }
            ),
            encoding="utf-8",
        )
        (home / "providers.json").write_text(
            json.dumps({"schemaVersion": 1, "providers": []}), encoding="utf-8"
        )

        result = self.run_adapter(
            *self.base_arguments(
                "--preflight",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-preflight-ok",
                "--lunate-home",
                str(home),
                "--env",
                "FAKE_API_KEY",
            ),
            environment=self.adapter_environment(FAKE_PREFLIGHT_EXIT="4"),
        )

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("preflight passed", result.stderr)
        self.assertFalse((self.run_root("run-preflight-ok") / "predictions.jsonl").exists())
        self.assertTrue(
            (
                self.run_root("run-preflight-ok")
                / "preflight"
                / "alpha__one-1"
                / "lunate-home"
                / "settings.json"
            ).is_file()
        )

    def test_the_preflight_composes_the_home_tool_set_without_forcing_the_tool(self) -> None:
        home = self.on_home()

        result = self.run_adapter(
            *self.base_arguments(
                "--preflight",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-preflight-home",
                "--lunate-home",
                str(home),
                "--env",
                "FAKE_API_KEY",
            )
        )

        self.assertEqual(0, result.returncode, result.stderr)
        script = (
            self.run_root("run-preflight-home") / "preflight" / "alpha__one-1" / "preflight.sh"
        ).read_text(encoding="utf-8")
        # --extra-tools would replace the home's tools.extra list and add the tool itself.
        self.assertNotIn("--extra-tools", script)
        self.assertNotIn("--tools read", script)
        self.assertIn("--tools __semantic_search_preflight_probe__", script)

    def test_a_preflight_name_that_collides_with_the_run_name_is_refused(self) -> None:
        import swebench_preflight

        instance_id = "alpha__one-1"
        run_id = "run-preflight-collision"
        run_name = container_name(instance_id, run_id, "example/model")
        run_dir = self.output / run_id / "preflight" / instance_id
        args = mock.Mock(
            docker=str(self.docker),
            lunate_bin=str(self.lunate),
            model="example/model",
            keep=True,
            timeout=5,
            run_id=run_id,
            arm=run_id,
        )
        with mock.patch.object(
            swebench_preflight, "preflight_container_name", return_value=run_name
        ):
            result = swebench_preflight.run_preflight(
                args, {"instance_id": instance_id}, run_dir, {}
            )

        self.assertIn(run_name, result["containerConflict"])
        self.assertIn("collides with", result["containerConflict"])
        report = json.loads((run_dir / "preflight-container.json").read_text(encoding="utf-8"))
        self.assertFalse(report["owned"])
        self.assertEqual(run_name, report["name"])
        self.assertEqual(run_name, report["runContainerName"])

    def test_a_preflight_container_owned_by_another_run_is_left_untouched(self) -> None:
        home = self.on_home()
        run_id = "run-preflight-live"
        name = preflight_container_name("alpha__one-1", run_id, "example/model")
        calls = self.tmp / "docker-calls.jsonl"

        result = self.run_adapter(
            *self.base_arguments(
                "--preflight",
                "--instance",
                "alpha__one-1",
                "--run-id",
                run_id,
                "--lunate-home",
                str(home),
                "--env",
                "FAKE_API_KEY",
            ),
            environment=self.adapter_environment(
                FAKE_DOCKER_CONTAINERS=json.dumps({name: "other-live-id"}),
                FAKE_DOCKER_CALLS=str(calls),
            ),
        )

        self.assertEqual(1, result.returncode)
        self.assertIn(name, result.stderr)
        self.assertIn("other-live-id", result.stderr)
        self.assertIn("left untouched", result.stderr)
        entries = [
            json.loads(line)
            for line in calls.read_text(encoding="utf-8").splitlines()
            if line
        ]
        self.assertEqual([], [entry for entry in entries if entry["kind"] in ("kill", "rm")])
        report = json.loads(
            (
                self.run_root(run_id)
                / "preflight"
                / "alpha__one-1"
                / "preflight-container.json"
            ).read_text(encoding="utf-8")
        )
        self.assertFalse(report["owned"])
        self.assertEqual(name, report["name"])
        self.assertEqual("other-live-id", report["containerId"])

    def test_a_timed_out_preflight_kills_only_its_created_container_id(self) -> None:
        home = self.on_home()
        calls = self.tmp / "timeout-calls.jsonl"
        script = self.tmp / "timeout-docker"
        script.write_text(
            "#!/usr/bin/env python3\n"
            "import json\n"
            "import os\n"
            "import sys\n"
            "import time\n"
            "from pathlib import Path\n"
            "args = sys.argv[1:]\n"
            "calls = Path(os.environ['FAKE_DOCKER_CALLS'])\n"
            "def record(kind, arg=''):\n"
            "    with calls.open('a', encoding='utf-8') as handle:\n"
            "        handle.write(json.dumps({'kind': kind, 'args': args, 'arg': arg}) + '\\n')\n"
            "if args[:1] == ['version']:\n"
            "    print('25.0.0')\n"
            "    sys.exit(0)\n"
            "if args[:2] == ['image', 'inspect']:\n"
            "    sys.exit(0)\n"
            "if args[:2] == ['container', 'inspect']:\n"
            "    print('No such container: ' + args[-1], file=sys.stderr)\n"
            "    sys.exit(1)\n"
            "if args[:1] == ['run']:\n"
            "    record('run')\n"
            "    Path(args[args.index('--cidfile') + 1]).write_text(\n"
            "        'created-container-id\\n', encoding='utf-8'\n"
            "    )\n"
            "    time.sleep(5)\n"
            "    sys.exit(0)\n"
            "if args[:1] == ['kill']:\n"
            "    record('kill', args[-1])\n"
            "    sys.exit(0)\n"
            "if args[:2] == ['rm', '-f']:\n"
            "    record('rm', args[-1])\n"
            "    sys.exit(0)\n"
            "record('other')\n"
            "sys.exit(64)\n",
            encoding="utf-8",
        )
        script.chmod(0o755)
        arguments = self.base_arguments(
            "--preflight",
            "--instance",
            "alpha__one-1",
            "--run-id",
            "run-preflight-timeout",
            "--lunate-home",
            str(home),
            "--env",
            "FAKE_API_KEY",
            "--timeout",
            "1",
        )
        arguments[arguments.index("--docker") + 1] = str(script)

        result = self.run_adapter(
            *arguments,
            environment=self.adapter_environment(FAKE_DOCKER_CALLS=str(calls)),
        )

        self.assertEqual(1, result.returncode, result.stderr)
        entries = [
            json.loads(line)
            for line in calls.read_text(encoding="utf-8").splitlines()
            if line
        ]
        kills = [entry for entry in entries if entry["kind"] == "kill"]
        self.assertEqual(["created-container-id"], [entry["arg"] for entry in kills])
        self.assertEqual([], [entry for entry in entries if entry["kind"] == "rm"])
        name = preflight_container_name(
            "alpha__one-1", "run-preflight-timeout", "example/model"
        )
        self.assertNotIn(name, [entry["arg"] for entry in kills])
        report = json.loads(
            (
                self.run_root("run-preflight-timeout")
                / "preflight"
                / "alpha__one-1"
                / "preflight-container.json"
            ).read_text(encoding="utf-8")
        )
        self.assertTrue(report["owned"])
        self.assertEqual(name, report["name"])
        self.assertEqual("created-container-id", report["containerId"])

    def test_a_tool_list_without_semantic_search_fails_before_the_sample(self) -> None:
        home = self.on_home()

        result = self.run_adapter(
            *self.base_arguments(
                "--preflight",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-preflight-tools",
                "--lunate-home",
                str(home),
                "--env",
                "FAKE_API_KEY",
            ),
            environment=self.adapter_environment(
                FAKE_PREFLIGHT_TOOLS_LOG=(
                    "lunate: --tools names unknown tools: "
                    "'__semantic_search_preflight_probe__'; available: read, write\n"
                )
            ),
        )

        self.assertEqual(1, result.returncode)
        self.assertIn("not in the first session's tool list", result.stderr)
        self.assertFalse((self.run_root("run-preflight-tools") / "predictions.jsonl").exists())

    def test_a_search_error_fails_with_the_calls_own_message(self) -> None:
        home = self.on_home()
        error = (
            "semantic_search could not embed 'semantic search preflight' with the embeddings "
            "profile 'embeddings': HTTP 400 bad request"
        )
        search = (
            json.dumps(dict(type="tool_call_start", callId="p1", toolName="semantic_search"))
            + "\n"
            + json.dumps(
                dict(type="tool_call_result", callId="p1", output=error, isError=True)
            )
            + "\n"
        )

        result = self.run_adapter(
            *self.base_arguments(
                "--preflight",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-preflight-search-error",
                "--lunate-home",
                str(home),
                "--env",
                "FAKE_API_KEY",
            ),
            environment=self.adapter_environment(FAKE_PREFLIGHT_SEARCH=search),
        )

        self.assertEqual(1, result.returncode)
        self.assertIn("HTTP 400", result.stderr)
        self.assertFalse(
            (self.run_root("run-preflight-search-error") / "predictions.jsonl").exists()
        )

    def test_an_empty_search_result_fails_before_the_sample(self) -> None:
        home = self.on_home()
        search = (
            json.dumps(dict(type="tool_call_start", callId="p1", toolName="semantic_search"))
            + "\n"
            + json.dumps(
                dict(
                    type="tool_call_result",
                    callId="p1",
                    output="No indexed files match 'semantic search preflight'",
                    isError=False,
                )
            )
            + "\n"
        )

        result = self.run_adapter(
            *self.base_arguments(
                "--preflight",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-preflight-search-empty",
                "--lunate-home",
                str(home),
                "--env",
                "FAKE_API_KEY",
            ),
            environment=self.adapter_environment(FAKE_PREFLIGHT_SEARCH=search),
        )

        self.assertEqual(1, result.returncode)
        self.assertIn("No indexed files match", result.stderr)
        self.assertFalse(
            (self.run_root("run-preflight-search-empty") / "predictions.jsonl").exists()
        )

    def test_a_probe_that_never_calls_the_tool_fails_before_the_sample(self) -> None:
        home = self.on_home()

        result = self.run_adapter(
            *self.base_arguments(
                "--preflight",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-preflight-no-call",
                "--lunate-home",
                str(home),
                "--env",
                "FAKE_API_KEY",
            ),
            environment=self.adapter_environment(FAKE_PREFLIGHT_SEARCH=""),
        )

        self.assertEqual(1, result.returncode)
        self.assertIn("did not call semantic_search", result.stderr)
        self.assertFalse(
            (self.run_root("run-preflight-no-call") / "predictions.jsonl").exists()
        )

    def test_a_non_elf_binary_is_refused_before_docker(self) -> None:
        text_binary = self.tmp / "text-binary"
        text_binary.write_text("#!/bin/sh\n", encoding="utf-8")
        text_binary.chmod(0o755)
        arguments = self.base_arguments(
            "--dry-run",
            "--instance",
            "alpha__one-1",
            "--run-id",
            "run-3",
            "--env",
            "FAKE_API_KEY",
        )
        arguments[arguments.index("--lunate-bin") + 1] = str(text_binary)

        result = self.run_adapter(*arguments)

        self.assertEqual(1, result.returncode)
        self.assertIn("linux-x64 ELF", result.stderr)
        self.assertFalse(self.docker_args.exists())

    def test_a_missing_credential_stops_before_the_container(self) -> None:
        result = self.run_adapter(
            *self.base_arguments(
                "--dry-run",
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-4",
                "--env",
                "MISSING_PROVIDER_KEY",
            ),
            environment=self.adapter_environment(MISSING_PROVIDER_KEY=""),
        )

        self.assertEqual(1, result.returncode)
        self.assertIn("MISSING_PROVIDER_KEY", result.stderr)
        self.assertFalse(self.docker_args.exists())

    def test_a_missing_official_harness_is_an_honest_failure(self) -> None:
        result = self.run_adapter(
            *self.base_arguments(
                "--instance",
                "alpha__one-1",
                "--run-id",
                "run-6",
                "--env",
                "FAKE_API_KEY",
                "--evaluate",
                "always",
            ),
            environment=self.adapter_environment(with_harness=False),
        )

        self.assertEqual(1, result.returncode)
        self.assertIn("pip install swebench", result.stderr)
        self.assertFalse(self.docker_args.exists())

    def test_the_old_dataset_image_name_is_derived(self) -> None:
        module = load_adapter_module("swebench_adapter")

        self.assertEqual(
            "swebench/sweb.eval.x86_64.alpha_1776_one-1",
            module.instance_image({"instance_id": "alpha__one-1"}),
        )
        self.assertEqual(
            "example/alpha-one:latest",
            module.instance_image({"instance_id": "alpha__one-1", "image": "example/alpha-one:latest"}),
        )

    def test_the_current_official_dataset_is_the_default(self) -> None:
        module = load_adapter_module("swebench_adapter_default")

        self.assertEqual("SWE-bench/SWE-bench_Verified", module.DEFAULT_DATASET)

    def test_the_patch_collector_parses_as_python36_and_quotes_its_annotations(self) -> None:
        module = load_adapter_module("swebench_adapter_patch_python36")

        self.assertEqual([], python36_problems(module.PATCH_COLLECTOR))

    def test_the_python36_check_fails_a_collector_a_36_image_cannot_import(self) -> None:
        problems = python36_problems(
            "from __future__ import annotations\n"
            "import subprocess\n"
            "NAMES = list[int]\n"
            "def git(*args: str) -> subprocess.CompletedProcess[bytes]:\n"
            "    return subprocess.run([], capture_output=True)\n"
            "def later() -> int | None:\n"
            "    return None\n"
        )

        self.assertTrue(
            any("from __future__ import annotations" in problem for problem in problems),
            problems,
        )
        self.assertTrue(
            any("PEP 585 subscript at module level on line 3" in problem for problem in problems),
            problems,
        )
        self.assertTrue(
            any("PEP 585 subscript in an annotation on line 4" in problem for problem in problems),
            problems,
        )
        self.assertTrue(
            any("capture_output" in problem for problem in problems), problems
        )
        self.assertTrue(any("PEP 604 union" in problem for problem in problems), problems)

    def test_the_python36_check_accepts_an_annotation_typing_can_subscript(self) -> None:
        problems = python36_problems(
            "import typing\n"
            "def git() -> typing.List[bytes]:\n"
            "    return []\n"
        )

        self.assertEqual([], problems)

    def collect_a_patch(
        self, interpreter: str, source: str | None = None
    ) -> subprocess.CompletedProcess[str]:
        """Run the collector source over a repo holding every artifact kind the patch must sort.

        `interpreter` is the Python the collector runs on; `source` defaults to the collector the
        adapter writes into an instance, and a test passes an older form to prove the check bites.
        """
        if shutil.which("git") is None:
            self.skipTest("git is not available")
        if source is None:
            source = load_adapter_module("swebench_adapter_patch").PATCH_COLLECTOR
        repo = self.tmp / "repo"
        repo.mkdir()
        subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
        subprocess.run(
            ["git", "-C", str(repo), "config", "user.email", "test@example.invalid"], check=True
        )
        subprocess.run(["git", "-C", str(repo), "config", "user.name", "Test"], check=True)
        (repo / "tracked.txt").write_text("before\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(repo), "add", "tracked.txt"], check=True)
        subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "initial"], check=True)
        baseline = self.tmp / "baseline.txt"
        baseline.write_text("preexisting.txt\n", encoding="utf-8")
        (repo / "preexisting.txt").write_text("image setup\n", encoding="utf-8")
        (repo / "tracked.txt").write_text("after\n", encoding="utf-8")
        (repo / "new-file.txt").write_text("agent output\n", encoding="utf-8")
        (repo / "qemu_lunate_20261108-083421_27.core").write_bytes(b"\x7fELF core")
        (repo / "core.1234").write_bytes(b"core dump")
        collector = self.tmp / "collect_patch.py"
        collector.write_text(source, encoding="utf-8")
        destination = self.tmp / "patch.diff"

        return subprocess.run(
            [interpreter, str(collector), str(repo), str(baseline), str(destination)],
            capture_output=True,
            text=True,
            check=False,
        )

    def test_the_patch_collector_keeps_new_files_and_skips_baseline_untracked(self) -> None:
        result = self.collect_a_patch(sys.executable)

        self.assertEqual(0, result.returncode, result.stderr)
        patch = (self.tmp / "patch.diff").read_text(encoding="utf-8")
        self.assertIn("new-file.txt", patch)
        self.assertIn("tracked.txt", patch)
        self.assertNotIn("preexisting.txt", patch)
        self.assertNotIn("qemu_lunate", patch)
        self.assertNotIn("core.1234", patch)

    def python36_or_skip(self) -> str:
        variable, version = PYTHON36
        interpreter = pinned_interpreter(variable, version, "python3.6")
        if interpreter is None:
            self.skipTest(
                "no Python 3.6 interpreter on this host; install one (conda-forge still "
                "publishes 3.6.15) and export LUNATE_PYTHON36"
            )
        return interpreter

    def oldest_interpreter_or_skip(self) -> str:
        interpreter = oldest_interpreter()
        if interpreter is None:
            self.skipTest(
                "no Python 3.6 or 3.8 interpreter on this host; export LUNATE_PYTHON36 or "
                "LUNATE_PYTHON38; the CI gate installs a 3.8"
            )
        return interpreter

    def test_the_oldest_interpreter_on_the_host_collects_a_patch(self) -> None:
        interpreter = self.oldest_interpreter_or_skip()

        result = self.collect_a_patch(interpreter)

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("", result.stderr, "the collector raised on the images' oldest Python")
        patch = (self.tmp / "patch.diff").read_text(encoding="utf-8")
        self.assertIn("new-file.txt", patch)
        self.assertIn("tracked.txt", patch)

    def test_the_executing_check_proves_its_interpreter_is_old(self) -> None:
        interpreter = self.oldest_interpreter_or_skip()

        result = self.collect_a_patch(
            interpreter,
            source=(
                "import subprocess\n"
                "def git(*args: str) -> subprocess.CompletedProcess[bytes]:\n"
                "    return None\n"
            ),
        )

        # A newer interpreter would define this function and exit 0, so the failure is what proves
        # the check above executed an old interpreter rather than the host's own Python.
        self.assertNotEqual(0, result.returncode)
        self.assertIn("TypeError: 'type' object is not subscriptable", result.stderr)

    def test_a_python36_interpreter_rejects_the_pre_fix_future_import(self) -> None:
        interpreter = self.python36_or_skip()

        result = self.collect_a_patch(
            interpreter,
            source=(
                "from __future__ import annotations\n"
                "import subprocess\n"
                "def git(*args: str) -> subprocess.CompletedProcess[bytes]:\n"
                "    return None\n"
            ),
        )

        # The defect #1105 reports: only a 3.6 rejects the future import, so this is what proves the
        # interpreter above is the images' floor rather than a newer one.
        self.assertNotEqual(0, result.returncode)
        self.assertIn("future feature annotations is not defined", result.stderr)

    def test_programbench_is_documented_as_out_of_scope(self) -> None:
        documentation = (REPOSITORY_ROOT / "eval" / "README.md").read_text(encoding="utf-8")

        self.assertIn("ProgramBench", documentation)
        self.assertIn("programbench eval", documentation)
        self.assertIn("whole", documentation.lower())

    def test_the_adapter_module_imports_from_its_own_directory(self) -> None:
        result = subprocess.run(
            [sys.executable, str(ADAPTER), "--help"],
            capture_output=True,
            text=True,
            check=False,
            cwd=self.tmp,
        )

        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("--dry-run", result.stdout)


if __name__ == "__main__":
    unittest.main()
