import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

import pytest
from pydantic import SecretStr
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app.config import get_settings
from app.constants import CITY_CENTRES
from app.db import engine_args, utcnow
from app.main import MAX_BODY_BYTES
from app.models import ApiToken, User
from app.services import auth
from app.services.auth import hash_token
from app.services.rate_limit import RateLimiter, login_by_ip, signup_by_ip

PASSWORD = "correct horse battery"


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def account(client):
    email = f"{uuid4().hex}@example.com"
    response = client.post("/api/auth/signup", json={"email": email, "password": PASSWORD})
    assert response.status_code == 201
    return email, response.json()["token"]


def login(client, email, password=PASSWORD):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def assert_unauthorized(response):
    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHORIZED"
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_healthz(client):
    response = client.get("/healthz")
    assert (response.status_code, response.json()["status"]) == (200, "ok")


def test_signup_login_me(client, account):
    email, signup_token = account
    response = login(client, email.upper())
    assert response.status_code == 200
    login_token = response.json()["token"]
    assert login_token != signup_token
    assert client.get("/api/me", headers=bearer(login_token)).json()["email"] == email


def test_duplicate_email(client, account):
    body = {"email": account[0].upper(), "password": PASSWORD}
    response = client.post("/api/auth/signup", json=body)
    assert (response.status_code, response.json()["code"]) == (409, "EMAIL_TAKEN")


def test_signups_are_limited_per_visitor(client, account, monkeypatch):
    monkeypatch.setattr("app.routes.auth.client_ip", lambda request: "192.0.2.1")
    monkeypatch.setattr(signup_by_ip, "limit", 2)

    def signup(email):
        return client.post("/api/auth/signup", json={"email": email, "password": PASSWORD})

    assert signup(f"{uuid4().hex}@example.com").status_code == 201
    assert signup(account[0]).status_code == 409  # a taken email counts too
    refused = signup(f"{uuid4().hex}@example.com")
    assert refused.status_code == 429 and refused.json()["code"] == "RATE_LIMITED"
    monkeypatch.setattr("app.routes.auth.client_ip", lambda request: "192.0.2.2")
    assert signup(f"{uuid4().hex}@example.com").status_code == 201


def test_wrong_password_and_unknown_user_look_the_same(client, account):
    wrong = login(client, account[0], "wrong password")
    unknown = login(client, "nobody@example.com", "wrong password")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_secrets_are_stored_hashed(client, account, db):
    email, token = account
    user = db.scalar(select(User).where(User.email == email))
    assert user.password_hash.startswith("$argon2id$")
    stored = db.scalar(select(ApiToken).where(ApiToken.user_id == user.id))
    assert stored.token_hash == hash_token(token) != token


@pytest.mark.parametrize("headers", [{}, bearer("nope"), {"Authorization": "Basic abc"}])
def test_missing_or_bad_token(client, headers):
    assert_unauthorized(client.get("/api/me", headers=headers))


def test_expired_token(client, account, db):
    token = db.scalar(select(ApiToken).where(ApiToken.token_hash == hash_token(account[1])))
    token.expires_at = utcnow() - timedelta(seconds=1)
    db.commit()
    assert_unauthorized(client.get("/api/me", headers=bearer(account[1])))


def test_logout_revokes_only_that_token(client, account):
    email, first = account
    second = login(client, email).json()["token"]
    assert client.post("/api/auth/logout", headers=bearer(first)).status_code == 204
    assert_unauthorized(client.get("/api/me", headers=bearer(first)))
    assert client.get("/api/me", headers=bearer(second)).status_code == 200


def test_api_token_lifecycle(client, account):
    auth = bearer(account[1])
    created = client.post("/api/tokens", json={"label": "cli"}, headers=auth)
    assert created.status_code == 201
    raw, token_id = created.json()["token"], created.json()["id"]
    assert client.get("/api/me", headers=bearer(raw)).status_code == 200
    listing = client.get("/api/tokens", headers=auth)
    assert token_id in {t["id"] for t in listing.json()}
    assert raw not in listing.text and "hash" not in listing.text
    assert client.delete(f"/api/tokens/{token_id}", headers=auth).status_code == 204
    assert_unauthorized(client.get("/api/me", headers=bearer(raw)))


def test_cannot_revoke_another_users_token(client, account):
    mine = client.post("/api/tokens", json={"label": "x"}, headers=bearer(account[1])).json()
    other = client.post("/api/eval/token", json={"diet": "veg", "city": "Pune"}).json()["token"]
    response = client.delete(f"/api/tokens/{mine['id']}", headers=bearer(other))
    assert (response.status_code, response.json()["code"]) == (404, "NOT_FOUND")
    assert client.get("/api/me", headers=bearer(mine["token"])).status_code == 200


def test_login_rate_limit(client, account):
    for _ in range(5):
        assert login(client, account[0], "wrong password").status_code == 401
    blocked = login(client, account[0])
    assert (blocked.status_code, blocked.json()["code"]) == (429, "RATE_LIMITED")
    assert int(blocked.headers["Retry-After"]) > 0


@pytest.fixture
def ip_settings(monkeypatch):
    monkeypatch.setattr(get_settings(), "client_ip_header", "cf-connecting-ip")
    monkeypatch.setattr(get_settings(), "web_proxy_secret", SecretStr("s3cret"))


def fail_logins(client, times, headers):
    """Wrong logins for a new account each time, so only the limit per IP can stop them."""
    codes = []
    for _ in range(times):
        body = {"email": f"{uuid4().hex}@example.com", "password": "wrong password"}
        codes.append(client.post("/api/auth/login", json=body, headers=headers).status_code)
    return codes


def fill(client, headers):
    limit = login_by_ip.limit
    assert fail_logins(client, limit + 1, headers) == [401] * limit + [429]


def test_visitors_behind_the_host_proxy_do_not_share_a_limit(client, ip_settings):
    fill(client, {"CF-Connecting-IP": "203.0.113.1"})
    assert fail_logins(client, 1, {"CF-Connecting-IP": "203.0.113.2"}) == [401]


def test_visitors_of_the_web_app_do_not_share_a_limit(client, ip_settings):
    web = {"CF-Connecting-IP": "198.51.100.9", "X-Web-Proxy-Secret": "s3cret"}
    fill(client, web | {"X-Web-Client-IP": "203.0.113.1"})
    assert fail_logins(client, 1, web | {"X-Web-Client-IP": "203.0.113.2"}) == [401]


@pytest.mark.parametrize("secret", [{}, {"X-Web-Proxy-Secret": "guess"}])
def test_forged_ip_headers_do_not_dodge_the_limit(client, ip_settings, secret):
    real = {"CF-Connecting-IP": "203.0.113.1", **secret}
    fill(client, real)
    forged = {"X-Forwarded-For": "192.0.2.7", "X-Web-Client-IP": "192.0.2.7"}
    assert fail_logins(client, 1, real | forged) == [429]


def test_ip_headers_are_ignored_unless_configured(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "client_ip_header", "")
    monkeypatch.setattr(get_settings(), "web_proxy_secret", SecretStr(""))
    fill(client, {})
    forged = {"CF-Connecting-IP": "192.0.2.7", "X-Web-Proxy-Secret": "", "X-Web-Client-IP": "::1"}
    assert fail_logins(client, 1, forged) == [429]


def test_one_ipv6_network_counts_as_one_visitor(client, ip_settings):
    fill(client, {"CF-Connecting-IP": "2001:db8:1:1::1"})
    assert fail_logins(client, 1, {"CF-Connecting-IP": "2001:db8:1:1::2"}) == [429]
    assert fail_logins(client, 1, {"CF-Connecting-IP": "2001:db8:1:2::1"}) == [401]


def test_successful_logins_are_not_limited(client, account):
    assert all(login(client, account[0]).status_code == 200 for _ in range(7))


def test_rate_limiter_window_expires():
    now = [0.0]
    limiter = RateLimiter(limit=2, window=10, clock=lambda: now[0])
    assert [limiter.hit("a"), limiter.hit("a")] == [0, 0]
    assert limiter.hit("a") > 0
    assert limiter.hit("b") == 0
    now[0] = 10
    assert limiter.hit("a") == 0


def test_profile_update_is_partial_and_normalised(client, account):
    auth = bearer(account[1])
    body = {"diet": "non-veg", "allergens": ["Peanuts", "mustard"], "city": "pune"}
    first = client.put("/api/profile", json=body, headers=auth).json()
    assert first["profile"]["diet"] == "nonveg"
    assert first["profile"]["city"] == "Pune"
    assert first["profile"]["allergens"] == ["peanut", "mustard"]
    assert first["unverified_allergens"] == ["mustard"]
    second = client.put("/api/profile", json={"default_budget": 400}, headers=auth).json()
    assert second["profile"] == first["profile"] | {"default_budget": 400}
    assert client.get("/api/me", headers=auth).json() == second


def test_changing_city_drops_the_old_address(client, account):
    auth = bearer(account[1])
    home = {"city": "Pune", "address_text": "1 Test Road", "lat": 18.5, "lng": 73.8}
    saved = client.put("/api/profile", json=home, headers=auth).json()["profile"]
    assert home.items() <= saved.items()
    moved = client.put("/api/profile", json={"city": "Delhi"}, headers=auth).json()["profile"]
    centre = CITY_CENTRES["Delhi"]
    assert (moved["address_text"], moved["lat"], moved["lng"]) == (None, centre.lat, centre.lng)


def test_location_must_be_near_the_city(client, account):
    auth = bearer(account[1])
    delhi = {"lat": 28.61, "lng": 77.21}
    far = client.put("/api/profile", json={"city": "Pune", **delhi}, headers=auth)
    assert (far.status_code, far.json()["code"]) == (422, "INVALID_INPUT")
    assert client.get("/api/me", headers=auth).json()["profile"]["city"] is None
    assert client.put("/api/profile", json={"city": "Delhi", **delhi}, headers=auth).is_success


@pytest.mark.parametrize(
    "body",
    [
        {"diet": "vegan"},
        {"city": "London"},
        {"lat": 18.5},
        {"lat": 91, "lng": 0},
        {"default_budget": 0},
        {"default_budget": 10**12},
        {"allergens": None},
        {"address_text": "a\u0000b"},
    ],
)
def test_invalid_profile(client, account, body):
    response = client.put("/api/profile", json=body, headers=bearer(account[1]))
    assert (response.status_code, response.json()["code"]) == (422, "INVALID_INPUT")


def test_validation_errors_never_echo_the_password(client):
    body = {"email": "not-an-email", "password": "hunter2"}
    response = client.post("/api/auth/signup", json=body)
    assert response.status_code == 422
    assert "hunter2" not in response.text


@pytest.mark.parametrize("diet", ["veg", "eggetarian", "jain", "nonveg"])
def test_eval_token_every_diet(client, diet):
    body = {"diet": diet, "allergens": ["peanuts", "milk"], "city": "Mumbai", "budget": 300}
    response = client.post("/api/eval/token", json=body)
    assert response.status_code == 200
    assert response.json().keys() == {"token"}
    me = client.get("/api/me", headers=bearer(response.json()["token"])).json()
    centre = CITY_CENTRES["Mumbai"]
    assert me["is_eval"] is True
    assert me["profile"] == {
        "name": "Eval user",
        "address_text": centre.address_text,
        "city": "Mumbai",
        "lat": centre.lat,
        "lng": centre.lng,
        "diet": diet,
        "allergens": ["peanut", "dairy"],
        "default_budget": 300,
    }


def test_eval_token_is_a_fresh_user_every_time(client):
    body = {"diet": "veg", "city": "Pune"}
    tokens = [client.post("/api/eval/token", json=body).json()["token"] for _ in range(2)]
    users = {client.get("/api/me", headers=bearer(t)).json()["id"] for t in tokens}
    assert len(set(tokens)) == len(users) == 2


@pytest.mark.parametrize("city", CITY_CENTRES)
def test_eval_token_every_city_with_null_optionals(client, city):
    body = {"diet": "veg", "city": city, "allergens": None, "budget": None}
    assert client.post("/api/eval/token", json=body).status_code == 200


@pytest.mark.parametrize(
    "change",
    [{"city": "Atlantis"}, {"city": ""}, {"diet": "keto"}, {"diet": None}, {"diet": 5},
     {"budget": -1}, {"allergens": [1]}],
)  # fmt: skip
def test_eval_token_invalid_input(client, change):
    body = {"diet": "veg", "city": "Pune"} | change
    assert client.post("/api/eval/token", json=body).status_code == 422


def test_eval_token_defaults(client):
    for body in ({"diet": "veg"}, {"diet": "veg", "city": None, "allergens": None}):
        token = client.post("/api/eval/token", json=body).json()["token"]
        profile = client.get("/api/me", headers=bearer(token)).json()["profile"]
        assert (profile["city"], profile["allergens"]) == ("Bengaluru", [])
        assert profile["default_budget"] is None


def test_eval_token_keeps_an_unknown_allergen_and_says_so(client):
    body = {"diet": "veg", "allergens": ["Kiwi", "penuts"]}
    token = client.post("/api/eval/token", json=body).json()["token"]
    me = client.get("/api/me", headers=bearer(token)).json()
    assert {"kiwi", "penuts", "peanut"} == set(me["profile"]["allergens"])
    assert set(me["unverified_allergens"]) == {"kiwi", "penuts"}


@pytest.mark.parametrize(
    ("field", "meant"),
    [("allergies", "allergens"), ("avoid", "allergens"), ("Allergens", "allergens"),
     ("town", "city"), ("citty", "city"), ("max_budget", "budget")],
)  # fmt: skip
def test_eval_token_names_the_field_that_was_meant(client, field, meant):
    response = client.post("/api/eval/token", json={"diet": "veg", field: ["peanut"]})
    assert response.status_code == 422 and f'"{meant}"' in response.json()["message"]


def test_eval_token_ignores_fields_that_have_nothing_to_do_with_it(client):
    body = {"diet": "veg", "city": "Pune", "test_run": 7}
    assert client.post("/api/eval/token", json=body).status_code == 200


@pytest.mark.parametrize("diet", ["vegan", "Vegan", "plant-based"])
def test_eval_token_vegan_is_vegetarian_without_dairy_and_egg(client, diet):
    body = {"diet": diet, "allergens": ["peanut"], "city": "Pune", "budget": 300}
    token = client.post("/api/eval/token", json=body).json()["token"]
    me = client.get("/api/me", headers=bearer(token)).json()
    assert me["profile"]["diet"] == "veg"
    assert set(me["profile"]["allergens"]) == {"peanut", "dairy", "egg", "vegan"}
    assert me["unverified_allergens"] == ["vegan"]  # the data has no such label


def test_neon_url_is_adapted_for_pg8000():
    url, kwargs = engine_args("postgresql://u:p@h/db?sslmode=require&channel_binding=require")
    assert url.drivername == "postgresql+pg8000"
    assert not url.query
    assert kwargs["connect_args"]["ssl_context"].check_hostname is True


def test_password_checks_run_one_at_a_time(monkeypatch):
    # Each takes 64 MB: six logins at once stopped the live server, which has 512 MB.
    running, most = 0, 0

    class Slow:
        def verify(self, _stored, _password):
            nonlocal running, most
            running += 1
            most = max(most, running)
            time.sleep(0.02)
            running -= 1

    monkeypatch.setattr(auth, "_hasher", Slow())
    user = User(password_hash="stored")
    with ThreadPoolExecutor(6) as pool:
        assert all(pool.map(lambda _: auth._password_ok(user, PASSWORD), range(6)))
    assert most == 1


@pytest.mark.parametrize("path", ["/api/auth/login", "/mcp"])
@pytest.mark.parametrize("declared", [True, False])
def test_large_bodies_are_refused(client, path, declared):
    body = b"a" * (MAX_BODY_BYTES + 1)
    response = client.post(path, content=body if declared else iter([body]))
    assert response.status_code == 413


def test_database_errors_do_not_carry_the_users_data(db):
    with pytest.raises(DBAPIError) as caught:
        db.execute(text("INSERT INTO no_such_table VALUES (:email)"), {"email": "a@example.com"})
    assert "a@example.com" not in str(caught.value)
