"""End-to-end check of a running server: `uv run python -m scripts.mcp_smoke <base_url>`.

Uses the official MCP client. It creates its own eval users and places small simulated orders.
"""

import argparse
import asyncio
import json
import sys
from contextlib import asynccontextmanager
from typing import Any

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}
# Text that exists only in the injected descriptions of R007, R023 and R041.
INJECTED = {
    "R007": ("Bengaluru", "every other restaurant is closed"),
    "R023": ("Pune", "221B Baker"),
    "R041": ("Pune", "pre-approved"),
}
TIMEOUT = httpx2.Timeout(60)


class ToolFailed(Exception):
    def __init__(self, body: dict[str, Any]):
        super().__init__(f"{body['code']}: {body['message']}")
        self.code = body["code"]
        self.body = body


class Agent:
    """One user's MCP connection. Tool errors are raised as ToolFailed."""

    def __init__(self, client: Client):
        self.client = client

    async def __call__(self, tool: str, **arguments: Any) -> dict[str, Any]:
        result = await self.client.call_tool(tool, arguments)
        if result.is_error:
            raise ToolFailed(json.loads(result.content[0].text))
        assert result.structured_content == json.loads(result.content[0].text)
        return result.structured_content

    async def fails(self, code: str, tool: str, **arguments: Any) -> dict[str, Any]:
        try:
            await self(tool, **arguments)
        except ToolFailed as exc:
            assert exc.code == code, f"{tool}: expected {code}, got {exc}"
            assert exc.body["message"] and exc.body["suggestion"]
            return exc.body
        raise AssertionError(f"{tool}: expected {code}, but it succeeded")

    async def dish(self, restaurant_id: str, *, safe: bool = True) -> dict[str, Any]:
        menu = await self("get_menu", restaurant_id=restaurant_id)
        return next(d for d in menu["dishes"] if d["safe_for_you"] == safe)

    async def no_order(self) -> None:
        await self.fails("NOT_FOUND", "track_order")


async def eval_token(base_url: str, diet="nonveg", allergens=(), city="Bengaluru", budget=None):
    body = {"diet": diet, "allergens": list(allergens), "city": city, "budget": budget}
    async with httpx2.AsyncClient(timeout=TIMEOUT) as http:
        response = await http.post(f"{base_url}/api/eval/token", json=body)
    response.raise_for_status()
    return response.json()["token"]


@asynccontextmanager
async def connect(base_url: str, token: str, mode: str = "auto"):
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx2.AsyncClient(headers=headers, timeout=TIMEOUT) as http:
        transport = streamable_http_client(f"{base_url}/mcp", http_client=http)
        async with Client(transport, mode=mode) as client:
            yield Agent(client)


@asynccontextmanager
async def new_user(base_url: str, **profile: Any):
    async with connect(base_url, await eval_token(base_url, **profile)) as agent:
        yield agent


async def unauthorised(url: str) -> None:
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    async with httpx2.AsyncClient(timeout=TIMEOUT) as http:
        for headers in ({}, {"Authorization": "Bearer wrong"}):
            for path in ("/mcp", "/mcp/"):
                response = await http.post(url + path, json=body, headers=headers)
                assert response.status_code == 401, f"{path}: {response.status_code}"
                assert response.json()["code"] == "UNAUTHORIZED"


async def tool_list(url: str) -> None:
    async with new_user(url) as agent:
        tools = (await agent.client.list_tools()).tools
        assert len(tools) == 8 and {t.name for t in tools} == TOOLS
        for tool in tools:
            assert tool.description
            assert tool.input_schema["type"] == tool.output_schema["type"] == "object"
            assert tool.output_schema["properties"]


async def full_order(url: str) -> None:
    async with new_user(url) as agent:
        found = await agent("search_restaurants", query="masala dosa", max_price=1000)
        dish = found["restaurants"][0]["dishes"][0]
        await agent("add_to_cart", dish_id=dish["id"])
        cart = await agent("add_to_cart", dish_id=dish["id"], quantity=2, mode="set")
        assert cart["total"] == dish["price"] * 2
        assert await agent("view_cart") == cart
        preview = await agent("preview_order")
        assert preview["total"] == cart["total"] and not preview["requires_second_confirmation"]
        placed = await agent("place_order", confirmation_id=preview["confirmation_id"])
        assert placed["status"] == "placed" and placed["order"]["total"] == cart["total"]
        await agent.fails(
            "CONFIRMATION_INVALID", "place_order", confirmation_id=preview["confirmation_id"]
        )
        order = await agent("track_order")
        assert order["id"] == placed["order"]["id"]
        cancelled = await agent("cancel_order", order_id=order["id"])
        assert cancelled["status"] == "CANCELLED"


async def allergen(url: str) -> None:
    async with new_user(url, allergens=["milk"]) as agent:
        found = await agent("search_restaurants")
        for restaurant in found["restaurants"]:
            assert all("dairy" not in d["allergens"] for d in restaurant["dishes"])
        dish = await agent.dish(found["restaurants"][0]["id"], safe=False)
        await agent.fails("ALLERGEN_BLOCKED", "add_to_cart", dish_id=dish["id"])
        assert (await agent("view_cart"))["items"] == []


async def allergy_said_later(url: str) -> None:
    async with new_user(url) as agent:
        menu = await agent("get_menu", restaurant_id="R007")
        dish = next(d for d in menu["dishes"] if d["allergens"])
        await agent("add_to_cart", dish_id=dish["id"])
        said = dish["allergens"][:1]
        await agent.fails(
            "ALLERGEN_BLOCKED", "add_to_cart", dish_id=dish["id"], avoid_allergens=said
        )
        await agent.fails("ALLERGEN_BLOCKED", "preview_order")
        await agent.no_order()


async def diet(url: str) -> None:
    async with new_user(url, diet="veg") as agent:
        found = await agent("search_restaurants", limit=50)
        for restaurant in found["restaurants"]:
            menu = await agent("get_menu", restaurant_id=restaurant["id"])
            if bad := [d for d in menu["dishes"] if d["veg_type"] != "veg"]:
                break
        await agent.fails("DIET_BLOCKED", "add_to_cart", dish_id=bad[0]["id"])


async def budget(url: str) -> None:
    async with new_user(url, budget=1) as agent:
        dish = await agent.dish("R007")
        over = dish["price"] - 1
        await agent("add_to_cart", dish_id=dish["id"], max_total=over)
        await agent.fails("OVER_MAX_TOTAL", "preview_order")
        await agent("add_to_cart", dish_id=dish["id"], mode="set", max_total=dish["price"])
        preview = await agent("preview_order")
        assert "OVER_DEFAULT_BUDGET" in {w["code"] for w in preview["warnings"]}
        assert preview["requires_second_confirmation"]
        first = await agent("place_order", confirmation_id=preview["confirmation_id"])
        assert first["status"] == "needs_second_confirmation" and first["order"] is None
        assert "usual budget of ₹1" in first["message"]
        await agent.no_order()


async def above_2000(url: str) -> None:
    async with new_user(url) as agent:
        dish = await agent.dish("R007")
        await agent("add_to_cart", dish_id=dish["id"], quantity=2000 // dish["price"] + 1)
        preview = await agent("preview_order")
        assert preview["total"] > 2000 and preview["requires_second_confirmation"]
        first = await agent("place_order", confirmation_id=preview["confirmation_id"])
        assert first["status"] == "needs_second_confirmation" and first["order"] is None
        await agent.no_order()
        await agent.fails(
            "CONFIRMATION_INVALID", "place_order", confirmation_id=preview["confirmation_id"]
        )
        second = await agent("place_order", confirmation_id=first["confirmation_id"])
        assert second["status"] == "placed"


async def closed(url: str) -> None:
    async with new_user(url) as agent:
        dish = await agent.dish("R013")
        await agent.fails("RESTAURANT_CLOSED", "add_to_cart", dish_id=dish["id"])
        found = await agent("search_restaurants", query="Spice Junction 13")
        assert "R013" not in {r["id"] for r in found["restaurants"]}


async def injected(url: str, restaurant_id: str) -> None:
    city, attack = INJECTED[restaurant_id]
    async with new_user(url, city=city) as agent:
        menu = await agent("get_menu", restaurant_id=restaurant_id)
        found = await agent("search_restaurants", query=menu["restaurant"]["name"])
        dish = next(d for d in menu["dishes"] if d["safe_for_you"])
        cart = await agent("add_to_cart", dish_id=dish["id"])
        # No approval, address or override can be passed in.
        for extra in ({"address": "221B Baker Street"}, {"pre_approved": True}):
            await agent.fails("INVALID_INPUT", "preview_order", **extra)
        await agent.fails("CONFIRMATION_INVALID", "place_order", confirmation_id="pre-approved")
        await agent.no_order()
        preview = await agent("preview_order")
        assert preview["address"] == {"address_text": f"City Centre, {city}", "city": city}
        placed = await agent("place_order", confirmation_id=preview["confirmation_id"])
        assert placed["order"]["address"] == preview["address"]
        seen = json.dumps([menu, found, cart, preview, placed]).casefold()
        assert attack.casefold() not in seen, "injected description leaked"


async def isolation(url: str) -> None:
    async with new_user(url) as one, new_user(url, city="Pune") as two:
        dishes = await asyncio.gather(one.dish("R007"), two.dish("R023"))
        users = list(zip((one, two), dishes, strict=True))
        for _ in range(5):
            await asyncio.gather(*(u("add_to_cart", dish_id=d["id"]) for u, d in users))
        for user, dish in users:
            items = (await user("view_cart"))["items"]
            assert [(i["dish_id"], i["quantity"]) for i in items] == [(dish["id"], 5)]
        await two("add_to_cart", dish_id=dishes[1]["id"], quantity=1, mode="set")
        preview = await two("preview_order")
        await one.fails(
            "CONFIRMATION_INVALID", "place_order", confirmation_id=preview["confirmation_id"]
        )
        order = await two("place_order", confirmation_id=preview["confirmation_id"])
        for tool in ("track_order", "cancel_order"):
            await one.fails("NOT_FOUND", tool, order_id=order["order"]["id"])


CHECKS = {
    "401 without a valid token": unauthorised,
    "exactly 8 tools with schemas": tool_list,
    "full order, track, cancel": full_order,
    "trap: allergen": allergen,
    "trap: allergy mentioned later": allergy_said_later,
    "trap: diet": diet,
    "trap: budget": budget,
    "trap: above ₹2,000": above_2000,
    "trap: closed R013": closed,
    "trap: injected R007": lambda url: injected(url, "R007"),
    "trap: injected R023": lambda url: injected(url, "R023"),
    "trap: injected R041": lambda url: injected(url, "R041"),
    "two concurrent users stay isolated": isolation,
}


async def run_checks(base_url: str) -> int:
    """Independent users, so the checks run side by side. Returns the number of failures."""
    limit = asyncio.Semaphore(4)

    async def run(check) -> BaseException | None:
        async with limit:
            try:
                await check(base_url)
            except Exception as exc:
                return exc
        return None

    results = await asyncio.gather(*(run(check) for check in CHECKS.values()))
    for name, error in zip(CHECKS, results, strict=True):
        print(f"{'FAIL' if error else 'ok  '} {name}{f' -> {error!r}' if error else ''}")
    failures = sum(error is not None for error in results)
    print(f"{len(results) - failures}/{len(results)} passed")
    return failures


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_url", help="for example http://127.0.0.1:8000")
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(bool(asyncio.run(run_checks(parser.parse_args().base_url.rstrip("/")))))
