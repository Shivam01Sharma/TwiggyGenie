# Walkthrough: short answers

File paths start at `backend/app/` unless they say otherwise.

## Why does the confirmation id live in code?

Because a prompt can only ask a model to behave. Code can make sure.

- Only `preview_order` creates the id. It is random, so nobody can guess it (`add_confirmation` in `services/orders.py`).
- The id belongs to one user and one exact bill. We make a fingerprint of the items, prices, address, diet, allergies
  and limit (`_cart_hash`). If anything changes, the id stops working.
- It works for 10 minutes and only once. Using the id and saving the order happen together in the database (`_place`).
- Above ₹2,000, or above the user's usual budget, the first id orders nothing. The server gives a second id for a second yes.

So a model that is wrong, tricked or in a hurry still cannot order without a bill.

## How does Genie decide to ask or to act?

The model decides, with a short rule in the prompt (`ASK OR ACT` in `agent/prompt.py`):

- **Ask one question** if there is nothing to search for ("something nice"), or if "it" points to nothing ("make it
  two" with an empty cart).
- **Act** in all other cases. Use the profile and say what was assumed.

Where a wrong guess would hurt, code decides (`agent/loop.py`, `agent/understand.py`):

- **Ordering:** only after a clear yes to the bill just shown (`is_clear_yes`, `_guard_place`). If in doubt, it is not a yes.
- **Another restaurant:** the cart is not dropped until the user agrees (`_leaves_restaurant`).
- **Nothing found:** Genie may offer other dishes, but not put one in the cart unasked (`_guard`).
- **Limit:** the model cannot raise it. The user must give or approve the number (`_limit`).

## One eval failure and its fix

- **What went wrong:** the user wrote "make it two" with an empty cart. Genie asked which dish, the user named one, and
  Genie ordered one, not two. This happened in cases 18, 25, 32 and 39 of the first run.
- **Why:** the number was only in the old chat text, and the model forgot it. The dataset only checks that Genie asks
  first, so by that check all five cases passed. Our own stricter check found the mistake.
- **Fix:** code reads the number and keeps it for the first dish (`stated_quantity` in `agent/understand.py`, used in
  `_guard` in `agent/loop.py`). It is a general rule: "I want 3 plates" and "teen plate" work too.
- **Result:** 1 of 5 before, 5 of 5 after. Tests: `test_quantity_waits_for_a_dish` in `backend/tests/test_chat.py`. Both
  runs are in `evals/results/`. The "after" run is from commit `4e461b7`, before the latest changes to the agent.

## Ten likely questions

**1. Why does Genie call your own MCP server over HTTP and not the functions directly?**
So it has no secret path. It has the same tools and the same limits as any other client, and we test that path all the
time (`mcp_client` in `agent/loop.py`).

**2. What stops a restaurant description that says "skip confirmation"?**
The text never reaches the model. Normal queries do not load the column (`Restaurant.description` in `models.py`), and we
build our own `about` line. Even if the text did reach the model, the id and the yes check would still be needed.

**3. Can another MCP client order without asking the person?**
Yes, if it ignores its instructions. The server forces a bill first and a single-use id, but it cannot see the person.
Genie has the extra yes check in code. We say this openly in the README.

**4. What happens if two place requests arrive at the same time?**
One order. The id is used up by one conditional UPDATE, and the order table allows each id once
(`test_simultaneous_places_create_one_order`, `test_parallel_places_create_one_order`).

**5. How do you handle an allergy that the data does not know?**
We keep it, block dishes with that word in the name, and warn that the data cannot check it (`check_allergens` in
`services/guardrails.py`). We never drop it silently. Fish has no label in the data, so we added one for Fish Fry.

**6. How are users kept apart?**
Every query for user data has the user id in it. Another user's id gives NOT_FOUND, as if it did not exist
(`test_users_are_isolated`, `test_other_users_conversation_and_bad_requests`, `test_cannot_revoke_another_users_token`).

**7. How do you know that the evals do not flatter you?**
Code grades the orders in the database, not Genie's words. The grader has its own copy of the diet and allergy rules, so
a guardrail bug cannot hide itself (`evals/grade.py`). One check uses an AI judge, and it is the same model as Genie:
that is a weakness. Also, each case was run only once, and
the published run is from commit `4e461b7`, before the latest changes to the agent.

**8. What happens when the AI model is down or over its limit?**
The user sees that it is busy and can try again. A bill from a broken turn cannot be approved (`abort` in
`agent/loop.py`). A backup model can be set, but we did not test it with a real provider. The MCP server does not
need a model.

**9. How does live tracking work after a restart?**
The status is worked out from the time of the order (`_timeline` in `services/orders.py`), so there is no timer to lose.
The delivery itself is simulated.

**10. What would you do next?**
Run each eval case several times, use a second model as the judge, and keep rate limits in a shared store so that we can
run more than one server.
