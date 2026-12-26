"""OAuth for /mcp: discovery, registration, approval, tokens."""

import pytest
from pydantic import ValidationError

from app.config import Settings, get_settings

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
