## Context

`swebench_execution.container_name(instance_id, run_id)` built
`lunate-swebench-{safe(instance_id)}-{run_id}` and cut the result at 63 characters. The run id
carried the arm and, for a Lunate arm, the sanitized instance id again. For long instance ids the
prefix plus instance already consumed nearly the whole limit, so the cut landed inside the arm
suffix: `lunate-small-class-gpt-6-luna` and `freehand-gpt-6-luna` both became
`lunate-swebench-matplotlib__matplotlib-20488-...`. The stale-container pre-flight compares these
computed names and refuses a collision, so the truncation stopped every long-instance arm before
any model call.

## Goals / Non-Goals

**Goals:**

- Make sample and pre-flight names unique across every arm/instance pair after truncation while
  staying within 63 characters.
- Keep the readable instance id as the name head and make the name stable for the same
  (instance, arm, model).
- Keep #1239's report-only stale-container pre-flight and never-touch-other-containers rule.

**Non-Goals:**

- No product code, loop, protocol, dependency or public API changes.
- No change to the stale-container pre-flight's report-only behaviour or its refusal of a
  genuine collision.

## Decisions

- **Hash component the cap cannot eat.** `container_name(instance_id, arm, model)` builds the
  name as `<prefix><instance-head>-<digest>` where `<digest>` is a fixed 10 lowercase hex
  characters of SHA-256 over the full instance id, arm and model, and the instance head is
  truncated only to the room left after reserving the full digest. Because the digest is always
  present, the 63-character cap can only shorten the readable head, never the identity.
  `preflight_container_name` uses the same rule with the distinct `lunate-preflight-` prefix, so
  a pre-flight name remains provably distinct from every run name. The digest includes the full
  instance id so two long instance ids sharing a truncated head also cannot collide.
- **Stable, attributable names.** The digest is a pure function of (instance, arm, model) and raw
  text is hashed before sanitization/truncation, so repeated computations and both sides of the
  pre-flight compare the same name. The readable instance head keeps names recognisable in
  `podman ps`.
- **Carry the arm to the adapter.** The orchestrator already passes the model to the adapter via
  `--model`; `adapter_command` also passes `--arm <arm-id>`. Direct adapter invocations without
  `--arm` fall back to their `--run-id` as the arm identity. FreeHand passes the same arm id and
  chat model to `container_name`. `swebench_containers.run_container_name` delegates to the same
  call, so the pre-flight and the actual container agree.
- **Keep the collision check as defense in depth.** `preflight_containers` still compares every
  computed name after truncation and refuses any collision with both names; with unique names a
  reported hit now means a real stale container or a genuine collision.

## Risks / Trade-offs

- [10 hex characters is 40 bits] -> For a single run's at most a few hundred instances and arms
  the collision probability is negligible, and the readable instance head already keeps names
  visually distinct; 10 characters leaves enough room for the longest committed instance ids
  without shortening their head.
- [Adapter tests call the adapter without `--arm`] -> They remain valid by using `--run-id` as
  the arm identity, while the orchestrator always supplies `--arm`; production names therefore
  always hash the real arm and model.

## Intent decisions (grill-me)

- **Should the hash cover only arm and model, or the instance too?** Cover the full instance id
  too: a long instance id whose readable head is shortened could otherwise collide with another
  long id under the same arm. The hash is still a short hash of the arm/model identity and full
  instance, and is stable for the same (instance, arm, model).
- **How wide should the hash be?** 10 hex characters (40 bits), fixed width and separated from
  the head by `-`, leaving at least 33 readable head characters for every committed instance while
  keeping collisions negligible.
- **How does the adapter learn the arm?** Add an optional `--arm` flag passed by the orchestrator;
  direct adapter invocations fall back to their unique `--run-id`. FreeHand already has the arm id
  and chat model in the model definition.
- **Does the stale-container pre-flight change?** No; it stays report-only and still refuses a
  collision if one is ever computed, but unique naming means a reported hit is a real stale
  container.
- **Does this need an ADR?** No; it is an eval-harness naming fix inside the existing
  `benchmark-harness` contract.

## Open Questions

None.
