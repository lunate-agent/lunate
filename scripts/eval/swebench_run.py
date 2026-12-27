#!/usr/bin/env python3
"""Run the pinned SWE-bench subset and write the committed evidence summary.

The adapter (``scripts/eval/swebench.py``) owns one instance and the official handoff; this
orchestrator owns the run: it reads ``eval/swebench/run.json`` and ``instances.txt``, spends one
cost cap across the Lunate and mini-swe-agent arms, and writes ``summary.json`` / ``summary.md``.
It never computes a resolved count itself: every score comes from the official report.

Examples:
  python3 scripts/eval/swebench_run.py --arm lunate --lunate-bin artifacts/linux-x64/lunate
  python3 scripts/eval/swebench_run.py --arm baseline --mini-extra mini-extra
  python3 scripts/eval/swebench_run.py --arm merge
"""

from __future__ import annotations

import argparse
import http.client
import json
import os
import platform
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from swebench_run_support import (
    arm_base_url,
    arm_chat_model,
    arm_credential_for,
    arm_credentials,
    arm_framing,
    arm_id,
    arm_infrastructure_failures,
    arm_instance_spend,
    arm_limits,
    arm_print_overlay,
    arm_prompt_class,
    arm_tool,
    arm_tools,
    arm_tools_flag,
    build_record,
    decision_home_files,
    decision_model_id,
    elapsed_seconds,
    embeddings_model_id,
    evidence_path,
    infrastructure_failures,
    is_local_arm,
    load_definition,
    local_home_files,
    load_subset,
    official_counts,
    per_resolved_metrics,
    print_overlay_gate,
    print_overlay_home_files,
    prompt_class_home_files,
    provider_preset,
    render_markdown,
    semantic_search_enabled,
    semantic_search_home_files,
    short_sample,
    summarize_arm,
    trajectory_totals,
)
from swebench_baseline import run_baseline_instance
from swebench_freehand import run_freehand_instance
from swebench_budget import BalanceError, balance_refusal, describe_balance, read_balance
from swebench_containers import ContainerPreflightError, preflight_containers
from swebench_infra import (
    infra_failure_text as failure_text,
    instance_infra_failure,
    no_session_failure,
    signal_failure,
)
from swebench_pricing import (
    PricingError,
    declared_role_prices,
    lunate_price,
    missing_price_error,
    price_records,
)
from swebench_process import instance_image, run_command, safe, utc_now

REPOSITORY = Path(__file__).resolve().parents[2]
ADAPTER = REPOSITORY / "scripts" / "eval" / "swebench.py"
SWEBENCH_DIR = REPOSITORY / "eval" / "swebench"


class PreflightError(RuntimeError):
    """A pre-spend check that failed; no sample instance may start."""


def collector_preflight_path(work_root: Path) -> Path:
    return work_root / "preflight" / "collector" / "preflight.json"


def balance_preflight_path(work_root: Path) -> Path:
    return work_root / "preflight" / "balance" / "balance.json"


def pricing_preflight_path(work_root: Path) -> Path:
    return work_root / "preflight" / "pricing" / "pricing.json"


def endpoint_preflight_path(work_root: Path) -> Path:
    return work_root / "preflight" / "endpoint" / "endpoint.json"


ENDPOINT_PREFLIGHT_TIMEOUT = 5.0


def probe_endpoint(url: str, timeout: float = ENDPOINT_PREFLIGHT_TIMEOUT) -> str | None:
    """Why a local endpoint did not answer, or None when it answered any HTTP status.

    Any HTTP response proves the server is up, including a non-2xx status: a base URL that serves
    docs at another path still answers. Only a transport, DNS, timeout or malformed-URL failure is
    unreachable.
    """
    request = urllib.request.Request(
        url, method="GET", headers={"User-Agent": "lunate-swebench-endpoint-preflight"}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            response.read(1)
        return None
    except urllib.error.HTTPError as error:
        error.close()
        return None
    except (urllib.error.URLError, http.client.HTTPException, OSError, TimeoutError, ValueError) as error:
        reason = getattr(error, "reason", error)
        return str(reason) or error.__class__.__name__


def preflight_endpoints(definition: dict, models: list[dict], work_root: Path) -> list[dict]:
    """Probe every local arm endpoint before the first instance starts.

    A transport failure is an infrastructure failure, not an arm result: the run stops before any
    container starts, naming the endpoint, and writes its record under ``preflight/endpoint``.
    """
    local_models = [model for model in models if is_local_arm(model)]
    if not local_models:
        return []
    records: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for model in local_models:
        url = arm_base_url(model) or ""
        key = (arm_id(model), url)
        if key in seen:
            continue
        seen.add(key)
        error = probe_endpoint(url)
        record = {
            "arm": arm_id(model),
            "model": arm_chat_model(model),
            "endpoint": url,
            "reachable": error is None,
        }
        if error is not None:
            record["kind"] = "infrastructure"
            record["error"] = error
        records.append(record)
    path = endpoint_preflight_path(work_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"passed": all(item["reachable"] for item in records), "endpoints": records}, indent=2)
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    failed = next((item for item in records if not item["reachable"]), None)
    if failed is not None:
        raise PreflightError(
            f"local endpoint infrastructure pre-flight failed for arm '{failed['arm']}': "
            f"endpoint '{failed['endpoint']}' is unreachable: {failed['error']}"
        )
    return records


def preflight_pricing(definition: dict, models: list[dict], work_root: Path) -> list[dict]:
    """Resolve every model the definition names to a price before the first instance (#1132).

    The cap only bounds spend the harness can price, so a model with no price is refused here, by
    name, instead of becoming a runtime unpriced row that once read as cap exhaustion. The check
    covers the whole definition, not only the models ``--arm`` selects: an arm this pass leaves
    unrun is still a model the same definition says the run cannot price. A model
    prices from an explicit ``pricing`` entry in the run definition first, then from the embedded
    catalog or the run's LiteLLM price registry. The check is offline and writes its record beside
    the other pre-flights, so a run tree says what every arm's model was charged at.
    """
    try:
        records = price_records(definition, models)
        error = missing_price_error(records)
    except (PricingError, OSError, json.JSONDecodeError) as failure:
        raise PreflightError(f"model price pre-flight: {failure}") from failure
    if error:
        raise PreflightError(error)
    path = pricing_preflight_path(work_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"models": records}, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    return records


def preflight_balance(definition: dict, models: list[dict], work_root: Path) -> list[dict]:
    """Ask each provider what remains before the sample spends, and refuse a balance under the cap.

    The cap bounds what the harness spends, not whether the provider can serve it: the 2026-12-09
    run started with $2.46 left of a $60 balance and spent its cap on HTTP 402 refusals. One GET
    per distinct provider, with the arm's own credential by name, is cheaper than any instance. A
    provider the definition names no endpoint for, or whose credential variable is not in the
    environment, is recorded as unchecked rather than assumed sufficient; a configured endpoint that
    cannot answer refuses, because a run that cannot certify its balance is the run this
    guards (#1131).
    """
    cap = float(definition["limits"]["maxCostUsd"])
    endpoints = definition.get("providerBalance") or {}
    records: list[dict] = []
    checked: set[str] = set()
    for model in models:
        if is_local_arm(model):
            if "local" in checked:
                continue
            checked.add("local")
            reason = (
                f"local endpoint '{arm_base_url(model)}' is not a hosted provider and needs no "
                "balance check"
            )
            print(
                f"swebench-run: provider balance not checked for 'local': {reason}",
                file=sys.stderr,
            )
            records.append({"provider": "local", "checked": False, "reason": reason})
            continue
        provider = provider_preset(arm_chat_model(model))
        if provider in checked:
            continue
        checked.add(provider)
        endpoint = endpoints.get(provider)
        if not endpoint:
            reason = f"run.json names no providerBalance endpoint for '{provider}'"
            print(
                f"swebench-run: provider balance not checked for '{provider}': {reason}",
                file=sys.stderr,
            )
            records.append({"provider": provider, "checked": False, "reason": reason})
            continue
        credential = arm_credential_for(model, "main")
        if not os.environ.get(credential):
            # A provider this run holds no credential for is not asked: the arm's own instances
            # fail on the same missing credential, so the record says unchecked rather than the
            # run stopping on a request it could not have made (#1131).
            reason = (
                f"the credential variable '{credential}' is not set, so '{provider}' cannot be "
                "asked for its remaining balance"
            )
            print(
                f"swebench-run: provider balance not checked for '{provider}': {reason}",
                file=sys.stderr,
            )
            records.append({"provider": provider, "checked": False, "reason": reason})
            continue
        try:
            record = read_balance(provider, endpoint, credential, os.environ)
        except BalanceError as error:
            raise PreflightError(
                f"provider balance pre-flight failed for '{provider}': {error}"
            ) from error
        record["checked"] = True
        records.append(record)
        refusal = balance_refusal(record, cap)
        if refusal:
            # The refusal is the check's evidence too: a rerun or a review reads why it stopped.
            write_balance(work_root, records)
            raise PreflightError(refusal)
        print(
            f"swebench-run: provider balance for '{provider}': {describe_balance(record)} "
            f"against the ${cap:.2f} cap",
            file=sys.stderr,
        )
    write_balance(work_root, records)
    return records


def write_balance(work_root: Path, records: list[dict]) -> None:
    path = balance_preflight_path(work_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8", newline="\n")


def balance_remaining(definition: dict, provider: str) -> float | None:
    """The remaining balance the pre-flight read for a provider, or None when it read none."""
    for record in definition.get("_balance") or []:
        if record.get("provider") == provider:
            remaining = record.get("remainingUsd")
            if isinstance(remaining, (int, float)) and not isinstance(remaining, bool):
                return float(remaining)
    return None


def infra_failure_text(failure: dict) -> str:
    """The instance row's failure: the provider wall or no session, never `exit 1`."""
    return failure_text(failure)


def is_provider_wall(failure: object) -> bool:
    """Whether an infrastructure failure is the provider billing/auth wall that stops the arm."""
    return isinstance(failure, dict) and failure.get("kind") in ("billing", "auth")


def collector_preflight_passed(work_root: Path, subset: list[str]) -> bool:
    """Whether this run tree records a passing collector preflight for this sample."""
    try:
        record = json.loads(collector_preflight_path(work_root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return record.get("passed") is True and record.get("subset") == list(subset)


def preflight_collector(
    definition: dict, subset: list[str], model: dict, work_root: Path
) -> None:
    """Execute the patch collector once per distinct Python version in the sample, before spend.

    The sample's images disagree about ``python3`` (#1105), and one lost patch is a model result
    read wrong. The adapter reads each image's version and executes the collector in each distinct
    one, so a version that cannot run it stops the run here rather than costing the sample. The
    preflight is recorded under the run tree and reused by a ``--resume`` over the same sample.
    """
    if not subset:
        return
    if definition.get("_resume") and collector_preflight_passed(work_root, subset):
        return
    run_root = work_root / "preflight" / "collector"
    if run_root.exists():
        # A rerun of the same --run-id replaces its preflight evidence, as it replaces each
        # instance's run directory; a --resume over the recorded pass returned above.
        shutil.rmtree(run_root)
    run_root.mkdir(parents=True, exist_ok=True)
    command = [
        sys.executable,
        str(Path(definition["_adapter"]).resolve()),
        "--collector-preflight",
        *[item for instance_id in subset for item in ("--instance", instance_id)],
        "--model",
        arm_chat_model(model),
        "--lunate-bin",
        str(Path(definition["_lunate_bin"]).resolve()),
        "--eval-python",
        definition["_eval_python"],
        "--docker",
        definition["_docker"],
        "--dataset-name",
        definition["dataset"],
        "--split",
        definition["split"],
        "--output-dir",
        str(run_root),
        "--run-id",
        f"{arm_id(model)}-collector-preflight",
    ]
    env = os.environ.copy()
    log = work_root / "logs" / f"collector-preflight-{arm_id(model)}.log"
    result = run_command(command, cwd=REPOSITORY, env=env, log=log)
    if result.returncode != 0:
        detail = (result.stderr or "").strip().splitlines()
        reason = detail[-1] if detail else f"the adapter exited {result.returncode}"
        raise PreflightError(f"patch collector preflight failed: {reason}")
    adapter_record = run_root / f"{arm_id(model)}-collector-preflight" / "collector-preflight.json"
    try:
        versions = json.loads(adapter_record.read_text(encoding="utf-8")).get("versions") or []
    except (OSError, ValueError):
        versions = []
    record = {
        "passed": True,
        "subset": list(subset),
        "arm": arm_id(model),
        "versions": versions,
        "adapterRecord": str(adapter_record.relative_to(work_root)),
    }
    collector_preflight_path(work_root).write_text(
        json.dumps(record, indent=2) + "\n", encoding="utf-8", newline="\n"
    )


def preflight_semantic_search(
    definition: dict, model: dict, instance_id: str, work_root: Path
) -> None:
    """Compose one session in the first instance image before spending the sample."""
    prepared = definition.get("_lunate_home")
    if not prepared:
        prepared = str(arm_home(work_root, model))
    run_root = work_root / "preflight"
    run_root.mkdir(parents=True, exist_ok=True)
    command = adapter_command(
        definition,
        instance_id,
        model,
        max(float(definition["limits"]["maxCostUsd"]), 0.01),
        run_root,
        prepared,
    )
    command.append("--preflight")
    env = os.environ.copy()
    if platform.machine() not in ("x86_64", "AMD64"):
        env["DOTNET_EnableWriteXorExecute"] = "0"
    log = work_root / "logs" / f"preflight-{arm_id(model)}-{safe(instance_id)}.log"
    result = run_command(command, cwd=REPOSITORY, env=env, log=log)
    if result.returncode != 0:
        detail = (result.stderr or "").strip().splitlines()
        reason = detail[-1] if detail else f"the adapter exited {result.returncode}"
        raise PreflightError(
            f"semantic-search preflight failed for arm '{arm_id(model)}' on '{instance_id}': "
            f"{reason}"
        )


def repository_head() -> str | None:
    """The commit the checkout is at: the head a run's published binary comes from.

    A run's numbers can only be traced to a build if the run says which build it expected. The
    harness runs from the checkout that builds the binary, so that checkout's head is the default;
    a host without git records no expected head, and the report then compares nothing rather than
    claiming a match (#1166).
    """
    result = subprocess.run(
        ["git", "-C", str(REPOSITORY), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    commit = result.stdout.strip()
    return commit if result.returncode == 0 and commit else None


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", default=str(SWEBENCH_DIR / "run.json"))
    parser.add_argument(
        "--work-dir",
        default=str(SWEBENCH_DIR / "runs"),
        help="parent of the run working trees (default: eval/swebench/runs, which is committed)",
    )
    parser.add_argument("--summary-dir", default=str(SWEBENCH_DIR))
    parser.add_argument("--run-id", default="swebench-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    parser.add_argument("--arm", choices=("lunate", "baseline", "freehand", "merge", "all"), default="all")
    parser.add_argument("--lunate-bin", help="self-contained linux-x64 Lunate executable")
    parser.add_argument(
        "--lunate-home",
        help=(
            "directory whose settings.json and providers.json the adapter copies into each "
            "instance's LUNATE_HOME (the tool-on arm's optional tools and usages)"
        ),
    )
    parser.add_argument("--adapter", default=str(ADAPTER), help="adapter entry point (tests may supply a fake)")
    parser.add_argument("--mini-extra", default=None, help="mini-extra executable (baseline arm)")
    parser.add_argument("--eval-python", default=sys.executable, help="interpreter with the official swebench package")
    parser.add_argument("--docker", default="docker")
    parser.add_argument("--limit", type=int, help="run only the first N instances (smoke runs)")
    parser.add_argument("--resume", action="store_true", help="reuse completed Lunate instance runs")
    parser.add_argument(
        "--expect-head",
        metavar="COMMIT",
        help=(
            "commit the run's Lunate binary is expected to have been published from, compared with "
            "the build each arm recorded and flagged in the report when it differs (default: the "
            "checkout's HEAD)"
        ),
    )
    parser.add_argument("--keep-images", action="store_true", help="do not remove an instance image afterwards")
    return parser.parse_args(argv)


def adapter_command(
    definition: dict,
    instance_id: str,
    model: dict,
    remaining: float,
    output_dir: Path,
    lunate_home: str | None = None,
) -> list[str]:
    limits = arm_limits(definition, model)
    command = [
        sys.executable,
        str(Path(definition["_adapter"]).resolve()),
        "--instance",
        instance_id,
        "--model",
        arm_chat_model(model),
        "--lunate-bin",
        str(Path(definition["_lunate_bin"]).resolve()),
        "--eval-python",
        definition["_eval_python"],
        "--docker",
        definition["_docker"],
        "--dataset-name",
        definition["dataset"],
        "--split",
        definition["split"],
        "--output-dir",
        str(output_dir),
        "--run-id",
        f"{arm_id(model)}-{safe(instance_id)}",
        "--arm",
        arm_id(model),
        "--evaluate",
        "always",
        "--max-cost",
        f"{remaining:.4f}",
        "--max-time",
        str(limits["maxTimeSeconds"]),
        "--max-steps",
        str(limits["maxSteps"]),
        "--max-workers",
        "1",
        "--timeout",
        str(limits["instanceTimeoutSeconds"]),
    ]
    if lunate_home is None:
        lunate_home = definition.get("_lunate_home")
    if lunate_home:
        command += ["--lunate-home", lunate_home]
    # The arm's framing and tool selection are its prompt and its product flags; an arm that names
    # neither passes neither, so the off control keeps the bare issue and the product's full set.
    framing = arm_framing(model)
    if framing:
        command += ["--framing", str((Path(definition["_config_dir"]) / framing).resolve())]
    tools = arm_tools_flag(model)
    if tools:
        command += ["--tools", tools]
    for name in (*arm_credentials(model), "DOTNET_EnableWriteXorExecute"):
        if os.environ.get(name):
            command += ["--env", name]
    return command


def write_home(work_root: Path, model: dict, files: dict[str, dict]) -> Path:
    """Write one arm's prepared home into the run tree that is committed."""
    home = work_root / "lunate-home" / arm_id(model)
    home.mkdir(parents=True, exist_ok=True)
    for name, payload in files.items():
        (home / name).write_text(
            json.dumps(payload, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
    return home


def with_print_overlay(model: dict, files: dict[str, dict]) -> dict[str, dict]:
    """Add the print overlay's settings row to a prepared home when the arm names it."""
    if arm_print_overlay(model):
        settings = files.setdefault("settings.json", {"schemaVersion": 2})
        settings["printOverlay"] = True
    return files


def write_decision_home(work_root: Path, model: dict) -> Path:
    """Render the decision arm's prepared home from its definition."""
    return write_home(work_root, model, with_print_overlay(model, decision_home_files(model)))


def write_semantic_search_home(work_root: Path, model: dict) -> Path:
    """Render the semantic-search-on arm's prepared home from its definition."""
    return write_home(work_root, model, with_print_overlay(model, semantic_search_home_files(model)))


def write_print_overlay_home(work_root: Path, model: dict) -> Path:
    """Render the print-overlay arm's prepared home: the row, and nothing else."""
    return write_home(work_root, model, print_overlay_home_files(model))


def write_local_home(work_root: Path, model: dict) -> Path:
    """Render a local arm's prepared home: settings plus a model catalog entry, no credential."""
    return write_home(work_root, model, local_home_files(model))


def write_prompt_class_home(work_root: Path, model: dict) -> Path:
    """Render a prompt-class arm's prepared home: the class on the chat profile."""
    return write_home(work_root, model, prompt_class_home_files(model))


def arm_home(work_root: Path, model: dict) -> Path | None:
    """The prepared home an arm needs, or None for the arms that run at the product defaults."""
    if is_local_arm(model):
        return write_local_home(work_root, model)
    if decision_model_id(model) is not None:
        return write_decision_home(work_root, model)
    if semantic_search_enabled(model):
        return write_semantic_search_home(work_root, model)
    if arm_prompt_class(model):
        return write_prompt_class_home(work_root, model)
    if arm_print_overlay(model):
        return write_print_overlay_home(work_root, model)
    return None


def read_lunate_row(
    definition: dict, instance_id: str, model: dict, work_root: Path, run_dir: Path, returncode: int
) -> dict:
    run_json = {}
    if (run_dir / "run.json").is_file():
        run_json = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    decision_model = decision_model_id(model)
    totals = trajectory_totals(
        run_dir / instance_id / "trajectory.jsonl", decision_model, embeddings_model_id(model)
    )
    spend = arm_instance_spend(
        model, totals, lunate_price(model, definition), declared_role_prices(model)
    )
    counts = official_counts(run_dir)
    instance = (run_json.get("instances") or [{}])[0]
    exit_code = int(instance.get("exitCode", returncode))
    has_patch = bool(instance.get("hasPatch"))
    exit_file = run_dir / instance_id / "exit-code"
    exit_file_present = instance.get("hasExitCodeFile") is True or exit_file.is_file()
    # The adapter records the classification; a run written before it did is classified from the
    # same evidence here, so an old run tree reads honestly too (#1131). An instance with no
    # session is an infrastructure failure even when the adapter recorded only exit 2 (#1205), and
    # a signal exit with no exit-code file and no patch is a kill mid-run (#1242).
    trajectory = run_dir / instance_id / "trajectory.jsonl"
    infra = instance.get("infraFailure") or instance_infra_failure(
        trajectory, run_dir / instance_id / "lunate.log"
    )
    if infra is None:
        infra = signal_failure(
            exit_code=exit_code,
            exit_file_present=exit_file_present,
            has_patch=has_patch,
            terminal_event=totals.get("terminalEvent"),
            source="exit",
        )
    if infra is None:
        infra = no_session_failure(
            steps=totals["usageRecords"],
            run_started=totals.get("runStarted", False),
            terminal_event=totals.get("terminalEvent"),
            limit=totals.get("limit"),
        )
    failure = instance.get("failure")
    if infra is not None:
        # A provider wall is not an instance that produced no patch, so it replaces the exit code
        # and the empty-patch reason on the row.
        failure = infra_failure_text(infra)
    elif failure is None and totals.get("limit") and totals["limit"].get("kind") == "cost":
        failure = f"cost limit ({totals['limit'].get('spendUsd')} of {totals['limit'].get('maxCostUsd')})"
    elif failure is None and exit_code != 0:
        failure = f"exit {exit_code}"
    elif failure is None and not has_patch:
        failure = "empty patch"
    elif failure is None and counts is None:
        failure = "official evaluation missing"
    elif failure is None and instance_id not in (counts.get("resolvedIds") or []):
        failure = "unresolved"
    return {
        "instanceId": instance_id,
        "exitCode": exit_code,
        "hasExitCodeFile": exit_file_present,
        "completed": exit_code == 0 and instance.get("collectorExitCode") in (None, 0),
        "hasPatch": has_patch,
        "resolved": bool(counts and instance_id in (counts.get("resolvedIds") or [])),
        "spendUsd": spend,
        "steps": totals["steps"],
        "decisionSteps": totals["decisionSteps"],
        "semanticSearchCalls": totals["semanticSearchCalls"],
        "embeddingCalls": totals["embeddingCalls"],
        "framing": arm_framing(model),
        "tools": arm_tools(model),
        "printOverlay": arm_print_overlay(model),
        "promptClass": arm_prompt_class(model),
        "seconds": elapsed_seconds(instance.get("startedAt"), instance.get("finishedAt")),
        "lunateVersion": instance.get("lunateVersion"),
        "inputTokens": totals["inputTokens"],
        "outputTokens": totals["outputTokens"],
        "phases": totals["phases"],
        "editSteps": totals["editSteps"],
        "failedEditSteps": totals["failedEditSteps"],
        "limit": totals.get("limit"),
        "terminalEvent": totals.get("terminalEvent"),
        "runStarted": totals.get("runStarted", False),
        "failure": failure,
        "infraFailure": infra,
        "collectorExitCode": instance.get("collectorExitCode"),
        "collectorTraceback": instance.get("collectorTraceback"),
        "workDir": evidence_path(run_dir, work_root),
    }


def run_lunate_instance(
    definition: dict, instance_id: str, model: dict, work_root: Path, remaining: float
) -> dict:
    run_root = work_root / "lunate"
    run_root.mkdir(parents=True, exist_ok=True)
    home = None
    if not definition.get("_lunate_home"):
        prepared = arm_home(work_root, model)
        home = str(prepared) if prepared else None
    command = adapter_command(definition, instance_id, model, remaining, run_root, home)
    env = os.environ.copy()
    if platform.machine() not in ("x86_64", "AMD64"):
        env["DOTNET_EnableWriteXorExecute"] = "0"
    log = work_root / "logs" / f"lunate-{arm_id(model)}-{safe(instance_id)}.log"
    result = run_command(command, cwd=REPOSITORY, env=env, log=log)
    run_dir = run_root / f"{arm_id(model)}-{safe(instance_id)}"
    return read_lunate_row(definition, instance_id, model, work_root, run_dir, result.returncode)


def run_arm(
    definition: dict, subset: list[str], arm: str, work_root: Path, initial_spent: float = 0.0
) -> dict:
    if arm == "lunate":
        tools = {"lunate"}
    elif arm == "freehand":
        tools = {"freehand"}
    else:
        # The baseline pass runs every non-Lunate baseline arm, so mini-swe-agent and FreeHand
        # share the same instances, models and cap.
        tools = {"mini-swe-agent", "freehand"}
    # The arms are data: the run executes exactly the entries whose tool this arm runs, so two
    # budget arms and one baseline are three independent rows rather than a tier grid.
    models = [model for model in definition["models"] if arm_tool(model) in tools]
    if not models:
        # A pinned definition may name no arm for this tool — the framed comparison names three
        # Lunate arms and is read against a committed baseline — so the arm is a complete, empty
        # pass rather than a loop that pulls or removes an image for instances it has no arm for.
        return {
            "runId": definition["_run_id"],
            "arm": arm,
            "startedAt": definition["_started_at"],
            "finishedAt": utc_now(),
            "dataset": definition["dataset"],
            "split": definition["split"],
            "subset": subset,
            "maxCostUsd": float(definition["limits"]["maxCostUsd"]),
            "arms": [],
            "total": len(subset),
            "totalSpendUsd": round(initial_spent, 6),
            "pricedSpendUsd": round(initial_spent, 6),
            "unpricedInstances": [],
            "capBasis": "all rows priced",
            "capReached": False,
            "failed": False,
            "complete": True,
            "shortArms": [],
            "infraFailure": None,
            "infrastructureFailures": [],
            "balance": definition.get("_balance") or [],
            "expectedHead": definition.get("_expected_head"),
            "hostArchitecture": platform.machine(),
        }
    if subset:
        for model in models:
            if semantic_search_enabled(model):
                preflight_semantic_search(definition, model, subset[0], work_root)
    cap = float(definition["limits"]["maxCostUsd"])
    spent = initial_spent
    arms = []
    rows_by_arm = {arm_id(model): [] for model in models}
    cap_reached = False
    unknown_spend = False
    priced_rows = 0
    infra_failure = None
    def runner_for(model: dict):
        tool = arm_tool(model)
        if tool == "lunate":
            return run_lunate_instance
        if tool == "freehand":
            return run_freehand_instance
        return run_baseline_instance

    for instance_id in subset:
        if spent >= cap:
            cap_reached = True
            break
        rows_by_model: dict[str, dict] = {}
        pending: list[dict] = []
        arm_root = work_root / ("lunate" if arm == "lunate" else "baseline")
        for model in models:
            run_dir = arm_root / f"{arm_id(model)}-{safe(instance_id)}"
            if arm == "lunate" and definition.get("_resume") and (run_dir / "run.json").is_file():
                rows_by_model[arm_id(model)] = read_lunate_row(
                    definition, instance_id, model, work_root, run_dir, 0
                )
            else:
                if run_dir.exists():
                    shutil.rmtree(run_dir)
                pending.append(model)
        if pending:
            remaining = max(cap - spent - sum(row["spendUsd"] or 0.0 for row in rows_by_model.values()), 0.0)
            per_model = remaining / len(pending)
            with ThreadPoolExecutor(max_workers=len(pending)) as executor:
                futures = [
                    executor.submit(
                        runner_for(model), definition, instance_id, model, work_root, per_model
                    )
                    for model in pending
                ]
                for model, future in zip(pending, futures):
                    rows_by_model[arm_id(model)] = future.result()
        rows = [rows_by_model[arm_id(model)] for model in models]
        for row in rows:
            if row.get("spendUsd") is None:
                unknown_spend = True
            else:
                spent += row["spendUsd"]
                priced_rows += 1
        for model, row in zip(models, rows):
            rows_by_arm[arm_id(model)].append(row)
        # A provider billing/auth wall ends the arm where it happened: the rows of this instance
        # are the ones already in flight, and no further instance starts, so the rest of the
        # sample leaves no 0-step rows behind (#1131).
        for model, row in zip(models, rows):
            failure = row.get("infraFailure")
            if is_provider_wall(failure):
                provider = provider_preset(arm_chat_model(model))
                infra_failure = {
                    "kind": failure.get("kind"),
                    "status": failure.get("status"),
                    "message": failure.get("message"),
                    "remaining": balance_remaining(definition, provider),
                    "provider": provider,
                    "arm": arm_id(model),
                    "instanceId": row["instanceId"],
                }
                break
        if not definition.get("_keep_images"):
            image = instance_image(instance_id)
            subprocess.run([definition["_docker"], "rmi", "-f", image], capture_output=True, text=True, check=False)
        if infra_failure is not None:
            break
        if unknown_spend:
            # An unpriced row ends the arm, but it is an accounting stop, not the cap: the cap flag
            # is set only where priced spend reached it (#1132).
            break
    for model in models:
        arm_summary = summarize_arm(
            arm, model["tier"], arm_chat_model(model), rows_by_arm[arm_id(model)]
        )
        if model.get("arm"):
            # Two arms can share a tool and a tier, so the definition's own arm name travels with
            # the numbers; a definition without arm names keeps its tool and tier identifiers.
            arm_summary["armId"] = arm_id(model)
        arm_summary["tool"] = arm_tool(model)
        # The build the arm's rows recorded, and whether it is the head the run expected: the
        # numbers above are only traceable when the report says which binary produced them.
        arm_summary["build"] = build_record(
            rows_by_arm[arm_id(model)], definition.get("_expected_head")
        )
        # The framing, the tool selection and the print overlay decide what the arm's numbers
        # mean, so they travel with them; an unframed, unrestricted, overlay-off arm records
        # none/all/off rather than nothing.
        arm_summary["framing"] = arm_framing(model)
        arm_summary["tools"] = arm_tools(model)
        arm_summary["printOverlay"] = arm_print_overlay(model)
        arm_summary["promptClass"] = arm_prompt_class(model)
        if semantic_search_enabled(model):
            arm_summary["semanticSearch"] = "on"
            arm_summary["embeddingsModel"] = embeddings_model_id(model)
        elif model.get("semanticSearch") == "off":
            arm_summary["semanticSearch"] = "off"
        if decision_model_id(model) is not None:
            # The prediction is filed under the chat model id; the advising model is recorded
            # beside it so the arm's two models travel with its numbers.
            arm_summary["decisionModel"] = decision_model_id(model)
            arm_summary["decisionLayer"] = model.get("decisionLayer")
        # The arm's own attempt count against the sample, so a run cannot present an arm that
        # stopped after one instance as a complete arm of the comparison.
        arm_summary["sampleSize"] = len(subset)
        shortfall = short_sample(arm_summary, len(subset))
        own_infra = infra_failure is not None and infra_failure.get("arm") == arm_id(model)
        infra_rows = arm_summary.get("infrastructureFailures") or []
        for item in infra_rows:
            item["arm"] = arm_summary.get("armId") or arm_summary["arm"]
        arm_summary["failed"] = shortfall is not None or own_infra or bool(infra_rows)
        arm_summary["shortfall"] = shortfall
        if own_infra:
            arm_summary["infraFailure"] = infra_failure
        arms.append(arm_summary)
    short_arms = [arm.get("armId") or arm["tier"] for arm in arms if arm.get("failed") and arm.get("shortfall") is not None]
    run_infra: list[dict] = []
    for arm_summary in arms:
        for item in arm_summary.get("infrastructureFailures") or []:
            if item not in run_infra:
                run_infra.append(item)
    failed = bool(short_arms) or infra_failure is not None or bool(run_infra)
    unpriced: list[str] = []
    for arm_summary in arms:
        for instance_id in arm_summary.get("unpricedInstances") or []:
            if instance_id not in unpriced:
                unpriced.append(instance_id)
    return {
        "runId": definition["_run_id"],
        "arm": arm,
        "startedAt": definition["_started_at"],
        "finishedAt": utc_now(),
        "dataset": definition["dataset"],
        "split": definition["split"],
        "subset": subset,
        "maxCostUsd": cap,
        "arms": arms,
        "total": len(subset),
        "totalSpendUsd": None if unknown_spend else round(spent, 6),
        # The priced rows alone, which is what the cap can be compared with when one row is not;
        # a run with no priced row has no priced spend to report, not a zero.
        "pricedSpendUsd": round(spent, 6) if priced_rows or spent else None,
        "unpricedInstances": unpriced,
        "capBasis": "priced rows only" if unpriced else "all rows priced",
        "capReached": cap_reached,
        "failed": failed,
        "complete": not failed,
        "shortArms": short_arms,
        "infraFailure": infra_failure,
        "infrastructureFailures": run_infra,
        "balance": definition.get("_balance") or [],
        # The head the run expected, so a later merge reads it from the run file rather than from
        # whatever checkout happens to re-merge the arm files.
        "expectedHead": definition.get("_expected_head"),
        # The line the paired gate is read against, and the paired verdict its arms produce. Both
        # travel in the run's own file as well as in the merged summary, so an arm file records
        # what its numbers mean without the other file.
        "reference": definition.get("reference"),
        "gate": print_overlay_gate(arms),
        "hostArchitecture": platform.machine(),
    }


def merged_balance_all(sources: list[dict]) -> list[dict]:
    """The pre-flight's records across every arm file, one per provider."""
    records: list[dict] = []
    seen: set[str] = set()
    for source in sources:
        for record in (source or {}).get("balance") or []:
            provider = record.get("provider")
            if provider in seen:
                continue
            seen.add(provider)
            records.append(record)
    return records


def merge(summary_dir: Path, run_id: str) -> dict:
    lunate = json.loads((summary_dir / f"{run_id}.lunate.json").read_text(encoding="utf-8"))
    baseline_path = summary_dir / f"{run_id}.baseline.json"
    baseline = json.loads(baseline_path.read_text(encoding="utf-8")) if baseline_path.is_file() else None
    freehand_path = summary_dir / f"{run_id}.freehand.json"
    freehand = (
        json.loads(freehand_path.read_text(encoding="utf-8"))
        if freehand_path.is_file()
        else None
    )
    # A baseline pass already carries every non-Lunate arm, FreeHand included; a separate freehand
    # pass file is merged only when the baseline file did not already carry it.
    if freehand and baseline and any(
        arm.get("tool") == "freehand" for arm in baseline.get("arms") or []
    ):
        freehand = None
    extras = [source for source in (baseline, freehand) if source]
    arms = list(lunate["arms"])
    for source in extras:
        arms += source["arms"]
    # The merged summary re-derives each arm's shortfall against the run's sample, so a merge over
    # arm files written before the marking existed still records a short arm as failed.
    sample = int(lunate["total"])
    # The head the run expected comes from the arm files, never from the checkout that re-merges
    # them: a re-merge after the run's docs commits still speaks about the build the run measured.
    expected_head = lunate.get("expectedHead") or next(
        (source.get("expectedHead") for source in extras if source.get("expectedHead")), None
    )
    short_arms = []
    run_infra: list[dict] = []
    for arm in arms:
        arm["attempted"] = int(arm.get("attempted") or arm.get("total") or 0)
        arm["sampleSize"] = sample
        shortfall = short_sample(arm, sample)
        rows = arm.get("instances") or []
        if rows:
            arm["infrastructureFailures"] = infrastructure_failures(rows)
            arm["infrastructureFailureCount"] = len(arm["infrastructureFailures"])
            infra_ids = {item["instanceId"] for item in arm["infrastructureFailures"]}
            arm["resolved"] = sum(
                1
                for row in rows
                if row.get("resolved") and row.get("instanceId") not in infra_ids
            )
            arm["unresolved"] = sum(
                1
                for row in rows
                if not row.get("resolved") and row.get("instanceId") not in infra_ids
            )
        arm["infrastructureFailures"] = arm_infrastructure_failures(arm)
        arm["infrastructureFailureCount"] = len(arm["infrastructureFailures"])
        infra_ids = {item["instanceId"] for item in arm["infrastructureFailures"]}
        rows = arm.get("instances") or []
        if rows:
            spend_per_resolved, steps_per_resolved = per_resolved_metrics(
                rows, int(arm.get("resolved") or 0), infra_ids
            )
        else:
            resolved = int(arm.get("resolved") or 0)
            spend = arm.get("spendUsd")
            steps = arm.get("steps")
            spend_per_resolved = (
                round(spend / resolved, 6)
                if resolved and isinstance(spend, (int, float)) and not isinstance(spend, bool)
                else None
            )
            steps_per_resolved = (
                round(steps / resolved, 6)
                if resolved and isinstance(steps, (int, float)) and not isinstance(steps, bool)
                else None
            )
        arm["spendPerResolved"] = spend_per_resolved
        arm["stepsPerResolved"] = steps_per_resolved
        arm["costPerResolvedUsd"] = spend_per_resolved
        for item in arm["infrastructureFailures"]:
            if item.get("arm") is None:
                item["arm"] = arm.get("armId") or arm["arm"]
            if item not in run_infra:
                run_infra.append(item)
        arm["failed"] = (
            shortfall is not None
            or arm.get("infraFailure") is not None
            or bool(arm["infrastructureFailures"])
        )
        arm["shortfall"] = shortfall
        arm["build"] = build_record(arm.get("instances") or [], expected_head)
        if shortfall:
            short_arms.append(arm.get("armId") or arm["tier"])
    infra = lunate.get("infraFailure") or next(
        (source.get("infraFailure") for source in extras if source.get("infraFailure")), None
    )
    failed = bool(short_arms) or infra is not None or bool(run_infra)
    totals = [lunate["totalSpendUsd"]]
    for source in extras:
        totals.append(source["totalSpendUsd"])
    total_spend = None if any(total is None for total in totals) else round(totals[-1], 6)
    # A run's priced spend is what its cap can be compared with; an arm file written before it was
    # recorded falls back to its total, which was already priced or unknown.
    priced_totals = [lunate.get("pricedSpendUsd", lunate["totalSpendUsd"])]
    for source in extras:
        priced_totals.append(source.get("pricedSpendUsd", source["totalSpendUsd"]))
    priced_spend = (
        None
        if any(total is None for total in priced_totals)
        else round(priced_totals[-1], 6)
    )
    unpriced: list[str] = []
    for source in (lunate, *extras):
        for instance_id in (source or {}).get("unpricedInstances") or []:
            if instance_id not in unpriced:
                unpriced.append(instance_id)
    for arm in arms:
        for instance_id in arm.get("unpricedInstances") or []:
            if instance_id not in unpriced:
                unpriced.append(instance_id)
    # A stored cap flag is a claim about spend, so the merged summary re-derives it from the priced
    # spend the arm files carry: a file written before this change set the flag when a row could
    # not be priced at all, and an unknown total cannot pay for the cap (#1132, #1135).
    cap = lunate.get("maxCostUsd")
    cap_reached = (
        isinstance(cap, (int, float))
        and not isinstance(cap, bool)
        and priced_spend is not None
        and priced_spend >= float(cap)
    )
    summary = {
        "schemaVersion": 1,
        "runId": run_id,
        "dataset": lunate["dataset"],
        "split": lunate["split"],
        "subset": lunate["subset"],
        "total": lunate["total"],
        "maxCostUsd": lunate["maxCostUsd"],
        "totalSpendUsd": total_spend,
        "pricedSpendUsd": priced_spend,
        "unpricedInstances": unpriced,
        # An unknown priced spend means a row could not be priced even when the arm file did not
        # name it, so the basis says so rather than claiming every row was priced.
        "capBasis": (
            "priced rows only" if unpriced or priced_spend is None else "all rows priced"
        ),
        "capReached": cap_reached,
        "failed": failed,
        "complete": not failed,
        "shortArms": short_arms,
        "infraFailure": infra,
        "infrastructureFailures": run_infra,
        "balance": merged_balance_all([lunate, *extras]),
        "expectedHead": expected_head,
        "reference": lunate.get("reference"),
        "gate": print_overlay_gate(arms),
        "arms": arms,
        "lunate": {"startedAt": lunate["startedAt"], "finishedAt": lunate["finishedAt"]},
        "baseline": (
            {"startedAt": baseline["startedAt"], "finishedAt": baseline["finishedAt"]}
            if baseline
            else None
        ),
    }
    summary_path = summary_dir / "summary.json"
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8", newline="\n")
    (summary_dir / "summary.md").write_text(render_markdown(summary), encoding="utf-8", newline="\n")
    return summary


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    config_path = Path(args.config)
    definition = load_definition(config_path)
    subset = load_subset(config_path.parent / definition["instancesFile"])
    if args.limit:
        subset = subset[: args.limit]
    if args.arm in ("lunate", "all") and not args.lunate_bin:
        print("swebench-run: --lunate-bin is required for the lunate arm", file=sys.stderr)
        return 2
    if args.arm in ("baseline", "all"):
        definition["_mini_extra"] = args.mini_extra or shutil.which("mini-extra") or "mini-extra"
    definition.update(
        {
            "_run_id": args.run_id,
            "_subset": subset,
            "_started_at": utc_now(),
            "_config_dir": str(config_path.parent.resolve()),
            "_lunate_bin": args.lunate_bin,
            "_lunate_home": args.lunate_home,
            "_eval_python": args.eval_python,
            "_docker": args.docker,
            "_adapter": args.adapter,
            "_resume": args.resume,
            "_keep_images": args.keep_images,
        }
    )
    work_root = Path(args.work_dir).resolve() / args.run_id
    work_root.mkdir(parents=True, exist_ok=True)
    summary_dir = Path(args.summary_dir).resolve()
    summary_dir.mkdir(parents=True, exist_ok=True)
    failed = False
    infra_failure = None
    infrastructure_failures_found: list[dict] = []
    lunate_models = [model for model in definition["models"] if arm_tool(model) == "lunate"]
    spends = args.arm in ("lunate", "baseline", "freehand", "all") and bool(subset)
    if spends:
        # The head the run's binary is expected to come from: the commit the operator names, else
        # the checkout the harness runs from. A merge pass re-reads it from the arm files instead.
        definition["_expected_head"] = args.expect_head or repository_head()
    if args.arm == "baseline":
        spending_tools = {"mini-swe-agent", "freehand"}
    elif args.arm == "freehand":
        spending_tools = {"freehand"}
    elif args.arm == "lunate":
        spending_tools = {"lunate"}
    else:
        spending_tools = None
    spending_models = (
        [
            model
            for model in definition["models"]
            if spending_tools is None or arm_tool(model) in spending_tools
        ]
        if spends
        else []
    )
    if spends:
        # The price check covers the whole definition, whatever --arm selects: a definition with
        # an unpriceable arm is broken configuration, and a baseline-only pass over it would start
        # against a model the same file says it cannot price (#1132). It is local and names an
        # unpriced model before the balance guard contacts a provider.
        try:
            preflight_pricing(definition, definition["models"], work_root)
        except PreflightError as error:
            print(f"swebench-run: {error}", file=sys.stderr)
            return 1
        # A local endpoint that cannot answer is an infrastructure failure before any image is
        # pulled or instance starts; any HTTP response counts as reachable.
        try:
            preflight_endpoints(definition, definition["models"], work_root)
        except PreflightError as error:
            print(f"swebench-run: {error}", file=sys.stderr)
            return 1
    if spending_models:
        # A container name left by an earlier run is detected before the sample starts: the check
        # is local and cheap and stops the run by name and container id instead of failing one
        # instance mid-sample (#1205).
        try:
            preflight_containers(definition, subset, spending_models, work_root)
        except ContainerPreflightError as error:
            print(f"swebench-run: {error}", file=sys.stderr)
            return 1
        # The balance guard asks only the providers this pass spends with, and runs before the
        # collector preflight pulls an image: a provider that cannot cover the cap is the cheapest
        # thing to find out (#1131).
        try:
            definition["_balance"] = preflight_balance(definition, spending_models, work_root)
        except PreflightError as error:
            print(f"swebench-run: {error}", file=sys.stderr)
            return 1
    if args.arm in ("lunate", "all") and lunate_models:
        # The collector every Lunate instance writes is proven on the interpreters the sample's
        # images run before the first instance spends; a baseline or merge pass writes none.
        try:
            preflight_collector(definition, subset, lunate_models[0], work_root)
        except PreflightError as error:
            print(f"swebench-run: {error}", file=sys.stderr)
            return 1
    if args.arm in ("lunate", "all"):
        try:
            arm = run_arm(definition, subset, "lunate", work_root)
        except PreflightError as error:
            print(f"swebench-run: {error}", file=sys.stderr)
            return 1
        (summary_dir / f"{args.run_id}.lunate.json").write_text(
            json.dumps(arm, indent=2) + "\n", encoding="utf-8", newline="\n"
        )
        previous_spent = arm["totalSpendUsd"]
        failed = failed or bool(arm.get("failed"))
        infra_failure = arm.get("infraFailure") or infra_failure
        infrastructure_failures_found = arm.get("infrastructureFailures") or infrastructure_failures_found
    else:
        lunate_path = summary_dir / f"{args.run_id}.lunate.json"
        if lunate_path.is_file():
            recorded = json.loads(lunate_path.read_text(encoding="utf-8"))["totalSpendUsd"]
            previous_spent = float(recorded) if isinstance(recorded, (int, float)) else None
        else:
            previous_spent = 0.0
    if args.arm in ("baseline", "all"):
        if infra_failure is not None:
            # A billing/auth wall stops the run, not just its arm: the baseline behind it would
            # spend on the same wall and start instances after the stop (#1131).
            print(
                "swebench-run: the run stopped on a provider "
                f"{infra_failure.get('kind')} wall, so the baseline arm is not started",
                file=sys.stderr,
            )
        elif previous_spent is None:
            print(
                "swebench-run: the Lunate arm has an unpriced instance, so the cap cannot be "
                "certified; not starting the baseline",
                file=sys.stderr,
            )
        else:
            arm = run_arm(definition, subset, "baseline", work_root, initial_spent=previous_spent)
            (summary_dir / f"{args.run_id}.baseline.json").write_text(
                json.dumps(arm, indent=2) + "\n", encoding="utf-8", newline="\n"
            )
            failed = failed or bool(arm.get("failed"))
            infra_failure = arm.get("infraFailure") or infra_failure
            infrastructure_failures_found = (
                arm.get("infrastructureFailures") or infrastructure_failures_found
            )
    if args.arm == "freehand":
        if infra_failure is not None:
            print(
                "swebench-run: the run stopped on a provider "
                f"{infra_failure.get('kind')} wall, so the freehand arm is not started",
                file=sys.stderr,
            )
        elif previous_spent is None:
            print(
                "swebench-run: the Lunate arm has an unpriced instance, so the cap cannot be "
                "certified; not starting the freehand arm",
                file=sys.stderr,
            )
        else:
            arm = run_arm(definition, subset, "freehand", work_root, initial_spent=previous_spent)
            (summary_dir / f"{args.run_id}.freehand.json").write_text(
                json.dumps(arm, indent=2) + "\n", encoding="utf-8", newline="\n"
            )
            failed = failed or bool(arm.get("failed"))
            infra_failure = arm.get("infraFailure") or infra_failure
            infrastructure_failures_found = (
                arm.get("infrastructureFailures") or infrastructure_failures_found
            )
    if args.arm in ("merge", "all"):
        summary = merge(summary_dir, args.run_id)
        failed = failed or bool(summary.get("failed"))
        infra_failure = summary.get("infraFailure") or infra_failure
        infrastructure_failures_found = (
            summary.get("infrastructureFailures") or infrastructure_failures_found
        )
    if failed:
        # A completed-but-failed run exits 1, not the usage error 2. An infrastructure failure
        # names its own wall rather than only the short arm it left behind (#1131).
        if infra_failure:
            print(
                f"swebench-run: the run stopped on a provider {infra_failure.get('kind')} wall "
                f"(HTTP {infra_failure.get('status')}) in arm '{infra_failure.get('arm')}' on "
                f"'{infra_failure.get('instanceId')}': {infra_failure.get('message')}; no further "
                "instance started and the summary records the run as failed",
                file=sys.stderr,
            )
        elif infrastructure_failures_found:
            names = ", ".join(
                f"'{item.get('instanceId')}' ({item.get('arm') or 'run'})"
                for item in infrastructure_failures_found
            )
            print(
                f"swebench-run: the run is incomplete: {len(infrastructure_failures_found)} "
                f"instance(s) ended as infrastructure failures: {names}; the summary records it "
                "as incomplete",
                file=sys.stderr,
            )
        else:
            print(
                "swebench-run: an arm attempted fewer instances than the run's sample, so the run "
                "is not a complete comparison; the summary records it as failed",
                file=sys.stderr,
            )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
