"""Connecting Steam, syncing it, and who sees which games."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx2
import pytest
from fastapi.testclient import TestClient

from bastnexus.server.encryption import Cipher
from bastnexus.server.settings import Settings
from bastnexus.server.stores.routes import PendingSignIns

from .conftest import ERIC_ON_STEAM, PASSWORD, STEAM_KEY, FakeSteam, connect

Browser = Callable[[], TestClient]
ORIGIN = {"Origin": "http://testserver"}
PORTAL = {"appid": 400, "name": "Portal", "playtime_forever": 90, "rtime_last_played": 1700000000}
HADES = {"appid": 1145360, "name": "Hades", "playtime_forever": 0, "rtime_last_played": 0}


def set_key(client: TestClient, key: str = STEAM_KEY) -> httpx2.Response:
    return client.put("/api/v1/settings/steam-key", json={"key": key})


def start(client: TestClient) -> str:
    response = client.post("/api/v1/stores/steam/sign-in", headers=ORIGIN)
    assert response.status_code == 200, response.text
    url: str = response.json()["url"]
    return url


def come_back(client: TestClient, address: str) -> str:
    """Follow Steam's redirect to the server, and return the result it shows."""
    response = client.get(address, follow_redirects=False)
    assert response.status_code == 303
    target = urlsplit(response.headers["location"])
    assert (target.netloc, target.path) == ("", "/")
    return parse_qs(target.query)["steam"][0]


def connect_steam(client: TestClient, steam: FakeSteam, steam_id: str = ERIC_ON_STEAM) -> str:
    return come_back(client, steam.sign_in(start(client), steam_id))


def account(client: TestClient) -> dict[str, Any]:
    (found,) = client.get("/api/v1/stores").json()["accounts"]
    result: dict[str, Any] = found
    return result


def sync(client: TestClient) -> dict[str, Any]:
    response = client.post(f"/api/v1/stores/accounts/{account(client)['id']}/sync")
    assert response.status_code == 200
    result: dict[str, Any] = response.json()
    return result


def library(client: TestClient) -> dict[str, dict[str, Any]]:
    return {game["title"]: game for game in client.get("/api/v1/library").json()}


@pytest.fixture
def eric(admin: TestClient, steam: FakeSteam) -> TestClient:
    """The admin, with Portal and Hades on Steam."""
    steam.libraries[ERIC_ON_STEAM] = [PORTAL, HADES]
    assert set_key(admin).status_code == 204
    assert connect_steam(admin, steam) == "connected"
    return admin


@pytest.fixture
def sam(admin: TestClient, browser: Browser) -> TestClient:
    """A member, signed in on another browser."""
    body = {"username": "sam", "password": PASSWORD}
    assert admin.post("/api/v1/users", json={**body, "role": "member"}).status_code == 201
    client = browser()
    assert client.post("/api/v1/auth/login", json=body).status_code == 200
    return client


class TestSteamKey:
    def test_is_saved_encrypted_and_never_shown(
        self, admin: TestClient, empty_database: Settings, caplog: pytest.LogCaptureFixture
    ) -> None:
        caplog.set_level(logging.INFO)
        assert admin.get("/api/v1/settings").json()["steam_key_set"] is False

        assert set_key(admin, f" {STEAM_KEY} ").status_code == 204

        info = admin.get("/api/v1/settings")
        assert info.json() == {"can_store_secrets": True, "steam_key_set": True}
        with connect(empty_database) as connection:
            row = connection.execute("SELECT value FROM server_secrets").fetchone()
        assert row is not None
        assert STEAM_KEY.encode() not in bytes(row[0])
        assert STEAM_KEY not in caplog.text

        assert admin.delete("/api/v1/settings/steam-key").status_code == 204
        assert admin.get("/api/v1/settings").json()["steam_key_set"] is False

    @pytest.mark.parametrize("key", ["short", "é" * 32, "f" * 32])
    def test_must_be_one_that_steam_accepts(self, admin: TestClient, key: str) -> None:
        response = set_key(admin, key)

        assert response.status_code == 422
        assert key not in response.text
        assert admin.get("/api/v1/settings").json()["steam_key_set"] is False

    def test_is_only_for_admins(self, sam: TestClient) -> None:
        assert set_key(sam).status_code == 403
        assert sam.get("/api/v1/settings").status_code == 403
        assert sam.delete("/api/v1/settings/steam-key").status_code == 403

    def test_needs_the_encryption_key(self, admin: TestClient) -> None:
        admin.app.state.cipher = None  # type: ignore[attr-defined]

        assert set_key(admin).status_code == 409
        assert admin.get("/api/v1/settings").json()["can_store_secrets"] is False

    def test_is_unset_after_the_encryption_key_changed(self, eric: TestClient) -> None:
        eric.app.state.cipher = Cipher(b"x" * 32)  # type: ignore[attr-defined]

        assert eric.get("/api/v1/settings").json()["steam_key_set"] is False
        assert "admin" in sync(eric)["sync_error"]
        assert len(library(eric)) == 2


class TestSignIn:
    def test_connects_and_syncs(self, eric: TestClient) -> None:
        found = account(eric)

        assert found["name"] == "Player 1"
        assert found["games"] == 2
        assert found["synced_at"]
        assert found["sync_error"] is None
        assert found["is_private"] is False

    def test_needs_a_key_and_the_web_page(self, admin: TestClient) -> None:
        path = "/api/v1/stores/steam/sign-in"
        assert admin.post(path, headers=ORIGIN).status_code == 409
        set_key(admin)
        assert admin.post(path).status_code == 400
        assert admin.post(path, headers={"Origin": "null"}).status_code == 400

    def test_works_once(self, eric: TestClient, steam: FakeSteam) -> None:
        address = steam.sign_in(start(eric), ERIC_ON_STEAM)

        assert come_back(eric, address) == "connected"
        assert come_back(eric, address) == "expired"
        assert len(eric.get("/api/v1/stores").json()["accounts"]) == 1

    def test_cannot_be_handed_to_someone_else(
        self, eric: TestClient, sam: TestClient, browser: Browser, steam: FakeSteam
    ) -> None:
        address = steam.sign_in(start(eric), "76561190000000009")
        start(sam)

        assert come_back(sam, address) == "expired"
        assert come_back(browser(), address) == "signed-out"
        assert sam.get("/api/v1/stores").json()["accounts"] == []

    @pytest.mark.parametrize(
        ("old", "new"),
        [
            ("76561190000000001", "76561190000000002"),
            ("openid.sig=signature", "openid.sig=forged"),
            ("openid.mode=id_res", "openid.mode=error"),
            ("return_to%2C", ""),
            ("steamcommunity.com%2Fopenid%2Fid", "example.com%2Fopenid%2Fid"),
            ("testserver%2F", "example.com%2F"),
        ],
    )
    def test_refuses_a_changed_answer(
        self, admin: TestClient, steam: FakeSteam, old: str, new: str
    ) -> None:
        set_key(admin)
        address = steam.sign_in(start(admin), ERIC_ON_STEAM)
        assert old in address
        if old == ERIC_ON_STEAM:  # only the claimed ID, so that it differs from the identity
            address = address.replace(old, new, 1)
        else:
            address = address.replace(old, new)

        assert come_back(admin, address) == "failed"
        assert admin.get("/api/v1/stores").json()["accounts"] == []

    def test_can_be_cancelled(self, admin: TestClient) -> None:
        set_key(admin)
        return_to = parse_qs(urlsplit(start(admin)).query)["openid.return_to"][0]

        assert come_back(admin, f"{return_to}&openid.mode=cancel") == "cancelled"

    def test_expires(self, admin: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
        set_key(admin)
        monkeypatch.setattr(PendingSignIns, "LIFETIME", -1.0)
        return_to = parse_qs(urlsplit(start(admin)).query)["openid.return_to"][0]

        assert come_back(admin, return_to) == "expired"

    def test_one_steam_account_belongs_to_one_user(
        self, eric: TestClient, sam: TestClient, steam: FakeSteam
    ) -> None:
        assert connect_steam(sam, steam) == "taken"
        assert sam.get("/api/v1/stores").json()["accounts"] == []
        assert account(eric)["games"] == 2


def _status(code: int) -> Callable[[], httpx2.Response]:
    return lambda: httpx2.Response(code, text=f"error for key {STEAM_KEY}")


def _library(**answer: object) -> Callable[[], httpx2.Response]:
    return lambda: httpx2.Response(200, json={"response": answer})


def _unreachable() -> httpx2.Response:
    raise httpx2.ConnectError(f"no route to host with {STEAM_KEY}")


class TestSync:
    def test_follows_the_steam_library(self, eric: TestClient, steam: FakeSteam) -> None:
        unnamed = {"appid": 10}
        steam.libraries[ERIC_ON_STEAM] = [
            {**PORTAL, "name": "Portal\0 (new name)", "playtime_forever": 120},
            unnamed,
        ]

        assert sync(eric)["games"] == 2

        games = library(eric)
        assert set(games) == {"Hades", "Portal (new name)", "Steam app 10"}
        (portal,) = games["Portal (new name)"]["copies"]
        assert portal["minutes_played"] == 120
        assert portal["last_played_at"] == "2023-11-14T22:13:20Z"
        assert games["Portal (new name)"]["launch_url"] == "steam://rungameid/400"
        (gone,) = games["Hades"]["copies"]
        assert gone["removed"] is True
        assert gone["last_played_at"] is None
        assert games["Hades"]["launch_url"] is None

        steam.libraries[ERIC_ON_STEAM] = [PORTAL, HADES]
        sync(eric)
        assert library(eric)["Hades"]["launch_url"]

    @pytest.mark.parametrize(
        ("answer", "says"),
        [
            (_unreachable, "can't be reached"),
            (_status(403), "An admin can replace it"),
            (_status(429), "for now"),
            (_status(500), "error"),
            (_status(200), "error"),
            (_library(), "Game details"),
            (_library(game_count=2, games=[PORTAL]), "incomplete"),
            (_library(game_count=2, games=[PORTAL, PORTAL]), "incomplete"),
            (_library(game_count=1, games=[{"name": "no ID"}]), "can't read"),
            (_library(game_count=0), "empty library"),
        ],
    )
    def test_failure_changes_nothing(
        self,
        eric: TestClient,
        steam: FakeSteam,
        answer: Callable[[], httpx2.Response],
        says: str,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        before, games = account(eric), library(eric)
        steam.answer = answer

        after = sync(eric)

        assert says in after["sync_error"]
        assert STEAM_KEY not in after["sync_error"] + caplog.text
        assert {**after, "sync_error": None} == before
        assert library(eric) == games

        steam.answer = None
        assert sync(eric)["sync_error"] is None

    def test_an_empty_library_is_fine_when_it_was_empty(
        self, admin: TestClient, steam: FakeSteam
    ) -> None:
        set_key(admin)

        assert connect_steam(admin, steam) == "connected"
        assert account(admin)["sync_error"] is None

    def test_account_disconnected_meanwhile(
        self, eric: TestClient, steam: FakeSteam, empty_database: Settings
    ) -> None:
        account_id = account(eric)["id"]

        def disconnect() -> httpx2.Response:
            with connect(empty_database) as connection:
                connection.execute("DELETE FROM store_accounts")
            return _library(game_count=1, games=[PORTAL])()

        steam.answer = disconnect

        assert eric.post(f"/api/v1/stores/accounts/{account_id}/sync").status_code == 404
        assert library(eric) == {}


class TestVisibility:
    def test_others_see_games_but_cannot_launch_them(
        self, eric: TestClient, sam: TestClient, steam: FakeSteam
    ) -> None:
        steam.libraries["76561190000000002"] = [PORTAL]
        connect_steam(sam, steam, "76561190000000002")

        games = library(sam)

        assert set(games) == {"Portal", "Hades"}
        assert games["Hades"]["launch_url"] is None
        assert games["Portal"]["launch_url"]
        owners = {copy["owner"]: copy["is_mine"] for copy in games["Portal"]["copies"]}
        assert owners == {"Eric": False, "sam": True}

    def test_removed_games_are_shown_only_to_their_owner(
        self, eric: TestClient, sam: TestClient, steam: FakeSteam
    ) -> None:
        steam.libraries[ERIC_ON_STEAM] = [PORTAL]
        sync(eric)

        assert set(library(eric)) == {"Portal", "Hades"}
        assert set(library(sam)) == {"Portal"}

    def test_private_hides_games_from_everyone_else_even_admins(
        self, eric: TestClient, sam: TestClient, steam: FakeSteam
    ) -> None:
        steam.libraries["76561190000000002"] = [{"appid": 1, "name": "Secret"}, PORTAL]
        connect_steam(sam, steam, "76561190000000002")
        path = f"/api/v1/stores/accounts/{account(sam)['id']}"

        assert sam.patch(path, json={"is_private": True}).json()["is_private"] is True

        assert "Secret" in library(sam)
        seen = library(eric)
        assert "Secret" not in seen
        assert [copy["owner"] for copy in seen["Portal"]["copies"]] == ["Eric"]

        sam.patch(path, json={"is_private": False})
        assert "Secret" in library(eric)

    def test_accounts_of_others_are_out_of_reach(self, eric: TestClient, sam: TestClient) -> None:
        path = f"/api/v1/stores/accounts/{account(eric)['id']}"

        assert sam.post(f"{path}/sync").status_code == 404
        assert sam.patch(path, json={"is_private": True}).status_code == 404
        assert sam.delete(path).status_code == 404
        assert account(eric)["is_private"] is False

    def test_needs_a_sign_in(self, server: TestClient) -> None:
        for path in ("library", "stores", "settings"):
            assert server.get(f"/api/v1/{path}").status_code == 401

    def test_disconnecting_removes_the_games(self, eric: TestClient) -> None:
        path = f"/api/v1/stores/accounts/{account(eric)['id']}"

        assert eric.delete(path).status_code == 204

        assert library(eric) == {}
        assert eric.get("/api/v1/stores").json()["accounts"] == []
