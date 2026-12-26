## Context

The SWE-bench harness derives sample container names with `container_name(instance_id, run_id)`,
which sanitizes the instance id and truncates the full name to 63 characters. The semantic-search
pre-flight derived its name with the same helper and a `-preflight` suffix, then ran
`docker rm -f <name>` before probing. When the truncated run name already filled the limit, the
suffix was cut away and the pre-flight name equalled a live sample container name, so a second
invocation on the same host killed the first invocation's instance. The container-name pre-flight
added in #1206 is report-only and only checked Lunate run names, not pre-flight names.

The harness is Python eval tooling under `scripts/eval/`. Its current container-name pre-flight
inspects each computed name with the container engine and writes
`preflight/containers/containers.json`; the semantic-search pre-flight in
`swebench_preflight.py` starts one container per probe run and returns a result record to the
adapter.

## Goals / Non-Goals

**Goals:**

- Make the semantic-search pre-flight container name provably distinct from every sample container
  name the run will use, after truncation.
- Refuse any computed pre-flight/run name collision before the sample starts, naming both names.
- Extend the report-only container-name pre-flight to pre-flight names and make it report a stale
  container under one without removing it.
- Stop the semantic-search pre-flight from ever removing or killing a container by name; clear a
  timed-out container it created only by its recorded container id.

**Non-Goals:**

- No product code, loop, tool-contract, protocol or dependency changes.
- No live eval, container runtime or measured run.
- No change to how run containers themselves are named beyond reusing the same truncation rule.

## Decisions

- **Distinct prefix for pre-flight names.** Add `preflight_container_name(instance_id, run_id)`
  beside `container_name` in `swebench_execution.py`. It uses the prefix `lunate-preflight-`
  instead of `lunate-swebench-` and applies the same sanitization and 63-character truncation. The
  prefixes differ before the truncation cut, so the two name families cannot produce equal names
  for any instance or run id. Compared with hashing the suffix, this is readable and provably
  disjoint within the truncated portion.
- **Compare computed names after truncation.** Build one check list containing every sample
  container name the harness will use (Lunate and FreeHand) and each semantic-search pre-flight
  name for the first selected instance. Group checks by their truncated `name`; any group with more
  than one entry is a collision. Refuse it before any engine inspect, with both names and their arm
  and instance contexts in the message, and write the failure into `containers.json`. This check is
  a defense in depth even though the distinct prefix already prevents collisions.
- **Extend the report-only pre-flight to pre-flight names.** Each check records `kind` (`run` or
  `preflight`) beside arm, instance and name. Inspecting a pre-flight name that already exists
  produces a stale record with its container id and stops the run before any sample or pre-flight
  starts; the check itself still only inspects.
- **Never remove by name in the semantic-search pre-flight.** Before starting its container, the
  pre-flight inspects its distinct name and, if a container exists, leaves it untouched, writes
  the conflict and name/id into its report, and fails. Its `docker run` carries `--cidfile` so the
  container id from its own creation is recorded; on timeout it runs `docker kill <recorded id>`,
  never `docker rm -f <name>`. Normal completion still relies on Docker's own `--rm` for the
  container it started.
- **C4 component view (lightweight, ASCII).** The change stays inside one eval CLI container; the
  only boundary that matters is the harness modules and the container engine they call:

```text
+-------------------------------------------------------------+
| SWE-bench harness CLI (scripts/eval)                        |
|                                                             |
|  swebench_run.py  --loads definition-->  swebench_containers.py
|         |                                      |            |
|         | preflight before sample              | inspect name (report only)
|         v                                      v            |
|  swebench_preflight.py  --inspect/run/kill--> Container engine
|         |  distinct preflight name               (Docker/Podman) |
|         |  --cidfile records own container id                  |
|  swebench.py adapter  <-- run.json / probe evidence            |
+-------------------------------------------------------------+
```

  The container-name pre-flight reads names and reports; only the pre-flight's own container is
  created and, on timeout, killed by the id it recorded.

## Risks / Trade-offs

- [A pre-flight name prefix is longer than the sample prefix] -> Both are truncated to the same
  limit, and the prefixes differ inside the retained characters, so a name can be shorter but never
  equal to a sample name.
- [An existing container occupies a pre-flight name] -> The pre-flight refuses and names its id
  rather than clearing it by name; an operator removes the stale container, matching the stale
  sample-container behaviour.
- [`--cidfile` support on the engine] -> It is a standard Docker and Podman run option; if a fake
  engine in a test does not write it, cleanup records that no id was available rather than falling
  back to killing by name.
- [Collision test with a distinct prefix] -> The validation is tested by injecting a colliding
  pre-flight name into the pre-flight check so the refusal path is exercised even though the
  default naming scheme cannot collide.

## Migration Plan

Additive and internal to the eval harness: existing run definitions continue to produce the same
sample container names; only semantic-search pre-flight container names move to the new prefix. No
stored run data is rewritten.

## Intent decisions (grill-me)

- **Which names must be distinct?** Every sample container name the harness itself computes
  (Lunate arm/instance names and FreeHand arm/instance names) and each semantic-search pre-flight
  name for the selected instance, compared after the same 63-character truncation the run helper
  applies.
- **How is the pre-flight name made distinct?** A separate `lunate-preflight-` prefix inside the
  truncated portion; a hash or random suffix was rejected as unnecessary and less readable.
- **What happens when a container already holds the pre-flight name?** Leave it untouched and fail,
  naming the container name and id in `containers.json` for the orchestrator and in the adapter's
  pre-flight report; never remove or stop it by name.
- **How does a pre-flight clear a container it created?** It records its own container id with
  `--cidfile` and only kills that id on timeout; normal exit uses Docker's `--rm` for its own
  container.
- **Is the existing report-only container pre-flight changed into a remover?** No. It remains
  report-only and is extended to pre-flight names so a collision or stale pre-flight container is
  reported before anything runs.
- **Does this need a new ADR?** No. It is an eval-harness safety fix inside the existing
  `benchmark-harness` contract, not a product architecture decision.

## Open Questions

None.
