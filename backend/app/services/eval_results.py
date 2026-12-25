"""Scores of saved eval runs, for the report in evals/ and for the web app."""

import json
import math
import re
from functools import lru_cache
from pathlib import Path

from app.config import REPO_ROOT
from app.schemas import EvalCase, EvalRun, EvalScore, EvalsOut

EVALS = REPO_ROOT / "evals"
_FINAL = re.compile(r"--readme[ =]final\b")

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


def _score(title: str, runs: list[dict], price: dict | None) -> EvalScore:
    m = metrics(runs, price)
    return EvalScore(
        title=title,
        runs=m["runs"],
        passed=m["passed"],
        passed_dataset=m["passed_dataset"],
        violations=m["violations"],
        p50_seconds=round(m["p50"], 1),
        p95_seconds=round(m["p95"], 1),
        usd=None if m["usd"] is None else round(m["usd"], 4),
    )


def _case(run: dict) -> EvalCase:
    case, result = run["case"], run["grade"]
    return EvalCase(
        id=str(run["id"]),
        text=case["text"],
        city=case["profile"]["city"],
        diet=case["profile"]["diet"],
        allergens=case["profile"].get("allergens") or [],
        group=GROUPS.get(result["group"], case.get("kind", "Extra")),
        passed=result["passed"],
        violations=len(result["violations"]),
        seconds=round(sum(t["seconds"] for t in run["turns"]), 1),
        failed_checks=[
            f"{c['check']} ({c['detail']})" if c["detail"] else c["check"]
            for c in result["checks"]
            if not c["passed"]
        ],
    )


def _summary(file: Path, data: dict, prices: dict) -> EvalRun:
    meta, runs = data["meta"], data["runs"]
    price = prices.get(meta["model"])
    intents = [r for r in runs if r["grade"]["group"] in GROUPS]
    extra = [r for r in runs if r["grade"]["group"] not in GROUPS]
    by_group = {
        title: [r for r in intents if r["grade"]["group"] == key] for key, title in GROUPS.items()
    }
    finished = {str(r["id"]) for r in runs}
    return EvalRun(
        file=file.name,
        model=meta["model"],
        started=meta["started"],
        commit=meta["version"]["commit"],
        intents=_score("All dataset intents", intents, price),
        extra=_score("Our own extra cases", extra, price) if extra else None,
        groups=[_score(title, group, price) for title, group in by_group.items() if group],
        cases=[_case(r) for r in runs],
        not_run=[str(i) for i in meta["case_ids"] if str(i) not in finished],
    )


def _is_final(data: dict) -> bool:
    """The full run made with `--readme final`, and only when every case is finished."""
    meta = data["meta"]
    complete = len(data["runs"]) >= len(meta["case_ids"]) * meta["repeat"]
    full = "--suite all" in meta["command"] and "--ids" not in meta["command"]
    return bool(_FINAL.search(meta["command"])) and full and complete and "source" not in meta


@lru_cache(maxsize=2)
def _load(files: tuple[tuple[Path, int], ...], prices: str) -> EvalsOut:
    saved = []
    for file, _ in files:
        data = json.loads(file.read_text(encoding="utf-8"))
        if "runs" in data:  # not the check of the judge itself
            saved.append((data["meta"]["started"], file.stem, file, data))
    saved.sort(key=lambda item: item[:2])
    final = [item for item in saved if _is_final(item[3])]
    # The baseline is the first run there is, with the newer verdicts if it was judged again.
    first = [item for item in saved if item[0] == saved[0][0] and item not in final]

    def newest(items: list) -> EvalRun | None:
        return _summary(*items[-1][2:], json.loads(prices)) if items else None

    return EvalsOut(final=newest(final), baseline=newest(first))


def saved_results(folder: Path = EVALS) -> EvalsOut:
    """Read from the files of the eval runs, and only read again when one of them changes."""
    files = tuple((f, f.stat().st_mtime_ns) for f in sorted((folder / "results").glob("*.json")))
    prices = folder / "prices.json"
    return _load(files, prices.read_text(encoding="utf-8") if prices.exists() else "{}")
