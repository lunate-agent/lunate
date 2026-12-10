"""The provider balance that guards a run's spend, read before the first instance.

A published run has one cost cap, but the cap only bounds what the harness spends: it says nothing
about whether the provider can serve that spend. Run ``1044-frontier-baseline`` started with
``$2.46`` left of a ``$60`` balance, spent its cap on ``HTTP 402`` refusals, and reported an
ordinary completed run. This module asks the provider what remains and turns a balance below the
cap into a refusal the orchestrator raises before any instance starts.

Two provider shapes exist, and they are not interchangeable:

- A **balance** (OpenRouter) is dollars: credits bought minus credits used, so it compares with the
  run's cap directly.
- A **quota** (opencode-go) is a percentage per rolling/weekly/monthly window with a ``resetsAt``
  time. A percentage cannot be compared with a dollar cap, so an exhausted window refuses and the
  record says the comparison was not possible; a window that states money is compared like a
  balance.

The endpoint lives in the run definition, so a test points the same field at a local stub and no
test reaches a live provider.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

REQUEST_TIMEOUT_SECONDS = 20

WINDOW_NAMES = ("rolling", "weekly", "monthly")
PERCENT_USED_KEYS = ("percent", "percentUsed", "usedPercent", "used_percent")
PERCENT_REMAINING_KEYS = ("percentRemaining", "remainingPercent", "remaining_percent")
RESET_KEYS = ("resetsAt", "resets_at", "resetAt", "reset_at")
REMAINING_USD_KEYS = ("remainingUsd", "remaining_usd", "remaining")
LIMIT_USD_KEYS = ("limitUsd", "limit_usd", "limit")
USED_USD_KEYS = ("usedUsd", "used_usd", "used")


class BalanceError(RuntimeError):
    """The provider's balance could not be read, so the run cannot certify its spend."""


def parse_credits(provider: str, endpoint: dict, payload: object) -> dict:
    """A credits body as a balance record: ``total_credits - total_usage`` or a stated remaining."""
    body = _object(payload)
    data = body.get("data") if isinstance(body.get("data"), dict) else body
    remaining = _number(data, REMAINING_USD_KEYS)
    if remaining is None:
        total = _number(data, ("total_credits", "totalCredits"))
        used = _number(data, ("total_usage", "totalUsage"))
        if total is not None and used is not None:
            remaining = total - used
    if remaining is None:
        raise BalanceError(
            f"the credits response from {endpoint['url']} states no balance "
            "(expected total_credits and total_usage, or a remaining amount)"
        )
    return {
        "provider": provider,
        "endpoint": endpoint["url"],
        "kind": "credits",
        "remainingUsd": float(remaining),
        "remainingPercent": None,
        "resetsAt": _text(data, RESET_KEYS),
        "window": None,
        "windows": {},
    }


def parse_quota(provider: str, endpoint: dict, payload: object) -> dict:
    """A usage body as a quota record: the least-remaining window binds."""
    windows = _windows(_object(payload))
    if not windows:
        raise BalanceError(
            f"the usage response from {endpoint['url']} names no rolling, weekly or monthly window"
        )
    parsed: dict[str, dict] = {}
    for name, window in windows.items():
        percent = _remaining_percent(window)
        remaining_usd = _window_remaining_usd(window)
        if percent is None and remaining_usd is None:
            continue
        parsed[name] = {
            "remainingPercent": percent,
            "remainingUsd": remaining_usd,
            "resetsAt": _text(window, RESET_KEYS),
        }
    if not parsed:
        raise BalanceError(
            f"the usage response from {endpoint['url']} states no percent or remaining amount"
        )
    # The binding window is the one with the least left: the earliest wall a run would hit.
    binding = min(
        parsed,
        key=lambda name: (
            parsed[name]["remainingPercent"]
            if parsed[name]["remainingPercent"] is not None
            else 101.0
        ),
    )
    money = [
        entry["remainingUsd"] for entry in parsed.values() if entry["remainingUsd"] is not None
    ]
    return {
        "provider": provider,
        "endpoint": endpoint["url"],
        "kind": "quota",
        "remainingUsd": min(money) if money else None,
        "remainingPercent": parsed[binding]["remainingPercent"],
        "resetsAt": parsed[binding]["resetsAt"],
        "window": binding,
        "windows": parsed,
    }


def balance_refusal(record: dict, cap: float) -> str | None:
    """Why the run must not start on this balance, or None when it covers the cap."""
    provider = record.get("provider")
    endpoint = record.get("endpoint")
    remaining = record.get("remainingUsd")
    if isinstance(remaining, (int, float)) and not isinstance(remaining, bool):
        if remaining < cap:
            reset = _reset_suffix(record.get("resetsAt"))
            return (
                f"provider balance pre-flight for '{provider}': {_usd(remaining)} remaining at "
                f"{endpoint} is below the run's {_usd(cap)} cap{reset}"
            )
        return None
    percent = record.get("remainingPercent")
    if isinstance(percent, (int, float)) and not isinstance(percent, bool) and percent <= 0:
        window = record.get("window") or "rolling"
        reset = _reset_suffix(record.get("resetsAt"))
        return (
            f"provider quota pre-flight for '{provider}': {_percent(percent)} of the {window} "
            f"quota remains at {endpoint}{reset}, so the run's {_usd(cap)} cap cannot be spent; "
            "the provider states a percentage, not a dollar balance"
        )
    return None


def describe_balance(record: dict) -> str:
    """One line naming what remains, for the pre-flight note and the rendered summary."""
    remaining = record.get("remainingUsd")
    percent = record.get("remainingPercent")
    if isinstance(remaining, (int, float)) and not isinstance(remaining, bool):
        text = f"{_usd(remaining)} remaining"
    elif isinstance(percent, (int, float)) and not isinstance(percent, bool):
        text = f"{_percent(percent)} of the {record.get('window') or 'quota'} quota remaining"
    else:
        text = "an unstated amount remaining"
    return f"{text} at {record.get('endpoint')}{_reset_suffix(record.get('resetsAt'))}"


def read_balance(
    provider: str,
    endpoint: dict,
    credential: str,
    environment: dict,
    fetch=None,
) -> dict:
    """Ask the provider for its balance with the arm's own credential, by name."""
    value = environment.get(credential)
    if not value:
        raise BalanceError(
            f"the credential variable '{credential}' is not set, so '{provider}' cannot be asked "
            "for its remaining balance"
        )
    request = fetch or fetch_json
    payload = request(
        endpoint["url"],
        {
            "Authorization": f"Bearer {value}",
            "Accept": "application/json",
            "User-Agent": "lunate-swebench-run",
        },
        REQUEST_TIMEOUT_SECONDS,
    )
    parser = parse_credits if endpoint["kind"] == "credits" else parse_quota
    return parser(provider, endpoint, payload)


def fetch_json(url: str, headers: dict, timeout: float) -> object:
    """One JSON GET, with the provider's own status and body in the failure."""
    request = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8", errors="replace")
            status = response.status
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", errors="replace")
        error.close()
        raise BalanceError(
            f"HTTP {error.code} from {url}: {_clip(body) or error.reason}"
        ) from error
    except (urllib.error.URLError, OSError) as error:
        reason = getattr(error, "reason", error)
        raise BalanceError(f"{url} could not be read: {reason}") from error
    if not 200 <= status < 300:
        raise BalanceError(f"HTTP {status} from {url}: {_clip(body)}")
    try:
        return json.loads(body)
    except json.JSONDecodeError as error:
        raise BalanceError(f"{url} answered with a body that is not JSON: {_clip(body)}") from error


def _windows(body: dict) -> dict[str, dict]:
    root = body
    for key in ("data", "usage", "quotas"):
        nested = root.get(key)
        if isinstance(nested, dict):
            root = nested
    named = {
        name: root[name]
        for name in WINDOW_NAMES
        if isinstance(root.get(name), dict)
    }
    if named:
        return named
    # An unfamiliar shape still works when its windows carry a percent under any key.
    return {
        name: value
        for name, value in root.items()
        if isinstance(value, dict) and _remaining_percent(value) is not None
    }


def _remaining_percent(window: dict) -> float | None:
    stated = _number(window, PERCENT_REMAINING_KEYS)
    if stated is not None:
        return stated
    used = _number(window, PERCENT_USED_KEYS)
    return None if used is None else 100.0 - used


def _window_remaining_usd(window: dict) -> float | None:
    stated = _number(window, REMAINING_USD_KEYS)
    if stated is not None:
        return stated
    limit = _number(window, LIMIT_USD_KEYS)
    used = _number(window, USED_USD_KEYS)
    return None if limit is None or used is None else limit - used


def _object(payload: object) -> dict:
    if not isinstance(payload, dict):
        raise BalanceError("the provider answered with something other than a JSON object")
    return payload


def _number(body: dict, keys: tuple[str, ...]) -> float | None:
    for key in keys:
        value = body.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return float(value)
    return None


def _text(body: dict, keys: tuple[str, ...]) -> str | None:
    for key in keys:
        value = body.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _usd(amount: float) -> str:
    return f"${amount:.2f}"


def _percent(percent: float) -> str:
    return f"{percent:g}%"


def _reset_suffix(resets_at: object) -> str:
    return f" (resets at {resets_at})" if resets_at else ""


def _clip(body: str, limit: int = 300) -> str:
    body = " ".join(body.split())
    return body if len(body) <= limit else body[:limit] + "…"
