"""Connecting GOG and syncing it."""

from __future__ import annotations

import logging
from typing import Any

import pytest
from fastapi.testclient import TestClient

from bastnexus.server.settings import Settings

from .conftest import FakeGog, connect, wait_for_syncs

CODE = "gog-code_1"
ADDRESS = f"https://embed.gog.com/on_login_success?origin=client&code={CODE}"


def paste(client: TestClient, pasted: str = ADDRESS) -> tuple[int, Any]:
    response = client.post("/api/v1/stores/gog/connect", json={"pasted": pasted})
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
def eric(admin: TestClient, gog: FakeGog) -> TestClient:
    """The admin, with three games on GOG."""
    gog.products = [
        {"id": 1, "title": "Beneath a Steel Sky"},
        {"id": 2, "title": "Gwent"},
        {"id": 3, "title": ""},
        {"id": 5, "title": "Owlboy"},
    ]
    gog.stats = [
        {
            "game": {"id": "1"},
            "stats": {"99": {"playtime": 75, "lastSession": "2026-05-04T20:17:11+00:00"}},
        },
        {"game": {"id": "2"}, "stats": []},
        {"game": {"id": "5"}, "stats": {"99": {"achievementsPercentage": 0}}},
        {"game": {"id": "3"}, "stats": {"99": {"playtime": 5, "lastSession": None}}},
    ]
    assert paste(admin)[0] == 202
    return admin


def test_connects_and_syncs(eric: TestClient) -> None:
    found = account(eric)
    assert (found["store"], found["name"], found["games"]) == ("gog", "eric/gog", 4)
    assert found["sync_error"] is None

    games = library(eric)
    assert set(games) == {"Beneath a Steel Sky", "Gwent", "GOG game 3", "Owlboy"}
    game = games["Beneath a Steel Sky"]
    assert game["launch_url"] == "goggalaxy://openGameView/1"
    assert game["copies"][0]["minutes_played"] == 75
    assert game["copies"][0]["last_played_at"] == "2026-05-04T20:17:11Z"
    assert games["Gwent"]["copies"][0]["minutes_played"] == 0
    assert games["Owlboy"]["copies"][0]["minutes_played"] == 0


@pytest.mark.parametrize("pasted", [f" {CODE}\n", ADDRESS, f"{ADDRESS}#x"])
def test_accepts_the_address_or_the_code(admin: TestClient, pasted: str) -> None:
    assert paste(admin, pasted)[0] == 202


@pytest.mark.parametrize(
    "pasted", ["", "https://embed.gog.com/", "https://[bad?code=abcdefghij", "wrong-code"]
)
def test_refuses_anything_else(admin: TestClient, pasted: str) -> None:
    status, answer = paste(admin, pasted)

    assert status == 422
    assert isinstance(answer["detail"], str)
    assert admin.get("/api/v1/stores").json()["accounts"] == []


def test_steam_is_not_connected_by_pasting(admin: TestClient) -> None:
    response = admin.post("/api/v1/stores/steam/connect", json={"pasted": "x"})

    assert response.status_code == 404


def test_a_missing_name_does_not_waste_the_code(admin: TestClient, gog: FakeGog) -> None:
    gog.failing = {"userData": 500}

    assert paste(admin)[0] == 202
    assert account(admin)["name"] == "GOG account"


def test_sign_in_is_renewed_encrypted_and_kept_out_of_sight(
    eric: TestClient, gog: FakeGog, empty_database: Settings, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    for _ in range(2):
        before = gog.refresh_token
        assert sync(eric)["sync_error"] is None
        assert gog.refresh_token != before

    with connect(empty_database) as connection:
        row = connection.execute("SELECT credentials FROM store_accounts").fetchone()
    assert row is not None
    assert b"gog-refresh" not in bytes(row[0])
    shown = eric.get("/api/v1/stores").text + caplog.text
    assert "gog-refresh" not in shown
    assert "gog-access" not in shown


def test_asks_to_connect_again_when_the_sign_in_ends(eric: TestClient, gog: FakeGog) -> None:
    gog.refresh_token = "another"
    assert "Connect GOG again" in sync(eric)["sync_error"]
    assert len(library(eric)) == 4

    gog.code = CODE
    assert paste(eric)[0] == 202

    assert account(eric)["sync_error"] is None


@pytest.mark.parametrize("status", [302, 429, 500])
def test_failure_changes_nothing(eric: TestClient, gog: FakeGog, status: int) -> None:
    before = library(eric)
    gog.products.pop()
    gog.failing = {"getFilteredProducts": status}

    assert sync(eric)["sync_error"]

    assert library(eric) == before


def test_an_incomplete_list_changes_nothing(eric: TestClient, gog: FakeGog) -> None:
    before = library(eric)
    gog.products.pop()
    gog.total = 4

    assert "incomplete" in sync(eric)["sync_error"]

    assert library(eric) == before


def test_an_odd_statistic_hides_only_itself(eric: TestClient, gog: FakeGog) -> None:
    gog.products.append({"id": 4, "title": "New"})
    gog.stats[0]["stats"]["99"]["playtime"] = 80
    del gog.stats[1]["stats"]
    gog.stats[3]["stats"] = {"99": {"odd": True}}
    gog.stats.append({"game": {"id": "4"}, "stats": {"99": None}})

    assert sync(eric)["sync_error"] is None

    minutes = {title: game["copies"][0]["minutes_played"] for title, game in library(eric).items()}
    assert minutes == {
        "Beneath a Steel Sky": 80,
        "Gwent": 0,
        "GOG game 3": 5,
        "Owlboy": 0,
        "New": None,
    }


@pytest.mark.parametrize("broken", ["status", "shape"])
def test_works_without_playtime_and_keeps_what_it_knew(
    eric: TestClient, gog: FakeGog, broken: str
) -> None:
    gog.products.append({"id": 4, "title": "New"})
    if broken == "status":
        gog.failing = {"/games/stats": 404}
    else:
        gog.stats = [{"odd": True}]

    assert sync(eric)["sync_error"] is None

    (known,) = library(eric)["Beneath a Steel Sky"]["copies"]
    assert (known["minutes_played"], known["last_played_at"]) == (75, "2026-05-04T20:17:11Z")
    assert library(eric)["New"]["copies"][0]["minutes_played"] is None


def test_disconnecting_removes_the_games(eric: TestClient) -> None:
    assert eric.delete(f"/api/v1/stores/accounts/{account(eric)['id']}").status_code == 204

    assert library(eric) == {}
