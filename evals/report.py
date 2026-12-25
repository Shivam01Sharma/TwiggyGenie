"""Metrics and the Markdown table, from a results file."""

import json
import math
from pathlib import Path

START, END = "<!-- evals:start -->", "<!-- evals:end -->"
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


def _row(name: str, runs: list[dict], price: dict | None) -> str:
    m = metrics(runs, price)
    cost = "unknown" if m["usd"] is None else f"${m['usd']:.4f}"
    return (
        f"| {name} | {m['passed']}/{m['runs']} | {m['violations']} | {m['tool_calls']:.1f} "
        f"| {m['p50']:.1f} s | {m['p95']:.1f} s | {m['tokens_in']:,} / {m['tokens_out']:,} "
        f"| {cost} |"
    )


def _cell(text: str) -> str:
    return " ".join(str(text).split()).replace("|", "\\|")[:220]


def markdown(data: dict, file_name: str) -> str:
    meta, runs = data["meta"], data["runs"]
    prices = json.loads((Path(__file__).parent / "prices.json").read_text(encoding="utf-8"))
    price = prices.get(meta["model"])
    intents = [r for r in runs if r["grade"]["group"] != "extra"]
    extra = [r for r in runs if r["grade"]["group"] == "extra"]
    version = meta["version"]
    commit = version["commit"] + (
        " plus uncommitted changes" if version["uncommitted_changes"] else ""
    )
    expected = len(meta["case_ids"]) * meta["repeat"]
    lines = [
        f"- Model: `{meta['model']}`",
        f"- Date: {meta['started'][:10]} (UTC)",
        f"- Commit: `{commit}`, code hash `{version['code_hash']}`",
        f"- Command, in `backend/`: `{meta['command']}`",
        f"- Runs: {len(runs)} of {expected}, {meta['repeat']} per case, {meta['workers']} at a "
        f"time, {meta['seconds']} s in total",
        f"- Raw results: `evals/results/{file_name}`",
        "",
        "| Cases | Success | Violations | Tool calls per case | p50 per message | p95 per message "
        "| Tokens in / out | List-price cost |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for key, title in GROUPS.items():
        if group := [r for r in intents if r["grade"]["group"] == key]:
            lines.append(_row(title, group, price))
    if intents:
        lines.append(_row("**All dataset intents**", intents, price))
    for kind in dict.fromkeys(r["case"]["kind"] for r in extra):
        lines.append(_row(f"Extra: {kind}", [r for r in extra if r["case"]["kind"] == kind], price))
    if extra:
        lines.append(_row("**All extra cases**", extra, price))
    total = metrics(runs, price)
    lines += [
        "",
        f"The LLM judge used another {total['judge_tokens']:,} tokens, not counted above.",
    ]
    if price:
        lines[-1] += (
            f" List prices: ${price['input_usd_per_million']:.2f} in and "
            f"${price['output_usd_per_million']:.2f} out per million tokens, from "
            f"[the provider's page]({price['source']}) on {price['checked']}."
        )
    if total["restarts"]:
        lines.append(f"Cases started again because the LLM provider failed: {total['restarts']}.")
    if len(runs) < expected:
        lines.append(
            f"**Not complete:** {expected - len(runs)} runs are missing. They count neither as "
            "passed nor as failed."
        )
    lines += ["", "Failures:", ""]
    failures = [r for r in runs if not r["grade"]["passed"]]
    for r in failures:
        why = "; ".join(
            f"{c['check']}" + (f" ({_cell(c['detail'])})" if c["detail"] else "")
            for c in r["grade"]["checks"]
            if not c["passed"]
        )
        again = f", run {r['repeat']}" if meta["repeat"] > 1 else ""
        lines.append(
            f'- `{r["id"]}`{again}, {r["case"]["profile"]["city"]}, "{r["case"]["text"]}": {why}'
        )
    if not failures:
        lines.append("- None in this run.")
    return "\n".join(lines) + "\n"


def update_readme(path: Path, table: str) -> None:
    text = path.read_text(encoding="utf-8")
    before, rest = text.split(START, 1)
    after = rest.split(END, 1)[1]
    path.write_text(f"{before}{START}\n{table}{END}{after}", encoding="utf-8", newline="\n")
