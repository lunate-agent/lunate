"""Pure helpers for the pinned SWE-bench run: definition, subset, spend and summary.

The orchestrator is ``scripts/eval/swebench_run.py``. These helpers do no subprocess work, so the
tests exercise the selection, cost and summary rules without Docker or a live model.
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from swebench_budget import describe_balance
from swebench_infra import TERMINAL_EVENTS, no_session_failure, signal_failure
from swebench_phases import (
    PHASES,
    count_edit_call,
    count_edit_result,
    edit_totals,
    empty_totals,
    is_edit_tool,
    mark_step,
    new_step,
    phase_totals,
    sum_totals,
    tool_phase,
)


LOCAL_TIER = "local"
SINGLE_MODEL_TIERS = ("budget", "frontier", LOCAL_TIER)
DECISION_TIER = "decision"
TIERS = (*SINGLE_MODEL_TIERS, DECISION_TIER)
DECISION_LAYERS = ("on", "off")
ARM_TOOLS = ("lunate", "mini-swe-agent", "freehand")
SEMANTIC_SEARCH_STATES = ("on", "off")
PROMPT_CLASSES = ("frontier", "standard", "small")
DEFAULT_STEP_CEILING = 50
LOCAL_API_FAMILIES = ("openai-chat", "openai-responses", "anthropic-messages", "google")
REPOSITORY = Path(__file__).resolve().parents[2]
PRESETS = REPOSITORY / "src" / "Lunate.Ai" / "providers.json"
MODELS = REPOSITORY / "src" / "Lunate.Ai" / "models.json"
PRESET_FIELDS = (
    "modelsUrl",
    "headers",
    "familyHeaders",
    "credentialPlacement",
)
PRICE_LANES = ("input", "output", "cacheRead", "cacheWrite")
REQUIRED_PRICE_LANES = ("input", "output")
COMMITTED_RUNS = Path("eval") / "swebench" / "runs"
PREFLIGHT_PROMPT = "Reply with OK."
PREFLIGHT_MAX_TIME = "1"
TOOL_LIST_PROBE = "__semantic_search_preflight_probe__"
SEARCH_PREFLIGHT_PROMPT = (
    "Call the semantic_search tool exactly once now with query "
    "'semantic search preflight' and max_results 3. Do not call any other tool. "
    "After the tool returns, reply DONE."
)
SEARCH_PREFLIGHT_MAX_TIME = "120"
SEARCH_PREFLIGHT_MAX_STEPS = "4"


def definition_limits(definition: dict) -> dict:
    """The shared limits a definition states, with older keys as fallbacks.

    ``limits`` is the one place a new definition states the step ceiling, cost cap, wall limit
    and instance timeout. Existing definitions kept the timeout at the top level and the
    baseline's step/cost limits under ``baseline``, so those still resolve the same way.
    """
    limits = definition.get("limits") or {}
    baseline = definition.get("baseline") or {}
    max_steps = limits.get("maxSteps")
    if max_steps is None:
        max_steps = baseline.get("stepLimit", DEFAULT_STEP_CEILING)
    max_cost = limits.get("maxCostUsd")
    max_time = limits.get("maxTimeSeconds")
    instance_timeout = limits.get(
        "instanceTimeoutSeconds", definition.get("instanceTimeoutSeconds")
    )
    return {
        "maxSteps": int(max_steps),
        "maxCostUsd": float(max_cost) if max_cost is not None else None,
        "maxTimeSeconds": max_time,
        "instanceTimeoutSeconds": instance_timeout,
    }


def arm_limits(definition: dict, model: dict) -> dict:
    """The effective limits one arm resolves: shared limits, with legacy baseline overrides."""
    limits = definition_limits(definition)
    baseline = definition.get("baseline") or {}
    if limits["maxCostUsd"] is None and baseline.get("costLimitUsd") is not None:
        limits["maxCostUsd"] = float(baseline["costLimitUsd"])
    if arm_tool(model) in ("mini-swe-agent", "freehand"):
        if baseline.get("costLimitUsd") is not None:
            limits["maxCostUsd"] = float(baseline["costLimitUsd"])
    return limits


def evidence_path(run_dir: Path, work_root: Path) -> str:
    """The row's ``workDir``: where its evidence lives in a clean checkout.

    A run inside the repository is already named the committed way. The harness needs Docker and a
    live credential, so a run usually happens on a maintainer's box instead: that run is named by its
    place under the committed run tree, never by the box's own path. A machine-local path in a
    committed summary leaks the host and is what the platform check refuses.
    """
    if run_dir.is_relative_to(REPOSITORY):
        return str(run_dir.relative_to(REPOSITORY))
    committed = COMMITTED_RUNS / work_root.name
    try:
        return str(committed / run_dir.relative_to(work_root))
    except ValueError:  # a run directory outside the run tree: name it, never the box
        return str(committed / run_dir.name)


def load_definition(path: Path) -> dict:
    definition = json.loads(path.read_text(encoding="utf-8"))
    # The definition's own directory: a path it names — its framing file, its price registry — is
    # relative to it, whether the orchestrator or a test read the file (#1132).
    definition["_config_dir"] = str(path.parent.resolve())
    models = definition.get("models") or []
    if not definition.get("dataset") or not definition.get("split"):
        raise ValueError("run.json must record the dataset name and split")
    limits = definition.get("limits") or {}
    if not isinstance(limits.get("maxCostUsd"), (int, float)) or isinstance(
        limits.get("maxCostUsd"), bool
    ) or limits["maxCostUsd"] <= 0:
        raise ValueError("run.json must record a positive maxCostUsd")
    max_steps = limits.get("maxSteps")
    if max_steps is not None and (
        isinstance(max_steps, bool) or not isinstance(max_steps, int) or max_steps <= 0
    ):
        raise ValueError("run.json's 'limits.maxSteps' must be a positive integer")
    for field in ("maxTimeSeconds", "instanceTimeoutSeconds"):
        value = limits.get(field)
        if value is not None and (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or value <= 0
        ):
            raise ValueError(f"run.json's 'limits.{field}' must be a positive number")
    timeout = definition.get("instanceTimeoutSeconds")
    if timeout is not None and (
        isinstance(timeout, bool)
        or not isinstance(timeout, (int, float))
        or timeout <= 0
    ):
        raise ValueError("run.json's 'instanceTimeoutSeconds' must be a positive number")
    if not definition.get("instancesFile"):
        raise ValueError("run.json must name the instancesFile")
    if not models:
        raise ValueError("run.json must name at least one arm")
    unknown = [model.get("tier") for model in models if model.get("tier") not in TIERS]
    if unknown:
        raise ValueError("run.json names an unknown arm tier: " + ", ".join(map(str, unknown)))
    seen: list[str] = []
    decisions = [model for model in models if model.get("tier") == DECISION_TIER]
    if len(decisions) > 1:
        raise ValueError("run.json may name at most one decision arm")
    for model in decisions:
        validate_decision_arm(model)
    for model in models:
        name = arm_id(model)
        if name in seen:
            raise ValueError(f"run.json names the arm '{name}' twice")
        seen.append(name)
    for model in models:
        tool = arm_tool(model)
        if tool not in ARM_TOOLS:
            raise ValueError(
                f"arm '{arm_id(model)}' names tool '{tool}', which the harness does not run; "
                "use 'lunate', 'mini-swe-agent' or 'freehand'"
            )
        if model.get("tier") == DECISION_TIER:
            # mini-swe-agent has no decision layer, so a decision arm has exactly one tool.
            if tool != "lunate":
                raise ValueError(
                    f"decision arm '{arm_id(model)}' names tool '{tool}'; mini-swe-agent has no "
                    "decision layer, so a decision arm runs only as a lunate arm"
                )
        else:
            validate_single_model_arm(model)
        validate_semantic_search(model, tool)
        validate_framing_and_tools(model, tool)
        validate_print_overlay(model, tool)
        validate_prompt_class(model, tool)
    lunate_models = {arm_chat_model(model) for model in models if arm_tool(model) == "lunate"}
    if not lunate_models:
        raise ValueError("run.json must name at least one lunate arm")
    validate_provider_balance(definition)
    validate_reference(definition)
    for model in models:
        if arm_tool(model) != "lunate" and arm_chat_model(model) not in lunate_models:
            raise ValueError(
                f"baseline arm '{arm_id(model)}' names model '{arm_chat_model(model)}', "
                "which no lunate arm runs"
            )
    return definition


def validate_reference(definition: dict) -> None:
    """The line a paired gate is read against, as data: its name and the numbers it published.

    ADR-0048 decision 6 measures a layer against the base it replaced, but the card that ships the
    `-p` overlay names `1044-frontier-framed` as the *reference* line — the template-with-minimal-
    tools arm the overlay reproduces — and the unframed arm as the arm it is gated against. The
    definition therefore records the reference rather than inventing it at render time, so the
    report cannot be read without knowing which line its comparison is a reference to.
    """
    reference = definition.get("reference")
    if reference is None:
        return
    if not isinstance(reference, dict) or not str(reference.get("name") or "").strip():
        raise ValueError("run.json's 'reference' must be an object naming the line it stands for")
    name = reference["name"]
    for field in ("resolved", "attempted", "steps"):
        value = reference.get(field)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"reference '{name}' must record a non-negative integer '{field}'")
    phases = reference.get("phases")
    if phases is None:
        return
    if not isinstance(phases, dict):
        raise ValueError(f"reference '{name}' must record 'phases' as an object of step counts")
    unknown = [phase for phase in phases if phase not in PHASES]
    if unknown:
        raise ValueError(
            f"reference '{name}' names the phase '{unknown[0]}'; "
            f"use {', '.join(PHASES)}"
        )
    for phase, value in phases.items():
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(
                f"reference '{name}' names the phase '{phase}' with a value that is not a "
                "non-negative integer step count"
            )


def validate_provider_balance(definition: dict) -> None:
    """The providers' balance endpoints, as data: one http(s) URL and its response kind.

    The pre-flight reads one endpoint per provider the run's arms spend with, so the endpoint is
    the definition's fact, not a constant in the harness: a test points the same field at a local
    stub and no test reaches a live provider (#1131).
    """
    table = definition.get("providerBalance")
    if table is None:
        return
    if not isinstance(table, dict):
        raise ValueError("run.json's 'providerBalance' must map a provider id to an endpoint")
    for provider, endpoint in table.items():
        if not isinstance(endpoint, dict):
            raise ValueError(f"providerBalance '{provider}' must be an object")
        url = endpoint.get("url")
        if not isinstance(url, str) or not url.startswith(("http://", "https://")):
            raise ValueError(f"providerBalance '{provider}' must name an http(s) url")
        if endpoint.get("kind") not in ("credits", "quota"):
            raise ValueError(
                f"providerBalance '{provider}' names kind '{endpoint.get('kind')}'; "
                "use 'credits' or 'quota'"
            )


def validate_single_model_arm(model: dict) -> None:
    """A single-model arm names one model and the credential that serves it.

    A local arm is the exception: its model answers at a declared endpoint on the box, so it
    names ``baseUrl``, ``apiFamily`` and a positive ``contextWindow`` instead and carries no
    credential field.
    """
    if not model.get("id"):
        raise ValueError(f"arm '{arm_id(model)}' must name a model id")
    if is_local_arm(model) or any(
        field in model for field in ("baseUrl", "apiFamily", "contextWindow")
    ):
        validate_local_arm(model)
        return
    if not model.get("credential"):
        raise ValueError(f"arm '{arm_id(model)}' must name its credential variable")


def validate_local_arm(model: dict) -> None:
    """A local arm names an http(s) endpoint, an API family and a context window, no key."""
    where = f"arm '{arm_id(model)}'"
    base_url = arm_base_url(model)
    parsed = urlparse(base_url) if base_url is not None else None
    if parsed is None or parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"{where} must name an http(s) 'baseUrl' for its local endpoint")
    family = arm_api_family(model)
    if family not in LOCAL_API_FAMILIES:
        raise ValueError(
            f"{where} names apiFamily '{model.get('apiFamily')}'; "
            f"use one of {', '.join(LOCAL_API_FAMILIES)}"
        )
    window = arm_context_window(model)
    if window is None or window <= 0:
        raise ValueError(f"{where} must declare a positive integer 'contextWindow'")
    if "credential" in model:
        raise ValueError(f"{where} is a local arm and carries no credential field")


def validate_semantic_search(model: dict, tool: str) -> None:
    """The two comparison arms state the tool's state; only a Lunate arm can enable it."""
    state = model.get("semanticSearch")
    if state is None:
        if model.get("embeddings") is not None:
            raise ValueError(
                f"arm '{arm_id(model)}' names an embeddings model but no semanticSearch state"
            )
        return
    if state not in SEMANTIC_SEARCH_STATES:
        raise ValueError(
            f"arm '{arm_id(model)}' names semanticSearch '{state}'; use 'on' or 'off'"
        )
    if tool != "lunate":
        raise ValueError(
            f"arm '{arm_id(model)}' names semanticSearch on a '{tool}' arm; semantic_search is a "
            "lunate tool"
        )
    if state == "off":
        if model.get("embeddings") is not None:
            raise ValueError(
                f"arm '{arm_id(model)}' has semanticSearch off but names an embeddings model"
            )
        return
    nested = model.get("embeddings")
    if not isinstance(nested, dict) or not nested.get("id"):
        raise ValueError(
            f"arm '{arm_id(model)}' enables semantic_search but names no embeddings model"
        )
    if not nested.get("credential"):
        raise ValueError(
            f"arm '{arm_id(model)}' must name the embeddings model's credential variable"
        )


def validate_framing_and_tools(model: dict, tool: str) -> None:
    """A framing and a tool selection are Lunate's prompt template and Lunate's own flag.

    mini-swe-agent's prompt and tool set come from its own configuration, so a framing or a tool
    selection on that arm would be dead data that reads as if it were configured. An arm without
    either is the unframed, unrestricted control and needs nothing here.
    """
    framing = model.get("framing")
    tools = model.get("tools")
    if framing is None and tools is None:
        return
    if tool != "lunate":
        raise ValueError(
            f"arm '{arm_id(model)}' names a framing or a tool selection on a '{tool}' arm; they "
            "are Lunate's prompt template and Lunate's --tools flag"
        )
    if framing is not None and (not isinstance(framing, str) or not framing.strip()):
        raise ValueError(
            f"arm '{arm_id(model)}' names an empty framing; use the path of a committed template"
        )
    if tools is None:
        return
    if not isinstance(tools, list) or not tools:
        raise ValueError(
            f"arm '{arm_id(model)}' names no tools; its 'tools' list must name at least one"
        )
    names = [name.strip() for name in tools if isinstance(name, str) and name.strip()]
    if len(names) != len(tools) or len(set(names)) != len(names):
        raise ValueError(
            f"arm '{arm_id(model)}' names an empty, repeated or non-string tool in its 'tools' list"
        )


def validate_print_overlay(model: dict, tool: str) -> None:
    """The print overlay is Lunate's own settings row; mini-swe-agent has no such layer.

    The row is the product's own switch, so an arm enables it by writing it into a prepared home
    rather than by a framing or a tool flag: a framing is a template around the issue and a tool
    selection narrows the registry, while this arm measures the mode overlay the product ships.
    """
    value = model.get("printOverlay")
    if value is None:
        return
    if not isinstance(value, bool):
        raise ValueError(
            f"arm '{arm_id(model)}' names printOverlay '{value}'; use true or false"
        )
    if tool != "lunate":
        raise ValueError(
            f"arm '{arm_id(model)}' names printOverlay on a '{tool}' arm; it is Lunate's "
            "settings row"
        )


def validate_prompt_class(model: dict, tool: str) -> None:
    """A prompt class is Lunate's profile setting; a baseline tool has no class layer."""
    value = model.get("promptClass")
    if value is None:
        return
    if tool != "lunate":
        raise ValueError(
            f"arm '{arm_id(model)}' names promptClass on a '{tool}' arm; it is Lunate's "
            "profile setting"
        )
    if not isinstance(value, str) or not value.strip():
        raise ValueError(
            f"arm '{arm_id(model)}' names an empty promptClass; use "
            + ", ".join(PROMPT_CLASSES)
        )
    if value not in PROMPT_CLASSES:
        raise ValueError(
            f"arm '{arm_id(model)}' names promptClass '{value}'; use one of "
            + ", ".join(PROMPT_CLASSES)
        )


def validate_decision_arm(model: dict) -> None:
    """The third Lunate arm names two models, a layer value and why it exists."""
    for role in ("main", "decision"):
        nested = model.get(role)
        if not isinstance(nested, dict) or not nested.get("id"):
            raise ValueError(f"the decision arm must name a '{role}' model id")
        if not nested.get("credential"):
            raise ValueError(f"the decision arm's '{role}' model must name its credential variable")
    if model.get("decisionLayer") not in DECISION_LAYERS:
        raise ValueError("the decision arm's 'decisionLayer' must be 'on' or 'off'")
    if not model.get("note"):
        raise ValueError("the decision arm must carry a note saying what the layer does")


def decision_model_id(model: dict) -> str | None:
    """The decision model an arm runs, or None for a single-model arm."""
    nested = model.get("decision")
    return nested.get("id") if isinstance(nested, dict) else None


def embeddings_model_id(model: dict) -> str | None:
    """The embeddings model a semantic-search-on arm binds, or None."""
    nested = model.get("embeddings")
    return nested.get("id") if isinstance(nested, dict) else None


def arm_id(model: dict) -> str:
    """The arm's identity: its explicit name, or its tier for a definition without one."""
    return model.get("arm") or model["tier"]


def arm_tool(model: dict) -> str:
    """The tool that runs the arm; a definition written before the tool field is all Lunate."""
    return model.get("tool") or "lunate"


def semantic_search_enabled(model: dict) -> bool:
    """Whether the arm runs with the optional semantic search tool."""
    return model.get("semanticSearch") == "on"


def arm_print_overlay(model: dict) -> bool:
    """Whether the arm turns the product's `printOverlay` settings row on in its prepared home."""
    return model.get("printOverlay") is True


def arm_prompt_class(model: dict) -> str | None:
    """The prompt class an arm's prepared home sets, or None when the arm carries none."""
    value = model.get("promptClass")
    return value if isinstance(value, str) and value else None


def arm_framing(model: dict) -> str | None:
    """The committed prompt template an arm wraps its issue in, or None when it is unframed."""
    framing = model.get("framing")
    return framing if isinstance(framing, str) else None


def arm_tools(model: dict) -> list[str] | None:
    """The exact tool selection an arm gives the product's --tools flag, or None for all tools."""
    tools = model.get("tools")
    if not isinstance(tools, list):
        return None
    return [str(name).strip() for name in tools]


def arm_tools_flag(model: dict) -> str | None:
    """The comma-separated value the product's own --tools flag receives, or None for no flag."""
    tools = arm_tools(model)
    return ",".join(tools) if tools else None


def runs_attributed_models(model: dict) -> bool:
    """Whether the arm's trajectory carries a non-chat usage model (decision or embeddings)."""
    return decision_model_id(model) is not None or embeddings_model_id(model) is not None


def arm_chat_model(model: dict) -> str:
    """The id the adapter passes as ``--model`` for either arm shape."""
    nested = model.get("main")
    return nested["id"] if isinstance(nested, dict) else model["id"]


def arm_credentials(model: dict) -> list[str]:
    """The credential variables an arm forwards to the container, by name, without duplicates."""
    names: list[str] = []
    for role in ("main", "decision", "embeddings"):
        nested = model.get(role)
        name = nested.get("credential") if isinstance(nested, dict) else None
        if name and name not in names:
            names.append(name)
    credential = model.get("credential")
    if credential and credential not in names:
        names.append(credential)
    return names


def arm_base_url(model: dict) -> str | None:
    """The local endpoint a local arm names, or None for a hosted-provider arm."""
    value = model.get("baseUrl")
    return value if isinstance(value, str) else None


def arm_api_family(model: dict) -> str | None:
    """The API family a local arm declares, or None when it declares none."""
    value = model.get("apiFamily")
    return value if isinstance(value, str) else None


def arm_context_window(model: dict) -> int | None:
    """The context window a local arm declares, or None when none is positive."""
    value = model.get("contextWindow")
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return None
    return value


def is_local_arm(model: dict) -> bool:
    """Whether the arm runs a local endpoint it declares rather than a hosted provider."""
    return arm_base_url(model) is not None


def provider_preset(model_id: str) -> str:
    """The preset a catalog id names: its first path segment (``opencode-go/glm-5.3-flash``)."""
    return model_id.split("/", 1)[0]


def load_presets(path: Path = PRESETS) -> dict[str, dict]:
    """The repository's preset table, by id. It is JSON with ``//`` comment lines."""
    lines = [
        line
        for line in path.read_text(encoding="utf-8").splitlines()
        if not line.lstrip().startswith("//")
    ]
    return {preset["id"]: preset for preset in json.loads("\n".join(lines))["providers"]}


def load_models(path: Path = MODELS) -> list[dict]:
    """The repository's embedded model catalog, by entry."""
    return json.loads(path.read_text(encoding="utf-8"))["models"]


def preset_entry_fields(preset: dict) -> dict:
    """A provider entry's preset data: every declared family URL and the default family's URL.

    The preset's ``baseUrl`` shorthand names its adapter's default family even when ``baseUrls``
    also declares another family (OpenRouter's System One, for example). Copying only the literal
    ``baseUrls`` keys left an ``openai-chat`` embeddings profile without an endpoint.
    """
    fields = {field: preset[field] for field in PRESET_FIELDS if field in preset}
    base_url = preset.get("baseUrl")
    family_urls = dict(preset.get("baseUrls") or {})
    if base_url is not None:
        default_family = (
            "anthropic-messages" if preset.get("adapter") == "anthropic" else "openai-chat"
        )
        family_urls.setdefault(default_family, base_url)
        fields["baseUrl"] = base_url
    if family_urls:
        fields["baseUrls"] = family_urls
    return fields


def local_home_files(model: dict, presets: dict[str, dict] | None = None) -> dict[str, dict]:
    """The prepared home that binds a local arm's endpoint and declared context window.

    The home is a user ``models.json`` entry plus an empty settings file: the model keeps its
    catalog id, sends the bare wire id, routes through the provider kind its id names (falling back
    to ``openai`` for an unqualified id), and pins the endpoint and context window the local
    server does not advertise. Zero pricing lets the product's own cost cap run against a local
    route, and no credential reference is written so the product uses its foreign-endpoint
    placeholder path with no real key.
    """
    if not is_local_arm(model):
        raise ValueError("only a local arm carries a local prepared home")
    model_id = arm_chat_model(model)
    presets = load_presets() if presets is None else presets
    kind = provider_preset(model_id)
    if kind not in presets:
        kind = "openai"
    wire_id = model_id.split("/", 1)[1] if "/" in model_id else model_id
    entry = {
        "id": model_id,
        "provider": kind,
        "wireId": wire_id,
        "endpoint": arm_base_url(model),
        "apiFamily": arm_api_family(model),
        "contextWindow": arm_context_window(model),
        "supportsTools": True,
        "pricing": {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0},
    }
    return {
        "settings.json": {"schemaVersion": 2},
        "models.json": {"schemaVersion": 2, "models": [entry]},
    }


def print_overlay_home_files(model: dict) -> dict[str, dict]:
    """The prepared home that turns the `printOverlay` row on for an arm.

    The home is the row as data, exactly as a semantic-search-on arm's home is the tool as data:
    the on arm writes `printOverlay: true` into a user settings file inside the image and the off
    arm runs with no home at all, so the two arms differ in exactly the mode overlay.
    """
    if not arm_print_overlay(model):
        raise ValueError("only a print-overlay arm carries a prepared home")
    return {"settings.json": {"schemaVersion": 2, "printOverlay": True}}


def prompt_class_home_files(
    model: dict, presets: dict[str, dict] | None = None
) -> dict[str, dict]:
    """The prepared home that selects an arm's prompt class through its chat profile.

    The class is the product's own profile setting (``profiles.<id>.promptClass``), not a harness
    flag or prompt hint. The home binds ``usages.chat`` to that profile and names the arm's model
    over the provider preset's endpoints, with its credential as an ``env:`` reference.
    """
    prompt_class_value = arm_prompt_class(model)
    if prompt_class_value is None:
        raise ValueError("only a prompt-class arm carries a prepared home")
    chat = arm_chat_model(model)
    kind = provider_preset(chat)
    presets = load_presets() if presets is None else presets
    preset = presets.get(kind)
    if preset is None:
        raise ValueError(f"model '{chat}' names provider '{kind}', which is not a preset")
    entry: dict = {
        "name": f"bench-{kind}",
        "kind": kind,
        "credentialReference": f"env:{arm_credential_for(model, 'chat')}",
    }
    entry.update(preset_entry_fields(preset))
    return {
        "settings.json": {
            "schemaVersion": 2,
            "profiles": {
                "bench-chat": {
                    "provider": entry["name"],
                    "model": chat,
                    "promptClass": prompt_class_value,
                }
            },
            "usages": {"chat": "bench-chat"},
        },
        "providers.json": {"schemaVersion": 1, "providers": [entry]},
    }


def semantic_search_preflight_command(lunate: list[str], model: dict) -> list[str]:
    """The plain-print binding probe: a short session that composes the home's tool set.

    A home whose ``usages.embeddings`` cannot bind makes the product refuse the startup — one line
    naming ``tools.extra``, exit 2, no session — and that refusal reads the same on stderr in either
    print path.
    """
    return [
        *lunate,
        "--model",
        arm_chat_model(model),
        "-p",
        "--yolo",
        "--no-session",
        "--max-time",
        PREFLIGHT_MAX_TIME,
        PREFLIGHT_PROMPT,
    ]


def semantic_search_tool_list_command(lunate: list[str], model: dict) -> list[str]:
    """Compose the session from the prepared home and list its tool names before any model call.

    ``--tools`` with a deliberately unknown name makes the product refuse the filter and print the
    composed names. ``semantic_search`` in that list is what the model would have been offered.
    The probe passes no ``--extra-tools``: that launch flag replaces the home's ``tools.extra``
    list, so naming the tool here would report it as offered even when the home does not
    configure it (#1083 review).
    """
    return [
        *lunate,
        "--model",
        arm_chat_model(model),
        "-p",
        "--yolo",
        "--no-session",
        "--max-time",
        PREFLIGHT_MAX_TIME,
        "--tools",
        TOOL_LIST_PROBE,
        PREFLIGHT_PROMPT,
    ]


def semantic_search_probe_command(lunate: list[str], model: dict) -> list[str]:
    """The JSON probe that must make one real semantic_search call with the prepared home.

    The probe passes no tool-selection flag, exactly like the sample session it stands in for, so
    the tool it may call is the one the prepared home composes. ``--extra-tools`` would add the
    tool itself and hide a home that does not enable it (#1083 review).
    """
    return [
        *lunate,
        "--model",
        arm_chat_model(model),
        "-p",
        "--json",
        "--yolo",
        "--no-session",
        "--max-time",
        SEARCH_PREFLIGHT_MAX_TIME,
        "--max-steps",
        SEARCH_PREFLIGHT_MAX_STEPS,
        SEARCH_PREFLIGHT_PROMPT,
    ]


def embedding_catalog_overlay(model: dict, presets: dict[str, dict] | None = None) -> dict | None:
    """A schema-2 user catalog entry for a pinned embedding model the embedded catalog lacks.

    OpenRouter serves embedding models the models.dev snapshot does not list. The overlay keeps the
    arm's id and provider, takes the model facts from the same catalog's bare entry, and sends the
    wire id the aggregator expects. A model already in the catalog needs no overlay.
    """
    embeddings = embeddings_model_id(model)
    if embeddings is None:
        return None
    catalog = load_models()
    if any(entry["id"] == embeddings for entry in catalog):
        return None
    presets = load_presets() if presets is None else presets
    kind = provider_preset(embeddings)
    if kind not in presets:
        return None
    bare = embeddings.rsplit("/", 1)[-1]
    source = next(
        (
            entry
            for entry in catalog
            if entry["id"] == bare
            or entry.get("wireId") == embeddings
            or entry["id"] == embeddings.split("/", 1)[-1]
        ),
        None,
    )
    if source is None:
        return None
    entry = {
        "id": embeddings,
        "provider": kind,
        "wireId": embeddings.split("/", 1)[1],
        "contextWindow": source.get("contextWindow", 0),
        "supportsTools": False,
        "apiFamily": "openai-chat",
        "capabilities": {"apis": ["embeddings"]},
    }
    for field in ("maxOutput", "pricing"):
        if field in source:
            entry[field] = source[field]
    declared = declared_pricing(
        model.get("embeddings"), f"arm '{arm_id(model)}' (embeddings)"
    )
    if declared is not None:
        # The definition's own price is the rate the run accounts at, so the overlay teaches the
        # product that rate instead of the catalog source's (#1132).
        entry["pricing"] = declared
    return {"schemaVersion": 2, "models": [entry]}


def decision_home_files(model: dict, presets: dict[str, dict] | None = None) -> dict[str, dict]:
    """The prepared home that turns the arm's definition into an in-image configuration.

    The home is the arm as data: one profile per model over a provider entry named for the
    preset, the decisions block when the layer is on. The block names the decision profile and
    turns on the two consumers the arm's note declares — routing and the approval gate — both in
    shadow: the decision model advises on routing and on stops, records what it would have done,
    and the main model stays the chat model because only ``enforce`` can switch it. The provider
    entry is the preset's own endpoints and headers with the arm's ``credential`` as an ``env:``
    reference, because a profile resolves only against a configured provider and the value itself
    stays in the environment.
    """
    main = arm_chat_model(model)
    decision = decision_model_id(model)
    if decision is None:
        raise ValueError("only a decision arm carries a prepared home")
    presets = load_presets() if presets is None else presets
    providers: list[dict] = []
    entry_by_key: dict[tuple[str, str], str] = {}
    profiles: dict[str, dict] = {}
    for profile, model_id in (("main", main), ("decision", decision)):
        kind = provider_preset(model_id)
        credential = arm_credential_for(model, profile)
        preset = presets.get(kind)
        if preset is None:
            raise ValueError(f"model '{model_id}' names provider '{kind}', which is not a preset")
        key = (kind, credential)
        if key not in entry_by_key:
            name = f"bench-{kind}" if not entry_by_key else f"bench-{kind}-{len(entry_by_key) + 1}"
            entry_by_key[key] = name
            entry = {"name": name, "kind": kind, "credentialReference": f"env:{credential}"}
            entry.update(preset_entry_fields(preset))
            providers.append(entry)
        profiles[profile] = {"provider": entry_by_key[key], "model": model_id}
    settings: dict = {"schemaVersion": 2, "profiles": profiles, "usages": {"chat": "main"}}
    if model.get("decisionLayer") == "on":
        settings["decisions"] = {
            "profile": "decision",
            "routing": "shadow",
            "routingProfiles": ["main", "decision"],
            "approvals": "shadow",
        }
    return {
        "settings.json": settings,
        "providers.json": {"schemaVersion": 1, "providers": providers},
    }


def arm_credential_for(model: dict, role: str) -> str:
    """The credential variable a decision arm's model carries."""
    nested = model.get(role) or {}
    return nested.get("credential") or model.get("credential") or ""


def semantic_search_home_files(
    model: dict, presets: dict[str, dict] | None = None
) -> dict[str, dict]:
    """The prepared home that turns a semantic-search-on arm's definition into a configuration.

    The home is the optional tool as data: one ``embeddings`` profile over the provider entry the
    arm's embeddings model names, ``usages.embeddings`` bound to that profile, and ``tools.extra``
    naming the tool. The chat model stays on the adapter's ``--model``, so the off arm runs with no
    home at all and the two arms differ in exactly the tool. As in a decision arm's home, the
    provider entry is the preset's own endpoints and headers with the arm's credential as an
    ``env:`` reference: the value itself stays in the environment.
    """
    embeddings = embeddings_model_id(model)
    if embeddings is None:
        raise ValueError("only a semantic-search-on arm carries a prepared home")
    presets = load_presets() if presets is None else presets
    kind = provider_preset(embeddings)
    preset = presets.get(kind)
    if preset is None:
        raise ValueError(f"model '{embeddings}' names provider '{kind}', which is not a preset")
    credential = arm_credential_for(model, "embeddings")
    entry: dict = {
        "name": f"bench-{kind}",
        "kind": kind,
        "credentialReference": f"env:{credential}",
    }
    entry.update(preset_entry_fields(preset))
    files = {
        "settings.json": {
            "schemaVersion": 2,
            "profiles": {"embeddings": {"provider": entry["name"], "model": embeddings}},
            "usages": {"embeddings": "embeddings"},
            "tools": {"extra": ["semantic_search"]},
        },
        "providers.json": {"schemaVersion": 1, "providers": [entry]},
    }
    overlay = embedding_catalog_overlay(model, presets)
    if overlay is not None:
        files["models.json"] = overlay
    return files


def load_subset(path: Path) -> list[str]:
    ids = [
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    if not ids:
        raise ValueError(f"{path} names no instances")
    duplicates = sorted({instance for instance in ids if ids.count(instance) > 1})
    if duplicates:
        raise ValueError("duplicate instances: " + ", ".join(duplicates))
    return ids


def model_pricing(catalog_path: Path, model_id: str) -> dict | None:
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    for entry in catalog.get("models", []):
        if entry.get("id") == model_id:
            return entry.get("pricing")
    return None


class PricingError(ValueError):
    """A model's ``pricing`` entry is not a shape the harness can charge."""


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
    missing = [lane for lane in REQUIRED_PRICE_LANES if lane not in lanes]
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


def trajectory_totals(
    path: Path, decision_model: str | None = None, embeddings_model: str | None = None
) -> dict:
    """The token, step, wall, price and tool-call totals one trajectory carries.

    ``steps`` counts the chat model's calls only: a usage record that names the arm's decision model
    is a ``decisionSteps`` call and one that names its embeddings model is an ``embeddingCalls``
    request, so the arm's step count stays comparable with a single-model arm's.
    ``uncostedRecords`` counts usage lines the run stamped no price on, which makes the instance
    unpriced for a multi-model arm instead of pricing it at one model's rate. ``byModel`` keeps the
    same token lanes and stamped price per model id, so a role the definition prices itself can be
    charged at that rate from its own records. ``semanticSearchCalls`` counts the
    ``tool_call_start`` events that name the optional tool, so a tool call inside a step is measured
    without becoming a step. ``phases`` splits the same steps, and their token lanes, into the four
    phases ADR-0048's gate is read on (``swebench_phases``), so the four step counts sum to
    ``steps``. ``editSteps`` and ``failedEditSteps`` are that same stream's edit-call outcomes: the
    failed-edit rate the tool's refusals are measured by (#1146).
    """
    totals = {
        "steps": 0,
        "decisionSteps": 0,
        "semanticSearchCalls": 0,
        "embeddingCalls": 0,
        "usageRecords": 0,
        "uncostedRecords": 0,
        "inputTokens": 0,
        "outputTokens": 0,
        "cacheReadTokens": 0,
        "cacheWriteTokens": 0,
        "costUsd": 0.0,
        "recordCostUsd": 0.0,
        "byModel": {},
        "limit": None,
        "terminalEvent": None,
        "runStarted": False,
        "editSteps": 0,
        "failedEditSteps": 0,
    }
    steps: list[dict] = []
    calls: dict[str, str] = {}
    edits: set[str] = set()
    if not path.is_file():
        totals["phases"] = empty_totals()
        return totals
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        event = json.loads(line)
        kind = event.get("type")
        if kind == "run_started":
            totals["runStarted"] = True
        if kind in TERMINAL_EVENTS and totals["terminalEvent"] is None:
            totals["terminalEvent"] = kind
        if kind == "usage_updated":
            totals["usageRecords"] += 1
            model_id = event.get("modelId")
            usage = event.get("usage") or {}
            input_tokens = int(usage.get("inputTokenCount") or 0)
            output_tokens = int(usage.get("outputTokenCount") or 0)
            if decision_model and model_id == decision_model:
                totals["decisionSteps"] += 1
            elif embeddings_model and model_id == embeddings_model:
                totals["embeddingCalls"] += 1
            else:
                totals["steps"] += 1
                steps.append(new_step(input_tokens, output_tokens))
            record = totals["byModel"].setdefault(
                model_id,
                {
                    "inputTokens": 0,
                    "outputTokens": 0,
                    "cacheReadTokens": 0,
                    "cacheWriteTokens": 0,
                    "recordCostUsd": 0.0,
                    "uncostedRecords": 0,
                },
            )
            for field, tokens in (
                ("inputTokens", input_tokens),
                ("outputTokens", output_tokens),
                ("cacheReadTokens", int(event.get("cacheReadTokens") or 0)),
                ("cacheWriteTokens", int(event.get("cacheWriteTokens") or 0)),
            ):
                totals[field] += tokens
                record[field] += tokens
            cost = event.get("costUsd")
            if isinstance(cost, (int, float)) and not isinstance(cost, bool):
                totals["costUsd"] += float(cost)
                totals["recordCostUsd"] += float(cost)
                record["recordCostUsd"] += float(cost)
            else:
                totals["uncostedRecords"] += 1
                record["uncostedRecords"] += 1
        elif kind == "tool_call_start":
            if event.get("toolName") == "semantic_search":
                totals["semanticSearchCalls"] += 1
            if event.get("callId"):
                calls[event["callId"]] = str(event.get("toolName") or "")
                if is_edit_tool(event.get("toolName")) and steps:
                    # The result arrives still inside the step its call started, like the args.
                    edits.add(str(event["callId"]))
                    count_edit_call(steps[-1])
        elif kind == "tool_call_args":
            # A call's arguments arrive after its start event and name what the step did: the edit
            # it made, or the test command it ran.
            if steps:
                tool_name = calls.pop(event.get("callId"), None)
                mark_step(steps[-1], tool_phase(tool_name, event.get("args")))
        elif kind == "tool_call_result":
            # An edit call's error flag is what the failed-edit rate counts, matched to the call its
            # start event named.
            if str(event.get("callId")) in edits and steps:
                edits.discard(str(event.get("callId")))
                count_edit_result(steps[-1], event.get("isError") is True)
        elif kind == "cost_limit_reached":
            totals["limit"] = {
                "kind": "cost",
                "maxCostUsd": event.get("maxCostUsd"),
                "spendUsd": event.get("spendUsd"),
            }
        elif kind == "time_limit_reached":
            totals["limit"] = {"kind": "time", "maxTimeSeconds": event.get("maxTimeSeconds")}
    totals["phases"] = phase_totals(steps)
    totals.update(edit_totals(steps, totals["phases"]))
    return totals


def priced_spend(pricing: dict | None, totals: dict) -> float | None:
    """The catalog price for one instance's token lanes, or None when a used lane is unpriced."""
    if not pricing:
        return None
    cache_read = totals["cacheReadTokens"]
    cache_write = totals["cacheWriteTokens"]
    if cache_read > totals["inputTokens"] - cache_write:
        return None
    uncached = totals["inputTokens"] - cache_read - cache_write
    lanes = (
        (uncached, pricing.get("input")),
        (cache_read, pricing.get("cacheRead")),
        (cache_write, pricing.get("cacheWrite")),
        (totals["outputTokens"], pricing.get("output")),
    )
    cost = 0.0
    for tokens, rate in lanes:
        if tokens and not isinstance(rate, (int, float)):
            return None
        cost += tokens * float(rate or 0)
    return cost / 1_000_000


def instance_spend(totals: dict, pricing: dict | None) -> float | None:
    if totals.get("limit", {}) and totals["limit"].get("kind") == "cost":
        spend = totals["limit"].get("spendUsd")
        if isinstance(spend, (int, float)):
            return float(spend)
    return priced_spend(pricing, totals)


def record_spend(
    totals: dict,
    declared: dict[str, dict] | None = None,
    decision_model: str | None = None,
    embeddings_model: str | None = None,
) -> float | None:
    """The sum of the per-record prices a multi-model trajectory carries, or None when unpriced.

    A role the definition prices itself is charged at that rate from its own records' token lanes,
    so an explicit ``pricing`` entry is the rate the harness accounts at and not only what the
    pre-flight read; every other role keeps the price the product stamped on its records. Records
    are grouped by model id, so a declared role stays priced when the product knew no catalog price
    for it and stamped none. A record on a declared role that uses an unpriced lane, like a record
    no price covers, makes the instance unpriced.
    """
    by_model = totals.get("byModel")
    if not declared or not by_model:
        return stamped_record_spend(totals)
    cost = 0.0
    for model_id, lanes in by_model.items():
        rates = declared.get(usage_role(model_id, decision_model, embeddings_model))
        if rates is None:
            stamped = stamped_record_spend(lanes)
            if stamped is None:
                return None
            cost += stamped
            continue
        priced = priced_spend(rates, lanes)
        if priced is None:
            return None
        cost += priced
    return round(cost, 9)


def stamped_record_spend(totals: dict) -> float | None:
    """The prices the product stamped on the records, or None when one carries none."""
    if totals.get("uncostedRecords"):
        return None
    return round(totals.get("recordCostUsd") or 0.0, 9)


def usage_role(
    model_id: str | None, decision_model: str | None, embeddings_model: str | None
) -> str:
    """Which of an arm's models a usage record names: its decision, embeddings or chat model."""
    if decision_model is not None and model_id == decision_model:
        return "decision"
    if embeddings_model is not None and model_id == embeddings_model:
        return "embeddings"
    return "chat"


def charged_roles(totals: dict, model: dict) -> set[str]:
    """The roles a row's usage records name, so a definition's rate is charged where it applies.

    A single-model arm has no per-model records, so one usage record is its chat role; an arm with
    attributed models names the role in each record.
    """
    by_model = totals.get("byModel") or {}
    if not by_model:
        return {"chat"} if totals.get("usageRecords") else set()
    decision_model = decision_model_id(model)
    embeddings_model = embeddings_model_id(model)
    return {
        usage_role(model_id, decision_model, embeddings_model) for model_id in by_model
    }


def arm_instance_spend(
    model: dict,
    totals: dict,
    pricing: dict | None,
    declared: dict[str, dict] | None = None,
) -> float | None:
    """The instance's spend for every arm shape: the definition's rates first, the limit event last.

    A decision arm runs two models and a semantic-search-on arm adds an embeddings model, so an arm
    with a non-chat usage model is priced by the sum of the per-record prices the run stamped, at
    the rate the definition states for any role it prices itself; a single-model arm keeps the
    lane price of its one model. A role the definition prices is charged at that rate from its
    records' token lanes even when the row also carries the arm's own cost-limit event, so the
    spend the cap compares is the rate the pre-flight accepted and a record it cannot price leaves
    the row unpriced. A role no entry prices, and a row whose priced role carries no record, keep
    what the run already accounted: the stamped price, or the arm's own limit event.
    """
    limit = totals.get("limit") or {}
    reported = limit.get("spendUsd")
    limited = (
        limit.get("kind") == "cost"
        and isinstance(reported, (int, float))
        and not isinstance(reported, bool)
    )
    if declared and charged_roles(totals, model) & set(declared):
        if runs_attributed_models(model):
            return record_spend(
                totals, declared, decision_model_id(model), embeddings_model_id(model)
            )
        return priced_spend(pricing, totals)
    if limited:
        return float(reported)
    if runs_attributed_models(model):
        return record_spend(
            totals, declared, decision_model_id(model), embeddings_model_id(model)
        )
    return priced_spend(pricing, totals)


def elapsed_seconds(started_at: object, finished_at: object) -> float | None:
    """The wall clock between two UTC stamps the run records, or None when either is unreadable."""
    if not isinstance(started_at, str) or not isinstance(finished_at, str):
        return None
    try:
        started = datetime.strptime(started_at, "%Y-%m-%dT%H:%M:%SZ")
        finished = datetime.strptime(finished_at, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return None
    seconds = (finished.replace(tzinfo=timezone.utc) - started.replace(tzinfo=timezone.utc)).total_seconds()
    return round(seconds, 3) if seconds >= 0 else None


def official_counts(run_root: Path) -> dict | None:
    path = run_root / "official-results.json"
    if not path.is_file():
        return None
    results = json.loads(path.read_text(encoding="utf-8"))
    return {
        "resolved": int(results.get("resolved_instances") or 0),
        "unresolved": int(results.get("unresolved_instances") or 0),
        "total": int(results.get("dataset_instances") or 0),
        "resolvedIds": list(results.get("resolved_ids") or []),
        "unresolvedIds": list(results.get("unresolved_ids") or []),
    }


def short_sample(arm: dict, sample: int) -> str | None:
    """Why the arm attempted fewer instances than the run's sample, or None when it ran them all.

    The count is the arm's own attempt count — one summary row per instance it ran — never the
    ``dataset_instances`` of one per-instance official report: mini-swe-agent runs one instance per
    invocation and writes one such report each, so a report read alone would call a whole arm one
    instance. An arm file written before ``attempted`` existed falls back to its ``total``, which
    already counted its rows.
    """
    attempted = arm.get("attempted")
    if not isinstance(attempted, int) or isinstance(attempted, bool):
        attempted = int(arm.get("total") or 0)
    if attempted < sample:
        return f"{attempted} of {sample} instances"
    return None


def build_commit(version: object) -> str | None:
    """The commit a build's version string names, or None: `0.9.0+674addf5` names `674addf5`.

    The product's informational version carries the commit it was published from after a `+`, so a
    version without one names no build and cannot be traced to a head (#1166).
    """
    if not isinstance(version, str):
        return None
    name, separator, commit = version.strip().partition("+")
    commit = commit.strip().lower()
    return commit if name.strip() and separator and commit else None


def same_build(commit: object, expected_head: object) -> bool:
    """Whether a build's commit is the expected head, either one being the other's prefix.

    A version string carries the short commit while the head is a full one (or the other way
    round), so the comparison is by prefix, not by equality.
    """
    if not isinstance(commit, str) or not isinstance(expected_head, str):
        return False
    left, right = commit.strip().lower(), expected_head.strip().lower()
    if not left or not right:
        return False
    return left == right or left.startswith(right) or right.startswith(left)


def build_record(rows: list[dict], expected_head: object = None) -> dict:
    """The build an arm's rows recorded, and whether it is the head the run expected.

    A row's build is the version string its binary printed; a row that recorded none is listed as
    absent, because an absent record is not a match and must never read as one. The status is
    `absent` when no row recorded a build, `mismatch` when one names another commit than the
    expected head (or names no commit at all), `partial` when some rows recorded none and the rest
    name the expected head, `match` only when every row recorded a build that names the expected
    head, and `unchecked` when the run recorded no head to compare against.
    """
    versions: list[str] = []
    absent: list[str] = []
    for row in rows:
        version = row.get("lunateVersion")
        version = version.strip() if isinstance(version, str) else ""
        if not version:
            absent.append(str(row.get("instanceId")))
            continue
        if version not in versions:
            versions.append(version)
    head = (
        expected_head.strip()
        if isinstance(expected_head, str) and expected_head.strip()
        else None
    )
    mismatched = head is not None and any(
        not same_build(build_commit(version), head) for version in versions
    )
    if not versions:
        status = "absent" if rows else "unchecked"
    elif mismatched:
        status = "mismatch"
    elif absent:
        status = "partial"
    elif head is not None:
        status = "match"
    else:
        status = "unchecked"
    return {
        "versions": versions,
        "absentInstances": absent,
        "expectedHead": head,
        "status": status,
    }


def row_infrastructure_failure(row: dict) -> dict | None:
    """The infrastructure failure a row carries, or a row classified as killed or no-session.

    A row written by the current adapter carries ``infraFailure``. An older or hand-written row
    with a signal exit and no ``exit-code`` file and no patch is classified by the signal rule;
    one with an explicit ``steps == 0`` and no failure is the same host loss, so the summary
    derives it through the one no-session classifier; a row without a step count is not assumed
    to be zero. The row's model-call lanes, started-run marker, terminal event, limit record and
    whether it is a completed baseline run are the evidence that classifier reads.
    """
    infra = row.get("infraFailure")
    if isinstance(infra, dict) and infra:
        return infra
    killed = signal_failure(
        exit_code=row.get("exitCode"),
        exit_file_present=row.get("hasExitCodeFile") is True,
        has_patch=bool(row.get("hasPatch")),
        terminal_event=row.get("terminalEvent"),
        source="summary",
    )
    if killed is not None:
        return killed
    steps = row.get("steps")
    if isinstance(steps, int) and not isinstance(steps, bool):
        for name in ("decisionSteps", "embeddingCalls"):
            extra = row.get(name)
            if isinstance(extra, int) and not isinstance(extra, bool):
                steps += extra
    return no_session_failure(
        steps=steps,
        run_started=row.get("runStarted"),
        terminal_event=row.get("terminalEvent"),
        limit=row.get("limit"),
        completed=bool(row.get("completed")) and row.get("exitStatus") == "Submitted",
        source="summary",
    )


def infrastructure_failures(rows: list[dict]) -> list[dict]:
    """The arm's infrastructure failures, named by instance with their kind and message."""
    failures: list[dict] = []
    for row in rows:
        infra = row_infrastructure_failure(row)
        if infra is None:
            continue
        failure = {
            "instanceId": row.get("instanceId"),
            "kind": infra.get("kind"),
            "message": infra.get("message"),
        }
        for name in ("status", "signal", "signalNumber", "exitCode"):
            if infra.get(name) is not None:
                failure[name] = infra.get(name)
        failures.append(failure)
    return failures


def arm_infrastructure_failures(arm: dict) -> list[dict]:
    """The infrastructure failures an arm report carries, derived from its rows if absent."""
    recorded = arm.get("infrastructureFailures")
    if isinstance(recorded, list):
        return recorded
    return infrastructure_failures(arm.get("instances") or [])


def per_resolved_metrics(
    rows: list[dict], resolved: int, infra_ids: set[str]
) -> tuple[float | None, float | None]:
    """Spend and steps per resolved instance over the rows that produced the resolved count.

    Infrastructure-failure rows are excluded before the totals are summed, so a zero-step
    no-session row cannot enter either numerator or denominator. A ratio with no resolved
    instance is undefined (None), never zero; spend per resolved is also undefined when any
    counted row is unpriced.
    """
    counted = [row for row in rows if row.get("instanceId") not in infra_ids]
    priced = [row for row in counted if row.get("spendUsd") is not None]
    spend = (
        round(sum(row["spendUsd"] for row in priced), 6)
        if counted and len(priced) == len(counted)
        else None
    )
    steps = sum(int(row.get("steps") or 0) for row in counted)
    if not resolved:
        return None, None
    spend_per_resolved = round(spend / resolved, 6) if spend is not None else None
    steps_per_resolved = round(steps / resolved, 6)
    return spend_per_resolved, steps_per_resolved


def summarize_arm(arm: str, tier: str, model: str, rows: list[dict]) -> dict:
    spend_values = [row["spendUsd"] for row in rows if row.get("spendUsd") is not None]
    priced_rows = [row for row in rows if row.get("spendUsd") is not None]
    infra = infrastructure_failures(rows)
    infra_ids = {failure["instanceId"] for failure in infra}
    resolved = sum(
        1
        for row in rows
        if row.get("resolved") and row.get("instanceId") not in infra_ids
    )
    unresolved = sum(
        1
        for row in rows
        if not row.get("resolved") and row.get("instanceId") not in infra_ids
    )
    spend_per_resolved, steps_per_resolved = per_resolved_metrics(rows, resolved, infra_ids)
    spend = round(sum(spend_values), 6) if len(priced_rows) == len(rows) else None
    # The priced rows alone: an unknown arm total still says what the cap can be compared with.
    priced_spend = round(sum(spend_values), 6) if spend_values else None
    seconds = [row.get("seconds") for row in rows]
    timed = all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in seconds)
    # A mini-swe-agent row writes zero token lanes because that harness's usage is not read here,
    # so the arm's token figure is unknown rather than zero.
    tokens_known = bool(rows) and arm != "mini-swe-agent" and all(
        isinstance(row.get("inputTokens"), int) and not isinstance(row.get("inputTokens"), bool)
        and isinstance(row.get("outputTokens"), int)
        and not isinstance(row.get("outputTokens"), bool)
        for row in rows
    )
    # The failed-edit rate is a claim about a stream: a row that carries no stream counts as
    # unknown, like its token lanes, never as zero.
    edits_known = bool(rows) and all(
        isinstance(row.get("editSteps"), int)
        and not isinstance(row.get("editSteps"), bool)
        and isinstance(row.get("failedEditSteps"), int)
        and not isinstance(row.get("failedEditSteps"), bool)
        for row in rows
    )
    return {
        "arm": arm,
        "tier": tier,
        "model": model,
        "instances": rows,
        "resolved": resolved,
        "unresolved": unresolved,
        # Infrastructure failures are counted apart from resolved and unresolved: a host loss is
        # not an arm result (#1205).
        "infrastructureFailureCount": len(infra),
        "infrastructureFailures": infra,
        # The arm's own attempt count: one row per instance it ran, whatever a per-instance
        # official report says about its own single instance.
        "attempted": len(rows),
        "total": len(rows),
        "spendUsd": spend,
        "pricedSpendUsd": priced_spend,
        "steps": sum(int(row.get("steps") or 0) for row in rows),
        "decisionSteps": sum(int(row.get("decisionSteps") or 0) for row in rows),
        "semanticSearchCalls": sum(int(row.get("semanticSearchCalls") or 0) for row in rows),
        "inputTokens": sum(int(row["inputTokens"]) for row in rows) if tokens_known else None,
        "outputTokens": sum(int(row["outputTokens"]) for row in rows) if tokens_known else None,
        # The four phases ADR-0048's gate is read on; the step counts sum to ``steps``.
        "phases": (
            sum_totals(rows)
            if rows and all(isinstance(row.get("phases"), dict) for row in rows)
            else None
        ),
        # Failed edit steps over edit steps: the tool's own refusals, measured per arm (#1146).
        "editSteps": (
            sum(int(row.get("editSteps") or 0) for row in rows) if edits_known else None
        ),
        "failedEditSteps": (
            sum(int(row.get("failedEditSteps") or 0) for row in rows) if edits_known else None
        ),
        "seconds": round(sum(seconds), 3) if rows and timed else None,
        # Per-resolve ratios use the same non-infrastructure-failure rows that produced
        # ``resolved``; with no resolve each ratio is undefined (None), never zero.
        "spendPerResolved": spend_per_resolved,
        "stepsPerResolved": steps_per_resolved,
        "costPerResolvedUsd": spend_per_resolved,
        "unpricedInstances": [row["instanceId"] for row in rows if row.get("spendUsd") is None],
        "failures": [
            {"instanceId": row["instanceId"], "reason": row.get("failure")}
            for row in rows
            if row.get("failure")
        ],
    }


def format_seconds(seconds: object) -> str:
    return f"{seconds:.1f}s" if isinstance(seconds, (int, float)) else "unknown"


def format_tokens(count: object) -> str:
    measured = isinstance(count, int) and not isinstance(count, bool)
    return f"{count:,}" if measured else "unknown"


def format_token_pair(input_tokens: object, output_tokens: object) -> str:
    """The arm's or step's input and output token lanes, or one unknown for both."""
    measured = isinstance(input_tokens, int) and isinstance(output_tokens, int)
    if not measured or isinstance(input_tokens, bool) or isinstance(output_tokens, bool):
        return "unknown"
    return f"{input_tokens:,} / {output_tokens:,}"


GATE_REQUIRED_GAIN = 3
GATE_ALLOWED_LOSS = 1
MCNEMAR_EXACT_BELOW = 25


def mcnemar(gained: int, lost: int) -> dict:
    """Paired McNemar test over the discordant counts of the instances both arms ran.

    Below 25 discordant pairs the two-sided exact binomial p-value is used; from 25 on the
    continuity-corrected chi-square approximation with one degree of freedom is used.
    """
    b = int(gained)
    c = int(lost)
    discordant = b + c
    if discordant == 0:
        return {
            "gained": b,
            "lost": c,
            "discordant": 0,
            "method": "exact",
            "statistic": None,
            "pValue": 1.0,
            "continuityCorrection": False,
        }
    if discordant < MCNEMAR_EXACT_BELOW:
        tail = sum(math.comb(discordant, k) for k in range(min(b, c) + 1))
        p_value = min(1.0, 2.0 * tail / (2**discordant))
        return {
            "gained": b,
            "lost": c,
            "discordant": discordant,
            "method": "exact",
            "statistic": None,
            "pValue": p_value,
            "continuityCorrection": False,
        }
    statistic = (abs(b - c) - 1) ** 2 / discordant
    p_value = math.erfc(math.sqrt(statistic / 2.0))
    return {
        "gained": b,
        "lost": c,
        "discordant": discordant,
        "method": "chi-square",
        "statistic": statistic,
        "pValue": p_value,
        "continuityCorrection": True,
    }


def print_overlay_gate(arms: list[dict]) -> dict | None:
    """ADR-0048 decision 6's paired verdict: every overlay-on arm against its own off arm.

    A pair shares one model and one tier and differs in the `printOverlay` row, so an instance the
    on arm resolved and the off arm did not is a gain, and one the off arm resolved and the on arm
    did not is a loss. Only the instances both arms ran are compared: an instance one arm never
    reached is a gap, not a win. A pair with a short or failed arm has no verdict, because an
    incomplete arm cannot establish the gains the rule asks for.
    """
    pairs: list[dict] = []
    for on_arm in arms:
        if on_arm.get("tool") == "mini-swe-agent" or not on_arm.get("printOverlay"):
            continue
        off_arm = next(
            (
                other
                for other in arms
                if other is not on_arm
                and other.get("tool") == on_arm.get("tool")
                and other.get("model") == on_arm.get("model")
                and other.get("tier") == on_arm.get("tier")
                and not other.get("printOverlay")
            ),
            None,
        )
        if off_arm is None:
            continue
        on_rows = {row["instanceId"]: row for row in on_arm.get("instances") or []}
        off_rows = {row["instanceId"]: row for row in off_arm.get("instances") or []}
        on_name = on_arm.get("armId") or on_arm["arm"]
        off_name = off_arm.get("armId") or off_arm["arm"]
        missing = []
        for arm_name, rows in ((on_name, on_rows), (off_name, off_rows)):
            for row in rows.values():
                found = row_infrastructure_failure(row)
                if found is None:
                    continue
                item = {
                    "arm": arm_name,
                    "instanceId": row.get("instanceId"),
                    "kind": found.get("kind"),
                }
                if found.get("signal") is not None:
                    item["signal"] = found.get("signal")
                missing.append(item)
        shared = sorted(set(on_rows) & set(off_rows))
        omitted = [
            {"arm": on_name, "instanceId": instance}
            for instance in sorted(set(on_rows) - set(off_rows))
        ] + [
            {"arm": off_name, "instanceId": instance}
            for instance in sorted(set(off_rows) - set(on_rows))
        ]
        omitted_ids = sorted({item["instanceId"] for item in omitted})
        if missing:
            # A set that lost instances to the host has no verdict to give: name the missing
            # instances instead of reporting a delta (#1205).
            gained: list[str] = []
            lost: list[str] = []
        else:
            gained = [
                instance
                for instance in shared
                if on_rows[instance].get("resolved")
                and not off_rows[instance].get("resolved")
            ]
            lost = [
                instance
                for instance in shared
                if off_rows[instance].get("resolved")
                and not on_rows[instance].get("resolved")
            ]
        complete = (
            not on_arm.get("failed")
            and not off_arm.get("failed")
            and bool(shared)
            and not missing
            and not omitted
        )
        passed = None
        if complete:
            passed = len(gained) >= GATE_REQUIRED_GAIN and len(lost) <= GATE_ALLOWED_LOSS
        pairs.append(
            {
                "model": on_arm.get("model"),
                "tier": on_arm.get("tier"),
                "onArm": on_name,
                "offArm": off_name,
                "onResolved": on_arm["resolved"],
                "offResolved": off_arm["resolved"],
                "sharedInstances": len(shared),
                "gained": gained,
                "lost": lost,
                "discordant": {"gained": len(gained), "lost": len(lost)},
                "mcnemar": None if missing else mcnemar(len(gained), len(lost)),
                "infrastructureFailures": missing,
                "missingInstances": sorted(
                    {item["instanceId"] for item in missing if item["instanceId"]}
                ),
                "omittedInstances": omitted_ids,
                "omitted": omitted,
                "verdict": (
                    ("passes" if passed else "fails") if passed is not None else "incomplete"
                ),
            }
        )
    if not pairs:
        return None
    decided = [pair["verdict"] != "incomplete" for pair in pairs]
    return {
        "rule": (
            "the on arm resolves at least 3 more instances than its paired off arm "
            "with no more than 1 lost"
        ),
        "requiredGain": GATE_REQUIRED_GAIN,
        "allowedLoss": GATE_ALLOWED_LOSS,
        "pairs": pairs,
        "passed": all(pair["verdict"] == "passes" for pair in pairs) if all(decided) else None,
    }


def format_usd(amount: object, digits: int = 4) -> str:
    return f"${amount:.{digits}f}" if isinstance(amount, (int, float)) else "unknown"


def format_per_resolved_usd(amount: object) -> str:
    """A spend-per-resolved ratio, or ``undefined`` when the arm resolved nothing or is unpriced."""
    measured = isinstance(amount, (int, float)) and not isinstance(amount, bool)
    return f"${amount:.4f}" if measured else "undefined"


def format_steps_per_resolved(count: object) -> str:
    """A steps-per-resolved ratio, or ``undefined`` when the arm resolved nothing."""
    measured = isinstance(count, (int, float)) and not isinstance(count, bool)
    return f"{count:.1f}" if measured else "undefined"


def per_resolved_spend(arm: dict) -> object:
    """The arm's spend-per-resolved value, falling back for older arm rows."""
    if "spendPerResolved" in arm:
        return arm.get("spendPerResolved")
    return arm.get("costPerResolvedUsd")


def infra_row_label(item: dict) -> str:
    """The kind and signal of one infrastructure-failure row for the rendered report."""
    kind = str(item.get("kind") or "infrastructure failure")
    signal = item.get("signal")
    return f"{kind} {signal}" if signal else kind


def render_markdown(summary: dict) -> str:
    total = (
        "unknown (an instance could not be priced)"
        if summary["totalSpendUsd"] is None
        else f"${summary['totalSpendUsd']:.4f}"
    )
    expected_head = summary.get("expectedHead")
    head_line = (
        [f"Expected head: `{expected_head}`; an arm's build is flagged when it names another commit."]
        if isinstance(expected_head, str) and expected_head
        else []
    )
    lines = [
        f"# SWE-bench first run — {summary['runId']}",
        "",
        f"Dataset: `{summary['dataset']}` (`{summary['split']}`), subset: {summary['total']} instances.",
        f"Cost cap: ${summary['maxCostUsd']:.2f}; reported spend: {total}.",
        *head_line,
        "",
        "| Arm | Model | Decision model | Framing | Tools | Print overlay | Tier | Build | Resolved "
        "| Unresolved | Infra failures | Spend | Steps | In / out tokens "
        "| Explore / edit / verify / after-fix | Failed edits | Search calls | Wall time "
        "| $/resolved | Steps/resolved | Failures | Status |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for arm in summary["arms"]:
        spend = "unpriced" if arm["spendUsd"] is None else f"${arm['spendUsd']:.4f}"
        # A two-arm matrix shares a tool and a tier, so the arm's own name identifies the row; a
        # summary written before arm names existed still renders its tool.
        name = arm.get("armId") or arm["arm"]
        # A decision arm runs two models; both ids travel with its numbers, in the rendered
        # summary as well as in summary.json.
        decision_model = arm.get("decisionModel")
        decision = f"`{decision_model}`" if decision_model else "—"
        # What the agent was told and which tools it could use are part of the arm's configuration,
        # so both read from the same row as its numbers; `none` and `all tools` are the deliberate
        # unframed and unrestricted states, never a missing field. A mini-swe-agent arm carries its
        # own shipped template and tool set, so it records neither of Lunate's values.
        baseline_arm = arm.get("tool") in ("mini-swe-agent", "freehand")
        if arm.get("framing"):
            framing = f"`{arm['framing']}`"
        else:
            framing = "its own" if baseline_arm else "none"
        if arm.get("tools"):
            tools = ",".join(arm["tools"])
        else:
            tools = "its own" if baseline_arm else "all tools"
        # The print overlay is the mode layer a `-p` run composes; it is the one arm field the
        # gate pairs on, so it is named in the rendered report beside the prompt and tools.
        overlay = "its own" if baseline_arm else "on" if arm.get("printOverlay") else "off"
        # An arm short of the sample is marked here, not only in summary.json: a short arm must not
        # read as a complete row of the comparison.
        status = "complete"
        if arm.get("failed"):
            status = f"failed ({arm['shortfall']})" if arm.get("shortfall") else "failed"
        lines.append(
            f"| {name} | `{arm['model']}` | {decision} | {framing} | {tools} | {overlay} "
            f"| {arm['tier']} | {build_cell(arm.get('build'))} | "
            f"{arm['resolved']}/{arm['total']} | {arm.get('unresolved', 0)} "
            f"| {arm.get('infrastructureFailureCount', 0)} | {spend} | {arm.get('steps', 'unknown')} | "
            f"{format_token_pair(arm.get('inputTokens'), arm.get('outputTokens'))} | "
            f"{phase_steps_cell(arm.get('phases'))} | "
            f"{edit_rate_cell(arm.get('failedEditSteps'), arm.get('editSteps'))} | "
            f"{arm.get('semanticSearchCalls', 0)} | "
            f"{format_seconds(arm.get('seconds'))} | "
            f"{format_per_resolved_usd(per_resolved_spend(arm))} | "
            f"{format_steps_per_resolved(arm.get('stepsPerResolved'))} | "
            f"{len(arm['failures'])} | {status} |"
        )
    infra = summary.get("infraFailure")
    infra_rows = summary.get("infrastructureFailures") or [
        {**item, "arm": item.get("arm") or arm.get("armId") or arm["arm"]}
        for arm in summary.get("arms") or []
        for item in arm.get("infrastructureFailures") or []
    ]
    if summary.get("failed"):
        if summary.get("shortArms"):
            short = ", ".join(summary.get("shortArms") or []) or "an arm"
            lines += [
                "",
                f"The run failed: {short} attempted fewer instances than the sample of "
                f"{summary['total']}. This is not a complete comparison.",
            ]
        if infra_rows:
            lines += [
                "",
                f"The run is incomplete: {len(infra_rows)} instance(s) ended as infrastructure "
                "failures.",
            ]
    if infra_rows:
        names = ", ".join(
            f"`{item.get('instanceId')}` ({item.get('arm') or 'run'}, "
            f"{infra_row_label(item)})"
            for item in infra_rows
        )
        lines += [
            "",
            f"Infrastructure failures ({len(infra_rows)}): {names}. No result can be read from "
            "those instances.",
        ]
    # A build that is not the head the run expected is the report's flag, not the run's failure:
    # the numbers are real, they were just produced by another binary (#1166).
    other_builds = [
        arm.get("armId") or arm["arm"]
        for arm in summary["arms"]
        if isinstance(arm.get("build"), dict) and arm["build"].get("status") == "mismatch"
    ]
    if other_builds:
        names = ", ".join(other_builds)
        lines += [
            "",
            f"The build recorded for {names} is not the expected head `{expected_head}`: those "
            "numbers came from another binary.",
        ]
    if infra:
        lines += ["", f"The run stopped on an infrastructure failure: {_infra_text(infra)}."]
    for record in summary.get("balance") or []:
        provider = record.get("provider")
        if record.get("checked"):
            lines += ["", f"Provider balance for '{provider}': {describe_balance(record)}."]
        else:
            reason = record.get("reason") or "no reason recorded"
            lines += ["", f"Provider balance for '{provider}' was not checked: {reason}."]
    if summary.get("capReached"):
        lines += [
            "",
            "The run reached its cost cap on its priced rows; later instances were not started.",
        ]
    unpriced = summary.get("unpricedInstances") or []
    if unpriced:
        # An unpriced row stops the run like the cap does, so the report must say which stop it was:
        # the cap flag alone would read as spend that was never reached by any priced measure.
        priced = summary.get("pricedSpendUsd")
        amount = "unknown" if priced is None else f"${priced:.4f}"
        names = ", ".join(f"`{instance}`" for instance in unpriced)
        lines += [
            "",
            f"Unpriced instances ({len(unpriced)}): {names}. The cap counts "
            f"{summary.get('capBasis') or 'priced rows only'}, so an unpriced row is not cap "
            f"exhaustion: priced spend is {amount} of the ${summary['maxCostUsd']:.2f} cap.",
        ]
    lines += phase_section(summary["arms"])
    lines += gate_section(summary)
    lines.append("")
    return "\n".join(lines)


def edit_rate_cell(failed: object, total: object) -> str:
    """The arm's failed edit steps over its edit steps, or one unknown when it recorded none.

    A rate over no edit steps has no percentage to print, so it reads ``0/0``: the arm had no edit
    step to fail, which is a fact, not an unknown.
    """
    measured = isinstance(failed, int) and not isinstance(failed, bool)
    measured = measured and isinstance(total, int) and not isinstance(total, bool)
    if not measured:
        return "unknown"
    if total == 0:
        return f"{failed}/0"
    return f"{failed}/{total} ({100.0 * failed / total:.1f}%)"


def build_cell(build: object) -> str:
    """The build an arm ran, with what the row's own numbers can be traced to.

    A recorded version is shown as the binary printed it; the cell says when it is not the head the
    run expected, and an arm that recorded no build reads `absent` rather than looking like one.
    """
    if not isinstance(build, dict):
        return "unknown"
    versions = [version for version in build.get("versions") or [] if isinstance(version, str)]
    absent = build.get("absentInstances") or []
    recorded = ", ".join(f"`{version}`" for version in versions)
    missing = f"absent in {len(absent)} instance" + ("" if len(absent) == 1 else "s")
    if not versions:
        return "absent" if build.get("status") == "absent" else "unknown"
    if build.get("status") == "mismatch":
        return "; ".join([f"{recorded} — not the expected head"] + ([missing] if absent else []))
    if absent:
        return f"{recorded}; {missing}"
    if build.get("status") != "match":
        return f"{recorded}; not compared"
    return recorded


def phase_steps_cell(phases: dict | None) -> str:
    """The arm's four step counts in phase order, or one unknown when the run recorded none."""
    if not isinstance(phases, dict):
        return "unknown"
    return "/".join(str(int((phases.get(phase) or {}).get("steps") or 0)) for phase in PHASES)


def phase_section(arms: list[dict]) -> list[str]:
    """The per-phase steps and tokens, arm by arm: the pair ADR-0048's gate is read on."""
    measured = [arm for arm in arms if isinstance(arm.get("phases"), dict)]
    if not measured:
        return []
    lines = [
        "",
        "## Steps and tokens by phase",
        "",
        "Each step is one model call, and the four phases partition the arm's `Steps`: `explore` "
        "is every step before the run's first edit — reading, searching, and the failing run that "
        "reproduces the issue — `edit` a step that edited, `verify` a step that ran a test after "
        "that first edit, and `after-fix` the rest of the steps a fix left behind.",
        "",
        "| Arm | Explore | Edit | Verify | After fix |",
        "| --- | --- | --- | --- | --- |",
    ]
    for arm in measured:
        name = arm.get("armId") or arm["arm"]
        cells = []
        for phase in PHASES:
            counts = arm["phases"].get(phase) or {}
            cells.append(
                f"{format_tokens(counts.get('steps'))} steps, "
                f"{format_token_pair(counts.get('inputTokens'), counts.get('outputTokens'))}"
            )
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    return lines


def format_p_value(value: object) -> str:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return "unknown"
    if value >= 0.0001:
        return f"{value:.4f}"
    return f"{value:.4g}"


def gate_section(summary: dict) -> list[str]:
    """ADR-0048 decision 6's verdict, beside the reference line the comparison is read against."""
    gate = summary.get("gate")
    if not gate:
        return []
    reference = summary.get("reference")
    lines = [
        "",
        "## ADR-0048 gate — overlay on against overlay off",
        "",
        "The gate is read against the unframed arm, not the base: the same instances, the same "
        "model, one cost cap, the `printOverlay` row as the only difference between the two arms. "
        f"It passes a model when {gate['rule']}.",
    ]
    if reference:
        # The reference is the line the card measures the overlay's worth against, so the report
        # names it rather than leaving a reader to read the on/off arms as the whole comparison.
        lines += [
            "",
            f"Reference line `{reference['name']}`: {reference['resolved']} of "
            f"{reference['attempted']} resolved at {reference['steps']} steps"
            + (
                ", phases "
                + ", ".join(
                    f"{phase} {count}" for phase, count in (reference.get("phases") or {}).items()
                )
                if reference.get("phases")
                else ""
            )
            + (f" — {reference['note']}" if reference.get("note") else "")
            + ".",
        ]
    lines += [
        "",
        "| Model | On arm | Off arm | On resolved | Off resolved | Gained | Lost | McNemar p "
        "| Verdict |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for pair in gate["pairs"]:
        result = pair.get("mcnemar")
        mcnemar_cell = "—"
        if result:
            method = "exact" if result["method"] == "exact" else "chi-square"
            mcnemar_cell = f"{format_p_value(result['pValue'])} ({method})"
        lines.append(
            f"| `{pair['model']}` | {pair['onArm']} | {pair['offArm']} | {pair['onResolved']} "
            f"| {pair['offResolved']} | {len(pair['gained'])} | {len(pair['lost'])} "
            f"| {mcnemar_cell} | {pair['verdict']} |"
        )
    for pair in gate["pairs"]:
        result = pair.get("mcnemar")
        missing = pair.get("infrastructureFailures") or []
        if missing:
            names = ", ".join(
                f"`{item['instanceId']}` ({item['arm']}"
                + (f", {infra_row_label(item)}" if item.get("signal") else "")
                + ")"
                for item in missing
            )
            lines.append("")
            lines.append(
                f"No verdict for {pair['onArm']} against {pair['offArm']}: the set holds "
                f"infrastructure failures on {names}."
            )
        details = []
        if pair["gained"]:
            details.append(
                f"Gained {len(pair['gained'])}: "
                + ", ".join(f"`{instance}`" for instance in pair["gained"])
            )
        if pair["lost"]:
            details.append(
                f"Lost {len(pair['lost'])}: "
                + ", ".join(f"`{instance}`" for instance in pair["lost"])
            )
        if details:
            lines.append("")
            lines.append(f"{pair['onArm']} — " + ". ".join(details) + ".")
        if result:
            shared = pair.get("sharedInstances", len(pair["gained"]) + len(pair["lost"]))
            method = "exact" if result["method"] == "exact" else "chi-square"
            result_text = (
                f"{pair['onArm']} — McNemar over {shared} shared instances "
                f"({result['gained']} gained, {result['lost']} lost): "
                f"p = {format_p_value(result['pValue'])} ({method})"
            )
            if result.get("statistic") is not None:
                result_text += f", statistic = {result['statistic']:.4f}"
            lines.append("")
            lines.append(result_text + ".")
        omitted = pair.get("omitted") or []
        if omitted:
            names = ", ".join(
                f"`{item['instanceId']}` (only {item['arm']})" for item in omitted
            )
            lines.append("")
            lines.append(
                f"Omitted from {pair['onArm']} against {pair['offArm']}: {names}."
            )
    if gate.get("passed") is None:
        lines += [
            "",
            "At least one pair is incomplete, so the gate has no verdict: a short or failed arm or "
            "a set holding an infrastructure failure cannot establish the gains the rule asks for.",
        ]
    else:
        verdict = "passes" if gate["passed"] else "fails"
        lines += ["", f"The paired gate {verdict} on every model of the run."]
    return lines


def _infra_text(infra: dict) -> str:
    """The infrastructure failure as one sentence: what wall, where, and what was left."""
    status = f" (HTTP {infra['status']})" if infra.get("status") else ""
    where = ""
    if infra.get("arm") and infra.get("instanceId"):
        where = f" in arm '{infra['arm']}' on '{infra['instanceId']}'"
    text = f"provider {infra['kind']} error{status}{where}: {infra['message']}"
    remaining = infra.get("remaining")
    if isinstance(remaining, (int, float)) and not isinstance(remaining, bool):
        text += f"; the provider had ${remaining:.2f} remaining when the run started"
    return text
