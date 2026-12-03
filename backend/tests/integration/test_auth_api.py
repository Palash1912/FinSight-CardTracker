"""Login, signup, logout and protection of the API."""

from __future__ import annotations

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.user import User
from app.services.auth_service import hash_password, verify_password

PASSWORD = "correct-horse-battery"


async def test_api_requires_login(auth_client: httpx.AsyncClient) -> None:
    assert (await auth_client.get("/api/v1/cards")).status_code == 401
    assert (await auth_client.get("/api/v1/auth/me")).status_code == 401


async def test_signup_then_me_then_logout(auth_client: httpx.AsyncClient) -> None:
    signup = await auth_client.post(
        "/api/v1/auth/signup",
        json={"email": "Ana@Example.com", "password": PASSWORD, "display_name": "Ana"},
    )
    assert signup.status_code == 201
    body = signup.json()
    token = body["token"]
    assert body["user"]["email"] == "ana@example.com"
    headers = {"Authorization": f"Bearer {token}"}

    me = await auth_client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["display_name"] == "Ana"
    assert (await auth_client.get("/api/v1/cards", headers=headers)).status_code == 200

    assert (await auth_client.post("/api/v1/auth/logout", headers=headers)).status_code == 204
    assert (await auth_client.get("/api/v1/auth/me", headers=headers)).status_code == 401


async def test_login_with_correct_and_wrong_password(auth_client: httpx.AsyncClient) -> None:
    await auth_client.post(
        "/api/v1/auth/signup", json={"email": "bo@example.com", "password": PASSWORD}
    )
    good = await auth_client.post(
        "/api/v1/auth/login", json={"email": "BO@example.com", "password": PASSWORD}
    )
    assert good.status_code == 200
    assert good.json()["token"]

    bad = await auth_client.post(
        "/api/v1/auth/login", json={"email": "bo@example.com", "password": "wrong-password"}
    )
    unknown = await auth_client.post(
        "/api/v1/auth/login", json={"email": "nobody@example.com", "password": PASSWORD}
    )
    assert bad.status_code == 401
    assert unknown.status_code == 401
    # Same message either way, so emails cannot be probed.
    assert bad.json() == unknown.json()


async def test_duplicate_email_is_rejected(auth_client: httpx.AsyncClient) -> None:
    payload = {"email": "cy@example.com", "password": PASSWORD}
    assert (await auth_client.post("/api/v1/auth/signup", json=payload)).status_code == 201
    assert (await auth_client.post("/api/v1/auth/signup", json=payload)).status_code == 409


async def test_short_password_and_bad_email_are_rejected(auth_client: httpx.AsyncClient) -> None:
    short = await auth_client.post(
        "/api/v1/auth/signup", json={"email": "di@example.com", "password": "short"}
    )
    bad_email = await auth_client.post(
        "/api/v1/auth/signup", json={"email": "not-an-email", "password": PASSWORD}
    )
    assert short.status_code == 422
    assert bad_email.status_code == 422


async def test_password_is_stored_hashed(
    auth_client: httpx.AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    await auth_client.post(
        "/api/v1/auth/signup", json={"email": "ed@example.com", "password": PASSWORD}
    )
    async with session_factory() as db:
        user = (
            await db.execute(select(User).where(User.email == "ed@example.com"))
        ).scalar_one()
    assert user.password_hash is not None
    assert PASSWORD not in user.password_hash
    assert verify_password(PASSWORD, user.password_hash)
    assert not verify_password("nope-nope-nope", user.password_hash)


async def test_first_signup_claims_existing_local_data(
    auth_client: httpx.AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    async with session_factory() as db:
        db.add(User(email="owner@finsight.local", display_name="Local owner", is_active=True))
        await db.commit()

    resp = await auth_client.post(
        "/api/v1/auth/signup", json={"email": "first@example.com", "password": PASSWORD}
    )
    assert resp.status_code == 201
    async with session_factory() as db:
        users = (await db.execute(select(User))).scalars().all()
    # The single pre-existing row now belongs to the first real account.
    assert len(users) == 1
    assert users[0].email == "first@example.com"
    assert verify_password(PASSWORD, users[0].password_hash)


async def test_second_signup_gets_a_separate_account(auth_client: httpx.AsyncClient) -> None:
    await auth_client.post(
        "/api/v1/auth/signup", json={"email": "one@example.com", "password": PASSWORD}
    )
    resp = await auth_client.post(
        "/api/v1/auth/signup", json={"email": "two@example.com", "password": PASSWORD}
    )
    assert resp.status_code == 201
    token = resp.json()["token"]
    assert (
        await auth_client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    ).json()["email"] == "two@example.com"


async def test_hash_helper_round_trip() -> None:
    stored = hash_password(PASSWORD)
    assert stored.startswith("scrypt$")
    assert verify_password(PASSWORD, stored)
    assert not verify_password("different-password", stored)
    assert not verify_password(PASSWORD, None)


async def _signup(client: httpx.AsyncClient, email: str) -> dict:
    resp = await client.post(
        "/api/v1/auth/signup", json={"email": email, "password": PASSWORD}
    )
    assert resp.status_code == 201
    return resp.json()


async def test_signup_returns_a_recovery_code_that_is_not_stored_in_clear(
    auth_client: httpx.AsyncClient, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    body = await _signup(auth_client, "gia@example.com")
    code = body["recovery_code"]
    assert len(code.replace("-", "")) == 16
    async with session_factory() as db:
        user = (await db.execute(select(User).where(User.email == "gia@example.com"))).scalar_one()
    assert code not in (user.recovery_code_hash or "")
    assert user.recovery_code_hash is not None


async def test_login_does_not_return_a_recovery_code(auth_client: httpx.AsyncClient) -> None:
    await _signup(auth_client, "hal@example.com")
    resp = await auth_client.post(
        "/api/v1/auth/login", json={"email": "hal@example.com", "password": PASSWORD}
    )
    assert resp.json()["recovery_code"] is None


async def test_reset_with_recovery_code_changes_password_and_signs_out(
    auth_client: httpx.AsyncClient,
) -> None:
    signup = await _signup(auth_client, "ivy@example.com")
    old_token = signup["token"]
    code = signup["recovery_code"]

    # Loose input works: lower case, no dashes.
    reset = await auth_client.post(
        "/api/v1/auth/reset-password",
        json={
            "email": "IVY@example.com",
            "recovery_code": code.replace("-", "").lower(),
            "new_password": "brand-new-password",
        },
    )
    assert reset.status_code == 200
    new_code = reset.json()["recovery_code"]
    assert new_code != code

    # The old session is gone, and the old password no longer works.
    old = {"Authorization": f"Bearer {old_token}"}
    assert (await auth_client.get("/api/v1/auth/me", headers=old)).status_code == 401
    assert (
        await auth_client.post(
            "/api/v1/auth/login", json={"email": "ivy@example.com", "password": PASSWORD}
        )
    ).status_code == 401
    assert (
        await auth_client.post(
            "/api/v1/auth/login",
            json={"email": "ivy@example.com", "password": "brand-new-password"},
        )
    ).status_code == 200

    # The code is rotated: the old one stops working.
    again = await auth_client.post(
        "/api/v1/auth/reset-password",
        json={"email": "ivy@example.com", "recovery_code": code, "new_password": "third-password"},
    )
    assert again.status_code == 400


async def test_reset_with_wrong_code_or_email_gives_same_error(
    auth_client: httpx.AsyncClient,
) -> None:
    await _signup(auth_client, "jo@example.com")
    wrong_code = await auth_client.post(
        "/api/v1/auth/reset-password",
        json={
            "email": "jo@example.com",
            "recovery_code": "AAAA-BBBB-CCCC-DDDD",
            "new_password": "something-new-1",
        },
    )
    unknown_email = await auth_client.post(
        "/api/v1/auth/reset-password",
        json={
            "email": "who@example.com",
            "recovery_code": "AAAA-BBBB-CCCC-DDDD",
            "new_password": "something-new-1",
        },
    )
    assert wrong_code.status_code == 400
    assert wrong_code.json() == unknown_email.json()


async def test_reset_rejects_short_new_password(auth_client: httpx.AsyncClient) -> None:
    signup = await _signup(auth_client, "kim@example.com")
    resp = await auth_client.post(
        "/api/v1/auth/reset-password",
        json={
            "email": "kim@example.com",
            "recovery_code": signup["recovery_code"],
            "new_password": "short",
        },
    )
    assert resp.status_code == 422


async def test_login_is_locked_after_repeated_failures(auth_client: httpx.AsyncClient) -> None:
    email = "locked-login@example.com"
    await _signup(auth_client, email)
    for _ in range(5):
        resp = await auth_client.post(
            "/api/v1/auth/login", json={"email": email, "password": "wrong-password"}
        )
        assert resp.status_code == 401
    # Locked: even the correct password is refused for a while.
    locked = await auth_client.post(
        "/api/v1/auth/login", json={"email": email, "password": PASSWORD}
    )
    assert locked.status_code == 429


async def test_reset_is_locked_after_repeated_failures(auth_client: httpx.AsyncClient) -> None:
    email = "locked-reset@example.com"
    await _signup(auth_client, email)
    for _ in range(5):
        await auth_client.post(
            "/api/v1/auth/reset-password",
            json={"email": email, "recovery_code": "AAAA-BBBB-CCCC-DDDD", "new_password": "x-new-pass"},
        )
    resp = await auth_client.post(
        "/api/v1/auth/reset-password",
        json={"email": email, "recovery_code": "AAAA-BBBB-CCCC-DDDD", "new_password": "x-new-pass"},
    )
    assert resp.status_code == 429


async def test_regenerate_recovery_code_needs_password_and_invalidates_old_code(
    auth_client: httpx.AsyncClient,
) -> None:
    signup = await _signup(auth_client, "regen@example.com")
    headers = {"Authorization": f"Bearer {signup['token']}"}
    old_code = signup["recovery_code"]

    wrong = await auth_client.post(
        "/api/v1/auth/recovery-code", json={"password": "not-my-password"}, headers=headers
    )
    assert wrong.status_code == 401

    ok = await auth_client.post(
        "/api/v1/auth/recovery-code", json={"password": PASSWORD}, headers=headers
    )
    assert ok.status_code == 200
    new_code = ok.json()["recovery_code"]
    assert new_code != old_code

    old_reset = await auth_client.post(
        "/api/v1/auth/reset-password",
        json={"email": "regen@example.com", "recovery_code": old_code, "new_password": "fresh-pass-1"},
    )
    assert old_reset.status_code == 400
    new_reset = await auth_client.post(
        "/api/v1/auth/reset-password",
        json={"email": "regen@example.com", "recovery_code": new_code, "new_password": "fresh-pass-1"},
    )
    assert new_reset.status_code == 200


async def test_regenerate_requires_login(auth_client: httpx.AsyncClient) -> None:
    resp = await auth_client.post(
        "/api/v1/auth/recovery-code", json={"password": PASSWORD}
    )
    assert resp.status_code == 401
