"""Joining games from different stores."""

from __future__ import annotations

import itertools
from typing import Any
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from bastnexus.server.matching import match_key
from bastnexus.server.settings import Settings
from bastnexus.server.stores.background import BackgroundSyncs

from .conftest import (
    ERIC_ON_STEAM,
    STEAM_KEY,
    FakeEpic,
    FakeGog,
    FakeSteam,
    connect,
    wait_for_syncs,
)


@pytest.mark.parametrize(
    "titles",
    [
        ("STAR WARS™ Knights of the Old Republic™", "Star Wars: Knights of the Old Republic"),
        ("Shadow Tactics: Blades of the Shogun", "Shadow Tactics Blades of the Shogun"),
        ("Marvel's Spider-Man", "Marvel\u2019s Spider\u2011Man"),
        ("Pokémon", "Pokemon"),
        ("Ori & the Blind Forest", "Ori and the Blind Forest"),
    ],
)
def test_same_title(titles: tuple[str, str]) -> None:
    assert match_key(titles[0]) == match_key(titles[1]) != ""


@pytest.mark.parametrize(
    "titles",
    [
        ("Dark Souls", "Dark Souls: Remastered"),
        ("Dark Souls II", "Dark Souls III"),
        ("The Witcher 3", "The Witcher 3 - Game of the Year Edition"),
        ("ガンダム", "カンタム"),  # Japanese, with and without voicing marks
    ],
)
def test_other_title(titles: tuple[str, str]) -> None:
    assert match_key(titles[0]) != match_key(titles[1])


class Stores:
    """The admin's three accounts."""

    def __init__(self, client: TestClient, steam: FakeSteam, epic: FakeEpic, gog: FakeGog) -> None:
        self.client, self.fakes = client, (steam, epic, gog)
        self._ids = itertools.count(1)

    def own(self, store: str, *titles: str) -> None:
        """Buy games."""
        steam, epic, gog = self.fakes
        for title in titles:
            number = next(self._ids)
            match store:
                case "steam":
                    games = steam.libraries.setdefault(ERIC_ON_STEAM, [])
                    games.append({"appid": number, "name": title, "playtime_forever": 1})
                case "epic":
                    epic.own(f"item{number}", title)
                case "gog":
                    gog.products.append({"id": number, "title": title})

    def sync(self, *stores: str) -> None:
        """Sync stores one after the other, connecting them first if needed."""
        for store in stores:
            accounts = self.client.get("/api/v1/stores").json()["accounts"]
            account = next((found for found in accounts if found["store"] == store), None)
            if account:
                path = f"/api/v1/stores/accounts/{account['id']}/sync"
                assert self.client.post(path).status_code == 202
            elif store == "steam":
                self._connect_steam()
            else:
                pasted = {"epic": self.fakes[1].code, "gog": self.fakes[2].code}[store]
                path = f"/api/v1/stores/{store}/connect"
                assert self.client.post(path, json={"pasted": pasted}).status_code == 202
            wait_for_syncs(self.client)
        for account in self.client.get("/api/v1/stores").json()["accounts"]:
            assert account["sync_error"] is None

    def _connect_steam(self) -> None:
        self.client.put("/api/v1/settings/steam-key", json={"key": STEAM_KEY})
        origin = {"Origin": "http://testserver"}
        url = self.client.post("/api/v1/stores/steam/sign-in", headers=origin).json()["url"]
        self.client.get(self.fakes[0].sign_in(url, ERIC_ON_STEAM), follow_redirects=False)

    def games(self) -> list[dict[str, Any]]:
        """Return the library."""
        games: list[dict[str, Any]] = self.client.get("/api/v1/library").json()
        return games

    def groups(self) -> list[list[str]]:
        """Return the stores of each game, in the library's order."""
        return [[entry["store"] for entry in game["entries"]] for game in self.games()]


@pytest.fixture
def stores(admin: TestClient, steam: FakeSteam, epic: FakeEpic, gog: FakeGog) -> Stores:
    return Stores(admin, steam, epic, gog)


@pytest.mark.parametrize("order", [("steam", "epic", "gog"), ("gog", "epic", "steam")])
def test_joins_the_same_title_from_all_stores(stores: Stores, order: tuple[str, ...]) -> None:
    stores.own("steam", "Hades", "Portal")
    stores.own("epic", "HADES™", "Control")
    stores.own("gog", "hades", "Gwent")

    stores.sync(*order)

    games = stores.games()
    assert [game["title"] for game in games] == ["Control", "Gwent", "Hades", "Portal"]
    assert stores.groups() == [["epic"], ["gog"], ["steam", "epic", "gog"], ["steam"]]
    assert all(entry["launch_url"] for entry in games[2]["entries"])


@pytest.mark.parametrize("order", [("steam", "epic"), ("epic", "steam")])
def test_two_with_one_title_in_a_store_are_not_guessed(
    stores: Stores, order: tuple[str, ...]
) -> None:
    stores.own("steam", "Prey", "Prey")
    stores.own("epic", "Prey")

    stores.sync(*order)

    assert sorted(stores.groups()) == [["epic"], ["steam"], ["steam"]]


def test_a_second_game_with_the_title_stays_apart(stores: Stores) -> None:
    stores.own("steam", "Prey")
    stores.own("epic", "Prey")
    stores.sync("steam", "epic")
    stores.own("steam", "Prey")

    stores.sync("steam")

    assert sorted(stores.groups()) == [["steam"], ["steam", "epic"]]


def test_titles_without_letters_are_not_matched(stores: Stores) -> None:
    stores.own("steam", "???")
    stores.own("epic", "!!!")

    stores.sync("steam", "epic")

    assert sorted(stores.groups()) == [["epic"], ["steam"]]


def test_changes_by_hand_survive_syncs(stores: Stores) -> None:
    stores.own("steam", "Doom", "Prey")
    stores.own("epic", "DOOM (1993)", "Prey")
    stores.sync("steam", "epic")
    doom, classic, prey = stores.games()
    join = f"/api/v1/library/games/{doom['id']}/join"
    separate = f"/api/v1/library/entries/{prey['entries'][1]['id']}/separate"

    assert stores.client.post(join, json={"other_id": classic["id"]}).status_code == 204
    assert stores.client.post(separate).status_code == 204
    expected = [["epic"], ["steam"], ["steam", "epic"]]
    assert sorted(stores.groups()) == expected

    stores.sync("steam", "epic")
    assert sorted(stores.groups()) == expected

    # Separating a game that is alone changes nothing.
    assert stores.client.post(separate).status_code == 204
    assert sorted(stores.groups()) == expected


def test_refuses_impossible_changes(stores: Stores) -> None:
    stores.own("steam", "Hades")
    stores.sync("steam")
    (game,) = stores.games()
    join = f"/api/v1/library/games/{game['id']}/join"

    assert stores.client.post(join, json={"other_id": game["id"]}).status_code == 422
    assert stores.client.post(join, json={"other_id": str(uuid4())}).status_code == 404
    nothing = f"/api/v1/library/entries/{uuid4()}/separate"
    assert stores.client.post(nothing).status_code == 404


def test_only_admins_change_matches(stores: Stores, sam: TestClient) -> None:
    stores.own("steam", "Hades")
    stores.sync("steam")
    (game,) = stores.games()

    join = f"/api/v1/library/games/{game['id']}/join"
    assert sam.post(join, json={"other_id": str(uuid4())}).status_code == 403
    separate = f"/api/v1/library/entries/{game['entries'][0]['id']}/separate"
    assert sam.post(separate).status_code == 403


def test_private_copies_stay_hidden_in_a_joined_game(stores: Stores, sam: TestClient) -> None:
    stores.own("steam", "Hades")
    stores.own("epic", "HADES: Secret Name")
    stores.sync("steam", "epic")
    first, second = stores.games()
    path = f"/api/v1/library/games/{second['id']}/join"
    assert stores.client.post(path, json={"other_id": first["id"]}).status_code == 204
    accounts = stores.client.get("/api/v1/stores").json()["accounts"]
    epic_account = next(found["id"] for found in accounts if found["store"] == "epic")

    stores.client.patch(f"/api/v1/stores/accounts/{epic_account}", json={"is_private": True})

    (seen,) = sam.get("/api/v1/library").json()
    assert [entry["store"] for entry in seen["entries"]] == ["steam"]
    assert "Secret" not in str(seen)


def test_matches_what_an_older_version_saved(stores: Stores, empty_database: Settings) -> None:
    stores.own("steam", "Hades")
    stores.own("epic", "Hades")
    stores.sync("steam", "epic")
    with connect(empty_database) as connection:
        connection.execute("UPDATE store_games SET game_id = NULL, match_key = NULL")
        connection.execute("DELETE FROM games")
    assert stores.games() == []

    syncs: BackgroundSyncs = stores.client.app.state.syncs  # type: ignore[attr-defined]
    assert stores.client.portal is not None
    stores.client.portal.call(syncs.sync_due)

    assert stores.groups() == [["steam", "epic"]]
