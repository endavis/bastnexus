"""Connecting Epic and syncing it."""

from __future__ import annotations

import json
import logging
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient

from bastnexus.server.encryption import Cipher
from bastnexus.server.settings import Settings
from bastnexus.server.stores import epic as epic_requests
from bastnexus.server.stores import gog

from .conftest import FakeEpic, connect, wait_for_syncs

CODE = "c0de" * 8


def paste(client: TestClient, pasted: str = CODE) -> tuple[int, Any]:
    response = client.post("/api/v1/stores/epic/connect", json={"pasted": pasted})
    if response.status_code == 202:
        wait_for_syncs(client)
    return response.status_code, response.json()


def account(client: TestClient) -> dict[str, Any]:
    (found,) = client.get("/api/v1/stores").json()["accounts"]
    result: dict[str, Any] = found
    return result


def sync(client: TestClient) -> dict[str, Any]:
    response = client.post(f"/api/v1/stores/accounts/{account(client)['id']}/sync")
    assert response.status_code == 202
    wait_for_syncs(client)
    return account(client)


def library(client: TestClient) -> dict[str, dict[str, Any]]:
    games = client.get("/api/v1/library").json()
    return {entry["title"]: entry for game in games for entry in game["entries"]}


@pytest.fixture
def eric(admin: TestClient, epic: FakeEpic) -> TestClient:
    """The admin, with three games on Epic."""
    epic.own("a1", "Dark Deity")
    epic.own("b2", "Celeste")
    epic.own("c3", "Control")
    epic.playtime = [{"artifactId": "a1App", "totalTime": 5400}]
    assert paste(admin)[0] == 202
    return admin


class TestConnecting:
    def test_syncs_the_library(self, eric: TestClient) -> None:
        found = account(eric)
        assert (found["store"], found["name"], found["games"]) == ("epic", "Eric on Epic", 3)
        assert found["sync_error"] is None

        game = library(eric)["Dark Deity"]
        assert game["store"] == "epic"
        assert game["launch_url"] == (
            "com.epicgames.launcher://apps/a1-ns%3Aa1%3Aa1App?action=launch&silent=true"
        )
        assert game["copies"][0]["minutes_played"] == 90
        assert library(eric)["Celeste"]["copies"][0]["minutes_played"] == 0

    def test_accepts_everything_that_epic_shows(self, admin: TestClient) -> None:
        shown = {"redirectUrl": "https://localhost/", "authorizationCode": CODE, "sid": None}

        assert paste(admin, json.dumps(shown, indent=2))[0] == 202

    @pytest.mark.parametrize("pasted", ["", "two words", '{"authorizationCode":null}', "wr0ng" * 5])
    def test_refuses_anything_else(self, admin: TestClient, pasted: str) -> None:
        status, answer = paste(admin, pasted)

        assert status == 422
        assert isinstance(answer["detail"], str)
        assert admin.get("/api/v1/stores").json()["accounts"] == []

    def test_says_when_epic_is_down(self, admin: TestClient, epic: FakeEpic) -> None:
        epic.failing = {"oauth/token": 503}

        assert paste(admin)[0] == 502

    def test_needs_the_encryption_key(self, admin: TestClient) -> None:
        urls = admin.get("/api/v1/stores").json()["sign_in_urls"]
        assert urls == {"epic": epic_requests.SIGN_IN_URL, "gog": gog.SIGN_IN_URL}
        state = admin.app.state  # type: ignore[attr-defined]
        state.cipher = state.syncs.cipher = None

        assert paste(admin)[0] == 409
        assert admin.get("/api/v1/stores").json()["sign_in_urls"] == {}

    def test_one_epic_account_belongs_to_one_user(
        self, eric: TestClient, sam: TestClient, epic: FakeEpic
    ) -> None:
        epic.code = CODE

        assert paste(sam)[0] == 409

        assert sam.get("/api/v1/stores").json()["accounts"] == []
        assert epic.signed_out == [epic.access_token]
        assert account(eric)["games"] == 3


class TestSignIn:
    def test_is_renewed_encrypted_and_kept_out_of_sight(
        self,
        eric: TestClient,
        epic: FakeEpic,
        empty_database: Settings,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        caplog.set_level(logging.INFO)
        seen = epic.refresh_token

        for _ in range(2):
            assert sync(eric)["sync_error"] is None
            assert epic.refresh_token != seen
            seen = epic.refresh_token

        with connect(empty_database) as connection:
            row = connection.execute("SELECT credentials FROM store_accounts").fetchone()
        assert row is not None
        assert b"refresh-" not in bytes(row[0])
        shown = eric.get("/api/v1/stores").text + caplog.text
        assert "refresh-" not in shown
        assert "access-" not in shown

    def test_the_new_one_is_saved_even_if_the_sync_then_fails(
        self, eric: TestClient, epic: FakeEpic
    ) -> None:
        epic.failing = {"public/items": 500}
        assert "error" in sync(eric)["sync_error"]
        epic.failing = {}

        assert sync(eric)["sync_error"] is None

    def test_asks_to_connect_again_when_it_ends(self, eric: TestClient, epic: FakeEpic) -> None:
        epic.refresh_token = "another"
        assert "Connect Epic again" in sync(eric)["sync_error"]
        assert len(library(eric)) == 3

        epic.code = CODE
        assert paste(eric)[0] == 202

        assert account(eric)["sync_error"] is None

    def test_asks_to_connect_again_after_the_encryption_key_changed(self, eric: TestClient) -> None:
        eric.app.state.syncs.cipher = Cipher(b"x" * 32)  # type: ignore[attr-defined]

        assert "Connect Epic again" in sync(eric)["sync_error"]

    def test_says_when_epic_wants_something_first(
        self, admin: TestClient, epic: FakeEpic, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        error = {"errorCode": "errors.com.epicgames.oauth.corrective_action_required"}
        monkeypatch.setattr(epic, "_token", lambda _: httpx2.Response(400, json=error))

        status, answer = paste(admin)

        assert status == 502
        assert "accepting new terms" in answer["detail"]

    @pytest.mark.parametrize("failing", [{}, {"sessions/kill": 500}, {"oauth/token": 500}])
    def test_disconnecting_signs_out_if_possible(
        self, eric: TestClient, epic: FakeEpic, failing: dict[str, int]
    ) -> None:
        epic.failing = failing

        path = f"/api/v1/stores/accounts/{account(eric)['id']}"
        assert eric.delete(path).status_code == 204

        assert epic.signed_out == ([] if failing else [epic.access_token])
        assert library(eric) == {}


class TestSync:
    def test_looks_up_only_new_items(self, eric: TestClient, epic: FakeEpic) -> None:
        assert sorted(epic.looked_up) == ["a1", "b2", "c3"]
        epic.looked_up.clear()
        epic.own("d4", "Hades")
        del epic.records[1]

        sync(eric)

        assert epic.looked_up == ["d4"]
        games = library(eric)
        assert games["Hades"]["launch_url"]
        assert games["Celeste"]["copies"][0]["removed"] is True

    def test_leaves_out_what_is_not_a_game(self, eric: TestClient, epic: FakeEpic) -> None:
        addon = {"mainGameItem": {"id": "a1"}}
        epic.own("x1", "Soundtrack", paths=("digitalextras",))
        epic.own("x2", "Extra Levels", paths=("addons",), **addon)
        epic.own("x3", "Standalone Add-on", paths=("addons", "addons/launchable"), **addon)
        epic.own("x4", "Test Build")
        epic.records[-1]["sandboxType"] = "PRIVATE"
        epic.own("x5", "Engine Asset")
        epic.records[-1]["namespace"] = "ue"
        epic.own("x6", "Not in the catalog")
        del epic.catalog["x6"]
        epic.own("x7", "No app")
        epic.records[-1]["appName"] = None

        epic.own("x8", "Phone Game", releaseInfo=[{"appId": "p", "platform": ["Android"]}])
        epic.own("x9", "Mac Game", releaseInfo=[{"appId": "m", "platform": ["Mac"]}])

        assert sync(eric)["sync_error"] is None

        kept = {"Standalone Add-on", "Mac Game"}
        assert set(library(eric)) == {"Dark Deity", "Celeste", "Control"} | kept

    def test_prefers_the_windows_app(self, eric: TestClient, epic: FakeEpic) -> None:
        release = [
            {"appId": "aMac", "platform": ["Mac"]},
            {"appId": "zWin", "platform": ["Windows", "Win32"]},
        ]
        epic.own("e5", "Both", "aMac", "zWin", releaseInfo=release)

        sync(eric)

        assert "zWin" in library(eric)["Both"]["launch_url"]
        assert account(eric)["games"] == 4

    def test_an_interrupted_lookup_continues_where_it_stopped(
        self, eric: TestClient, epic: FakeEpic
    ) -> None:
        epic.looked_up.clear()
        epic.own("d4", "Hades")
        epic.own("e5", "Inside")
        epic.failing = {"e5-ns": 429}

        assert "for now" in sync(eric)["sync_error"]
        assert set(library(eric)) == {"Dark Deity", "Celeste", "Control"}

        epic.failing = {}
        assert sync(eric)["games"] == 5
        assert sorted(epic.looked_up) == ["d4", "e5"]

    @pytest.mark.parametrize("answer", [None, [{"odd": 1}], "no"])
    def test_keeps_the_playtime_when_epic_does_not_say(
        self, eric: TestClient, epic: FakeEpic, answer: object
    ) -> None:
        epic.playtime = answer

        assert sync(eric)["sync_error"] is None

        assert library(eric)["Dark Deity"]["copies"][0]["minutes_played"] == 90

    @pytest.mark.parametrize("part", ["public/items", "bulk/items"])
    @pytest.mark.parametrize("status", [401, 429, 500])
    def test_failure_changes_nothing(
        self, eric: TestClient, epic: FakeEpic, part: str, status: int
    ) -> None:
        before = library(eric)
        epic.own("d4", "Hades")
        epic.failing = {part: status}

        assert sync(eric)["sync_error"]

        assert library(eric) == before
