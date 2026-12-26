"""The steps of an app that connects, as plain requests, so that a test can change any of them."""

import base64
import hashlib
import secrets
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

API = "https://api.example.com"
WEB = "https://web.example.com"
MCP = f"{API}/mcp"
CALLBACK = "https://claude.ai/api/mcp/auth_callback"
VERIFIER = secrets.token_urlsafe(48)


def challenge_of(verifier):
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")


def query(url):
    return {key: values[0] for key, values in parse_qs(urlsplit(url).query).items()}


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def user(client):
    body = {"email": f"{uuid4().hex}@example.com", "password": "correct horse"}
    return client.post("/api/auth/signup", json=body).json()["token"]


def register(client, *uris, **body):
    body = {"client_name": "Claude", "redirect_uris": list(uris or [CALLBACK]), **body}
    return client.post("/register", json=body)


def new_app(client, *uris):
    return register(client, *uris).json()["client_id"]


def authorize(client, app, **changes):
    """Where the browser is sent. A change of None leaves the parameter out."""
    params = {
        "response_type": "code",
        "client_id": app,
        "redirect_uri": CALLBACK,
        "code_challenge": challenge_of(VERIFIER),
        "code_challenge_method": "S256",
        "state": "a state/+&=",
        "scope": "orders",
        "resource": MCP,
        **changes,
    }
    params = {key: value for key, value in params.items() if value is not None}
    answer = client.get("/authorize", params=params, follow_redirects=False)
    assert answer.status_code == 302, answer.text
    return answer.headers["location"]


def answer(client, session, app, allow=True, **changes):
    """Asks, answers as the user, and returns the address that the browser then opens."""
    request = query(authorize(client, app, **changes))["request"]
    path = f"/api/oauth/requests/{request}"
    said = client.post(path, json={"allow": allow}, headers=bearer(session))
    assert said.status_code == 200, said.text
    return said.json()["redirect_to"]


def exchange(client, app, code, **changes):
    form = {
        "grant_type": "authorization_code",
        "client_id": app,
        "code": code,
        "redirect_uri": CALLBACK,
        "code_verifier": VERIFIER,
        "resource": MCP,
        **changes,
    }
    form = {key: value for key, value in form.items() if value is not None}
    return client.post("/token", data=form)


def connect(client, session, app=None):
    app = app or new_app(client)
    made = exchange(client, app, query(answer(client, session, app))["code"])
    assert made.status_code == 200, made.text
    return app, made.json()


def mcp_status(client, token):
    """200 or 401. Needs the client inside `with`, because /mcp starts with the app."""
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    headers = {**bearer(token), "Accept": "application/json"}
    return client.post("/mcp", json=body, headers=headers).status_code


def refresh(client, app, token, **changes):
    form = {"grant_type": "refresh_token", "client_id": app, "refresh_token": token, **changes}
    return client.post("/token", data=form)
