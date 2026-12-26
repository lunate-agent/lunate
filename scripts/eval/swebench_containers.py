"""The container-name pre-flight: detect a stale sample container before the run starts.

An instance container's name is derived from its instance id and the adapter run id, so a
container left behind by an earlier run has the same name the next run will ask for. Docker only
reports that collision when the sample tries to start it; this check inspects every computed name
— each arm's run container and each semantic-search pre-flight container — before the first
instance and reports the stale name with its container id. It is report-only: it never removes,
stops or kills a container.
"""

from __future__ import annotations

import json
import os
import subprocess
from itertools import combinations
from pathlib import Path

from swebench_execution import container_name, preflight_container_name
from swebench_process import run_command, safe
from swebench_run_support import arm_id, arm_tool, semantic_search_enabled

ABSENT_MARKERS = ("no such container", "no such object", "no such image")


class ContainerPreflightError(RuntimeError):
    """A stale container, a name collision or an engine error found before the sample starts."""


def container_preflight_path(work_root: Path) -> Path:
    return work_root / "preflight" / "containers" / "containers.json"


def run_container_name(instance_id: str, arm: str, tool: str) -> str:
    """The container name the run itself asks the engine for."""
    if tool == "freehand":
        return container_name(instance_id, f"freehand-{arm}")
    return container_name(instance_id, f"{arm}-{safe(instance_id)}")


def container_checks(subset: list[str], models: list[dict]) -> list[dict]:
    """Every run and pre-flight container name this run is about to ask for."""
    checks: list[dict] = []
    for model in models:
        arm = arm_id(model)
        tool = arm_tool(model)
        if tool not in ("lunate", "freehand"):
            continue
        for instance_id in subset:
            checks.append(
                {
                    "kind": "run",
                    "arm": arm,
                    "instanceId": instance_id,
                    "name": run_container_name(instance_id, arm, tool),
                }
            )
        if tool == "lunate" and semantic_search_enabled(model) and subset:
            # The orchestrator preflights one arm on the first selected instance.
            instance_id = subset[0]
            checks.append(
                {
                    "kind": "preflight",
                    "arm": arm,
                    "instanceId": instance_id,
                    "name": preflight_container_name(
                        instance_id, f"{arm}-{safe(instance_id)}"
                    ),
                }
            )
    return checks


def container_name_collisions(checks: list[dict]) -> list[dict]:
    """Pairs of computed checks whose names are equal after truncation."""
    by_name: dict[str, list[dict]] = {}
    for check in checks:
        by_name.setdefault(check["name"], []).append(check)
    collisions: list[dict] = []
    for name, group in by_name.items():
        for first, second in combinations(group, 2):
            collisions.append({"name": name, "first": first, "second": second})
    return collisions


def collision_message(collisions: list[dict]) -> str:
    described = "; ".join(
        f"{collision['first']['kind']} container '{collision['first']['name']}' "
        f"(arm '{collision['first']['arm']}', instance '{collision['first']['instanceId']}') "
        f"collides with {collision['second']['kind']} container "
        f"'{collision['second']['name']}' (arm '{collision['second']['arm']}', "
        f"instance '{collision['second']['instanceId']}') after truncation"
        for collision in collisions
    )
    return described + "; name pre-flight containers distinctly from run containers"


def inspect_container(docker: str, name: str, work_root: Path, log: Path) -> tuple[str | None, str]:
    """The container id under ``name``, or None when absent; engine output for an error."""
    try:
        result = run_command(
            [docker, "container", "inspect", "--format", "{{.Id}}", name],
            cwd=work_root,
            env=os.environ.copy(),
            log=log,
            timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise ContainerPreflightError(
            f"container pre-flight could not run '{docker}': {error}"
        ) from error
    output = (result.stdout or "").strip()
    if result.returncode == 0:
        container_id = next((line.strip() for line in output.splitlines() if line.strip()), None)
        return container_id, ""
    detail = (result.stderr or result.stdout or "").strip()
    lowered = detail.lower()
    if any(marker in lowered for marker in ABSENT_MARKERS):
        return None, detail
    raise ContainerPreflightError(
        f"container pre-flight failed inspecting '{name}': {detail or f'exit {result.returncode}'}"
    )


def preflight_containers(
    definition: dict, subset: list[str], models: list[dict], work_root: Path
) -> list[dict]:
    """Check every computed container name, write the record and refuse a stale or collision."""
    checks = container_checks(subset, models)
    if not checks:
        return []
    collisions = container_name_collisions(checks)
    docker = definition.get("_docker") or "docker"
    records: list[dict] = []
    stale: list[dict] = []
    failure: ContainerPreflightError | None = None
    try:
        if collisions:
            raise ContainerPreflightError(collision_message(collisions))
        for check in checks:
            log = (
                work_root
                / "logs"
                / f"container-preflight-{safe(check['arm'])}-{safe(check['instanceId'])}.log"
            )
            container_id, _ = inspect_container(docker, check["name"], work_root, log)
            record = {
                "kind": check["kind"],
                "arm": check["arm"],
                "instanceId": check["instanceId"],
                "name": check["name"],
                "containerId": container_id,
                "stale": container_id is not None,
            }
            records.append(record)
            if container_id is not None:
                stale.append(record)
    except ContainerPreflightError as error:
        failure = error
    finally:
        path = container_preflight_path(work_root)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(
                {
                    "checked": len(records),
                    "stale": stale,
                    "containers": records,
                    **({"collisions": collisions} if collisions else {}),
                    **({"failure": str(failure)} if failure else {}),
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
            newline="\n",
        )
    if failure is not None:
        raise failure
    if stale:
        described = "; ".join(
            f"{'stale pre-flight container' if record['kind'] == 'preflight' else 'stale container'} "
            f"'{record['name']}' (container id {record['containerId']}) for "
            f"instance '{record['instanceId']}' in arm '{record['arm']}'"
            for record in stale
        )
        raise ContainerPreflightError(
            described + "; remove the stale container before the run starts"
        )
    return records
