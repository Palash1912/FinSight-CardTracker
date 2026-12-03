"""API tests for saving, listing and removing statement passwords."""

from __future__ import annotations

import httpx

SECRET = "pwd-never-returned-123"


async def test_save_list_and_remove_password(api_client: httpx.AsyncClient) -> None:
    resp = await api_client.put("/api/v1/statement-passwords/icici", json={"password": SECRET})
    assert resp.status_code == 204

    listed = await api_client.get("/api/v1/statement-passwords")
    assert listed.status_code == 200
    items = listed.json()
    assert [item["issuer"] for item in items] == ["icici"]
    assert items[0]["issuer_label"] == "ICICI Bank"
    # The secret is write-only: it must never appear in any response.
    assert SECRET not in listed.text

    deleted = await api_client.delete("/api/v1/statement-passwords/icici")
    assert deleted.status_code == 204
    assert (await api_client.get("/api/v1/statement-passwords")).json() == []


async def test_replacing_a_password_keeps_one_row(api_client: httpx.AsyncClient) -> None:
    await api_client.put("/api/v1/statement-passwords/hsbc", json={"password": "first"})
    await api_client.put("/api/v1/statement-passwords/hsbc", json={"password": "second"})
    items = (await api_client.get("/api/v1/statement-passwords")).json()
    assert [item["issuer"] for item in items] == ["hsbc"]


async def test_sbi_and_unknown_issuers_are_rejected(api_client: httpx.AsyncClient) -> None:
    for issuer in ("sbi", "unknown-bank"):
        resp = await api_client.put(
            f"/api/v1/statement-passwords/{issuer}", json={"password": "x"}
        )
        assert resp.status_code == 400, issuer


async def test_empty_password_is_rejected(api_client: httpx.AsyncClient) -> None:
    resp = await api_client.put("/api/v1/statement-passwords/axis", json={"password": ""})
    assert resp.status_code == 422
