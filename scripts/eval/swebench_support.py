"""Shared constants, preflight checks and dataset records for the SWE-bench adapter.

The entry point is ``scripts/eval/swebench.py``; this module holds the pieces that decide whether
a run may start and which instance records it will use. It never starts a container.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import NoReturn

DEFAULT_DATASET = "SWE-bench/SWE-bench_Verified"
PROVIDER_ENV = (
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "OPENROUTER_API_KEY",
    "GOOGLE_API_KEY",
    "GEMINI_API_KEY",
    "DEEPSEEK_API_KEY",
    "MISTRAL_API_KEY",
    "GROQ_API_KEY",
    "XAI_API_KEY",
    "AZURE_OPENAI_API_KEY",
)
HOME_FILES = ("settings.json", "providers.json", "models.json")
SEMANTIC_SEARCH_WARNING = "semantic_search is enabled but"
PUBLISH_COMMAND = (
    "dotnet publish src/Lunate.Coding -c Release -r linux-x64 --self-contained true "
    "-p:PublishSingleFile=true -o artifacts/linux-x64"
)


class AdapterError(Exception):
    """A run-ending problem the operator can act on."""


def fail(message: str) -> NoReturn:
    raise AdapterError(message)


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def semantic_search_warning(text: str) -> str | None:
    """The product's not-offered warning line, or None when the session composed the tool."""
    for line in text.splitlines():
        if SEMANTIC_SEARCH_WARNING in line:
            return line.strip()
    return None


def run_command(command: list[str], **kwargs) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(command, capture_output=True, text=True, check=False, **kwargs)
    except FileNotFoundError:
        fail(f"command not found: {command[0]}")


def check_usage(args: argparse.Namespace) -> None:
    if not args.instance:
        fail("usage: --instance <id> or --dry-run <id> is required")
    if args.dry_run and len(args.instance) != 1:
        fail("usage: --dry-run runs exactly one --instance")
    if args.preflight and len(args.instance) != 1:
        fail("usage: --preflight runs exactly one --instance")
    if not args.model:
        fail("usage: --model <exact-model-id> is required")
    if not args.lunate_bin:
        fail("usage: --lunate-bin <linux-x64 executable> is required")
    if args.max_cost is not None and args.max_cost <= 0:
        fail("usage: --max-cost must be a positive amount of US dollars")
    if args.max_time is not None and args.max_time <= 0:
        fail("usage: --max-time must be a positive number of seconds")
    if args.max_workers <= 0:
        fail("usage: --max-workers must be at least 1")
    if args.lunate_home:
        home = Path(args.lunate_home)
        if not home.is_dir():
            fail(f"usage: --lunate-home '{home}' is not a directory")
        if not (home / "settings.json").is_file():
            fail(f"usage: --lunate-home '{home}' has no settings.json")


def copy_lunate_home(source: Path, run_root: Path) -> None:
    """Copy the prepared home files into the run's LUNATE_HOME.

    The in-image script exports ``LUNATE_HOME=/lunate-run/lunate-home``, so settings and the
    provider store carry profiles and a ``usages.embeddings`` binding; an optional
    ``models.json`` carries a user catalog entry for a model the embedded snapshot lacks.
    Nothing else from the directory is copied: credentials stay forwarded by environment
    variable name.
    """
    destination = run_root / "lunate-home"
    destination.mkdir(parents=True, exist_ok=True)
    for name in HOME_FILES:
        candidate = source / name
        if candidate.is_file():
            (destination / name).write_bytes(candidate.read_bytes())


def home_credentials(source: Path) -> list[str]:
    """Every ``env:NAME`` credential reference the prepared home names, sorted, deduplicated.

    A home that binds ``usages.embeddings`` names its own provider's credential, and that provider
    is not the chat model's. Forwarding only the chat model's variable left the optional tool the
    arm exists to test unresolvable inside the container, and silently: the tool is not offered, so
    the "tool on" arm is a second copy of the "tool off" arm (#1035).
    """
    names: set[str] = set()
    for name in HOME_FILES:
        path = source / name
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            fail(f"the prepared home's {name} could not be read: {exc}")
        for value in _referenced_strings(data):
            if value.startswith("env:") and len(value) > len("env:"):
                names.add(value[len("env:") :])
    return sorted(names)


def _referenced_strings(value: object) -> list[str]:
    """Every string anywhere in a decoded JSON document, in document order."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [item for nested in value.values() for item in _referenced_strings(nested)]
    if isinstance(value, list):
        return [item for nested in value for item in _referenced_strings(nested)]
    return []


def load_dataset(args: argparse.Namespace) -> list[dict]:
    if args.dataset_file:
        path = Path(args.dataset_file)
        if not path.is_file():
            fail(f"dataset file '{path}' does not exist")
        text = path.read_text(encoding="utf-8")
        if text.lstrip().startswith("["):
            records = json.loads(text)
        else:
            records = [json.loads(line) for line in text.splitlines() if line.strip()]
    else:
        snippet = (
            "import json, sys\n"
            "from datasets import load_dataset\n"
            "dataset = load_dataset(sys.argv[1], split=sys.argv[2])\n"
            "print(json.dumps([dict(record) for record in dataset]))\n"
        )
        result = subprocess.run(
            [args.eval_python, "-c", snippet, args.dataset_name, args.split],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            fail(
                f"could not load dataset '{args.dataset_name}' with {args.eval_python}: "
                f"{result.stderr.strip() or 'no output'}"
            )
        records = json.loads(result.stdout)
    if not isinstance(records, list):
        fail("dataset must be a JSON array or JSONL records")
    return records


def select_instances(records: list[dict], ids: list[str]) -> list[dict]:
    by_id = {record.get("instance_id"): record for record in records}
    missing = [instance_id for instance_id in ids if instance_id not in by_id]
    if missing:
        fail("instance id(s) not in the dataset: " + ", ".join(missing))
    selected = [by_id[instance_id] for instance_id in ids]
    for instance in selected:
        if not instance.get("problem_statement"):
            fail(f"instance '{instance.get('instance_id')}' has no problem_statement")
    return selected


def instance_image(instance: dict) -> str:
    image = instance.get("image") or instance.get("docker_image")
    if image:
        return str(image)
    return "swebench/sweb.eval.x86_64." + str(instance["instance_id"]).replace("__", "_1776_")


def check_docker(args: argparse.Namespace) -> None:
    result = run_command([args.docker, "version", "--format", "{{.Server.Version}}"], timeout=60)
    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip() or "no output"
        fail(f"Docker daemon is not reachable with '{args.docker}': {detail}")


def check_binary(path_text: str) -> Path:
    path = Path(path_text).resolve()
    if not path.is_file():
        fail(f"Lunate binary '{path}' does not exist")
    with path.open("rb") as handle:
        magic = handle.read(4)
    if magic != b"\x7fELF":
        fail(
            f"Lunate binary '{path}' is not a linux-x64 ELF executable; publish one with: "
            + PUBLISH_COMMAND
        )
    if not os.access(path, os.X_OK):
        fail(f"Lunate binary '{path}' is not executable; chmod +x it before the run")
    return path


def forwarded_environment(names: list[str]) -> dict[str, str]:
    selected = names or [name for name in PROVIDER_ENV if os.environ.get(name)]
    values: dict[str, str] = {}
    for name in selected:
        value = os.environ.get(name)
        if not value:
            fail(
                f"credential environment variable {name} is not set; set it on the host "
                "(or pass a different --env NAME)"
            )
        values[name] = value
    if not values:
        fail(
            "no provider credential is set; set one of "
            + ", ".join(PROVIDER_ENV)
            + " (or pass --env NAME)"
        )
    return values


def check_official_harness(args: argparse.Namespace, evaluate: str) -> None:
    if evaluate == "never":
        return
    result = run_command([args.eval_python, "-c", "import swebench"], timeout=60)
    if result.returncode != 0:
        fail(
            f"the official swebench package is not importable with '{args.eval_python}'; "
            "install it with: python3 -m pip install swebench"
        )
