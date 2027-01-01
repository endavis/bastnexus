"""Looking games up in IGDB."""

from __future__ import annotations

from typing import Any

import httpx2
import psycopg
import pytest
from fastapi.testclient import TestClient

from bastnexus.server import igdb as igdb_module
from bastnexus.server.metadata import Metadata
from bastnexus.server.settings import Settings

from .conftest import FakeIgdb, Stores, connect

STEAM, GOG, EPIC = 1, 5, 26


@pytest.fixture(autouse=True)
def fast(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(igdb_module, "_PAUSE_SECONDS", 0)


def set_up(client: TestClient, secret: str = "igdbsecret") -> httpx2.Response:
    body = {"client_id": "app1", "client_secret": secret}
    return client.put("/api/v1/settings/igdb", json=body)


def look_up(client: TestClient) -> None:
    """Look up what is due, without waiting for the schedule."""
    metadata: Metadata = client.app.state.metadata  # type: ignore[attr-defined]
    assert client.portal is not None
    client.portal.call(metadata.look_up_due)


def info(client: TestClient) -> dict[str, Any]:
    answer: dict[str, Any] = client.get("/api/v1/settings").json()
    return answer


def again(settings: Settings) -> psycopg.Cursor:
    """Make every game due."""
    with connect(settings) as connection:
        return connection.execute("UPDATE store_games SET igdb_tried_at = NULL")


def test_credentials_are_checked_and_encrypted(
    admin: TestClient, igdb: FakeIgdb, empty_database: Settings
) -> None:
    assert set_up(admin, "wrong").status_code == 422
    assert set_up(admin, 'a"b').status_code == 422
    assert info(admin)["igdb_set"] is False

    assert set_up(admin, f" {igdb.secret} ").status_code == 204

    answer = admin.get("/api/v1/settings")
    assert answer.json()["igdb_set"] is True
    assert igdb.secret not in answer.text
    with connect(empty_database) as connection:
        row = connection.execute("SELECT value FROM server_secrets").fetchone()
    assert row is not None
    assert igdb.secret.encode() not in row[0]
    assert admin.delete("/api/v1/settings/igdb").status_code == 204
    assert info(admin)["igdb_set"] is False


def test_only_admins_set_it_up(sam: TestClient) -> None:
    assert set_up(sam).status_code == 403
    assert sam.delete("/api/v1/settings/igdb").status_code == 403


def test_nothing_is_asked_without_credentials(stores: Stores, igdb: FakeIgdb) -> None:
    stores.own("steam", "Portal")
    stores.sync("steam")

    look_up(stores.client)

    assert igdb.queries == []
    (game,) = stores.games()
    assert (game["released"], game["genres"], game["summary"]) == (None, [], "")


def test_joins_what_titles_miss_and_adds_details(stores: Stores, igdb: FakeIgdb) -> None:
    stores.own("steam", "BioShock (2007)")  # 1
    stores.own("gog", "BioShock™")  # 2
    stores.own("epic", "Bioshock Original")
    genres = [{"id": 5, "name": "Shooter"}]
    igdb.add(
        20,
        "BioShock",
        (STEAM, "1"),
        (GOG, "2"),
        alternative_names=[{"id": 1, "name": "BioShock: Original"}],
        summary="Rapture.",
        first_release_date=1187654400,
        genres=genres,
    )
    stores.sync("steam", "gog", "epic")
    assert len(stores.games()) == 3

    set_up(stores.client)
    look_up(stores.client)

    (game,) = stores.games()
    assert [entry["store"] for entry in game["entries"]] == ["steam", "epic", "gog"]
    assert game["released"] == "2007-08-21"
    assert game["genres"] == ["Shooter"]
    assert game["summary"] == "Rapture."
    found = info(stores.client)
    assert (found["igdb_found"], found["igdb_total"]) == (3, 3)
    # Asked once, and not again until it is due.
    asked = len(igdb.queries)
    look_up(stores.client)
    assert len(igdb.queries) == asked


def test_finds_a_title_only_if_one_game_has_it(stores: Stores, igdb: FakeIgdb) -> None:
    stores.own("steam", "Hades™", "Prey", 'The "Quoted" Game', "Unknown")
    igdb.add(1, "Hades", summary="Escape.")
    igdb.add(2, "Prey", summary="2006")
    igdb.add(3, "PREY", summary="2017")
    igdb.add(4, "The 'Quoted' Game", summary="Quotes.")
    stores.sync("steam")

    set_up(stores.client)
    look_up(stores.client)

    assert {game["title"]: game["summary"] for game in stores.games()} == {
        "Hades™": "Escape.",
        "Prey": "",
        'The "Quoted" Game': "Quotes.",
        "Unknown": "",
    }


def test_searches_for_titles_with_other_punctuation(stores: Stores, igdb: FakeIgdb) -> None:
    stores.own("epic", "Cities Skylines", "Hades")
    igdb.add(1, "Cities: Skylines", summary="Build.")
    igdb.add(2, "Cities: Skylines II", summary="Build more.")
    igdb.add(3, "Hades", summary="Escape.")
    stores.sync("epic")

    set_up(stores.client)
    look_up(stores.client)

    assert [game["summary"] for game in stores.games()] == ["Build.", "Escape."]
    assert igdb.searched == ["Cities Skylines"]  # a request each, so only where needed


def test_a_store_decides_between_games_with_one_title(stores: Stores, igdb: FakeIgdb) -> None:
    stores.own("epic", "Inside", "Limbo")
    igdb.add(1, "Inside", (STEAM, "9"), summary="Another")
    igdb.add(2, "INSIDE", (EPIC, "inside"), summary="Dive")
    igdb.add(3, "Limbo", (EPIC, "limbo"), summary="One")
    igdb.add(4, "LIMBO", (EPIC, "limbo-2"), summary="Two")
    stores.sync("epic")

    set_up(stores.client)
    look_up(stores.client)

    assert [game["summary"] for game in stores.games()] == ["Dive", ""]


def test_a_store_id_of_several_games_is_not_guessed(stores: Stores, igdb: FakeIgdb) -> None:
    stores.own("steam", "Bundle")
    igdb.add(1, "First", (STEAM, "1"))
    igdb.add(2, "Second", (STEAM, "1"))
    stores.sync("steam")

    set_up(stores.client)
    look_up(stores.client)

    assert info(stores.client)["igdb_found"] == 0


def test_a_title_that_igdb_refuses_does_not_stop_the_others(stores: Stores, igdb: FakeIgdb) -> None:
    stores.own("steam", "Hades", "Strange; Title", "Portal")
    igdb.add(1, "Hades")
    igdb.add(2, "Portal")
    igdb.refuses = "Strange"
    stores.sync("steam")

    set_up(stores.client)
    look_up(stores.client)

    found = info(stores.client)
    assert (found["igdb_found"], found["igdb_problem"]) == (2, None)


def test_separated_games_stay_separate(
    stores: Stores, igdb: FakeIgdb, empty_database: Settings
) -> None:
    stores.own("steam", "Prey")
    stores.own("gog", "Prey")
    igdb.add(1, "Prey (2017)", (STEAM, "1"), (GOG, "2"))
    stores.sync("steam", "gog")
    (game,) = stores.games()
    path = f"/api/v1/library/entries/{game['entries'][1]['id']}/separate"
    assert stores.client.post(path).status_code == 204

    set_up(stores.client)
    look_up(stores.client)
    assert sorted(stores.groups()) == [["gog"], ["steam"]]

    # Joined again by hand, they stay joined.
    first, second = stores.games()
    path = f"/api/v1/library/games/{first['id']}/join"
    assert stores.client.post(path, json={"other_id": second["id"]}).status_code == 204
    again(empty_database)
    look_up(stores.client)
    assert stores.groups() == [["steam", "gog"]]


def test_two_entries_of_one_store_are_not_joined(stores: Stores, igdb: FakeIgdb) -> None:
    stores.own("gog", "The Witcher 3", "The Witcher 3 GOTY")
    stores.own("steam", "Witcher 3")
    igdb.add(1, "The Witcher 3: Wild Hunt", (GOG, "1"), (GOG, "2"), (STEAM, "3"))
    stores.sync("gog", "steam")

    set_up(stores.client)
    look_up(stores.client)

    assert sorted(stores.groups()) == [["gog"], ["gog"], ["steam"]]


def test_joins_games_that_were_joined_before(stores: Stores, igdb: FakeIgdb) -> None:
    """A game can be reached through more than one of its entries."""
    stores.own("steam", "One")
    stores.own("epic", "Two")
    stores.own("gog", "One")  # joined with Steam's by title
    igdb.add(1, "Number 1", (STEAM, "1"))
    igdb.add(2, "Two", (GOG, "3"))
    stores.sync("steam", "epic", "gog")

    set_up(stores.client)
    look_up(stores.client)

    assert stores.groups() == [["steam", "epic", "gog"]]


@pytest.mark.parametrize("status", [429, 500])
def test_problems_are_shown_and_change_nothing(
    stores: Stores, igdb: FakeIgdb, empty_database: Settings, status: int
) -> None:
    stores.own("steam", "Portal")
    igdb.add(1, "Portal", (STEAM, "1"), summary="Think with portals.")
    stores.sync("steam")
    set_up(stores.client)
    look_up(stores.client)
    again(empty_database)
    igdb.status = status

    look_up(stores.client)

    assert info(stores.client)["igdb_problem"] == "IGDB answered with an error"
    assert stores.games()[0]["summary"] == "Think with portals."

    igdb.status = 200
    look_up(stores.client)
    assert info(stores.client)["igdb_problem"] is None


def test_what_was_found_is_kept_and_refreshed(
    stores: Stores, igdb: FakeIgdb, empty_database: Settings
) -> None:
    stores.own("steam", "Portal")
    igdb.add(1, "Portal", (STEAM, "1"), summary="Old")
    stores.sync("steam")
    set_up(stores.client)
    look_up(stores.client)

    igdb.games[1]["summary"] = "New"
    again(empty_database)
    look_up(stores.client)
    assert stores.games()[0]["summary"] == "New"

    igdb.games.clear()
    igdb.external.clear()
    again(empty_database)
    look_up(stores.client)
    assert stores.games()[0]["summary"] == "New"


def test_gets_a_new_token_when_the_old_one_is_refused(
    stores: Stores, igdb: FakeIgdb, empty_database: Settings
) -> None:
    stores.own("steam", "Portal")
    igdb.add(1, "Portal", (STEAM, "1"))
    stores.sync("steam")
    set_up(stores.client)
    look_up(stores.client)
    igdb.token = "withdrawn"
    again(empty_database)

    look_up(stores.client)

    assert info(stores.client)["igdb_problem"] is None
    assert igdb.token != "withdrawn"


def test_details_of_hidden_entries_stay_hidden(
    stores: Stores, igdb: FakeIgdb, sam: TestClient
) -> None:
    stores.own("steam", "Portal")
    stores.own("epic", "Portal")
    igdb.add(1, "Portal", (EPIC, "some-slug"), summary="Secret")
    igdb.add(2, "PORTAL", summary="Other")
    stores.sync("steam", "epic")
    set_up(stores.client)
    look_up(stores.client)
    (game,) = stores.games()
    assert game["summary"] == "Secret"
    accounts = stores.client.get("/api/v1/stores").json()["accounts"]
    hidden = next(found["id"] for found in accounts if found["store"] == "epic")

    stores.client.patch(f"/api/v1/stores/accounts/{hidden}", json={"is_private": True})

    answer = sam.get("/api/v1/library")
    assert len(answer.json()) == 1
    assert "Secret" not in answer.text
