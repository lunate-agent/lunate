#!/usr/bin/env python3
"""Run Lunate on SWE-bench instances and hand the patches to the official evaluation.

The adapter is the reproducible entry point behind the SWE-bench claim: it starts the
official per-instance image, runs `lunate -p --json --yolo` in the image's `/testbed`,
keeps the event stream as the trajectory and the working-tree diff as the patch, then
invokes `swebench.harness.run_evaluation`. It never scores a run itself.

Prerequisites: Docker with a reachable daemon, a self-contained `linux-x64` Lunate
single-file build, a provider credential in the environment (unless a prepared home binds a local
model endpoint that needs no key), and (unless `--evaluate never`) the official `swebench` package
in `--eval-python`.

Examples:
  python3 scripts/eval/swebench.py --help

  python3 scripts/eval/swebench.py --dry-run \\
      --instance astropy__astropy-12907 \\
      --model deepseek/deepseek-v4.1-flash \\
      --lunate-bin artifacts/linux-x64/lunate

  python3 scripts/eval/swebench.py \\
      --instance astropy__astropy-12907 django__django-11099 \\
      --model deepseek/deepseek-v4.1-flash \\
      --lunate-bin artifacts/linux-x64/lunate \\
      --run-id verified-2026-11-08
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from swebench_artifacts import redact_tree, write_run_json
from swebench_collector_preflight import execute as execute_collector_preflight
from swebench_execution import (
    PATCH_COLLECTOR,
    evaluate,
    load_framing,
    run_instance,
    write_predictions,
)
from swebench_preflight import run_preflight
from swebench_support import (
    DEFAULT_DATASET,
    PUBLISH_COMMAND,
    AdapterError,
    check_binary,
    check_docker,
    check_official_harness,
    check_usage,
    copy_lunate_home,
    forwarded_environment,
    home_credentials,
    home_needs_no_credential,
    instance_image,
    load_dataset,
    normalize_tools,
    select_instances,
    semantic_search_probe_failure,
    semantic_search_refusal,
    semantic_search_tool_list_failure,
    utc_now,
)

__all__ = ["PATCH_COLLECTOR", "execute", "main", "parse_args"]


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run Lunate on SWE-bench instance images and call the official evaluation.",
        epilog=(
            "Prerequisites: Docker with a reachable daemon; a self-contained linux-x64 Lunate "
            "single-file build (publish with: " + PUBLISH_COMMAND + "); at least one provider "
            "credential in the environment, unless a prepared home binds a local model endpoint that "
            "needs no key; the official swebench package in --eval-python when "
            "evaluation runs. ProgramBench is not covered: its images have no git /testbed and its "
            "submission is a whole-codebase tarball scored by `programbench eval`."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--instance",
        action="append",
        default=[],
        metavar="ID",
        help="instance id to run (repeatable; required unless --dry-run)",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="run exactly one instance; evaluation defaults to never"
    )
    parser.add_argument("--model", metavar="ID", help="exact Lunate model id, passed to `lunate -p --model`")
    parser.add_argument(
        "--lunate-bin", metavar="PATH", help="self-contained linux-x64 single-file Lunate executable"
    )
    parser.add_argument(
        "--dataset-file",
        metavar="PATH",
        help="local SWE-bench JSON array or JSONL file (offline runs)",
    )
    parser.add_argument(
        "--dataset-name",
        default=DEFAULT_DATASET,
        metavar="NAME",
        help=f"official dataset name (default: {DEFAULT_DATASET})",
    )
    parser.add_argument("--split", default="test", metavar="SPLIT", help="dataset split (default: test)")
    parser.add_argument(
        "--output-dir",
        default="eval/runs/swebench",
        metavar="DIR",
        help="run root parent (default: eval/runs/swebench)",
    )
    parser.add_argument("--run-id", metavar="ID", help="run directory name (default: a UTC timestamp)")
    parser.add_argument(
        "--arm",
        metavar="ID",
        help="arm identity used in the container name (default: the run id)",
    )
    parser.add_argument(
        "--evaluate",
        choices=("auto", "always", "never"),
        help="evaluation mode; auto outside --dry-run, never inside it",
    )
    parser.add_argument(
        "--env",
        action="append",
        default=[],
        metavar="NAME",
        help="provider credential variable to forward by name (repeatable)",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=1800,
        metavar="SECONDS",
        help="container and official-test timeout (default: 1800)",
    )
    parser.add_argument(
        "--max-cost",
        type=float,
        metavar="USD",
        help="pass --max-cost to Lunate so one instance cannot spend past this amount",
    )
    parser.add_argument(
        "--max-time",
        type=int,
        metavar="SECONDS",
        help="pass --max-time to Lunate so one instance cannot run past this wall clock",
    )
    parser.add_argument(
        "--max-steps",
        type=int,
        metavar="N",
        help="pass --max-steps to Lunate so one run cannot exceed N model calls",
    )
    parser.add_argument(
        "--max-workers",
        type=int,
        default=1,
        metavar="N",
        help="official-evaluation workers (default: 1)",
    )
    parser.add_argument(
        "--eval-python",
        default=sys.executable,
        metavar="PYTHON",
        help="interpreter with the official swebench package (default: this Python)",
    )
    parser.add_argument(
        "--lunate-home",
        metavar="DIR",
        help=(
            "copy exactly DIR/settings.json and DIR/providers.json into the run's LUNATE_HOME so an "
            "arm can enable optional tools and bind usages (credentials stay environment-only)"
        ),
    )
    parser.add_argument(
        "--framing",
        metavar="PATH",
        help=(
            "prompt template whose text wraps the instance's problem statement, which replaces its "
            "{{problem_statement}} placeholder; without it the prompt is the bare issue text"
        ),
    )
    parser.add_argument(
        "--tools",
        metavar="LIST",
        help=(
            "comma-separated tool names passed to Lunate's own --tools selection, so the arm runs "
            "with exactly that tool set; without it Lunate composes its full set"
        ),
    )
    parser.add_argument("--docker", default="docker", metavar="PATH", help="Docker client (default: docker)")
    parser.add_argument(
        "--preflight",
        action="store_true",
        help=(
            "run the three semantic-search probes in the one --instance image with the prepared "
            "home, write each log and exit nonzero on the first failure instead of running the "
            "sample"
        ),
    )
    parser.add_argument(
        "--collector-preflight",
        action="store_true",
        help=(
            "execute the patch collector once in a container of each distinct python3 version "
            "among the --instance images, write collector-preflight.json and exit nonzero naming "
            "the version when one cannot run it; no model call, patch or prediction is produced"
        ),
    )
    parser.add_argument("--keep", action="store_true", help="keep the instance container for debugging")
    return parser.parse_args(argv)


def read_probe_text(preflight_dir: Path, name: str) -> str:
    """One preflight artifact's text, empty when Docker never produced it."""
    try:
        return (preflight_dir / name).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def preflight_failure(result: dict, preflight_dir: Path) -> str | None:
    """Why the three probes did not prove the tool, or None when all three passed.

    The binding probe must not be refused by the startup; the tool-list probe must name
    ``semantic_search``; the search probe must produce one call that returns a hit. The search's
    own error or empty result is passed through so an HTTP 400 or #1081's chunk failure is visible
    before spend.
    """
    conflict = result.get("containerConflict")
    if conflict:
        return str(conflict)
    probes = result.get("probes") or {}
    binding = probes.get("binding") or {}
    binding_log = read_probe_text(preflight_dir, str(binding.get("logPath", "")))
    refusal = semantic_search_refusal(binding_log)
    if refusal:
        return refusal
    if binding.get("exitCode") not in (0, 3, 4):
        return (
            f"the binding probe exited {binding.get('exitCode')} without composing the tool set"
        )
    tools = probes.get("tools") or {}
    tools_log = read_probe_text(preflight_dir, str(tools.get("logPath", "")))
    failure = semantic_search_tool_list_failure(tools_log)
    if failure:
        return failure
    search = probes.get("search") or {}
    search_log = read_probe_text(preflight_dir, str(search.get("logPath", "")))
    refusal = semantic_search_refusal(search_log)
    if refusal:
        return refusal
    search_output = read_probe_text(preflight_dir, str(search.get("outputPath", "")))
    failure = semantic_search_probe_failure(search_output)
    if failure:
        return failure
    return None


def execute(args: argparse.Namespace) -> int:
    check_usage(args)
    if args.collector_preflight:
        return execute_collector_preflight(args)
    # Both decide what the model is told and which tools it may call, so they are settled before
    # Docker or an image is touched: a framing that dropped the issue would still spend the run.
    args.tools = normalize_tools(args.tools)
    args.framing_text = load_framing(Path(args.framing)) if args.framing else None
    evaluate_mode = (
        "never" if (args.preflight or args.dry_run) else (args.evaluate or "auto")
    )
    run_id = args.run_id or "swebench-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    args.run_id = run_id
    args.arm = args.arm or run_id
    home = Path(args.lunate_home) if args.lunate_home else None
    # the home's own credential references come too: its provider is not the chat model's, and a
    # missing one leaves usages.embeddings un-bindable, so the on arm's startup refuses (#1035).
    # A prepared home binding a local model endpoint names no credential reference and needs none:
    # the product sends its foreign-endpoint placeholder, so no key is forwarded.
    home_names = home_credentials(home) if home else []
    allow_empty = home is not None and home_needs_no_credential(home)
    forwarded = forwarded_environment([*args.env, *home_names], allow_empty=allow_empty)
    args.lunate_bin = check_binary(args.lunate_bin)
    check_docker(args)
    records = load_dataset(args)
    selected = select_instances(records, args.instance)
    selected = [
        record if record.get("image") or record.get("docker_image") else {**record, "image": instance_image(record)}
        for record in selected
    ]
    check_official_harness(args, evaluate_mode)
    run_root = Path(args.output_dir).resolve() / run_id
    if run_root.exists() and any(run_root.iterdir()):
        raise AdapterError(f"run directory '{run_root}' already exists; pass a different --run-id")
    run_root.mkdir(parents=True, exist_ok=True)
    if home:
        copy_lunate_home(home, run_root)
    if args.preflight:
        instance = selected[0]
        instance_id = str(instance["instance_id"])
        preflight_dir = run_root / "preflight" / instance_id
        if home:
            copy_lunate_home(home, preflight_dir)
        print(f"semantic-search preflight: {instance_id} in {instance_image(instance)}", file=sys.stderr)
        result = run_preflight(args, instance, preflight_dir, forwarded)
        failure = preflight_failure(result, preflight_dir)
        if failure:
            print(
                f"swebench: semantic_search preflight failed for {instance_id}: {failure}",
                file=sys.stderr,
            )
            return 1
        print(
            f"semantic-search preflight passed for {instance_id}: {preflight_dir}",
            file=sys.stderr,
        )
        return 0
    (run_root / "dataset.json").write_text(
        json.dumps(selected, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    payload = {
        "runId": run_id,
        "startedAt": utc_now(),
        "dryRun": args.dry_run,
        "model": args.model,
        "dataset": args.dataset_name,
        "datasetFile": args.dataset_file,
        "split": args.split,
        "lunateBinary": str(args.lunate_bin),
        "forwardedEnvironment": sorted(forwarded),
        "evaluate": evaluate_mode,
        "maxCostUsd": args.max_cost,
        "maxTimeSeconds": args.max_time,
        "maxSteps": args.max_steps,
        "maxWorkers": args.max_workers,
        "lunateHome": args.lunate_home,
        "framing": args.framing,
        "tools": args.tools,
        "instances": [],
        "evaluation": {"requested": False},
    }
    print(f"run root: {run_root}", file=sys.stderr)
    results: list[dict] = []
    infra_failure = None
    for instance in selected:
        instance_id = str(instance["instance_id"])
        run_dir = run_root / instance_id
        run_dir.mkdir(parents=True, exist_ok=True)
        if home:
            copy_lunate_home(home, run_dir)
        print(f"running {instance_id} in {instance_image(instance)}", file=sys.stderr)
        result = run_instance(args, instance, run_dir, forwarded)
        results.append(result)
        payload["instances"].append(result)
        print(
            f"{instance_id}: exit={result['exitCode']} patch={result['hasPatch']} "
            f"trajectory={result['hasTrajectory']}",
            file=sys.stderr,
        )
        if result.get("infraFailure") and result["infraFailure"].get("kind") in (
            "billing",
            "auth",
        ):
            # A provider billing/auth wall ends the selection here: the instance in flight is
            # recorded, and no further instance starts (#1131). A no-session instance is recorded
            # on its own row and the selection continues, so the summary can count and name every
            # host loss (#1205).
            infra_failure = {**result["infraFailure"], "instanceId": instance_id}
            print(
                f"swebench: provider {infra_failure['kind']} error on {instance_id}: "
                f"{infra_failure['message']}; no further instance starts",
                file=sys.stderr,
            )
            break
    payload["infraFailure"] = infra_failure
    predictions = write_predictions(run_root, results, args.model)
    evaluation = {"requested": False, "reason": "evaluation disabled"}
    if evaluate_mode != "never":
        ids = [result["instanceId"] for result in results if result["hasPatch"]]
        if ids:
            evaluation = evaluate(args, run_root, predictions, run_root / "dataset.json", ids)
        else:
            evaluation = {"requested": False, "reason": "no non-empty patch to evaluate"}
    payload["evaluation"] = evaluation
    payload["finishedAt"] = utc_now()
    payload["secretsRedactedFiles"] = redact_tree(run_root, forwarded)
    write_run_json(run_root, payload)
    failed = [result for result in results if not result["completed"] or not result["hasTrajectory"]]
    if failed:
        details = []
        for item in failed:
            infra = item.get("infraFailure") or {}
            reason = (
                item.get("failure")
                or (f"provider {infra.get('kind')} error" if infra else f"exit {item['exitCode']}")
            )
            details.append(f"{item['instanceId']} ({reason})")
        print("failed instances: " + ", ".join(details), file=sys.stderr)
        return 1
    if args.dry_run and not all(result["hasPatch"] for result in results):
        print("dry run finished without a patch; see the trajectory and log", file=sys.stderr)
        return 1
    if evaluation.get("requested") and evaluation.get("exitCode", 1) != 0:
        print("official evaluation failed; see evaluation.log", file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        return execute(args)
    except AdapterError as error:
        print(f"swebench: {error}", file=sys.stderr)
        return 2 if str(error).startswith("usage:") else 1
    except (json.JSONDecodeError, OSError) as error:
        print(f"swebench: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
