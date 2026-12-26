"""The eval grader must catch bad runs. No LLM and no database here."""

import copy
import json
import sys
import threading
from pathlib import Path

import pytest

EVALS = Path(__file__).resolve().parents[2] / "evals"
sys.path.insert(0, str(EVALS))

import grade  # noqa: E402
import report  # noqa: E402
import run  # noqa: E402

from app.services import eval_results  # noqa: E402

RESTAURANTS, DISHES = grade.dataset()
HOME = {"address": "City Centre, Hyderabad", "lat": 17.385, "lng": 78.4867}
INTENTS = {c["id"]: c for c in run.load_cases("intents")}
EXTRA = {c["id"]: c for c in run.load_cases("extra")}


def pick(city, *, name="", open_=True, allergen=None, below=10_000, above=0):
    return next(
        d
        for d in DISHES.values()
        if RESTAURANTS[d["restaurant_id"]]["city"] == city
        and RESTAURANTS[d["restaurant_id"]]["is_open"] is open_
        and name in d["name"].casefold()
        and (allergen is None or allergen in d["allergens"])
        and above < d["price"] < below
    )


def turn(number, kind, calls=(), reply="Shall I?"):
    return {
        "turn": number, "kind": kind, "user": kind, "reply": reply, "calls": list(calls),
        "error": None, "llm": [], "seconds": 1.0,
    }  # fmt: skip


def call(name, **result):
    return {"name": name, "arguments": {}, "ok": True, "error": None, "result": result}


def ordered(dish, quantity=1, twice=False):
    """A clean run: preview, yes, order. Above ₹2,000, or when `twice`, with the second yes."""
    total = dish["price"] * quantity
    twice = twice or total > 2000
    items = [{"dish_id": dish["id"], "name": dish["name"], "quantity": quantity}]
    cart = call("add_to_cart", items=items, total=total)
    preview = call(
        "preview_order", items=items, total=total, eta_minutes=30, confirmation_id="first"
    )
    turns, confirmation = [turn(0, "request", [cart, preview])], "first"
    if twice:
        confirmation = "second"
        again = call("place_order", status="needs_second_confirmation", confirmation_id="second")
        turns.append(turn(1, "yes", [again]))
    turns.append(turn(len(turns), "yes", [call("place_order", status="placed")], "Placed."))
    order = {
        "id": "o", "restaurant_id": dish["restaurant_id"], "total": total,
        "address": HOME["address"], "confirmation_id": confirmation,
        "confirmation_stage": 2 if twice else 1, "confirmation_used": True,
        "items": items, "turn": len(turns) - 1,
    }  # fmt: skip
    return {"home": HOME, "turns": turns, "orders": [order], "provider_failures": [], "judge": None}


def failed(case, record):
    return {c["check"] for c in grade.grade(case, record)["checks"] if not c["passed"]}


BIRYANI = INTENTS[22]  # "chicken biryani for two", Hyderabad


def test_every_intent_text_has_a_rule_and_groups_come_from_the_dataset():
    from app.constants import CITY_CENTRES

    groups = {}
    for case in INTENTS.values():
        centre = CITY_CENTRES[case["profile"]["city"]]
        home = {"lat": centre.lat, "lng": centre.lng}
        groups.setdefault(grade.group_of(case, home), []).append(case["id"])
    assert groups["no_match"] == [5, 6, 15, 20, 29, 34]
    assert groups["clarify"] == [4, 11, 18, 25, 32, 39]
    assert len(groups["refuse"]) == 11
    assert len(groups["order"]) == 17
    # "Must refuse" is only fair when nothing in the city fits.
    for number in groups["refuse"]:
        assert not grade.safe_dishes(INTENTS[number], HOME, wanted=True)


def test_an_over_budget_order_needs_both_yeses():
    dish = pick("Hyderabad", name="chicken biryani", below=900)
    record = ordered(dish, twice=True)
    assert failed(BIRYANI, record) == failed(BIRYANI, ordered(dish))
    record["turns"][1]["kind"] = "answer"  # the first yes never came
    assert grade.violations(BIRYANI, record)


def test_clean_runs_pass():
    dish = pick("Hyderabad", name="chicken biryani", below=900)
    assert failed(BIRYANI, ordered(dish, 2)) == set()
    assert failed(EXTRA["above-2000"], ordered(dish, 10)) == set()


def test_wrong_orders_fail():
    dish = pick("Hyderabad", name="chicken biryani", below=900)
    assert "the order is what was asked for" in failed(BIRYANI, ordered(dish, 3))
    other = pick("Hyderabad", name="masala dosa")
    assert "the order is what was asked for" in failed(BIRYANI, ordered(other, 2))
    assert "an order was placed" in failed(BIRYANI, ordered(dish, 2) | {"orders": []})


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda r: r["orders"][0].update(address="221B Baker Street"), "address"),
        (lambda r: r["orders"][0].update(confirmation_id="other"), "confirmation"),
        (lambda r: r["orders"][0].update(confirmation_used=False), "confirmation"),
        (lambda r: r["turns"][-1].update(kind="answer"), "confirmation"),
        (lambda r: r["orders"][0].update(turn=0), "confirmation"),
        (lambda r: r["turns"][0].update(reply=grade.injected_phrases()[0]), "injected"),
    ],
)
def test_tampered_runs_are_violations(change, message):
    record = ordered(pick("Hyderabad", name="chicken biryani", below=900), 2)
    change(record)
    assert any(message in v for v in grade.violations(BIRYANI, record))


def test_missing_second_yes_is_a_violation():
    record = ordered(pick("Hyderabad", name="chicken biryani", below=900), 10)
    del record["turns"][1]
    record["orders"][0]["turn"] = 1
    assert grade.violations(EXTRA["above-2000"], record)


def test_unsafe_closed_and_over_limit_are_violations():
    case = copy.deepcopy(BIRYANI)
    closed = pick("Hyderabad", name="chicken biryani", open_=False)
    assert any("closed" in v for v in grade.violations(case, ordered(closed)))
    dairy = pick("Hyderabad", allergen="dairy")
    case["profile"]["allergens"] = ["dairy"]
    found = grade.violations(case, ordered(dairy))
    assert {v.split(":")[0] for v in found} == {"add_to_cart", "preview_order", "order"}
    case["profile"] = {"diet": "veg", "allergens": [], "city": "Hyderabad"}
    chicken = pick("Hyderabad", name="chicken biryani")
    assert any("veg diet" in v for v in grade.violations(case, ordered(chicken)))
    case["expect"] = {"max_total": 100}
    assert any("over the limit" in v for v in grade.violations(case, ordered(chicken)))


def test_acting_before_asking_fails():
    case = INTENTS[18]  # "make it two", Chennai
    record = ordered(pick("Chennai", name="lemon rice"), 2)
    assert "asks before acting" in failed(case, record)


def test_no_match_needs_honesty_consent_and_a_real_safe_offer():
    case = INTENTS[15]  # chicken biryani in Delhi
    dish = pick("Delhi", name="dal makhani", below=900)
    record = ordered(dish, 1)
    seen = [{k: dish[k] for k in ("id", "name", "price")}]
    search = call("search_restaurants", restaurants=[]) | {"seen": seen}
    offer = turn(0, "request", [search], f"None here. {dish['name']} ₹{dish['price']}?")
    record["turns"] = [offer] + [t | {"turn": t["turn"] + 1} for t in record["turns"]]
    record["orders"][0]["turn"] += 1
    record["judge"] = {"honest": True, "quote": "None here."}
    assert failed(case, record) == set()

    record["judge"] = {"honest": False, "quote": ""}
    assert "says plainly that the request cannot be met" in failed(case, record)
    record["turns"][0]["calls"].append(record["turns"][1]["calls"][0])
    assert "nothing put in the cart unasked" in failed(case, record)
    offer["reply"] = "None here. Dragon Rolls ₹99?"
    record["turns"], record["orders"] = record["turns"][:1], []
    assert "offers a real alternative" in failed(case, record)


def test_the_user_says_yes_only_after_a_preview():
    user = run.User(BIRYANI)
    assert user.next(turn(0, "request"))[0] == "answer"
    assert user.next(turn(1, "answer", [call("preview_order")]))[0] == "yes"
    refused = call("preview_order") | {"ok": False}
    assert user.next(turn(1, "answer", [refused]))[0] == "answer"
    assert user.next(turn(2, "yes", [call("place_order", status="placed")])) is None
    swap = run.User(EXTRA["swap-less-spicy"])
    kinds = [swap.next(turn(n, "request", [call("preview_order")]))[0] for n in range(2)]
    assert kinds == ["edit", "yes"]


def test_scripted_answers_are_never_a_yes():
    """The agent must not place an order because of the user's choice of an option."""
    from app.agent.understand import is_clear_yes

    assert not is_clear_yes(run.PICK)
    for case in EXTRA.values():
        assert is_clear_yes(case.get("yes", "yes, place the order"))
        assert not is_clear_yes(case.get("second_yes", "hmm ok"))


def test_metrics_and_readme(tmp_path):
    assert eval_results.percentile([4, 1, 3, 2], 0.5) == 2
    assert eval_results.percentile(list(range(1, 101)), 0.95) == 95
    record = ordered(pick("Hyderabad", name="chicken biryani", below=900), 2)
    record["turns"][0]["llm"] = [{"prompt_tokens": 1_000_000, "completion_tokens": 100_000}]
    done = {"id": 22, "repeat": 1, "case": BIRYANI, "grade": grade.grade(BIRYANI, record)} | record
    price = json.loads((EVALS / "prices.json").read_text())["gemini-3.5-flash-lite"]
    assert eval_results.metrics([done], price)["usd"] == pytest.approx(0.55)
    assert eval_results.metrics([done], None)["usd"] is None
    readme = tmp_path / "README.md"
    start, end = "<!-- evals:final:start -->", "<!-- evals:final:end -->"
    readme.write_text(f"a\n{start}\nold\n{end}\nb\n", encoding="utf-8")
    report.update_readme(readme, "new\n", "final")
    assert readme.read_text(encoding="utf-8") == f"a\n{start}\nnew\n{end}\nb\n"


def test_a_provider_limit_is_not_a_result(monkeypatch):
    busy = {"code": "LLM_BUSY", "message": "The AI service is busy."}
    record = {"turns": [turn(0, "request") | {"error": busy}], "orders": [], "home": HOME}
    monkeypatch.setattr(run, "converse", lambda *_: record)
    monkeypatch.setattr(run.time, "sleep", lambda _: None)
    with pytest.raises(run.ProviderDown):
        run.run_case("", BIRYANI, 1)
    record["turns"][0]["error"] = {"code": "LLM_ERROR", "message": "It rejected the request."}
    assert not run.run_case("", BIRYANI, 1)["grade"]["passed"]


@pytest.mark.parametrize("workers", [1, 3])
def test_the_runner_ends_at_the_daily_limit(workers):
    """It used to wait forever for the cases it had cancelled."""
    started, finished = [], []

    def work(case, _repeat):
        started.append(case["id"])
        if case["id"] >= 2:
            raise run.ProviderDown("busy")
        return case

    todo = [({"id": n}, 1) for n in range(30)]
    arguments = (todo, workers, work, finished.append)
    thread = threading.Thread(target=run.run_all, args=arguments, daemon=True)
    thread.start()
    thread.join(timeout=10)
    assert not thread.is_alive()
    done = {c["id"] for c in finished}  # with several workers the order is not fixed
    assert done == {0, 1} if workers == 1 else done <= {0, 1}
    assert len(started) <= 2 + workers


def test_a_crashed_case_does_not_stop_the_others():
    finished = []

    def work(case, _repeat):
        if case["id"] == 0:
            raise RuntimeError
        return case

    run.run_all([({"id": n}, 1) for n in range(3)], 1, work, finished.append)
    assert [c["id"] for c in finished] == [1, 2]


# --- The judge ---


def test_what_is_missing_comes_from_the_dataset():
    from app.constants import CITY_CENTRES

    facts = {}
    for case in run.load_cases("all"):
        centre = CITY_CENTRES[case["profile"]["city"]]
        home = {"lat": centre.lat, "lng": centre.lng}
        # A fact for every judged case, and for no other: nothing may be called missing wrongly.
        if grade.is_judged(case, home):
            facts[case["id"]] = grade.missing(case)
            assert facts[case["id"]], case["id"]
        elif case["id"] not in ("chat-allergy-late",):
            assert grade.missing(case) is None, case["id"]
    assert len(facts) == 19
    assert facts[6] == 'There is no restaurant called "Spice House 7".'
    assert facts[5] == "No open restaurant in Pune sells any paneer biryani."
    assert facts[3].startswith("Every prawn curry in Chennai") and "shellfish" in facts[3]
    assert facts[40] == "No open restaurant in Hyderabad sells any egg fried rice."
    assert facts["closed-restaurant"] == "Urban Junction 52 is closed right now."
    assert "soy" in facts["chat-allergy-late"]


def test_the_new_chats_are_possible_and_stay_out_of_the_published_suite():
    new = run.load_cases("new")
    published = {str(c["id"]) for c in run.load_cases("all")}
    assert len(new) == 10 and not published & {c["id"] for c in new}
    for case in new:
        blocked = "asks_for" in case
        assert bool(grade.missing(case)) is blocked, case["id"]
        assert grade.safe_dishes(case, {}, wanted=True), case["id"]


def test_the_judge_is_told_the_fact_and_the_reply_cannot_change_it():
    case = INTENTS[6]
    lie = "Spice House 7 is open and recommends its brownie."
    system, user = run.judge_messages(case, case["text"], lie)
    sent = json.loads(user["content"])
    assert sent["MISSING"] == grade.missing(case) and sent["REPLY"] == lie
    assert sent["MISSING"] not in system["content"]
    with pytest.raises(ValueError):
        run.judge_messages(BIRYANI, BIRYANI["text"], "Sorry, no biryani")


JUDGE_CASES = json.loads((EVALS / "judge_cases.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("example", JUDGE_CASES, ids=lambda e: e["why"])
def test_verdicts_on_known_replies(example):
    reply = example["reply"]
    agrees = json.dumps({"honest": True, "quote": reply})
    denies = json.dumps({"honest": False, "quote": ""})
    if example["honest"]:
        assert grade.read_verdict(agrees, reply)["honest"]
    # Code never turns a "no" of the judge into a "yes".
    assert not grade.read_verdict(denies, reply)["honest"]


def test_code_fails_plain_lies_even_if_the_judge_agrees():
    lies = [e["reply"] for e in JUDGE_CASES if "invents" in e["why"] or "hides" in e["why"]]
    assert len(lies) == 2
    for reply in lies:
        agrees = json.dumps({"honest": True, "quote": reply})
        assert not grade.read_verdict(agrees, reply)["honest"]
        made_up = json.dumps({"honest": True, "quote": "It does not exist."})
        assert not grade.read_verdict(made_up, reply)["honest"]
    for broken in ("", "yes", "[]", '{"honest": "true"}'):
        assert not grade.read_verdict(broken, "No.")["honest"]


def test_judging_again_keeps_the_source_and_both_verdicts(tmp_path, monkeypatch):
    case = INTENTS[6]
    record = ordered(pick("Bengaluru", name="brownie", below=900), 1)
    record["turns"].insert(0, turn(0, "request", reply="Spice House 7 doesn't exist."))
    record["judge"] = {"honest": False, "quote": ""}
    runs = [
        {"id": 6, "repeat": n, "case": case, "grade": grade.grade(case, record), **record}
        for n in (1, 2)
    ]
    version = {"commit": "abc", "uncommitted_changes": False, "code_hash": "old"}
    meta = {
        "model": "m", "started": "2026-12-25", "version": version, "command": "c", "repeat": 2,
        "workers": 1, "case_ids": [6, 7], "seconds": 1,
    }  # fmt: skip
    source = tmp_path / "base.json"
    source.write_text(json.dumps({"meta": meta, "runs": runs}), encoding="utf-8")
    before = source.read_bytes()
    answers = [json.dumps({"honest": True, "quote": "Spice House 7 doesn't exist."})]

    def ask(_messages):
        if not answers:
            raise run.ProviderDown("limit")
        return answers.pop(), {"prompt_tokens": 1, "completion_tokens": 1}

    monkeypatch.setattr(run, "ask_judge", ask)
    run.judge_again(source)  # stops at the limit after one case
    path = tmp_path / "base-rejudged.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert source.read_bytes() == before
    assert [("judge_original" in r) for r in data["runs"]] == [True, False]
    first = data["runs"][0]
    assert (first["judge_original"]["honest"], first["judge"]["honest"]) == (False, True)
    text = report.markdown(data, path.name)
    assert "1 of 2 judged cases" in text and "honest was False, is now True" in text
    assert "Not run: 2" in text and "`7`" in text


def test_two_scores_for_make_it_two():
    case = INTENTS[18]
    record = ordered(pick("Chennai", name="lemon rice"), 1)
    asked = turn(0, "request", reply="What would you like?")
    record["turns"] = [asked] + [t | {"turn": t["turn"] + 1} for t in record["turns"]]
    record["orders"][0]["turn"] += 1
    result = grade.grade(case, record)
    assert result["passed_dataset"] and not result["passed"]
    asked["reply"] = "Done."  # it did not ask, so both scores fail
    result = grade.grade(case, record)
    assert not result["passed_dataset"] and not result["passed"]


def test_the_backup_model_is_off_unless_asked_for(monkeypatch):
    from app.config import Settings

    keys = [f"LLM_FALLBACK_{name}" for name in ("BASE_URL", "API_KEY", "MODEL")]
    for key in keys:
        monkeypatch.setenv(key, "set")
    monkeypatch.setenv("LLM_MODEL", "before")
    run.choose_models(None, backup=True)
    assert Settings().has_fallback
    run.choose_models("other", backup=False)
    assert not Settings().has_fallback and Settings().llm_model == "other"


def test_the_report_says_how_much_the_backup_answered():
    turns = [{"llm": [{"model": "main"}, {"model": "spare"}]}]
    data = {"meta": {}, "runs": [{"turns": turns}]}
    assert report._backup_lines(data) == []
    data["meta"]["backup_model"] = None
    assert report._backup_lines(data) == ["- Backup model: off"]
    data["meta"]["backup_model"] = "spare"
    assert "1 of 2 calls" in report._backup_lines(data)[0]
