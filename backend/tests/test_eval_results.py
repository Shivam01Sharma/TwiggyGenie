"""The Evals page shows only what the saved files say, and "final" only for a finished run."""

import copy
import json

import pytest

from app.services import eval_results
from app.services.eval_results import EVALS, saved_results

BASELINE = "20261225-154812-gemini-3.5-flash-lite.json"
FINAL = "python ../evals/run.py --suite all --workers 1 --rpm 15 --readme final"


@pytest.fixture
def saved(tmp_path):
    """A results folder with the real baseline, and a way to add a changed copy of it."""
    (tmp_path / "results").mkdir()
    (tmp_path / "prices.json").write_bytes((EVALS / "prices.json").read_bytes())
    original = json.loads((EVALS / "results" / BASELINE).read_text(encoding="utf-8"))

    def add(name, started="2026-12-26T08:00:00+00:00", complete=True, **meta):
        data = copy.deepcopy(original)
        data["meta"] |= {"started": started, **meta}
        if complete:
            data["meta"]["case_ids"] = [r["id"] for r in data["runs"]]
        (tmp_path / "results" / name).write_text(json.dumps(data), encoding="utf-8")

    add(BASELINE, original["meta"]["started"], complete=False)
    return tmp_path, add


def test_the_baseline_numbers_are_those_of_the_report():
    """The same file gives the table in the README."""
    run = saved_results().baseline
    assert (run.file, run.commit, run.model) == (BASELINE, "52442d6", "gemini-3.5-flash-lite")
    total = run.intents
    assert (total.passed, total.runs, total.violations) == (34, 40, 0)
    assert (total.p50_seconds, total.p95_seconds, total.usd) == (7.2, 19.4, 0.4208)
    assert total.passed_dataset is None  # that score was not in this file yet
    assert (run.extra.passed, run.extra.runs, len(run.not_run)) == (2, 2, 11)
    failed = [c.id for c in run.cases if not c.passed]
    assert failed == ["6", "18", "25", "32", "34", "39"]
    assert all(c.failed_checks for c in run.cases if not c.passed)
    assert sum(g.runs for g in run.groups) == 40


def test_no_final_run_yet(saved):
    folder, _ = saved
    results = saved_results(folder)
    assert results.final is None and results.baseline.file == BASELINE


@pytest.mark.parametrize(
    "change",
    [
        {"complete": False, "command": FINAL},  # stopped at the daily limit
        {"command": FINAL.replace("--readme final", "--readme baseline")},
        {"command": FINAL.replace("--suite all", "--ids 1 2")},
        {"command": FINAL, "source": "another.json"},
        {"command": "python ../evals/run.py --suite all"},
    ],
)
def test_other_runs_are_not_called_final(saved, change):
    folder, add = saved
    add("20261226-080000-model.json", **change)
    results = saved_results(folder)
    assert results.final is None and results.baseline.file == BASELINE


def test_a_finished_final_run_is_shown(saved):
    folder, add = saved
    assert saved_results(folder).final is None
    add("20261226-080000-model.json", command=FINAL)
    results = saved_results(folder)
    assert results.final.file == "20261226-080000-model.json" and not results.final.not_run
    assert results.baseline.file == BASELINE


def test_the_baseline_with_newer_verdicts_replaces_the_old_ones(saved):
    folder, add = saved
    again = BASELINE.replace(".json", "-rejudged.json")
    add(again, "2026-12-25T15:48:12+00:00", complete=False, source=BASELINE)
    (folder / "results" / "20261225-100000-judge-check.json").write_text('{"examples": []}')
    assert saved_results(folder).baseline.file == again


def test_a_server_without_the_files_says_so(tmp_path, client, monkeypatch):
    assert saved_results(tmp_path).model_dump() == {"final": None, "baseline": None}
    body = client.get("/api/evals").json()  # no login
    assert body["baseline"]["intents"]["passed"] == 34


def test_files_are_not_read_again_for_every_visitor(saved, monkeypatch):
    folder, _ = saved
    first = saved_results(folder)
    monkeypatch.setattr(eval_results, "_summary", None)
    assert saved_results(folder) is first
