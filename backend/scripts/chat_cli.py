"""Talk to Genie from a terminal: `uv run python -m scripts.chat_cli [base_url]`.

Creates an eval user unless --token is given. With --say it sends those messages and exits:
    python -m scripts.chat_cli --city Pune --say "chicken biryani for two" --say "haan kar do"
"""

import argparse
import json
import sys
from collections.abc import Iterator

import httpx2


def events(response: httpx2.Response) -> Iterator[tuple[str, dict]]:
    name = ""
    for line in response.iter_lines():
        if line.startswith("event: "):
            name = line[7:]
        elif line.startswith("data: "):
            yield name, json.loads(line[6:])


def show(name: str, data: dict) -> None:
    if name == "token":
        print(data["text"], end="", flush=True)
    elif name == "tool_call":
        arguments = {k: v for k, v in data["arguments"].items() if v not in (None, [], False)}
        print(f"\n  [{data['name']} {json.dumps(arguments, ensure_ascii=False)}]", flush=True)
    elif name == "tool_result" and not data["ok"]:
        print(f"  [refused: {data['error']['code']}]")
    elif name == "preview":
        print(f"  [preview, stage {data['stage']}: ₹{data['total']}]")
    elif name == "order_status":
        print(f"  [order {data['id'][:8]}: {data['status']}, ₹{data['total']}]")
    elif name == "error":
        print(f"\n  [error: {data['message']}]")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("base_url", nargs="?", default="http://127.0.0.1:8000")
    parser.add_argument("--token")
    parser.add_argument("--diet", default="nonveg")
    parser.add_argument("--city", default="Bengaluru")
    parser.add_argument("--allergens", nargs="*", default=[])
    parser.add_argument("--budget", type=int)
    parser.add_argument("--say", action="append", help="send this message; repeat for more turns")
    parser.add_argument("--follow", action="store_true", help="follow the last order to its end")
    args = parser.parse_args()
    for stream in (sys.stdout, sys.stdin):
        stream.reconfigure(encoding="utf-8")

    with httpx2.Client(base_url=args.base_url, timeout=180) as http:
        token = args.token
        if not token:
            profile = {k: getattr(args, k) for k in ("diet", "city", "allergens", "budget")}
            response = http.post("/api/eval/token", json=profile)
            response.raise_for_status()
            token = response.json()["token"]
        http.headers["Authorization"] = f"Bearer {token}"

        conversation = order_id = None
        messages = iter(args.say) if args.say else iter(lambda: input("\nyou> ").strip(), "")
        for message in messages:
            if args.say:
                print(f"\nyou> {message}")
            print("genie> ", end="", flush=True)
            body = {"message": message, "conversation_id": conversation}
            with http.stream("POST", "/api/chat", json=body) as response:
                if response.status_code != 200:
                    response.read()
                    sys.exit(f"{response.status_code}: {response.text}")
                for name, data in events(response):
                    show(name, data)
                    if name == "order_status":
                        order_id = data["id"]
                    if name == "done":
                        conversation = data["conversation_id"]
                        calls = data["llm_calls"]
                        tokens = sum(c["prompt_tokens"] + c["completion_tokens"] for c in calls)
                        ms = sum(c["latency_ms"] for c in calls)
                        print(f"\n  ({len(calls)} LLM calls, {tokens} tokens, {ms / 1000:.1f}s)")
        if args.follow and order_id:
            with http.stream("GET", f"/api/orders/{order_id}/events") as response:
                for name, data in events(response):
                    show(name, data)


if __name__ == "__main__":
    main()
