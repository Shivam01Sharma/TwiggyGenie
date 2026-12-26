import re
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.models import User
from app.services.rate_limit import reset_by_ip

OLD, NEW = "correct horse battery", "a brand new secret"


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def account(client):
    email = f"{uuid4().hex}@example.com"
    response = client.post("/api/auth/signup", json={"email": email, "password": OLD})
    assert response.status_code == 201
    return email, response.json()["token"], response.json()["recovery_code"]


def reset(client, email, code, password=NEW):
    body = {"email": email, "recovery_code": code, "password": password}
    return client.post("/api/auth/reset", json=body)


def login(client, email, password):
    return client.post("/api/auth/login", json={"email": email, "password": password}).status_code


def test_reset_changes_the_password_and_ends_every_session(client, account):
    email, session, code = account
    api = client.post("/api/tokens", json={"label": "cli"}, headers=bearer(session)).json()["token"]
    # Typed by hand: small letters, spaces instead of dashes.
    done = reset(client, email.upper(), code.lower().replace("-", " "))
    assert done.status_code == 200
    assert (login(client, email, OLD), login(client, email, NEW)) == (401, 200)
    for old in (session, api):
        assert client.get("/api/me", headers=bearer(old)).status_code == 401
    assert client.get("/api/me", headers=bearer(done.json()["token"])).json()["email"] == email


def test_a_code_works_once_and_the_next_one_works(client, account):
    email, _, code = account
    following = reset(client, email, code).json()["recovery_code"]
    assert following != code
    again = reset(client, email, code, "another password")
    assert (again.status_code, again.json()["code"]) == (400, "RESET_FAILED")
    assert login(client, email, NEW) == 200
    assert reset(client, email, following, "another password").status_code == 200


def test_wrong_code_and_unknown_email_look_the_same(client, account):
    email, _, code = account
    wrong = reset(client, email, "AAAA-AAAA-AAAA-AAAA-AAAA")
    unknown = reset(client, "nobody@example.com", code)
    empty = reset(client, email, "")
    assert wrong.status_code == unknown.status_code == empty.status_code == 400
    assert wrong.json() == unknown.json() == empty.json()
    assert login(client, email, OLD) == 200


def test_the_code_is_stored_hashed(client, account, db):
    email, _, code = account
    assert re.fullmatch(r"([A-Z2-7]{4}-){4}[A-Z2-7]{4}", code)
    stored = db.scalar(select(User.recovery_hash).where(User.email == email))
    assert len(stored) == 64 and stored != code


def test_an_account_without_a_code_cannot_be_reset(client, account, db):
    user = db.scalar(select(User).where(User.email == account[0]))
    user.recovery_hash = None
    db.commit()
    assert reset(client, account[0], "").status_code == 400
    assert reset(client, account[0], account[2]).status_code == 400


def test_short_password_keeps_the_code(client, account):
    email, _, code = account
    assert reset(client, email, code, "short").status_code == 422
    assert reset(client, email, code).status_code == 200


def test_a_new_code_needs_the_password_and_replaces_the_old_one(client, account):
    email, session, code = account

    def ask(password):
        return client.post(
            "/api/recovery-code", json={"password": password}, headers=bearer(session)
        )

    refused = ask("not my password")
    assert (refused.status_code, refused.json()["code"]) == (403, "WRONG_PASSWORD")
    new = ask(OLD).json()["recovery_code"]
    assert reset(client, email, code).status_code == 400
    assert reset(client, email, new).status_code == 200


def test_a_guest_has_no_recovery_code(client):
    body = {"city": "Pune", "diet": "veg"}
    token = client.post("/api/auth/guest", json=body).json()["token"]
    answer = client.post("/api/recovery-code", json={"password": "x"}, headers=bearer(token))
    assert (answer.status_code, answer.json()["code"]) == (409, "NO_PASSWORD")


def test_guessing_is_limited(client, account):
    for _ in range(reset_by_ip.limit):
        assert reset(client, account[0], "AAAA").status_code == 400
    assert reset(client, account[0], account[2]).status_code == 429
