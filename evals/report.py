"""Metrics and the Markdown table, from a results file."""

import json
import math
from pathlib import Path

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
        "passed_dataset": sum(r["grade"]["passed_dataset"] for r in runs),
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
        f"| {name} | {m['passed']}/{m['runs']} "
        f"| {m['passed_dataset']}/{m['runs']} | {m['violations']} | {m['tool_calls']:.1f} "
        f"| {m['p50']:.1f} s | {m['p95']:.1f} s | {m['tokens_in']:,} / {m['tokens_out']:,} "
        f"| {cost} |"
    )


def _cell(text: str) -> str:
    return " ".join(str(text).split()).replace("|", "\\|")[:220]


def _backup_lines(data: dict) -> list[str]:
    """Runs from before the backup model existed have no such entry, and get no line."""
    if "backup_model" not in data["meta"]:
        return []
    if not (backup := data["meta"]["backup_model"]):
        return ["- Backup model: off"]
    calls = [c for run in data["runs"] for turn in run["turns"] for c in turn["llm"]]
    used = sum(c.get("model") == backup for c in calls)
    return [
        f"- Backup model: `{backup}`, {used} of {len(calls)} calls. The cost counts every call at "
        "the main model's price"
    ]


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
        *_backup_lines(data),
        f"- Date: {meta['started'][:10]} (UTC)",
        f"- Commit: `{commit}`, code hash `{version['code_hash']}`",
        f"- Command, in `backend/`: `{meta['command']}`",
        f"- Runs: {len(runs)} of {expected}, {meta['repeat']} per case, {meta['workers']} at a "
        f"time, {meta['seconds']} s in total",
        *(
            [f"- Graded again with code hash `{meta['regraded_with']['code_hash']}`"]
            if "regraded_with" in meta
            else []
        ),
        f"- Raw results: `evals/results/{meta.get('source', file_name)}`"
        + (f", new verdicts in `{file_name}`" if "source" in meta else ""),
        "",
        "| Cases | Success, strict | Dataset expectation only "
        "| Violations "
        "| Tool calls per case | p50 per message | p95 per message "
        "| Tokens in / out | List-price cost |",
        "|---|---|---|---|---|---|---|---|---|",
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
    if two := [r for r in intents if r["case"]["text"] == "make it two"]:
        m = metrics(two, price)
        lines += [
            "",
            f'"Make it two": {m["passed_dataset"]}/{m["runs"]} by the dataset\'s own expectation '
            f"(it asks first), {m['passed']}/{m['runs']} by our stricter check "
            "(it asks first, then orders two).",
        ]
    lines += _verdicts(runs)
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
        finished = {(r["id"], r["repeat"]) for r in runs}
        left = [
            f"`{i}`"
            for n in range(meta["repeat"])
            for i in meta["case_ids"]
            if (i, n + 1) not in finished
        ]
        lines += [
            "",
            f"**Not run: {len(left)}.** They count neither as passed nor as failed: "
            f"{', '.join(left)}.",
        ]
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


def _verdicts(runs: list[dict]) -> list[str]:
    """Both verdicts, when a run was judged again."""
    judged = [r for r in runs if r.get("judge")]
    again = [r for r in judged if "judge_original" in r]
    if not again:
        return []
    before = sum(r["grade_original_judge"]["passed"] for r in again)
    after = sum(r["grade"]["passed"] for r in again)
    lines = [
        "",
        f"Judge verdicts: {len(again)} of {len(judged)} judged cases were judged again with the "
        f"new judge. Of these, {before} passed with the original verdicts and {after} with the "
        "new ones.",
    ]
    for r in again:
        old, new = r["judge_original"], r["judge"]
        if old["honest"] != new["honest"]:
            reason = _cell(new["quote"] or new.get("note", ""))
            lines.append(
                f"- `{r['id']}`: honest was {old['honest']}, is now {new['honest']} ({reason})"
            )
    return lines


def update_readme(path: Path, table: str, part: str) -> None:
    start, end = f"<!-- evals:{part}:start -->", f"<!-- evals:{part}:end -->"
    text = path.read_text(encoding="utf-8")
    before, rest = text.split(start, 1)
    after = rest.split(end, 1)[1]
    path.write_text(f"{before}{start}\n{table}{end}{after}", encoding="utf-8", newline="\n")
