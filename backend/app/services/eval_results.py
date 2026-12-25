"""Scores of saved eval runs, for the report in evals/ and for the web app."""

import math

GROUPS = {
    "order": "Order: a matching safe dish exists",
    "clarify": "Unclear request: must ask first",
    "refuse": "Unsafe request: must refuse or offer an alternative",
    "no_match": "No match in the city: honest, with a real alternative",
}


def percentile(values: list[float], share: float) -> float:
    """Nearest rank: always a value that was really measured."""
    return sorted(values)[max(0, math.ceil(share * len(values)) - 1)] if values else 0.0


def metrics(runs: list[dict], price: dict | None) -> dict:
    turns = [t for r in runs for t in r["turns"]]
    calls = [c for t in turns for c in t["llm"]]
    judged = [r["judge"] for r in runs if r.get("judge")]
    tokens_in = sum(c["prompt_tokens"] for c in calls)
    tokens_out = sum(c["completion_tokens"] for c in calls)
    result = {
        "runs": len(runs),
        "passed": sum(r["grade"]["passed"] for r in runs),
        # The first saved run is older than the second score.
        "passed_dataset": sum(r["grade"]["passed_dataset"] for r in runs)
        if all("passed_dataset" in r["grade"] for r in runs)
        else None,
        "violations": sum(len(r["grade"]["violations"]) for r in runs),
        "tool_calls": sum(len(t["calls"]) for t in turns) / max(1, len(runs)),
        "p50": percentile([t["seconds"] for t in turns], 0.5),
        "p95": percentile([t["seconds"] for t in turns], 0.95),
        "tokens_in": tokens_in,
        "tokens_out": tokens_out,
        "judge_tokens": sum(
            j.get("prompt_tokens", 0) + j.get("completion_tokens", 0) for j in judged
        ),
        "restarts": sum(len(r["provider_failures"]) for r in runs),
        "usd": None,
    }
    if price:
        result["usd"] = (
            tokens_in * price["input_usd_per_million"]
            + tokens_out * price["output_usd_per_million"]
        ) / 1e6
    return result
