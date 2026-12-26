"""OAuth for /mcp: discovery, registration, approval, tokens."""

from datetime import timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy import update

from app.config import Settings, get_settings
from app.db import utcnow
from app.models import OAuthClient

API = "https://api.example.com"
WEB = "https://web.example.com"
MCP = f"{API}/mcp"


@pytest.fixture(autouse=True)
def oauth_on(monkeypatch):
    monkeypatch.setenv("PUBLIC_URL", API)
    monkeypatch.setenv("WEB_URL", WEB)
    get_settings.cache_clear()
    yield
    monkeypatch.undo()
    get_settings.cache_clear()


def test_a_401_leads_to_the_sign_in(client):
    """The way of a client that knows nothing but the address."""
    answer = client.post("/mcp", json={})
    assert answer.status_code == 401
    where = f'resource_metadata="{API}/.well-known/oauth-protected-resource/mcp"'
    assert answer.headers["www-authenticate"] == f'Bearer {where}, scope="orders"'
    bad = client.post("/mcp", json={}, headers={"Authorization": "Bearer nonsense"})
    assert bad.headers["www-authenticate"].startswith('Bearer error="invalid_token", resource_')

    for path in (
        "/.well-known/oauth-protected-resource/mcp",
        "/.well-known/oauth-protected-resource",
    ):
        resource = client.get(path).json()
        assert resource["resource"] == MCP and resource["authorization_servers"] == [API]
        assert resource["scopes_supported"] == ["orders"]
    server = client.get("/.well-known/oauth-authorization-server").json()
    assert server["issuer"] == API  # exactly, without a slash
    assert server["authorization_endpoint"] == f"{API}/authorize"
    assert server["token_endpoint"] == f"{API}/token"
    assert server["code_challenge_methods_supported"] == ["S256"]
    assert server["token_endpoint_auth_methods_supported"] == ["none"]
    assert server["authorization_response_iss_parameter_supported"] is True


def test_browser_clients_may_read_the_metadata(client):
    headers = {"Origin": "https://inspector.example.com"}
    answer = client.get("/.well-known/oauth-authorization-server", headers=headers)
    assert answer.headers["access-control-allow-origin"] == "*"


def test_the_address_never_comes_from_the_request(client):
    headers = {"Host": "evil.example.com", "X-Forwarded-Host": "evil.example.com"}
    for path in (
        "/.well-known/oauth-protected-resource/mcp",
        "/.well-known/oauth-authorization-server",
    ):
        assert "evil" not in client.get(path, headers=headers).text
    assert "evil" not in client.post("/mcp", json={}, headers=headers).headers["www-authenticate"]


@pytest.mark.parametrize("missing", ["PUBLIC_URL", "WEB_URL"])
def test_everything_is_off_without_both_addresses(client, monkeypatch, missing):
    monkeypatch.setenv(missing, "")
    get_settings.cache_clear()
    assert client.post("/mcp", json={}).headers["www-authenticate"] == "Bearer"
    for path in (
        "/.well-known/oauth-protected-resource/mcp",
        "/.well-known/oauth-protected-resource",
        "/.well-known/oauth-authorization-server",
    ):
        assert client.get(path).status_code == 404


@pytest.mark.parametrize(
    "url", ["http://api.example.com", f"{API}/path", "api.example.com", f"{API}?a"]
)
def test_wrong_addresses_stop_the_start(monkeypatch, url):
    monkeypatch.setenv("PUBLIC_URL", url)
    with pytest.raises(ValidationError):
        Settings()


CALLBACK = "https://claude.ai/api/mcp/auth_callback"


def register(client, *uris, **body):
    body = {"client_name": "Claude", "redirect_uris": list(uris or [CALLBACK]), **body}
    return client.post("/register", json=body)


def test_an_app_registers_itself(client, db):
    answer = register(client, token_endpoint_auth_method="client_secret_post", scope="openid")
    assert answer.status_code == 201, answer.text
    made = answer.json()
    assert made["client_name"] == "Claude" and made["redirect_uris"] == [CALLBACK]
    # Whatever it asked for: no secret, and our scopes.
    assert made["token_endpoint_auth_method"] == "none" and not made.get("client_secret")
    assert made["scope"] == "orders offline_access"
    row = db.get(OAuthClient, made["client_id"])
    assert (row.name, row.redirect_uris) == ("Claude", [CALLBACK])


@pytest.mark.parametrize(
    "uri",
    [
        "http://claude.ai/callback",
        "javascript:alert(1)",
        "data:text/html,hi",
        "cursor://anysphere.cursor-mcp/oauth/callback",
        "https://user:pass@example.com/callback",
        "https://example.com/callback#part",
        "http://localhost.example.com/callback",
        "http://127.0.0.1.example.com/callback",
        "https://example.com/" + "a" * 500,
    ],
)
def test_unsafe_addresses_are_never_registered(client, uri):
    answer = register(client, uri)
    assert answer.status_code == 400 and answer.json()["error"] == "invalid_redirect_uri"
    # Next to a good one it is left out, and the answer shows it.
    assert register(client, uri, CALLBACK).json()["redirect_uris"] == [CALLBACK]


def test_local_apps_may_use_http(client):
    uris = ["http://localhost:8787/callback", "http://127.0.0.1:3118/callback", "http://[::1]:9/cb"]
    assert register(client, *uris).json()["redirect_uris"] == uris


@pytest.mark.parametrize(
    ("name", "shown"),
    [
        (None, "An app without a name"),
        (" \u202e\u200b\n ", "An app without a name"),
        ("Cla\u202eude\n\nis  safe", "Cla ude is safe"),
        ("x" * 200, "x" * 80),
    ],
)
def test_names_are_cleaned(client, name, shown):
    assert register(client, client_name=name).json()["client_name"] == shown


def test_registrations_are_limited(client):
    codes = [register(client).status_code for _ in range(61)]
    assert codes == [201] * 60 + [429]
    assert int(register(client).headers["retry-after"]) > 0


def test_unused_apps_are_forgotten(client, db):
    ids = [register(client).json()["client_id"] for _ in range(2)]
    old = {"created_at": utcnow() - timedelta(days=8)}
    db.execute(update(OAuthClient).where(OAuthClient.id == ids[0]).values(**old))
    db.commit()
    register(client)
    assert db.get(OAuthClient, ids[0]) is None and db.get(OAuthClient, ids[1])
