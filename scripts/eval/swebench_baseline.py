"""The mini-swe-agent baseline arm of the pinned SWE-bench run."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from swebench_infra import infra_failure_text, no_session_failure, signal_failure
from swebench_process import instance_image, run_command, safe, utc_now
from swebench_pricing import baseline_registry_for
from swebench_run_support import arm_id, arm_limits, elapsed_seconds, evidence_path

REPOSITORY = Path(__file__).resolve().parents[2]
SWEBENCH_DIR = REPOSITORY / "eval" / "swebench"


def baseline_environment(definition: dict, model: dict) -> dict[str, str]:
    env = os.environ.copy()
    mapping = (definition.get("baseline", {}).get("env") or {}).get(model["id"], {})
    for target, source in mapping.items():
        value = os.environ.get(source)
        if value:
            env[target] = value
    env["MSWEA_COST_TRACKING"] = "default"
    # mini-swe-agent drives the container itself through the `docker` CLI (its DockerEnvironment's
    # `executable`, default `docker`), while this runner passes its engine only to its own pull/rmi
    # calls. Hand the arm the same engine, so `--docker podman` reaches it without a shim on PATH.
    env["MSWEA_DOCKER_EXECUTABLE"] = definition.get("_docker") or "docker"
    return env


def baseline_command(definition: dict, instance_id: str, model: dict, trajectory: Path, remaining: float) -> list[str]:
    """The mini-swe-agent invocation for one instance, with the run's prices wired in.

    The model alias comes from the run definition's `baseline.models` and must name the provider
    LiteLLM bills from the price map. LiteLLM bills a provider-stated `usage.cost` before it looks at
    the price map, and OpenCode Go states what it charged the prepaid balance there — zero inside the
    plan — so an `openai/`-aliased call prices at 0 and mini-swe-agent raises `Cost must be > 0.0`,
    aborting the instance and leaving the arm short of the sample. Run under LiteLLM's `opencode_go`
    provider instead (billed from the price map, like xai and perplexity) and the registry below
    prices every call, at the rate the Lunate arms' catalog charges for the same model.
    """
    baseline = definition["baseline"]
    alias = baseline["models"][model["id"]]
    # The committed registry, or the committed one merged with the arm's pinned 'pricing' entry, so
    # a price the run definition states is what LiteLLM bills rather than only what the pre-flight
    # reads (#1132).
    registry = baseline_registry_for(definition, Path(trajectory).parent).resolve()
    limits = arm_limits(definition, model)
    cost_limit = min(float(limits["maxCostUsd"]), remaining)
    command = [
        definition.get("_mini_extra") or "mini-extra",
        "swebench-single",
        "--subset",
        definition["dataset"],
        "--split",
        definition["split"],
        "--instance",
        instance_id,
        "--model",
        alias,
        "--yolo",
        "--exit-immediately",
        "-c",
        "swebench.yaml",
        "-c",
        str((SWEBENCH_DIR / "mini-swe-agent.yaml").resolve()),
        "-c",
        f"agent.step_limit={limits['maxSteps']}",
        "-c",
        f"agent.cost_limit={cost_limit:.4f}",
        "-c",
        f"model.litellm_model_registry={registry}",
        "-o",
        str(trajectory),
    ]
    api_base = (baseline.get("apiBase") or {}).get(model["id"])
    if api_base:
        command[command.index("-o") : command.index("-o")] = [
            "-c",
            f"model.model_kwargs.api_base={api_base}",
        ]
    return command


def baseline_spend(info: dict) -> float | None:
    """The baseline's own cost, or None when it carries no positive price."""
    stats = info.get("model_stats") or {}
    spend = stats.get("instance_cost")
    if isinstance(spend, (int, float)) and spend > 0:
        return float(spend)
    return None


def baseline_counts(work_root: Path, arm_prefix: str, instances: list[str]) -> dict | None:
    """The arm's official counts, summed over every per-instance report it wrote.

    mini-swe-agent runs one instance per invocation, so the official harness writes one
    ``*.<run-id>.json`` per instance whose ``dataset_instances`` is 1. Reading the latest file alone
    would report the arm as one instance however many it ran, so the counts are the sum over every
    report of the arm's own run ids: ``{arm_prefix}-{safe(instance)}`` for each instance the arm was
    given. Selecting by the whole run id keeps a prefix-related arm out of the sum — aggregating
    ``baseline-budget`` must not count a ``baseline-budget-plus`` arm's report.
    """
    run_ids = tuple(f".{arm_prefix}-{safe(instance)}.json" for instance in instances)
    summaries = sorted(path for path in work_root.glob("*.json") if path.name.endswith(run_ids))
    if not summaries:
        return None
    counts = {
        "resolved": 0,
        "unresolved": 0,
        "total": 0,
        "resolvedIds": [],
        "unresolvedIds": [],
    }
    for summary in summaries:
        results = json.loads(summary.read_text(encoding="utf-8"))
        counts["resolved"] += int(results.get("resolved_instances") or 0)
        counts["unresolved"] += int(results.get("unresolved_instances") or 0)
        counts["total"] += int(results.get("dataset_instances") or 0)
        for key, lane in (("resolved_ids", "resolvedIds"), ("unresolved_ids", "unresolvedIds")):
            for instance in results.get(key) or []:
                if instance not in counts[lane]:
                    counts[lane].append(instance)
    return counts


def run_baseline_instance(
    definition: dict, instance_id: str, model: dict, work_root: Path, remaining: float
) -> dict:
    baseline_root = work_root / "baseline"
    baseline_root.mkdir(parents=True, exist_ok=True)
    image = instance_image(instance_id)
    pull_log = work_root / "logs" / f"baseline-pull-{arm_id(model)}-{safe(instance_id)}.log"
    run_command(
        [definition["_docker"], "pull", "--platform", "linux/amd64", image],
        cwd=baseline_root,
        env=os.environ.copy(),
        log=pull_log,
        timeout=900,
    )
    trajectory = baseline_root / f"{arm_id(model)}-{safe(instance_id)}.traj.json"
    env = baseline_environment(definition, model)
    log = work_root / "logs" / f"baseline-{arm_id(model)}-{safe(instance_id)}.log"
    started = utc_now()
    limits = arm_limits(definition, model)
    try:
        result = run_command(
            baseline_command(definition, instance_id, model, trajectory, remaining),
            cwd=baseline_root,
            env=env,
            log=log,
            timeout=limits["instanceTimeoutSeconds"],
        )
    except subprocess.TimeoutExpired:
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(
            f"baseline timed out after {limits['instanceTimeoutSeconds']}s\n",
            encoding="utf-8",
            newline="\n",
        )
        result = subprocess.CompletedProcess(
            args=[], returncode=124, stdout="", stderr="baseline timed out"
        )
    finished = utc_now()
    info = {}
    if trajectory.is_file():
        info = json.loads(trajectory.read_text(encoding="utf-8")).get("info") or {}
    stats = info.get("model_stats") or {}
    spend = baseline_spend(info)
    exit_status = info.get("exit_status")
    submission = info.get("submission") or ""
    run_id = f"baseline-{arm_id(model)}-{safe(instance_id)}"
    predictions = baseline_root / f"{arm_id(model)}-{safe(instance_id)}.predictions.jsonl"
    prediction = {
        "instance_id": instance_id,
        "model_name_or_path": model["id"],
        "model_patch": submission,
    }
    predictions.write_text(json.dumps(prediction) + "\n", encoding="utf-8", newline="\n")
    eval_command = [
        definition["_eval_python"],
        "-m",
        "swebench.harness.run_evaluation",
        "--dataset_name",
        definition["dataset"],
        "--split",
        definition["split"],
        "--instance_ids",
        instance_id,
        "--predictions_path",
        str(predictions),
        "--max_workers",
        "1",
        "--run_id",
        run_id,
        "--timeout",
        str(limits["instanceTimeoutSeconds"]),
    ]
    eval_log = work_root / "logs" / f"baseline-eval-{arm_id(model)}-{safe(instance_id)}.log"
    eval_result = run_command(eval_command, cwd=baseline_root, env=os.environ.copy(), log=eval_log)
    counts = baseline_counts(
        baseline_root,
        f"baseline-{arm_id(model)}",
        definition.get("_subset") or [instance_id],
    )
    resolved = bool(counts and instance_id in (counts.get("resolvedIds") or []))
    failure = None
    if result.returncode != 0 or not trajectory.is_file():
        failure = "baseline run failed"
    elif exit_status and exit_status != "Submitted":
        failure = f"baseline {exit_status}"
    elif not submission:
        failure = "empty patch"
    elif eval_result.returncode != 0 or counts is None:
        failure = "official evaluation missing"
    elif not resolved:
        failure = "unresolved"
    steps = int(stats.get("api_calls") or 0)
    # mini-swe-agent's trajectory is one JSON result, not an event stream: a zero-call row is
    # no-session only when the run did not complete, so a completed zero-call row stays an arm
    # result (#1205).
    completed_run = (
        result.returncode == 0
        and trajectory.is_file()
        and exit_status == "Submitted"
    )
    infra_failure = signal_failure(
        exit_code=result.returncode,
        exit_file_present=False,
        has_patch=bool(submission),
        source="exit",
    )
    if infra_failure is None:
        infra_failure = no_session_failure(steps=steps, completed=completed_run)
    if infra_failure is not None:
        failure = infra_failure_text(infra_failure)
    return {
        "instanceId": instance_id,
        "exitCode": result.returncode,
        "completed": result.returncode == 0,
        "hasPatch": bool(submission),
        "resolved": resolved,
        "spendUsd": spend,
        "steps": steps,
        "decisionSteps": 0,
        "framing": None,
        "tools": None,
        "seconds": elapsed_seconds(started, finished),
        "inputTokens": 0,
        "outputTokens": 0,
        # mini-swe-agent writes no per-step stream this harness reads, so the arm has no phase
        # split and its token lanes stay unknown rather than a measured zero.
        "phases": None,
        "limit": None,
        "exitStatus": exit_status,
        "failure": failure,
        "infraFailure": infra_failure,
        "workDir": evidence_path(baseline_root, work_root),
    }
