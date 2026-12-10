"""The price of every model a run spends with, resolved before the first instance.

A published run has one cost cap, but the cap only means something when every model the harness
charges has a price: run ``1044-frontier-baseline`` met a model its baseline's cost model did not
carry, recorded the row as unpriced, and the summary reported the run as having reached its cap.
This module resolves a price for every model the definition names, whatever ``--arm`` selects — an
explicit ``pricing`` entry in the run definition first, the embedded catalog or the run's LiteLLM
price registry second — so a model with no price refuses the run by name instead of surfacing as an
accounting stop.

The prices are the ones the harness already charges at: a Lunate arm's row is priced from the
catalog's lane rates, and a baseline row from the registry LiteLLM bills from. A baseline alias a
definition pins is written into that registry, so the pin changes what the arm is billed rather than
only what the pre-flight reads. An embeddings model resolves like the other Lunate models, from the
catalog entry the product is charged at, so no configured model reaches the first instance unpriced.
"""

from __future__ import annotations

import json
from pathlib import Path

from swebench_run_support import (
    MODELS,
    REPOSITORY,
    arm_chat_model,
    arm_id,
    arm_tool,
    decision_model_id,
    embeddings_model_id,
    model_pricing,
)

BASELINE_REGISTRY = REPOSITORY / "eval" / "swebench" / "litellm-models.json"
PRICE_LANES = ("input", "output", "cacheRead", "cacheWrite")
REQUIRED_LANES = ("input", "output")
REGISTRY_KEYS = {
    "input": "input_cost_per_token",
    "output": "output_cost_per_token",
    "cacheRead": "cache_read_input_token_cost",
    "cacheWrite": "cache_creation_input_token_cost",
}
TOKENS_PER_MILLION = 1_000_000.0


class PricingError(ValueError):
    """A model the definition names carries no usable price, so the run cannot certify its spend."""


def lane_rates(pricing: object, where: str) -> dict:
    """A definition's ``pricing`` entry as lane rates, refusing a shape the harness cannot charge."""
    if not isinstance(pricing, dict):
        raise PricingError(f"{where} names a 'pricing' entry that is not an object")
    lanes: dict[str, float] = {}
    for lane in PRICE_LANES:
        rate = pricing.get(lane)
        if rate is None:
            continue
        if isinstance(rate, bool) or not isinstance(rate, (int, float)) or rate < 0:
            raise PricingError(
                f"{where}'s 'pricing' entry names a '{lane}' rate that is not a non-negative number"
            )
        lanes[lane] = float(rate)
    missing = [lane for lane in REQUIRED_LANES if lane not in lanes]
    if missing:
        raise PricingError(
            f"{where}'s 'pricing' entry must name an 'input' and an 'output' rate "
            "(US dollars per million tokens)"
        )
    return lanes


def declared_pricing(entry: object, where: str) -> dict | None:
    """The lane rates an arm or a nested model entry states, or None when it states none."""
    if not isinstance(entry, dict) or entry.get("pricing") is None:
        return None
    return lane_rates(entry["pricing"], where)


def catalog_price(model_id: str, catalog_path: Path = MODELS) -> dict | None:
    """The embedded catalog's lane rates for a model id, or None when it prices none."""
    pricing = model_pricing(catalog_path, model_id)
    if not isinstance(pricing, dict) or not pricing:
        return None
    return {lane: float(rate) for lane, rate in pricing.items() if isinstance(rate, (int, float))}


def embeddings_catalog_price(model_id: str, catalog_path: Path = MODELS) -> dict | None:
    """The catalog's lane rates for an embeddings model id, or None when it prices none.

    A semantic-search arm may bind an aggregator id — ``openrouter/openai/text-embedding-3-small`` —
    that the embedded catalog carries under the bare id or the wire id. The overlay that teaches the
    product that model copies the source entry's ``pricing``, so the pre-flight reads the same entry
    the arm is charged at rather than recording a model with no price as priced.
    """
    names = {model_id, model_id.rsplit("/", 1)[-1], model_id.split("/", 1)[-1]}
    for entry in json.loads(catalog_path.read_text(encoding="utf-8")).get("models", []):
        if not names & {entry.get("id"), entry.get("wireId")}:
            continue
        pricing = entry.get("pricing")
        if not isinstance(pricing, dict) or not pricing:
            return None
        return {
            lane: float(rate) for lane, rate in pricing.items() if isinstance(rate, (int, float))
        }
    return None


def lunate_price(model: dict) -> dict | None:
    """The lane rates the harness charges one Lunate arm's chat tokens at, or None.

    A definition's own entry wins over the embedded catalog, so an operator can price a model the
    shipped catalog does not carry. The arm's ``main`` entry is read too: a decision arm names its
    chat model there.
    """
    return (
        declared_pricing(model, f"arm '{arm_id(model)}'")
        or declared_pricing(model.get("main"), f"arm '{arm_id(model)}' (main)")
        or catalog_price(arm_chat_model(model))
    )


def baseline_alias(definition: dict, model: dict) -> str:
    """The LiteLLM model string a baseline arm runs as: its recorded alias, else its model id."""
    mapping = (definition.get("baseline") or {}).get("models") or {}
    alias = mapping.get(arm_chat_model(model))
    return alias if isinstance(alias, str) and alias.strip() else arm_chat_model(model)


def registry_path(definition: dict) -> Path:
    """The LiteLLM price registry the definition names, or the committed one."""
    named = (definition.get("baseline") or {}).get("priceRegistry")
    if not isinstance(named, str) or not named.strip():
        return BASELINE_REGISTRY
    base = Path(definition.get("_config_dir") or REPOSITORY)
    return (base / named).resolve()


def read_registry(definition: dict) -> dict:
    path = registry_path(definition)
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def registry_price(registry: dict, alias: str) -> dict | None:
    """A registry entry as lane rates in US dollars per million tokens, or None when unpriced."""
    entry = registry.get(alias)
    if not isinstance(entry, dict):
        return None
    lanes = {
        lane: round(float(entry[key]) * TOKENS_PER_MILLION, 9)
        for lane, key in REGISTRY_KEYS.items()
        if isinstance(entry.get(key), (int, float)) and not isinstance(entry[key], bool)
    }
    # mini-swe-agent raises on a call priced 0, so an all-zero entry cannot price the arm.
    if not lanes or not any(lanes.values()):
        return None
    return lanes


def pinned_registry_entry(alias: str, rates: dict, existing: object) -> dict:
    """A definition's pinned lane rates as the registry entry LiteLLM reads for that alias."""
    entry = dict(existing) if isinstance(existing, dict) else {}
    for lane, key in REGISTRY_KEYS.items():
        if lane in rates:
            entry[key] = rates[lane] / TOKENS_PER_MILLION
    entry.setdefault("litellm_provider", alias.split("/", 1)[0])
    entry.setdefault("mode", "chat")
    return entry


def merged_registry(definition: dict) -> dict:
    """The committed registry plus every baseline arm's pinned price, keyed by the alias it bills."""
    registry = dict(read_registry(definition))
    for model in definition.get("models") or []:
        if arm_tool(model) != "mini-swe-agent":
            continue
        rates = declared_pricing(model, f"baseline arm '{arm_id(model)}'")
        if rates is None:
            continue
        alias = baseline_alias(definition, model)
        registry[alias] = pinned_registry_entry(alias, rates, registry.get(alias))
    return registry


def baseline_registry_for(definition: dict, destination: Path) -> Path:
    """The registry a baseline arm is billed from: the committed one, or the pinned merge."""
    pinned = [
        model
        for model in definition.get("models") or []
        if arm_tool(model) == "mini-swe-agent" and model.get("pricing") is not None
    ]
    if not pinned:
        return registry_path(definition)
    destination.mkdir(parents=True, exist_ok=True)
    target = destination / "litellm-models.json"
    target.write_text(
        json.dumps(merged_registry(definition), indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    return target


def price_records(definition: dict, models: list[dict] | None = None) -> list[dict]:
    """One record per model the definition names: its rates, where they came from, and its role."""
    registry = merged_registry(definition)
    records: list[dict] = []
    selected = (definition.get("models") or []) if models is None else models
    for model in selected:
        if arm_tool(model) == "mini-swe-agent":
            alias = baseline_alias(definition, model)
            rates = declared_pricing(model, f"baseline arm '{arm_id(model)}'") or registry_price(
                registry, alias
            )
            source = "definition" if model.get("pricing") is not None else "registry"
            records.append(
                {
                    "arm": arm_id(model),
                    "tool": "mini-swe-agent",
                    "role": "baseline",
                    "model": arm_chat_model(model),
                    "alias": alias,
                    "pricedBy": source if rates is not None else None,
                    "pricing": rates,
                }
            )
            continue
        records.append(_lunate_record(model, "chat", arm_chat_model(model), model))
        if decision_model_id(model) is not None:
            records.append(
                _lunate_record(model, "decision", decision_model_id(model), model.get("decision"))
            )
        if embeddings_model_id(model) is not None:
            records.append(
                _lunate_record(
                    model, "embeddings", embeddings_model_id(model), model.get("embeddings")
                )
            )
    return records


def _lunate_record(model: dict, role: str, model_id: str, entry: object) -> dict:
    where = f"arm '{arm_id(model)}'" + ("" if role == "chat" else f" ({role})")
    rates = declared_pricing(entry, where)
    source = "definition" if rates is not None else "catalog"
    if rates is None:
        price_of = embeddings_catalog_price if role == "embeddings" else catalog_price
        rates = price_of(model_id)
    return {
        "arm": arm_id(model),
        "tool": "lunate",
        "role": role,
        "model": model_id,
        "alias": None,
        "pricedBy": source if rates is not None else None,
        "pricing": rates,
    }


def missing_price_error(records: list[dict]) -> str | None:
    """Why the pass must not start, naming every model that resolved to no price, or None."""
    missing = [record for record in records if record["pricedBy"] is None]
    if not missing:
        return None
    parts: list[str] = []
    for record in missing:
        if record["role"] == "baseline":
            fix = (
                f"add a 'pricing' entry to the arm, or price the alias '{record['alias']}' "
                "in the run's LiteLLM price registry"
            )
        else:
            fix = (
                "add a 'pricing' entry to the arm, or price the model in the embedded catalog "
                "src/Lunate.Ai/models.json"
            )
        parts.append(f"arm '{record['arm']}' model '{record['model']}' has no price: {fix}")
    return "the model price pre-flight found " + "; ".join(parts)
